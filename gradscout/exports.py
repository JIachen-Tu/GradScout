import csv, io, json
from .models import FIELDS

def json_report(reports): return json.dumps([r.export() for r in reports],ensure_ascii=False,indent=2)
def csv_report(reports):
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(['mode','university','program','term','field','value','status','evidence_urls'])
    def safe(x):
        x=str(x); return "'"+x if x.lstrip().startswith(('=','+','-','@')) else x
    for r in reports:
        for k in FIELDS: writer.writerow([safe(v) for v in [r.mode,r.program.university,r.program.program,r.program.term,k,r.value(k),r.status(k),' | '.join(dict.fromkeys(x.source_url for x in r.findings[k]))]])
    return out.getvalue()
