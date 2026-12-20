"""Read-only static projection of previously curated and newly verified observations.

Never re-read historical sources or rewrite the archive. The legacy stance is
reused as documented, with its original method; qualitative and allocation
judgments remain distinct. Missing scope never becomes a comparable vote.
"""
import calendar
import re
from collections import defaultdict, Counter
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

ASSETS=("Azionario globale","Azionario USA","Azionario Europa","Azionario emergenti",
        "Governativi USA BT","Governativi USA MLT","Governativi Euro BT","Governativi Euro MLT",
        "Corporate IG USA","Corporate IG Euro","Corporate HY USA","Corporate HY Euro",
        "Obbligazionario emergenti","Oro","EUR/USD","Brent")
ALIASES=(
 ("Azionario",("Azionario globale","Globale")),
 ("Azionario",("Azionario USA","USA generale","Stati Uniti")),
 ("Azionario",("Azionario Europa","Europa generale","Europa")),
 ("Azionario",("Azionario emergenti","Mercati emergenti")),
 ("Obbligazionario",("USA BT","Governativi USA BT","Treasury USA breve termine","Treasury USA brevi","Treasury USA 1–3 anni")),
 ("Obbligazionario",("USA MLT","Governativi USA MLT","Treasury USA lungo termine","Treasury USA lunghi","Treasury USA decennale")),
 ("Obbligazionario",("Euro BT","Governativi Euro BT")),
 ("Obbligazionario",("Euro MLT","Governativi Euro MLT")),
 ("Obbligazionario",("IG USA","Corporate IG USA","Investment grade USA")),
 ("Obbligazionario",("IG Euro","Corporate IG Euro","Corporate IG Europa","Investment grade Euro")),
 ("Obbligazionario",("High yield USA","Corporate HY USA")),
 ("Obbligazionario",("High yield euro","High yield europeo","Corporate HY Euro")),
 ("Obbligazionario",("Debito emergente","Obbligazionario emergenti")),
 ("Materie prime e oro",("Oro",)),("Valute",("EUR/USD",)),("Materie prime",("Brent",)))
MAPPING={(macro.casefold(),a.casefold()):ASSETS[i] for i,(macro,names) in enumerate(ALIASES) for a in names}
MAPPING[("materie prime","oro")]="Oro"

def canonical(v):
    # The published taxonomy: exact aliases only, never expand a sector or relative trade.
    return MAPPING.get((v.get("macro","").strip().casefold(),v.get("micro","").strip().casefold())) or (
           v["asset"] if v.get("asset") in ASSETS else None)

def period(s):
    if re.fullmatch(r"\d{4}-\d{2}",s):
        year,month=map(int,s.split("-"))
        return date(year,month,1),date(year,month,calendar.monthrange(year,month)[1])
    d=date.fromisoformat(s)
    return d,d

MAX_VIEW_AGE_DAYS=40

def window_status(value,today):
    """The entire possible publication interval must be within the rolling window."""
    cutoff=today-timedelta(days=MAX_VIEW_AGE_DAYS)
    try:
        lo,hi=period(value)
    except (ValueError,TypeError,AttributeError,OverflowError):
        return "invalid_date"
    if lo>today:return "future_date"
    if hi<cutoff:return "expired"
    if lo<cutoff:return "ambiguous_cutoff"
    return "eligible"


def legacy_scope(metadata):
    # Extract only explicit recorded horizon / strategy names. No inferred mandate.
    s=metadata.casefold().replace("–","-").replace("—","-")
    patterns=((r"\b6\s*-\s*12\s*mes[ei]\b|\b6\s*-\s*12\s*months\b","6-12 mesi"),
              (r"\b6\s*mesi\s*-\s*3\s*anni\b","6 mesi-3 anni"),
              (r"\b3\s*-\s*5\s*anni\b","3-5 anni"),
              (r"\b(?:anno|orizzonte|scenario|ciclo|prospettica|outlook)\s+(?:del\s+)?2027\b","2027"),
              (r"\b(?:oltre|over)\s+12\s+mesi\b","oltre 12 mesi"),
              (r"\b12\s+mesi\b","12 mesi"),
              (r"\btattic[oa]\s+breve\b","tattico breve"),(r"\btattic[oa]\b","tattico"),
              (r"\bmedio termine\b","medio termine"),(r"\blungo termine\b","lungo termine"),
              (r"\balmeno cinque anni\b","almeno 5 anni"))
    found=next((label for pattern,label in patterns if re.search(pattern,s)),None)
    scope_patterns=((r"\bmulti[ -]asset\b","multi-asset"),
                    (r"\b(?:fixed income|reddito fisso|specialisti reddito fisso)\b","reddito fisso"),
                    (r"\b(?:equities cio|team azionario|equity|equities)\b","azionario"),
                    (r"\bhouse view\b","house view"))
    # "distinct from house view" is not a house-view mandate.
    scope_text=re.sub(r"(?:distint[oa]|divers[oa]|separat[oa])\s+(?:da|dalla|dal)\s+(?:la\s+)?house view","",s)
    scopes={label for pattern,label in scope_patterns if re.search(pattern,scope_text)}
    return found,next(iter(scopes)) if len(scopes)==1 else None

def legacy_records(records,roster,today=None):
    today=today or datetime.now(ZoneInfo("Europe/Rome")).date()
    out=[]; reasons=Counter()
    for rec in records:
        if rec["quarantined"]: reasons["quarantined"]+=1; continue
        r=rec["fields"]
        if r["manager"] not in roster: reasons["outside_roster"]+=1; continue
        if not r.get("evidence","").strip() or not r.get("provenance","").strip():
            reasons["missing_recorded_evidence"]+=1; continue
        try:
            lo,hi=period(r["date"])
            if lo>today: raise ValueError("future")
            u=urlsplit(r["url"])
            if u.scheme!="https" or not u.hostname: raise ValueError("source")
        except (ValueError,TypeError):
            reasons["invalid_date_or_source"]+=1; continue
        if r["stance"] not in ("positive","negative","neutral") or r["method"] not in ("A","Q","S","R","F"):
            reasons["unclassified"]+=1; continue
        evidence=r["evidence"]
        if r["stance"]=="neutral" and (not re.search(r"\bneutral(?:e|ità|ity)?\b",evidence,re.I) or re.search(r"\b(?:non|no|not|nessun[ao]?)\b.{0,35}\bneutral",evidence,re.I)):
            reasons["neutral_not_explicit"]+=1; continue
        # A recorded qualitative judgment is not an allocation or a price prediction.
        kind={"A":"allocation","Q":"qualitative","S":"strategic","R":"relative","F":"fund"}[r["method"]]
        horizon,mandate=legacy_scope(r["limits"]+" | "+r["provenance"])
        context=bool(re.search(r"commento di mercato|solo contesto|non direzionale|nessun giudizio direzionale|non posizione neutrale dichiarata",r["limits"],re.I))
        # R/F are preserved as observations unless an explicit structured comparator/mandate exists.
        comparable=bool(horizon and mandate and kind in ("allocation","qualitative","strategic") and not context)
        out.append(dict(manager=r["manager"],asset=r["asset"],macro=r["macro"],micro=r["micro"],
                        publication_date=r["date"],stance=r["stance"],evidence=evidence,source_url=r["url"],
                        team=r["provenance"],mandate=mandate,horizon=horizon or "non specificato",
                        view_kind=kind,legacy_id=r["id"],origin="legacy",limits=r["limits"],
                        explicit_neutral=r["stance"]=="neutral",semantic_review="distinct_verified",
                        semantic_review_note="Classificazione storica curata; nessuna nuova verifica documentale.",
                        comparable=comparable,context_only=context,canonical_asset=canonical(r)))
    reasons["historical_candidates"]=len(out)
    return out,dict(reasons)

def normalized(v):
    v=dict(v);v.setdefault("origin","new")
    v["canonical_asset"]=canonical(v)
    v["view_kind"]=v.get("view_kind") or "unclassified"
    v["comparable"]=v.get("comparable",bool(v.get("mandate") and v.get("horizon") and v["view_kind"] in ("directional","relative") and (v["view_kind"]!="relative" or v.get("comparator")) and not v.get("context_only")))
    # Legacy test fixtures and previously explicitly reviewed new data with no kind remain isolated.
    return v

def dimension(v):
    # Relative and fund observations lacking a structured scope never substitute a broad signal.
    return (v.get("canonical_asset") or v["asset"],v.get("horizon") or "non specificato",
            v.get("mandate") or "non specificato",v.get("view_kind") or "unclassified",v.get("comparator") or "")

def select_active(views,today=None):
    today=today or datetime.now(ZoneInfo("Europe/Rome")).date()
    buckets=defaultdict(list)
    for raw in views:
        if raw.get("context_only") or raw.get("semantic_review")!="distinct_verified": continue
        v=normalized(raw)
        if v["stance"]=="neutral" and v.get("explicit_neutral") is not True:continue
        try:
            lo,hi=period(v["publication_date"])
            if window_status(v["publication_date"],today)!="eligible": continue
        except (ValueError,TypeError):continue
        buckets[(v["manager"],*dimension(v))].append((lo,hi,v))
    active=[]; discarded=0
    for items in buckets.values():
        latest_start=max(lo for lo,hi,v in items)
        latest=[(lo,hi,v) for lo,hi,v in items if hi>=latest_start]
        discarded+=len(items)-len(latest)
        # Overlapping month-only and exact dates cannot order opposing views.
        stances={v["stance"] for lo,hi,v in latest}
        if len(stances)>1:
            for lo,hi,v in latest:active.append(dict(v,active_conflict=True))
        else:
            chosen=max(latest,key=lambda i:(i[0],i[0]==i[1],i[2].get("origin")=="new",str(i[2].get("legacy_id","")),i[2].get("source_url","")))[2]
            active.append(dict(chosen,active_conflict=False,date_overlap=len({v["publication_date"] for lo,hi,v in latest})>1))
            discarded+=len(latest)-1
    return sorted(active,key=lambda v:(v["manager"],dimension(v),v["publication_date"],v["stance"])),discarded

