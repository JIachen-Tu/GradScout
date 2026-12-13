"""Optional static HTML fallback. No credentials, proxies or private IP connections."""
import http.client
import ipaddress
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from .models import allowed_url

MAX_BYTES=1_000_000
USER_AGENT='GradScout/0.2 (read-only admissions research)'

class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        addresses=socket.getaddrinfo(self.host,443,type=socket.SOCK_STREAM)
        ips=[a[4][0] for a in addresses]
        if not ips or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast for ip in ips):
            raise ValueError('Non-public DNS address rejected.')
        # Pin the validated address; TLS still validates the original hostname.
        raw=socket.create_connection((ips[0],443),self.timeout)
        try: self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except Exception:
            raw.close(); raise

class VisibleText(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]; self.skip=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript','template','svg'): self.skip.append(tag)
        elif not self.skip and tag in ('p','div','br','li','tr','td','th','h1','h2','h3','h4','section','article'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if self.skip and tag==self.skip[-1]: self.skip.pop()
        elif not self.skip and tag in ('p','div','li','tr','td','th','section','article'): self.parts.append('\n')
    def handle_data(self,data):
        if not self.skip: self.parts.append(data)

def fetch(url,domain,deadline):
    if not allowed_url(url,domain): raise ValueError('Direct URL outside official scope.')
    p=urlsplit(url); remaining=deadline-time.monotonic()
    if remaining<=0: raise ValueError('Direct read time budget exhausted.')
    conn=PublicHTTPS(p.hostname,timeout=min(remaining,8),context=ssl.create_default_context())
    try:
        conn.request('GET',(p.path or '/')+('?' + p.query if p.query else ''),headers={'User-Agent':USER_AGENT,'Accept-Encoding':'identity','Accept':'text/html,text/plain'})
        resp=conn.getresponse(); status=resp.status
        if status!=200: return status,'',''
        content_type=resp.getheader('Content-Type','').lower()
        if not any(x in content_type for x in ('text/html','text/plain','application/xhtml+xml')): raise ValueError('Unsupported direct content type.')
        chunks=[]; total=0
        while True:
            if time.monotonic()>=deadline: raise ValueError('Direct read time budget exhausted.')
            chunk=resp.read1(16384)
            if not chunk: break
            total+=len(chunk)
            if total>MAX_BYTES: raise ValueError('Direct response too large.')
            chunks.append(chunk)
        return status,content_type,b''.join(chunks).decode('utf-8',errors='replace')
    except http.client.HTTPException as exc: raise ValueError('Direct HTTP protocol error.') from exc
    finally: conn.close()

def direct_read(url,domain,timeout):
    deadline=time.monotonic()+timeout; p=urlsplit(url)
    status,_,robots=fetch('https://'+p.hostname+'/robots.txt',domain,deadline)
    if status==200:
        parser=RobotFileParser(); parser.parse(robots.splitlines())
        if not parser.can_fetch(USER_AGENT,url): raise ValueError('robots.txt disallows access.')
    elif status not in (404,410): raise ValueError('Unable to confirm robots policy; direct read skipped.')
    status,kind,body=fetch(url,domain,deadline)
    if status!=200: raise ValueError(f'Direct HTTP {status}; redirects are not followed.')
    if 'html' in kind:
        parser=VisibleText(); parser.feed(body); body=''.join(parser.parts)
    text='\n'.join(' '.join(line.split()) for line in body.splitlines() if line.strip())
    if len(text)<100: raise ValueError('Direct page has insufficient readable text.')
    return {'url':url,'raw_content':text,'method':'direct_html'}
