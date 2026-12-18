"""Produce a transparent shadow-only archive coverage report."""
import argparse,html,json,sqlite3,tempfile
from pathlib import Path
from collections import Counter
from bootstrap import rebuild
from datetime import datetime
from zoneinfo import ZoneInfo
def report(root,output,consensus_path=None):
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/"shadow.db"
        meta=rebuild(root,db)
        with sqlite3.connect(db) as c:
            roster=[x[0] for x in c.execute("SELECT manager FROM roster ORDER BY manager")]
            records=[json.loads(x[0]) for x in c.execute("SELECT payload FROM legacy")]
        counts=Counter(x["fields"]["manager"] for x in records if not x["quarantined"])
        pending=Counter(x["raw_fields"][1] for x in records if x["quarantined"])
        rows="".join(f"<tr><td>{html.escape(m)}</td><td>{counts[m]}</td><td>{pending[m]}</td></tr>" for m in roster)
        summary="<p>Consensus non disponibile.</p>"
        if consensus_path is not None:
            data=json.loads(consensus_path.read_text(encoding="utf-8"))
            cells=[]
            for v in data["consensus"]:
                if v["votes"] != v["positive"]+v["neutral"]+v["negative"]:
                    raise ValueError("Consensus incoerente")
                cells.append("<tr>"+"".join("<td>"+html.escape(str(v[k]))+"</td>" for k in ("asset","horizon","comparator","team","positive","neutral","negative","votes","conflicts"))+"</tr>")
            summary=f"<h2>Consensus shadow</h2><p>Documenti: {data['documents']} — candidati revisionati: {data['reviewed_candidates']} — in attesa: {data['pending']} — errori: {len(data['errors'])}. Archivio storico escluso dal consensus.</p>"
            summary+="<table><thead><tr><th>Asset</th><th>Orizzonte</th><th>Comparatore</th><th>Team</th><th>Positivi</th><th>Neutrali</th><th>Negativi</th><th>Voti</th><th>Conflitti</th></tr></thead><tbody>"+"".join(cells)+"</tbody></table>" if cells else "<p>Nessun voto comparabile disponibile.</p>"
            coverage=data.get("coverage", [])
            if len(coverage)!=len(roster) or {v["manager"] for v in coverage}!=set(roster):
                raise ValueError("Copertura gestori incoerente")
            today=datetime.now(ZoneInfo("Europe/Rome")).date()
            coverage_rows=[]
            for v in coverage:
                checked=v.get("checked_at")
                age=(today-datetime.fromisoformat(checked).date()).days if checked else None
                freshness="n.d." if age is None else ("obsoleto" if age>1 else "recente")
                coverage_rows.append("<tr>"+"".join("<td>"+html.escape(str(x))+"</td>" for x in (v["manager"],checked or "n.d.",v["outcome"],freshness))+"</tr>")
            summary+="<h2>Copertura ricerca</h2><p>Ultima verifica registrata, non copertura completa delle fonti. Obsoleto: oltre un giorno.</p><table><thead><tr><th>Gestore</th><th>Verifica</th><th>Esito</th><th>Aggiornamento</th></tr></thead><tbody>"+"".join(coverage_rows)+"</tbody></table>"
        stamp=datetime.now(ZoneInfo("Europe/Rome")).isoformat()
        output.write_text(f"""<!doctype html><html lang="it"><meta charset="utf-8"><title>Global Outlook 5 — Shadow</title><style>body{{font:16px system-ui;max-width:1000px;margin:40px auto;padding:20px}}h1{{color:#16304c}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #ccc;text-align:left}}th{{background:#16304c;color:white;position:sticky;top:0}}</style><h1>Global Outlook 5 — diagnostica</h1><p>{stamp}</p><p>Edizione diagnostica shadow; ricerca autonoma non certificata.</p><p>Record: {meta['legacy_rows']} — quarantena: {meta['quarantined_rows']}</p><table><thead><tr><th>Gestore</th><th>Record conformi</th><th>Quarantena</th></tr></thead><tbody>{rows}</tbody></table>{summary}</html>""",encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--consensus",type=Path)
    a=p.parse_args()
    report(a.root,a.output,a.consensus)
