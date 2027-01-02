"""Build a compact discovery queue, never a semantic view or a publication gate."""
import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from review_plan import plan,parse_time
from datetime import datetime,timezone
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

MAIN_PENDING={"pending_primary_content","pending_screening","pending_attribution","pending_specific_document","pending_publication_date"}
def merge_incremental(root,entries,path,now):
    """Use main's recovered public discovery queue as an additional input.
    Never copy semantic decisions or claim an aggregator is a primary document.
    """
    counts={"added":0,"matched":0,"excluded":0}
    if path is None:return counts
    policy=json.loads((root/"research_curated/lite/research_priority_v1.json").read_text(encoding="utf-8"))
    managers={m for tier in policy["tiers"] for m in tier["managers"]}
    aliases={"Janus Henderson":"Janus Henderson Investors","Vontobel":"Vontobel Asset Management","Eurizon Asset Management":"Eurizon"}
    with path.open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream):
            m=aliases.get(row.get("manager"),row.get("manager"))
            stamp=parse_time(row.get("found_at_utc"))
            if m not in managers or not stamp or stamp>now or row.get("review_status") not in MAIN_PENDING:
                counts["excluded"]+=1;continue
            try:url=canonical(row.get("primary_url") or row.get("raw_url") or "")
            except ValueError:url=None
            if not url:counts["excluded"]+=1;continue
            key=(m,url)
            # Exact matching does not change the v5 discovery fingerprint of a
            # previously reviewed candidate. It only supplies an extra hint.
            metadata={"id":row["candidate_id"],"title":(row.get("original_title") or "")[:240],
                      "priority":row.get("priority"),"source_type":row.get("source_type")}
            if key in entries:
                entries[key]["incremental_hint"]=metadata
                counts["matched"]+=1
                continue
            when=stamp.isoformat()
            entries[key]={"id":digest(key),"manager":m,"url":url,"first_seen":when,
                          "last_seen":when,"occurrences":1,"incremental_hint":metadata,
                          "sources":{"incremental:"+row["candidate_id"]:{
                              "receipt":"main:"+row["candidate_id"],"checked_at":when,
                              "source_url":row.get("raw_url") or url,"source_sha256":None,
                              "truncated":False,"direct":False}}}
            counts["added"]+=1
    return counts

def build(root,incremental_queue=None,now=None):
    now=now or datetime.now(timezone.utc)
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
    incremental_stats=merge_incremental(root,entries,incremental_queue,now)
    occurrences+=incremental_stats["added"]
    result = []
    for e in entries.values():
        e["sources"] = [s for _,s in sorted(e["sources"].items())]
        e["discovery_fingerprint"] = digest([{k:v for k,v in s.items() if k not in ("receipt","checked_at")} for s in e["sources"]])
        e["review_priority"] = priority_hint(e["url"])
        result.append(e)
    result.sort(key=lambda e: (e["last_seen"], e["manager"], e["url"]), reverse=True)
    assert sum(e["occurrences"] for e in result) == occurrences
    assert len({e["id"] for e in result}) == len(result)
    return {"schema": 1, "review_plan": plan(root,result,now), "latest_source_coverage_24h":latest_coverage, "incremental_handoff":incremental_stats, "note": "Discovery only; index hashes are not document hashes. No semantic validation, date inference, deletion or promotion.", "receipt_ids": receipts, "occurrences": occurrences, "unique_candidates": len(result), "source_errors": errors, "review_order": fair_review_order(result), "candidates": result}

def compact_batch(queue):
    p=queue["review_plan"]
    ids=set(p["suggested_batch_ids"])
    review={k:v for k,v in p.items() if k not in {"candidate_status","priority_ids","normal_ids","deferred_ids","eligible_order"}}
    review["priority_count"]=len(p["priority_ids"])
    review["normal_count"]=len(p["normal_ids"])
    review["selected_priority_ids"]=[i for i in p["suggested_batch_ids"] if i in set(p["priority_ids"])]
    review["selected_normal_ids"]=[i for i in p["suggested_batch_ids"] if i in set(p["normal_ids"])]
    review["candidate_status"]={i:p["candidate_status"][i] for i in p["suggested_batch_ids"]}
    return {"schema":1,"note":"Compact review input; full discovery queue retains all candidate IDs and source receipts.",
            "unique_candidates":queue["unique_candidates"],"incremental_handoff":queue["incremental_handoff"],
            "latest_source_coverage_24h":queue["latest_source_coverage_24h"],"review_plan":review,
            "candidates":[r for r in queue["candidates"] if r["id"] in ids]}

def write_atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--incremental-queue",type=Path)
    p.add_argument("--batch-output",type=Path)
    p.add_argument("--focus-receipt",type=Path)
    p.add_argument("--focus-gate",type=Path)
    args=p.parse_args()
    q=build(args.root,args.incremental_queue)
    lean_path=args.root/"v5/lean_sources.json"
    if lean_path.exists() and args.batch_output:
        from lean_plan import build as lean_build
        config=json.loads(lean_path.read_text(encoding="utf-8"))["managers"]
        config={m:v for m,v in config.items() if m in ["Allianz Global Investors","Amundi","BNP Paribas Asset Management","BlackRock","Capital Group","Eurizon","Fidelity International","Franklin Templeton","Goldman Sachs Asset Management","HSBC Asset Management","Invesco","J.P. Morgan Asset Management","Morgan Stanley Investment Management","PIMCO","Pictet Asset Management","State Street Investment Management","Vanguard"]}
        batch=lean_build(args.root,q["candidates"],config)
        batch["latest_source_coverage_24h"]=q["latest_source_coverage_24h"]
        batch["incremental_handoff"]=q["incremental_handoff"]
        if args.focus_receipt and args.focus_gate and args.focus_receipt.exists() and args.focus_gate.exists():
            from lean_plan import clean
            focus=json.loads(args.focus_receipt.read_text(encoding="utf-8"))
            gate=json.loads(args.focus_gate.read_text(encoding="utf-8"))
            if gate.get("applied") is True and focus.get("managers_attempted")==17:
                # A parsed table does not establish that the remaining prose was read.
                # Preserve candidate documents for a first cumulative semantic review.
                for dossier in batch["dossiers"]:
                    m=dossier["manager"]
                    dossier["deterministic_review"]=[{"url":d["source_url"],"checked_assets":[v["asset"] for v in d["views"]],"publication_date":d["publication_date"],"review_only_unresolved":not bool(gate.get("ambiguous"))} for d in focus["documents"] if d["manager"]==m]
                    outcomes={clean(r["url"]):r["outcome"] for r in focus["results"] if r["manager"]==m}
                    for d in dossier["documents"]:
                        d["deterministic_outcome"]=outcomes.get(clean(d["url"]),"not_checked")
                    if not dossier["documents"]:dossier["status"]="source_check_if_needed"
                batch["documents_selected"]=sum(len(d["documents"]) for d in batch["dossiers"])
                batch["managers_with_documents"]=sum(bool(d["documents"]) for d in batch["dossiers"])
                batch["focus_validation"]={"run_id":focus["run_id"],"validated_views":focus["validated_views"],"gate":gate}
                batch["notes"]+=" Focus: consultare deterministic_review; non rivalidare le righe già verificate e accettate dal gate. Leggere integralmente i nuovi documenti effettivi una sola volta, anche con zero view deterministiche o tabelle parziali; non duplicare le view già verificate. Gli indici sono solo puntatori."
        # The historical full queue is preserved; receipts and main queue
        # retain every discovery. Only the small operational dossier changes.
        write_atomic(args.batch_output,batch)
        print(json.dumps({k:batch[k] for k in ("mode","managers","documents_selected","discovery_candidates","triage_counts")}))
    else:
        write_atomic(args.output,q)
        if args.batch_output:write_atomic(args.batch_output,compact_batch(q))
        print(json.dumps({k:q[k] for k in ("occurrences","unique_candidates","incremental_handoff")}))
