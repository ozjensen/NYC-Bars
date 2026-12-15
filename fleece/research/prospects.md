# What a minor leaguer was worth on the day

Working code: `pipeline/prospect_value.py` (the rating; decision side, never sees how a career went), `pipeline/fit_prospects.py` (fits its constants on every minor leaguer; fitting side), `research/prospects.py` (this study). Run `python -m pipeline.fit_prospects` to refit and `python research/prospects.py` to rebuild every number here; it rewrites this file. Nothing below is typed in by hand except the wording.

Checked by this run: the constants in `pipeline/constants.json` (key `prospects`) are the ones fitted in this run (the in-season moves to the fourth decimal); the two players rated by hand in section 3 come out the same as `rate()`.

## The short version

**The problem.** Every traded minor leaguer was worth one flat number, 0.95 WAR: the average over all of them, half of whom never arrive. The owner's rule: minor leaguers cannot be unknowns.

**What was built.** `rate(state, consts)` turns the dated scouting record of `pipeline/prospects.py` into: the chance he reaches the majors, the WAR over his first six big-league seasons if he does, their product (`war6`, the number that replaces the flat value), the expected seasons until he arrives, that value spread over the calendar, and the plain facts an explanation needs (how the league's players rated like him turned out; what moves him most).

**Fitted on every minor leaguer, not on the traded ones**: 130,865 player-winters, 42,592 players, the winters 1990-2013. Removing any one player moves no rating by more than 12.9% (section 8), and every test below rates a player with a model that never saw him.

**The numbers.**

1. *It separates players.* Out of sample, the tenth of minor leaguers it rates highest went on to produce 64% of all the WAR (a rating that knows nothing: 10%). Correlation with what followed 0.39; who arrives, AUC 0.84. The unreadable benchmark (boosted trees on every number of the record) scores 64%, 0.37 and 0.85: the transparent model gives up nothing, so it is the one shipped.
2. *It is calibrated.* Average rating 0.309 against 0.308 delivered, and close in every tenth, at every level, for every age, for hitters and pitchers, drafted or not (section 4). The one drift is the era: no era term is fitted, on purpose.
3. *On the traded players themselves* (1,799 stats-era trades, rated out of fold): average rating 0.86, delivered 0.95. Traded prospects run neither above nor below the league-wide rating on average (ratio 1.11 +/- 0.09), so no single "traded" adjustment is applied. The tenth it rated highest produced 33% of the WAR traded minor leaguers went on to produce, the top quarter 62% (the flat value: 10% and 25% by construction).
4. *One real finding about traded players*: they are more alike than their records say. The low-rated ones reach the majors far more often than rated, the top ones deliver less (their chance averages 41%, 50% arrived). A two-number reading with a cap fixes it out of sample (each trade read with numbers fitted without his block of seasons); `rate()` applies it to trades by default (section 6b).
5. *Before the stats era* only age, experience and draft slot exist. That model's top tenth holds 38% of the value against 64%: much weaker, and said so (section 7).

**Sections**: 1 the training table and where it stops; 2 what was tried; 3 the model written out, with two players rated by hand; 4 calibration; 5 decisions during a season; 6 the traded players and Rule 5 picks; 7 the pedigree model; 8 how little one player moves the fit; 9 limits; 10 face validity (the top prospects of five winters, and forty traded prospects).

## 1. The training table, and where it stops

**One row per minor leaguer per winter.** After each season from 1988 to 2019, every player with a line in the whole-season files who had not yet played in the majors gets a row: his record as it stood on 1 November (`prospects.league_state()`, the same code that builds a traded player's record), and what followed.

- Rows: 182,756 over 57,199 players (1988-2019). The model is fitted on the winters 1990-2013: 130,865 rows, 42,592 players.
- `reached`: he played in the majors afterwards. `war6`: WAR over the first six seasons in which he played in the majors, zero if he never did (the definition of the flat value this replaces). `years_to`: seasons from the decision season to his debut season.
- In the fitted winters 16.3% reached the majors and the average `war6` is 0.308. Among those who reached: average 1.89, median 0.07; 12.0% were worth 6 WAR or more (a regular), 3.0% 15 or more (a star). Most of the value is in very few players: that is what makes this hard.
- A short season (1994, 1995, 2020) is counted at its full-season rate, as the projection and the backtest already do. As played, the average is 0.303 instead of 0.308; the raw sum is kept in the table (`war6_raw`) and `fit_prospects.FULL_SEASON_WAR` switches back to it.

**By the level he last played at** (the highest level with real playing time that season):

| level | rows | usual age (median) | reached the majors | average war6 | war6 of those who reached |
|---|---|---|---|---|---|
| Triple-A | 8,431 | 25 | 33.8% | 0.462 | 1.37 |
| Double-A | 17,975 | 24 | 28.5% | 0.542 | 1.90 |
| High-A | 20,930 | 23 | 18.8% | 0.356 | 1.89 |
| Single-A | 21,228 | 22 | 17.5% | 0.353 | 2.01 |
| Short-season A | 15,241 | 21 | 13.0% | 0.257 | 1.97 |
| Rookie | 30,602 | 20 | 10.4% | 0.222 | 2.13 |
| Foreign rookie (summer leagues) | 11,676 | 18 | 4.3% | 0.083 | 1.93 |
| Mexican League | 4,782 | 27 | 0.7% | 0.013 | 1.98 |

**The right-hand edge.** A winter too close to the end of the data has not finished: a teenager in a rookie league may debut six years on and then needs six more seasons. How many later seasons are enough was measured on the winters 1990-2005, which have at least twenty later seasons in the data (through 2025): of everything that eventually happened, how much had happened within so many seasons?

| players | what | 8 seasons later | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|
| all players | six-season WAR | 91.5% | 96.4% | 98.6% | 99.5% | 99.8% |
| all players | arrivals | 98.2% | 99.1% | 99.5% | 99.8% | 99.9% |
| Rookie level and below | six-season WAR | 76.4% | 89.4% | 95.4% | 98.3% | 99.2% |
| Rookie level and below | arrivals | 94.7% | 96.9% | 98.2% | 99.1% | 99.6% |
| aged 18 or younger | six-season WAR | 78.1% | 90.5% | 96.3% | 98.6% | 99.1% |
| aged 18 or younger | arrivals | 93.7% | 95.8% | 97.4% | 98.4% | 99.2% |

**The rule: the last winter fitted is 2013**, which has twelve later seasons. Twelve seasons show essentially everything, even for the slowest group. The fit starts in 1990, the first winter after a season that is complete at every level (the 1989 files have no short-season or Rookie lines).

**Does the answer hinge on the edge?** The model refitted with the edge two winters earlier, two later (whose last winters are not quite finished), and with the incomplete winters 1988-89 added. Every refit rates the same 130,865 rows of the shipped fit:

| winters fitted | rows | average rating | correlation with the shipped rating | rating / shipped rating, middle 90% of players rated 0.1 or more | age line (hitters, chance) | OPS line (hitters, chance) | strikeout line (pitchers, chance) | average rating of the traded minor leaguers |
|---|---|---|---|---|---|---|---|---|
| 1990-2011 | 116,308 | 0.296 | 0.9987 | 0.89 to 1.06 | -0.482 | 0.332 | 0.361 | 0.948 |
| 1990-2013 (shipped) | 130,865 | 0.303 | 1.0000 | 1.00 to 1.00 | -0.490 | 0.340 | 0.365 | 0.960 |
| 1990-2015 | 145,705 | 0.305 | 0.9992 | 0.94 to 1.07 | -0.498 | 0.347 | 0.371 | 0.969 |
| 1988-2013 | 137,260 | 0.302 | 0.9997 | 0.96 to 1.04 | -0.493 | 0.340 | 0.364 | 0.962 |

It does not: the ratings move by a few percent and the lines of the model hardly at all.

## 2. What was tried, and how the candidates compare out of sample

**The test.** The winters are cut into five blocks (1990-1994, 1995-1999, 2000-2004, 2005-2009, 2010-2013) BY COHORT: a player belongs to the block of his first winter in the table, with every one of his rows (the same man is in the table once a year). Each block is rated by a model fitted on the other four. So every rating below was made by a model that had never seen the player.

*Why by cohort.* The first draft of this study cut the winters themselves into blocks and dropped, from the fitting side, the other rows of the test block's players. That leaves, in the winters next to the test block, only the men who had come up or quit by then, and nobody who was still in the minors a few years later. A model fitted on such a sample rated the test block about 7% too high on average and more at the top (0.329 against 0.308 delivered). That was a fault of the test, not of the model, and it is gone: the same raw scores now average 0.311 against 0.308.

**Two kinds of model.**

1. *A flexible benchmark*: gradient-boosted trees fed every number on the record (`prospects.features()`, about 150 of them) with no shaping by hand. It can find any pattern; nobody can read it.
2. *A transparent model*: the chance of reaching the majors (a logistic curve) times the WAR over six seasons if he does (an exponential curve), each a short list of lines a reader can add up. Section 3 writes it out.

| model | reach: AUC | reach: log loss | correlation with war6 | value held by top-rated tenth | proportional loss | average rating / average war6 |
|---|---|---|---|---|---|---|
| every player rated the average (knows nothing) | -- | -- | -- | 12% | 0.6709 | 0.308 / 0.308 |
| benchmark: boosted trees, war6 in one step | -- | -- | 0.317 | 62% | 0.3183 | 0.285 / 0.308 |
| benchmark: boosted trees, chance x value | 0.852 | 0.3195 | 0.373 | 64% | 0.2932 | 0.275 / 0.308 |
| mixed: boosted-tree chance x transparent value | 0.852 | 0.3195 | 0.398 | 65% | 0.2778 | 0.303 / 0.308 |
| transparent model: its raw scores, before the two tables of section 3 | 0.843 | 0.3273 | 0.397 | 64% | 0.2886 | 0.311 / 0.308 |
| **transparent model (shipped): raw scores read through the tables** | 0.842 | 0.3276 | 0.392 | 64% | 0.2923 | 0.309 / 0.308 |
| transparent, without the performance lines (level, age, pedigree only) | 0.785 | 0.3669 | 0.306 | 51% | 0.4150 | 0.312 / 0.308 |
| pedigree form only (age, experience, draft slot; no level, no lines) | 0.688 | 0.4075 | 0.251 | 40% | 0.5080 | 0.319 / 0.308 |

How to read the columns. *AUC*: take one player who reached the majors and one who did not; how often the first was given the higher chance (0.5 is a coin). *Value held by the top-rated tenth*: of all the WAR the players went on to produce, the share that came from the tenth the model rated highest (a model that knows nothing scores 10%). *Proportional loss*: lower is better.

**How close.** The transparent model's correlation with what followed is 0.392 against 0.373 for the benchmark's two-step form and 0.317 for its one-step form; its top-rated tenth held 64% of the value against 64% and 62%. The benchmark is a little better at the yes/no question of who arrives (AUC 0.852 against 0.842); the transparent model is better at how much those who arrive are worth, where there are few players and the trees overfit. Putting the benchmark's chance on top of the transparent value (the mixed row) gains 0.005 of correlation. **The transparent model is shipped**: nothing readable is given up for accuracy.

The performance lines matter: without them the correlation falls from 0.392 to 0.306 and the top-tenth share from 64% to 51%. With age, experience and draft slot alone (no level even) it is 0.251 and 40%: that is the most the pedigree model of section 7 could hope for.

**Shapes that were chosen, not fitted.** How fast an older season fades, how hard a small sample is pulled to the league average, how fast a draft slot stops counting. Each was varied; the out-of-sample result (of the raw scores, before the tables) hardly moves:

| variant | correlation with war6 | value held by top-rated tenth | reach: AUC |
|---|---|---|---|
| as shipped | 0.3967 | 63.7% | 0.8432 |
| older seasons fade faster (each counts 0.3 of the one after) | 0.3956 | 63.8% | 0.8444 |
| older seasons fade slower (0.7) | 0.3968 | 63.5% | 0.8417 |
| half the pull to the league average | 0.3960 | 63.8% | 0.8435 |
| twice the pull to the league average | 0.3966 | 63.6% | 0.8425 |
| a draft slot fades over 4 years instead of 6 | 0.3963 | 63.8% | 0.8431 |
| a draft slot fades over 9 years | 0.3959 | 63.9% | 0.8428 |

Also tried and dropped because they changed nothing beyond the third decimal: separate age slopes by level, "moved up a level this year", performance counted differently by level, a draft slot that matters more for the young. An era term (later winters rated higher) was left out on purpose: see section 4.

## 3. The model, written out

**The rating is two answers multiplied:**

    war6 = (chance he reaches the majors) x (WAR over his first six big-league seasons if he does)

Each answer is a *score*: start from the number for his level, then add one number per line below (the line's value for him times its weight). Then

    chance = 1 / (1 + e^-score)          value = e^score

so on the value side every line multiplies (a weight of +0.226 is x 1.25), and on the chance side it multiplies the odds. Hitters and pitchers have their own tables. A third score of the same kind gives the expected seasons until he arrives (seasons = e^score).

**From raw score to rating: two short tables.** Multiplying a dozen lines runs away at the top: the best records get a raw value of 25 WAR and more (the highest in the table: 38), and the men given such numbers did not deliver them (section 4). So each raw score is read through a table measured on players the curves had never seen: find the two rows his raw score lies between and take the straight line between them.

| raw chance | read as a chance of | player-winters in the band |
|---|---|---|
| 0.0% | 0.0% | -- |
| 0.5% | 0.6% | 10,196 |
| 1.5% | 1.2% | 9,856 |
| 2.7% | 2.1% | 13,512 |
| 4.2% | 3.6% | 11,671 |
| 6.2% | 5.9% | 14,778 |
| 8.7% | 8.8% | 11,045 |
| 12.3% | 13.3% | 14,847 |
| 17.4% | 17.8% | 9,771 |
| 24.5% | 26.0% | 12,258 |
| 34.7% | 34.9% | 7,397 |
| 44.7% | 44.6% | 5,044 |
| 54.7% | 52.8% | 3,628 |
| 64.7% | 62.0% | 2,650 |
| 74.8% | 70.8% | 1,973 |
| 83.6% | 80.1% | 1,133 |
| 89.9% | 87.4% | 571 |
| 94.1% | 93.0% | 300 |
| 96.9% | 95.7% | 139 |
| 98.9% | 99.0% | 96 |
| 100.0% | 100.0% | -- |

| raw value if he arrives | read as (WAR over six seasons) | players who arrived in the band (rows) |
|---|---|---|
| 0.00 | 0.00 | -- |
| 0.37 | 0.41 | 1,641 |
| 0.63 | 0.70 | 2,513 |
| 0.87 | 0.90 | 2,667 |
| 1.24 | 1.21 | 4,627 |
| 1.74 | 1.81 | 3,137 |
| 2.23 | 2.08 | 2,058 |
| 2.73 | 3.09 | 1,415 |
| 3.44 | 3.30 | 1,565 |
| 4.45 | 4.38 | 716 |
| 5.42 | 5.52 | 361 |
| 6.78 | 6.16 | 352 |
| 8.88 | 8.65 | 139 |
| 12.95 | 12.88 | 148 |

**The cap.** The value table stops at its last row: a raw value beyond 12.9 is read as 12.9 WAR. That is what the best band really delivered (148 player-winters of 108 men with a raw value of 10 or more, who arrived). A rating is an expected value: nobody can sensibly be rated above what the best group in the record went on to do.

**A minor leaguer in a trade: one more reading (the default).** The players the game asks about were all picked out by two clubs, which no record shows. Section 6 measures what that does: the league-wide rating is too spread out for them. So `rate()` reads the league-wide chance and value once more, with five numbers fitted on all 1,784 stats-era trades at once:

    chance score' = 0.380 + 0.695 x chance score          (chance score = ln(chance / (1 - chance)))
    value' = e^(0.146 + 0.808 x ln(value))
    war6 = chance' x value', never more than 3.22 (where it would be, value' is lowered to the cap / chance')

The 3.22 is what the tenth of traded minor leaguers rated highest that way went on to deliver on average, the ones who never arrived counted as zero (178 men, those rated 2.1 or more on the day). The cap is on the rating, not on the value if he arrives: capping the value let the chance alone order the very top, and the twenty traded prospects so ordered delivered far less than rated. `rate(..., traded=False)` gives the league-wide rating without this step: for a Rule 5 pick, or anyone who is not in a trade.

**Which rule rates a player** (it depends on the date and on what is on record, nothing else):

1. A decision from 1 November 1990 on, and he has a line in one of the last three completed seasons (or this season): the model on this page.
2. Otherwise, if he is identified: the pedigree model (section 7).
3. A name that could not be identified: the average traded minor leaguer of the stats era, 0.95 WAR (chance 0.50). That a name cannot be found is itself a clue - the transaction file names every man who reached the majors - and the clue is deliberately not used.

**The inputs, exactly.** "Last season" is his most recent completed season with a line.

- *Level*: the highest level where he had real playing time last season (50 plate appearances or 15 innings).
- *Usual age at a level* (the median in the table, age on 30 June): Triple-A 25, Double-A 24, High-A 23, Single-A 22, Short-season A 21, Rookie 20, Foreign rookie (summer leagues) 18, Mexican League 27.
- *Regressed index*: his indexes against his league (100 = league average, from `prospects.py`) over the last three seasons, weighted by playing time and by 1, 0.5, 0.25 for the last, second-last and third-last season, with some league-average playing time mixed in so that a small sample cannot run away: OPS 300 plate appearances, hitters' strikeouts 100, hitters' walks 150; pitchers' runs 450 outs, strikeouts 150 outs, walks 200 outs. For example, an OPS index of 130 over 400 plate appearances and no earlier season counts as (400 x 130 + 300 x 100) / (400 + 300) = 117.
- *Draft slot fade*: 1 in the first winter after the draft, then 1/6 less each year, 0 from the 7th: where he was picked stops mattering as his record grows. Because it is one line times a fade, a better pick can never count against him.
- *Position*: only from games by position before the date, which exist from 2005. Each position line is measured against the mix of positions among hitters whose position is on record (catchers 19%, outfielders 34%; shortstops 23% of infielders, centre fielders 29% of outfielders), so it averages zero and is zero when no position is on record.

### Hitters

Start from his level:

| level last season | chance score | value score | seasons-until score | for orientation: the usual player at that level (every line at its average), league-wide and in a trade |
|---|---|---|---|---|
| Triple-A | -1.416 | -0.264 | -0.039 | 0.23 (chance 0.32); in a trade 0.41 (chance 0.46) |
| Double-A | -2.266 | -0.226 | 0.454 | 0.15 (chance 0.19); in a trade 0.34 (chance 0.35) |
| High-A | -2.919 | -0.265 | 1.012 | 0.07 (chance 0.08); in a trade 0.21 (chance 0.22) |
| Single-A | -3.035 | -0.288 | 1.281 | 0.06 (chance 0.07); in a trade 0.19 (chance 0.19) |
| Short-season A | -2.477 | -0.140 | 1.373 | 0.07 (chance 0.07); in a trade 0.22 (chance 0.19) |
| Rookie | -2.694 | -0.040 | 1.477 | 0.04 (chance 0.04); in a trade 0.16 (chance 0.14) |
| Foreign rookie (summer leagues) | -3.470 | -0.012 | 1.801 | 0.02 (chance 0.02); in a trade 0.10 (chance 0.08) |
| Mexican League | -7.080 | -0.602 | 1.821 | 0.00 (chance 0.00); in a trade 0.01 (chance 0.01) |

Then add, for each line, his value times the weight (in brackets: what one unit multiplies the odds or the value by):

| line | his value is | weight: chance | weight: value | weight: seasons until |
|---|---|---|---|---|
| age for his level | each year OLDER than the usual age at his level (younger counts negative; from 5 younger to 8 older) | -0.490 (x 0.61) | -0.307 (x 0.74) | +0.006 |
| drafted | 1 if he is in a June draft list | +0.361 (x 1.43) | +0.155 (x 1.17) | +0.000 |
| draft slot | drafted players: log(overall pick / 300) x fade (see the rules); pick 30 = -2.30, pick 300 = 0, pick 900 = +1.10 | -0.726 (x 0.48) | -0.216 (x 0.81) | +0.109 |
| drafted out of high school | 1 if so | -0.420 (x 0.66) | -0.177 (x 0.84) | +0.135 |
| experience | each professional season beyond three (1 to 10 counted) | -0.029 (x 0.97) | -0.071 (x 0.93) | -0.021 |
| split the season between levels | 1 if his last season has lines at more than one level | -0.307 (x 0.74) | -0.100 (x 0.90) | +0.060 |
| playing time | each 100 plate appearances above 300 last season (capped at 650); pitchers: each 100 outs above 300 (capped at 600) | +0.322 (x 1.38) | -0.003 (x 1.00) | -0.040 |
| OPS against his league | each 10 points of his regressed OPS index above 100 | +0.340 (x 1.40) | +0.226 (x 1.25) | -0.089 |
| strikeouts against his league | each 10 points of his regressed strikeout index above 100 | -0.190 (x 0.83) | -0.132 (x 0.88) | +0.010 |
| walks against his league | each 10 points of his regressed walk index above 100 | -0.035 (x 0.97) | +0.045 (x 1.05) | +0.016 |
| home runs | home runs per 100 plate appearances last season: 100 x HR / (PA + 100) | +0.237 (x 1.27) | +0.011 (x 1.01) | -0.042 |
| stolen bases | steals per 100 plate appearances last season: 100 x SB / (PA + 100) | +0.093 (x 1.10) | +0.039 (x 1.04) | -0.039 |
| catcher | position on record (2005 on): 1 - 0.1895 for a catcher, -0.1895 for any other hitter; else 0 | +0.952 (x 2.59) | -0.066 (x 0.94) | -0.057 |
| outfielder | position on record: 1 - 0.3406 for an outfielder, -0.3406 for any other hitter; else 0 | -0.183 (x 0.83) | +0.095 (x 1.10) | +0.069 |
| bats left-handed | 1 if so | -0.036 (x 0.96) | -0.148 (x 0.86) | -0.020 |
| switch hitter | 1 if so | +0.162 (x 1.18) | -0.093 (x 0.91) | -0.101 |
| shortstop | an infielder with a position on record: 1 - 0.2276 for a shortstop, -0.2276 otherwise; else 0 | +0.939 (x 2.56) | +0.326 (x 1.39) | -0.025 |
| centre fielder | an outfielder with a position on record: 1 - 0.2883 for a centre fielder, -0.2883 otherwise; else 0 | +0.545 (x 1.72) | +0.312 (x 1.37) | -0.131 |

### Pitchers

Start from his level:

| level last season | chance score | value score | seasons-until score | for orientation: the usual player at that level (every line at its average), league-wide and in a trade |
|---|---|---|---|---|
| Triple-A | -1.052 | -0.333 | -0.174 | 0.28 (chance 0.36); in a trade 0.46 (chance 0.49) |
| Double-A | -1.549 | -0.379 | 0.228 | 0.22 (chance 0.27); in a trade 0.41 (chance 0.42) |
| High-A | -2.061 | -0.559 | 0.706 | 0.11 (chance 0.15); in a trade 0.27 (chance 0.31) |
| Single-A | -2.061 | -0.434 | 0.892 | 0.11 (chance 0.14); in a trade 0.29 (chance 0.30) |
| Short-season A | -1.945 | -0.334 | 1.012 | 0.11 (chance 0.12); in a trade 0.28 (chance 0.27) |
| Rookie | -2.083 | -0.370 | 1.134 | 0.08 (chance 0.09); in a trade 0.23 (chance 0.23) |
| Foreign rookie (summer leagues) | -2.768 | -0.240 | 1.478 | 0.04 (chance 0.04); in a trade 0.17 (chance 0.14) |
| Mexican League | -5.120 | -0.538 | 1.291 | 0.00 (chance 0.01); in a trade 0.03 (chance 0.04) |

Then add, for each line, his value times the weight (in brackets: what one unit multiplies the odds or the value by):

| line | his value is | weight: chance | weight: value | weight: seasons until |
|---|---|---|---|---|
| age for his level | each year OLDER than the usual age at his level (younger counts negative; from 5 younger to 8 older) | -0.292 (x 0.75) | -0.166 (x 0.85) | -0.035 |
| drafted | 1 if he is in a June draft list | +0.192 (x 1.21) | -0.142 (x 0.87) | -0.025 |
| draft slot | drafted players: log(overall pick / 300) x fade (see the rules); pick 30 = -2.30, pick 300 = 0, pick 900 = +1.10 | -0.550 (x 0.58) | -0.219 (x 0.80) | +0.090 |
| drafted out of high school | 1 if so | -0.072 (x 0.93) | -0.005 (x 1.00) | +0.138 |
| experience | each professional season beyond three (1 to 10 counted) | +0.003 (x 1.00) | -0.064 (x 0.94) | -0.070 |
| split the season between levels | 1 if his last season has lines at more than one level | -0.073 (x 0.93) | +0.035 (x 1.04) | +0.021 |
| playing time | each 100 plate appearances above 300 last season (capped at 650); pitchers: each 100 outs above 300 (capped at 600) | +0.210 (x 1.23) | -0.039 (x 0.96) | -0.047 |
| runs allowed against his league | each 0.1 of his regressed runs-allowed ratio above 1 (his runs per nine over the league's) | -0.193 (x 0.82) | -0.160 (x 0.85) | +0.037 |
| strikeouts against his league | each 10 points of his regressed strikeout index above 100 | +0.365 (x 1.44) | +0.169 (x 1.18) | -0.093 |
| walks against his league | each 10 points of his regressed walk index above 100 | -0.060 (x 0.94) | -0.051 (x 0.95) | +0.024 |
| starter | the share of his games last season that he started (0 to 1) | +0.754 (x 2.12) | +0.631 (x 1.88) | -0.055 |
| throws left-handed | 1 if so | -0.009 (x 0.99) | -0.178 (x 0.84) | +0.064 |

**Reading the tables.** A hitter a year younger than usual for his level has 1.63 times the odds of arriving and is worth 1.36 times as much if he does; for a pitcher 1.34 and 1.18. Ten points of OPS index: odds x 1.40, value x 1.25. A pitcher who starts rather than relieves: odds x 2.12, value x 1.88. A first-round pick (pick 15) against a tenth-rounder (pick 300), first winter: odds x 8.8 for a hitter. A pitcher's strikeouts say more than his runs allowed (x 1.44 against x 1.21 per ten points).

**A player rated by hand: the highest-rated minor leaguer traded in an off-season (decision seasons to 2014).**

```
Daric Barton | 18 Dec 2004 (offseason before 2005) | stats era
  identity: the transaction file gives his id (exact) [MLB id 435558]. id given by the transaction file.
  age 19 (in whole years; birth date from: register) | hitter, position not on record (role from: lines) | bats L, throws R
  draft: 2003 June draft, round 1, pick 28 overall, out of a high school, aged 17
  experience: professional since 2003 (2 pro seasons behind him)
  minor-league record: 2 completed season(s) with a line on record; highest level with real playing time: Single-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  completed seasons:
    2004 (age 18)  Single-A         90 G 395 PA 313 AB  98 H 23 2B  0 3B 13 HR  69 BB  44 SO  8 HBP  3 SF  4 SB | OBP .445 SLG .511 | OPS index 170  SO 11.1% (index 55)  BB 17.5% (index 208)
    2003 (age 17)  Rookie           54 G 212 PA 170 AB  50 H 10 2B  0 3B  4 HR  37 BB  48 SO  2 HBP  3 SF  0 SB | OBP .420 SLG .424 | OPS index 141  SO 22.6% (index 113)  BB 17.5% (index 198)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

| line | his value | adds to the chance score | adds to the value score |
|---|---|---|---|
| level: Single-A | 1 | -3.035 | -0.288 |
| age for his level | -4.000 | +1.961 | +1.227 |
| drafted | 1.000 | +0.361 | +0.155 |
| draft slot | -1.976 | +1.435 | +0.426 |
| drafted out of high school | 1.000 | -0.420 | -0.177 |
| experience | -1.000 | +0.029 | +0.071 |
| split the season between levels | 0.000 | -0.000 | -0.000 |
| playing time | 0.950 | +0.306 | -0.003 |
| OPS against his league | 4.003 | +1.360 | +0.906 |
| strikeouts against his league | -2.758 | +0.525 | +0.363 |
| walks against his league | 8.142 | -0.285 | +0.368 |
| home runs | 2.626 | +0.623 | +0.029 |
| stolen bases | 0.808 | +0.075 | +0.031 |
| catcher | -0.000 | -0.000 | +0.000 |
| outfielder | -0.000 | +0.000 | -0.000 |
| bats left-handed | 1.000 | -0.036 | -0.148 |
| switch hitter | 0.000 | +0.000 | -0.000 |
| shortstop | -0.000 | -0.000 | -0.000 |
| centre fielder | -0.000 | -0.000 | -0.000 |
| **sum** |  | **2.899** | **2.962** |

- raw chance = 1 / (1 + e^-(2.899)) = 0.948; raw value = e^(2.962) = 19.33
- read through the two tables: chance 0.936, value if he arrives 12.88 WAR (his raw value is beyond the last row of the table: he gets the cap, 12.88)
- league-wide rating = 0.936 x 12.88 = 12.06 (`rate(..., traded=False)` returns 12.06)
- read as a traded player: chance score 0.380 + 0.695 x 2.686 = 2.246, chance 0.904; value e^(0.146 + 0.808 x ln 12.88) = 9.13; 0.904 x 9.13 is above the cap for traded players (3.22), so the value is 3.22 / 0.904 = 3.56
- war6 = 0.904 x 3.56 = **3.22**
- `rate()` returns war6 3.22, chance 0.904, value if he arrives 3.56, expected seasons until he arrives 2.1: the same. The usual hitter at single-a, rated the same way, is worth 0.19 (`typical_war6`).
- Of the 29 traded minor leaguers rated between 3 and more (out of fold), 76% reached the majors, 14% became regulars and 0% stars. What moves him most from the usual player at his level: performance (x 1.41); age for his level (x 1.00); draft pedigree (x 1.00).
- What followed: he reached the majors in 2007; 8.8 WAR over his first six seasons.

**And the highest-rated one traded during a season.**

```
Jeremy Reed | 27 Jun 2004 (in season 2004) | stats era
  identity: the transaction file gives his id (exact) [MLB id 430598]. id given by the transaction file.
  age 23 (in whole years; birth date from: register) | hitter, position not on record (role from: lines) | bats L, throws L
  draft: 2002 June draft, round 2, pick 59 overall, out of a four-year college, aged 21
  experience: professional since 2002 (pro season number 3)
  minor-league record: 2 completed season(s) with a line on record; highest level with real playing time: Double-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  this season to date: NOT SHOWN: the source has no game dates before 2005: his games this season cannot be told from games played after the move, so none are shown
  completed seasons:
    2003 (age 22)  all levels      131 G 555 PA 464 AB 173 H 35 2B  4 3B 11 HR  70 BB  36 SO  3 HBP  6 SF 45 SB | OBP .453 SLG .537 | OPS index 180  SO 6.5% (index 36)  BB 12.6% (index 141)
                   Double-A         66 G 281 PA 242 AB  99 H 17 2B  3 3B  7 HR  29 BB  19 SO  2 HBP  1 SF 18 SB | OBP .474 SLG .591 | OPS index 197  SO 6.8% (index 36)  BB 10.3% (index 113)
                   High-A           65 G 274 PA 222 AB  74 H 18 2B  1 3B  4 HR  41 BB  17 SO  1 HBP  5 SF 27 SB | OBP .431 SLG .477 | OPS index 161  SO 6.2% (index 35)  BB 15.0% (index 170)
    2002 (age 21)  Single-A         57 G 239 PA 210 AB  67 H 15 2B  0 3B  4 HR  11 BB  24 SO 11 HBP  4 SF 17 SB | OBP .377 SLG .448 | OPS index 137  SO 10.0% (index 52)  BB 4.6% (index 52)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

| line | his value | adds to the chance score | adds to the value score |
|---|---|---|---|
| level: Double-A | 1 | -2.266 | -0.226 |
| age for his level | -2.000 | +0.980 | +0.613 |
| drafted | 1.000 | +0.361 | +0.155 |
| draft slot | -1.355 | +0.984 | +0.292 |
| drafted out of high school | 0.000 | -0.000 | -0.000 |
| experience | -1.000 | +0.029 | +0.071 |
| split the season between levels | 1.000 | -0.307 | -0.100 |
| playing time | 2.550 | +0.822 | -0.007 |
| OPS against his league | 4.988 | +1.695 | +1.129 |
| strikeouts against his league | -5.340 | +1.016 | +0.703 |
| walks against his league | 2.062 | -0.072 | +0.093 |
| home runs | 1.679 | +0.399 | +0.019 |
| stolen bases | 6.870 | +0.641 | +0.268 |
| catcher | -0.000 | -0.000 | +0.000 |
| outfielder | -0.000 | +0.000 | -0.000 |
| bats left-handed | 1.000 | -0.036 | -0.148 |
| switch hitter | 0.000 | +0.000 | -0.000 |
| shortstop | -0.000 | -0.000 | -0.000 |
| centre fielder | -0.000 | -0.000 | -0.000 |
| **sum** |  | **4.245** | **2.862** |

- raw chance = 1 / (1 + e^-(4.245)) = 0.986; raw value = e^(2.862) = 17.50
- read through the two tables: chance 0.985, value if he arrives 12.88 WAR (his raw value is beyond the last row of the table: he gets the cap, 12.88)
- in-season move for his level on 27 June (section 5): chance score -0.173, value score -0.158; chance = 0.982, value = 10.99
- league-wide rating = 0.982 x 10.99 = 10.80 (`rate(..., traded=False)` returns 10.80)
- read as a traded player: chance score 0.380 + 0.695 x 4.021 = 3.174, chance 0.960; value e^(0.146 + 0.808 x ln 10.99) = 8.03; 0.960 x 8.03 is above the cap for traded players (3.22), so the value is 3.22 / 0.960 = 3.35
- war6 = 0.960 x 3.35 = **3.22**
- `rate()` returns war6 3.22, chance 0.960, value if he arrives 3.35, expected seasons until he arrives 0.7: the same. The usual hitter at double-a, rated the same way, is worth 0.28 (`typical_war6`).
- Of the 29 traded minor leaguers rated between 3 and more (out of fold), 76% reached the majors, 14% became regulars and 0% stars. What moves him most from the usual player at his level: performance (x 2.56); age for his level (x 1.00); draft pedigree (x 1.00).
- What followed: he reached the majors in 2004; 2.2 WAR over his first six seasons.

**Spreading the value over the seasons** (`by_year`). `war6` is spread over the decision season and the eleven after it with a table measured on the league: for players expected to arrive after about so many seasons, the share of their six-season WAR that fell in each calendar season. For a player expected in 1.0 seasons the first four shares are 4%, 9%, 15%, 20%; for one expected in 4.1 they are 0%, 0%, 2%, 4%.

**What the grade may switch off.** `neutral={"age"}`: the age line is set to zero (he is rated as if he were the usual age for his level). `neutral={"risk"}`: the chance is set to 1 (war6 becomes the value if he arrives). And `typical_war6` is the same rating with EVERY line at its usual value for his role and level (the usual player in the level tables above, on the same day, read the same way): what he would be worth with nothing special about him. The grade can put it in his place to ask how much of a deal rests on this prospect being better or worse than the usual one.

## 4. Calibration: does a rating of 1.0 mean 1.0?

All out of fold: each player rated by curves AND tables that never saw him (the rows of a block are read with tables fitted on the out-of-fold scores of the other four blocks).

**By tenth of the rating** (lowest-rated tenth first):

| tenth | rows | average rating | average war6 | average chance | reached |
|---|---|---|---|---|---|
| 1 | 13,087 | 0.003 | 0.008 | 0.8% | 1.0% |
| 2 | 13,087 | 0.008 | 0.008 | 1.8% | 1.7% |
| 3 | 13,087 | 0.017 | 0.024 | 3.1% | 3.1% |
| 4 | 13,087 | 0.031 | 0.035 | 5.1% | 4.9% |
| 5 | 13,087 | 0.054 | 0.068 | 7.9% | 8.1% |
| 6 | 13,086 | 0.091 | 0.099 | 11.5% | 11.6% |
| 7 | 13,086 | 0.152 | 0.131 | 16.2% | 16.2% |
| 8 | 13,086 | 0.265 | 0.260 | 23.4% | 22.9% |
| 9 | 13,086 | 0.523 | 0.483 | 35.0% | 34.0% |
| 10 | 13,086 | 1.947 | 1.967 | 59.2% | 59.7% |

**By band of the rating, the top especially.** "+/-" is the standard error of what the band delivered (a player counted once however many winters he is in it); "apart" is how many of those the rating is from it (plus = rated too high). The last column is the same comparison for the raw scores before the tables.

| rated in the | rows | players | average rating | delivered (average war6) | +/- | apart | average chance | reached | raw scores: rated / delivered (apart) |
|---|---|---|---|---|---|---|---|---|---|
| top 0.1% | 131 | 97 | 11.70 | 12.78 | 1.21 | -0.9 | 96% | 97% | 14.51 / 12.90 (+1.3) |
| top 1% | 1,309 | 874 | 5.78 | 5.90 | 0.34 | -0.4 | 85% | 84% | 6.29 / 5.97 (+0.9) |
| top 5% | 6,543 | 3,590 | 2.86 | 2.90 | 0.12 | -0.3 | 69% | 69% | 3.00 / 2.92 (+0.7) |
| top 10% | 13,086 | 6,385 | 1.95 | 1.97 | 0.07 | -0.3 | 59% | 60% | 2.01 / 1.96 (+0.7) |
| top 1% to 5% | 5,234 | 3,279 | 2.14 | 2.15 | 0.10 | -0.1 | 65% | 65% | 2.18 / 2.16 (+0.2) |
| top 5% to 10% | 6,543 | 4,636 | 1.03 | 1.04 | 0.06 | -0.2 | 49% | 50% | 1.03 / 1.01 (+0.3) |
| top 10% to 25% | 19,630 | 11,287 | 0.45 | 0.41 | 0.02 | +1.9 | 32% | 31% | 0.43 / 0.42 (+0.8) |
| top 25% to 50% | 32,716 | 18,652 | 0.14 | 0.14 | 0.01 | -0.1 | 15% | 15% | 0.13 / 0.15 (-1.5) |
| top 50% to 100% | 65,433 | 32,046 | 0.02 | 0.03 | 0.00 | -2.1 | 4% | 4% | 0.02 / 0.03 (-1.3) |

**Where the raw scores ran away: the value of the men who arrived.** Players who reached the majors, sorted by the value they were given:

| given a value in the | players (rows) | raw value | delivered | apart | value from the table | delivered | apart |
|---|---|---|---|---|---|---|---|
| top 0.1% | 21 | 23.87 | 16.39 | +2.7 | 13.47 | 10.24 | +1.4 |
| top 0.25% | 53 | 19.36 | 14.68 | +2.3 | 13.18 | 11.54 | +0.9 |
| top 1% | 213 | 12.96 | 11.79 | +1.2 | 11.21 | 11.80 | -0.6 |
| top 5% | 1,067 | 7.55 | 7.06 | +1.2 | 7.10 | 6.99 | +0.3 |
| top 10% | 2,134 | 5.86 | 5.54 | +1.2 | 5.60 | 5.51 | +0.3 |
| top 10% to 50% | 8,536 | 2.21 | 2.26 | -0.6 | 2.25 | 2.25 | +0.0 |
| top 50% to 100% | 10,669 | 0.85 | 0.86 | -0.2 | 0.88 | 0.88 | -0.0 |

The highest raw rating in the table is 41.4 WAR; read through the tables the highest rating is 13.7 (no value above 12.9 in the shipped table; each held-out block has its own, a little higher or lower). The top-rated 1% are rated 5.78 and delivered 5.90; the top 5% 2.86 and 2.90; the top 10% 1.95 and 1.97. The band furthest from its rating is the top 50% to 100% (-2.1 standard errors).

**Inside the top tenth**, what became of them:

| rated in the | rows | average rating | average war6 | average chance | reached | became regulars | became stars |
|---|---|---|---|---|---|---|---|
| top 0% to 0.5% | 654 | 7.39 | 7.65 | 90% | 92% | 44% | 19% |
| top 0.5% to 1% | 654 | 4.16 | 4.15 | 81% | 77% | 27% | 9% |
| top 1% to 2% | 1,309 | 2.94 | 3.02 | 75% | 74% | 21% | 6% |
| top 2% to 5% | 3,926 | 1.87 | 1.85 | 62% | 62% | 13% | 3% |
| top 5% to 10% | 6,543 | 1.03 | 1.04 | 49% | 50% | 7% | 1% |

**Discrimination.** The top-rated tenth produced 64% of all the WAR the 130,865 player-winters went on to produce; the bottom half produced 4.6%.

**By level:**

| group | rows | average rating | average war6 | war6 / rating | average chance | reached |
|---|---|---|---|---|---|---|
| Triple-A | 8,431 | 0.482 | 0.462 | 0.96 | 33.2% | 33.8% |
| Double-A | 17,975 | 0.540 | 0.542 | 1.00 | 28.5% | 28.5% |
| High-A | 20,930 | 0.356 | 0.356 | 1.00 | 19.0% | 18.8% |
| Single-A | 21,228 | 0.352 | 0.353 | 1.00 | 17.7% | 17.5% |
| Short-season A | 15,241 | 0.258 | 0.257 | 1.00 | 13.2% | 13.0% |
| Rookie | 30,602 | 0.223 | 0.222 | 0.99 | 10.5% | 10.4% |
| Foreign rookie (summer leagues) | 11,676 | 0.078 | 0.083 | 1.06 | 4.3% | 4.3% |
| Mexican League | 4,782 | 0.018 | 0.013 | 0.72 | 0.9% | 0.7% |

**By age for his level:**

| group | rows | average rating | average war6 | war6 / rating | average chance | reached |
|---|---|---|---|---|---|---|
| 3 or more years younger than usual | 9,699 | 1.260 | 1.331 | 1.06 | 37.8% | 38.4% |
| 2 younger | 15,624 | 0.664 | 0.665 | 1.00 | 28.6% | 28.9% |
| 1 younger | 24,670 | 0.352 | 0.333 | 0.95 | 20.4% | 20.1% |
| the usual age | 30,055 | 0.192 | 0.178 | 0.93 | 14.8% | 14.7% |
| 1 older | 26,084 | 0.095 | 0.093 | 0.97 | 9.6% | 9.1% |
| 2 older | 14,829 | 0.048 | 0.045 | 0.94 | 6.3% | 5.7% |
| 3 or more older | 9,860 | 0.021 | 0.036 | 1.67 | 4.0% | 5.3% |
| age not known | 44 | 0.123 | 0.000 | 0.00 | 12.9% | 0.0% |

**Hitters and pitchers; drafted and not:**

| group | rows | average rating | average war6 | war6 / rating | average chance | reached |
|---|---|---|---|---|---|---|
| hitters | 66,281 | 0.347 | 0.354 | 1.02 | 15.2% | 15.2% |
| pitchers | 64,584 | 0.270 | 0.262 | 0.97 | 17.6% | 17.4% |
| drafted in the first 60 picks | 5,915 | 1.674 | 1.786 | 1.07 | 48.7% | 49.2% |
| picks 61-300 | 23,385 | 0.523 | 0.491 | 0.94 | 27.4% | 27.3% |
| picks after 300 | 50,807 | 0.165 | 0.162 | 0.98 | 12.8% | 12.7% |
| not drafted | 50,758 | 0.196 | 0.198 | 1.01 | 11.1% | 11.0% |

**By cohort** (the five blocks of the test: players by their first winter in the table, each block rated by the model fitted on the other four):

| group | rows | average rating | average war6 | war6 / rating | average chance | reached |
|---|---|---|---|---|---|---|
| 1990-1994 | 30,955 | 0.384 | 0.286 | 0.74 | 19.8% | 18.8% |
| 1995-1999 | 23,673 | 0.363 | 0.311 | 0.86 | 19.3% | 17.0% |
| 2000-2004 | 24,075 | 0.312 | 0.355 | 1.14 | 17.2% | 17.2% |
| 2005-2009 | 36,210 | 0.232 | 0.276 | 1.19 | 13.3% | 13.7% |
| 2010-2013 | 15,952 | 0.254 | 0.351 | 1.38 | 11.2% | 15.0% |

**By winter** (the same out-of-fold ratings, grouped by the winter of the record):

| group | rows | average rating | average war6 | war6 / rating | average chance | reached |
|---|---|---|---|---|---|---|
| 1990-1994 | 21,684 | 0.418 | 0.319 | 0.76 | 19.8% | 18.4% |
| 1995-1999 | 23,005 | 0.381 | 0.302 | 0.79 | 19.9% | 18.1% |
| 2000-2004 | 23,782 | 0.336 | 0.363 | 1.08 | 18.3% | 17.6% |
| 2005-2009 | 33,547 | 0.237 | 0.273 | 1.15 | 13.5% | 13.9% |
| 2010-2013 | 28,847 | 0.232 | 0.301 | 1.30 | 12.8% | 15.1% |

**The one place it is off: the era.** The same record was worth less after the 1990s winters than after the 2010s ones: war6 / rating runs from 0.76 and 0.79 in the first two blocks to 1.30 in the last. The cause is in the majors, not in the records: more men were brought up (new big leaguers per season, for the seasons after each block's winters: 1990-1994: 184; 1995-1999: 199; 2000-2004: 200; 2005-2009: 215; 2010-2013: 227), and young players took a growing share of the playing time. **No era term is fitted, on purpose**: on the day, nobody could know which way the next fifteen years would drift, and a term fitted on later winters would bring exactly that knowledge in. The cost: a 1990s prospect is rated about 31% too high and a 2010s one about 23% too low, on average. The ranking within a winter is not affected.

**Seasons until he arrives.** Among those who reached the majors the model expected 2.20 seasons and it took 2.21 on average (0 = the very next season); the correlation between the two is 0.62.

## 5. A decision during a season

The model is fitted on records as they stand in the winter. About half the trades of minor leaguers happen during a season, and there the record is one of two kinds. Which kind depends on the date alone.

**(a) This season's games are on the record** (decisions from the 2005 season on, where the source dates every game). The games before the day become his "last season": the indexes are used as they are (measured against last year's league averages), and the playing time is scaled up to a full season's pace by the share of his level's season already played. Then the rating is moved, because a man still in the minors that day may come up *this* season - which a winter rating never sees.

**(b) The record stops at last season** (decisions during a season before 2005: season totals carry no dates, so the data layer shows none of the season in progress). He is rated on last winter's record, and the rating is moved the other way: the men rated like him last winter who have since come up are no longer among those he stands for.

Both moves are measured league-wide, never on the traded players: for (a), everyone with a line that season who had not come up before the day; for (b), last winter's rows without the men who came up before the day. One number per level group and measured day, for the chance and for the value; `rate()` interpolates between the days. Below the Double-A line the moves are nearly zero.

**(a) this season's games on the record**: odds of arriving / value if he arrives are multiplied by; and the group's average rating before -> after the move (what followed in brackets):

| day | Triple-A: odds / value | Triple-A: rating | Double-A: odds / value | Double-A: rating | High-A: odds / value | High-A: rating |
|---|---|---|---|---|---|---|
| 1 April | x 2.32 / x 1.23 | 0.69 -> 1.03 (1.03) | x 1.15 / x 1.04 | 0.57 -> 0.63 (0.64) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 May | x 2.02 / x 1.19 | 0.68 -> 0.96 (0.96) | x 1.14 / x 1.04 | 0.57 -> 0.62 (0.63) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 June | x 1.79 / x 1.15 | 0.66 -> 0.86 (0.86) | x 1.12 / x 1.03 | 0.57 -> 0.61 (0.62) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 July | x 1.59 / x 1.11 | 0.63 -> 0.78 (0.78) | x 1.11 / x 1.02 | 0.57 -> 0.60 (0.61) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 August | x 1.41 / x 1.07 | 0.60 -> 0.70 (0.70) | x 1.09 / x 1.01 | 0.56 -> 0.58 (0.59) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 September | x 1.27 / x 1.04 | 0.55 -> 0.61 (0.61) | x 1.07 / x 0.99 | 0.55 -> 0.56 (0.56) | x 1.01 / x 1.00 | 0.35 -> 0.35 (0.36) |

**(b) the record stops at last season**: odds of arriving / value if he arrives are multiplied by; and the group's average rating before -> after the move (what followed in brackets):

| day | Triple-A: odds / value | Triple-A: rating | Double-A: odds / value | Double-A: rating | High-A: odds / value | High-A: rating |
|---|---|---|---|---|---|---|
| 1 April | x 1.02 / x 0.99 | 0.47 -> 0.47 (0.46) | x 1.01 / x 1.01 | 0.53 -> 0.54 (0.54) | x 1.00 / x 1.00 | 0.35 -> 0.35 (0.36) |
| 1 May | x 0.87 / x 0.87 | 0.42 -> 0.35 (0.34) | x 0.95 / x 0.95 | 0.51 -> 0.47 (0.47) | x 0.99 / x 1.00 | 0.34 -> 0.34 (0.35) |
| 1 June | x 0.77 / x 0.81 | 0.40 -> 0.29 (0.28) | x 0.89 / x 0.90 | 0.49 -> 0.42 (0.42) | x 0.98 / x 0.99 | 0.34 -> 0.33 (0.34) |
| 1 July | x 0.67 / x 0.79 | 0.37 -> 0.25 (0.24) | x 0.84 / x 0.85 | 0.47 -> 0.37 (0.37) | x 0.96 / x 0.97 | 0.34 -> 0.32 (0.33) |
| 1 August | x 0.59 / x 0.74 | 0.36 -> 0.21 (0.20) | x 0.78 / x 0.82 | 0.45 -> 0.34 (0.34) | x 0.95 / x 0.95 | 0.33 -> 0.31 (0.31) |
| 1 September | x 0.53 / x 0.67 | 0.34 -> 0.17 (0.16) | x 0.73 / x 0.79 | 0.44 -> 0.30 (0.30) | x 0.93 / x 0.92 | 0.33 -> 0.29 (0.29) |

**The pace.** The share of a season already played uses three fixed windows: full-season leagues 6/4 to 4/9, short-season and Rookie leagues 19/6 to 3/9, the summer leagues 2/6 to 25/8 (day/month). The dated games of the traded players (the typical first and last regular-season game of a level, 2005-2019) say: Triple-A 6 Apr to 4 Sep; Double-A 6 Apr to 4 Sep; High-A 6 Apr to 4 Sep; Single-A 6 Apr to 4 Sep; Short-season A 19 Jun to 5 Sep; Rookie 19 Jun to 28 Aug; Foreign rookie 2 Jun to 25 Aug. And for the 716 traded players with a to-date line of 30 plate appearances or outs, the playing time scaled up to a full season came to a median of 1.01 times what they really ended that minor-league season with (middle half 0.97 to 1.07; above 1 is expected, because many of them were hurt, promoted to the majors or sat out after the trade).

## 6. Does it hold on the players it will be used on?

**Who they are.** `prospects.universe()`: 4,094 minor leaguers in trades and Rule 5 picks, 1969-2020. Each is rated on his day by `rate()`, **out of fold**: by a model fitted without the block of seasons his record belongs to and without any row of his own.

|  | players | identified | rated by the stats model | by the pedigree model | not identified (average) | had already played in the majors |
|---|---|---|---|---|---|---|
| trade, stats era | 2,559 | 2,549 | 2,532 | 17 | 10 | 0 |
| trade, pedigree era | 888 | 879 | 0 | 879 | 9 | 4 |
| rule 5, stats era | 443 | 443 | 442 | 1 | 0 | 66 |
| rule 5, pedigree era | 204 | 204 | 0 | 204 | 0 | 90 |

*What followed* is looked up by the big-league id the transaction file gives. For 73 players the file gives none although the register links the identified man to a big-league career (70 of them debuted in 2021 or later, after the file was compiled; 2 are in the decision seasons used below). Their careers are counted here; the old flat value counted them as never arriving.

The comparisons use decisions for seasons up to 2014 (later ones have not finished: section 1), and leave out the Rule 5 picks who had already played in the majors (they are not minor leaguers in the sense the model was fitted on).

### 6a. Calibration on traded minor leaguers (stats era, decision seasons to 2014)

| players | n | average rating | average war6 | war6 / rating | average chance | reached | value if he arrives (those who did) | their war6 | correlation |
|---|---|---|---|---|---|---|---|---|---|
| **every stats-era trade** | 1,799 | 0.86 | 0.95 | 1.11 | 41% | 50% | 1.91 | 1.89 | 0.26 |
| rated by: stats | 1,784 | 0.86 | 0.95 | 1.11 | 41% | 51% | 1.91 | 1.88 | 0.26 |
| rated by: pedigree | 6 | 1.05 | 2.02 | 1.93 | 27% | 67% | 3.33 | 3.04 | -0.27 |
| rated by: unknown | 9 | 0.95 | 0.00 | 0.00 | 50% | 0% | -- | -- | -- |
| off-season | 829 | 0.91 | 1.08 | 1.18 | 42% | 51% | 1.96 | 2.11 | 0.29 |
| in season, this season's games on record | 386 | 0.88 | 0.93 | 1.06 | 43% | 52% | 1.92 | 1.79 | 0.21 |
| in season, record through last season | 584 | 0.78 | 0.79 | 1.01 | 36% | 49% | 1.84 | 1.62 | 0.24 |
| off-season: October to December | 451 | 1.01 | 1.27 | 1.26 | 45% | 54% | 2.06 | 2.36 | 0.32 |
| off-season: January to opening day | 378 | 0.79 | 0.84 | 1.06 | 39% | 47% | 1.83 | 1.78 | 0.21 |
| in season: opening day to June | 245 | 0.67 | 0.70 | 1.05 | 34% | 40% | 1.87 | 1.78 | 0.26 |
| in season: July | 536 | 1.00 | 1.10 | 1.11 | 45% | 60% | 1.97 | 1.83 | 0.22 |
| in season: August, September | 189 | 0.49 | 0.29 | 0.59 | 29% | 34% | 1.41 | 0.85 | -0.06 |
| hitters | 710 | 1.08 | 1.18 | 1.09 | 42% | 50% | 2.44 | 2.38 | 0.27 |
| pitchers | 1,074 | 0.71 | 0.80 | 1.12 | 39% | 51% | 1.57 | 1.56 | 0.24 |

**By decision season**, beside the same ratio for every minor leaguer of those winters (section 4), to separate the era drift from anything special about traded players:

| decision seasons | trades | average rating | average war6 | war6 / rating: traded | war6 / rating: every minor leaguer | traded relative to the league |
|---|---|---|---|---|---|---|
| 1991-1995 | 286 | 0.80 | 0.51 | 0.64 | 0.74 | 0.86 |
| 1996-2000 | 407 | 0.79 | 0.70 | 0.88 | 0.86 | 1.03 |
| 2001-2005 | 401 | 0.84 | 1.15 | 1.38 | 1.14 | 1.21 |
| 2006-2010 | 394 | 0.96 | 1.14 | 1.19 | 1.19 | 1.00 |
| 2011-2014 | 311 | 0.91 | 1.18 | 1.30 | 1.38 | 0.94 |

**By tenth of the rating** (traded players rated by the stats model, lowest tenth first):

| tenth | n | average rating | average war6 | average chance | reached |
|---|---|---|---|---|---|
| 1 | 179 | 0.03 | 0.06 | 7% | 20% |
| 2 | 178 | 0.10 | 0.22 | 15% | 30% |
| 3 | 178 | 0.18 | 0.26 | 22% | 40% |
| 4 | 179 | 0.28 | 0.42 | 29% | 45% |
| 5 | 178 | 0.39 | 0.71 | 36% | 48% |
| 6 | 178 | 0.55 | 0.69 | 43% | 54% |
| 7 | 179 | 0.77 | 0.87 | 49% | 56% |
| 8 | 178 | 1.08 | 1.26 | 58% | 62% |
| 9 | 178 | 1.65 | 1.88 | 66% | 72% |
| 10 | 179 | 3.55 | 3.16 | 80% | 78% |

### 6b. Do traded prospects run above or below the league-wide rating?

**On average, neither.** The 1,799 traded minor leaguers were rated 0.859 WAR on average and delivered 0.951: a ratio of 1.11, give or take 0.09 (one standard error). So **a single "traded" adjustment is not justified: it would multiply by one.** (The flat value was right on average too: 0.95. What it could not do is tell one prospect from another.)

**But the two halves of the rating are each off, in opposite directions, and the ratings are too spread out.** Traded players reached the majors 50% of the time against an average chance of 41%, and those who arrived were worth 1.89 against 1.91 expected. The table by tenth shows where: the lowest-rated traded players reach the majors two to three times as often as their records say (a club asked for them by name, which the record cannot see - though mostly for short careers), and the highest-rated tenth delivers about 11% less than rated (a club was willing to let them go).

That pattern can be written as two numbers for the chance and two for the value (chance: score' = a + b x score; value: log value' = c + d x log value; b and d below 1 pull the ratings together). Tested the same way as everything else - fitted on four blocks of seasons, applied to the fifth:

| rating of the traded players | average rating | reach: log loss | squared error (total) | proportional loss | correlation with war6 |
|---|---|---|---|---|---|
| the league-wide rating as it is | 0.858 | 0.6514 | 18248 | 0.6483 | 0.258 |
| one level shift for traded players (chance and value each moved by one number) | 0.996 | 0.6252 | 18406 | 0.6463 | 0.249 |
| the two-number reading: level and spread, with its cap (`rate(..., traded=True)`) | 0.922 | 0.6163 | 18079 | 0.6461 | 0.260 |
| the flat value, 0.95 for everyone | 0.947 | -- | 19374 | 0.9989 | 0 |

| block held out | trades in it | chance: a | chance: b | value: c | value: d |
|---|---|---|---|---|---|
| 1991-1995 | 284 | 0.37 | 0.73 | 0.18 | 0.86 |
| 1996-2000 | 400 | 0.43 | 0.71 | 0.13 | 0.87 |
| 2001-2005 | 396 | 0.43 | 0.74 | 0.13 | 0.71 |
| 2006-2010 | 393 | 0.33 | 0.65 | 0.13 | 0.82 |
| 2011-2014 | 311 | 0.34 | 0.65 | 0.16 | 0.75 |
| **all trades (in constants.json)** | 1,784 | 0.38 | 0.69 | 0.15 | 0.81 |

The same traded players, by tenth of the rating read that way (each block read with numbers fitted on the others):

| tenth | average rating read as traded | average war6 | average chance | reached |
|---|---|---|---|---|
| 1 | 0.12 | 0.05 | 18% | 19% |
| 2 | 0.26 | 0.23 | 30% | 31% |
| 3 | 0.38 | 0.37 | 38% | 40% |
| 4 | 0.49 | 0.39 | 44% | 48% |
| 5 | 0.61 | 0.66 | 48% | 46% |
| 6 | 0.77 | 0.56 | 54% | 54% |
| 7 | 0.97 | 1.08 | 58% | 58% |
| 8 | 1.23 | 1.31 | 64% | 62% |
| 9 | 1.68 | 1.88 | 70% | 69% |
| 10 | 2.70 | 2.98 | 79% | 79% |

**The decision.**

1. *One level shift for traded players: no.* The level is already right, and moving the chance up alone makes the total worse.
2. *The two-number reading: the evidence supports it.* The four numbers are stable from block to block, the chance becomes right across the range (log loss 0.651 to 0.616) and the squared error falls by 0.9% (the correlation barely moves: the order is the league-wide rating's; what changes is the level and the spread). It is the one thing in this work fitted on the traded players themselves (four numbers and a cap from 1,784 trades, so no single trade moves it: section 8), and every check above and below rates a trade with numbers fitted WITHOUT its block of seasons. `rate(state, consts)` applies it by default (`traded=True`); `rate(..., traded=False)` is the league-wide rating, for Rule 5 picks (6d) and anyone not in a trade.
3. *The cap.* Read that way, no traded minor leaguer's war6 is above 3.22 WAR: what the tenth of traded players rated highest really delivered on average (out of fold, each block's cap is fitted on the others), so nobody is rated above what the best band of them produced.

**By band of the rating, the top especially, on the traded players** (out of fold; bands of traded players, top 0.1% first; "+/-" is the standard error of what the band delivered, pooled with the next band where it holds fewer than a hundred trades; "off by" is in those standard errors).

The league-wide rating, as it is:

| band | trades | rated | delivered | +/- | off by | chance | reached |
|---|---|---|---|---|---|---|---|
| top 0.1% | 2 | 11.66 | 5.49 | 4.24 | +1.4 | 96% | 100% |
| top 1% | 18 | 7.14 | 3.68 | 1.41 | +2.4 | 92% | 94% |
| top 5% | 89 | 4.55 | 3.47 | 0.64 | +1.7 | 84% | 82% |
| top 10% | 178 | 3.56 | 3.18 | 0.45 | +0.8 | 80% | 78% |
| top 1% to 5% | 71 | 3.90 | 3.42 | 0.71 | +0.7 | 82% | 79% |
| top 5% to 10% | 89 | 2.56 | 2.88 | 0.64 | -0.5 | 77% | 73% |
| top 10% to 25% | 268 | 1.49 | 1.83 | 0.29 | -1.2 | 64% | 69% |
| top 25% to 50% | 446 | 0.72 | 0.78 | 0.13 | -0.4 | 48% | 57% |
| top 50% to 100% | 892 | 0.20 | 0.33 | 0.05 | -2.6 | 22% | 37% |

Read as traded (what `rate()` returns for a trade):

| band | trades | rated | delivered | +/- | off by | chance | reached |
|---|---|---|---|---|---|---|---|
| top 0.1% | 2 | 3.64 | 7.53 | 4.14 | -0.9 | 91% | 100% |
| top 1% | 18 | 3.54 | 2.86 | 1.38 | +0.5 | 88% | 94% |
| top 5% | 89 | 3.06 | 3.03 | 0.62 | +0.1 | 83% | 79% |
| top 10% | 178 | 2.70 | 3.00 | 0.44 | -0.7 | 79% | 79% |
| top 1% to 5% | 71 | 2.93 | 3.07 | 0.69 | -0.2 | 81% | 75% |
| top 5% to 10% | 89 | 2.35 | 2.96 | 0.62 | -1.0 | 76% | 80% |
| top 10% to 25% | 268 | 1.56 | 1.94 | 0.29 | -1.3 | 69% | 69% |
| top 25% to 50% | 446 | 0.93 | 0.77 | 0.13 | +1.2 | 58% | 56% |
| top 50% to 100% | 892 | 0.37 | 0.34 | 0.05 | +0.6 | 36% | 37% |

The league-wide rating is off by up to 2.6 standard errors in some band; read as traded, by at most 1.3. The top 1% of traded players (18 trades) are still rated 3.54 against 2.86 delivered: on so few trades that is within the noise, but it leans high, and the grade should not lean on the precise size of a top prospect's number.

### 6c. Against the flat value (0.95 for every minor leaguer)

- The flat value has no way to separate players; the rating's correlation with what followed is 0.26 on traded players (it is 0.39 on all minor leaguers: traded players are a narrower, picked group).
- The tenth of traded players the rating liked best produced 33% of all the WAR traded minor leaguers went on to produce, the top quarter 62%, the top half 83%. Under the flat value those figures are 10%, 25% and 50% by construction.
- Average rating on the day of those who went on to be stars (15+ WAR): 2.17; regulars (6+): 2.10; all who reached the majors: 1.16; those who never did: 0.54.
- Who arrives: AUC 0.72 (the flat value: 0.50).
- Squared error against the flat value: 5.8% lower as rated, 6.7% lower read as traded. The gain in squared error is small because most of it is the luck of who becomes a star, which no rating sees; the gain is in the ordering.

### 6d. Rule 5 picks

The Rule 5 file lists only picks who have a big-league id, so every pick in it reached the majors (a Rule 5 pick has to be kept on the big-league roster or offered back). The chance is therefore not testable on them; what can be tested is the value if he arrives.

| players | n | average rating | average war6 | war6 / rating | average chance | reached | value if he arrives (those who did) | their war6 | correlation |
|---|---|---|---|---|---|---|---|---|---|
| stats era, no big-league game yet | 267 | 0.63 | 1.16 | 1.84 | 39% | 100% | 1.29 | 1.16 | 0.05 |
| stats era, had already played in the majors | 51 | 0.24 | 0.99 | 4.09 | 27% | 71% | 0.63 | 1.40 | 0.20 |
| pedigree era, no big-league game yet | 114 | 0.36 | 1.84 | 5.13 | 17% | 100% | 1.91 | 1.84 | -0.00 |
| pedigree era, had already played in the majors | 90 | 0.12 | 0.61 | 5.12 | 12% | 82% | 0.91 | 0.74 | 0.05 |

For the stats-era picks with no big-league game yet, the model's value-if-he-arrives averages 1.29 against 1.16 delivered, and it barely tells them apart (correlation 0.06): Rule 5 picks are a narrow group, chosen because they are close to ready and unprotected. When the grade is wired, a Rule 5 pick should be valued with `neutral={"risk"}` or with the Rule 5 fit the market already has; `war6` as it stands (chance included) is too low for them by construction. Picks who had already played in the majors are outside what the model was fitted on and should be valued by the big-league projection.

## 7. Decisions before the stats era: the pedigree model

No minor-league season lines exist before 1988, so a decision before 1 November 1990 can be rated only from who the player was: his age, how long he had been a professional, and where he was drafted. The same model is the fallback for a stats-era player with no line in the last three seasons. (The lead has taken pre-1990 trades with a minor leaguer out of the question pool; it matters for the Rule 5 picks before that date.)

**Its table.** Every professional in the Chadwick register in each season 1969-1989 who had not yet played in the majors: 97,540 rows, 32,415 players; 12.0% reached the majors, average war6 0.284.

| line | his value is | weight: chance | weight: value | weight: seasons until |
|---|---|---|---|---|
| starting score | every player | -2.365 (x 0.09) | +0.775 (x 2.17) | +0.539 |
| age, up to 22 | each year of age up to 22, counted from 22 (a 19-year-old: -3) | -0.207 (x 0.81) | -0.050 (x 0.95) | -0.125 |
| age, beyond 22 | each year of age beyond 22 (a 26-year-old: +4; to 34) | -0.464 (x 0.63) | -0.197 (x 0.82) | -0.065 |
| experience | each professional season beyond three (1 to 10 counted) | +0.280 (x 1.32) | -0.073 (x 0.93) | -0.155 |
| drafted | 1 if he is in a June draft list | +1.251 (x 3.49) | -0.109 (x 0.90) | -0.059 |
| draft slot | drafted players: log(overall pick / 300) x fade (see the rules); pick 30 = -2.30, pick 300 = 0, pick 900 = +1.10 | -0.748 (x 0.47) | -0.154 (x 0.86) | +0.141 |
| drafted out of high school | 1 if so | -0.829 (x 0.44) | +0.128 (x 1.14) | -0.012 |

Same arithmetic as section 3 (chance = 1 / (1 + e^-score), value = e^score). When his age is not on record the usual age for his experience is used: 1 season 21, 10 seasons 28, 11 seasons 29, 12 seasons 33, 2 seasons 21, 3 seasons 22 ...

**How much weaker it is.** Out of fold, by blocks of seasons, the same test as section 2:

| model, and the players it is tested on | reach: AUC | correlation with war6 | value held by top-rated tenth |
|---|---|---|---|
| pedigree model, 1969-1989 professionals | 0.739 | 0.192 | 38% |
| the same three kinds of fact, fitted and tested on the 1990-2013 minor leaguers | 0.688 | 0.251 | 40% |
| the stats model, 1990-2013 minor leaguers | 0.842 | 0.392 | 64% |

Plainly: the pedigree model's top-rated tenth holds 38% of the value where the stats model's holds 64%, and its correlation with what followed is 0.19 against 0.39. It knows a first-round pick from a 30th-rounder and a 20-year-old from a 27-year-old; it cannot know who is hitting.

**A trap in its table, and how it is avoided.** The register carries an MLB id mostly for men who reached the majors or were drafted, and the draft lists can only be searched by that id. So "is he in a draft list" is partly an echo of the outcome:

| draft status on the record | rows | share with an MLB id | reached the majors |
|---|---|---|---|
| drafted | 40,847 | 100% | 19.5% |
| not drafted | 972 | 100% | 11.0% |
| not in the June lists | 7,629 | 100% | 48.1% |
| unknown | 48,092 | 0% | 0.0% |

The model therefore uses only "drafted, at pick N" against everyone else: it never separates "not in the June lists" from "unknown", and it does not use hitter / pitcher (known only for men with an id).

**On the players it is used on** (out of fold):

| players | n | average rating | average war6 | war6 / rating | average chance | reached | value if he arrives (those who did) | their war6 | correlation |
|---|---|---|---|---|---|---|---|---|---|
| pedigree-era trades (out of the question pool) | 884 | 0.44 | 1.04 | 2.36 | 19% | 46% | 1.99 | 2.26 | 0.11 |
| pedigree-era Rule 5 picks, no big-league game yet | 114 | 0.36 | 1.84 | 5.13 | 17% | 100% | 1.91 | 1.84 | -0.00 |
| stats-era trades with no line (fallback) | 6 | 1.05 | 2.02 | 1.93 | 27% | 67% | 3.33 | 3.04 | -0.27 |

Traded minor leaguers of the pedigree era delivered 2.4 times their pedigree rating. The reason is the same as in 6b and much stronger here: the register is full of men who never got out of the low minors, a traded player was picked out by a club, and with no lines the model cannot see why. The traded reading carries the correction for this model too (chance: a 0.23, b 0.22; value: c 0.11, d 1.02; from 881 trades): with b that small it says a traded player of that era was close to a coin toss whatever his pedigree. If pre-1990 trades ever come back into the pool, their minor leaguers should be read that way. For the Rule 5 picks the value-if-he-arrives is about right on average, as in the stats era.

## 8. How little any one player moves the fit

The model is fitted on 130,865 rows of 42,592 players, none of them chosen because he was traded. To see how much any one career can pull it, the model was refitted with one player's rows removed, for each of the 12 players who pull hardest (the largest totals of war6 over their rows), and every rating in the table of 0.1 or more was compared before and after.

| player removed | his rows | largest change in ANY player's rating | typical change (median) | change in the average rating |
|---|---|---|---|---|
| Matt Holliday | 6 | 5.2% | 0.00% | -0.34% |
| Joey Votto | 5 | 7.8% | 0.00% | -0.32% |
| Melvin Mora | 7 | 12.4% | 0.00% | -0.33% |
| Andrew McCutchen | 4 | 7.8% | 0.00% | -0.19% |
| Mookie Betts | 3 | 6.2% | 0.00% | -0.29% |
| Josh Hamilton | 5 | 8.7% | 0.00% | -0.26% |
| Nolan Arenado | 4 | 7.0% | 0.00% | -0.26% |
| Roy Oswalt | 4 | 10.4% | 0.07% | -0.29% |
| Bobby Abreu | 5 | 8.0% | 0.00% | -0.26% |
| Tommy Pham | 8 | 12.9% | 0.00% | -0.31% |
| Grady Sizemore | 4 | 4.9% | 0.00% | -0.22% |
| Ender Inciarte | 6 | 9.6% | 0.00% | -0.26% |

The worst case moves one rating somewhere by 12.9%; the typical rating does not move in the second decimal of a percent. A traded player's own career cannot grade his trade through the fit. (Section 6 goes further and rates every traded player with a model that never saw him.)

## 9. Limits

1. **No era term.** A 1990-1994 prospect is rated about 31% too high and a 2010-2013 one about 23% too low on average (section 4). Deliberate; the ranking within a season is unaffected.
2. **The very top rests on few players.** Out of fold the top-rated tenth is rated 1.95 and delivered 1.97, and the top 1% 5.78 against 5.90 (section 4); but the value table is fitted on a few hundred men at its top, each held-out block has its own top row, and on traded players the top 1% is eighteen trades (section 6b).
3. **Traded players are more alike than their ratings** (section 6b). `rate(..., traded=True)` (the default) reads the rating the way traded players turned out; `traded=False` is the league-wide rating (Rule 5 picks).
4. **Indexes are against his league, not his park** (the data layer's limit): a hitter in a hitters' park at altitude is over-rated, and the model cannot know.
5. **Position is known only from 2005.** Before that a shortstop and a first baseman with the same line get the same rating.
6. **A decision during a season before 2005 sees nothing of that season** (the data layer shows no undated line). The rating then rests on last winter's record and the move in section 5(b), which is large for Triple-A players (odds x 0.59, value x 0.74 on 1 August). If the owner switches `prospects.UNDATED_TODATE` on, those records become kind (a) and need no change here.
7. **The in-season moves are measured on stand-ins.** For (a) the stand-in is rated on his whole season's line, the real record holds only the part before the day; the playing-time pace uses three fixed calendar windows.
8. **A line two or three seasons old is read as if it were last season's** (30 of the 2,532 stats-era traded players rated by the stats model): the player is simply a year or two older for that level. The league table has no such rows to learn from (everyone in it played that season).
9. **The pedigree model is weak** (section 7), and its table partly echoes the outcome through who has an MLB id; it is kept to the facts that do not.
10. **Rule 5 picks**: the file holds only picks who reached the majors, so the chance cannot be tested on them, and 156 of 647 had already played in the majors (outside what the model was fitted on).
11. **Unidentified players** (10 in the stats era) get the average traded minor leaguer.
12. **Small levels.** The Mexican League (not a farm system) and the summer leagues (in the source only from 2005-06) have few rows; their starting scores are the least certain numbers in the model.
13. **Short seasons are counted at their full-season rate** (1994, 1995, 2020), unlike the flat value's raw sum.
14. **The transaction file's big-league ids stop around 2021**: 73 traded minor leaguers who debuted later (or whom the file missed) are careers the register links but the file does not. This report counts them; anything that reads outcomes from the file's id alone will call them busts.
15. **war6 is the first six big-league seasons and nothing else**: what the club pays, service time and the value of a win are the grade's business.

## 10. Face validity

### 10a. The twenty highest-rated prospects on the morning after five seasons

Every minor leaguer with a line that season who had not played in the majors, rated out of fold (by a model fitted without that block of seasons). "What followed" is his first six big-league seasons.

**After the 1992 season** (3,947 minor leaguers rated):

|  | player | age that season | level |  | rating | chance | what followed |
|---|---|---|---|---|---|---|---|
| 1 | Chipper Jones | 20 | Double-A | H | 13.1 | 100% | debut 1993; 27.3 WAR |
| 2 | Dmitri Young | 18 | Single-A | H | 13.0 | 99% | debut 1996; 5.6 WAR |
| 3 | Johnny Damon | 18 | Rookie | H | 12.6 | 96% | debut 1995; 17.5 WAR |
| 4 | Cliff Floyd | 19 | Single-A | H | 11.7 | 98% | debut 1993; 2.0 WAR |
| 5 | Mike Lieberthal | 20 | Triple-A | H | 10.5 | 98% | debut 1994; 5.6 WAR |
| 6 | Tyler Green | 22 | Double-A | P | 9.5 | 96% | debut 1993; -0.5 WAR |
| 7 | Dave McCarty | 22 | Double-A | H | 9.5 | 98% | debut 1993; -2.1 WAR |
| 8 | Marc Newfield | 19 | Double-A | H | 9.0 | 93% | debut 1993; -1.7 WAR |
| 9 | Dan Cholowsky | 21 | Single-A | H | 7.6 | 84% | never reached the majors |
| 10 | Edgardo Alfonzo | 18 | Short-season A | H | 7.6 | 80% | debut 1995; 23.1 WAR |
| 11 | Quilvio Veras | 21 | Single-A | H | 7.2 | 85% | debut 1995; 12.3 WAR |
| 12 | Mark Smith | 22 | Double-A | H | 7.2 | 96% | debut 1994; 0.3 WAR |
| 13 | Shanetone Livsey | 18 | Rookie | H | 6.7 | 68% | never reached the majors |
| 14 | Allen Watson | 21 | Double-A | P | 6.4 | 94% | debut 1993; 1.7 WAR |
| 15 | Bobby Jones | 22 | Double-A | P | 6.4 | 95% | debut 1993; 9.7 WAR |
| 16 | Rick Huisman | 23 | Triple-A | P | 6.2 | 96% | debut 1995; 0.3 WAR |
| 17 | Rondell White | 20 | Double-A | H | 6.2 | 84% | debut 1993; 15.0 WAR |
| 18 | Brent Gates | 22 | High-A | H | 6.1 | 90% | debut 1993; 5.3 WAR |
| 19 | Shannon Stewart | 18 | Rookie | H | 6.1 | 77% | debut 1995; 10.6 WAR |
| 20 | Chad Mottola | 20 | Rookie | H | 5.9 | 88% | debut 1996; -0.9 WAR |

**After the 1997 season** (4,452 minor leaguers rated):

|  | player | age that season | level |  | rating | chance | what followed |
|---|---|---|---|---|---|---|---|
| 1 | Travis Lee | 22 | Triple-A | H | 13.7 | 100% | debut 1998; 6.7 WAR |
| 2 | Vernon Wells | 18 | Short-season A | H | 13.5 | 99% | debut 1999; 10.9 WAR |
| 3 | Adrian Beltré | 18 | High-A | H | 13.4 | 97% | debut 1998; 13.8 WAR |
| 4 | Aramis Ramirez | 19 | High-A | H | 10.2 | 91% | debut 1998; 1.9 WAR |
| 5 | Nick Johnson | 18 | Single-A | H | 9.1 | 88% | debut 2001; 12.0 WAR |
| 6 | Brent Butler | 19 | Single-A | H | 8.7 | 91% | debut 2001; -0.3 WAR |
| 7 | Chad Hermansen | 19 | Double-A | H | 8.7 | 98% | debut 1999; -3.6 WAR |
| 8 | Kris Benson | 22 | Double-A | P | 8.2 | 98% | debut 1999; 11.6 WAR |
| 9 | John Patterson | 19 | Single-A | P | 7.5 | 94% | debut 2002; 5.0 WAR |
| 10 | Brent Abernathy | 19 | Single-A | H | 7.2 | 85% | debut 2001; 0.0 WAR |
| 11 | Nathan Haynes | 17 | Short-season A | H | 6.7 | 78% | debut 2007; -0.7 WAR |
| 12 | Kerry Wood | 20 | Triple-A | P | 6.6 | 99% | debut 1998; 23.0 WAR |
| 13 | Lance Berkman | 21 | High-A | H | 6.6 | 92% | debut 1999; 24.7 WAR |
| 14 | A.J. Hinch | 23 | Triple-A | H | 6.5 | 98% | debut 1998; 0.0 WAR |
| 15 | Scott Elarton | 21 | Triple-A | P | 5.7 | 96% | debut 1998; 3.3 WAR |
| 16 | Dee Brown | 19 | Short-season A | H | 5.5 | 93% | debut 1998; -2.3 WAR |
| 17 | Ruben Mateo | 19 | High-A | H | 5.5 | 83% | debut 1999; -0.0 WAR |
| 18 | Jeremy Giambi | 22 | Double-A | H | 5.4 | 85% | debut 1998; 3.4 WAR |
| 19 | Asdrubal Oropeza | 16 | Rookie | H | 5.3 | 51% | never reached the majors |
| 20 | Eric Milton | 21 | Double-A | P | 5.2 | 96% | debut 1998; 15.0 WAR |

**After the 2002 season** (4,755 minor leaguers rated):

|  | player | age that season | level |  | rating | chance | what followed |
|---|---|---|---|---|---|---|---|
| 1 | Mark Teixeira | 22 | Double-A | H | 12.8 | 98% | debut 2003; 31.3 WAR |
| 2 | Joe Mauer | 19 | Single-A | H | 12.8 | 98% | debut 2004; 27.3 WAR |
| 3 | Prince Fielder | 18 | Single-A | H | 12.6 | 96% | debut 2005; 12.3 WAR |
| 4 | James Loney | 18 | High-A | H | 12.5 | 96% | debut 2006; 9.5 WAR |
| 5 | Casey Kotchman | 19 | Single-A | H | 11.4 | 93% | debut 2004; 6.2 WAR |
| 6 | Jesse Foppert | 21 | Triple-A | P | 9.1 | 98% | debut 2003; -0.5 WAR |
| 7 | Brendan Harris | 21 | Double-A | H | 8.9 | 95% | debut 2004; 1.1 WAR |
| 8 | Rocco Baldelli | 20 | Triple-A | H | 7.8 | 99% | debut 2003; 10.2 WAR |
| 9 | Scott Hairston | 22 | High-A | H | 7.6 | 91% | debut 2004; 4.7 WAR |
| 10 | Adrián González | 20 | Double-A | H | 6.8 | 98% | debut 2004; 15.3 WAR |
| 11 | Russ Adams | 21 | High-A | H | 6.5 | 84% | debut 2004; -0.0 WAR |
| 12 | Jose Lopez | 18 | High-A | H | 6.5 | 92% | debut 2004; 9.5 WAR |
| 13 | Hanley Ramirez | 18 | Short-season A | H | 6.3 | 79% | debut 2005; 26.1 WAR |
| 14 | Scott Kazmir | 18 | Short-season A | P | 5.7 | 94% | debut 2004; 17.8 WAR |
| 15 | José Reyes | 19 | Double-A | H | 5.4 | 95% | debut 2003; 20.2 WAR |
| 16 | Shaun Boyd | 20 | Single-A | H | 5.4 | 93% | never reached the majors |
| 17 | Jason Pridie | 18 | Rookie | H | 5.2 | 86% | debut 2008; 0.3 WAR |
| 18 | Christopher Gruler | 18 | Single-A | P | 5.1 | 91% | never reached the majors |
| 19 | Ben Francisco | 20 | Short-season A | H | 5.1 | 76% | debut 2007; 2.9 WAR |
| 20 | Josh Karp | 22 | Double-A | P | 4.9 | 93% | never reached the majors |

**After the 2007 season** (6,993 minor leaguers rated):

|  | player | age that season | level |  | rating | chance | what followed |
|---|---|---|---|---|---|---|---|
| 1 | Evan Longoria | 21 | Triple-A | H | 11.9 | 100% | debut 2008; 35.5 WAR |
| 2 | Jay Bruce | 20 | Triple-A | H | 11.1 | 99% | debut 2008; 16.4 WAR |
| 3 | Colby Rasmus | 20 | Double-A | H | 10.3 | 97% | debut 2009; 13.8 WAR |
| 4 | Clayton Kershaw | 19 | Double-A | P | 9.4 | 98% | debut 2008; 33.8 WAR |
| 5 | Andrew McCutchen | 20 | Triple-A | H | 8.1 | 98% | debut 2009; 32.7 WAR |
| 6 | Will Inman | 20 | Double-A | P | 7.3 | 95% | never reached the majors |
| 7 | Matt Antonelli | 22 | Double-A | H | 6.8 | 94% | debut 2008; -0.2 WAR |
| 8 | Jed Lowrie | 23 | Triple-A | H | 6.5 | 97% | debut 2008; 7.6 WAR |
| 9 | Mike Moustakas | 18 | Rookie | H | 6.2 | 82% | debut 2011; 8.3 WAR |
| 10 | Rubén Tejada | 17 | Rookie | H | 6.1 | 66% | debut 2010; 5.3 WAR |
| 11 | Greg Reynolds | 21 | Double-A | P | 5.9 | 90% | debut 2008; -1.5 WAR |
| 12 | Johnny Cueto | 21 | Triple-A | P | 5.8 | 90% | debut 2008; 13.3 WAR |
| 13 | Chris Marrero | 18 | High-A | H | 5.6 | 88% | debut 2011; -1.5 WAR |
| 14 | Ben Revere | 19 | Rookie | H | 5.4 | 71% | debut 2010; 8.8 WAR |
| 15 | Travis Snider | 19 | Single-A | H | 5.1 | 82% | debut 2008; 1.6 WAR |
| 16 | Tyler Colvin | 21 | Double-A | H | 4.9 | 95% | debut 2009; 0.9 WAR |
| 17 | Max Scherzer | 22 | Double-A | P | 4.9 | 88% | debut 2008; 18.2 WAR |
| 18 | Desmond Jennings | 20 | Single-A | H | 4.7 | 70% | debut 2010; 12.5 WAR |
| 19 | Michael Bowden | 20 | Double-A | P | 4.7 | 88% | debut 2008; 0.8 WAR |
| 20 | Joshua Rodriguez | 22 | High-A | H | 4.5 | 85% | debut 2011; -0.1 WAR |

**After the 2012 season** (7,240 minor leaguers rated):

|  | player | age that season | level |  | rating | chance | what followed |
|---|---|---|---|---|---|---|---|
| 1 | Mike Zunino | 21 | Double-A | H | 12.5 | 100% | debut 2013; 7.0 WAR |
| 2 | Addison Russell | 18 | Single-A | H | 12.0 | 96% | debut 2015; 11.7 WAR |
| 3 | David Dahl | 18 | Rookie | H | 11.9 | 95% | debut 2016; -1.0 WAR |
| 4 | Oscar Taveras | 20 | Double-A | H | 11.5 | 96% | debut 2014; -1.2 WAR |
| 5 | Byron Buxton | 18 | Rookie | H | 11.5 | 92% | debut 2015; 15.3 WAR |
| 6 | Carlos Correa | 17 | Rookie | H | 11.4 | 96% | debut 2015; 29.5 WAR |
| 7 | Jackie Bradley Jr. | 22 | Double-A | H | 11.3 | 92% | debut 2013; 14.3 WAR |
| 8 | Albert Almora Jr. | 18 | Short-season A | H | 10.6 | 89% | debut 2016; 2.4 WAR |
| 9 | José Fernández | 19 | High-A | P | 9.8 | 96% | debut 2013; 14.2 WAR |
| 10 | Francisco Lindor | 18 | Single-A | H | 9.7 | 96% | debut 2015; 30.5 WAR |
| 11 | Javier Báez | 19 | High-A | H | 8.5 | 96% | debut 2014; 18.5 WAR |
| 12 | Brian Goodwin | 21 | Double-A | H | 8.5 | 90% | debut 2016; 1.0 WAR |
| 13 | Gerrit Cole | 21 | Double-A | P | 8.4 | 97% | debut 2013; 16.9 WAR |
| 14 | Xander Bogaerts | 19 | Double-A | H | 8.2 | 94% | debut 2013; 16.3 WAR |
| 15 | Billy Hamilton | 21 | Double-A | H | 8.1 | 96% | debut 2013; 9.2 WAR |
| 16 | Michael Wacha | 20 | Double-A | P | 8.1 | 92% | debut 2013; 8.0 WAR |
| 17 | Christian Yelich | 20 | High-A | H | 7.7 | 84% | debut 2013; 24.9 WAR |
| 18 | Courtney Hawkins | 18 | Single-A | H | 6.9 | 83% | never reached the majors |
| 19 | Delino DeShields | 19 | High-A | H | 6.2 | 93% | debut 2015; 4.8 WAR |
| 20 | Dorssys Paulino | 17 | Short-season A | H | 6.2 | 76% | never reached the majors |

Of these 100 players 91 reached the majors, 50 were worth 6 WAR or more over six seasons and 23 were worth 15 or more; they averaged 8.8 WAR.

### 10b. Twenty famous traded prospects, and their rating on the day

"Famous" is decided by the data, not from memory: the twenty minor leaguers traded in the stats era who went on to the most WAR over their first six big-league seasons. Every rating is out of fold. Being on this list is the outcome, so the question is only whether the rating saw them coming.

| player | traded | clubs | level | age last season | rating on the day | chance | among traded minor leaguers | read as traded | what followed |
|---|---|---|---|---|---|---|---|---|---|
| Fernando Tatis | 4 Jun 2016 | CHA to SDN | -- | 16 | 0.50 | 15% | top 50% | 1.71 | debut 2019; 32.2 WAR so far |
| Josh Donaldson | 8 Jul 2008 | CHN to OAK | Single-A | 22 | 1.16 | 62% | top 24% | 1.24 | debut 2010; 30.0 WAR |
| Grady Sizemore | 27 Jun 2002 | MON to CLE | Single-A | 18 | 3.72 | 74% | top 3% | 2.78 | debut 2004; 27.9 WAR |
| Zac Gallen | 14 Dec 2017 | SLN to MIA | Triple-A | 21 | 3.17 | 85% | top 5% | 2.78 | debut 2019; 24.0 WAR so far |
| Yordan Alvarez | 1 Aug 2016 | LAN to HOU | -- | 18 | 0.43 | 17% | bottom 46% | 1.39 | debut 2019; 23.5 WAR so far |
| Johan Santana | 13 Dec 1999 | FLO to MIN | Single-A | 20 | 0.74 | 50% | top 37% | 0.98 | debut 2000; 23.3 WAR |
| Max Fried | 19 Dec 2014 | SDN to ATL | Single-A | 20 | 0.96 | 48% | top 29% | 1.17 | debut 2017; 22.9 WAR so far |
| Anthony Rizzo | 6 Dec 2010 | BOS to SDN | Double-A | 20 | 2.24 | 75% | top 9% | 1.98 | debut 2011; 22.2 WAR |
| Mark Ellis | 8 Jan 2001 | KCA to OAK | High-A | 23 | 1.63 | 51% | top 15% | 1.60 | debut 2002; 21.8 WAR |
| Austin Jackson | 8 Dec 2009 | NYA to DET | Triple-A | 22 | 1.65 | 74% | top 14% | 1.60 | debut 2010; 21.6 WAR |
| Willy Adames | 31 Jul 2014 | DET to TBA | Single-A | 18 | 3.32 | 65% | top 4% | 2.71 | debut 2018; 21.4 WAR |
| Adam Wainwright | 13 Dec 2003 | ATL to SLN | Double-A | 21 | 2.63 | 88% | top 7% | 2.17 | debut 2005; 20.9 WAR |
| Bryan Reynolds | 15 Jan 2018 | SFN to PIT | High-A | 22 | 2.67 | 72% | top 7% | 2.47 | debut 2019; 20.5 WAR so far |
| Freddy Garcia | 31 Jul 1998 | HOU to SEA | High-A | 20 | 1.11 | 60% | top 25% | 1.32 | debut 1999; 20.4 WAR |
| Luis Castillo | 19 Jan 2017 | MIA to CIN | High-A | 23 | 0.47 | 34% | bottom 49% | 0.72 | debut 2017; 20.2 WAR so far |
| Luis Castillo | 29 Jul 2016 | MIA to SDN | High-A | 23 | 0.64 | 42% | top 41% | 0.88 | debut 2017; 20.2 WAR so far |
| Luis Castillo | 1 Aug 2016 | SDN to MIA | High-A | 22 | 0.36 | 31% | bottom 41% | 0.59 | debut 2017; 20.2 WAR so far |
| Luis Castillo | 20 Dec 2014 | SFN to MIA | Single-A | 21 | 0.34 | 27% | bottom 39% | 0.59 | debut 2017; 20.2 WAR so far |
| Dontrelle Willis | 27 Mar 2002 | CHN to FLO | Short-season A | 19 | 0.90 | 49% | top 32% | 1.05 | debut 2003; 20.1 WAR |
| Ben Zobrist | 12 Jul 2006 | HOU to TBA | Double-A | 25 | 2.85 | 77% | top 6% | 2.48 | debut 2006; 20.0 WAR |

On the day, 7 of the twenty were in the top tenth of traded minor leaguers by rating, 11 in the top quarter and 16 in the top half; their average rating was 1.57 against 0.88 for all traded minor leaguers (the flat value gave each of them 0.95).

### 10c. The twenty highest-rated traded prospects on the day, and how they turned out

| player | traded | clubs | level | age last season | rating on the day | chance | among traded minor leaguers | read as traded | what followed |
|---|---|---|---|---|---|---|---|---|---|
| Daric Barton | 18 Dec 2004 | SLN to OAK | Single-A | 18 | 12.35 | 95% | top 0% | 2.88 | debut 2007; 8.8 WAR |
| Jeremy Reed | 27 Jun 2004 | CHA to SEA | Double-A | 22 | 10.96 | 97% | top 0% | 2.88 | debut 2004; 2.2 WAR |
| Jason Hardtke | 14 Apr 1992 | CLE to SDN | Single-A | 19 | 10.88 | 95% | top 0% | 3.45 | debut 1996; -0.2 WAR |
| Jeter Downs | 10 Feb 2020 | LAN to BOS | Double-A | 20 | 9.93 | 97% | top 0% | 3.22 | debut 2022; -0.6 WAR so far |
| Ronald Torreyes | 23 Dec 2011 | CIN to CHN | Single-A | 18 | 9.69 | 77% | top 0% | 2.83 | debut 2015; 1.0 WAR |
| Xavier Edwards | 6 Dec 2019 | SDN to TBA | High-A | 19 | 9.63 | 91% | top 0% | 3.22 | debut 2023; 5.6 WAR so far |
| Jarred Kelenic | 3 Dec 2018 | NYN to SEA | Rookie | 18 | 8.56 | 88% | top 0% | 3.22 | debut 2021; 0.3 WAR so far |
| Manuel Margot | 13 Nov 2015 | BOS to SDN | Double-A | 20 | 8.24 | 84% | top 0% | 3.22 | debut 2016; 12.2 WAR so far |
| Dansby Swanson | 9 Dec 2015 | ARI to ATL | Short-season A | 21 | 7.96 | 92% | top 0% | 3.22 | debut 2016; 14.1 WAR so far |
| Will Inman | 25 Jul 2007 | MIL to SDN | Double-A | 20 | 7.47 | 95% | top 0% | 2.96 | never reached the majors |
| Matt LaPorta | 7 Jul 2008 | MIL to CLE | Double-A | 23 | 7.19 | 97% | top 0% | 2.96 | debut 2009; -1.0 WAR |
| Addison Russell | 5 Jul 2014 | OAK to CHN | Double-A | 20 | 6.63 | 82% | top 0% | 2.83 | debut 2015; 11.7 WAR |
| Billy McKinney | 5 Jul 2014 | OAK to CHN | High-A | 19 | 6.54 | 90% | top 0% | 2.83 | debut 2018; 0.1 WAR |
| Chris Stynes | 6 Apr 1995 | TOR to KCA | Double-A | 21 | 6.02 | 95% | top 1% | 3.45 | debut 1995; 5.0 WAR |
| Willie Calhoun | 31 Jul 2017 | LAN to TEX | Triple-A | 22 | 5.98 | 98% | top 1% | 3.22 | debut 2017; -3.5 WAR so far |
| Yusmeiro Petit | 24 Nov 2005 | NYN to FLO | Double-A | 20 | 5.90 | 93% | top 1% | 2.96 | debut 2006; -0.0 WAR |
| Wil Myers | 9 Dec 2012 | KCA to TBA | Triple-A | 21 | 5.83 | 96% | top 1% | 2.83 | debut 2013; 10.0 WAR |
| Adrian Gonzalez | 11 Jul 2003 | FLO to TEX | Double-A | 20 | 5.78 | 98% | top 1% | 2.88 | debut 2004; 15.3 WAR |
| Midre Cummings | 17 Mar 1992 | MIN to PIT | Single-A | 19 | 5.62 | 90% | top 1% | 3.45 | debut 1993; 0.2 WAR |
| Brent Lillibridge | 19 Jan 2007 | PIT to ATL | High-A | 22 | 5.59 | 83% | top 1% | 2.96 | debut 2008; -0.9 WAR |

Of the 14 whose six seasons are complete, 13 reached the majors and 4 were worth 6 WAR or more; they averaged 3.7 WAR against an average league-wide rating of 7.6 and an average rating read as traded (what the game uses for a trade) of 3.0.

### 10d. The twenty highest-rated by the traded reading (the number the grade will use)

| player | traded | clubs | level | age last season | rating on the day | chance | among traded minor leaguers | read as traded | what followed |
|---|---|---|---|---|---|---|---|---|---|
| Brent Abernathy | 31 Jul 2000 | TOR to TBA | Double-A | 21 | 5.03 | 95% | top 1% | 3.64 | debut 2001; 0.0 WAR |
| Adam Everett | 14 Dec 1999 | BOS to HOU | Double-A | 22 | 4.27 | 93% | top 2% | 3.64 | debut 2001; 11.3 WAR |
| Brad Penny | 8 Jul 1999 | ARI to FLO | High-A | 20 | 3.92 | 89% | top 3% | 3.64 | debut 2000; 10.4 WAR |
| Jason Grilli | 25 Jul 1999 | SFN to FLO | Triple-A | 21 | 4.53 | 97% | top 2% | 3.64 | debut 2000; -0.0 WAR |
| Eric Milton | 6 Feb 1998 | NYA to MIN | Double-A | 21 | 5.21 | 96% | top 1% | 3.64 | debut 1998; 15.0 WAR |
| Jon Garland | 29 Jul 1998 | CHN to CHA | Rookie | 17 | 4.61 | 82% | top 2% | 3.64 | debut 2000; 10.8 WAR |
| Jay Witasick | 9 Jan 1996 | SLN to OAK | Double-A | 22 | 4.33 | 89% | top 2% | 3.64 | debut 1996; 0.1 WAR |
| Carl Pavano | 18 Nov 1997 | BOS to MON | Triple-A | 21 | 4.00 | 91% | top 3% | 3.64 | debut 1998; 4.5 WAR |
| Ron Wright | 28 Aug 1996 | ATL to PIT | Single-A | 19 | 3.76 | 81% | top 3% | 3.54 | debut 2002; -0.1 WAR |
| Ed Yarnall | 22 May 1998 | NYN to FLO | Double-A | 21 | 3.77 | 91% | top 3% | 3.52 | debut 1999; 0.1 WAR |
| Kurt Miller | 17 Jul 1993 | TEX to FLO | Double-A | 19 | 3.81 | 87% | top 3% | 3.45 | debut 1994; -2.8 WAR |
| Matt Mieske | 26 Mar 1992 | SDN to MIL | High-A | 23 | 5.17 | 82% | top 1% | 3.45 | debut 1993; 0.4 WAR |
| Chris Stynes | 6 Apr 1995 | TOR to KCA | Double-A | 21 | 6.02 | 95% | top 1% | 3.45 | debut 1995; 5.0 WAR |
| Oscar Munoz | 28 Mar 1992 | CLE to MIN | Double-A | 21 | 4.39 | 90% | top 2% | 3.45 | debut 1995; -0.3 WAR |
| Kurt Miller | 30 Aug 1991 | PIT to TEX | Short-season A | 17 | 5.27 | 85% | top 1% | 3.45 | debut 1994; -2.8 WAR |
| Randy Curtis | 10 Dec 1993 | NYN to SDN | High-A | 22 | 3.85 | 74% | top 3% | 3.45 | never reached the majors |
| Jason Hardtke | 14 Apr 1992 | CLE to SDN | Single-A | 19 | 10.88 | 95% | top 0% | 3.45 | debut 1996; -0.2 WAR |
| Midre Cummings | 17 Mar 1992 | MIN to PIT | Single-A | 19 | 5.62 | 90% | top 1% | 3.45 | debut 1993; 0.2 WAR |
| Willie Greene | 11 Dec 1991 | MON to CIN | High-A | 19 | 5.01 | 82% | top 1% | 3.45 | debut 1992; 1.3 WAR |
| Tony Medrano | 6 Apr 1995 | TOR to KCA | High-A | 19 | 4.46 | 70% | top 2% | 3.45 | never reached the majors |

Of the 20 whose six seasons are complete, 18 reached the majors and 4 were worth 6 WAR or more; they averaged 2.6 WAR against an average traded rating of 3.5 (the highest any traded minor leaguer is rated is 3.6).

