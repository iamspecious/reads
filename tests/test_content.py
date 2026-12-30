"""
Checks every log and entry file in the repo, on every push.

Why: entries now arrive from three places (the /new page, the Bluesky
importer, and editing on github.com by hand). This is one safety net for all
of them. If something is off, the "Check" run on GitHub goes red and says
which file and why, instead of a post quietly going missing from the site.

What counts as "off":
  - an entry whose log doesn't exist (it would never show on any log page)
  - a missing or unreadable date, or one without a time zone
  - template code ("{{" or "{%") that isn't wrapped in raw markers, which
    could break the whole site build
  - a log with a type or status the site doesn't know about
  - template code inside a template's own comments (this broke the build once)
  - a step after "Fetch new posts" in the Bluesky sync that would be skipped
    when some shows fail, so the posts that did come in wouldn't be saved

Python can't read YAML (the front matter format) without an extra library,
so this reads the few simple fields by hand. The files are written by our own
tools in a fixed shape, which is what makes that safe.
"""

import re
import unittest
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RAW_OPEN, RAW_CLOSE = "{" + "% raw %" + "}", "{" + "% endraw %" + "}"
TYPES = {"book", "game", "show", "anime", "film"}
STATUSES = {"planned", "reading", "finished", "dropped"}


def split(path):
    """Return (front matter fields, body) for one file."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError(f"{path.name}: doesn't start with a --- front matter line")
    try:
        fm, body = text[4:].split("\n---\n", 1)
    except ValueError:
        raise AssertionError(f"{path.name}: front matter is never closed with ---")
    fields = {}
    for line in fm.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m:
            fields[m.group(1)] = m.group(2).strip()
    return fields, body


class ContentTests(unittest.TestCase):
    def logs(self):
        return {p.stem: split(p)[0] for p in (REPO / "_logs").glob("*.md")}

    def test_logs_are_valid(self):
        for slug, f in self.logs().items():
            with self.subTest(log=slug):
                self.assertRegex(slug, r"^[a-z0-9]+(-[a-z0-9]+)*$", "file name must be lowercase-with-dashes")
                self.assertTrue(f.get("title"), "needs a title")
                # Films and shows have a year instead (Letterboxd's feed and
                # Spec's show reviews don't name a director or studio).
                # Tripped me up: this first allowed it for films only, so the
                # first real show reviews failed the check.
                if f.get("type") in ("film", "show", "anime", "game"):
                    # Games from Tech by Spec posts have a year (or, on the
                    # wish list, maybe nothing yet), not a studio.
                    self.assertTrue(f.get("creator") or f.get("year") or f.get("status") == "planned",
                                    "needs a creator, a year, or to be on the wish list")
                else:
                    self.assertTrue(f.get("creator"), "needs a creator")
                self.assertIn(f.get("type"), TYPES)
                self.assertIn(f.get("status"), STATUSES)
                # Dates are only required for something you're on right now.
                # Books finished before the site existed (added from a
                # reading list) may have no dates at all.
                # Tripped me up: this used to insist on a start date (and a
                # finish date for finished books), which turned the Check red
                # for the whole back catalogue.
                if f.get("status") == "reading":
                    self.assertRegex(f.get("started", ""), r"^\d{4}-\d{2}-\d{2}$", "a log you're reading needs started: YYYY-MM-DD")
                for key in ("started", "finished"):
                    if f.get(key):
                        self.assertRegex(f[key], r"^\d{4}-\d{2}-\d{2}$", f"{key} must be YYYY-MM-DD")
                if f.get("bluesky_thread"):
                    self.assertRegex(f["bluesky_thread"].strip('"'), r"^https://bsky\.app/profile/[A-Za-z0-9.:_-]+/post/[A-Za-z0-9]+$",
                                     "bluesky_thread must be a link to a Bluesky post")
                # A character card's picture links (see _includes/character-card.html)
                # must be https, or scripts/fetch_portraits.py ignores them.
                text = (REPO / "_logs" / f"{slug}.md").read_text(encoding="utf-8").split("---", 2)[1]
                for key, val in re.findall(r"(?m)^\s+(portrait_page|portrait_url):[ \t]*(\S*)", text):
                    if val:
                        self.assertRegex(val.strip('"'), r"^https://", f"{key} must be an https:// link")
                if f.get("rating"):
                    # A number from 0 to 5, decimals allowed (like 2.53).
                    self.assertRegex(f["rating"], r"^\d(\.\d+)?$", "rating must be a number like 4 or 2.53")
                    self.assertLessEqual(float(f["rating"]), 5, "rating is out of 5")

    def test_entries_are_valid(self):
        logs = self.logs()
        files = sorted((REPO / "_entries").glob("*.txt")) + sorted((REPO / "_entries").glob("*.md"))
        for path in files:
            with self.subTest(entry=path.name):
                f, body = split(path)
                self.assertIn(f.get("log"), logs, "log must match a file in _logs/")
                # e.g. 2026-11-10 21:14:03 +0100. The offset matters: without it
                # a late-night post can land on the wrong day.
                datetime.strptime(f.get("date", ""), "%Y-%m-%d %H:%M:%S %z")
                ch = f.get("chapter", "")
                self.assertRegex(ch, r'^$|^\d+$|^".*"$', "chapter must be blank, a number, or quoted text")
                if f.get("source_url"):
                    # A Bluesky post, or a film's page on Letterboxd.
                    self.assertRegex(f["source_url"], r"^https://(bsky\.app/profile/[^/]+/post/[A-Za-z0-9]+|letterboxd\.com/[A-Za-z0-9_]+/film/[a-z0-9-]+/(\d+/)?)$")
                if f.get("rating"):
                    self.assertRegex(f["rating"], r"^\d(\.\d+)?$", "rating must be a number like 4 or 3.5")
                text = body.strip()
                # A post can be just a GIF or picture, with no words. That's fine,
                # as long as it has something to show.
                # Tripped me up: this used to reject every empty text, and the
                # first GIF-only post from Bluesky turned the Check run red.
                # A Letterboxd watch with no review is fine too: sync_letterboxd.py
                # keeps it on purpose, so the watch and its stars still show.
                # Tripped me up: the first one (a John Wick Chapter 2 "Rewatch"
                # with only stars) failed here.
                raw = path.read_text(encoding="utf-8")
                has_media = re.search(r"^(images|videos|matches|letterboxd_id):", raw, re.MULTILINE)
                self.assertTrue(text or has_media, "entry has no text, no pictures or GIFs, no matches, and isn't a Letterboxd watch")
                if re.search(r"^matches:", raw, re.MULTILINE):
                    self.check_matches(raw)
                if "{{" in text or "{%" in text:
                    self.assertTrue(text.startswith(RAW_OPEN) and text.endswith(RAW_CLOSE),
                                    "contains template code; it must be wrapped in raw markers")
                    inner = text[len(RAW_OPEN):-len(RAW_CLOSE)]
                    self.assertNotRegex(inner, r"\{%-?\s*endraw", "contains an endraw marker inside")
                # Every picture, GIF and video an entry lists must be in the repo.
                for src in re.findall(r'src:\s*"([^"]+)"', path.read_text(encoding="utf-8")):
                    self.assertTrue((REPO / src.lstrip("/")).exists(), f"media file {src} is missing from the repo")

    def check_matches(self, raw):
        """A Wild Rift session: every match needs a result, a champion and a K/D/A.

        Read by hand (no YAML library), so this relies on the fixed shape
        that /log-wild-rift-session writes: one "- result:" line starting
        each match, with its other fields indented under it.
        """
        fm = raw[4:].split("\n---\n", 1)[0]
        block = fm.split("matches:", 1)[1]
        matches = re.split(r"\n  - (?=result:)", "\n" + block)[1:]
        self.assertTrue(matches, "matches: is empty")
        for i, m in enumerate(matches, start=1):
            self.assertRegex(m, r"^result: (win|loss)\b", f"match {i}: result must be win or loss")
            self.assertRegex(m, r"\n    champion: \S", f"match {i}: needs a champion")
            self.assertRegex(m, r"\n    kda: \[\d+, \d+, \d+\]", f"match {i}: kda must look like [1, 2, 14]")

    def test_bluesky_sync_saves_what_worked(self):
        # Every step after "Fetch new posts" must say "!cancelled()" in its
        # "if:" line. Without it, GitHub skips the step whenever some shows
        # failed to sync, and the posts that did come in are never saved
        # (this happened on 28 Dec 2026; see .github/workflows/bluesky-sync.yml).
        text = (REPO / ".github" / "workflows" / "bluesky-sync.yml").read_text(encoding="utf-8")
        steps = text.split("\n      - ")
        names = [re.match(r"name: (.+)", s) for s in steps]
        start = next(n for n, m in enumerate(names) if m and m.group(1).strip() == "Fetch new posts")
        later = steps[start + 1:]
        self.assertTrue(later, "no steps after Fetch new posts")
        for step in later:
            name = step.splitlines()[0]
            # assertTrue, so a failure names the step without printing all of it.
            self.assertTrue(re.search(r"(?m)^        if: .*!cancelled\(\)", step), f"{name}: needs !cancelled() in its if: line")

    def test_no_template_code_in_template_comments(self):
        pattern = re.compile(r"\{%-?\s*comment\s*-?%\}(.*?)\{%-?\s*endcomment\s*-?%\}", re.S)
        files = [p for p in REPO.rglob("*") if p.suffix in (".html", ".xml", ".json")
                 and "_site" not in p.parts and ".git" not in p.parts]
        for path in files:
            for m in pattern.finditer(path.read_text(encoding="utf-8")):
                with self.subTest(file=str(path.relative_to(REPO))):
                    self.assertNotIn("{{", m.group(1))
                    self.assertNotIn("{%", m.group(1))


if __name__ == "__main__":
    unittest.main()
