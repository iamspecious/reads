#!/usr/bin/env python3
"""
fetch_series.py: say which series a book or show belongs to, and where in
it, so the site can show one series' books (or one show's seasons)
together, in order.

WHAT IT WRITES
 Two lines in the log, for example:
   series: "Throne of Glass"
   series_number: 5
 The site (_includes/series-list.html) puts logs with the same "series:"
 together, in "series_number" order.

WHERE IT COMES FROM
 Books: Wikidata (the free database behind Wikipedia; no key). A book only
   counts if its title AND its author match the log, because a title on
   its own can be anything.
   Tripped me up: asked by title alone, Wikidata said "The Martian" and
   "Odyssey" were in xkcd (they're also comic titles there), and that "The
   Voyage Home" was a Star Trek book.
 Anime and shows: nothing is looked up. Each season is already its own log
   ("Sword Art Online: Season 2"), so two or more logs with the same name
   once "Season 2" or "Part 1" is taken off are one series
   (fetch_genres.series_name, the same check that shares "Seinen" between
   seasons). The number is the season: "Season 3 Part 1" is 3.1, so it
   comes before Part 2, and a season with no number in its name is 1.
 By hand: Wikidata doesn't know every series (Stephen Fry's Greek myths
   and Pat Barker's Troy books aren't there), and some sequels don't say
   "Season 2" (Tokyo Ghoul √A). Write the two lines in the log yourself.
   A log that already has a "series:" line is never changed, so lines
   written by hand always win.

WHAT IT LEAVES ALONE
 - Logs that already have a "series:" line.
 - Books Wikidata has no series for. Their names go in
   scripts/.series-not-found.txt, so the next run doesn't ask again
   (delete a line to make it ask again). Most books aren't in a series,
   so that list is long, which is fine.
 - Films and games, for now.

HOW IT RUNS
 On GitHub, after each Bluesky sync and in the "Fetch covers, portraits
 and genres" action. By hand: python scripts/fetch_series.py
"""

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_covers  # noqa: E402  (shares its log reader)
import fetch_genres  # noqa: E402  (its polite Wikidata question, and series_name)
import title_match  # noqa: E402  (the shared "same title, typos and all?" check)

REPO = Path(__file__).resolve().parent.parent

# Titles per Wikidata question: enough to ask about every book in a few
# questions, few enough that one question never gets too long.
BATCH = 40


def not_found_file(repo):
    return repo / "scripts" / ".series-not-found.txt"


def as_number(text):
    """'5' -> 5, '3.1' -> 3.1, anything else (or nothing) -> None."""
    try:
        n = float(text)
    except (TypeError, ValueError):
        return None
    return int(n) if n.is_integer() else n


def season_number(title):
    """Where a season comes in its show: "Season 2" -> 2, "Season 3 Part 1"
    -> 3.1, "Part 2" alone -> 2, no number at all -> 1 (the first season
    usually has none: "SpyXFamily", then "Spyxfamily Season 2")."""
    season = re.search(r"(?i)\bseason\s*(\d+)", title or "")
    part = re.search(r"(?i)\b(?:part|cour)\s*(\d+)", title or "")
    if season and part:
        return as_number(f"{season.group(1)}.{part.group(1)}")
    if season or part:
        return int((season or part).group(1))
    return 1


def show_series(shows):
    """{log name: (series, number)} for the seasons of one show.

    shows: (log name, title, its "series:" if it has one) for every anime or
    show. A show with only one log isn't a series. A new season joins the
    name its show already has; otherwise the name comes from the first
    season's title, without its season.
    """
    groups = collections.defaultdict(list)
    for name, title, series in shows:
        groups[fetch_genres.series_name(title)].append((name, title, series))
    found = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        named = [series for _, _, series in members if series]
        first = min(members, key=lambda m: season_number(m[1]))
        series = named[0] if named else title_match.show_name(first[1])
        for name, title, existing in members:
            if not existing:
                found[name] = (series, season_number(title))
    return found


def wikidata_series(books, ask=None):
    """{log name: (series, number)} for the books Wikidata has in a series.

    books: (log name, title, author) for each book to look up.
    ask: how to ask Wikidata (fetch_genres.sparql); tests pass a pretend one.
    """
    ask = ask or fetch_genres.sparql
    found = {}
    for start in range(0, len(books), BATCH):
        part = books[start:start + BATCH]
        # json.dumps writes each title as a safely quoted string. "mul" means
        # "the same in every language": Wikidata keeps many names that way
        # instead of under "en" (see wikidata_by_title in fetch_genres.py).
        values = " ".join(f"{json.dumps(title)}@{lang}" for _, title, _ in part for lang in ("en", "mul"))
        rows = ask(f"""SELECT ?title ?authorLabel ?seriesLabel ?num WHERE {{
          VALUES ?title {{ {values} }}
          ?book rdfs:label|skos:altLabel ?title; wdt:P50 ?author; p:P179 ?st. ?st ps:P179 ?series.
          OPTIONAL {{ ?st pq:P1545 ?num. }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul". }} }}""")
        for name, title, author in part:
            matches = [r for r in rows
                       if r["title"]["value"] == title
                       and title_match.close_title(r["authorLabel"]["value"], author)
                       # A series with no English name comes back as its code ("Q123"): no use.
                       and not re.fullmatch(r"Q\d+", r["seriesLabel"]["value"])]
            # A numbered series first: a book can also be filed under a loose
            # "universe" with no numbers.
            matches.sort(key=lambda r: ("num" not in r, r["seriesLabel"]["value"]))
            if matches:
                best = matches[0]
                # "Earthsea series" -> "Earthsea": the site already says "Series" beside it.
                series = re.sub(r"(?i)\s+series$", "", best["seriesLabel"]["value"])
                found[name] = (series, as_number(best.get("num", {}).get("value")))
    return found


def add_series(path, series, number):
    """Write the "series:" (and "series_number:", if known) lines into a log,
    after its "tags:" and "genres:" lines so the catalogue lines sit together."""
    text, head, sep, rest, _ = fetch_covers.read_front_matter(path)
    lines = head.rstrip("\n").split("\n")
    at = len(lines)
    for i, line in enumerate(lines):
        if line.startswith(("tags:", "genres:")):
            at = i + 1
    new = ["series: " + json.dumps(series, ensure_ascii=False)]
    if number is not None:
        new.append(f"series_number: {number}")
    lines[at:at] = new
    path.write_text("---\n" + "\n".join(lines) + sep + rest, encoding="utf-8")


def main(repo=REPO, ask=None):
    not_found = not_found_file(repo)
    skip = set(not_found.read_text(encoding="utf-8").split()) if not_found.exists() else set()
    books, shows = [], []
    for path in sorted((repo / "_logs").glob("*.md")):
        _, head, _, _, f = fetch_covers.read_front_matter(path)
        has_series = re.search(r"^series:", head, re.MULTILINE) is not None
        if f.get("type") == "book":
            if not has_series and path.stem not in skip and f.get("title") and f.get("creator"):
                books.append((path.stem, f["title"], f["creator"]))
        elif f.get("type") in ("anime", "show"):
            shows.append((path.stem, f.get("title", ""), f.get("series") if has_series else None))

    found = show_series(shows)
    book_found = {}
    if books:
        try:
            book_found = wikidata_series(books, ask)
        except Exception as err:  # noqa: BLE001 (Wikidata being busy just means next time)
            print(f"Couldn't ask Wikidata ({err}). The books wait for the next run.")
            book_found = None
    for name, (series, number) in sorted({**found, **(book_found or {})}.items()):
        add_series(repo / "_logs" / f"{name}.md", series, number)
        print(f"  {name}: {series}" + (f" #{number}" if number is not None else ""))
    if book_found is not None:
        missing = [name for name, _, _ in books if name not in book_found]
        if missing:
            with not_found.open("a", encoding="utf-8") as fh:
                fh.write("".join(name + "\n" for name in missing))
        print(f"Books: {len(book_found)} in a series, {len(missing)} not (won't ask again).")
    print(f"Show seasons grouped: {len(found)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
