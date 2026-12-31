"""Conservative Focus 5.2 shadow validation; never turns discovery into a vote."""
import argparse
import hashlib
import json
import re
import signal
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo
from collections import Counter
from static_views import ASSETS, MAX_VIEW_AGE_DAYS
from evidence import validate, validate_view

CORE = frozenset(('Allianz Global Investors','Amundi','BNP Paribas Asset Management','BlackRock','Capital Group','Eurizon','Fidelity International','Franklin Templeton','Goldman Sachs Asset Management','HSBC Asset Management','Invesco','J.P. Morgan Asset Management','Morgan Stanley Investment Management','PIMCO','Pictet Asset Management','State Street Investment Management','Vanguard'))
SECONDARY = frozenset(('www.we-wealth.com','we-wealth.com'))
LIMIT = 2_000_000
ASSET_MAP = {a.casefold(): a for a in ASSETS}
ASSET_MAP.update(dict(zip(('global equities','us equities','european equities','emerging market equities','short-term us treasuries','long-term us treasuries','short-term euro government bonds','long-term euro government bonds','us investment grade credit','euro investment grade credit','us high yield credit','euro high yield credit','emerging market debt','gold','eur/usd','brent'), ASSETS)))
# Do not map unspecific maturities, sectors, countries or broad credit.
STANCES = {'overweight':'positive','underweight':'negative','neutral':'neutral','sovrappeso':'positive','sottopeso':'negative','neutrale':'neutral'}
CAPTIONS = {'house asset allocation views','house view: asset allocation','house view – asset allocation','house view: tactical asset allocation'}
HEADERS = {('asset class','positioning'),('asset class','view'),('asset class','allocation view'),('classe di attivo','posizionamento'),('asset class','posizionamento')}

def norm(s): return ' '.join(s.split()).casefold()
def host(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None,443): return None
    return p.hostname

def official_hosts(cfg):
    return {host(u) for u in [cfg['primary'], *cfg.get('fallback',[])]} - SECONDARY - set(cfg.get('secondary_hosts',[])) - {None}

class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dates=[]; self.title=''; self.in_title=False; self.article=0; self.articles=0
        self.main=0; self.mains=0; self.tables=[]; self.table=None; self.row=None; self.cell=None; self.caption=False; self.invalid=False
        self.hidden=0
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag in ('script','style','template','noscript'): self.hidden+=1; return
        if self.hidden: return
        if tag=='meta' and (a.get('property','').casefold()=='article:published_time' or a.get('itemprop','').casefold()=='datepublished'): self.dates.append(a.get('content',''))
        if tag=='time' and a.get('itemprop','').casefold()=='datepublished': self.dates.append(a.get('datetime',''))
        if tag=='main': self.main+=1; self.mains+=1
        if tag=='title': self.in_title=True
        if tag=='article': self.article+=1; self.articles+=1
        if tag=='table' and (self.article or self.main):
            if self.table is not None: self.invalid=True; return
            self.table={'caption':'','rows':[],'inside_article':bool(self.article)}; self.caption=False
        if self.table is None: return
        if tag=='caption': self.caption=True
        if tag=='tr': self.row=[]
        if tag in ('td','th') and self.row is not None:
            if a.get('colspan','1')!='1' or a.get('rowspan','1')!='1': self.invalid=True
            self.cell=[tag,'']
    def handle_data(self, s):
        if self.hidden: return
        if self.in_title: self.title+=s
        if self.caption and self.table is not None: self.table['caption']+=s
        if self.cell is not None: self.cell[1]+=s
    def handle_endtag(self, tag):
        if tag in ('script','style','template','noscript'): self.hidden=max(0,self.hidden-1); return
        if self.hidden: return
        if tag=='title': self.in_title=False
        if tag in ('td','th') and self.cell is not None:
            self.row.append(self.cell); self.cell=None
        if tag=='tr' and self.row is not None:
            self.table['rows'].append(self.row); self.row=None
        if tag=='caption': self.caption=False
        if tag=='table' and self.table is not None:
            self.tables.append(self.table); self.table=None
        if tag=='article': self.article=max(0,self.article-1)
        if tag=='main': self.main=max(0,self.main-1)

class Guard(HTTPRedirectHandler):
    def __init__(self, allowed): self.allowed=allowed
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if host(newurl) not in self.allowed: raise ValueError('redirect outside official hosts')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url, allowed):
    if host(url) not in allowed: raise ValueError('untrusted host')
    def deadline(*_): raise TimeoutError('document deadline')
    old=signal.signal(signal.SIGALRM,deadline); signal.alarm(12)
    try:
        req=Request(url,headers={'User-Agent':'GlobalOutlookFocus/5.2 (public research)','Accept':'text/html'})
        with build_opener(Guard(allowed)).open(req, timeout=8) as response:
            final=response.geturl(); raw=response.read(LIMIT+1)
            if response.status!=200 or host(final) not in allowed: raise ValueError('unverified response')
            return raw,final,response.headers.get('Content-Type','')
    finally: signal.alarm(0); signal.signal(signal.SIGALRM,old)

def inspect(raw, url, kind, manager, cfg, now):
    """Return (result, document). All unsupported layouts go to semantic review."""
    if host(url) not in official_hosts(cfg): return 'secondary_or_untrusted',None
    if 'html' not in kind.lower() or not raw or len(raw)>LIMIT: return 'unsupported_content',None
    if manager=='BlackRock':
        from focus_blackrock import URL,extract
        if url.rstrip('/')==URL:
            outcome,doc=extract(raw,url,now)
            if doc:
                validate(doc,CORE)
                for v in doc['views']:validate_view(doc,v)
            return outcome,doc
    parser=Document(); parser.feed(raw.decode('utf-8',errors='strict')); parser.close()
    if parser.invalid or (parser.articles!=1 and not (parser.articles==0 and parser.mains==1)) or not parser.title.strip(): return 'ambiguous_layout',None
    if not parser.dates or len({d[:10] for d in parser.dates})!=1: return 'missing_or_conflicting_date',None
    stamp=parser.dates[0]
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T.+)?',stamp): raise ValueError('not exact date')
        pub=date.fromisoformat(stamp[:10])
        for value in parser.dates:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T.+)?',value): raise ValueError('not exact date')
            if len(value)>10: datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError: return 'invalid_date',None
    today=now.astimezone(ZoneInfo('Europe/Rome')).date()
    if not today-timedelta(days=MAX_VIEW_AGE_DAYS)<=pub<=today: return 'outside_window',None
    views={}; unresolved=False
    for n,table in enumerate(parser.tables,1):
        if parser.articles and not table['inside_article']: continue
        if norm(table['caption']) not in CAPTIONS: continue
        rows=table['rows']
        if not rows or tuple(norm(s) for t,s in rows[0]) not in HEADERS or any(t!='th' for t,s in rows[0]):
            unresolved=True; continue
        for i,row in enumerate(rows[1:],2):
            if len(row)!=2 or row[1][0]!='td': unresolved=True; continue
            asset=ASSET_MAP.get(norm(row[0][1])); stance=STANCES.get(norm(row[1][1]))
            if not asset or not stance: unresolved=True; continue
            if asset in views and views[asset]['stance']!=stance: return 'conflicting_rows',None
            views[asset]={'asset':asset,'stance':stance,'evidence':f"{table['caption'].strip()}: {row[0][1].strip()} — {row[1][1].strip()}", 'evidence_verified':True,'explicit_stance':True,'explicit_neutral':stance=='neutral','view_kind':'allocation','evidence_locator':f'article table {n}, row {i}'}
    if not views: return 'no_explicit_table',None
    doc={'schema':'5.1-lean','manager':manager,'source_url':url,'publication_date':pub.isoformat(),'document_title':parser.title.strip(),'checked_at':now.isoformat(),'outcome':'validated','source_type':'official','attribution_verified':True,'views':list(views.values()),'validation_method':'focus-5.2-explicit-table','content_sha256':hashlib.sha256(raw).hexdigest()}
    validate(doc,CORE)
    for v in doc['views']: validate_view(doc,v)
    return ('partial_review' if unresolved else 'validated'),doc

def run(root,receipt,now=None,fetcher=fetch):
    now=now or datetime.now(ZoneInfo('Europe/Rome'))
    cfg=json.loads((root/'v5/lean_sources.json').read_text())['managers']
    results=[]; documents=[]; seen=set(); start=datetime.now().timestamp()
    for row in receipt['managers']:
        m=row['manager']; c=cfg[m]; allowed=official_hosts(c)
        if m not in CORE: continue
        # First visit the verified direct sources and up to two promising child documents.
        targets=[]; children=[]
        for s in row['sources']:
            if s['status']!='candidate_review_required': continue
            u=s.get('resolved_url') or s['url']; targets.append(u)
            children.extend(s.get('candidate_urls',[]))
        def rank(u):
            p=urlsplit(u).path.casefold(); return (bool(re.search(r'asset.allocat|house.view|positioning|baromet|investment.views',p)),bool(re.search(r'outlook|202[67]',p)),len(p))
        targets=list(dict.fromkeys(targets+sorted(set(children)-set(targets), key=lambda u:(rank(u),u), reverse=True)[:2]))
        if m=='BlackRock':
            from focus_blackrock import URL
            if URL in c.get('fallback',[]):targets=list(dict.fromkeys(targets+[URL]))
        for u in targets:
            outcome='secondary_or_untrusted'; doc=None
            try:
                if host(u) in allowed:
                    raw,final,kind=fetcher(u,allowed)
                    outcome,doc=inspect(raw,final,kind,m,c,now)
            except (OSError,ValueError,UnicodeError,TimeoutError) as e: outcome='access_or_parse_error'
            if doc:
                key=validate(doc,CORE)
                if key not in seen: documents.append(doc); seen.add(key)
                else: outcome='duplicate'
            results.append({'manager':m,'url':u,'outcome':outcome,'views':len(doc['views']) if doc and outcome!='duplicate' else 0})
    return {'run_id':receipt['run_id'],'mode':'shadow_only','managers_attempted':len({r['manager'] for r in receipt['managers']} & CORE),'documents_checked':len(results),'outcomes':dict(Counter(r['outcome'] for r in results)),'validated_documents':len(documents),'validated_views':sum(len(d['views']) for d in documents),'seconds':round(datetime.now().timestamp()-start,1),'results':results,'documents':documents}

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=Path('.')); p.add_argument('--receipt',type=Path,required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    result=run(a.root,json.loads(a.receipt.read_text()))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('results','documents')},ensure_ascii=False))
