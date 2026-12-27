import json,sqlite3,tempfile,unittest
from datetime import datetime,timezone,timedelta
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

    def test_failed_urls_are_isolated_across_runs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"test.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.execute("INSERT INTO roster VALUES ('A',1)")
            (root/"sources.csv").write_text("institution_name,source_url,status,priority\nA,https://example.com/old,active,1\n")
            def failed(url): raise TimeoutError("fixture")
            self.assertEqual(scan(root,db,"first",1,failed)["managers"][0]["outcome"],"research_failed")
            self.assertEqual(scan(root,db,"second",1,failed)["managers"],[])
            (root/"v5/research_sources.json").write_text(json.dumps({"A":["https://example.com/new"]}))
            def fetched(url): return b"document",url,"text/html",False
            receipt=scan(root,db,"third",1,fetched)
            self.assertEqual(receipt["managers"][0]["sources"][0]["url"],"https://example.com/new")

    def test_transient_failure_expires_without_deleting_receipts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/"test.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.execute("INSERT INTO roster VALUES ('A',1)")
            (root/"sources.csv").write_text("institution_name,source_url,status,priority\nA,https://example.com/temporary,active,1\n")
            def failed(url): raise TimeoutError("fixture")
            scan(root,db,"first",1,failed)
            self.assertEqual(scan(root,db,"cooldown",1,failed)["managers"],[])
            def recovered(url): return b"document",url,"text/html",False
            receipt=scan(root,db,"recovered",1,recovered,now=datetime.now(timezone.utc)+timedelta(days=8))
            self.assertEqual(receipt["managers"][0]["outcome"],"candidate_review_required")
            self.assertTrue((root/"v5/research_runs/first.json").exists())
