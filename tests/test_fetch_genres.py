"""
Tests for scripts/fetch_genres.py: turning the sources' labels into plain
genre names, choosing which logs to look up, and writing the "genres:" line.
The sources are swapped for pretend ones, so nothing touches the network.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_genres as fg  # noqa: E402

fg.PAUSE = 0


def log(repo, slug, head):
    (repo / "_logs" / f"{slug}.md").write_text("---\n" + head.strip() + "\n---\nA note.\n", encoding="utf-8")


class PlainNameTests(unittest.TestCase):
    def test_film_labels(self):
        # Real Wikidata labels for The Princess and the Frog.
        self.assertEqual(fg.plain_genres(["fantasy film", "buddy film", "musical film", "comedy drama", "romantic comedy film"]),
                         ["Fantasy", "Musical", "Comedy", "Drama"])
        self.assertEqual(fg.plain_genres(["comedy film", "romantic comedy", "Christmas film"]), ["Comedy", "Romance", "Christmas"])

    def test_game_labels(self):
        self.assertEqual(fg.plain_genres(["massively multiplayer online role-playing game"]), ["MMORPG"])
        self.assertEqual(fg.plain_genres(["multiplayer online battle arena"]), ["MOBA"])
        self.assertEqual(fg.plain_genres(["action role-playing game"]), ["RPG", "Action"])
        # Animal Crossing: New Horizons' only genre on Wikidata.
        self.assertEqual(fg.plain_genres(["life simulation game"]), ["Simulation"])
        self.assertEqual(fg.plain_genres(["construction and management simulation"]), ["Simulation"])
        self.assertEqual(fg.plain_genres(["Computer simulation"], count_hits=True), [])  # a book subject, not a genre

    def test_book_subjects(self):
        # Real Open Library subjects for The Martian: shelved under "Science
        # Fiction & Fantasy", but it isn't fantasy.
        subjects = ["Science Fiction & Fantasy", "Suspense & Thriller", "Science fiction", "Astronauts", "Survival",
                    "Fiction", "Fiction, science fiction, action & adventure", "Large type books"]
        got = fg.plain_genres(subjects, count_hits=True)
        self.assertEqual(got[0], "Sci-fi")
        self.assertNotIn("Fantasy", got)

    def test_whole_words_only(self):
        self.assertEqual(fg.plain_genres(["award winner", "warm stories"]), [])
        self.assertEqual(fg.plain_genres(["anti-war film"]), ["War"])

    def test_at_most_four(self):
        self.assertEqual(len(fg.plain_genres(["horror", "comedy", "drama", "thriller", "mystery", "western"])), 4)


class LogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        self._nf = fg.NOT_FOUND
        fg.NOT_FOUND = self.repo / "nf.txt"

    def tearDown(self):
        fg.NOT_FOUND = self._nf
        self.tmp.cleanup()

    def test_which_logs_are_looked_up(self):
        log(self.repo, "own-tags", 'title: "A"\ntype: book\ntags: ["Cozy mystery"]')
        log(self.repo, "to-buy", 'title: "B"\ntype: book\ntags: ["To buy"]')
        log(self.repo, "done", 'title: "C"\ntype: film\ntags: []\ngenres: ["Drama"]')
        log(self.repo, "anime", 'title: "D"\ntype: anime\nanilist: https://anilist.co/anime/1\ntags: ["Crunchyroll"]')
        log(self.repo, "no-anilist", 'title: "E"\ntype: show\ntags: []')
        log(self.repo, "game", 'title: "F"\ntype: game\ntags: ["PS5"]')
        fg.NOT_FOUND.write_text("skipped\n")
        log(self.repo, "skipped", 'title: "G"\ntype: film\ntags: []')
        got = [(p.stem, k) for p, k in fg.logs_needing_genres(self.repo)]
        self.assertEqual(got, [("anime", "anime"), ("game", "game"), ("to-buy", "book")])

    def test_line_goes_after_tags_and_nothing_else_changes(self):
        log(self.repo, "f", 'title: "F"\ntype: film\ntags: []\nletterboxd: x')
        path = self.repo / "_logs" / "f.md"
        fg.add_genres(path, ["Drama", "Sci-fi"])
        self.assertEqual(path.read_text(), '---\ntitle: "F"\ntype: film\ntags: []\ngenres: ["Drama", "Sci-fi"]\nletterboxd: x\n---\nA note.\n')

    def test_run_writes_and_remembers_misses(self):
        log(self.repo, "hit", 'title: "Hit"\ntype: film\ntags: []')
        log(self.repo, "miss", 'title: "Miss"\ntype: film\ntags: []')
        old = fg.LOOKUP["film"]
        fg.LOOKUP["film"] = lambda f: ["Comedy"] if f["title"] == "Hit" else []
        try:
            fg.main([], repo=self.repo)
            fg.main([], repo=self.repo)  # second run asks about nothing
        finally:
            fg.LOOKUP["film"] = old
        self.assertIn('genres: ["Comedy"]', (self.repo / "_logs" / "hit.md").read_text())
        self.assertEqual(fg.NOT_FOUND.read_text(), "miss\n")

    def test_seasons_share_the_audience(self):
        log(self.repo, "s1", 'title: "The Apothecary Diaries Season 1"\ntype: anime\ngenres: ["Drama", "Mystery"]')
        log(self.repo, "s2", 'title: "The Apothecary Diaries Season 2"\ntype: anime\ngenres: ["Seinen", "Drama", "Mystery"]')
        log(self.repo, "p2", 'title: "The Apothecary Diaries Season 3 - Part 2"\ntype: anime\ngenres: ["Drama"]')
        log(self.repo, "other", 'title: "Sanda"\ntype: anime\ngenres: ["Action"]')
        self.assertEqual(fg.share_demographics(self.repo), 2)
        for slug in ("s1", "p2"):
            self.assertIn('genres: ["Seinen", "Drama', (self.repo / "_logs" / f"{slug}.md").read_text())
        self.assertIn('genres: ["Action"]', (self.repo / "_logs" / "other.md").read_text())
        self.assertEqual(fg.share_demographics(self.repo), 0)


class BookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "_logs").mkdir()
        self._get = fg.get_json

    def tearDown(self):
        fg.get_json = self._get
        self.tmp.cleanup()

    def test_plurals_count(self):
        self.assertEqual(fg.plain_genres(["Fairy tales"]), ["Fantasy"])

    def test_every_edition_is_read(self):
        # Real Open Library answer for The Tainted Cup: the first edition's
        # subjects say nothing useful, the second one's do.
        fg.get_json = lambda *a, **k: {"docs": [
            {"title": "The Tainted Cup", "subject": ["American literature", "Hugo Award Winner"]},
            {"title": "The Tainted Cup", "subject": ["Fantasy", "Mystery", "Fantasy fiction", "Detective and mystery fiction"]}]}
        self.assertEqual(fg.book_genres({"title": "The Tainted Cup", "creator": "Robert Jackson Bennett"}, self.repo),
                         ["Fantasy", "Mystery"])

    def test_borrows_from_spec_s_other_books_by_the_author(self):
        # Open Library knows the book but has no subjects for it yet.
        fg.get_json = lambda *a, **k: {"docs": [{"title": "A Court of Splintered Harmony", "subject": []}]}
        log(self.repo, "a", 'title: "Kingdom of Ash"\ncreator: "Sarah J. Maas"\ntype: book\ntags: ["Fantasy"]')
        log(self.repo, "b", 'title: "House of Earth and Blood"\ncreator: "Sarah J. Maas"\ntype: book\ntags: ["Fantasy", "Fiction"]')
        log(self.repo, "c", 'title: "Silver Flames"\ncreator: "Sarah J Maas"\ntype: book\ntags: []\ngenres: ["Fantasy", "Romance"]')
        log(self.repo, "other", 'title: "Circe"\ncreator: "Madeline Miller"\ntype: book\ntags: ["Historical Fiction"]')
        book = {"title": "A Court of Splintered Harmony", "creator": "Sarah J. Maas"}
        # Fantasy is on all three; Romance on only one of three, so it's left out.
        self.assertEqual(fg.book_genres(book, self.repo), ["Fantasy"])

    def test_one_other_book_is_not_enough(self):
        fg.get_json = lambda *a, **k: {"docs": [{"title": "Hekate", "subject": []}]}
        log(self.repo, "a", 'title: "Fierce Fairytales"\ncreator: "Nikita Gill"\ntype: book\ngenres: ["Fantasy"]')
        self.assertEqual(fg.book_genres({"title": "Hekate", "creator": "Nikita Gill"}, self.repo), [])


class AnimeTests(unittest.TestCase):
    def test_audience_first_then_genres(self):
        answer = {"data": {"Media": {"genres": ["Action", "Sci-Fi", "Ecchi"],
                                     "tags": [{"name": "Shounen", "category": "Demographic", "rank": 90},
                                              {"name": "Josei", "category": "Demographic", "rank": 20}],
                                     "relations": {"edges": []}}}}
        old = fg.get_json
        fg.get_json = lambda *a, **k: answer
        try:
            self.assertEqual(fg.anime_genres("https://anilist.co/anime/5"), ["Shonen", "Action", "Sci-fi"])
        finally:
            fg.get_json = old


if __name__ == "__main__":
    unittest.main()
