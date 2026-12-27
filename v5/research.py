"""Bounded source discovery; a fetched page is NOT a verified investment view.

The existing curated inbox remains the only source of new semantic votes.
Scan receipts capture each real attempt and candidate URL; no inferred stance.
"""
import argparse,csv,hashlib,json,re,signal,sqlite3
from datetime import datetime,timezone,timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen
from plan import plan,aware

ALIASES={"Janus Henderson":"Janus Henderson Investors","Vontobel":"Vontobel Asset Management","Eurizon Asset Management":"Eurizon"}
MAX_BYTES=600_000
FAILURE_COOLDOWN=timedelta(days=7)
class Links(HTMLParser):
    def __init__(self): super().__init__();self.urls=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href:self.urls.append(href)

def read_sources(path,extra=None):
    out={}
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for r in csv.DictReader(stream):
            m=ALIASES.get(r["institution_name"],r["institution_name"])
            u=r["source_url"]
            if r["status"]=="active" and urlsplit(u).scheme=="https" and urlsplit(u).hostname:
                out.setdefault(m,{})[u]=r.get("priority","9")
    if extra and extra.exists():
        for m, urls in json.loads(extra.read_text(encoding="utf-8")).items():
            for url in urls:
                if urlsplit(url).scheme!="https" or not urlsplit(url).hostname: raise ValueError("Invalid source override")
                out.setdefault(m,{})[url]="0"
    return {m:sorted(values,key=lambda u:(int(values[u]) if values[u].isdigit() else 9,u)) for m,values in out.items()}

def fetch(url):
    # A hard bound supplements the socket timeout, including slow streaming.
    def deadline(*_): raise TimeoutError("source deadline")
    original=signal.signal(signal.SIGALRM,deadline)
    signal.alarm(12)
    try:
        req=Request(url,headers={"User-Agent":"GlobalOutlookShadow/5 (public research discovery)","Accept":"text/html,application/pdf"})
        with urlopen(req,timeout=8) as response:
            final=response.geturl()
            if urlsplit(final).scheme!="https": raise ValueError("non-HTTPS redirect")
            raw=response.read(MAX_BYTES+1)
            content_type=response.headers.get("Content-Type","")
            return raw[:MAX_BYTES],final,content_type,len(raw)>MAX_BYTES
    finally:
        signal.alarm(0);signal.signal(signal.SIGALRM,original)

def check(url,fetcher=fetch):
    attempts=[]
    for _ in range(2):
        tried=datetime.now(timezone.utc).isoformat()
        try:
            raw,final,kind,truncated=fetcher(url)
            if not raw: raise ValueError("empty response")
            links=[]
            if "html" in kind.lower():
                parser=Links();parser.feed(raw.decode("utf-8",errors="replace"))
                host=urlsplit(final).hostname
                for href in parser.urls:
                    target=urljoin(final,href)
                    p=urlsplit(target)
                    if p.scheme=="https" and p.hostname==host and re.search(r"outlook|insight|market|allocat|commentar|view|\.pdf",p.path,re.I):
                        links.append(target.split("#",1)[0])
            attempts.append({"at":tried,"status":"source_fetched"})
            return {"url":url,"resolved_url":final,"attempts":attempts,"status":"candidate_review_required",
                    "content_sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"truncated":truncated,
                    "candidate_urls":sorted(set(links))[:20]}
        except (OSError,ValueError,TimeoutError) as e:
            attempts.append({"at":tried,"status":"access_error","error":type(e).__name__+": "+str(e)[:180]})
    return {"url":url,"attempts":attempts,"status":"research_failed","candidate_urls":[]}

def store_receipt(db_path, receipt):
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS research_attempts(run_id TEXT,manager TEXT,checked_at TEXT,outcome TEXT,payload TEXT,PRIMARY KEY(run_id,manager))")
        for r in receipt["managers"]:
            db.execute("INSERT OR IGNORE INTO research_attempts VALUES (?,?,?,?,?)",
                       (receipt["run_id"],r["manager"],r["checked_at"],r["outcome"],json.dumps(r,ensure_ascii=False)))

def scan(root,db_path,run_id,limit=3,fetcher=fetch,now=None):
    now=now or datetime.now(timezone.utc)
    state=root/"v5/research_runs"
    last_attempts={}
    for p in sorted(state.glob("*.json")):
        previous=json.loads(p.read_text(encoding="utf-8"))
        store_receipt(db_path,previous)
        for manager in previous["managers"]:
            for source in manager["sources"]:
                # Two attempts remain the hard limit per check; transient
                # network failures must not blacklist an issuer indefinitely.
                stamp=aware(manager.get("checked_at"))
                if stamp is None or stamp>now: continue
                key=(manager["manager"],source["url"])
                old=last_attempts.get(key)
                if old is None or stamp>old[0]:
                    last_attempts[key]=(stamp,source["status"]=="research_failed" and len(source["attempts"])>=2)
    blocked={key for key,(stamp,failed) in last_attempts.items() if failed and now-stamp<FAILURE_COOLDOWN}
    receipt_path=state/(run_id+".json")
    if receipt_path.exists(): return json.loads(receipt_path.read_text(encoding="utf-8"))
    sources=read_sources(root/"sources.csv",root/"v5/research_sources.json")
    with sqlite3.connect(db_path) as db:
        roster={r[0] for r in db.execute("SELECT manager FROM roster")}
    if not roster<=set(sources): raise ValueError("Missing source registry coverage: "+str(sorted(roster-set(sources))))
    receipt={"run_id":run_id,"managers":[]}
    for r in plan(db_path,30,now):
        if len(receipt["managers"])>=limit: break
        m=r["manager"]
        available=[u for u in sources[m] if (m,u) not in blocked]
        if not available: continue
        results=[check(u,fetcher) for u in available[:2]]
        outcome="candidate_review_required" if any(x["status"]=="candidate_review_required" for x in results) else "research_failed"
        receipt["managers"].append({"manager":m,"checked_at":datetime.now(timezone.utc).isoformat(),"outcome":outcome,"sources":results})
    state.mkdir(parents=True,exist_ok=True)
    tmp=receipt_path.with_suffix(".tmp");tmp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");tmp.replace(receipt_path)
    store_receipt(db_path,receipt)
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--db",type=Path,required=True);p.add_argument("--run-id",required=True);p.add_argument("--limit",type=int,default=3);a=p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",a.run_id): p.error("invalid run id")
    print(json.dumps(scan(a.root,a.db,a.run_id,a.limit),ensure_ascii=False,indent=2))
