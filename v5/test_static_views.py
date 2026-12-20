import unittest
from datetime import date
TODAY=date(2026,12,20)
from static_views import select_active,legacy_records,ASSETS
from consensus import consensus

class StaticTests(unittest.TestCase):
    def item(self,**kwargs):
        return dict(dict(manager="A",asset="Azionario USA",macro="Azionario",micro="USA generale",
                         publication_date="2026-11-15",stance="positive",horizon="6-12 mesi",mandate="multi-asset",
                         view_kind="directional",semantic_review="distinct_verified",evidence="verified fixture",
                         source_url="https://example.com/first",team="CIO"),**kwargs)

    def test_latest_replaces_only_same_dimension(self):
        old=self.item(); new=self.item(publication_date="2026-12-01",stance="negative")
        other=self.item(asset="Oro",macro="Materie prime e oro",micro="Oro")
        long=self.item(horizon="2027")
        active,discarded=select_active([old,new,other,long],today=TODAY)
        self.assertEqual(len(active),3)
        self.assertEqual(discarded,1)
        self.assertEqual(next(v["stance"] for v in active if v["asset"]=="Azionario USA" and v["horizon"]=="6-12 mesi"),"negative")
        self.assertEqual(consensus([old,new,dict(new,manager="B"),dict(new,manager="C")],today=TODAY)[0]["votes"],3)
        self.assertEqual(consensus([old,new,dict(new,manager="B"),dict(new,manager="C")],today=TODAY)[0]["negative"],3)

    def test_month_precision_conflict_does_not_vote(self):
        old=self.item(publication_date="2026-12")
        new=self.item(publication_date="2026-12-01",stance="negative")
        a,_=select_active([old,new],today=TODAY)
        self.assertTrue(all(v["active_conflict"] for v in a))
        self.assertEqual(consensus([old,new],today=TODAY)[0]["votes"],0)

    def test_prior_classifications_keep_provenance_without_inferred_scope(self):
        fields=dict(id="42",manager="A",date="2026-11-03",asset="Azionario USA",micro="USA generale",
                    macro="Azionario",stance="positive",method="Q",url="https://example.com/old",
                    evidence="Valutazione positiva",provenance="Verifica documentale",limits="")
        a,stats=legacy_records([{"quarantined":False,"fields":fields},{"quarantined":True}],{"A"},today=TODAY)
        self.assertEqual(a[0]["legacy_id"],"42");self.assertFalse(a[0]["comparable"])
        self.assertEqual(a[0]["canonical_asset"],ASSETS[1]);self.assertEqual(stats["quarantined"],1)
        unknown,stats=legacy_records([{"quarantined":False,"fields":dict(fields,stance="neutral",evidence="Commento bilanciato")}],{"A"},today=TODAY)
        self.assertEqual(unknown,[]);self.assertEqual(stats["neutral_not_explicit"],1)
        known,_=legacy_records([{"quarantined":False,"fields":dict(fields,limits="Multi-asset · 6–12 mesi")}],{"A"},today=TODAY)
        self.assertTrue(known[0]["comparable"])
        self.assertEqual(known[0]["view_kind"],"qualitative")

    def test_strict_rolling_window(self):
        from datetime import date
        from static_views import window_status
        today=date(2026,12,20)
        pairs={"2026-11-10":"eligible","2026-11-09":"expired","2026-11":"ambiguous_cutoff",
               "2026-12":"eligible","2026-12-20":"eligible","2026-12-21":"future_date",
               "2026-10":"expired",None:"invalid_date"}
        for d,expected in pairs.items():
            self.assertEqual(window_status(d,today),expected)
        active,_=select_active([self.item(manager=m,publication_date=d) for m,d in
                                [("A","2026-11-10"),("B","2026-11-09"),("C","2026-11"),
                                 ("D","2026-12"),("E","2026-12-21")]],today=today)
        self.assertEqual({v["manager"] for v in active},{"A","D"})
        self.assertEqual(sum(r["votes"] for r in consensus(active,today=today)),2)
        next_day,_=select_active(active,today=date(2026,12,21))
        self.assertEqual({v["manager"] for v in next_day},{"D"})
