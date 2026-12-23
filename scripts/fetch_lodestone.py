#!/usr/bin/env python3
"""
fetch_lodestone.py: keep a Final Fantasy XIV character card up to date
from the Lodestone, so Spec doesn't have to photograph every screen.

WHAT THE LODESTONE IS
 Square Enix's own website for Final Fantasy XIV. Every character has a
 public page there showing the job they were on when they last logged
 out: its level, HP and MP, every stat, each piece of gear, a full-body
 picture, and the levels of all their other jobs. The page updates after
 the player logs out (sometimes a few hours later).

WHAT IT DOES
 It reads that page and changes the log whose "character:" section has
     lodestone: true
 (Final Fantasy Online), in three ways:
  1. The jobs sheet ("sheet:") gets every job's level, crafters and
     gatherers too.
  2. If that job and level already has a tab ("levels:"), anything the tab
     is missing is filled in: gear, stats, HP/MP, picture. Spec's own
     screenshots stay as they are.
  3. If the job is at a higher level than any tab of that job, a new tab is
     added for it, dated today.
 It never adds a tab for a lower level than one already there: that would
 be the Lodestone showing old news.
 Actions and traits, the story quest and item level aren't on the
 Lodestone, so those still come from Spec's screenshots.

KEEPING THE HOME WORLD PRIVATE
 Spec asked for their home world and Free Company never to be on the site.
 The Lodestone page shows both, so:
  - The link to the page is a GitHub secret (LODESTONE_CHARACTER_LINK),
    never in the repo: anyone with the link could see them. GitHub hides
    a secret's value in the action's public log, and this script also
    hides the character's number on its own and never prints a link.
  - Only the parts listed above are read. The world and Free Company are
    never looked at, saved or printed.

WHY DOWNLOAD THE PICTURE
 Same as everywhere else on the site: a copy in the repo keeps working, and
 visitors' browsers never contact Square Enix.

THE LODESTONE IS NOT A SERVICE
 Square Enix doesn't offer it as a data feed (there's no official API), so
 this reads the web page the way fan tools do. If they change their page,
 this may stop finding things. It then says so and changes nothing.

HOW IT RUNS
 On GitHub, in the "Fetch Final Fantasy character" action, every 6 hours
 or with the Run workflow button.
 By hand: LODESTONE_CHARACTER_LINK=<link> python scripts/fetch_lodestone.py
"""

import html
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_bluesky import site_timezone  # noqa: E402 (one place for the site's time zone)

REPO = Path(__file__).resolve().parent.parent
PICTURES = REPO / "assets" / "images" / "characters"
PAGE = "https://na.finalfantasyxiv.com/lodestone/character/{id}/"
TOOLTIP = "https://na.finalfantasyxiv.com/lodestone/character/{id}/equipment/tooltip/{slot}"
USER_AGENT = "reads-character-card/1.0 (+static site)"
MAX_PICTURE_BYTES = 8 * 1024 * 1024

# Which group of the jobs sheet each job goes in. Anything not listed is DPS.
TANKS = {"Paladin", "Gladiator", "Warrior", "Marauder", "Dark Knight", "Gunbreaker"}
HEALERS = {"White Mage", "Conjurer", "Scholar", "Astrologian", "Sage"}
CRAFTERS = {"Carpenter", "Blacksmith", "Armorer", "Goldsmith", "Leatherworker", "Weaver", "Alchemist", "Culinarian"}
GATHERERS = {"Miner", "Botanist", "Fisher"}
SHEET_GROUPS = ["Tanks", "Healers", "DPS", "Crafters", "Gatherers"]

# The Lodestone's names for a few stats differ from the game's character
# screen. Tripped me up: the Lodestone says "Critical Hit Rate", the game
# says "Critical Hit". The tabs show how much each stat went up since the
# last tab by matching names, so they have to be the game's names.
STAT_NAMES = {"Critical Hit Rate": "Critical Hit"}


# ─── Reading the Lodestone ──────────────────────────────────────────────────

def character_id(link):
    """The character's number, from a Lodestone link or the number alone. None if neither."""
    link = (link or "").strip()
    m = re.search(r"/lodestone/character/(\d+)", link) or re.fullmatch(r"(\d+)", link)
    return m.group(1) if m else None


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def text(raw):
    """Turn a bit of the page into plain text: "Ul&#39;dah" becomes "Ul'dah"."""
    return html.unescape(raw).strip()


def job_name(lodestone_name):
    """The job's name as the game's Classes/Jobs screen shows it.

    The Lodestone writes a job and the class it grew from as
    "White Mage / Conjurer" (they share a level), and marks some jobs
    "Blue Mage (Limited Job)". The game just says "White Mage".
    """
    name = text(lodestone_name).split(" / ")[0]
    return re.sub(r"\s*\(Limited Job\)$", "", name)


def read_page(page):
    """Everything this script uses from the character's main Lodestone page."""
    page = re.sub(r"\s+", " ", page)  # one long line, so patterns don't trip on line breaks
    found = {}

    # Every job's level, in the page's order (tanks, healers, DPS, crafters,
    # gatherers). A job not started yet shows "-".
    found["jobs"] = [(job_name(n), int(lvl)) for n, lvl in
                     re.findall(r'<li><img [^>]*data-tooltip="([^"]+)">\s*(\d+)\s*</li>', page)]

    # The level of the job being worn ("LEVEL 62").
    m = re.search(r'class="character__class__data"><p>\s*LEVEL\s+(\d+)', page)
    found["level"] = int(m.group(1)) if m else None

    # HP and MP (GP for gatherers, CP for crafters).
    for kind, value in re.findall(r'character__param__text__(hp|mp|gp|cp)--[a-z-]+">[^<]*</p>\s*<span>(\d+)</span>', page):
        found[kind] = int(value)

    # The stats, in the same groups as the game's character screen. Each
    # group is a heading ("Offensive Properties") with a table under it.
    found["stats"] = []
    for heading, table in re.findall(r'<h3 class="heading--lead"><i[^>]*></i>([^<]+)</h3>\s*'
                                     r'<table class="character__param__list">(.*?)</table>', page):
        # Tripped me up: a table's last row is marked differently
        # (<th class="pb-0">), so a healer's Piety went missing until the
        # pattern allowed for that.
        rows = [(STAT_NAMES.get(text(n), text(n)), int(v)) for n, v in
                re.findall(r"<th[^>]*><span[^>]*>([^<]+)</span></th>\s*<td[^>]*>(\d+)</td>", table)]
        if rows:
            found["stats"].append((text(heading).replace(" Properties", ""), rows))

    # Each piece of gear has its own little page (the box that pops up when
    # you hover over it), numbered by slot. These are the slots being worn.
    found["slots"] = list(dict.fromkeys(re.findall(r'data-lazy_load_url="/lodestone/character/\d+/equipment/tooltip/(\d+)"', page)))

    m = re.search(r'class="character__detail__image"><a href="(https://[^"]+)"', page)
    found["picture"] = m.group(1) if m else None
    return found


def read_gear(box):
    """One piece of gear, from its pop-up box: name, slot, item level, defense, bonuses."""
    box = re.sub(r"\s+", " ", box)
    name = re.search(r'class="db-tooltip__item__name[^"]*">([^<]+)', box)
    category = re.search(r'class="db-tooltip__item__category">([^<]+)', box)
    if not name or not category:
        return None
    piece = {"name": text(name.group(1)), "category": text(category.group(1))}
    m = re.search(r'class="db-tooltip__item__level[^"]*">\s*Item Level (\d+)', box)
    if m:
        piece["item_level"] = int(m.group(1))
    # Defense and Magic Defense sit in two rows: the names, then the numbers.
    names = [text(n) for n in re.findall(r'class="db-tooltip__item_spec__name[^"]*">([^<]+)', box)]
    values = re.findall(r'class="db-tooltip__item_spec__value[^"]*"><strong[^>]*>([^<]+)', box)
    for n, v in zip(names, values):
        if n in ("Defense", "Magic Defense") and v.strip().isdigit():
            piece[n.lower().replace(" ", "_")] = int(v)
    bonuses = re.search(r'class="db-tooltip__basic_bonus">(.*?)</ul>', box)
    if bonuses:
        parts = [f"{text(n)} {text(v)}" for n, v in re.findall(r"<span>([^<]+)</span>([^<]+)</li>", bonuses.group(1))]
        if parts:
            piece["bonuses"] = ", ".join(parts)
    return piece


def slot_name(category):
    """The gear list's slot for a Lodestone category: weapons all say "Weapon"."""
    if re.search(r"'s (?:Arm|Arms|Grimoire|Primary Tool)$", category):
        return "Weapon"
    if category.endswith("Secondary Tool"):
        return "Off-hand"
    return category


def worn_job(gear):
    """Which job the gear is for.

    Tripped me up: the page shows the job's name as a picture of the
    words, not as text. So we work it out from the gear instead: a job
    has a soul crystal ("Soul of the White Mage"); a class without one
    goes by its weapon ("Two-handed Conjurer's Arm" is a Conjurer).
    """
    for piece in gear:
        m = re.fullmatch(r"Soul of the (.+)", piece["name"])
        if piece["category"] == "Soul Crystal" and m:
            return m.group(1)
    for piece in gear:
        m = re.fullmatch(r"(?:(?:One|Two)-handed )?(.+?)'s (?:Arm|Arms|Grimoire|Primary Tool)", piece["category"])
        if m:
            return m.group(1)
    return None


# ─── Changing the log ───────────────────────────────────────────────────────

def q(value):
    """A value written safely for the log's front matter.

    Text goes in double quotes (JSON's quoting is also YAML's), so names
    with colons or commas can't break the file. Numbers go as they are.
    """
    return str(value) if isinstance(value, int) else json.dumps(value, ensure_ascii=False)


def block_end(lines, start, indent):
    """The line just after the block starting at lines[start]: the next line
    indented by `indent` spaces or fewer (or the end)."""
    i = start + 1
    while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
        i += 1
    # Blank lines at the end belong to whatever comes next. Tripped me up:
    # counting them in put a new tab after the front matter's last line
    # break, so the closing "---" ended up on the tab's line.
    while i > start + 1 and not lines[i - 1].strip():
        i -= 1
    return i


def sheet_lines(jobs):
    """The jobs sheet: every started job, in its group, in the Lodestone's order."""
    groups = {g: [] for g in SHEET_GROUPS}
    for name, level in jobs:
        g = ("Tanks" if name in TANKS else "Healers" if name in HEALERS else
             "Crafters" if name in CRAFTERS else "Gatherers" if name in GATHERERS else "DPS")
        groups[g].append(f"        - {{name: {q(name)}, level: {level}}}")
    out = ["  sheet:"]
    for g in SHEET_GROUPS:
        out.append(f"    - group: {g}")
        out += ["      rows:"] + groups[g] if groups[g] else ["      rows: []"]
    return out


def snapshot_parts(found, gear, picture):
    """The lines of one tab, per part, so a tab missing a part can get just that part."""
    parts = {}
    if picture:
        parts["picture"] = [f"      picture: {picture}"]
    for kind in ("hp", "mp", "gp", "cp"):
        if kind in found:
            parts[kind] = [f"      {kind}: {found[kind]}"]
    if found["stats"]:
        stats = ["      stats:"]
        for group, rows in found["stats"]:
            stats += [f"        - group: {q(group)}", "          rows:"]
            stats += [f"            - {{name: {q(n)}, value: {v}}}" for n, v in rows]
        parts["stats"] = stats
    worn = [p for p in gear if p["category"] != "Soul Crystal"]
    if worn:
        lines = ["      gear:"]
        for p in worn:
            bits = [f"slot: {q(slot_name(p['category']))}", f"name: {q(p['name'])}"]
            bits += [f"{k}: {q(p[k])}" for k in ("item_level", "defense", "magic_defense", "bonuses") if k in p]
            lines.append("        - {" + ", ".join(bits) + "}")
        parts["gear"] = lines
    return parts


def update_log(fm, found, gear, job, today, picture_for):
    """Return (new front matter, what changed) after applying the Lodestone's news.

    fm is the log's front matter as text. picture_for() is asked for the
    picture's site path only when a tab needs one (it downloads it), so a
    picture is only downloaded when it'll be used.
    """
    lines = fm.split("\n")
    said = []
    char = next(i for i, l in enumerate(lines) if l.startswith("character:"))

    def find(key):
        end = block_end(lines, char, 0)
        return next((i for i in range(char + 1, end) if lines[i].startswith(f"  {key}:")), None)

    # 1. The jobs sheet.
    if found["jobs"]:
        new_sheet = sheet_lines([j for j in found["jobs"] if j[1] > 0])
        at = find("sheet")
        if at is None:
            at = block_end(lines, char, 0)
            lines[at:at] = new_sheet
            said.append("added the jobs sheet")
        elif lines[at:block_end(lines, at, 2)] != new_sheet:
            lines[at:block_end(lines, at, 2)] = new_sheet
            said.append("updated the jobs sheet")

    # 2 and 3. The tab for the job being worn.
    if not job or not found["level"]:
        return "\n".join(lines), said
    at = find("levels")
    if at is None:
        at = block_end(lines, char, 0)
        lines[at:at] = ["  levels:"]
    end = block_end(lines, at, 2)
    tabs = [i for i in range(at + 1, end) if lines[i].startswith("    - level:")]
    same = None
    highest = 0
    for n, start in enumerate(tabs):
        stop = tabs[n + 1] if n + 1 < len(tabs) else end
        body = "\n".join(lines[start:stop])
        m = re.search(r"^      class:\s*\"?([^\"\n]+?)\"?\s*$", body, re.MULTILINE)
        if not m or m.group(1) != job:
            continue
        level = int(re.match(r"    - level:\s*(\d+)", lines[start]).group(1))
        highest = max(highest, level)
        if level == found["level"]:
            same = (start, stop)

    if same:
        start, stop = same
        has = {k for k in ("picture", "hp", "mp", "gp", "cp", "stats", "gear")
               if any(l.startswith(f"      {k}:") for l in lines[start:stop])}
        picture = None if "picture" in has else picture_for()
        missing = {k: v for k, v in snapshot_parts(found, gear, picture).items() if k not in has}
        if missing:
            add = [l for k in ("picture", "hp", "mp", "gp", "cp", "stats", "gear") if k in missing for l in missing[k]]
            lines[stop:stop] = add
            said.append(f"filled in the {job} {found['level']} tab: " + ", ".join(k for k in missing))
    elif found["level"] > highest:
        parts = snapshot_parts(found, gear, picture_for())
        tab = [f"    - level: {found['level']}", f"      class: {q(job)}", f"      date: {today}"]
        tab += [l for k in ("picture", "hp", "mp", "gp", "cp", "stats", "gear") if k in parts for l in parts[k]]
        lines[end:end] = tab
        said.append(f"added a {job} {found['level']} tab")
    else:
        print(f"  The Lodestone shows {job} {found['level']}, but there's already a tab for level {highest}. "
              "It's probably not updated yet, so nothing was added.")
    return "\n".join(lines), said


# ─── Putting it together ────────────────────────────────────────────────────

def lodestone_log(repo):
    """The log whose character card follows the Lodestone, or None."""
    for path in sorted((repo / "_logs").glob("*.md")):
        if re.search(r"^  lodestone:\s*true\s*$", path.read_text(encoding="utf-8"), re.MULTILINE):
            return path
    return None


def picture_name(slug, job, level):
    return f"{slug}-{re.sub(r'[^a-z0-9]+', '-', job.lower()).strip('-')}-{level}.jpg"


def main():
    link = os.environ.get("LODESTONE_CHARACTER_LINK", "").strip()
    if not link:
        print("No Lodestone link saved (the LODESTONE_CHARACTER_LINK secret). Nothing to do.")
        return 0
    cid = character_id(link)
    if not cid:
        # A red cross in the Actions tab, so a mistyped secret gets noticed.
        print("The LODESTONE_CHARACTER_LINK secret isn't a link to a Lodestone character page "
              "(it should look like https://na.finalfantasyxiv.com/lodestone/character/<number>/).")
        return 1
    if os.environ.get("GITHUB_ACTIONS"):
        # Hide the character's number in the action's public log too, not
        # just the whole link (GitHub only hides the secret exactly as saved).
        print(f"::add-mask::{cid}")
    log = lodestone_log(REPO)
    if not log:
        print("No log has \"lodestone: true\" in its character section. Nothing to do.")
        return 0

    # Errors are described without the link, so the number can't leak.
    try:
        found = read_page(get(PAGE.format(id=cid))[0].decode("utf-8", "replace"))
        gear = []
        for slot in found["slots"]:
            time.sleep(1)  # one request a second, to be polite
            piece = read_gear(get(TOOLTIP.format(id=cid, slot=slot))[0].decode("utf-8", "replace"))
            if piece:
                gear.append(piece)
    except Exception as err:  # noqa: BLE001 (any failure: say so, change nothing)
        print(f"Couldn't read the Lodestone page ({type(err).__name__} {getattr(err, 'code', '')}). Nothing changed.")
        return 0
    if not found["stats"] and not found["jobs"]:
        print("The Lodestone page didn't look as expected (maybe they changed it). Nothing changed.")
        return 0

    job = worn_job(gear)
    today = datetime.now(site_timezone(REPO)).date().isoformat()

    def picture_for():
        """Download the full-body picture for this tab. Returns its site path, or None."""
        if not found["picture"] or not job:
            return None
        name = picture_name(log.stem, job, found["level"])
        if not (PICTURES / name).exists():
            try:
                body, ctype = get(found["picture"])
            except Exception as err:  # noqa: BLE001
                print(f"  Couldn't download the picture ({type(err).__name__}).")
                return None
            if not ctype.startswith("image/jpeg") or len(body) > MAX_PICTURE_BYTES:
                print("  The picture wasn't a JPEG under 8 MB. Left it out.")
                return None
            PICTURES.mkdir(parents=True, exist_ok=True)
            (PICTURES / name).write_bytes(body)
        return f"/assets/images/characters/{name}"

    whole = log.read_text(encoding="utf-8")
    _, fm, rest = whole.split("---", 2)
    new_fm, said = update_log(fm, found, gear, job, today, picture_for)
    if not said:
        print(f"Lodestone: {job or 'unknown job'} {found['level']}. Nothing new.")
        return 0
    log.write_text(f"---{new_fm}---{rest}", encoding="utf-8")
    for s in said:
        print(f"  {log.stem}: {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
