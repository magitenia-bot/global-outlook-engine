"""Contract tests on an isolated generated edition; uses only stdlib."""
import csv
import io
import unittest
from unittest.mock import patch
from strategic_45d_overlay import HEADER, ANCHOR, integrate
from strategic_45d import TOP

def fixture():
    return ('<!doctype html><meta name="global-outlook-format" content="editorial-2.2-lite-15">'
            '<meta name="global-outlook-date" content="2026-12-09">'
            '<meta name="global-outlook-view-count" content="1">'
            '<nav class="nav"></nav><section id="executive"></section>'+ANCHOR+'</section>'
            '<section id="timeline"></section><section id="houses"></section>'
            '<section id="coverage"></section><section id="matrix"><table><thead><tr>'
            + '<th>header</th>'*17 + '</tr></thead><tbody>'
            + ('<tr>'+'<td>cell</td>'*17+'</tr>')*15 + '</tbody></table></section>'
            '<section id="archive"><table id="archiveTable"><tbody><tr><td>1</td></tr></tbody></table></section>')

def snapshot(i="1", source="https://example.com/doc", asset="<script>bad()</script>"):
    out=io.StringIO()
    w=csv.writer(out,delimiter=";")
    w.writerow(HEADER)
    w.writerow([i,TOP[0],"2026-12-08","Mensile",asset,"positive","Q","Azionario","Tema",source,"a;b","","",""])
    return out.getvalue()

class Tests(unittest.TestCase):
    def assert_fallback(self, doc, data):
        out, a=integrate(doc,data)
        self.assertEqual(a["status"],"fallback")
        self.assertEqual(out.encode(),doc.encode())
    def test_correct_integration(self):
        doc=fixture()
        out,a=integrate(doc,snapshot())
        self.assertEqual((a["status"],a["exact_views"],a["themes"]),("integrated",1,1))
        self.assertIn('href="#strategic45"',out)
        self.assertIn('<details><summary>Evidenze tematiche',out)
        self.assertNotIn("<script>bad()",out)
        self.assertIn('&lt;script&gt;',out)
    def test_snapshot_identity(self):
        self.assert_fallback(fixture(),snapshot("2"))
    def test_duplicate_identity(self):
        s=snapshot()
        self.assert_fallback(fixture(),s+s.splitlines(keepends=True)[1])
    def test_unknown_profile(self):
        self.assert_fallback(fixture().replace("editorial-2.2-lite-15","unknown"),snapshot())
    def test_wrong_matrix(self):
        self.assert_fallback(fixture().replace("<td>cell</td>","",1),snapshot())
    def test_unusable_source(self):
        self.assert_fallback(fixture(),snapshot(source="javascript:alert(1)"))
    def test_forced_module_error(self):
        with patch("strategic_45d_overlay.run",side_effect=RuntimeError("test")):
            self.assert_fallback(fixture(),snapshot())
    def test_already_integrated(self):
        out,_=integrate(fixture(),snapshot())
        self.assert_fallback(out,snapshot())

if __name__=="__main__":
    unittest.main()
