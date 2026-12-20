"""
Tests for scripts/sync_bluesky.py: which logs get synced, and that one
failing thread doesn't stop the others. The importer itself is swapped for
a pretend one, because its own tests already cover talking to Bluesky.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import sync_bluesky  # noqa: E402

THREAD = "https://bsky.app/profile/me.test/post/3abc"


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        logs = self.repo / "_logs"
        logs.mkdir()
        def log(slug, status, thread=None):
            extra = f"bluesky_thread: {thread}\n" if thread else ""
            (logs / f"{slug}.md").write_text(f"---\ntitle: T\nstatus: {status}\n{extra}---\n")
        log("reading-with-thread", "reading", THREAD)
        log("quoted-thread", "reading", f'"{THREAD}"')
        log("reading-no-thread", "reading")
        log("finished-with-thread", "finished", THREAD)
        # Finished 2 days before "today" in the test: still followed for a while.
        (logs / "just-finished.md").write_text(f"---\ntitle: T\nstatus: finished\nfinished: 2026-12-16\nbluesky_thread: {THREAD}\n---\n")
        self.calls = []
        self._real = sync_bluesky.import_bluesky.main
        sync_bluesky.import_bluesky.main = lambda argv: self.calls.append(argv)
        # The deleted-posts check has its own tests; here it would ask the
        # real Bluesky about these pretend posts.
        self._remove = sync_bluesky.remove_deleted_posts.remove_deleted_posts
        sync_bluesky.remove_deleted_posts.remove_deleted_posts = lambda repo, dry_run=False: []

    def tearDown(self):
        sync_bluesky.import_bluesky.main = self._real
        sync_bluesky.remove_deleted_posts.remove_deleted_posts = self._remove
        self.tmp.cleanup()

    def test_only_reading_logs_with_a_thread(self):
        from datetime import date
        found = sync_bluesky.logs_to_sync(self.repo, today=date(2026, 12, 18))
        self.assertEqual(found, [("just-finished", THREAD), ("quoted-thread", THREAD), ("reading-with-thread", THREAD)])
        # A week later, the finished one isn't followed any more.
        later = sync_bluesky.logs_to_sync(self.repo, today=date(2026, 12, 25))
        self.assertEqual(later, [("quoted-thread", THREAD), ("reading-with-thread", THREAD)])

    def test_one_failure_does_not_stop_the_rest(self):
        def flaky(argv):
            self.calls.append(argv)
            if argv[1] == "quoted-thread":
                raise SystemExit("Bluesky said no")
        sync_bluesky.import_bluesky.main = flaky
        code = sync_bluesky.main(["--repo", str(self.repo)])
        self.assertEqual(code, 1)
        self.assertEqual([c[1] for c in self.calls if c[1] != "just-finished"], ["quoted-thread", "reading-with-thread"])

    def test_dry_run_is_passed_on(self):
        sync_bluesky.main(["--repo", str(self.repo), "--dry-run"])
        self.assertTrue(all("--dry-run" in c for c in self.calls))


if __name__ == "__main__":
    unittest.main()
