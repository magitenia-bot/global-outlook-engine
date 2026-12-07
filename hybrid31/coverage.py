"""Global Outlook 3.1: resumable coverage ledger and deterministic release gate.
Does not interpret investments, write the approved baseline or send email.
"""
import argparse
import csv
import json
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

GROUPS = (
    ("BlackRock", "J.P. Morgan Asset Management", "Amundi", "PIMCO", "Goldman Sachs Asset Management"),
    ("Morgan Stanley Investment Management", "Vanguard", "Fidelity International", "Fidelity Investments", "Capital Group"),
    ("State Street Investment Management", "UBS Asset Management", "Wellington Management", "T. Rowe Price", "BNP Paribas Asset Management"),
    ("Allianz Global Investors", "DWS", "Schroders", "Pictet Asset Management", "Invesco"),
    ("Franklin Templeton", "PGIM", "Robeco", "Janus Henderson Investors", "M&G Investments"),
    ("HSBC Asset Management", "Ninety One", "Nomura Asset Management", "Eurizon", "Vontobel Asset Management"),
)
MANAGERS = tuple(m for group in GROUPS for m in group)
AGGREGATORS = ("Advisor Perspectives", "We Wealth", "Bluerating", "FocusRisparmio", "AdvisorOnline", "Savvy Investor", "IPE", "Institutional Investor", "Investment Officer", "e-fundresearch", "Portfolio Adviser")
TERMINAL = {"new_views", "no_new_views", "inaccessible"}
def now():
    return datetime.now(timezone.utc).isoformat()
def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    tmp.replace(path)
def initialize(path, baseline):
    ids = list(map(str, baseline["view_ids"]))
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate baseline IDs")
    if Path(path).exists():
        state = load(path)
        if state["baseline_date"] != baseline["date"] or set(state["baseline_ids"]) != set(ids):
            raise ValueError("checkpoint belongs to a different baseline")
        return state
    state = {"schema": "3.1", "baseline_date": baseline["date"], "baseline_ids": ids,
             "created_at": now(), "managers": {m: {"status": "pending"} for m in MANAGERS},
             "aggregators": {a: {"status": "pending"} for a in AGGREGATORS}}
    save(path,state)
    return state
def valid_manager(row):
    status = row.get("status")
    attempts = row.get("attempts", [])
    if status not in TERMINAL or not attempts or not all(a.get("url") and a.get("result") and a.get("checked_at") for a in attempts):
        return False
    if status == "inaccessible":
        return bool(row.get("alternative_attempted") or row.get("alternative_unavailable_reason")) and not row.get("new_view_ids")
    documents = row.get("documents", [])
    if not documents or not all(d.get("url") and d.get("source_date") and d.get("team") and d.get("evidence_reference") and d.get("original_read") is True for d in documents):
        return False
    ids = row.get("new_view_ids", [])
    return bool(ids) if status == "new_views" else not ids
def valid_aggregator(row):
    return row.get("status") in {"checked", "inaccessible"} and bool(row.get("url") and row.get("checked_at") and row.get("outcome"))
def evaluate(state):
    missing = [m for m in MANAGERS if not valid_manager(state["managers"].get(m, {}))]
    aggregators_missing = [a for a in AGGREGATORS if not valid_aggregator(state["aggregators"].get(a, {}))]
    ids = [str(i) for m in MANAGERS for i in state["managers"].get(m, {}).get("new_view_ids", [])]
    duplicate_ids = sorted(i for i,n in Counter(ids).items() if n>1)
    old_ids = sorted(set(ids) & set(state["baseline_ids"]))
    ready = not (missing or aggregators_missing or duplicate_ids or old_ids)
    return {"research_ready": ready, "managers_complete": 30-len(missing), "managers_missing": missing,
            "aggregators_complete": len(AGGREGATORS)-len(aggregators_missing), "aggregators_missing": aggregators_missing,
            "duplicate_new_ids": duplicate_ids, "reused_baseline_ids": old_ids,
            "new_view_count": len(set(ids)), "next_group": next((n for n,g in enumerate(GROUPS,1) if any(m in missing for m in g)),None),
            "publication_authorized": False}
def additions(old_rows,new_rows):
    def sets(rows):
        return {str(r["id"]) for r in rows}, {r["manager"].strip() for r in rows}
    old_ids, old_m = sets(old_rows)
    new_ids, new_m = sets(new_rows)
    if not old_ids <= new_ids:
        raise ValueError("historical view IDs lost")
    return {"managers_added":len(new_m-old_m),"views_added":len(new_ids-old_ids)}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("checkpoint",type=Path)
    p.add_argument("--baseline",type=Path)
    args=p.parse_args()
    state=initialize(args.checkpoint,load(args.baseline)) if args.baseline else load(args.checkpoint)
    result=evaluate(state)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result["research_ready"] else 2)
if __name__=="__main__":
    main()
