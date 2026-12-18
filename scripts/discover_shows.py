#!/usr/bin/env python3
"""
discover_shows.py: start a show's log (anime mostly) from a review Spec
posts on the films Bluesky account, so it looks like a Letterboxd film.

WHY
 Letterboxd doesn't do anime, so Spec reviews shows on Bluesky
 (filmbyspec.bsky.social) instead. This turns those posts into the same
 kind of page a Letterboxd film gets: poster, stars, "Watched".

THE SHAPE OF A REVIEW POST
 A top post (not a reply) that starts like this:
     The Apothecary Diaries Season 2      <- title
     3/5                                  <- score, or TBD while watching
     Crunchyroll                          <- where it was watched
     Release date: 2025                   <- a year
     (the review…)
 The score can also sit on the title line ("Love is like a cocktail 3/5
 stars"). What makes it a review, so ordinary posts are never picked up:
 a score ("x/5") or "TBD" in the first two lines, AND a year in the first
 five lines.
 Tripped me up: the first real posts used both layouts, and three different
 year lines ("2026", "Release date:  2025", "Release Year: 2023").

A WRONG YEAR IS FIXED
 If the title is an exact match for a show on AniList, AniList's year is
 used on the site (the post itself stays as Spec wrote it). So "Attack on
 Titan … Release: 2019" shows as 2013, with the first season's art.

WHAT IT DOES FOR EACH NEW ONE
 1. Writes _logs/<title>.md: type show, the year, where it was watched (as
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
import urllib.request
from datetime import datetime
from pathlib import Path

import discover_books
import import_bluesky as imp

REPO = Path(__file__).resolve().parent.parent
ANILIST = "https://graphql.anilist.co"
USER_AGENT = "reads-show-reviews/1.0 (+static site)"
MAX_POSTER = 5 * 1024 * 1024

SCORE_RE = re.compile(r"(?<![\d./])([0-5](?:\.\d{1,2})?)\s*/\s*5(?![\d/])")
TBD_RE = re.compile(r"\bTBD\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")


def read_review(text):
    """The review's parts from a post's text, or None if it isn't a review post.

    Returns a dict: title, rating (None while TBD), platform, year.
    """
    lines = [l.strip() for l in (text or "").splitlines()]
    head = [l for l in lines if l][:5]
    if len(head) < 2:
        return None
    rating, rating_line = None, None
    for i in (0, 1):
        m = SCORE_RE.search(head[i])
        if m:
            rating, rating_line = m.group(1), i
            break
        if TBD_RE.search(head[i]):
            rating_line = i
            break
    if rating_line is None:
        return None
    year_line = next((i for i, l in enumerate(head) if i > 0 and i != rating_line and YEAR_RE.search(l)), None)
    if year_line is None:
        return None
    title = head[0]
    if rating_line == 0:
        # "Love is like a cocktail 3/5 stars": the title is what's before the score.
        title = re.split(r"\s*(?:[0-5](?:\.\d{1,2})?\s*/\s*5|TBD)\b", title, maxsplit=1, flags=re.IGNORECASE)[0]
    title = title.strip(" -–—:|")
    if not title:
        return None
    platform = next((head[i] for i in range(1, year_line) if i != rating_line), "")
    return {
        "title": title,
        "rating": rating,
        "platform": platform.strip(" -–—:|"),
        "year": YEAR_RE.search(head[year_line]).group(1),
    }


def same_title(a, b):
    """True if two titles are the same once case and punctuation are ignored."""
    def key(t):
        return re.sub(r"[^a-z0-9]+", "", (t or "").lower())
    return bool(key(a)) and key(a) == key(b)


def anilist_cover(title, year):
    """(cover art link, AniList page, AniList's year) for the show, or (None, None, None).

    How it picks:
     1. A show whose English or Japanese title is EXACTLY the title Spec
        wrote (ignoring capitals and punctuation) wins, whatever year Spec
        wrote. Its year comes back too, so the site can show the right one.
     2. Otherwise, the closest match from the year Spec wrote, or the top
        match if none is from that year.
    "Season 1" is often just the show's plain name on AniList, so if nothing
    matches, it tries again without "Season 1".
    Tripped me up: Spec's Attack on Titan review said "Release: 2019", and
    picking by year chose Season 3 Part 2 (2019). The first season is from
    2013. Trusting an exact title first fixes that, and corrects the year.
    """
    tries = [title]
    if re.search(r"\s+season\s+1$", title, re.IGNORECASE):
        tries.append(re.sub(r"\s+season\s+1$", "", title, flags=re.IGNORECASE))
    query = ("query($s:String){Page(perPage:8){media(search:$s,type:ANIME)"
             "{seasonYear startDate{year} siteUrl title{english romaji} coverImage{extraLarge large}}}}")
    for search in tries:
        body = json.dumps({"query": query, "variables": {"s": search}}).encode()
        req = urllib.request.Request(ANILIST, data=body, headers={
            "Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            media = json.load(resp).get("data", {}).get("Page", {}).get("media", []) or []
        if not media:
            continue
        def year_of(m):
            return str(m.get("seasonYear") or (m.get("startDate") or {}).get("year") or "")
        exact = next((m for m in media if any(same_title(search, t) for t in (m.get("title") or {}).values())), None)
        pick = exact or next((m for m in media if year_of(m) == str(year)), media[0])
        cover = (pick.get("coverImage") or {}).get("extraLarge") or (pick.get("coverImage") or {}).get("large")
        if cover and cover.startswith("https://"):
            return cover, pick.get("siteUrl"), (year_of(pick) or None) if exact else None
    return None, None, None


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


def write_log(path, review, date, thread, poster, anilist):
    tags = ["Anime"] if anilist else []
    if review["platform"]:
        tags.append(review["platform"])
    lines = [
        "---",
        f"title: {json.dumps(review['title'], ensure_ascii=False)}",
        f"year: {review['year']}",
        "type: show",
        "status: finished" if review["rating"] else "status: reading",
        # A show reviewed with a score is started and finished the same day,
        # so it only gets the "watched" date. One still being watched (TBD)
        # gets the start date instead.
        "started:" if review["rating"] else f"started: {date}",
        f"finished: {date}" if review["rating"] else "finished:",
    ]
    if review["rating"]:
        lines.append(f"rating: {review['rating']}")
    if poster:
        lines.append(f"poster: {json.dumps(poster)}")
    if anilist:
        lines.append(f"anilist: {anilist}")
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
        review = read_review(record.get("text"))
        if review:
            found.append((review, post))
    return found


def discover(repo, handle, dry_run=False):
    """Start a log for every new review post, and repair missing posters. Returns what was done."""
    repaired = fill_missing_posters(repo, dry_run) + fix_recent_matches(repo, dry_run=dry_run)
    logs = {p: discover_books.read_front_matter(p) for p in sorted((repo / "_logs").glob("*.md"))}
    linked = {imp.RKEY_IN_URL_RE.search(f["bluesky_thread"]).group(1)
              for f in logs.values() if f.get("bluesky_thread") and imp.RKEY_IN_URL_RE.search(f["bluesky_thread"])}
    tz = imp.site_timezone(repo)
    done = []
    for review, post in recent_reviews(handle):
        rkey = post["uri"].rsplit("/", 1)[-1]
        if rkey in linked or not re.fullmatch(r"[A-Za-z0-9]{1,64}", rkey):
            continue
        slug = discover_books.slugify(review["title"])
        path = repo / "_logs" / f"{slug}.md"
        if path.exists():
            slug += f"-{review['year']}"
            path = repo / "_logs" / f"{slug}.md"
            if path.exists():
                print(f"  Skipped '{review['title']}': a log called {slug} already exists.")
                continue
        date = datetime.fromisoformat(post["record"]["createdAt"].replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d")
        thread = f"https://bsky.app/profile/{handle}/post/{rkey}"
        poster = anilist = None
        if not dry_run:
            try:
                cover, anilist, true_year = anilist_cover(review["title"], review["year"])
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
        score = f"{review['rating']}/5" if review["rating"] else "TBD"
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
        if f.get("type") != "show" or not f.get("poster"):
            continue
        if (repo / f["poster"].lstrip("/")).exists():
            continue
        if dry_run:
            done.append(f"Would fetch the missing poster for {f.get('title')}")
            continue
        try:
            cover, _, _ = anilist_cover(f.get("title", ""), f.get("year", ""))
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
        if f.get("type") != "show":
            continue
        when = f.get("finished") or f.get("started") or ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) or today - date.fromisoformat(when) > timedelta(days=7):
            continue
        try:
            cover, url, true_year = anilist_cover(f.get("title", ""), f.get("year", ""))
        except Exception as err:  # noqa: BLE001
            print(f"  Couldn't re-check {f.get('title')}: {err}")
            continue
        if not url or (url == f.get("anilist") and (not true_year or true_year == f.get("year"))):
            continue  # already right
        if dry_run:
            done.append(f"Would fix {f.get('title')}")
            continue
        text = path.read_text(encoding="utf-8")
        head, sep, rest = text[4:].partition("\n---\n")
        if true_year:
            head = re.sub(r"(?m)^year:.*$", f"year: {true_year}", head, count=1)
        head = re.sub(r"(?m)^anilist:.*$", f"anilist: {url}", head, count=1) if "anilist:" in head else head + f"\nanilist: {url}"
        poster = f.get("poster", "")
        if poster and cover:
            old = repo / poster.lstrip("/")
            if old.exists():
                old.unlink()
            new = save_poster(cover, path.stem, repo)
            if new and new != poster:
                head = re.sub(r"(?m)^poster:.*$", f"poster: {json.dumps(new)}", head, count=1)
        path.write_text("---\n" + head + sep + rest, encoding="utf-8")
        done.append(f"Fixed {f.get('title')}: year {f.get('year')} -> {true_year or f.get('year')}, art from {url}")
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start logs for show reviews posted on the films Bluesky account.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    m = re.search(r"^bluesky_films:\s*(\S+)", (repo / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE)
    if not m:
        print("No 'bluesky_films:' account in _config.yml.")
        return 0
    for line in discover(repo, m.group(1), dry_run=args.dry_run) or ["No new show reviews."]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
