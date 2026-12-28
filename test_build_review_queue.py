#!/usr/bin/env python3
import unittest,csv,tempfile,json
from pathlib import Path
from unittest.mock import patch
import build_review_queue as queue
from build_review_queue import triage_score, PENDING, FINISHED

class QueueTriageTests(unittest.TestCase):
    def test_primary_source_over_aggregator(self):
        primary={"candidate_id":"a", "priority":"P1", "raw_url":"https://assetmanager.com/2026-outlook", "original_title":"Investment Outlook 2026", "review_status":"pending_primary_content"}
        aggregator={**primary,"candidate_id":"b","raw_url":"https://news.google.com/rss/articles/foo"}
        self.assertGreater(triage_score(primary),triage_score(aggregator))
    def test_completed_not_pending(self):
        self.assertNotIn("validated_primary_document",PENDING)
        self.assertIn("validated_primary_document",FINISHED)
    def test_unverified_stays_unverified(self):
        self.assertIn("pending_publication_date",PENDING)

    def test_bad_checkpoint_does_not_freeze_new_candidates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);q=root/"queue.csv";events=root/"events.csv"
            contract=root/"research_curated/global_outlook_contract.json";contract.parent.mkdir()
            contract.write_text(json.dumps({"research_scope":{"managers":["A"],"aliases":{"Alias":"A"}}}))
            with q.open("w",newline="",encoding="utf-8") as stream:
                w=csv.DictWriter(stream,fieldnames=queue.FIELDS);w.writeheader()
                w.writerow({"candidate_id":"old1","manager":"A","found_at_utc":"2026-11-16T20:44:00+00:00","raw_url":"https://example.com/old","review_status":"validated_primary_document"})
                w.writerow({"candidate_id":"invalid","manager":"A","found_at_utc":"registered_source","raw_url":"https://example.com/other","review_status":"pending_primary_content"})
            saved=q.read_bytes()
            with events.open("w",newline="",encoding="utf-8") as stream:
                w=csv.DictWriter(stream,fieldnames=["found_at_utc","manager","document_url","title","source_type"]);w.writeheader()
                w.writerows([
                    {"found_at_utc":"2026-12-27T22:00:00Z","manager":"Alias","document_url":"https://example.com/new","title":"A 2027 Investment Outlook","source_type":"search_candidate"},
                    {"found_at_utc":"2026-12-27T22:00:00Z","manager":"Outside","document_url":"https://example.com/outside","title":"Outlook","source_type":"search_candidate"},
                    {"found_at_utc":"2026-12-27T22:01:00Z","manager":"A","document_url":"https://example.com/old","title":"Known","source_type":"registered_source"},
                ])
            with patch.multiple(queue,ROOT=root,QUEUE=q,DOCS=events,METRICS=root/"metrics.json",PRIORITIZED=root/"prioritized.csv"):
                queue.main()
                self.assertTrue(q.read_bytes().startswith(saved))
                self.assertEqual(len(queue.read_csv(q)),3)
                metrics=json.loads((root/"metrics.json").read_text())
                self.assertEqual(metrics["invalid_queue_dates_preserved"],1)
                self.assertEqual(metrics["new_candidates_appended"],1)
                self.assertEqual(metrics["out_of_scope_events_skipped"],1)
                self.assertEqual(metrics["last_event_seen_utc"],"2026-12-27T22:01:00+00:00")
                queue.main()
                self.assertEqual(len(queue.read_csv(q)),3)
                self.assertEqual(json.loads((root/"metrics.json").read_text())["new_candidates_appended"],0)

if __name__=="__main__":
    unittest.main()
