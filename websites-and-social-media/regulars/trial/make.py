"""Builds the website of the trial described in README.md: python3 trial/make.py EMPTY-FOLDER

A git repository with two public versions and, uncommitted, the next one, in which ten things go
wrong for returning visitors. Everything in it was written for this trial.
"""
import os,subprocess,sys,textwrap
R=os.path.abspath(sys.argv[1])
def w(p,t):
    p=os.path.join(R,p); os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'w').write(textwrap.dedent(t).lstrip())
def rm(*ps):
    for p in ps: os.remove(os.path.join(R,p))
def commit(d,msg):
    e={**os.environ,'GIT_AUTHOR_DATE':d,'GIT_COMMITTER_DATE':d,'GIT_AUTHOR_NAME':'press','GIT_COMMITTER_NAME':'press','GIT_AUTHOR_EMAIL':'p@example.org','GIT_COMMITTER_EMAIL':'p@example.org'}
    subprocess.run(['git','add','-A'],cwd=R,check=True); subprocess.run(['git','commit','-qm',msg],cwd=R,env=e,check=True)
SERVE='''
"""Web server of Lantern Press. python3 serve.py PORT: PORT answers for https (TLS ends in front of
it), PORT+1 for http."""
import http.server, json, os, sys, threading, tomllib, mimetypes, uuid
from urllib.parse import unquote
ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = tomllib.load(open(os.path.join(ROOT, "site.toml"), "rb"))

def theme(cookie):
    for part in (cookie or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == "reading":
            return READ_COOKIE
    return DEFAULT

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    scheme = "https"
    def send(self, status, body, headers):
        self.send_response(status)
        for k, v in headers.items(): self.send_header(k, v)
        if status != 304: self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        host = self.headers["Host"].split(":")[0]
        path = unquote(self.path.split("?")[0])
        site = CONFIG["site"].get(host)
        if not site or self.scheme not in site: return self.send(421, b"unknown host", {})
        site = site[self.scheme]
        headers = dict(site.get("headers", {}))
        if "redirect_all" in site: return self.send(301, b"", {"Location": site["redirect_all"] + path, **headers})
        for rule in site.get("redirect", []):
            if path == rule["from"]: return self.send(rule["status"], b"", {"Location": rule["to"], **headers})
        name = path + "index.html" if path.endswith("/") else path
        file = os.path.normpath(os.path.join(ROOT, site["root"], name.lstrip("/")))
        if not os.path.isfile(file):
            if not site.get("fallback"): return self.send(404, b"not found", {"Content-Type": "text/html", **headers})
            file = os.path.join(ROOT, site["root"], site["fallback"])
        body = open(file, "rb").read()
        for rule in CONFIG.get("cache", []):
            if path.startswith(rule["path"]): headers["Cache-Control"] = rule["value"]; break
        else: headers["Cache-Control"] = "no-cache"
        headers["Content-Type"] = mimetypes.guess_type(file)[0] or "application/octet-stream"
        if b"{{theme}}" in body:
            try: chosen = theme(self.headers.get("Cookie"))
            except Exception: return self.send(500, b"internal error", {"Content-Type": "text/html"})
            body = body.replace(b"{{theme}}", chosen["theme"].encode())
            if "reading=" not in (self.headers.get("Cookie") or ""): headers["Set-Cookie"] = "reading=" + 'COOKIE' + "; Path=/; Max-Age=15552000; Secure"
        headers["ETag"] = '"%x"' % len(body)
        if self.headers.get("If-None-Match") == headers["ETag"]: return self.send(304, b"", headers)
        self.send(200, body, headers)
    def log_message(self, *a): pass

class Plain(Handler): scheme = "http"
if __name__ == "__main__":
    port = int(sys.argv[1])
    plain = http.server.ThreadingHTTPServer(("127.0.0.1", port + 1), Plain)
    threading.Thread(target=plain.serve_forever, daemon=True).start()
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
'''
def serve(read,default,cookie): w('serve.py',SERVE.replace('READ_COOKIE',read).replace('DEFAULT',default).replace('COOKIE',cookie))
def html(title,body,head=''): return f'<!doctype html><html{" class={{theme}}" if title=="Read" else ""}><head><title>{title}</title><link rel="stylesheet" href="/css/site.css"><link rel="alternate" type="application/rss+xml" href="/feed.xml">{head}</head><body>\n{body}\n</body></html>\n'
NAV='<nav><a href="/">Home</a> <a href="/guide.html">Guide</a> <a href="/prices.html">Prices</a> <a href="/read.html">Read</a> <a href="/news.html">News</a> <a href="/catalog.html">Catalogue</a></nav>'
def feed(ids): return '<rss version="2.0"><channel><title>Lantern Press</title>'+''.join(f'<item><title>{t}</title><link>https://lanternpress.example/news.html</link><guid isPermaLink="false">{g}</guid></item>' for t,g in ids)+'</channel></rss>\n'
posts=['Winter list','A new translation of Aesop','On margins','Paper prices','Reading aloud']
TOML='''
[site."lanternpress.example".http]
redirect_all = "https://lanternpress.example"

[site."lanternpress.example".https]
root = "public"
%s
[[cache]]
path = "/css/"
value = "max-age=2592000"

[[cache]]
path = "/js/"
value = "%s"

[[cache]]
path = "/guide.html"
value = "max-age=604800"
%s'''
os.makedirs(R,exist_ok=True); subprocess.run(['git','init','-q'],cwd=R,check=True)
# v1
serve('{"theme": value}','{"theme": "light"}','light')
w('site.toml',TOML%('''headers = { Strict-Transport-Security = "max-age=31536000; includeSubDomains" }
redirect = [ { from = "/", to = "/en/", status = 301 } ]
''','no-cache',''))
def common(v):
    w('public/en/index.html' if v==1 else 'public/index.html',html('Lantern Press',NAV+f'<h1>Lantern Press</h1><p>Small books, well made. {["","Our autumn list is out.","Our winter list is out.","The new site is here."][v]}</p>',f'<script type="module" src="/js/home.{v}a7.js"></script>'))
    w(f'public/js/home.{v}a7.js',f'document.body.dataset.v="{v}";\n')
    w('public/news.html',html('News',NAV+''.join(f'<p>{p}</p>' for p in posts[:v+2])))
common(1)
w('public/css/site.css','body{font:18px serif}nav a{margin:4px}\n')
w('public/guide.html',html('Guide',NAV+'<h1>How to choose a book</h1><div id="guide"></div>','<script src="/js/guide.9c1.js"></script>'))
w('public/js/guide.9c1.js','addEventListener("load",()=>{document.getElementById("guide").textContent="Pick a mood"});\n')
w('public/prices.html',html('Prices',NAV+'<table><tr><td>Paperback</td><td>12 EUR</td></tr><tr><td>Cloth</td><td>28 EUR</td></tr></table>'))
w('public/read.html',html('Read',NAV+'<button id="open">Open the reader</button>','<script type="module" src="/js/read.js"></script>'))
w('public/js/read.js','document.getElementById("open").onclick=async()=>{const r=await import("/js/reader.4f2a.js");r.start()};\n')
w('public/js/reader.4f2a.js','export function start(){document.body.append("reader 1")}\n')
w('public/catalog.html',html('Catalogue',NAV+'<ul><li>Aesop</li><li>Montaigne</li></ul>'))
w('public/feed.xml',feed([(p,f'lp-{i+1}') for i,p in enumerate(posts[:3])]))
commit('2026-11-01T09:00:00Z','First site')
# v2
w('site.toml',TOML%('redirect = [ { from = "/start", to = "/guide.html", status = 302 } ]\n','no-cache',''))
os.makedirs(R+'/public/en/',exist_ok=True)
common(2); rm('public/js/home.1a7.js')
w('public/en/index.html',html('Lantern Press',NAV+'<h1>Lantern Press</h1><p>English edition.</p>'))
w('public/feed.xml',feed([(p,f'lp-{i+1}') for i,p in enumerate(posts[:4])]))
commit('2026-12-01T09:00:00Z','Home page at the root; simpler headers')
# v3
serve('json.loads(value)','{"theme": "light"}','{"theme":"light"}')

w('site.toml',TOML%('''fallback = "index.html"
redirect = [ { from = "/en/", to = "/", status = 301 } ]
''','no-cache','''
# Large cover scans for reviewers; plain http, no certificate for this name
[site."covers.lanternpress.example".http]
root = "covers"
'''))
common(3); rm('public/js/home.2a7.js','public/js/guide.9c1.js','public/js/reader.4f2a.js','public/en/index.html','public/catalog.html')
NAV2=NAV.replace(' <a href="/catalog.html">Catalogue</a>',' <a href="http://covers.lanternpress.example/">Covers</a>')
for f in ['index','news','guide','prices','read']:
    p=R+f'/public/{f}.html'; t=open(p).read().replace(NAV,NAV2 if f!='prices' else NAV); 
    if f=='prices': t=t.replace('12 EUR','14 EUR').replace('28 EUR','31 EUR').replace('/catalog.html">Catalogue','/news.html">All the news')
    if f!='prices': t=t.replace('<nav>','<nav class="bar">')
    if f=='guide': t=t.replace('guide.9c1','guide.d07')
    open(p,'w').write(t)
w('public/css/site.css','body{font:18px serif;display:grid;grid-template-columns:12rem 1fr}.bar{display:flex;flex-direction:column}nav a{margin:4px}\n')
w('public/js/guide.d07.js','addEventListener("load",()=>{document.getElementById("guide").textContent="Pick a mood or a length"});\n')
w('public/js/read.js','document.getElementById("open").onclick=async()=>{const r=await import("/js/reader.b81c.js");r.start()};\n')
w('public/js/reader.b81c.js','export function start(){document.body.append("reader 2")}\n')
w('covers/index.html','<!doctype html><title>Covers</title><h1>Covers</h1><p>Aesop, 600 dpi</p>\n')
w('public/feed.xml',feed([(p,f'https://lanternpress.example/news.html#{p.lower().replace(" ","-")}') for i,p in enumerate(posts)]))
