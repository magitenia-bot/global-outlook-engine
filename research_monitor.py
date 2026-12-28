#!/usr/bin/env python3
"""Public-source discovery only. Never generates investment recommendations."""
import csv, datetime as dt, hashlib, io, json, os, pathlib, re, time
import urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT=pathlib.Path(__file__).resolve().parent
OUT=ROOT/"research_monitor"
OUT.mkdir(exist_ok=True)
STATE=OUT/"state.json"
EVENTS=OUT/"discovered_documents.csv"
HEADERS=["found_at_utc","manager","source_url","document_url","title","source_type","status","content_hash"]
REGISTRIES=[
 "independent_boutiques_registry_2026-11-11.csv",
 "asia_emerging_traditional_managers_registry_2026-11-10.csv",
 "alternative_managers_registry_2026-11-10.csv",
 "citywire_source_registry_2026-11-11.csv",
 "morningstar_source_registry_2026-11-11.csv",
]
MAX_FETCH=80
MAX_SEARCH=40
UA="GlobalOutlookResearchMonitor/1.0 (public research discovery; contact repository owner)"
class PageTitle(HTMLParser):
 def __init__(self): super().__init__(); self.in_title=False; self.title=[]
 def handle_starttag(self,tag,attrs):
  if tag=="title": self.in_title=True
 def handle_endtag(self,tag):
  if tag=="title": self.in_title=False
 def handle_data(self,data):
  if self.in_title: self.title.append(data)
def request(url):
 if not url.startswith("https://"): raise ValueError("HTTPS only")
 req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"text/html,application/rss+xml,application/xml,application/pdf;q=0.8,*/*;q=0.3"})
 with urllib.request.urlopen(req,timeout=12) as res:
  final=res.geturl()
  if not final.startswith("https://"): raise ValueError("non-HTTPS redirect")
  content_type=res.headers.get("Content-Type","").lower()
  if not any(t in content_type for t in ("text/","xml","pdf")): raise ValueError("unsupported content")
  body=res.read(400_001)
  partial = len(body)>400_000
  # Partial scans are valid discovery evidence, never full-document verification.
  return final,body[:400_000],content_type,partial
def rows(path):
 if not path.exists(): return []
 with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def names_and_sources():
 """Research the approved catalog of 30 managers."""
 scope=json.loads((ROOT/"research_curated/global_outlook_contract.json").read_text(encoding="utf-8"))["research_scope"]
 allowed=set(scope["managers"])
 aliases=scope.get("aliases",{})
 config=lean_config()
 if config is not None:
  if set(config)!=allowed:raise ValueError("Lean roster does not match approved scope")
  return sorted(allowed),[(1,m,config[m]["primary"]) for m in sorted(allowed)]
 names=set()
 sources={}
 for row in rows(ROOT/"sources.csv"):
  name=(row.get("institution_name") or "").strip()
  canonical=aliases.get(name,name)
  url=(row.get("source_url") or "").strip()
  status=(row.get("status") or "").strip().lower()
  if canonical not in allowed:
   continue
  names.add(canonical)
  if not url.startswith("https://") or status not in ("active","verified"):
   continue
  try: priority=int(row.get("priority") or "3")
  except ValueError: priority=3
  key=(canonical,url)
  sources[key]=min(sources.get(key,3),max(1,min(3,priority)))
 return sorted(names),sorted((priority,name,url) for (name,url),priority in sources.items())
def lean_config():
 path=ROOT/"v5/lean_sources.json"
 return json.loads(path.read_text(encoding="utf-8"))["managers"] if path.exists() else None
def event_key(row):
 return (row.get("manager"),row.get("document_url"),row.get("content_hash"))
def append_event(row,existing_keys=None):
 if existing_keys is None:existing_keys={event_key(r) for r in rows(EVENTS)}
 key=event_key(row)
 if key in existing_keys:return False
 header=not EVENTS.exists() or EVENTS.stat().st_size==0
 with EVENTS.open("a",newline="",encoding="utf-8") as f:
  w=csv.DictWriter(f,fieldnames=HEADERS)
  if header:w.writeheader()
  w.writerow(row)
 existing_keys.add(key)
 return True
def discovery_query(name,now):
 # Broaden discovery while keeping only one RSS request per house. News
 # results are candidates, not attribution or publication-date evidence.
 return ('"'+name+'" ("investment outlook" OR "market outlook" OR "asset allocation" OR '
         '"investment views" OR "fixed income outlook" OR "equity outlook" OR '
         '"'+str(now.year+1)+' outlook" OR "strategia di investimento" OR "prospettive di mercato") when:60d')

def main():
 now=dt.datetime.now(dt.timezone.utc)
 mode=os.environ.get("RESEARCH_MODE","hourly")
 state=json.loads(STATE.read_text()) if STATE.exists() else {"hashes":{},"cursor":0,"search_cursor":0}
 names,sources=names_and_sources()
 lean=lean_config()
 fetched_managers=set();attempted_managers=set();fallback_attempted=set()
 last_changed=state.setdefault("lean_last_changed",{})
 cursor=int(state.get("cursor",0)); search_cursor=int(state.get("search_cursor",0))
 examined=changed=source_errors=partial_scans=successful_scans=0
 searches=successful_searches=search_errors=search_new_records=0
 issues=[]
 existing_keys={event_key(r) for r in rows(EVENTS)}
 # Rotate to cover all known URLs over successive hours, without hammering a single domain.
 chosen=[sources[(cursor+i)%len(sources)] for i in range(min(MAX_FETCH,len(sources)))] if sources else []
 state["cursor"]=(cursor+len(chosen))%len(sources) if sources else 0
 for _,name,url in chosen:
  examined+=1
  attempted_managers.add(name)
  try:
   final,body,ctype,partial=request(url)
   successful_scans+=1
   fetched_managers.add(name)
   if partial:partial_scans+=1
   digest=hashlib.sha256(body).hexdigest()
   key=hashlib.sha256((name+"|"+url).encode()).hexdigest()
   if state["hashes"].get(key)!=digest:
    last_changed[name]=now.isoformat()
    title="PDF document" if "pdf" in ctype else ""
    if not title:
     parser=PageTitle();parser.feed(body.decode("utf-8","replace"));title=" ".join(parser.title).strip()[:240]
    if append_event({"found_at_utc":now.isoformat(),"manager":name,"source_url":url,"document_url":final,"title":title,"source_type":"registered_source","status":("partial_scan_requires_ChatGPT_document_analysis" if partial else "requires_ChatGPT_document_analysis"),"content_hash":digest},existing_keys):changed+=1
   state["hashes"][key]=digest
  except Exception as e:
   source_errors+=1
   code=getattr(e,"code",None)
   category=("throttled" if code==429 else "access_restricted" if code in (401,403) else "redirect_error" if code in (301,302,303,307,308) else "other_error")
   issues.append({"manager":name,"source_url":url,"category":category,"http_code":code,"message":str(e)[:180]})
   print("SOURCE_ERROR",category,name,url,type(e).__name__,str(e)[:120])
   if lean is not None and name not in fallback_attempted and lean[name].get("fallback"):
    fallback_attempted.add(name)
    chosen.append((2,name,lean[name]["fallback"][0]))
  time.sleep(0.15)
 # Daily discovery uses public news RSS search. A result is only a candidate, never a validated view.
 if mode=="daily" and names:
  if lean is not None:
   def stale(name):
    try:return (now-dt.datetime.fromisoformat(last_changed[name])).days>=7
    except (ValueError,TypeError,KeyError):return True
   names_for_search=[n for n in names if n not in fetched_managers or stale(n)]
  else:names_for_search=names
  selected=[names_for_search[(search_cursor+i)%len(names_for_search)] for i in range(min(MAX_SEARCH,len(names_for_search)))] if names_for_search else []
  state["search_cursor"]=(search_cursor+len(selected))%len(names_for_search) if names_for_search else 0
  for name in selected:
   searches+=1
   query=urllib.parse.quote(discovery_query(name,now))
   url="https://news.google.com/rss/search?q="+query+"&hl=en-US&gl=US&ceid=US:en"
   try:
    _,body,_,partial=request(url)
    if partial:raise ValueError("search RSS exceeds scan limit; no candidate inferred")
    root=ET.fromstring(body)
    successful_searches+=1
    for item in root.findall("./channel/item")[:10]:
     link=(item.findtext("link") or "").strip()
     title=(item.findtext("title") or "").strip()
     if not link.startswith("https://"):continue
     digest=hashlib.sha256((link+title).encode()).hexdigest()
     if append_event({"found_at_utc":now.isoformat(),"manager":name,"source_url":url,"document_url":link,"title":title[:240],"source_type":"search_candidate","status":"unverified_attribution_and_view","content_hash":digest},existing_keys):
      changed+=1;search_new_records+=1
   except Exception as e:
    search_errors+=1
    issues.append({"manager":name,"source_url":url,"category":"search_error","http_code":getattr(e,"code",None),"message":str(e)[:180]})
    print("DISCOVERY_ERROR",name,type(e).__name__,str(e)[:120])
   time.sleep(0.15)
 STATE.write_text(json.dumps(state,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
 (OUT/"last_run.json").write_text(json.dumps({"utc":now.isoformat(),"mode":mode,"registered_managers":len(names),"registered_sources":len(sources),"sources_checked":examined,"sources_successfully_read":successful_scans,"sources_failed":source_errors,"source_catalog_coverage_percent":round(100*len(attempted_managers)/len(names),1) if names else 0,"primary_managers_attempted":len(attempted_managers),"managers_with_access":len(fetched_managers),"fallback_attempted":len(fallback_attempted),"research_profile":"5.1-lean" if lean else "legacy","priority1_registered":sum(x[0]==1 for x in sources),"priority2_registered":sum(x[0]==2 for x in sources),"priority3_registered":sum(x[0]==3 for x in sources),"source_scan_policy":"One strategic source per house; alternate on failure; RSS daily only for gaps/stale sources" if lean else "rotating catalog; each run covers up to 80 registered URLs; no view classified without source reading","new_records":changed,"partial_scans":partial_scans,"errors":source_errors+search_errors,"searches_attempted":searches,"searches_successfully_read":successful_searches,"searches_failed":search_errors,"search_new_records":search_new_records,"error_categories":{category:sum(i["category"]==category for i in issues) for category in ("access_restricted","throttled","redirect_error","other_error","search_error")},"view_classifications_created":0},indent=2)+"\n",encoding="utf-8")
 (OUT/"last_errors.json").write_text(json.dumps({"utc":now.isoformat(),"issues":issues},indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
 print("RESULT",mode,"managers",len(names),"sources",len(sources),"checked",examined,"new",changed,"partial",partial_scans,"errors",source_errors+search_errors)
if __name__=="__main__":main()
