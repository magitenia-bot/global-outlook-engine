"""Shadow research scheduling. No production writes.

Successful checks govern due dates. Recorded attempts (including partial and
unsuccessful ones) govern rotation only: they never certify research coverage.
"""
import sqlite3, json, argparse
from datetime import datetime, timezone
from pathlib import Path

def aware(value):
    """Parse only real, timezone-aware observation times, normalized to UTC."""
    if not isinstance(value, str):
        return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo is not None else None
    except (ValueError,TypeError,OverflowError):
        return None

def recorded_attempts(c, now):
    """Latest timestamped document attempt per manager; never infer completion."""
    result={}
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'").fetchone():
        for key,payload in c.execute("SELECT hash,payload FROM documents ORDER BY hash"):
            try:
                doc=json.loads(payload)
                m=doc.get("manager")
                stamp=aware(doc.get("checked_at"))
                if not isinstance(m,str) or stamp is None or stamp>now:
                    continue
                outcome=doc.get("outcome") or "outcome_not_recorded"
                if not isinstance(outcome,str):
                    outcome="outcome_not_recorded"
                # Deterministic if multiple observations have the same timestamp.
                candidate=(stamp,key,outcome)
                if m not in result or candidate[:2]>result[m][:2]:
                    result[m]=candidate
            except (ValueError,TypeError,AttributeError):
                continue
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_attempts'").fetchone():
        for key,m,checked,outcome in c.execute("SELECT run_id,manager,checked_at,outcome FROM research_attempts"):
            stamp=aware(checked)
            if stamp is None or stamp>now: continue
            candidate=(stamp,key,outcome)
            if m not in result or candidate[:2]>result[m][:2]: result[m]=candidate
    return {m:(v[0],v[2]) for m,v in result.items()}

def plan(db, limit=15, now=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Planning time must include timezone")
    now=now.astimezone(timezone.utc)
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE IF NOT EXISTS checks(manager TEXT PRIMARY KEY, checked_at TEXT NOT NULL, outcome TEXT NOT NULL)")
        rows=c.execute("SELECT r.manager,r.days,c.checked_at,c.outcome FROM roster r LEFT JOIN checks c USING(manager)").fetchall()
        attempts=recorded_attempts(c,now)
    result=[]
    for manager,days,last,status in rows:
        success=aware(last)
        if success is not None and success>now:
            success=None
        ratio=(now-success).total_seconds()/86400/days if success is not None else None
        if ratio is not None and ratio<1:
            continue
        attempt, outcome=attempts.get(manager,(None,None))
        if success is not None and (attempt is None or attempt < success):
            attempt,outcome=success,status
        result.append(dict(manager=manager,frequency_days=days,
                           last_check=success.isoformat() if success else None,
                           overdue_ratio=ratio,
                           last_attempt=attempt.isoformat() if attempt else None,
                           attempt_outcome=outcome))
    # Never attempted managers first, then the oldest attempts. Failed/partial
    # research remains due but cannot monopolize the front of the queue.
    return sorted(result,key=lambda x:(x["last_attempt"] is not None,
                  x["last_attempt"] or "", x["frequency_days"],
                  -(x["overdue_ratio"] or 0), x["manager"]))[:limit]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--limit",type=int,default=15)
    a=p.parse_args()
    print(json.dumps(plan(a.db,a.limit),ensure_ascii=False,indent=2))
