"""
Tests for scripts/remove_deleted_posts.py. Bluesky is pretended (no network):
the fake answer lists only the posts that are "still there".
"""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import remove_deleted_posts as rdp  # noqa: E402

TODAY = date(2026, 12, 20)


def entry(repo, name, post_id, log, day="2026-12-18", handle="animebyspec.bsky.social"):
    (repo / "_entries" / name).write_text(
        f"---\nlog: {log}\ndate: {day}T09:00:00+13:00\n"
        f"source_url: https://bsky.app/profile/{handle}/post/{post_id}\n---\nWords\n", encoding="utf-8")


def log(repo, slug, post_id, poster=""):
    lines = ["---", f"title: {slug}", "type: anime", f"bluesky_thread: https://bsky.app/profile/animebyspec.bsky.social/post/{post_id}"]
    if poster:
        lines.append(f'poster: "{poster}"')
    (repo / "_logs" / f"{slug}.md").write_text("\n".join(lines + ["---", ""]), encoding="utf-8")


class RemoveDeletedPostsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for folder in ("_logs", "_entries", "assets/images/entries", "assets/images/films"):
            (self.repo / folder).mkdir(parents=True)
        self.still_there = set()
        self.asked = []
        self._did, self._get = rdp.imp.resolve_did, rdp.imp.http_get
        rdp.imp.resolve_did = lambda handle: "did:plc:test"

        def fake_get(url):
            self.asked.append(url)
            return {"posts": [{"uri": f"at://did:plc:test/app.bsky.feed.post/{pid}"} for pid in self.still_there if pid in url]}
        rdp.imp.http_get = fake_get

    def tearDown(self):
        rdp.imp.resolve_did, rdp.imp.http_get = self._did, self._get
        self.tmp.cleanup()

    def test_deleted_review_and_its_log_go(self):
        # The real mix-up: a review posted by mistake, then deleted.
        log(self.repo, "sac", "wrong", poster="/assets/images/films/sac.jpg")
        (self.repo / "assets/images/films/sac.jpg").write_bytes(b"x")
        entry(self.repo, "2026-12-20-093442-wrong.txt", "wrong", "sac")
        (self.repo / "assets/images/entries/wrong-1.jpg").write_bytes(b"x")
        log(self.repo, "frieren", "keep")
        entry(self.repo, "2026-12-19-100000-keep.txt", "keep", "frieren")
        self.still_there = {"keep"}
        done = rdp.remove_deleted_posts(self.repo, today=TODAY)
        self.assertEqual(len(done), 2)
        self.assertEqual(sorted(p.name for p in (self.repo / "_logs").iterdir()), ["frieren.md"])
        self.assertEqual([p.name for p in (self.repo / "_entries").iterdir()], ["2026-12-19-100000-keep.txt"])
        self.assertFalse((self.repo / "assets/images/entries/wrong-1.jpg").exists())
        self.assertFalse((self.repo / "assets/images/films/sac.jpg").exists())

    def test_log_with_other_posts_stays(self):
        # Only the first post of a thread was deleted: the rest are still Spec's posts.
        log(self.repo, "book", "first")
        entry(self.repo, "2026-12-18-090000-first.txt", "first", "book")
        entry(self.repo, "2026-12-18-100000-second.txt", "second", "book")
        self.still_there = {"second"}
        done = rdp.remove_deleted_posts(self.repo, today=TODAY)
        self.assertTrue((self.repo / "_logs/book.md").exists())
        self.assertFalse((self.repo / "_entries/2026-12-18-090000-first.txt").exists())
        self.assertTrue(any(line.startswith("Kept book.md") for line in done))

    def test_dry_run_changes_nothing(self):
        log(self.repo, "sac", "wrong")
        entry(self.repo, "2026-12-20-093442-wrong.txt", "wrong", "sac")
        done = rdp.remove_deleted_posts(self.repo, today=TODAY, dry_run=True)
        self.assertEqual(len(done), 2)  # it says the log would go too
        self.assertTrue((self.repo / "_logs/sac.md").exists())
        self.assertTrue((self.repo / "_entries/2026-12-20-093442-wrong.txt").exists())

    def test_bluesky_having_a_bad_moment_removes_nothing(self):
        for n in range(4):
            entry(self.repo, f"2026-12-18-09000{n}-p{n}.txt", f"p{n}", "book")
        self.still_there = set()  # every post "missing" at once
        done = rdp.remove_deleted_posts(self.repo, today=TODAY)
        self.assertEqual(len(list((self.repo / "_entries").iterdir())), 4)
        self.assertTrue(done[0].startswith("Skipped animebyspec.bsky.social"))

    def test_old_and_non_bluesky_entries_are_not_checked(self):
        entry(self.repo, "2026-10-01-090000-old.txt", "old", "book", day="2026-10-01")
        (self.repo / "_entries/2026-12-18-090000-film.txt").write_text(
            "---\nlog: film\ndate: 2026-12-18\nletterboxd_id: letterboxd-review-1\n---\nWords\n", encoding="utf-8")
        self.assertEqual(rdp.remove_deleted_posts(self.repo, today=TODAY), [])
        self.assertEqual(self.asked, [])  # nothing to ask Bluesky about
        self.assertEqual(len(list((self.repo / "_entries").iterdir())), 2)

    def test_asks_in_batches_of_25(self):
        for n in range(30):
            entry(self.repo, f"2026-12-18-0900{n:02d}-p{n}.txt", f"p{n}x", "book")
        self.still_there = {f"p{n}x" for n in range(30)}
        rdp.remove_deleted_posts(self.repo, today=TODAY)
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(len(list((self.repo / "_entries").iterdir())), 30)


if __name__ == "__main__":
    unittest.main()
