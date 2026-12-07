"""Produce a compact public-URL-only handoff for native ChatGPT.
No raw article text, private links, API credentials or financial conclusions.
"""
import argparse,csv,json
from pathlib import Path
from urllib.parse import urlsplit
from coverage import save,load,MANAGERS,now
from worklist import canonical,eligible_url,worklist,read_rows

def build(sources,candidates,baseline):
    catalog=worklist(sources)
    by_manager={m:[] for m in MANAGERS}
    seen=set()
    for r in candidates:
        m=canonical(r.get("institution_name",""))
        u=r.get("candidate_url","").strip()
        if m not in by_manager or not eligible_url(u): continue
        key=(m,u)
        if key in seen: continue
        seen.add(key)
        by_manager[m].append({"url":u,"source_id":r.get("source_id",""),
            "discovered_at":r.get("discovered_at_utc",""),
            "date_candidate":r.get("publication_date",""),
            "status":"unread_candidate"})
    for group in catalog["groups"]:
        for m,rows in group["managers"].items():
            for r in rows:
                u=r["url"]
                if (m,u) not in seen:
                    by_manager[m].append({"url":u,"source_id":r["source_id"],"status":"official_seed"})
            by_manager[m].sort(key=lambda r:r.get("discovered_at",""),reverse=True)
    return {"schema":"3.1-free","created_at":now(),"baseline_date":baseline["date"],
        "baseline_ids":list(map(str,baseline["view_ids"])),
        "groups":[{"group":g["group"],"managers":{m:by_manager[m] for m in g["managers"]}} for g in catalog["groups"]],
        "aggregators":catalog["aggregators"],"missing_sources":catalog["missing_sources"],
        "candidate_count":sum(map(len,by_manager.values())),"consulted_managers":0}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default=".");p.add_argument("--output",required=True)
    a=p.parse_args();root=Path(a.root)
    q=build(read_rows(root/"sources.csv"),read_rows(root/"document_candidates.csv"),load(root/"research_curated/latest_report_baseline.json"))
    save(a.output,q)
    print("Candidate URLs:",q["candidate_count"],"Missing sources:",q["missing_sources"])
if __name__=="__main__":main()
