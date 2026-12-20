from collections import Counter
import unittest
from unittest.mock import patch
from sector_views import project,SECTORS
from report_sections import sections as _sections
from datetime import date
from functools import partial
sections=partial(_sections,today=date(2026,12,20))

def view(manager,micro,stance="positive",**kw):
    return dict(manager=manager,macro="Azionario",micro=micro,asset=micro,
        stance=stance,view_kind="qualitative",publication_date="2026-12-10",
        evidence="Motivazione esplicita per il comparto",source_url="https://example.com/doc",
        semantic_review="distinct_verified",explicit_neutral=stance=="neutral",
        origin="legacy") | kw

class SectorTest(unittest.TestCase):
    def test_scopes_and_dedup(self):
        items=[view("A","Sanità"),view("A","Sanità"),view("B","Sanità", "neutral"),
               view("B","Sanità", "negative"),view("C","Sanità · innovazione"),
               view("D","Biotecnologie"),view("A","Sanità", view_kind="relative"),
               view("D","Sanità",macro="Obbligazionario"),view("D","Sanità",context_only=True),
               view("D","Sanità",semantic_review="pending"),view("D","Sanità", "neutral",explicit_neutral=False),
               view("D","Azionario globale",evidence="Preferisce tecnologia e sanità")]
        rows=project(["A","B","C","D"],items)
        self.assertEqual(len(rows),11)
        h=next(r for r in rows if r["sector"]=="Salute")
        self.assertEqual(h["broad"],Counter(positive=1,mixed=1,missing=2))
        self.assertEqual(h["selective"],Counter(positive=2,missing=2))
        self.assertEqual(len(h["scopes"]["relative"]),1)

    def test_new_structured_and_regional(self):
        v=view("A",None,macro=None,origin="new",asset="Azionario settoriale — Tecnologia",
               sector_scope="sector",sector_region="USA")
        r=project(["A"],[v])[0]
        self.assertEqual(r["selective"]["positive"],1)
        self.assertEqual(r["broad"]["positive"],0)
        self.assertEqual(project(["A"],[dict(v,sector_scope="unknown")])[0]["selective"]["positive"],0)

    def test_render_safe_and_nonblocking(self):
        roster=["A","B","C"]
        txt=sections(roster,[],[view(m,"Sanità",evidence="<script>") for m in roster],[],[])
        self.assertIn('id="settori"',txt)
        self.assertIn("Analisi".lower(),txt.lower())
        self.assertIn("&lt;script&gt;",txt)
        self.assertIn('id="matrice"',txt)
        self.assertEqual(txt.count('<tr data-go-manager='),3)
        with patch("sector_views.render",side_effect=RuntimeError("test")):
            fallback=sections(roster,[],[],[],[])
        self.assertIn("Modulo temporaneamente non disponibile",fallback)
        self.assertIn('id="matrice"',fallback)
        self.assertIn('id="archivio"',fallback)

