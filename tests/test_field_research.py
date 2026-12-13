from gradscout.agent import Agent
from gradscout.demo import PROGRAM
from gradscout.field_research import guard, scope_excluded, excerpts
from gradscout.models import Program
import time

P=Program('Example University','MS Computer Science','Fall 2027','example.edu')
VALUES={'deadline':('2026-12-16','Fall 2027 applications close December 16, 2026.'),'gre':('Not required','GRE is not required for Fall 2027.'),'english':('TOEFL 85','Minimum TOEFL score is 85.'),'fee':('$155 international','$155 application fee for international applicants.'),'duration':('2 years','The program typically takes 2 years.'),'degree_type':('MS Computer Science','Master of Science in Computer Science.')}
class Web:
    def __init__(self): self.queries=[]
    def search(self,q,domain):
        self.queries.append(q)
        if 'application fee' in q: f='fee'
        elif 'English proficiency' in q: f='english'
        elif 'duration' in q: f='duration'
        elif 'catalog' in q: f='degree_type'
        elif 'GRE' in q: f='overview'
        else: f='deadline'
        return [{'url':'https://'+('grad.example.edu/' if f in ('english','fee') else 'cs.example.edu/')+f,'title':('Graduate school '+f if f in ('english','fee') else 'Computer Science '+f),'content':f}]
    def read(self,url):
        f=url.rsplit('/',1)[-1]; fields=['deadline','gre'] if f=='overview' else [f]
        return {'url':url,'raw_content':('Graduate school '+('English proficiency' if f=='english' else 'application fee') if f in ('english','fee') else 'MS Computer Science')+'\n'+' '.join(VALUES[k][1] for k in fields)}
class Model:
    def extract_findings(self,s,d):
        return [{'field':f,'value':v,'evidence':q} for f,(v,q) in VALUES.items() if q in d['page_context'] and f in d['fields']]
    def verify(self,*a): raise AssertionError('Verifier must not be called')

def test_field_search_completes_six():
    web=Web(); r=Agent(Model(),web).run(P)
    assert all(r.status(f)=='found' for f in VALUES),r.export()
    assert any('graduate school application fee' in q and 'MS Computer Science' not in q for q in web.queries)
    assert any(e['action']=='evidence_call' and 'call_s' in e for e in r.events)
    assert r.stop_reason.startswith('COMPLETED')
def test_referral_not_verified():
    assert guard('english','TOEFL required','Please visit the English proficiency website.',P,'')[0]=='uncertain'
def test_fee_without_amount_not_verified():
    assert guard('fee','$155','See the application fee page for details.',P,'')[0]=='uncertain'
def test_degree_no_year_needed():
    assert guard('degree_type','MS','Master of Science in Computer Science.',P,'')[0]=='found'
def test_deadline_year_needed():
    assert guard('deadline','2026-12-16','Applications close December 16.',P,'')[0]=='uncertain'
def test_scope():
    assert scope_excluded(P,'https://example.edu/bachelorsmasters-program','BS/MS')
    assert not scope_excluded(P,'https://example.edu/admissions','MS and PhD admissions')
def test_long_page():
    assert 'Minimum TOEFL score is 85' in excerpts('x'*30000+' Minimum TOEFL score is 85.', ['english'])
def test_wall_clock_budget():
    class Slow(Web):
        def search(self,*a): time.sleep(2); return []
    t=time.monotonic(); r=Agent(Model(),Slow(),max_seconds=1).run(P)
    assert time.monotonic()-t<1.5 and r.stop_reason.startswith('TIME_LIMIT')
    assert any(e['action']=='search_timeout' for e in r.events)
def test_empty_candidates_not_error():
    class Empty(Model):
        def extract_findings(self,*a): return []
    r=Agent(Empty(),Web()).run(P)
    assert any(e['action']=='no_findings' for e in r.events)
    assert not any(e['action']=='error' for e in r.events)
