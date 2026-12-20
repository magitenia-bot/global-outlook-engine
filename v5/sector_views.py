"""Optional equity-sector projection; only reads already admitted active observations."""
from collections import Counter, defaultdict
from urllib.parse import urlsplit
from assessment import classify

SECTORS=("Tecnologia","Finanziari","Salute","Industriali","Consumi discrezionali",
         "Consumi di base","Energia","Materiali","Utilities","Immobiliare","Servizi di comunicazione")
# Exact, previously curated equity labels. Specific industries, thematic and geographic
# subsets are NOT broad sector votes. Preserve the original scope in every detail.
ALIASES={
    "industriali giapponesi":("Industriali","selective","Giappone"),
    "tecnologia usa — concentrazione":("Tecnologia","selective","USA"),
    "energia":("Energia","sector","n.d."),
    "finanziari globali":("Finanziari","sector","Globale"),
    "tecnologia hardware":("Tecnologia","selective","n.d."),
    "beni di prima necessità selettivi":("Consumi di base","selective","n.d."),
    "industriali europei legati a difesa e reti":("Industriali","selective","Europa"),
    "sanità difensiva selettiva":("Salute","selective","n.d."),
    "banche usa ed europee":("Finanziari","selective","USA ed Europa"),
    "industriali · ampliamento del ciclo":("Industriali","selective","n.d."),
    "industriali · elettrificazione":("Industriali","selective","n.d."),
    "tecnologia · hyperscaler vs neocloud":("Tecnologia","selective","n.d."),
    "tecnologia · ia e ritorno economico":("Tecnologia","selective","n.d."),
    "sanità · innovazione":("Salute","selective","n.d."),
    "tecnologia · sovranità e semiconduttori":("Tecnologia","selective","n.d."),
    "finanziari":("Finanziari","sector","n.d."),
    "sanità":("Salute","sector","n.d."),
    "tecnologia emergente selettiva":("Tecnologia","selective","Emergenti"),
    "aerospazio e difesa":("Industriali","selective","n.d."),
    "biotecnologie":("Salute","selective","n.d."),
}
for s in SECTORS:
    ALIASES.setdefault(s.casefold(),(s,"sector","n.d."))

def mapping(v):
    # Future explicit sector records use the precise prefix plus sector_scope.
    # Generic technology mentions, macro trends, and bond observations do not qualify.
    if v.get("macro")=="Azionario":
        return ALIASES.get(str(v.get("micro") or "").strip().casefold())
    if v.get("origin")=="new":
        label=str(v.get("asset") or "")
        if label.startswith("Azionario settoriale — "):
            sector=label[len("Azionario settoriale — "):]
            scope=v.get("sector_scope")
            if sector in SECTORS and scope in ("sector","selective"):
                region=v.get("sector_region")
                return sector,scope,region if isinstance(region,str) and region.strip() else "n.d."
    return None

def project(roster, views):
    groups=defaultdict(list)
    for v in views:
        if v.get("manager") not in roster or v.get("context_only") or v.get("semantic_review")!="distinct_verified":
            continue
        if not v.get("evidence") or not v.get("publication_date") or v.get("stance") not in ("positive","negative","neutral"):
            continue
        if v["stance"]=="neutral" and v.get("explicit_neutral") is not True:
            continue
        try:
            u=urlsplit(v.get("source_url",""))
            if u.scheme!="https" or not u.hostname: continue
        except (ValueError,TypeError):
            continue
        m=mapping(v)
        if not m: continue
        sector,scope,region=m
        kind=v.get("view_kind")
        if kind=="relative": scope="relative"
        elif kind not in ("allocation","qualitative","directional","strategic"): continue
        # A regional sector is not a global sector-wide vote: scope stays explicit.
        if scope=="sector" and region not in ("Globale","n.d."):
            scope="selective"
        groups[sector,scope].append(dict(v,sector_region=region))
    def distribution(items):
        by_house=defaultdict(list)
        for v in items: by_house[v["manager"]].append(v)
        counts=Counter()
        for vs in by_house.values():
            st={v["stance"] for v in vs}
            counts["mixed" if len(st)!=1 or any(v.get("active_conflict") for v in vs) else next(iter(st))]+=1
        counts["missing"]=len(roster)-len(by_house)
        return counts
    rows=[]
    for sector in SECTORS:
        scopes={s:sorted(groups[sector,s],key=lambda v:(v["publication_date"],v["manager"],v["asset"]),reverse=True)
                for s in ("sector","selective","relative")}
        rows.append(dict(sector=sector,scopes=scopes,broad=distribution(scopes["sector"]),
                         selective=distribution(scopes["selective"])))
    return rows

def render(roster,views,*,esc,highlight,source,badge,judgment_badge,table,row,recency_line,fresh):
    rows=project(roster,views)
    count=lambda c:sum(c[k] for k in ("positive","neutral","negative","mixed"))
    def stat(c):
        return f'{count(c)}/{len(roster)} case · {c["positive"]} positive, {c["neutral"]} neutrali, {c["negative"]} negative, {c["mixed"]} discordanti'
    result=[]
    select_favorable=[]; select_prudent=[]
    for p in rows:
        c=p["broad"]; sub=p["selective"]
        label,signal=classify(c)
        # The selective semaphor explicitly describes subsets only.
        slabel,ssignal=classify(sub)
        if ssignal=="positive": select_favorable.append(p["sector"])
        if ssignal=="negative": select_prudent.append(p["sector"])
        evidence=[]
        scope_labels={"sector":"Intero settore","selective":"Comparto / area selettiva","relative":"Preferenza relativa — non conteggiata"}
        observations=sorted(((v,scope_labels[scope]) for scope in scope_labels for v in p["scopes"][scope]),key=lambda item:(item[0]["publication_date"],item[0]["manager"]),reverse=True)
        for v,label2 in observations:
                info=esc(v["publication_date"])+" · "+esc(v["sector_region"])+" · "+esc(v.get("horizon") or "orizzonte n.d.")+" · "+esc(v.get("mandate") or "mandato n.d.")
                evidence.append('<li><strong>'+esc(v["manager"])+'</strong> · '+esc(label2)+' · '+badge(v["stance"])+' · '+esc(v["asset"])+' <small>'+info+' · '+source(v["source_url"])+'</small><p>'+highlight(v["evidence"])+'</p></li>')
        details='<details><summary>Motivazioni e fonti ('+str(len(evidence))+')</summary><ul>'+''.join(evidence)+'</ul></details>' if evidence else 'n.d.'
        result.append(row('<strong>'+esc(p["sector"])+'</strong>'+recency_line([v for v,_ in observations])+fresh([v for v,_ in observations],compact=True),
             judgment_badge(signal,label)+'<p>'+esc(stat(c))+'</p>',
             judgment_badge(ssignal,slabel)+'<p>'+esc(stat(sub))+'</p>', details))
    n=sum(bool(p["scopes"]["sector"] or p["scopes"]["selective"] or p["scopes"]["relative"]) for p in rows)
    # Editorial judgment is grounded in the observed distribution, not synthetic directions.
    lead=f'Indicazioni settoriali disponibili in {n}/{len(SECTORS)} settori.'
    if select_favorable: lead+=' Opportunità selettive con prevalenza favorevole: '+', '.join(select_favorable)+'.'
    if select_prudent: lead+=' Prudenza sui comparti selettivi: '+', '.join(select_prudent)+'.'
    if not any(classify(p["broad"])[1] in ("positive","negative","neutral") for p in rows):
        lead+=' La copertura non permette un giudizio direzionale prevalente sull’intero settore; non estendo alle componenti non citate le opportunità selettive.'
    return '<details class="archive" id="settori"><summary>Azionario — analisi settoriale ('+str(n)+'/11)</summary>'+fresh([v for p in rows for vs in p['scopes'].values() for v in vs])+'<p><strong>Valutazione:</strong> '+highlight(lead)+'</p><p>Estrazione dalle sole view attive già documentate; nessuna ricerca aggiuntiva. Una casa per settore e ambito. I semafori descrittivi richiedono almeno tre case e maggioranza assoluta; non sono consensus. Le preferenze relative restano solo tra le evidenze. I comparti selettivi non sono voti sull’intero settore.</p>'+table(["Settore","Intero settore","Comparti / aree selettive","Motivazioni e fonti"],result)+'</details>'


