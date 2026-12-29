#!/usr/bin/env python3
"""
discover_shows.py: start a show's log (anime mostly) from a review Spec
posts on the films Bluesky account, so it looks like a Letterboxd film.

WHY
 Letterboxd doesn't do anime, so Spec reviews shows on Bluesky instead:
 on animebyspec.bsky.social (earlier ones on filmbyspec.bsky.social, which
 is still checked). This turns those posts into the same
 kind of page a Letterboxd film gets: poster, stars, "Watched".

THE SHAPE OF A REVIEW POST
 A top post (not a reply) that starts like this:
     The Apothecary Diaries Season 2      <- title
     3/5                                  <- score, or TBD while watching
     Crunchyroll                          <- where it was watched
     Release date: 2025                   <- a year
     (the review…)
 "Undecided" (or "Unrated", "No rating") in place of the score means
 watched, with no stars on purpose.
 The score can also sit on the title line ("Love is like a cocktail 3/5
 stars"). What makes it a review, so ordinary posts are never picked up:
 a score ("x/5") or "TBD" in the first two lines, AND a year in the first
 five lines.
 Tripped me up: the first real posts used both layouts, and three different
 year lines ("2026", "Release date:  2025", "Release Year: 2023").
 One exception: a show already on the watch list doesn't need the year,
 because its card has one. A review of it with no year still moves the card.
 Tripped me up: Spec's SpyXFamily TBD post said "Release Date: " with the
 year left off, so it was skipped, and 40 episode replies never came in.

A WRONG YEAR IS FIXED
 If the title is an exact match for a show on AniList, AniList's year is
 used on the site (the post itself stays as Spec wrote it). So "Attack on
 Titan … Release: 2019" shows as 2013, with the first season's art.

WHAT IT DOES FOR EACH NEW ONE
 1. Writes _logs/<title>.md: type anime (or show, if AniList doesn't know
    it, so not anime), the year, where it was watched (as
    a tag), the thread link, and either
      - status finished, rating, finished: the day of the post (a score), or
      - status reading, shown as "Watching" (TBD).
 2. Finds the show's cover art on AniList (a big public anime database,
    no key needed) and downloads it into assets/images/films/, so the
    show gets a poster like a film. If AniList has no match (a live-action
    show, say), the show simply has no poster.
 3. Then the normal Bluesky sync brings in the whole thread: the review
    post and all the replies under it.
 A TBD show finishes by itself later when a reply in its thread has a
 score like "4/5" (see close_books.py).

HOW IT RUNS
 Called by sync_bluesky.py at the start of every sync, on GitHub.
 By hand: python scripts/discover_shows.py --dry-run
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import discover_books
import title_match  # the shared "is this the same title, typos and all?" check
import discover_games
import import_bluesky as imp
import sync_letterboxd  # films: a watch-list post on the films account starts a film card

REPO = Path(__file__).resolve().parent.parent
ANILIST = "https://graphql.anilist.co"
USER_AGENT = "reads-show-reviews/1.0 (+static site)"
MAX_POSTER = 5 * 1024 * 1024
# Seconds to wait before each question to AniList (see ask_anilist).
ANILIST_PAUSE = 1.0

SCORE_RE = re.compile(r"(?<![\d./])([0-5](?:\.\d{1,2})?)\s*/\s*5(?![\d/])")
TBD_RE = re.compile(r"\bTBD\b", re.IGNORECASE)
# Watched, but deliberately no stars ("March Comes In Like A Lion: Undecided").
# Different from TBD, which means still watching.
# Tripped me up: at first only a score or TBD counted, so Spec's
# "Undecided" review was skipped entirely.
UNRATED_RE = re.compile(r"^\s*(undecided|unrated|no rating|not rated)\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")


# "Wishlist: <title>" or "Watchlist: <title>" (either word, any spacing):
# a show Spec wants to watch. Both words work, because Spec started with
# "Wishlist" on the anime account (as on Tech by Spec) and meant "Watchlist".
WATCH_RE = re.compile(r"^\s*(?:wish|watch)\s*-?\s*list(?:ed)?\s*[:\-–—]\s*(?P<title>.+?)\s*$", re.IGNORECASE)


def read_watchlist(text):
    """A wish/watch-list post as a dict (planned=True), or None.

    The header (above the first blank line) can have a platform and a
    release line ("Release Date: April 2027", a year, or TBA); below it are
    Spec's thoughts, which come in as an entry.
    """
    lines = [l.strip() for l in (text or "").strip().split("\n\n")[0].splitlines() if l.strip()]
    m = WATCH_RE.match(lines[0]) if lines else None
    if not m:
        return None
    release, platform = None, ""
    for l in lines[1:4]:
        bare = re.sub(r"\s*\(.*$", "", l).strip(" -–—:|")
        if re.match(r"^\s*release", l, re.IGNORECASE) or discover_games.read_release(l) == "TBA" or YEAR_RE.fullmatch(bare):
            release = release or discover_games.read_release(l)
        elif not platform and bare:
            platform = bare
    return {"title": m.group("title").strip(" -–—:|"), "rating": None, "platform": platform,
            "year": release[:4] if release and release != "TBA" else "", "watched": False,
            "planned": True, "release": release}


def read_review(text, year_needed=True):
    """The review's parts from a post's text, or None if it isn't a review post.

    Returns a dict: title, rating (None while TBD), platform, year.
    year_needed=False also gives back a review with no year (year None).
    discover() uses one of those only to move a card already on the watch
    list, never to start a new show.
    """
    planned = read_watchlist(text)
    if planned:
        return planned
    lines = [l.strip() for l in (text or "").splitlines()]
    head = [l for l in lines if l][:5]
    if len(head) < 2:
        return None
    rating, rating_line, watched = None, None, False
    for i in (0, 1):
        m = SCORE_RE.search(head[i])
        if m:
            rating, rating_line, watched = m.group(1), i, True
            break
        if TBD_RE.search(head[i]):
            rating_line = i
            break
        if i == 1 and UNRATED_RE.search(head[i]):
            rating_line, watched = i, True
            break
    if rating_line is None:
        return None
    year_line = next((i for i, l in enumerate(head) if i > 0 and i != rating_line and YEAR_RE.search(l)), None)
    if year_line is None and year_needed:
        return None
    title = head[0]
    if rating_line == 0:
        # "Love is like a cocktail 3/5 stars": the title is what's before the score.
        title = re.split(r"\s*(?:[0-5](?:\.\d{1,2})?\s*/\s*5|TBD)\b", title, maxsplit=1, flags=re.IGNORECASE)[0]
    title = title.strip(" -–—:|")
    if not title:
        return None
    if year_line is None:
        return {"title": title, "rating": rating, "platform": "", "year": None, "watched": watched}
    platform = next((head[i] for i in range(1, year_line) if i != rating_line), "")
    return {
        "title": title,
        "rating": rating,
        "platform": platform.strip(" -–—:|"),
        "year": YEAR_RE.search(head[year_line]).group(1),
        "watched": watched,
    }


# The kinds of AniList entry that are an actual series. Specials, OVAs and
# films come after these, so "Season 4" never lands on a one-off special.
SERIES_FORMATS = ("TV", "TV_SHORT", "ONA")


def plain_name(title):
    """The title without a "Season 1" or "Part 1" ending: a first season or
    first part is usually just the show's plain name on AniList
    ("The Apothecary Diaries Season 1" -> "The Apothecary Diaries")."""
    t = re.sub(r"[\s:,\-–—]*\bpart\s*1\s*$", "", title, flags=re.IGNORECASE)
    return re.sub(r"[\s:,\-–—]*\bseason\s*1\s*$", "", t, flags=re.IGNORECASE)


def search_tries(title):
    """The searches to try for a title, best first.

    1. the title as written
    2. without a "Season N" ending ("Season 1" is often just the plain name;
       later seasons often have their own names, like "Alicization")
    3. the part after a colon ("Tokikawa: Over the moon for you" -> "Over
       the moon for you", which finds Tonikawa even with the typo)
    4. the part before a colon, without "Season N"
    """
    season = re.compile(r"[\s:,\-–—]*\bseason\s*\d+\s*$", re.IGNORECASE)
    # A tidied copy: "Girlfriend's" -> "Girlfriends", no "!" or "?".
    # Tripped me up: AniList's search found nothing for "The 100 Girlfriend's
    # Who …" because of the stray apostrophe.
    tidy = re.sub(r"\s+", " ", re.sub(r"[!?]", "", re.sub(r"[’']s\b", "s", title))).strip()
    # "HunterXHunter" written as one word: AniList knows "Hunter x Hunter".
    tidy = re.sub(r"(?<=[a-z])X(?=[A-Z])", " x ", tidy)
    # The same with a small x: "Spyxfamily" -> "Spy x family". Its own try,
    # because an ordinary word with an x in it ("Complexity") would be
    # broken up too; the other tries still search it as written.
    # Tripped me up: "Spyxfamily Season 2" found nothing on AniList, so
    # season 2 had no cover or genres. "Spy x family Season 2" finds it.
    split_x = re.sub(r"(?i)(?<=[a-z]{3})x(?=[a-z]{3})", " x ", tidy)
    tries = [title, plain_name(title), tidy, season.sub("", title), split_x]
    if ":" in title:
        before, after = title.split(":", 1)
        tries += [season.sub("", after).strip(), season.sub("", before).strip()]
    out = []
    for t in tries:
        if t and t not in out:
            out.append(t)
    return out


def ask_anilist(body):
    """Send one question to AniList and return its answer, politely.

    AniList allows only so many questions a minute. So this waits a moment
    before each one, and if AniList still says "too many requests" (HTTP
    429), it waits as long as AniList asks (up to a minute) and tries again,
    twice at most.
    Tripped me up: the weekly re-check asked about every recent show on
    each sync, AniList said 429, and March Comes In Like A Lion went live
    without its poster.
    """
    for attempt in range(3):
        time.sleep(ANILIST_PAUSE)
        req = urllib.request.Request(ANILIST, data=body, headers={
            "Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as err:
            if err.code != 429 or attempt == 2:
                raise
            wait = err.headers.get("Retry-After") if err.headers else None
            time.sleep(min(int(wait) if wait and wait.isdigit() else 30, 60))
    return {}


def season_number(title):
    """The season (or part) number in a title, like 2 for "… - Season 2", else None."""
    m = re.search(r"\b(?:season|part|cour)\s*(\d+)\b", title or "", re.IGNORECASE) or \
        re.search(r"\b(\d+)(?:st|nd|rd|th)\s+season\b", title or "", re.IGNORECASE)
    return int(m.group(1)) if m else None


def same_season(title, media):
    """False if Spec's title names a season 2 or later and this AniList entry doesn't.

    Tripped me up: "The 100 Girlfriends … - Season 2" matched Season 1,
    because Season 2's name on AniList is spelled quite differently and the
    year Spec wrote (2023) was Season 1's.
    """
    names = " ".join(v for v in (media.get("title") or {}).values() if v)
    # Parts too: "Season 3 - Part 2" must land on Part 2, and a plain
    # "Season 3" must not land on Part 2.
    def part(t):
        m = re.search(r"\b(?:part|cour)\s*(\d+)\b", t or "", re.IGNORECASE)  # AniList says "Cour"
        return int(m.group(1)) if m else 1
    if part(title) != part(names):
        return False
    n = season_number(re.sub(r"\b(?:part|cour)\s*\d+\b", "", title, flags=re.IGNORECASE))
    if not n or n == 1:
        return True
    return season_number(re.sub(r"\b(?:part|cour)\s*\d+\b", "", names, flags=re.IGNORECASE)) == n or bool(re.search(rf"(?<!\d){n}(?!\d)", names))


def anilist_cover(title, year):
    """(cover art, AniList page, AniList's year, AniList's name) for the show.

    The year and name are None unless the title matched exactly (year) or
    nearly, with a small typo (year and the correct name).

    How it picks, looking through the searches in search_tries():
     1. A show whose English or Japanese title is EXACTLY one Spec wrote
        (ignoring capitals and punctuation) wins, whatever year Spec wrote.
        Its year comes back too, so the site can show the right one.
     2. A series whose name is nearly Spec's (a one-letter typo) wins too,
        and its proper name comes back.
     3. Otherwise, an actual series (not a special or film) from the year
        Spec wrote.
     4. Otherwise, a special or film whose name is nearly Spec's, then the
        first series found, then the first thing found.
    Tripped me up:
     - Spec's Attack on Titan review said "Release: 2019", and picking by
       year chose Season 3 Part 2. Trusting an exact title first fixes that.
     - "Sword Art Online: Season 4" only found a 2018 special, because no
       SAO season is called "Season 4" on AniList. Searching "Sword Art
       Online" as well, and preferring a 2019 series, finds War of Underworld.
     - "Tokikawa" (for Tonikawa) found nothing at all; the part after the
       colon finds it.
    """
    fields = "{seasonYear startDate{year} format siteUrl title{english romaji} coverImage{extraLarge large}}"
    query = "query($s:String){Page(perPage:12){media(search:$s,type:ANIME)" + fields + "}}"
    # The same search, but only shows from one year. Used last, with the
    # shortest name, when nothing from Spec's year turned up otherwise.
    # Tripped me up: "Sword Art Online" alone lists a dozen SAO entries,
    # but not the 2019 War of Underworld; limited to 2019, it's the top one.
    query_year = "query($s:String,$y:Int){Page(perPage:12){media(search:$s,type:ANIME,seasonYear:$y)" + fields + "}}"
    plan = [(t, None) for t in search_tries(title)]
    if str(year).isdigit():
        plan.append((search_tries(title)[-1], int(year)))
    def year_of(m):
        return str(m.get("seasonYear") or (m.get("startDate") or {}).get("year") or "")
    def cover_of(m):
        c = (m.get("coverImage") or {}).get("extraLarge") or (m.get("coverImage") or {}).get("large")
        return c if c and c.startswith("https://") else None
    found = []
    near_miss = None  # a special or film whose name is nearly Spec's title
    for search, only_year in plan:
        if only_year:
            body = json.dumps({"query": query_year, "variables": {"s": search, "y": only_year}}).encode()
        else:
            body = json.dumps({"query": query, "variables": {"s": search}}).encode()
        media = ask_anilist(body).get("data", {}).get("Page", {}).get("media", []) or []
        # Exact means the title as written, or its plain name (without
        # "Season 1"/"Part 1"). A shortened LATER season ("Sword Art Online"
        # for "Season 4") is never exact, or it would land on season one.
        # Tripped me up: it did, the first time this was tried.
        # AniList adds a year or "(TV)" to tell versions apart ("Hunter x
        # Hunter (2011)", "JoJo's Bizarre Adventure (TV)"), so that ending is
        # ignored. If several match, the one from Spec's year wins, then an
        # actual series, then the first.
        # Tripped me up: Spec's 2011 HunterXHunter landed on the 1999 show.
        # Tripped me up: JoJo's (2012, "(TV)" on AniList) landed on a 1993 OVA.
        def bare(n):
            return re.sub(r"\s*\((?:\d{4}|TV)\)\s*$", "", n or "")
        exacts = [m for m in media if cover_of(m) and any(
            title_match.same_title(t, bare(n)) for t in (title, plain_name(title)) for n in (m.get("title") or {}).values())]
        exact = next((m for m in exacts if year_of(m) == str(year)),
                     next((m for m in exacts if m.get("format") in SERIES_FORMATS), exacts[0] if exacts else None))
        if exact:
            return cover_of(exact), exact.get("siteUrl"), year_of(exact) or None, None
        # A small typo ("Tokikawa" for "Tonikawa"): the same show, and the
        # site uses AniList's spelling of its name (English first). Only an
        # actual series counts straight away. A special or film that's
        # nearly the title is kept for later, in case nothing better turns up.
        # Tripped me up: "Food Wars!: Shokugeki no Soma" is over 90% alike
        # "Food Wars! Shokugeki no Soma OVA", so the one-off special took the
        # place of the series (which AniList calls just "Food Wars!").
        for m in media:
            names = [n for n in ((m.get("title") or {}).get("english"), (m.get("title") or {}).get("romaji")) if n]
            if cover_of(m) and any(title_match.close_title(t, n) for t in (title, plain_name(title)) for n in names):
                if m.get("format") in SERIES_FORMATS:
                    return cover_of(m), m.get("siteUrl"), year_of(m) or None, names[0]
                near_miss = near_miss or (m, names[0])
        found += [m for m in media if cover_of(m)]
        if any(m.get("format") in SERIES_FORMATS and year_of(m) == str(year) and same_season(title, m) for m in found):
            break  # a series from Spec's year: good enough, no need to search more
    # Last resort, only when nothing at all was found: search again with one
    # word left out at a time (first word, last word, then each word in the
    # middle), and accept a result ONLY if its name is the title Spec wrote,
    # or nearly (a small typo). So a misspelled word anywhere gets worked
    # around: "Your lei in April" -> "Your in April" still finds the show.
    # At most 6 extra searches, to stay polite to AniList.
    # Tripped me up: "You're lie in April" (for "Your lie in April") found
    # nothing on AniList, so there was nothing for the typo check to compare
    # against. "lie in April" finds it straight away.
    words = title.split()
    if not found and len(words) >= 3:
        order = [0, len(words) - 1] + list(range(1, len(words) - 1))
        for skip in order[:6]:
            loose = " ".join(w for i, w in enumerate(words) if i != skip)
            body = json.dumps({"query": query, "variables": {"s": loose}}).encode()
            for m in ask_anilist(body).get("data", {}).get("Page", {}).get("media", []) or []:
                names = [n for n in ((m.get("title") or {}).get("english"), (m.get("title") or {}).get("romaji")) if n]
                if cover_of(m) and any(title_match.same_title(title, n) for n in names):
                    return cover_of(m), m.get("siteUrl"), year_of(m) or None, None
                if cover_of(m) and any(title_match.close_title(title, n) for n in names):
                    return cover_of(m), m.get("siteUrl"), year_of(m) or None, names[0]
    found = [m for m in found if same_season(title, m)]
    # Best first: a series from Spec's year; then the special or film whose
    # name was nearly Spec's (a typo'd film title still finds the film);
    # then any series; then anything at all.
    pick = next((m for m in found if m.get("format") in SERIES_FORMATS and year_of(m) == str(year)), None)
    if pick:
        return cover_of(pick), pick.get("siteUrl"), None, None
    if near_miss:
        return cover_of(near_miss[0]), near_miss[0].get("siteUrl"), year_of(near_miss[0]) or None, near_miss[1]
    for test in (lambda m: m.get("format") in SERIES_FORMATS, lambda m: True):
        pick = next((m for m in found if test(m)), None)
        if pick:
            return cover_of(pick), pick.get("siteUrl"), None, None
    return None, None, None, None


def save_poster(url, slug, repo):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body, ctype = resp.read(), resp.headers.get("Content-Type", "")
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(ctype.split(";")[0].strip().lower())
    if not ext or len(body) > MAX_POSTER:
        return None
    folder = repo / "assets" / "images" / "films"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{slug}{ext}").write_bytes(body)
    return f"/assets/images/films/{slug}{ext}"


def show_slug(title):
    """The log's file name. Long titles are shortened in the middle, never at
    the end, so "… Love You! - Season 2" keeps its "season-2".
    Tripped me up: cutting at 60 letters turned both seasons of The 100
    Girlfriends into "…-love-you-season", and they clashed."""
    full = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if len(full) <= 70:
        return full
    words = full.split("-")
    tail = "-".join(words[-2:])
    return full[:70 - len(tail) - 1].rstrip("-") + "-" + tail


def write_log(path, review, date, thread, poster, anilist):
    # Anime gets its own type (shown as "Anime"), so it never gets mixed up
    # with other shows. AniList only lists anime, so a match means anime.
    tags = [review["platform"]] if review["platform"] else []
    lines = [
        "---",
        f"title: {json.dumps(review['title'], ensure_ascii=False)}",
        f"year: {review['year']}",
        "type: anime" if anilist else "type: show",
        "status: planned" if review.get("planned") else ("status: finished" if review["watched"] else "status: reading"),
        # A show reviewed with a score is started and finished the same day,
        # so it only gets the "watched" date. One still being watched (TBD)
        # gets the start date instead. One on the watch list gets neither.
        "started:" if review["watched"] or review.get("planned") else f"started: {date}",
        f"finished: {date}" if review["watched"] else "finished:",
    ]
    if review.get("release"):
        lines.append(f'release: "{review["release"]}"')
    if review["rating"]:
        lines.append(f"rating: {review['rating']}")
    if poster:
        lines.append(f"poster: {json.dumps(poster)}")
    if anilist:
        lines.append(f"anilist: {anilist}")
    if not review["year"]:
        lines = [l for l in lines if l != "year: "]
    lines += [f"tags: {json.dumps(tags, ensure_ascii=False)}", f"bluesky_thread: {thread}", "---"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def recent_reviews(handle):
    """Spec's review posts on the films account: (review, post), newest first."""
    feed = imp.xrpc("app.bsky.feed.getAuthorFeed", actor=handle, filter="posts_no_replies", limit=50)
    found = []
    for item in feed.get("feed", []):
        if item.get("reason"):
            continue  # a repost
        post = item["post"]
        record = post.get("record", {})
        if record.get("reply"):
            continue
        review = read_review(record.get("text"), year_needed=False)
        if review:
            found.append((review, post))
    return found


def discover(repo, handle, dry_run=False, films_account=False):
    """Start a log for every new review post, and repair missing posters. Returns what was done.

    films_account: True for the Films by Spec account. There, a "Watchlist:"
    post is a film Spec wants to see, so it becomes a card on the Films
    tab's Board (sync_letterboxd.start_watchlist_film), not an anime card.
    A review post there is a film too: one Spec is watching ("TBD"), with
    the thread's replies coming in, or one already watched (a score)
    (sync_letterboxd.start_watching_film). Spec posts anime on the anime
    account now; the old anime reviews from the films account are already
    on the site, so they're skipped like any post already there.
    """
    repaired = fill_missing_posters(repo, dry_run) + fix_recent_matches(repo, dry_run=dry_run)
    logs = {p: discover_books.read_front_matter(p) for p in sorted((repo / "_logs").glob("*.md"))}
    linked = {imp.RKEY_IN_URL_RE.search(f["bluesky_thread"]).group(1)
              for f in logs.values() if f.get("bluesky_thread") and imp.RKEY_IN_URL_RE.search(f["bluesky_thread"])}
    # A post that's already on the site never starts a card either.
    # Tripped me up: once a review moved the SpyXFamily card, the card
    # followed the review's thread, so its old watch-list post wasn't linked
    # to anything. The next sync took it for a new watch-list post and made
    # a second SpyXFamily card. That post is an entry, so now it's skipped.
    for entry in (repo / "_entries").glob("*.txt"):
        m = re.search(r"(?m)^source_url:\s*(\S+)", entry.read_text(encoding="utf-8"))
        if m and imp.RKEY_IN_URL_RE.search(m.group(1)):
            linked.add(imp.RKEY_IN_URL_RE.search(m.group(1)).group(1))
    tz = imp.site_timezone(repo)
    done = []
    for review, post in recent_reviews(handle):
        rkey = post["uri"].rsplit("/", 1)[-1]
        if rkey in linked or not re.fullmatch(r"[A-Za-z0-9]{1,64}", rkey):
            continue
        date = datetime.fromisoformat(post["record"]["createdAt"].replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d")
        thread = f"https://bsky.app/profile/{handle}/post/{rkey}"
        if films_account and review.get("planned"):
            line = sync_letterboxd.start_watchlist_film(repo, review, thread, dry_run)
            if line:
                done.append(line)
            linked.add(rkey)
            continue
        if films_account:
            line = sync_letterboxd.start_watching_film(repo, review, date, thread, dry_run)
            if line:
                done.append(line)
            linked.add(rkey)
            continue
        # Already on the watch list? Then this review moves that same card
        # (to Watching, or Watched with the stars) instead of adding another.
        waiting = next((p for p, f in logs.items() if f.get("status") == "planned" and f.get("type") in ("anime", "show")
                        and (title_match.close_title(review["title"], f.get("title", "")) or title_match.same_title(review["title"], f.get("title", ""))
                             or title_match.same_title(plain_name(review["title"]), f.get("title", "")))), None)
        if waiting:
            if review.get("planned"):
                continue  # on the watch list already
            text = waiting.read_text(encoding="utf-8")
            head, _, rest = text[4:].partition("\n---\n")
            head = re.sub(r"(?m)^status:.*$", "status: finished" if review["watched"] else "status: reading", head, count=1)
            head = re.sub(r"(?m)^started:.*$", "started:" if review["watched"] else f"started: {date}", head, count=1)
            head = re.sub(r"(?m)^finished:.*$", f"finished: {date}" if review["watched"] else "finished:", head, count=1)
            if review["rating"]:
                head += f"\nrating: {review['rating']}"
            head = re.sub(r"(?m)^bluesky_thread:.*$", f"bluesky_thread: {thread}", head, count=1)
            if not dry_run:
                waiting.write_text("---\n" + head + "\n---\n" + rest, encoding="utf-8")
            done.append(f"Moved '{logs[waiting].get('title')}' from the watch list to {'Watched' if review['watched'] else 'Watching'}")
            linked.add(rkey)
            continue
        if not review["year"]:
            continue  # no year, and not on the watch list: not enough to start a new show
        slug = show_slug(review["title"])
        path = repo / "_logs" / f"{slug}.md"
        if path.exists():
            slug += f"-{review['year']}"
            path = repo / "_logs" / f"{slug}.md"
            if path.exists():
                print(f"  Skipped '{review['title']}': a log called {slug} already exists.")
                continue
        poster = anilist = None
        if not dry_run:
            try:
                cover, anilist, true_year, true_name = anilist_cover(review["title"], review["year"])
                # A small typo in the title: the site uses the show's real name.
                if true_name and true_name != review["title"]:
                    print(f"  {review['title']}: name -> {true_name} (from AniList)")
                    review["title"] = true_name
                # An exact title match on AniList knows the real release year.
                # The site uses that one; Spec's post itself is never changed.
                if true_year and true_year != review["year"]:
                    print(f"  {review['title']}: year {review['year']} -> {true_year} (from AniList)")
                    review["year"] = true_year
                if cover:
                    poster = save_poster(cover, slug, repo)
            except Exception as err:  # noqa: BLE001 (no poster is fine; the review still goes up)
                print(f"  Couldn't get cover art for {review['title']}: {err}")
            write_log(path, review, date, thread, poster, anilist)
        score = "watch list" if review.get("planned") else (
            f"{review['rating']}/5" if review["rating"] else ("no stars" if review["watched"] else "TBD"))
        done.append(f"Started show '{review['title']}' ({review['year']}), {score}{', with poster' if poster else ''}")
        linked.add(rkey)
    return repaired + done


def fill_missing_posters(repo, dry_run=False):
    """Fetch cover art again for any show whose poster file is missing.

    Why: a poster can go missing if a download failed, or (what actually
    happened) if a run saved the show's log but not its picture. The log
    still points at the picture, so the page showed a broken image. This
    repairs it on the next sync.
    """
    done = []
    for path in sorted((repo / "_logs").glob("*.md")):
        f = discover_books.read_front_matter(path)
        if f.get("type") not in ("show", "anime") or not f.get("poster"):
            continue
        if (repo / f["poster"].lstrip("/")).exists():
            continue
        if dry_run:
            done.append(f"Would fetch the missing poster for {f.get('title')}")
            continue
        try:
            cover, _, _, _ = anilist_cover(f.get("title", ""), f.get("year", ""))
            if cover and save_poster(cover, path.stem, repo) == f["poster"]:
                done.append(f"Fetched the missing poster for {f.get('title')}")
        except Exception as err:  # noqa: BLE001
            print(f"  Couldn't fetch the poster for {f.get('title')}: {err}")
    return done


def fix_recent_matches(repo, today=None, dry_run=False):
    """Re-check shows from the last week against AniList and fix a wrong year and art.

    Why: a show might have come in before the "exact title wins" rule existed
    (Attack on Titan nearly did), or AniList might add the show a little
    after Spec's review. Only shows from the last 7 days are checked, so the
    sync doesn't ask AniList about every show every time.
    """
    from datetime import date, timedelta
    today = today or date.today()
    done = []
    for path in sorted((repo / "_logs").glob("*.md")):
        f = discover_books.read_front_matter(path)
        if f.get("type") not in ("show", "anime"):
            continue
        when = f.get("finished") or f.get("started") or ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) or today - date.fromisoformat(when) > timedelta(days=7):
            continue
        # Only shows that look unfinished are re-checked: no poster, no
        # AniList link, or not yet marked anime. Complete ones are left
        # alone, so the sync doesn't ask AniList about every show each time.
        complete = (f.get("type") == "anime" and f.get("anilist") and f.get("poster")
                    and (repo / f["poster"].lstrip("/")).exists())
        if complete:
            continue
        try:
            cover, url, true_year, true_name = anilist_cover(f.get("title", ""), f.get("year", ""))
        except Exception as err:  # noqa: BLE001
            print(f"  Couldn't re-check {f.get('title')}: {err}")
            continue
        poster = f.get("poster", "")
        if not url or (url == f.get("anilist") and (not true_year or true_year == f.get("year"))
                       and (not true_name or true_name == f.get("title")) and poster and f.get("type") == "anime"):
            continue  # already right
        if dry_run:
            done.append(f"Would fix {f.get('title')}")
            continue
        text = path.read_text(encoding="utf-8")
        head, sep, rest = text[4:].partition("\n---\n")
        if true_year:
            head = re.sub(r"(?m)^year:.*$", f"year: {true_year}", head, count=1)
        if true_name:
            head = re.sub(r"(?m)^title:.*$", f"title: {json.dumps(true_name, ensure_ascii=False)}", head, count=1)
        head = re.sub(r"(?m)^anilist:.*$", f"anilist: {url}", head, count=1) if "anilist:" in head else head + f"\nanilist: {url}"
        # AniList only lists anime, so a match means it's anime.
        head = re.sub(r"(?m)^type:.*$", "type: anime", head, count=1)
        if cover:
            if poster and (repo / poster.lstrip("/")).exists():
                (repo / poster.lstrip("/")).unlink()
            new = save_poster(cover, path.stem, repo)
            if new:
                if re.search(r"(?m)^poster:", head):
                    head = re.sub(r"(?m)^poster:.*$", f"poster: {json.dumps(new)}", head, count=1)
                else:
                    head = re.sub(r"(?m)^(anilist:.*)$", lambda m: f"poster: {json.dumps(new)}\n" + m.group(1), head, count=1)
        path.write_text("---\n" + head + sep + rest, encoding="utf-8")
        done.append(f"Fixed {f.get('title')}: {('name -> ' + true_name + ', ') if true_name else ''}year {f.get('year')} -> {true_year or f.get('year')}, art from {url}")
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start logs for review and watch-list posts on the anime and films Bluesky accounts.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    config = (repo / "_config.yml").read_text(encoding="utf-8")
    # (account, is it the films account?), the same as sync_bluesky.py does.
    # Tripped me up: this by-hand run used to treat the films account like
    # the anime one, so a dry run here could say "show" for a film.
    accounts = [(m.group(1), key == "bluesky_films") for key in ("bluesky_anime", "bluesky_films")
                for m in [re.search(rf"^{key}:\s*(\S+)", config, re.MULTILINE)] if m]
    if not accounts:
        print("No 'bluesky_anime:' or 'bluesky_films:' account in _config.yml.")
        return 0
    done = []
    for account, films_account in accounts:
        done += discover(repo, account, dry_run=args.dry_run, films_account=films_account)
    for line in done or ["No new show reviews."]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
