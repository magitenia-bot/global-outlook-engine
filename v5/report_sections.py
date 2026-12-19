"""Static current-view dashboard using the existing canonical CSS."""
import html
from collections import defaultdict, Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from static_views import ASSETS, canonical, period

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

def row(*cells): return '<tr>'+''.join('<td>'+x+'</td>' for x in cells)+'</tr>'

KINDS={"allocation":"Allocazione","qualitative":"Qualitativa","directional":"Direzionale","relative":"Relativa","strategic":"Strategica","fund":"Fondo","unclassified":"Non classificata"}

def sections(roster, records, views, groups, coverage, new_archive=()):
    by_manager=defaultdict(list)
    by_asset=defaultdict(list)
    today=datetime.now(ZoneInfo("Europe/Rome")).date()
    for v in views:
        by_manager[v["manager"]].append(v)
        k=v.get("canonical_asset") or canonical(v)
        if k in ASSETS:by_asset[v["manager"],k].append(v)
    valid_groups=[g for g in groups if g.get("status")=="comparable_consensus"]
    recent=sum(1 for c in coverage if c.get("checked_at"))
    executive=('<p>Consensus comparabile non determinabile: nessun gruppo raggiunge tre gestori indipendenti omogenei.</p>'
               if not valid_groups else f'<p>{len(valid_groups)} gruppi comparabili con almeno tre gestori; non aggregati tra mandati o orizzonti diversi.</p>')
    executive+=f'<p>Copertura delle view attive: {len(by_manager)}/{len(roster)} gestori · verifiche documentali recenti registrate: {recent}/{len(roster)}. La fotografia descrittiva non equivale a consensus comparabile.</p>'
    def label(v):
        return KINDS.get(v.get("view_kind"),"Non classificata")+" · "+str(v.get("horizon","non specificato"))+" · "+str(v.get("mandate") or "mandato n.d.")
    def detail(v):
        try:
            age=(today-period(v["publication_date"])[1]).days
            freshness=" · oltre 30 giorni" if age>30 else ""
        except (ValueError,TypeError): freshness=""
        return badge(v["stance"])+' <small>'+esc(v["publication_date"]+freshness)+' · '+esc(label(v))+' · '+source(v["source_url"])+('</small> · conflitto non risolto' if v.get("active_conflict") else '</small>')+('<small> · storico curato</small>' if v.get("origin")=="legacy" else '')+('<small> · non comparabile</small>' if not v.get("comparable") else '')
    # One descriptive observation per house/asset, no double weighting. If scopes disagree, mark mixed.
    descriptive=[]
    for asset in ASSETS:
        c=Counter();examples=[]
        for m in roster:
            items=by_asset[m,asset]
            # Relative, fund and unclassified types are displayed but never mapped to a broad direction.
            eligible=[v for v in items if v.get("view_kind") not in ("relative","fund","unclassified")]
            st={v["stance"] for v in eligible}
            if not st: c["missing"]+=1
            elif len(st)!=1 or any(v.get("active_conflict") for v in eligible):c["mixed"]+=1
            else:
                stance=next(iter(st));c[stance]+=1
                chosen=max(eligible,key=lambda v:v["publication_date"])
                examples.append((m,chosen))
        examples.sort(key=lambda t:(t[1]["publication_date"],t[0]),reverse=True)
        motivation=''.join('<li><b>'+esc(m)+'</b> '+badge(v["stance"])+' · '+esc(v["evidence"])+' · '+source(v["source_url"])+'</li>' for m,v in examples[:3])
        descriptive.append(row(esc(asset),*[str(c[k]) for k in ("positive","neutral","negative","mixed","missing")],'<details><summary>Motivazioni</summary><ul>'+motivation+'</ul></details>' if motivation else "n.d."))
    executive+='<h3>Orientamenti riportati — una casa per asset</h3><p>Conteggio descrittivo, non consensus: i giudizi con mandati e orizzonti diversi restano distinti nella matrice; case discordanti sono conteggiate a parte, senza neutralità implicita.</p>'+table(["Asset class","Positive","Neutrali","Negative","Discordanti","n.d.","Evidenze"],descriptive)
    matrix_rows=[]
    for m in roster:
        cells=[]
        for asset in ASSETS:
            items=sorted(by_asset[m,asset],key=lambda v:v["publication_date"],reverse=True)
            cells.append('<br>'.join(detail(v) for v in items) if items else '<span class="go-nd">n.d.</span>')
        matrix_rows.append(row(esc(m),*cells))
    matrix=table(["Gestore",*ASSETS],matrix_rows,"go-scroll")
    cards=[]
    for m in sorted(roster,key=lambda m:(max((v["publication_date"] for v in by_manager[m]),default=""),m),reverse=True):
        vs=sorted(by_manager[m],key=lambda v:v["publication_date"],reverse=True)
        items=''.join('<li><b>'+esc(v["asset"])+'</b> · '+detail(v)+'<p>'+esc(v["evidence"])+'</p></li>' for v in vs)
        cards.append('<details class="go-card"><summary><strong>'+esc(m)+'</strong><span>'+str(len(vs))+' osservazioni attive</span></summary><div class="go-card-body">'+('<ul>'+items+'</ul>' if vs else '<p>Indicazioni disponibili: n.d.</p>')+'</div></details>')
    history=[]
    for record in records:
        if record["quarantined"]: continue
        r=record["fields"]
        history.append(row(esc(r["id"]),esc(r["manager"]),esc(r["date"]),esc(r["asset"]),badge(r["stance"]),esc(r["evidence"]),source(r["url"])))
    for v in new_archive:
        history.append(row(esc(v.get("document_hash","nuovo")[:12]),esc(v["manager"]),esc(v["publication_date"]),esc(v["asset"]),badge(v["stance"]),esc(v["evidence"]),source(v["source_url"])))
    return f'''<nav class="section-nav"><a href="#sintesi">Sintesi</a><a href="#matrice">Matrice</a><a href="#gestori">30 gestori</a><a href="#archivio">Archivio</a><a href="#metodo">Metodo</a></nav>
<section id="sintesi" class="section"><h2>Fotografia strategica attuale</h2>{executive}</section>
<section id="matrice" class="mx-section"><h2>Matrice statica 30 × 16</h2><p>Ultima osservazione disponibile per ambito comparabile, con data e fonte. Nessuna variazione storica; n.d. non significa neutralità. Le date mensili restano mensili.</p>{matrix}</section>
<section id="gestori" class="section"><h2>30 gestori — view attive</h2><div class="go-cards">{''.join(cards)}</div></section>
<section id="archivio" class="section"><h2>Archivio per consultazione manuale</h2><p>Lo storico rimane conservato, comprese le anomalie in quarantena. Non si elaborano confronti, variazioni o momentum.</p><details><summary>Apri registro storico e documenti ammessi</summary>{table(["ID","Gestore","Data","Asset","Stance storica","Evidenza","Fonte"],history)}</details></section>
<section id="metodo" class="section"><h2>Metodo e limiti</h2><p>Ultima view per casa, categoria, orizzonte, mandato e tipo. Solo gruppi con almeno tre gestori comparabili generano consensus. La riclassificazione automatica della direzione è vietata; le classificazioni storiche documentate sono riutilizzate senza rileggere i documenti. Le informazioni non comparabili sono indicate separatamente; non vengono inventati giorni o neutralità. Nessuna modifica alla produzione.</p></section>'''
