"""
Tests for scripts/discover_shows.py: spotting a show review post (using the
real first posts from the films account), and starting its log. Bluesky and
AniList are swapped for pretend ones, so nothing touches the network.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discover_shows as ds  # noqa: E402
import title_match  # noqa: E402

ds.ANILIST_PAUSE = 0  # tests never talk to AniList, so no need to wait

S3 = "The Apothecary Diaries Season 3\nTBD \nCrunchyroll \n2026\n\nI’m having a similar issue with season three"
S2 = "The Apothecary Diaries Season 2\n3/5\nCrunchyroll\nRelease date:  2025\n\nI think I struggled with season two more"
S1 = "The Apothecary Diaries Season 1\n4/5 \nCrunchyroll \nRelease Year: 2023\n\nWe have a robust and assured protagonist"
COCKTAIL = "Love is like a cocktail 3/5 stars\nCrunchyroll \nRelease Date: 2017\n\nIt was sweet"


class ReadTests(unittest.TestCase):
    def test_real_posts(self):
        self.assertEqual(ds.read_review(S2), {"title": "The Apothecary Diaries Season 2", "rating": "3", "platform": "Crunchyroll", "year": "2025", "watched": True})
        self.assertEqual(ds.read_review(S1)["rating"], "4")
        self.assertEqual(ds.read_review(S1)["year"], "2023")
        s3 = ds.read_review(S3)
        self.assertIsNone(s3["rating"])
        self.assertFalse(s3["watched"])  # TBD: still watching
        lion = ds.read_review("March Comes In Like A Lion\nUndecided\nCrunchyroll\nRelease Date: 2016\n\nThis is probably")
        self.assertEqual((lion["title"], lion["rating"], lion["watched"], lion["year"]), ("March Comes In Like A Lion", None, True, "2016"))
        self.assertEqual((s3["title"], s3["year"]), ("The Apothecary Diaries Season 3", "2026"))
        c = ds.read_review(COCKTAIL)
        self.assertEqual((c["title"], c["rating"], c["platform"], c["year"]), ("Love is like a cocktail", "3", "Crunchyroll", "2017"))

    def test_watch_list_posts(self):
        # Spec's real posts: "Wishlist:" by habit, "Watchlist:" too. Both work.
        sanda = ds.read_review("Wishlist: Sanda\nAmazon Prime\nRelease Date: 2025\n\nWe can thank")
        self.assertEqual((sanda["title"], sanda["platform"], sanda["year"], sanda["planned"]), ("Sanda", "Amazon Prime", "2025", True))
        part2 = ds.read_review("Watchlist: The Apothecary Diaries Season 3 - Part 2\nCrunchyroll\nRelease Date: April 2027\n\nExcited")
        self.assertEqual((part2["title"], part2["release"], part2["rating"]), ("The Apothecary Diaries Season 3 - Part 2", "2027-04", None))
        self.assertTrue(ds.read_review("Watch list - Frieren\nCrunchyroll\n\nSoon")["planned"])

    def test_cour_is_part_and_remakes(self):
        self.assertTrue(title_match.same_title("The Apothecary Diaries Season 3 - Part 2", "The Apothecary Diaries Season 3 Cour 2"))
        self.assertFalse(title_match.same_title("Season 3 Part 2", "Season 3 Cour 1"))
        self.assertIn("Hunter x Hunter", ds.search_tries("HunterXHunter"))
        # Spec's "Spyxfamily Season 2", all one word with a small x.
        self.assertIn("Spy x family Season 2", ds.search_tries("Spyxfamily Season 2"))
        # A short word with an x isn't touched ("Max", "Boxer" stay whole).
        self.assertEqual(ds.search_tries("Mad Max Boxer"), ["Mad Max Boxer"])
        self.assertIn("The 100 Girlfriends Who Really Love You", ds.search_tries("The 100 Girlfriend's Who Really Love You!"))

    def test_ordinary_posts_are_ignored(self):
        for text in ["Watched a great film tonight!", "Season 2 was a 3/5 for me", "It came out in 2025 and I loved it",
                     "Hot take\nthis is a 3/5 but no year anywhere", ""]:
            self.assertIsNone(ds.read_review(text), text)


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_config.yml").write_text("timezone: Europe/Berlin\n")
        def post(rkey, text, created, reply=False):
            rec = {"text": text, "createdAt": created}
            if reply:
                rec["reply"] = {}
            return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": rec}}
        self.feed = [post("s3", S3, "2026-12-18T06:48:00Z"), post("s2", S2, "2026-12-18T06:23:00Z"),
                     post("chat", "Just a thought", "2026-12-18T06:00:00Z")]
        self._x, self._a, self._s = ds.imp.xrpc, ds.anilist_cover, ds.save_poster
        ds.imp.xrpc = lambda method, **p: {"feed": self.feed}
        ds.anilist_cover = lambda title, year: ("https://s4.anilist.co/cover.jpg", "https://anilist.co/anime/1", None, None)
        def fake_save(url, slug, repo):
            # Like the real one: writes the picture and returns its site path.
            p = repo / "assets/images/films" / f"{slug}.jpg"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
            return f"/assets/images/films/{slug}.jpg"
        ds.save_poster = fake_save

    def tearDown(self):
        ds.imp.xrpc, ds.anilist_cover, ds.save_poster = self._x, self._a, self._s
        self.tmp.cleanup()

    def test_starts_logs(self):
        done = ds.discover(self.repo, "filmbyspec.bsky.social")
        self.assertEqual(len(done), 2)
        s2 = (self.repo / "_logs" / "the-apothecary-diaries-season-2.md").read_text()
        for line in ['title: "The Apothecary Diaries Season 2"', "year: 2025", "type: anime", "status: finished",
                     "finished: 2026-12-18", "rating: 3", 'poster: "/assets/images/films/the-apothecary-diaries-season-2.jpg"',
                     'tags: ["Crunchyroll"]', "bluesky_thread: https://bsky.app/profile/filmbyspec.bsky.social/post/s2"]:
            self.assertIn(line, s2)
        s3 = (self.repo / "_logs" / "the-apothecary-diaries-season-3.md").read_text()
        self.assertIn("status: reading", s3)
        self.assertNotIn("rating:", s3)

    def test_watch_list_card_moves_when_reviewed(self):
        def post(rkey, text, created):
            return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": {"text": text, "createdAt": created}}}
        self.feed = [post("w", "Wishlist: Sanda\nAmazon Prime\nRelease Date: 2025\n\nWe can thank", "2026-12-18T06:00:00Z")]
        ds.discover(self.repo, "animebyspec.bsky.social")
        log = (self.repo / "_logs" / "sanda.md").read_text()
        self.assertIn("status: planned", log)
        self.assertIn('release: "2025"', log)
        self.assertEqual(ds.discover(self.repo, "animebyspec.bsky.social"), [])  # the same post again adds nothing
        self.feed.insert(0, post("r", "Sanda\n4/5\nAmazon Prime\nRelease Date: 2025\n\nLoved it", "2026-12-25T06:00:00Z"))
        ds.discover(self.repo, "animebyspec.bsky.social")
        self.assertEqual(sorted(p.name for p in (self.repo / "_logs").iterdir()), ["sanda.md"])  # same card, no copy
        log = (self.repo / "_logs" / "sanda.md").read_text()
        for line in ["status: finished", "rating: 4", "finished: 2026-12-25", "post/r"]:
            self.assertIn(line, log)

    def test_review_with_no_year_moves_a_watch_list_card(self):
        # Spec's real SpyXFamily post: "Release Date: " with the year left off.
        def post(rkey, text, created):
            return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": {"text": text, "createdAt": created}}}
        (self.repo / "_logs" / "spyxfamily.md").write_text(
            '---\ntitle: "SpyXFamily"\nyear: 2022\ntype: anime\nstatus: planned\nstarted:\nfinished:\nrelease: "2022"\n'
            'tags: ["Crunchyroll"]\nbluesky_thread: https://bsky.app/profile/animebyspec.bsky.social/post/w\n---\n')
        self.feed = [post("tbd", "SpyXFamily\nTBD\nCrunchyroll \nRelease Date: \n\nI'm excited", "2026-12-22T08:35:00Z"),
                     post("other", "Frieren\nTBD\nCrunchyroll\n\nNot on the watch list", "2026-12-22T08:00:00Z")]
        done = ds.discover(self.repo, "animebyspec.bsky.social")
        self.assertEqual(done, ["Moved 'SpyXFamily' from the watch list to Watching"])
        log = (self.repo / "_logs" / "spyxfamily.md").read_text()
        for line in ["year: 2022", "status: reading", "started: 2026-12-22", "post/tbd"]:
            self.assertIn(line, log)
        # With no year and no card, nothing new is started.
        self.assertEqual(sorted(p.name for p in (self.repo / "_logs").iterdir()), ["spyxfamily.md"])
        # The next sync: the old watch-list post is now only an entry on the
        # site. It must not make a second card.
        (self.repo / "_entries").mkdir(exist_ok=True)
        (self.repo / "_entries" / "2026-12-21-071105-w.txt").write_text(
            "---\nlog: spyxfamily\nsource_url: https://bsky.app/profile/animebyspec.bsky.social/post/w\n---\nWatchlist post\n")
        self.feed = [post("w", "Watchlist: SpyXFamily\nCrunchyroll\nRelease Date: 2022\n\nSoon", "2026-12-21T07:11:00Z")]
        done = ds.discover(self.repo, "animebyspec.bsky.social")
        self.assertFalse([d for d in done if d.startswith("Started")], done)
        self.assertEqual(sorted(p.name for p in (self.repo / "_logs").iterdir()), ["spyxfamily.md"])

    def test_watch_list_on_films_account_is_a_film(self):
        def post(rkey, text, created):
            return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": {"text": text, "createdAt": created}}}
        self.feed = [post("v", "Watchlist: Violent Night 2\nOnline (tbd)\nRelease Date: December 2026\n\nCan't wait",
                          "2026-12-20T09:00:00Z")]
        done = ds.discover(self.repo, "filmbyspec.bsky.social", films_account=True)
        self.assertEqual(done, ["Added film 'Violent Night 2' to the watch list"])
        log = (self.repo / "_logs" / "violent-night-2-2026.md").read_text()
        for line in ["type: film", "status: planned", 'release: "2026-12"', 'tags: ["Online"]', "post/v"]:
            self.assertIn(line, log)
        self.assertEqual(ds.discover(self.repo, "filmbyspec.bsky.social", films_account=True), [])
        # The same post on the anime account is still an anime card.
        self.feed = [post("a", "Watchlist: Sanda\nAmazon Prime\nRelease Date: 2025", "2026-12-20T09:00:00Z")]
        ds.discover(self.repo, "animebyspec.bsky.social")
        self.assertIn("type: anime", (self.repo / "_logs" / "sanda.md").read_text())

    def test_review_on_films_account_is_a_film(self):
        def post(rkey, text, created):
            return {"post": {"uri": f"at://did:plc:x/app.bsky.feed.post/{rkey}", "record": {"text": text, "createdAt": created}}}
        self.feed = [post("jw", "John Wick chapter 2 \nTBD\nAmazon Prime \nRelease Date 2017", "2026-12-29T22:26:00Z")]
        done = ds.discover(self.repo, "filmbyspec.bsky.social", films_account=True)
        self.assertEqual(done, ["Started film 'John Wick chapter 2' (2017), watching"])
        log = (self.repo / "_logs" / "john-wick-chapter-2-2017.md").read_text()
        for line in ["type: film", "status: reading", "started: 2026-12-29", "post/jw"]:
            self.assertIn(line, log)
        self.assertNotIn("anilist", log)
        self.assertEqual(ds.discover(self.repo, "filmbyspec.bsky.social", films_account=True), [])

    def test_missing_poster_is_fetched_again(self):
        real_save = ds.save_poster
        ds.save_poster = lambda url, slug, repo: f"/assets/images/films/{slug}.jpg"  # "forgets" to write the file
        ds.discover(self.repo, "filmbyspec.bsky.social")
        saved = []
        def counting_save(url, slug, repo):
            saved.append(slug)
            return real_save(url, slug, repo)
        ds.save_poster = counting_save
        done = ds.discover(self.repo, "filmbyspec.bsky.social")
        self.assertEqual(sorted(saved), ["the-apothecary-diaries-season-2", "the-apothecary-diaries-season-3"])
        self.assertEqual(len(done), 2)
        self.assertEqual(ds.discover(self.repo, "filmbyspec.bsky.social"), [])  # nothing left to repair

    def test_wrong_year_is_corrected(self):
        # The real Attack on Titan post said 2019; the show is from 2013.
        self.feed = [{"post": {"uri": "at://did:plc:x/app.bsky.feed.post/aot", "record": {
            "text": "Attack on Titan\n2.5/5\nCrunchyroll\nRelease: 2019\n\nThoughts", "createdAt": "2026-12-18T08:00:00Z"}}}]
        ds.anilist_cover = lambda title, year: ("https://s4.anilist.co/aot.jpg", "https://anilist.co/anime/16498", "2013", None)
        ds.discover(self.repo, "filmbyspec.bsky.social")
        log = (self.repo / "_logs" / "attack-on-titan.md").read_text()
        self.assertIn("year: 2013", log)
        self.assertIn("rating: 2.5", log)

    def test_show_that_came_in_wrong_is_fixed(self):
        # As if Attack on Titan came in before the exact-title rule: 2019, Season 3 Part 2's art.
        (self.repo / "_logs" / "attack-on-titan.md").write_text(
            '---\ntitle: "Attack on Titan"\nyear: 2019\ntype: show\nstatus: finished\nstarted:\nfinished: 2026-12-18\nrating: 2.5\n'
            'poster: "/assets/images/films/attack-on-titan.jpg"\nanilist: https://anilist.co/anime/104578\ntags: []\n---\n')
        ds.anilist_cover = lambda title, year: ("https://s4.anilist.co/aot.jpg", "https://anilist.co/anime/16498", "2013", None)
        from datetime import date
        done = ds.fix_recent_matches(self.repo, today=date(2026, 12, 19))
        self.assertEqual(len(done), 1)
        log = (self.repo / "_logs" / "attack-on-titan.md").read_text()
        self.assertIn("year: 2013", log)
        self.assertIn("anilist: https://anilist.co/anime/16498", log)
        self.assertTrue((self.repo / "assets/images/films/attack-on-titan.jpg").exists())
        self.assertEqual(ds.fix_recent_matches(self.repo, today=date(2026, 12, 19)), [])  # nothing more to fix
        self.assertEqual(ds.fix_recent_matches(self.repo, today=date(2027, 1, 30)), [])   # too old to re-check

    def test_near_titles(self):
        self.assertTrue(title_match.close_title("Tokikawa: Over the moon for you", "TONIKAWA: Over The Moon For You"))
        self.assertFalse(title_match.close_title("The Apothecary Diaries Season 2", "The Apothecary Diaries Season 3"))  # numbers differ
        self.assertFalse(title_match.close_title("Summer Pockets", "Summer Pockets REFLECTION BLUE"))

    def test_search_tries(self):
        self.assertEqual(ds.search_tries("Sword Art Online: Season 4"), ["Sword Art Online: Season 4", "Sword Art Online"])
        self.assertEqual(ds.search_tries("Tokikawa: Over the moon for you"),
                         ["Tokikawa: Over the moon for you", "Over the moon for you", "Tokikawa"])
        self.assertEqual(ds.plain_name("The Apothecary Diaries Season 3 Part 1"), "The Apothecary Diaries Season 3")

    def test_waits_and_retries_when_anilist_is_busy(self):
        import io, json as _json, urllib.error
        calls = []
        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def fake_urlopen(req, timeout=30):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(ds.ANILIST, 429, "Too Many Requests", {"Retry-After": "0"}, None)
            return Resp(_json.dumps({"data": {"Page": {"media": []}}}).encode())
        real, pause = ds.urllib.request.urlopen, ds.ANILIST_PAUSE
        ds.urllib.request.urlopen, ds.ANILIST_PAUSE = fake_urlopen, 0
        try:
            self.assertEqual(ds.ask_anilist(b"{}"), {"data": {"Page": {"media": []}}})
            self.assertEqual(len(calls), 2)  # busy once, then answered
        finally:
            ds.urllib.request.urlopen, ds.ANILIST_PAUSE = real, pause

    def test_series_beats_a_special_with_nearly_the_same_name(self):
        import json as _json
        def show(id_, year, fmt, english, romaji):
            return {"seasonYear": year, "format": fmt, "siteUrl": f"https://anilist.co/anime/{id_}",
                    "title": {"english": english, "romaji": romaji},
                    "coverImage": {"extraLarge": f"https://s4.anilist.co/{id_}.jpg"}}
        ova = show(21691, 2016, "OVA", "Food Wars! Shokugeki no Soma OVA", "Shokugeki no Souma OVA")
        tv = show(20923, 2015, "TV", "Food Wars!", "Shokugeki no Souma")
        answers = {"Food Wars!: Shokugeki no Soma": [ova], "Food Wars: Shokugeki no Soma": [ova],
                   "Shokugeki no Soma": [ova], "Food Wars!": [tv, ova]}
        real = ds.ask_anilist
        ds.ask_anilist = lambda body: {"data": {"Page": {"media": answers.get(_json.loads(body)["variables"]["s"], [])}}}
        try:
            # The real Food Wars mix-up: the one-off OVA is 90% alike, but the
            # series from Spec's year wins, and Spec's own title is kept.
            self.assertEqual(self._a("Food Wars!: Shokugeki no Soma", "2015"),
                             ("https://s4.anilist.co/20923.jpg", "https://anilist.co/anime/20923", None, None))
            # With no series anywhere, the near-miss special is still used.
            answers["Food Wars!"] = [ova]
            self.assertEqual(self._a("Food Wars!: Shokugeki no Soma", "2015")[1], "https://anilist.co/anime/21691")
            # "(TV)" on AniList's name is ignored, like a year in brackets.
            answers.clear()
            answers["Jojo's Bizarre Adventure"] = [
                show(666, 1993, "OVA", "JoJo's Bizarre Adventure", "JoJo no Kimyou na Bouken"),
                show(14719, 2012, "TV", "JoJo's Bizarre Adventure (TV)", "JoJo no Kimyou na Bouken (TV)")]
            self.assertEqual(self._a("Jojo's Bizarre Adventure", "2012")[1:3], ("https://anilist.co/anime/14719", "2012"))
        finally:
            ds.ask_anilist = real

    def test_wider_search_needs_a_name_match(self):
        import json as _json
        answers = {
            "You’re lie in April": [],
            "lie in April": [{"seasonYear": 2014, "format": "TV", "siteUrl": "https://anilist.co/anime/20665",
                              "title": {"english": "Your lie in April", "romaji": "Shigatsu wa Kimi no Uso"},
                              "coverImage": {"extraLarge": "https://s4.anilist.co/lie.jpg"}}],
            "You’re lie in": [],
        }
        # self._a is the real lookup (setUp swaps ds.anilist_cover for a pretend one).
        real = ds.ask_anilist
        ds.ask_anilist = lambda body: {"data": {"Page": {"media": answers.get(_json.loads(body)["variables"]["s"], [])}}}
        try:
            self.assertEqual(self._a("You’re lie in April", "2014"),
                             ("https://s4.anilist.co/lie.jpg", "https://anilist.co/anime/20665", "2014", "Your lie in April"))
            # A typo in the MIDDLE: only "Your in April" (the middle word left out) finds it.
            show = answers["lie in April"]
            answers.clear()
            answers["Your in April"] = show
            self.assertEqual(self._a("Your lei in April", "2014")[3], "Your lie in April")
            answers["lie in April"] = show
            # A wider search that finds a different show is NOT accepted.
            answers["lie in April"][0]["title"] = {"english": "April Showers", "romaji": "Shigatsu"}
            self.assertEqual(self._a("You’re lie in April", "2014"), (None, None, None, None))
        finally:
            ds.ask_anilist = real

    def test_parts_never_mix(self):
        def m(title, fmt="TV"):
            return {"title": {"english": title}, "format": fmt}
        self.assertTrue(ds.same_season("The Apothecary Diaries Season 3 - Part 2", m("The Apothecary Diaries Season 3 Cour 2")))
        self.assertFalse(ds.same_season("The Apothecary Diaries Season 3 - Part 2", m("The Apothecary Diaries Season 3")))
        self.assertFalse(ds.same_season("The Apothecary Diaries Season 3", m("The Apothecary Diaries Season 3 Cour 2")))

    def test_seasons_never_mix(self):
        s1 = {"title": {"english": "The 100 Girlfriends Who Really, Really, Really, Really, REALLY Love You"}}
        s2 = {"title": {"english": "The 100 Girlfriends Who Really, Really, Really, Really, REALLY Love You Season 2"}}
        t2 = "The 100 Girlfriends Who Really, Really, Really, Love You! - Season 2"
        self.assertFalse(ds.same_season(t2, s1))
        self.assertTrue(ds.same_season(t2, s2))
        self.assertTrue(ds.same_season("Attack on Titan", s1))
        self.assertTrue(ds.show_slug(t2).endswith("season-2"))
        self.assertNotEqual(ds.show_slug(t2), ds.show_slug(t2.replace("Season 2", "Season 1")))

    def test_title_matching(self):
        self.assertTrue(title_match.same_title("Kaguya-sama: Love Is War", "Kaguya-sama: Love is War"))
        self.assertTrue(title_match.same_title("love is like a cocktail", "Love is Like a Cocktail"))
        self.assertFalse(title_match.same_title("Attack on Titan", "Attack on Titan Season 3"))

    def test_run_twice_adds_nothing(self):
        ds.discover(self.repo, "filmbyspec.bsky.social")
        self.assertEqual(ds.discover(self.repo, "filmbyspec.bsky.social"), [])


if __name__ == "__main__":
    unittest.main()
