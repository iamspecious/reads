"""
Tests for scripts/title_match.py, the one shared "is this the same title, typos
and all?" check that every script uses. Only the comparing is tested here,
so nothing touches the network.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import title_match  # noqa: E402


class FuzzyTests(unittest.TestCase):
    def test_one_letter_off_is_the_same_thing(self):
        self.assertTrue(title_match.close_title("Danganrompa 2x2", "Danganronpa 2×2"))
        self.assertTrue(title_match.close_title("Tokikawa: Over the moon for you", "Tonikawa: Over the Moon for You"))
        self.assertTrue(title_match.close_title("Profesor Layton and the New World of Steam", "Professor Layton and the New World of Steam"))

    def test_numbers_must_match(self):
        self.assertFalse(title_match.close_title("Season 2", "Season 3"))
        self.assertFalse(title_match.close_title("Final Fantasy Online", "Final Fantasy XI Online"))
        self.assertFalse(title_match.close_title("Final Fantasy XI", "Final Fantasy XIV"))

    def test_same_thing_written_differently(self):
        self.assertTrue(title_match.same_title("Kingdom Hearts IV", "Kingdom Hearts 4"))
        self.assertTrue(title_match.same_title("Season 3 - Part 2", "Season 3 Cour 2"))
        self.assertTrue(title_match.same_title("Pride & Prejudice", "Pride and Prejudice"))
        self.assertTrue(title_match.same_title("Hunter x Hunter", "Hunter X Hunter"))
        self.assertEqual(title_match.title_key("I Can't Understand"), "icantunderstand")  # a lone "I" stays a word

    def test_different_things_stay_different(self):
        self.assertFalse(title_match.close_title("The Martian", "The Marvels"))
        self.assertFalse(title_match.close_title("", "Anything"))

    def test_closest_prefers_exact(self):
        self.assertEqual(title_match.closest_title("Danganrompa 2x2", ["Danganronpa", "Danganronpa 2x2", "Danganronpa 2"]), "Danganronpa 2x2")
        self.assertEqual(title_match.closest_title("Spirited Away", ["Spirited Away", "Spirited Away (play)"]), "Spirited Away")
        self.assertIsNone(title_match.closest_title("Totoro", ["Ponyo"]))


if __name__ == "__main__":
    unittest.main()
