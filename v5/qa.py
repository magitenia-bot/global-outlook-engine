"""Read-only shadow QA; never publish or mutate the legacy archive."""
import argparse, json, sqlite3, tempfile
from pathlib import Path
from bootstrap import rebuild
from plan import plan

def run(root):
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/"shadow.sqlite"
        first=rebuild(root,db)
        second=rebuild(root,db)
        if first!=second: raise RuntimeError("Non-idempotent bootstrap")
        with sqlite3.connect(db) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise RuntimeError("SQLite integrity failure")
            count=c.execute("SELECT COUNT(*) FROM legacy").fetchone()[0]
        if count!=first["legacy_rows"]: raise RuntimeError("Row loss")
        queue=plan(db,30)
        if len(queue)!=30: raise RuntimeError("Incomplete initial roster")
        return {"mode":"shadow","archive":first,"initial_queue":queue,"production_modified":False,"research_executed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    a=p.parse_args()
    print(json.dumps(run(a.root),ensure_ascii=False,indent=2))
