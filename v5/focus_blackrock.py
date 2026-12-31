"""Adapter for the explicitly labelled BII USD tactical table (no inferred stances)."""
from html.parser import HTMLParser
from datetime import datetime
import hashlib
import re
from static_views import window_status

URL='https://www.blackrock.com/us/individual/insights/blackrock-investment-institute/weekly-commentary'
LABELS={'united states':('equities','Azionario USA'),'europe':('equities','Azionario Europa'),
        'emerging markets (em)':('equities','Azionario emergenti'),
        'short u.s. treasuries':('fixed income','Governativi USA BT'),'long u.s. treasuries':('fixed income','Governativi USA MLT')}
STANCE={'overweight':'positive','underweight':'negative','neutral':'neutral'}
def norm(s): return ' '.join(s.split()).casefold()

class Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.tables=[]; self.rows=None; self.row=None; self.cell=None; self.text=[]; self.title=''; self.in_title=False; self.hidden=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','template','noscript'): self.hidden+=1; return
        if self.hidden:return
        if tag=='title':self.in_title=True
        if tag=='table':self.rows=[]
        if tag=='tr' and self.rows is not None:self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=['','']
        if tag=='img' and self.cell is not None:self.cell[1]+=' '+a.get('alt','')
    def handle_data(self,d):
        if self.hidden:return
        self.text.append(d)
        if self.in_title:self.title+=d
        if self.cell is not None:self.cell[0]+=d
    def handle_endtag(self,tag):
        if tag in ('script','style','template','noscript'):self.hidden=max(0,self.hidden-1);return
        if self.hidden:return
        if tag=='title':self.in_title=False
        if tag in ('td','th') and self.cell is not None:
            self.row.append(self.cell);self.cell=None
        if tag=='tr' and self.row is not None:
            self.rows.append(self.row);self.row=None
        if tag=='table' and self.rows is not None:
            self.tables.append(self.rows);self.rows=None

def extract(raw,url,now):
    if url.rstrip('/')!=URL:return 'adapter_not_applicable',None
    p=Table();p.feed(raw.decode('utf-8'));p.close()
    body=norm(' '.join(p.text))
    if 'blackrock investment institute' not in norm(p.title) or 'views are from a u.s. dollar perspective' not in body:return 'missing_scope',None
    dates=set(re.findall(r'six- to 12-month tactical positioning,\s+([a-z]+ 20\d{2})',body))
    if len(dates)!=1:return 'missing_or_conflicting_date',None
    try: publication=datetime.strptime(dates.pop(),'%B %Y').strftime('%Y-%m')
    except ValueError:return 'invalid_date',None
    if window_status(publication,now.date())!='eligible':return 'outside_window',None
    tables=[t for t in p.tables if t and tuple(norm(c[0]) for c in t[0])==('asset','','tactical view','commentary')]
    if len(tables)!=1:return 'ambiguous_layout',None
    views={}; group=''; conflict=False
    for i,row in enumerate(tables[0][1:],2):
        cells=[norm(c[0]) for c in row]
        nonempty=[x for x in cells if x]
        if len(nonempty)==1 and nonempty[0] in ('equities','fixed income'):group=nonempty[0];continue
        if len(row)!=4 or cells[0] not in LABELS:continue
        expected,asset=LABELS[cells[0]]
        if group!=expected:continue
        alt=norm(row[2][1])
        a=re.fullmatch(re.escape(cells[0])+r': tactical (overweight|underweight|neutral)(?: [+-]?\d+)?',alt)
        # Exact label and independent explicit commentary must agree; graphical/text mismatches never pass.
        b=re.match(r'we (?:are|turn|remain) (overweight|underweight|neutral)\.',cells[3])
        if not a or not b or a.group(1)!=b.group(1):conflict=True;continue
        stance=STANCE[a.group(1)]
        if asset in views and views[asset]['stance']!=stance:return 'conflicting_rows',None
        views[asset]={'asset':asset,'stance':stance,'evidence':f'USD tactical table: {row[0][0].strip()} — {a.group(1)} (label and commentary agree).','evidence_verified':True,'explicit_stance':True,'explicit_neutral':stance=='neutral','view_kind':'allocation','horizon':'6-12 mesi','mandate':'BlackRock Investment Institute, USD tactical','evidence_locator':f'Asset class implications, row {i}'}
    if not views:return 'no_matching_explicit_rows',None
    return ('partial_review' if conflict else 'validated'),{'schema':'5.1-lean','manager':'BlackRock','source_url':url,'publication_date':publication,'document_title':p.title.strip(),'checked_at':now.isoformat(),'outcome':'validated','source_type':'official','attribution_verified':True,'team':'BlackRock Investment Institute','views':list(views.values()),'validation_method':'focus-5.2-bii-usd-table','content_sha256':hashlib.sha256(raw).hexdigest()}
