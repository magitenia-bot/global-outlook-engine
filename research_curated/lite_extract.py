"""Extract readable source documents into a persistent, content-addressed queue."""
import json, hashlib, pathlib, datetime, re, urllib.request
from bs4 import BeautifulSoup
import fitz
ROOT=pathlib.Path(__file__).resolve().parent/"lite"
def main():
    status=json.loads((ROOT/"source_status.json").read_text())
    folder=ROOT/"documents";folder.mkdir(exist_ok=True)
    index=ROOT/"document_queue.json"
    queue=json.loads(index.read_text()) if index.exists() else {}
    for sid,s in status.items():
        if s.get("status")=="access_error":continue
        for digest,p in s.get("pending",{}).items():
            url=p.get("url") or s["url"]
            key=sid+":"+digest
            if key in queue and queue[key].get("status")=="ready":continue
            record={"manager":s["manager"],"url":url,"source_hash":digest,"checked_at":datetime.datetime.now(datetime.timezone.utc).isoformat()}
            try:
                req=urllib.request.Request(url,headers={"User-Agent":"GlobalOutlookResearch/1.0"})
                with urllib.request.urlopen(req,timeout=20) as r:
                    raw=r.read(12000001)
                    if len(raw)>12000000:raise ValueError("Document exceeds size limit")
                    record["final_url"]=r.geturl()
                    mime=r.headers.get("Content-Type","")
                if raw.startswith(b"%PDF") or "application/pdf" in mime:
                    with fitz.open(stream=raw,filetype="pdf") as doc:
                        body="\n".join(page.get_text() for page in doc)
                else:
                    soup=BeautifulSoup(raw,"html.parser")
                    for tag in soup(["script","style","nav","footer","header","noscript"]):tag.decompose()
                    body=(soup.find("article") or soup.find("main") or soup).get_text("\n",strip=True)
                body=re.sub(r"\n{3,}","\n\n",body).strip()
                if len(body)<300:raise ValueError("Insufficient extracted text")
                h=hashlib.sha256(body.encode()).hexdigest()
                target=folder/(h+".txt")
                if not target.exists():target.write_text(body,encoding="utf-8")
                record.update(status="ready",text_sha256=h,path=str(target.relative_to(ROOT.parent.parent)),characters=len(body),publication_date=None)
            except Exception as e:record.update(status="error",error=str(e))
            queue[key]=record
            tmp=index.with_suffix(".tmp");tmp.write_text(json.dumps(queue,ensure_ascii=False,indent=2),encoding="utf-8");tmp.replace(index)
    print("Queue records:",len(queue),"ready:",sum(x["status"]=="ready" for x in queue.values()))
if __name__=="__main__":main()
