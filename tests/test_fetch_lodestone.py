"""
Tests for scripts/fetch_lodestone.py: reading a Lodestone character page
and gear boxes, working out the job, and changing the log's character
card. The pages here are small made-up copies of the Lodestone's layout,
so nothing touches the network.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_lodestone as fl  # noqa: E402

# A made-up character page, laid out like the real one. It has a home
# world and a Free Company on purpose, to check they never get saved.
PAGE = """
<p class="frame__chara__world"><i class="xiv-lds"></i>Faraway [Somewhere]</p>
<div class="character__freecompany__name"><h4><a href="/fc/1/">Secret Club</a></h4></div>
<h3 class="heading--lead"><i class="icon-c--title icon-c__attributes"></i>Attributes</h3>
<table class="character__param__list"><tr><th><span class="js__tooltip" data-tooltip="x">Strength</span></th><td>124</td></tr>
<tr><th class="pb-0"><span class="js__tooltip" data-tooltip="x">Mind</span></th><td class="pb-0">618</td></tr></table>
<h3 class="heading--lead"><i class="icon-c--title icon-c__offense"></i>Offensive Properties</h3>
<table class="character__param__list"><tr><th><span data-tooltip="x">Critical Hit Rate</span></th><td>432</td></tr></table>
<div class="character__class__arms"><div class="icon-c--0" data-lazy_load_url="/lodestone/character/99/equipment/tooltip/0"></div></div>
<div class="character__class__data"><p>LEVEL 64 </p></div>
<div class="icon-c--3" data-lazy_load_url="/lodestone/character/99/equipment/tooltip/3"></div>
<div class="icon-c--13" data-lazy_load_url="/lodestone/character/99/equipment/tooltip/13"></div>
<div class="character__detail__image"><a href="https://img2.finalfantasyxiv.com/f/abc_fl0.jpg?1" class="js__image_popup"></a></div>
<div class="character__param"><ul><li><div><p class="character__param__text character__param__text__hp--en-us">HP</p><span>6300</span></div></li>
<li><div><p class="character__param__text character__param__text__mp--en-us">MP</p><span>10000</span></div></li></ul></div>
<div class="character__level__list"><ul>
<li><img src="a.png" class="js__tooltip"data-tooltip="Paladin / Gladiator">-</li>
<li><img src="b.png" class="js__tooltip"data-tooltip="White Mage / Conjurer">64</li>
<li><img src="c.png" class="js__tooltip"data-tooltip="Black Mage / Thaumaturge">52</li>
<li><img src="d.png" class="js__tooltip"data-tooltip="Blue Mage (Limited Job)">12</li>
<li><img src="e.png" class="js__tooltip"data-tooltip="Botanist">15</li>
</ul></div>
"""


def gear_box(name, category, item_level, bonuses="", defense=None):
    spec = ""
    if defense:
        spec = ('<div class="db-tooltip__item_spec__name db-tooltip__item_spec__name--armor">Defense</div>'
                '<div class="db-tooltip__item_spec__name db-tooltip__item_spec__name--last">Magic Defense</div>'
                f'<div class="db-tooltip__item_spec__value"><strong class="">{defense[0]}</strong></div>'
                f'<div class="db-tooltip__item_spec__value--last"><strong class="">{defense[1]}</strong></div>')
    return (f'<h2 class="db-tooltip__item__name txt-rarity_common">{name}<span class="icon"></span></h2>'
            f'<p class="db-tooltip__item__category">{category}</p>'
            f'<div class="db-tooltip__item__level ">Item Level {item_level}</div>{spec}'
            f'<ul class="db-tooltip__basic_bonus">{bonuses}</ul>'
            '<div class="db-tooltip__info_text"><a href="/lodestone/character/5/">Some Crafter</a></div>')


WEAPON = fl.read_gear(gear_box("Nightseeker&#39;s Cane", "Two-handed Conjurer&#39;s Arm", 125,
                               '<li class=""><span>Mind</span> +40</li><li class=""><span>Piety</span> +20</li>'))
ROBE = fl.read_gear(gear_box("Healer's Robe", "Body", 120, '<li class=""><span>Vitality</span> +30</li>', (100, 180)))
CRYSTAL = fl.read_gear(gear_box("Soul of the White Mage", "Soul Crystal", 30))

LOG = """
title: "Final Fantasy Online"
character:
  name: Liliah Proudfoot
  lodestone: true
  main: White Mage
  sheet:
    - group: Healers
      rows:
        - {name: White Mage, level: 62}
  levels:
    - level: 62
      class: White Mage
      date: 2026-12-23
      picture: /assets/images/characters/final-fantasy-online-whm62.jpg
      hp: 6012
      learned:
        - {name: Stone, level: 1}
"""


class ReadingTests(unittest.TestCase):
    def test_character_id(self):
        self.assertEqual(fl.character_id("https://na.finalfantasyxiv.com/lodestone/character/12345678/"), "12345678")
        self.assertEqual(fl.character_id(" 12345678 "), "12345678")
        self.assertIsNone(fl.character_id("https://example.com/"))
        self.assertIsNone(fl.character_id(None))

    def test_job_name(self):
        self.assertEqual(fl.job_name("White Mage / Conjurer"), "White Mage")
        self.assertEqual(fl.job_name("Blue Mage (Limited Job)"), "Blue Mage")
        self.assertEqual(fl.job_name("Botanist"), "Botanist")

    def test_read_page(self):
        found = fl.read_page(PAGE)
        self.assertEqual(found["level"], 64)
        self.assertEqual((found["hp"], found["mp"]), (6300, 10000))
        # Jobs not started yet ("-") are left out; names are the game's.
        self.assertEqual(found["jobs"], [("White Mage", 64), ("Black Mage", 52), ("Blue Mage", 12), ("Botanist", 15)])
        # The last row of a table (class="pb-0") is read too, and the
        # Lodestone's "Critical Hit Rate" gets the game's name.
        self.assertEqual(found["stats"], [("Attributes", [("Strength", 124), ("Mind", 618)]),
                                          ("Offensive", [("Critical Hit", 432)])])
        self.assertEqual(found["slots"], ["0", "3", "13"])
        self.assertEqual(found["picture"], "https://img2.finalfantasyxiv.com/f/abc_fl0.jpg?1")

    def test_read_gear(self):
        self.assertEqual(WEAPON, {"name": "Nightseeker's Cane", "category": "Two-handed Conjurer's Arm",
                                  "item_level": 125, "bonuses": "Mind +40, Piety +20"})
        self.assertEqual((ROBE["defense"], ROBE["magic_defense"]), (100, 180))
        self.assertEqual(fl.slot_name(WEAPON["category"]), "Weapon")
        self.assertEqual(fl.slot_name("Botanist's Primary Tool"), "Weapon")
        self.assertEqual(fl.slot_name("Ring"), "Ring")
        self.assertIsNone(fl.read_gear("<p>not a gear box</p>"))

    def test_worn_job(self):
        # A soul crystal says the job; without one, the weapon says the class.
        self.assertEqual(fl.worn_job([WEAPON, ROBE, CRYSTAL]), "White Mage")
        self.assertEqual(fl.worn_job([WEAPON, ROBE]), "Conjurer")
        self.assertEqual(fl.worn_job([ROBE]), None)


class LogTests(unittest.TestCase):
    def run_update(self, page_level=64, job="White Mage", log=LOG):
        found = fl.read_page(PAGE.replace("LEVEL 64", f"LEVEL {page_level}"))
        asked = []

        def picture_for():
            asked.append(True)
            return f"/assets/images/characters/final-fantasy-online-white-mage-{page_level}.jpg"

        fm, said = fl.update_log(log, found, [WEAPON, ROBE, CRYSTAL], job, "2026-12-24", picture_for)
        return fm, said, asked

    def test_new_level_adds_a_tab(self):
        fm, said, asked = self.run_update()
        self.assertIn("added a White Mage 64 tab", said)
        tab = fm.split("    - level: 64", 1)[1]
        self.assertIn('class: "White Mage"', tab)
        self.assertIn("date: 2026-12-24", tab)
        self.assertIn("picture: /assets/images/characters/final-fantasy-online-white-mage-64.jpg", tab)
        self.assertIn('{slot: "Weapon", name: "Nightseeker\'s Cane", item_level: 125, bonuses: "Mind +40, Piety +20"}', tab)
        self.assertIn('{slot: "Body", name: "Healer\'s Robe", item_level: 120, defense: 100, magic_defense: 180', tab)
        self.assertNotIn("Soul of the", tab)  # the crystal isn't gear to show
        # The older tab is untouched, and the front matter still ends on its own line.
        self.assertIn("      learned:\n        - {name: Stone, level: 1}\n    - level: 64", fm)
        self.assertTrue(fm.endswith("\n"))
        self.assertEqual(asked, [True])

    def test_same_level_fills_in_what_is_missing(self):
        fm, said, asked = self.run_update(page_level=62)
        self.assertEqual(said[-1], "filled in the White Mage 62 tab: mp, stats, gear")
        self.assertEqual(fm.count("    - level:"), 1)
        # Spec's own picture and HP stay; nothing is downloaded.
        self.assertIn("final-fantasy-online-whm62.jpg", fm)
        self.assertIn("hp: 6012", fm)
        self.assertNotIn("hp: 6300", fm)
        self.assertEqual(asked, [])

    def test_lower_level_is_old_news(self):
        fm, said, asked = self.run_update(page_level=60)
        self.assertNotIn("    - level: 60", fm)
        self.assertEqual(said, ["updated the jobs sheet"])
        self.assertEqual(asked, [])

    def test_sheet(self):
        fm, said, _ = self.run_update()
        self.assertIn("updated the jobs sheet", said)
        self.assertIn('    - group: Healers\n      rows:\n        - {name: "White Mage", level: 64}', fm)
        self.assertIn('    - group: DPS\n      rows:\n        - {name: "Black Mage", level: 52}\n        - {name: "Blue Mage", level: 12}', fm)
        self.assertIn("    - group: Tanks\n      rows: []", fm)
        self.assertIn('    - group: Gatherers\n      rows:\n        - {name: "Botanist", level: 15}', fm)

    def test_running_again_changes_nothing(self):
        fm, _, _ = self.run_update()
        again, said, asked = self.run_update(log=fm)
        self.assertEqual((again, said, asked), (fm, [], []))

    def test_home_world_and_free_company_never_saved(self):
        fm, _, _ = self.run_update()
        for private in ("Faraway", "Somewhere", "Secret Club", "Some Crafter"):
            self.assertNotIn(private, fm)


if __name__ == "__main__":
    unittest.main()
