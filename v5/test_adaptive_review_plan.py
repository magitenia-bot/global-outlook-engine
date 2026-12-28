import json, tempfile, sys, unittest
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"research_curated/lite"))
from review_plan import plan,triage_hint,same_revision
NOW=datetime(2026,12,27,22,tzinfo=timezone.utc)
def row(i,url,manager="A",fingerprint="f",date="2026-12-24T10:00:00Z",sources=None):
    return {"id":i,"url":url,"manager":manager,"first_seen":date,"last_seen":"2026-12-27T14:00:00Z","discovery_fingerprint":fingerprint,"sources":sources or []}
class AdaptiveTest(unittest.TestCase):
    def test_timing_and_preservation(self):
        rows=[row("1","https://example.com/2026/12/fixed-income-outlook-2027"),row("2","https://example.com/insights","B"),row("3","https://example.com/2026/08/market-outlook","C"),row("4","https://example.com/2026/12/house-view-new","B",date="2026-12-27T21:00:00Z")]
        with tempfile.TemporaryDirectory() as d:
            p=plan(Path(d),rows,NOW)
        self.assertEqual(p["priority_overdue_48h_ids"],["1"])
        self.assertEqual(set(p["priority_ids"]),{"1","4"})
        self.assertEqual(set(p["deferred_ids"]),{"2","3"})
        self.assertEqual(sum(p["counts"].values()),4)
    def test_checkpoint_and_change(self):
        rows=[row("1","https://example.com/2026/12/market-outlook",sources=[{"direct":True,"source_sha256":"a","truncated":False}]),
              row("2","https://example.com/2026/12/market-outlook",fingerprint="changed"),
              row("3","https://example.com/2026/12/market-outlook",fingerprint="f")]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ledger=root/"research_curated/lite/semantic_reviews";ledger.mkdir(parents=True)
            data={"records":[{"candidate_id":"1","discovery_fingerprint":"old","document_sha256":"a","checked_at":"2026-12-26T10:00:00Z","outcome":"no_new_view"},
                             {"candidate_id":"2","discovery_fingerprint":"f","checked_at":"2026-12-24T10:00:00Z","outcome":"already_reviewed"},
                             {"candidate_id":"3","discovery_fingerprint":"f","checked_at":"2026-12-26T10:00:00Z","outcome":"pending"}]}
            (ledger/"one.json").write_text(json.dumps(data))
            p=plan(root,rows,NOW)
        self.assertEqual(p["counts"],{"priority":1,"retry_cooldown":1,"reviewed_current":1})
        self.assertEqual(p["priority_ids"],["2"])
    def test_adaptive_capacity_and_coverage(self):
        rows=[row(str(i),"https://example.com/2026/12/market-outlook-"+str(i),manager="A" if i%2 else "B") for i in range(25)]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"shadow-consensus.json").write_text(json.dumps({"analysis_as_of":"2026-12-27","active_views":[{"manager":"A"}]*5}))
            p=plan(root,rows,NOW)
        self.assertTrue(p["coverage_known"])
        self.assertEqual(len(p["suggested_batch_ids"]),15)
        self.assertEqual(p["priority_ids"][0],"0")
        self.assertEqual(len(p["priority_ids"]),25)
        self.assertEqual(triage_hint("https://example.com/outlook-2027",NOW.date()),"priority")

    def test_conflicting_complete_hashes_reopen(self):
        r=row("x","https://example.com/outlook-2027",sources=[
            {"direct":True,"source_sha256":"a","truncated":False},
            {"direct":True,"source_sha256":"b","truncated":False}])
        self.assertFalse(same_revision(r,{"document_sha256":"a"}))

    def test_inbox_hint_never_closes_unreviewed_candidate(self):
        rows=[row("1","https://example.com/outlook-2027")]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); inbox=root/"research_curated/lite/inbox";inbox.mkdir(parents=True)
            (inbox/"existing.json").write_text(json.dumps({"manager":"A","source_url":rows[0]["url"],
                  "checked_at":"2026-12-26T10:00:00Z","outcome":"validated"}))
            p=plan(root,rows,NOW)
        self.assertEqual(p["priority_ids"],["1"])
        self.assertEqual(p["eligible_already_in_inbox"],1)
        self.assertEqual(p["candidate_status"]["1"]["existing_inbox_record"]["inbox_file"],"existing.json")

    def test_fast_lane_does_not_starve_overdue(self):
        rows=[row("old"+str(i),"https://example.com/2026/12/market-outlook-"+str(i)) for i in range(20)]
        rows += [row("new"+str(i),"https://example.com/2026/12/new-outlook-"+str(i),date="2026-12-27T21:00:00Z") for i in range(10)]
        with tempfile.TemporaryDirectory() as d:p=plan(Path(d),rows,NOW)
        self.assertEqual(len(p["suggested_batch_ids"]),15)
        self.assertEqual(len(p["fresh_priority_fast_lane_ids"]),5)
        self.assertEqual(sum(i.startswith("old") for i in p["suggested_batch_ids"]),10)
