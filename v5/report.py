"""Produce a transparent shadow-only archive coverage report."""
import argparse,html,json,sqlite3,tempfile
from pathlib import Path
from collections import Counter
from bootstrap import rebuild
from report_sections import sections,LAYOUT
from static_views import window_status, MAX_VIEW_AGE_DAYS
from consensus import consensus
from view_additions import additions_from_views, additions_markup
from datetime import datetime
from zoneinfo import ZoneInfo
def report(root,output,consensus_path=None,baseline_path=None):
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
        panels=""
        additions=None
        if consensus_path is not None:
            data=json.loads(consensus_path.read_text(encoding="utf-8"))
            today=datetime.now(ZoneInfo("Europe/Rome")).date()
            if data.get("analysis_as_of")!=today.isoformat() or data.get("max_view_age_days")!=MAX_VIEW_AGE_DAYS:
                raise ValueError("Ricalcolare il consensus con finestra di 40 giorni alla data di emissione")
            active=data.get("active_views",[])
            if any(window_status(v.get("publication_date"),today)!="eligible" for v in active) or consensus(active,today=today)!=data["consensus"]:
                raise ValueError("View fuori finestra o consensus incoerente")
            baseline=None
            if baseline_path is not None:
                try:
                    baseline=json.loads(baseline_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            additions=additions_from_views(active,baseline,today)
            cells=[]
            for v in data["consensus"]:
                if v["votes"] != v["positive"]+v["neutral"]+v["negative"]:
                    raise ValueError("Consensus incoerente")
                if v.get("status")!="comparable_consensus": continue
                cells.append("<tr>"+"".join("<td>"+html.escape(str(v[k]))+"</td>" for k in ("asset","horizon","comparator","team","view_kind","positive","neutral","negative","votes","conflicts"))+("<td>Consensus</td>" if v["votes"]>=3 else "<td>Campione insufficiente</td>")+"</tr>")
            summary=f"<h2>Osservazioni e consensus</h2><p>Documenti: {data['documents']} — candidati revisionati: {data['reviewed_candidates']} — in attesa: {data['pending']} — errori: {len(data['errors'])}. Finestra mobile di 40 giorni: {data['analysis_cutoff']} — {data['analysis_as_of']}. Candidati oltre termine: {data['age_audit'].get('expired',0)}; data mensile a cavallo del limite: {data['age_audit'].get('ambiguous_cutoff',0)}. Le non comparabili non producono consensus.</p>"
            summary+="<table><thead><tr><th>Asset</th><th>Orizzonte</th><th>Comparatore</th><th>Mandato</th><th>Tipo</th><th>Positivi</th><th>Neutrali</th><th>Negativi</th><th>Voti</th><th>Conflitti</th><th>Esito</th></tr></thead><tbody>"+"".join(cells)+"</tbody></table>" if cells else "<p>Nessun voto comparabile disponibile.</p>"
            coverage=data.get("coverage", [])
            if len(coverage)!=len(roster) or {v["manager"] for v in coverage}!=set(roster):
                raise ValueError("Copertura gestori incoerente")
            panels=sections(roster,records,data.get("active_views",[]),data["consensus"],coverage,data.get("reviewed_views",[]),today=today)
            today=datetime.now(ZoneInfo("Europe/Rome")).date()
            coverage_rows=[]
            for v in coverage:
                checked=v.get("checked_at")
                age=(today-datetime.fromisoformat(checked).date()).days if checked else None
                freshness="n.d." if age is None else ("obsoleto" if age>1 else "recente")
                coverage_rows.append("<tr>"+"".join("<td>"+html.escape(str(x))+"</td>" for x in (v["manager"],checked or "n.d.",v["outcome"],freshness,v.get("last_attempt") or "n.d.",v.get("attempt_outcome","n.d.")))+"</tr>")
            summary+="<h2>Copertura ricerca</h2><p>Ultima verifica documentale e tentativo di ricerca sono distinti; una fonte scaricata richiede ancora verifica semantica. Obsoleto: oltre un giorno.</p><table><thead><tr><th>Gestore</th><th>Verifica</th><th>Esito</th><th>Aggiornamento</th><th>Ultimo tentativo</th><th>Esito tentativo</th></tr></thead><tbody>"+"".join(coverage_rows)+"</tbody></table>"
        stamp=datetime.now(ZoneInfo("Europe/Rome")).isoformat()
        original_styles=LAYOUT["styles"]
        output.write_text(f"""<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="global-outlook-format" content="5.0-static-40d"><title>Global Outlook 5.0</title>{original_styles}<main><header><div><div class="eyebrow">Global Outlook 5.0 · Fotografia statica</div><h1>Le view dei grandi asset manager</h1><p>{stamp}</p><div class="meta"><span>{meta['roster']} case monitorate</span><span>Fotografia statica · massimo 40 giorni</span>{additions_markup(additions)}</div></div></header>{panels}<details class="archive"><summary>Copertura ricerca e controlli tecnici</summary><p>Continuità automatica da monitorare; stato della pubblicazione verificato separatamente. Record originali: {meta['legacy_rows']} — esclusi: {meta['quarantined_rows']}</p><div class="tablewrap"><table><thead><tr><th>Gestore</th><th>Record conformi</th><th>Esclusi</th></tr></thead><tbody>{rows}</tbody></table></div>{summary}</details><footer class="footer">Global Outlook 5.0 · Modello grafico del 5 dicembre 2026</footer></main></html>""",encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--consensus",type=Path)
    p.add_argument("--previous-baseline",type=Path)
    a=p.parse_args()
    report(a.root,a.output,a.consensus,a.previous_baseline)

