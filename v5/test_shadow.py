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
if __name__=="__main__": unittest.main()
