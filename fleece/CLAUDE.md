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
3. **Minor leaguers are never unknowns** (owner, overruling the first design: "Minor leaguers
   cannot be unknowns we have to fix this"). Every minor leaguer gets a real scouting record:
   age, position, draft pedigree, level, recent minor-league seasons. What still stands from
   the first design: **missing data must never hint at how a career turned out.** Whether a
   prospect gets a full record may depend only on facts of the decision day (above all the
   date), never on whether he later made it. A player to be named later stays unknown: that
   is what he was on the day.
4. **No shot clock** (owner removed it). **No question ever repeats.** The daily mix varies.
5. No MLB logos, team marks or player photos. No accounts or backend in v1.
6. If a download is blocked: stop and say exactly which file to fetch and where to put it.
7. Work in checkpoints and show what was verified at each, including a full day played at
   phone width: (1) pipeline + backtest + famous-moves report, (2) scoring with tests and a
   validator for every day file, (3) a playable game on real days, (4) polish and deploy.
   Show two distinct visual directions before building the UI.

## What the owner cares about most (said more than once)

- **16 December: the owner is unhappy with the reasons and wants them redesigned** before anything else.
  Reasons must be front-office trade-off sentences weighing what is given against what is got ("Even
  though we're giving up two good prospects, the cost-controlled right fielder's surplus value is more in
  line with what we need"), with the same voice in the other direction. Brief and the owner's open choices:
  `research/briefs/NEXT_SESSION_PROMPT.md`. Do not start until the owner prompts it.

- **"Try to make sure the game is something people will want to play"** (15 December) and "as
  fun / as good a baseball IQ tester as humanly possible". When rigour and fun pull apart on a
  screen, keep the rigour in the grade and make the screen fun: short to read, quick to answer,
  a reveal that lands, a result worth sharing, a reason to come back tomorrow.
- A playtest by three independent testers (a casual fan, a daily-game designer, a stat-head) was
  run on 15 December on the old build; its findings are folded into the words-and-screens brief
  (`research/briefs/wf_words_v2.js`) and summarised in `research/playtest.md` once written.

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
- **Players to be named**: one fitted value (the average such player). **Minor leaguers**:
  were one flat value (the average traded minor leaguer produced 0.95 WAR over his first six
  seasons; half never arrived); being replaced by a rating fitted on every minor leaguer's
  age, level, performance and draft slot (rule 3).
- **Free agents**: projected WAR over the deal against wins paid for at that winter's going
  rate (total dollars / total projected WAR of that winter's clean signings, smoothed).
- **Pay is always shown the same way** (owner found the first version confusing and asked whether
  inflation was handled). Every salary is turned into wins at that winter's going rate, which is
  what makes 1978 and 2018 comparable; next to it the card shows "today's money" = those wins x
  the going rate of the latest full winter in the data (`constants.json: market.today`, 2021,
  about $7.9 million a win). One "Pay:" line on every card. Real dollars appear only after the
  answer, with today's money beside them. No extra inflation is applied inside a multi-year deal
  (`market.growth = 0`): the going rate is already measured per win over whole deals.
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

## Grade v2: what the owner asked for and what was decided (December 2026)

Owner, after playing the first build: *"We need to improve everything. I don't love the logic and
descriptions. It doesn't account for team strengths/weaknesses when that is a component of trade.
I also don't love the reasons for trades can we improve that? ... I want you to look at OOTP
forums for inspiration."* The audit agreed: the five reasons were abstract labels (price, control,
risk, age, record), the write-ups were model-speak, the club's situation was the hinge in only
11 of about 960 trade questions, and a club's roster played no part at all.

Research: `research/ootp_forum_brief.md` (the forum sits behind a robot wall, so it rests on
search summaries of about fifty threads plus the official manual, which could be read; the file
says which is which). Its first lesson, in the manual's words: "Most trades in the real world
are a matter of relative need."

Decisions:

- **Team needs are part of the grade.** `pipeline/roster.py` rebuilds every club's depth chart
  on any date (who was on the club, who starts where, league rank at every position) and says
  what a change is worth to that club: who the new man displaces, who steps in for the man
  leaving. **Need adjusts value; it never replaces it**: the grade blends the depth-chart value
  with the generic one, most weight this season, fading out over the next two, with the weights
  measured on history. A player who does not fit still has value (he can be moved again).
- **Minor leaguers are rated, not averaged** (rule 3): `pipeline/prospects.py` (the dated
  record) and `pipeline/prospect_value.py` (the rating, fitted on every minor leaguer).
- **The inputs a decision turns on** (each can be switched off to see how far the answer
  moves): the talent changing hands, the club's needs, its place in the race, years of control,
  the money, age, risk.
- **The key reason is the input that moves the VERDICT most** (the owner's rule, read literally;
  `grade.key_factors`): first an input whose removal carries the verdict across the line between
  yes and no, then by verdict steps, then (only among inputs that move the verdict nowhere) one
  pushing toward the verdict's own side, then by wins. A second key is accepted when close (75%
  of the wins). The first build ranked by wins alone: the key then pulled AGAINST the verdict in
  46% of trades and left the verdict unchanged in 34%. Now 7% and 10% (`reports/grade_v2.md`
  sections 9 and 10). `Grade.hinges` lists every input that changes the verdict; write "take
  away X and this is a ..." only for a hinge.
- **"Talent switched off" means the players on both sides are equally good** (15 December,
  `grade.talent_level`). When both sides of a trade hold a big leaguer, every big leaguer in the
  deal becomes the same player (the deal's average full-season projection, each on an average
  regular's age path). When only one side does, he becomes an average regular
  (`grade.REGULAR_WAR`, 2.0). The first build kept each man's own playing time and swapped only
  his rate, which left most of a talent gap in place: a reliever projected for 0.4 WAR traded
  for a centre fielder projected for 1.5 was a Walk away whose key reason came out as the
  pennant race. No verdict or value moved; talent is now the first key in 287 of 716 trades
  (was 190), age 192, control 96, risk 74, money 49, race 17, need 1.
- **Every sentence about an input names the man it is really about.** `Grade.parts[input]`
  splits each input's effect by player and roster fit (the pieces add up exactly). The man who
  carries most of the key input is not his side's biggest piece in 93 of 716 trades, and no one
  man carries 60% of it in 277. Never write about "the main man" by habit: read `parts`. Before
  the answer a man is named by what is on his card ("the starter going out"); after it, by his
  real name.
- **The reveal shows the arithmetic man by man** (the ledger): seasons held, projected WAR over
  them, pay in wins, worth to a typical club, what he then did; then the club's place in the
  race, the roster fit, and the net. The printed numbers must add up to the printed net.
- **Team needs are shown and said, and almost never decide a deal. Do not write as if they do.**
  Need is the key reason in 2 of 716 trades and a hinge in 17 (signings: 0 and 11). At the top of
  the range the roster study allows it would be the key in 3; at three times that, 15. Why: a
  regular pushed aside still gave his club about 91% of his projection (136 cases), and the usual
  valuation already assumes the new man plays every day in place of a replacement-level player.
  Pitchers carry no need term (the study could not test one). The owner has been told; raising
  it beyond the data would be his call (`roster.squeeze`, `roster.in_season_share`).
- **The owner wants need to count for more** (15 December: "I think we should make it count for more.
  Maybe the issue is that they are real trades so the teams will be trading for need regardless. Should we
  throw in some fake trades so that team need is relevant?"). Measured the same day
  (`research/need/RESULTS.md`): he is right about the cause. At the club that really signed him, roster fit
  flips yes/no for 2 of 701 free agents; offer the same man at his real contract to every other club that
  winter (19,723 "other desks") and there is a club where it flips for 102 (and where the race flips it for
  308). A weight on need does little until it is large (x3: the biggest reason in 5 of 716 trades, and 16
  real calls marked differently). **Lead's recommendation, awaiting the owner's answer:** no invented trades
  (rule 2; nothing to reveal; a club cannot give players it does not own); add "another club's desk"
  signings, labelled as a what-if, chosen where the club's roster or race decides the call; and at most
  raise need to the top of the measured range (`roster.squeeze` lineup 0.70 -> 1.0). Not built yet.
- **Rule 5 picks never count toward the score**: every one of the 642 is a yes, always answering
  Lean yes earns 82% of the call points, and the grade has no relation to results (0.07). They
  appear only in Extra innings, at most one a day.
- **A day is five scored questions ("Today's five") plus five optional "Extra innings"**
  (`scored_per_day` in `site/config.json`; 10 means no extras). Decided from the playtest
  (`research/playtest.md`); **the owner confirmed five plus five on 15 December.**
- **Reasons are facts about this deal, not labels.** Each of the three or four choices is one
  true statement built from what is on the screen ("Shortstop is your weakest spot", "2 games
  back with 58 to play", "He is a free agent this autumn"), one per input. The validator checks
  every such statement against the data, and checks that the mix of statements does not give the
  answer away.
- **The write-up reads like a front-office memo**: the verdict, the case for, the case against,
  and the hinge stated as a what-if ("take away the hole at short and this is a Walk away").
  Every sentence quotes a number that is on the screen.
- **The club panel shows strengths and weaknesses**: a strip of positions marked strong / fine /
  weak (bands, not exact ranks, so the club stays anonymous before the answer), and each card
  says where the player would fit ("would start at short ahead of a 0.4-WAR regular").
- The club's stance (buyer, seller, on the fence) is NOT shown before the answer: reading the
  standings is part of the test. The reveal says it.

## Data facts worth knowing

- Sources and scope: Retrosheet transactions 1969-2020 (file runs to Feb 2022) and game logs;
  Baseball-Reference WAR files (season x stint, not by date); SABR Lahman **2025** (pinned).
- **Prospect sources** (added for rule 3; read only by `pipeline/prospects.py`, downloaded by
  `pipeline/fetch_prospects.py`): the Chadwick Bureau register (every professional player:
  birth date, first/last pro season, ids in other systems) and MLB's public stats service
  (complete draft lists 1965-2020; minor-league clubs and their parent club 1969-2021; each
  traded or Rule 5 minor leaguer's seasons by club; every minor leaguer's season totals by
  level 1988-2019).
- Why they were needed: the Retrosheet transaction file gives only a NAME for a player who
  never reached the majors (2,309 such names in trades), so nothing could be shown about him.
- Holes in the minor-league record, confirmed against the service: nothing before 1988; 1989
  has no short-season, Rookie or South Atlantic League rows; 1992 has no Carolina or Florida
  State League rows; no fielding (position) rows before 2005 (a hitter then has NO position on
  his card: the person file's label reflects his later career and gave the outcome away);
  dated game logs only from 2005 (so a "this season to date" line exists only from 2005 on,
  3,541 log files); Dominican Summer League only from 2006, Venezuelan 2005-2015; no 2020
  season. Season totals are fetched league by league (asked for a whole level, the service
  merges a player's clubs across leagues and bends the league averages).
- **The minor-league record begins on 1 November 1990** (`prospects.STATS_ERA_START`: the first
  winter after a season that is complete at every level). **A trade dated before it that
  includes a minor leaguer is kept out of the question pool**: back then a full record exists
  for 97.7% of the minor leaguers who later reached the majors and 27.6% of those who never
  did, so any card would give the outcome away. Earlier trades with no minor leaguer are
  unaffected (1,083 of 1,732). From the cut-off on, 98.6% of traded minor leaguers have a full
  record and the gap between those who made it and those who did not is 1.3 points.
- Of 4,094 minor leaguers in trades and Rule 5 picks, 4,075 are identified (99.5%); the method
  never guesses (tested on the 2,345 whose id is known: right 1,959 of 1,961 times when a club
  or draft confirms the name). Identity is settled once, when the pool is built, and may look
  at later seasons; the record itself is built only from what was known that morning.
- Amateur-draft and Rule 5 rows exist only for players who reached the majors. So: no fair
  amateur-draft questions from these sources; Rule 5 averages are slightly rosy.
- Salaries: Lahman 1985-2016 is the only full list. Baseball-Reference fills 15-35% elsewhere.
  Its salary repeats across stints (take the max, never the sum) and has $100,000 placeholders.
- Free-agent contract **length is rebuilt, and a rebuilt multi-year length is often wrong.** The
  record cannot tell a contract from a contract plus an exercised option year or a later
  extension. A pilot on 15 December looked up 60 rebuilt two-to-five-year deals in published
  reports: of the 56 found, **39 matched and 17 did not** (by rebuilt length: 2 years 10 of 13,
  3 years 13 of 15, 4 years 9 of 14, 5 years 7 of 14). The earlier study's "91% exact" rested on
  a reference list written from memory and tilted to famous deals. Where the length matched,
  the dollars matched too (35 of 37 within 10%). So: **one-year deals are trusted; a multi-year
  signing is a question only when a published report gives the same number of guaranteed
  years** (`pipeline/fa_checked.json`, a filter that is never shown; `pool.length_issue`).
  Longer deals, deals ending in a release, and anything with club-control signs stay out as
  before. This leaves out the deals that went worst (released early), which flatters "real
  results".
- **Seasons of club control for a player short of free agency are an estimate** (no source
  lists service time; `service.py` rebuilds it from debut and playing time, a season out for a
  quarter to a third of players near a boundary). A trade is kept out when the record of
  free-agency grants disagrees with the card (`pool.control_line_issue`): a "control ends after
  this season" line needs a grant that autumn; a "one more season" line must not be followed by
  a grant this autumn; a December non-tender at or after the season the card calls his last.
  95 of 716 trades are out for this. Like a veteran's contract end, this reads a later row to
  check a fact of the day; it never changes a card or a grade.
- **Record checks never move a grade.** A decision that fails only a record check
  (`pool.CHECK_REASONS`) still counts when the verdict bars are fitted (`Decision.bar_ok`), so
  checking more contracts later brings questions back without changing anybody's verdict.
- 1981, 1994 and 2020 in-season decisions are excluded (standings mean something different).
- The standings and playoff-odds rebuild was checked by an independent reviewer (hand-built
  standings from the raw game logs: 1,500 of 1,500 club-dates agree; odds calibrated against who
  really made it: predicted 22.4%, actual 22.8%). Known soft spots it left, all small:
  - 1972 (strike): a club's schedule is its own final total of games, so "games left" that year
    knows about rain-outs never made up (11 qualifying decisions; moves odds by under 0.003).
  - When the two leagues are different sizes (1977-92, 1998-2012) one playoff base rate is used
    for both: a one-to-two point tilt in Opening-Day odds.
  - A club that has all but clinched still gets a raised win value (the "deep-run" term: a
    better roster does more in October). Owner's open decision; the write-up must explain it as
    October value, not as playoff odds.
  - Who won the pennant or World Series is not shown for a decision dated before 10 November
    of that year (the data has no postseason dates): `Club.last["october_known"]`.
  - A payroll rank for a season in progress uses only what Opening Day knew
    (`standings.payroll_ranks_opening_day`); a signing measured against a club whose salary
    list is too thin gets no payroll share and stays out of the pool.
- Collusion shows in the data: the price of a win dips in 1985-87.

## Licences and launch risks

- **Retrosheet**: free use, but this exact notice must appear prominently (see `licenses/`):
  *The information used here was obtained free of charge from and is copyrighted by Retrosheet.
  Interested parties may contact Retrosheet at "www.retrosheet.org".*
- **Lahman (SABR)**: Creative Commons Attribution-ShareAlike 3.0. Credit required; share-alike
  applies to redistributed data.
- **Chadwick Bureau register**: Open Data Commons Attribution License. Credit required.
- **MLB stats service (statsapi.mlb.com)**: every response carries MLB Advanced Media's
  copyright line and points to terms of use that could not be opened from the build machine.
  **Second launch risk**, same kind as the WAR files: fine for building and private testing,
  needs the owner's decision (permission, or a licensed source) before a public launch. All
  access sits in `pipeline/prospects.py`.
- **Baseball-Reference WAR**: the files are public downloads but the site footer says "All
  rights reserved" and gives no licence. **This is the main launch risk.** All WAR access sits
  in `metric.py` so another metric can be swapped in. Ask Sports Reference or switch before a
  public launch.

## Where things stand (15 December 2026)

- Checkpoint 1 delivered (pipeline, `reports/famous_moves.md`, `reports/backtest.md`,
  `reports/checkpoint1.md`). Checkpoint 2 built on the OLD logic: scoring + tests,
  no-future-data test, cards, day builder, validator, a working game in a plain placeholder
  look, README, Netlify config. The 146 day files in `site/days/` are that old build.
- **The grade is being rebuilt** (section "Grade v2" above). Each stage is built, then checked
  by an independent reviewer, then fixed. The briefs for every stage are in `research/briefs/`.

  | Stage | State |
  |---|---|
  | Standings and playoff odds | Built, reviewed, fixed. Done. |
  | Prospect records (`pipeline/prospects.py`) | Built, reviewed, fixed. Done. Interface: `research/briefs/prospects_data_api.md`. |
  | Club depth charts (`pipeline/roster.py`) | Built, reviewed, fixed. Done. Interface and rulings: `research/briefs/roster_api.md`. |
  | Prospect rating (`pipeline/prospect_value.py`) | Built, reviewed, fixed. Done. What the review changed: `research/briefs/rating_changes.md`. |
  | New grade (`pipeline/grade.py`) | Built, reviewed, fixed. Done. Report: `reports/grade_v2.md` (regenerate with `PYTHONPATH=. python research/grade_v2_report.py`). Review and fix reports: `research/briefs/grade_v2_review.json`, `grade_v2_fix_report.json`. |
  | New reasons, write-up, cards, screens; days rebuilt | Built, reviewed ("unsound": a collapsing club panel in one look, memo sentences that contradicted their own numbers, phone budgets missed on the rendered page), fixed: 118 days, 295 tests, `validate --deep` clean with a browser render check of every question at 360 / 390 / 430 px. Reports: `research/briefs/words_v2_{build_report,review,fix_report}.json`. |
  | Reasons pass 3 (15 December) | Built, reviewed ("unsound" on two faults that reached a player: a signing sentence that called a figure "recent seasons, weighted toward the last" when it also cut for playing time, 189 of 501; the four reasons cream on tan in Cardboard, contrast 1.4 to 1), fixed: 100 days, 304 tests, `validate --deep` clean. Every trade reason is about the man `Grade.parts` says carries it (the reviewer recomputed all 4,080: 0 wrong man, 0 false facts), the answer names him with his numbers and a what-if ("Make the players on both sides equally good and this is a Lean no"), and the memo holds a per-man table that adds up to the printed net. New checks that read only the printed text (`words.record_claims`, `words.same_fact_twins`), a contrast measurement in `render_check.cjs`, and a "which side do the reasons talk about" lazy player. Hand-off `research/briefs/reasons_v3_handoff.md`; reports `research/briefs/reasons_v3_{build_report,review,fix_report}.json`. |
  | Pass 4 (15 December) | Built, reviewed ("unsound": a stale second tab could change a locked call; a price sentence contradicted the card), fixed, then **re-checked by three independent agents on the final files**. The call locks when tapped (`lock_call` in `site/config.json`), reading limits fit the size of the deal, the side penalty is out of the day builder. 122 days, 319 tests, `validate --deep` clean. Reports: `research/briefs/pass4_{build_report,review,fix_report,recheck}.json`, hand-off `pass4_handoff.md`. |
  | Pass 5 (15 December, in progress) | Fixes what the re-check found. Brief with every decision: `research/briefs/pass5_brief.md`. See "What the pass-4 re-check found" below. |
  | Two visual directions | **The owner chose Night game (15 December).** Polish Nightgame only, at checkpoint 4. Cardboard stays in the files as a hidden alternative (`?theme=cardboard`) while it costs nothing; drop it from the checks the first time it holds anything up. The private preview still carries both with a switch at the foot of the page (`js/preview.js` exists only in the preview copy, not in `site/`). |

  **What the pass-4 re-check found (all three checkers said "unsound", on narrow but real faults):**
  - *Held:* the scored-question lock against every attack; 4,880 page renders; every reason, summary,
    what-if, memo point and table row true and about the right man (13,389 read, 0 false); tables add up;
    blindness; the plain validator caught all 14 planted faults.
  - *Signings shown with a contract never signed* (a fan who knows the deal sees it at once). Measured and
    confirmed by the pilot above; fixed with the checked list. All 511 multi-year signings are being looked
    up blind (the checker does not see our rebuilt length); those that match come back.
  - *"Free agent after this season" for a man his club still held.* An over-estimate of service, not a read
    of the future. Fixed with the control-line record check above.
  - *Extra innings:* a stale tab on the end screen could reopen a locked extra call and wipe extras played.
  - *Mis-taps:* the page moved at the tap so a double tap landed on a reason. Decision: nothing moves under
    the finger, the reasons ignore taps for half a second, and a short grace before a call locks
    (`lock_grace_ms`, default 1200, 0 = at once; during it the reasons stay hidden and another call tap
    switches).
  - *Lazy play:* a rule that weighs three card facts scored 55.2 against the 55 limit. Decision: the 55
    limit is for play that reads no cue or one cue per kind. Weighing several card facts is the skill being
    tested; such rules are a second, reported family in `lazy.py` with an alarm at 60. Do not squeeze the
    scored fives to push them down.
  - *The pay of a bargain as the key reason* reads backwards ("paid below his market" as the reason for a
    no). Decision: such a decision is not used in any day; the grade is not changed.
  - *The builder is repeatable but sensitive:* one changed card anywhere re-deals every unlocked day
    (proven: the old pool rebuilds the same 123 days byte for byte; one changed label gave 122). Use
    `python -m pipeline.days --lock N` to freeze published days once the game is live.
  - Applied after pass 4: the debut-by-day fix (`research/briefs/players_debut_fix.diff`; the one affected
    day passes with the future wrecked) and club nicknames on the end screen ("Weaver to the Anaheim").
  - Wording and screen items (surnames from the official last-name column, labels, odds wording, table
    notes, "Forecast on the day" against "What happened", end-screen colours, next rung, How it works on one
    screen) are listed with decisions in the pass-5 brief.

  **What pass 3 left (measured by the lead on 15 December; pass 4 dealt with it):**
  - *The call can be changed after the reasons appear* (`app.js` `choose()`), so the reasons act as a
    hint: on trades, more reasons about the man you get meant yes 72 times of 82. Pass 3 held the lazy
    score under 55 only by choosing which questions are scored (`days.py` `SIDE_AIM`), which cut the
    scored trades keyed on talent from 85 to 57. Decision: lock the call when it is tapped (a setting in
    `site/config.json` so the owner can turn it back), then take the side penalty out of the day builder.
  - *Days fell from 118 to 100.* Of 716 qualifying trades, 91 are left out for a "wrong man" reason and
    208 for reading limits. Measured causes: (a) of the 104 wrong-man reasons, 57 have a right-man
    sentence that did not fit ONE line at 390 px and 47 have no right-man template that holds (the
    same-fact guards leave nothing to say about the man); the old side-based wording was used and then
    rejected; (b) the question-screen limit of 120 words
    is the same for a one-for-one and a seven-player deal (151 trades over, 105 of them by 10 words or
    fewer); (c) the per-man table is counted as memo prose (81 trades over 160 words, and it squeezed
    out other memo content 1,691 times).
  - *Wording still odd:* "that decides it" when switching the input off only moves Walk away to Lean
    no; "You give up the weakest player in the deal ... that decides it" in a one-for-one (say who is
    the better player, with both projections); the long signing price sentence.
  - *Reserve-clause years:* the grade charges no pay and counts seven seasons. Decision: valuation
    stays (no salary records before 1985, and both sides of a trade are treated alike); the table says
    "pay not counted (no free agency yet)".
  - *The full no-future-data run* does not fit a two-hour limit in one go (1,076 decision days at
    about 12 seconds); `research/no_leak_full.py` runs it in pieces. **It finished on 15 December: all
    1,076 decision days (852 winter, 224 in season, 1969-2021), 2,059 decisions regraded with everything
    from the day on destroyed. Every grade came out identical. One CARD changed:** in a July 1999 trade a
    rookie who had debuted that April, with no games in the field for the club he was leaving, was shown
    as "CF", read from his later career (`players._career_role` judged "has he debuted" by year, not by
    day). The trade is in none of the day files. Fix written and proven on a frozen copy
    (`research/briefs/players_debut_fix.diff`): regrading all 18,433 decisions with it changes no
    verdict, leaves the same 2,059 qualifying, changes that one card's label to no stated position, and
    the day then passes with the future wrecked (`research/no_leak_one_day.py`, `research/pool_cmp.py`).
    **Applied after pass 4** (pool rebuilt: no verdict changed, the same 2,059 qualified, that one card's
    label changed). The days were re-dealt all the same (see "repeatable but sensitive" above).

  The usage limit has cut work off four times; a stage cut off mid-build is partly redone.
  Each fix job keeps a `PROGRESS.md` in the scratch folder so a successor can pick up.
  To pick up: finish the three fix/finish jobs (scripts in `research/briefs/`, each carries
  the lead's decisions), then the grade, then the words and screens.

  **What the two reviews found, and what was decided (14 December):**
  - *A strike that had not happened yet.* `seasons.season_bounds()` reads a season's end from
    the whole game log, so in-season 1994 (and 1981 before play resumed) the code knows the
    season will be cut short. Decision: those in-season decisions are not questions (pool rule,
    found from the game logs). `seasons.py` is left alone.
  - *A minor leaguer's "this season to date" line* was a whole-season total with the old club,
    which in a few cases holds games after the trade date (proven for 2 of 729 from dated game
    logs; at least 5 of 532 before 2006). Decision: from 2005 on the line is built from dated
    game logs, games before the day only; before 2005 there is no to-date line (switch
    `UNDATED_TODATE = False` in `prospects.py`; the owner may turn it on and accept about a 1%
    risk).
  - *A hitter's position from the MLB person file* reflects his later career and differs by
    outcome. Decision: position only from a dated source; otherwise just "hitter".
  - *Depth-chart flags* were sometimes artefacts (a weakness where the real regular had been
    dealt to another slot; retired or idle men holding places in season; this-season debutants
    read from season totals). Decision: men stay at last season's position unless a move gains
    a set margin; a weakness means the club's best man for the spot is weak; a floor of real
    playing time last season to hold a place; in-season debutants hold no slot; in-season flags
    are soft; a name is printed only if the man is in the move, was acquired on a dated move or
    played real time last season.
  - *Size of roster fit.* Real in sign for hitters; size between a quarter and all of the
    chart's cost. Decision: lineup squeeze about 0.65 (counting the displaced man wherever he
    went on to play), pitchers counted the old way because the test cannot see them (not "no
    cost"), and in-season fit scaled by `roster.in_season_share` (a judgment call, default 0.5),
    because the chart cannot see injuries or this season's play.
  - Roster fit seldom moves a verdict (above half a win on about one trade side in ten; the
    sign of a deal flips on under 1%). Need therefore shows mainly on the screen (the club
    strip, who steps in) and enters the number at its measured size.
  - *Depth charts as fixed (15 December):* 72 tests pass. In season the chart now reads who
    has been STARTING from the dated daily game logs (never how well anyone played), so idle
    and retired men drop out (Mays 1974, Hundley 1998) and this-season debutants hold no slot.
    Fitted constants: lineup squeeze 0.70 (the measured effect does not exclude zero), pitchers
    counted the old way, off-position discount 0.96, a man keeps last season's position unless
    a move gains 0.75 wins, in-season share 0.50 (stated, not fitted). Injuries stay invisible
    until a man has missed 20 games. **Run `python -m pipeline.roster_fit` after any
    `python -m pipeline.fit`.**
  - *Prospect rating as built (15 December):* chance of arriving x value if he does, fitted on
    every minor leaguer 1990-2013 and tested out of sample by cohort (top 1% rated 5.78 WAR
    over six seasons against 5.90 delivered). **Traded prospects deliver less than their
    league-wide rating** (top 1%: 7.14 rated against 3.68 delivered), so a trade is read with
    numbers fitted on all 1,784 stats-era trades and capped at 3.22 WAR, what the best tenth of
    traded prospects delivered. No era term (1990-94 rated about 31% high, 2010-13 about 23%
    low): the review is checking whether that matters.
  - *Rating as fixed after its review (15 December):* 19 tests pass. The cap is gone (a flat
    top on value-if-he-arrives instead; highest traded rating about 6.1). In-season Triple-A men
    and anyone moved from 1 August on are rated about half of before (they had delivered 0.32
    against a rating of 0.70). Each trade is read with numbers fitted WITHOUT its own five-year
    block, so no trade's future touches its own rating. A to-date line counts only from 50 PA
    or 45 outs. The "talent" switch uses the usual TRADED prospect (`comps["typical_traded"]`).
    **Still soft:** top-quarter traded prospects are rated about 0.7-1.0 WAR high in 1991-2000
    and about 0.7 low in 2001-2014. Never use the MLB id or a name for any order or tie-break
    (in 1990-97 a lower id alone predicts reaching the majors).
  - *Grade v2 as fixed after its review (15 December):* 716 trades, 701 signings, 642 Rule 5
    picks qualify. The reviewer's own time machine (everything on or after the day destroyed)
    regraded 60 decisions identically, and 25 trades recomputed from scratch matched to 15
    decimal places. Against what happened, on the same 626 trades: correlation 0.236 (old grade)
    to 0.260. Fixed: in season a newcomer takes a job only if he projects at least as well as
    the man starting there (`roster.newcomer_margin` 0.0, fitted on 1,669 arrivals: right 59%
    against 37%); a hurt or benched regular leaving is no longer booked as need
    (`hitter_removed_sidelined`); minor leaguers are off the big-league chart until expected
    (`roster.OFF_CARD`); need is withheld when the club moved a hitter the same day in a move
    the file cannot order (110 trades, 130 signings); a real leak in that new check was caught
    by the no-leak test and fixed (completed seasons only). Trade bars 1.129 / 0.564, signing
    bars 0.699 / 0.28. Shortcuts the validator must play are in the hand-off file, section 5.
    The full half-hour prospect time machine (`FLEECED_LEAK_FULL=1 pytest tests/test_prospects.py`,
    every identified minor leaguer of the stats era) was rerun on the final code: 64 passed in
    33 minutes. The rest of the suite after the key-rule change: 199 passed, 1 failed (the
    day-files test, until the days are rebuilt).
  - **Two limits, not one.** Besides the 5-hour limit there is a model-specific limit that
    stops the whole session until 02:00 UTC. Builder and fixer jobs therefore run on Opus
    (`model: 'opus'` in the job scripts); reviews and the lead stay on the session model.
- Two visual directions exist as theme stylesheets (`site/css/theme-cardboard.css`,
  `theme-nightgame.css`, chosen with `#cardboard` / `#nightgame` or `?theme=`; the site opens
  in Nightgame). The private preview carries both with a switch.
- `tests/e2e/play_day.cjs` plays any day, including the one the calendar serves today (which
  has no practice label and no `?day=` in its share link). `tests/e2e/render_check.cjs` renders
  every question and reveal un-emulated; a phone-emulated browser hides sideways overflow.
- **Repositories.** The game's home is the private repo `ozjensen/fleece` (branch `main`).
  Sessions work in the `fleece/` folder of NYC-Bars on branch `claude/confident-thompson-2li7jf`
  and mirror that folder to `fleece` `main` with `git subtree split --prefix=fleece`.
  Netlify should be connected to `ozjensen/fleece`.
- Owner decisions still open (none block building): WAR licence; MLB stats-service terms;
  how team need should count for more (see "Grade v2"); whether to keep the "deep-run" term in the win multiplier
  (`context.DEEP_RUN`); a paid contract source (it would bring back the multi-year signings whose
  rebuilt length does not match a report, and the service-time trades left out); a source for
  minor-league seasons before 1990 (would let earlier trades with minor leaguers back in).

## Later (design so these fit, do not build yet)

Crowd results and friend leaderboards (Netlify Functions); more decision types (extensions,
waiver claims, non-tenders, amateur draft picks); "The Market" round; archive, practice,
themed packs, hard mode; a season-long job-security meter. Every question already carries a
`kind`, so a new type is a new grader plus a new card layout.
