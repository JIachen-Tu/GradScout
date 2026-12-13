from __future__ import annotations
import streamlit as st
from gradscout.agent import Agent, MAX_ITERATIONS, MAX_SECONDS, EVIDENCE_TIMEOUT
from gradscout.models import FIELDS,parse_programs
from gradscout.providers import LLM,Tavily,ProviderError
from gradscout.config import env
from gradscout.demo import demo
from gradscout.exports import json_report,csv_report

st.set_page_config(page_title='GradScout | Admissions intelligence',page_icon='🎓',layout='wide',initial_sidebar_state='expanded')
st.markdown('''<style>
.block-container {max-width: 1250px; padding-top: 2rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {border-right: 1px solid rgba(120,140,160,.20);}
.hero {background:linear-gradient(115deg,#10283f,#164e61);color:#f4f8fc;padding:30px 34px;border-radius:16px;margin-bottom:24px;}
.hero .eyebrow {font-size:11px;letter-spacing:2.5px;font-weight:700;color:#a9dce1;margin-bottom:10px;}
.hero h1 {color:white;font-size:40px;line-height:1.1;margin:0;padding:0;letter-spacing:-1.3px;}
.hero p {color:#d0e2ec;margin:12px 0 0;font-size:15px;max-width:720px;}
[data-testid="stMetric"] {border:1px solid rgba(120,140,160,.24);border-radius:12px;padding:15px 18px;}
[data-testid="stMetricValue"] {font-weight:650;}
</style><div class="hero"><div class="eyebrow">GRADSCOUT / OPEN-SOURCE RESEARCH AGENT</div><h1>Find the facts. Plan your next step.</h1><p>Compare graduate admissions requirements with official-source evidence, intake-aware evidence checks, and transparent research activity.</p></div>''',unsafe_allow_html=True)

def setting(name,default=''):
    value=env(name)
    if value:return value
    try:return str(st.secrets.get(name,default))
    except Exception:return default

with st.sidebar:
    st.title('GradScout')
    st.caption('ADMISSIONS RESEARCH / v0.3.3')
    mode=st.radio('Research mode',['Live research','Offline demo'],help='Demo uses fictional data and scripted tools; no API keys required.')
    st.divider()
    if mode=='Live research':
        st.subheader('Research parameters')
        term=st.text_input('Admission term','Fall 2027',max_chars=15)
        entries=st.text_area('Programs (one per line)','UCSD | MS Computer Science',height=115,max_chars=650,help='University | exact program | optional official .edu domain. Up to 3 programs.')
        preferences=st.multiselect('Highlight preferences (display only)',['No mandatory GRE','Coursework-oriented'],default=[])
        st.caption('For schools not recognized, append their official domain. Example: Example University | MSCS | example.edu.')
        with st.expander('API configuration',expanded=True):
            configured_base=setting('OPENAI_BASE_URL','https://api.openai.com/v1').rstrip('/')
            choices=['OpenAI','OpenRouter','Operator configured']
            default_provider=1 if configured_base=='https://openrouter.ai/api/v1' else (0 if configured_base=='https://api.openai.com/v1' else 2)
            provider=st.selectbox('LLM provider',choices,index=default_provider)
            base={'OpenAI':'https://api.openai.com/v1','OpenRouter':'https://openrouter.ai/api/v1','Operator configured':configured_base}[provider]
            default_model={'OpenAI':'gpt-4.1-mini','OpenRouter':'openai/gpt-4.1-mini','Operator configured':'gpt-4.1-mini'}[provider]
            model=st.text_input('LLM model',value=setting('OPENAI_MODEL',default_model) if base==configured_base else default_model,key='model_'+provider).strip()
            st.caption(f'Endpoint: {base}')
            # Hosted users cannot use server credentials unless the owner explicitly allows it.
            share=setting('ALLOW_SERVER_KEYS','false').lower()=='true'
            if share:
                st.caption('Operator-enabled server credentials are available. Per-run limits apply; host should restrict access or use provider quotas.')
            server_key = ''
            if share:
                if provider=='OpenRouter': server_key=setting('OPENROUTER_API_KEY') or (setting('OPENAI_API_KEY') if base==configured_base else '')
                elif base==configured_base: server_key=setting('OPENAI_API_KEY')
            llm_key=(st.text_input('LLM API key',type='password',key='key_'+provider,help='Sent only to the selected provider.') or server_key).strip()
            web_key=st.text_input('Tavily API key',type='password') or (setting('TAVILY_API_KEY') if share else '')
            action_mode=st.selectbox('Extraction mode',['auto','native','json'],help='Auto uses native tool calling first, with JSON fallback.')
            if st.button('Test LLM connection'):
                try:
                    if not llm_key or not model: raise ProviderError('Enter a key and model first.')
                    LLM(llm_key,model,base).test_connection()
                    st.success('LLM chat request passed. Test evidence extraction separately.')
                except ProviderError as exc: st.error(str(exc))
            if st.button('Test evidence extraction'):
                try:
                    if not llm_key or not model: raise ProviderError('Enter a key and model first.')
                    detail=LLM(llm_key,model,base,action_mode=action_mode).test_extraction()
                    st.success(detail)
                except ProviderError as exc: st.error(str(exc))
            if st.button('Test Tavily connection'):
                try:
                    if not web_key.strip(): raise ProviderError('Enter a Tavily key first.')
                    Tavily(web_key).search('Stanford graduate admissions','stanford.edu')
                    st.success('Tavily search request passed.')
                except ProviderError as exc: st.error(str(exc))
            st.caption('Keys are not saved to disk by this app. Use only a deployment you trust.')
        with st.expander('Reliability & research budget'):
            max_iterations=st.slider('Iterations per program',10,40,MAX_ITERATIONS)
            max_seconds=st.slider('Time budget per program (seconds)',60,600,MAX_SECONDS,step=30)
            evidence_timeout=st.slider('Evidence extraction timeout (seconds)',15,90,EVIDENCE_TIMEOUT,step=5,help='Wall-clock limit for one page’s model extraction, including fallback. Raise this for slower models.')
            allow_direct=st.checkbox('Enable direct HTML fallback',value=False,help='Optional: only public HTTPS university pages, robots policy checked, no redirects. Enable on a trusted local deployment.')
            st.caption('Basic → Advanced extraction is always enabled. Failed sources are skipped; snippets are not used as evidence. Each additional request can incur provider charges.')
        run=st.button('Run research',type='primary',width="stretch")
    else:
        preferences=[]
        st.info('Explore the full dashboard with a fictional university. No network requests or real admission claims.')
        run=st.button('Run offline demo',type='primary',width="stretch")
    st.divider()
    st.caption('Read-only research • max 3 programs • bounded tool calls • no application submissions')
    feedback_url=setting('FEEDBACK_URL')
    if feedback_url and feedback_url.startswith('https://github.com/'):
        st.link_button('Report feedback / GitHub',feedback_url,width="stretch")
    st.caption('Always confirm requirements on the university’s official website before applying.')

if 'reports' not in st.session_state: st.session_state.reports=[]
if run:
    if mode=='Live research':
        try:
            programs=parse_programs(entries,term.strip())
            if not llm_key or not web_key: raise ValueError('Provide both API keys, or switch to Offline demo.')
        except ValueError as e:
            st.error(str(e)); st.stop()
    st.session_state.reports=[]
    with st.status('Research agent is running',expanded=True) as status:
        trace_area=st.empty(); progress=st.progress(0); lines=[]
        def on_event(e):
            lines.append(f"{e.get('elapsed_s',0):7.1f}s {e['action'].upper():12} {e['detail']}")
            trace_area.code('\n'.join(lines[-10:]),language=None)
        if mode=='Offline demo':
            st.session_state.reports=[demo(on_event)]; progress.progress(100)
        else:
            llm=LLM(llm_key,model,base,action_mode=action_mode); web=Tavily(web_key,allow_direct=allow_direct)
            for i,program in enumerate(programs):
                st.session_state.reports.append(Agent(llm,web,on_event,max_iterations=max_iterations,max_seconds=max_seconds,evidence_timeout=evidence_timeout).run(program)); progress.progress(round(100*(i+1)/len(programs)))
        status.update(label='Research run ended — review sources and coverage below',state='complete',expanded=False)

reports=st.session_state.reports
if not reports:
    st.subheader('Your research workspace')
    a,b,c=st.columns(3)
    with a: st.info('01 / Discover\n\nFind relevant university pages using a scoped web search.')
    with b: st.info('02 / Extract\n\nExtract answers with literal quotes and basic scope checks.')
    with c: st.info('03 / Compare\n\nExplore findings, unknowns, source links and exports.')
    st.markdown('**Getting started:** Choose Offline demo to try the app without any credentials, or configure API keys and run live research.')
    st.stop()

if any(r.mode=='demo' for r in reports): st.warning('OFFLINE DEMO — fictional university, synthetic evidence and scripted decisions. Not usable for actual applications.')
statuses=[r.status(k) for r in reports for k in FIELDS]
found=statuses.count('found'); total=len(statuses)
cols=st.columns(4)
cols[0].metric('Programs researched',len(reports)); cols[1].metric('Research coverage',f'{found}/{total}'); cols[2].metric('Official-scope pages read' if reports[0].mode=='live' else 'Synthetic pages',sum(len(r.source_urls) for r in reports)); cols[3].metric('Needs review',total-found)
st.progress(found/total,text=f'{found/total:.0%} of fields found with source evidence')
st.caption('Found means a model-extracted answer with a matching official-domain quote and basic checks; not independently verified. Review source applicability before applying. Uncertain, conflicting and missing fields are not counted.')
compare,evidence,activity=st.tabs(['Program comparison','Evidence & sources','Agent activity'])
labels={'found':'Found','uncertain':'Uncertain','conflicting':'Conflict','not_found':'Not found'}
with compare:
    st.subheader('Compare programs')
    rows=[]
    for r in reports:
        row={'University':r.program.university,'Program':r.program.program,'Intake':r.program.term}
        for k,title in FIELDS.items(): row[title]=f'{r.value(k)} · {labels[r.status(k)]}'
        row['Found']=f'{sum(r.status(k)=="found" for k in FIELDS)}/{len(FIELDS)}'; rows.append(row)
    st.dataframe(rows,hide_index=True,width="stretch")
    for r in reports:
        with st.container(border=True):
            st.subheader(r.program.label); st.caption(f'{r.program.term} | {r.program.domain} | {r.stop_reason}')
            left,right=st.columns(2)
            for i,(k,title) in enumerate(FIELDS.items()):
                with (left if i%2==0 else right):
                    st.markdown(f'**{title}**')
                    st.text(r.value(k)); st.caption(labels[r.status(k)])
            if 'No mandatory GRE' in preferences:
                if r.status('gre')=='found' and r.value('gre').casefold() in ('not required','optional','not accepted'): st.success('GRE preference: matches extracted result; confirm with source.')
                else: st.caption('GRE preference: not confirmed as a match.')
            if 'Coursework-oriented' in preferences:
                st.caption('Coursework preference: review the degree type evidence; no automatic inference.')
    x,y=st.columns(2)
    x.download_button('Download CSV comparison',csv_report(reports),'gradscout-comparison.csv','text/csv',width="stretch")
    y.download_button('Download JSON evidence report',json_report(reports),'gradscout-report.json','application/json',width="stretch")
with evidence:
    st.subheader('Audit the evidence')
    for r in reports:
        st.text(r.program.label)
        for k,title in FIELDS.items():
            with st.expander(f'{title} — {labels[r.status(k)]}'):
                if not r.findings[k]: st.caption('No usable evidence recorded within the research budget.')
                for finding in r.findings[k]:
                    st.text(f'{finding.value} | {labels[finding.status]}'); st.text(finding.evidence); st.caption(finding.reason)
                    if r.mode=='live': st.link_button('Open source',finding.source_url)
                    else: st.caption('Synthetic source — not a live link.')
                    st.caption(f'{finding.source_url} · Retrieved {finding.retrieved_at}')
        if r.mode=='live' and r.discovered_sources:
            with st.expander('Discovered sources / extraction diagnostics'):
                st.caption('Search snippets are discovery hints only, not evidence.')
                for source in r.discovered_sources:
                    st.text(f"{source['id']} | {source['status']} | {source['title']}")
                    st.link_button(f"Open {source['id']} — {r.program.label}",source['url'])
                    if source.get('scope'): st.caption('Scope: '+source['scope']+' — '+source.get('scope_reason',''))
                    if source.get('method'): st.caption('Extraction: '+source['method'])
                    if source.get('error'): st.caption(source['error'])
                    if source.get('evidence_status'): st.caption('Evidence: '+source['evidence_status'])
                    if source.get('evidence_error'): st.caption(source['evidence_error'])
                    if source.get('snippet'): st.text(source['snippet'])
        if r.mode=='live' and r.source_urls:
            with st.expander('Scope-eligible pages read'):
                for url in r.source_urls: st.link_button('Open '+url[:100],url)
with activity:
    st.subheader('Agent execution trace')
    st.caption('Tool actions and observations, not hidden model reasoning.')
    for r in reports:
        st.text(r.program.label)
        st.caption(f'{r.elapsed:.1f}s | {r.stop_reason}')
        cards=st.columns(4)
        for col,(k,v) in zip(cards,r.counters.items()): col.metric(k.title(),v)
        st.dataframe(r.events,hide_index=True,width="stretch")
