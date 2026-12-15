# GRADE V2 HAND-OFF TO THE WORDS AND SCREENS STAGE (15 December)

Written by the lead from the grade's build, its independent review and its fix. Where this file and the
docstring at the top of pipeline/grade.py disagree, the docstring wins (it is the code); tell the lead.
Fuller sources, all in the repo: research/briefs/grade_v2_review.json (the review, with evidence),
research/briefs/grade_v2_fix_report.json, research/briefs/roster_api.md and prospects_api.md (the lead's rulings on
what may be printed), reports/grade_v2.md (every number, regenerated), reports/famous_moves.md.

## 1. Where the grade stands (the fixer's summary)

I reproduced every finding from the review before changing any code, using the reviewer's own scripts pointed at the repo (output in fix/story_before.log). I fixed all four major findings and every cheap minor one. After that I rebuilt the pool and the backtest, the famous-moves report and reports/grade_v2.md, and reran every test suite.

**A real leak, found during this work and fixed.** The first full test run failed the no-leak test on trade T82435-HOU (31 Jul 2019).
- The cause was in my own new same-day check. To tell whether another move that day involved a hitter or a pitcher, it read a player's line for the season in progress, and that line runs past the decision day.
- The fix: the check now uses completed seasons only.
- I confirmed it two ways. A targeted rerun of that trade shows no difference. Then I ran the reviewer's own time machine (tm.py, copied and pointed at the repo) on 60 decisions: 20 trades (11 in season), 20 signings and 20 Rule 5 picks. All 60 regraded identically with the future destroyed, and all 60 match the stored pool.

**Final state**
- **Qualifiers:** trades 716, signings 701, Rule 5 picks 642.
- **Trade verdict mix:** Do it 187 / Lean yes 187 / Lean no 171 / Walk away 171.
- **Trade verdict bars:** refitted from 1.132 / 0.566 to 1.129 / 0.564. The signing bars did not change (0.699 / 0.28).
- **Fairness, on the same 626 trades:** correlation of grade with what happened is 0.236 under the old grade and 0.260 now. Rank correlation is 0.182 and 0.208.
- **Backtest of both chairs (1,422 trades):** correlation 0.28.
- **Run times:** pool 142 s, backtest 2 min 55 s, famous 30 s. grade_v2.md comes out byte-for-byte the same on a second run.
- **Tests:** 260 passed and 1 failed in 9 min 27 s. The failure is test_days, which compares against the old day files and will pass once the next stage rebuilds them.

I ran no git command. I edited nothing under site/ and none of cards.py, reveal.py, explain.py, famous.py, backtest.py, days.py, validate.py, scoring.py, CLAUDE.md or README.md. RATING_CHANGES.md has not changed since 03:53, and prospect_value.py is unchanged (md5 47b999d1).

Progress note: /tmp/claude-0/s/458394714326/scratchpad/grade_v2/PROGRESS_FIX.md. Backups of the files as the review left them: /tmp/claude-0/s/458394714326/scratchpad/grade_v2/fix/orig/

## 2. Changed by the lead after the fix: HOW THE KEY REASON IS CHOSEN

The owner's rule is "the input that moves the verdict most when you neutralize it". The first build read that as
"moves the most wins", and the review showed the result: the key reason pulled AGAINST the verdict in 46% of
trades and its removal left the verdict unchanged in 34%. `grade.key_factors(deltas, verdict, what_if)` now orders
inputs by (1) switching it off carries the verdict across the line between yes and no, (2) verdict steps moved,
(3) only among inputs that move the verdict nowhere: pushing toward the verdict's own side, (4) wins moved. A
second key is accepted when it is close (same on 1 and 3, moves the verdict if the first does, at least 75% of the
wins). `pool.restamp` recomputes key and chips. Nets, verdicts, deltas, what-ifs and hinges did not change.

What that gives you (final pool, python -m pipeline.pool rerun on 15 Dec after the key-rule change; 28 grade tests pass):

| | key pulls against the verdict | key changes the verdict (is a hinge) | key carries it across yes/no | nothing changes the verdict |
|---|---:|---:|---:|---:|
| trades (716) | 83 (12%) | 607 (85%) | 289 (40%) | 109 |
| signings (701) | 35 (5%) | 634 (90%) | 358 (51%) | 67 |
| Rule 5 (642) | 387 (60%) | 205 (32%) | 0 | 437 |

- So the key is a hinge whenever any input is one. Write "Take away X and this is a <verdict>" exactly when
  `g.key[0] in g.hinges`, using `g.what_if[g.key[0]]`. When `g.hinges` is empty the key is the biggest reason FOR
  a verdict nothing overturns: say that ("Nothing flips this one on its own. The biggest reason: ...").
- In the 12% of trades where the key pulls against the verdict it is "what holds it back": a Lean yes that would
  be a Do it without his age. The memo must read naturally in that direction too ("Only his age keeps this from
  being a Do it").
- First key, trades: age 247 (34%), talent 190 (27%), control 108 (15%), risk 80 (11%), money 62 (9%), race 27
  (4%), need 2. Accepted key: age 300, talent 216, control 155, risk 116, money 75, race 35, need 2; two keys in
  183 trades (26%). Offered as a reason: talent 584, age 571, risk 574, control 533, money 380, race 206, need 16.
- First key, signings: price 322 (46%), length 174 (25%), risk 78, age 67, race 60, need 0. Accepted: price 345,
  length 205, risk 95, age 91, race 82. Offered: price 634, risk 630, age 553, race 548, length 411, need 28.
- Rule 5 first key: risk 266, age 194, race 155, roster 27. Every pick is a yes (272 Do it, 370 Lean yes).
- Lazy play on the whole pool at 7/4/1/0 and +3 (YOU must redo this on the scored sets you build):
  trades: always Lean yes 4.07 of 7; always picking age when offered 1.26 of 3; "lean the way the commonest
  offered reason points" 4.77 of 7; "majority direction of the offered reasons" 4.34.
  signings: always Lean no 4.27 of 7; always price 1.48 of 3; commonest-reason direction 4.85; majority 4.53.

## 3. THE TRUTH ABOUT TEAM NEEDS (the owner's main complaint; read twice)

The owner said the old game "doesn't account for team strengths/weaknesses when that is a component of trade".
The grade now counts it, and the independent review measured how much it counts: very little.
- Need is the first key in 2 of 716 trades and 0 of 701 signings. It changes the verdict (is a hinge) in 17 trades
  and 11 signings. Median |need| is 0.016 wins; it is above half a win in 2 trades.
- That is not a setting that can be turned up. At the very top of the range the roster study allows (all of the
  chart's figure, in season too) need is the first key in 3 trades; at three times that, 15 (reports/grade_v2.md,
  section 9).
- Why: the roster study found that a regular pushed aside by a newcomer still gave his club about 91% of his
  projection (136 cases). Clubs find playing time for good players, and the usual valuation of a player already
  assumes he plays every day in place of a replacement-level man, which is what filling a hole is.
- Pitchers carry no need term at all (the study could not test one). Rotation and bullpen bands are still on the
  strip; bullpen, bench and DH flags are "soft" (weak statements: show them quietly), and every flag of an
  in-season chart is soft.
WHAT THIS MEANS FOR YOU. Strengths and weaknesses are SHOWN on every question (the strip, the fit lines) and SAID in
the memo with their real size. They are never said to decide a deal unless they did:
- "the hole at short is the hinge", "he filled your weakest spot" as the SUMMARY, or any sentence implying need
  decided it, only when "need" is in g.key or g.hinges. Those 28 decisions are precious: use them, spread them out,
  and let the memo say it plainly.
- Otherwise the memo carries one honest roster-fit line when a touched position is flagged weak or strong (or a man
  is blocked): the fact and its size in a fan's words ("He takes over your weakest spot. That is what any club pays
  for: it moves this by a tenth of a win." / "You already have a better man there; he would still play: clubs find
  at-bats for good players."). P7 already asks for this; it is now the usual case, not the exception.
- How it works gets a short paragraph, "Why a hole rarely decides it", built from the numbers in
  constants.json / research/roster.md (never typed from memory).
- P5's "at least one where need or the race is among the top two inputs" becomes: at least one scored question a day
  whose accepted key or hinge is the RACE when the pool allows (117 decisions have race as an accepted key), and
  a need-hinge decision wherever one is available, about one day in five.
- need.withheld (110 trades, 130 signings: the club moved a hitter the same day in a move the file cannot order):
  no fit lines, no roster-fit sentence, no strip "after the deal". The strip before the deal is this morning's
  roster and stays.
- A man whose story slot is roster.OFF_CARD (a minor leaguer before he is expected, a man past his control) gets no
  fit line and never takes or loses a named man's job. A departing man marked sidelined: "He has not been in the
  lineup" (in season) or "He held no regular job" (winter), never "a hole opens".
- In season, never print the name or projection of the PITCHER a newcomer pushes out (the fixer left it as data).
  Follow every printable / printable_why flag in the story; research/briefs/roster_api.md is the ruling.
- In winter a newcomer can still be seated ahead of a better man who was playing out of position (13 cases).
  Print "starts at <position>" there, not "ahead of".

## 4. RULE 5 NEVER COUNTS TOWARD THE SCORE

Every one of the 642 picks is a yes, always answering Lean yes earns 82% of the call points, and the grade has no
relation to results (correlation 0.07). So: Rule 5 picks appear ONLY in Extra innings, at most one a day, never in
the scored set whatever scored_per_day is (with scored_per_day 10 there are none). The question says plainly that
a pick costs almost nothing and asks how sure a yes it is; the reveal's fun is who he turned out to be. All lazy-
play and giveaway checks are run on scored questions only and report Rule 5 separately.

## 5. SHORTCUTS THE REVIEW FOUND: THE VALIDATOR MUST PLAY THEM, THE DAY BUILDER MUST BLUNT THEM

Add these lazy players to the validator, run on the scored sets:
  (a) "lean the way the reason most often key points": take the offered reason highest in the order age, talent,
      control, risk, money (trades) or price, length, risk, age, race (signings); answer Lean yes if its fact points
      toward yes, Lean no otherwise; pick that reason.
  (b) "deal shape": the chair gets more minor leaguers than it gives -> Lean yes; gives more -> Lean no (in the pool
      the first is a yes 78% of the time and the second a no 68%).
  (c) "always Lean yes + age" on trades, "always Lean no + price" on signings.
None may average above 55 of 100 over the scored sets. The levers you have (you may not touch the grade): WHICH
decisions are scored and from WHICH chair-shape mix. Balance the scored trades so that, over any ten days, the club
getting the prospects and the club getting the veteran are each a yes about half the time, and so that the commonest
key (age for trades, price for signings) is the key in at most two of a day's five. If a shortcut still clears 55
after that, report the number; do not hide it and do not weaken the check.
In the scored five both yes and no appear, and the split varies from day to day (not always 3-2, never 5-0).

## 6. What a grade carries (the fixer's field list; the docstring in grade.py is the authority)

All of this is written at the top of pipeline/grade.py. Wins unless stated.

**Grade fields**
- kind (str): "trade" | "fa" | "rule5".
- team (str): Retrosheet code of the club in the chair.
- date (pd.Timestamp).
- net (float): generic + fit.
- generic (float): net without FIT.
- fit (float): FIT = sum over h of 0.92^h x mult_h x need.fit[h]. It is 0 for Rule 5 and when no chart could be drawn. It equals fit_typical when need is withheld.
- fit_typical (float): the same for the typical club.
- scale (float): size of the decision.
  - Trades: sum of |piece values|.
  - Signings: discounted wins paid for.
  - Rule 5: |future| + roster cost.
- verdict (int): 0 Do it, 1 Lean yes, 2 Lean no, 3 Walk away (grade.VERDICTS). Strong means net clears both an absolute bar and a share of the decision's size.
  - Trades use extra.spread as the size, with bars 1.129 / 0.564.
  - Signings use scale, with bars 0.699 / 0.28.
  - Rule 5 bar: 0.35 / 0.
- deltas (dict str -> float): net minus net with that input switched off. Positive means it pushed toward yes.
  - Trades (TRADE_FACTORS): talent, need, race, control, money, age, risk.
  - Signings (FA_FACTORS): price, need, race, length, age, risk.
  - Rule 5 (R5_FACTORS): roster, race, age, risk.
- key (list of 1-2 str): the biggest mover, plus a second if it is within 75% of the first.
- chips (list of 3-4 str): stable shuffle seeded by tid. When inputs push both ways, the set holds at least one toward yes and one toward no.
- what_if (dict str -> int): the verdict with that input switched off.
- hinges (list of str, NEW): the inputs whose switching-off changes the verdict, biggest first. Empty when none does. Write "take away X and this is a ..." only for an input in hinges.
- club (context.Club): standings line, odds_now, mult by season.
- gets, gives (list of AssetValue). A signing or a pick has a single entry in gets.
- extra (dict).
  - Trades: tid, other, spread, fit_by_season, typical_by_season.
  - Signings: years, aav, paid_wins, commit, tid.
  - Rule 5: future, stick, roster_cost, tid, pedigree, rating_ratio.

**need (dict or None): decision-day facts, no names (ids only)**
- ok (bool); error (str).
- fit and typical: by season h = 0, 1, 2. Wins of projection, before the multiplier and the discount.
- withheld (NEW): "" or grade.SAME_DAY_WITHHELD. When set:
  - fit = typical, so the need input is 0;
  - fit_chart holds the chart's own figure;
  - the next stage must not show the fit story (the BEFORE chart is still true).
- same_day_hitters (NEW): how many unordered same-day moves involve a big-league hitter.
- share, fade, in_season_share: what marginal() applied.
- units: per lineup / rotation / bullpen, the old figure, chart figure, blend and fit by season. Quote these, never the three totals side by side.
- added: list of {pid, pos, age, proj[5], slot, string, regular, displaces{pid, pos, age, proj, recent, idle, rookie, printable, printable_why}, displaced_to, printable, printable_why, on_card (NEW)}.
  - on_card False: a minor leaguer not yet expected in the majors this season; slot is roster.OFF_CARD ("not on the big-league card this season").
  - A minor leaguer (pid None) never displaces anyone, and is never named as displaced.
- removed: the same fields, with next_up{...}, next_up_from, idle, and sidelined (NEW: he held no regular place on the old card; idle in season, or no real time last season).
- skipped (int): players to be named, unidentified minor leaguers.
- before, after: {slots: {slot: {value, rank, of, flag "strength"|"weakness"|"", held, soft}}, units: {...}, in_season, league, dh}. A held flag is no flag. Soft applies in season and for DH, RP, bullpen and bench.
- also: [{pid, way, tid}] (same-day moves the file orders earlier, applied first); same_day_unordered (int); seasons (list).

**AssetValue fields**
- asset (moves.Asset, real name, for the reveal only; carries identity, returned_later, reversed).
- kind: "mlb" | "minor" | "ptbnl".
- basis: "projection" | "rating" | "token" | "ptbnl".
- value (float): generic surplus to the club.
- state (players.PlayerState); ctrl (control.Control).
- proj, cost, mult: lists by season. A minor leaguer has 12 seasons from rating.by_year.
- prospect (prospects.ProspectState; .name and .identity are for the reveal only).
- rating (prospect_value.ProspectValue: war6, p_reach, war6_if_reached, years_to, by_year, model, comps incl. typical_traded, typical_war6).

**How need works now**
- FIT = sum over h of 0.92^h x mult_h x marginal.fit[h]. marginal.fit = blend - old, with the share 0.70 x fade (0.70 / 0.56 / 0.44) in winter and half that in season. Pitchers' share is 0.
- FIT_typical uses roster.typical_fit per win of a hitter's own projection:
  - hitter_added: winter [-0.069, -0.074, -0.0746]; in season [-0.0943, -0.0844, -0.0807].
  - hitter_removed (not sidelined): winter [0.0602, 0.064, 0.0629]; in season [0.0765, 0.0516, 0.0515].
  - hitter_removed_sidelined: 0.64 every season.
- Chart rules:
  - In season a newcomer takes a job only if he projects at least as well as the man starting there (newcomer_margin 0.0).
  - A minor leaguer is on the card only from round(years_to), with no home margin.
  - A man is off the card after his control ends.

**Example: T62987-NYN, 22 May 1998** (the Mets get Piazza for Preston Wilson, Ed Yarnall and Geoff Goetz)
- net -3.57, generic -3.61, fit +0.038, fit_typical -0.127, scale 7.68.
- verdict 3 (Walk away); key ["control"]; hinges ["control", "age"]; chips ["race", "age", "control", "risk"].
- deltas: talent -0.17, need +0.17, race +0.32, control -4.83, money -0.34, age -3.06, risk -0.83.
- what_if: control -> 1 (Lean yes), age -> 2 (Lean no), every other input -> 3.
- need.fit [0.002, 0.021, 0.017]; typical [-0.122, 0.008, 0.007]; withheld "".
- Piazza goes to C, displacing castial01 (0.09). C before: rank 13 of 16, flag held as "better man of his own", soft.
- Yarnall and Goetz are off this season's card. Yarnall has basis "rating", value 2.16, proj [0.13, 0.34, 0.57, ...].

## 7. The pool

**Qualifying decisions (final pool, data/derived/pool.pkl)**

| Kind | Before (v1) | Now |
|---|---:|---:|
| Trades | 712 | 716 |
| Signings | 702 | 701 |
| Rule 5 picks | 642 | 642 |

**Verdict mix** (Do it / Lean yes / Lean no / Walk away)

| | Old pool | New grade, v1 bars | New grade, new bars |
|---|---|---|---|
| Trades | 206 / 160 / 164 / 182 | 211 / 163 / 156 / 186 | 187 / 187 / 171 / 171 |
| Signings | 142 / 159 / 214 / 187 | 131 / 158 / 221 / 191 | 141 / 148 / 203 / 209 |
| Rule 5 | 272 / 370 / 0 / 0 | | 272 / 370 / 0 / 0 |

- Signings stay uneven because 59% grade below zero; evening them would mean moving the zero point.
- Trade bars: 1.0 / 0.5 in v1, 1.132 / 0.566 as reviewed, 1.129 / 0.564 now. Signing bars 0.699 / 0.28 (v1 0.75 / 0.3).

**Why trades are out** (4,715 trades; a trade can have several reasons)

| Reason | Trades |
|---|---:|
| no established player in the deal | 2621 |
| too small | 2577 |
| minor leaguer before the minor-league record begins | 647 |
| cash | 622 |
| veteran contract end not on record | 461 |
| veteran contract length uncertain | 342 |
| one club gave nothing | 149 |
| no_players_one_way | 147 |
| several players to be named | 107 |
| other_consid | 86 |
| odd season | 73 |
| multi_team | 46 |
| this-season stats cannot be split | 39 |
| too many players | 39 |
| ptbnl_open | 39 |
| season cut short by a stoppage that had not happened yet | 25 |
| todate_partial | 18 |
| void | 13 |
| minor leaguer not identified | 10 |
| bad_date | 9 |
| traded back within the season | 7 |
| wrong side | 4 |
| first season under way | 3 |
| same player on both sides | 2 |
| no line on record | 2 |
| age unknown | 2 |
| one_sided | 2 |
| identified without confirmation | 1 |
| no MLB id | 1 |

**Trades kept out by a minor-leaguer rule alone:** pedigree era 95, todate_partial 3, and 1 each for not identified, traded back, wrong side, first season under way and no line.

**Showing minor leaguers does not depend on how their careers went.** Largest gap in any five-year period is 1.6 points; overall 98.4% shown for those who reached the majors against 97.9% for those who did not. No flags.

**Stoppages:** 1981 kept out 04-08 to 08-09; 1994 kept out 04-03 to 10-02; nothing kept out in 1972, 1995 or 2020.

**Fairness, same 626 trades:** correlation 0.236 old to 0.260 new; rank 0.182 to 0.208; yes minus no +1.95 to +2.32. Signings 0.354 to 0.347. Both-chairs backtest: 1,422 trades, correlation 0.28.

## 8. From the review, for your reading pass

- Famous deals whose sharp call will surprise a fan (make sure the memo explains them in one plain sentence, P7):
  28 Nov 2014 Toronto gets a third baseman projected for 4.8 WAR and the call is Lean no, because an 18-year-old
  shortstop going the other way is rated very highly on his record; 31 Jul 1998 Houston, at 90% odds, renting an
  ace is a coin flip that lands on Lean no; a one-for-one with a net of -2.9 wins can read Lean no, not Walk away,
  because the bars scale with the size of the deal.
- Veteran-for-prospects trades: the club getting the prospects is graded yes 57% to 88% of the time by five-year
  period, the club getting the veteran 27% to 71% (27% in 2015-19). It matches what happened, so it is not
  unfairness, but it is a tell: see shortcut (b).
- The prospect rating is soft at the top by era (best traded prospects rated about 0.7 to 1.0 WAR high in 1991-2000
  and about 0.7 low in 2001-2014). Scout's-line bands (P4) must be cut from the rating's own distribution among all
  minor leaguers, never tuned on traded players.
