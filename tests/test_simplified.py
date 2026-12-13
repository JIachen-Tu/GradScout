import json
import pytest
from gradscout import providers
from gradscout.providers import LLM, ActionError, ProviderError
from gradscout.field_research import guard, scope_excluded
from gradscout.agent import Agent
from gradscout.demo import PROGRAM, DemoLLM, DemoWeb, PAGE
from gradscout.prompts import EXTRACT

ROW={'field':'gre','value':'Not required','evidence':'GRE scores are not required for Fall 2027 MS Computer Science applicants.'}
DATA={'fields':['gre'],'page_context':PAGE}

def native(rows):
    return {'tool_calls':[{'function':{'name':'record_findings','arguments':json.dumps({'findings':rows})}}]}

def test_native_extract_one_call(monkeypatch):
    calls=[]; llm=LLM('test','model')
    def call(*a,**kw):
        calls.append(kw); return native([ROW])
    monkeypatch.setattr(llm,'_call',call)
    assert llm.extract_findings(EXTRACT,DATA)==[ROW]
    assert len(calls)==1 and 'tools' in calls[0] and 'max_tokens' not in calls[0]

@pytest.mark.parametrize('raw',[json.dumps([ROW]),json.dumps({'findings':[ROW]}),'Here is the result:\n```json\n'+json.dumps({'findings':[ROW]})+'\n```'])
def test_json_variants(monkeypatch,raw):
    llm=LLM('test','model',action_mode='json')
    monkeypatch.setattr(llm,'_call',lambda *a,**kw:{'content':raw})
    assert llm.extract_findings(EXTRACT,DATA)==[ROW]

def test_invalid_native_recovers_and_switches(monkeypatch):
    calls=[]; llm=LLM('test','model')
    def call(*a,**kw):
        calls.append(bool(kw.get('tools')))
        return {'content':'invalid'} if kw.get('tools') else {'content':json.dumps({'findings':[ROW]})}
    monkeypatch.setattr(llm,'_call',call)
    for _ in range(3): assert llm.extract_findings(EXTRACT,DATA)==[ROW]
    assert calls==[True,False,True,False,False]

def test_truncated_json_not_salvaged(monkeypatch):
    llm=LLM('test','model',action_mode='json')
    monkeypatch.setattr(llm,'_call',lambda *a,**kw:{'content':'{"findings":['+json.dumps(ROW)})
    with pytest.raises(ActionError): llm.extract_findings(EXTRACT,DATA)

def test_empty_native_valid(monkeypatch):
    llm=LLM('test','model'); monkeypatch.setattr(llm,'_call',lambda *a,**kw:native([]))
    assert llm.extract_findings(EXTRACT,DATA)==[]

def test_wrong_project_filter():
    assert scope_excluded(PROGRAM,'https://mas-dse.example.edu/admissions/index.html','Data Science and Engineering')
    assert scope_excluded(PROGRAM,'https://cogsci.example.edu/graduate','Cognitive Science')
    assert not scope_excluded(PROGRAM,'https://grad.example.edu/english','English requirements')

def test_numeric_mismatch_not_found_status():
    assert guard('fee','$999','$155 application fee for international applicants.',PROGRAM,'')[0]=='uncertain'
    assert guard('duration','2 years','The program typically takes two years.',PROGRAM,'')[0]=='found'
    assert guard('deadline','2027-02-15','Fall 2027 applications close January 15, 2027.',PROGRAM,'')[0]=='uncertain'

def test_transport_end_to_end_native_no_verifier(monkeypatch):
    calls=[]
    def post(url,key,payload,timeout):
        calls.append(payload)
        return {'choices':[{'message':native(DemoLLM().extract_findings(EXTRACT,{'fields':['deadline','gre','english','fee','degree_type'],'page_context':PAGE})),'finish_reason':'tool_calls'}],'usage':{'completion_tokens':120}}
    monkeypatch.setattr(providers,'post',post)
    r=Agent(LLM('test','model'),DemoWeb()).run(PROGRAM)
    assert r.status('gre')=='found' and r.status('deadline')=='found'
    assert len(calls)==1 and calls[0]['tools'][0]['function']['name']=='record_findings'
    assert any(e['action']=='model_response' and 'completion_tokens=120' in e['detail'] for e in r.events)
