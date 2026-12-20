#!/usr/bin/env python3
"""
remove_deleted_posts.py: if Spec deletes a post on Bluesky, take it off the
site too.

WHY
 The sync only ever ADDS posts. So a post Spec deleted (a mistake, a typo,
 the wrong show) stayed on the site for good.
 Tripped me up: Spec reviewed "Ghost in the Shell: Stand Alone Complex" by
 mistake, deleted the post, and posted the right ones. The site still had
 the deleted review, and its log even stopped the new watch-list post from
 making a card (the site thought that show was already logged).

WHAT IT CHECKS
 - Every entry from a Bluesky post in the last 30 days (older posts are
   very unlikely to be deleted, and checking everything on every sync
   would be slow).
 - The first post of every log made from Bluesky (its "bluesky_thread").
 It asks Bluesky for those posts, 25 at a time (the most Bluesky allows in
 one question). A post Bluesky no longer has was deleted.

WHAT IT REMOVES
 - The entry of a deleted post, and its pictures and videos (they're saved
   as assets/images/entries/<post id>-1.jpg and so on).
 - A log whose first post was deleted AND that has no entries left, with
   its cover picture. A log that still has other posts in it stays.

SAFETY
 - If Bluesky can't be asked (it's down, a network hiccup), nothing is
   removed: the error stops this, and the sync carries on without it.
 - If more than half of one account's checked posts look missing at once
   (and that's 3 or more), that's almost certainly Bluesky having a bad
   moment (or the account being paused), not Spec deleting half their
   posts. Nothing is removed for that account, and it says so.
 - Only Bluesky posts are ever checked: Letterboxd reviews, Wild Rift
   sessions and anything posted from /new have no Bluesky link, so they're
   never touched.

HOW IT RUNS
 At the start of every Bluesky sync (sync_bluesky.py), so a deleted
 post's log is gone before new posts are looked at. By hand:
   python scripts/remove_deleted_posts.py --dry-run   (only says what it would do)
"""

import argparse
import re
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_bluesky as imp  # noqa: E402  (Bluesky's web address and its polite "ask again" helper)

REPO = Path(__file__).resolve().parent.parent
DAYS = 30        # how far back entries are checked
BATCH = 25       # the most posts Bluesky answers about in one question
POST_URL_RE = re.compile(r"https://bsky\.app/profile/([^/\s]+)/post/([A-Za-z0-9]+)")


def front_matter_line(text, name):
    """The value of one "name: value" line in a file's front matter, or ""."""
    m = re.search(rf"^{name}:\s*(.*)$", text.split("\n---", 2)[0] if text.startswith("---") else "", re.MULTILINE)
    return m.group(1).strip().strip('"') if m else ""


def bluesky_entries(repo, since):
    """[(path, handle, post id, log slug)] for every entry from a Bluesky post
    made on or after `since` (a date)."""
    out = []
    for path in sorted((repo / "_entries").glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        m = POST_URL_RE.search(front_matter_line(text, "source_url"))
        day = front_matter_line(text, "date")[:10]
        if m and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and day >= since.isoformat():
            out.append((path, m.group(1), m.group(2), front_matter_line(text, "log")))
    return out


def bluesky_logs(repo):
    """[(path, handle, post id)] for every log made from a Bluesky post."""
    out = []
    for path in sorted((repo / "_logs").glob("*.md")):
        m = POST_URL_RE.search(front_matter_line(path.read_text(encoding="utf-8"), "bluesky_thread"))
        if m:
            out.append((path, m.group(1), m.group(2)))
    return out


def posts_still_there(handle, post_ids):
    """The post ids (of one account) that Bluesky still has.

    Bluesky wants each post written as at://<account's ID>/app.bsky.feed.post/<post id>.
    Tripped me up: the account's @name doesn't work there (Bluesky says
    "500"); it has to be the ID number, so that's looked up first.
    """
    did = imp.resolve_did(handle)
    ids = sorted(set(post_ids))
    found = set()
    for i in range(0, len(ids), BATCH):
        uris = [f"at://{did}/app.bsky.feed.post/{pid}" for pid in ids[i:i + BATCH]]
        answer = imp.http_get(f"{imp.API}/app.bsky.feed.getPosts?" + urllib.parse.urlencode({"uris": uris}, doseq=True))
        found |= {p["uri"].rsplit("/", 1)[-1] for p in answer.get("posts", [])}
    return found


def remove_deleted_posts(repo, today=None, dry_run=False):
    """Take deleted Bluesky posts (and logs left empty by them) off the site.
    Returns a line for each thing removed."""
    today = today or datetime.now(timezone.utc).date()
    entries = bluesky_entries(repo, today - timedelta(days=DAYS))
    logs = bluesky_logs(repo)

    # Group the posts to check by account, then ask Bluesky once per batch.
    by_account = {}
    for _, handle, pid, _ in entries:
        by_account.setdefault(handle, set()).add(pid)
    for _, handle, pid in logs:
        by_account.setdefault(handle, set()).add(pid)
    gone = set()
    done = []
    for handle, pids in sorted(by_account.items()):
        missing = pids - posts_still_there(handle, pids)
        if len(missing) >= 3 and len(missing) * 2 > len(pids):
            done.append(f"Skipped {handle}: {len(missing)} of {len(pids)} posts look missing, "
                        "which is more likely a Bluesky problem than deletions. Nothing removed.")
            continue
        gone |= {(handle, pid) for pid in missing}

    # 1. Entries of deleted posts, and their pictures.
    removed = set()
    for path, handle, pid, log in entries:
        if (handle, pid) in gone:
            pictures = sorted((repo / "assets" / "images" / "entries").glob(f"{pid}-*"))
            if not dry_run:
                path.unlink()
                for pic in pictures:
                    pic.unlink()
            removed.add(path.name)
            done.append(f"Removed {path.name} (deleted on Bluesky)" + (f" and {len(pictures)} picture(s)" if pictures else ""))

    # 2. Logs whose first post was deleted and that have nothing left in them.
    # (Entries removed just above don't count, even in a dry run where the
    # files are still there.)
    still_used = {front_matter_line(p.read_text(encoding="utf-8"), "log")
                  for p in (repo / "_entries").glob("*.txt") if p.name not in removed}
    for path, handle, pid in logs:
        if (handle, pid) not in gone:
            continue
        if path.stem in still_used:
            done.append(f"Kept {path.name}: its first post was deleted, but it still has other posts.")
            continue
        poster = front_matter_line(path.read_text(encoding="utf-8"), "poster")
        picture = repo / poster.lstrip("/") if poster.startswith("/assets/images/") else None
        if not dry_run:
            path.unlink()
            if picture and picture.exists():
                picture.unlink()
        done.append(f"Removed log {path.name} (its post was deleted on Bluesky)")
    return done


def main(argv=None):
    parser = argparse.ArgumentParser(description="Take posts deleted on Bluesky off the site.")
    parser.add_argument("--dry-run", action="store_true", help="only say what would be removed")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    for line in remove_deleted_posts(Path(args.repo), dry_run=args.dry_run) or ["No deleted posts."]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
