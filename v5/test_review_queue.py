import importlib.util
from pathlib import Path
import unittest,sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'research_curated/lite'))
path=Path(__file__).resolve().parents[1]/"research_curated/lite/prepare_v5_review_queue.py"
spec=importlib.util.spec_from_file_location("queue",path)
q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
class QueueTest(unittest.TestCase):
    def test_hint_and_fairness(self):
        self.assertEqual(q.priority_hint("https://example.com/insights/2026/12/recent"),2)
        self.assertEqual(q.priority_hint("https://example.com/insights/latest-insights"),0)
        rows=[{"id":i,"manager":m,"review_priority":p,"last_seen":"2026-12-27","url":str(i)} for i,m,p in [(1,"A",2),(2,"A",1),(3,"B",1),(4,"B",0),(5,"C",0)]]
        order=q.fair_review_order(rows)
        self.assertEqual(set(order),{1,2,3,4,5})
        self.assertEqual(order[:3],[1,3,5])
        self.assertLess(order.index(1),order.index(2))

    def test_latest_coverage_optional_and_candidates_retained(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);runs=root/"v5/research_runs";runs.mkdir(parents=True)
            older={"run_id":"old","managers":[{"manager":"A","checked_at":"2026-12-27T10:00:00+00:00","sources":[
                {"url":"https://example.com/index","status":"candidate_review_required",
                 "candidate_urls":["https://example.com/outlook-2027"]}]}]}
            newer={"run_id":"new","coverage_24h":{"registered_sources":2,"attempted_sources":1},
                   "managers":[{"manager":"A","checked_at":"2026-12-28T10:00:00+00:00","sources":[
                {"url":"https://example.com/index","status":"candidate_review_required",
                 "candidate_urls":["https://example.com/outlook-2027","https://example.com/views/new"]}]}]}
            (runs/"old.json").write_text(json.dumps(older));(runs/"new.json").write_text(json.dumps(newer))
            result=q.build(root)
            self.assertEqual(result["unique_candidates"],3)
            self.assertEqual(result["latest_source_coverage_24h"]["receipt_id"],"new")
            self.assertEqual(result["latest_source_coverage_24h"]["attempted_sources"],1)

    def test_merge_main_queue_without_overwriting_native_fingerprint(self):
        import csv
        from datetime import datetime,timezone
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);runs=root/"v5/research_runs";runs.mkdir(parents=True)
            policy=root/"research_curated/lite/research_priority_v1.json";policy.parent.mkdir(parents=True)
            policy.write_text(json.dumps({"tiers":[{"managers":["A"]}]}))
            r={"run_id":"old","managers":[{"manager":"A","checked_at":"2026-12-27T10:00:00+00:00","sources":[
                {"url":"https://example.com/index","status":"candidate_review_required",
                 "candidate_urls":["https://example.com/outlook-2027"]}]}]}
            (runs/"old.json").write_text(json.dumps(r))
            now=datetime(2026,12,28,12,tzinfo=timezone.utc)
            native=q.build(root,now=now)
            main=root/"main.csv";fields=["candidate_id","manager","found_at_utc","raw_url","review_status","priority","original_title"]
            with main.open("w",newline="",encoding="utf-8") as f:
                w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
                for i,m,url in [("1","A","https://example.com/outlook-2027"),("2","A","https://news.google.com/rss/articles/2"),("3","Outside","https://example.com/other")]:
                    w.writerow(dict(candidate_id=i,manager=m,found_at_utc="2026-12-27T11:00:00Z",raw_url=url,
                                    review_status="pending_primary_content",priority="P1",original_title="A 2027 Investment Outlook"))
            combined=q.build(root,main,now=now)
            self.assertEqual(combined["unique_candidates"],3)
            self.assertEqual(combined["incremental_handoff"],{"added":1,"matched":1,"excluded":1})
            lookup=lambda result:{r["url"]:r for r in result["candidates"]}
            self.assertEqual(lookup(native)["https://example.com/outlook-2027"]["discovery_fingerprint"],
                             lookup(combined)["https://example.com/outlook-2027"]["discovery_fingerprint"])
            aggregator=lookup(combined)["https://news.google.com/rss/articles/2"]
            self.assertFalse(aggregator["sources"][0]["direct"])
            self.assertIn(aggregator["id"],combined["review_plan"]["priority_ids"])
            batch=q.compact_batch(combined)
            self.assertEqual({e["id"] for e in batch["candidates"]},set(combined["review_plan"]["suggested_batch_ids"]))
            self.assertEqual(batch["incremental_handoff"],combined["incremental_handoff"])
