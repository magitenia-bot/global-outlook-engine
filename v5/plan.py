"""Shadow research scheduling. No production writes."""
import sqlite3, json, argparse
from datetime import datetime, timezone
from pathlib import Path

def plan(db, limit=15, now=None):
    now=now or datetime.now(timezone.utc)
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE IF NOT EXISTS checks(manager TEXT PRIMARY KEY, checked_at TEXT NOT NULL, outcome TEXT NOT NULL)")
        rows=c.execute("SELECT r.manager,r.days,c.checked_at FROM roster r LEFT JOIN checks c USING(manager)").fetchall()
    result=[]
    for manager,days,last in rows:
        ratio=(now-datetime.fromisoformat(last)).total_seconds()/86400/days if last else None
        if ratio is None or ratio>=1:
            result.append(dict(manager=manager,frequency_days=days,last_check=last,overdue_ratio=ratio))
    return sorted(result,key=lambda x:(x["overdue_ratio"] is not None,-(x["overdue_ratio"] or 0),x["last_check"] or "",x["manager"]))[:limit]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--limit",type=int,default=15)
    a=p.parse_args()
    print(json.dumps(plan(a.db,a.limit),ensure_ascii=False,indent=2))
