#!/usr/bin/env python3
"""
fetch_episode_counts.py: write down how many episodes each anime season
has, so the site can show how far through it Spec is ("3 of 12 episodes",
with a bar, in the Currently box and on the show's page).

WHAT IT WRITES
 One line in the log, for example:
   episodes: 12
 The site (_includes/episode-progress.html) compares it with the newest
 episode Spec has posted about.

WHERE IT COMES FROM
 AniList (a free anime database; no key). Every show log already has an
 "anilist:" link to its exact AniList page, saved when the log was made, so
 nothing is matched by title: the number at the end of the link is the
 show's ID, and AniList is asked about those IDs directly. One question
 covers up to 50 shows.

WHAT IT LEAVES ALONE
 - Logs that already have an "episodes:" line, so a number written by hand
   always wins.
   Tripped me up: AniList splits SpyXFamily's first season into two parts
   (12 episodes, then 13), and the log's link is to the first part, so it
   said 12. Spec's log covers all 25 ("S1 Ep 25" was the last post), so
   that one was written by hand as 25. Without that, Season 2's progress
   came out wrong (see "Numbers that carry on" in episode-progress.html).
 - Logs with no "anilist:" link, and books, films and games.
 - Shows AniList has no count for yet (a show still coming out often has
   none). Nothing is written, so they're asked about again next run, and
   the count shows up once AniList knows it.

HOW IT RUNS
 On GitHub, after each Bluesky sync and in the "Fetch covers, portraits
 and genres" action. By hand: python scripts/fetch_episode_counts.py
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discover_shows  # noqa: E402  (its polite AniList question)
import fetch_covers  # noqa: E402  (shares its log reader)

REPO = Path(__file__).resolve().parent.parent

# Shows per AniList question: AniList hands back at most 50 at a time.
BATCH = 50

QUERY = "query($ids:[Int]){Page(perPage:50){media(id_in:$ids,type:ANIME){id episodes}}}"


def anilist_id(link):
    """The show's ID from its AniList link ("https://anilist.co/anime/158927" gives 158927), or None."""
    m = re.search(r"anilist\.co/anime/(\d+)", link or "")
    return int(m.group(1)) if m else None


def logs_needing_counts(repo):
    """(path, AniList ID) for every show log that has an AniList link but no "episodes:" line yet."""
    out = []
    for path in sorted((repo / "_logs").glob("*.md")):
        _, _, _, _, f = fetch_covers.read_front_matter(path)
        if f.get("type") not in ("anime", "show") or "episodes" in f:
            continue
        show_id = anilist_id(f.get("anilist"))
        if show_id:
            out.append((path, show_id))
    return out


def ask_counts(ids, ask=None):
    """{AniList ID: episode count} for the shows AniList has a count for.

    ask() sends one question and returns AniList's answer; tests pass a
    pretend one so nothing touches the network.
    """
    ask = ask or (lambda body: discover_shows.ask_anilist(body))
    counts = {}
    for start in range(0, len(ids), BATCH):
        body = json.dumps({"query": QUERY, "variables": {"ids": ids[start:start + BATCH]}}).encode()
        answer = ask(body) or {}
        for media in ((answer.get("data") or {}).get("Page") or {}).get("media") or []:
            if isinstance(media.get("episodes"), int) and media["episodes"] > 0:
                counts[media["id"]] = media["episodes"]
    return counts


def add_episodes(path, count):
    """Write "episodes: N" into a log, right after its "anilist:" line, where it came from."""
    text, head, sep, rest, _ = fetch_covers.read_front_matter(path)
    lines = head.rstrip("\n").split("\n")
    at = len(lines)
    for i, line in enumerate(lines):
        if line.startswith("anilist:"):
            at = i + 1
    lines[at:at] = [f"episodes: {count}"]
    path.write_text("---\n" + "\n".join(lines) + sep + rest, encoding="utf-8")


def main(repo=REPO, ask=None):
    wanted = logs_needing_counts(repo)
    if not wanted:
        print("Every show already has its episode count.")
        return
    try:
        counts = ask_counts([show_id for _, show_id in wanted], ask)
    except OSError as err:
        # Nothing is written, so every show is asked about again next run.
        print(f"Couldn't ask AniList ({err}). The counts wait for the next run.")
        return
    found = 0
    for path, show_id in wanted:
        if show_id in counts:
            add_episodes(path, counts[show_id])
            found += 1
            print(f"  {path.stem}: {counts[show_id]} episodes")
    print(f"Episode counts: {found} found, {len(wanted) - found} not known yet.")


if __name__ == "__main__":
    main()
