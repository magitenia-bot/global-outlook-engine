"""Static consensus: one current independent vote per comparable dimension."""
from collections import defaultdict, Counter
from static_views import select_active,dimension

def consensus(views,today=None):
    # Keep historical classifications separate from directional/relative votes.
    active,_=select_active(views,today=today)
    buckets=defaultdict(Counter)
    conflicts=defaultdict(set)
    for v in active:
        asset,horizon,mandate,kind,comparator=dimension(v)
        comparable=v.get("comparable",False)
        scope=("mandate:"+mandate) if comparable else ("unclassified:"+v["manager"]+":"+str(v.get("team") or ""))
        key=(asset,horizon,comparator,scope,kind)
        if v.get("active_conflict"):
            conflicts[key].add(v["manager"])
            continue
        buckets[key][v["stance"]]+=1
    result=[]
    for key in sorted(set(buckets)|set(conflicts)):
        c=buckets[key]; n=sum(c.values())
        agrees=n>=3 and key[3].startswith("mandate:")
        result.append(dict(asset=key[0],horizon=key[1],comparator=key[2],team=key[3],view_kind=key[4],
                           positive=c["positive"],neutral=c["neutral"],negative=c["negative"],votes=n,conflicts=len(conflicts[key]),
                           status="comparable_consensus" if agrees else "insufficient_sample",
                           balance=(c["positive"]-c["negative"])/n if agrees else None))
    return result
