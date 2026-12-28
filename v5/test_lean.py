import datetime,json,sqlite3,tempfile,unittest
from pathlib import Path
from build_consensus import run
from evidence import validate_view

class Lean(unittest.TestCase):
    def test_registry(self):
        data=json.loads((Path(__file__).parent/"lean_sources.json").read_text())["managers"]
        self.assertEqual(len(data),30)
        for cfg in data.values():
            self.assertTrue(cfg["primary"].startswith("https://"))
            self.assertTrue(cfg["fallback"])
            self.assertNotIn(cfg["primary"],cfg["fallback"])

    def test_secondary_optional_and_freshness(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/"state.sqlite";inbox=root/"inbox";inbox.mkdir()
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE roster(manager TEXT PRIMARY KEY)")
                con.execute("INSERT INTO roster VALUES ('A')")
            doc={"schema":"5.1-lean","manager":"A","source_url":"https://example.org/report","publication_date":"2026-12-22","checked_at":"2026-12-28T12:00:00Z","source_type":"secondary","attribution_verified":True,"outcome":"validated","views":[{"asset":"Oro","stance":"positive","evidence":"Preferisce mantenere esposizione all'oro.","explicit_stance":True,"evidence_verified":True}]}
            (inbox/"new.json").write_text(json.dumps(doc))
            (inbox/"old.json").write_text(json.dumps(dict(doc,publication_date="2026-10-01")))
            result=run(db,inbox,datetime.date(2026,12,28))
            self.assertEqual(result["errors"],[])
            self.assertEqual(len(result["active_views"]),1)
            self.assertFalse(result["active_views"][0]["comparable"])
            self.assertEqual(result["active_views"][0]["source_type"],"secondary")
            self.assertEqual(len(run(db,inbox,datetime.date(2026,12,28))["active_views"]),1)
            with self.assertRaises(ValueError):
                validate_view(doc,dict(doc["views"][0],stance="neutral"))

if __name__=="__main__":unittest.main()
