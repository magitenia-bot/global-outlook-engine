import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from coverage import initialize,evaluate,additions,MANAGERS
from free_handoff import build
class Tests(unittest.TestCase):
    def test_checkpoint(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"checkpoint.json"
            s=initialize(p,{"date":"2026-12-05","view_ids":[1,2]})
            self.assertEqual(evaluate(s)["managers_complete"],0)
            self.assertFalse(evaluate(s)["research_ready"])
            self.assertEqual(initialize(p,{"date":"2026-12-05","view_ids":[1,2]})["baseline_ids"],["1","2"])
            with self.assertRaises(ValueError): initialize(p,{"date":"2026-12-06","view_ids":[1,2]})
    def test_worklist(self):
        s=[{"institution_name":m,"source_url":"https://example.com/"+str(i),"source_id":str(i),"status":"active"} for i,m in enumerate(MANAGERS)]
        q=build(s,[],{"date":"2026-12-05","view_ids":[1]})
        self.assertEqual(q["candidate_count"],30)
        self.assertEqual(q["consulted_managers"],0)
        self.assertEqual(q["missing_sources"],[])
    def test_additions(self):
        a=[{"id":1,"manager":"A"}]
        self.assertEqual(additions(a,a+[{"id":2,"manager":"B"}]),{"managers_added":1,"views_added":1})
        with self.assertRaises(ValueError): additions(a,[])
if __name__=="__main__":unittest.main()
