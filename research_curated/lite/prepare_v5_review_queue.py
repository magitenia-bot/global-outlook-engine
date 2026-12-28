"""Build a compact discovery queue, never a semantic view or a publication gate."""
import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from review_plan import plan
from urllib.parse import urldefrag, urlsplit

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def canonical(url):
    url = urldefrag(url)[0]
    p = urlsplit(url)
    return url if p.scheme == "https" and p.hostname and not p.username and not p.password else None

def priority_hint(url):
    # URL metadata is a triage hint, never a document publication date.
    p=urlsplit(url)
    path=p.path.lower().rstrip("/")
    last=path.rsplit("/",1)[-1]
    if re.search(r"/20\d{2}/(?:0[1-9]|1[0-2])(?:/|$)",path) or path.endswith(".pdf"):
        return 2
    if len(last.split("-"))>=3 and re.search(r"outlook|insight|market|allocat|commentar|view|fixed-income|equity",path):
        return 1
    return 0

def fair_review_order(rows):
    # Interleave houses, prioritizing document-looking URLs over navigation.
    by_house=defaultdict(list)
    for row in rows:
        by_house[row["manager"]].append(row)
    for batch in by_house.values():
        batch.sort(key=lambda e:(e["review_priority"], e["last_seen"],e["url"]), reverse=True)
    order=[]
    while by_house:
        houses=sorted(by_house,key=lambda m:(by_house[m][0]["review_priority"],by_house[m][0]["last_seen"],m),reverse=True)
        for house in houses:
            order.append(by_house[house].pop(0)["id"])
            if not by_house[house]: del by_house[house]
    return order

def build(root):
    entries, errors, receipts = {}, [], []
    occurrences = 0
    latest_coverage = None
    latest_stamp = ""
    for path in sorted((root / "v5/research_runs").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rid = data["run_id"]
        receipts.append(rid)
        # New receipts expose a rolling source-access diagnostic. Older receipts
        # are immutable and may not have this optional metadata.
        stamp=max((m["checked_at"] for m in data["managers"]),default="")
        if data.get("coverage_24h") is not None and stamp>latest_stamp:
            latest_coverage={**data["coverage_24h"],"receipt_id":rid,"checked_at":stamp}
            latest_stamp=stamp
        for manager in data["managers"]:
            name, when = manager["manager"], manager["checked_at"]
            for source in manager["sources"]:
                if source["status"] != "candidate_review_required":
                    errors.append({"manager": name, "url": source["url"], "checked_at": when, "receipt": rid, "status": source["status"]})
                    continue
                direct = canonical(source.get("resolved_url", source["url"]))
                urls = {canonical(u) for u in [direct or source["url"], *source.get("candidate_urls", [])]}
                for url in sorted(urls - {None}):
                    occurrences += 1
                    key = (name, url)
                    e = entries.setdefault(key, {"id": digest(key), "manager": name, "url": url, "first_seen": when, "last_seen": when, "occurrences": 0, "sources": {}})
                    e["first_seen"] = min(e["first_seen"], when)
                    e["last_seen"] = max(e["last_seen"], when)
                    e["occurrences"] += 1
                    src = source["url"]
                    record = {"receipt": rid, "checked_at": when, "source_url": src, "source_sha256": source.get("content_sha256"), "truncated": bool(source.get("truncated")), "direct": url == direct}
                    if src not in e["sources"] or (when, rid) > (e["sources"][src]["checked_at"], e["sources"][src]["receipt"]):
                        e["sources"][src] = record
    result = []
    for e in entries.values():
        e["sources"] = [s for _,s in sorted(e["sources"].items())]
        e["discovery_fingerprint"] = digest([{k:v for k,v in s.items() if k not in ("receipt","checked_at")} for s in e["sources"]])
        e["review_priority"] = priority_hint(e["url"])
        result.append(e)
    result.sort(key=lambda e: (e["last_seen"], e["manager"], e["url"]), reverse=True)
    assert sum(e["occurrences"] for e in result) == occurrences
    assert len({e["id"] for e in result}) == len(result)
    return {"schema": 1, "review_plan": plan(root,result), "latest_source_coverage_24h":latest_coverage, "note": "Discovery only; index hashes are not document hashes. No semantic validation, date inference, deletion or promotion.", "receipt_ids": receipts, "occurrences": occurrences, "unique_candidates": len(result), "source_errors": errors, "review_order": fair_review_order(result), "candidates": result}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("."))
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    q = build(args.root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(q, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(args.output)
    print(json.dumps({k:q[k] for k in ("occurrences","unique_candidates")}))
