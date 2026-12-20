#!/usr/bin/env python3
"""
fuzzy.py: the ONE place that decides whether two titles are "the same thing",
even with a small typo. Every script that matches a title uses this, so a
slip like "Danganrompa" for "Danganronpa" is handled the same way for books,
games, films and anime.

WHY ONE PLACE
 Each script used to have its own copy of this check, and they'd drifted
 apart: anime forgave typos when looking up covers, but game genres didn't,
 so "Danganrompa 2x2" got a cover and no genres.
 Tripped me up: that's exactly what happened, and Spec spotted it.

THE RULES (the same everywhere)
 - same():  identical once capitals, spaces and punctuation are ignored.
            "×" counts as "x", "&" as "and", and "Cour 2" as "Part 2".
 - near():  at least 90% alike AND the same numbers in the same order. So
            "Danganrompa 2x2" is near "Danganronpa 2×2", but "Season 2" is
            never near "Season 3" (they're 96% alike, but the numbers differ).
 - did_you_mean(): when a search finds nothing, ask Wikipedia's search for
            its "did you mean…?" spelling, which knows real titles.
            "Danganrompa 2x2" -> "danganronpa 2x2". Only a suggestion that is
            near() what Spec typed is used, so it can't wander off to a
            different thing.
"""

import difflib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "reads-site/1.0 (+static site)"
PAUSE = 1.0
CUTOFF = 0.9


# Roman numerals count as numbers too, so "Final Fantasy XI" is never near
# "Final Fantasy XIV", and "Kingdom Hearts IV" matches "Kingdom Hearts 4".
# "I", "V" and "X" alone are left out: they're everyday words and letters
# ("I Can't Understand…", "Hunter x Hunter").
# Tripped me up: "Final Fantasy Online" (Spec's name for FFXIV) came out
# 95% alike "Final Fantasy XI Online", a different game.
ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "xi": "11",
         "xii": "12", "xiii": "13", "xiv": "14", "xv": "15", "xvi": "16", "xvii": "17", "xviii": "18"}


def roman_to_digits(t):
    """"Kingdom Hearts IV" -> "kingdom hearts 4", so either way of writing it matches."""
    words = re.findall(r"[a-z0-9]+|[^a-z0-9]+", (t or "").lower().replace("×", "x"))
    return "".join(ROMAN.get(w, w) for w in words)


def key(t):
    """A title squashed for comparing: lowercase letters and numbers only."""
    t = roman_to_digits(t).replace("&", " and ")
    t = re.sub(r"\bcour\b", "part", t)  # AniList's "Cour 2" is Spec's "Part 2"
    return re.sub(r"[^a-z0-9]+", "", t)


def numbers(t):
    """The numbers in a title, in order, Roman numerals turned into digits."""
    return re.findall(r"\d+", key(t))


def alike(a, b):
    """How alike two titles are, from 0 (nothing alike) to 1 (the same)."""
    return difflib.SequenceMatcher(None, key(a), key(b)).ratio()


def same(a, b):
    return bool(key(a)) and key(a) == key(b)


def near(a, b, cutoff=CUTOFF):
    """The same title, or within a small typo, with the same numbers."""
    if same(a, b):
        return True
    if not key(a) or not key(b) or numbers(a) != numbers(b):
        return False
    return same(a, b) or alike(a, b) >= cutoff


def closest(title, names, cutoff=CUTOFF):
    """The name in names that is the same as title, else the nearest one
    that is near() it, else None."""
    names = [n for n in names if n]
    exact = next((n for n in names if same(title, n)), None)
    if exact:
        return exact
    close = [n for n in names if near(title, n, cutoff)]
    return max(close, key=lambda n: alike(title, n)) if close else None


def _get_json(url):
    """Ask Wikipedia, politely: a pause first, and if it says "too busy"
    (429), wait and ask again, twice at most."""
    for attempt in range(3):
        time.sleep(PAUSE * (1 + attempt * 10))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code not in (429, 502, 503) or attempt == 2:
                raise
    return {}


def did_you_mean(title, hint=""):
    """The right spelling of a title, from Wikipedia's search, or None.

    hint: a word or two that says what kind of thing it is ("video game",
    "film", "novel"), so the search looks in the right place. It's taken
    off again before the answer comes back.

    Two ways Wikipedia can help:
     1. Its "did you mean…?" suggestion ("Danganrompa" -> "danganronpa").
     2. Its top result, when that's near() the title ("Kingdom Heart IV"
        -> "Kingdom Hearts IV").
    Either way the answer must be near() what Spec typed.
    """
    search = f"{title} {hint}".strip()
    data = _get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": search, "srinfo": "suggestion",
        "srlimit": 5, "format": "json"}))
    q = data.get("query") or {}
    suggestion = (q.get("searchinfo") or {}).get("suggestion")
    if suggestion and hint:
        suggestion = re.sub(rf"\s*{re.escape(hint.lower())}\s*$", "", suggestion, flags=re.IGNORECASE)
    # Wikipedia page names add a note in brackets ("Spirited Away (film)").
    results = [re.sub(r"\s*\([^)]*\)\s*$", "", r.get("title", "")) for r in q.get("search") or []]
    for answer in [suggestion] + results:
        if answer and near(title, answer) and not same(title, answer):
            return answer
    return None
