# FLEECED

A daily browser game for would-be baseball general managers. Every day: five real front-office
decisions that count ("Today's five": trades and free-agent signings) and five more for fun
("Extra innings", which may include a Rule 5 pick), all shown blind. No names, no clubs, no year.
You make the call, pick the one fact that decides it, and are graded on the **thinking, not the
result**. Then the real names, the arithmetic and what actually happened are revealed.

This folder holds two things:

| Part | What it is | Where |
|---|---|---|
| The pipeline | Python that downloads the history, grades every move using only what was known that day, and writes one file per day of the game | `pipeline/` |
| The game | A static site: plain HTML, CSS and JavaScript, no build step, no accounts, no server | `site/` |

Reports that show the work: `reports/` (famous moves, backtest, one per checkpoint).
Project decisions and the rules later sessions must keep: `CLAUDE.md`.

## Play it on your own machine

```
python -m http.server 8000 --directory site
```

Open http://localhost:8000. Add `?day=12` to play any set as practice (practice never touches
your streak or stats). The site opens in the Nightgame look; add `?theme=cardboard` (or
`#cardboard`) for the other one, `?theme=plain` for the bare one.

## How a day gets made

```
python -m pipeline.fetch      # download the sources into data/raw/      (minutes, once)
python -m pipeline.fetch_prospects   # minor-league records and draft lists (about 20 minutes, once)
python -m pipeline.fit        # fit every constant on league history     (a few minutes)
python -m pipeline.roster_fit # fit the depth-chart constants; ALWAYS after pipeline.fit (minutes)
python -m pipeline.pool       # grade every move; pick the fair questions (about three minutes)
python -m pipeline.days       # deal the questions into days             (a few minutes)
python -m pipeline.validate --deep   # check every day file, and render every question in a
                              # phone-sized browser in each look          (several minutes)
python -m pytest tests        # rules, no-future-data proof, day files   (about twelve minutes)
```

`pipeline.fit` rewrites `pipeline/constants.json`; `pipeline.roster_fit` then adds the
depth-chart numbers to it. Run one without the other and the grades will not match the tests.
`python -m pipeline.validate` without `--deep` is the quick check (seconds): it re-derives every
sentence and every number on every question from the data. `--deep` also rebuilds every sealed
answer from scratch and needs Node with Playwright for the browser check.

`pipeline.days` writes `site/days/0001.json`, `0002.json`, ... plus `site/days/index.json`, and
records which move went to which day in `pipeline/ledger.json`.

**No question ever repeats.** The ledger is the guarantee. Two things to know:

- Before launch you can rebuild freely; the days reshuffle. The builder repeats itself exactly on the
  same data, but it is sensitive: one changed card anywhere in the pool deals every unlocked day
  afresh (measured on 15 December: one card label changed and 123 days became 122, with 1,174 of
  the same questions in a different order).
- Once the game is live, lock the days already played so a rebuild can never change them:
  `python -m pipeline.days --lock 30` freezes days 1 to 30 and deals only the moves not yet
  used into day 31 onward. Commit `pipeline/ledger.json` together with `site/days/`.

**The calendar.** Day 1 is the date in `site/config.json` under `launch_date`. A new set
appears at midnight Eastern time. Set `launch_date` to your real launch day before deploying.

**The rules** are in `site/config.json`: points for the call (7 / 4 / 1 / 0), points for the
reason (3), the titles and their cut-offs, `scored_per_day` and `result_weight`. With five scored
questions the page shows the same points doubled (14 / 8 / 2 / 0 and 6) so a day is still out of
100; set `scored_per_day` to 10 and rebuild the days to score all ten. `result_weight` is 0, so
results never count; it is the single dial to raise if you ever want outcomes to matter.
`lock_call` is `true`: the call locks the moment it is tapped, because the four reasons that
appear next would otherwise work as a hint. Set it to `false` to let a player change the call until
the reason is picked (the old behaviour); nothing needs rebuilding.

## Refreshing the data

The sources update a few times a year (a new season of game logs, new transactions, WAR
revisions). To refresh:

1. `python -m pipeline.fetch --force` (re-downloads everything; writes `data/raw/MANIFEST.json`
   with a fingerprint of every file so you can see what changed).
   Then `python -m pipeline.fetch_prospects --force` for the minor-league records (it adds to
   the same manifest). `--only register|drafts|teams|seasons|people` re-fetches one part.
2. Run the rest of the list above, with `--lock N` on the `days` step, N being the last day
   already played. Locked days are rewritten from the ledger exactly as they were.
3. `python -m pipeline.validate --deep` and `python -m pytest tests` must both pass before you
   deploy. The validator fails if any card shows a name, club or year, if any question repeats,
   or if any number on a card disagrees with the source tables.

Lahman is pinned to **version 2025** on purpose. The 2026 release changes the table layout;
do not move the pin without reading its readme and re-running the tests.

### If a download is blocked

`pipeline.fetch` stops and names the file. Fetch it in a browser and put it here, then run
`python -m pipeline.fetch` again (it skips what is already present):

| File | Get it from | Put it in |
|---|---|---|
| `tranDB.zip` (unzip it: `tran.txt`, `readme.txt`) | https://www.retrosheet.org/transactions/ | `data/raw/retrosheet/tran/` |
| `gl1966.zip` ... `gl2021.zip` (unzip each: `gl1966.txt` ..., lower-case names) | https://www.retrosheet.org/gamelogs/ | `data/raw/retrosheet/gamelogs/` |
| `notice.txt` | https://www.retrosheet.org/notice.txt | `data/raw/retrosheet/` |
| `war_daily_bat.txt`, `war_daily_pitch.txt` | https://www.baseball-reference.com/data/ | `data/raw/bref/` |
| The 27 CSV files and `readme2025.txt` of Lahman **version 2025**, comma-delimited | https://sabr.org/lahman-database/ | `data/raw/lahman/` (also create a file named `VERSION` containing `2025`) |
| `people-0.csv` ... `people-f.csv` (16 files) | https://github.com/chadwickbureau/register (folder `data/`) | `data/raw/chadwick/` |

The minor-league records come from MLB's stats service (`statsapi.mlb.com`) as about 15,000
small files, too many to fetch by hand. If that host is blocked, `pipeline.fetch_prospects`
stops and prints the address that failed: allow the host and run it again (it resumes where it
stopped). Without those files the game still builds, but no question may include a minor leaguer.

Nothing in `data/` is committed to the repository (see the licences below).

## Tests, and what each one proves

| Test | What it proves |
|---|---|
| `tests/test_scoring.py` | The scoring rules, as worked examples |
| `tests/test_scoring_parity.py` | The Python scoring and the JavaScript in the game give the same answer on thousands of cases, including the midnight-Eastern rollover |
| `tests/test_no_leak.py` | **Grades never use the future.** It scrambles everything after each decision date (stats, standings, awards, salaries, later transactions) and checks every grade comes out identical. It also checks that the grading code cannot even import the outcome code |
| `tests/test_days.py` | Every day file passes the validator; no question repeats; rebuilding gives identical files; locked days never change; a player who always taps the same answer cannot score above Intern; planted damage of many kinds is each caught |
| `tests/test_grade_v2.py` | The grade: each input can be switched off on its own, the key reason is the input that moves the verdict most, each input's effect splits by player and adds up, known hand-made cases come out right |
| `tests/test_words.py` | Every sentence the player reads is a template with a truth test; planted false sentences are caught |
| `tests/test_roster.py`, `tests/test_prospects.py`, `tests/test_prospect_value.py` | Depth charts, minor-league records and the prospect rating, each including its own no-future-data check |
| `node tests/e2e/play_day.cjs 1 mixed shots/ nightgame` | Plays a whole day in a phone-sized browser (any day, including today's), checks the screen against the rules at every step, and saves screenshots |
| `node tests/e2e/render_check.cjs` | Draws every question and reveal at 360, 390 and 430 pixels wide in each look and fails on anything cut off, too wide or over the reading budgets (run by `validate --deep`) |

The quick no-leak run samples seasons. To check every decision day in the question pool (about 1,076
days at 12 seconds each, so hours on one core), run `research/no_leak_full.py` as several pieces side
by side; it logs each day and picks up where it stopped. Its top comment has the commands.

## Deploy on Netlify

The site is static, so Netlify only has to serve the `site/` folder.

1. Put this project in a Git repository Netlify can read.
2. In Netlify: **Add new site > Import an existing project**, pick the repository.
3. Build settings: leave **Build command** empty; set **Publish directory** to `site`.
   If this project sits inside a bigger repository in a `fleece/` folder, also set
   **Base directory** to `fleece`. `netlify.toml` already says the same thing.
4. Deploy. Every push to the main branch redeploys.

`netlify.toml` also sets the security headers (the game loads nothing from any other site: no
trackers, no outside fonts) and tells browsers to re-check the day files, so a new set is
never hidden by a stale copy.

Before going public: set `launch_date` and `site_url` in `site/config.json` (`site_url` is the
address printed in the share text), and read **Launch blockers** below.

Streaks and lifetime stats live in the player's own browser (localStorage). There are no
accounts and nothing is sent anywhere.

## Sources, licences and required credits

| Source | Used for | Licence | Credit the game must show |
|---|---|---|---|
| **Retrosheet** transaction database and game logs | Every trade, signing and Rule 5 pick; standings on any date | Free to use, including commercially, on one condition: the notice at right must appear **prominently** | "The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org"." |
| **Lahman Baseball Database**, version 2025 (SABR) | People, teams, salaries, positions, awards | Creative Commons Attribution-ShareAlike 3.0 Unported | Credit to SABR and Sean Lahman with the licence named. Share-alike applies if the data itself is redistributed |
| **Baseball-Reference** WAR files | WAR, OPS+, ERA+ | **No licence stated.** The site footer says "All rights reserved" | A credit is shown, but a credit is not permission (see below) |
| **Chadwick Baseball Bureau** register | Who a minor leaguer is: date of birth, first professional season, his id in other systems | Open Data Commons Attribution License (opendatacommons.org/licenses/by/1.0), as stated in the register's own README | Credit to the Chadwick Baseball Bureau |
| **MLB stats service** (`statsapi.mlb.com`) | Minor leaguers only: draft lists, minor-league clubs and their parent clubs, minor-league season lines | **No open licence.** Every response carries "Copyright MLB Advanced Media, L.P." and points to terms of use | See launch blockers |

Where the credits appear: the Retrosheet notice is in the footer of every screen and again in
"How it works", with the Lahman and Baseball-Reference credits beside it. The page each notice
was copied from is saved in `licenses/`. The Chadwick Bureau credit is in the footer too.
The two looks use open fonts (SIL Open Font License); each font's licence text sits beside it
in `site/fonts/`.

The game shows no MLB logos, team marks or player photos, and says it is not affiliated with
Major League Baseball or any club. Club names appear only as plain text in the reveal.

## Launch blockers

1. **Baseball-Reference WAR has no licence.** The files are public downloads, but nothing
   grants the right to republish numbers taken from them. This is the one thing that could
   block a public launch. Either get written permission from Sports Reference, or switch the
   value metric. All WAR access is in one module, `pipeline/metric.py`, so a swap is contained:
   replace that module, re-run the pipeline, and every grade and card follows.
2. **Minor-league records come from MLB's own stats service.** It is public, but every response says the content is MLB Advanced Media's copyright
   and that use means accepting its terms (the terms page could not be opened from the build
   machine, so they have not been read). Treat it like the WAR files: fine for building and a
   private test, an open question for a public launch. The alternatives are written permission
   or a licensed minor-league data set. All of it is read in one module,
   `pipeline/prospects.py`, so a swap is contained. Without it, minor leaguers cannot be shown
   as anything but a name, which the owner has ruled out.
3. **Lahman share-alike.** The day files contain facts drawn from Lahman (ages, positions,
   awards, payroll ranks). Crediting it as above is the safe reading for a game; if you ever
   publish the tables themselves, they must carry the same licence. Worth a second opinion
   before any paid version.
4. **Contract lengths are rebuilt, not sourced.** Free-agent deal lengths are inferred from the
   player's next free agency plus salary records, and are right about nine times in ten for the
   deals the game uses. The reveal says "rebuilt from salary records". A licensed contract
   source would remove the caveat and bring back the famous long deals.
5. **Player names and real results** are facts about public figures and are fine to state; the
   game never uses a likeness.

None of these stops a private test with friends.

## Later, already allowed for in the design

Every question carries a `kind`, so a new decision type is a new grader plus a new card layout:
extensions, waiver claims, non-tenders, amateur draft picks (these need a complete draft list
that the current sources do not have), a "Market" round, an archive, themed packs, hard mode, a
season-long job-security meter, and crowd results or friend leaderboards through Netlify
Functions. None of that is built.
