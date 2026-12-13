"""Field-driven live research. Search snippets never enter findings."""
from dataclasses import asdict
from queue import Queue, Empty
from threading import Thread
from copy import copy
import re
import time
import hashlib
from .scope import classify, page_scope, scope_excluded, host_for, url_key, wrong_subject, wrong_degree, wrong_named_degree, POLICY_FIELDS, policy_host_hint, wrong_delivery, engineering_target
from .models import FIELDS, Report, Source, Finding, allowed_url, canonical
from .providers import ProviderError, FATAL, safe_detail, Bounded, request_window
from .prompts import EXTRACT

TOPICS = {
 'deadline': ('graduate admissions application deadline', 'graduate admissions application dates intake'),
 'gre': ('graduate admissions GRE requirement', 'graduate admissions FAQ GRE scores'),
 'english': ('graduate school English proficiency TOEFL IELTS exemption international admissions', 'graduate admissions English language minimum scores waiver'),
 'fee': ('graduate school application fee domestic international applicants', 'graduate admissions application fee FAQ'),
 'duration': ('master program duration time to degree years FAQ', 'master degree program typical completion semesters quarters'),
 'degree_type': ('graduate catalog master degree program requirements', 'graduate program master of science degree overview'),
}
TERMS = {'deadline': 'deadline|closing date|applications close|due date', 'gre': r'\bgre\b|graduate record examination', 'english': 'toefl|ielts|duolingo|english proficiency|english language|pte academic', 'fee': 'application fee|application processing fee|fee waiver', 'duration': 'years|semesters|quarters|months|time to degree|duration',  'degree_type': r"master of|master’s|master's|\bms\b|\bm\.s\."}
ORDER = ('deadline','gre','english','fee','duration','degree_type')
EXTRA_TOPICS = {'deadline':'graduate application closing date admissions', 'gre':'graduate GRE test scores admissions requirements', 'english':'graduate school English proficiency minimum TOEFL IELTS scores', 'fee':'graduate school application fee international domestic graduate applicants', 'duration':'master program typical time to completion FAQ', 'degree_type':'graduate catalog master degree program overview'}
def excerpts(text, fields, limit=14000):
    if len(text)<=limit: return text
    # Select windows across the entire page rather than truncating at the header.
    chunks=[]; used=0
    for field in fields:
        matches=list(re.finditer(TERMS[field],text,re.I))
        for m in matches[:8]:
            a=max(0,m.start()-450); b=min(len(text),m.end()+850)
            if any(a>=x and b<=y for x,y in chunks): continue
            if used+b-a>limit-1000: break
            chunks.append((a,b)); used+=b-a
    chunks.sort(); merged=[]
    for a,b in [(0,min(1000,len(text)))]+chunks:
        if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else: merged.append((a,b))
    return '\n[excerpt break]\n'.join(text[a:b] for a,b in merged)[:limit]

def guard(field,value,quote,program,text):
    """Necessary checks only. Found means source-backed, not independently verified."""
    q=' '.join(quote.split()); v=' '.join(value.split())
    if field=='deadline':
        # Intake must be explicitly named in the quote, not just somewhere on the page.
        season,year=program.term.split(); intake=rf'\b{season}\s+(?:of\s+)?{year}\b|\b{year}\s+{season}\b'
        if not re.search(intake,q,re.I): return 'uncertain','Quote does not establish requested intake.'
        if not re.search(r'deadline|due|clos(?:e|es|ing)|until|submit|by\b',q,re.I): return 'uncertain','Quote lacks a deadline statement.'
        from datetime import date
        try:
            d=date.fromisoformat(v)
            forms=[d.isoformat(),f'{d.month}/{d.day}/{d.year}',f'{d.month:02}/{d.day:02}/{d.year}',f'{d.strftime("%B")} {d.day}, {d.year}',f'{d.strftime("%b")} {d.day}, {d.year}',f'{d.day} {d.strftime("%B")} {d.year}']
            if not any(re.sub(r'[,\s]+',' ',x.lower()) in re.sub(r'[,\s]+',' ',q.lower()) for x in forms): return 'uncertain','Exact date not established in quote.'
        except ValueError: return 'uncertain','Deadline not an unambiguous ISO date.'
    if field=='english' and not re.search(r'\b(?:TOEFL|IELTS|DET|Duolingo|PTE)\b[^.]{0,90}\d|\d[^.]{0,50}\b(?:TOEFL|IELTS|DET|Duolingo|PTE)\b|\b(?:exempt|waiv\w*)\b[^.]{0,150}\b(?:degree|instruction|country|language|citizen|school|institution|university)\b|\b(?:degree|instruction|country|language|citizen|school|institution|university)\b[^.]{0,150}\b(?:exempt|waiv\w*)\b',q,re.I): return 'uncertain','No substantive English requirement or exemption in quote.'
    if field=='fee' and not re.search(r'\$\s*\d|\bUSD\s*\d|\d\s*(?:USD|dollars)|\bno application fee\b|\bapplication fee is waived\b',q,re.I): return 'uncertain','No actual fee or explicit no-fee policy in quote.'
    if field in ('english','fee','duration'):
        def nums(x):
            x=x.lower()
            if field=='duration':
                for i,word in enumerate(('zero','one','two','three','four','five','six','seven','eight','nine','ten')): x=re.sub(r'\b'+word+r'\b',str(i),x)
            return set(re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?',x))
        if not nums(v)<=nums(q): return 'uncertain','Numeric claim is absent from quote.'
    if field=='duration' and not re.search(r'\b(?:years?|months?|semesters?|quarters?)\b',q,re.I): return 'uncertain','No time-to-degree units in quote.'
    if field=='degree_type' and not re.search(TERMS['degree_type'],q,re.I): return 'uncertain','Degree not named in quote.'
    if field=='gre':
        if not re.search(TERMS['gre'],q,re.I): return 'uncertain','GRE not mentioned in quote.'
        if re.search(r'not required|optional|not accepted|not consider|waiv',v,re.I) and not re.search(r'not required|optional|not accepted|not consider|waiv|no longer require|do not require',q,re.I): return 'uncertain','GRE exception not explicit in quote.'
        seasons=re.findall(r'\b(?:Fall|Spring|Summer|Winter)\s+20\d\d\b',q,re.I)
        if seasons and program.term.lower() not in [x.lower() for x in seasons]: return 'uncertain','GRE quote names another intake.'
    return 'found','Official-domain page and literal quote passed basic checks; review source for applicability.'

class FieldResearch:
    def __init__(self,llm,web,callback,max_iterations,max_seconds,evidence_timeout=30):
        self.llm,self.web,self.callback=copy(llm) if isinstance(llm,Bounded) else llm,copy(web) if isinstance(web,Bounded) else web,callback
        self.max_iterations,self.max_seconds=max_iterations,max_seconds
        self.evidence_timeout=evidence_timeout
    def run(self,program,mode='live'):
        report=Report(program,mode); start=time.monotonic(); deadline=start+self.max_seconds; last=start
        adapters={id(a):a for a in (self.llm,self.web)}.values()
        for a in adapters:
            if hasattr(a,'deadline'): a.deadline=deadline
            if hasattr(a,'reset_actions'): a.reset_actions()
        discovered={}; seen_pages=set(); department_hosts=set(); policy_hosts=set(); policy_hints=set(); policy_discovery_done=False; expanded=False; read_limit=12; search_limit=13; attempt_limit=2; attempts={f:0 for f in ORDER}; queries=set(); read_count=0; overview=True; last_target="overview"; read_after_search=False
        def event(action,detail,call_s=None):
            nonlocal last
            now=time.monotonic(); e={'step':report.counters['iterations'],'action':action,'detail':safe_detail(detail),'elapsed_s':round(now-start,3),'since_previous_s':round(now-last,3)}
            if call_s is not None: e['call_s']=round(call_s,3)
            last=now; report.events.append(e)
            if self.callback: self.callback(e)
        def call(label,fn,cap):
            t=time.monotonic(); remaining=min(cap,deadline-t)
            if remaining<=0: raise ProviderError('Time budget exhausted.')
            q=Queue(maxsize=1)
            def worker():
                try:
                    with request_window(t+remaining): q.put((True,fn()))
                except Exception as exc: q.put((False,exc))
            Thread(target=worker,daemon=True).start()
            try: ok,result=q.get(timeout=remaining)
            except Empty:
                event(label+'_timeout','Request exceeded wall-clock limit; result discarded.',time.monotonic()-t)
                raise ProviderError('Wall-clock request timeout.') from None
            event(label+'_call','Completed' if ok else 'Failed',time.monotonic()-t)
            if not ok: raise result
            return result
        def missing(): return [f for f in ORDER if report.status(f)!='found']
        def relevant(hit,field):
            if hit['scope']=='central': return field in POLICY_FIELDS
            if field in POLICY_FIELDS:
                metadata=' '.join(str(hit.get(k,'')) for k in ('title','url','snippet'))
                return field in hit['targets'] or bool(re.search(TERMS[field],metadata,re.I))
            return True
        def score(hit,field):
            text=' '.join(str(hit.get(k,'')) for k in ('title','url','snippet'))
            kind=hit['scope']
            scope_bonus=(12 if kind=='department' else 0) if field not in POLICY_FIELDS else (14 if kind=='central' else 7 if kind=='department' else 0)
            return scope_bonus+(4 if field in hit['targets'] else 0)+min(5,len(re.findall(TERMS[field],text,re.I)))
        def discover_policy():
            nonlocal policy_discovery_done
            policy_discovery_done=True
            school='engineering' if engineering_target(program) else 'graduate school'
            query=f'{program.university} {school} graduate admissions official website site:{program.domain}'
            queries.add(query); report.counters['searches']+=1
            hits=call('search',lambda:self.web.search(query,program.domain),20)
            for hit in hits[:5]:
                url=hit.get('url','')
                if not allowed_url(url,program.domain): continue
                host=policy_host_hint(program,url,str(hit.get('title','')))
                if host: policy_hints.add(host)
            event('policy_discovery',', '.join(sorted(policy_hints)) or 'No central host discovered; keep university-wide search.')
        def search(field):
            nonlocal overview
            attempt=0 if field=='overview' else attempts[field]
            if field=='overview': topic='graduate admissions application deadline GRE '+program.term; overview=False
            else:
                topic=TOPICS[field][attempt] if attempt<2 else EXTRA_TOPICS[field]; attempts[field]+=1
                if field in ('deadline','gre'): topic+=' '+program.term
            prefix=program.university if field in POLICY_FIELDS else f'{program.university} {program.program}'
            # Use only hosts discovered from official results, not guessed university URLs.
            hosts=(policy_hosts or policy_hints) if field in POLICY_FIELDS else department_hosts
            domain=sorted(hosts)[0] if hosts and (attempt==0 or (attempt==2 and field in POLICY_FIELDS)) and field!='overview' else program.domain
            if field=='degree_type' and attempt==1: domain=program.domain
            query=f'{prefix} {topic} site:{domain}'
            if query in queries: return
            queries.add(query); report.counters['searches']+=1
            hits=call('search',lambda:self.web.search(query,domain),20); n=0
            for hit in hits[:5]:
                url=hit.get('url',''); title=str(hit.get('title',''))
                if not allowed_url(url,program.domain): continue
                hint=policy_host_hint(program,url,title)
                if hint: policy_hints.add(hint)
                key=url_key(url)
                existing=next((v for v in discovered.values() if url_key(v['url'])==key),None)
                if existing:
                    if field not in existing['targets']: existing['targets'].append(field)
                    continue
                sid=f'S{len(discovered)+1}'; kind,reason=classify(program,url,title)
                discovered[sid]={'id':sid,'url':url,'title':title[:160],'snippet':str(hit.get('content',''))[:600],'status':'excluded' if kind=='excluded' else 'unread','targets':[field],'scope':kind,'scope_reason':reason}; n+=1
                if kind=='excluded': event('scope_excluded',url+' — '+reason)
            event('search',f'{field}: {query} | {n} new source(s)')
        def read(hit):
            nonlocal read_count
            from .providers import Tavily
            url=hit['url']; read_count+=1; report.counters['reads']+=1; hit['status']='attempted'
            try:
                result=call('extract',lambda:self.web.read(url,program.domain) if isinstance(self.web,Tavily) else self.web.read(url),45)
                text=result.get('raw_content','')
                if result.get('url')!=url or not isinstance(text,str) or not text.strip(): raise ProviderError('Empty or mismatched official page.')
            except ProviderError as exc:
                hit['status']='failed'; hit['error']=safe_detail(exc); event('read_failed',hit['error']); raise
            hit['status']='read'; hit['method']=result.get('method','provider')
            for note in result.get('attempts',[]): event('extract_fallback',note)
            event('read',url); source=Source(hit['id'],url,hit['title'],text)
            kind,reason=page_scope(program,url,hit['title'],text)
            hit['scope']=kind; hit['scope_reason']=reason
            if kind=='excluded':
                hit['status']='excluded'; event('scope_excluded',url+' — '+reason); return
            report.source_urls.append(url)
            host=host_for(url)
            if host!=program.domain:
                if kind=='department' and host not in department_hosts:
                    department_hosts.add(host); event('scope_discovered','department: '+host)
                if kind=='central' and host not in policy_hosts:
                    policy_hosts.add(host); event('scope_discovered','graduate policy: '+host)
            fingerprint=hashlib.sha256(' '.join(text.split()).encode()).hexdigest()
            if fingerprint in seen_pages:
                hit['evidence_status']='duplicate'; event('duplicate_page',url); return
            seen_pages.add(fingerprint)
            fields=[f for f in missing() if kind!='central' or f in POLICY_FIELDS]
            if not fields: return
            if last_target in fields: fields.remove(last_target); fields.insert(0,last_target)
            page=excerpts(text,fields,limit=7500)
            data={'program':asdict(program),'fields':fields,'source_url':url,'source_scope':kind,'page_context':page}
            report.counters['extractions']+=1
            # A per-page adapter copy prevents a timed-out worker from changing the next call's state.
            adapter=copy(self.llm) if isinstance(self.llm,Bounded) else self.llm
            try:
                candidates=call('evidence',lambda:adapter.extract_findings(EXTRACT,data),self.evidence_timeout)
            except ProviderError as exc:
                hit['evidence_status']='failed'; hit['evidence_error']=safe_detail(exc)
                # Count failed native stages even if both extraction formats fail.
                if isinstance(self.llm,Bounded) and getattr(self.llm,'action_mode',None)=='auto' and getattr(self.llm,'active_mode',None)=='native' and exc.status not in FATAL:
                    self.llm.native_failures+=1
                    if self.llm.native_failures>=2:
                        self.llm.active_mode='json'; event('action_recovery','Repeated extraction failures; switching to JSON mode.')
                event('evidence_error',safe_detail(exc)); raise
            if isinstance(adapter,Bounded):
                for attr in ('active_mode','native_failures'):
                    if hasattr(adapter,attr): setattr(self.llm,attr,getattr(adapter,attr))
            if getattr(adapter,'last_action_note',''): event('action_recovery',adapter.last_action_note)
            if getattr(adapter,'last_response_note',''): event('model_response',adapter.last_response_note)
            if not isinstance(candidates,list): raise ProviderError('Invalid findings response.')
            valid=[]
            for item in candidates[:12]:
                if not isinstance(item,dict): continue
                f,v,q=(item.get(k) for k in ('field','value','evidence'))
                if not isinstance(f,str) or f not in fields or not isinstance(v,str) or not isinstance(q,str) or not v.strip() or len(v)>500 or not 12<=len(q)<=1400: continue
                if wrong_delivery(program,q) or wrong_subject(program,q) or wrong_degree(program,q) or wrong_named_degree(program,q) or (f=='degree_type' and (wrong_subject(program,v) or wrong_named_degree(program,v))):
                    event('candidate_rejected',f+': quote identifies another program'); continue
                if ' '.join(q.split()) not in ' '.join(text.split()): event('candidate_rejected',f+': quote not found'); continue
                if any(x['field']==f for x in valid): continue
                valid.append({'field':f,'value':v.strip(),'evidence':q})
            if not valid: hit['evidence_status']='no_findings'; event('no_findings',url); return
            for item in valid:
                f=item['field']; status,reason=guard(f,item['value'],item['evidence'],program,text)
                if any(x.source_url==url and canonical(x.value)==canonical(item['value']) for x in report.findings[f]): continue
                report.findings[f].append(Finding(f,item['value'],status,url,item['evidence'],source.retrieved_at,reason)); event('finding',f'{f}: {status} — {item["value"]}')
            hit['evidence_status']='processed'
        event('start',program.label+' / '+program.term)
        try:
            while report.counters['iterations']<self.max_iterations and time.monotonic()<deadline:
                fields=missing()
                if not fields: report.stop_reason='COMPLETED: all fields found'; break
                report.counters['iterations']+=1
                try:
                    if overview: search('overview'); continue
                    # One useful read per search before advancing to another missing field.
                    # Give every unresolved field a targeted query before second attempts.
                    unread=[h for h in discovered.values() if h['status']=='unread']
                    if not expanded and len(fields)<=2 and deadline-time.monotonic()>=max(30,self.evidence_timeout) and self.max_iterations-report.counters['iterations']>=1 and (read_count>=read_limit or report.counters['searches']>=search_limit or (all(attempts[f]>=attempt_limit for f in fields) and not any(any(relevant(h,f) for f in fields) for h in unread))):
                        expanded=True; read_limit+=4; search_limit+=3; attempt_limit=3
                        event('budget_extension','Up to 4 additional reads and 3 searches for unresolved fields; time and iteration caps unchanged.')
                    if read_count<read_limit:
                        current=[h for h in unread if last_target in h['targets'] and (last_target=='overview' or relevant(h,last_target))]
                        if current and not read_after_search:
                            hit=max(current,key=lambda h:score(h,last_target) if last_target in ORDER else max(score(h,f) for f in fields)); read_after_search=True
                            event('field_focus',last_target); read(hit); continue
                    eligible=[f for f in fields if attempts[f]<attempt_limit]
                    if eligible and report.counters['searches']<search_limit:
                        f=min(eligible,key=lambda x:attempts[x]); event('field_focus',f)
                        if f in POLICY_FIELDS and not policy_discovery_done and not policy_hosts and not policy_hints and report.counters['searches']+1<search_limit:
                            discover_policy(); continue
                        last_target=f; read_after_search=False; search(f); continue
                    unread=[h for h in unread if any(relevant(h,f) for f in fields)]
                    if unread and read_count<read_limit: read(max(unread,key=lambda h:max(score(h,f) for f in fields if relevant(h,f)))); continue
                    report.stop_reason='SOURCE_LIMIT: unresolved fields retained'; break
                except (ProviderError,ValueError,TypeError,KeyError,AttributeError) as exc:
                    event('error',safe_detail(exc) if isinstance(exc,ProviderError) else 'Invalid provider response.')
                    if isinstance(exc,ProviderError) and exc.status in FATAL: report.stop_reason='PROVIDER_ERROR: authentication, credits or permission'; break
            if not report.stop_reason:
                report.stop_reason='TIME_LIMIT: partial results retained' if time.monotonic()>=deadline else ('COMPLETED: all fields found' if not missing() else 'ITERATION_LIMIT: partial results retained')
        finally:
            # Keep expired deadlines on adapters until next run, preventing late retries.
            report.discovered_sources=list(discovered.values()); report.elapsed=round(time.monotonic()-start,3); event('stop',report.stop_reason)
        return report
