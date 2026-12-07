"""Deterministic integration of interpreted, source-backed observations.
Input is an analyst output, never a guess derived from HTTP or keywords.
"""
import csv, json, re, hashlib
from pathlib import Path
from coverage import MANAGERS, additions
from datetime import date
def normalize(s):
    return " ".join(str(s).casefold().split())
def fingerprint(row):
    return tuple(normalize(row.get(k,"")) for k in ("manager","date","asset","stance","method","macro","micro"))
def integrate(old, candidates):
    ids=[str(r["id"]) for r in old]
    if len(ids)!=len(set(ids)): raise ValueError("duplicate historical IDs")
    seen={fingerprint(r) for r in old}
    result=list(old); accepted=[]; rejected=[]
    for row in candidates:
        try:
            if row["manager"] not in MANAGERS: raise ValueError("out of scope")
            d=row["date"]
            if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?",d): raise ValueError("invalid source date")
            date.fromisoformat(d if len(d)==10 else d+"-01")
            if row["stance"] not in {"positive","neutral","negative","mixed"}: raise ValueError("unknown stance")
            if row["method"] not in {"A","Q"}: raise ValueError("allocation or qualitative only")
            if not all(row.get(k) for k in ("asset","macro","micro","url","evidence","team","horizon","document_sha256")): raise ValueError("incomplete evidence")
            if not row["url"].startswith("https://"): raise ValueError("source URL invalid")
            if row.get("original_read") is not True: raise ValueError("original not read")
            key=fingerprint(row)
            if key in seen: raise ValueError("duplicate observation; retain previous record")
            # Evidence/translation deduplication remains an analyst responsibility.
            r=dict(row); r["id"]="h31-"+hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()[:24]
            if r["id"] in ids: raise ValueError("ID collision")
            seen.add(key); ids.append(r["id"]); result.append(r); accepted.append(r)
        except (ValueError, KeyError, TypeError) as exc:
            rejected.append({"candidate":row,"reason":str(exc)})
    return result,accepted,rejected,additions(old,result)
