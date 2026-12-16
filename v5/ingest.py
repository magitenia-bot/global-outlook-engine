"""Persist validated documents in a rebuildable shadow database."""
import json, sqlite3
from evidence import validate
from datetime import datetime

def ingest(db_path, doc):
    with sqlite3.connect(db_path, timeout=30) as db:
        db.execute("BEGIN IMMEDIATE")
        roster={r[0] for r in db.execute("SELECT manager FROM roster")}
        key=validate(doc,roster)
        checked=datetime.fromisoformat(doc["checked_at"].replace("Z","+00:00"))
        if checked.tzinfo is None: raise ValueError("Timezone required")
        db.execute("CREATE TABLE IF NOT EXISTS documents(hash TEXT PRIMARY KEY,payload TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS checks(manager TEXT PRIMARY KEY,checked_at TEXT NOT NULL,outcome TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS candidates(hash TEXT NOT NULL, ordinal INTEGER NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(hash,ordinal))")
        inserted=db.execute("INSERT OR IGNORE INTO documents VALUES (?,?)",(key,json.dumps(doc,ensure_ascii=False))).rowcount
        if inserted:
            for i,v in enumerate(doc["views"]):
                db.execute("INSERT INTO candidates VALUES (?,?,?,?)",(key,i,json.dumps(v,ensure_ascii=False),"pending_semantic_review"))
        if doc.get("outcome") in ("checked","no_view","duplicate","validated"):
            db.execute("INSERT INTO checks VALUES (?,?,?) ON CONFLICT(manager) DO UPDATE SET checked_at=excluded.checked_at,outcome=excluded.outcome WHERE excluded.checked_at>checks.checked_at",(doc["manager"],checked.isoformat(),doc["outcome"]))
        return {"hash":key,"inserted":bool(inserted),"pending":len(doc["views"]) if inserted else 0}
