"""Interpretative overview of the active view distribution; not a new consensus."""
from collections import Counter
from static_views import ASSETS, canonical

def classify(counts):
    # Every house counts once per asset; conflict is not neutral.
    n=sum(counts[k] for k in ("positive","neutral","negative","mixed"))
    if n < 3:
        return "Copertura insufficiente", "missing"
    for k,label in (("positive","Orientamento favorevole"),("negative","Orientamento prudente"),("neutral","Prevalenza neutrale esplicita")):
        if counts[k] > n/2:
            return label,k
    return "Quadro eterogeneo", "mixed"

def coverage_counts(roster, views):
    """Count unique houses that actually enter the descriptive matrix, not just active views."""
    scope=set(roster)
    active={v["manager"] for v in views if v["manager"] in scope}
    contributing={v["manager"] for v in views if v["manager"] in scope
                  and (v.get("canonical_asset") or canonical(v)) in ASSETS
                  and v.get("view_kind") not in ("relative","fund","unclassified")}
    return len(active),len(contributing)

def overview(profiles, roster_size, comparable_count, *, active_count=None, contributing_count=None):
    buckets=Counter(p["signal"] for p in profiles)
    # List asset classes, do not aggregate votes across heterogeneous scopes.
    def names(kind):
        return ", ".join(p["asset"] for p in profiles if p["signal"]==kind)
    favorable=names("positive"); prudent=names("negative"); neutral=names("neutral"); mixed=names("mixed")
    if favorable and prudent:
        lead="La mia lettura è selettiva: le indicazioni favorevoli non sono generalizzate a tutte le classi di investimento."
    elif favorable:
        lead="La mia lettura è costruttiva solo nei segmenti che mostrano una prevalenza favorevole; la copertura limita la generalizzazione."
    elif prudent:
        lead="La mia lettura privilegia la cautela nei segmenti con prevalenza negativa, senza estenderla ai segmenti non coperti."
    else:
        lead="Non emerge un orientamento trasversale sufficientemente supportato: il quadro resta selettivo e incerto."
    paragraphs=[]
    if contributing_count is not None and active_count is not None:
        share=f"{100*contributing_count/max(roster_size,1):.1f}".replace(".",",")
        paragraphs.append(f"Base della valutazione descrittiva: {contributing_count}/{roster_size} case ({share}%) con almeno un orientamento utilizzabile; {active_count}/{roster_size} case con view attive complessive. Le case sono contate una sola volta, non sono voti comparabili.")
    if favorable: paragraphs.append("Aree di maggiore convergenza favorevole: "+favorable+".")
    if prudent: paragraphs.append("Aree di maggiore prudenza: "+prudent+".")
    if neutral: paragraphs.append("Neutralità esplicita prevalente: "+neutral+".")
    if mixed: paragraphs.append("Divergenze senza prevalenza: "+mixed+".")
    by_asset={p["asset"]:p for p in profiles}
    def signal(asset):
        return by_asset.get(asset,{}).get("signal","missing")
    def conflicts(asset):
        c=by_asset.get(asset,{}).get("counts",Counter())
        return bool(c["negative"] or c["mixed"]) and bool(c["positive"] or c["mixed"])
    equity=("Azionario globale","Azionario USA","Azionario Europa","Azionario emergenti")
    if sum(signal(a)=="positive" for a in equity)>=2:
        paragraphs.append("Azionario: la convergenza di più aree sostiene un'impostazione costruttiva ma selettiva; "
                          "non implica un sovrappeso rispetto a un benchmark comune.")
        if any(conflicts(a) for a in equity):
            paragraphs.append("Le divergenze regionali richiedono di distinguere le singole esposizioni e le motivazioni, senza estendere automaticamente il giudizio globale.")
    if signal("Governativi USA BT")=="positive" and conflicts("Governativi USA MLT"):
        paragraphs.append("Tassi USA: la preferenza descrittiva sulle scadenze brevi è più omogenea di quella sulle medio-lunghe. Il segnale non equivale a una preferenza generalizzata per l'aumento della duration.")
    if signal("Corporate IG Euro")=="positive" and signal("Corporate HY USA")=="negative":
        paragraphs.append("Credito: l'orientamento favorevole sull'investment grade europeo e quello prudente sull'high yield USA suggeriscono che la ricerca di reddito non coincide con una propensione indiscriminata al rischio di credito.")
    if signal("Obbligazionario emergenti")=="positive":
        paragraphs.append("Debito emergente: l'interesse è visibile, ma va letto nei mandati e nelle valute effettivamente citati; non è una view valutaria uniforme.")
    if any(signal(a) in ("missing","mixed") or conflicts(a) for a in ("Oro","EUR/USD","Brent")):
        paragraphs.append("Diversificatori: oro, cambio e petrolio hanno indicazioni limitate o divergenti; non ricavo da esse una direzione comune per le coperture.")
    if buckets["missing"]: paragraphs.append(f"Su {buckets['missing']} classi le indicazioni provengono da meno di tre case: non attribuisco un giudizio direzionale complessivo.")
    paragraphs.append(f"Perimetro: {roster_size} case monitorate; {comparable_count} gruppi formalmente comparabili. Il giudizio è descrittivo, non una raccomandazione di allocazione né un consenso tra mandati e orizzonti differenti.")
    return lead,paragraphs
