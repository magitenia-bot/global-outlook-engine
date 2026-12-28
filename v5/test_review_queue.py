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
