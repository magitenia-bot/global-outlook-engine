"""Deterministic triage of discovery metadata, never a new verified view.
All candidate IDs remain in the immutable discovery projection. URL date
tokens and editorial scope are hints; do not infer publication dates or stance.
"""
import calendar
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit,unquote,urldefrag
from zoneinfo import ZoneInfo

TERMINAL={"verified_view","no_new_view","already_reviewed","duplicate","context_only",
          "out_of_window_verified","access_scope_not_eligible","not_relevant","closed_no_view"}
PENDING={"pending_dated_asset_view","access_error","unavailable","pending","source_unavailable"}
NAV={"insights","view","views","news","news-and-insights","investment-insights",
     "market-view-outlook","latest-insights","top-stories","education","webinars-events",
     "monthly-newsletter","outlook","investment-views","research","publications","en","en-int","it-it"}
RELEVANCE=re.compile(r"outlook|asset.allocat|investment.view|market.view|positioning|house.view|"
                     r"fixed.income|equity|equities|credit|bond|market.comment|emerging.market|"
                     r"multi.asset|investment.weekly|market.outlook|strategy",re.I)

def parse_time(value):
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError,TypeError,AttributeError,OverflowError):return None

def month_hint(url):
    path=urlsplit(url).path.lower()
    m=re.search(r"(?:/|[-_])((?:19|20)\d{2})[-_/](0[1-9]|1[0-2])(?:[/_-]|$)",path)
    if not m:return None
    year,month=map(int,m.groups())
    return date(year,month,1),date(year,month,calendar.monthrange(year,month)[1])

def triage_hint(url,today):
    p=urlsplit(url);path=unquote(p.path).lower();last=path.rstrip("/").rsplit("/",1)[-1]
    if not last or last in NAV:return "navigation"
    hint=month_hint(url)
    if hint and hint[1]<today-timedelta(days=40):return "old_url_hint"
    # Exact article-like URL or dated/relevant PDF: priority even without a date
    # only if its path suggests investment commentary. A date-like token is not proof.
    annual=bool(re.search(r"outlook|investment.view|strategy",path) and
                re.search(r"\b(?:"+str(today.year)+"|"+str(today.year+1)+r")\b",path))
    if (RELEVANCE.search(path) and (len(last.split("-"))>=3 or last.endswith(".pdf") or hint)) or annual:
        return "priority"
    if last.endswith(".pdf") or (hint and len(last.split("-"))>=3):return "normal_document"
    return "normal_other"

def load_reviews(root,now):
    rows={};errors=[]
    for f in sorted((root/"research_curated/lite/semantic_reviews").glob("*.json")):
        try:
            data=json.loads(f.read_text(encoding="utf-8"))
            for entry in data.get("records",[]):
                key=entry.get("candidate_id");stamp=parse_time(entry.get("checked_at"))
                if not key or not stamp or stamp>now:continue
                previous=rows.get(key)
                if previous is None or stamp>parse_time(previous["checked_at"]):rows[key]=entry
        except (ValueError,TypeError,OSError,AttributeError):errors.append(f.name)
    return rows,errors

def same_revision(row,review):
    # Direct complete source digest, when available, proves unchanged bytes.
    # An index-page digest is not a document hash. If no direct hash, use the
    # discovery fingerprint only as a review-suppression hint, never as proof.
    body=review.get("document_sha256")
    direct={s.get("source_sha256") for s in row.get("sources",[]) if s.get("direct") and not s.get("truncated")}
    direct.discard(None)
    if body and direct:return direct=={body}  # conflicting complete hashes must reopen
    return bool(review.get("discovery_fingerprint")) and review["discovery_fingerprint"]==row.get("discovery_fingerprint")

def inbox_sources(root,now):
    """Exact manager/URL metadata for review assistance only: never auto-close."""
    result={}
    for path in sorted((root/"research_curated/lite/inbox").glob("*.json")):
        try:
            doc=json.loads(path.read_text(encoding="utf-8"))
            manager,url=doc.get("manager"),doc.get("source_url")
            stamp=parse_time(doc.get("checked_at"))
            if not isinstance(manager,str) or not isinstance(url,str) or not stamp or stamp>now:continue
            key=(manager,urldefrag(url)[0])
            entry={"checked_at":doc["checked_at"],"outcome":doc.get("outcome"),
                   "publication_date":doc.get("publication_date"),"inbox_file":path.name}
            if key not in result or stamp>parse_time(result[key]["checked_at"]):result[key]=entry
        except (ValueError,TypeError,OSError,AttributeError):continue
    return result

def active_coverage(root,today):
    try:
        doc=json.loads((root/"shadow-consensus.json").read_text(encoding="utf-8"))
        if doc.get("analysis_as_of")!=today.isoformat() or not isinstance(doc.get("active_views"),list):return None
        return Counter(v["manager"] for v in doc["active_views"] if isinstance(v.get("manager"),str))
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return None

def fair(rows,coverage):
    by=defaultdict(list)
    for row in rows:by[row["manager"]].append(row)
    for batch in by.values():batch.sort(key=lambda r:(r["first_seen"],r["id"]))
    out=[]
    while by:
        houses=sorted(by,key=lambda m:(coverage.get(m,0) if coverage is not None else 0,by[m][0]["first_seen"],m))
        for m in houses:
            out.append(by[m].pop(0)["id"])
            if not by[m]:del by[m]
    return out

def plan(root,rows,now=None):
    now=now or datetime.now(timezone.utc)
    today=now.astimezone(ZoneInfo("Europe/Rome")).date()
    reviews,errors=load_reviews(root,now);coverage=active_coverage(root,today)
    known=inbox_sources(root,now)
    counts=Counter();groups=defaultdict(list);overdue=[];details={}
    for row in rows:
        hint=triage_hint(row["url"],today)
        external=row.get("incremental_hint") or {}
        title=external.get("title","")
        # A clearly attributed year-outlook title is a triage signal only;
        # aggregator URLs still require primary-source verification.
        if (hint=="normal_other" and external.get("priority")=="P1" and
            RELEVANCE.search(title) and re.search(r"\b(?:"+str(today.year)+"|"+str(today.year+1)+r")\b",title)):
            hint="priority"
        review=reviews.get(row["id"])
        status=hint;since=parse_time(row["first_seen"])
        if review and same_revision(row,review):
            outcome=review.get("outcome");checked=parse_time(review.get("checked_at"))
            if outcome in TERMINAL:
                status="reviewed_current"
            elif outcome in PENDING and now-checked<timedelta(days=7):
                status="retry_cooldown"
            elif outcome in PENDING:
                status="normal_retry";since=checked
        elif review:
            # Changed discovery gives a reason to recheck, but an index hash
            # alone cannot certify changed document bytes. Use last semantic
            # review as the age anchor, so repeated index refreshes cannot
            # perpetually reset the overdue clock.
            since=parse_time(review.get("checked_at")) or since
            if now-since<timedelta(hours=48) and not any(s.get("direct") and not s.get("truncated") for s in row.get("sources",[])):
                status="retry_cooldown"
        counts[status]+=1;groups[status].append(row)
        age=round((now-since).total_seconds()/3600,1) if since and since<=now else None
        details[row["id"]]={"status":status,"url_hint":hint,"age_hours":age,
                            "last_review_outcome":review.get("outcome") if review else None,
                            "existing_inbox_record":known.get((row["manager"],urldefrag(row["url"])[0]))}
        if status=="priority" and age is not None and age>=48:
            overdue.append(row["id"])
    priority=fair(groups["priority"],coverage)
    normal=fair(groups["normal_document"]+groups["normal_other"]+groups["normal_retry"],coverage)
    deferred=fair(groups["navigation"]+groups["old_url_hint"],coverage)
    eligible=priority+normal
    # Daily adaptive target, a workload suggestion not a new task. Keep normal
    # rotation alive even while priority backlog is large.
    n=len(priority)
    high_target=min(n,15)
    normal_target=min(len(normal),max(0,20-high_target),2 if normal else 0)
    if not n:normal_target=min(len(normal),5)
    # Keep a limited fast lane for newly discovered high-priority candidates
    # instead of making them wait behind the entire older backlog. At least
    # ten of fifteen priority slots remain available to the ordinary order.
    fresh=[i for i in priority if details[i]["age_hours"] is not None and details[i]["age_hours"]<48]
    fast=fresh[:min(5,high_target)]
    batch=fast+[i for i in priority if i not in set(fast)][:high_target-len(fast)]+normal[:normal_target]
    return {"schema":1,"generated_at":now.isoformat(),"counts":dict(sorted(counts.items())),
            "coverage_known":coverage is not None,"priority_ids":priority,"normal_ids":normal,
            "deferred_ids":deferred,"eligible_order":eligible,"suggested_batch_ids":batch,"fresh_priority_fast_lane_ids":fast,
            "priority_overdue_48h_ids":overdue,"priority_overdue_48h_count":len(overdue),
            "oldest_priority_hours":max((details[i]["age_hours"] for i in priority if details[i]["age_hours"] is not None),default=None),
            "ledger_errors":errors,"candidate_status":details,
            "eligible_already_in_inbox":sum(details[i]["existing_inbox_record"] is not None for i in eligible),
            "priority_daily_target":high_target,
            "minimum_priority_batches_at_target":((len(priority)+high_target-1)//high_target if high_target else 0),
            "note":"URL hints only; no candidate deleted, no publication date or investment stance inferred. Reviewed/cooldown rows are retained; changed fingerprints reopen."}
