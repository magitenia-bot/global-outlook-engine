import copy
import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo
from release_candidate import stage, finalize, digest, PRIVATE_BASE, SHADOW_BASE
from consensus import consensus

ROME = ZoneInfo("Europe/Rome")

class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.day=date(2026,12,20)
        self.raw=b'<p>2026-12-20T07:00:00+01:00</p>'+b''.join(
            f'<section id="{s}"></section>'.encode() for s in ("sintesi","matrice","gestori","archivio","metodo"))
        self.manifest=dict(edition="test-1",date=str(self.day),relative_path="editions/test-1.html",
                           sha256=digest(self.raw),size=len(self.raw))
        self.receipt=dict(self.manifest,status="verified",url=SHADOW_BASE+"editions/test-1.html")
        v=dict(manager="M1",asset="Azionario USA",stance="positive",publication_date="2026-12-18",
            origin="legacy",legacy_id="1",semantic_review="distinct_verified",explicit_neutral=False,
            view_kind="qualitative",horizon="12 mesi",mandate=None,team="test",comparable=False)
        self.data=dict(analysis_as_of=str(self.day),analysis_cutoff="2026-11-10",max_view_age_days=40,
                      active_views=[v],coverage=[dict(manager=f"M{i}") for i in range(30)],
                      consensus=consensus([v],today=self.day))
        self.url=PRIVATE_BASE+"cap-"+"a"*48
        self.old=dict(date="2026-12-19",version=12)
        self.pointer=dict(analytical_baseline_date="2026-12-19",report_date="2026-12-19",report_path="old.html")
        self.now=datetime(2026,12,20,7,5,tzinfo=ROME)
    def stage(self):
        return stage(self.data,self.manifest,self.receipt,self.raw)
    def test_candidate_not_readable_as_official_and_no_inferred_neutral(self):
        c=self.stage()
        self.assertIsNone(c["publication_verified"]["http_status"])
        self.assertEqual(c["market_view"]["tone"],"missing")
        self.assertEqual(c["market_view"]["sleeves"],{})
        self.assertEqual(c["view_ids"],["1"])
        self.assertEqual(c["overall"]["view_count"],1)
    def test_checks_hash_and_window_and_consensus(self):
        with self.assertRaises(ValueError):
            stage(self.data,self.manifest,self.receipt,self.raw+b"x")
        d=copy.deepcopy(self.data); d["active_views"][0]["publication_date"]="2026-11-09"
        with self.assertRaises(ValueError): stage(d,self.manifest,self.receipt,self.raw)
        d=copy.deepcopy(self.data); d["consensus"]=[]
        with self.assertRaises(ValueError): stage(d,self.manifest,self.receipt,self.raw)
    def test_official_verification_required_and_date_bound(self):
        c=self.stage()
        def opener(url,timeout):
            self.fail("Outside-slot or invalid URL must fail before network")
        for now,url in [(self.now.replace(hour=6),self.url),(self.now,"https://other.invalid/r/x"),
                         (self.now.replace(day=21),self.url)]:
            with self.assertRaises(ValueError): finalize(c,self.raw,self.old,self.pointer,url,now=now,opener=opener)
    def test_byte_verification_and_rollback(self):
        c=self.stage()
        class Response:
            status=200
            def __init__(self,url,body): self.url,self.body=url,body
            def geturl(self): return self.url
            def read(self,n): return self.body[:n]
            def __enter__(self): return self
            def __exit__(self,*args): pass
        def wrong(url,timeout): return Response(url,b"wrong")
        with self.assertRaises(ValueError):
            finalize(c,self.raw,self.old,self.pointer,self.url,now=self.now,opener=wrong)
        result=finalize(c,self.raw,self.old,self.pointer,self.url,now=self.now,
            opener=lambda url,timeout: Response(url,self.raw))
        self.assertEqual(result["baseline"]["version"],13)
        self.assertEqual(result["baseline"]["publication_verified"]["http_status"],200)
        self.assertNotIn(self.url,str(result["baseline"]))
        self.assertEqual(result["pointer"]["report_url"],self.url)
        self.assertEqual(result["rollback"]["baseline"],self.old)
        self.assertEqual(result["rollback"]["pointer"],self.pointer)
        with self.assertRaises(ValueError):
            finalize(c,self.raw,result["baseline"],result["pointer"],self.url,now=self.now,opener=wrong)
    def test_verified_private_workflow_receipt(self):
        c=self.stage()
        receipt=dict(url=self.url,http_status=200,sha256=digest(self.raw),
            size=len(self.raw),commit="a"*40,checked_at_utc=self.now.isoformat())
        def forbidden(*args,**kwargs): self.fail("Use verified receipt, not network")
        result=finalize(c,self.raw,self.old,self.pointer,self.url,now=self.now,
            private_receipt=receipt,opener=forbidden)
        self.assertNotIn(self.url,str(result["baseline"]))
        self.assertEqual(result["baseline"]["publication_verified"]["publisher_verified_commit"],"a"*40)
        with self.assertRaises(ValueError):
            finalize(c,self.raw,self.old,self.pointer,self.url,now=self.now,
                private_receipt=dict(receipt,sha256="wrong"),opener=forbidden)
    def test_late_same_day_receipt_accepted_once(self):
        c=self.stage()
        late=self.now.replace(hour=18)
        receipt=dict(url=self.url,http_status=200,sha256=digest(self.raw),
            size=len(self.raw),commit="a"*40,checked_at_utc=late.isoformat())
        result=finalize(c,self.raw,self.old,self.pointer,self.url,now=late,private_receipt=receipt)
        self.assertEqual(result["baseline"]["date"],str(self.day))
        self.assertEqual(result["baseline"]["release_status"],"official")
        with self.assertRaises(ValueError):
            finalize(c,self.raw,result["baseline"],result["pointer"],self.url,now=late,private_receipt=receipt)
        with self.assertRaises(ValueError):
            finalize(c,self.raw,self.old,self.pointer,self.url,now=late.replace(day=21),private_receipt=receipt)

    def test_no_historical_descriptive_groups_sent_as_consensus(self):
        d=copy.deepcopy(self.data)
        d["active_views"]=[dict(d["active_views"][0],manager=f"M{i}",legacy_id=str(i+1)) for i in range(4)]
        d["consensus"]=consensus(d["active_views"],today=self.day)
        c=stage(d,self.manifest,self.receipt,self.raw)
        self.assertEqual(c["market_view"]["sleeves"],{})
        p=next(x for x in c["descriptive_view"]["profiles"] if x["asset"]=="Azionario USA")
        self.assertEqual(p["signal"],"positive")
        self.assertEqual(p["counts"]["positive"],4)
if __name__=="__main__":
    unittest.main()
