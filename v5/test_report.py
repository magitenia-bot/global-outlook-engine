import json
import tempfile
import unittest
from pathlib import Path
from report_sections import sections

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
