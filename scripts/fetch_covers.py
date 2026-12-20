#!/usr/bin/env python3
"""
fetch_covers.py: find a cover for every book, and every wish-listed game,
that doesn't have one yet.

WHERE COVERS COME FROM (all public, no keys)
 Books: Open Library (openlibrary.org), a free library catalogue. We search
        by title and author and take the first match that has a cover.
 Games: Steam first (its store search, then the tall "library" cover
        art), then Wikipedia (the game's page picture) for games that
        aren't on Steam, like Nintendo ones.

WHAT IT CHANGES
 It saves the picture as assets/images/covers/<log file name>.jpg and adds
 a "poster:" line to that log, the same line films and anime use, so the
 Board, the log page and Latest show it.

WHAT IT LEAVES ALONE
 - Anything that already has a poster.
 - Games played in seasons (Wild Rift) and games with a character card:
   they have their own pictures.
 - Films and anime: their syncs bring their own posters.

NOT FOUND?
 The log's name is written to scripts/.covers-not-found.txt, so the next
 run doesn't ask again (delete a line to make it try that one again).
 Tripped me up (nearly): without that list, ~50 indie Kindle books with no
 cover anywhere would be searched for again on every run.

BEING POLITE
 One request at a time, with a pause between them, as Open Library asks.

HOW IT RUNS
 On GitHub, in the "Fetch covers, portraits and genres" action, whenever a log changes.
 By hand: python scripts/fetch_covers.py [--limit 20]
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import title_match  # noqa: E402  (the shared "same title, typos and all?" check)

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "assets" / "images" / "covers"
NOT_FOUND = REPO / "scripts" / ".covers-not-found.txt"
USER_AGENT = "reads-covers/1.0 (+static site)"
PAUSE = 1.0
MAX_BYTES = 5 * 1024 * 1024


def get(url):
    time.sleep(PAUSE)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def get_json(url):
    return json.loads(get(url)[0])


def book_cover(title, author, _retry=False):
    """A cover link from Open Library, or None.

    The title is tidied first: "(7-book box set)" and similar notes in
    brackets are dropped, because the catalogue doesn't have them.
    """
    clean = re.sub(r"\s*\([^)]*\)", "", title).strip()
    params = {"title": clean, "limit": 5, "fields": "title,author_name,cover_i"}
    first_author = re.split(r"\s*(?:&|;|,| and )\s*", author or "")[0]
    if first_author and first_author.lower() not in ("various", "unknown"):
        params["author"] = first_author
    docs = get_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(params)).get("docs", [])
    for d in docs:
        if d.get("cover_i") and title_match.similarity(clean, d.get("title", "")) >= 0.6:
            return f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg"
    # Second try: a general search with title and author together, which is
    # more forgiving about how names are written ("C.M." vs "C. M."). Only
    # a book whose title AND author's surname match is accepted.
    surname = first_author.split()[-1].lower() if first_author else ""
    if surname and surname not in ("various", "unknown"):
        docs = get_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(
            {"q": f"{clean} {first_author}", "limit": 10, "fields": "title,author_name,cover_i"})).get("docs", [])
        for d in docs:
            names = " ".join(d.get("author_name") or []).lower()
            if d.get("cover_i") and surname in names and title_match.similarity(clean, d.get("title", "")) >= 0.7:
                return f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg"
    # Last try: a typo in the title ("The Hobit"). Wikipedia knows the real
    # spelling; search again with that, once.
    fixed = title_match.wikipedia_spelling(clean, "novel")
    if fixed and not _retry:
        return book_cover(fixed, author, _retry=True)
    return None


def exists(url):
    """True if the picture is really there (asked without downloading it)."""
    time.sleep(PAUSE)
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status == 200
    except urllib.error.HTTPError:
        return False


def game_cover(title):
    """A cover link: Steam's tall cover, then Wikipedia, then Steam's wide banner, or None.

    Tripped me up: a game that isn't out yet (Professor Layton and the New
    World of Steam) is on Steam but has no tall cover yet, so asking for one
    gave "not found". Now it checks first, and falls back.
    """
    items = get_json("https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(
        {"term": title, "cc": "us", "l": "en"})).get("items", [])
    steam = next((it for it in items if title_match.similarity(title, it.get("name", "")) >= 0.8), None)
    if steam:
        tall = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{steam['id']}/library_600x900.jpg"
        if exists(tall):
            return tall
    # pilicense=any: box art is never a "free" picture, and without this
    # Wikipedia only hands out free ones, so every game came back empty.
    # Tripped me up: Zelda and Danganronpa found their pages but no picture.
    def wiki(search):
        return get_json("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": f"{search} video game", "gsrlimit": 3,
            "prop": "pageimages", "piprop": "original", "pilicense": "any", "format": "json"}))
    data = wiki(title)
    if not (data.get("query") or {}).get("pages"):
        # Nothing found: follow Wikipedia's own "did you mean…?" spelling,
        # so "Danganrompa 2x2" still finds "Danganronpa 2×2".
        suggestion = title_match.wikipedia_spelling(title, "video game")
        if suggestion:
            data = wiki(suggestion)
            title = suggestion
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        src = (p.get("original") or {}).get("source", "")
        if src.startswith("https://") and title_match.similarity(title.replace("x", "×"), p.get("title", "").split(" (")[0].replace("x", "×")) >= 0.8:
            return src
    if steam:
        # Steam's own wide banner: the store page's picture, there for every game.
        details = get_json(f"https://store.steampowered.com/api/appdetails?appids={steam['id']}&filters=basic")
        header = ((details.get(str(steam["id"])) or {}).get("data") or {}).get("header_image")
        if header and header.startswith("https://"):
            return header
    return None


def read_front_matter(path):
    text = path.read_text(encoding="utf-8")
    head, sep, rest = text[4:].partition("\n---\n")
    fields = {}
    for line in head.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip().strip('"')
    return text, head, sep, rest, fields


def logs_needing_covers(repo):
    """(path, kind) for every log that should get a cover and has none yet."""
    skip = set(NOT_FOUND.read_text().split()) if NOT_FOUND.exists() else set()
    out = []
    for path in sorted((repo / "_logs").glob("*.md")):
        text, head, _, _, f = read_front_matter(path)
        if f.get("poster") or path.stem in skip:
            continue
        if f.get("type") == "book":
            out.append((path, "book"))
        elif f.get("type") == "game" and "seasons:" not in head and "character:" not in head:
            out.append((path, "game"))
    return out


def save_cover(url, slug):
    body, ctype = get(url)
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(ctype.split(";")[0].strip().lower())
    # Open Library sends a tiny blank picture when it has no cover; skip those.
    if not ext or len(body) < 1500 or len(body) > MAX_BYTES:
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{slug}{ext}").write_bytes(body)
    return f"/assets/images/covers/{slug}{ext}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Find covers for books and wish-listed games.")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many (0 = all)")
    args = parser.parse_args(argv)
    todo = logs_needing_covers(REPO)
    if args.limit:
        todo = todo[:args.limit]
    found = missing = 0
    for path, kind in todo:
        text, head, sep, rest, f = read_front_matter(path)
        try:
            url = book_cover(f.get("title", ""), f.get("creator", "")) if kind == "book" else game_cover(f.get("title", ""))
            poster = save_cover(url, path.stem) if url else None
        except Exception as err:  # noqa: BLE001 (one failure shouldn't stop the rest; it's tried again next run)
            print(f"  {path.stem}: couldn't check ({err})")
            continue
        if poster:
            head = head.rstrip("\n") + f"\nposter: {json.dumps(poster)}"
            path.write_text("---\n" + head + sep + rest, encoding="utf-8")
            found += 1
        else:
            with NOT_FOUND.open("a", encoding="utf-8") as fh:
                fh.write(path.stem + "\n")
            missing += 1
    print(f"Covers found: {found}. Not found (won't ask again): {missing}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
