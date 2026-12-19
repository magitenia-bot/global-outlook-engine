import unittest
from static_views import select_active,legacy_records,ASSETS
from consensus import consensus

class StaticTests(unittest.TestCase):
    def item(self,**kwargs):
        return dict(dict(manager="A",asset="Azionario USA",macro="Azionario",micro="USA generale",
                         publication_date="2026-11-03",stance="positive",horizon="6-12 mesi",mandate="multi-asset",
                         view_kind="directional",semantic_review="distinct_verified",evidence="verified fixture",
                         source_url="https://example.com/first",team="CIO"),**kwargs)

    def test_latest_replaces_only_same_dimension(self):
        old=self.item(); new=self.item(publication_date="2026-12-01",stance="negative")
        other=self.item(asset="Oro",macro="Materie prime e oro",micro="Oro")
        long=self.item(horizon="2027")
        active,discarded=select_active([old,new,other,long])
        self.assertEqual(len(active),3)
        self.assertEqual(discarded,1)
        self.assertEqual(next(v["stance"] for v in active if v["asset"]=="Azionario USA" and v["horizon"]=="6-12 mesi"),"negative")
        self.assertEqual(consensus([old,new,dict(new,manager="B"),dict(new,manager="C")])[0]["votes"],3)
        self.assertEqual(consensus([old,new,dict(new,manager="B"),dict(new,manager="C")])[0]["negative"],3)

    def test_month_precision_conflict_does_not_vote(self):
        old=self.item(publication_date="2026-12")
        new=self.item(publication_date="2026-12-01",stance="negative")
        a,_=select_active([old,new])
        self.assertTrue(all(v["active_conflict"] for v in a))
        self.assertEqual(consensus([old,new])[0]["votes"],0)

    def test_prior_classifications_keep_provenance_without_inferred_scope(self):
        fields=dict(id="42",manager="A",date="2026-11-03",asset="Azionario USA",micro="USA generale",
                    macro="Azionario",stance="positive",method="Q",url="https://example.com/old",
                    evidence="Valutazione positiva",provenance="Verifica documentale",limits="")
        a,stats=legacy_records([{"quarantined":False,"fields":fields},{"quarantined":True}],{"A"})
        self.assertEqual(a[0]["legacy_id"],"42");self.assertFalse(a[0]["comparable"])
        self.assertEqual(a[0]["canonical_asset"],ASSETS[1]);self.assertEqual(stats["quarantined"],1)
        unknown,stats=legacy_records([{"quarantined":False,"fields":dict(fields,stance="neutral",evidence="Commento bilanciato")}],{"A"})
        self.assertEqual(unknown,[]);self.assertEqual(stats["neutral_not_explicit"],1)
        known,_=legacy_records([{"quarantined":False,"fields":dict(fields,limits="Multi-asset · 6–12 mesi")}],{"A"})
        self.assertTrue(known[0]["comparable"])
        self.assertEqual(known[0]["view_kind"],"qualitative")
