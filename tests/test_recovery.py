"""Mocked transport and recovery regression tests; no real provider requests."""
import pytest
from gradscout import providers
from gradscout.providers import LLM,Tavily,ActionError,ProviderError
from gradscout.prompts import TOOLS
from gradscout.agent import Agent
from gradscout.demo import PROGRAM, DemoWeb, PAGE
from gradscout.direct import direct_read,PublicHTTPS

URL='https://example.edu/admissions'

def test_advanced_after_empty_basic(monkeypatch):
    depths=[]
    def fake(url,key,payload,timeout):
        depths.append(payload['extract_depth'])
        return {'failed_results':[{'url':URL,'error':'Timeout'}]} if len(depths)==1 else {'results':[{'url':URL,'raw_content':PAGE}]}
    monkeypatch.setattr(providers,'post',fake)
    result=Tavily('test').read(URL,'example.edu')
    assert depths==['basic','advanced'] and result['method']=='tavily_advanced' and 'Timeout' in result['attempts'][0]

def test_empty_text_is_failure_and_optional_direct(monkeypatch):
    monkeypatch.setattr(providers,'post',lambda *a: {'results':[{'url':URL,'raw_content':' '}],'failed_results':[{'error':'render timeout'}]})
    monkeypatch.setattr(providers,'direct_read',lambda *a: {'url':URL,'raw_content':PAGE,'method':'direct_html'})
    with pytest.raises(ProviderError,match='render timeout'): Tavily('test').read(URL,'example.edu')
    assert Tavily('test',True).read(URL,'example.edu')['method']=='direct_html'

def test_no_direct_on_access_denied(monkeypatch):
    monkeypatch.setattr(providers,'post',lambda *a: {'failed_results':[{'error':'403 forbidden'}]})
    monkeypatch.setattr(providers,'direct_read',lambda *a: pytest.fail('must not bypass access denial'))
    with pytest.raises(ProviderError,match='403'): Tavily('test',True).read(URL,'example.edu')

def test_fatal_provider_stops_extraction(monkeypatch):
    count=[]
    def fail(*args): count.append(1); raise ProviderError('bad key',401)
    monkeypatch.setattr(providers,'post',fail)
    with pytest.raises(ProviderError) as e: Tavily('test',True).read(URL,'example.edu')
    assert e.value.status==401 and len(count)==1

def test_multi_calls_choose_schema_valid(monkeypatch):
    llm=LLM('test','test')
    monkeypatch.setattr(llm,'_call',lambda *a,**k:{'tool_calls':[{'function':{'name':'unknown','arguments':'{}'}},{'function':{'name':'search_web','arguments':'{"query":"admissions"}'}},{'function':{'name':'finish','arguments':'{"reason":"done"}'}}]})
    assert llm.action('s',{},TOOLS)==('search_web',{'query':'admissions'})
    assert 'Multiple' in llm.last_action_note

@pytest.mark.parametrize('initial',[{'content':'I will look up admissions.'},{'tool_calls':[{'function':{'name':'search_web','arguments':'{broken'}}]},{'tool_calls':[{'function':{'name':'search_web','arguments':'{"query":123}'}}]}])
def test_action_repair(monkeypatch,initial):
    llm=LLM('test','test'); responses=iter([initial,{'content':'```json\n{"action":"search_web","arguments":{"query":"admissions"}}\n```'}])
    monkeypatch.setattr(llm,'_call',lambda *a,**k:next(responses))
    assert llm.action('s',{},TOOLS)==('search_web',{'query':'admissions'})
    assert 'Recovered' in llm.last_action_note

def test_unsupported_native_tools_can_use_json(monkeypatch):
    llm=LLM('test','test')
    def call(*a,**kw):
        if 'tools' in kw: raise ProviderError('no endpoints',404)
        return {'content':'{"action":"get_missing_fields","arguments":{}}'}
    monkeypatch.setattr(llm,'_call',call)
    assert llm.action('s',{},TOOLS)==('get_missing_fields',{})

def test_chat_test_no_tools(monkeypatch):
    llm=LLM('test','test')
    def call(*a,**kw): assert not kw; return {'content':'OK'}
    monkeypatch.setattr(llm,'_call',call); llm.test_connection()

def test_failed_source_cached_alternative_verified():
    class Web:
        def __init__(self): self.reads=[]
        def search(self,*a): return [{'url':URL,'content':'unverified snippet'},{'url':URL+'2'}]
        def read(self,url):
            self.reads.append(url)
            if url==URL: raise ProviderError('Extract timeout')
            return {'url':url,'raw_content':PAGE}
    class Model:
        def extract_findings(self,*args):
            return [{'field':'deadline','value':'2027-01-15','evidence':'Applications for Fall 2027 close on January 15, 2027.'}]
    web=Web(); r=Agent(Model(),web,max_iterations=10).run(PROGRAM)
    assert web.reads==[URL,URL+'2']
    assert r.discovered_sources[0]['status']=='failed' and r.discovered_sources[0]['snippet']=='unverified snippet'
    assert r.status('deadline')=='found' and r.source_urls==[URL+'2']

def test_invalid_extraction_continues_with_budget():
    class Model:
        def extract_findings(self,*args): raise ActionError('malformed')
    r=Agent(Model(),DemoWeb(),max_iterations=4).run(PROGRAM)
    assert r.counters['iterations']==4 and r.counters['searches']>=1 and r.counters['reads']==1
    assert any(e['action']=='evidence_error' for e in r.events)
    assert all(r.status(k)=='not_found' for k in r.findings)

def test_provider_message_redaction(monkeypatch):
    class Response:
        status_code=404
        def json(self):return {'error':{'message':'No endpoints found for sk-or-v1-secret123456'}}
    monkeypatch.setattr(providers.requests,'post',lambda *a,**k:Response())
    with pytest.raises(ProviderError) as e: providers.post('https://openrouter.ai/api/v1/chat/completions','sk-or-v1-secret123456',{})
    assert 'No endpoints found' in str(e.value) and 'secret123456' not in str(e.value)

def test_direct_scope_and_dns(monkeypatch):
    import gradscout.direct as direct
    with pytest.raises(ValueError,match='scope'): direct_read('https://evil.com','example.edu',1)
    monkeypatch.setattr(direct.socket,'getaddrinfo',lambda *a,**kw:[(2,1,6,'',('127.0.0.1',443))])
    with pytest.raises(ValueError,match='Non-public'): PublicHTTPS('example.edu',timeout=1).connect()

def test_direct_respects_robots(monkeypatch):
    import gradscout.direct as direct
    calls=[]
    def fake(url,*a): calls.append(url); return 200,'text/plain','User-agent: *\nDisallow: /admissions'
    monkeypatch.setattr(direct,'fetch',fake)
    with pytest.raises(ValueError,match='robots'): direct_read(URL,'example.edu',5)
    assert calls==['https://example.edu/robots.txt']

def test_adaptive_switch_persists_and_resets(monkeypatch):
    llm=LLM('test','test'); calls=[]
    def call(*a,**kw):
        calls.append(bool(kw.get('tools')))
        return {'content':'invalid' if kw.get('tools') else '{"action":"get_missing_fields","arguments":{}}'}
    monkeypatch.setattr(llm,'_call',call)
    for _ in range(3): assert llm.action('s',{},TOOLS)==('get_missing_fields',{})
    assert calls==[True,False,True,False,False] and llm.active_mode=='json'
    llm.reset_actions(); assert llm.active_mode=='native'

def test_explicit_json_mode(monkeypatch):
    llm=LLM('test','test',action_mode='json')
    def call(*a,**kw):
        assert 'tools' not in kw
        return {'content':'{"action":"finish","arguments":{"reason":"done"}}'}
    monkeypatch.setattr(llm,'_call',call)
    assert llm.action('s',{},TOOLS)[0]=='finish'

def test_trace_timing_and_stop_reason():
    class Model:
        def action(self,*a): raise ActionError('invalid')
    r=Agent(Model(),DemoWeb(),max_iterations=1).run(PROGRAM)
    assert r.stop_reason.startswith('ITERATION_LIMIT')
    assert all(e['elapsed_s']>=0 and e['since_previous_s']>=0 for e in r.events)
