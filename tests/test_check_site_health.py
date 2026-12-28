"""
Tests for scripts/check_site_health.py. The site and GitHub are pretended
(no network): a fake site is a dictionary of address -> page, and job runs
are written out the way GitHub's API lists them.
"""

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import check_site_health as health  # noqa: E402

SITE = "https://example.github.io/reads/"
NOW = datetime(2026, 12, 28, 6, 41, tzinfo=timezone.utc)


def run(conclusion, when="2026-12-28T06:00:00Z", status="completed"):
    return {"status": status, "conclusion": conclusion, "created_at": when,
            "html_url": f"https://github.com/runs/{conclusion}-{when}"}


class LinksInPageTests(unittest.TestCase):
    def test_keeps_only_this_sites_addresses_without_extras(self):
        html = """
          <a href="logs/dune/#entry-3">Dune</a>
          <a href="/reads/games/">Games</a>
          <link rel="stylesheet" href="/reads/assets/css/reads.css?v=123">
          <img src="/reads/assets/images/covers/dune.jpg">
          <video poster="/reads/assets/images/entries/a.jpg"><source src="/reads/assets/images/entries/a.mp4"></video>
          <a href="https://bsky.app/profile/someone">Bluesky</a>
          <a href="/portfolio/">Another site on the same address</a>
          <a href="mailto:someone@example.com">Mail</a>
        """
        self.assertEqual(health.links_in_page(html, SITE, SITE), {
            SITE + "logs/dune/",
            SITE + "games/",
            SITE + "assets/css/reads.css",
            SITE + "assets/images/covers/dune.jpg",
            SITE + "assets/images/entries/a.jpg",
            SITE + "assets/images/entries/a.mp4",
        })

    def test_pages_and_files(self):
        self.assertTrue(health.is_page(SITE + "logs/dune/"))
        self.assertTrue(health.is_page(SITE + "404.html"))
        self.assertFalse(health.is_page(SITE + "assets/images/covers/dune.jpg"))


class LiveSiteTests(unittest.TestCase):
    def test_finds_a_missing_picture_and_the_page_that_uses_it(self):
        fake_site = {
            SITE: '<a href="logs/dune/">Dune</a><img src="assets/logo.jpg">',
            SITE + "logs/dune/": '<a href="../../">Home</a><img src="/reads/assets/covers/dune.jpg">',
            SITE + "assets/logo.jpg": "",
        }
        asked = []

        def fetcher(url, read_body):
            asked.append(url)
            if url not in fake_site:
                return 404, ""
            return 200, fake_site[url] if read_body else ""

        broken, pages, files = health.check_live_site(SITE, fetcher)
        self.assertEqual(broken, [(SITE + "assets/covers/dune.jpg", 404, SITE + "logs/dune/")])
        self.assertEqual((pages, files), (2, 2))
        # Every address is asked for once, even though the home page is linked twice.
        self.assertEqual(len(asked), len(set(asked)))


class JobTests(unittest.TestCase):
    def test_a_job_that_works_is_fine(self):
        self.assertEqual(health.job_problems("Sync", "active", [run("success")], True, NOW), [])

    def test_cancelled_runs_are_looked_past(self):
        runs = [run("cancelled"), run("failure", "2026-12-28T05:30:00Z")]
        problems = health.job_problems("Sync Bluesky threads", "active", runs, True, NOW)
        self.assertEqual(len(problems), 1)
        self.assertIn("last run, on 28 Dec, failed", problems[0])
        self.assertIn("failure-2026-12-28T05:30:00Z", problems[0])

    def test_a_run_still_going_is_not_a_failure(self):
        runs = [run(None, status="in_progress"), run("success", "2026-12-28T05:30:00Z")]
        self.assertEqual(health.job_problems("Sync", "active", runs, True, NOW), [])

    def test_a_timer_that_stopped(self):
        problems = health.job_problems("Rebuild the site daily", "active",
                                       [run("success", "2026-12-24T23:05:00Z")], True, NOW)
        self.assertEqual(problems, ["*Rebuild the site daily* is meant to run by itself "
                                    "but hasn't run since 24 Dec."])

    def test_a_job_without_a_timer_can_be_old(self):
        # The picture fetching only runs when a log changes, so a quiet week is fine.
        self.assertEqual(health.job_problems("Fetch covers", "active",
                                             [run("success", "2026-12-01T10:00:00Z")], False, NOW), [])

    def test_switched_off_by_github(self):
        problems = health.job_problems("Sync Letterboxd", "disabled_inactivity", [], True, NOW)
        self.assertIn("no activity for 60 days", problems[0])


class ReportTests(unittest.TestCase):
    def test_nothing_wrong_means_an_empty_report(self):
        self.assertEqual(health.build_report([], 342, 386, [], SITE), "")

    def test_report_lists_everything(self):
        report = health.build_report([(SITE + "assets/covers/dune.jpg", 404, SITE + "logs/dune/")],
                                     342, 386, ["*Sync*: its last run failed."], SITE)
        self.assertIn("found 2 problems", report)
        self.assertIn("`/reads/assets/covers/dune.jpg` (404 not found), used on /reads/logs/dune/", report)
        self.assertIn("- *Sync*: its last run failed.", report)
        self.assertIn("Checked 342 pages and 386 files", report)


if __name__ == "__main__":
    unittest.main()
