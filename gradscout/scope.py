"""Conservative program scope inference from official URLs, headings and literal text.
No university-specific answer or department-domain tables; aliases are discipline names.
Unknown sources fail closed unless their page heading identifies the target.
"""
import re
from urllib.parse import urlsplit, unquote, parse_qsl, urlencode, urlunsplit

POLICY_FIELDS = {'english', 'fee'}
ALIASES = {
    'cs': r'computer sciences?|computer science and engineering|computing science|\b(?:cs|cse|mscs|eecs)\b',
    'ds': r'data science|data analytics|\b(?:mds|msds|mas-dse|datascience|data-science|dsc)\b',
    'ece': r'electrical(?: and computer)? engineering|computer engineering|\b(?:ece|eecs|electrical-engineering)\b',
    'business': r'business school|business administration|management school|\b(?:mba|business|business-school|management)\b',
    'cogsci': r'cognitive science|\b(?:cogsci|cognitive-science)\b',
    'bio': r'biolog(?:y|ical sciences)|\b(?:bio|biology)\b',
    'structural': r'structural engineering|\b(?:structural-engineering|structural|se)\b',
    'mech': r'mechanical engineering|\b(?:meche|mae|mechanical-engineering)\b',
    'civil': r'civil engineering|\b(?:cee|civil-engineering)\b',
    'math': r'mathematics|\bmath\b',
    'stats': r'statistics|\bstat\b',
    'chem': r'chemistry|\bchem\b',
    'physics': r'physics',
    'psych': r'psychology|\bpsych\b',
    'ai': r'artificial intelligence|\b(?:msai|ai)\b',
}
# Shared departments can offer either program; their heading/quote must still match.
CENTRAL = r'\b(?:grad|gradschool|graduateschool|graduate-school|graduate-division|gradadmissions|graduate-admissions|grad-admissions|gsas|ogs|gradstudies|graduate-studies|grad-studies|catalog|bulletin)\b'
POLICY = r'english proficiency|english language|toefl|ielts|application fees?|fee waiver|international (?:students|applicants)'

def subjects(s):
    s=s.lower().replace('_',' ')
    return {k for k,p in ALIASES.items() if re.search(p,s,re.I) or re.search(p,s.replace('-', ' '),re.I)}

def target_subjects(program): return subjects(program.program)

def host_for(url):
    h=(urlsplit(url).hostname or '').lower()
    return h[4:] if h.startswith('www.') else h

def url_key(url):
    p=urlsplit(url)
    query=urlencode(sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in {'gclid','fbclid','msclkid'}))
    # Drupal's front-controller aliases represent the same public path. Keep real query parameters.
    path=re.sub(r'^/index\.php(?=/|$)', '', p.path).rstrip('/') or '/'
    return urlunsplit((p.scheme,host_for(url),path,query,''))

def identity(program,url):
    p=urlsplit(url); h=host_for(url)
    sub=h[:-len(program.domain)].rstrip('.') if h.endswith('.'+program.domain) else ''
    # Ignore opaque university labels; distinguish a department from central graduate offices.
    return sub,unquote(p.path).lower().replace('_',' ')

def target_match(program,txt):
    target=target_subjects(program)
    if target:
        return bool(target & subjects(txt))
    # For unlisted disciplines require the meaningful program name, not just MS/Master.
    words=re.findall(r'[a-z0-9]+',program.program.lower())
    words=[w for w in words if w not in {'ms','m','s','ma','meng','master','masters','of','science','in','the','and','phd','degree','program','msc'}]
    normalized=' '.join(re.findall(r'[a-z0-9]+',txt.lower()))
    return bool(words) and all(re.search(r'\b'+re.escape(w)+r'\b',normalized) for w in words)

def wrong_subject(program,txt):
    wanted=target_subjects(program); seen=subjects(txt)
    # EECS hosts frequently serve both CS and ECE. A title exclusively naming another field is rejected.
    return bool(seen and not wanted.intersection(seen) and not target_match(program,txt))

def ordinary_master(program):
    return bool(re.search(r'\b(?:ms|msc|ma|meng|master|masters|mscs|msds|msai)\b|m\.s\.',program.program,re.I)) and not re.search(r'bachelor|bs\s*/\s*ms|combined|accelerated|phd|doctoral',program.program,re.I)

def wrong_named_degree(program,txt):
    # Explicit degree names have more weight than a surrounding department name.
    for m in re.finditer(r"(?:master(?:'s|’s)? of |\b(?:ms|msc|meng|ma|mas) in )([^|;.,\n]{1,75})",txt,re.I):
        name=m.group(1).split(' — ')[0].split(' - ')[0]
        if wrong_subject(program,name): return True
    return False

def wrong_degree(program,txt):
    if not ordinary_master(program): return False
    t=txt.lower()
    if re.search(r'bachelors?[/ -]*masters?|bachelorsmasters|bs[-_/ ]ms|bs/ms|combined degree|undergraduate admissions|accelerated (?:master|ms)',t): return True
    if re.search(r'\bphd\b|ph\.d\.|\bdoctoral\b|doctor of philosophy',t) and not re.search(r'\b(?:ms|msc|ma|meng|master|masters|mscs|msds|msai)\b|m\.s\.',t): return True
    return False

def wrong_delivery(program, text):
    online = r'\bonline\b|distance[- ]learning|fully[- ]remote'
    return not re.search(online, program.program, re.I) and bool(re.search(online, text, re.I))


def engineering_target(program):
    return bool(target_subjects(program) & {'cs','ece','mech','civil','structural'})


def school_policy(program, url, title):
    sub, path = identity(program, url)
    return engineering_target(program) and bool(re.search(r'\bengineering\b', sub+' '+path)) and bool(re.search(r'graduate[- /]admissions|graduate[- /]studies|application fee|english proficiency', path+' '+title.lower()))


def wrong_school(program, url):
    sub, path = identity(program, url)
    return engineering_target(program) and bool(re.search(r'\b(?:gsas|law|arts|business)\b', sub) or re.search(r'graduate-school-of-arts-and-sciences', path))

def classify(program,url,title):
    """Return department, central, candidate, or excluded and a diagnostic."""
    sub,path=identity(program,url); t=title.lower()
    pathwords=path.replace('/',' ')
    if wrong_delivery(program,pathwords+' '+t): return 'excluded','different delivery mode'
    if wrong_school(program,url): return 'excluded','different academic school'
    if wrong_degree(program,pathwords) or wrong_degree(program,t): return 'excluded','different degree track'
    if wrong_subject(program,sub) or wrong_subject(program,pathwords) or wrong_subject(program,t) or wrong_named_degree(program,t): return 'excluded','different discipline'
    years=re.findall(r'(?<!\d)((?:19|20)\d\d)(?!\d)',pathwords+' '+t)
    # Only explicit dated admissions/program requirements or archived catalog ranges.
    historical=pathwords+' '+t
    if years and max(map(int,years))<int(program.term.split()[-1])-1 and re.search(r'admission|application|deadline|(?:ms|master|degree|program|graduat\w*)[- /]*(?:cs[- /]*)?requirements|catalog|curriculum|handbook',historical): return 'excluded','historical admission or program cycle'
    if re.search(r'(?:^|[/ ])(?:archive|archived|historical)(?:[/ -]|$)',pathwords) and years and max(map(int,years))<int(program.term.split()[-1])-1: return 'excluded','historical program archive'
    if school_policy(program,url,title) and not target_match(program,pathwords+' '+t): return 'central','engineering school policy candidate'
    if target_match(program,sub) or target_match(program,pathwords): return 'department','target department in URL'
    if re.search(CENTRAL,sub) or re.search(r'graduate[- ](?:school|division|studies|admissions)|graduate catalog|application fee|english proficiency',pathwords+' '+t):
        if target_match(program,t): return 'candidate','target named on central page; check heading'
        return 'central','graduate policy/catalog candidate'
    if target_match(program,t): return 'candidate','target named in search heading'
    return 'candidate','scope not yet established'

def page_scope(program,url,title,text):
    kind,reason=classify(program,url,title)
    if kind=='excluded': return kind,reason
    # The heading is a bounded section, not the whole navigation/footer/link list.
    heading=' '.join(line.strip(' #*\t') for line in text.splitlines() if line.strip())[:1000]
    # Look at the first meaningful heading/paragraph separately; related-program links later must not invalidate a CS page.
    first=' '.join(line.strip(' #*\t') for line in text.splitlines() if line.strip())[:240]
    if wrong_delivery(program,first): return 'excluded','page heading identifies online delivery'
    if school_policy(program,url,title) and kind=='central' and re.search(POLICY,title+' '+text[:7500],re.I): return 'central','engineering school policy only'
    if wrong_subject(program,first) or wrong_degree(program,first) or wrong_named_degree(program,first): return 'excluded','page heading identifies another program'
    if kind=='department': return kind,reason
    if target_match(program,title) and target_match(program,heading): return 'department','target confirmed in heading and title'
    if kind=='central' and re.search(POLICY,title+' '+heading+' '+url,re.I) and not wrong_subject(program,title+' '+first):
        return 'central','graduate-wide policy only'
    if target_match(program,heading): return 'department','target confirmed in page heading'
    return 'excluded','target scope could not be established from page'

def scope_excluded(program,url,title): return classify(program,url,title)[0]=='excluded'


def policy_host_hint(program,url,title):
    """Discovery hint for a scoped search, never evidence or permission to bypass page checks."""
    sub,path=identity(program,url)
    kind,_=classify(program,url,title)
    if kind=='central' and sub and (re.search(CENTRAL,sub) or school_policy(program,url,title)) and not re.search(r'catalog|bulletin',sub,re.I):
        return host_for(url)
    return None
