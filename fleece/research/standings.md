# Standings: a club's situation on any date, playoff odds, and what a win is worth

Working code: `research/standings.py`. Run `python3 research/standings.py` from the project root (about half a minute); it refits everything and rewrites this note, so every number below comes from the pinned raw data. Game results are Retrosheet game logs 1966-2021; divisions, final records and postseason flags are Lahman `Teams` through `sources.teams()`.

Rule assumptions taken from general knowledge, not read from the data: (1) the schedule was 162 games in 1981 and 1994 (the logs only hold the games that were played); (2) clubs did not know before 12 June 1981 that the season would be split; (3) in 2020 the top two clubs of each division went through plus two more per league (the flags fit that rule and one other equally, see 1a); (4) a winter's decisions are made under the format of the season to come, except the winter before 2020, which expected the 2019 format and 162 games.

## Summary

```
E  = 0.423 x wd1 + 0.155 x wd2                      pre-season expectation, wins above .500 per 162
T  = ((W - L)/2 + 118 x E/162) / (W + L + 118)       per-game edge for the rest of the season
logit P = (logit(share) - 0.20) x sqrt(gl/sched) + 3.54 x (margin + gl x T) / (gl + 1)^0.6
dP/dwin = 3.54 / (gl + 1)^0.6 x P x (1 - P)          leverage = dP/dwin / L(share)
offseason: the same with margin 0, gl = sched, T = E/162;   later seasons: E x 0.68^k
```

- One formula covers in-season and offseason dates and every format: the format enters only through `share` (postseason places / clubs). Out of sample (fit on odd seasons, scored on even, and the reverse) log loss is 0.295 and Brier 0.094 over 247,200 club-dates, against 0.321 and 0.102 for the form now in `pipeline/fit.py`. It was not fitted on 2020 and calibrates there.
- Before the season the formula reduces to logit P = logit(share) - 0.20 + 0.167 x E; a free fit of that gives 0.165 (se 0.012).
- A club keeps 68% of its expected edge each season (se 0.04); nothing measurable is left after seven.
- Leverage (league-average club-season = 1.0) runs from about 0.2 for clubs ten games out to 2.5-3.7 for clubs at the cut line at the deadline and 3.8-5.4 on 1 September; offseason 0.25-0.4 (65 wins) to 1.1-2.0 (95-100 wins). By the time a draft pick arrives every club is within 0.1 of 1.0.
- Soft spots: b is known to about 5% and the two halves of the seasons disagree on it (3.17 and 4.02); clubs given 30-45% make it about three points more often than predicted; in-season leverage averages 0.93 of the yardstick rather than 1.00; payroll rank is good to about three places and seven club-seasons are too thin to rank.

## 1. `standings_on(team, date)`

Returns the standings page of that morning: record through the previous day (`w`, `l`, `ties`), `div_rank` and `div_size`, `games_behind_div` or `div_lead`, `wc_margin` (games ahead of or behind the last wild card), `cut_margin` (the better of the division and wild-card margins: distance from the postseason cut line under that season's format), `n_pass` (clubs still to pass) and `games_left`. It reads one row of `daily_table()`, which holds every club on every date of every season 1966-2021 (275,152 rows, built in about three seconds).

Definitions. Games ahead = ((W - L) - (W' - L')) / 2. Division margin = games ahead of the best other club in the division (negative = games behind). Wild-card margin = games ahead of the club that would hold the last wild card if this club were not in the race: the division leaders are taken out first (recomputed without this club, so a division leader's wild-card margin is its cushion if it lost the lead). `games_left` = scheduled decisions minus (W + L); ties were replayed, so they do not use up schedule.

### 1a. Formats, worked out from the flags

For each season every rule of the form 'k automatic places per division + n wild cards per league' with the flagged number of qualifiers was tested against the final standings; `violations` counts clubs on the wrong side of the rule's cut line (ties at the line are not violations).

| seasons | clubs | divisions per league | automatic per division | wild cards per league | places / clubs | violations | rules that fit |
|---|---|---|---|---|---|---|---|
| 1969-1976 | 24 | 2 | 1 | 0 | 4/24 = 0.167 | 0 | 1 |
| 1977-1980 | 26 | 2 | 1 | 0 | 4/26 = 0.154 | 0 | 1 |
| 1981 | 26 | 2 | 1 | 0 | 4/26 = 0.154 | - | - |
| 1982-1992 | 26 | 2 | 1 | 0 | 4/26 = 0.154 | 0 | 1 |
| 1993 | 28 | 2 | 1 | 0 | 4/28 = 0.143 | 0 | 1 |
| 1994 | 28 | 3 | 1 | 1 | 8/28 = 0.286 | - | - |
| 1995-1997 | 28 | 3 | 1 | 1 | 8/28 = 0.286 | 0 | 1 |
| 1998-2011 | 30 | 3 | 1 | 1 | 8/30 = 0.267 | 0 | 1 |
| 2012-2019 | 30 | 3 | 1 | 2 | 10/30 = 0.333 | 0 | 1 |
| 2020 | 30 | 3 | 2 | 2 | 16/30 = 0.533 | 0 | 2 |
| 2021 | 30 | 3 | 1 | 2 | 10/30 = 0.333 | 0 | 1 |

Every season's flags are reproduced with no violations (1,384 club-seasons, 0 on the wrong side; 2 tied exactly at the line: 2020 MIL 29-31 (in), 2020 SFN 29-31 (out)).

### 1b. The oddities

| season | what the data show | treatment |
|---|---|---|
| 1972 | clubs played 153-156 games; the first game is 15 April (05 April the year before, 05 April the year after) and there is no gap after it | the games were lost before the season began, so each club's own total is its schedule |
| 1981 | a 60-day gap in the logs; eight division flags | before the gap: ordinary full-season standings with 162 scheduled (rule assumption 2). From the restart (10 August): `half` = 2, the race columns restart at 0-0 (`w_race`, `l_race`; `w`, `l` stay the full-season record), `games_left` = second-half games, and the four clubs leading at the stoppage are `clinched`. Check: those four plus the four second-half winners = the eight flagged clubs (yes). Not used in any fit; marked `odd` |
| 1994 | three divisions, no flags, logs stop on 11 August | standings under the three-division, one-wild-card rule of 1995 (the same divisions), 162 scheduled (rule assumption 1). No outcome, so not in any fit; the model is applied as fitted. Marked `odd` |
| 1995 | clubs played 143-145 | schedule = 144 (the modal club total), read from the data |
| 2020 | clubs played 58-60; 16 of 30 clubs flagged | schedule = 60. The flags fit two rules equally - top two per division + 2, or division winners + 5 - and rule assumption 3 picks the first. The choice moves the cut-line margin on 15% of 2020 club-dates, by 0.18 games on average. Not in any fit; used as a test (2e). Marked `odd` |

### 1c. Checks against `sources.teams()`

- **Final records.** 1,528 club-seasons 1966-2021, none missing from the logs. With the two corrections below: 0 mismatches. Straight from `sources.games()`: 6 club-seasons are off by one (1971 NYA 81-81 vs 82-80, 1971 WS2 64-95 vs 63-96, 1974 CLE 77-84 vs 77-85, 1974 TEX 83-76 vs 84-76, 1979 CHA 73-86 vs 73-87, 1979 DET 84-76 vs 85-76), all from forfeits.
- **Forfeits** (game-log field 15, which the shared loader does not read): 5 games; three have a score that does not name the winner (1971-09-30 NYA at WS2, 1974-06-04 TEX at CLE, 1979-07-12 DET at CHA).
- **Suspended games** (field 14): 125 games are logged on the day they began but were finished later (median 1 day, longest 142 days). Counting them from the day they ended changes 4,903 of 275,152 club-dates (1.8%); without the fix those mornings show a result that had not happened yet.
- **Division place.** 1,412 club-seasons 1969-2020 outside 1981: 12 differ from Lahman's `rank`. 11 are ties in games behind that Lahman breaks and this table does not (ties share a place). The rest: 2013 NYN 74-88: place 3 here, 4 in Lahman. In 1981 Lahman's `rank` is the full-season place; the table's final 1981 rows are second-half places.
- **Games left.** Schedule-based `games_left` differs from the games the club actually went on to play on 14.8% of club-dates in normal seasons (rain-outs never made up, tie-break games), almost always by one. Before the stoppages of 1981 and 1994 the gap averages 51 games: counting games actually played afterwards would tell the model about the strike.
- **Against `pipeline/standings.py`** (1,500 random club-dates): same record on 98.1% (forfeits and suspended games), same place on 99.2%. In normal seasons `games_left` agrees on 82.2% (the pipeline counts games actually played later, ties included) and the cut-line margin on 92.6%: the pipeline keeps a division leader's own runner-up in the wild-card pool, so a leader one game up on a strong second-place club is shown one game from elimination when it would still be the wild card. In 1981, 1994 and 2020 (62 sampled) games left differ by 39 on average, and the pipeline gives 2020 no wild cards (margins differ by 4.3 games on average).

## 2. In-season playoff probability

### 2a. The club's talent: record regressed to the pre-season expectation

```
E = beta1 x wd1 + beta2 x wd2            expected wins above .500 per 162, from the last two seasons
                                        (wd = (pct - .5) x 162; a short season is shrunk, see below)
T = (W - L)/2 + k x E/162
    -----------------------             per-game edge for the rest of this season
            W + L + k
```

| constant | fitted | shipped | fitted on |
|---|---|---|---|
| beta1 | 0.423 | 0.423 | next season's win differential on the last two; 1,344 club-seasons, R2 0.264, residual sd 9.7 wins |
| beta2 | 0.155 | 0.155 | same regression |
| exp1 | -19.6 | -19.6 | mean first season of the 10 expansion clubs (sd 6.2) |
| k | 118 | 118 | rest-of-season winning percentage on T, every club-date, weighted by games left; R2 0.289 (flat: k=60 0.270, k=90 0.286, k=120 0.289, k=150 0.287, k=200 0.281) |
| k0 | 69 | 69 | the same with no pre-season expectation (R2 0.182); used only to shrink short seasons |
| sd_E | 6.10 | 6.1 | standard deviation of E over club-seasons 1969-2020 |

Short seasons: a record over g games counts [g/(g+k0)] / [162/(162+k0)] of a full one (0.66 for 2020, 0.89 for 1994, 0.87 for 1981). The data neither support nor reject this: over the 84 club-seasons that follow 1981, 1994 and 2020 the error of E is 11.16 wins with the shrink and 11.15 without. It is kept on principle and matters only for the winters after those seasons.

Does anything else known before the season clearly help? Out-of-sample error of next season's win differential (fit on odd seasons, scored on even, and the reverse):

| predictors | rmse_out_of_sample |
|---|---|
| last season only | 9.86 |
| last two seasons (shipped) | 9.75 |
| last two, runs-based records instead | 9.66 |
| last two + last season's runs-based record | 9.65 |

Run-based records help by about 0.1 wins of error; not enough to carry a second number per club-season.

### 2b. The model

```
logit P = (logit(share) + a) x sqrt(gl / sched)  +  b x (margin + gl x T) / (gl + 1)^gamma
```

`margin` = games ahead of (+) or behind (-) the cut line that morning; `gl` = scheduled games left; `sched` = the schedule; `share` = postseason places / clubs that season; `T` from 2a. Reading: `margin + gl x T` is where the club expects to finish against a cut line that plays .500 from here; it is divided by the spread of what can still happen, which grows a little faster than the square root of games left because the club's true quality is itself uncertain. The first term is the cut line's own drift: with every game still to play an average club's chance is just under the format's share, and the term dies away as the season runs out.

| constant | fitted | se (season bootstrap) | shipped | how |
|---|---|---|---|---|
| a | -0.202 | 0.032 | -0.2 | Opening-Day rows only (one per club-season), so that the formula is calibrated before a game is played |
| b | 3.543 | 0.163 | 3.54 | every club on every date, a held |
| gamma | - | - | 0.6 | grid, see below |

Fit rows: 247,200 club-dates, 49 seasons (1969-2020 without 1981, 1994, 2020). Halves: odd seasons a -0.185, b 3.17; even seasons a -0.221, b 4.02. The two halves disagree on b by more than the bootstrap error suggests (about two standard errors each way); predictions made with one half's constants still calibrate on the other (2c). Left free in season, a comes out at -0.132 (se 0.023) and log loss improves by 0.0001; pinning it costs that much and buys a formula that is right on Opening Day and joins the offseason model without a step.

gamma, and why not a square root. `b by stage` refits b alone inside five bands of games left (0-19, 20-49, 50-89, 90-129, 130+); the right exponent is the one where it does not trend.

| gamma | a_free | b | nll_out_of_sample | brier_out_of_sample | b_by_stage |
|---|---|---|---|---|---|
| 0.50 | -0.147 | 2.283 | 0.29514 | 0.09378 | 2.72 2.49 2.29 2.16 2.17 |
| 0.55 | -0.139 | 2.832 | 0.29497 | 0.09373 | 3.07 2.98 2.83 2.74 2.79 |
| 0.60 | -0.132 | 3.511 | 0.29500 | 0.09371 | 3.47 3.56 3.51 3.46 3.57 |
| 0.65 | -0.125 | 4.349 | 0.29523 | 0.09373 | 3.91 4.25 4.34 4.38 4.59 |
| 0.70 | -0.118 | 5.382 | 0.29565 | 0.09378 | 4.42 5.08 5.36 5.53 5.88 |

What each ingredient is worth (log loss and Brier score out of sample: fit on odd seasons, scored on even, and the reverse):

| model | nll | brier | coefficients |
|---|---|---|---|
| base rate only (postseason places / clubs) | 0.5268 | 0.1728 |  |
| form now in pipeline/fit.py | 0.3209 | 0.1020 | -0.885 3.025 0.085 0.384 0.136 |
| margin and games left only | 0.3210 | 0.1016 | 0.401 4.646 |
| + this season's record regressed to .500 | 0.3143 | 0.1000 | -0.046 3.274 |
| + last two seasons as the pre-season expectation (shipped form, a free) | 0.2950 | 0.0937 | -0.132 3.511 |
| shipped: the same with a pinned at Opening Day | 0.2952 | 0.0938 | -0.202 3.543 |
| shipped form, separate slopes for margin and talent | 0.2956 | 0.0938 | -0.167 3.406 3.683 |
| shipped form, a free term per format instead of logit(share) | 0.2950 | 0.0937 | -1.791 -1.137 -0.841 3.510 |
| shipped form + clubs still to pass | 0.2949 | 0.0937 | -0.057 3.388 -0.544 |
| shipped form + margin on the club's other route | 0.2948 | 0.0937 | -0.104 3.518 0.193 |
| shipped form, talent from runs scored and allowed instead of the record | 0.2922 | 0.0929 | -0.101 3.662 |

The pre-season expectation is the big gain. Clubs still to pass, the second route and separate slopes add nothing. Run differential in place of the record is worth another 1% of log loss; left out so that the answer key rests on the record the question shows.

### 2c. Calibration, out of sample

Each season is predicted with constants fitted on the other half of the seasons (odd/even).

| decile | club_dates | lowest | highest | predicted | actual |
|---|---|---|---|---|---|
| 1 | 24720 | 0.0000 | 0.0001 | 0.0000 | 0.0000 |
| 2 | 24720 | 0.0001 | 0.0038 | 0.0013 | 0.0000 |
| 3 | 24720 | 0.0038 | 0.0170 | 0.0095 | 0.0084 |
| 4 | 24720 | 0.0170 | 0.0434 | 0.0292 | 0.0317 |
| 5 | 24720 | 0.0434 | 0.0855 | 0.0629 | 0.0701 |
| 6 | 24720 | 0.0855 | 0.1536 | 0.1169 | 0.1178 |
| 7 | 24720 | 0.1536 | 0.2673 | 0.2059 | 0.2209 |
| 8 | 24720 | 0.2673 | 0.4496 | 0.3512 | 0.3869 |
| 9 | 24720 | 0.4496 | 0.7475 | 0.5851 | 0.5771 |
| 10 | 24720 | 0.7475 | 1.0000 | 0.9123 | 0.8993 |

| predicted range | club_dates | predicted | actual |
|---|---|---|---|
| (-0.001, 0.02] | 77632 | 0.004 | 0.004 |
| (0.02, 0.05] | 25815 | 0.034 | 0.037 |
| (0.05, 0.1] | 26520 | 0.073 | 0.077 |
| (0.1, 0.2] | 29858 | 0.145 | 0.153 |
| (0.2, 0.3] | 18564 | 0.247 | 0.268 |
| (0.3, 0.4] | 13714 | 0.348 | 0.387 |
| (0.4, 0.5] | 10861 | 0.448 | 0.465 |
| (0.5, 0.6] | 8910 | 0.548 | 0.544 |
| (0.6, 0.7] | 7464 | 0.648 | 0.631 |
| (0.7, 0.8] | 6495 | 0.749 | 0.727 |
| (0.8, 0.9] | 6531 | 0.851 | 0.841 |
| (0.9, 0.95] | 3967 | 0.926 | 0.915 |
| (0.95, 0.98] | 3159 | 0.966 | 0.940 |
| (0.98, 1.0] | 7710 | 0.995 | 0.986 |

Overall: log loss 0.2952, Brier 0.0938. The middle runs two to four points low (predicted 0.35, actual 0.39) and the top one to two points high; 2d shows where.

### 2d. Fit quality by era and by stage of the season

| group | club_dates | seasons | predicted | actual | brier | log_loss | log_loss_base_rate | skill |
|---|---|---|---|---|---|---|---|---|
| two divisions, winners only (1969-93) | 110040 | 24 | 0.153 | 0.157 | 0.074 | 0.242 | 0.435 | 0.444 |
| three divisions + 1 wild card (1995-2011) | 92310 | 17 | 0.266 | 0.270 | 0.109 | 0.338 | 0.583 | 0.419 |
| three divisions + 2 wild cards (2012-19) | 44850 | 8 | 0.329 | 0.333 | 0.110 | 0.336 | 0.637 | 0.472 |

| group | club_dates | predicted | actual | brier | log_loss | log_loss_base_rate | skill |
|---|---|---|---|---|---|---|---|
| games left (120, 163] | 67587 | 0.220 | 0.230 | 0.135 | 0.419 | 0.525 | 0.203 |
| games left (75, 120] | 67417 | 0.227 | 0.232 | 0.109 | 0.342 | 0.527 | 0.351 |
| games left (44, 75] | 47046 | 0.232 | 0.234 | 0.084 | 0.265 | 0.529 | 0.500 |
| games left (14, 44] | 44405 | 0.233 | 0.231 | 0.052 | 0.173 | 0.526 | 0.672 |
| games left (-1, 14] | 20745 | 0.229 | 0.230 | 0.022 | 0.071 | 0.526 | 0.866 |

Predicted / actual by stage:

| games left | (-0.001, 0.05] | (0.05, 0.15] | (0.15, 0.3] | (0.3, 0.45] | (0.45, 0.6] | (0.6, 0.75] | (0.75, 0.9] | (0.9, 1.0] |
|---|---|---|---|---|---|---|---|---|
| (120, 163] | 0.025 / 0.031 | 0.094 / 0.091 | 0.217 / 0.248 | 0.368 / 0.402 | 0.520 / 0.532 | 0.666 / 0.626 | 0.815 / 0.774 | 0.929 / 0.908 |
| (75, 120] | 0.017 / 0.020 | 0.092 / 0.099 | 0.218 / 0.236 | 0.370 / 0.411 | 0.521 / 0.507 | 0.673 / 0.644 | 0.823 / 0.803 | 0.948 / 0.945 |
| (44, 75] | 0.011 / 0.006 | 0.091 / 0.120 | 0.218 / 0.216 | 0.374 / 0.397 | 0.523 / 0.527 | 0.676 / 0.675 | 0.830 / 0.822 | 0.960 / 0.938 |
| (14, 44] | 0.005 / 0.005 | 0.092 / 0.072 | 0.219 / 0.208 | 0.375 / 0.400 | 0.526 / 0.517 | 0.674 / 0.685 | 0.833 / 0.858 | 0.974 / 0.955 |
| (-1, 14] | 0.002 / 0.002 | 0.094 / 0.121 | 0.215 / 0.249 | 0.367 / 0.449 | 0.522 / 0.551 | 0.674 / 0.663 | 0.837 / 0.805 | 0.991 / 0.987 |

Two things to know. Before mid-season the model is about one point low on average: it measures every club against the current leader and also charges the full drift of the cut line, which double-counts a little while the standings are still mostly luck. And clubs given 30-45% make it about three points more often than that at every stage; an asymmetric slope (one for clubs above the line, one for clubs below) does not remove it. Elsewhere the bands are within a point or two from mid-season on. Neither matters much to leverage, which moves by under 3% for a three-point error in P.

### 2e. The odd seasons as tests

**2020** was not in the fit and has a format and a schedule the fit never saw; the formula takes them through `share` = 16/30 and `sched` = 60. 2,010 club-dates: mean predicted 0.510, actual 0.533; Brier 0.114 (base rate 0.249); log loss 0.346 (base rate 0.691).

| predicted range | club_dates | predicted | actual |
|---|---|---|---|
| (-0.001, 0.1] | 377 | 0.030 | 0.008 |
| (0.1, 0.3] | 320 | 0.203 | 0.253 |
| (0.3, 0.5] | 316 | 0.393 | 0.386 |
| (0.5, 0.7] | 259 | 0.595 | 0.637 |
| (0.7, 0.9] | 281 | 0.810 | 0.868 |
| (0.9, 1.0] | 457 | 0.970 | 1.000 |

**1981, second half** (clubs not already in; 1,254 club-dates, one season, 22 clubs): mean predicted 0.136, actual 0.182; Brier 0.114 against 0.149 for the base rate. The model is low here because `share` does not know that the first-half winners had left the field. One season cannot fix that; 1981 in-season moves are best left out or shown without a grade for the club's situation.

**1994** has no outcome to test against.

## 3. Offseason

Before a season starts the in-season formula has margin 0, every game left and T = E/162, which leaves

```
logit P = logit(share) + a + beta x E        beta = b / 163^gamma = 0.1666 per expected win (162-game season)
```

A free logistic fit of the same data (Opening-Day rows: 1,354 club-seasons) gives a = -0.202 (se 0.032), which is where the shipped a comes from, and beta = 0.1647 (se 0.0115). The in-season slope b, fitted on rows of which Opening Day is half of one percent, implies the same beta to within a fifth of its standard error, so one set of constants serves both and the odds do not jump on Opening Day.

Calibration (club-seasons; `predicted` uses constants fitted on the other half of the seasons):

| predicted range | club_seasons | predicted | actual |
|---|---|---|---|
| (-0.001, 0.05] | 119 | 0.031 | 0.034 |
| (0.05, 0.1] | 227 | 0.075 | 0.062 |
| (0.1, 0.15] | 207 | 0.126 | 0.130 |
| (0.15, 0.2] | 161 | 0.174 | 0.180 |
| (0.2, 0.3] | 253 | 0.247 | 0.253 |
| (0.3, 0.4] | 151 | 0.346 | 0.371 |
| (0.4, 0.5] | 110 | 0.448 | 0.464 |
| (0.5, 1.0] | 126 | 0.599 | 0.532 |

| group | club_seasons | seasons | predicted | actual | brier | log_loss | log_loss_base_rate | skill |
|---|---|---|---|---|---|---|---|---|
| two divisions, winners only (1969-93) | 610 | 24 | 0.165 | 0.157 | 0.120 | 0.386 | 0.435 | 0.112 |
| three divisions + 1 wild card (1995-2011) | 504 | 17 | 0.269 | 0.270 | 0.165 | 0.501 | 0.583 | 0.141 |
| three divisions + 2 wild cards (2012-19) | 240 | 8 | 0.325 | 0.333 | 0.195 | 0.573 | 0.637 | 0.099 |

The record explains about an eighth of the log loss before the season, against 40-47% over the whole season: most of what decides a race is not known in the winter.

### 3a. How fast a club's edge fades

Slope of the win differential h seasons later on (i) this season's win differential and (ii) the expectation E held before a season (h = 0 is that season). Standard errors from resampling seasons. `phi_power` = phi^h with phi = 0.679 (se 0.041), fitted over h = 1..6.

| seasons_ahead | pairs | slope_on_wd | se_wd | slope_on_E | se_E | phi_power |
|---|---|---|---|---|---|---|
| 0 | 1438 | 1.000 | 0.000 | 1.000 | 0.044 | 1.000 |
| 1 | 1438 | 0.501 | 0.023 | 0.693 | 0.045 | 0.679 |
| 2 | 1438 | 0.365 | 0.026 | 0.443 | 0.062 | 0.461 |
| 3 | 1438 | 0.222 | 0.031 | 0.284 | 0.060 | 0.313 |
| 4 | 1438 | 0.137 | 0.031 | 0.197 | 0.067 | 0.212 |
| 5 | 1438 | 0.088 | 0.033 | 0.181 | 0.059 | 0.144 |
| 6 | 1408 | 0.077 | 0.032 | 0.140 | 0.048 | 0.098 |
| 7 | 1378 | 0.063 | 0.027 | 0.066 | 0.049 | 0.066 |
| 8 | 1348 | 0.012 | 0.025 | 0.102 | 0.047 | 0.045 |
| 9 | 1318 | 0.050 | 0.029 | 0.070 | 0.051 | 0.031 |
| 10 | 1288 | 0.024 | 0.031 | 0.106 | 0.049 | 0.021 |

So a club keeps half of this season's edge next season, a third the season after, an eighth after four, and nothing measurable after seven. By era phi is 0.64 (1969-93) and 0.71 (1994-2020); the slopes at 8-10 seasons sit a little above phi^h (about 0.08 against 0.03), a hint of a permanent part that the errors do not let one pin down.

**Use.** Edge k seasons after the one E describes: `E x phi^k`. From an in-season date the current season's edge is 162 x T and the same fade applies. By then the club will have a new expectation; today it is only known to centre on E x phi^k with spread sd_E x sqrt(1 - phi^2k), so `p_future` and `lev_future` average the Opening-Day formula over that spread. Check, predicted / actual by quarter of predicted probability:

| seasons ahead | club_seasons | brier | brier_base_rate | lowest quarter | second | third | highest quarter |
|---|---|---|---|---|---|---|---|
| 0 | 1354 | 0.150 | 0.172 | 0.061 / 0.053 | 0.141 / 0.142 | 0.249 / 0.257 | 0.474 / 0.469 |
| 1 | 1354 | 0.161 | 0.175 | 0.100 / 0.088 | 0.179 / 0.148 | 0.256 / 0.263 | 0.409 / 0.440 |
| 2 | 1356 | 0.172 | 0.177 | 0.128 / 0.124 | 0.197 / 0.198 | 0.261 / 0.233 | 0.376 / 0.404 |
| 3 | 1356 | 0.177 | 0.179 | 0.144 / 0.133 | 0.208 / 0.201 | 0.271 / 0.286 | 0.358 / 0.360 |
| 5 | 1358 | 0.183 | 0.183 | 0.159 / 0.165 | 0.223 / 0.204 | 0.285 / 0.295 | 0.349 / 0.353 |

Five seasons out the forecast is no better than the base rate.

## 4. Win leverage

```
in season      dP/dwin = b / (gl + 1)^gamma x P x (1 - P)
offseason      dP/dwin = beta x P x (1 - P)                   (the same expression at gl = sched)
future season  the offseason expression averaged over the spread of the club's edge by then (lev_future)
leverage       = dP/dwin / L(share),   L(share) = the offseason expression averaged over E ~ N(0, sd_E)
```

One additional win is a loss turned into a win: one game of margin, whether banked or expected. `L(share)` is the league-average club-season under that format:

| places per league (seasons) | L(share) | mean over that era's actual clubs |
|---|---|---|
| 2/12 (1969-76) | 0.0214 | 0.0210 |
| 2/13 (1977-92) | 0.0203 | 0.0204 |
| 2/14 (1993) | 0.0194 | 0.0177 |
| 4/14 (1994-97) | 0.0285 | 0.0287 |
| 4/15 (1998-2011) | 0.0276 | 0.0276 |
| 5/15 (2012-19) | 0.0304 | 0.0308 |
| 8/15, 60 games (2020 in season) | 0.0679 | - |

Two checks on the level. First, with no model at all: the chance that one win changes the outcome is the density of final margins at the cut line, estimated as the share of club-seasons finishing within w games of it divided by the width of that window.

| format | club_seasons | within 1.5 games | within 3 games | within 5 games | model: mean in-season leverage | model: league-average yardstick |
|---|---|---|---|---|---|---|
| two divisions, winners only (1969-93) | 610 | 0.0141 +/- 0.0025 | 0.0197 +/- 0.0021 | 0.0173 +/- 0.0015 | 0.0185 | 0.0206 |
| three divisions + 1 wild card (1995-2011) | 504 | 0.0232 +/- 0.0035 | 0.0247 +/- 0.0025 | 0.0221 +/- 0.0018 | 0.0266 | 0.0278 |
| three divisions + 2 wild cards (2012-19) | 240 | 0.0143 +/- 0.0040 | 0.0231 +/- 0.0035 | 0.0234 +/- 0.0026 | 0.0291 | 0.0304 |

Second, the average leverage of all clubs should not depend on the date (what is gained by clubs in a race is lost by clubs out of it). Mean leverage of every club-date, as a multiple of L(share):

| games left | two divisions, winners only (1969-93) | three divisions + 1 wild card (1995-2011) | three divisions + 2 wild cards (2012-19) | all |
|---|---|---|---|---|
| (150, 163] | 0.916 | 0.968 | 0.988 | 0.949 |
| (120, 150] | 0.881 | 0.931 | 0.965 | 0.914 |
| (90, 120] | 0.889 | 0.942 | 0.965 | 0.923 |
| (60, 90] | 0.908 | 0.974 | 0.980 | 0.947 |
| (30, 60] | 0.960 | 1.015 | 1.018 | 0.991 |
| (10, 30] | 0.915 | 0.922 | 0.903 | 0.916 |
| (-1, 10] | 0.713 | 0.917 | 0.675 | 0.783 |

The average is 0.93 rather than 1.00 and sags in the last ten games (a logistic curve is a poor fit to races that are nearly settled). In-season leverage is therefore about 7% low against offseason leverage, roughly one and a half standard errors of b (4.6%). It is left uncorrected and reported here.

### 4a. Typical values

`P` = chance of the postseason, `x` = leverage (league-average club-season = 1.0), under three formats. In-season rows use the average talent of clubs actually found in that spot (a club five up at the deadline is, on average, a good club).

| situation | typical talent (wins/162) | P 1977-92 | x 1977-92 | P 1998-2011 | x 1998-2011 | P 2012-19 | x 2012-19 |
|---|---|---|---|---|---|---|---|
| June draft day, 108 left: 4 up | +7.9 | 0.60 | 2.51 | 0.73 | 1.53 | 0.77 | 1.22 |
| June draft day, 108 left: level with the cut line | +4.2 | 0.28 | 2.09 | 0.40 | 1.85 | 0.47 | 1.73 |
| June draft day, 108 left: 4 back | -0.1 | 0.08 | 0.78 | 0.14 | 0.90 | 0.17 | 0.98 |
| June draft day, 108 left: 8 back | -3.5 | 0.02 | 0.24 | 0.04 | 0.29 | 0.05 | 0.34 |
| trade deadline, 59 left: 10 up | +12.0 | 0.96 | 0.56 | 0.97 | 0.28 | 0.98 | 0.21 |
| trade deadline, 59 left: 5 up | +8.5 | 0.79 | 2.51 | 0.85 | 1.41 | 0.87 | 1.12 |
| trade deadline, 59 left: 2 up | +6.0 | 0.53 | 3.72 | 0.63 | 2.56 | 0.68 | 2.19 |
| trade deadline, 59 left: level with the cut line | +4.6 | 0.35 | 3.38 | 0.44 | 2.71 | 0.49 | 2.49 |
| trade deadline, 59 left: 2 back | +3.3 | 0.20 | 2.39 | 0.27 | 2.19 | 0.31 | 2.15 |
| trade deadline, 59 left: 5 back | +1.0 | 0.07 | 0.99 | 0.10 | 1.03 | 0.12 | 1.09 |
| trade deadline, 59 left: 10 back | -2.5 | 0.01 | 0.17 | 0.02 | 0.19 | 0.02 | 0.20 |
| 1 September, 29 left: 3 up | +7.5 | 0.77 | 4.04 | 0.82 | 2.51 | 0.83 | 2.08 |
| 1 September, 29 left: level with the cut line | +4.9 | 0.40 | 5.43 | 0.47 | 4.15 | 0.51 | 3.78 |
| 1 September, 29 left: 3 back | +3.2 | 0.13 | 2.52 | 0.16 | 2.29 | 0.18 | 2.27 |
| offseason: 100 wins in each of the last two seasons | +11.0 | 0.48 | 2.05 | 0.65 | 1.37 | 0.72 | 1.11 |
| offseason: 95 wins in each of the last two seasons | +8.1 | 0.36 | 1.90 | 0.53 | 1.50 | 0.61 | 1.30 |
| offseason: 88 wins in each of the last two seasons | +4.0 | 0.23 | 1.43 | 0.37 | 1.40 | 0.45 | 1.35 |
| offseason: 81 wins in each of the last two seasons | +0.0 | 0.13 | 0.92 | 0.23 | 1.07 | 0.29 | 1.13 |
| offseason: 74 wins in each of the last two seasons | -4.0 | 0.07 | 0.54 | 0.13 | 0.69 | 0.17 | 0.78 |
| offseason: 65 wins in each of the last two seasons | -9.2 | 0.03 | 0.25 | 0.06 | 0.34 | 0.08 | 0.41 |

Leverage peaks near even odds: about 3.5 times average at the deadline in the two-division era and 2.5 with two wild cards, 3.8 to 5.4 times on 1 September. Clubs ten up or ten back are at 0.2-0.6. More places flatten the curve: a win is worth less to the best clubs and more to the middle. The pipeline's multiplier (0.5 + 0.5 x leverage, capped at 2.5) reaches its cap at a leverage of 4, so the cap binds only for clubs near the line from late August on.

### 4b. Future seasons (what matters for draft picks and long contracts)

Share 4/15 (1998-2011). `leverage` uses `lev_future`; `shortcut` = 1 + (today's leverage - 1) x phi^k.

| seasons ahead | share of edge left | 95-win club: expected wins | 95: P | 95: leverage | 95: shortcut | 65-win club: expected wins | 65: P | 65: leverage | 65: shortcut |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.00 | 89.09 | 0.53 | 1.50 | 1.50 | 71.75 | 0.06 | 0.34 | 0.34 |
| 1 | 0.68 | 86.50 | 0.43 | 1.32 | 1.34 | 74.71 | 0.11 | 0.57 | 0.55 |
| 2 | 0.46 | 84.74 | 0.38 | 1.21 | 1.23 | 76.72 | 0.16 | 0.72 | 0.69 |
| 3 | 0.31 | 83.54 | 0.34 | 1.15 | 1.16 | 78.09 | 0.19 | 0.82 | 0.79 |
| 4 | 0.21 | 82.73 | 0.32 | 1.10 | 1.11 | 79.02 | 0.21 | 0.88 | 0.86 |
| 5 | 0.15 | 82.18 | 0.30 | 1.07 | 1.07 | 79.66 | 0.23 | 0.92 | 0.90 |
| 6 | 0.10 | 81.80 | 0.29 | 1.05 | 1.05 | 80.09 | 0.24 | 0.95 | 0.93 |
| 7 | 0.07 | 81.54 | 0.28 | 1.03 | 1.03 | 80.38 | 0.25 | 0.96 | 0.96 |
| 8 | 0.05 | 81.37 | 0.28 | 1.02 | 1.02 | 80.58 | 0.26 | 0.98 | 0.97 |

The shortcut is within 0.03 of the full calculation. Three seasons out a 95-win club is at about 1.15 and a 65-win club at 0.8; by the time a draft pick reaches the majors (four seasons or more) every club is within 0.1 of 1.0. A club's place in the standings on draft day says almost nothing about what the pick's wins will be worth.

For a move worth several wins use the difference P(margin + wins) - P(margin) rather than wins x dP/dwin: the curve bends within the size of a large acquisition.

## 5. Payroll rank (Lahman salaries, 1985-2016)

`payroll_table()`: payroll = sum of the club's salary rows; rank 1 = highest. Every one of the 918 club-seasons 1985-2016 has rows, but not all are whole. `coverage` = share of the club's player-games played by men with a salary row for it (median 0.84; a row set taken around Opening Day cannot cover later call-ups). `thin` = fewer than 70% of that season's median number of rows, or coverage under 0.60: 7 club-seasons, listed below, where the total is missing real money and the rank should not be shown.

| year | team | players | median_players | coverage | payroll | rank | rank_br |
|---|---|---|---|---|---|---|---|
| 1985 | PHI | 19 | 20 | 0.59 | 10,124,966 | 13 | 11 |
| 1987 | BOS | 15 | 26 | 0.54 | 10,144,167 | 17 | 7 |
| 1987 | MIN | 9 | 26 | 0.40 | 6,397,500 | 24 | 19 |
| 1987 | SEA | 9 | 26 | 0.27 | 2,263,500 | 25 | 26 |
| 1987 | TEX | 4 | 26 | 0.19 | 880,000 | 26 | 25 |
| 1991 | MON | 17 | 26 | 0.40 | 10,732,333 | 26 | 26 |
| 1991 | TEX | 21 | 26 | 0.53 | 18,224,500 | 20 | 19 |

Second source: Baseball-Reference salaries on the stint file, summed over players whose first stint was with the club. Ranks agree exactly for 44% of club-seasons, within one place for 71%, within three for 93% (worst 14; that source is patchier and holds placeholder amounts); yearly rank correlation 0.91 to 0.99. Good enough for 'top five', 'middle', 'bottom five'; not for an exact place.

| year | clubs | players_min | players_median | coverage_min | coverage_median | thin |
|---|---|---|---|---|---|---|
| 1985 | 26 | 18 | 20 | 0.59 | 0.75 | 1 |
| 1986 | 26 | 22 | 28 | 0.74 | 0.90 | 0 |
| 1987 | 26 | 4 | 26 | 0.19 | 0.86 | 4 |
| 1988 | 26 | 22 | 26 | 0.74 | 0.84 | 0 |
| 1989 | 26 | 24 | 27 | 0.74 | 0.87 | 0 |
| 1990 | 26 | 27 | 34 | 0.71 | 0.86 | 0 |
| 1991 | 26 | 17 | 26 | 0.40 | 0.83 | 2 |
| 1992 | 26 | 25 | 29 | 0.73 | 0.87 | 0 |
| 1993 | 28 | 29 | 33 | 0.79 | 0.92 | 0 |
| 1994 | 28 | 27 | 31 | 0.85 | 0.95 | 0 |
| 1995 | 28 | 29 | 35 | 0.82 | 0.94 | 0 |
| 1996 | 28 | 28 | 33 | 0.81 | 0.92 | 0 |
| 1997 | 28 | 29 | 32 | 0.86 | 0.92 | 0 |
| 1998 | 30 | 28 | 33 | 0.74 | 0.92 | 0 |
| 1999 | 30 | 29 | 34 | 0.81 | 0.94 | 0 |
| 2000 | 30 | 25 | 28 | 0.73 | 0.82 | 0 |
| 2001 | 30 | 26 | 28 | 0.66 | 0.83 | 0 |
| 2002 | 30 | 25 | 28 | 0.63 | 0.84 | 0 |
| 2003 | 30 | 25 | 27 | 0.69 | 0.83 | 0 |
| 2004 | 30 | 25 | 28 | 0.62 | 0.83 | 0 |
| 2005 | 30 | 25 | 28 | 0.72 | 0.83 | 0 |
| 2006 | 30 | 25 | 27 | 0.62 | 0.80 | 0 |
| 2007 | 30 | 26 | 28 | 0.69 | 0.83 | 0 |
| 2008 | 30 | 25 | 28 | 0.69 | 0.81 | 0 |
| 2009 | 30 | 23 | 27 | 0.65 | 0.80 | 0 |
| 2010 | 30 | 25 | 28 | 0.68 | 0.80 | 0 |
| 2011 | 30 | 25 | 28 | 0.63 | 0.82 | 0 |
| 2012 | 30 | 25 | 28 | 0.68 | 0.81 | 0 |
| 2013 | 30 | 22 | 27 | 0.62 | 0.81 | 0 |
| 2014 | 30 | 20 | 27 | 0.68 | 0.80 | 0 |
| 2015 | 30 | 24 | 27 | 0.63 | 0.78 | 0 |
| 2016 | 30 | 24 | 29 | 0.63 | 0.81 | 0 |

Knowable when: the rows are salaries for that season with the club the player opened it with (95.6% match the first stint of the season). So season y's rank is known from Opening Day of y; a winter decision before season y may use only y-1 (`payroll_rank_on`).

## 6. Table design for the build step

One table, one row per (season, club, date), 1969-2020: about 250,000 rows, built by `daily_table()` in about three seconds from the game logs and `sources.teams()`. Key = (team, date); a lookup is one dictionary hit. Columns to store: `w l t gl sched half w_race l_race div_rank div_size first_margin div_margin wc_margin margin n_pass clinched k_div n_wc share`, plus the derived `E T p lev leverage` (five vectorised lines from the functions here). A date with no row is offseason: take the last completed season from `club_seasons()` (`wd1 dec1 wd2 dec2`, followed by franchise code so that moves and renames carry over), then `expected_edge`, `p_offseason`, `lev_offseason`, and `p_future` / `lev_future` for later seasons. `payroll_table()` is a third small table keyed (season, club).

Season boundaries: rows run from the morning of the season's first game to the morning after its last; the first is 0-0 for every club and the last is the final standings. The strike gap of 1981 has rows (frozen standings).

## 7. What each input leans on

- **Record, place, margins**: games whose result was known before the date (suspended games count from the day they ended). No later information.
- **Games left**: the schedule minus decisions so far. The schedule length is the modal club total of that season (a later fact, but it equals what was announced before the season) except 1981 and 1994, where it is assumed.
- **Format (`share`, `k_div`, `n_wc`)**: read from who qualified at the end of that same season, so it is a later record standing in for a rule that was public beforehand. That it was public before the date is rule assumption 4 (and 2 for 1981); the data cannot confirm when a format was announced.
- **E**: final records of the two completed seasons before the date.
- **T**: E and the record to date.
- **Constants**: fitted on all clubs, 1969-2020, including the seasons the game asks about. A question from 1975 is graded with constants that saw 1975-2020. With 49 seasons no single one moves a constant by more than a fraction of its error, but it is not a strict walk-forward fit.
- **Payroll rank**: season y's Opening-Day salaries; usable in season y, and in the winter after it.

## 8. Where it is soft, and the options

- **b (3.54, se 0.16; halves 3.17 and 4.02).** Every leverage scales with b, so all of them carry about 5%. Option: show leverage in bands (under 0.5, 0.5-1.5, 1.5-3, over 3) rather than to a decimal; no verdict should turn on a 5% change in it.
- **In-season leverage averages 0.93 of the yardstick.** Options: leave it (shipped), or divide in-season leverage by 0.93 so that both parts of the year average 1.0.
- **The 30-45% band is three points low.** Options: leave it (leverage is barely affected), or show playoff odds rounded to the nearest 5%.
- **Run differential** would cut log loss by another 1% (0.295 to 0.292). Option: use the runs-based record in T (`_T(..., use='pyth')`; a and b refit to -0.101 3.662); runs scored and allowed to date are already in the table.
- **1981 second half, 1994, 2020.** One season each, and 1994 has no outcome. Option taken by the project already: no in-season questions from them. The table still gives a correct standings line for display.
- **Edge beyond six seasons.** Slopes of 0.05-0.10 with errors of 0.05, where phi^k says 0.02-0.05. For a 95-win club eight seasons out that is a leverage of 1.04 instead of 1.02 (share 4/15).
- **Payroll rank.** Good to about three places against a second source. Option: show thirds (top, middle, bottom) and nothing for the seven thin club-seasons.

## 9. Problems found in shared code (not edited)

- `sources.games()` reads 8 of the 161 log fields and drops field 14 (completion of a suspended game) and field 15 (forfeit). Six final records are wrong by one and 1.8% of club-dates show a result early. `club_games()` here re-reads the two fields from the raw logs.
- `pipeline/standings.py`: games left counts games actually played after the date; 2020 is given no wild cards and 1981 full-season standings throughout; a division leader's wild-card margin is measured with its own runner-up still in the pool (section 1c).
- `pipeline/fit.py` in-season form: log loss 0.321 out of sample against 0.295 here (2b); its intercept does not move with games left, so a club level with the cut line is given the same odds in April and in September.

