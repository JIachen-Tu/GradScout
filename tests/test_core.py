"""Software unit/smoke tests, not the student's formal course evaluation harness."""
import pytest
from gradscout.models import allowed_url,parse_programs,Report,Finding
from gradscout.demo import demo,PROGRAM,DemoLLM,DemoWeb
from gradscout.agent import Agent,MAX_ITERATIONS
from gradscout.providers import ProviderError
from gradscout.exports import csv_report,json_report

def test_scope():
    assert allowed_url('https://cs.stanford.edu/admissions','stanford.edu')
    for url in ['https://stanford.edu.evil.com','https://evil.com/stanford.edu','http://stanford.edu','https://stanford.edu@evil.com','https://cs.stanford.edu:444']:
        assert not allowed_url(url,'stanford.edu')

def test_parse():
    assert parse_programs('Stanford | MSCS','Fall 2027')[0].domain=='stanford.edu'
    with pytest.raises(ValueError): parse_programs('Unknown | MSCS','Fall 2027')
    with pytest.raises(ValueError): parse_programs('Stanford | MSCS','2027')

def test_demo_loop():
    r=demo(); assert r.mode=='demo'; assert r.status('deadline')=='found'; assert r.status('english')=='uncertain'; assert r.status('duration')=='not_found'; assert r.counters['searches']<=13
    assert 'SYNTHETIC' not in r.value('deadline'); assert '"mode": "demo"' in json_report([r]); assert 'demo,' in csv_report([r])

def test_conflicting():
    r=demo(); r.findings['deadline'].append(Finding('deadline','2027-02-01','found','https://example.edu/second','Synthetic conflict','today','test'))
    assert r.status('deadline')=='conflicting'; assert r.value('deadline')=='Conflicting evidence'

def test_invented_quote_rejected():
    class BadQuote(DemoLLM):
        def extract_findings(self,*args):
            rows=super().extract_findings(*args)
            for row in rows:
                if row['field']=='deadline': row['evidence']='This quote does not exist anywhere in the page.'
            return rows
    r=Agent(BadQuote(),DemoWeb()).run(PROGRAM); assert r.status('deadline')=='not_found'

def test_no_verifier_needed():
    class Failed(DemoLLM):
        def verify(self,*args): pytest.fail('Independent verifier must never run')
    r=Agent(Failed(),DemoWeb()).run(PROGRAM); assert r.status('deadline')=='found'

def test_old_page_cannot_verify_deadline():
    class Old(DemoWeb):
        def read(self,url):
            from gradscout.demo import PAGE
            return {'url':url,'raw_content':PAGE.replace('Fall 2027','Fall 2026').replace('2027.','2026.')}
    class OldModel(DemoLLM):
        def extract_findings(self,*args):
            return [{'field':'deadline','value':'2026-01-15','evidence':'Applications for Fall 2026 close on January 15, 2026.'}]
    assert Agent(OldModel(),Old()).run(PROGRAM).status('deadline')=='uncertain'

def test_budget_and_outside_sources():
    class Outside:
        def search(self,*args): return [{'url':'https://evil.org/','title':'evil'}]
    class Repeat:
        def action(self,*args): return 'search_web',{'query':'same query'}
    r=Agent(Repeat(),Outside()).run(PROGRAM); assert not r.source_urls; assert r.counters['iterations']<=MAX_ITERATIONS; assert 1<=r.counters['searches']<=13 # bounded targeted queries
