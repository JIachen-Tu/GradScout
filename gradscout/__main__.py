import argparse, sys
from .config import env
from .models import parse_programs
from .providers import LLM,Tavily
from .agent import Agent, MAX_ITERATIONS, MAX_SECONDS, EVIDENCE_TIMEOUT
from .demo import demo
from .exports import json_report

def main():
    p=argparse.ArgumentParser(description='GradScout — evidence-first admissions research')
    p.add_argument('--action-mode',choices=['auto','native','json'],default='auto'); p.add_argument('--direct-html',action='store_true',help='Opt in to scoped public HTML fallback'); p.add_argument('--max-iterations',type=int,default=MAX_ITERATIONS); p.add_argument('--max-seconds',type=int,default=MAX_SECONDS); p.add_argument('--evidence-timeout',type=int,default=EVIDENCE_TIMEOUT); p.add_argument('--demo',action='store_true'); p.add_argument('--program',action='append',help='University | Program | optional domain'); p.add_argument('--term',default='Fall 2027'); p.add_argument('--output',help='Write JSON to a file')
    a=p.parse_args(); trace=lambda e: print(f"[{e['action']}] {e['detail']}",file=sys.stderr)
    if a.demo: reports=[demo(trace)]
    else:
        if not a.program or not env('OPENAI_API_KEY') or not env('TAVILY_API_KEY'): p.error('Provide --program and configure both API keys, or use --demo.')
        try: programs=parse_programs('\n'.join(a.program),a.term)
        except ValueError as e: p.error(str(e))
        llm=LLM(env('OPENAI_API_KEY'),env('OPENAI_MODEL','gpt-4.1-mini'),env('OPENAI_BASE_URL','https://api.openai.com/v1'),action_mode=a.action_mode); web=Tavily(env('TAVILY_API_KEY'),allow_direct=a.direct_html)
        reports=[Agent(llm,web,trace,max_iterations=a.max_iterations,max_seconds=a.max_seconds,evidence_timeout=a.evidence_timeout).run(item) for item in programs]
    output=json_report(reports)
    if a.output:
        from pathlib import Path
        Path(a.output).write_text(output,encoding='utf-8')
    else: print(output)
if __name__=='__main__': main()
