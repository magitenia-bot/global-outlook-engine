"""Acquire public research documents into a LOCAL working directory.
No publication, access bypass or investment interpretation.
"""
import argparse, hashlib, io, json, re, time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urljoin, urldefrag
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser
from coverage import save, load, now

UA = "GlobalOutlookResearch/3.1"
KEYWORDS = re.compile(r"outlook|weekly|monthly|quarterly|allocation|strategy|commentary|market|research|insight|prospettive|mercati|investiment|ausblick|barometer|barometro|\.pdf", re.I)
MAX_BYTES = 20_000_000
MAX_PAGES = 150
def host_ok(url, hosts):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)
class Redirect(HTTPRedirectHandler):
    def __init__(self, hosts): self.hosts=hosts
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(newurl,self.hosts): raise ValueError("redirect outside allowed hosts")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0; self.text=[]; self.links=[]; self.href=None; self.dates=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style","noscript","nav","footer"): self.skip+=1
        if tag=="a": self.href=a.get("href")
        if tag=="time" and a.get("datetime"): self.dates.append(a["datetime"])
        if tag=="meta" and (a.get("property") or a.get("name") or "").lower() in ("article:published_time","datepublished","date","pubdate"): self.dates.append(a.get("content",""))
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript","nav","footer"): self.skip=max(0,self.skip-1)
        if tag=="a": self.href=None
    def handle_data(self,data):
        t=" ".join(data.split())
        if not self.skip and t: self.text.append(t)
        if self.href and t: self.links.append((self.href,t))
def extract(raw,mime):
    if raw.startswith(b"%PDF-"):
        from pypdf import PdfReader
        pdf=PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted or len(pdf.pages)>MAX_PAGES: raise ValueError("PDF encrypted or page limit exceeded")
        return "\n".join(p.extract_text() or "" for p in pdf.pages),[],[]
    if "html" not in mime.lower(): raise ValueError("unsupported content type")
    p=Page(); p.feed(raw.decode("utf-8",errors="replace"))
    return "\n".join(p.text),p.links,p.dates
class Fetcher:
    def __init__(self,hosts):
        self.hosts=hosts; self.opener=build_opener(Redirect(hosts)); self.robots={}
    def request(self,url,limit):
        if not host_ok(url,self.hosts): raise ValueError("outside allowed HTTPS hosts")
        with self.opener.open(Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/pdf"}),timeout=15) as r:
            raw=r.read(limit+1)
            if len(raw)>limit: raise ValueError("download limit exceeded")
            return raw,r.headers.get("Content-Type",""),r.geturl()
    def fetch(self,url):
        origin="https://"+urlsplit(url).hostname
        if origin not in self.robots:
            rp=RobotFileParser(); rp.set_url(origin+"/robots.txt")
            try:
                raw,_,_=self.request(origin+"/robots.txt",500000); rp.parse(raw.decode(errors="replace").splitlines())
            except Exception:
                # Conservative: record a blocked attempt rather than bypass unavailable rules.
                raise ValueError("robots policy unavailable")
            self.robots[origin]=rp
        if not self.robots[origin].can_fetch(UA,url): raise ValueError("robots policy disallows URL")
        time.sleep(max(1,self.robots[origin].crawl_delay(UA) or 0))
        return self.request(url,MAX_BYTES)
def acquire(worklist,root,group):
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    for block in worklist["groups"]:
        if group and group!=block["group"]: continue
        for manager,sources in block["managers"].items():
            folder=root/("manager-"+hashlib.sha256(manager.encode()).hexdigest()[:12])
            folder.mkdir(exist_ok=True)
            index=folder/"index.json"
            state=load(index) if index.exists() else {"manager":manager,"attempts":{},"documents":{},"pending":[]}
            hosts={urlsplit(s["url"]).hostname for s in sources}
            fetch=Fetcher(hosts)
            queue=list(dict.fromkeys(state["pending"]+[s["url"] for s in sources]))
            seeds={s["url"] for s in sources}
            while queue:
                url=queue.pop(0)
                if state["attempts"].get(url,{}).get("result")=="text_acquired": continue
                entry={"url":url,"checked_at":now()}
                try:
                    raw,mime,final=fetch.fetch(url); txt,links,dates=extract(raw,mime)
                    if len(txt.strip())<400: raise ValueError("insufficient extractable text")
                    digest=hashlib.sha256(txt.encode()).hexdigest()
                    (folder/(digest+".txt")).write_text(txt,encoding="utf-8")
                    state["documents"][url]={"url":final,"sha256":digest,"date_candidates":dates,"text_file":digest+".txt","kind":"seed" if url in seeds else "candidate","original_read":False}
                    entry["result"]="text_acquired"
                    if url in seeds:
                        for href,label in links:
                            target=urldefrag(urljoin(final,href))[0]
                            if host_ok(target,hosts) and KEYWORDS.search(label+" "+target) and target not in state["attempts"] and target not in queue: queue.append(target)
                except Exception as exc:
                    entry.update(result="error",error=str(exc)[:300])
                state["attempts"][url]=entry; state["pending"]=queue; save(index,state)
            print(manager,len(state["documents"]),flush=True)
def main():
    p=argparse.ArgumentParser(); p.add_argument("worklist"); p.add_argument("local_output"); p.add_argument("--group",type=int,choices=range(1,7))
    a=p.parse_args(); acquire(load(a.worklist),a.local_output,a.group)
if __name__=="__main__": main()
