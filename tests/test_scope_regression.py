"""Regression replay of reported bad URLs, with synthetic page bodies (not live facts)."""
import pytest
from gradscout.agent import Agent
from gradscout.models import Program
from gradscout.scope import classify, page_scope, url_key
from gradscout.providers import Tavily
from gradscout import providers

P=Program('UCSD','MS Computer Science','Fall 2027','ucsd.edu')
BAD=[
 ('https://mds.ucsd.edu/admissions/index.html','Master of Data Science Admissions'),
 ('https://rady.ucsd.edu/programs/phd/admissions/application-checklist.html','Application Checklist'),
 ('https://mds.ucsd.edu/program/index.html','Master of Data Science Program'),
 ('https://www.ece.ucsd.edu/graduate/admission-faq/faq-test-scores','Test Scores FAQ'),
 ('https://se.ucsd.edu/academics/graduate-program/2019-applications','2019 Applications'),
 ('https://cse.ucsd.edu/graduate/bachelorsmasters-program','BS/MS'),
 ('https://cogsci.ucsd.edu/graduate','Graduate Admissions'),
 ('https://biology.ucsd.edu/education/grad','Graduate Admissions'),
]
@pytest.mark.parametrize('url,title',BAD)
def test_logged_wrong_urls_rejected(url,title):
    assert classify(P,url,title)[0]=='excluded'

def test_generic_university_and_shared_path():
    p=Program('Another University','MS Computer Science','Fall 2027','example.edu')
    assert classify(p,'https://cs.example.edu/grad','Graduate Admissions')[0]=='department'
    assert classify(p,'https://engineering.example.edu/computer-science/masters','Graduate Admissions')[0]=='department'
    assert classify(p,'https://ece.example.edu/graduate','Graduate Admissions')[0]=='excluded'
    ds=Program('Another University','MS Data Science','Fall 2027','example.edu')
    assert classify(ds,'https://mds.example.edu/grad','Data Science Admissions')[0]=='department'
    assert classify(ds,'https://cs.example.edu/grad','Graduate Admissions')[0]=='excluded'

def test_unknown_scope_fails_closed():
    assert page_scope(P,'https://admissions.ucsd.edu/program','Graduate admissions','Master of Public Health\nApply now.')[0]=='excluded'
    assert page_scope(P,'https://admissions.ucsd.edu/program','MS Computer Science','MS Computer Science\nApply now.')[0]=='department'

def test_central_scope_and_duplicate_keys():
    assert page_scope(P,'https://grad.ucsd.edu/admissions/fee','Application Fee','Graduate application fee: $155.')[0]=='central'
    assert url_key('https://www.cse.ucsd.edu/admissions/?utm_source=test#fees')==url_key('https://cse.ucsd.edu/admissions')

def test_real_bad_url_replay_never_read_or_called():
    good='https://cse.ucsd.edu/graduate/admissions'
    fee='https://grad.ucsd.edu/admissions/fee'
    eng='https://grad.ucsd.edu/admissions/english'
    dur='https://cse.ucsd.edu/graduate/faq'
    values={
      good:[('deadline','2026-12-16','Fall 2027 applications close December 16, 2026.'),('gre','Not required','GRE is not required for Fall 2027.'),('degree_type','MS Computer Science','Master of Science in Computer Science.')],
      fee:[('fee','$155 international','$155 application fee for international applicants.')],
      eng:[('english','TOEFL 85','Minimum TOEFL score is 85.')],
      dur:[('duration','2 years','The program typically takes 2 years.')],
    }
    class Web:
        def __init__(self): self.reads=[]; self.queries=[]
        def search(self,q,domain):
            self.queries.append((q,domain))
            u=fee if 'application fee' in q else eng if 'English proficiency' in q else dur if 'duration' in q else good
            title='Graduate school '+('Application Fee' if u==fee else 'English proficiency') if u in (fee,eng) else 'Computer Science graduate admissions FAQ'
            return [{'url':x,'title':t} for x,t in BAD[:4]]+[{'url':u,'title':title}]
        def read(self,url):
            self.reads.append(url)
            assert url in values,'Wrong program should never reach Extract'
            return {'url':url,'raw_content':('Graduate School '+('Application Fee' if url==fee else 'English proficiency') if url in (fee,eng) else 'MS Computer Science')+'\n'+' '.join(q for f,v,q in values[url])}
    class LLM:
        def __init__(self): self.calls=[]
        def extract_findings(self,s,d):
            self.calls.append(d)
            # Deliberately add a disallowed field to a central fee result; it must be ignored.
            rows=[{'field':f,'value':v,'evidence':q} for f,v,q in values[d['source_url']]]
            if d['source_url']==fee: rows.append({'field':'duration','value':'99 years','evidence':'$155 application fee for international applicants.'})
            return rows
    w=Web(); m=LLM(); r=Agent(m,w).run(P)
    assert r.stop_reason.startswith('COMPLETED'),r.export()
    assert len(w.reads)==len(m.calls)==4
    assert all(r.status(f)=='found' for f in r.findings)
    assert r.value('duration')=='2 years'
    assert any(domain=='grad.ucsd.edu' and 'application fee' in q for q,domain in w.queries)
    assert any(domain=='cse.ucsd.edu' and 'duration' in q for q,domain in w.queries)
    assert all(set(d['fields'])<= {'english','fee'} for d in m.calls if d['source_scope']=='central')
    assert 'gre' not in m.calls[-1]['fields']

def test_mixed_page_quote_cannot_pollute():
    class Web:
        def search(self,*a): return [{'url':'https://cse.ucsd.edu/graduate/programs','title':'Computer Science graduate programs'}]
        def read(self,url): return {'url':url,'raw_content':'MS Computer Science graduate programs\n'+('General program information. '*20)+'\nMaster of Data Science takes 18 months.'}
    class Model:
        def extract_findings(self,*a): return [{'field':'duration','value':'18 months','evidence':'Master of Data Science takes 18 months.'}]
    r=Agent(Model(),Web()).run(P)
    assert r.status('duration')=='not_found'
    assert any(e['action']=='candidate_rejected' for e in r.events)

def test_duplicate_body_not_sent_again():
    class Web:
        def search(self,*a): return [{'url':'https://cse.ucsd.edu/graduate/'+x,'title':'Computer Science graduate admissions'} for x in ['a','b']]
        def read(self,url): return {'url':url,'raw_content':'MS Computer Science\nGRE is not required.'}
    class Model:
        def __init__(self): self.n=0
        def extract_findings(self,*a): self.n+=1; return []
    m=Model(); r=Agent(m,Web()).run(P)
    assert m.n==1 and any(e['action']=='duplicate_page' for e in r.events)

def test_tavily_uses_discovered_subdomain(monkeypatch):
    def post(url,key,payload,timeout):
        assert payload['include_domains']==['grad.ucsd.edu']; return {'results':[]}
    monkeypatch.setattr(providers,'post',post)
    Tavily('test').search('graduate application fee site:grad.ucsd.edu','grad.ucsd.edu')

def test_named_degree_on_shared_department_page():
    assert classify(P,'https://cse.ucsd.edu/programs','Master of Data Science | Computer Science Department')[0]=='excluded'

def test_central_policy_not_promoted_by_incidental_target_mention():
    text='Graduate School Application Fee\n$155 for graduate applicants.\n'+'See program list: MS Computer Science.'
    assert page_scope(P,'https://grad.ucsd.edu/fee','Application Fee',text)[0]=='central'
