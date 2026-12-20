from datetime import date
import unittest
from view_additions import additions_from_views, additions_markup, compare_view_ids
from release_candidate import observation_id

DAY = date(2026, 12, 20)

def baseline(ids, **kw):
    return dict(date="2026-12-10", view_ids=ids, overall={"view_count":len(ids)},
                publication_verified={"http_status":200}, **kw)

class AdditionsTest(unittest.TestCase):
    def test_set_difference_ignores_removed_and_duplicate_ids(self):
        r=compare_view_ids(["2","4","4","5"],baseline(["1","2","3"]),DAY)
        self.assertEqual(r,dict(count=2,active_count=3,baseline_date="2026-12-10"))
        self.assertIn("<strong>2</strong> su 3",additions_markup(r))

    def test_zero_is_valid_when_only_previous_views_are_left(self):
        r=compare_view_ids(["2"],baseline(["1","2"]),DAY)
        self.assertEqual(r["count"],0)

    def test_unverified_missing_future_or_invalid_baseline_is_unavailable(self):
        b=baseline(["a"])
        for bad in (None, {}, baseline([""], release_status="official"), baseline(["q","q"]),
                    dict(b,date="2026-12-21"),dict(b,release_status="candidate_not_official"),
                    dict(b,publication_verified={"http_status":403}),dict(b,overall={"view_count":2})):
            self.assertIsNone(compare_view_ids(["a"],bad,DAY))
        self.assertIn("n.d.",additions_markup(None))

    def test_shared_id_rules_for_legacy_and_new(self):
        v=dict(document_hash="doc",asset="Oro",stance="positive",mandate="A")
        b=baseline([observation_id(v),"42"])
        r=additions_from_views([v,{"legacy_id":42},{"legacy_id":43}],b,DAY)
        self.assertEqual((r["count"],r["active_count"]),(1,3))
