"""Sections for the existing shadow dashboard. No consensus or stance inference."""
import html
from collections import defaultdict
from datetime import date
from urllib.parse import urlsplit

def esc(value):
    return html.escape(str(value if value is not None else "n.d."), quote=True)

def source(url):
    try:
        if urlsplit(url).scheme == "https" and urlsplit(url).hostname:
            return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Fonte</a>'
    except (ValueError,TypeError):
        pass
    return "n.d."

def badge(stance):
    labels={"positive":"Positiva","negative":"Negativa","neutral":"Neutrale"}
    if stance not in labels: return '<span class="go-nd">n.d.</span>'
    return '<span class="stance '+stance+'">'+labels[stance]+'</span>'

def table(headers, rows, css="tablewrap"):
    return '<div class="'+css+'"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def row(*cells):
    return '<tr>'+''.join('<td>'+x+'</td>' for x in cells)+'</tr>'

def sections(roster, records, views, groups, coverage):
    by_manager=defaultdict(list)
    by_day=defaultdict(list)
    for v in views:
        by_manager[v["manager"]].append(v)
        by_day[v["publication_date"]].append(v)
    valid_groups=[g for g in groups if g["votes"]>=3]
    executive=('<p>Consensus non determinabile: nessun gruppo raggiunge tre gestori indipendenti comparabili.</p>'
               if not valid_groups else f'<p>{len(valid_groups)} gruppi comparabili con almeno tre gestori. Non aggregati tra mandati o orizzonti diversi.</p>')
    recent=sum(1 for c in coverage if c.get("checked_at"))
    executive+=f'<p>Verifiche documentali registrate: {recent}/{len(roster)} gestori. Le osservazioni individuali non sostituiscono il consensus.</p>'
    matrix_rows=[]
    def dimension(v): return (v["asset"],v["horizon"],v.get("comparator") or "",v.get("mandate") or v["team"])
    dimensions=sorted({dimension(v) for v in views})
    for m in roster:
        cells=[]
        for dim in dimensions:
            items=[v for v in by_manager[m] if dimension(v)==dim]
            if not items: cells.append('<span class="go-nd">n.d.</span>');continue
            latest=max(v["publication_date"] for v in items)
            latest_items=[v for v in items if v["publication_date"]==latest]
            stances={v["stance"] for v in latest_items}
            if len(stances)>1: cells.append('Discordante · '+esc(latest));continue
            cells.append(badge(next(iter(stances)))+'<small>'+esc(latest)+' · '+source(latest_items[0]["source_url"])+'</small>')
        matrix_rows.append(row(esc(m),*cells))
    matrix=table(["Gestore",*[" · ".join(filter(None,d)) for d in dimensions]],matrix_rows,"go-scroll")
    cards=[]
    for m in sorted(roster,key=lambda m:(max((v["publication_date"] for v in by_manager[m]),default=""),m),reverse=True):
        vs=sorted(by_manager[m],key=lambda v:v["publication_date"],reverse=True)
        detail=''.join('<li>'+badge(v["stance"])+' <b>'+esc(v["asset"])+'</b> · '+esc(v["publication_date"])+' · '+esc(v["horizon"])+'<p>'+esc(v["evidence"])+' · '+source(v["source_url"])+'</p></li>' for v in vs)
        cards.append('<details class="go-card"><summary><strong>'+esc(m)+'</strong><span>'+str(len(vs))+' indicazioni ammesse</span></summary><div class="go-card-body">'+('<ul>'+detail+'</ul>' if vs else '<p>Indicazioni verificate non disponibili nel flusso shadow.</p>')+'</div></details>')
    timeline=[]
    for day,vs in sorted(by_day.items(),reverse=True):
        detail=''.join('<li>'+badge(v["stance"])+' '+esc(v["manager"])+' · '+esc(v["asset"])+' · '+source(v["source_url"])+'</li>' for v in vs)
        timeline.append('<details class="go-day"><summary>'+esc(day)+' · '+str(len(vs))+' osservazioni</summary><ul>'+detail+'</ul></details>')
    history=[]
    dates=[]
    for record in records:
        if record["quarantined"]: continue
        r=record["fields"]
        try: dates.append(date.fromisoformat(r["date"]))
        except (ValueError,TypeError): pass
        history.append(row(esc(r["id"]),esc(r["manager"]),esc(r["date"]),esc(r["asset"]),badge(r["stance"]),esc(r["evidence"]),source(r["url"])))
    average=date.fromordinal(round(sum(d.toordinal() for d in dates)/len(dates))).isoformat() if dates else "n.d."
    return f'''<nav class="section-nav"><a href="#sintesi">Sintesi</a><a href="#matrice">Matrice</a><a href="#gestori">30 gestori</a><a href="#timeline">Timeline</a><a href="#archivio">Archivio</a><a href="#metodo">Metodo</a></nav>
<section id="sintesi" class="section"><h2>Sintesi strategica</h2>{executive}</section>
<section id="matrice" class="mx-section"><h2>Matrice delle osservazioni ammesse</h2><p>Asset, orizzonte, comparatore e mandato rimangono distinti. n.d. = assenza di indicazione comparabile, non neutralità.</p>{matrix}</section>
<section id="gestori" class="section"><h2>30 gestori</h2><div class="go-cards">{''.join(cards)}</div></section>
<section id="timeline" class="section"><h2>Timeline documentale</h2><p>Date originali di pubblicazione; non rappresentano automaticamente cambi di posizione.</p><div class="go-timeline">{''.join(timeline) or 'Nessuna osservazione ammessa.'}</div></section>
<section id="archivio" class="section"><h2>Registro storico</h2><p>{len(history)} record formalmente conformi, mostrati senza attribuire nuovi voti. Data media dei soli record con giorno esatto: {average} (n={len(dates)}). Le anomalie restano in quarantena.</p>{table(["ID","Gestore","Data","Asset","Stance storica","Evidenza","Fonte"],history)}</section>
<section id="metodo" class="section"><h2>Metodo e limiti</h2><p>Una valutazione per gestore e gruppo comparabile. Sono esclusi giudizi impliciti, date mancanti e campioni insufficienti. Il registro storico non certifica la comparabilità dei suoi record. Nessun aggiornamento della produzione.</p></section>'''
