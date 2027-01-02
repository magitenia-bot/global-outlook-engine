import unittest,tempfile,sys,json
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"research_curated/lite"))
from lean_plan import build
NOW=datetime(2027,1,2,10,tzinfo=timezone.utc)
AM="https://research-center.amundi.com"
JP="https://am.jpmorgan.com"
def row(i,m,url,title=""):
    return dict(id=i,manager=m,url=url,first_seen="2026-12-29T12:00:00+00:00",last_seen=NOW.isoformat(),discovery_fingerprint="fp-"+i,incremental_hint={"title":title},sources=[])
class SemanticHandoff(unittest.TestCase):
    def test_real_candidate_urls_and_repeat_review(self):
        cfg={"Amundi":{"primary":AM+"/publications/global-investment-views","fallback":[]},"J.P. Morgan Asset Management":{"primary":JP+"/us/en/asset-management/liq/insights/market-insights/investment-outlook/","fallback":[]}}
        am=AM+"/article/global-investment-views-january-2027"
        jp=JP+"/gb/en/asset-management/adv/insights/portfolio-insights/asset-class-views/asset-allocation-views/"
        rows=[row("hub","Amundi",cfg["Amundi"]["primary"]),row("am","Amundi",am),row("am2","Amundi",AM+"/article/cross-asset-investment-strategy-december-2026"),row("jp","J.P. Morgan Asset Management",jp),row("alias","Amundi",am+"?utm_source=x")]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            b=build(root,rows,cfg,NOW)
            a=b["dossiers"][0]["documents"]
            self.assertEqual(len(a),2)
            self.assertNotIn(cfg["Amundi"]["primary"],[x["url"] for x in a])
            self.assertEqual(b["dossiers"][1]["documents"][0]["url"],jp)
            ledger=root/"research_curated/lite/semantic_reviews";ledger.mkdir(parents=True)
            (ledger/"review.json").write_text(json.dumps({"records":[{"candidate_id":i,"checked_at":"2027-01-02T09:00:00Z","outcome":"verified_view","discovery_fingerprint":"fp-"+i} for i in ("am","alias")]}))
            self.assertNotIn(am,[x["url"] for x in build(root,rows,cfg,NOW)["dossiers"][0]["documents"]])
if __name__=="__main__":unittest.main()
