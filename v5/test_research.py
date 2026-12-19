import json,sqlite3,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from plan import plan
from research import check,scan

class ResearchTest(unittest.TestCase):
    def test_isolation_and_two_attempts(self):
        calls=[]
        def unavailable(url):
            calls.append(url)
            raise TimeoutError("fixture")
        r=check("https://example.com/fixture",unavailable)
        self.assertEqual(len(calls),2)
        self.assertEqual(r["status"],"research_failed")
    def test_persistent_rotation_is_not_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"test.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.executemany("INSERT INTO roster VALUES (?,?)",[("A",1),("B",1)])
            (root/"sources.csv").write_text("institution_name,source_url,status,priority\nA,https://example.com/a,active,1\nB,https://example.com/b,active,1\n")
            def source(url): return b'<a href="/insights/report">Report</a>',url,"text/html",False
            receipt=scan(root,db,"test1",1,source)
            self.assertEqual(receipt["managers"][0]["manager"],"A")
            self.assertEqual(receipt["managers"][0]["sources"][0]["candidate_urls"],["https://example.com/insights/report"])
            self.assertEqual(scan(root,db,"test1",1,source),receipt)
            q=plan(db,2,datetime.now(timezone.utc))
            self.assertEqual([x["manager"] for x in q],["B","A"])
            self.assertIsNone(q[1]["last_check"])
            self.assertEqual(q[1]["attempt_outcome"],"candidate_review_required")
