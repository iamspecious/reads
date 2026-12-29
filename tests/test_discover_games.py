"""
Tests for scripts/discover_games.py: reading Tech by Spec posts (wish list,
playing, played), moving a wish-list card along, and never touching Wild
Rift. Bluesky is swapped for a pretend feed, so nothing touches the network.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discover_games as dg  # noqa: E402


def post(rkey, text, created="2026-12-19T10:00:00Z"):
    return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": {"text": text, "createdAt": created}}}


class ReadTests(unittest.TestCase):
    def test_wish(self):
        r = dg.read_post("Wishlist: Hollow Knight: Silksong\nRelease: 12 March 2027")
        self.assertEqual((r["kind"], r["title"], r["release"]), ("wish", "Hollow Knight: Silksong", "2027-03-12"))
        self.assertEqual(dg.read_post("Wishlist: Hades III")["release"], None)
        self.assertEqual(dg.read_post("Wish list - Some Game\nTBA")["release"], "TBA")
        # The real first wish-list posts: platform with an aside, a month, thoughts below.
        kh = dg.read_post("Wishlist: Kingdom Hearts IV\nPS5 (unless I get a review code through @lorebyspec.bsky.social)\n"
                          "Release date: 2027\n\nI'm so ready")
        self.assertEqual((kh["platform"], kh["release"]), ("PS5", "2027"))
        dr = dg.read_post("Wishlist: Danganrompa 2x2\nPS5 (I want my trophies :))\nRelease Date: Jan 2027\n\nI love it")
        self.assertEqual((dr["platform"], dr["release"]), ("PS5", "2027-01"))

    def test_playing_and_played(self):
        p = dg.read_post("Clair Obscur: Expedition 33\nPS5\nRelease date: 2025\n\nFirst thoughts…")
        self.assertEqual((p["kind"], p["platform"], p["release"]), ("playing", "PS5", "2025"))
        d = dg.read_post("Hades\n4.5/5\nSwitch\nRelease: 2020\n\nLoved it")
        self.assertEqual((d["kind"], d["rating"], d["platform"]), ("played", "4.5", "Switch"))

    def test_tbd_where_the_score_goes(self):
        # Spec's real post, in the anime review shape: TBD means "no score yet".
        w = dg.read_post("The Witch's Bakery\nTBD\nNintendo Switch 2 \nRelease Date: 2026")
        self.assertEqual((w["kind"], w["title"], w["platform"], w["release"], w["rating"]),
                         ("playing", "The Witch's Bakery", "Nintendo Switch 2", "2026", None))
        # A release that's still to be announced, with or without the TBD score.
        self.assertEqual(dg.read_post("Some Game\nTBD\nPS5\nTBA")["platform"], "PS5")
        self.assertEqual(dg.read_post("Some Game\nTBD\nPS5\nTBA")["release"], "TBA")
        self.assertEqual(dg.read_post("Some Game\nPS5\nTBA")["platform"], "PS5")

    def test_chat_is_ignored(self):
        for text in ["Played some games tonight", "New patch is out\nIt's great", "I think 2025 was a great year\nfor games\nhonestly"]:
            self.assertIsNone(dg.read_post(text), text)


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_config.yml").write_text("timezone: Europe/Berlin\n")
        (self.repo / "_logs" / "league-of-legends-wild-rift.md").write_text(
            '---\ntitle: "League of Legends: Wild Rift"\ncreator: "Riot Games"\ntype: game\nstatus: reading\n'
            'started: 2026-11-01\nprogress: season\nseasons:\n  - season: 23\n---\n')
        self.feed = []
        self._x = dg.imp.xrpc
        dg.imp.xrpc = lambda method, **p: {"feed": list(reversed(self.feed))}  # Bluesky gives newest first

    def tearDown(self):
        dg.imp.xrpc = self._x
        self.tmp.cleanup()

    def log(self, slug):
        return (self.repo / "_logs" / f"{slug}.md").read_text()

    def test_wish_then_playing_moves_the_same_card(self):
        self.feed = [post("w1", "Wishlist: Hollow Knight: Silksong\nRelease: 12 March 2027", "2026-12-01T10:00:00Z")]
        dg.discover(self.repo, "techbyspec.bsky.social")
        text = self.log("hollow-knight-silksong")
        self.assertIn("status: planned", text)
        self.assertIn('release: "2027-03-12"', text)
        self.feed.append(post("p1", "Hollow Knight: Silksong\nSwitch 2\nRelease: 2027", "2027-03-13T10:00:00Z"))
        done = dg.discover(self.repo, "techbyspec.bsky.social")
        self.assertIn("from the wish list to Playing", done[0])
        text = self.log("hollow-knight-silksong")
        self.assertIn("status: reading", text)
        self.assertIn("bluesky_thread: https://bsky.app/profile/techbyspec.bsky.social/post/p1", text)
        self.assertEqual(text.count("bluesky_thread:"), 1)  # the wish-list one is replaced, not doubled
        self.assertEqual(len(list((self.repo / "_logs").glob("hollow*"))), 1)

    def test_played_review(self):
        self.feed = [post("h1", "Hades\n4.5/5\nSwitch\nRelease: 2020\n\nLoved it")]
        dg.discover(self.repo, "techbyspec.bsky.social")
        text = self.log("hades")
        for line in ["status: finished", "rating: 4.5", 'tags: ["Switch"]', "year: 2020"]:
            self.assertIn(line, text)

    def test_wild_rift_is_never_touched(self):
        before = self.log("league-of-legends-wild-rift")
        self.feed = [post("wr", "League of Legends: Wild Rift\nMobile\nRelease: 2020\n\nRanked tonight")]
        self.assertEqual(dg.discover(self.repo, "techbyspec.bsky.social"), [])
        self.assertEqual(self.log("league-of-legends-wild-rift"), before)
        self.assertEqual(len(list((self.repo / "_logs").glob("*.md"))), 1)

    def test_run_twice_adds_nothing(self):
        self.feed = [post("h1", "Hades\n4/5\nSwitch\nRelease: 2020")]
        dg.discover(self.repo, "techbyspec.bsky.social")
        self.assertEqual(dg.discover(self.repo, "techbyspec.bsky.social"), [])


if __name__ == "__main__":
    unittest.main()


class EitherWordTests(unittest.TestCase):
    def test_watchlist_works_for_games_too(self):
        for word in ("Wishlist", "Watchlist", "watch list", "Wish-list"):
            m = dg.WISH_RE.match(f"{word}: Hollow Knight Silksong")
            self.assertEqual(m.group("title"), "Hollow Knight Silksong", word)
