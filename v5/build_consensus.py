"""Build shadow consensus from explicitly reviewed immutable documents."""
import argparse,json,sqlite3
from pathlib import Path
from consensus import consensus
from evidence import validate, validate_view
from ingest import ingest
def run(db_path, directory):
    with sqlite3.connect(db_path) as db:
        roster={r[0] for r in db.execute("SELECT manager FROM roster")}
    views=[]; errors=[]; seen=set(); pending=0
    for p in sorted(directory.glob("*.json")):
        try:
            doc=json.loads(p.read_text(encoding="utf-8"))
            key=validate(doc,roster)
            ingest(db_path,doc)
        except (ValueError,TypeError,KeyError,OSError) as e:
            errors.append({"file":p.name,"error":str(e)})
    with sqlite3.connect(db_path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS documents(hash TEXT PRIMARY KEY,payload TEXT NOT NULL)")
        stored=db.execute("SELECT hash,payload FROM documents ORDER BY hash").fetchall()
    for stored_key,payload in stored:
        try:
            doc=json.loads(payload)
            key=validate(doc,roster)
            if key in seen: continue
            seen.add(key)
            for ordinal, v in enumerate(doc["views"]):
                try:
                    validate_view(doc,v)
                except (ValueError,TypeError,KeyError,AttributeError) as e:
                    errors.append({"document":stored_key,"ordinal":ordinal,"error":str(e)})
                    continue
                if v.get("semantic_review")!="distinct_verified" or not v.get("semantic_review_note"):
                    pending+=1
                    continue
                views.append(dict(v,manager=doc["manager"],team=doc["team"],publication_date=doc["publication_date"],explicit_neutral=v.get("explicit_neutral") is True or v.get("evidence_validation",{}).get("explicit_neutral") is True))
        except (ValueError,TypeError,KeyError,OSError) as e:
            errors.append({"document":stored_key,"error":str(e)})
    return {"documents":len(seen),"pending":pending,"reviewed_candidates":len(views),"errors":errors,"consensus":consensus(views),"legacy_included":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--inbox",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(run(a.db,a.inbox),ensure_ascii=False,indent=2))
