"""
Tests for scripts/discover_books.py, with a pretend Bluesky feed: which
opening posts start a new book, which are left alone, and how the log
file comes out. No network.
"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import discover_books as db  # noqa: E402

NOW = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
HANDLE = "booksbyspec.bsky.social"


def item(rkey, text, created="2026-11-18T09:15:00.000Z", reply=False, repost=False):
    record = {"text": text, "createdAt": created}
    if reply:
        record["reply"] = {"parent": {"uri": "at://x/app.bsky.feed.post/p"}}
    it = {"post": {"uri": f"at://did:plc:me/app.bsky.feed.post/{rkey}", "record": record}}
    if repost:
        it["reason"] = {"$type": "app.bsky.feed.defs#reasonRepost"}
    return it


class DiscoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_config.yml").write_text("timezone: Europe/Berlin\nbluesky: booksbyspec.bsky.social\n")
        (self.repo / "_logs" / "a-court-of-silver-flames.md").write_text(
            '---\ntitle: A Court of Silver Flames\ncreator: Sarah J. Maas\ntype: book\nstatus: finished\n'
            'bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/oldroot\n---\n')
        self.feed = []
        self._real = db.imp.xrpc
        db.imp.xrpc = lambda method, **p: {"feed": self.feed}

    def tearDown(self):
        db.imp.xrpc = self._real
        self.tmp.cleanup()

    def test_starts_a_new_book_with_tidy_author(self):
        self.feed = [item("newroot", "My thoughts as I go through A Court of Splintered Harmony by Sarah J Mass")]
        done = db.discover(self.repo, HANDLE, now=NOW)
        self.assertEqual(len(done), 1)
        text = (self.repo / "_logs" / "a-court-of-splintered-harmony.md").read_text()
        self.assertIn('title: "A Court of Splintered Harmony"', text)
        self.assertIn('creator: "Sarah J. Maas"', text)  # matched to the author already on the site
        self.assertIn("status: reading", text)
        self.assertIn("started: 2026-11-18", text)
        self.assertIn("bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/newroot", text)

    def test_other_wordings_of_the_opener(self):
        # The real Splintered Harmony opener said "read through", not "go through".
        for i, line in enumerate([
            "My thoughts as I read through A Court of Splintered Harmony by Sarah J Maas",
            "My thoughts as I make my way through A Court of Splintered Harmony by Sarah J Maas",
        ]):
            m = db.OPENER_RE.match(line)
            self.assertTrue(m, line)
            self.assertEqual(m.group("title"), "A Court of Splintered Harmony")
            self.assertEqual(m.group("author"), "Sarah J Maas")
        self.assertIsNone(db.OPENER_RE.match("My thoughts as I finished A Court of Silver Flames by Sarah J Maas"))

    def test_lowercase_title_gets_capitals(self):
        # The real Sunrise on the Reaping opener was typed all in lowercase.
        self.assertEqual(db.tidy_title("sunrise on the reaping"), "Sunrise on the Reaping")
        self.assertEqual(db.tidy_title("the hunger games"), "The Hunger Games")
        self.assertEqual(db.tidy_title("a court of mist and fury"), "A Court of Mist and Fury")
        self.assertEqual(db.tidy_title("iZombie"), "iZombie")                    # has a capital: kept
        self.assertEqual(db.tidy_title("A Court of Silver Flames"), "A Court of Silver Flames")

    def test_ignores_everything_else(self):
        self.feed = [
            item("oldroot", "My thoughts as I go through A Court of Silver Flames by Sarah J Mass"),  # already linked
            item("chat", "Chapter 1: wow"),                                                          # not an opener
            item("rep", "My thoughts as I go through Fake by Someone", reply=True),                  # a reply
            item("rp", "My thoughts as I go through Theirs by Someone", repost=True),                # a repost
            item("old", "My thoughts as I go through Ancient by Someone", created="2026-10-01T00:00:00Z"),  # too old
        ]
        self.assertEqual(db.discover(self.repo, HANDLE, now=NOW), [])
        self.assertEqual(sorted(p.name for p in (self.repo / "_logs").iterdir()), ["a-court-of-silver-flames.md"])

    def test_new_author_kept_as_written_and_title_with_by(self):
        self.feed = [item("x1", "my thoughts as I go through Stand by Me by Stephen King.")]
        db.discover(self.repo, HANDLE, now=NOW)
        text = (self.repo / "_logs" / "stand-by-me.md").read_text()
        self.assertIn('title: "Stand by Me"', text)
        self.assertIn('creator: "Stephen King"', text)

    def test_links_an_existing_log_started_on_new(self):
        (self.repo / "_logs" / "piranesi.md").write_text(
            '---\ntitle: "Piranesi"\ncreator: "Susanna Clarke"\ntype: book\nstatus: reading\nstarted: 2026-11-18\n---\nnote\n')
        self.feed = [item("p1", "My thoughts as I go through Piranesi by Susanna Clarke")]
        db.discover(self.repo, HANDLE, now=NOW)
        text = (self.repo / "_logs" / "piranesi.md").read_text()
        self.assertIn("bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/p1\n---\nnote\n", text)

    def test_tbr_book_moves_to_reading(self):
        (self.repo / "_logs" / "howls-moving-castle.md").write_text(
            '---\ntitle: "Howl\'s Moving Castle"\ncreator: "Diana Wynne Jones"\ntype: book\nstatus: planned\nstarted:\nfinished:\ntags: []\n---\n')
        self.feed = [item("howl", "My thoughts as I read through Howls Moving Castle by Diana Wynne Jones")]
        done = db.discover(self.repo, HANDLE, now=NOW)
        self.assertIn("moved it from the TBR to Reading", done[0])
        text = (self.repo / "_logs" / "howls-moving-castle.md").read_text()
        self.assertIn("status: reading", text)
        self.assertIn("started: 2026-11-18", text)
        self.assertIn("bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/howl", text)
        self.assertEqual(len(list((self.repo / "_logs").glob("howl*"))), 1)  # no second card

    def test_opener_without_my(self):
        m = db.OPENER_RE.match("Thoughts as I read through Piranesi by Susanna Clarke")
        self.assertEqual((m.group("title"), m.group("author"), m.group("sample")), ("Piranesi", "Susanna Clarke", None))

    def test_sample_starts_the_book_with_a_sample_line(self):
        self.feed = [item("s1", "Thoughts as I read through a sample of Dungeon Crawler Carl by Matt Dinniman")]
        done = db.discover(self.repo, HANDLE, now=NOW)
        self.assertEqual(done, ["Started a sample of 'Dungeon Crawler Carl' by Matt Dinniman (from 2026-11-18)"])
        text = (self.repo / "_logs" / "dungeon-crawler-carl.md").read_text()
        self.assertIn('title: "Dungeon Crawler Carl"', text)  # "a sample of" isn't part of the title
        self.assertIn("status: reading\nsample: true\n", text)
        # "the sample of" works too.
        self.assertTrue(db.OPENER_RE.match("My thoughts as I go through the sample of Piranesi by Susanna Clarke").group("sample"))

    def test_full_book_goes_on_in_the_sample_log(self):
        # The sample was closed with a score; then Spec opened a thread for the whole book.
        (self.repo / "_logs" / "dungeon-crawler-carl.md").write_text(
            '---\ntitle: "Dungeon Crawler Carl"\ncreator: "Matt Dinniman"\ntype: book\nstatus: finished\nsample: true\n'
            'started: 2026-11-10\nfinished: 2026-11-12\nrating: 4\ntags: []\n'
            'bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/s1\n---\n')
        self.feed = [item("full", "My thoughts as I go through Dungeon Crawler Karl by Matt Dinniman")]  # typo, on purpose
        done = db.discover(self.repo, HANDLE, now=NOW)
        self.assertIn("goes on from its sample to the full book", done[0])
        text = (self.repo / "_logs" / "dungeon-crawler-carl.md").read_text()
        self.assertEqual(text, '---\ntitle: "Dungeon Crawler Carl"\ncreator: "Matt Dinniman"\ntype: book\nstatus: reading\n'
                               'started: 2026-11-10\nfinished:\ntags: []\n'
                               'bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/full\n---\n')
        self.assertEqual(len(list((self.repo / "_logs").glob("dungeon*"))), 1)  # still one log

    def test_sample_then_full_book_in_one_sync(self):
        # Both openers turn up in the same sync (Bluesky lists newest first).
        self.feed = [item("full", "My thoughts as I go through Dungeon Crawler Carl by Matt Dinniman", created="2026-11-18T10:00:00Z"),
                     item("s1", "Thoughts as I read through a sample of Dungeon Crawler Carl by Matt Dinniman")]
        self.assertEqual(len(db.discover(self.repo, HANDLE, now=NOW)), 2)
        text = (self.repo / "_logs" / "dungeon-crawler-carl.md").read_text()
        self.assertNotIn("sample:", text)
        self.assertIn("post/full\n", text)

    def test_sample_of_a_tbr_book(self):
        (self.repo / "_logs" / "piranesi.md").write_text(
            '---\ntitle: "Piranesi"\ncreator: "Susanna Clarke"\ntype: book\nstatus: planned\nstarted:\nfinished:\ntags: []\n---\n')
        self.feed = [item("p1", "Thoughts as I read through a sample of Piranesi by Susanna Clarke")]
        db.discover(self.repo, HANDLE, now=NOW)
        text = (self.repo / "_logs" / "piranesi.md").read_text()
        self.assertIn("status: reading\nsample: true\nstarted: 2026-11-18\n", text)

    def test_dry_run_writes_nothing(self):
        self.feed = [item("newroot", "My thoughts as I go through A Court of Splintered Harmony by Sarah J Maas")]
        self.assertEqual(len(db.discover(self.repo, HANDLE, now=NOW, dry_run=True)), 1)
        self.assertFalse((self.repo / "_logs" / "a-court-of-splintered-harmony.md").exists())



class BoughtAfterSampleTests(unittest.TestCase):
    """A sample becomes the full book when a post in its thread says Spec bought it."""

    def test_words_that_count(self):
        # Spec's real Dungeon Crawler Carl post, then other ways of saying it.
        self.assertEqual(db.says_bought_the_book("Ch 4 I was curious enough to buy the first book so I suppose"),
                         "enough to buy the first book")
        for text in ["I bought it today", "I’ve just bought the full series", "i bought the book", "I have the whole book now"]:
            self.assertTrue(db.says_bought_the_book(text), text)

    def test_words_that_dont(self):
        # "buy it" as in "believe it" (Spec's real posts), someone else
        # buying, maybe-buying, not bought yet, and buying something else.
        for text in ["But I’m not gripped by it because I don’t personally buy it", "not really sure I buy it",
                     "Carl bought a potion with it", "I might buy the book", "I haven’t bought it yet",
                     "I bought into the whole plan", "I bought snacks for the read", "I would buy the next one"]:
            self.assertIsNone(db.says_bought_the_book(text), text)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "_entries").mkdir()
        self.log = self.repo / "_logs" / "dungeon-crawler-carl.md"
        self.log.write_text('---\ntitle: "Dungeon Crawler Carl"\ntype: book\nstatus: reading\nsample: true\n'
                            'tags: ["Fantasy", "To buy"]\nbluesky_thread: https://bsky.app/profile/x/post/root\n---\n',
                            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, name, log, text):
        (self.repo / "_entries" / name).write_text(f"---\ndate: 2026-12-23 20:14:44 +0100\nlog: {log}\nchapter: 4\n---\n{text}\n",
                                                   encoding="utf-8")

    def test_drops_the_sample_label(self):
        self.entry("a.txt", "dungeon-crawler-carl", "Ch 3 the cat is great")
        self.entry("b.txt", "dungeon-crawler-carl", "Ch 4 I was curious enough to buy the first book")
        said = db.drop_sample_if_bought(self.repo, "dungeon-crawler-carl")
        self.assertIn("the full book now", said)
        text = self.log.read_text(encoding="utf-8")
        self.assertNotIn("sample:", text)
        # Everything else stays: still reading, same thread.
        # "To buy" goes too; the other tag stays.
        self.assertIn("status: reading\ntags: [\"Fantasy\"]\nbluesky_thread: https://bsky.app/profile/x/post/root\n---\n", text)
        # Running again changes nothing.
        self.assertIsNone(db.drop_sample_if_bought(self.repo, "dungeon-crawler-carl"))

    def test_other_logs_and_dry_run_change_nothing(self):
        # The words in another log's post don't count for this one.
        self.entry("a.txt", "some-other-book", "I bought it")
        self.assertIsNone(db.drop_sample_if_bought(self.repo, "dungeon-crawler-carl"))
        self.entry("b.txt", "dungeon-crawler-carl", "I bought it")
        self.assertTrue(db.drop_sample_if_bought(self.repo, "dungeon-crawler-carl", dry_run=True))
        self.assertIn("sample: true", self.log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
