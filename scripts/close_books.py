#!/usr/bin/env python3
"""
close_books.py: finish a book by itself when Spec posts its score.

THE RULE
 A book being read closes ONLY when one of Spec's own posts in that book's
 Bluesky thread has a score written as a number over 5:
     "That was a solid 3/5."      -> finished, rating 3
     "3.5/5 for this one"         -> finished, rating 3.5
 Spec asked for exactly this: the "x/5" has to be there, so there's real
 context that the book is done. Words alone ("I finished it!") never close
 a book.

WHAT IT CHANGES
 In _logs/<book>.md: status: finished, finished: the date of that post, and
 rating: the number exactly as written. Nothing else.

WHAT COUNTS AS A SCORE
 A number from 0 to 5 (decimals allowed), a slash, then 5. Spaces around
 the slash are fine ("3 / 5"). These do NOT count:
     "13/5" or "3/50"   (bigger numbers, not a score out of 5)
     "3/5/2026"         (a date)
     "6/5"              (more than 5 out of 5)
 Tripped me up (nearly): a plain search for "3/5" also matches inside a
 date like "13/5/2026", so the numbers either side are checked too.

A SCORE THAT ISN'T FINAL YET
 A post with a score that also says "so far" (or "thus far", "up to now",
 "until now", "halfway") is a score along the way, so it finishes nothing.
 The sync's log says which post it skipped and why.
 Tripped me up: Spec's SpyXFamily reply at episode 3 ("I know it's all
 gonna go down hill from here... but so far it's giving me the same
 vibes... Solid 5/5") would have marked the show watched.
 "for now" is NOT on the list: Spec's A Court of Splintered Harmony post
 "So yeah it's a 3/5 for now." was the final score. Of Spec's 37 posts
 with a score up to 22 Dec 2026, only those two would change.

WHICH POST WINS
 The first post in the thread (oldest) with a score. Only posts from the
 log's own thread on count: a book that began as a sample keeps the
 sample's posts at the top, and a score there was for the sample. Once the book is
 closed the sync stops visiting it, so a later post can't change it.

TO UNDO
 If a book closes by mistake (say a post compared it to another book's
 score), set status: reading again, remove the finished/rating lines, and
 add that post's ID (the end of its Bluesky link) to the log:
     ignore_scores_in: ["3n5aqkcnv6k2z"]
 The thread starts syncing again on the next run, and that post's score
 is skipped from then on.
 Tripped me up: without that line, the same post closed it again on the
 very next sync. Spec's SpyXFamily reply "so far... Solid 5/5", written
 at episode 3, would have marked the show Watched.

HOW IT RUNS
 Called by sync_bluesky.py after each book's thread is synced, on GitHub.
"""

import re
from pathlib import Path

# A score out of 5. (?<![\d./]) and (?![\d/]) stop it matching part of a
# bigger number or a date.
SCORE_RE = re.compile(r"(?<![\d./])([0-5](?:\.\d{1,2})?)\s*/\s*5(?![\d/])")
DATE_RE = re.compile(r"^date:\s*(\d{4}-\d{2}-\d{2})", re.MULTILINE)
# Words that say a score is only for now (see A SCORE THAT ISN'T FINAL YET).
NOT_FINAL_RE = re.compile(r"\b(?:so far|thus far|up (?:to|till|until) now|until now|half ?way)\b", re.IGNORECASE)


def find_score(text):
    """The score in a post as written ("3", "3.5"), or None."""
    m = SCORE_RE.search(text or "")
    return m.group(1) if m else None


def not_final_words(text):
    """The words that make a score "only so far" ("so far"), or None."""
    m = NOT_FINAL_RE.search(text or "")
    return m.group(0) if m else None


def entries_for(repo, slug):
    """(date, body, link to the post) for each Bluesky entry of this log, oldest first."""
    out = []
    for path in sorted((repo / "_entries").glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        head, _, body = text[4:].partition("\n---\n")
        if not re.search(rf"^log:\s*{re.escape(slug)}\s*$", head, re.MULTILINE):
            continue
        if not re.search(r"^source_url:\s*https://bsky\.app/", head, re.MULTILINE):
            continue  # only posts from the Bluesky thread count
        date = DATE_RE.search(head)
        link = re.search(r"^source_url:\s*(\S+)", head, re.MULTILINE).group(1)
        if date:
            out.append((date.group(1), body, link))
    return out


def close_if_scored(repo, slug, dry_run=False):
    """Finish the book if a post in its thread has a score. Returns a message, or None."""
    log = repo / "_logs" / f"{slug}.md"
    text = log.read_text(encoding="utf-8")
    head, sep, rest = text[4:].partition("\n---\n")
    if not re.search(r"^status:\s*reading\s*$", head, re.MULTILINE):
        return None
    found = entries_for(repo, slug)
    # Start at the thread's first post (entries are in time order). If
    # it isn't here, every post counts, as before.
    thread = re.search(r"^bluesky_thread:\s*(\S+)", head, re.MULTILINE)
    start = next((i for i, e in enumerate(found) if thread and e[2] == thread.group(1)), 0)
    # Posts whose score doesn't count, listed by ID (see TO UNDO above).
    skip = re.search(r"^ignore_scores_in:(.*)$", head, re.MULTILINE)
    skip = set(re.findall(r"[A-Za-z0-9]+", skip.group(1))) if skip else set()
    for date, body, link in found[start:]:
        score = find_score(body)
        if score is None or link.rstrip("/").rsplit("/", 1)[-1] in skip:
            continue
        words = not_final_words(body)
        if words:
            print(f"  {slug}: skipped the {score}/5 in {link}, because it says \"{words}\"")
            continue
        head = re.sub(r"(?m)^status:.*$", "status: finished", head, count=1)
        head = re.sub(r"(?m)^(finished|rating):.*\n?", "", head).rstrip("\n")
        head += f"\nfinished: {date}\nrating: {score}"
        if not dry_run:
            log.write_text("---\n" + head + sep + rest, encoding="utf-8")
        return f"Finished {slug}: rated {score}/5 on {date}"
    return None
