"""Build shadow consensus from explicitly reviewed immutable documents."""
import argparse,json,sqlite3
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from collections import Counter
from plan import recorded_attempts
from pathlib import Path
from consensus import consensus
from static_views import legacy_records, select_active, window_status, MAX_VIEW_AGE_DAYS
from evidence import validate, validate_view
from ingest import ingest
def run(db_path, directory,today=None):
    today=today or datetime.now(ZoneInfo("Europe/Rome")).date()
    with sqlite3.connect(db_path) as db:
        roster={r[0] for r in db.execute("SELECT manager FROM roster")}
    views=[]; errors=[]; seen=set(); pending=0; view_keys=set()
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
        db.execute("CREATE TABLE IF NOT EXISTS checks(manager TEXT PRIMARY KEY,checked_at TEXT NOT NULL,outcome TEXT NOT NULL)")
        checks={m: {"checked_at": t, "outcome": o} for m,t,o in db.execute("SELECT manager,checked_at,outcome FROM checks")}
        attempts=recorded_attempts(db,datetime.now(timezone.utc))
        historical=[json.loads(p) for p, in db.execute("SELECT payload FROM legacy ORDER BY id")] if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='legacy'").fetchone() else []
    coverage=[dict(manager=m, **checks.get(m, {"checked_at": None, "outcome": "not_checked"}),last_attempt=attempts[m][0].isoformat() if m in attempts else None,attempt_outcome=attempts[m][1] if m in attempts else "not_attempted") for m in sorted(roster)]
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
                lean=doc.get("schema")=="5.1-lean"
                if lean:
                    # Optional fields are not invented. Missing comparability
                    # metadata means descriptive view, not consensus vote.
                    horizon=v.get("horizon")
                    mandate=v.get("mandate") or doc.get("mandate")
                    kind=v.get("view_kind") or "qualitative"
                    comparable=bool(isinstance(horizon,str) and horizon.strip() and horizon!="non specificato" and
                       isinstance(mandate,str) and mandate.strip() and mandate!="non specificato" and
                       kind in ("directional","relative") and (kind!="relative" or v.get("comparator")) and
                       (kind!="directional" or not v.get("comparator")) and not v.get("context_only"))
                    v=dict(v,horizon=horizon or "non specificato",view_kind=kind,comparable=comparable,
                           semantic_review="distinct_verified",semantic_review_note="Lean: fonte e attribuzione verificate; orientamento esplicito.",
                           macro=v.get("macro") or "",micro=v.get("micro") or "",source_type=doc["source_type"])
                e = v.get("evidence_validation") or {}
                explicit = (isinstance(e, dict) and e.get("verified") is True and e.get("explicit_stance") is True and all(isinstance(e.get(k), str) and e[k].strip() for k in ("source_url","locator","source_excerpt","review_note")) and e["source_url"].startswith("https://") and v.get("view_kind") in ("directional","relative") and (v.get("view_kind") != "relative" or bool(v.get("comparator"))) and (v.get("view_kind") != "directional" or not v.get("comparator")) and (v["stance"] != "neutral" or e.get("explicit_neutral") is True))
                if explicit and not v.get("semantic_review") and not v.get("context_only"):
                    v = dict(v, semantic_review="distinct_verified", semantic_review_note=e["review_note"])
                if v.get("semantic_review")!="distinct_verified" or not v.get("semantic_review_note"):
                    pending+=1
                    continue
                # Only an explicitly recorded document mandate may fill a missing view mandate.
                mandate = v.get("mandate") or doc.get("mandate")
                if not isinstance(mandate, str) or not mandate.strip():
                    mandate = None
                # Separate distinct documented claims from rechecks and aliases.
                claim=(doc["manager"],doc["publication_date"],doc.get("team") or "non specificato",mandate,
                       v["asset"],v["horizon"],v["stance"],v.get("view_kind"),v.get("comparator"))
                if claim in view_keys:
                    continue
                view_keys.add(claim)
                views.append(dict(v,manager=doc["manager"],team=doc.get("team") or "non specificato",mandate=mandate,
                                  publication_date=doc["publication_date"],source_url=doc["source_url"],
                                  document_title=doc.get("document_title") or "Titolo non specificato",document_hash=stored_key,
                                  explicit_neutral=v.get("explicit_neutral") is True or (v.get("evidence_validation") or {}).get("explicit_neutral") is True))
        except (ValueError,TypeError,KeyError,OSError) as e:
            errors.append({"document":stored_key,"error":str(e)})
    legacy,archive_audit=legacy_records(historical,roster,today=today)
    candidates=[*legacy,*views]
    age_audit=Counter(window_status(v.get("publication_date"),today) for v in candidates)
    active,superseded=select_active(candidates,today=today)
    return {"documents":len(seen),"pending":pending,"reviewed_candidates":len(views),"errors":errors,
            "consensus":consensus(active,today=today),"analysis_as_of":today.isoformat(),"analysis_cutoff":(today-timedelta(days=MAX_VIEW_AGE_DAYS)).isoformat(),"max_view_age_days":MAX_VIEW_AGE_DAYS,"age_audit":dict(age_audit),"reviewed_views":views,"active_views":active,"static_model":True,
            "legacy_included":bool(legacy),"archive_audit":archive_audit,"superseded":superseded,"coverage":coverage}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--inbox",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(run(a.db,a.inbox),ensure_ascii=False,indent=2))

