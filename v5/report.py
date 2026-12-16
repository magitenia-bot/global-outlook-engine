"""Produce a transparent shadow-only archive coverage report."""
import argparse,html,json,sqlite3,tempfile
from pathlib import Path
from collections import Counter
from bootstrap import rebuild
from datetime import datetime
from zoneinfo import ZoneInfo
def report(root,output):
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/"shadow.db"
        meta=rebuild(root,db)
        with sqlite3.connect(db) as c:
            roster=[x[0] for x in c.execute("SELECT manager FROM roster ORDER BY manager")]
            records=[json.loads(x[0]) for x in c.execute("SELECT payload FROM legacy")]
        counts=Counter(x["fields"]["manager"] for x in records if not x["quarantined"])
        pending=Counter(x["raw_fields"][1] for x in records if x["quarantined"])
        rows="".join(f"<tr><td>{html.escape(m)}</td><td>{counts[m]}</td><td>{pending[m]}</td></tr>" for m in roster)
        stamp=datetime.now(ZoneInfo("Europe/Rome")).isoformat()
        output.write_text(f"""<!doctype html><html lang="it"><meta charset="utf-8"><title>Global Outlook 5 — Shadow</title><style>body{{font:16px system-ui;max-width:1000px;margin:40px auto;padding:20px}}h1{{color:#16304c}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #ccc;text-align:left}}th{{background:#16304c;color:white;position:sticky;top:0}}</style><h1>Global Outlook 5 — diagnostica</h1><p>{stamp}</p><p>Solo archivio storico; nessuna nuova ricerca o consensus certificato.</p><p>Record: {meta['legacy_rows']} — quarantena: {meta['quarantined_rows']}</p><table><thead><tr><th>Gestore</th><th>Record conformi</th><th>Quarantena</th></tr></thead><tbody>{rows}</tbody></table></html>""",encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    report(a.root,a.output)
