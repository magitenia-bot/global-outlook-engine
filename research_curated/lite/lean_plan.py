"""Operational 5.1 Lean review dossiers. Discovery archive is never deleted."""
import re
import hashlib,json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, unquote
from zoneinfo import ZoneInfo
from review_plan import load_reviews, same_revision, inbox_sources, parse_time, month_hint, TERMINAL, NAV

STRATEGIC=re.compile(r"outlook|asset.allocat|investment.views?|house.views?|market.views?|positioning|baromet|capital.market|investor.s.outlook|prospettiv|strategia|allocation.monitor|the.globe|market.pulse|market.update|weekly.commentary|weekly.market|market.directions|markets.overview",re.I)
FIXED=re.compile(r"fixed.income|bonds?|credit|duration|obbligazion|treasur",re.I)
EQUITY=re.compile(r"equit(?:y|ies)|stock.market|azionari",re.I)
OTHER=re.compile(r"investment.strategy|market.strategy|market.comment|commodit|(?:^|[-/])gold(?:[-/]|$)|(?:^|[-/])fx(?:[-/]|$)|currency|macro.quarterly",re.I)
NOISE=re.compile(r"privacy|cookie|disclaim|careers?|contact|terms.of|factsheet|prospectus|fund.fact|fund.detail|fund.centre|fund.center|(?:^|/)products?(?:/|$)|(?:^|/)login(?:/|$)|sustainability.report|corporate.press|financial.results|shareholder|webinar.registration",re.I)
TRACK=re.compile(r"^(utm_|trk$|tracking|placementguid$|fm_li_|gclid$|fbclid$)",re.I)

def clean(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip("/") or "/",urlencode([(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not TRACK.search(k)]),""))

def topic(text):
    if STRATEGIC.search(text):return "strategia"
    if FIXED.search(text):return "obbligazionario"
    if EQUITY.search(text):return "azionario"
    if OTHER.search(text):return "macro_altro"
    return None

def rank(row, cfg, now, known, reviews):
    url=row["url"];p=urlsplit(url);path=unquote(p.path).lower()
    title=(row.get("incremental_hint") or {}).get("title","")
    text=path+" "+title
    if re.search(r"\.(?:jpe?g|png|gif|webp|svg|ico|css|js|woff2?|mp4|mp3)$",path,re.I):return None,"non_documento"
    if NOISE.search(path) or re.search(r"/(?:financial-products|directories|shares)/",path):return None,"rumore"
    if any(k.lower() in {"q","search","query","host","theme","capability"} for k,v in parse_qsl(p.query)):return None,"indice"
    review=reviews.get(row["id"])
    if review and review.get("outcome") in TERMINAL and same_revision(row,review):
        return None,"gia_esaminato"
    sources=[cfg["primary"],*cfg.get("fallback",[])]
    secondary_hosts=set(cfg.get("secondary_hosts",[]))
    official=p.hostname in {urlsplit(u).hostname for u in sources} and p.hostname not in secondary_hosts
    primary=clean(url)==clean(cfg["primary"])
    family=topic(text)
    if not family:return None,"non_strategico"
    today=now.astimezone(ZoneInfo("Europe/Rome")).date()
    hint=month_hint(url)
    if hint and hint[1]<today-timedelta(days=40) and not primary:return None,"indizio_storico"
    first=parse_time(row.get("first_seen"))
    age=(now-first).total_seconds()/86400 if first else 999
    # Date-like tokens and discovery times are hints only; no inferred publication dates.
    year=bool(re.search(r"\b(?:"+str(today.year)+r"|"+str(today.year+1)+r")\b",text))
    dated=bool(hint or re.search(r"\b(?:december|dicembre|november|novembre|janvier|january|gennaio)[-_ /]+"+str(today.year)+r"\b",text,re.I) or re.search(r"20\d{6}",text))
    known_doc=known.get((row["manager"],url.split("#")[0]))
    # No repeat review of a known exact document in the ordinary cycle, absent
    # stronger evidence of a changed revision; hubs remain discovery sources.
    # Existing immutable article inbox entries suppress repeat work; a rolling
    # primary or an explicitly changed revision remains eligible.
    if known_doc and not primary and dated and not (review and not same_revision(row,review)):
        return None,"gia_in_inbox"
    if not primary and age>40 and not dated and not year:return None,"archivio"
    if not official and p.hostname not in secondary_hosts and (row.get("incremental_hint") or {}).get("priority")!="P1":
        return None,"secondaria_non_prioritaria"
    last=path.rstrip("/").rsplit("/",1)[-1]
    hub=p.hostname=="news.google.com" or last in NAV or bool(re.search(r"/(?:publications|topics|collections|series)/[^/]+/?$",path)) or last in {"markets","the-markets","market-insights","analisi-di-mercato","outlooks","market-pulse","investment-outlook","global-investment-outlook.html","weekly-market-recap","the-weekly-brief","vemo-return-forecasts.html"}
    article=not hub and bool(dated or year or path.endswith(".pdf") or len(last.split("-"))>=3 or re.search(r"/(?:article|articles|portfolio-perspectives)/[^/]+$",path))
    if not article and not primary and not title:return None,"indice"
    if not official and p.hostname in secondary_hosts and clean(url) not in {clean(u) for u in cfg.get("fallback",[])} and row["manager"].split()[0].casefold() not in text.casefold():
        return None,"secondaria_attribuzione_da_verificare"
    score=(35 if article else 0)+(12 if official else 0)+(8 if family=="strategia" else 0)+(10 if dated else 0)+(9 if year else 0)+max(0,12-int(age/3))+(3 if primary else 0)
    hashes={s["source_sha256"] for s in row.get("sources",[]) if s.get("direct") and not s.get("truncated") and s.get("source_sha256")}
    return {"id":row["id"],"url":url,"title":title or None,"topic":family,"score":score,
            "source_type":"official" if official else "secondary_candidate",
            "discovery_fingerprint":row.get("discovery_fingerprint"),"first_seen":row.get("first_seen"),
            "last_seen":row.get("last_seen"),"date_hint_only":dated or year,"configured_primary":primary,
            "document_candidate":article,"document_sha256":next(iter(hashes)) if len(hashes)==1 else None},"eligible"

def build(root,rows,config,now=None):
    now=now or datetime.now(timezone.utc)
    reviews,errors=load_reviews(root,now);known=inbox_sources(root,now)
    groups=defaultdict(list);counts=Counter()
    for row in rows:
        cfg=config.get(row["manager"])
        if cfg is None:continue
        item,why=rank(row,cfg,now,known,reviews);counts[why]+=1
        if item:groups[row["manager"]].append(item)
    dossiers=[]
    for manager,cfg in sorted(config.items()):
        ranked=sorted(groups[manager],key=lambda x:(x["score"],x.get("first_seen") or "",x["id"]),reverse=True)
        unique={}
        for d in ranked:
            key=clean(d["url"])
            # Tracking variants deduplicate.
            if key in unique:counts["url_alias"]+=1;continue
            unique[key]=d
        # Select actual articles before index pages. No one-per-topic bottleneck.
        # Dedup by canonical URL and terminal review; discovery links are hints.
        selected=[d for d in unique.values() if d["document_candidate"]]
        if not selected:
            # A hub is a fallback discovery pointer, not a document to classify.
            pointer=next((d for d in unique.values() if d["configured_primary"]),None)
            if pointer is None:
                pointer=next(iter(unique.values()),None)
            if pointer is None:
                u=cfg["primary"]
                key=hashlib.sha256(json.dumps((manager,u),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
                review=reviews.get(key)
                if not (review and review.get("outcome") in TERMINAL):
                    pointer={"id":key,"url":u,"title":None,"topic":"strategia","score":0,
                        "source_type":"official","configured_primary":True,"configuration_only":True,
                        "date_hint_only":False,"discovery_fingerprint":None,"first_seen":None,"last_seen":None,
                        "document_candidate":False}
            if pointer: selected=[pointer]
        dossiers.append({"manager":manager,"strategic_source":cfg["primary"],
                         "fallback_sources":cfg.get("fallback",[]),
                         "documents":selected,"eligible_documents":len(unique),
                         "status":"documents_selected" if selected else "source_check_if_needed"})
    n=sum(len(d["documents"]) for d in dossiers)
    return {"schema":2,"mode":"5.1-lean","generated_at":now.isoformat(),
            "managers":len(dossiers),"managers_with_documents":sum(bool(d["documents"]) for d in dossiers),
            "documents_selected":n,"discovery_candidates":len(rows),
            "triage_counts":dict(counts),"dossiers":dossiers,"ledger_errors":errors,
            "notes":"Operational selection only; historic candidates remain in raw receipts and main archive. No age inferred from URL, no obligation to empty backlog, no global review quota. Review all useful new views in each selected source; verify 40-day window and attribution before ingestion."}
