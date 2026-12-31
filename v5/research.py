"""Bounded source discovery; a fetched page is NOT a verified investment view.

The existing curated inbox remains the only source of new semantic votes.
Scan receipts capture each real attempt and candidate URL; no inferred stance.
"""
import argparse,csv,hashlib,json,re,signal,sqlite3
from datetime import datetime,timezone,timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit,unquote,urldefrag
from urllib.request import Request,urlopen
from plan import plan,aware

ALIASES={"Janus Henderson":"Janus Henderson Investors","Vontobel":"Vontobel Asset Management","Eurizon Asset Management":"Eurizon"}
MAX_BYTES=600_000
FAILURE_COOLDOWN=timedelta(days=7)
MAX_CANDIDATES=40
RELEVANT=re.compile(r"outlook|insight|market|allocat|commentar|view|strategy|strategie|prospettiv|"
                    r"fixed.income|equity|equities|obbligazion|azionari|credit|bond|research|baromet|\.pdf",re.I)
CORE=re.compile(r"outlook|asset.allocat|investment.view|market.view|positioning|house.view|"
                r"fixed.income|equity|equities|credit|bond|strategy|strategie|prospettiv|baromet",re.I)
NAVIGATION={"outlook","insights","view","views","research","markets","news","publications","latest-insights","investment-insights"}

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.urls=[]; self.current=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="a" and attrs.get("href"):
            self.current=[attrs["href"],(attrs.get("title") or "")+" "+(attrs.get("aria-label") or "")]
            self.urls.append(self.current)
    def handle_data(self,data):
        if self.current is not None and len(self.current[1])<500:
            self.current[1]+=" "+data[:500]
    def handle_endtag(self,tag):
        if tag=="a": self.current=None

def link_rank(url,label,now):
    """Prioritize document-like links; URL/anchor terms are hints, not dates or views."""
    path=unquote(urlsplit(url).path).lower().rstrip("/")
    last=path.rsplit("/",1)[-1]
    combined=path+" "+label.lower()
    score=0
    if CORE.search(combined): score+=4
    if path.endswith(".pdf"): score+=4
    if len(re.split(r"[-_]",last))>=3: score+=2
    if re.search(r"\b"+str(now.year+1)+r"\b",combined): score+=5
    if re.search(r"\b"+str(now.year)+r"\b",combined): score+=2
    if last in NAVIGATION: score-=4
    return score

def source_order(manager,urls,last_attempts):
    # Registered URLs are never permanently starved by the first two priorities.
    # Among URLs never attempted, retain the configured priority order.
    return sorted(urls,key=lambda u:((manager,u) in last_attempts,
        last_attempts.get((manager,u),(datetime.min.replace(tzinfo=timezone.utc),False))[0],
        urls.index(u)))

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

def check(url,fetcher=fetch,now=None,allowed_hosts=(),prior_links=()):
    now=now or datetime.now(timezone.utc)
    attempts=[]
    for _ in range(2):
        tried=datetime.now(timezone.utc).isoformat()
        try:
            raw,final,kind,truncated=fetcher(url)
            if not raw: raise ValueError("empty response")
            links={}
            if "html" in kind.lower():
                parser=Links();parser.feed(raw.decode("utf-8",errors="replace"))
                hosts={urlsplit(final).hostname,*allowed_hosts}
                for href,label in parser.urls:
                    try:
                        target=urldefrag(urljoin(final,href))[0]
                        p=urlsplit(target)
                        if p.scheme=="https" and p.hostname in hosts and not p.username and not p.password and RELEVANT.search(unquote(p.path)+" "+label):
                            if target==urldefrag(final)[0]: continue
                            links[target]=max(links.get(target,-100),link_rank(target,label,now))
                    except ValueError:
                        continue  # Malformed links do not invalidate an accessible page.
            ranked=sorted(links,key=lambda u:(-links[u],u))
            # The output cap must not permanently hide the same lower-ranked
            # URLs. Revisit up to ten leading known links and use the remaining
            # capacity for previously undiscovered links from this source.
            known=set(prior_links)
            unseen=[u for u in ranked if u not in known]
            seen=[u for u in ranked if u in known]
            repeat=seen[:min(10,len(seen))]
            selected=unseen[:MAX_CANDIDATES-len(repeat)]+repeat
            if len(selected)<MAX_CANDIDATES:
                selected+=seen[len(repeat):len(repeat)+MAX_CANDIDATES-len(selected)]
            attempts.append({"at":tried,"status":"source_fetched"})
            return {"url":url,"resolved_url":final,"attempts":attempts,"status":"candidate_review_required",
                    "content_sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"truncated":truncated,
                    "candidate_urls":selected,"candidate_links_found":len(ranked),
                    "candidate_links_omitted":max(0,len(ranked)-len(selected)),
                    "candidate_unseen_links_omitted":len(set(unseen)-set(selected))}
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
    exposed_links={}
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
                exposed_links.setdefault(key,set()).update(source.get("candidate_urls",[]))
                old=last_attempts.get(key)
                if old is None or stamp>old[0]:
                    last_attempts[key]=(stamp,source["status"]=="research_failed" and len(source["attempts"])>=2)
    blocked={key for key,(stamp,failed) in last_attempts.items() if failed and now-stamp<FAILURE_COOLDOWN}
    receipt_path=state/(run_id+".json")
    if receipt_path.exists(): return json.loads(receipt_path.read_text(encoding="utf-8"))
    sources=read_sources(root/"sources.csv",root/"v5/research_sources.json")
    lean_path=root/"v5/lean_sources.json"
    lean=json.loads(lean_path.read_text(encoding="utf-8"))["managers"] if lean_path.exists() else None
    if lean is not None:
        sources={m:list(dict.fromkeys([v["primary"],*v.get("fallback",[])])) for m,v in lean.items()}
    with sqlite3.connect(db_path) as db:
        roster={r[0] for r in db.execute("SELECT manager FROM roster")}
    if not roster<=set(sources): raise ValueError("Missing source registry coverage: "+str(sorted(roster-set(sources))))
    receipt={"run_id":run_id,"managers":[]}
    for r in plan(db_path,30,now):
        if len(receipt["managers"])>=limit: break
        m=r["manager"]
        # Focus 5.2: preserve full roster and history; restrict systematic discovery.
        if lean is not None and m not in ["Allianz Global Investors","Amundi","BNP Paribas Asset Management","BlackRock","Capital Group","Eurizon","Fidelity International","Franklin Templeton","Goldman Sachs Asset Management","HSBC Asset Management","Invesco","J.P. Morgan Asset Management","Morgan Stanley Investment Management","PIMCO","Pictet Asset Management","State Street Investment Management","Vanguard"]:
            continue
        available=sources[m] if lean is not None else [u for u in sources[m] if (m,u) not in blocked]
        if not available: continue
        # Permit links only on the resolved host or an already registered host of this manager.
        hosts={urlsplit(u).hostname for u in sources[m]}
        if lean is None:
            selected=source_order(m,available,last_attempts)[:2]
            results=[check(u,fetcher,now,hosts,exposed_links.get((m,u),())) for u in selected]
        else:
            primary=available[0]
            result=check(primary,fetcher,now,hosts,exposed_links.get((m,primary),()))
            result["source_role"]="primary"
            results=[result]
            # A document can be useful without child links (PDF/article). For
            # an index with no document-like candidates, try one alternate.
            useful=any(CORE.search(unquote(urlsplit(u).path)) and
                       urlsplit(u).path.rstrip("/").rsplit("/",1)[-1] not in NAVIGATION
                       for u in result.get("candidate_urls",[]))
            direct_doc=bool(re.search(r"outlook[-_/]20\d{2}|20\d{2}[-_/]|\.pdf(?:$|\?)|investment-view|positioning",primary,re.I))
            if len(available)>1 and (result["status"]=="research_failed" or not useful and not direct_doc):
                fallbacks=source_order(m,available[1:],last_attempts)
                # When the primary blocks automated access, use registered attributed secondary articles first.
                secondary_hosts=set(lean[m].get("secondary_hosts",[]))
                secondary=[u for u in available[1:] if urlsplit(u).hostname in secondary_hosts]
                if result["status"]=="research_failed" and secondary:
                    fallbacks=secondary+[u for u in fallbacks if u not in secondary]
                fallback=fallbacks[0]
                alt=check(fallback,fetcher,now,hosts,exposed_links.get((m,fallback),()))
                alt["source_role"]="fallback";results.append(alt)
        outcome="candidate_review_required" if any(x["status"]=="candidate_review_required" for x in results) else "research_failed"
        receipt["managers"].append({"manager":m,"checked_at":datetime.now(timezone.utc).isoformat(),"outcome":outcome,"sources":results})
    # Report actual past-24h catalog coverage, not just managers in this batch.
    latest=dict(last_attempts)
    for manager in receipt["managers"]:
        stamp=aware(manager["checked_at"])
        for src in manager["sources"]:
            latest[(manager["manager"],src["url"])]=(stamp,src["status"]=="research_failed")
    catalog={(m,u) for m in roster for u in sources[m]}
    recent={key for key in catalog if key in latest and latest[key][0]>=now-timedelta(hours=24)}
    ok={key for key in recent if not latest[key][1]}
    receipt["coverage_24h"]={
        "registered_managers":len(roster),"registered_sources":len(catalog),
        "primary_sources":len(roster) if lean is not None else None,
        "mode":"lean" if lean is not None else "legacy",
        "attempted_sources":len(recent),"fetched_sources":len(ok),"failed_sources":len(recent-ok),
        "not_attempted_sources":len(catalog-recent),
        "managers_attempted":len({m for m,u in recent}),
        "managers_with_fetched_source":len({m for m,u in ok}),
        "candidate_links_omitted_this_run":sum(src.get("candidate_links_omitted",0)
            for row in receipt["managers"] for src in row["sources"]),
        "as_yet_unseen_links_omitted_this_run":sum(src.get("candidate_unseen_links_omitted",0)
            for row in receipt["managers"] for src in row["sources"]),
        "note":"Source-access coverage only; no semantic view or independent discovery recall."
    }
    state.mkdir(parents=True,exist_ok=True)
    tmp=receipt_path.with_suffix(".tmp");tmp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");tmp.replace(receipt_path)
    store_receipt(db_path,receipt)
    return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--db",type=Path,required=True);p.add_argument("--run-id",required=True);p.add_argument("--limit",type=int,default=3);a=p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",a.run_id): p.error("invalid run id")
    print(json.dumps(scan(a.root,a.db,a.run_id,a.limit),ensure_ascii=False,indent=2))
