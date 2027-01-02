"""Static current-view dashboard using the existing canonical CSS."""
import html,json,re
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from static_views import ASSETS, canonical, period, window_status, MAX_VIEW_AGE_DAYS
from assessment import classify, overview, coverage_counts
from freshness import bar as freshness_bar, STYLE as FRESHNESS_STYLE

def esc(value):
    return html.escape(str(value if value is not None else "n.d."), quote=True)

# Highlight only the exact terms present in the source text; escape before inserting markup.
# Never alter the original evidence or infer a new stance from a keyword.
KEYWORDS=re.compile(r"\b(?:crescita(?: economica)?|growth|inflazion[ei]|inflation|disinflazione|tassi(?: di interesse)?|interest rates?|rendiment[io]|yields?|duration|durata finanziaria|spread|credit[oi]|investment grade|high yield|debito emergente|utili|earnings|valutazioni|valuations|fondamentali|liquidit[àa]|volatilit[àa]|volatility|rischi?[oa]?|risk|recessione|recession|rallentamento|diversificazione|coperture|dollaro|dollar|euro|oro|gold|petrolio|oil|Brent|azionario(?: globale| USA| Europa| emergenti)?|azioni|equities|obbligazionario|obbligazioni|bonds|governativi(?: USA| Euro)?|Treasury|Bund|Fed|BCE|ECB|banche centrali|central banks|AI|intelligenza artificiale|sovrappeso|overweight|sottopeso|underweight|neutrale|neutralità|favorevole|prudenza|prudente|costruttiv[oa]|selettiv[oa]|convergenza|divergenze|discordanti|eterogeneo|copertura insufficiente|non comparabile|consensus comparabile)\b",re.IGNORECASE)
def highlight(value):
    text=str(value if value is not None else "n.d.")
    chunks=[];start=0
    for m in KEYWORDS.finditer(text):
        chunks.append(esc(text[start:m.start()]))
        chunks.append("<strong>"+esc(m.group())+"</strong>")
        start=m.end()
    chunks.append(esc(text[start:]))
    return "".join(chunks)

def judgment_badge(signal, label):
    css={"positive":"up","negative":"down","neutral":"flat","mixed":"mixed","missing":"mixed"}.get(signal,"mixed")
    return '<span class="go-pill '+css+'" data-judgment="'+esc(signal)+'">'+esc(label)+'</span>'

def source(url):
    try:
        if urlsplit(url).scheme == "https" and urlsplit(url).hostname:
            return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Fonte</a>'
    except (ValueError,TypeError):
        pass
    return "n.d."

LAYOUT=json.loads((Path(__file__).with_name("layout_20261205.json")).read_text(encoding="utf-8"))
GROUPS=("Azioni","Governativi","Credito e debito emergente","Valute e materie prime")
GROUP_IDS=(0,0,0,0,1,1,1,1,2,2,2,2,2,3,3,3)
def logo(manager):
    src=LAYOUT["logos"].get(manager)
    return '<span class="go-card-logo">'+(f'<img src="{esc(src)}" alt="Logo {esc(manager)}" width="136" height="44" loading="lazy">' if src else esc(manager))+'</span>'

def badge(stance):
    labels={"positive":("up","Positiva"),"negative":("down","Negativa"),"neutral":("flat","Neutrale")}
    if stance not in labels: return '<span class="go-nd">n.d.</span>'
    css,label=labels[stance]
    return '<span class="go-pill '+css+'">'+label+'</span>'

def table(headers, rows, css="tablewrap"):
    return '<div class="'+css+'"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def row(*cells): return '<tr>'+''.join('<td>'+x+'</td>' for x in cells)+'</tr>'

KINDS={"allocation":"Allocazione","qualitative":"Qualitativa","directional":"Direzionale","relative":"Relativa","strategic":"Strategica","fund":"Fondo","unclassified":"Non classificata"}

# Sort by the recorded date string; month-only dates remain month-only and sort
# after the exact dates in that month. This is a display order, never a new vote.
def recency_key(v):
    return (v.get("publication_date") or "",v.get("manager") or "",v.get("asset") or "")

def recent_houses(views,limit=3):
    seen=set(); selected=[]
    for v in sorted(views,key=recency_key,reverse=True):
        if not v.get("publication_date") or not v.get("manager") or v["manager"] in seen: continue
        seen.add(v["manager"]); selected.append(v)
        if len(selected)>=limit: break
    return selected

def recency_line(views,limit=3):
    recent=recent_houses(views,limit)
    return '<small class="go-recent"><strong>Ultime view attive:</strong> '+(' · '.join(esc(v["manager"])+' <time>'+esc(v["publication_date"])+'</time>' for v in recent) if recent else 'n.d.')+'</small>'

MATRIX_HEADER_STYLE='<style id="go-matrix-contrast">#matrice .go-grid thead th{color:#102f49;background:#e4edf4;font-weight:750}#matrice .go-grid thead th small{color:#304d64}#matrice .go-grid thead th:first-child{color:#102f49;background:#d9e7f0}.go-recent{display:block;color:#304d64;line-height:1.45;margin-top:5px}.go-recent time{white-space:nowrap}</style>'

def sections(roster, records, views, groups, coverage, new_archive=(), *, today=None):
    by_manager=defaultdict(list)
    by_asset=defaultdict(list)
    today=today or datetime.now(ZoneInfo("Europe/Rome")).date()
    views=[v for v in views if window_status(v.get("publication_date"),today)=="eligible"]
    cutoff=(today-timedelta(days=MAX_VIEW_AGE_DAYS)).isoformat()
    def fresh(items, *, compact=False, label="Freschezza delle view"):
        return freshness_bar((v.get("publication_date") for v in items),today,compact=compact,label=label,active_only=True)
    all_fresh=fresh(views)
    for v in views:
        by_manager[v["manager"]].append(v)
        k=v.get("canonical_asset") or canonical(v)
        if k in ASSETS:by_asset[v["manager"],k].append(v)
    # Ordered once; source data and the 30×16 taxonomy are unchanged.
    ordered_managers=sorted(roster,key=lambda m:(max((v["publication_date"] for v in by_manager.get(m,())),default=""),m),reverse=True)
    asset_recent={a:[v for m in roster for v in by_asset[m,a]] for a in ASSETS}
    mapped_views=[v for a in ASSETS for v in asset_recent[a]]
    latest=recent_houses(views,3)
    latest_panel='<div class="thesis"><h3>Rilevazioni più recenti per casa</h3>'+(''.join('<p><strong>'+esc(v["manager"])+'</strong> · '+esc(v["publication_date"])+' · '+esc(v["asset"])+' · '+badge(v["stance"])+' · '+highlight(v["evidence"])+' · '+source(v["source_url"])+'</p>' for v in latest) if latest else '<p>n.d.</p>')+'<p><small>Ordine per data di pubblicazione registrata; nel mese senza giorno noto, la posizione non determina la cronologia effettiva. Non sono variazioni rispetto a edizioni precedenti.</small></p></div>'
    valid_groups=[g for g in groups if g.get("status")=="comparable_consensus"]
    recent=sum(1 for c in coverage if c.get("checked_at"))
    executive=('<p>Consensus comparabile non determinabile: nessun gruppo raggiunge tre gestori indipendenti omogenei.</p>'
               if not valid_groups else f'<p>{len(valid_groups)} gruppi comparabili con almeno tre gestori; non aggregati tra mandati o orizzonti diversi.</p>')
    executive+=f'<p>Copertura delle view attive: {sum(bool(v) for v in by_manager.values())}/{len(roster)} gestori · verifiche documentali registrate: {recent}/{len(roster)}. La fotografia descrittiva non equivale a consensus comparabile.</p>'
    def label(v):
        return KINDS.get(v.get("view_kind"),"Non classificata")+" · "+str(v.get("horizon","non specificato"))+" · "+str(v.get("mandate") or "mandato n.d.")
    def detail(v):
        try:
            age=(today-period(v["publication_date"])[1]).days
            freshness=" · oltre 30 giorni" if age>30 else ""
        except (ValueError,TypeError): freshness=""
        return badge(v["stance"])+' <small>'+esc(v["publication_date"]+freshness)+' · '+esc(label(v))+' · '+source(v["source_url"])+('</small> · conflitto non risolto' if v.get("active_conflict") else '</small>')+('<small> · storico curato</small>' if v.get("origin")=="legacy" else '')+('<small> · non comparabile</small>' if not v.get("comparable") else '')
    # One descriptive observation per house/asset, no double weighting. If scopes disagree, mark mixed.
    descriptive=[]; chart_rows=[]; profiles=[]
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
        judgment,signal=classify(c)
        # Representative evidence from every explicit stance, with dates and source.
        # All eligible active views feed the distribution; only excerpted reasons are displayed.
        evidence=[]
        for stance in ("positive","negative","neutral"):
            chosen=next(((m,v) for m,v in examples if v["stance"]==stance),None)
            if chosen:evidence.append(chosen)
        profiles.append(dict(asset=asset,counts=c,judgment=judgment,signal=signal,evidence=sorted(evidence,key=lambda x:recency_key(x[1]),reverse=True)))
        motivation=''.join('<li><b>'+esc(m)+'</b> '+badge(v["stance"])+' · '+esc(v["publication_date"])+' · '+highlight(v["evidence"])+' · '+source(v["source_url"])+'</li>' for m,v in examples[:3])
        chart_rows.append('<div class="mx-chart-row"><span>'+esc(asset)+'</span><div class="mx-bar" role="img" aria-label="'+esc(', '.join(str(c[k])+' '+k for k in ("positive","neutral","negative","mixed","missing")))+'">'+''.join(f'<i style="width:{100*c[k]/max(len(roster),1):.2f}%;background:{color}"></i>' for k,color in (("positive","#33856a"),("neutral","#d7a852"),("negative","#bc6870"),("mixed","#8da5b6"),("missing","#dfe6eb")))+'</div><b>'+str(c["positive"]+c["neutral"]+c["negative"]+c["mixed"])+'/'+str(len(roster))+' case con orientamento'+recency_line(asset_recent[asset],1)+'</b></div>')
        descriptive.append(row(esc(asset)+recency_line(asset_recent[asset])+fresh(asset_recent[asset],compact=True),*[str(c[k]) for k in ("positive","neutral","negative","mixed","missing")],'<details><summary>Motivazioni</summary><ul>'+motivation+'</ul></details>' if motivation else "n.d."))
    executive+='<h3>Orientamenti riportati — una casa per asset</h3><p>Conteggio descrittivo, non consensus: i giudizi con mandati e orizzonti diversi restano distinti nella matrice; case discordanti sono conteggiate a parte, senza neutralità implicita.</p>'+table(["Asset class","Positive","Neutrali","Negative","Discordanti","n.d.","Evidenze"],descriptive)
    active_count,contributing_count=coverage_counts(roster,views)
    overall,notes=overview(profiles,len(roster),len(valid_groups),active_count=active_count,contributing_count=contributing_count)
    assessment_rows=[]
    for p in profiles:
        c=p["counts"]
        n=sum(c[k] for k in ("positive","neutral","negative","mixed"))
        reasons="".join('<li><strong>'+esc(m)+'</strong> · '+badge(v["stance"])+' · '+esc(v["publication_date"])+' · '+highlight(v["evidence"])+' · '+source(v["source_url"])+'</li>' for m,v in p["evidence"])
        coverage_note=f'{n}/{len(roster)} case · {c["positive"]} positive, {c["neutral"]} neutrali, {c["negative"]} negative, {c["mixed"]} discordanti'
        assessment_rows.append(row('<strong>'+esc(p["asset"])+'</strong>'+recency_line(asset_recent[p["asset"]])+fresh(asset_recent[p["asset"]],compact=True),judgment_badge(p["signal"],p["judgment"])+'<p><strong>'+str(n)+'/'+str(len(roster))+'</strong> case con indicazioni</p><small>'+esc(coverage_note.partition(" · ")[2])+'</small>',
            '<ul class="analytical-reasons">'+reasons+'</ul>' if reasons else '<span class="go-nd">Nessuna motivazione direzionale disponibile</span>'))
    signals=Counter(p["signal"] for p in profiles)
    signal_labels=(("positive","Favorevoli"),("negative","Prudenti"),("neutral","Neutralità esplicita"),("mixed","Eterogenee"),("missing","Copertura insufficiente"))
    signal_summary='<div class="go-legend">'+''.join(judgment_badge(k,str(signals[k])+" "+label) for k,label in signal_labels)+'</div>'
    assessment_legend='<div class="go-legend">'+''.join(judgment_badge(k,label) for k,label in signal_labels)+'</div>'
    editorial='<div class="thesis" id="valutazione"><h3>La mia valutazione complessiva</h3><p><strong>'+esc(overall)+'</strong></p>'+signal_summary+''.join('<p>'+highlight(s)+'</p>' for s in notes)+'</div><h3>Valutazione per asset class</h3><p><strong>Semafori descrittivi:</strong> prevalenza assoluta su almeno tre case; grigio = quadro eterogeneo o copertura insufficiente, non neutralità. Le motivazioni rappresentano giudizi attribuiti alle case, non un nuovo consensus.</p>'+assessment_legend+table(["Asset class","Giudizio e copertura","Motivazioni documentate delle case"],assessment_rows)
    chart='<div class="mx-chart"><h3>Distribuzione descrittiva per asset class</h3><div class="go-legend"><span class="go-pill up">Positiva</span><span class="go-pill flat">Neutrale</span><span class="go-pill down">Negativa</span><span class="go-pill mixed">Discordanti</span><span>Grigio chiaro: n.d.</span></div>'+''.join(chart_rows)+'</div>'
    matrix_rows=[]
    for m in ordered_managers:
        cells=[]
        for asset in ASSETS:
            items=sorted(by_asset[m,asset],key=lambda v:v["publication_date"],reverse=True)
            cells.append('<br>'.join(detail(v) for v in items) if items else '<span class="go-nd">n.d.</span>')
        matrix_rows.append('<tr data-go-manager="'+esc(m)+'"><th scope="row">'+esc(m)+'<small>Ultima data: '+esc(max((v['publication_date'] for v in by_manager.get(m,())),default='n.d.'))+'</small></th>'+''.join('<td data-go-group="'+str(g)+'">'+cell+'</td>' for g,cell in zip(GROUP_IDS,cells))+'</tr>')
    group_opts='<option value="all">Tutte</option>'+''.join(f'<option value="{i}">{esc(g)}</option>' for i,g in enumerate(GROUPS))
    matrix='<div class="go-legend"><span class="go-pill up">Positiva</span><span class="go-pill flat">Neutrale esplicita</span><span class="go-pill down">Negativa</span><span class="go-nd">n.d.</span></div><div class="go-controls" hidden><label>Cerca una casa<input type="search" id="go-matrix-search" placeholder="Es. Amundi"></label><label>Famiglia di asset<select id="go-matrix-group">'+group_opts+'</select></label><span id="go-matrix-count" role="status"></span></div><div class="go-scroll"><table class="mx-table go-grid"><thead><tr><th>Gestore</th>'+''.join('<th data-go-group="'+str(g)+'">'+esc(a)+'<small>'+esc(GROUPS[g])+'</small><small>Ultima data: '+esc(max((v['publication_date'] for v in asset_recent[a]),default='n.d.'))+'</small></th>' for g,a in zip(GROUP_IDS,ASSETS))+'</tr></thead><tbody>'+''.join(matrix_rows)+'</tbody></table></div><p id="go-matrix-empty" hidden>Nessun gestore corrispondente.</p>'+LAYOUT["matrix_script"]
    cards=[]
    for m in ordered_managers:
        vs=sorted(by_manager[m],key=lambda v:v["publication_date"],reverse=True)
        items=''.join('<li><strong>'+esc(v["asset"])+'</strong> · '+detail(v)+'<p><strong>Motivazione:</strong> '+highlight(v["evidence"])+'</p></li>' for v in vs)
        house_counts=Counter(v["stance"] for v in vs)
        flags=''.join('<span class="go-card-flag">'+badge(k)+' <strong>'+str(house_counts[k])+'</strong> <small>'+esc(max(v["publication_date"] for v in vs if v["stance"]==k))+'</small></span>' for k in ("positive","neutral","negative") if house_counts[k])
        cards.append('<details class="go-card"><summary>'+logo(m)+'<span class="go-card-title"><strong>'+esc(m)+'</strong><span>'+str(len(vs))+' osservazioni attive · '+esc(vs[0]["publication_date"] if vs else "n.d.")+'</span></span><span class="go-card-expand" aria-hidden="true"></span><span class="go-card-flags">'+flags+'</span></summary><div class="go-card-body">'+fresh(vs,compact=True)+('<ul>'+items+'</ul>' if vs else '<p>Indicazioni disponibili: n.d.</p>')+'</div></details>')
    history=[]
    for record in records:
        if record["quarantined"]: continue
        r=record["fields"]
        history.append((r["date"],row(esc(r["id"]),esc(r["manager"]),esc(r["date"]),esc(r["asset"]),badge(r["stance"]),esc(r["evidence"]),source(r["url"]))))
    for v in new_archive:
        history.append((v["publication_date"],row(esc(v.get("document_hash","nuovo")[:12]),esc(v["manager"]),esc(v["publication_date"]),esc(v["asset"]),badge(v["stance"]),highlight(v["evidence"]),source(v["source_url"]))))
    history_fresh=freshness_bar((d for d,_ in history),today,label="Età dei record storici (solo archivio)",unit="record")
    history=[html_row for _,html_row in sorted(history,key=lambda item:item[0] or "",reverse=True)]
    kpis='<div class="kpis">'+''.join(f'<div class="kpi"><b>{n}</b><span>{esc(label)}</span></div>' for n,label in ((len(views),"View attive"),(sum(bool(v) for v in by_manager.values()),"Case con view attive"),(len(roster),"Case monitorate"),(len(valid_groups),"Gruppi comparabili"),(len(history),"Archivio consultabile")))+'</div>'
    # Optional projection only: neither import nor rendering failures can stop the main edition.
    try:
        from sector_views import render as render_sectors
        sectors=render_sectors(roster,views,esc=esc,highlight=highlight,source=source,
                               badge=badge,judgment_badge=judgment_badge,table=table,row=row,recency_line=recency_line,fresh=fresh)
    except Exception as exc:
        import sys
        print("Optional sector section unavailable: "+type(exc).__name__,file=sys.stderr)
        sectors='<section class="section" id="settori"><h2>Azionario — analisi settoriale</h2><p>Modulo temporaneamente non disponibile. Il report principale resta invariato.</p>'+fresh([],label="Freschezza settoriale non disponibile")+'</section>'
    return f'''{MATRIX_HEADER_STYLE}{FRESHNESS_STYLE}<nav class="section-nav" aria-label="Indice"><a href="#sintesi">Sintesi</a><a href="#gestori">House Views</a><a href="#matrice">Matrice 30 × 16</a><a href="#lettura">Lettura trasversale</a><a href="#settori">Settori</a><a href="#archivio">Archivio</a><a href="#metodo">Metodo</a></nav>
<section id="sintesi" class="section"><h2>Global Outlook — fotografia strategica attuale</h2><p><strong>Finestra di validità:</strong> dal {cutoff} al {today.isoformat()} (età massima {MAX_VIEW_AGE_DAYS} giorni). Le view precedenti o di data non sicuramente compresa rimangono nel solo archivio.</p>{all_fresh}{kpis}<div class="thesis">{executive.split('<h3>')[0]}</div>{latest_panel}{editorial}</section>
<section id="gestori" class="section"><h2>Le 30 case di gestione</h2>{all_fresh}<p>Case ordinate dalla data di pubblicazione più recente; apri una scheda per visualizzare asset, data, fonte e motivazione.</p><div class="go-cards">{''.join(cards)}</div></section>
<section id="matrice" class="mx-section"><h2>Matrice delle 30 case per asset class</h2>{fresh(mapped_views)}<p class="go-intro">Ultima osservazione disponibile per ambito comparabile, con data e fonte. Case ordinate per ultima data registrata; intestazioni con l’ultima data per asset. Quattro famiglie selezionabili; n.d. non significa neutralità. Le date mensili restano mensili.</p>{matrix}</section>
<section id="lettura" class="section"><h2>Convergenze, divergenze e consensus</h2>{fresh(mapped_views)}{chart}<h3>{executive.partition('<h3>')[2]}</section>
{sectors}
<section id="archivio" class="section"><h2>Archivio storico e copertura delle fonti</h2>{history_fresh}<p>Solo consultazione manuale, in ordine di data registrata decrescente. I record anomali restano esclusi; nessun confronto automatico con la storia.</p><details class="archive"><summary>Apri registro storico e documenti ammessi</summary><label>Cerca nell'archivio<input type="search" id="archive-search" placeholder="Gestore, asset, data"></label>{table(["ID","Gestore","Data","Asset","Stance storica","Evidenza","Fonte"],history)}</details></section>
<section id="metodo" class="section"><h2>Metodo e limiti</h2>{all_fresh}<p><strong>Freschezza:</strong> giorni di calendario dalla pubblicazione alla data del report (Europe/Rome); percentuali sul numero di view incluse nel perimetro della sezione, non sui voti o sulle case. Date mensili assegnate solo se l’intervallo fino alla data del report ricade in una sola fascia; date mancanti, future o ambigue restano in data incerta. Colori della freschezza distinti dai semafori direzionali. Validità analitica massima 40 giorni di calendario, limite incluso; se il giorno non è noto, l’intero intervallo possibile fino alla data del report deve rientrare nella finestra. Le view non ammissibili per data restano nel solo archivio. Il grigio nelle barre attive indica un’età non assegnabile a una singola fascia, non una scadenza.</p><p>Ultima view per casa, categoria, orizzonte, mandato e tipo. Solo gruppi con almeno tre gestori comparabili generano consensus. Le classificazioni storiche documentate sono riutilizzate senza rileggere i documenti; le informazioni non comparabili sono indicate separatamente. Nessuna variazione storica o neutralità inferita. La valutazione editoriale distingue prevalenza descrittiva (maggioranza assoluta delle case con indicazioni, almeno tre) da consenso comparabile; non attribuisce una direzione ai segmenti scarsamente coperti. I semafori verdi indicano prevalenza favorevole, rossi prudente, gialli neutralità esplicita, grigi dissenso o copertura insufficiente. Nelle schede i semafori riportano il numero di osservazioni per giudizio, non voti comparabili.</p></section>
<script>document.querySelector('#archive-search').addEventListener('input',function(){{const q=this.value.trim().toLocaleLowerCase('it');document.querySelectorAll('#archivio tbody tr').forEach(r=>{{r.hidden=!r.textContent.toLocaleLowerCase('it').includes(q)}});}});</script>'''




