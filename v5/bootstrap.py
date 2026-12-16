import argparse, csv, hashlib, io, json, sqlite3
from pathlib import Path
from datetime import datetime, timezone

def rebuild(root, target):
    raw = (root / "research_curated/current_views.csv").read_bytes()
    policy = json.loads((root / "research_curated/lite/research_priority_v1.json").read_text())
    roster = [(m,t["days"]) for t in policy["tiers"] for m in t["managers"]]
    if len(roster)!=30 or len({m for m,d in roster})!=30:
        raise ValueError("Invalid roster")
    reader=csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
    header=next(reader)
    if header[0]!="id": raise ValueError("Invalid archive header")
    rows=list(reader)
    if any(len(row)!=len(header) for row in rows): raise ValueError("Malformed archive width")
    ids=[int(row[0]) for row in rows]
    if len(set(ids))!=len(ids): raise ValueError("Duplicate historical IDs")
    with sqlite3.connect(target) as db:
        db.executescript("CREATE TABLE IF NOT EXISTS legacy(id INTEGER PRIMARY KEY, payload TEXT NOT NULL); CREATE TABLE IF NOT EXISTS roster(manager TEXT PRIMARY KEY, days INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);")
        db.execute("DELETE FROM legacy")
        db.execute("DELETE FROM roster")
        db.executemany("INSERT INTO legacy VALUES (?,?)", [(i,json.dumps(dict(zip(header,row)),ensure_ascii=False)) for i,row in zip(ids,rows)])
        db.executemany("INSERT INTO roster VALUES (?,?)",roster)
        db.execute("INSERT OR REPLACE INTO metadata VALUES (?,?)",("archive_sha256",hashlib.sha256(raw).hexdigest()))
    return {"legacy_rows":len(rows),"roster":len(roster),"archive_sha256":hashlib.sha256(raw).hexdigest()}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--db",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(rebuild(a.root,a.db)))
