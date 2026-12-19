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
