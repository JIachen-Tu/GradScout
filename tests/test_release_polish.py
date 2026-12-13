"""Replay v0.3.1 failure patterns without external requests or hardcoded live answers."""
import pytest
from gradscout.agent import Agent, EVIDENCE_TIMEOUT, MAX_ITERATIONS
from gradscout.models import Program
from gradscout.scope import classify, url_key, policy_host_hint

P=Program('Example University','MS Computer Science','Fall 2027','example.edu')
UCSD=Program('UCSD','MS Computer Science','Fall 2027','ucsd.edu')

@pytest.mark.parametrize('url,title',[
    ('https://cse.ucsd.edu/graduate/advising/new-student-info/2002-2008-ms-cs-requirements','MS CS Requirements'),
    ('https://cse.ucsd.edu/graduate/2010-2012-degree-requirements','Degree requirements'),
    ('https://cse.ucsd.edu/graduate/archive/1999','Archived information'),
])
def test_old_program_requirements(url,title):
    assert classify(UCSD,url,title)[0]=='excluded'

def test_current_requirements_and_historical_reference_not_blanket_excluded():
    assert classify(UCSD,'https://cse.ucsd.edu/graduate/2026-2027-ms-cs-requirements','Current requirements')[0]=='department'
    assert classify(UCSD,'https://cse.ucsd.edu/about/2008','History of the department')[0]=='department'

def test_url_aliases_preserve_meaningful_query_and_distinct_paths():
    assert url_key('https://www.cse.ucsd.edu/index.php/graduate/admissions/?utm_source=x#fees')==url_key('https://cse.ucsd.edu/graduate/admissions')
    assert url_key('https://cse.ucsd.edu/index.php?q=node/2')!=url_key('https://cse.ucsd.edu/index.php?q=node/3')
    assert url_key('https://cse.ucsd.edu/other/index.php/a')!=url_key('https://cse.ucsd.edu/other/a')

@pytest.mark.parametrize('host,title,expected',[
    ('grad.example.edu','Graduate Admissions','grad.example.edu'),
    ('gradadmissions.example.edu','Graduate School','gradadmissions.example.edu'),
    ('ece.example.edu','Graduate Admissions',None),
    ('catalog.example.edu','Graduate Catalog',None),
])
def test_policy_discovery_hint(host,title,expected):
    assert policy_host_hint(P,'https://'+host+'/apply',title)==expected

OV='https://cs.example.edu/admissions'
FEE='https://grad.example.edu/application-fee'
VALUES=[('deadline','2026-12-16','Fall 2027 applications close December 16, 2026.'),('gre','Not required','GRE is not required for Fall 2027.'),('english','TOEFL 85','Minimum TOEFL score is 85.'),('duration','2 years','The program takes 2 years.'),('degree_type','MS Computer Science','Master of Science in Computer Science.')]
FEE_VALUE=('fee','$155 international','$155 application fee for international applicants.')
class Web:
    def __init__(self,late=False): self.queries=[]; self.reads=[]; self.late=late; self.fee_searches=0
    def search(self,q,domain):
        self.queries.append((q,domain))
        if 'official website' in q:
            return [{'url':'https://grad.example.edu/','title':'Graduate School'},{'url':'https://ece.example.edu/graduate','title':'Graduate Admissions'}]
        if 'application fee' in q:
            self.fee_searches+=1
            if domain=='grad.example.edu' and (not self.late or self.fee_searches>=3):
                return [{'url':FEE,'title':'Graduate School Application Fee'}]
            return [{'url':'https://ece.example.edu/fees','title':'ECE application fee'}]
        return [{'url':OV,'title':'Computer Science Graduate Admissions'}]
    def read(self,url):
        self.reads.append(url)
        assert url in (OV,FEE)
        return {'url':url,'raw_content':('MS Computer Science\n'+'\n'.join(q for f,v,q in VALUES)) if url==OV else 'Graduate School Application Fee\n'+FEE_VALUE[2]}
class Model:
    def extract_findings(self,s,d):
        return [{'field':f,'value':v,'evidence':q} for f,v,q in VALUES+[FEE_VALUE] if f in d['fields'] and q in d['page_context']]

def test_discover_graduate_host_before_fee_search():
    w=Web(); r=Agent(Model(),w).run(P)
    assert r.stop_reason.startswith('COMPLETED'),r.export()
    assert any(e['action']=='policy_discovery' and 'grad.example.edu' in e['detail'] for e in r.events)
    assert any(domain=='grad.example.edu' and 'application fee' in q for q,domain in w.queries)
    assert w.reads==[OV,FEE]

def test_supplemental_budget_gets_missing_fee():
    w=Web(late=True); r=Agent(Model(),w).run(P)
    assert r.status('fee')=='found' and r.stop_reason.startswith('COMPLETED')
    assert w.fee_searches==3
    assert sum(e['action']=='budget_extension' for e in r.events)==1
    assert r.counters['reads']<=16 and r.counters['searches']<=16 and r.counters['iterations']<=MAX_ITERATIONS

def test_supplemental_budget_respects_explicit_time_and_iteration_cap():
    r=Agent(Model(),Web(late=True),max_seconds=10).run(P)
    assert r.status('fee')=='not_found' and not any(e['action']=='budget_extension' for e in r.events)
    r=Agent(Model(),Web(late=True),max_iterations=4).run(P)
    assert r.counters['iterations']<=4 and not any(e['action']=='budget_extension' for e in r.events)

def test_timeout_config_bounds():
    assert Agent(Model(),Web()).evidence_timeout==EVIDENCE_TIMEOUT==30
    assert Agent(Model(),Web(),evidence_timeout=50).evidence_timeout==50
    assert Agent(Model(),Web(),evidence_timeout=1000).evidence_timeout==90

def test_extension_after_twelve_reads_is_bounded():
    class Many(Web):
        def search(self,q,domain):
            if 'official website' in q: return super().search(q,domain)
            if 'application fee' in q:
                self.fee_searches+=1
                start=(self.fee_searches-1)*5
                return [{'url':f'https://grad.example.edu/fee/{i}','title':'Graduate School Application Fee'} for i in range(start,start+5)]
            return [{'url':OV,'title':'Computer Science Graduate Admissions'}]+[{'url':f'https://cs.example.edu/fee/{i}','title':'Computer Science Application Fee'} for i in range(4)]
        def read(self,url):
            if url==OV: return super().read(url)
            self.reads.append(url)
            # Each page is unique; only the thirteenth read contains an amount.
            return {'url':url,'raw_content':('MS Computer Science' if '://cs.' in url else 'Graduate School Application Fee')+'\nApplication fee details. '+url+ ('\n'+FEE_VALUE[2] if len(self.reads)==13 else '')}
    w=Many(); r=Agent(Model(),w).run(P)
    assert r.status('fee')=='found',r.export()
    assert r.counters['reads']==13 and r.counters['iterations']<=MAX_ITERATIONS
    assert sum(e['action']=='budget_extension' for e in r.events)==1

def test_evidence_stage_watchdog_uses_configured_cap():
    import time
    from gradscout.field_research import FieldResearch
    class Slow(Model):
        def extract_findings(self,*a): time.sleep(.3); return []
    start=time.monotonic()
    r=FieldResearch(Slow(),Web(),None,2,10,evidence_timeout=.03).run(P)
    assert time.monotonic()-start<.25
    assert any(e['action']=='evidence_timeout' for e in r.events)
