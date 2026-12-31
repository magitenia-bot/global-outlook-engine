import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from focus_validate import inspect, official_hosts, Document

NOW=datetime(2026,12,31,12,tzinfo=ZoneInfo('Europe/Rome'))
CFG={'primary':'https://example.com/house','fallback':['https://www.we-wealth.com/story']}
URL=CFG['primary']; M='Eurizon'

def sample(date='2026-12-01',rows='<tr><td>Global equities</td><td>Overweight</td></tr><tr><td>Gold</td><td>Neutral</td></tr>',caption='House view: asset allocation'):
    return f'<html><head><title>House view</title><meta property="article:published_time" content="{date}"></head><body><article><table><caption>{caption}</caption><tr><th>Asset class</th><th>Positioning</th></tr>{rows}</table></article></body></html>'.encode()

def check(raw, url=URL): return inspect(raw,url,'text/html',M,CFG,NOW)

class FocusTest(unittest.TestCase):
    def test_explicit(self):
        status,doc=check(sample()); self.assertEqual(status,'validated'); self.assertEqual(len(doc['views']),2)
        self.assertEqual(doc['source_type'],'official'); self.assertTrue(doc['views'][1]['explicit_neutral']); self.assertEqual(doc['views'][0]['view_kind'],'allocation'); self.assertNotIn('horizon',doc['views'][0]); self.assertTrue(doc['content_sha256'])
    def test_boundaries(self):
        self.assertEqual(check(sample('2026-11-21'))[0],'validated')
        for d in ('2026-11-20','2027-01-01'): self.assertEqual(check(sample(d))[0],'outside_window')
    def test_invalid_date(self):
        for d in ('2026-12','2026-12-40','2026-12-01junk'): self.assertEqual(check(sample(d))[0],'invalid_date')
    def test_secondary(self):
        self.assertNotIn('www.we-wealth.com',official_hosts(CFG)); self.assertEqual(check(sample(),CFG['fallback'][0])[0],'secondary_or_untrusted')
    def test_unknown_asset_or_stance(self):
        for a,s in [('US bonds','Overweight'),('Gold','Not neutral'),('Gold','Neutral to positive')]:
            self.assertEqual(check(sample(rows=f'<tr><td>{a}</td><td>{s}</td></tr>'))[0],'no_explicit_table')
    def test_conflict(self):
        self.assertEqual(check(sample(rows='<tr><td>Gold</td><td>Neutral</td></tr><tr><td>Gold</td><td>Underweight</td></tr>'))[0],'conflicting_rows')
    def test_fund_holdings(self): self.assertEqual(check(sample(caption='Model fund allocation'))[0],'no_explicit_table')
    def test_no_article_date(self): self.assertEqual(check(sample().replace(b'article:published_time',b'article:modified_time'))[0],'missing_or_conflicting_date')
    def test_no_article(self): self.assertEqual(check(sample().replace(b'article>',b'div>'))[0],'ambiguous_layout')
    def test_partial(self):
        s=sample(rows='<tr><td>Gold</td><td>Neutral</td></tr><tr><td>US bonds</td><td>Overweight</td></tr>'); status,d=check(s); self.assertEqual(status,'partial_review'); self.assertEqual(len(d['views']),1)
    def test_duplicate_row(self):
        s=sample(rows='<tr><td>Gold</td><td>Neutral</td></tr>'*2); self.assertEqual(len(check(s)[1]['views']),1)
    def test_no_fake_neutral(self): self.assertEqual(check(sample(rows='<tr><td>Gold</td><td></td></tr>'))[0],'no_explicit_table')
    def test_single_main_document(self):
        self.assertEqual(check(sample().replace(b'article>',b'main>'))[0],'validated')
    def test_schema_date(self):
        self.assertEqual(check(sample().replace(b'property="article:published_time"',b'itemprop="datePublished"'))[0],'validated')
    def test_configured_secondary(self):
        cfg={'primary':'https://example.com/house','fallback':['https://other.example/story'],'secondary_hosts':['other.example']}
        self.assertNotIn('other.example',official_hosts(cfg))
    def test_bii_adapter(self):
        from focus_blackrock import URL,extract
        raw=b'<title>BlackRock Investment Institute</title><p>Six- to 12-month tactical positioning, December 2026</p><p>Views are from a U.S. dollar perspective</p><table><tr><th>Asset</th><th></th><th>Tactical view</th><th>Commentary</th></tr><tr><td>Equities</td></tr><tr><td>United States</td><td></td><td><img alt="United States: tactical Overweight +1"></td><td>We turn overweight.</td></tr><tr><td>Europe</td><td></td><td><img alt="Europe: tactical Neutral"></td><td>We are overweight.</td></tr></table>'
        status,doc=extract(raw,URL,NOW); self.assertEqual(status,'partial_review');self.assertEqual(len(doc['views']),1);self.assertEqual(doc['views'][0]['asset'],'Azionario USA')
        self.assertEqual(extract(raw.replace(b'We turn overweight.',b'We turn neutral.'),URL,NOW)[0],'no_matching_explicit_rows')
    def test_promotion_duplicate_and_conflict(self):
        from focus_promote import plan
        from focus_validate import CORE
        _,doc=check(sample()); r={'managers_attempted':len(CORE),'documents':[doc]}; cfg={M:CFG}
        baseline={'coverage':[{}]*30,'active_views':[{'manager':M,'asset':'Azionario globale','publication_date':'2026-12-01','stance':'positive'},{'manager':M,'asset':'Oro','publication_date':'2026-12-01','stance':'negative'}]}
        counts,docs=plan(r,baseline,cfg,NOW.date());self.assertEqual(counts['duplicates'],1);self.assertEqual(counts['ambiguous'],1);self.assertFalse(docs)
        counts,docs=plan(r,dict(baseline,active_views=[]),cfg,NOW.date());self.assertEqual(counts['new'],2);self.assertEqual(len(docs),1)
