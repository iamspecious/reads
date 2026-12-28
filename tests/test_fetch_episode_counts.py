"""
Tests for scripts/fetch_episode_counts.py: reading the show's ID from its
AniList link, choosing which logs to ask about, and writing the
"episodes:" line. AniList is pretended, so nothing touches the network.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_episode_counts as fe  # noqa: E402


def log(repo, slug, head):
    (repo / "_logs" / f"{slug}.md").write_text("---\n" + head.strip() + "\n---\nA note.\n", encoding="utf-8")


def answer(*pairs):
    """An AniList answer, the way it comes back: [(id, episodes), ...]."""
    return {"data": {"Page": {"media": [{"id": i, "episodes": n} for i, n in pairs]}}}


class ReadingTests(unittest.TestCase):
    def test_id_from_link(self):
        self.assertEqual(fe.anilist_id("https://anilist.co/anime/158927"), 158927)
        self.assertEqual(fe.anilist_id("https://anilist.co/anime/158927/SPYxFAMILY-Season-2/"), 158927)
        self.assertIsNone(fe.anilist_id(""))
        self.assertIsNone(fe.anilist_id("https://anilist.co/manga/30002"))

    def test_shows_without_a_count_yet_are_left_out(self):
        # Still coming out: AniList says null, so nothing is kept and it's asked again next time.
        got = fe.ask_counts([1, 2, 3], ask=lambda body: answer((1, 12), (2, None), (3, 0)))
        self.assertEqual(got, {1: 12})

    def test_asks_in_batches_of_50(self):
        asked = []

        def ask(body):
            ids = json.loads(body)["variables"]["ids"]
            asked.append(len(ids))
            return answer(*[(i, 12) for i in ids])

        got = fe.ask_counts(list(range(1, 121)), ask)
        self.assertEqual(asked, [50, 50, 20])
        self.assertEqual(len(got), 120)


class WritingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, slug):
        return (self.repo / "_logs" / f"{slug}.md").read_text(encoding="utf-8")

    def test_a_full_run(self):
        log(self.repo, "spyxfamily-season-2", 'title: "Spyxfamily Season 2"\ntype: anime\nstatus: reading\n'
            'anilist: https://anilist.co/anime/158927\nposter: "/x.png"')
        # Written by hand (AniList splits this season in two), so it must never change.
        log(self.repo, "spyxfamily", 'title: "SpyXFamily"\ntype: anime\nanilist: https://anilist.co/anime/140960\nepisodes: 25')
        log(self.repo, "no-link", 'title: "Something"\ntype: show')
        log(self.repo, "dune", 'title: "Dune"\ntype: book')
        asked = []

        def ask(body):
            asked.append(json.loads(body)["variables"]["ids"])
            return answer((158927, 12), (140960, 12))

        fe.main(self.repo, ask)
        self.assertEqual(asked, [[158927]])  # only the one that needs it
        self.assertIn("anilist: https://anilist.co/anime/158927\nepisodes: 12\nposter:", self.read("spyxfamily-season-2"))
        self.assertIn("episodes: 25", self.read("spyxfamily"))
        self.assertNotIn("episodes:", self.read("no-link"))
        self.assertNotIn("episodes:", self.read("dune"))
        self.assertTrue(self.read("spyxfamily-season-2").endswith("---\nA note.\n"))

        # A second run asks nothing.
        asked.clear()
        fe.main(self.repo, ask)
        self.assertEqual(asked, [])

    def test_anilist_down_changes_nothing(self):
        log(self.repo, "sanda", 'title: "Sanda"\ntype: anime\nanilist: https://anilist.co/anime/1')

        def broken(body):
            raise OSError("no network")

        fe.main(self.repo, broken)
        self.assertNotIn("episodes:", self.read("sanda"))


if __name__ == "__main__":
    unittest.main()
