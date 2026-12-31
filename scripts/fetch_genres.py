#!/usr/bin/env python3
"""
fetch_genres.py: give every film, anime, game and book its genres (Thriller,
Comedy, Sci-fi, Shonen…), looked up by itself, so Spec never has to research
or type them while posting on Bluesky.

WHERE GENRES COME FROM (all public, no keys)
 Anime:  AniList (the same place the cover art comes from). Its genres, plus
         who the show is made for ("Shonen", "Shojo", "Seinen", "Josei"),
         which goes first.
 Films:  Wikidata (the free database behind Wikipedia). Letterboxd's feed
         says which film it is (its TMDB number, saved as "tmdb:" in the
         log), and Wikidata knows that number, so the match is exact. Films
         without that number are looked up by title and year instead.
 Games:  Wikidata, by title.
 Books:  Open Library's subject list, by title and author.

WHY THE NAMES ARE TIDIED
 The sources use long or odd labels ("science fiction film", "Fiction,
 science fiction, action & adventure", "Shounen"). GENRE_WORDS below turns
 them into short, plain ones ("Sci-fi", "Shonen"). Anything not on that list
 is left out, so place names, awards and "Large type books" never show up.

WHAT IT CHANGES
 It adds a "genres:" line to the log, e.g. genres: ["Drama", "Mystery"].
 That's a separate line from "tags:", so Spec's own tags are never touched.

WHAT IT LEAVES ALONE
 - Logs that already have a "genres:" line (delete the line to look again).
 - Books Spec already tagged with genres (from the reading list): Spec's own
   words beat a catalogue's guess, so those show as they are.
 - Everything else in the log. Wild Rift, for example, only gets a
   "genres:" line; its seasons and sessions are never touched.

NOT FOUND?
 The log's name goes in scripts/.genres-not-found.txt, so the next run
 doesn't ask again (delete a line to make it try again).

HOW IT RUNS
 On GitHub, after every Bluesky and Letterboxd sync, and in the "Fetch
 portraits" action. By hand: python scripts/fetch_genres.py [--limit 20]
"""

import argparse
import collections
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_covers  # noqa: E402  (shares its log reader)
import title_match  # noqa: E402  (the shared "same title, typos and all?" check)

REPO = Path(__file__).resolve().parent.parent
NOT_FOUND = REPO / "scripts" / ".genres-not-found.txt"
USER_AGENT = "reads-genres/1.0 (+static site)"
PAUSE = 1.0
MOST = 4  # at most this many genres per log, so the chips stay tidy

# The plain genre names, and the words in a source's label that mean them.
# Checked in this order; one label can give two ("romantic comedy" gives
# Romance and Comedy). Words are matched as whole words, so "war" never
# matches "award".
GENRE_WORDS = [
    ("Sci-fi", ["science fiction", "sci-fi", "space opera", "cyberpunk"]),
    ("Fantasy", ["fantasy", "romantasy", "isekai", "fairy tale", "fairy-tale"]),
    ("Romance", ["romance", "romantic", "romantasy", "love story", "love triangle"]),
    ("Comedy", ["comedy", "comedic", "humor", "humour", "humorous", "satire", "parody"]),
    ("Horror", ["horror"]),
    ("Thriller", ["thriller", "thrillers", "suspense"]),
    ("Mystery", ["mystery", "mysteries", "detective", "whodunit"]),
    ("Crime", ["crime"]),
    ("Drama", ["drama"]),
    ("MMORPG", ["massively multiplayer online role-playing"]),
    ("MOBA", ["multiplayer online battle arena"]),
    ("RPG", ["role-playing", "role playing"]),
    ("Visual novel", ["visual novel"]),
    ("Puzzle", ["puzzle"]),
    # Games only: "simulation game" and not plain "simulation", because Open
    # Library has book subjects like "Computer simulation" that aren't a genre.
    # Tripped me up: Animal Crossing: New Horizons got no genres, because its
    # only Wikidata genre, "life simulation game", matched nothing here.
    ("Simulation", ["simulation game", "simulation video game", "management simulation"]),
    ("Action", ["action", "action-adventure"]),
    ("Adventure", ["adventure", "action-adventure"]),
    ("Dystopian", ["dystopia", "dystopian", "dystopias", "post-apocalyptic"]),
    ("Supernatural", ["supernatural", "paranormal", "ghost"]),
    ("Historical", ["historical", "period piece"]),
    ("War", ["war"]),
    ("Biography", ["biographical", "biography", "memoir", "autobiography"]),
    ("Coming of age", ["coming-of-age", "coming of age"]),
    ("Slice of life", ["slice of life"]),
    ("Family", ["children's", "family"]),
    ("Young adult", ["young adult", "juvenile fiction"]),
    ("Musical", ["musical"]),
    ("Documentary", ["documentary"]),
    ("Sports", ["sports", "sport"]),
    ("Western", ["western"]),
    ("Christmas", ["christmas"]),
    ("Noir", ["noir"]),
    ("Poetry", ["poetry", "poems"]),
    ("Classic", ["classic", "classics"]),
    ("Literary", ["literary fiction"]),
    ("Graphic novel", ["graphic novel", "graphic novels", "comics"]),
    ("Short stories", ["short stories"]),
    ("Mythology", ["mythology", "myths", "greek mythology"]),
    ("Cozy", ["cozy", "cosy"]),
    ("Non-fiction", ["nonfiction", "non-fiction"]),
]

# AniList's own names, made plain. Its genres are already short ("Action",
# "Drama"), so most stay as they are; these few change.
ANILIST_NAMES = {
    "Sci-Fi": "Sci-fi", "Slice of Life": "Slice of life", "Mahou Shoujo": "Magical girl",
    "Shounen": "Shonen", "Shoujo": "Shojo", "Seinen": "Seinen", "Josei": "Josei", "Kids": "Kids",
    "Ecchi": None, "Hentai": None,  # left out on purpose
}

# Book tags that are about Spec's lists, not the book's genre. A book whose
# tags are only these still gets genres looked up.
LIST_TAGS = {"To buy", "Fiction"}


def get_json(url, body=None, headers=None):
    """Ask a source, politely. If it says "too busy" (429), has a hiccup
    (502, 503) or the connection drops, wait a little and ask again, twice
    at most.
    Tripped me up: Wikidata said 429 halfway through the first full run,
    and later Open Library dropped the connection three times in a row."""
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    for attempt in range(3):
        time.sleep(PAUSE * (1 + attempt * 10))
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code not in (429, 502, 503) or attempt == 2:
                raise
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == 2:  # a dropped connection: try again, like a hiccup
                raise


def plain_genres(labels, count_hits=False):
    """Turn a source's labels into plain genre names, best first.

    count_hits: for books. Open Library lists many overlapping subjects, so a
    genre named by more subjects comes first ("Science fiction", "Fiction,
    science fiction, …" -> Sci-fi beats a single "Adventure fiction").
    """
    hits = collections.Counter()
    first_seen = {}
    for i, label in enumerate(labels):
        low = (label or "").lower()
        # A bookshop shelf name, not the book's genre: "Science Fiction &
        # Fantasy" is where The Martian is shelved, but it isn't fantasy.
        low = re.sub(r"science fiction\s*(?:&|and)?\s*fantasy", "science fiction", low)
        low = low.replace("romantasy", "romance fantasy")
        for name, words in GENRE_WORDS:
            found = False
            for w in words:
                # "s?" lets a plural count too: "Fairy tales" is "fairy tale".
                # Tripped me up: Fierce Fairytales said "Fairy tales" and
                # got no genre, because only "fairy tale" was on the list.
                pattern = rf"(?<![a-z]){re.escape(w)}s?(?![a-z])"
                if re.search(pattern, low):
                    found = True
                    # Used up: "massively multiplayer online role-playing"
                    # is MMORPG, and mustn't also count as plain RPG.
                    low = re.sub(pattern, " ", low)
            if found:
                hits[name] += 1
                first_seen.setdefault(name, i)
    order = sorted(hits, key=lambda n: (-hits[n], first_seen[n]) if count_hits else (first_seen[n], 0))
    if "MMORPG" in order and "RPG" in order:
        order.remove("RPG")  # an MMORPG is already an RPG; saying both is noise
    return order[:MOST]


# --- Anime --------------------------------------------------------------

def anime_genres(anilist_url):
    """Genres for the show on that AniList page; who it's made for goes first.

    Tripped me up: AniList keeps "Shounen" in its tags (category
    "Demographic"), not in its genres, so both have to be read.
    """
    m = re.search(r"/anime/(\d+)", anilist_url or "")
    if not m:
        return []
    tags = "tags{name category rank}"
    query = ("query($id:Int){Media(id:$id){genres " + tags +
             " relations{edges{relationType node{" + tags + "}}}}}")
    body = json.dumps({"query": query, "variables": {"id": int(m.group(1))}}).encode()
    media = get_json("https://graphql.anilist.co", body, {"Content-Type": "application/json"}).get("data", {}).get("Media") or {}

    def demographic(tag_list):
        # Rank is how sure AniList's users are; 60 or more is a clear yes.
        return [ANILIST_NAMES.get(t["name"], t["name"]) for t in tag_list or []
                if (t.get("category") or "").startswith("Demographic") and (t.get("rank") or 0) >= 60]

    out = demographic(media.get("tags"))
    if not out:
        # Later seasons often aren't marked, though the show is the same.
        # The manga it's based on (SOURCE) or the season before (PREQUEL)
        # usually is.
        # Tripped me up: Apothecary Season 2 said Seinen, Season 1 said nothing.
        for edge in (media.get("relations") or {}).get("edges") or []:
            if edge.get("relationType") in ("SOURCE", "PREQUEL", "PARENT"):
                out = demographic((edge.get("node") or {}).get("tags"))
                if out:
                    break
    for g in media.get("genres") or []:
        out.append(ANILIST_NAMES.get(g, g))
    seen = []
    for g in out:
        if g and g not in seen:
            seen.append(g)
    return seen[:MOST]


# --- Films and games (Wikidata) -----------------------------------------

def sparql(query):
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": query, "format": "json"})
    return get_json(url).get("results", {}).get("bindings", [])


def wikidata_by_tmdb(tmdb):
    rows = sparql(f'SELECT ?gLabel WHERE {{ ?f wdt:P4947 "{int(tmdb)}". ?f wdt:P136 ?g. '
                  'SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul". } }')
    return [r["gLabel"]["value"] for r in rows]


def wikidata_by_title(title, kind, year=None):
    """(Wikidata's name for it, its genre labels) for a title, or (None, []).

    kind: "film" or "game". Wikidata's own search puts likely matches first,
    and only things that really are a film (or a video game) count. For a
    film, its year has to match too, so a remake can't stand in. The name
    must be the title, or near it (title_match.close_title), so a search for one thing
    can never hand back a different thing's genres.
    """
    # "Any kind of film": Wikidata files many films under a narrower kind
    # ("anime film", "animated feature film"), which is itself a kind of
    # film. wdt:P31/wdt:P279* means "is a…, or a kind of…".
    # Tripped me up: Spirited Away is an "anime film", so asking only for
    # "film" never found it.
    what = {"film": "wd:Q11424", "game": "wd:Q7889"}[kind]
    safe = re.sub(r'["\\]', "", title)
    year_rule = f"?f wdt:P577 ?d. FILTER(YEAR(?d) = {int(year)})" if year and str(year).isdigit() else ""
    # Names come from rdfs:label (the main name) and skos:altLabel (other
    # names it goes by), asked for directly.
    # "mul" means "the same in every language": Wikidata now keeps many
    # names that way instead of under "en".
    # Tripped me up: Disco Elysium's name is only under "mul", so asking for
    # English alone gave back "Q71693825" instead of a name.
    rows = sparql(f'''SELECT ?f ?n ?name ?gLabel WHERE {{
      SERVICE wikibase:mwapi {{ bd:serviceParam wikibase:api "EntitySearch"; wikibase:endpoint "www.wikidata.org";
        mwapi:search "{safe}"; mwapi:language "en". ?f wikibase:apiOutputItem mwapi:item. ?n wikibase:apiOrdinal true. }}
      ?f wdt:P31/wdt:P279* {what}. {year_rule} ?f wdt:P136 ?g.
      ?f rdfs:label|skos:altLabel ?name. FILTER(LANG(?name) IN ("en", "mul"))
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul". }} }} ORDER BY ?n''')
    order, names, labels = [], {}, {}
    for r in rows:
        f = r["f"]["value"]
        if f not in order:
            order.append(f)
        names.setdefault(f, [])
        labels.setdefault(f, [])
        if r["name"]["value"] not in names[f]:
            names[f].append(r["name"]["value"])
        if r["gLabel"]["value"] not in labels[f]:
            labels[f].append(r["gLabel"]["value"])
    for f in order:
        # names[f][0] isn't always the main name, so the best match wins.
        name = title_match.closest_title(title, names[f])
        if name:
            return name, labels[f]
    return None, []


def search_with_spelling_fix(title, kind, hint, year=None):
    """wikidata_by_title, and if that finds nothing, again with Wikipedia's
    spelling of the title (title_match.wikipedia_spelling).
    Tripped me up: "Danganrompa 2x2" (one letter off) found nothing, though
    its cover had been found fine. Now both use the same typo check."""
    name, labels = wikidata_by_title(title, kind, year)
    if not labels:
        fixed = title_match.wikipedia_spelling(title, hint)
        if fixed:
            name, labels = wikidata_by_title(fixed, kind, year)
    return name, labels


def film_genres(fields):
    labels = wikidata_by_tmdb(fields["tmdb"]) if fields.get("tmdb", "").isdigit() else []
    if not labels:
        labels = search_with_spelling_fix(fields.get("title", ""), "film", "film", fields.get("year"))[1]
    return plain_genres(labels)


def game_genres(fields, path=None):
    """Genres for a game. If Spec's title was a small typo of the real name
    ("Danganrompa 2x2"), the log's title is corrected too, the same as anime
    already does with AniList's name."""
    title = fields.get("title", "")
    tries = [title]
    if ":" in title:
        # "Disco Elysium: Final Cut" is an edition; the game itself is
        # "Disco Elysium".
        tries.append(title.split(":")[0])
    else:
        # "The Legend of Zelda Ocarina of Time" is "…Zelda: Ocarina of Time".
        # Wikidata's search can't see past a missing colon.
        words = title.split()
        tries += [" ".join(words[:cut]) + ": " + " ".join(words[cut:]) for cut in range(len(words) - 2, 1, -1)]
    name, labels = None, []
    for t in tries:
        name, labels = search_with_spelling_fix(t, "game", "video game") if t == title else wikidata_by_title(t, "game")
        if labels:
            break
    if path and name and labels and not title_match.same_title(title, name) and title_match.close_title(title, name):
        correct_title(path, name)
    return plain_genres(labels)


def correct_title(path, name):
    """Swap the log's title for the real name. Only the title line changes."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^title:.*$", lambda _: "title: " + json.dumps(name, ensure_ascii=False), text, count=1)
    path.write_text(text, encoding="utf-8")
    print(f"  {path.stem}: title -> {name} (a small typo, fixed from Wikidata)")


# --- Books (Open Library) -----------------------------------------------

def book_genres(fields, repo=REPO):
    """Genres for a book, best source first:
     1. Open Library's subjects, from EVERY edition it lists with this title.
        Tripped me up: The Tainted Cup's first edition only said "American
        literature"; the second one said Fantasy and Mystery.
     2. If Open Library doesn't know the title at all, maybe it's a typo:
        Wikipedia's spelling of it, then Open Library again, once.
     3. If there's still nothing: what Spec's own other books by the same
        author have in common (same_author_genres).
    """
    title = re.sub(r"\s*\([^)]*\)", "", fields.get("title", "")).strip()
    author = re.split(r"\s*(?:&|;|,| and )\s*", fields.get("creator", ""))[0]
    params = {"title": title, "limit": 5, "fields": "title,subject"}
    if author and author.lower() not in ("various", "unknown"):
        params["author"] = author
    docs = get_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(params)).get("docs", [])
    editions = [d for d in docs if title_match.similarity(title, d.get("title", "")) >= 0.6]
    genres = plain_genres([s for d in editions for s in d.get("subject") or []], count_hits=True)
    if not editions and not fields.get("_retry"):
        fixed = title_match.wikipedia_spelling(title, "novel")
        if fixed:
            return book_genres(dict(fields, title=fixed, _retry=True), repo)
    return genres or same_author_genres(fields, repo)


def same_author_genres(fields, repo):
    """Genres borrowed from Spec's other books by the same author.

    Only when Spec has at least two other books by them with genres, and
    only the genres at least half of those books share, so one odd book
    can't decide. Spec's own tags count first (Spec's own words), then
    looked-up genres.
    Tripped me up: A Court of Splintered Harmony was too new for Open
    Library to have any subjects, though all five of Spec's other Sarah J.
    Maas books say Fantasy.
    """
    author = title_match.title_key(fields.get("creator"))
    if not author or author in ("various", "unknown"):
        return []
    counts = collections.Counter()
    books = 0
    for path in sorted((repo / "_logs").glob("*.md")):
        text, head, _, _, f = fetch_covers.read_front_matter(path)
        if (f.get("type") != "book" or title_match.title_key(f.get("creator")) != author
                or title_match.same_title(f.get("title"), fields.get("title"))):
            continue
        names = [t for t in tags_of(head) if t not in LIST_TAGS] or genres_of(head)
        if names:
            books += 1
            counts.update(set(names))
    if books < 2:
        return []
    return [g for g, n in counts.most_common() if n * 2 >= books][:MOST]


# --- Choosing logs and writing the line ---------------------------------

def list_line(head, name):
    """The list on a log's "tags:" or "genres:" line, e.g. ["Fantasy"].
    An empty list if the line is missing or can't be read."""
    m = re.search(rf"^{name}:\s*(\[.*\])\s*$", head, re.MULTILINE)
    try:
        return json.loads(m.group(1)) if m else []
    except ValueError:
        return []


def tags_of(head):
    return list_line(head, "tags")


def genres_of(head):
    return list_line(head, "genres")


def try_again(repo, slug):
    """Take a log off the "not found, won't ask again" list, so the next run
    looks it up again. Called when a log gains something that makes a better
    lookup, like a film's TMDB number once Spec logs it on Letterboxd.
    Tripped me up: John Wick Chapter 2 started from Bluesky with no TMDB
    number, a search by its title found nothing, and the log went on the
    list. When Letterboxd then gave it the number, it was never tried again.
    """
    path = repo / "scripts" / ".genres-not-found.txt"
    if not path.exists():
        return
    names = path.read_text(encoding="utf-8").split()
    if slug in names:
        path.write_text("".join(name + "\n" for name in names if name != slug), encoding="utf-8")


def logs_needing_genres(repo):
    """(path, kind) for every log that should get genres and has none yet."""
    skip = set(NOT_FOUND.read_text().split()) if NOT_FOUND.exists() else set()
    out = []
    for path in sorted((repo / "_logs").glob("*.md")):
        text, head, _, _, f = fetch_covers.read_front_matter(path)
        if path.stem in skip or re.search(r"^genres:", head, re.MULTILINE):
            continue
        kind = f.get("type")
        if kind == "book":
            if all(t in LIST_TAGS for t in tags_of(head)):
                out.append((path, kind))
        elif kind == "game":
            out.append((path, kind))
        elif kind in ("anime", "show"):
            if f.get("anilist"):
                out.append((path, "anime"))
        elif kind == "film":
            out.append((path, kind))
    return out


def add_genres(path, genres):
    text, head, sep, rest, f = fetch_covers.read_front_matter(path)
    line = "genres: " + json.dumps(genres, ensure_ascii=False)
    lines = head.rstrip("\n").split("\n")
    # Put it right after "tags:" so the two sit together; at the end if there's no tags line.
    at = next((i + 1 for i, l in enumerate(lines) if l.startswith("tags:")), len(lines))
    lines.insert(at, line)
    path.write_text("---\n" + "\n".join(lines) + sep + rest, encoding="utf-8")


DEMOGRAPHICS = ("Shonen", "Shojo", "Seinen", "Josei", "Kids")


def series_name(title):
    """The show's name without "Season 2", "Part 1" and so on, so every
    season of one show can be grouped together."""
    t = title_match.show_name(title)
    return title_match.title_key(t.replace("’", "'").replace("'s ", "s "))


def share_demographics(repo):
    """If one season of a show says "Seinen", every season gets it.

    AniList marks some seasons and not others, which would look odd side by
    side on the Board. Nothing is looked up here: it only copies between
    Spec's own logs. Returns how many logs changed.
    """
    logs = []
    for path in sorted((repo / "_logs").glob("*.md")):
        text, head, sep, rest, f = fetch_covers.read_front_matter(path)
        if f.get("type") in ("anime", "show") and genres_of(head):
            logs.append((path, series_name(f.get("title")), genres_of(head)))
    known = {}
    for _, series, genres in logs:
        for g in genres:
            if g in DEMOGRAPHICS:
                known.setdefault(series, g)
    changed = 0
    for path, series, genres in logs:
        if series in known and not any(g in DEMOGRAPHICS for g in genres):
            new = ([known[series]] + genres)[:MOST]
            text = path.read_text(encoding="utf-8")
            text = re.sub(r"(?m)^genres:.*$", lambda _: "genres: " + json.dumps(new, ensure_ascii=False), text, count=1)
            path.write_text(text, encoding="utf-8")
            changed += 1
    return changed


# Anime and films only need the log's own details. Games and books are
# called by name in main(), because they also need the log's file (a game
# can have its title's typo fixed) or the whole site (a book can borrow
# from Spec's other books).
LOOKUP = {"anime": lambda f: anime_genres(f.get("anilist")), "film": film_genres}


def main(argv=None, repo=REPO):
    parser = argparse.ArgumentParser(description="Look up genres for films, anime, games and books.")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many (0 = all)")
    args = parser.parse_args(argv)
    todo = logs_needing_genres(repo)
    if args.limit:
        todo = todo[:args.limit]
    found = missing = 0
    for path, kind in todo:
        f = fetch_covers.read_front_matter(path)[4]
        try:
            if kind == "game":
                genres = game_genres(f, path)  # may also fix a typo in the title
            elif kind == "book":
                genres = book_genres(f, repo)  # may borrow from Spec's own books
            else:
                genres = LOOKUP[kind](f)
        except Exception as err:  # noqa: BLE001 (one failure shouldn't stop the rest; it's tried again next run)
            print(f"  {path.stem}: couldn't check ({err})")
            continue
        if genres:
            add_genres(path, genres)
            print(f"  {path.stem}: {', '.join(genres)}")
            found += 1
        else:
            with NOT_FOUND.open("a", encoding="utf-8") as fh:
                fh.write(path.stem + "\n")
            missing += 1
    shared = share_demographics(repo)
    print(f"Genres found: {found}. Not found (won't ask again): {missing}. Seasons given their show's audience: {shared}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
