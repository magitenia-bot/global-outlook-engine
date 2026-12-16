import unittest
from consensus import consensus
class ConsensusTest(unittest.TestCase):
    def test_equal_votes(self):
        v=dict(manager="A",asset="Equity",horizon="12m",team="CIO",publication_date="2026-12-16",stance="positive",semantic_review="distinct_verified")
        out=consensus([v,v,dict(v,manager="B",stance="negative"),dict(v,manager="C",stance="neutral")])
        self.assertEqual(out[0]["votes"],2)
        self.assertEqual(out[0]["balance"],0)
    def test_conflict(self):
        v=dict(manager="A",asset="Equity",horizon="12m",team="CIO",publication_date="2026-12-16",stance="positive",semantic_review="distinct_verified")
        self.assertEqual(consensus([v,dict(v,stance="negative")])[0]["conflicts"],1)
