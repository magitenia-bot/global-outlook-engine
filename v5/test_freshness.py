import unittest
from datetime import date
from freshness import bucket,bar
from report_sections import sections as _sections
from datetime import date
from functools import partial
sections=partial(_sections,today=date(2026,12,20))

class FreshnessTests(unittest.TestCase):
    def test_exact_boundaries_and_partial_dates(self):
        today=date(2026,12,20)
        pairs={"2026-12-20":"week","2026-12-13":"week","2026-12-12":"month",
               "2026-11-20":"month","2026-11-19":"recent","2026-09-21":"quarter",
               "2026-09-20":"older","2026-11":"unknown","2026-10":"quarter",
               "2026-12":"unknown","2026-12-21":"unknown","2027-01":"unknown",
               "invalid":"unknown",None:"unknown"}
        for d,expected in pairs.items():
            with self.subTest(d=d):self.assertEqual(bucket(d,today),expected)

    def test_distribution_and_empty(self):
        today=date(2026,12,20)
        html=bar(["2026-12-20","2026-12-15","2026-11-21","2026-10","2026-08-01",None],today)
        self.assertIn('data-view-count="6"',html)
        self.assertIn('0–7 gg: 2 (33.3%)',html)
        self.assertEqual(html.count('data-age='),5)
        self.assertIn('Nessuna view disponibile',bar([],today))

    def test_section_populations_and_archive_separation(self):
        v=dict(manager="A",publication_date="2026-12-19",asset="Azionario USA",canonical_asset="Azionario USA",horizon="12m",stance="positive",view_kind="qualitative",evidence="Test",source_url="https://example.com/doc")
        sector=dict(v,macro="Azionario",micro="Sanità",asset="Sanità",canonical_asset=None,semantic_review="distinct_verified")
        historic={"quarantined":False,"fields":dict(id="1",manager="A",date="2026-01-01",asset="Equity",stance="positive",evidence="old",url="https://example.com/old")}
        report=sections(["A"],[historic,dict(historic,quarantined=True)],[v,sector],[],[])
        for section,count in (("sintesi",2),("gestori",2),("matrice",1),("lettura",1),("settori",1),("archivio",1),("metodo",2)):
            with self.subTest(section=section):
                self.assertTrue(report.split(f'id="{section}"',1)[1].split('data-view-count=',1)[1].startswith(f'"{count}"'))
        self.assertIn('Età dei record storici (solo archivio)',report)

    def test_filter_and_permanent_sector_section(self):
        today=date(2026,12,20)
        v=dict(manager="A",publication_date="2026-12-19",asset="Azionario USA",canonical_asset="Azionario USA",horizon="12m",stance="positive",view_kind="qualitative",evidence="fresh evidence",source_url="https://example.com/doc")
        expired=dict(v,publication_date="2026-11-09",evidence="EXPIRED_EVIDENCE",macro="Azionario",micro="Sanità",asset="Sanità",canonical_asset=None,semantic_review="distinct_verified")
        report=sections(["A"],[],[v,expired],[],[],[expired],today=today)
        self.assertIn('<section class="section" id="settori"><h2>',report)
        self.assertNotIn('EXPIRED_EVIDENCE',report.split('id="archivio"',1)[0])
        self.assertIn('EXPIRED_EVIDENCE',report.split('id="archivio"',1)[1])
        self.assertIn('dal 2026-11-10 al 2026-12-20',report)
        self.assertIn('data-view-count="1"',report.split('id="sintesi"',1)[1])
