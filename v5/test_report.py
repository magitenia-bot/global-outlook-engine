import json
import tempfile
import unittest
from pathlib import Path
from report_sections import sections as _sections
from datetime import date
from functools import partial
sections=partial(_sections,today=date(2026,12,20))

class ReportTest(unittest.TestCase):
    def test_partial_report_keeps_observations_and_archive_separate(self):
        record={"quarantined":False,"fields":dict(id="1",manager="A",date="2026-12-01",asset="Equity",
                stance="positive",evidence="historical record",url="https://example.com/old")}
        v=dict(manager="A",publication_date="2026-12-19",asset="Equity",horizon="12m",stance="positive",
               team="CIO",evidence="verified observation",source_url="https://example.com/new")
        text=sections(["A","B"],[record],[v],[{"votes":1}],[{"manager":"A","checked_at":"2026-12-19"}])
        for section in ("sintesi","matrice","gestori","archivio","metodo"):
            self.assertIn('id="'+section+'"',text)
        self.assertIn("Consensus comparabile non determinabile",text)
        self.assertIn("1/2 gestori",text)
        self.assertIn("historical record",text)
        self.assertIn("verified observation",text)
        self.assertIn("n.d.",text)

    def test_december5_presentation_contract(self):
        from report_sections import LAYOUT
        self.assertEqual(LAYOUT['source_commit'], 'ce85d459024e42d2d5d1026c6176d389c6702584')
        roster=list(LAYOUT['logos'])
        self.assertEqual(len(roster),30)
        content=sections(roster,[],[],[],[])
        self.assertEqual(content.count('<details class="go-card">'),30)
        self.assertEqual(content.count('<img src="data:'),30)
        self.assertEqual(content.count('<tr data-go-manager='),30)
        for group in range(4):
            self.assertIn(f'data-go-group="{group}"',content)
        self.assertIn('go-matrix-search',content)
        self.assertIn('archive-search',content)
        self.assertNotIn('id="daily-changes"',content)
        self.assertNotIn('id="edition-additions"',content)

    def test_editorial_summary_respects_coverage_and_conflicts(self):
        from assessment import classify, overview
        from collections import Counter
        self.assertEqual(classify(Counter(positive=2,missing=28))[1],"missing")
        self.assertEqual(classify(Counter(positive=3,negative=2,mixed=1))[1],"mixed")
        self.assertEqual(classify(Counter(positive=3,negative=1))[1],"positive")
        self.assertEqual(classify(Counter(negative=3,neutral=1))[1],"negative")
        self.assertEqual(classify(Counter(neutral=3))[1],"neutral")
        text=sections(["A","B","C"],[],[],[],[])
        self.assertIn('id="valutazione"',text)
        self.assertIn("La mia valutazione complessiva",text)
        self.assertIn("16 classi",text)
        self.assertIn("Copertura insufficiente",text)
        self.assertNotIn("Orientamento favorevole",text)

    def test_analytic_highlighting_and_signal_separation(self):
        from report_sections import highlight, judgment_badge
        self.assertEqual(highlight("Inflazione < rischio & crescita"), "<strong>Inflazione</strong> &lt; <strong>rischio</strong> &amp; <strong>crescita</strong>")
        self.assertIn('data-judgment="missing"',judgment_badge("missing","Copertura insufficiente"))
        self.assertIn('data-judgment="mixed"',judgment_badge("mixed","Quadro eterogeneo"))
        self.assertIn('go-pill flat',judgment_badge("neutral","Neutralità esplicita"))
        self.assertIn('go-pill up',judgment_badge("positive","Orientamento favorevole"))
        self.assertIn('go-pill down',judgment_badge("negative","Orientamento prudente"))
        text=sections(["A","B","C"],[],[],[],[])
        self.assertIn('data-judgment="missing"',text)
        self.assertIn('16 Copertura insufficiente',text)
        self.assertIn('Semafori descrittivi',text)


    def test_recency_order_and_matrix_contrast(self):
        def v(m,d):
            return dict(manager=m,publication_date=d,asset="Azionario USA",canonical_asset="Azionario USA",horizon="12m",stance="positive",view_kind="qualitative",evidence="Test evidence",source_url="https://example.com/doc")
        text=sections(["Old","New","Missing"],[],[v("Old","2026-12"),v("New","2026-12-19")],[],[])
        self.assertIn("2/3 gestori",text)
        self.assertIn('id="go-matrix-contrast"',text)
        self.assertIn("color:#102f49;background:#e4edf4",text)
        self.assertIn("Rilevazioni più recenti per casa",text)
        self.assertLess(text.index('data-go-manager="New"'),text.index('data-go-manager="Old"'))
        self.assertLess(text.index('data-go-manager="Old"'),text.index('data-go-manager="Missing"'))
        self.assertIn("Ultima data: 2026-12-19",text)
        self.assertIn("New <time>2026-12-19</time> · Old <time>2026-12</time>",text)
        self.assertNotIn("2026-12-01",text)


    def test_editorial_counts_unique_contributors_not_all_active_houses(self):
        def v(m,kind,asset="Azionario USA"):
            return dict(manager=m,publication_date="2026-12-19",asset=asset,
                        horizon="12m",stance="positive",view_kind=kind,
                        evidence="Test evidence",source_url="https://example.com/doc")
        text=sections(["A","B","C","D"],[],[
            v("A","qualitative"),v("A","directional","Oro"),
            v("B","relative"),v("C","qualitative","Special sector")
        ],[],[])
        editorial=text.split('id="valutazione"',1)[1].split('Valutazione per asset class',1)[0]
        self.assertIn("1/4 case (25,0%)",editorial)
        self.assertIn("3/4 case con view attive",editorial)
        self.assertIn("0 gruppi formalmente comparabili",editorial)
