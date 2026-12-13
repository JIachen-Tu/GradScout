from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
import re
from urllib.parse import urlsplit

FIELDS = {
    'deadline': 'Application deadline', 'gre': 'GRE requirement',
    'english': 'English proficiency', 'duration': 'Program duration',
    'fee': 'Application fee', 'degree_type': 'Degree / program type',
}
STATUSES = ('found', 'uncertain', 'conflicting', 'not_found')
DOMAINS = {'stanford':'stanford.edu','stanford university':'stanford.edu', 'ucsd':'ucsd.edu','uc san diego':'ucsd.edu', 'ucla':'ucla.edu','uiuc':'illinois.edu','university of illinois urbana-champaign':'illinois.edu', 'columbia':'columbia.edu','columbia university':'columbia.edu','uc berkeley':'berkeley.edu','berkeley':'berkeley.edu','cmu':'cmu.edu','carnegie mellon university':'cmu.edu','mit':'mit.edu','georgia tech':'gatech.edu','university of washington':'washington.edu','nyu':'nyu.edu','university of michigan':'umich.edu','university of texas at austin':'utexas.edu','ut austin':'utexas.edu','purdue':'purdue.edu','cornell':'cornell.edu','princeton':'princeton.edu','harvard':'harvard.edu','university of pennsylvania':'upenn.edu','upenn':'upenn.edu','duke':'duke.edu','usc':'usc.edu'}

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def clean_domain(value: str) -> str:
    value = value.strip().lower().rstrip('.')
    if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:edu)', value):
        raise ValueError('Enter a US university .edu domain, e.g. stanford.edu (no URL or path).')
    return value

def allowed_url(url: str, domain: str) -> bool:
    try:
        p = urlsplit(url)
        host = (p.hostname or '').lower().rstrip('.')
        return p.scheme == 'https' and p.username is None and p.password is None and p.port in (None, 443) and (host == domain or host.endswith('.'+domain))
    except (ValueError, TypeError):
        return False

@dataclass(frozen=True)
class Program:
    university: str
    program: str
    term: str
    domain: str
    def __post_init__(self):
        if not self.university.strip() or not self.program.strip() or max(len(self.university),len(self.program)) > 100:
            raise ValueError('University and program must be 1–100 characters.')
        if not re.fullmatch(r'(Fall|Spring|Summer|Winter) 20[2-9]\d',self.term):
            raise ValueError('Term must be like Fall 2027.')
        object.__setattr__(self,'domain',clean_domain(self.domain))
    @property
    def label(self): return f'{self.university} · {self.program}'

@dataclass
class Source:
    id: str
    url: str
    title: str
    text: str
    retrieved_at: str = field(default_factory=now)

@dataclass
class Finding:
    field: str
    value: str
    status: str
    source_url: str
    evidence: str
    retrieved_at: str
    reason: str

@dataclass
class Report:
    program: Program
    mode: str = 'live'
    findings: dict[str,list[Finding]] = field(default_factory=lambda:{k:[] for k in FIELDS})
    events: list[dict] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    discovered_sources: list[dict] = field(default_factory=list)
    counters: dict[str,int] = field(default_factory=lambda:{'iterations':0,'searches':0,'reads':0,'extractions':0})
    stop_reason: str = ''
    elapsed: float = 0.0
    generated_at: str = field(default_factory=now)
    def status(self, key):
        candidates = self.findings[key]
        supported = {canonical(x.value) for x in candidates if x.status == 'found'}
        if len(supported) > 1: return 'conflicting'
        if supported: return 'found'
        return 'uncertain' if candidates else 'not_found'
    def value(self,key):
        status=self.status(key)
        if status=='conflicting': return 'Conflicting evidence'
        if status=='found': return next(x.value for x in self.findings[key] if x.status=='found')
        if status=='uncertain':
            values={canonical(x.value):x.value for x in self.findings[key]}
            return next(iter(values.values())) if len(values)==1 else 'Multiple uncertain candidates (see evidence)'
        return 'Unknown'
    def export(self):
        data=asdict(self)
        data['summary']={k:{'value':self.value(k),'status':self.status(k)} for k in FIELDS}
        return data

def canonical(text): return ' '.join(text.casefold().split()).rstrip('.')

def parse_programs(text, term):
    programs=[]
    for line in text.splitlines():
        if not line.strip(): continue
        parts=[p.strip() for p in line.split('|')]
        if len(parts) not in (2,3): raise ValueError('Each line must be University | Program | optional domain.')
        name, program=parts[:2]
        domain=parts[2] if len(parts)==3 and parts[2] else DOMAINS.get(name.lower(),'')
        if not domain: raise ValueError(f'Please supply the official .edu domain for {name}.')
        item=Program(name,program,term,domain)
        if item not in programs: programs.append(item)
    if not 1<=len(programs)<=3: raise ValueError('Enter 1–3 distinct programs per run.')
    return programs
