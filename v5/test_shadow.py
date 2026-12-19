import unittest, tempfile, sqlite3, json
from pathlib import Path
from datetime import datetime, timezone
from bootstrap import rebuild
from plan import plan

class ShadowTests(unittest.TestCase):
    def test_import_and_plan(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"research_curated/lite"
            p.mkdir(parents=True)
            (p/"research_priority_v1.json").write_text(json.dumps({"tiers":[{"days":n,"managers":[f"M{n}-{i}" for i in range(10)]} for n in (1,3,7)]}))
            (p.parent/"current_views.csv").write_text("id;manager;asset\n1;M1-0;Equity\n2;M3-0;Bond\n")
            db=root/"shadow.db"
            self.assertEqual(rebuild(root,db)["legacy_rows"],2)
            self.assertEqual(rebuild(root,db)["roster"],30)
            self.assertEqual(len(plan(db)),15)
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM legacy").fetchone()[0],2)
                c.execute("INSERT INTO checks VALUES (?,?,?)",("M1-0","2026-12-16T00:00:00+00:00","checked"))
            self.assertNotIn("M1-0",[x["manager"] for x in plan(db,30,datetime(2026,12,16,12,tzinfo=timezone.utc))])
    def test_partial_attempt_rotates_without_marking_success(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"shadow.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.executemany("INSERT INTO roster VALUES (?,?)",[("A",1),("B",1),("C",7)])
                c.execute("CREATE TABLE documents(hash TEXT PRIMARY KEY,payload TEXT NOT NULL)")
                c.executemany("INSERT INTO documents VALUES (?,?)",[
                    ("h1",json.dumps(dict(manager="A",checked_at="2026-12-19T10:00:00+01:00",outcome="pending_primary_content"))),
                    ("h2",json.dumps(dict(manager="C",checked_at="2026-12-19",outcome="invalid_timezone"))),
                    ("h3","not-json"),
                    ("h4",json.dumps(dict(manager="A",checked_at="2026-12-19T09:30:00Z",outcome="partial_review_no_new_verified_view"))),
                ])
            now=datetime(2026,12,19,12,tzinfo=timezone.utc)
            queue=plan(db,30,now)
            self.assertEqual([x["manager"] for x in queue],["B","C","A"])
            self.assertIsNone(queue[-1]["last_check"])
            self.assertEqual(queue[-1]["last_attempt"],"2026-12-19T09:30:00+00:00")
            self.assertEqual(queue[-1]["attempt_outcome"],"partial_review_no_new_verified_view")
            self.assertIsNone(queue[1]["last_attempt"])
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM checks").fetchone()[0],0)

    def test_completed_check_frequency_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"shadow.sqlite"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY,days INTEGER)")
                c.executemany("INSERT INTO roster VALUES (?,?)",[("A",1),("B",7)])
                c.execute("CREATE TABLE checks(manager TEXT PRIMARY KEY,checked_at TEXT NOT NULL,outcome TEXT NOT NULL)")
                c.executemany("INSERT INTO checks VALUES (?,?,?)",[
                    ("A","2026-12-19T10:00:00+01:00","validated"),
                    ("B","2026-12-10T09:00:00+00:00","duplicate")])
            queue=plan(db,30,datetime(2026,12,19,12,tzinfo=timezone.utc))
            self.assertEqual([x["manager"] for x in queue],["B"])
            self.assertEqual(queue[0]["attempt_outcome"],"duplicate")
if __name__=="__main__": unittest.main()
