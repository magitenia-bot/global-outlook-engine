"""Build the 3.1 discovery worklist from the current source catalog.
The output is a queue, not proof of document consultation.
Keep downloaded document content out of the public repository.
"""
import argparse
import csv
from pathlib import Path
from urllib.parse import urlsplit
from coverage import GROUPS, MANAGERS, AGGREGATORS, save

ALIASES = {"Janus Henderson": "Janus Henderson Investors", "Eurizon Asset Management": "Eurizon", "Vontobel": "Vontobel Asset Management"}
def canonical(name):
    return ALIASES.get(name.strip(), name.strip())
def read_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def eligible_url(url):
    p = urlsplit(url)
    return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
def worklist(sources):
    by_manager = {m: [] for m in MANAGERS}
    ignored = []
    for row in sources:
        name = canonical(row["institution_name"])
        url = row.get("source_url", "").strip()
        if row.get("status", "").lower() != "active":
            continue
        if name not in by_manager or not eligible_url(url):
            ignored.append(row.get("source_id",""))
            continue
        by_manager[name].append({"source_id":row["source_id"],"url":url,"name":row.get("source_name",""),"priority":row.get("priority","")})
    for m in MANAGERS:
        by_manager[m].sort(key=lambda s:(s["priority"] or "9",s["source_id"]))
    return {"schema":"3.1","groups":[{"group":n,"managers":{m:by_manager[m] for m in group}} for n,group in enumerate(GROUPS,1)],
            "missing_sources":[m for m in MANAGERS if not by_manager[m]],"source_count":sum(map(len,by_manager.values())),
            "ignored_source_ids":ignored,"aggregators":list(AGGREGATORS),"consulted_manager_count":0}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sources",default="sources.csv")
    p.add_argument("--output",required=True)
    a=p.parse_args()
    w=worklist(read_rows(a.sources))
    save(a.output,w)
    print("Sources:", w["source_count"], "missing manager sources:",w["missing_sources"])
    raise SystemExit(2 if w["missing_sources"] else 0)
if __name__=="__main__":
    main()
