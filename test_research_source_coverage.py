#!/usr/bin/env python3
"""Regression checks for the approved Global Outlook source scope; no network."""
import csv
import datetime as dt
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import research_monitor as mon


class SourceCoverage(unittest.TestCase):
 def test_approved_catalog_aliases_and_duplicates(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=pathlib.Path(tmp)
   contract=root/"research_curated/global_outlook_contract.json"
   contract.parent.mkdir()
   contract.write_text(json.dumps({"research_scope":{
    "managers":["Major A","Major B","Excluded","Nonsecure"],
    "aliases":{"Major A alias":"Major A"}
   }}),encoding="utf-8")
   with (root/"sources.csv").open("w",newline="",encoding="utf-8") as fh:
    w=csv.DictWriter(fh,fieldnames=["institution_name","source_url","priority","status"])
    w.writeheader()
    w.writerows([
     {"institution_name":"Major A","source_url":"https://example.com/a","priority":"2","status":"active"},
     {"institution_name":"Major A alias","source_url":"https://example.com/a","priority":"1","status":"verified"},
     {"institution_name":"Major B","source_url":"https://example.com/b","priority":"2","status":"active"},
     {"institution_name":"Excluded","source_url":"https://example.com/c","priority":"1","status":"disabled"},
     {"institution_name":"Nonsecure","source_url":"http://example.com/d","priority":"1","status":"active"},
     {"institution_name":"Outside scope","source_url":"https://example.com/e","priority":"1","status":"active"}])
   with (root/"legacy.csv").open("w",newline="",encoding="utf-8") as fh:
    w=csv.DictWriter(fh,fieldnames=["manager","source_url"])
    w.writeheader()
    w.writerow({"manager":"Outside scope","source_url":"https://example.com/legacy"})
   with patch.object(mon,"ROOT",root),patch.object(mon,"REGISTRIES",["legacy.csv"]):
    names,sources=mon.names_and_sources()
   self.assertEqual(names,["Excluded","Major A","Major B","Nonsecure"])
   self.assertEqual(sources,[
    (1,"Major A","https://example.com/a"),
    (2,"Major B","https://example.com/b")])

 def test_missing_contract_fails_closed(self):
  with tempfile.TemporaryDirectory() as tmp:
   with patch.object(mon,"ROOT",pathlib.Path(tmp)):
    with self.assertRaises(FileNotFoundError):
     mon.names_and_sources()


 def test_discovery_query(self):
  q=mon.discovery_query("House A",dt.datetime(2026,12,28,tzinfo=dt.timezone.utc))
  self.assertIn('"House A"',q)
  self.assertIn('"2027 outlook"',q)
  self.assertIn('"fixed income outlook"',q)
  self.assertIn("when:60d",q)

 def test_event_log_memory_dedup(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=pathlib.Path(tmp)/"events.csv";keys=set()
   row={"manager":"A","document_url":"https://example.com","content_hash":"a"}
   with patch.object(mon,"EVENTS",path):
    self.assertTrue(mon.append_event(row,keys))
    self.assertFalse(mon.append_event(row,keys))
    self.assertTrue(mon.append_event(dict(row,content_hash="b"),keys))
    self.assertEqual(len(mon.rows(path)),2)

if __name__=="__main__":
 unittest.main()
