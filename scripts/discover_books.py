#!/usr/bin/env python3
"""
discover_books.py: start a new book's log by itself when Spec opens a new
Bluesky thread for it.

THE MARKER
 Spec opens each reading thread with the same kind of first post:
     My thoughts as I go through A Court of Splintered Harmony by Sarah J Maas
 ("read through", "make my way through" and so on work too, and the
 "My" at the start can be left out.)
 Only that FIRST post needs the phrase. Everything after it is a reply in
 the thread ("Chapter 1: ...", a GIF, anything), and the normal sync picks
 those up because they're in the thread, whatever they say.

WHAT IT DOES
 1. Looks at Spec's recent posts on Bluesky (only new posts, not replies).
 2. For each one whose first line is "My thoughts as I go through <title>
    by <author>", made in the last 14 days, that no log is linked to yet:
      - if a book log with that title exists but has no thread yet (say,
        Spec started it on /new), it links that log to the thread;
      - otherwise it writes a new log: type book, status reading, started
        on the day of the post, linked to the post as its bluesky_thread.
 3. Then sync_bluesky.py runs as usual and pulls the whole thread in.

SAMPLES
 "Thoughts as I read through a sample of Dungeon Crawler Carl by Matt
 Dinniman" starts the log for "Dungeon Crawler Carl" (not "a sample of
 ..."), with a "sample: true" line, so the site shows a Sample label.
 If Spec then opens a normal thread for the same book, that same log
 carries on with the full book: the Sample label goes, it follows the new
 thread, and the sample's posts stay at the top. One log per book.
 (A score in the sample thread can close the sample, like any book. The
 full book then opens it again, without that score.)
 Spec may instead carry on in the sample's own thread after buying the
 book. A post there that says so ("I was curious enough to buy the first
 book", "I bought it") takes the Sample label off too (and the "To buy"
 tag, if it has one), and the thread carries on as the full book. See
 drop_sample_if_bought().

WHY ONLY THE LAST 14 DAYS
 So an old opening post can never bring back a book from long ago, for
 example after a log has been renamed or deleted on purpose.

WHY IT NEVER FINISHES THE PREVIOUS BOOK
 Finishing is Spec's call (with a date and a rating), so a new thread
 only ever starts something; it never closes anything.

AUTHOR SPELLING
 If the author is very close to one already on the site, the site's
 spelling is used. "Sarah J Mass" (as typed in the Silver Flames post)
 becomes "Sarah J. Maas", so her books stay together.
 Tripped me up: comparing names exactly would have made "Sarah J Mass" a
 different author from "Sarah J. Maas" because of one dot and one letter.

HOW IT RUNS
 Called by sync_bluesky.py at the start of every sync, on GitHub.
 By hand: python scripts/discover_books.py --dry-run
"""

import argparse
import difflib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import title_match  # the shared "is this the same title, typos and all?" check
import import_bluesky as imp

REPO = Path(__file__).resolve().parent.parent

# The opening phrase. Case doesn't matter. The word before "through" can be
# any short phrase: "go through", "read through", "make my way through".
# Tripped me up: the Splintered Harmony opener said "as I read through",
# and the first version only knew "as I go through", so the book never started.
# The title is everything up to the
# LAST " by ", so a title with "by" in it still works ("Stand by Me by ...").
# A full stop, colon or "..." at the end is ignored.
# "My" at the start is optional, and "a sample of" (or "the sample of")
# just before the title marks a sample; it's not part of the title.
OPENER_RE = re.compile(
    r"^\s*(?:my\s+)?thoughts as i\s+(?:\w+\s+){1,3}?through\s+"
    r"(?P<sample>(?:a|the)\s+sample\s+of\s+)?(?P<title>.+)\s+by\s+(?P<author>.+?)\s*[.!:…]*\s*$",
    re.IGNORECASE,
)

# How far back to look for a new opening post.
LOOKBACK = timedelta(days=14)


def read_front_matter(path):
    """The simple "key: value" lines of a log's front matter, as a dict."""
    text = path.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    fm = parts[1] if len(parts) == 3 else ""
    out = {}
    for line in fm.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"')
    return out


def slugify(title):
    """A title as a file name: "A Court of Splintered Harmony" -> "a-court-of-splintered-harmony"."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]


def tidy_author(author, known):
    """Use the site's spelling of an author when it's clearly the same person.

    "Close" means at least 85% alike once dots, spaces and case are ignored.
    One typo in a name passes; two different authors don't.
    """
    def key(name):
        return re.sub(r"[^a-z]", "", name.lower())

    best, best_score = author, 0.0
    for k in known:
        score = difflib.SequenceMatcher(None, key(author), key(k)).ratio()
        if score > best_score:
            best, best_score = k, score
    return best if best_score >= 0.85 else author


def recent_openers(handle, now):
    """Spec's opening posts from the last 14 days: (title, author, post, is it a sample?)."""
    feed = imp.xrpc("app.bsky.feed.getAuthorFeed", actor=handle, filter="posts_no_replies", limit=50)
    found = []
    for item in feed.get("feed", []):
        if item.get("reason"):
            continue  # a repost of someone else's post, not Spec's own
        post = item["post"]
        record = post.get("record", {})
        if record.get("reply"):
            continue
        created = datetime.fromisoformat(record.get("createdAt", "1970-01-01T00:00:00+00:00").replace("Z", "+00:00"))
        if now - created > LOOKBACK:
            continue
        first_line = (record.get("text") or "").strip().splitlines()[0] if record.get("text") else ""
        m = OPENER_RE.match(first_line)
        if m:
            found.append((tidy_title(m.group("title").strip()), m.group("author").strip(), post, bool(m.group("sample"))))
    return found


# Little words that stay lowercase in a title, unless they come first or last.
SMALL_WORDS = {"a", "an", "the", "and", "but", "or", "nor", "for", "so", "yet",
               "of", "on", "in", "at", "to", "by", "up", "as", "with", "from", "into"}


def tidy_title(title):
    """Give an all-lowercase title capital letters: "sunrise on the reaping" -> "Sunrise on the Reaping".

    Only a title typed ENTIRELY in lowercase is changed. If any capital
    letter is in it, Spec typed it on purpose ("A Court of Silver Flames",
    "iZombie"), so it's kept exactly as written.
    Tripped me up: the Sunrise on the Reaping opener was typed in lowercase,
    and the log and its title on the site came out in lowercase too.
    """
    if title != title.lower():
        return title
    words = title.split()
    out = []
    for i, w in enumerate(words):
        if 0 < i < len(words) - 1 and w in SMALL_WORDS:
            out.append(w)
        else:
            out.append(w[:1].upper() + w[1:])
    return " ".join(out)


def write_log(path, title, creator, started, thread, sample=False):
    """A new log file, in the same shape the /new page writes."""
    lines = [
        "---",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"creator: {json.dumps(creator, ensure_ascii=False)}",
        "type: book",
        "status: reading",
    ] + (["sample: true"] if sample else []) + [
        f"started: {started}",
        "finished:",
        "tags: []",
        f"bluesky_thread: {thread}",
        "---",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def link_thread(path, thread, started=None, sample=False):
    """Add a bluesky_thread line to an existing log that doesn't have one.

    A book on the TBR (status: planned) also moves to Reading, from the day
    of the opening post: that's how a card moves across the Board.
    A sample opener also adds the "sample: true" line.
    """
    text = path.read_text(encoding="utf-8")
    head, rest = text[4:].split("\n---\n", 1)
    head = re.sub(r"(?m)^bluesky_thread:.*\n?", "", head).rstrip("\n")
    if started and re.search(r"(?m)^status:\s*planned\s*$", head):
        head = re.sub(r"(?m)^status:.*$", "status: reading", head, count=1)
        head = re.sub(r"(?m)^started:.*$", f"started: {started}", head, count=1)
    if sample and not re.search(r"(?m)^sample:", head):
        head = re.sub(r"(?m)^(status:.*)$", r"\1\nsample: true", head, count=1)
    path.write_text("---\n" + head + f"\nbluesky_thread: {thread}\n---\n" + rest, encoding="utf-8")


# Words in a sample's thread that mean Spec now has the whole book.
# Tripped me up: Spec often writes "buy it" meaning "believe it" ("not
# really sure I buy it"), so "buy" alone never counts. It has to be:
#  - "I bought / I've bought / I purchased / I ordered" (past tense, said by
#    Spec, so "Carl bought a potion" doesn't count) followed in the same
#    sentence by the book, it, a copy, the series or "one" ("bought into"
#    means "believed", so that's left out);
#  - "enough to buy the (first) book": Spec's own words on Dungeon Crawler
#    Carl were "I was curious enough to buy the first book";
#  - "got / have / own the full (or whole) book".
# Only sample logs are checked, so these words in any other book's posts
# change nothing.
BOUGHT_RE = re.compile(
    r"\bI(?:'ve|’ve| have)?(?: just| finally| actually| went and)?\s+(?:bought|purchased|ordered)\b(?!\s+into)"
    r"[^.!?\n]{0,30}?\b(?:book|books|it|copy|series|one)\b"
    r"|\benough to (?:buy|get|order) (?:the|a|my) (?:\w+ )?(?:book|copy)\b"
    r"|\b(?:got|have|own) the (?:full|whole) book\b",
    re.IGNORECASE,
)


def says_bought_the_book(text):
    """The words that say Spec bought the book (like "enough to buy the first book"), or None."""
    m = BOUGHT_RE.search(text)
    return m.group(0) if m else None


def drop_sample_if_bought(repo, slug, dry_run=False):
    """Take the Sample label off a log once a post in it says Spec bought the book.

    Called by sync_bluesky.py after each thread syncs. The thread carries
    on as it was: same log, same thread, the posts before the purchase
    stay where they are. Returns a line saying what changed, or None.
    """
    path = repo / "_logs" / f"{slug}.md"
    if not path.exists() or read_front_matter(path).get("sample") != "true":
        return None
    for entry in sorted((repo / "_entries").glob("*.txt")):
        parts = entry.read_text(encoding="utf-8").split("---", 2)
        if len(parts) < 3 or not re.search(rf"(?m)^log:\s*{re.escape(slug)}\s*$", parts[1]):
            continue
        words = says_bought_the_book(parts[2])
        if words:
            if not dry_run:
                text = path.read_text(encoding="utf-8")
                head, rest = text[4:].split("\n---\n", 1)
                head = re.sub(r"(?m)^sample:.*\n?", "", head).rstrip("\n")
                # "To buy" (a reading-list tag) isn't true any more either.
                # Only that one tag goes; Spec's other tags stay as written.
                head = re.sub(r"(?m)^tags:.*$", lambda m: re.sub(r'"To buy",\s*|,\s*"To buy"|"To buy"', "", m.group(0)), head)
                path.write_text("---\n" + head + "\n---\n" + rest, encoding="utf-8")
            return f"  {slug}: the full book now, not a sample (\"{words}\" in {entry.name})"
    return None


def go_on_from_sample(path, thread):
    """Spec has started the full book after reading a sample: use the same log.

    The Sample label goes, the log follows the new thread, and it's back
    to Reading. If the sample was closed with a score, that finish date and
    score go too: they were for the sample, not the book. (The score is
    still in Spec's post, word for word.) The sample's posts stay where
    they are, at the top of the log.
    """
    text = path.read_text(encoding="utf-8")
    head, rest = text[4:].split("\n---\n", 1)
    head = re.sub(r"(?m)^(sample|rating|bluesky_thread):.*\n?", "", head).rstrip("\n")
    head = re.sub(r"(?m)^status:.*$", "status: reading", head, count=1)
    head = re.sub(r"(?m)^finished:.*$", "finished:", head, count=1)
    path.write_text("---\n" + head + f"\nbluesky_thread: {thread}\n---\n" + rest, encoding="utf-8")


def discover(repo, handle, now=None, dry_run=False):
    """Find new opening posts and start (or link) their logs. Returns a list of what was done."""
    now = now or datetime.now(timezone.utc)
    logs_dir = repo / "_logs"
    logs = {p: read_front_matter(p) for p in sorted(logs_dir.glob("*.md"))}
    linked = {imp.RKEY_IN_URL_RE.search(f["bluesky_thread"]).group(1)
              for f in logs.values() if f.get("bluesky_thread") and imp.RKEY_IN_URL_RE.search(f["bluesky_thread"])}
    authors = sorted({f["creator"] for f in logs.values() if f.get("creator")})
    tz = imp.site_timezone(repo)

    done = []
    # Oldest first, so a sample opener is dealt with before the full book's.
    # (Bluesky lists newest first.)
    openers = sorted(recent_openers(handle, now), key=lambda o: o[2]["record"].get("createdAt", ""))
    for title, author, post, sample in openers:
        rkey = post["uri"].rsplit("/", 1)[-1]
        if rkey in linked or not re.fullmatch(r"[A-Za-z0-9]{1,64}", rkey):
            continue  # already has a log, or not a normal post ID
        thread = f"https://bsky.app/profile/{handle}/post/{rkey}"
        slug = slugify(title)
        if not slug:
            continue
        path = logs_dir / f"{slug}.md"
        if not path.exists():
            # A book on the TBR, or one Spec read a sample of, typed a little
            # differently in the opener ("Howls Moving Castle"): use that
            # card rather than a new one.
            near = next((p for p, f in logs.items() if (f.get("status") == "planned" or f.get("sample") == "true")
                         and f.get("type") == "book" and title_match.close_title(title, f.get("title", ""))), None)
            if near:
                path = near
        if path.exists():
            existing = logs.get(path, {})
            if existing.get("bluesky_thread"):
                # After a sample, the full book goes on in the same log.
                if existing.get("sample") == "true" and not sample:
                    if not dry_run:
                        go_on_from_sample(path, thread)
                    done.append(f"'{existing.get('title', title)}' goes on from its sample to the full book, in the new thread")
                    linked.add(rkey)
                    continue
                print(f"  Skipped '{title}': a log called {slug} already follows a different thread.")
                continue
            started = datetime.fromisoformat(post["record"]["createdAt"].replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d")
            if not dry_run:
                link_thread(path, thread, started, sample)
                logs[path] = read_front_matter(path)
            moved = " and moved it from the TBR to Reading" if existing.get("status") == "planned" else ""
            done.append(f"Linked existing log '{existing.get('title', title)}' to its new {'sample ' if sample else ''}thread{moved}")
            continue
        creator = tidy_author(author, authors)
        started = datetime.fromisoformat(post["record"]["createdAt"].replace("Z", "+00:00")).astimezone(tz).strftime("%Y-%m-%d")
        if not dry_run:
            write_log(path, title, creator, started, thread, sample)
            logs[path] = read_front_matter(path)
        done.append(f"Started {'a sample of ' if sample else ''}'{title}' by {creator} (from {started})")
        linked.add(rkey)
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start logs for new Bluesky reading threads.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    handle = re.search(r"^bluesky:\s*(\S+)", (repo / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE).group(1)
    done = discover(repo, handle, dry_run=args.dry_run)
    for line in done:
        print(line)
    if not done:
        print("No new reading threads.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
