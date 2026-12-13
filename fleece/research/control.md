# Control: service time, years of club control, and what controlled seasons cost

Working code: `research/control.py`. Run `python3 research/control.py` from the project root (about 15 seconds); it rewrites this note, so every number below comes from the pinned raw data. Moves are type `T` rows of the Retrosheet transaction file, 1969-2020, one row per player per trade.

Rule assumptions taken from general knowledge, not read from the data: a service year is 172 days of a roughly 183-day season; six years of service bring free agency from the 1976-77 offseason on; salary arbitration comes at three years (two years through the 1986 season). The data can see the last two and agree: first free agencies step up at an estimate of 6.0 (section 1b), pay steps up at 3.0, and at 2.0 in 1985-86 (sections 1c and 4).

## 1. Service-time estimator

**Inputs** (all dated before the decision): debut date (`sources.people`), games / starts / plate appearances by completed season (stint file), season calendars (`sources.games`: the median club's first and last game).

**Rule** (`service_frame`, `service_entering`):

- *Debut season.* Service-year share available = days from debut to season's end / 172, capped at 1 (a shortened season counts in full). Multiply by the roster share below, computed over the club games left after the debut.
- *Roster share from games.* Non-pitchers: games / (club games x r), r = clip(0.15 x PA per game, 0.3, 0.8) - an everyday player (about 4 PA a game) is credited the whole window once he appears in 60% of the club's games, a bench player (2 PA a game) at 30%. Pitchers: (6 x starts + 3.5 x relief games) / club games / 0.85 - 23 starts or 40 relief games fill a 162-game season. Capped at 1.
- *Later seasons.* Under 2.5 years banked: credit = roster share (a short season is read as time in the minors). At 2.5 years or more: any season with a game = 1.0 (a short season is read as the injured list).
- *Wholly missed seasons* count 1.0 if he was credited at least 0.8 the season before or has 4+ years banked (a year on the injured list); otherwise 0.
- *Thresholds* carry a tolerance of 0.05 years (about nine days): free agency at an estimate of 5.95, arbitration at 2.95.

September call-ups need no special rule: the debut-date window gives them about 0.15, and later short stints are credited in proportion to games.

### 1a. How it was tuned

The data hold no service-time ground truth, so two indirect targets were used, each scored as the log-likelihood gain of a step at the rule's threshold. (A) Does 'estimate of six years' separate player-seasons that end in a first `Fg` in the filing window (1 October - 20 November) from those that do not (seasons 4-9 years after debut, 1977-2020, no earlier `Fg`/`R`)? (B) Does the estimate entering a season separate salaries above 1.5x the minimum (Lahman, 2000-2016, players 1-7 years after debut) - the arbitration step? The two pull in opposite directions on the injured-or-demoted question (A wants short early seasons credited in full, B does not). The shipped set came from coordinate descent on the two scores, each scaled by its own best value; a further re-tune moved the combined score by about 1%, so the simpler set was kept. The surface is flat near it, and the table shows what each rule is worth. Columns: files = share of those player-seasons ending in a first `Fg`; paid = share paid above 1.5x the minimum; the last three are the validation of 1b.

| variant | score A | score B | files, est 6+ | files, est under 6 | paid, est 3+ | paid, est under 2.6 | exact | late | early |
|---|---|---|---|---|---|---|---|---|---|
| tuned (shipped) | 540 | 3612 | 28.1% | 4.4% | 95.5% | 10.8% | 38.4% | 52.2% | 9.4% |
| naive: 1 per season played | 158 | 1775 | 19.3% | 7.1% | 69.0% | 7.4% | 8.0% | 91.2% | 0.8% |
| debut date only (every later season full) | 499 | 2658 | 24.3% | 3.3% | 82.4% | 9.3% | 30.0% | 67.1% | 2.9% |
| no 'established' rule (always games-based) | 456 | 3620 | 27.7% | 5.4% | 95.6% | 10.8% | 38.1% | 48.7% | 13.3% |
| established at 1.0 | 552 | 3294 | 27.1% | 3.9% | 90.8% | 9.9% | 36.1% | 57.4% | 6.6% |
| established at 4.0 | 498 | 3620 | 28.0% | 4.9% | 95.6% | 10.8% | 37.9% | 50.4% | 11.7% |
| no PA/G adjustment (40% of club games = full) | 549 | 3582 | 28.0% | 4.3% | 94.9% | 10.5% | 37.6% | 53.4% | 9.0% |
| near-full seasons rounded up (0.9) + everyday-regular route at 1.5 | 543 | 3597 | 27.9% | 4.3% | 95.0% | 10.6% | 38.2% | 53.4% | 8.4% |
| missed seasons never credited | 498 | 3646 | 27.8% | 4.9% | 96.2% | 11.1% | 37.1% | 51.0% | 11.8% |
| missed seasons credited at 1.0+ | 548 | 3532 | 28.1% | 4.3% | 94.5% | 10.5% | 38.3% | 52.7% | 9.0% |
| pitcher weights 5 / 2.5, full at 1.0 | 432 | 3303 | 27.3% | 5.3% | 96.4% | 14.7% | 35.4% | 46.6% | 18.0% |
| generous (all partial-season rules loosened) | 477 | 3018 | 25.7% | 4.6% | 87.0% | 9.4% | 32.2% | 64.0% | 3.8% |
| stingy (all partial-season rules tightened) | 173 | 3258 | 24.9% | 8.8% | 98.4% | 17.5% | 24.8% | 35.0% | 40.2% |

### 1b. Validation against first free agency

Validation players: debut 1972 or later; first `Fg` in the filing window of 1977-2021, at least five seasons after the debut season; never released before it; a regular in the season just ended (half the club's games, or a pitcher with 15 starts / 35 games per 162 - this screens out minor-league, outright and non-tender free agents). n = 1,190. Error = offseason of the first `Fg` minus the first offseason in which the estimate is at least 5.95.

| first Fg minus estimate (seasons) | players | share |
|---|---|---|
| 3+ early | 2 | 0.2% |
| -2 | 8 | 0.7% |
| -1 | 79 | 6.6% |
| +0 | 457 | 38.4% |
| +1 | 232 | 19.5% |
| +2 | 125 | 10.5% |
| +3 | 85 | 7.1% |
| +4 | 67 | 5.6% |
| +5 | 32 | 2.7% |
| 6+ late | 80 | 6.7% |
| estimate never reaches six years | 23 | 1.9% |

Exact 38%, late 52%, early 9%; within one season 65%. **The late tail is mostly not estimator error.** A player who reaches six years under a multi-year deal, or re-signs before filing, has no `Fg` that autumn: the tables below show that only a quarter to four in ten file in the autumn the estimate first clears six years. Early errors are the estimator's own (he was a free agent before the estimate allows), apart from a few non-service free agencies that pass the screen.

| era | players | exact | late_by_1 | late_by_2_or_more | early_or_never |
|---|---|---|---|---|---|
| 1977-89 | 215 | 33.0% | 23.7% | 38.6% | 4.7% |
| 1990-99 | 265 | 34.7% | 20.8% | 37.0% | 7.5% |
| 2000-09 | 301 | 37.5% | 19.3% | 33.6% | 9.6% |
| 2010-21 | 409 | 44.3% | 16.6% | 26.2% | 13.0% |

Share of at-risk regulars (no earlier `Fg` or release) whose season ends in a first `Fg`, by estimated service at season's end - the step at six years:

| estimated service after the season | player-seasons | first Fg that autumn | rate |
|---|---|---|---|
| 0 to 3 | 7322 | 56 | 0.8% |
| 3 to 4 | 2629 | 32 | 1.2% |
| 4 to 4.5 | 1286 | 22 | 1.7% |
| 4.5 to 5 | 916 | 15 | 1.6% |
| 5 to 5.25 | 673 | 13 | 1.9% |
| 5.25 to 5.5 | 376 | 18 | 4.8% |
| 5.5 to 5.75 | 381 | 24 | 6.3% |
| 5.75 to 5.95 | 273 | 27 | 9.9% |
| 5.95 to 6.15 | 442 | 107 | 24.2% |
| 6.15 to 6.3 | 250 | 63 | 25.2% |
| 6.3 to 6.5 | 239 | 85 | 35.6% |
| 6.5 to 7 | 554 | 208 | 37.5% |
| 7 to 7.5 | 549 | 148 | 27.0% |
| 7.5 to 8 | 336 | 85 | 25.3% |
| 8 to 10 | 1047 | 224 | 21.4% |
| 10 to 30 | 1133 | 228 | 20.1% |

The season in which the estimate first clears six years, by where it lands:

| estimate after that season | player-seasons | files that autumn | files a year later |
|---|---|---|---|
| 5.95 to 6.05 | 248 | 24.2% | 23.0% |
| 6.05 to 6.2 | 321 | 23.4% | 20.6% |
| 6.2 to 6.4 | 243 | 34.2% | 15.2% |
| 6.4 to 6.6 | 238 | 34.5% | 17.6% |
| 6.6 to 6.8 | 221 | 36.7% | 17.6% |
| 6.8 to 6.96 | 164 | 42.1% | 12.8% |

Reading: the filing rate is 1.7% at an estimate of 4-5 years, 6.7% at 5.25-5.95 and 36.9% at 6.3-7.0. If the excess just under the line is all under-credit, about 14% of the player-seasons the estimate puts at 5.25-5.95 have really reached six years. Just over the line (5.95-6.2) the filing rate is 24% against 36% further past it, and more of the just-over group file a year later. Read as over-credit, that is at most 35% of the just-over group - but it is confounded: a man who lands on exactly 6.0 debuted on opening day and never went down, the profile most often signed to a long deal. Over-credit cannot be separated from contracts with this data.

### 1c. Validation against the arbitration pay step

Share of salaried players paid more than 1.5x that season's minimum, by estimated service entering the season (Lahman salaries; n = player-seasons). Before 2000 clubs routinely paid pre-arbitration players well above the minimum, so only the 2000-16 column is a clean test of the three-year line; the 1985-86 column shows the two-year rule.

| estimated service entering the season | 1985-86 n | 1985-86 paid above | 1987-99 n | 1987-99 paid above | 2000-16 n | 2000-16 paid above |
|---|---|---|---|---|---|---|
| 0 to 0.5 | 132 | 5% | 1918 | 1% | 1343 | 6% |
| 0.5 to 1 | 50 | 34% | 675 | 8% | 946 | 4% |
| 1 to 1.5 | 74 | 81% | 840 | 37% | 1111 | 8% |
| 1.5 to 2 | 54 | 83% | 540 | 52% | 812 | 10% |
| 2 to 2.3 | 67 | 93% | 483 | 75% | 619 | 26% |
| 2.3 to 2.6 | 39 | 87% | 312 | 77% | 439 | 31% |
| 2.6 to 2.95 | 35 | 97% | 280 | 86% | 487 | 51% |
| 2.95 to 3.3 | 54 | 96% | 410 | 95% | 574 | 87% |
| 3.3 to 3.6 | 30 | 97% | 234 | 95% | 318 | 92% |
| 3.6 to 4 | 35 | 94% | 306 | 96% | 483 | 94% |
| 4 to 5 | 83 | 100% | 808 | 97% | 1134 | 97% |
| 5 to 6 | 85 | 99% | 688 | 97% | 1001 | 98% |
| 6 to 30 | 515 | 99% | 3211 | 97% | 4680 | 97% |

### 1d. How much the uncertain rules move the answer

Every traded major leaguer of the free-agency era re-classified with all the partial-season rules loosened at once, tightened at once, and with a naive count of seasons played. The first two are deliberate extremes, so they bound the error:

| 7,311 traded major leaguers, 1976-77 on | generous (all partial-season rules loosened) | stingy (all partial-season rules tightened) | naive: 1 per season played |
|---|---|---|---|
| same basis as shipped | 90.1% | 86.7% | 70.5% |
| flips between service basis and six-plus | 3.8% | 6.4% | 11.3% |
| flips between pre-arb and arb | 6.1% | 6.9% | 18.1% |
| seasons of control unchanged (both on service basis) | 69.6% | 57.6% | 6.9% |
| off by one season | 25.4% | 38.0% | 52.1% |
| off by two or more | 5.1% | 4.4% | 40.9% |

The seasons-of-control number is unchanged for 58%-70% of service-basis players even under the extremes, off by one for 25%-38% and off by two or more for about 5%. The true error rate cannot be measured here; it lies under those bounds, and the validation's early share (9%) is the one direct reading of under-credit. **Working figure, a judgment: plus or minus one season for roughly one service-basis player in five; two or more is rare.** The players at risk are those with up-and-down early seasons or a long injury before 2.5 years. A regular who came up and stayed is exact to the day from his debut date.

## 2. `control_years(pid, date)`

Returns `(seasons of control after the reference season, basis)`. The reference season is the season in progress, or the next season to be played when the date falls in the offseason (from the day after the last regular-season game, the reference season is next year's). The reference season itself is one more season, or part-season, of control. Prototypes: `control_years` (one player) and `classify_control` (batch).

| basis | when | seasons after the reference season | reads |
|---|---|---|---|
| `reserve` | date before 1976-11-01 | fixed at 6, a valuation horizon (below) | the date |
| `pre-arb` | service entering the reference season under 2.95 (1.95 through 1986) | ceil(5.95 - projected service at the end of the reference season) | service estimate |
| `arb` | service from there up to 5.95 | same formula | service estimate |
| `fa-contract` | service 5.95 or more | seasons until his next `Fg` or `R`, capped at 3 | his next Fg/R row - a later record (section 3) |
| `not-debuted` | no major-league game yet | 6: the clock has not started, so this is a floor | debut date |
| `unknown` | six-plus years and no later `Fg`/`R` in the file | none; flag it | - |

Projected service at the end of the reference season: for an offseason date, service entering + 1.0 (it assumes he spends the year in the majors); for an in-season date, service entering + credit to date + the rest of the calendar. Credit to date is the elapsed share of the season, times the roster share of his pre-trade stints (section 6) unless he is established. In 1976 a traded player whose next record is an `Fg` that November is treated as playing out his option: 0 seasons after.

**Reserve era.** Clubs held players for as long as they wanted them. For major leaguers traded 1960-1970 (n = 1,534; every following season through 1976 is still reserve-era):

| seasons after the reference season | share of his next-12-season positive WAR produced by then | same, counting only WAR for the acquiring club | still playing for the acquiring club that season |
|---|---|---|---|
| 1 | 24% | 38% | 44% |
| 2 | 43% | 61% | 23% |
| 3 | 58% | 76% | 13% |
| 4 | 70% | 84% | 7% |
| 5 | 78% | 89% | 4% |
| 6 | 85% | 93% | 2% |
| 8 | 93% | 97% | 1% |
| 10 | 98% | 99% | 1% |

Mean stay with the acquiring club after the reference season: 1.0 seasons. 45% of the player's later value was produced for that club; the rest went to clubs it later moved him to. **Recommendation:** present the basis as "Reserve clause: the club keeps him as long as it wants" and value 6 seasons after the reference season. 85% of the remaining twelve-year value and 93% of what acquiring clubs actually received fall inside that window, and it equals the most a modern club controls of a player on the day he debuts, so reserve-era and modern trades sit on one scale. There was no market wage to price against (section 4), so grade reserve-era trades on production alone.

## 3. Veterans: contract length from the next `Fg` / `R`

1,797 traded major leaguers had six-plus estimated years (free-agency era); 70 more have no later `Fg`/`R` at all. Seasons after the reference season until the next `Fg`/`R`:

| seasons after | traded in season | traded in offseason | all | ended by Fg | ended by R |
|---|---|---|---|---|---|
| 0 | 720 | 360 | 1080 | 908 | 172 |
| 1 | 173 | 176 | 349 | 226 | 123 |
| 2 | 78 | 88 | 166 | 103 | 63 |
| 3 | 33 | 63 | 96 | 58 | 38 |
| 4 | 17 | 31 | 48 | 34 | 14 |
| 5 | 7 | 18 | 25 | 18 | 7 |
| 6 | 5 | 11 | 16 | 11 | 5 |
| 7+ | 5 | 12 | 17 | 12 | 5 |
| All | 1038 | 759 | 1797 | 1370 | 427 |

- **In-season deals:** 69% of the 1,038 veterans traded in season were gone that same autumn (63% granted free agency, 7% released). Offseason deals: 47% of 759 had only the coming season left.
- A zero is safe: an `Fg` the same autumn cannot be produced by a later extension. Every longer number can be.

**Extension signal from salaries (1985-2016).** 381 of these moves have one or more seasons inferred and a Lahman salary in every season of the span (94% of those in range). A six-plus veteran has no arbitration raises, so a year-on-year salary change outside x0.67 to x1.5 inside the span marks a new contract that the next-`Fg` rule has silently absorbed:

| seasons inferred | moves | span contains a new contract | mean seasons inferred | mean seasons before the first new contract |
|---|---|---|---|---|
| 1 | 216 | 10% | 1.00 | 0.90 |
| 2 | 84 | 20% | 2.00 | 1.68 |
| 3 | 46 | 41% | 3.00 | 1.96 |
| 4+ | 35 | 43% | 5.14 | 3.17 |

The signal is a proxy and moves with the band (share of spans with a break):

| salary ratio band | all spans | 1 season inferred | 2 seasons | 3 or more |
|---|---|---|---|---|
| 0.80-1.25 | 36% | 23% | 42% | 65% |
| 0.67-1.50 | 19% | 10% | 20% | 42% |
| 0.50-2.00 | 6% | 4% | 5% | 14% |

A break at the first transition can also be an extension signed BEFORE the trade taking effect (known at the time), and an extension at level money leaves no break. Read these as order of magnitude: roughly one inferred span in ten is contaminated at one season, one in five at two, and about four in ten at three or more.

**Reference test.** *Reference from general knowledge, test only*: publicly reported contract status of well-known traded players, written from memory, used only to test the reconstruction and never as an input (`REFERENCE_CONTRACTS`). 'Inferred' is the uncapped number; 'shipped' is after the cap.

| basis the script assigned | exact | no Fg/R in file | too long | too short |
|---|---|---|---|---|
| arb | 12 | 0 | 1 | 2 |
| fa-contract | 26 | 0 | 6 | 7 |
| unknown | 0 | 5 | 0 | 0 |

| player | date | basis | inferred | shipped | reference | verdict | note |
|---|---|---|---|---|---|---|---|
| Alex Rodriguez | 2004-02-16 | fa-contract | 3 | 3 | 6 | too short | 10-yr deal 2001-10 with an opt-out after 2007 |
| Vernon Wells | 2011-01-21 | fa-contract | 2 | 2 | 3 | too short | 7-yr deal 2008-14; released with a year left |
| Adrian Gonzalez | 2012-08-25 | fa-contract | 5 | 3 | 6 | too short | 7-yr deal 2012-18; released with a year left |
| Carl Crawford | 2012-08-25 | fa-contract | 4 | 3 | 5 | too short | 7-yr deal 2011-17; released mid-deal |
| Zack Greinke | 2010-12-19 | arb | 0 | 0 | 1 | too short | 4-yr deal 2009-12 (runs past six years of service) |
| Roy Halladay | 2009-12-16 | fa-contract | 3 | 3 | 0 | too long | one year left; a 3-yr extension was signed as part of the trade (3 with it) |
| Giancarlo Stanton | 2017-12-11 | unknown |  |  | 9 | no Fg/R in file | 13-yr deal 2015-27 with an opt-out after 2020 |
| Prince Fielder | 2013-11-20 | fa-contract | 3 | 3 | 6 | too short | 9-yr deal 2012-20; career ended by injury, released |
| Ian Kinsler | 2013-11-20 | fa-contract | 4 | 3 | 3 | too long | 5-yr deal 2013-17 plus a 2018 club option (exercised) |
| Scott Rolen | 2008-01-14 | fa-contract | 4 | 3 | 2 | too long | 8-yr deal 2003-10; extended by his next club before filing |
| Jake Peavy | 2009-07-31 | fa-contract | 5 | 3 | 3 | too long | extension 2010-12 plus 2013 option; extended again before filing |
| Mark McGwire | 1997-07-31 | unknown |  |  | 0 | no Fg/R in file | walk year; extended by the acquiring club in September |
| Jose Reyes | 2012-11-19 | fa-contract | 3 | 3 | 4 | too short | 6-yr deal 2012-17; released mid-deal |
| Troy Tulowitzki | 2015-07-28 | fa-contract | 3 | 3 | 5 | too short | deal through 2020; released with two years left |
| Cole Hamels | 2015-07-31 | fa-contract | 4 | 3 | 3 | too long | 6-yr deal 2013-18 plus a 2019 option (exercised) |
| Justin Verlander | 2017-08-31 | fa-contract | 4 | 3 | 2 | too long | deal through 2019; extended in March 2019 |
| Robinson Cano | 2018-12-03 | unknown |  |  | 4 | no Fg/R in file | 10-yr deal 2014-23 |
| Paul Goldschmidt | 2018-12-05 | unknown |  |  | 0 | no Fg/R in file | walk year (2019); extended in March 2019 |
| Evan Longoria | 2017-12-20 | unknown |  |  | 4 | no Fg/R in file | deal through 2022 |
| Yoenis Cespedes | 2015-07-31 | arb | 2 | 2 | 0 | too long | walk year by contract clause (short of six years of service) |
| Justin Upton | 2013-01-24 | arb | 0 | 0 | 2 | too short | 6-yr deal 2010-15 (runs past six years of service) |

The list over-samples famous long contracts, so its error rate is not the population's. What it shows: walk years are right (13 of 14 on this basis; the miss is an extension signed as part of the trade). Errors run both ways: too long when the acquiring club extended him before he filed (6), too short when he was released mid-contract or opted out (7). And the service basis protects walk-year players short of six years from the worst case (Piazza 1998: seven seasons by the next-`Fg` rule, zero by service).

**Recommended rule.** For six-plus veterans: seasons after the reference season = min(seasons to the next `Fg`/`R`, 3); `unknown` when there is no later `Fg`/`R`. The cap binds on 106 rows (5.9% of the basis). It limits how much of a post-trade extension can leak in, and years four and later of a veteran contract carry little surplus either way.

**Is the residual noise acceptable?** For 0 and 1 seasons, yes: that is 80% of the basis; the zero is exact and the one is wrong about one time in ten (4% to 23% across the bands above). For 2 and 3+ it is not good enough to ship unmarked: 368 rows in 320 trades (6.8% of all trades), of which 202 rows in 184 trades are 3+. Options: (a) keep those trades out of the daily pool; (b) hand-check the contract for the ones that make the pool, a few hundred lookups at most; (c) ship with the cap and an 'approximate' flag, accepting an error of a season or more on roughly a third of them.

The 70 unknowns: still without an Fg/R when the file ends (reference season 2015 or later): 11; career ended with no Fg/R on file: 59. Do not back-fill them from his last game: that is his future, not his contract.

**The service basis on the same footing** (a league-wide diagnostic, not an input): traded players on the service basis, reference season through 2014. Seasons that actually passed before the next `Fg`/`R`, against the estimate:

| he left | arb / Fg Oct-Nov | arb / Fg Dec-Mar | arb / Fg in season | arb / released | arb / no Fg/R on file | pre-arb / Fg Oct-Nov | pre-arb / Fg Dec-Mar | pre-arb / Fg in season | pre-arb / released | pre-arb / no Fg/R on file |
|---|---|---|---|---|---|---|---|---|---|---|
| 3+ sooner | 6 | 0 | 0 | 27 | 0 | 614 | 118 | 38 | 435 | 0 |
| 2 sooner | 55 | 40 | 7 | 103 | 0 | 124 | 63 | 17 | 136 | 0 |
| 1 sooner | 121 | 83 | 6 | 133 | 0 | 91 | 57 | 7 | 84 | 0 |
| as estimated | 436 | 36 | 2 | 104 | 0 | 190 | 19 | 1 | 49 | 0 |
| 1 later | 156 | 2 | 0 | 39 | 0 | 126 | 1 | 2 | 19 | 0 |
| 2 later | 69 | 0 | 0 | 18 | 0 | 64 | 1 | 0 | 10 | 0 |
| 3+ later | 133 | 0 | 0 | 60 | 0 | 91 | 0 | 0 | 27 | 0 |
| no Fg/R on file | 0 | 0 | 0 | 0 | 101 | 0 | 0 | 0 | 0 | 501 |

Control is an option, not a forecast: most traded pre-arbitration players are let go before the six years are up. On the arbitration basis, 'later' rows are deals that ran past six years (or over-credit); 'sooner' with an October-November `Fg` is under-credit or outright free agency; a December-March `Fg` is a non-tender.

## 4. What controlled seasons cost

Market rate of a season = total salary / total positive WAR of players entering it with six or more estimated years (Lahman salaries; a paid player with no WAR row counts with zero). Share(class) = class salary / (rate x class positive WAR). Class = whole years of estimated service entering the season.

| seasons | class 0 | class 1 | class 2 | class 3 | class 4 | class 5 |
|---|---|---|---|---|---|---|
| 1985-86 (arbitration at two years) | 0.14 | 0.15 | 0.35 | 0.41 | 0.44 | 0.61 |
| 1987-99 | 0.19 | 0.15 | 0.19 | 0.42 | 0.63 | 0.80 |
| 2000-16 | 0.14 | 0.10 | 0.12 | 0.28 | 0.43 | 0.62 |
| 1987-2016 pooled | 0.15 | 0.11 | 0.13 | 0.30 | 0.47 | 0.65 |

Intervals from a bootstrap that resamples whole seasons, and the spread of single-season values:

| service class | 2000-16, 90% interval | 1987-99, 90% interval | single seasons 1987-2016, min-max |
|---|---|---|---|
| class 0 | 0.13-0.16 | 0.17-0.21 | 0.11-0.39 |
| class 1 | 0.09-0.11 | 0.15-0.16 | 0.08-0.20 |
| class 2 | 0.11-0.13 | 0.18-0.21 | 0.09-0.30 |
| class 3 | 0.25-0.30 | 0.39-0.46 | 0.19-0.61 |
| class 4 | 0.40-0.47 | 0.60-0.67 | 0.33-0.82 |
| class 5 | 0.59-0.66 | 0.73-0.87 | 0.49-0.98 |

Pre-arbitration pay is close to flat rather than proportional to production, so a multiple of the minimum is the better model for classes 0-2. Median salary as a multiple of that season's minimum (the 3rd percentile of listed salaries):

| seasons | class 0 | class 1 | class 2 | class 3 | class 4 | class 5 |
|---|---|---|---|---|---|---|
| 1985-86 (arbitration at two years) | 1.00 | 2.02 | 3.50 | 5.42 | 8.50 | 10.01 |
| 1987-99 | 1.00 | 1.40 | 2.16 | 5.50 | 8.00 | 10.16 |
| 2000-16 | 1.01 | 1.04 | 1.17 | 4.65 | 7.36 | 10.05 |
| 1987-2016 pooled | 1.00 | 1.13 | 1.55 | 4.86 | 7.58 | 10.10 |

Player-seasons behind each cell:

| seasons | class 0 | class 1 | class 2 | class 3 | class 4 | class 5 | six-plus |
|---|---|---|---|---|---|---|---|
| 1985-86 (arbitration at two years) | 179 | 125 | 150 | 117 | 82 | 84 | 540 |
| 1987-99 | 2624 | 1408 | 1134 | 907 | 821 | 693 | 3298 |
| 2000-16 | 2268 | 1961 | 1650 | 1329 | 1153 | 1017 | 4783 |
| 1987-2016 pooled | 4892 | 3369 | 2784 | 2236 | 1974 | 1710 | 8081 |

Market rate among six-plus players:

| season | 1985 | 1987 | 1989 | 1991 | 1993 | 1995 | 1997 | 1999 | 2001 | 2003 | 2005 | 2007 | 2009 | 2011 | 2013 | 2015 | 2016 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| $ million per positive WAR | 0.47 | 0.51 | 0.58 | 1.12 | 1.41 | 1.64 | 1.53 | 2.07 | 3.00 | 3.32 | 3.45 | 4.37 | 4.92 | 5.94 | 5.71 | 7.15 | 7.86 |

Rough check outside 1985-2016 with the salary column of the WAR file (partial, non-random coverage; not for fitting):

| seasons, B-Ref salary column | class 0 | class 1 | class 2 | class 3 | class 4 | class 5 |
|---|---|---|---|---|---|---|
| 1977-84 (15-30% of players covered) | 0.19 | 0.17 | 0.28 | 0.41 | 0.55 | 0.88 |
| 1985-86 | 0.14 | 0.16 | 0.34 | 0.43 | 0.46 | 0.61 |
| 2000-16 | 0.14 | 0.10 | 0.12 | 0.28 | 0.44 | 0.63 |
| 2017-19 (about 60% covered) | 0.11 | 0.07 | 0.11 | 0.23 | 0.35 | 0.49 |

**Recommendation.** Use the era rows as the constants: 2000-16 for reference seasons 2000 on, 1987-99 for 1987-1999, and the 1985-86 row (where class 2 is already an arbitration year) for 1977-1986. Arbitration-class shares fell by a quarter to a third between the two modern eras, so one pooled number would misprice both; the rough 2017-19 check suggests they kept falling, so the 2000-16 row may overstate arbitration cost for the last few seasons of the game. The 1985-86 row rests on two seasons and 1977-84 has no usable salary data: treat costs before 1985 as approximate. Before the 1976-77 offseason there is no market rate to take a share of.

## 5. Counts by basis (trades 1969-2020)

4,716 trades, 12,830 player rows: 8,778 had already debuted, 1,915 debuted later, 2,137 never did (name only). 21 rows have an incomplete date (day unknown is read as the 15th, month unknown as an offseason date).

| traded major leaguers | arb | fa-contract | pre-arb | reserve | unknown | All |
|---|---|---|---|---|---|---|
| 1960s | 0 | 0 | 0 | 219 | 0 | 219 |
| 1970s | 208 | 163 | 214 | 1245 | 10 | 1840 |
| 1980s | 473 | 375 | 710 | 0 | 13 | 1571 |
| 1990s | 395 | 373 | 749 | 0 | 15 | 1532 |
| 2000s | 456 | 446 | 860 | 0 | 19 | 1781 |
| 2010s | 459 | 426 | 834 | 0 | 10 | 1729 |
| 2020s | 33 | 17 | 53 | 0 | 3 | 106 |
| All | 2024 | 1800 | 3420 | 1464 | 70 | 8778 |

Seasons of control after the reference season, traded major leaguers:

| basis | 0 | 1 | 2 | 3 | 4 | 5 | 6 | unknown | All |
|---|---|---|---|---|---|---|---|---|---|
| arb | 595 | 597 | 638 | 184 | 10 | 0 | 0 | 0 | 2024 |
| fa-contract | 1083 | 349 | 166 | 202 | 0 | 0 | 0 | 0 | 1800 |
| pre-arb | 0 | 0 | 0 | 572 | 903 | 1520 | 425 | 0 | 3420 |
| reserve | 0 | 0 | 0 | 0 | 0 | 0 | 1464 | 0 | 1464 |
| unknown | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 70 | 70 |
| All | 1678 | 946 | 804 | 958 | 913 | 1520 | 1889 | 70 | 8778 |

Trades with at least one player on each basis: arb 1,624, fa-contract 1,518, pre-arb 2,452, reserve 615, unknown 70 (of 4,525 trades that include a major leaguer). 94 of the reserve rows are 1976 trades, made when the end of the reserve system was in sight but before the first free-agent class; 3 of them are caught by the option-year rule. Present 1976 with care.

## 6. "This season to date" from stints

The WAR file has one row per player-season-club stint, in playing order. For a move dated inside a season, `pre_trade_stints(pid, date, from_team, to_team)` returns k: stints 1..k are the season to date. Rule, in order:

- A: the from-club's stint is immediately followed by the to-club's stint. k is that from-stint.
- B: he played for the from-club but not afterwards for the to-club. k is his last from-stint.
- C: he played for the to-club but not before it for the from-club (he was in its minors). k is the stint before his first to-stint, usually 0.
- D: no stints at all that season. k = 0.

Then a calendar check: the from-stint's games may not exceed the games the from-club had played before the date, nor the to-stint's the games the to-club had left. For offseason moves the season to date is empty and the last completed season is the form line.

All 3,961 in-season trades of players who had debuted, 1969-2020:

| case | moves | share |
|---|---|---|
| A  from-stint then to-stint, adjacent | 2988 | 75.4% |
| C  played for to-club only (was in from-club's minors) | 388 | 9.8% |
| D  no stints at all that season | 338 | 8.5% |
| B  played for from-club only | 218 | 5.5% |
| ?  stints that season, but for neither club | 19 | 0.5% |
| ?  to-club stint comes BEFORE from-club stint | 8 | 0.2% |
| ?  both clubs, another club in between | 2 | 0.1% |

Ambiguous: 29 of 3,961 (0.7%); the calendar check fails on 2 more. 81% of in-season moves have major-league stats to date. The rest were in the minors, so the card has no current-season line for them. One limit the rule cannot see: under case B, a player sent to the to-club's minors who came back to the from-club later the same season would have his whole from-stint counted as 'to date', because the file splits stints by club, not by date. Flag ambiguous and failed rows rather than guessing.

## 7. What is knowable on the decision date

- Debut date, and games / starts / PA of completed seasons: public record on the date. The estimator reads only seasons before the reference season; for an in-season move it adds only the stints that ended at or before the move.
- Season calendar: the schedule is published before the season. For 1972, 1981, 1994, 1995 and 2020 the script uses the season as played and scales it to one full year. A trade made before a stoppage would have assumed a normal calendar; the only number that moves is a rookie's projected service for that season, by at most about 0.15 years. Whether strike days earned service is a rule question the data cannot answer: if they did, a mid-1994 debutant is under-credited by up to that much.
- Reserve or free-agency era: the date itself.
- Next `Fg`/`R` for six-plus veterans: NOT knowable on the date. It stands in for the contract's known end date and is wrong when the contract changed after the trade (section 3 measures how often). It is the only input here that reads the move's own future.
- Salary shares and the service-estimator constants: league-wide fits on 1977-2021 seasons. No single move drives them, but they are fit on the same seasons the game draws from.
- A not-yet-debuted player who has an id rather than a bare name is one who later reached the majors. The basis does not use that: named-only minor leaguers get the same 'not-debuted, six seasons' answer.

## 8. Constants

`fitted_constants()` returns these (plus the yearly market rate). Service-estimator parameters carry the `svc_` prefix; `share_<era>_class<k>` is salary as a share of the market rate; `x_min_<era>_class<k>` is the median pre-arbitration salary as a multiple of the minimum.

```json
{
 "svc_year_days": 172,
 "svc_c_pa": 0.15,
 "svc_r_min": 0.3,
 "svc_r_max": 0.8,
 "svc_w_start": 6.0,
 "svc_w_relief": 3.5,
 "svc_theta_pit": 0.85,
 "svc_full_at": 1.0,
 "svc_k_established": 2.5,
 "svc_k_est_prev": 99.0,
 "svc_reg_hit": 0.7,
 "svc_reg_gs": 0.15,
 "svc_reg_rel": 0.3,
 "svc_k_gap": 4.0,
 "svc_k_gap_prev": 0.0,
 "svc_gap_prev_credit": 0.8,
 "svc_fa_years": 6.0,
 "svc_fa_tol": 0.05,
 "arb_years": 3.0,
 "arb_years_through_1986": 2.0,
 "free_agency_start": "1976-11-01",
 "reserve_value_seasons": 6,
 "fa_contract_cap": 3,
 "not_debuted_seasons": 6,
 "share_1985_86_class0": 0.137,
 "share_1985_86_class1": 0.15,
 "share_1985_86_class2": 0.348,
 "share_1985_86_class3": 0.409,
 "share_1985_86_class4": 0.442,
 "share_1985_86_class5": 0.605,
 "x_min_1985_86_class0": 1.0,
 "x_min_1985_86_class1": 2.02,
 "x_min_1985_86_class2": 3.5,
 "share_1987_99_class0": 0.185,
 "share_1987_99_class1": 0.155,
 "share_1987_99_class2": 0.194,
 "share_1987_99_class3": 0.421,
 "share_1987_99_class4": 0.632,
 "share_1987_99_class5": 0.798,
 "x_min_1987_99_class0": 1.0,
 "x_min_1987_99_class1": 1.4,
 "x_min_1987_99_class2": 2.16,
 "share_2000_16_class0": 0.144,
 "share_2000_16_class1": 0.1,
 "share_2000_16_class2": 0.122,
 "share_2000_16_class3": 0.277,
 "share_2000_16_class4": 0.435,
 "share_2000_16_class5": 0.622,
 "x_min_2000_16_class0": 1.01,
 "x_min_2000_16_class1": 1.04,
 "x_min_2000_16_class2": 1.17,
 "share_1987_2016_class0": 0.152,
 "share_1987_2016_class1": 0.108,
 "share_1987_2016_class2": 0.132,
 "share_1987_2016_class3": 0.298,
 "share_1987_2016_class4": 0.466,
 "share_1987_2016_class5": 0.651,
 "x_min_1987_2016_class0": 1.0,
 "x_min_1987_2016_class1": 1.13,
 "x_min_1987_2016_class2": 1.55
}
```

