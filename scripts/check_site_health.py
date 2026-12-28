#!/usr/bin/env python3
"""
check_site_health.py: once a week, look for anything broken on the site,
and write down what's wrong so Spec hears about it.

WHY
 The site runs on lots of automatic jobs: the Bluesky and Letterboxd syncs,
 the Final Fantasy fetch, picture fetching, the daily rebuild. When one of
 them breaks, it breaks quietly. Nothing on the site says so, and a missing
 cover or a sync that stopped can sit there for weeks before anyone notices.

WHAT IT CHECKS
 1. Every page and file on the live site. It starts at the front page,
    follows every link to another page of the site, and asks for every
    picture, video, stylesheet and script those pages use. Anything that
    doesn't load (like "404 not found") is listed with a page that uses it.
    Links to other websites (Bluesky, AniList, Letterboxd) aren't checked:
    they're slow to check, and another site being down for an hour would
    be a false alarm.
 2. The automatic jobs (GitHub Actions), including GitHub's own job that
    builds the site (pages-build-deployment). For each one:
    - its latest run must have worked. Runs GitHub cancelled or skipped
      don't count: the syncs share one queue, and GitHub cancels a waiting
      run when a newer one joins, which is normal;
    - a job that runs on a timer must have run in the last 2 days (the
      slowest timer is once a day);
    - GitHub must not have switched it off. Tripped me up (nearly):
      GitHub switches timers off by itself when a repo has had no activity
      for 60 days, and says nothing on the site when it does.

WHAT HAPPENS NEXT
 It writes what it found to a file (the name is given when it's run). An
 empty file means nothing is wrong. The workflow (weekly-health-check.yml)
 then opens a GitHub issue, assigned to Spec so GitHub emails them, or
 updates last week's if it's still open, or closes it once all is well.

 It only reads: it never changes the site or the repo.

HOW TO RUN IT
 python scripts/check_site_health.py report.md
 The job checks need GH_TOKEN (GitHub gives every workflow run one by
 itself; nothing is stored). Without it, only the live site is checked.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
THIS_WORKFLOW = ".github/workflows/weekly-health-check.yml"

# A plain name for our requests, so the site's logs show what's asking.
USER_AGENT = "by-spec-weekly-check"

# Which tag attributes point at another page or file of the site.
LINK_ATTRIBUTES = {
    "a": ["href"],
    "link": ["href"],
    "img": ["src"],
    "script": ["src"],
    "source": ["src"],
    "video": ["src", "poster"],
    "audio": ["src"],
}

# A safety stop: the site has under 1,000 pages and files, so more than
# this means something is going round in circles.
MAX_URLS = 5000

# Runs that ended like this don't say anything about whether the job works.
IGNORED_ENDINGS = {"cancelled", "skipped", "neutral", "action_required", "stale"}

MAX_AGE = timedelta(days=2)


def site_address():
    """The live site's address, from _config.yml (url + baseurl), ending in '/'."""
    config = (ROOT / "_config.yml").read_text(encoding="utf-8")
    url = re.search(r"^url:\s*(\S+)", config, re.M).group(1).strip("\"'")
    base = re.search(r"^baseurl:\s*(\S*)", config, re.M).group(1).strip("\"'")
    return url.rstrip("/") + "/" + base.strip("/") + "/"


# ---------------------------------------------------------------------------
# 1. The live site
# ---------------------------------------------------------------------------

class _LinkFinder(HTMLParser):
    """Collects every link-like attribute in one page (see LINK_ATTRIBUTES)."""

    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        wanted = LINK_ATTRIBUTES.get(tag, [])
        for name, value in attrs:
            if name in wanted and value:
                self.found.append((tag, value))


def is_page(url):
    """True for a page (to read for more links), False for a file such as a picture.
    Pages on this site end in '/' or '.html'."""
    path = urlsplit(url).path
    return path.endswith("/") or path.endswith(".html")


def links_in_page(html, page_url, site):
    """Every address on this site that the page links to or uses.

    Returns a set of full addresses, without '#part' or '?v=...' (the
    stylesheet's '?v=' only stops browsers using an old copy; it's the same
    file). Links to other websites, email links and so on are left out.
    """
    finder = _LinkFinder()
    finder.feed(html)
    found = set()
    for _tag, value in finder.found:
        full = urldefrag(urljoin(page_url, value.strip())).url
        parts = urlsplit(full)
        full = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        if full.startswith(site):
            found.add(full)
    return found


def fetch(url, read_body):
    """Ask for one address. Returns (status, body or ""), or (error words, "").

    Tries up to 3 times when the network or the server hiccups, so one slow
    moment doesn't end up in Spec's inbox. A "not found" is never retried:
    that answer is the problem itself.
    """
    last = ""
    for attempt in range(3):
        request = urllib.request.Request(url, method="GET" if read_body else "HEAD",
                                         headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = ""
                if read_body and "html" in response.headers.get("Content-Type", ""):
                    body = response.read().decode("utf-8", "replace")
                return response.status, body
        except urllib.error.HTTPError as err:
            if err.code < 500:
                return err.code, ""
            last = err.code
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last = f"didn't answer ({getattr(err, 'reason', err)})"
        time.sleep(2 * (attempt + 1))
    return last, ""


def check_live_site(site, fetcher=fetch):
    """Visit every page of the site and ask for every file the pages use.

    Returns (broken, pages, files): broken is a list of
    (address, what went wrong, a page that uses it).
    """
    used_on = {site: site}
    waiting = [site]
    pages = files = 0
    broken = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        while waiting and len(used_on) < MAX_URLS:
            batch, waiting = waiting, []
            answers = pool.map(lambda u: (u, fetcher(u, is_page(u))), batch)
            for url, (status, body) in answers:
                if is_page(url):
                    pages += 1
                else:
                    files += 1
                if status != 200:
                    broken.append((url, status, used_on[url]))
                    continue
                for link in links_in_page(body, url, site) if body else ():
                    if link not in used_on:
                        used_on[link] = url
                        waiting.append(link)
    return broken, pages, files


# ---------------------------------------------------------------------------
# 2. The automatic jobs
# ---------------------------------------------------------------------------

def github(path, token):
    """Read one thing from GitHub's API (read-only)."""
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    request = urllib.request.Request(f"{api}/{path}", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def nice_date(stamp):
    """'2026-12-27T23:05:12Z' -> '27 Dec'."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).strftime("%-d %b")


def job_problems(name, state, runs, on_timer, now):
    """What's wrong with one job, as plain sentences (none if it's fine).

    state: "active", or why GitHub switched it off.
    runs: its latest runs on main, newest first, as GitHub lists them.
    on_timer: True if it's meant to run by itself on a schedule.
    """
    if state == "disabled_inactivity":
        return [f"*{name}* was switched off by GitHub because the repo had no activity for 60 days. "
                "Turn it back on in the Actions tab (Enable workflow)."]
    if state != "active":
        return [f"*{name}* is switched off (Actions tab, Enable workflow turns it back on)."]
    problems = []
    finished = [r for r in runs if r.get("status") == "completed"
                and r.get("conclusion") not in IGNORED_ENDINGS]
    if finished and finished[0].get("conclusion") != "success":
        latest = finished[0]
        problems.append(f"*{name}*: its last run, on {nice_date(latest['created_at'])}, failed. "
                        f"[See what went wrong]({latest['html_url']})")
    if on_timer:
        if not runs:
            problems.append(f"*{name}* is meant to run by itself but has never run.")
        else:
            newest = datetime.fromisoformat(runs[0]["created_at"].replace("Z", "+00:00"))
            if now - newest > MAX_AGE:
                problems.append(f"*{name}* is meant to run by itself but hasn't run since "
                                f"{nice_date(runs[0]['created_at'])}.")
    return problems


def runs_on_timer(path):
    """True if a workflow file has a 'schedule:' (a timer)."""
    file = ROOT / path
    return file.exists() and re.search(r"^\s*schedule:", file.read_text(encoding="utf-8"), re.M) is not None


def check_jobs(repo, token, now):
    """Every job's problems, from GitHub's API. Skips this check itself, and
    old jobs whose files are gone (GitHub still lists them)."""
    problems = []
    for workflow in github(f"repos/{repo}/actions/workflows?per_page=100", token)["workflows"]:
        path = workflow["path"]
        if path == THIS_WORKFLOW:
            continue
        if not path.startswith("dynamic/") and not (ROOT / path).exists():
            continue
        runs = github(f"repos/{repo}/actions/workflows/{workflow['id']}/runs?branch=main&per_page=20",
                      token)["workflow_runs"]
        problems += job_problems(workflow["name"], workflow["state"], runs, runs_on_timer(path), now)
    return problems


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def describe(status):
    """A status number in plain words."""
    words = {404: "not found", 403: "not allowed", 500: "server error"}
    return f"{status} {words[status]}" if status in words else str(status)


def build_report(broken, pages, files, jobs, site, jobs_checked=True):
    """The issue text, in plain words. Empty when nothing is wrong."""
    if not broken and not jobs:
        return ""
    count = len(broken) + len(jobs)
    lines = [f"This week's check found {count} {'problem' if count == 1 else 'problems'}.", ""]
    if broken:
        lines += ["**Pages or files on the site that don't load**", ""]
        for url, status, page in sorted(broken):
            lines.append(f"- `{urlsplit(url).path}` ({describe(status)}), used on {urlsplit(page).path}")
        lines.append("")
    if jobs:
        lines += ["**Automatic jobs**", ""]
        lines += [f"- {problem}" for problem in jobs]
        lines.append("")
    lines.append(f"Checked {pages} pages and {files} files on {site}"
                 + ("" if jobs_checked else " (the jobs weren't checked: no GitHub token)") + ".")
    lines.append("This issue is updated each week while something is still wrong, "
                 "and closed by the first check that finds nothing.")
    return "\n".join(lines) + "\n"


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/check_site_health.py report.md")
    site = site_address()
    broken, pages, files = check_live_site(site)
    print(f"Visited {pages} pages and {files} files: {len(broken)} didn't load.")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    jobs = check_jobs(repo, token, datetime.now(timezone.utc)) if token and repo else []
    print(f"Jobs: {len(jobs)} problems" if token and repo else "Jobs not checked (no GH_TOKEN or GITHUB_REPOSITORY).")
    report = build_report(broken, pages, files, jobs, site, jobs_checked=bool(token and repo))
    Path(sys.argv[1]).write_text(report, encoding="utf-8")
    print(report or "Nothing wrong.")


if __name__ == "__main__":
    main()
