"""Bounded provider adapters; credentials never enter agent state or trace."""
from __future__ import annotations
import json
import re
import time
import requests
from contextlib import contextmanager
from threading import local

_request_state=local()
@contextmanager
def request_window(deadline):
    previous=getattr(_request_state,"deadline",None)
    _request_state.deadline=deadline if previous is None else min(previous,deadline)
    try: yield
    finally: _request_state.deadline=previous
from .direct import direct_read
from .models import allowed_url

class ProviderError(RuntimeError):
    def __init__(self,message,status=None):
        super().__init__(message); self.status=status

class ActionError(ProviderError):
    pass

FATAL=(401,402,403)

def safe_detail(value,key=''):
    text=str(value)
    if key and key.strip(): text=text.replace(key.strip(),'[REDACTED]')
    text=re.sub(r'(?i)(?:sk-[\w-]{8,}|tvly-[\w-]{8,}|Bearer\s+\S+)','[REDACTED]',text)
    return ' '.join(text.split())[:300]

def post(url,key,payload,timeout=30):
    provider='Tavily' if url.startswith('https://api.tavily.com/') else ('OpenRouter' if url.startswith('https://openrouter.ai/') else 'LLM')
    try:
        res=requests.post(url,headers={'Authorization':f'Bearer {key.strip()}','Content-Type':'application/json'},json=payload,timeout=timeout,allow_redirects=False)
        try: data=res.json()
        except ValueError: data=None
        if not 200<=res.status_code<300:
            err=data.get('error',data.get('message','')) if isinstance(data,dict) else ''
            if isinstance(err,dict): err=err.get('message',err.get('code',''))
            raise ProviderError(f'{provider} HTTP {res.status_code}: {safe_detail(err,key) or "Request failed; check model, endpoint or account."}',res.status_code)
        if not isinstance(data,dict): raise ProviderError(f'{provider} returned invalid JSON object.')
        if data.get('error'):
            err=data['error']; msg=err.get('message','Unknown error') if isinstance(err,dict) else err
            code=err.get('code') if isinstance(err,dict) else None
            raise ProviderError(f'{provider}: {safe_detail(msg,key)}',code if type(code) is int else None)
        return data
    except requests.RequestException:
        raise ProviderError(f'{provider} network request failed or timed out.') from None

class Bounded:
    deadline=None
    def remaining(self,cap):
        remaining=cap if self.deadline is None else min(cap,self.deadline-time.monotonic())
        window=getattr(_request_state,"deadline",None)
        if window is not None: remaining=min(remaining,window-time.monotonic())
        if remaining<=0: raise ProviderError('Time budget exhausted.')
        return remaining

class Tavily(Bounded):
    def __init__(self,key,allow_direct=False): self.key=key; self.allow_direct=allow_direct
    def search(self,query,domain):
        data=post('https://api.tavily.com/search',self.key,{'query':query,'include_domains':[domain],'search_depth':'basic','max_results':5,'include_answer':False},self.remaining(20))
        results=data.get('results',[])
        if not isinstance(results,list): raise ProviderError('Tavily search returned invalid results.')
        return [r for r in results if isinstance(r,dict)]
    def read(self,url,domain=None):
        # Only discovered official-scope URLs may enter the direct fallback.
        notes=[]
        for depth in ('basic','advanced'):
            try:
                data=post('https://api.tavily.com/extract',self.key,{'urls':[url],'extract_depth':depth,'format':'text'},self.remaining(25))
                results=data.get('results',[])
                if isinstance(results,list):
                    for row in results:
                        if not isinstance(row,dict): continue
                        text=row.get('raw_content')
                        if isinstance(text,str) and text.strip() and row.get('url')==url:
                            return {**row,'method':'tavily_'+depth,'attempts':notes}
                failed=data.get('failed_results',[])
                detail='; '.join(safe_detail(x.get('error',x.get('message','no readable text')),self.key) for x in failed[:3] if isinstance(x,dict)) if isinstance(failed,list) else ''
                notes.append(f'{depth}: {detail or "empty text or mismatched URL"}')
            except ProviderError as exc:
                if exc.status in FATAL: raise
                notes.append(f'{depth}: {safe_detail(exc,self.key)}')
        # Direct fallback is opt-in, never bypasses explicit access denial.
        blocked=any(re.search(r'\b(403|401|429|forbidden|robots|captcha|access denied|blocked)\b',n,re.I) for n in notes)
        if self.allow_direct and domain and allowed_url(url,domain) and not blocked:
            try:
                result=direct_read(url,domain,self.remaining(15))
                return {**result,'attempts':notes}
            except (ValueError,OSError) as exc: notes.append('direct: '+safe_detail(exc,self.key))
        raise ProviderError('Extraction failed: '+ ' | '.join(notes))


def valid_schema(value,schema):
    kind=schema.get('type')
    if kind=='object':
        if not isinstance(value,dict): return False
        props=schema.get('properties',{})
        if any(k not in value for k in schema.get('required',[])): return False
        if schema.get('additionalProperties') is False and any(k not in props for k in value): return False
        return all(valid_schema(v,props[k]) for k,v in value.items() if k in props)
    if kind=='array':
        return isinstance(value,list) and schema.get('minItems',0)<=len(value)<=schema.get('maxItems',100) and all(valid_schema(v,schema.get('items',{})) for v in value)
    if kind=='string': return isinstance(value,str) and ('enum' not in schema or value in schema['enum'])
    return True

def parse_json(raw):
    if not isinstance(raw,str): raise ValueError('Expected text.')
    raw=raw.strip()
    if raw.startswith('```') and raw.endswith('```') and '\n' in raw:
        raw=raw.split('\n',1)[1].rsplit('```',1)[0].strip()
    return json.loads(raw)

def parse_findings_json(raw):
    try: return parse_json(raw)
    except (ValueError,TypeError): pass
    if not isinstance(raw,str): raise ValueError('Expected text.')
    # Parse only the first complete top-level payload; never salvage nested items from truncated JSON.
    first=re.search(r'[\[{]',raw)
    if not first: raise ValueError('No JSON payload.')
    result,end=json.JSONDecoder().raw_decode(raw[first.start():])
    if re.search(r'[\[{]',raw[first.start()+end:]): raise ValueError('Ambiguous JSON payload.')
    return result

class LLM(Bounded):
    def __init__(self,key,model,base='https://api.openai.com/v1',action_mode='auto'):
        self.key,self.model,self.url=key,model,base.rstrip('/')+'/chat/completions'
        if action_mode not in ('auto','native','json'): raise ValueError('Invalid action mode')
        self.action_mode=action_mode
        self.reset_actions()
    def reset_actions(self):
        self.active_mode='native' if self.action_mode=='auto' else self.action_mode
        self.native_failures=0
        self.last_action_note=''
        self.last_response_note=''
    def _call(self,messages,**kwargs):
        response=post(self.url,self.key,{'model':self.model,'messages':messages,**kwargs},self.remaining(25))
        try:
            choice=response['choices'][0]; msg=choice['message']
            if not isinstance(msg,dict): raise TypeError()
            usage=response.get('usage') or {}
            self.last_response_note=f"finish={safe_detail(choice.get('finish_reason','unknown'))}; content_chars={len(msg.get('content') or '') if isinstance(msg.get('content'),str) else 0}; completion_tokens={usage.get('completion_tokens','?') if isinstance(usage,dict) else '?'}; tool_calls={len(msg.get('tool_calls')) if isinstance(msg.get('tool_calls'),list) else 0}"
            return msg
        except (KeyError,IndexError,TypeError): raise ProviderError('No usable model response.') from None
    def _parse_action(self,msg,tools):
        schemas={t['function']['name']:t['function']['parameters'] for t in tools}
        calls=msg.get('tool_calls') or []
        if not isinstance(calls,list): calls=[]
        candidates=[]
        for entry in calls:
            if isinstance(entry,dict) and isinstance(entry.get('function'),dict): candidates.append(entry['function'])
        if not calls:
            try:
                obj=parse_json(msg.get('content'))
                if isinstance(obj,dict): candidates.append({'name':obj.get('action',obj.get('name')),'arguments':obj.get('arguments',obj.get('args'))})
            except (ValueError,TypeError,IndexError): pass
        for call in candidates:
            name=call.get('name'); args=call.get('arguments')
            try:
                if isinstance(args,str): args=parse_json(args)
                if isinstance(name,str) and name in schemas and valid_schema(args,schemas[name]):
                    self.last_action_note='Multiple calls: selected first schema-valid action.' if len(calls)>1 else ('Validated JSON action from text.' if not calls else '')
                    return name,args
            except (ValueError,TypeError,IndexError): continue
        raise ActionError('No schema-valid action (missing call, unknown tool or invalid arguments).')
    def action(self,system,state,tools):
        self.last_action_note=''
        messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(state,ensure_ascii=False)}]
        instruction='Return ONLY one JSON object {"action":"tool_name","arguments":{...}} matching one of these schemas: '+json.dumps(tools)
        note=''
        if self.active_mode=='native':
            try:
                result=self._parse_action(self._call(messages,tools=tools,tool_choice='auto'),tools)
                self.native_failures=0
                return result
            except ProviderError as exc:
                if not isinstance(exc,ActionError) and exc.status not in (400,404,422): raise
                self.native_failures+=1
                note='Native action failed: '+safe_detail(exc,self.key)
                if self.action_mode=='native': raise ActionError(note,exc.status) from None
                if self.native_failures>=2:
                    self.active_mode='json'; note+='; switched to JSON mode for this program'
        for attempt in range(1 if note else 2):
            try:
                result=self._parse_action(self._call(messages+[{'role':'user','content':instruction+(' Correct the previous invalid response.' if attempt or note else '')}]),tools)
                self.last_action_note=(note+'; Recovered via one JSON action retry.' if note else 'JSON action validated'+(' after retry' if attempt else ''))
                return result
            except ProviderError as err:
                if err.status in FATAL: raise
                if not isinstance(err,ActionError) and err.status not in (400,404,422): raise
                self.last_action_note=(note+'; ' if note else '')+'JSON action failed: '+safe_detail(err,self.key)
        raise ActionError(self.last_action_note,None)
    def test_connection(self):
        msg=self._call([{'role':'user','content':'Reply with OK.'}])
        if not isinstance(msg.get('content'),str) or not msg['content'].strip(): raise ProviderError('Model returned no text.')
    def test_tools(self):
        tool={'type':'function','function':{'name':'ping','description':'Connection test','parameters':{'type':'object','properties':{},'required':[],'additionalProperties':False}}}
        name,args=self.action('Call the ping tool exactly once.',{},[tool])
        if name!='ping' or args!={}: raise ActionError('Unexpected test tool response.')
        return self.last_action_note or 'Native tool call passed.'
    def extract_findings(self,system,data):
        """Reuse native tool calling; fall back to JSON without a small token cap."""
        from .prompts import EXTRACTION_TOOLS, FINDINGS
        messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False)}]
        def decode(msg):
            calls=msg.get('tool_calls') or []
            if isinstance(calls,list):
                for entry in calls:
                    fn=entry.get('function',{}) if isinstance(entry,dict) else {}
                    if not isinstance(fn,dict) or fn.get('name')!='record_findings': continue
                    try:
                        obj=fn.get('arguments'); obj=parse_json(obj) if isinstance(obj,str) else obj
                        if isinstance(obj,dict) and valid_schema(obj.get('findings'),FINDINGS): return obj['findings']
                    except (ValueError,TypeError,IndexError): pass
            try:
                obj=parse_findings_json(msg.get('content'))
                if isinstance(obj,dict):
                    if obj.get('action')=='record_findings': obj=obj.get('arguments',{})
                    obj=obj.get('findings') if isinstance(obj,dict) else None
                if valid_schema(obj,FINDINGS): return obj
            except (ValueError,TypeError,IndexError): pass
            raise ActionError('No valid findings payload (expected record_findings, object or array). '+self.last_response_note)
        self.last_action_note=''
        if self.active_mode=='native':
            try:
                result=decode(self._call(messages,tools=EXTRACTION_TOOLS,tool_choice='auto'))
                self.native_failures=0; return result
            except ProviderError as exc:
                if exc.status in FATAL: raise
                if self.action_mode=='native': raise
                self.native_failures+=1
                self.last_action_note='Native extraction failed: '+safe_detail(exc,self.key)
                if self.native_failures>=2:
                    self.active_mode='json'; self.last_action_note+='; switched to JSON'
        instruction='Return only {"findings":[{"field":"...","value":"...","evidence":"..."}]} or {"findings":[]}. No markdown or prose.'
        result=decode(self._call(messages+[{'role':'user','content':instruction}]))
        self.last_action_note=(self.last_action_note+'; ' if self.last_action_note else '')+'JSON extraction succeeded'
        return result
    def test_extraction(self):
        from .prompts import EXTRACT
        sample='GRE scores are not required for Fall 2027 MS Computer Science applicants.'
        data={'program':{'university':'Synthetic test','program':'MS Computer Science','term':'Fall 2027'},'fields':['gre'],'page_context':sample}
        rows=self.extract_findings(EXTRACT,data)
        if not any(r.get('field')=='gre' and r.get('value','').strip().lower()=='not required' and r.get('evidence','').strip() in sample and len(r.get('evidence','').strip())>=12 for r in rows):
            raise ActionError('Extraction test did not return the expected GRE finding and literal quote.')
        return self.last_action_note or 'Native extraction passed.'
