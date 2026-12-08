"""Build a diagnostic HTML from the approved archive; never changes the live pointer."""
import csv,json,html,pathlib,datetime
from zoneinfo import ZoneInfo
from lite_monitor import TOP
ROOT=pathlib.Path(__file__).resolve().parents[1]
DATA=ROOT/"research_curated"
def esc(x): return html.escape(str(x or ""),quote=True)
def main():
    baseline=json.loads((DATA/"latest_report_baseline.json").read_text())
    matrix=json.loads((ROOT/baseline["matrix_snapshot"]).read_text())
    ids=set(map(str,baseline["view_ids"]))
    with (DATA/"current_views.csv").open(encoding="utf-8-sig") as f:
        archive=[r for r in csv.DictReader(f,delimiter=";") if r["id"] in ids]
    if len(archive)!=len(ids) or {r["id"] for r in archive}!=ids:
        raise ValueError("Approved archive mismatch")
    columns=matrix["columns"]
    assert len(columns)==16
    lookup={r["manager"]:r["cells"] for r in matrix["rows"]}
    rows=[(n,lookup.get(n,[[] for _ in columns])) for n in TOP]
    assert len(rows)==15 and all(len(c)==16 for _,c in rows)
    now=datetime.datetime.now(ZoneInfo("Europe/Rome"))
    status=DATA/"lite/source_status.json"
    checks=json.loads(status.read_text()) if status.exists() else {}
    def cell(items):
        if not items:return "<td>n.d.</td>"
        scores={v["score"] for v in items}
        cls="mix" if len(scores)>1 else {1:"pos",0:"neu",-1:"neg"}.get(next(iter(scores)),"neu")
        detail="".join("<p>"+esc(v.get("date"))+" · "+esc(v.get("label"))+" · "+esc(v.get("evidence"))+" <a href='"+esc(v.get("url"))+"'>Fonte</a></p>" for v in items)
        return "<td class='"+cls+"'><details><summary>"+esc(items[0].get("date"))+" · "+esc("/".join(map(str,sorted(scores))))+"</summary>"+detail+"</details></td>"
    parts=["<!doctype html><html lang='it'><meta charset='utf-8'><title>Global Outlook Lite — diagnostica</title><style>body{font:15px Arial;color:#18304b;margin:24px}nav{position:sticky;top:0;background:#142b49;color:white;padding:16px;z-index:4}nav a{color:white;margin:12px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd5df;padding:8px;min-width:100px;vertical-align:top}th{position:sticky;top:0;background:#e8eef5;z-index:2}td:first-child{position:sticky;left:0;background:#e8eef5}.scroll{overflow:auto;max-height:70vh}.pos{background:#dff3e5}.neg{background:#fbe2e2}.neu{background:#eee}.mix{background:#fff0c8}</style><nav>GLOBAL OUTLOOK LITE — TEST <a href='#matrix'>Matrice</a><a href='#checks'>Fonti</a><a href='#archive'>Archivio</a></nav>"]
    parts.append("<h1>Report diagnostico — "+esc(now.isoformat())+"</h1><p>Baseline approvata: "+esc(baseline["date"])+" · Matrice: "+esc(matrix["as_of"])+" · View archiviate: "+str(len(archive))+". Non certifica nuove view né sostituisce il report ufficiale.</p>")
    parts.append("<h2 id='matrix'>Matrice 15 × 16</h2><div class='scroll'><table><thead><tr><th>Gestore</th>"+"".join("<th>"+esc(c)+"</th>" for c in columns)+"</tr></thead><tbody>")
    for name,cells in rows:parts.append("<tr><td>"+esc(name)+"</td>"+"".join(map(cell,cells))+"</tr>")
    parts.append("</tbody></table></div><h2 id='checks'>Controlli fonti</h2>")
    for name in TOP:
        records=[v for v in checks.values() if isinstance(v,dict) and v.get("manager")==name]
        parts.append("<details><summary>"+esc(name)+" · "+str(len(records))+" controlli registrati</summary>"+"".join("<p>"+esc(v.get("checked_at"))+" · "+esc(v.get("status"))+" · "+esc(v.get("url"))+"</p>" for v in records)+"</details>")
    parts.append("<h2 id='archive'>Archivio approvato integrale</h2>")
    for r in archive:parts.append("<details><summary>"+esc(r["id"])+" · "+esc(r["manager"])+" · "+esc(r["date"])+" · "+esc(r["asset"])+"</summary><p>"+esc(r["stance"])+" · "+esc(r["evidence"])+" <a href='"+esc(r["url"])+"'>Fonte</a></p></details>")
    parts.append("</html>")
    out=DATA/"lite/diagnostic_latest.html";out.parent.mkdir(exist_ok=True)
    tmp=out.with_suffix(".tmp");tmp.write_text("".join(parts),encoding="utf-8");tmp.replace(out)
    print(json.dumps({"archive":len(archive),"matrix":[15,16],"documented_cells":sum(bool(c) for _,cells in rows for c in cells),"baseline":baseline["date"],"monitor_records":len(checks)}))
if __name__=="__main__":main()
