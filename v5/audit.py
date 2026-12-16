"""Audit malformed rows without guessing boundaries or changing the archive."""
import argparse,csv,json
from pathlib import Path
def audit(root):
    with (root/"research_curated/current_views.csv").open(encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f,delimiter=";",strict=True)
        header=next(reader)
        return [{"id":row[0],"manager":row[1],"expected":len(header),"actual":len(row),"stable_prefix":dict(zip(header[:10],row[:10])),"unresolved_tail":row[10:],"status":"pending_document_review"} for row in reader if len(row)!=len(header)]
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    a=p.parse_args()
    print(json.dumps(audit(a.root),ensure_ascii=False,indent=2))
