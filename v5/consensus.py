"""Conservative consensus for explicitly reviewed comparable views."""
from collections import defaultdict, Counter
def consensus(views):
    groups=defaultdict(list)
    for v in views:
        if v.get("semantic_review")!="distinct_verified" or v.get("context_only"): continue
        if not all(v.get(k) for k in ("manager","asset","horizon","publication_date","stance")): continue
        if v["stance"] not in ("positive","neutral","negative"): continue
        if v["stance"]=="neutral" and v.get("explicit_neutral") is not True: continue
        mandate=v.get("mandate")
        # Unclassified legacy teams remain isolated; never infer a mandate.
        scope=("mandate:"+mandate) if isinstance(mandate,str) and mandate.strip() else ("unclassified:"+v["manager"]+":"+v.get("team",""))
        groups[(v["asset"],v["horizon"],v.get("comparator",""),scope,v["manager"])].append(v)
    buckets=defaultdict(Counter)
    conflicts=defaultdict(int)
    for (asset,horizon,comparator,team,manager),items in groups.items():
        key=(asset,horizon,comparator,team)
        latest=max(v["publication_date"] for v in items)
        stances={v["stance"] for v in items if v["publication_date"]==latest}
        if len(stances)!=1:
            conflicts[key]+=1
            continue
        buckets[key][next(iter(stances))]+=1
    result=[]
    for key in sorted(set(buckets)|set(conflicts)):
        c=buckets[key]; n=sum(c.values())
        result.append(dict(asset=key[0],horizon=key[1],comparator=key[2],team=key[3],positive=c["positive"],neutral=c["neutral"],negative=c["negative"],votes=n,conflicts=conflicts[key],status="comparable_consensus" if n>=3 else "insufficient_sample",balance=(c["positive"]-c["negative"])/n if n>=3 else None))
    return result
