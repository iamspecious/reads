"""
Tests for scripts/fuzzy.py, the one shared "is this the same title, typos
and all?" check that every script uses. Only the comparing is tested here,
so nothing touches the network.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fuzzy  # noqa: E402


class FuzzyTests(unittest.TestCase):
    def test_one_letter_off_is_the_same_thing(self):
        self.assertTrue(fuzzy.near("Danganrompa 2x2", "Danganronpa 2×2"))
        self.assertTrue(fuzzy.near("Tokikawa: Over the moon for you", "Tonikawa: Over the Moon for You"))
        self.assertTrue(fuzzy.near("Profesor Layton and the New World of Steam", "Professor Layton and the New World of Steam"))

    def test_numbers_must_match(self):
        self.assertFalse(fuzzy.near("Season 2", "Season 3"))
        self.assertFalse(fuzzy.near("Final Fantasy Online", "Final Fantasy XI Online"))
        self.assertFalse(fuzzy.near("Final Fantasy XI", "Final Fantasy XIV"))

    def test_same_thing_written_differently(self):
        self.assertTrue(fuzzy.same("Kingdom Hearts IV", "Kingdom Hearts 4"))
        self.assertTrue(fuzzy.same("Season 3 - Part 2", "Season 3 Cour 2"))
        self.assertTrue(fuzzy.same("Pride & Prejudice", "Pride and Prejudice"))
        self.assertTrue(fuzzy.same("Hunter x Hunter", "Hunter X Hunter"))
        self.assertEqual(fuzzy.key("I Can't Understand"), "icantunderstand")  # a lone "I" stays a word

    def test_different_things_stay_different(self):
        self.assertFalse(fuzzy.near("The Martian", "The Marvels"))
        self.assertFalse(fuzzy.near("", "Anything"))

    def test_closest_prefers_exact(self):
        self.assertEqual(fuzzy.closest("Danganrompa 2x2", ["Danganronpa", "Danganronpa 2x2", "Danganronpa 2"]), "Danganronpa 2x2")
        self.assertEqual(fuzzy.closest("Spirited Away", ["Spirited Away", "Spirited Away (play)"]), "Spirited Away")
        self.assertIsNone(fuzzy.closest("Totoro", ["Ponyo"]))


if __name__ == "__main__":
    unittest.main()
