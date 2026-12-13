"""Deterministic standalone report; no publication side effects."""
import datetime as dt, html, json, pathlib, sys, hashlib
from integrate_inbox import parse, HEADER
from strategic_45d import run, TOP, GROUPS
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
def build(raw, baseline, now):
    rows,ids,bad=parse(raw)
    missing=set(map(str,baseline))-ids
    if missing: raise ValueError("Missing historical IDs")
    records=[dict(zip(HEADER,r)) for r in rows if len(r)==14]
    eligible=[r for r in records if r["manager"] in TOP and r["evidence"].strip() and r["url"].startswith("https://") and r["stance"] in ("positive","neutral","negative")]
    # Exclude known editorial duplicates, retain all archive IDs.
    eligible=[r for r in eligible if r["id"] not in ("310","319")]
    analysis=run(eligible,now.date())
    e=lambda x:html.escape(str(x),quote=True)
    colors={"positive":"pos","neutral":"neu","negative":"neg"}
    def table(headers,body):
        return "<table><thead><tr>"+ "".join("<th>"+e(h)+"</th>" for h in headers)+"</tr></thead><tbody>"+body+"</tbody></table>"
    def tr(cells): return "<tr>"+"".join("<td>"+e(c)+"</td>" for c in cells)+"</tr>"
    matrix=""
    for m in TOP:
        matrix+="<tr><th>"+e(m)+"</th>"
        for k in GROUPS:
            v=analysis["consensus"][k]["votes"].get(m)
            refs=analysis["consensus"][k]["ids"].get(m,[])
            dates=[r["date"] for r in eligible if r["id"] in refs]
            matrix+='<td class="'+colors.get(v,"na")+'">'+e(v or "n.d.")+"<br>"+e(max(dates,default=""))+"</td>"
        matrix+="</tr>"
    consensus=table(["Asset class","+","=","−","n.d.","Net %","Copertura"],"".join(tr([k,v["positive"],v["neutral"],v["negative"],v["missing"],v["net"] if v["net"] is not None else "n.d.",v["coverage_status"]]) for k,v in analysis["consensus"].items()))
    def views(rs): return table(["ID","Gestore","Data","Asset","Stance","Fonte","Evidenza"],"".join(tr([r["id"],r["manager"],r["date"],r["asset"],r["stance"],r["url"],r["evidence"]]) for r in rs))
    houses="".join("<details><summary>"+e(m)+"</summary>"+views(sorted([r for r in eligible if r["manager"]==m],key=lambda r:r["date"],reverse=True))+"</details>" for m in TOP)
    archive=table(["ID","Gestore","Data","Asset","Stance","Fonte","Stato"],"".join('<tr data-id="'+e(r[0])+'">'+ "".join("<td>"+e(r[i] if len(r)==14 else (r[0] if i==0 else "n.d."))+"</td>" for i in (0,1,2,4,5,9))+"<td>"+("Schema regolare" if len(r)==14 else "Anomalia: escluso")+"</td></tr>" for r in rows))
    sha=hashlib.sha256(raw).hexdigest()
    added=ids-set(map(str,baseline))
    sections=[("Sintesi",f"<p>Snapshot {e(sha)}. {len(ids)} ID, {len(added)} aggiuntivi, {len(bad)} anomalie escluse. {len(eligible)} record con evidenza e fonte; verifica semantica non certificata automaticamente.</p><p>Consensus limitato alle view giornaliere mappate degli ultimi 45 giorni. Nessuna inferenza da record mancanti.</p>"),("Timeline",views(sorted([r for r in eligible if r["id"] in added],key=lambda r:r["date"],reverse=True))),("Case",houses),("Matrice 15 × 16",table(["Gestore",*GROUPS],matrix)),("Consensus 45D",consensus),("Archivio storico",archive)]
    out='<!doctype html><html lang="it"><meta charset="utf-8"><title>Global Outlook '+str(now.date())+'</title><style>body{margin:0;background:#f2f6f8;color:#233e53;font:14px/1.6 system-ui}main{max-width:1450px;margin:auto;padding:24px}header{background:#123752;color:white;padding:32px;border-radius:12px}nav{position:sticky;top:0;background:#123752;padding:12px;z-index:5}nav a{color:white;margin:8px}section{background:white;margin:20px 0;padding:20px;border-radius:10px;overflow:auto}table{border-collapse:collapse;width:100%}td,th{border:1px solid #dae6ec;padding:7px;vertical-align:top;overflow-wrap:anywhere}th{background:#e8eff4;position:sticky;top:0}.pos{background:#dff1e5}.neg{background:#f9e5e7}.neu{background:#fff0cf}.na{background:#eee}details{border:1px solid #dae6ec;padding:10px;margin:8px}h1,h2{font-family:Georgia,serif}</style><main><header><h1>Global Outlook — edizione tecnica</h1><p>'+e(now.isoformat())+' · Non approvata per consegna</p></header><nav>'+ "".join(f'<a href="#s{i}">{e(t)}</a>' for i,(t,b) in enumerate(sections))+'</nav>'+ "".join(f'<section id="s{i}"><h2>{e(t)}</h2>{b}</section>' for i,(t,b) in enumerate(sections))+'</main></html>'
    assert out.count('data-id="')==len(ids)
    assert len(TOP)==15 and len(GROUPS)==16
    return out,{"snapshot_sha256":sha,"ids":len(ids),"added":len(added),"anomalies":len(bad),"eligible":len(eligible),"45d":analysis,"status":"technical_preview"}
if __name__=="__main__":
    raw=(ROOT/"current_views.csv").read_bytes()
    baseline=json.loads((ROOT/"latest_report_baseline.json").read_text())["view_ids"]
    out,qa=build(raw,baseline,dt.datetime.now(ZoneInfo("Europe/Rome")))
    dest=pathlib.Path(sys.argv[1]);dest.mkdir(parents=True,exist_ok=True)
    (dest/"report.html").write_text(out,encoding="utf-8")
    (dest/"qa.json").write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding="utf-8")
