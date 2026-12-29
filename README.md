# Books by Spec · Tech by Spec

Live logs of what Spec is reading and playing: short reactions, chapter by chapter, as they happen.

- **Books by Spec:** https://iamspecious.github.io/reads/
- **Tech by Spec** (games): https://iamspecious.github.io/reads/games/
- **Post something:** https://iamspecious.github.io/reads/new/

It's a plain Jekyll site built by GitHub Pages. No server, no paid services, no tracking, no cookies, and no keys or passwords stored anywhere.

## What's on the site

The site has four tabs at the top: **Books | Games | Films | Anime**.

| | Books by Spec | Tech by Spec | Films by Spec | Anime by Spec |
|---|---|---|---|---|
| Address | `/reads/` | `/reads/games/` | `/reads/films/` | `/reads/anime/` |
| What's in it | books | games | films (from Letterboxd) | anime and shows (from Bluesky) |
| Comes from | booksbyspec on Bluesky | techbyspec on Bluesky | Letterboxd | animebyspec on Bluesky |
| Log pages open | oldest first | newest first | newest first | oldest first |

Each tab has its own **Latest** page (newest entries first), **Board**, **Logs** list (filter by status) and **Search**. A log goes in whichever half matches its `type:`. On the Games side, `status: reading` shows as "Playing"; on Films, a finished film shows as "Watched".

- **Each log** has its own page, oldest entry first, so it reads like the journey.
- **Tap an entry's timestamp** to get a link to that one entry, to share it.
- **The look:** always dark, whatever the phone's setting. Each half wears its logo's colours: a gradient band behind the header, a soft glow at the top, a gradient border round the Currently box, and its own link and tag colour.
- **Posting calendar:** under the Currently box on each front page, a calendar like GitHub's contributions: the last 26 weeks, one square per day. A square lights up on a day you posted in that tab, brighter the more you posted (compared with your own busy and quiet days in that tab, so Games and Anime both get bright squares). Above it: how many posts in those 26 weeks. It shows how often you post, with no streaks or goals. The *Rebuild the site daily* action moves it on to the new day just after midnight, even on a day with no posts.
- **How long each one took:** a finished book, show or game with both a start and a finish date says how long it took ("Took 8 days"), on its page and on its card in Logs. Both days count, so starting and finishing on the same day is 1 day. Films are left out (one sitting), and so are shows reviewed after watching and books from the reading list, since they have no start date. It's worked out in `_includes/time-taken.html`.
- **On a computer** (a screen 1000px wide or more) the page spreads out: the Currently box sits beside Latest, a log's cover and details sit beside its entries, and the Logs list is a grid of cards. Phones, and tablets held upright, keep the one-column look.

Names, logos, which types go where, and words like "reading/playing" are all in `_data/sections.yml`. Colours are in `assets/css/reads.css` (`.theme-books` and `.theme-games`). The heading font is Bebas Neue, stored in the repo (free licence in `assets/fonts/OFL.txt`).

## The Board (TBR and wish lists)

Each tab has a **Board**, laid out like Trello: **Want to read / play / watch** → **Reading / Playing / Watching** → **Read / Played / Watched** → **Did not finish**, with covers. The TBR lives on the Board only, so the Logs list stays your actual history.

Cards move by themselves:
- **A book on your TBR** moves to *Reading* when you post its "My thoughts as I read through…" opener (a small difference in the title is fine), then to *Read* when you post your "x/5".
- **Games** come from **techbyspec.bsky.social**:
  - `Wishlist: Game title` (or `Watchlist:`), then optionally a platform line and a release line (`Release Date: Jan 2027`, a full date, a year, or `TBA`), then your thoughts → *Want to play*, or **Coming Jan 2027**. Your thoughts (and any replies) show under Games' **Latest**, labelled with the wish-list status. An aside in brackets after the platform stays in your post but not in the platform tag.
  - `Title / Platform / Release date`, then your thoughts as replies → *Playing*. A later reply with "x/5" → *Played*. `Title / TBD / Platform / Release date` (the anime review shape) works the same.
  - `Title / Score / Platform / Release date` → *Played*, with stars.
  
  Starting a wish-list game moves the same card. Wild Rift is never touched by these posts; its sessions keep working the usual way.
- **Anime** moves as you post reviews (TBD → *Watching*, a score → *Watched*). For a show you want to watch, post `Watchlist: Show title` (or `Wishlist:`, both work) on **animebyspec.bsky.social**, then optionally a platform line and a release line, then your thoughts → *Want to watch*, or **Coming April 2027**. When you later post its review, the same card moves.
- **Films** you want to watch: post `Watchlist: Film title` (or `Wishlist:`) on **filmbyspec.bsky.social**, then optionally a platform line and a release line, then your thoughts → *Want to watch* on the Films Board, with a poster from Wikipedia. When you log the film on Letterboxd, the same card moves to *Watched* (a small difference in the title, or a year out, is fine).
- **Watching a film with a Bluesky thread:** on **filmbyspec.bsky.social**, post it the same way as an anime review (`John Wick chapter 2` / `TBD` / `Amazon Prime` / `Release Date 2017`) and reply with your thoughts as you watch. It shows as *Watching* on the Films tab, your replies come in like a book's, and a poster comes from Wikipedia. When you log the film on Letterboxd, the same log moves to *Watched* with your rating. A review post on filmbyspec is always a film.
- **Anything else:** ask Claude to add, move or remove a card.

Covers come by themselves (the *Fetch covers, portraits and genres* action): books from **Open Library**; games from **Steam's** tall cover, then **Wikipedia**, then Steam's wide banner (for games not out yet); watch-list films from **Wikipedia**. Small indie books often have no cover anywhere; those show as text cards (Claude can add one if you point at it). A book or game it couldn't find a cover for is listed in `scripts/.covers-not-found.txt` so it isn't searched for again; delete its line to make it try again.

Your TBR was imported from your spreadsheet (TBR and To buy tabs; "To buy" ones carry a small label). It's a plain list: no scores or ranking on the site.

## Genres

Every film, anime, game and book gets small genre labels beside it (on Latest, the Board, Logs and its own page), found by themselves, so you never need to look anything up while posting:

- **Anime:** from AniList, with who it's made for first (Shonen, Shojo, Seinen, Josei). If one season says Seinen, every season of that show does.
- **Films:** from Wikidata, matched exactly using Letterboxd's film number.
- **Games:** from Wikidata, by title.
- **Books:** your own tags from the reading list come first. Books without any get theirs from Open Library.

They're also searchable: search "thriller" and the thrillers come up. They're looked up after every sync.

**Typos are fine.** Every lookup (covers, genres, and matching a post to a card) forgives a small slip, like "Danganrompa" for "Danganronpa": if a title is one or two letters off and its numbers match, it's treated as the same thing, and the site shows the real name for games and anime. Numbers must match exactly, so "Season 2" never turns into "Season 3".

Anything that couldn't be found (mostly small indie books) is listed in `scripts/.genres-not-found.txt`; delete a line to try again, or ask Claude to fill one in. To change a log's genres, edit its `genres:` line.

## Series

Books in the same series, and the seasons of one show, are shown together, in order:

- **On Logs**, a *Series* section at the top has a card for each series with two or more logs, wish-list ones included. Each card starts closed, showing just the name and how many ("Throne of Glass, 3 books"); tap it to open it. Throne of Glass, for example, then lists #5 Empire of Storms, #6 Tower of Dawn and #7 Kingdom of Ash, each with its status. A show's card just says "Season 1", "Season 2", since the heading already names the show.
- **On a log's page**, the details say which series it's in ("Throne of Glass #6"), and *In this series* (also closed until tapped) lists the rest.
- **On each card in Logs**, the series name sits under the author.

Where it comes from (`scripts/fetch_series.py`, after every sync):

- **Books:** Wikidata, and only if both the title and the author match, so a comic called "The Martian" can't claim Andy Weir's book.
- **Anime:** nothing is looked up. Logs with the same name once "Season 2" or "Part 1" is taken off are one show, numbered by season.
- **By hand:** Wikidata doesn't know every series (Stephen Fry's Greek myths, Pat Barker's Troy books, A Court of Splintered Harmony), and some sequels don't say "Season 2" (Tokyo Ghoul √A). Those have `series:` and `series_number:` lines written into the log, with the publisher's name for the series, and the script never changes a log that already has a `series:` line.

Numbers show only for books, and only whole ones: Wikidata numbers some in-between books like 3.1, so those keep their place without a number. Books Wikidata has no series for are listed in `scripts/.series-not-found.txt` (most books aren't in a series); delete a line to look again.

## Films (from Letterboxd)

The **Films** tab (Films by Spec) fills itself from your Letterboxd diary (letterboxd.com/filmsbyspec). Every 30 minutes the *Sync Letterboxd* action reads your public Letterboxd feed. No password or key is needed. For each film you log there:

- the film gets its own log (title, year, your star rating, the date you watched it, and the poster, downloaded into the site);
- your review becomes its entry, word for word. A film logged with no review still shows, with its stars;
- a **rewatch** adds a second entry to the same film, labelled "Rewatch", and the film's rating and date update to the newest watch;
- Letterboxd's "may contain spoilers" warning shows as a small **Spoilers** label.

Only films you log from now on come in (the feed holds your newest ~50). Lists aren't brought over. Your full name from Letterboxd is never put on the site. To sync straight away, press *Run workflow* on the *Sync Letterboxd* action. The name of the account is `letterboxd:` in `_config.yml`.

### Shows and anime (from Bluesky)

Letterboxd doesn't do anime, so shows are reviewed on the anime Bluesky account (**animebyspec.bsky.social**; the older ones from filmbyspec are already on the site) and appear on the **Anime** tab looking just like a Letterboxd film. The Bluesky sync spots a review when a **top post** (not a reply) starts like this:

```
The Apothecary Diaries Season 2
3/5                     ← or TBD while you're still watching
Crunchyroll
Release date: 2025
Your review…
```

The score can also go on the title line ("Love is like a cocktail 3/5 stars"). The year line can be "2026", "Release date: 2025" or "Release Year: 2023". What matters: a score (or TBD) in the first two lines, and a year somewhere in the first five. Ordinary posts are never picked up.

- The show gets its own page, labelled **Anime** (a show AniList doesn't know stays **Show**), with **cover art** found on AniList (a big public anime database) and downloaded into the site, your **stars**, "Watched", and where you watched it as a tag.
- **"Undecided"** (or "Unrated", "No rating") where the score goes means watched, with no stars on purpose.
- **Small typos are caught:** a title within a letter or two of a real show (but with the same numbers, so seasons never mix) gets that show's art and its correct name ("Tokikawa" becomes "TONIKAWA: Over The Moon For You"). If a typo means AniList finds nothing at all, it searches again with one word left out at a time (first, last, then each middle word), and only accepts a show whose name matches ("You're lie in April" becomes "Your lie in April").
- **Later seasons are found** even when AniList calls them something else ("Sword Art Online: Season 4" finds *Alicization – War of Underworld*, from your year).
- Your review post and **every reply under it** come in, word for word. The review post shows your stars.
- **How far through you are:** a show you're watching gets a thin bar and "3 of 12 episodes" in the Currently watching box and on its page. The episode is the newest one you've posted about ("S2 Ep28", "Ep 7"); the count comes from AniList (`scripts/fetch_episode_counts.py`, after every sync). Some shows keep counting from one season into the next (SpyXFamily Season 2 is episodes 26 to 37, My Hero Academia Season 2 is 14 to 38), so the number is worked out from the earlier seasons in its series: "S2 Ep28" is episode 3 of SpyXFamily Season 2, and "S2 Ep16" is episode 3 of My Hero Academia Season 2. If you count a season from 1 instead ("Ep 2", "Ep 3"), that works too. To fix a count, edit the log's `episodes:` line; it's never overwritten.
- **TBD** puts the show under **Currently watching**. When a later reply in that thread has a score ("4/5"), it's marked watched with that score. A score with "so far" in the same post ("so far it's a 5/5") is taken as a score along the way and doesn't finish anything ("thus far", "up to now", "until now" and "halfway" work too). "For now" still counts as final. For any other mid-way score, ask Claude to skip that post's score.
- **Forgot the year?** If the show is already on your watch list, a review with the year left off ("Release Date: ") still moves its card, because the card knows the year. A show that isn't on the watch list still needs one.
- Replies keep syncing for **3 days** after a show (or book) is finished, so last thoughts still come in.
- Each season is its own review: "Season 1", "Season 2" and "Season 3" each get a page and their own art.
- If AniList has no match (a live-action show, say), the show just has no poster.
- **A wrong year gets fixed:** if your title exactly matches a show on AniList, the site uses AniList's year and that show's art. Your post stays exactly as you wrote it. For example, "Attack on Titan… Release: 2019" shows as 2013, with the first season's poster. Shows from the last week are re-checked on each sync, so a mix-up is corrected by itself. For one that's still wrong, tell Claude.

## Games played in seasons (Wild Rift)

A game can be logged season by season instead of chapter by chapter. Add `progress: season` and a `seasons:` list to its log file (see `_logs/league-of-legends-wild-rift.md`):

```yaml
progress: season
seasons:
  - season: 23
    year: 2026
    year_name: Eminence      # the season year's name, optional
    rank: Grandmaster II
    mains: [Yuumi, Lulu, Nami]
    started: 2026-09-23
    ends: 2027-01-08         # or finished: once it's over
    matches: 343
    win_rate: 50
    note: Unplayed           # optional, shown with the dates
```

- **Currently playing** shows the newest season: number, year, rank, mains with portraits, dates and record.
- **The log page** has one block per season, newest first: the season's banner, then the notes for it.
- **On `/new`** the number box becomes **Season** for these games and starts on the current one. Notes are tagged `S23`.
- **New season or rank change:** edit the log file on GitHub. Put the new season at the top of the list and update `rank:` whenever it changes.
- **Champion portraits** come from Riot's official images (Data Dragon). The *Fetch covers, portraits and genres* action downloads any new main's portrait by itself when a log file changes. Spell names as Riot does (`Kai'Sa`, `Wukong`). A name with no portrait just shows as text.
- Rank and match history can't be fetched automatically: Riot has no public data service for Wild Rift, so they're typed in.

## Wild Rift sessions, stats and player card

**Logging a session (the easy way):** open a Claude Code session on this repo and type **`/log-wild-rift-session`**. Attach your Match History screenshot, then say or type how it went. Claude reads each match (win or loss, champion, K/D/A, and any other numbers it can see), shows you what it read, writes the session up in your own words, and asks "Post it?" before anything goes live. The instructions it follows are in `.claude/commands/log-wild-rift-session.md`. House rules for any Claude session are in `CLAUDE.md`.

Send the season *Detailed information* screens (Average / Best) or the Profile champion tiles too, and it updates the season or player-card stats.

**The Wild Rift log page** opens with four mini widgets (current season and rank, your logged record and recent form, most-played champion this season, mains), then four tabs:

- **Journal** (opens first): every note and session, newest first.

**Oldest first | Newest first:** every log page with more than one entry has these two buttons above its entries. Readers can flip the order to whichever way makes sense to them. Their browser remembers the choice, separately for books and games. Nothing is stored on the site.
- **This season:** the current season's banner and dashboard.
- **Player:** your player card across every season.
- **History:** every past season.

Links like `.../league-of-legends-wild-rift/#player` open that tab directly. Links to a single entry still work.

**What's in those tabs:**

- **Player card:** your signature champions as portrait tiles (games, win rate, best score, Top 200 badges), a **rank journey** line through every played season, and an all-seasons Average | Best table.
- **Season dashboard** under each season's banner:
  - **from your sessions:** your record and win rate, a **form guide** (last 10 results as dots) and average K/D/A per champion, all updating by themselves;
  - **in-game stats:** the per-champion Average | Best table typed in from the game.
- **Session cards** in the timeline: one small card per match with a green or red edge, the champion's portrait, K/D/A and any MVP/SVP badge, plus your notes.

A session entry looks like this (Claude writes it for you):

```yaml
---
date: 2026-11-16 23:40:00 +0100
log: league-of-legends-wild-rift
chapter: 23
matches:
  - result: win          # win or loss
    champion: Yuumi
    kda: [1, 2, 14]
    badge: MVP           # optional; also mode, duration, gold, score, note
---
Your notes.
```

Any champion that appears gets its portrait downloaded automatically. Numbers can't be pulled from the game directly (Wild Rift has no public data feed), which is why they come from screenshots.

## Character cards (any game)

A game's log page can show a **character card**: a portrait, a name, details (race, job, world…) and a **spec sheet** of levels as bars. It's hidden until there's a name or a portrait, so an empty one never shows.

Add a `character:` section to the log's front matter. Every line is optional:

```yaml
character:
  name: Harrier "Harry" Du Bois
  portrait_page: https://discoelysium.fandom.com/wiki/Harrier_Du_Bois   # a wiki page, or…
  portrait_url:                                                       # …a direct picture link
  details:                     # shown in this order; blank values are skipped
    - {label: Race, value: Miqo'te}
    - {label: Job, value: White Mage}
  main: White Mage             # highlighted in the spec sheet
  sheet_max: 100               # the top level, so the bars know what "full" is
  sheet:
    - group: Healers
      rows:
        - {name: White Mage, level: 90}
        - {name: Scholar, level: 72}
```

- **The portrait** downloads by itself: the *Fetch covers, portraits and genres* action asks the wiki (Fandom or Wikipedia) for the page's main picture and saves a copy as `assets/images/characters/<log file name>.png`. A small "Image:" credit links back to the wiki. To swap it, delete that file and change the link.
- **Level snapshots:** send your character screen (stats), Actions & Traits and Classes/Jobs screenshots, and Claude adds a tab for that level (`levels:` in the log, oldest first). Each tab shows the outfit, HP/MP, item level, story quest, every stat with how much it went up since the last tab, and the actions learned and coming up.
- **Your own character** (like Final Fantasy): send Claude your character screen and it fills in the name, details and levels. A screenshot of your character can be the portrait too.
- **Final Fantasy Online** shows Liliah Proudfoot. Her home world and Free Company are left off on purpose, for privacy.
- **From the Lodestone (Final Fantasy, by itself):** Square Enix's website has a public page for every character. Every 6 hours, the *Fetch Final Fantasy character* action reads Liliah's page and updates the jobs sheet (crafters and gatherers too). When a job reaches a new level, it adds that level's tab with stats, HP/MP, gear names and a full-body picture. If you've already sent screenshots for that level, it only fills in what the tab is missing (like the gear). The log says `lodestone: true` under `character:`.
  - **What it can't see:** the page only shows the job Liliah was on when you last logged out, and it updates after you log out (sometimes a few hours later). To catch a second job, log out on it too. Actions and traits, the story quest and item level aren't on the Lodestone, so screenshots are still how those get in.
  - **The link is a secret:** Liliah's Lodestone page shows her home world and Free Company, so its link is kept in GitHub, never in the repo: Settings → Secrets and variables → Actions → *New repository secret*, name `LODESTONE_CHARACTER_LINK`, and paste the link to her page (find her with the search on the Lodestone and copy the address). Nobody can read a secret once it's saved, and the action's log hides it. The world and Free Company are never read or saved.
  - It reads the web page the way fan tools do (Square Enix has no official data feed for it), so if they change their page it may stop finding things. It then says so in the action's log and changes nothing.

## Post from your phone

Open **/reads/new/** (add it to your home screen). It's one page:

1. **What are you reading, playing or watching?** Tap the book, game or show. Ones on the go are at the top (a show you're watching too, so episode notes can go in here when Bluesky is down).
2. Not there? Tap **Something else…**. **Start a new book, game or show** is at the top. Under it, a search box finds any log (finished ones and wish-list cards too), and the list shows what you've posted to in the last 30 days, leaving out finished ones.
3. Write. The chapter (or episode, for a show) is filled in with the last one you logged. For a show, write it the way you do on Bluesky ("S2 Ep 30") so the episode bar moves on.
4. Tap **Post**. GitHub opens with the file filled in. Tap **Commit changes**. It's on the site a minute or two later.

You need to be signed in to GitHub in that browser or the GitHub app.

- **Starting something new:** fill in the title, author/studio and type (and the Bluesky thread link if you're posting it there), and tap *Save the new log on GitHub*. Commit, then come back to `/new`: the write screen is ready for the first entry. Two quick commits, only when you start something.
- **Finished?** First sync your last Bluesky posts in (**Sync from Bluesky**), because syncing stops once a book is finished. Then on the write screen, *Finished this one?* opens the log's file on GitHub. Change `status: reading` to `status: finished`, fill in `finished:` with the date, add `rating: 4` (out of 5; decimals like `2.53` are fine), and commit. Or just ask Claude to close it for you. The rating shows as stars on the book's page and in the Logs list.
- **Posted here instead of Bluesky?** A note added here isn't on Bluesky, so don't post the same one there later, or it shows twice. If you do, ask Claude to take the copy from here off.
- **Lost a post?** If the commit didn't go through (lost signal, tapped away), `/new` shows *Didn't commit it? Bring it back* for a day.
- **Sync from Bluesky** and **Sync from Letterboxd** (bottom of `/new`, and the **Sync:** line at the foot of every Books and Films page): each opens its sync on GitHub. Tap **Run workflow** twice and new things appear a minute or two later. Bluesky brings in books and show reviews; Letterboxd brings in films.

The page stores no keys or passwords. (A version that saved straight from the page with a stored key was built and then removed on purpose; see the top of `assets/js/new-entry.js`.)

## Bluesky sync

If a log has a `bluesky_thread:` line (a link to the **first post** of the thread) and is `status: reading`, new posts in that thread are copied to the site automatically.

- **Starting a new book (automatic):** open its thread with a first post that starts **"My thoughts as I go through *[title]* by *[author]*"** ("read through" works too). A title typed all in lowercase gets capital letters automatically ("sunrise on the reaping" becomes "Sunrise on the Reaping"). The next sync spots it and starts the book's log by itself (status reading, started that day, linked to the thread), then pulls the thread in.
- **Reading a sample:** open the thread with **"Thoughts as I read through a sample of *[title]* by *[author]*"** (the "My" is optional, as in every opener). The log is the book's own ("Dungeon Crawler Carl"), with a **Sample** label on its page, the Board, Logs and Currently reading. If you then open a normal thread for the same book, that log carries on with the full book: the Sample label goes, the new thread is followed, and the sample's posts stay at the top. A score ("4/5") in the sample thread closes the sample like any book; the full book's thread opens it again, and only a score in the new thread closes it.
  - **Bought it and kept going in the same thread?** That works too. A post in the sample's thread that says you bought the book takes the Sample label off (and the "To buy" tag), and the thread carries on as the full book. What counts: "I bought it", "I've bought the book", "I purchased a copy", "curious enough to buy the first book", "got the full book". "Buy it" on its own doesn't, because you often use it to mean "believe it". Neither does "I might buy it", "I haven't bought it yet" or a character buying something.
  - Only the first post needs that phrase. Replies like "Chapter 1: …" sync because they're in the thread.
  - If the author is close to one already on the site, the site's spelling is used ("Sarah J Mass" becomes Sarah J. Maas).
  - A new thread never finishes the previous book. You still do that yourself, with your rating.
  - Only opening posts from the last 14 days count, so old threads can't come back by accident.
- **Starting a book by hand instead:** paste the first post's link in the *Bluesky thread* box when you start the log on `/new`. If you start it on `/new` first and post the opener afterwards, the sync links the two instead of making a second log.

- **When:** a timed job is set to run at :17 and :47 past every hour. **GitHub's timer is unreliable** and skips many runs, sometimes for hours, so for posts to appear straight away use **Sync from Bluesky** on `/new` (or Actions → *Sync Bluesky threads* → **Run workflow**). Nothing is ever missed: each sync picks up everything new since the last one.
- **What it takes:** every post *you* wrote in that thread, on **every branch**. It doesn't matter which of your own posts you hit reply on. Other people's replies are skipped. Posts are put in time order.
- **Pictures, GIFs and videos are copied onto the site**, not linked, so they keep working if Bluesky changes:
  - photos are saved as they are;
  - GIFs from Bluesky's GIF button (from Klipy, or Tenor) are saved as Klipy's small MP4 copy and play like a GIF: on their own, looping, silent;
  - uploaded videos and uploaded GIFs are saved up to 30 MB (GIF-style ones loop silently; real videos get play controls);
  - anything too big stays on Bluesky, and the entry's *Bluesky* link still gets you to it.
- **Older entries get their media back:** if an entry is missing a GIF or picture its post has, the next sync adds it. The text is never changed.
- **Safe to re-run:** posts already on the site are skipped (matched by the post's ID).
- **Bluesky having a bad moment?** If some threads can't be reached, the posts that did come in are still saved. The run shows as failed (a red cross in the Actions tab), and the threads that failed are tried again at the next sync.
- **Deleted a post on Bluesky?** The next sync takes it off the site too, with its pictures. If it was the first post of a log (a review, a watch-list post, a thread opener) and nothing else is in that log, the log goes as well. Posts from the last 30 days and every log's first post are checked. If Bluesky seems to be having a bad moment (more than half of an account's posts look missing at once), nothing is removed.
- **Posting in both places?** The same thing posted on Bluesky *and* on `/new` shows up twice. Pick one place per post. If it happens, ask Claude: the `/new` copy is taken off and the Bluesky one stays.
- **Paused?** GitHub pauses timed jobs after 60 days with no activity in the repo. If the Actions tab says so, press the button there to turn it back on.

### Chapter tags

A post gets a chapter tag when it starts with or mentions one of these:

- `Ch 12`, `Ch. 12`, `ch12`, `Chapter 12`
- ranges: `Chapter 7 - 9`, `Chapters 12-14`, `Ch 7 to 9` → tagged `7-9`
- a bare number and a colon at the very start: `31: kiss of life…`, `34-37:`
- `C22` at the very start (a quick "Ch22"), only when the post names no other chapter: "C4 went off in ch 9" is chapter 9
- a named part and a colon at the very start: `Chapter Azriel:`, `Prelude:`, `Prologue:`, `Epilogue:`, `Interlude:` → tagged exactly as written, and shown without "Ch" in front
- **episodes, for shows:** `EP 12`, `Ep. 12`, `ep12`, `Episode 12`, `Episodes 47-49` → on a show's page the tag reads **Ep 12** (books keep **Ch 12**)
- **a season and an episode together:** `S1 Ep9`, `S1E9`, `Season 2 Episode 3`, `S1 Ep 3-4` → the tag reads **S1 Ep 9**, so the season isn't lost
- two markers together at the very start: `Part 1 Chapter 2:`, `Chapter 1 Part 4:` → tagged exactly as written
- `Chapter 0:` works too, for something before chapter 1 like an author's letter

Anything else, like "Just finished the second chapter" or a follow-up post with no number, is left untagged on purpose.

### Import a thread by hand

For a thread that isn't synced (say, a finished book):

1. On GitHub: **Actions → Import Bluesky thread → Run workflow**, branch `main`.
2. Paste the link to the **first post** of the thread, and type the **log slug** (the log's file name without `.md`, e.g. `a-court-of-silver-flames`).
3. Tick **Dry run** to just see the count first.
4. When it finishes, open the run: the summary shows how many posts were found and imported, and the first and last new post.

### Starting a log's Bluesky posts from fresh

To re-import a whole thread from scratch: delete that log's entries that have a `source_url:` line (keep any posted from `/new`), delete their files in `assets/images/entries/`, commit, then run **Sync from Bluesky**.

## Ratings, finished books and DNFs

- **Finishing a book from Bluesky (automatic):** post your score in the book's thread written as a number over 5, like "That was a solid 3/5" or "3.5/5". The next sync marks the book finished, with that rating and the date of that post. It has to be "x/5": words alone ("I finished it!") never close a book, and a score with "so far" in the same post ("so far it's a 4/5") doesn't either. Posts after the score won't sync, so put the score in your last post (or post your final thoughts at the same time). If a book closes by mistake, ask Claude to reopen it; Claude also lists that post on the log so its score is skipped from then on.
- **Ratings** are out of 5, decimals allowed (`rating: 2.53`). They show as stars, partly filled for exact values, on the book's page and in the Logs list.
- **Did not finish:** set `status: dropped`. The site shows it as **Did not finish**, and the Logs list can filter for it.
- **Books from before the site** (the reading-list back catalogue) can have **no dates at all**. Only something you're currently reading needs a `started:` date. Your note about the book goes under the second `---` in its log file and shows at the top of its page.
- **The Logs list order:** dated logs come first, newest first, then undated ones A to Z.
- **Adding more from your reading list:** send Claude screenshots of the list. It adds each book with your rating and your note, word for word. Titles and author names get correct spellings, but your notes are never changed. If a note is cut off in the screenshot, it asks you for the rest instead of guessing.

## Start a new log by hand

The easy way is *Start a new book, game or show* on `/new`. By hand: in `_logs/`, **Add file → Create new file**, name it e.g. `hades-ii.md` (the name becomes its web address), and paste:

```yaml
---
title: "Hades II"
creator: "Supergiant Games"
type: game          # book, game or show
status: reading     # reading, finished or dropped
started: 2026-11-20
finished:
tags: ["roguelike"]
rating:             # out of 5, once you've finished, e.g. 2.53
bluesky_thread: https://bsky.app/profile/booksbyspec.bsky.social/post/3abc…   # optional
---
```

Anything under the second `---` shows as a note at the top of the log page.

## The files

**Entries** live in `_entries/`, one `.txt` file each. They're `.txt` so the text shows exactly as written (Markdown would turn `#hashtags` into headings).

```yaml
---
date: 2026-11-10 21:14:03 +0100
log: a-court-of-silver-flames
chapter: 12
source_url: https://bsky.app/profile/booksbyspec.bsky.social/post/3m…
images:                       # only if the post has pictures or GIF-button GIFs
  - src: "/assets/images/entries/3m…-1.jpg"
    alt: "description"
videos:                       # only if it has a video or a GIF saved as video
  - src: "/assets/images/entries/3m…-1.mp4"
    alt: "description"
    gif: true                 # true = loop silently like a GIF
---
The text, exactly as written.
```

`chapter` and `source_url` can be blank. If a post contains `{{` or `{%`, its text is wrapped in `{% raw %}…{% endraw %}` so it can't break the site build; the site removes the wrapper when showing it.

**Logs** live in `_logs/` (see above). **Media** lives in `assets/images/entries/`, named after the Bluesky post ID.

## Security, in short

- **Only you can change the site.** You're the only person with write access to the repo. Anyone else who taps Post just gets GitHub's "fork this repository" screen, and nothing changes unless you merge it.
- **No keys or passwords anywhere on the site.** Posting goes through GitHub's own screen, with your own login and two-factor sign-in. Keep two-factor on.
- **`/new` has a strict browser safety rule:** only this site's own scripts can run there, and the page can't send data anywhere by itself.
- **The importer only trusts known places:** Bluesky's servers, Klipy and Tenor for GIFs. Ordinary links in posts are never downloaded, and it refuses anything that isn't a real image or video.
- **Every change is in the git history** and can be undone.

## Checks

The **Check** action runs on every push, including every post from `/new` and every sync. It tests the importer against a pretend Bluesky, and validates every log and entry file: the log exists, the date has a time zone, media files are in the repo, template code is safely wrapped. A red X on the Actions tab names the file that needs fixing. Run it yourself with `python -m unittest discover -s tests`.

## Weekly health check

Every Monday morning the *Weekly health check* action looks for anything broken (`scripts/check_site_health.py`):

- **Every page and file on the live site.** It follows every link from the front page and asks for every picture, video, stylesheet and script. Anything that doesn't load is listed with a page that uses it. Links to other websites aren't checked.
- **Every automatic job**, including GitHub's own site build: its latest run must have worked, a job on a timer must have run in the last 2 days, and GitHub mustn't have switched it off (it does that by itself after 60 days with no activity in the repo).

If it finds something, it opens a GitHub issue labelled *weekly check* and assigns it to you, so GitHub emails you. While it's still open, each week's check updates that issue instead of opening another, and the first check that finds nothing closes it. If nothing's wrong, you hear nothing. To run it now: Actions tab, *Weekly health check*, Run workflow.

## If something looks wrong

- **Synced but nothing new appears:** open the sync run on the Actions tab and read its summary. It says how many of your posts it found in the thread and why any were skipped.
- **GIFs stop appearing:** Bluesky may have changed GIF service again. The trusted list is `GIF_HOSTS` in `scripts/import_bluesky.py`.
- **The site doesn't update after a commit:** check *pages build and deployment* on the Actions tab. If it's red, the Check action usually names the file causing it.

## Cost

Nothing. GitHub Actions and Pages are free for public repos, and Bluesky's public API needs no account or key.

## Turning the site on

Settings → Pages → *Deploy from a branch* → `main`, folder `/ (root)`.
