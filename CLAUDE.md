# CLAUDE.md — house rules for working on this repo

This is **Books by Spec**, **Tech by Spec**, **Films by Spec** and **Anime by Spec**: Spec's live reading, gaming, film and anime logs, a Jekyll site on GitHub Pages at https://iamspecious.github.io/reads/. The README explains how everything works for Spec; this file is for Claude.

## How Spec likes things done

- **Ask before anything goes live.** Work on a branch, open a pull request, and merge only when Spec says so ("post it", "go live", "merge").
- **Every change that goes live gets a portfolio dev log entry.** See "Portfolio dev log" at the end.
- **Never write words on the site in Spec's voice.** Entry text is Spec's own, unchanged. No taglines, slogans or filler. Labels like "Latest" are fine.
- **Plain English for Spec.** Short sentences, everyday words, technical terms explained. Say what you checked and what you couldn't.
- **No keys, tokens or passwords** anywhere in the repo or on the site. This was decided deliberately (see the top of `assets/js/new-entry.js`).
- **No tracking, no outside scripts or fonts.** Media is downloaded into the repo, never hotlinked.

## Code rules

- **Keep it simple and light.** This is a small project. Pick the plain, well-known way to solve a problem; don't reinvent the wheel or over-engineer. Use only free, public sources (no keys). Code should be clean, safe and easy to follow.
- **Names say what things do.** Files, functions and workflows get plain, descriptive names (`title_match.py`, `logs_needing_covers()`, `fetch-pictures-and-genres.yml`), never jargon or a leftover old name. Python files and functions use snake_case.
- **One place per job.** If two scripts need the same check, share it (title matching lives in `scripts/title_match.py`). Don't copy it.
- Comment every script and template with **why** each part exists, in very plain English (like explaining to a kid).
- When something trips you up, add a "Tripped me up:" note in a comment where it happened.
- **Never put comments in generated files** (entries, the search index, images). Notes about them go in the script that makes them.
- **Liquid reads inside `{% comment %}` blocks.** Never write two curly braces, or a curly brace followed by a percent sign, inside a template comment: it breaks the build. `tests/test_content.py` checks for this.
- Run `python -m unittest discover -s tests` before pushing. The *Check* action runs it on every push.
- To check a build locally, the github-pages gem (Jekyll 3.10) is what GitHub uses.

## Where things live

| What | Where |
|---|---|
| Logs (one per book, game or show) | `_logs/<slug>.md` |
| Entries (one per post or session) | `_entries/YYYY-MM-DD-HHMMSS-<slug-or-post-id>.txt` |
| Pictures, GIFs, videos | `assets/images/entries/` |
| Champion portraits | `assets/images/champions/<name>.png` (fetched by a workflow) |
| Character portraits | `assets/images/characters/<log slug>.<ext>` (`scripts/fetch_portraits.py`, same workflow) |
| Final Fantasy card from the Lodestone | `scripts/fetch_lodestone.py` (the *Fetch Final Fantasy character* action; link in the `LODESTONE_CHARACTER_LINK` secret) |
| Books / Tech halves | `_data/sections.yml` |
| Bluesky import and sync | `scripts/import_bluesky.py`, `scripts/sync_bluesky.py` |
| New books from Bluesky openers | `scripts/discover_books.py` (runs at the start of every sync) |
| Posting calendar on each front page (like GitHub's, no streaks) | `_includes/posting-calendar.html` (built with the site; the *Rebuild the site daily* action moves it on each day) |
| Series (books of one series, seasons of one show) | `scripts/fetch_series.py`, `_includes/series-list.html` |
| Episode progress for shows being watched | `scripts/fetch_episode_counts.py`, `_includes/episode-progress.html` |
| Weekly health check (broken pages or pictures, failed or stopped jobs; opens an issue for Spec) | `scripts/check_site_health.py`, run by the *Weekly health check* action |
| Films from Letterboxd | `scripts/sync_letterboxd.py` (the *Sync Letterboxd* action; posters in `assets/images/films/`) |

Entries are `.txt` (not Markdown) so text shows exactly as written. A post Spec deletes on Bluesky is taken off the site at the next sync, with its log if that was the log's first post and nothing else is in it (`scripts/remove_deleted_posts.py`, run first by `sync_bluesky.py`). Text containing two curly braces or a curly brace followed by a percent sign is wrapped in raw markers (see `_includes/entry-text.html`).

## Starting a book from Bluesky

Spec opens each reading thread with "My thoughts as I go through <title> by <author>" (or "read through"; any short phrase before "through" works). The sync starts that book's log by itself (see `scripts/discover_books.py`). A title typed all in lowercase gets capital letters ("Sunrise on the Reaping"); one with any capitals is kept as typed. If Spec asks why a new book didn't appear, check the first post really starts with that phrase and was made in the last 14 days, then read the *Sync Bluesky threads* run log.

The "My" is optional. "Thoughts as I read through **a sample of** <title> by <author>" starts the book's log with `sample: true` (a "Sample" label on the site). A later normal opener for the same book carries on in that log (`go_on_from_sample()`): one log per book, and only scores from the new thread can close it. If Spec carries on in the sample's own thread instead, a post there saying they bought the book ("I was curious enough to buy the first book") takes off `sample: true` and the "To buy" tag (`drop_sample_if_bought()`, run by the sync after each thread). "Buy it" alone never counts: Spec uses it to mean "believe it".

## Finishing a book or game

A book with a `bluesky_thread` finishes **by itself** when one of Spec's posts in the thread has a score written as "x/5" (see `scripts/close_books.py`): status finished, that post's date, rating as written. Spec asked that only "x/5" closes a book, never words alone. To reopen one closed by mistake: `status: reading`, remove `finished:` and `rating:`, and add `ignore_scores_in: ["<post id>"]` with the ID of the post that closed it, or the next sync closes it again. Shows close the same way. A post whose score comes with "so far" (or "thus far", "up to now", "until now", "halfway") is skipped by itself (`not_final_words()`); "for now" still counts, because Spec's "3/5 for now" on A Court of Splintered Harmony was final. Any other mid-way score needs `ignore_scores_in`.

To finish one by hand, run **Sync Bluesky threads** first if the log has a `bluesky_thread`, because syncing stops once it's finished. Then in `_logs/<slug>.md`: `status: finished`, `finished: YYYY-MM-DD`, and `rating:` out of 5 if Spec gives one (decimals allowed, use their number exactly). Open a PR and ask before merging.

## Adding books from Spec's reading list

Spec keeps a reading list in a phone app (Read and Did Not Finish columns) and may send screenshots of it.

- One log per book: `type: book`, `status: finished` (Read) or `status: dropped` (Did Not Finish, shown on the site as "Did not finish").
- `started:` and `finished:` stay blank unless Spec gives dates. Only `status: reading` logs need a start date.
- `rating:` from the "3/5" at the start of a note (3.5/5 becomes `3.5`). No number means no rating line.
- The note goes **word for word** as the log body, rating and "DNF -" included, curly apostrophes included. Never reword or tidy it.
- **If a note is cut off** in the screenshot (ends in "…"), leave the note out and ask Spec for the full text. Never guess an ending.
- Fix only **titles and author names** (Hero's → Heroes, Pat Baker → Pat Barker, R.F Chang → R.F. Kuang), and say which you fixed.
- Genre hashtags become `tags:` ("#HistoricalFiction" → "Historical Fiction"). Leave out list-keeping tags: #Books, #Bought, #TBR, #DNF, #Currently.
- Check a log with that slug doesn't already exist before adding it.

## Board, TBR and wish lists

`status: planned` is the TBR / wish list ("Want to read/play/watch" from `want:` in `_data/sections.yml`); games can have `release: "2027-03-12"` (or a year, or "TBA") and show "Coming …". Planned logs appear on each tab's Board (`_includes/board.html`), never in Logs. Cards move by status: a book opener links a planned book (`discover_books.py`, near-typo titles too) and makes it reading; Tech by Spec posts start or move games (`scripts/discover_games.py`, `bluesky_games:` in `_config.yml`); covers come from `scripts/fetch_covers.py` (Open Library, Steam, Wikipedia) into `assets/images/covers/`. **Never let Tech by Spec posts touch Wild Rift** (seasons/progress logs). Anime watch-list posts ("Watchlist: title" or "Wishlist: title", both accepted) make planned anime cards (`discover_shows.py`), and a later review moves the same card. The same posts on the **films** account make planned **film** cards (`sync_letterboxd.start_watchlist_film`, poster from Wikipedia via `fetch_covers.py`), and logging the film on Letterboxd moves that card to Watched (`waiting_for_letterboxd()`). Notes from Spec's TBR spreadsheet that are written *to* Spec (second person) are not Spec's words, so they never go on the site; their own reasons from the reading app do. No scores or ranking from the spreadsheet on the site.

## Films

Watched films come from Spec's Letterboxd diary (`scripts/sync_letterboxd.py`; watch-list cards come from the films Bluesky account, see the Board section): one log per film (`type: film`, `year:` instead of `creator:`), one entry per watch with the review word for word. The feed carries Spec's full name: never put it on the site. Don't hand-edit film logs except to fix something Spec asks about; the next sync won't overwrite them. **A watch-through on Bluesky:** a review post on the films account (the anime review shape: title, "TBD" or a score, platform, release year) starts that film's log as Watching (`status: reading`), and the thread's replies come in like a book's (`sync_letterboxd.start_watching_film()`, run by `discover_shows.py`). When Spec logs the film on Letterboxd, the same log moves to Watched and gets the Letterboxd details (`waiting_for_letterboxd()`: any film log with no `letterboxd:` line, even one a "4/5" in the thread already closed), so each film keeps one log. After that, a film is found by its `tmdb:` number first (`film_log_by_tmdb()`), whatever its log is called, and a log on the genres "not found" list gets another try once it has the number (`fetch_genres.try_again()`). A review post on the films account is always a film: Spec said so (John Wick Chapter 2 would have come in as a show), and AniList can't decide it (it matched "Avengers: Doomsday" to an anime).

Anime has its own tab, **Anime by Spec** (`anime:` in `_data/sections.yml`; its own logo `assets/images/logo-anime-160.jpg`, the animebyspec Bluesky profile picture, and its own warm sunset colours in `.theme-anime`). Shows (mostly anime) come from review posts on the anime Bluesky account, `bluesky_anime:` in `_config.yml` (older anime reviews from the films account, `bluesky_films:`, are already on the site; a new review there is a film, see Films) (`scripts/discover_shows.py`, run by the Bluesky sync): `type: anime` (or `show` if AniList doesn't know it), `year:`, cover art from AniList in `assets/images/films/`, and the thread synced like a book's. A review post is a top post with a score ("x/5") or "TBD" in its first two lines and a year in its first five; see the README for the shape. Each season is its own log.

## Genres

**Typos:** every title lookup (covers, genres, matching a post to a log) uses `scripts/title_match.py`: `close_title()` (90% alike, same numbers; Roman numerals count) and `wikipedia_spelling()` (Wikipedia's "did you mean"). A game whose title is a small typo gets its real name from Wikidata; anime from AniList. Spec shouldn't ever have to correct a one-letter slip.

`genres:` in a log (e.g. `genres: ["Seinen", "Drama"]`) comes from `scripts/fetch_genres.py`: AniList for anime, Wikidata for films (by `tmdb:`, which `sync_letterboxd.py` saves) and games, Open Library for books with no genre tags of Spec's own (every edition it lists; if it has nothing, what at least half of Spec's other books by the same author share, given two or more). It runs after each sync and in *Fetch covers, portraits and genres*. `_includes/genre-chips.html` shows them; books without `genres:` show Spec's own tags instead. `genres:` is a separate line from `tags:`, so Spec's tags are never changed. Misses go in `scripts/.genres-not-found.txt`. When a source does give a genre but the list of genre names (`GENRE_WORDS` in `fetch_genres.py`) has nothing for it, add one: Spec said to go ahead with these (31 Dec 2026, after Animal Crossing's "life simulation game" was dropped and Simulation was added). Take the log off the "not found" list in the same change, so it's looked up again. Genres will feed a yearly "Wrapped" page later.

## Series

`series:` and `series_number:` in a log group a series' books (or one show's seasons) on Logs and on each log page (`_includes/series-list.html`; which numbers show is in `_includes/series-number.html`). Each series list starts closed: Spec asked for that, because a series only matters when it's what you're looking for. `scripts/fetch_series.py` fills them in after each sync: Wikidata for books (title AND author must match), the season in the title for anime. It never changes a log that already has `series:`, so when Wikidata doesn't know a series or numbers it oddly, write the two lines by hand. The A Court of Thorns and Roses books use the shops' numbering (Frost and Starlight 4, Silver Flames 5, Splintered Harmony 6), not Wikidata's 3.1 and 4. A series name written by hand is the publisher's (Penguin's "Stephen Fry's Greek Myths" and "The Women of Troy"): Spec asked for the real names, so look them up. A sequel that is its own manga and anime, set later, is its own series: Spec keeps Cardcaptor Sakura and Cardcaptor Sakura: Clear Card apart (Spec's example of the difference: Naruto and Naruto Shippuden). Seasons of one show are grouped, even with a name of their own: Spec confirmed Tokyo Ghoul √A is Tokyo Ghoul's second season. For a new show that might belong with one already logged (a sequel, a spin-off, a season with its own name), ask Spec before grouping it: Spec decides these one at a time.

## Episode progress

A show being watched gets a bar and "3 of 12 episodes" (`_includes/episode-progress.html`, in the Currently box and the log's facts). The count is `episodes:` in the log, from AniList by the log's `anilist:` link (`scripts/fetch_episode_counts.py`, after each sync; never overwrites). The episode is the newest entry's `chapter:`. Some shows keep counting across seasons (SpyXFamily Season 2 is episodes 26 to 37, My Hero Academia Season 2 is 14 to 38) and Spec's posts use those numbers, so the earlier seasons in its series are taken off. A number above the season's count always carries on. A number above the earlier seasons' total but within the season's count (14 to 25 for My Hero Academia Season 2) carries on unless another post in that season is numbered from 2 up to that total. Ep 1 is never a clue, because Spec's first SpyXFamily Season 2 post said "Ep1" before counting on. AniList splits some seasons into parts: SpyXFamily's log covers all 25 episodes of season 1, so its `episodes: 25` is written by hand. If a bar looks wrong, compare the season's posted episode numbers with the earlier seasons' counts.

**The same note twice:** if Spec adds a note on the phone page (`/new`) and the same episode's note later comes in from Bluesky, keep the Bluesky one and remove the phone-page one. Spec asked for this. The phone-page one is the file with no `source_url:`.

## Character cards

A game log's `character:` section drives `_includes/character-card.html` (format in the README). Wiki pictures (Fandom, Wikipedia) are fine as portraits: use `portrait_page:` and the workflow downloads it. For Spec's own character, read their screenshots for name, details and levels, show them what you read, and only fill in what's visible. **Never put Spec's home world (their own server, like the one shown at the top of the screen) or Free Company on the site**, even if a screenshot shows them: Spec asked for this, for privacy. A data centre name (Chaos, Light) in Spec's own words is fine: Spec says it's as broad as "the southern hemisphere". Crop screenshots so the home world doesn't show. A screenshot of their own character goes in directly as `assets/images/characters/<log slug>.jpg` (cropped to the character, about 600×800, with the photo's hidden details such as location removed).

**Lodestone:** a log with `lodestone: true` under `character:` (Final Fantasy Online) is kept up to date by `scripts/fetch_lodestone.py` (the *Fetch Final Fantasy character* action, every 6 hours): the jobs sheet, a new tab for each new level (stats, HP/MP, gear, picture), and the missing parts of a tab made from Spec's screenshots. Actions, traits, story quest and item level still come from screenshots. The link to the character's page is the `LODESTONE_CHARACTER_LINK` secret, never in the repo or a log, because that page shows the home world and Free Company. Never print it or the character's number.

## Wild Rift sessions

Use the `/log-wild-rift-session` command (`.claude/commands/log-wild-rift-session.md`). It has the exact file format.

## Portfolio dev log

This site has a card on Spec's portfolio (repo `iamspecious/portfolio`, `index.html`, the block with `id="proj-by-spec-logs"`) with a running dev log. Spec asked for it to stay up to date, so it doesn't go back to being ad hoc.

- **When:** every change to the code, templates or workflows here that goes live gets one dated entry, prepared alongside the change. Ask Spec about both in one go, and merge both when Spec says so. A few small fixes in one round can share an entry. Content alone (posts synced, a book finished, a film logged) doesn't need one.
- **How:** add a `<div class="devlog-entry">` anywhere in that card's dev log. Its timestamp is `<span class="timestamp">YYYY-MM-DD — short title</span>`, and its text starts with one tag: `tag-done`, `tag-issue`, `tag-decision` or `tag-note`. Copy the shape of the entries already there. Then, in the portfolio repo, run `python3 tools/devlogs.py` (it sorts and formats every log) and `python3 tools/audit.py` (0 FAIL).
- **What to write:** first person, as Spec, in plain words (portfolio cards are written as Spec and Spec reads every entry before it goes live; the rule against writing in Spec's voice is about this site): what changed, what broke and why, what Spec decided. Use real details (titles, numbers, the error), the way the "Tripped me up" notes do. No hype, and no "X, not Y" lines. Run the `spec-voice-audit` skill on it before Spec sees it.
- **Keep the card true:** if a change makes something on the card wrong (a count, a win, a limit), fix that in the same portfolio pull request.
- **Where:** on a branch in the portfolio repo, in its own pull request. If the portfolio repo isn't in the session, add it first.
