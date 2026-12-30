"""
Tests for scripts/sync_letterboxd.py, with a pretend feed shaped exactly like
Spec's real Letterboxd feed, so nothing here touches the network.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import sync_letterboxd as lb  # noqa: E402

ITEM = """<item><title>{title}</title><link>https://letterboxd.com/filmsbyspec/film/{slug}/</link>
<guid isPermaLink="false">{guid}</guid><pubDate>{pub}</pubDate>
<letterboxd:watchedDate>{watched}</letterboxd:watchedDate><letterboxd:rewatch>{rewatch}</letterboxd:rewatch>
<letterboxd:filmTitle>{title}</letterboxd:filmTitle><letterboxd:filmYear>{year}</letterboxd:filmYear>
{rating}<description><![CDATA[ <p><img src="https://a.ltrbxd.com/resized/film-poster/{slug}.jpg?v=1"/></p> {body} ]]></description>
<tmdb:movieId>{tmdb}</tmdb:movieId><dc:creator>Someone's Full Name</dc:creator></item>"""


def feed(*items):
    return ('<?xml version="1.0"?><rss xmlns:letterboxd="https://letterboxd.com" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:tmdb="https://themoviedb.org">'
            "<channel>" + "".join(items) + "</channel></rss>").encode()


def item(title="Project Hail Mary", year="2026", guid="letterboxd-review-1", pub="Thu, 17 Dec 2026 23:14:46 +1300",
         watched="2026-03-19", rewatch="No", rating="4.0", body="<p>I&#039;m glad they kept it true to the books.</p>",
         tmdb="687163"):
    # tmdb: each real film has its own number, so a test with two different
    # films gives them different ones (the sync finds a film by it).
    slug = title.lower().replace(" ", "-")
    r = f"<letterboxd:memberRating>{rating}</letterboxd:memberRating>" if rating else ""
    return ITEM.format(title=title, slug=slug, guid=guid, pub=pub, watched=watched, rewatch=rewatch, year=year, rating=r, body=body,
                       tmdb=tmdb)


class LetterboxdTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_entries").mkdir()
        (self.repo / "_config.yml").write_text("timezone: Europe/Berlin\nletterboxd: filmsbyspec\n")
        self._get = lb.get
        lb.get = lambda url: (b"\xff\xd8fakejpeg", "image/jpeg")

    def tearDown(self):
        lb.get = self._get
        self.tmp.cleanup()

    def test_review_becomes_log_and_entry(self):
        done = lb.sync(self.repo, "filmsbyspec", feed(item()))
        self.assertEqual(len(done), 1)
        log = (self.repo / "_logs" / "project-hail-mary-2026.md").read_text()
        for line in ['title: "Project Hail Mary"', "year: 2026", "type: film", "status: finished",
                     "finished: 2026-03-19", "rating: 4\n", 'poster: "/assets/images/films/project-hail-mary-2026.jpg"',
                     "letterboxd: https://letterboxd.com/filmsbyspec/film/project-hail-mary/"]:
            self.assertIn(line, log)
        self.assertNotIn("Full Name", log)  # the account's real name never goes on the site
        [entry] = list((self.repo / "_entries").glob("*.txt"))
        text = entry.read_text()
        self.assertTrue(entry.name.startswith("2026-12-17-111446-project-hail-mary-2026"))  # NZ time moved to Berlin
        self.assertIn("letterboxd_id: letterboxd-review-1", text)
        self.assertIn("watched: 2026-03-19", text)
        self.assertTrue(text.endswith("---\nI'm glad they kept it true to the books.\n"))
        self.assertTrue((self.repo / "assets/images/films/project-hail-mary-2026.jpg").exists())

    def test_tmdb_number_is_kept(self):
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        log = self.repo / "_logs" / "project-hail-mary-2026.md"
        self.assertIn("tmdb: 687163", log.read_text())
        # A film logged before "tmdb:" existed gets it on the next sync, once.
        log.write_text(log.read_text().replace("tmdb: 687163\n", ""))
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        self.assertEqual(log.read_text().count("tmdb: 687163"), 1)

    def test_safe_to_run_twice(self):
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        self.assertEqual(lb.sync(self.repo, "filmsbyspec", feed(item())), [])
        self.assertEqual(len(list((self.repo / "_entries").glob("*.txt"))), 1)

    def test_rewatch_adds_entry_and_updates_log(self):
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        lb.sync(self.repo, "filmsbyspec", feed(item(guid="letterboxd-review-2", pub="Fri, 18 Dec 2026 20:00:00 +1300",
                                                    watched="2026-12-18", rewatch="Yes", rating="4.5", body="<p>Even better.</p>")))
        log = (self.repo / "_logs" / "project-hail-mary-2026.md").read_text()
        self.assertIn("finished: 2026-12-18\nrating: 4.5", log)
        self.assertEqual(log.count("finished:"), 1)
        texts = sorted(p.read_text() for p in (self.repo / "_entries").glob("*.txt"))
        self.assertTrue(any('chapter: "Rewatch"' in t for t in texts))

    def test_no_review_spoilers_and_lists(self):
        lb.sync(self.repo, "filmsbyspec", feed(
            item(title="Quiet One", guid="letterboxd-watch-3", rating="", body="<p>Watched on Sunday March 19, 2026.</p>", tmdb="3"),
            item(title="Twisty", guid="letterboxd-review-4", body="<p><em>This review may contain spoilers.</em></p> <p>Wow.</p>", tmdb="4"),
            item(title="My List", guid="letterboxd-list-5", tmdb="5"),
        ))
        quiet = next((self.repo / "_entries").glob("*quiet-one*")).read_text()
        self.assertTrue(quiet.endswith("---\n"))  # Letterboxd's "Watched on" text isn't Spec's, so it's left out
        self.assertNotIn("rating:", (self.repo / "_logs" / "quiet-one-2026.md").read_text())
        twisty = next((self.repo / "_entries").glob("*twisty*")).read_text()
        self.assertIn("spoilers: true", twisty)
        self.assertTrue(twisty.endswith("---\nWow.\n"))
        self.assertFalse(list((self.repo / "_logs").glob("my-list*")))

    def test_never_shares_a_book_log(self):
        (self.repo / "_logs" / "project-hail-mary-2026.md").write_text("---\ntitle: Project Hail Mary\ntype: book\n---\n")
        lb.sync(self.repo, "filmsbyspec", feed(item()))
        self.assertTrue((self.repo / "_logs" / "project-hail-mary-2026-film.md").exists())

    def test_watch_list_card_moves_to_watched(self):
        # A "Watchlist:" post on the films account made a card first.
        film = {"title": "Violent Night", "year": "2022", "release": "2022", "platform": "Amazon Prime"}
        line = lb.start_watchlist_film(self.repo, film, "https://bsky.app/profile/filmbyspec.bsky.social/post/w")
        self.assertEqual(line, "Added film 'Violent Night' to the watch list")
        card = self.repo / "_logs" / "violent-night-2022.md"
        for text in ["type: film", "status: planned", 'release: "2022"', 'tags: ["Amazon Prime"]', "post/w"]:
            self.assertIn(text, card.read_text())
        self.assertIsNone(lb.start_watchlist_film(self.repo, film, "x"))  # never twice
        # Then Spec watches it and logs it on Letterboxd: the same card moves.
        done = lb.sync(self.repo, "filmsbyspec", feed(item(title="Violent Night", year="2022")))
        self.assertTrue(done[0].startswith("Watched (from the watch list): Violent Night (2022)"))
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["violent-night-2022.md"])
        log = card.read_text()
        for text in ["status: finished", "finished: 2026-03-19", "rating: 4", "letterboxd: https://letterboxd.com/",
                     "tmdb: 687163", "poster:"]:
            self.assertIn(text, log)
        self.assertNotIn("status: planned", log)

    def test_watch_list_card_found_despite_a_typo_or_a_year_out(self):
        lb.start_watchlist_film(self.repo, {"title": "Avengers: Domsday", "year": "2026", "release": "2026-12"}, "x")
        lb.sync(self.repo, "filmsbyspec", feed(item(title="Avengers: Doomsday", year="2027")))
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["avengers-domsday-2026.md"])

    def test_film_watched_on_bluesky_then_logged_on_letterboxd(self):
        # Spec's real post on the films account: "John Wick chapter 2 / TBD /
        # Amazon Prime / Release Date 2017", then thoughts as replies.
        film = {"title": "John Wick chapter 2", "year": "2017", "platform": "Amazon Prime", "rating": None, "watched": False}
        thread = "https://bsky.app/profile/filmbyspec.bsky.social/post/jw"
        line = lb.start_watching_film(self.repo, film, "2026-12-29", thread)
        self.assertEqual(line, "Started film 'John Wick chapter 2' (2017), watching")
        log = self.repo / "_logs" / "john-wick-chapter-2-2017.md"
        for text in ["type: film", "status: reading", "started: 2026-12-29", "finished:\n", 'tags: ["Amazon Prime"]', f"bluesky_thread: {thread}"]:
            self.assertIn(text, log.read_text())
        self.assertIsNone(lb.start_watching_film(self.repo, film, "2026-12-29", thread))  # never twice
        # Then Spec logs it on Letterboxd, under Letterboxd's own title: the same log moves to Watched.
        done = lb.sync(self.repo, "filmsbyspec", feed(item(title="John Wick: Chapter 2", year="2017", watched="2026-12-30")))
        self.assertTrue(done[0].startswith("Watched (after the Bluesky thread): John Wick: Chapter 2 (2017)"), done)
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["john-wick-chapter-2-2017.md"])
        text = log.read_text()
        for part in ["status: finished", "started: 2026-12-29", "finished: 2026-12-30", "rating: 4", f"bluesky_thread: {thread}",
                     "letterboxd: https://letterboxd.com/", "tmdb: 687163", "poster:"]:
            self.assertIn(part, text)
        self.assertNotIn("status: reading", text)

    def test_film_scored_in_its_thread_before_letterboxd(self):
        # A "4/5" in the thread closes the log first (close_books.py), then
        # Spec logs it on Letterboxd with no stars. The post had a typo, so
        # the two titles only match with typos forgiven.
        lb.start_watching_film(self.repo, {"title": "Jon Wick chapter 2", "year": "2017", "watched": False}, "2026-12-29", "https://bsky.app/t")
        log = self.repo / "_logs" / "jon-wick-chapter-2-2017.md"
        text = log.read_text().replace("status: reading", "status: finished").replace("finished:\n", "finished: 2026-12-29\nrating: 4\n")
        log.write_text(text)
        lb.sync(self.repo, "filmsbyspec", feed(item(title="John Wick: Chapter 2", year="2017", watched="2026-12-29", rating="")))
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["jon-wick-chapter-2-2017.md"])
        text = log.read_text()
        for part in ["status: finished", "finished: 2026-12-29", "rating: 4", "letterboxd: https://letterboxd.com/", "tmdb: 687163"]:
            self.assertIn(part, text)
        self.assertEqual(text.count("rating:"), 1)
        self.assertEqual(text.count("finished:"), 1)

    def test_second_letterboxd_entry_finds_a_bluesky_log_with_its_own_name(self):
        # John Wick Chapter 2's log was named john-wick-chapter-2 (no year),
        # was missed by the genre search, then got two Letterboxd entries:
        # the review, and a "rewatch" 14 seconds later.
        log = self.repo / "_logs" / "john-wick-chapter-2.md"
        log.write_text('---\ntitle: "John Wick chapter 2"\nyear: 2017\ntype: film\nstatus: reading\nstarted: 2026-12-29\n'
                       'finished:\ntags: []\nbluesky_thread: https://bsky.app/t\n---\n')
        (self.repo / "scripts").mkdir()
        missed = self.repo / "scripts" / ".genres-not-found.txt"
        missed.write_text("some-other-log\njohn-wick-chapter-2\n")
        lb.sync(self.repo, "filmsbyspec", feed(
            item(title="John Wick: Chapter 2", year="2017", guid="letterboxd-review-9", watched="2026-12-29", rating="3.5"),
            item(title="John Wick: Chapter 2", year="2017", guid="letterboxd-watch-10", watched="2026-12-29", rating="3.5", rewatch="Yes", body="",
                 pub="Wed, 30 Dec 2026 13:31:20 +1300")))
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["john-wick-chapter-2.md"])
        self.assertEqual(sorted(e.read_text().count("log: john-wick-chapter-2\n") for e in (self.repo / "_entries").iterdir()), [1, 1])
        self.assertEqual(missed.read_text(), "some-other-log\n")  # the genres get another try
        self.assertEqual(log.read_text().count("letterboxd:"), 1)

    def test_watching_a_film_from_the_watch_list_moves_its_card(self):
        lb.start_watchlist_film(self.repo, {"title": "Violent Night", "year": "2022", "release": "2022"}, "https://bsky.app/w")
        line = lb.start_watching_film(self.repo, {"title": "Violent Night", "year": "2022", "watched": False}, "2026-12-29", "https://bsky.app/t")
        self.assertEqual(line, "Moved film 'Violent Night' from the watch list to Watching")
        self.assertEqual([p.name for p in (self.repo / "_logs").iterdir()], ["violent-night-2022.md"])
        text = (self.repo / "_logs" / "violent-night-2022.md").read_text()
        for part in ["status: reading", "started: 2026-12-29", "bluesky_thread: https://bsky.app/t"]:
            self.assertIn(part, text)
        self.assertNotIn("bsky.app/w", text)

    def test_ratings(self):
        self.assertEqual(lb.tidy_rating("4.0"), "4")
        self.assertEqual(lb.tidy_rating("3.5"), "3.5")
        self.assertIsNone(lb.tidy_rating(""))


if __name__ == "__main__":
    unittest.main()
