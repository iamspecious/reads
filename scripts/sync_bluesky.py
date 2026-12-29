#!/usr/bin/env python3
"""
sync_bluesky.py: keep logs up to date with their Bluesky threads.

WHAT IT DOES
 It looks at every log in _logs/. If a log is still being read
 (status: reading) AND has a bluesky_thread link, it runs the importer on
 that thread. The importer skips posts that are already on the site, so
 only new posts get added.

 It runs by itself every 30 minutes on GitHub (see
 .github/workflows/bluesky-sync.yml), so if you keep posting in your Bluesky
 thread, those posts show up on the site without you doing anything.

NEW BOOKS START BY THEMSELVES
 Before syncing, it looks for a new thread opened with "My thoughts as I go
 through <title> by <author>" and starts that book's log (see
 discover_books.py). Replies in the thread then sync as normal.

SAMPLES BECOME THE FULL BOOK
 After a sample's thread syncs, a post in it saying Spec bought the book
 takes the Sample label off (see discover_books.drop_sample_if_bought).

BOOKS FINISH BY THEMSELVES (only with a score)
 After each thread syncs, if one of Spec's posts in it has a score written
 as "x/5" (like "That was a solid 3/5"), the book is marked finished with
 that rating and that post's date. See close_books.py.

GAMES FROM THE TECH BY SPEC ACCOUNT
 Wish-list posts and "now playing" posts start or move game logs on the
 Games half. See discover_games.py.

SHOW REVIEWS FROM THE FILMS ACCOUNT
 It also looks for show (anime) reviews posted on the films Bluesky account
 and starts their logs, with cover art, on the Films half. See
 discover_shows.py.

WHY ONLY "reading" LOGS (and ones finished in the last 3 days)
 Once a book or show is finished (or dropped), there's soon nothing more to
 fetch, so it stops asking Bluesky about it. It keeps following a thread for
 3 days after it's finished, so last thoughts posted after the score still
 come in, and a show reviewed with a score straight away still gets its
 replies.
 Tripped me up: without the 3 days, a show posted with "3/5" on day one was
 "finished" before its first sync, so its thread was never fetched at all. That keeps each run quick and polite
 to Bluesky's servers. To sync a finished book one last time, use the
 "Import Bluesky thread" button instead.

WHY ONE BAD THREAD DOESN'T STOP THE OTHERS
 If one thread fails (deleted post, Bluesky hiccup), the others still sync.
 The run is marked as failed at the end, so you'd see a red X on GitHub,
 but nothing that worked is thrown away.

HOW TO RUN IT BY HAND (not needed normally)
     python scripts/sync_bluesky.py            add new posts
     python scripts/sync_bluesky.py --dry-run  just show what would be added
"""

import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import close_books
import discover_books
import discover_games
import discover_shows
import remove_deleted_posts
import import_bluesky

REPO = Path(__file__).resolve().parent.parent


# How long a finished log's thread keeps being followed.
FOLLOW_FINISHED = timedelta(days=3)


def logs_to_sync(repo, today=None):
    """Return (slug, thread link) for every log with a thread that's being read, or finished in the last 3 days."""
    today = today or date.today()
    found = []
    for path in sorted((repo / "_logs").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        # Only the front matter (between the first two --- lines) counts.
        parts = text.split("---", 2)
        fm = parts[1] if len(parts) == 3 else ""
        status = re.search(r"^status:\s*(\S+)", fm, re.MULTILINE)
        thread = re.search(r"^bluesky_thread:\s*(\S+)", fm, re.MULTILINE)
        finished = re.search(r"^finished:\s*(\d{4}-\d{2}-\d{2})", fm, re.MULTILINE)
        recent = bool(status and status.group(1) == "finished" and finished
                      and today - date.fromisoformat(finished.group(1)) <= FOLLOW_FINISHED)
        # "planned" too: a wish-list post's thread (Spec's thoughts on a game
        # they're looking forward to) comes in like any other.
        if status and (status.group(1) in ("reading", "planned") or recent) and thread:
            # The link may be written with or without quote marks.
            found.append((path.stem, thread.group(1).strip("\"'")))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sync every reading log that has a Bluesky thread.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    # Before anything else: take posts Spec deleted on Bluesky off the site
    # (remove_deleted_posts.py). First, so a deleted post's log is gone
    # before the new posts below are looked at. If Bluesky can't be asked,
    # nothing is removed and the sync carries on.
    try:
        for line in remove_deleted_posts.remove_deleted_posts(Path(args.repo), dry_run=args.dry_run):
            print(line)
    except (SystemExit, Exception) as err:  # noqa: BLE001 (any problem here shouldn't stop the sync)
        print(f"Couldn't check for deleted posts this time: {err}")

    # Then start a log for any new reading thread ("My thoughts as I go
    # through <title> by <author>"), so this same run syncs it too.
    # See discover_books.py. If Bluesky has a hiccup here, carry on: the
    # books already linked should still sync.
    try:
        handle = re.search(r"^bluesky:\s*(\S+)", (Path(args.repo) / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE).group(1)
        for line in discover_books.discover(Path(args.repo), handle, dry_run=args.dry_run):
            print(line)
    except (SystemExit, Exception) as err:  # noqa: BLE001 (any problem here shouldn't stop the sync)
        print(f"Couldn't check for new reading threads this time: {err}")

    # And games, including the wish list, from the Tech by Spec account
    # (discover_games.py).
    try:
        games = re.search(r"^bluesky_games:\s*(\S+)", (Path(args.repo) / "_config.yml").read_text(encoding="utf-8"), re.MULTILINE)
        if games:
            for line in discover_games.discover(Path(args.repo), games.group(1), dry_run=args.dry_run):
                print(line)
    except (SystemExit, Exception) as err:  # noqa: BLE001
        print(f"Couldn't check for new game posts this time: {err}")

    # Then show reviews and watch lists (discover_shows.py).
    try:
        # Anime reviews come from the Anime by Spec account and go on the
        # Anime tab. On the films account, a "Watchlist:" post is a FILM for
        # the Films tab's Board, and a review post is a film being watched
        # (TBD) or watched (a score), with its thread synced like a book's
        # (see sync_letterboxd.start_watching_film).
        config = (Path(args.repo) / "_config.yml").read_text(encoding="utf-8")
        for key in ("bluesky_anime", "bluesky_films"):
            account = re.search(rf"^{key}:\s*(\S+)", config, re.MULTILINE)
            if account:
                for line in discover_shows.discover(Path(args.repo), account.group(1), dry_run=args.dry_run,
                                                    films_account=(key == "bluesky_films")):
                    print(line)
    except (SystemExit, Exception) as err:  # noqa: BLE001
        print(f"Couldn't check for new show reviews this time: {err}")

    todo = logs_to_sync(Path(args.repo))
    if not todo:
        print("No logs to sync (none are 'reading', or just finished, with a bluesky_thread link).")
        return 0

    failed = []
    for slug, url in todo:
        print(f"\n=== {slug} ===")
        cmd = [url, slug, "--repo", args.repo] + (["--dry-run"] if args.dry_run else [])
        try:
            import_bluesky.main(cmd)
        except SystemExit as err:
            # The importer stops with SystemExit when something is wrong.
            # A plain exit (code 0 or None) is fine; anything else is a failure.
            if err.code not in (0, None):
                print(f"Could not sync {slug}: {err.code}")
                failed.append(slug)
                continue
        except Exception as err:  # a network error or a surprise in Bluesky's answer
            print(f"Could not sync {slug}: {err!r}")
            failed.append(slug)
            continue
        # A sample whose thread now says Spec bought the book becomes the
        # full book (discover_books.drop_sample_if_bought). Before the score
        # check, so a score after buying counts for the full book.
        bought = discover_books.drop_sample_if_bought(Path(args.repo), slug, dry_run=args.dry_run)
        if bought:
            print(bought)
        # The whole thread is in now, so check for a score post ("3/5").
        # Only after a sync that worked, so a half-synced thread never closes.
        done = close_books.close_if_scored(Path(args.repo), slug, dry_run=args.dry_run)
        if done:
            print(done)

    if failed:
        print(f"\nThese logs did not sync: {', '.join(failed)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
