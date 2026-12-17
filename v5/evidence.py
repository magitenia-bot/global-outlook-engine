"""Validate research documents without assigning production IDs."""
import datetime, hashlib, json
from urllib.parse import urlparse

def validate(doc, roster):
    required=("manager","source_url","publication_date","team","document_title","views","checked_at","full_document_read")
    if any(k not in doc for k in required): raise ValueError("Missing document fields")
    if doc["manager"] not in roster: raise ValueError("Unknown manager")
    if urlparse(doc["source_url"]).scheme!="https": raise ValueError("Invalid source")
    date=doc["publication_date"]
    datetime.date.fromisoformat(date+"-01" if len(date)==7 else date)
    if type(doc["full_document_read"]) is not bool: raise ValueError("Invalid read status")
    if not isinstance(doc["views"],list): raise ValueError("Invalid views")
    # Observation timestamps and outcomes are not document identity.
    identity = {k: v for k, v in doc.items() if k not in ("checked_at", "outcome")}
    return hashlib.sha256(json.dumps(identity,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate_view(doc, v):
    if not isinstance(v, dict): raise ValueError("Invalid view object")
    if any(not v.get(k) for k in ("asset","stance","method","macro","micro","frequency","evidence","horizon")): raise ValueError("Incomplete view")
    if v["stance"] not in ("positive","neutral","negative") or v["method"]!="Q": raise ValueError("Invalid classification")
    if not doc["full_document_read"]:
        e=v.get("evidence_validation",{})
        if e.get("verified") is not True or e.get("explicit_stance") is not True or any(not e.get(k) for k in ("source_url","locator","source_excerpt","review_note")): raise ValueError("Unverified partial evidence")
        if v["stance"]=="neutral" and e.get("explicit_neutral") is not True: raise ValueError("Neutrality not explicit")
