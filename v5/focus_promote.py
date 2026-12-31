"""Conservative duplicate and freshness gate for Focus observations."""
import argparse, hashlib, json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from static_views import canonical, period, window_status
from evidence import validate, validate_view
from focus_validate import CORE, host, official_hosts

METHODS={'focus-5.2-explicit-table','focus-5.2-bii-usd-table'}

def plan(receipt, baseline, config, today):
    if receipt.get('managers_attempted')!=len(CORE):
        raise ValueError('incomplete Core trial')
    if not isinstance(baseline.get('active_views'),list) or len(baseline.get('coverage',[]))!=30:
        raise ValueError('missing full baseline')
    known=list(baseline['active_views']); plan=[]; counts={'duplicates':0,'ambiguous':0,'expired':0,'new':0}
    for doc in receipt['documents']:
        validate(doc,CORE)
        if doc.get('validation_method') not in METHODS or doc['source_type']!='official' or host(doc['source_url']) not in official_hosts(config[doc['manager']]):
            raise ValueError('invalid deterministic provenance')
        if window_status(doc['publication_date'],today)!='eligible':
            counts['expired']+=len(doc['views']);continue
        lo,hi=period(doc['publication_date']); keep=[]
        for v in doc['views']:
            validate_view(doc,v)
            asset=canonical(v)
            if not asset or v.get('view_kind')!='allocation' or not v.get('evidence_locator'):
                counts['ambiguous']+=1;continue
            matching=[]
            for old in known:
                if old.get('manager')!=doc['manager'] or (old.get('canonical_asset') or canonical(old))!=asset:continue
                try:a,b=period(old['publication_date'])
                except (ValueError,TypeError,KeyError):continue
                if lo<=b and a<=hi:matching.append(old)
            if matching:
                if all(o.get('stance')==v['stance'] for o in matching):counts['duplicates']+=1
                else:counts['ambiguous']+=1
                continue
            keep.append(v);counts['new']+=1
            known.append(dict(v,manager=doc['manager'],publication_date=doc['publication_date']))
        if keep:plan.append(dict(doc,views=keep))
    return counts,plan

def write(inbox,docs):
    inbox.mkdir(parents=True,exist_ok=True)
    for doc in docs:
        key=hashlib.sha256(json.dumps({k:v for k,v in doc.items() if k not in ('checked_at','content_sha256')},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        target=inbox/('focus-'+key+'.json')
        if not target.exists():
            tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n');tmp.replace(target)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--registry',type=Path,default=Path('v5/lean_sources.json'));p.add_argument('--inbox',type=Path,default=Path('research_curated/lite/inbox'));p.add_argument('--apply',action='store_true');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    counts,docs=plan(json.loads(a.receipt.read_text()),json.loads(a.baseline.read_text()),json.loads(a.registry.read_text())['managers'],datetime.now(ZoneInfo('Europe/Rome')).date())
    if a.apply:write(a.inbox,docs)
    a.output.write_text(json.dumps(dict(counts,applied=a.apply,documents=len(docs)),indent=2)+'\n')
    print(json.dumps(counts))
