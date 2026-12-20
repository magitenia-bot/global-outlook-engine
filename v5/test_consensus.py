import unittest
from datetime import date
TODAY=date(2026,12,20)
from consensus import consensus
class ConsensusTest(unittest.TestCase):
    def test_equal_votes(self):
        v=dict(manager="A",asset="Equity",horizon="12m",team="CIO",mandate="global-multi-asset",publication_date="2026-12-16",stance="positive",semantic_review="distinct_verified",view_kind="directional")
        out=consensus([v,v,dict(v,manager="B",team="Strategy",stance="negative"),dict(v,manager="C",stance="neutral")],today=TODAY)
        self.assertEqual(out[0]["votes"],2)
        self.assertIsNone(out[0]["balance"])
        self.assertEqual(out[0]["status"],"insufficient_sample")
        third=dict(v,manager="C",stance="neutral",explicit_neutral=True)
        actual=consensus([v,dict(v,manager="B",stance="negative"),third],today=TODAY)[0]
        self.assertEqual(actual["votes"],3)
        self.assertEqual(actual["balance"],0)
        self.assertEqual(actual["status"],"comparable_consensus")
    def test_conflict(self):
        v=dict(manager="A",asset="Equity",horizon="12m",team="CIO",publication_date="2026-12-16",stance="positive",semantic_review="distinct_verified",view_kind="directional")
        self.assertEqual(consensus([v,dict(v,stance="negative")],today=TODAY)[0]["conflicts"],1)

    def test_mixed_document_persistence_and_isolation(self):
        import tempfile, sqlite3, json
        from pathlib import Path
        from build_consensus import run
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/"shadow.sqlite"
            inbox=root/"inbox"
            inbox.mkdir()
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY)")
                c.execute("INSERT INTO roster VALUES ('A')")
            good=dict(asset="Equity",stance="positive",method="Q",macro="test",micro="test",frequency="monthly",evidence="test fixture",horizon="12m",semantic_review="distinct_verified",semantic_review_note="fixture")
            doc=dict(manager="A",source_url="https://example.com/fixture",publication_date="2026-12-16",team="CIO",document_title="fixture",views=[good,None,dict(good,stance="invalid")],checked_at="2026-12-17T12:00:00+00:00",full_document_read=True)
            p=inbox/"fixture.json"
            p.write_text(json.dumps(doc),encoding="utf-8")
            first=run(db,inbox,today=TODAY)
            self.assertEqual(first["documents"],1)
            self.assertEqual(first["reviewed_candidates"],1)
            self.assertEqual(len(first["errors"]),2)
            self.assertEqual(first["consensus"][0]["votes"],1)
            self.assertEqual(run(db,inbox,today=TODAY),first)
            p.unlink()
            self.assertEqual(run(db,inbox,today=TODAY),first)

    def test_explicit_partial_evidence_without_manual_review(self):
        import tempfile, sqlite3, json
        from pathlib import Path
        from build_consensus import run
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/"shadow.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY)")
                c.execute("INSERT INTO roster VALUES ('A')")
            ev=dict(verified=True,explicit_stance=True,source_url="https://example.com/fixture",locator="allocation",source_excerpt="We expect equities to rise",review_note="synthetic regression fixture")
            good=dict(asset="Equity",stance="positive",evidence=ev["source_excerpt"],horizon="12m",view_kind="directional",evidence_validation=ev)
            doc=dict(manager="A",source_url=ev["source_url"],publication_date="2026-12-16",team="CIO",document_title="fixture",views=[good,dict(good,stance="neutral"),dict(good,view_kind="relative"),dict(good,context_only=True)],checked_at="2026-12-18T05:00:00+00:00",full_document_read=False)
            (root/"fixture.json").write_text(json.dumps(doc),encoding="utf-8")
            out=run(db,root,today=TODAY)
            self.assertEqual(out["reviewed_candidates"],1)
            self.assertEqual(out["consensus"][0]["votes"],1)
            self.assertEqual(out["pending"],2)
            self.assertEqual(len(out["errors"]),1)
            self.assertEqual(run(db,root,today=TODAY),out)

    def test_unclassified_and_distinct_mandates_are_isolated(self):
        v=dict(manager="A",asset="Equity",horizon="12m",team="CIO",publication_date="2026-12-16",stance="positive",semantic_review="distinct_verified",view_kind="directional")
        self.assertEqual(len(consensus([v,dict(v,manager="B")],today=TODAY)),2)
        self.assertEqual(len(consensus([dict(v,mandate="USD"),dict(v,mandate="EUR")],today=TODAY)),2)

