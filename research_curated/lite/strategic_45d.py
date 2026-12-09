"""Read-only 45D consensus. No network, no archive writes. Python standard library."""
import csv, datetime as dt, json, sys, collections
TOP = ("BlackRock","J.P. Morgan Asset Management","Amundi","PIMCO","Goldman Sachs Asset Management","Morgan Stanley Investment Management","Vanguard","Fidelity International","Capital Group","UBS Asset Management","State Street Investment Management","Wellington Management","Allianz Global Investors","Schroders","Pictet Asset Management")
GROUPS = {
"Azionario globale":("Azionario","Azionario globale","Globale"),
"Azionario USA":("Azionario","USA generale","Azionario USA","Stati Uniti"),
"Azionario Europa":("Azionario","Europa generale","Azionario Europa","Europa"),
"Azionario emergenti":("Azionario","Mercati emergenti","Azionario emergenti"),
"Governativi USA BT":("Obbligazionario","USA BT","Governativi USA BT","Treasury USA breve termine","Treasury USA brevi","Treasury USA 1–3 anni"),
"Governativi USA MLT":("Obbligazionario","USA MLT","Treasury USA lungo termine","Treasury USA lunghi","Treasury USA decennale"),
"Governativi Euro BT":("Obbligazionario","Euro BT"),
"Governativi Euro MLT":("Obbligazionario","Euro MLT"),
"Corporate IG USA":("Obbligazionario","IG USA","Investment grade USA"),
"Corporate IG Euro":("Obbligazionario","IG Euro","Corporate IG Euro","Corporate IG Europa","Investment grade Euro"),
"Corporate HY USA":("Obbligazionario","High yield USA"),
"Corporate HY Euro":("Obbligazionario","High yield euro","High yield europeo","Corporate HY Euro"),
"Obbligazionario emergenti":("Obbligazionario","Debito emergente","Obbligazionario emergenti"),
"Oro":("Materie prime e oro","Oro"),
"EUR/USD":("Valute","EUR/USD"),
"Brent":("Materie prime","Brent")}
# Explicit aliases only: no inference from sector to broad market.
ALIASES = {
"Azionario globale": ("Azionario globale selettivo","Azioni globali selettive","Azionario globale diversificato"),
"Azionario USA": ("Azionario USA large cap","Azionario USA · valutazioni dopo il ribasso","Azionario USA e ampiezza della rotazione"),
"Azionario emergenti": ("Azionario emergenti selettivo","Mercati emergenti selezionati"),
"Governativi USA BT": ("Treasury USA breve termine","Treasury USA 1–3 anni"),
"Governativi USA MLT": ("Governativi USA medio",),
"Corporate IG USA": ("IG USA a 1–3 anni",),
"Obbligazionario emergenti": ("Debito emergente in valuta locale","Debito emergente valuta locale","Debito emergente LC e HC","Debito emergente locale e in dollari","Debito emergente selettivo","Debito emergente sovrano e corporate","Debito emergente · locale e crediti selezionati","Debito emergente hard currency e local currency selettivo","Debito EM in valuta forte","Debito EM in valuta locale","EM HC","EM LC"),
"Oro": ("Oro nel breve periodo","Oro e diversificazione")}
def run(rows, end):
    start=end-dt.timedelta(days=44)
    mapping={(v[0].casefold(),a.casefold()):k for k,v in GROUPS.items() for a in v[1:]}
    mapping[("materie prime","oro")]="Oro"
    for k, aliases in ALIASES.items():
        for alias in aliases:
            mapping[(GROUPS[k][0].casefold(),alias.casefold())]=k
    selected=[]; monthly=[]; monthly_rows=[]; seen=set(); unmapped=[]
    for r in rows:
        if r["manager"] not in TOP or r["id"] in seen: continue
        seen.add(r["id"])
        try: d=dt.date.fromisoformat(r["date"])
        except ValueError:
            if len(r["date"])==7 and start.strftime("%Y-%m")<=r["date"]<=end.strftime("%Y-%m"): monthly.append(r["id"]); monthly_rows.append(r)
            continue
        if not start<=d<=end: continue
        selected.append((d,r))
    def summarize(lo,hi):
        buckets=collections.defaultdict(list)
        for d,r in selected:
            if not lo<=d<=hi: continue
            k=mapping.get((r["macro"].casefold(),r["micro"].casefold()))
            if k and r["stance"] in ("positive","neutral","negative"): buckets[k,r["manager"]].append((d,r))
        result={}
        for k in GROUPS:
            votes={}; evidence={}; conflicts=[]
            for manager in TOP:
                b=buckets.get((k,manager),[])
                if not b: continue
                last=max(d for d,r in b); latest=[r for d,r in b if d==last]
                st={r["stance"] for r in latest}
                if len(st)!=1: conflicts.append(manager); continue
                votes[manager]=st.pop(); evidence[manager]=[r["id"] for r in latest]
            c=collections.Counter(votes.values()); n=len(votes)
            result[k]={"positive":c["positive"],"neutral":c["neutral"],"negative":c["negative"],"missing":15-n,"coverage":n/15,"net":round(100*(c["positive"]-c["negative"])/n,1) if n else None,"votes":votes,"ids":evidence,"conflicts":conflicts}
        return result
    windows=[summarize(start+dt.timedelta(days=i*15),start+dt.timedelta(days=i*15+14)) for i in range(3)]
    full=summarize(start,end)
    for k,v in full.items():
        a,b=windows[0][k]["votes"],windows[2][k]["votes"]
        common=set(a)&set(b); score={"positive":1,"neutral":0,"negative":-1}
        v["momentum"]=round(50*sum(score[b[m]]-score[a[m]] for m in common)/len(common),1) if common else None
        v["matched_managers"]=len(common)
        n=15-v["missing"]
        v["coverage_status"]="adequate" if n>=8 else "limited" if n>=4 else "insufficient"
        v["momentum_reliable"]=len(common)>=4
        # Do not fabricate conviction intensity or comparable horizons.
        v["direction_score"]=round((v["net"]+100)/2,1) if n>=4 else None
        v["composite_score"]=None
    themes=collections.defaultdict(list)
    for d,r in selected:
        if (r["macro"].casefold(),r["micro"].casefold()) not in mapping:
            themes[r["macro"]].append({k:r.get(k,"") for k in ("id","manager","date","asset","micro","stance","method","url","evidence")})
    monthly_summary=collections.Counter(r["manager"] for r in monthly_rows)
    return {"start":str(start),"end":str(end),"exact_views":len(selected),"monthly_excluded_ids":monthly,"managers":sorted({r["manager"] for d,r in selected}),"consensus":full,"windows":windows,"themes":dict(themes),"monthly_by_manager":dict(monthly_summary),"unmapped_ids":[r["id"] for d,r in selected if (r["macro"].casefold(),r["micro"].casefold()) not in mapping]}
if __name__=="__main__":
    with open(sys.argv[1],encoding="utf-8-sig",newline="") as f:
        print(json.dumps(run(csv.DictReader(f,delimiter=";"),dt.date.fromisoformat(sys.argv[2])),ensure_ascii=False))
