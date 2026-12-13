"""Conservative inbox integrator. Dry run by default; single writer required."""
import argparse, csv, io, json, hashlib, re, datetime, pathlib, os, tempfile, unicodedata
ROOT = pathlib.Path(__file__).resolve().parents[1]
HEADER = "id;manager;date;frequency;asset;stance;method;macro;micro;url;evidence;provenance;limits;note".split(";")
TOP = set("BlackRock|J.P. Morgan Asset Management|Amundi|PIMCO|Goldman Sachs Asset Management|Morgan Stanley Investment Management|Vanguard|Fidelity International|Capital Group|UBS Asset Management|State Street Investment Management|Wellington Management|Allianz Global Investors|Schroders|Pictet Asset Management".split("|"))
def parse(raw):
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", quotechar='"', strict=True))
    if not rows or rows[0] != HEADER: raise ValueError("Invalid header")
    ids, anomalies = set(), []
    for row in rows[1:]:
        if not row or not re.fullmatch(r"[1-9][0-9]*", row[0]) or row[0] in ids: raise ValueError("Invalid or duplicate ID")
        ids.add(row[0])
        if len(row) != len(HEADER): anomalies.append(row[0])
    return rows[1:], ids, anomalies
def norm(s):
    return " ".join(unicodedata.normalize("NFKC",s).casefold().split())
def key(row):
    return tuple(norm(row[i]) for i in (1,2,4,5,9))
def integrate(raw, batches, baseline):
    rows, ids, anomalies = parse(raw)
    missing = set(map(str,baseline))-ids
    if missing: raise ValueError("Missing baseline IDs: "+str(sorted(missing)))
    valid = [r for r in rows if len(r)==14]
    keys = {key(r) for r in valid}
    new, outcomes = [], []
    next_id = max(map(int,ids),default=0)+1
    for name,d in batches:
        try:
            if d["manager"] not in TOP or d.get("full_document_read") is not True: raise ValueError("Unverified manager/document")
            date=d["publication_date"]
            if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?",date): raise ValueError("Invalid date")
            datetime.date.fromisoformat(date if len(date)==10 else date+"-01")
            if not d["source_url"].startswith("https://") or not d["team"].strip() or not d["document_title"].strip(): raise ValueError("Missing source attribution")
            for v in d["views"]:
                if not all(isinstance(v.get(k),str) and v[k].strip() for k in ("asset","stance","method","macro","micro","frequency","evidence","horizon")): raise ValueError("Missing view fields")
                if v["stance"] not in ("positive","neutral","negative") or v["method"]!="Q": raise ValueError("Only qualitative directional views supported")
                row=["",d["manager"],date,v["frequency"],v["asset"],v["stance"],"Q",v["macro"],v["micro"],d["source_url"],v["evidence"],d["team"]+" | "+d["document_title"],"Horizon: "+v["horizon"]+"; qualitative; no numeric weight",name]
                if key(row) in keys:
                    outcomes.append([name,v["asset"],"exact_duplicate"]); continue
                # Never auto-resolve potentially equivalent translations or overlapping views.
                if v.get("semantic_review")!="distinct_verified" or not v.get("semantic_review_note"):
                    outcomes.append([name,v["asset"],"pending_semantic_review"]); continue
                if any(norm(r[1])==norm(row[1]) and r[2]==date and norm(r[8])==norm(row[8]) for r in valid+new):
                    outcomes.append([name,v["asset"],"pending_overlap"]); continue
                row[0]=str(next_id); next_id+=1
                new.append(row); keys.add(key(row)); outcomes.append([name,v["asset"],"accepted",row[0]])
        except (ValueError,KeyError,TypeError,AttributeError) as e:
            outcomes.append([name,"invalid",str(e)])
    buf=io.StringIO(newline="")
    csv.writer(buf,delimiter=";",quotechar='"',quoting=csv.QUOTE_ALL,lineterminator="\n").writerows(new)
    result=raw+(b"\n" if new and not raw.endswith((b"\n",b"\r")) else b"")+buf.getvalue().encode()
    _, after, after_anomalies=parse(result)
    if not ids<=after or len(after)!=len(ids)+len(new) or anomalies!=after_anomalies: raise ValueError("Integrity check failed")
    return result, {"before":len(ids),"after":len(after),"added":len(new),"duplicates":0,"missing_baseline":0,"anomaly_ids":anomalies,"outcomes":outcomes,"input_sha256":hashlib.sha256(raw).hexdigest(),"output_sha256":hashlib.sha256(result).hexdigest()}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--apply",action="store_true"); args=p.parse_args()
    archive=ROOT/"current_views.csv"; raw=archive.read_bytes()
    baseline_path=ROOT/"latest_report_baseline.json"
    baseline=json.loads(baseline_path.read_text())["view_ids"] if baseline_path.exists() else []
    batches=[(f.name,json.loads(f.read_text())) for f in sorted((ROOT/"lite/inbox").glob("*.json"))]
    result, report=integrate(raw,batches,baseline)
    report["baseline_available"]=baseline_path.exists()
    if args.apply and result!=raw:
        if archive.read_bytes()!=raw: raise RuntimeError("Archive changed; retry")
        with tempfile.NamedTemporaryFile(dir=archive.parent,delete=False) as f:
            f.write(result); temp=f.name
        os.replace(temp,archive)
        if archive.read_bytes()!=result: raise RuntimeError("Readback mismatch")
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
