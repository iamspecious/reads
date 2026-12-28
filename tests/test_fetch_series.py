"""
Tests for scripts/fetch_series.py: season numbers, grouping one show's
seasons, the Wikidata rules for books (title AND author must match), and
writing the "series:" lines. Wikidata is pretended, so nothing touches the
network.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_series as fs  # noqa: E402
import title_match  # noqa: E402


def log(repo, slug, head):
    (repo / "_logs" / f"{slug}.md").write_text("---\n" + head.strip() + "\n---\nA note.\n", encoding="utf-8")


def row(title, author, series, num=None):
    """One answer line, the way Wikidata sends it."""
    r = {"title": {"value": title}, "authorLabel": {"value": author}, "seriesLabel": {"value": series}}
    if num is not None:
        r["num"] = {"value": num}
    return r


class SeasonTests(unittest.TestCase):
    def test_season_numbers(self):
        self.assertEqual(fs.season_number("Sword Art Online: Season 2"), 2)
        self.assertEqual(fs.season_number("The Apothecary Diaries Season 3 Part 1"), 3.1)
        self.assertEqual(fs.season_number("The Apothecary Diaries Season 3 - Part 2"), 3.2)
        self.assertEqual(fs.season_number("SpyXFamily"), 1)

    def test_show_name(self):
        self.assertEqual(title_match.show_name("Sword Art Online: Season 2"), "Sword Art Online")
        self.assertEqual(title_match.show_name("The 100 Girlfriends Who Really, Really, Really, Love You! - Season 1"),
                         "The 100 Girlfriends Who Really, Really, Really, Love You!")
        self.assertEqual(title_match.show_name("SpyXFamily"), "SpyXFamily")

    def test_seasons_of_one_show_are_grouped(self):
        found = fs.show_series([
            ("spyxfamily-season-2", "Spyxfamily Season 2", None),
            ("spyxfamily", "SpyXFamily", None),
            ("frieren", "Frieren: Beyond Journey's End", None),
        ])
        # The name comes from the first season; a show with one log isn't a series.
        self.assertEqual(found, {"spyxfamily": ("SpyXFamily", 1), "spyxfamily-season-2": ("SpyXFamily", 2)})

    def test_a_new_season_joins_the_name_its_show_already_has(self):
        found = fs.show_series([
            ("sao-1", "Sword Art Online: Season 1", "SAO"),
            ("sao-2", "Sword Art Online: Season 2", None),
        ])
        self.assertEqual(found, {"sao-2": ("SAO", 2)})


class WikidataTests(unittest.TestCase):
    def test_title_and_author_must_both_match(self):
        rows = [
            row("The Martian", "Randall Munroe", "xkcd", "1536"),  # a comic with the same title
            row("Empire of Storms", "Sarah J. Maas", "Throne of Glass", "5"),
        ]
        found = fs.wikidata_series([("the-martian", "The Martian", "Andy Weir"),
                                    ("empire-of-storms", "Empire of Storms", "Sarah J Maas")], ask=lambda q: rows)
        self.assertEqual(found, {"empire-of-storms": ("Throne of Glass", 5)})

    def test_tidying_and_choosing(self):
        rows = [
            row("A Wizard of Earthsea", "Ursula K. Le Guin", "Earthsea series", "1"),
            row("Dune", "Frank Herbert", "Q999999", "1"),  # no English name: no use
            row("Kingdom of Ash", "Sarah J. Maas", "Maasverse"),  # a loose "universe", no number
            row("Kingdom of Ash", "Sarah J. Maas", "Throne of Glass", "7"),
            row("A Court of Frost and Starlight", "Sarah J. Maas", "A Court of Thorns and Roses", "3.1"),
        ]
        found = fs.wikidata_series([("earthsea", "A Wizard of Earthsea", "Ursula K. Le Guin"),
                                    ("dune", "Dune", "Frank Herbert"),
                                    ("koa", "Kingdom of Ash", "Sarah J. Maas"),
                                    ("acofas", "A Court of Frost and Starlight", "Sarah J. Maas")], ask=lambda q: rows)
        self.assertEqual(found, {
            "earthsea": ("Earthsea", 1),                       # "series" taken off the end
            "koa": ("Throne of Glass", 7),                     # the numbered series wins
            "acofas": ("A Court of Thorns and Roses", 3.1),    # an in-between number is kept as it is
        })

    def test_titles_are_quoted_safely(self):
        asked = []
        fs.wikidata_series([("x", 'The "Quoted" Book', "Someone")], ask=lambda q: asked.append(q) or [])
        self.assertIn('"The \\"Quoted\\" Book"@en', asked[0])


class WritingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        (self.repo / "scripts").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_lines_go_after_tags_and_genres(self):
        log(self.repo, "tower-of-dawn", 'title: "Tower of Dawn"\ntype: book\ntags: []\ngenres: ["Fantasy"]\nposter: "/x.jpg"')
        fs.add_series(self.repo / "_logs" / "tower-of-dawn.md", "Throne of Glass", 6)
        text = (self.repo / "_logs" / "tower-of-dawn.md").read_text()
        self.assertIn('genres: ["Fantasy"]\nseries: "Throne of Glass"\nseries_number: 6\nposter:', text)
        self.assertTrue(text.endswith("---\nA note.\n"))

    def test_a_full_run(self):
        log(self.repo, "empire-of-storms", 'title: "Empire of Storms"\ncreator: "Sarah J. Maas"\ntype: book')
        log(self.repo, "circe", 'title: "Circe"\ncreator: "Madeline Miller"\ntype: book')
        # Written by hand, so it must never change, even though Wikidata disagrees.
        hand = 'title: "Mythos"\ncreator: "Stephen Fry"\ntype: book\nseries: "Stephen Fry\'s Greek Myths"\nseries_number: 1'
        log(self.repo, "mythos", hand)
        log(self.repo, "sao-1", 'title: "Sword Art Online: Season 1"\ntype: anime')
        log(self.repo, "sao-2", 'title: "Sword Art Online: Season 2"\ntype: anime')
        asked = []

        def ask(query):
            asked.append(query)
            return [row("Empire of Storms", "Sarah J. Maas", "Throne of Glass", "5"),
                    row("Mythos", "Stephen Fry", "Something Else", "9")]

        fs.main(self.repo, ask)
        read = lambda slug: (self.repo / "_logs" / f"{slug}.md").read_text()
        self.assertIn('series: "Throne of Glass"\nseries_number: 5', read("empire-of-storms"))
        self.assertIn('series: "Sword Art Online"\nseries_number: 2', read("sao-2"))
        self.assertEqual(read("mythos"), "---\n" + hand + "\n---\nA note.\n")
        self.assertNotIn("series:", read("circe"))
        self.assertNotIn('"Mythos"', asked[0])  # hand-written ones aren't even asked about
        self.assertEqual((self.repo / "scripts" / ".series-not-found.txt").read_text(), "circe\n")

        # A second run asks nothing and changes nothing.
        asked.clear()
        fs.main(self.repo, ask)
        self.assertEqual(asked, [])
        self.assertEqual((self.repo / "scripts" / ".series-not-found.txt").read_text(), "circe\n")

    def test_wikidata_down_changes_no_books(self):
        log(self.repo, "circe", 'title: "Circe"\ncreator: "Madeline Miller"\ntype: book')

        def broken(query):
            raise OSError("no network")

        fs.main(self.repo, broken)
        self.assertNotIn("series:", (self.repo / "_logs" / "circe.md").read_text())
        # Not written down as "not found": it's asked again next time.
        self.assertFalse((self.repo / "scripts" / ".series-not-found.txt").exists())


if __name__ == "__main__":
    unittest.main()
