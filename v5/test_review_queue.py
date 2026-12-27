import importlib.util
from pathlib import Path
import unittest,sys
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
