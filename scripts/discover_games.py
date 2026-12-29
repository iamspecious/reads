#!/usr/bin/env python3
"""
discover_games.py: put games on the site from Spec's Tech by Spec Bluesky
account (techbyspec.bsky.social), wish list included.

THE SHAPES OF A POST (a top post, not a reply)
 1. A wish-list game:
        Wishlist: Hollow Knight: Silksong
        Nintendo Switch 2             <- optional platform
        Release: 12 March 2027        <- optional; a date, a month, a year, or TBA
        (thoughts…)                   <- optional; they come in as an entry
    -> "Want to play" on the Games Board, or "Coming 12 Mar 2027".
 2. A game being played, then thoughts in replies as Spec plays:
        Title
        Platform
        Release date
    -> "Playing". The replies come in like a book's posts, and a later
       reply with a score ("4/5") marks it played (close_books.py).
 3. A finished game, reviewed:
        Title
        Score                          <- "4/5"
        Platform
        Release date
    -> "Played", with the stars.
    With "TBD" where the score goes (the same shape as Spec's anime
    reviews), it's shape 2: a game being played, not scored yet.
 The lines are read loosely, like the anime reviews: "Release date:",
 "Release:" or just a year all work, and score/platform can swap places.
 What makes shapes 2 and 3 a game post (so a chatty post never counts):
 a title on the first line, then within the next three lines a year (or
 "TBA") on its own "release" line.

IF THE GAME IS ALREADY ON THE SITE
 - On the wish list: starting it (shape 2 or 3) moves that same card to
   Playing or Played, and links the thread. No second card.
 - Played in seasons (Wild Rift) or anything with its own way of logging:
   left exactly as it is. Posts never create a second Wild Rift card or
   change its seasons, rank or stats.

THE COVER
 Found by fetch_covers.py (Steam first, then Wikipedia) in the
 "Fetch covers, portraits and genres" action, the same way books get theirs.

HOW IT RUNS
 Called by sync_bluesky.py at the start of every sync, on GitHub.
 By hand: python scripts/discover_games.py --dry-run
"""

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

import discover_books
import title_match  # the shared "is this the same title, typos and all?" check
import import_bluesky as imp

REPO = Path(__file__).resolve().parent.parent

# "Watchlist:" works too, so Spec can use either word on any account.
WISH_RE = re.compile(r"^\s*(?:wish|watch)\s*-?\s*list(?:ed)?\s*[:\-–—]\s*(?P<title>.+?)\s*$", re.IGNORECASE)
SCORE_RE = re.compile(r"(?<![\d./])([0-5](?:\.\d{1,2})?)\s*/\s*5(?![\d/])")
YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def read_release(line):
    """A release line as the site stores it: "2027-03-12", "2027", "TBA", or None."""
    text = re.sub(r"^\s*release(?:\s*date)?\s*[:\-–—]?\s*", "", line, flags=re.IGNORECASE).strip()
    if re.fullmatch(r"(tba|tbc|tbd|to be announced|coming soon)\.?", text, re.IGNORECASE):
        return "TBA"
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,})\.?,?\s+(\d{4})\b", text)   # 12 March 2027
    if not m:
        m2 = re.search(r"\b([A-Za-z]{3,})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", text)  # March 12, 2027
        if m2:
            m = (m2.group(2), m2.group(1), m2.group(3))
    else:
        m = (m.group(1), m.group(2), m.group(3))
    if m and m[1][:3].lower() in MONTHS:
        try:
            return date(int(m[2]), MONTHS[m[1][:3].lower()], int(m[0])).isoformat()
        except ValueError:
            pass
    # "Dec 2026" / "November 2026": a month, kept as "2026-12".
    # Tripped me up: Spec's first wish-list posts gave months, and only the
    # year was kept, so "Coming Jan 2027" read as just "2027".
    mm = re.search(r"\b([A-Za-z]{3,})\.?,?\s+(\d{4})\b", text)
    if mm and mm.group(1)[:3].lower() in MONTHS:
        return f"{mm.group(2)}-{MONTHS[mm.group(1)[:3].lower()]:02d}"
    year = YEAR_RE.search(text)
    return year.group(1) if year else None


def read_post(text):
    """What a post says, as a dict, or None if it isn't one of the shapes.

    kind: "wish", "playing" or "played"; title; release; rating; platform.
    """
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if not lines:
        return None
    wish = WISH_RE.match(lines[0])
    if wish:
        # The lines after the title, in any order: a release line and a
        # platform ("Nintendo Switch 2 or PS5"). Anything in brackets after
        # the platform is Spec's aside, so the tag leaves it off; the whole
        # post, aside included, still shows word for word as the entry.
        # Only the block above the first blank line is the header; below it
        # are Spec's thoughts, which must never be taken for a platform.
        # Tripped me up: "PS5 (unless I get a review code through …)" was
        # too long to count, so a line of thoughts became the platform.
        header = [l.strip() for l in (text or "").strip().split("\n\n")[0].splitlines() if l.strip()]
        release, platform = None, ""
        for l in header[1:4]:
            bare = re.sub(r"\s*\(.*$", "", l).strip(" -–—:|")
            if re.match(r"^\s*release", l, re.IGNORECASE) or read_release(l) == "TBA" or (YEAR_RE.search(l) and read_release(l) and len(bare) < 25 and not re.search(r"[a-z]{4,}\s+[a-z]{4,}", bare.lower().replace("november", "").replace("december", ""))):
                release = release or read_release(l)
            elif not platform and bare:
                platform = bare
        return {"kind": "wish", "title": wish.group("title"), "release": release, "rating": None, "platform": platform}
    head = lines[:4]
    if len(head) < 3:
        return None
    # The release line: one that starts with "Release", or a bare year. Only
    # if there's neither does a bare "TBA" (or TBC, TBD) count, and then the
    # last one, because a "TBD" straight after the title means "no score yet".
    # Tripped me up: "The Witch's Bakery / TBD / Nintendo Switch 2 / Release
    # Date: 2026" (the anime review shape) had its "TBD" taken for the
    # release date. That left no platform above it, so the game never showed.
    not_yet = re.compile(r"(tba|tbc|tbd)\.?", re.IGNORECASE)
    release_i = next((i for i in range(1, len(head))
                      if re.match(r"^\s*release", head[i], re.IGNORECASE) or YEAR_RE.fullmatch(head[i].strip(" ."))), None)
    if release_i is None:
        release_i = next((i for i in reversed(range(1, len(head))) if not_yet.fullmatch(head[i])), None)
    if release_i is None:
        return None
    rating = None
    platform = ""
    for i in range(1, release_i):
        m = SCORE_RE.search(head[i])
        if m and SCORE_RE.sub("", head[i]).strip(" stars.") == "":
            rating = m.group(1)
        elif not_yet.fullmatch(head[i]):
            continue  # "TBD" where the score goes: still playing, so no stars
        elif not platform:
            platform = head[i].strip(" -–—:|")
    if not platform:
        return None  # every game post names where it's played
    return {"kind": "played" if rating else "playing", "title": lines[0].strip(" -–—:|"),
            "release": read_release(head[release_i]), "rating": rating, "platform": platform}


def recent_posts(handle):
    feed = imp.xrpc("app.bsky.feed.getAuthorFeed", actor=handle, filter="posts_no_replies", limit=50)
    out = []
    for item in feed.get("feed", []):
        post = item["post"]
        record = post.get("record", {})
        if item.get("reason") or record.get("reply"):
            continue
        found = read_post(record.get("text"))
        if found:
            out.append((found, post))
    out.reverse()  # oldest first, so a wish-list post comes before "now playing it"
    return out


def write_head(path, head, rest):
    path.write_text("---\n" + head.strip("\n") + "\n---\n" + rest, encoding="utf-8")


def discover(repo, handle, dry_run=False):
    """Add or move games from Tech by Spec posts. Returns a list of what was done."""
    tz = imp.site_timezone(repo)
    games = {}
    for p in sorted((repo / "_logs").glob("*.md")):
        f = discover_books.read_front_matter(p)
        if f.get("type") == "game":
            games[p] = f
    linked = {imp.RKEY_IN_URL_RE.search(f.get("bluesky_thread", "")).group(1)
              for f in games.values() if imp.RKEY_IN_URL_RE.search(f.get("bluesky_thread", ""))}
    seen_wish = {discover_books.slugify(f.get("title", "")) for f in games.values()}
    done = []
    for post_info, post in recent_posts(handle):
        rkey = post["uri"].rsplit("/", 1)[-1]
        if rkey in linked or not re.fullmatch(r"[A-Za-z0-9]{1,64}", rkey):
            continue
        day = datetime.fromisoformat(post["record"]["createdAt"].replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d")
        thread = f"https://bsky.app/profile/{handle}/post/{rkey}"
        match = next((p for p, f in games.items() if title_match.close_title(post_info["title"], f.get("title", ""))), None)

        if match:
            text = match.read_text(encoding="utf-8")
            head, _, rest = text[4:].partition("\n---\n")
            f = games[match]
            # Wild Rift and anything else with its own way of logging: never touched.
            if "seasons:" in head or f.get("progress") or f.get("status") != "planned":
                continue
            if post_info["kind"] == "wish":
                # Already on the wish list. If it came in before wish posts
                # were linked (no thread yet), add the thread, platform and
                # release now, so Spec's thoughts come in as entries.
                if f.get("bluesky_thread"):
                    continue
                if post_info["release"]:
                    head = re.sub(r'(?m)^release:.*$', f'release: "{post_info["release"]}"', head, count=1) if "release:" in head \
                        else head + f'\nrelease: "{post_info["release"]}"'
                if post_info["platform"] and re.search(r"(?m)^tags: \[\]\s*$", head):
                    head = re.sub(r"(?m)^tags: \[\]\s*$", f"tags: {json.dumps([post_info['platform']], ensure_ascii=False)}", head, count=1)
                head += f"\nbluesky_thread: {thread}"
                if not dry_run:
                    write_head(match, head, rest)
                done.append(f"Linked wish-list post for '{f.get('title')}'")
                linked.add(rkey)
                continue
            # A wish-list game being started: move the same card along.
            head = re.sub(r"(?m)^status:.*$", "status: finished" if post_info["rating"] else "status: reading", head, count=1)
            head = re.sub(r"(?m)^started:.*$", f"started: {day}", head, count=1)
            head = re.sub(r"(?m)^finished:.*$", f"finished: {day}" if post_info["rating"] else "finished:", head, count=1)
            if post_info["rating"]:
                head += f"\nrating: {post_info['rating']}"
            # The card follows the new thread. Its old wish-list line goes,
            # so the log doesn't end up with two thread lines.
            head = re.sub(r"(?m)^bluesky_thread:.*\n?", "", head).rstrip("\n")
            head += f"\nbluesky_thread: {thread}"
            if not dry_run:
                write_head(match, head, rest)
            done.append(f"Moved '{f.get('title')}' from the wish list to {'Played' if post_info['rating'] else 'Playing'}")
            linked.add(rkey)
            continue

        slug = discover_books.slugify(post_info["title"])
        if not slug or slug in seen_wish or (repo / "_logs" / f"{slug}.md").exists():
            continue
        release = post_info["release"]
        lines = ["---", f"title: {json.dumps(post_info['title'], ensure_ascii=False)}"]
        if release and release != "TBA":
            lines.append(f"year: {release[:4]}")
        lines.append("type: game")
        if post_info["kind"] == "wish":
            lines += ["status: planned", "started:", "finished:"]
        elif post_info["kind"] == "playing":
            lines += ["status: reading", f"started: {day}", "finished:"]
        else:
            lines += ["status: finished", "started:", f"finished: {day}", f"rating: {post_info['rating']}"]
        if release:
            lines.append(f'release: "{release}"')
        lines.append(f"tags: {json.dumps([post_info['platform']] if post_info['platform'] else [], ensure_ascii=False)}")
        # Every post is linked, wish lists included, so Spec's thoughts come
        # in as entries and show under Latest.
        lines.append(f"bluesky_thread: {thread}")
        lines.append("---")
        if not dry_run:
            (repo / "_logs" / f"{slug}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        seen_wish.add(slug)
        linked.add(rkey)
        label = {"wish": "the wish list", "playing": "Playing", "played": "Played"}[post_info["kind"]]
        done.append(f"Added game '{post_info['title']}' to {label}")
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Add games from the Tech by Spec Bluesky account.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    m = re.search(r"^bluesky_games:\s*(\S+)", (repo / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE)
    if not m:
        print("No 'bluesky_games:' account in _config.yml.")
        return 0
    for line in discover(repo, m.group(1), dry_run=args.dry_run) or ["No new game posts."]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
