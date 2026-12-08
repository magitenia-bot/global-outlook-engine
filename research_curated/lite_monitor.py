"""Incremental public-source monitor. No automatic financial stance inference."""
import csv, json, hashlib, pathlib, datetime, urllib.request, urllib.parse, concurrent.futures
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/"research_curated"/"lite"
TOP=("BlackRock","J.P. Morgan Asset Management","Amundi","PIMCO","Goldman Sachs Asset Management","Morgan Stanley Investment Management","Vanguard","Fidelity International","Capital Group","UBS Asset Management","State Street Investment Management","Wellington Management","Allianz Global Investors","Schroders","Pictet Asset Management")
class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=set()
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href: self.links.add(href)
def check(row,old):
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    result={"manager":row["institution_name"],"url":row["source_url"],"checked_at":now}
    try:
        req=urllib.request.Request(row["source_url"],headers={"User-Agent":"GlobalOutlookMonitor/1.0"})
        with urllib.request.urlopen(req,timeout=20) as response:
            data=response.read(4000001)
            if len(data)>4000000: raise ValueError("response too large")
            parser=Links(); parser.feed(data.decode("utf-8",errors="replace"))
            links=sorted(parser.links)
            digest=hashlib.sha256(data).hexdigest()
            links=sorted({urllib.parse.urljoin(response.geturl(), link) for link in links if not link.startswith(("#","javascript:","mailto:"))})
            pending=dict(old.get("pending",{}))
            if old.get("hash")!=digest:
                pending[digest]={"detected_at":now,"url":response.geturl(),"new_links":sorted(set(links)-set(old.get("links",[])))}
            result.update(hash=digest,status="unchanged" if old.get("hash")==digest else "candidate_requires_reading",links=links,final_url=response.geturl(),pending=pending)
    except Exception as exc:
        result.update(status="access_error",error=str(exc),hash=old.get("hash"),pending=old.get("pending",{}),links=old.get("links",[]))
    return result
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    target=OUT/"source_status.json"
    previous=json.loads(target.read_text()) if target.exists() else {}
    with (ROOT/"sources.csv").open(encoding="utf-8-sig") as f:
        rows=[r for r in csv.DictReader(f) if r["institution_name"] in TOP and r["status"]=="active"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(lambda r:check(r,previous.get(r["source_id"],{})),rows))
    state={r["source_id"]:v for r,v in zip(rows,results)}
    tmp=target.with_suffix(".tmp"); tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2)); tmp.replace(target)
    covered={r["manager"] for r in results if r["status"]!="access_error"}
    print(json.dumps({"accessible":len(covered),"missing":sorted(set(TOP)-covered),"sources":len(rows)}))
if __name__=="__main__": main()
