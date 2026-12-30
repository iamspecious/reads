#!/usr/bin/env python3
"""
sync_letterboxd.py: bring Spec's Letterboxd diary onto the Films half.

WHAT IT DOES
 Every Letterboxd profile has a public feed (letterboxd.com/<name>/rss/)
 listing the newest films logged: title, year, star rating, the date it
 was watched, whether it was a rewatch, the review, and the poster.
 For each film in the feed that isn't on the site yet, this:
   1. starts (or updates) a log for the film in _logs/<title>-<year>.md
      (type: film, status: finished, rating, watched date, poster);
   2. adds one entry in _entries/ for that watch, with the review word for
      word as its text (a watch with no review gets an empty entry, so it
      still shows in Latest with its rating);
   3. downloads the poster into assets/images/films/ (once per film).
 A rewatch adds a second entry to the same film's log, labelled "Rewatch".
 A film already on the site that hasn't come from Letterboxd yet (a "Want
 to watch" card, or one Spec watched with a thread on the films Bluesky
 account) is moved to Watched and gets the Letterboxd details, so each film
 keeps one log.

WHY A FEED AND NOT A LOGIN
 The feed is public, so nothing secret is needed: no keys or passwords,
 same as the rest of the site. It only shows the newest 50 or so films,
 which is fine because this runs every 30 minutes.

WHAT IS LEFT OUT ON PURPOSE
 - The account's display name (the feed carries Spec's full name; the site
   only ever says "Spec").
 - Lists (Letterboxd feeds include new lists too): only diary entries count.
 - Letterboxd's automatic text: "Watched on <date>." when there's no review,
   and "This review may contain spoilers." That one becomes a "spoilers: true"
   line instead, shown as a small label, because it isn't Spec's words.

SAFE TO RE-RUN
 Every entry remembers its Letterboxd id (letterboxd_id:), and a film that's
 already on the site is skipped. Running it twice adds nothing.

HOW IT RUNS
 On GitHub, in the "Sync Letterboxd" action, every 30 minutes.
 By hand: python scripts/sync_letterboxd.py --dry-run
"""

import argparse
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import import_bluesky as imp  # for site_timezone() and yaml_str(), shared on purpose
import title_match  # the shared "same title, typos and all?" check
import fetch_genres  # for try_again(): a film with a TMDB number now gets another genre lookup

REPO = Path(__file__).resolve().parent.parent
LB = "{https://letterboxd.com}"
# The film's number on TMDB (a big film database). Saved in the log as
# "tmdb:" so fetch_genres.py can find the exact film on Wikidata.
TMDB = "{https://themoviedb.org}"
USER_AGENT = "reads-letterboxd-sync/1.0 (+static site)"
POSTER_HOST = "https://a.ltrbxd.com/"
MAX_POSTER = 5 * 1024 * 1024


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def slugify(text):
    """'Project Hail Mary 2026' -> 'project-hail-mary-2026'."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:70]


def tidy_rating(value):
    """Letterboxd says '4.0' or '3.5'. The site writes 4 and 3.5, like Spec does."""
    if not value:
        return None
    n = float(value)
    return str(int(n)) if n == int(n) else str(n)


def review_text(description):
    """Spec's review from the feed's HTML, as plain text. Returns (text, spoilers)."""
    spoilers = False
    paras = []
    for p in re.findall(r"<p>(.*?)</p>", description or "", re.DOTALL):
        if "<img" in p:
            continue  # the poster
        text = re.sub(r"<br\s*/?>", "\n", p)
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if not text:
            continue
        if text.startswith("This review may contain spoilers"):
            spoilers = True
            continue
        # Letterboxd's own words when there's no review, not Spec's.
        if re.fullmatch(r"Watched on \w+ \w+ \d{1,2}, \d{4}\.", text):
            continue
        paras.append(text)
    return "\n\n".join(paras), spoilers


def poster_url(description):
    m = re.search(r'<img src="([^"]+)"', description or "")
    url = html.unescape(m.group(1)) if m else None
    return url if url and url.startswith(POSTER_HOST) else None


def read_feed(xml_bytes):
    """The diary items in the feed, oldest first, as plain dicts."""
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter("item"):
        guid = (it.findtext("guid") or "").strip()
        # Diary items are "letterboxd-review-…" or "letterboxd-watch-…".
        # Lists ("letterboxd-list-…") are skipped.
        if not re.fullmatch(r"letterboxd-(review|watch)-\d+", guid):
            continue
        title = (it.findtext(f"{LB}filmTitle") or "").strip()
        if not title:
            continue
        desc = it.findtext("description") or ""
        text, spoilers = review_text(desc)
        out.append({
            "id": guid,
            "title": title,
            "year": (it.findtext(f"{LB}filmYear") or "").strip(),
            "rating": tidy_rating(it.findtext(f"{LB}memberRating")),
            "watched": (it.findtext(f"{LB}watchedDate") or "").strip(),
            "rewatch": (it.findtext(f"{LB}rewatch") or "").strip().lower() == "yes",
            "link": (it.findtext("link") or "").strip(),
            "published": parsedate_to_datetime(it.findtext("pubDate")),
            "text": text,
            "spoilers": spoilers,
            "poster": poster_url(desc),
            "tmdb": (it.findtext(f"{TMDB}movieId") or "").strip(),
        })
    out.sort(key=lambda x: x["published"])
    return out


def known_ids(repo):
    ids = set()
    for path in (repo / "_entries").glob("*.txt"):
        m = re.search(r"^letterboxd_id:\s*(\S+)", path.read_text(encoding="utf-8"), re.MULTILINE)
        if m:
            ids.add(m.group(1))
    return ids


def save_poster(url, slug, repo, dry_run):
    """Download the poster once. Returns its site path, or None."""
    folder = repo / "assets" / "images" / "films"
    for ext in (".jpg", ".png", ".webp"):
        if (folder / f"{slug}{ext}").exists():
            return f"/assets/images/films/{slug}{ext}"
    if not url or dry_run:
        return None
    body, ctype = get(url)
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(ctype.split(";")[0].strip().lower())
    if not ext or len(body) > MAX_POSTER:
        print(f"  Skipped the poster for {slug}: got '{ctype}', {len(body)} bytes.")
        return None
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{slug}{ext}").write_bytes(body)
    return f"/assets/images/films/{slug}{ext}"


def write_or_update_log(repo, slug, film, poster, dry_run):
    """Start the film's log, or bring an existing one up to date. Returns
    what happened, for the run's report: "Added", "Watched (from the watch
    list):" or "Rewatch of"."""
    path = repo / "_logs" / f"{slug}.md"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        head, sep, rest = text[4:].partition("\n---\n")
        # A log that hasn't come from Letterboxd yet (no "letterboxd:" line): a
        # card from the watch list, or a film Spec posted about on Bluesky as
        # they watched it. It's been watched now, so it moves to Watched, and
        # gets the Letterboxd link, the TMDB number (for genres) and the
        # poster, if it had none.
        was_planned = bool(re.search(r"^status:\s*planned\s*$", head, re.MULTILINE))
        not_on_letterboxd = not re.search(r"^letterboxd:", head, re.MULTILINE)
        if not_on_letterboxd:
            head = re.sub(r"(?m)^status:.*$", "status: finished", head, count=1)
            extra = [f"letterboxd: {film['link']}"]
            if film.get("tmdb", "").isdigit() and not re.search(r"^tmdb:", head, re.MULTILINE):
                extra.append(f"tmdb: {film['tmdb']}")
            if poster and not re.search(r"^poster:", head, re.MULTILINE):
                extra.append(f"poster: {json.dumps(poster)}")
            head = head.rstrip("\n") + "".join("\n" + line for line in extra)
            # With a TMDB number the genre lookup can work where a search by
            # title failed, so a log that missed before is tried again.
            if not dry_run:
                fetch_genres.try_again(repo, slug)
        # Tripped me up: "\s*" here also matched the line break after an
        # empty "finished:" (a watch-list card has one), so the NEXT line was
        # read as the date. Only a real date counts now.
        old = re.search(r"^finished:[ \t]*(\d{4}-\d{2}-\d{2})", head, re.MULTILINE)
        newer = bool(film["watched"] and (not old or film["watched"] >= old.group(1)))
        # A watch with no stars on Letterboxd keeps the rating the log had
        # (a rewatch too). Tripped me up: it used to wipe it, which would have
        # lost the score of a film rated "4/5" in its Bluesky thread and then
        # logged on Letterboxd without stars.
        if newer:
            head = re.sub(r"(?m)^finished:.*\n?", "", head)
            if film["rating"]:
                head = re.sub(r"(?m)^rating:.*\n?", "", head)
            head = head.rstrip("\n")
            head += f"\nfinished: {film['watched']}"
            if film["rating"]:
                head += f"\nrating: {film['rating']}"
        if (newer or not_on_letterboxd) and not dry_run:
            path.write_text("---\n" + head + sep + rest, encoding="utf-8")
        if was_planned:
            return "Watched (from the watch list):"
        return "Watched (after the Bluesky thread):" if not_on_letterboxd else "Rewatch of"
    lines = [
        "---",
        f"title: {json.dumps(film['title'], ensure_ascii=False)}",
        f"year: {film['year']}" if film["year"] else "year:",
        "type: film",
        "status: finished",
        f"finished: {film['watched']}" if film["watched"] else "finished:",
    ]
    if film["rating"]:
        lines.append(f"rating: {film['rating']}")
    if poster:
        lines.append(f"poster: {json.dumps(poster)}")
    lines.append(f"letterboxd: {film['link']}")
    if film.get("tmdb", "").isdigit():
        lines.append(f"tmdb: {film['tmdb']}")
    lines += ["tags: []", "---"]
    if not dry_run:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "Added"


def write_entry(repo, slug, film, tz, dry_run):
    when = film["published"].astimezone(tz)
    name = f"{when:%Y-%m-%d-%H%M%S}-{slug}.txt"
    text = film["text"]
    # Same rule as Bluesky posts: template code in the text gets raw markers.
    if "{{" in text or "{%" in text:
        text = imp.RAW_OPEN + text + imp.RAW_CLOSE
    lines = [
        "---",
        f"date: {when:%Y-%m-%d %H:%M:%S %z}",
        f"log: {slug}",
        'chapter: "Rewatch"' if film["rewatch"] else "chapter:",
        f"source_url: {film['link']}",
        f"letterboxd_id: {film['id']}",
    ]
    if film["watched"]:
        lines.append(f"watched: {film['watched']}")
    if film["rating"]:
        lines.append(f"rating: {film['rating']}")
    if film["spoilers"]:
        lines.append("spoilers: true")
    lines.append("---")
    if not dry_run:
        (repo / "_entries" / name).write_text("\n".join(lines) + "\n" + text + ("\n" if text else ""), encoding="utf-8")
    return name


def add_tmdb(repo, slug, film, dry_run):
    """Films logged before "tmdb:" existed get it added, so their genres can
    be found exactly. Nothing else in the log changes."""
    path = repo / "_logs" / f"{slug}.md"
    if dry_run or not film.get("tmdb", "").isdigit() or not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    head, sep, rest = text[4:].partition("\n---\n")
    if re.search(r"^tmdb:", head, re.MULTILINE) or not re.search(r"^type:\s*film\s*$", head, re.MULTILINE):
        return
    lines = head.split("\n")
    at = next((i + 1 for i, l in enumerate(lines) if l.startswith("letterboxd:")), len(lines))
    lines.insert(at, f"tmdb: {film['tmdb']}")
    path.write_text("---\n" + "\n".join(lines) + sep + rest, encoding="utf-8")


def waiting_for_letterboxd(repo, film, statuses=("planned", "reading", "finished")):
    """The film's log if it hasn't come from Letterboxd yet (no "letterboxd:"
    line), or None. That's a "Want to watch" card (status: planned), a film
    Spec is watching with a Bluesky thread (status: reading), or one whose
    thread already gave it a score ("4/5" closes it, see close_books.py, so
    status: finished). statuses narrows it to some of those.

    Matched by title, typos forgiven (title_match.close_title), and by year
    if both have one. A year either side is allowed, because a film that
    comes out in late December in one country is often January elsewhere.
    """
    wanted = "|".join(statuses)
    for path in sorted((repo / "_logs").glob("*.md")):
        head = path.read_text(encoding="utf-8")[4:].partition("\n---\n")[0]
        if not (re.search(r"^type:\s*film\s*$", head, re.MULTILINE) and re.search(rf"^status:\s*({wanted})\s*$", head, re.MULTILINE)):
            continue
        if re.search(r"^letterboxd:", head, re.MULTILINE):
            continue
        title = re.search(r"^title:\s*(.*)$", head, re.MULTILINE)
        year = re.search(r"^year:\s*(\d{4})\s*$", head, re.MULTILINE)
        if title and title_match.close_title(film["title"], title.group(1).strip().strip('"')):
            if not (year and str(film.get("year", "")).isdigit()) or abs(int(year.group(1)) - int(film["year"])) <= 1:
                return path
    return None


def start_watchlist_film(repo, film, thread, dry_run=False):
    """A "Want to watch" card on the Films Board, from a "Watchlist:" post on
    the films Bluesky account (found by discover_shows.py).

    film: {"title", "year", "release", "platform"} as read from the post.
    It's named the same way a Letterboxd log is (title + year), and when
    Spec later logs the film on Letterboxd, sync() finds this card
    (waiting_for_letterboxd) and moves it to Watched instead of starting a new one.
    The poster and genres come by themselves afterwards (fetch_covers.py,
    fetch_genres.py). Returns a line for the run's report, or None if the
    film already has a log.
    """
    if waiting_for_letterboxd(repo, film):
        return None
    slug = film_slug(repo, film)
    path = repo / "_logs" / f"{slug}.md"
    if path.exists():
        return None
    lines = [
        "---",
        f"title: {json.dumps(film['title'], ensure_ascii=False)}",
        f"year: {film['year']}" if film.get("year") else "year:",
        "type: film",
        "status: planned",
        "started:",
        "finished:",
    ]
    if film.get("release"):
        lines.append(f"release: {json.dumps(film['release'])}")
    lines += [f"tags: {json.dumps([film['platform']] if film.get('platform') else [], ensure_ascii=False)}",
              f"bluesky_thread: {thread}", "---"]
    if not dry_run:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"Added film '{film['title']}' to the watch list"


def start_watching_film(repo, film, day, thread, dry_run=False):
    """A film Spec is watching, from a review post on the films Bluesky
    account (found by discover_shows.py), shaped like the anime reviews:
        John Wick chapter 2
        TBD                     <- or a score, "4/5", if it's already watched
        Amazon Prime
        Release Date 2017
    The replies in its thread come in like a book's posts. Then when Spec logs
    the film on Letterboxd, sync() finds this log (waiting_for_letterboxd)
    and moves it to Watched, so the film keeps one log. That works even if a
    "4/5" in the thread has already marked it watched.

    film: what discover_shows.read_review() read ("title", "year", "release",
    "platform", "rating", "watched"). day: the post's date, "2026-12-29".
    If the film is on the watch list, that card moves instead of a new log
    starting. Returns a line for the run's report, or None if there's
    nothing to do. A film already logged on Letterboxd isn't started again,
    so a rewatch thread doesn't get its own log (one log per film).
    Tripped me up: on the films account, review posts were always taken for
    shows, from back when Spec posted anime there. Spec's John Wick Chapter 2
    watch-through would have started a show on the Anime tab. Spec posts
    anime on the anime account now, so a review here is a film.
    """
    status = "finished" if film.get("watched") else "reading"
    dates = [("started", "" if film.get("watched") else day), ("finished", day if film.get("watched") else "")]
    card = waiting_for_letterboxd(repo, film, statuses=("planned",))
    if card:
        text = card.read_text(encoding="utf-8")
        head, sep, rest = text[4:].partition("\n---\n")
        head = re.sub(r"(?m)^status:.*$", f"status: {status}", head, count=1)
        for name, value in dates:
            head = re.sub(rf"(?m)^{name}:.*$", f"{name}: {value}".rstrip(), head, count=1)
        if film.get("rating"):
            head += f"\nrating: {film['rating']}"
        head = re.sub(r"(?m)^bluesky_thread:.*$", f"bluesky_thread: {thread}", head, count=1) if "bluesky_thread:" in head \
            else head + f"\nbluesky_thread: {thread}"
        if not dry_run:
            card.write_text("---\n" + head + sep + rest, encoding="utf-8")
        return f"Moved film '{film['title']}' from the watch list to {'Watched' if film.get('watched') else 'Watching'}"
    if waiting_for_letterboxd(repo, film):
        return None  # already being watched, or watched on Bluesky
    slug = film_slug(repo, film)
    path = repo / "_logs" / f"{slug}.md"
    if path.exists():
        return None
    lines = ["---", f"title: {json.dumps(film['title'], ensure_ascii=False)}",
             f"year: {film['year']}" if film.get("year") else "year:", "type: film", f"status: {status}"]
    lines += [f"{name}: {value}".rstrip() for name, value in dates]
    if film.get("release"):
        lines.append(f"release: {json.dumps(film['release'])}")
    if film.get("rating"):
        lines.append(f"rating: {film['rating']}")
    lines += [f"tags: {json.dumps([film['platform']] if film.get('platform') else [], ensure_ascii=False)}",
              f"bluesky_thread: {thread}", "---"]
    if not dry_run:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"Started film '{film['title']}' ({film.get('year') or 'no year'}), {'watched' if film.get('watched') else 'watching'}"


def film_log_by_tmdb(repo, tmdb):
    """The film log with this TMDB number (the film database number that
    Letterboxd's feed gives every film), or None. Each film has its own
    number, and remakes have different ones."""
    if not str(tmdb).isdigit():
        return None
    for path in sorted((repo / "_logs").glob("*.md")):
        head = path.read_text(encoding="utf-8")[4:].partition("\n---\n")[0]
        if re.search(r"^type:\s*film\s*$", head, re.MULTILINE) and re.search(rf"^tmdb:\s*{tmdb}\s*$", head, re.MULTILINE):
            return path
    return None


def film_slug(repo, film):
    """The film's log name. The year is part of it, so two films with the same
    title (remakes) stay apart. If a book or game already has that name, add
    "-film" so the two can never share a log. A film already on the watch
    list, or watched with a Bluesky thread, keeps its log's name, so logging
    it on Letterboxd moves that log. A film already on the site from
    Letterboxd is found by its TMDB number first, whatever its log is called.
    Tripped me up: John Wick Chapter 2's log was started from Bluesky as
    john-wick-chapter-2. The first Letterboxd entry found it by title and gave
    it the Letterboxd link, so it wasn't waiting any more, and the second
    entry, 14 seconds later, looked for john-wick-chapter-2-2017 and started
    a second log."""
    known = film_log_by_tmdb(repo, film.get("tmdb", ""))
    if known:
        return known.stem
    card = waiting_for_letterboxd(repo, film)
    if card:
        return card.stem
    slug = slugify(f"{film['title']} {film['year']}")
    path = repo / "_logs" / f"{slug}.md"
    if path.exists() and not re.search(r"^type:\s*film\s*$", path.read_text(encoding="utf-8"), re.MULTILINE):
        slug += "-film"
    return slug


def sync(repo, user, feed_bytes=None, dry_run=False):
    feed_bytes = feed_bytes or get(f"https://letterboxd.com/{user}/rss/")[0]
    tz = imp.site_timezone(repo)
    seen = known_ids(repo)
    done = []
    for film in read_feed(feed_bytes):
        if film["id"] in seen:
            add_tmdb(repo, film_slug(repo, film), film, dry_run)
            continue
        slug = film_slug(repo, film)
        poster = None
        try:
            poster = save_poster(film["poster"], slug, repo, dry_run)
        except Exception as err:  # noqa: BLE001 (a missing poster shouldn't stop the film)
            print(f"  Couldn't download the poster for {film['title']}: {err}")
        what = write_or_update_log(repo, slug, film, poster, dry_run)
        name = write_entry(repo, slug, film, tz, dry_run)
        seen.add(film["id"])
        done.append(f"{what} {film['title']} ({film['year']})"
                    f"{', ' + film['rating'] + '/5' if film['rating'] else ''} -> {name}")
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sync the Letterboxd diary onto the Films half.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    m = re.search(r"^letterboxd:\s*(\S+)", (repo / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE)
    if not m:
        print("No 'letterboxd:' name in _config.yml, so there's nothing to sync.")
        return 0
    done = sync(repo, m.group(1), dry_run=args.dry_run)
    for line in done:
        print(line)
    if not done:
        print("No new films.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
