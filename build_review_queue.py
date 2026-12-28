#!/usr/bin/env python3
"""Append-only Global Outlook discovery handoff.

Read GitHub monitor candidates and append unseen manager-document pairs to
research_curated/review_queue.csv. NEVER assess, invent or update investment
stances. Preserve every ChatGPT review decision and every validated dataset.
"""
import csv
import datetime as dt
import json
import pathlib
import re
from urllib.parse import urlsplit, urlunsplit

ROOT = pathlib.Path(__file__).resolve().parent
DOCS = ROOT / "research_monitor/discovered_documents.csv"
QUEUE = ROOT / "research_curated/review_queue.csv"
METRICS = ROOT / "research_curated/queue_monitor_metrics.json"
PRIORITIZED = ROOT / "research_curated/prioritized_source_batch.csv"
FIELDS = [
    "candidate_id", "batch", "priority", "found_at_utc", "manager",
    "original_title", "raw_url", "primary_url", "source_type",
    "review_status", "result", "published_date", "added_view_ids", "notes"
]
ZERO_TIME = "1970-01-01T00:00:00+00:00"

def parse_stamp(value):
    """Only real timezone-aware timestamps can advance the event checkpoint."""
    try:
        stamp=dt.datetime.fromisoformat(value.strip().replace("Z","+00:00"))
        return stamp.astimezone(dt.timezone.utc) if stamp.tzinfo else None
    except (ValueError,TypeError,AttributeError,OverflowError):
        return None

def approved_scope():
    scope=json.loads((ROOT/"research_curated/global_outlook_contract.json").read_text(encoding="utf-8"))["research_scope"]
    return set(scope["managers"]),scope.get("aliases",{})

def append_csv(path, records):
    """Keep earlier queue bytes (including malformed legacy rows) unchanged."""
    if not records:return
    with path.open("rb") as f:
        f.seek(-1,2)
        newline=f.read(1) in (b"\n",b"\r")
    with path.open("a",newline="",encoding="utf-8") as f:
        if not newline:f.write("\n")
        csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore").writerows(records)



def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def key(manager, url):
    url=url.strip()
    try:
        p=urlsplit(url)
        url=urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path,p.query,""))
    except ValueError:pass
    return (manager.strip().casefold(),url)


def status_from_metadata(doc):
    """Triage hints only: NOT stance validation or source verification."""
    manager = (doc.get("manager") or "").strip()
    title = (doc.get("title") or "").strip()
    kind = (doc.get("source_type") or "").strip()
    url = (doc.get("document_url") or "").strip()
    lower = title.lower()
    if kind == "registered_source" and not "news.google.com/rss/" in url:
        return "P1", "pending_primary_content", "Registered public source: verify content and publication date"
    if re.search(r"outlook|asset allocation|market view|portfolio strategy|investment view", lower):
        if manager.casefold() in title.casefold():
            return "P1", "pending_primary_content", "Issuer mentioned in title; still unverified"
        return "P2", "pending_attribution", "Potential issuer/title mismatch; resolve original URL"
    return "P3", "pending_screening", "Low-confidence discovery; no inferred financial view"



# This is document-TRIAGE scoring only; no classification of a market stance.
FINISHED = {"validated_primary_document", "source_verified", "rejected_attribution", "duplicate_existing_dataset"}
PENDING = {"pending_primary_content", "pending_screening", "pending_attribution", "pending_specific_document", "pending_publication_date"}

def triage_score(row):
    url = (row.get("primary_url") or row.get("raw_url") or "").lower()
    title = (row.get("original_title") or "").lower()
    score = 0
    if url.startswith("https://") and not any(x in url for x in ("news.google.com", "seekingalpha.com", "finance.yahoo.com", "marketwatch.com")):
        score += 40
    if re.search(r"outlook|asset allocation|market view|weekly|investment view", title):
        score += 15
    year=dt.datetime.now(dt.timezone.utc).year
    if str(year+1) in title:
        score += 15
    elif str(year) in title:
        score += 10
    if row.get("priority") == "P1":
        score += 20
    elif row.get("priority") == "P2":
        score += 8
    if row.get("review_status") == "pending_primary_content":
        score += 6
    return score

def write_prioritized_queue(records, allowed=None, aliases=None):
    aliases=aliases or {}
    pending = [r for r in records if r.get("review_status") in PENDING and
               (allowed is None or aliases.get(r.get("manager"),r.get("manager")) in allowed)]
    prioritized = sorted(pending, key=lambda r: (-triage_score(r), r.get("candidate_id") or ""))
    cols = ["candidate_id", "manager", "original_title", "raw_url",
            "primary_url", "priority", "triage_score", "review_status"]
    PRIORITIZED.parent.mkdir(parents=True, exist_ok=True)
    with PRIORITIZED.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for r in prioritized:
            writer.writerow({k: (triage_score(r) if k == "triage_score" else r.get(k, "")) for k in cols})
    return len(prioritized)


def main():
    old = read_csv(QUEUE)
    events = read_csv(DOCS)
    if not old:
        # An empty/missing queue must be explicitly seeded by a research
        # session; do not silently import thousands of legacy events.
        raise SystemExit("Queue baseline missing; refusing to bootstrap from the whole archive")
    now=dt.datetime.now(dt.timezone.utc)
    allowed,aliases=approved_scope()
    stamps=[parse_stamp(r.get("found_at_utc")) for r in old]
    valid=[stamp for stamp in stamps if stamp is not None and stamp<=now]
    if not valid:
        raise SystemExit("No valid baseline timestamp; refusing to import legacy events")
    cutoff=max(valid)
    invalid_dates=len(stamps)-len(valid)
    canonical=lambda name:aliases.get(name,name)
    seen={key(canonical(r.get("manager") or ""),r.get("raw_url") or "") for r in old}
    used_ids={r.get("candidate_id") for r in old}
    additions=[]
    invalid_event_dates=out_of_scope=duplicates=0
    last_event=cutoff
    for doc in sorted(events,key=lambda d:parse_stamp(d.get("found_at_utc")) or parse_stamp(ZERO_TIME)):
        found_at=(doc.get("found_at_utc") or "").strip()
        stamp=parse_stamp(found_at)
        if stamp is None or stamp>now:
            invalid_event_dates+=1
            continue
        if stamp<=cutoff:
            continue
        last_event=max(last_event,stamp)
        manager=canonical((doc.get("manager") or "").strip())
        if manager not in allowed:
            out_of_scope+=1
            continue
        url = (doc.get("document_url") or "").strip()
        if not manager or not url.startswith("https://"):
            continue
        k = key(manager, url)
        if k in seen:
            duplicates+=1
            continue
        seen.add(k)
        date_compact = stamp.strftime("%Y%m%d")
        index = 1
        candidate_id = f"GO-{date_compact}-{index:03d}"
        while candidate_id in used_ids:
            index += 1
            candidate_id = f"GO-{date_compact}-{index:03d}"
        used_ids.add(candidate_id)
        priority, review_status, note = status_from_metadata(doc)
        additions.append({
            "candidate_id": candidate_id,
            "batch": "BACKLOG",
            "priority": priority,
            "found_at_utc": found_at,
            "manager": manager,
            "original_title": (doc.get("title") or "")[:240],
            "raw_url": url,
            "primary_url": "",
            "source_type": doc.get("source_type") or "",
            "review_status": review_status,
            "result": "pending",
            "published_date": "",
            "added_view_ids": "",
            "notes": note,
        })
    appended=len(additions)
    append_csv(QUEUE,additions)
    all_rows=old+additions
    scoped=[r for r in all_rows if canonical(r.get("manager")) in allowed]
    prioritized_count = write_prioritized_queue(all_rows,allowed,aliases)
    data = {
        "schema_version": 1,
        "type": "source_discovery_handoff_only",
        "last_event_seen_utc": last_event.isoformat(),
        "valid_queue_cutoff_utc":cutoff.isoformat(),
        "invalid_queue_dates_preserved":invalid_dates,
        "invalid_event_dates":invalid_event_dates,
        "out_of_scope_events_skipped":out_of_scope,
        "duplicate_url_events_skipped":duplicates,
        "total_candidates": len(all_rows),
        "in_scope_candidates":len(scoped),
        "new_candidates_appended": appended,
        "batch_01_candidates": sum(r.get("batch") == "B01" for r in all_rows),
        "unresolved": sum(r.get("review_status") in PENDING for r in scoped),
        "unresolved_all_historical":sum(r.get("review_status") in PENDING for r in all_rows),
        "prioritized_backlog": prioritized_count,
        "verified_primary_documents": sum(r.get("review_status") == "validated_primary_document" for r in scoped),
        "explicit_warning": "No candidate is a validated view without ChatGPT source reading",
    }
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if not METRICS.exists() or METRICS.read_text(encoding="utf-8") != text:
        METRICS.write_text(text, encoding="utf-8")
    print(f"Global Outlook queue: {len(all_rows)} candidates, {appended} newly indexed, {prioritized_count} awaiting documentary review, no stance assignment")


if __name__ == "__main__":
    main()
