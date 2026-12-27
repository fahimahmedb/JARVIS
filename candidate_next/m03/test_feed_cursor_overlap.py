import unittest
from candidate_next.m03.feed_cursor_overlap import (
    FeedEntry, Cursor, MergeResult, merge, consume,
    signal_stop, signal_429, clear_429, page_complete,
)


def entry(sid, rev, ts, h):
    return FeedEntry(source_id=sid, revision=rev, timestamp=ts, content_hash=h)


class TestFeedCursorOverlap(unittest.TestCase):
    def test_new_entries(self):
        c = Cursor(overlap_window=60.0)
        p = [entry("a", 1, 100.0, "h1"), entry("b", 1, 101.0, "h2")]
        r = merge({}, p, c)
        self.assertEqual(r.new_keys, ["a:1", "b:1"])
        self.assertEqual(r.corrections, {})

    def test_duplicate(self):
        c = Cursor(overlap_window=60.0)
        e = entry("a", 1, 100.0, "h1")
        r = merge({"a:1": e}, [e], c)
        self.assertIn("a:1", r.duplicates)

    def test_correction_persists(self):
        c = Cursor(overlap_window=60.0)
        old = entry("a", 1, 100.0, "h1")
        new = entry("a", 1, 100.0, "h9")
        orig = {"a:1": old}
        r = merge(orig, [new], c)
        self.assertIn("a:1", r.corrections)
        self.assertEqual(r.entries["a:1"].content_hash, "h9")
        self.assertEqual(orig["a:1"].content_hash, "h1")

    def test_correction_not_re_signaled(self):
        c = Cursor(overlap_window=60.0)
        old = entry("a", 1, 100.0, "h1")
        new = entry("a", 1, 100.0, "h9")
        r1 = merge({"a:1": old}, [new], c)
        r2 = merge(r1.entries, [new], c)
        self.assertNotIn("a:1", r2.corrections)
        self.assertIn("a:1", r2.duplicates)

    def test_out_of_window(self):
        c = Cursor(committed_ts=100.0, overlap_window=60.0)
        p = [entry("a", 1, 30.0, "h1")]
        r = merge({}, p, c)
        self.assertIn("a:1", r.out_of_window)
        self.assertEqual(r.new_keys, [])
        self.assertEqual(r.advanced, [])

    def test_internal_page_duplicates(self):
        c = Cursor(overlap_window=60.0)
        e = entry("a", 1, 100.0, "h1")
        r = merge({}, [e, e], c)
        self.assertEqual(r.new_keys, ["a:1"])
        self.assertIn("a:1", r.duplicates)

    def test_new_revision_older_date(self):
        c = Cursor(committed_ts=90.0, overlap_window=60.0)
        p = [entry("a", 2, 50.0, "h3")]
        r = merge({}, p, c)
        self.assertIn("a:2", r.new_keys)
        self.assertEqual(r.advanced, [])

    def test_identical_timestamps(self):
        c = Cursor(overlap_window=60.0)
        p = [entry("a", 1, 100.0, "h1"), entry("b", 1, 100.0, "h2")]
        r = merge({}, p, c)
        self.assertEqual(len(r.new_keys), 2)
        self.assertEqual(len(r.advanced), 2)

    def test_reordered_pages(self):
        c = Cursor(overlap_window=60.0)
        r1 = merge({}, [entry("b", 1, 200.0, "h2")], c)
        c2 = consume(r1, c)
        self.assertEqual(c2.committed_ts, 200.0)
        r2 = merge(r1.entries, [entry("a", 1, 150.0, "h1")], c2)
        self.assertEqual(r2.advanced, [])

    def test_no_change_cursor_stable(self):
        c = Cursor(committed_ts=100.0, overlap_window=60.0)
        e = entry("a", 1, 100.0, "h1")
        r = merge({"a:1": e}, [e], c)
        c2 = consume(r, c)
        self.assertEqual(c2.committed_ts, 100.0)

    def test_consume_only_advanced_ids(self):
        c = Cursor(committed_ts=50.0, overlap_window=60.0)
        p = [entry("a", 1, 100.0, "h1"), entry("b", 1, 40.0, "h2")]
        r = merge({}, p, c)
        c2 = consume(r, c)
        self.assertIn("a:1", c2.committed_ids)
        self.assertNotIn("b:1", c2.committed_ids)

    def test_stop_halts(self):
        c = signal_stop(Cursor())
        r = merge({}, [entry("a", 1, 1.0, "h")], c)
        self.assertTrue(r.halted)

    def test_429_halts_and_resumes(self):
        c = signal_429(Cursor())
        r = merge({}, [entry("a", 1, 1.0, "h")], c)
        self.assertTrue(r.halted)
        c2 = clear_429(c)
        r2 = merge({}, [entry("a", 1, 1.0, "h")], c2)
        self.assertFalse(r2.halted)
        self.assertEqual(len(r2.new_keys), 1)

    def test_page_complete_overlap_boundary(self):
        c = Cursor(committed_ts=100.0, overlap_window=60.0)
        self.assertFalse(page_complete([entry("a", 1, 50.0, "h")], c))
        self.assertTrue(page_complete([entry("a", 1, 39.0, "h")], c))

    def test_missing_page_empty(self):
        c = Cursor(overlap_window=60.0)
        self.assertTrue(page_complete([], c))


if __name__ == "__main__":
    unittest.main()
