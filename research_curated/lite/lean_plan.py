"""Operational 5.1 Lean review dossiers. Discovery archive is never deleted."""
import re
import hashlib,json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, unquote
from zoneinfo import ZoneInfo
from review_plan import load_reviews, same_revision, inbox_sources, parse_time, month_hint, TERMINAL

STRATEGIC=re.compile(r"outlook|asset.allocat|investment.views?|house.views?|market.views?|positioning|baromet|capital.market|investor.s.outlook|prospettiv|strategia|allocation.monitor|the.globe|market.pulse|market.update|weekly.commentary|weekly.market|market.directions|markets.overview",re.I)
FIXED=re.compile(r"fixed.income|bonds?|credit|duration|obbligazion|treasur",re.I)
EQUITY=re.compile(r"equit(?:y|ies)|stock.market|azionari",re.I)
OTHER=re.compile(r"market.strategy|market.comment|commodit|(?:^|[-/])gold(?:[-/]|$)|(?:^|[-/])fx(?:[-/]|$)|currency|macro.quarterly",re.I)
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
    if NOISE.search(path):return None,"rumore"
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
    year=bool(re.search(r"\b(?:"+str(today.year+1)+r")\b",text))
    dated=bool(hint or re.search(r"\b(?:december|dicembre|november|novembre|janvier|january|gennaio)[-_ /]+"+str(today.year)+r"\b",text,re.I) or re.search(r"20\d{6}",text))
    known_doc=known.get((row["manager"],url.split("#")[0]))
    # No repeat review of a known exact document in the ordinary cycle, absent
    # stronger evidence of a changed revision; hubs remain discovery sources.
    if known_doc and not primary and not (review and not same_revision(row,review)):
        return None,"gia_in_inbox"
    if not primary and age>40 and not dated and not year:return None,"archivio"
    if not official and p.hostname not in secondary_hosts and (row.get("incremental_hint") or {}).get("priority")!="P1":
        return None,"secondaria_non_prioritaria"
    last=path.rstrip("/").rsplit("/",1)[-1]
    article=bool(dated or year or path.endswith(".pdf") or len(last.split("-"))>=4)
    if not primary and not article and not title:return None,"indice"
    score=(30 if primary else 0)+(12 if official else 0)+(8 if family=="strategia" else 0)+(10 if dated else 0)+(9 if year else 0)+max(0,12-int(age/3))+(5 if article else 0)
    return {"id":row["id"],"url":url,"title":title or None,"topic":family,"score":score,
            "source_type":"official" if official else "secondary_candidate",
            "discovery_fingerprint":row.get("discovery_fingerprint"),"first_seen":row.get("first_seen"),
            "last_seen":row.get("last_seen"),"date_hint_only":dated or year,"configured_primary":primary},"eligible"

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
        unique={};families={}
        for d in ranked:
            key=clean(d["url"])
            # Tracking variants deduplicate. Translated/slightly changed
            # documents stay in archive; one strongest member per topic.
            if key in unique:counts["url_alias"]+=1;continue
            unique[key]=d
            families.setdefault(d["topic"],[]).append(d)
        # One lead, plus independently relevant recent asset/topic documents.
        # No fixed daily validation quota; all selected house dossiers are usable.
        selected=[]
        configured=next((x for x in unique.values() if x["configured_primary"]),None)
        # A newly registered strategic source is a pointer for review, not
        # a fabricated discovery receipt. Explicitly distinguish this state.
        if configured is None:
            u=cfg["primary"]
            key=hashlib.sha256(json.dumps((manager,u),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            review=reviews.get(key)
            if not (review and review.get("outcome") in TERMINAL) and (manager,u) not in known:
                configured={"id":key,"url":u,"title":None,"topic":"strategia","score":100,
                    "source_type":"official","configured_primary":True,
                    "configuration_only":True,"date_hint_only":False,
                    "discovery_fingerprint":None,"first_seen":None,"last_seen":None}
        if configured or ranked:
            lead=configured or next(iter(unique.values()))
            # A fetched registered secondary article outranks an inaccessible configuration-only pointer.
            if configured and configured.get("configuration_only"):
                observed_secondary=next((x for x in unique.values() if urlsplit(x["url"]).hostname in set(cfg.get("secondary_hosts",[])) and clean(x["url"]) in {clean(u) for u in cfg.get("fallback",[]) }),None)
                if observed_secondary:lead=observed_secondary
            selected=[lead]
            for family,docs in families.items():
                if family==lead["topic"]:continue
                best=docs[0]
                if clean(best["url"])==clean(lead["url"]):continue
                if best["date_hint_only"] and best["source_type"]=="official":
                    selected.append(best)
            # If no official source is available, a strong attributable
            # secondary document may serve as lead, subject to human/AI reading.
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
