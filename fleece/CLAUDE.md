# FLEECED: project notes for future sessions

A daily browser game for would-be baseball GMs. Ten real front-office decisions a day,
shown blind. The player is graded on the **thought process, not the outcome**.

The owner is an analyst, not an engineer: explain things in plain English, show what
was verified, and never present a number that did not come from the data.

## Hard rules (from the owner)

1. **Never use a move's own future to grade it.** `pipeline/grade.py` must never import
   `outcomes.py` or `realized.py`. Results count for nothing by default
   (`site/config.json: result_weight = 0`, one weight the owner can raise later).
2. **Everything shown must come from the data. Never write facts from memory.** A list of
   "famous moves" may name players and a year; every other fact is looked up.
3. **Minor leaguers all look the same.** Players who never reached the majors appear in the
   source by name only, so every minor leaguer's card is the same generic card and every
   one is valued by the same fitted number. Missing data must never hint at a career.
4. **No shot clock** (owner removed it). **No question ever repeats.** The daily mix varies.
5. No MLB logos, team marks or player photos. No accounts or backend in v1.
6. If a download is blocked: stop and say exactly which file to fetch and where to put it.
7. Work in checkpoints and show what was verified at each, including a full day played at
   phone width: (1) pipeline + backtest + famous-moves report, (2) scoring with tests and a
   validator for every day file, (3) a playable game on real days, (4) polish and deploy.
   Show two distinct visual directions before building the UI.

## Layout

```
pipeline/     Python. One module per job (see below). Run from this folder: python -m pipeline.<name>
research/     One-off studies that tuned or checked parts of the pipeline (not imported by it)
reports/      Generated reports: famous_moves.md, backtest.md, checkpoint1.md, checkpoint2.md
site/         The static game (plain HTML/CSS/JS, no build step). config.json holds the rules.
site/days/    One JSON file per day (0001.json ...) plus index.json. Written by pipeline.days.
tests/        pytest suites plus tests/e2e/play_day.cjs (plays a full day in a phone-sized browser)
data/raw/     Downloads (git-ignored). Rebuild with python -m pipeline.fetch
data/derived/ Intermediate files (git-ignored)
licenses/     Source notices that must be shown
README.md     Data refresh, deploy, licences and credits, launch blockers (owner-facing)
netlify.toml  Publish folder and security headers (strict content policy: everything self-hosted)
```

Pipeline modules, in the order data flows:

| Module | Job |
|---|---|
| `fetch.py` | Download every source into `data/raw/` (pins Lahman 2025; writes MANIFEST.json) |
| `sources.py` | Typed loaders. Player key = Lahman id; club key = Retrosheet code |
| `metric.py` | **The only place the value metric (bWAR) is read.** Swap the metric here |
| `seasons.py`, `standings.py` | Season calendar; standings on any date from game logs |
| `players.py` | What was known about a player on a date (never looks past it) |
| `moves.py` | Trades from the transaction file, with flags |
| `projection.py` | Marcel-style projection (weights, regression, aging, playing time) |
| `fit.py`, `fit_market.py` | Fit every constant on league-wide history -> `constants.json` |
| `context.py` | A club's playoff odds and what a win is worth to it |
| `service.py`, `control.py` | Estimated service time; years of control; cost of controlled years |
| `market.py` | Free-agent contracts rebuilt from the record; price of a win; Rule 5 picks |
| `grade.py` | **The process grade** (verdict + key factor). Sees only the decision day |
| `outcomes.py`, `realized.py` | What actually happened (reveal and backtest only) |
| `explain.py` | Plain-English wording built from a grade |
| `odds.py` | The one playoff-odds formula (every date, every format); constants fitted in `fit.py` |
| `pool.py` | Grade everything; decide which moves are fit to be questions |
| `famous.py`, `backtest.py` | The two checkpoint-1 reports |
| `cards.py` | The PUBLIC half of a question: club panel, anonymous cards, chips. No names, clubs or years |
| `reveal.py` | The SEALED half: verdict, reasons, real names, what happened. May read outcomes |
| `scoring.py` | Python mirror of `site/js/core.js` (points, titles, share text, sealing, streaks) |
| `days.py` | Deals questions into days; writes `site/days/` and `pipeline/ledger.json` |
| `validate.py` | Checks every day file (shape, blindness, repeats; `--deep` rebuilds and compares) |

Rebuild everything: `python -m pipeline.fetch && python -m pipeline.fit && python -m pipeline.pool
&& python -m pipeline.famous && python -m pipeline.backtest` (fit is a few minutes; the rest about a minute each).

## How a decision is graded (decisions already made)

- **Value of a player to my club**, in wins: sum over the seasons I control him of
  `0.92^k x (projected WAR x win multiplier - cost in wins)`. `DISCOUNT = 0.92` is a design choice.
- **Win multiplier** = 0.5 + 0.5 x (how much one more win moves my October odds / the average
  club's), clipped to 0.5-2.5. In season it comes from the standings that morning; in the
  offseason from the last two seasons' records. The edge fades toward average each later year.
- **Control and cost**
  - Before 23 Dec 1975 (reserve clause): six more seasons, no market wage.
  - 1976 is the changeover: a player the record shows in the first free-agent class is a rental.
  - Under six years of estimated service: seasons until six years; cost is a fitted share of
    market value by service year, in three eras (arbitration came at two years through 1986).
  - Six years or more: contract end = his next free agency in the record, capped at three more
    seasons. **When that says two or more seasons, it is wrong 20-40% of the time (a later
    extension is invisible), so those trades are kept out of the question pool.**
- **Minor leaguers / players to be named**: one fitted value each (the average traded minor
  leaguer produced 0.95 WAR over his first six seasons; half never arrived).
- **Free agents**: projected WAR over the deal against wins paid for at that winter's going
  rate (total dollars / total projected WAR of that winter's clean signings, smoothed).
- **Rule 5**: chance he sticks x (this year + later value) - roster spot - fee. Fitted on age,
  first-round pedigree, prior big-league time, pitcher or not. The roster spot measures at
  0.1 wins, so **no pick grades as a "no"**; verdicts are only "Do it" / "Lean yes".
  Rule 5 therefore appears a few times a week, not daily.
- **Verdicts**: "strong" when net clears both an absolute bar and a share of the decision's
  size (`constants.json: verdict`). Set so the four answers are about equally common for trades.
- **Key factor**: neutralise one input at a time (record, age, control/length, risk, roster) and
  see how far the answer moves; "the price" is the deal with all of them neutralised at once.
  Biggest mover wins; a second is also accepted if it is within 75% of the first.
- **Scoring** (`site/config.json`, mirrored in `site/js/core.js`): 7 / 4 / 1 / 0 for the call by
  steps off, +3 for the key factor, 100 max. Titles: Fired, Intern, Scout, Assistant GM, GM,
  Executive of the Year.

## Data facts worth knowing

- Sources and scope: Retrosheet transactions 1969-2020 (file runs to Feb 2022) and game logs;
  Baseball-Reference WAR files (season x stint, not by date); SABR Lahman **2025** (pinned).
- Amateur-draft and Rule 5 rows exist only for players who reached the majors. So: no fair
  amateur-draft questions from these sources; Rule 5 averages are slightly rosy.
- Salaries: Lahman 1985-2016 is the only full list. Baseball-Reference fills 15-35% elsewhere.
  Its salary repeats across stints (take the max, never the sum) and has $100,000 placeholders.
- Free-agent contract **length is trustworthy only** for one-year deals and two-to-five-year
  deals that ended in a normal grant of free agency. Longer deals, deals ending in a release,
  and anything with club-control signs are flagged and kept out of the pool.
  This leaves out the deals that went worst (released early), which flatters "real results".
- 1981, 1994 and 2020 in-season decisions are excluded (standings mean something different).
- Collusion shows in the data: the price of a win dips in 1985-87.

## Licences and launch risks

- **Retrosheet**: free use, but this exact notice must appear prominently (see `licenses/`):
  *The information used here was obtained free of charge from and is copyrighted by Retrosheet.
  Interested parties may contact Retrosheet at "www.retrosheet.org".*
- **Lahman (SABR)**: Creative Commons Attribution-ShareAlike 3.0. Credit required; share-alike
  applies to redistributed data.
- **Baseball-Reference WAR**: the files are public downloads but the site footer says "All
  rights reserved" and gives no licence. **This is the main launch risk.** All WAR access sits
  in `metric.py` so another metric can be swapped in. Ask Sports Reference or switch before a
  public launch.

## Where things stand

- Checkpoint 1 delivered: pipeline, `reports/famous_moves.md`, `reports/backtest.md`,
  `reports/checkpoint1.md`. Question pool: 1,273 trades, 748 signings, 642 Rule 5 picks
  (about 210 days at ten a day with no repeats).
- Next: checkpoint 2 (scoring module + tests, no-leak test, cards, day builder, validator).
- GitHub: the Claude GitHub App could not create a `fleece` repo or push. Work is committed
  locally on branch `claude/confident-thompson-2li7jf` of NYC-Bars, in this `fleece/` folder.
  The owner wants it in a private repo called `fleece`.

## Later (design so these fit, do not build yet)

Crowd results and friend leaderboards (Netlify Functions); more decision types (extensions,
waiver claims, non-tenders, amateur draft picks); "The Market" round; archive, practice,
themed packs, hard mode; a season-long job-security meter. Every question already carries a
`kind`, so a new type is a new grader plus a new card layout.
