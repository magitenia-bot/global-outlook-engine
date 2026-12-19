"""Write an immutable shadow edition; verify its exact HTTPS bytes.

The official publisher/baseline is never touched. An absent endpoint is not a pass.
"""
import argparse,hashlib,json,re,time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import urlopen

SECTIONS={"sintesi","matrice","gestori","timeline","archivio","metodo"}
class Structure(HTMLParser):
    def __init__(self): super().__init__();self.ids=set()
    def handle_starttag(self,tag,attrs):
        i=dict(attrs).get("id")
        if i:self.ids.add(i)
def prepare(report_path,consensus_path,destination,edition):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",edition): raise ValueError("Invalid edition")
    raw=report_path.read_bytes()
    text=raw.decode("utf-8")
    parser=Structure();parser.feed(text)
    if not SECTIONS<=parser.ids: raise ValueError("Missing HTML sections")
    today=datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()
    if not re.search(r"<p>"+today+r"T",text): raise ValueError("Incorrect edition date")
    analysis=json.loads(consensus_path.read_text(encoding="utf-8"))
    if len(analysis["coverage"])!=30 or len({v["manager"] for v in analysis["coverage"]})!=30: raise ValueError("Invalid roster coverage")
    for g in analysis["consensus"]:
        if g["votes"]!=sum(g[k] for k in ("positive","neutral","negative")): raise ValueError("Invalid vote totals")
        if g["votes"]<3 and (g.get("balance") is not None or g.get("status")!="insufficient_sample"): raise ValueError("Insufficient consensus sample")
    path=destination/"editions"/(edition+".html")
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and path.read_bytes()!=raw: raise ValueError("Immutable edition conflict")
    path.write_bytes(raw)
    return {"edition":edition,"date":today,"relative_path":"editions/"+edition+".html","sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw)}
def verify(base,manifest,opener=urlopen,sleep=time.sleep):
    url=base.rstrip("/")+"/"+manifest["relative_path"]
    if urlsplit(url).scheme!="https" or not urlsplit(url).hostname: raise ValueError("Shadow endpoint must be HTTPS")
    attempts=[]
    for i in range(2):
        try:
            with opener(url,timeout=20) as r:
                body=r.read(manifest["size"]+1)
                if r.status!=200 or r.geturl()!=url or hashlib.sha256(body).hexdigest()!=manifest["sha256"]: raise ValueError("HTTP/URL/body digest mismatch")
            return dict(manifest,url=url,status="verified",attempts=i+1)
        except (OSError,ValueError) as e:
            attempts.append(str(e)[:200])
            if i==0:sleep(90)
    return dict(manifest,url=url,status="verification_failed",errors=attempts)
if __name__=="__main__":
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("prepare");a.add_argument("--report",type=Path,required=True);a.add_argument("--consensus",type=Path,required=True);a.add_argument("--destination",type=Path,required=True);a.add_argument("--edition",required=True)
    b=sub.add_parser("verify");b.add_argument("--base",required=True);b.add_argument("--manifest",type=Path,required=True)
    n=p.parse_args()
    result=prepare(n.report,n.consensus,n.destination,n.edition) if n.command=="prepare" else verify(n.base,json.loads(n.manifest.read_text()))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result.get("status")=="verification_failed":raise SystemExit(1)
