"""
Tests for scripts/close_books.py: a book closes only when a post in its
thread has a score written as "x/5", with that rating and that post's date.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import close_books as cb  # noqa: E402


class ScoreTests(unittest.TestCase):
    def test_scores(self):
        self.assertEqual(cb.find_score("That was a solid 3/5. I knew a lot"), "3")
        self.assertEqual(cb.find_score("3.5/5 for this one"), "3.5")
        self.assertEqual(cb.find_score("I'd say 4 / 5"), "4")
        self.assertEqual(cb.find_score("2.53/5"), "2.53")

    def test_not_scores(self):
        for text in ["I finished it!", "13/5 people agree", "3/50", "on 3/5/2026", "6/5", "Chapter 3: 5 things", "10/5"]:
            self.assertIsNone(cb.find_score(text), text)


class CloseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_entries").mkdir()
        self.log = self.repo / "_logs" / "book.md"
        self.log.write_text("---\ntitle: \"Book\"\nstatus: reading\nstarted: 2026-12-02\nfinished:\ntags: []\n"
                            "bluesky_thread: https://bsky.app/profile/x/post/abc\n---\n")

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, name, date, body, source=True):
        src = "source_url: https://bsky.app/profile/x/post/" + name + "\n" if source else ""
        (self.repo / "_entries" / f"{name}.txt").write_text(
            f"---\ndate: {date} 04:44:12 +0100\nlog: book\nchapter:\n{src}---\n{body}\n")

    def test_a_score_in_the_sample_does_not_close_the_full_book(self):
        # The book began as a sample ("old" posts), then went on in thread "abc".
        self.entry("2026-11-01-old", "2026-11-01", "Sample done, 4/5, buying it")
        self.entry("abc", "2026-12-02", "My thoughts as I go through Book by Someone")
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))
        self.entry("def", "2026-12-09", "3/5 in the end")
        self.assertIn("rated 3/5 on 2026-12-09", cb.close_if_scored(self.repo, "book"))

    def test_a_listed_post_score_is_skipped(self):
        # Spec's SpyXFamily reply at episode 3: "so far... Solid 5/5".
        self.entry("abc", "2026-12-02", "SpyXFamily\nTBD")
        self.entry("sofar", "2026-12-03", "so far it's giving me the same vibes. Solid 5/5")
        self.log.write_text(self.log.read_text().replace("tags: []", 'tags: []\nignore_scores_in: ["sofar"]'))
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))
        self.entry("end", "2026-12-20", "Finished it. 4.5/5")
        self.assertIn("rated 4.5/5 on 2026-12-20", cb.close_if_scored(self.repo, "book"))

    def test_a_so_far_score_does_not_close(self):
        # Spec's real SpyXFamily reply at episode 3, with no ignore line this time.
        self.entry("abc", "2026-12-02", "SpyXFamily\nTBD")
        self.entry("sofar", "2026-12-03", "I know it's all gonna go down hill from here and it won't remain this way "
                                          "but so far it's giving me the same vibes love is like a cocktail. Solid 5/5")
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))
        # "for now" still counts: Spec's A Court of Splintered Harmony score was final.
        self.entry("final", "2026-12-04", "So yeah it\u2019s a 3/5 for now.")
        self.assertIn("rated 3/5 on 2026-12-04", cb.close_if_scored(self.repo, "book"))

    def test_closes_with_score_and_date(self):
        self.entry("2026-12-10-a", "2026-12-10", "Chapter 1: wow")
        self.entry("2026-12-14-b", "2026-12-14", "That was a solid 3/5.")
        msg = cb.close_if_scored(self.repo, "book")
        self.assertIn("3/5", msg)
        text = self.log.read_text()
        self.assertIn("status: finished\n", text)
        self.assertIn("finished: 2026-12-14\nrating: 3\n", text)
        self.assertEqual(text.count("finished:"), 1)
        self.assertIn("bluesky_thread:", text)

    def test_no_score_no_change(self):
        self.entry("2026-12-14-b", "2026-12-14", "I finished it! Loved it.")
        before = self.log.read_text()
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))
        self.assertEqual(self.log.read_text(), before)

    def test_only_thread_posts_and_reading_books(self):
        self.entry("2026-12-14-b", "2026-12-14", "5/5", source=False)  # typed on /new, not from the thread
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))
        self.log.write_text(self.log.read_text().replace("status: reading", "status: dropped"))
        self.entry("2026-12-14-c", "2026-12-14", "2/5")
        self.assertIsNone(cb.close_if_scored(self.repo, "book"))

    def test_dry_run_writes_nothing(self):
        self.entry("2026-12-14-b", "2026-12-14", "4/5")
        before = self.log.read_text()
        self.assertTrue(cb.close_if_scored(self.repo, "book", dry_run=True))
        self.assertEqual(self.log.read_text(), before)


if __name__ == "__main__":
    unittest.main()
