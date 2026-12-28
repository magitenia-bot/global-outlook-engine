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

    def test_rank_recent_outlook_before_lexical_noise(self):
        target="https://example.com/z/outlook-2027"
        raw=("".join(f'<a href="/a{i:03}/insights">Insights</a>' for i in range(70))+
             '<a href="/z/outlook-2027">2027 Investment Outlook</a>'+
             '<a href="https://evil.example/market-outlook-2027">external</a>'+
             '<a href="https://[broken">bad</a>').encode()
        def f(url):return raw,url,"text/html",False
        result=check("https://example.com/index",f,datetime(2026,12,28,tzinfo=timezone.utc))
        self.assertIn(target,result["candidate_urls"])
        self.assertEqual(result["candidate_urls"][0],target)
        self.assertEqual(result["candidate_links_found"],71)
        self.assertEqual(result["candidate_links_omitted"],31)
        self.assertFalse(any("evil.example" in u for u in result["candidate_urls"]))

    def test_rotate_every_registered_source_and_measure_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/"test.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.execute("INSERT INTO roster VALUES ('A',1)")
            (root/"sources.csv").write_text("institution_name,source_url,status,priority\n"+
                "".join(f"A,https://example.com/{i},active,{i}\n" for i in range(1,5)))
            def f(url):return b"document",url,"text/html",False
            a=scan(root,db,"first",1,f)
            b=scan(root,db,"second",1,f,now=datetime.now(timezone.utc)+timedelta(seconds=2))
            self.assertEqual({s["url"] for s in a["managers"][0]["sources"]},
                             {"https://example.com/1","https://example.com/2"})
            self.assertEqual({s["url"] for s in b["managers"][0]["sources"]},
                             {"https://example.com/3","https://example.com/4"})
            self.assertEqual(b["coverage_24h"]["registered_sources"],4)
            self.assertEqual(b["coverage_24h"]["attempted_sources"],4)
            self.assertEqual(b["coverage_24h"]["fetched_sources"],4)

    def test_candidate_cap_rotates_unseen_urls(self):
        raw="".join(f'<a href="/insights/outlook-2027-{i:03}">Outlook</a>' for i in range(95)).encode()
        def f(url):return raw,url,"text/html",False
        exposed=set()
        for iteration in range(3):
            r=check("https://example.com/index",f,datetime(2026,12,28,tzinfo=timezone.utc),(),exposed)
            self.assertLessEqual(len(r["candidate_urls"]),40)
            exposed.update(r["candidate_urls"])
        self.assertEqual(len(exposed),95)
        self.assertEqual(r["candidate_unseen_links_omitted"],0)
