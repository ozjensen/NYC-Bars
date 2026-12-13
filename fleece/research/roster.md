# The club depth chart: what it is and the evidence behind it

Working code: `pipeline/roster.py` (the chart; decision side, never sees a result), `pipeline/roster_fit.py` (fits its constants; fitting side), `research/roster.py` (this study). Run `python research/roster.py` from the project root to rebuild every number here from the raw data; it rewrites this file. Nothing below is typed in by hand except the wording and the list of which famous moves to show.

Constants: the constants in `pipeline/constants.json` (key `roster`) are exactly the ones fitted and printed in this report (checked by this run).

## The short version

**What was built.** For any club on any date from 1969: who was in the organisation that morning, who has first claim on each position, how each position and unit ranks in the league that day, and what adding or removing players is worth to that club in particular, next to the old club-blind figure. Sections 9 and 10 show fifteen charts and ten trades.

**The chart never sees its own future.** It reads completed seasons, and moves and debuts dated before the day. `tests/test_roster.py` proves it the hard way: it destroys everything dated on or after a sample of winter, spring and mid-season dates, rebuilds every club's chart and the value of that day's real trades, and requires identical answers (and it checks that a planted leak is caught).

**What the evidence says, plainly.**

1. *Who is on the club* is solid. Of the men who went on to play real time for a club, the chart names 99.8% in winter, 99.8% in spring and 99.8% in mid-season, the same in every decade (worst cell 99.7%). Its weak side is ghosts: 28% of the names on a winter chart (22% in mid-season) did not play for the club that season or the next, but they hold only 9% (winter) to 5% (mid-season) of its projected wins.
2. *Where a club is strong or weak* is the chart's real gain. Out of sample it explains 23% of the spread between clubs at a position against 18% for adding up projections. For a club's total it adds almost nothing (39% against 37%), and for bullpens nothing predicts much (3%).
3. *Roster fit is real for hitters, and small.* When a club brings in an established hitter where it already has one, the cost the chart predicts shows up: -1.03 ± 0.43 wins per win of predicted cost (95% interval -1.96 to -0.08; -1 would be exact, 0 would mean no such thing as fit), on 1376 winter acquisitions, out of sample. But the cost averages 0.23 wins on a 1.92-win player. About half of it shows in the newcomer's own line and the rest in the line of the man he pushes aside; a real regular pushed to the bench still gives his club about 83% of his projection (98 cases).
4. *For starting pitchers the evidence is against a cost of crowding* (+2.40 ± 1.01, the wrong sign), *and for relievers it is too weak to use* (-2.08 ± 1.16, interval -4.96 to +0.48). So the blended figure counts pitchers the old way.
5. *In mid-season the roster is known but the squeeze cannot be tested*, because the data are season totals: what the incumbent did after a July date cannot be separated from what he did before it. The winter result is carried over as an assumption, and said to be one.

**The fitted constants** (`pipeline/constants.json`, key `roster`):

| constant | value | what it is |
|---|---|---|
| lineup weights | 1.00, 0.74, 0.51; rest 0.24 | share of his projection counted for a first-, second-, third-string hitter and anyone further down |
| rotation weights | 1.00, 1.00, 0.97, 0.97, 0.88, 0.75, 0.73, 0.73, 0.62, 0.40; rest 0.08 | the same for starters, by place in the queue |
| bullpen weights | 1.00, 1.00, 1.00, 0.89, 0.89, 0.89, 0.89, 0.64, 0.64, 0.64; rest 0.63 | the same for relievers |
| off position | 0.85 | share of his projection a hitter keeps at a position he has not played, or at DH |
| fade | lineup 1.00, 0.82, 0.65; rotation 1.00, 0.74, 0.62; bullpen 1.00, 0.55, 0.44 | how much of a chart's edge is still there this season, next, and the one after |
| squeeze | lineup 1.00; rotation 0.00; bullpen 0.00 | whether the cost of crowding a unit counts in the blend (1 where the record shows it, 0 where it does not) |

## 1. Who is on a club: `members(team, date)`

**The rule.** Start from the club each man last played for in a completed season. Walk his transactions forward to the date: a trade, purchase, waiver claim, draft pick or signing moves him; a release or a grant of free agency takes him off every club until somebody signs him. A transaction dated only to the month counts from the first of the next month, one dated only to the year from that Opening Day. A man who debuted earlier this season belongs to the club he debuted with. A man who has died is on no club. A man with no big-league game for 2 full seasons and no move on record since is dropped as stale. Nothing dated on or after the chart's date is read.

**The check.** Three dates around every season from 1970 to 2019: 15 December before it (winter), 20 March (spring), 1 July (mid-season; not in 1981 or 1994). *Recall*: of the men who went on to play real time for the club that season (50 plate appearances or 20 innings), were already big leaguers on the date, had not yet left, and were not acquired later, how many does `members()` name? *Ghosts*: of the men it names, how many did not play for the club in that season or the next? Ghosts are counted two ways: by head, and by their share of the club's projected wins (a ghost who projects for nothing does not bend a chart).

### 1a. All seasons, by time of year

| time of year | club-dates | members per club | men expected | found | recall | recall, weighted by playing time | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|---|---|---|---|
| winter | 1384 | 38.5 | 31567 | 31492 | 99.8% | 99.9% | 28.0% | 9.1% |
| spring | 1384 | 43.6 | 35573 | 35497 | 99.8% | 99.9% | 27.2% | 7.4% |
| mid-season | 1330 | 46.2 | 38718 | 38649 | 99.8% | 99.9% | 21.7% | 5.4% |

### 1b. By decade and time of year

| decade | time of year | men expected | recall | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|---|
| 1970s | winter | 5522 | 99.7% | 30.1% | 9.2% |
| 1970s | spring | 5722 | 99.7% | 27.6% | 7.5% |
| 1970s | mid-season | 6479 | 99.7% | 22.3% | 5.0% |
| 1980s | winter | 5882 | 99.7% | 28.3% | 9.2% |
| 1980s | spring | 6368 | 99.7% | 24.7% | 7.2% |
| 1980s | mid-season | 6487 | 99.8% | 18.9% | 4.8% |
| 1990s | winter | 6231 | 99.7% | 26.7% | 9.2% |
| 1990s | spring | 7043 | 99.8% | 23.9% | 6.8% |
| 1990s | mid-season | 7276 | 99.8% | 18.9% | 4.9% |
| 2000s | winter | 6752 | 99.8% | 29.1% | 10.1% |
| 2000s | spring | 8026 | 99.9% | 29.7% | 8.0% |
| 2000s | mid-season | 8995 | 99.9% | 24.0% | 6.4% |
| 2010s | winter | 7180 | 99.8% | 25.9% | 8.1% |
| 2010s | spring | 8414 | 99.9% | 28.8% | 7.2% |
| 2010s | mid-season | 9481 | 99.9% | 22.9% | 5.8% |

The worst cell of the table has recall 99.7%. Recall does not depend on the decade or the time of year.

### 1c. The one judgement call: how long a man may be out of sight

A man who has not played in the majors for a while is usually in the minors, hurt or retired, and the file does not say which. Keep him and the chart collects ghosts; drop him and it misses the men who come back.

| dropped after this long without a game or a move | recall | men missed | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|
| 1 season | 98.24% | 1865 | 20.3% | 6.2% |
| 2 seasons (used) | 99.79% | 220 | 25.5% | 7.3% |
| 3 seasons | 99.95% | 49 | 29.5% | 8.1% |

### 1d. Why men are missed

220 misses in 105858 expected men, over the three dates:

| cause | misses | examples |
|---|---|---|
| dropped as stale: no big-league game for two full seasons and no move on record, then he came back | 216 | Paul Ratliff (Minnesota Twins, 1970); Julio Navarro (Atlanta Braves, 1970); Fred Norman (Los Angeles Dodgers, 1970) |
| the file shows him released or made a free agent and never shows the club re-signing him | 3 | Ray Culp (Boston Red Sox, 1973); Larry Brown (Texas Rangers, 1974); Bill Scherrer (Cincinnati Reds, 1987) |
| he had died before the date (the chart is right to leave him off) | 1 | Darryl Kile (St. Louis Cardinals, 2002) |

### 1e. Where ghosts come from (spring charts)

Of 60281 members named on spring charts, 16411 (27.2%) did not play for the club that season or the next. They hold 7.4% of the projected wins. By what the record later shows:

| what became of him | ghosts | share of all members | share of projected wins |
|---|---|---|---|
| released or left as a free agent later (the move is dated after the chart) | 7065 | 11.7% | 2.94% |
| never played in the majors again (retired, hurt or sent down for good) | 6215 | 10.3% | 2.25% |
| traded, sold or lost on waivers later (the move is dated after the chart) | 2794 | 4.6% | 1.94% |
| no game for two seasons, then moved on | 295 | 0.5% | 0.22% |
| played for the club again, but more than a season later | 22 | 0.0% | 0.01% |
| played elsewhere later; his departure is not in the file | 20 | 0.0% | 0.01% |

Most ghosts are fringe men who were still the club's property and were cut or sent down for good; nothing dated before the chart says so. The ghosts that matter are the few good players who never played again. The five largest on spring charts: Tim Naehring (Boston Red Sox, spring 1998, projected 2.3); Jarrod Parker (Oakland Athletics, spring 2014, projected 2.3); Mike Sirotka (Toronto Blue Jays, spring 2001, projected 2.1); Brian Holman (Seattle Mariners, spring 1992, projected 2.0); Kirby Puckett (Minnesota Twins, spring 1996, projected 1.9). A retirement or a career-ending injury is not in the transaction file as a dated event before the fact, so the chart cannot know it. **This is a limit, not a bug:** such a man stays on the chart until the staleness rule drops him.

### 1f. What was found and fixed

- **Free-agent compensation picks** (transaction type `Fc`, 1982-85) were not read as arrivals, so a man taken that way was missing from his new club and a ghost on his old one. Now read. A test covers the case.
- **Voided deals** (`Tv`, `Pv`, `Wv`) were checked against the file's own description: the row records the player going back, so it is read as a move to the club named. A test covers a voided purchase.
- **Month-only and year-only dates** are counted from the first day they are certainly in the past (the first of the next month; that Opening Day). A test covers a month-only date.
- **Deaths** come from the Lahman People table by date. A test covers one.
- The remaining misses (table 1d) are men the file itself loses track of. They cannot be fixed with data dated before the chart without guessing.

## 2. Roles and positions

**Role.** Hitter, starter or reliever comes from the pipeline's own reading of the last completed seasons (`players.py`): a pitcher who started at least half his games is a starter.

**Positions a hitter may be given at full value.** His main position, and any position where he has at least 15 games and 10% of his games in the field over the last 3 completed seasons. This is a stated rule, not a fitted one.

**Positions at a discount.** One step down the defensive spectrum from a position he has played, and designated hitter for anybody. The steps allowed: SS to 2B or 3B; 2B to 3B; 3B to 1B; CF to LF or RF; LF to RF or 1B; RF to LF or 1B; C to 1B. The discount is fitted in section 3 (0.85 of his projection).

**The deal.** The nine (or eight) best are placed to maximise projected wins, each man at one position; then the best backups from who is left; then a third string.

### 2a. Did the first-string man play where the chart put him?

Every club's chart on Opening Day morning, 1969-2019 (1408 club-seasons), against that season's games by position.

| the chart gave him | men | played for the club that season | of those: it was his most-played position | of those: share of his playing time spent there | share of the club's playing time at the position that he took |
|---|---|---|---|---|---|
| a position he had played | 11280 | 96.0% | 81.2% | 79.3% | 51.0% |
| a position down the spectrum | 401 | 91.8% | 23.4% | 23.4% | 10.7% |
| designated hitter (had not been one) | 234 | 86.3% | 10.4% | 13.7% | 5.8% |
| all first-string men | 11915 | 95.7% | 78.1% | 77.0% | 48.7% |

The chart is a statement about who has the first claim on a position, not a forecast of who plays every day: the last column is what the weights in section 3 have to absorb.

### 2b. How often does a man play a position the rule did not give him?

Games in the field that season by the hitters on Opening Day charts, split by what the rule said about the man and the position beforehand.

| position | games | by men who had played it (full value) | by men one step up the spectrum (discount) | by men the rule would not put there |
|---|---|---|---|---|
| C | 243758 | 98.8% | 0.0% | 1.2% |
| 1B | 247919 | 83.7% | 13.8% | 2.4% |
| 2B | 238630 | 88.1% | 7.6% | 4.4% |
| 3B | 243046 | 85.8% | 10.5% | 3.7% |
| SS | 235854 | 93.8% | 0.0% | 6.2% |
| LF | 259148 | 77.7% | 15.2% | 7.1% |
| CF | 240477 | 86.5% | 0.0% | 13.5% |
| RF | 251764 | 79.8% | 15.7% | 4.5% |
| all | 1960596 | 86.6% | 8.0% | 5.4% |

The commonest moves to a new position (by the man's main position; a utility man can reach a position through any position he has played, so the last column is about the main position only):

| main position to new position | games | share of all new-position games | allowed by the spectrum from his main position |
|---|---|---|---|
| CF to RF | 19267 | 7.4% | yes |
| RF to LF | 17796 | 6.8% | yes |
| CF to LF | 17597 | 6.7% | yes |
| LF to RF | 17043 | 6.5% | yes |
| SS to 2B | 15895 | 6.1% | yes |
| LF to CF | 12952 | 4.9% | no |
| SS to 3B | 12368 | 4.7% | yes |
| 2B to 3B | 11825 | 4.5% | yes |
| RF to CF | 11254 | 4.3% | no |
| 3B to 1B | 10790 | 4.1% | yes |
| 3B to 2B | 8444 | 3.2% | no |
| 2B to SS | 8277 | 3.2% | no |
| LF to 1B | 8074 | 3.1% | yes |
| RF to 1B | 5711 | 2.2% | yes |

### 2c. Does the exact rule matter?

The rule is stated, not fitted, so it was checked for sensitivity instead: every Opening Day chart redone under four other rules, each scored out of sample exactly as in section 5 (share of the spread between clubs that the chart explains).

| rule | any single position, this season | any single position, next season | centre field | shortstop | whole club |
|---|---|---|---|---|---|
| the rule as shipped | 23.02% | 13.13% | 20.09% | 29.10% | 38.63% |
| also allow moves UP the spectrum (LF or RF to CF, 2B to SS, 3B to 2B) | 22.87% | 13.09% | 20.02% | 28.47% | 38.66% |
| no moves to a new position at all (except to DH) | 22.96% | 13.03% | 20.45% | 29.09% | 38.66% |
| 5 games are enough to be trusted at a position | 23.02% | 13.05% | 19.86% | 29.05% | 38.65% |
| 40 games are needed | 23.01% | 13.07% | 20.00% | 29.41% | 38.63% |

It does not. No version is better or worse by more than a fraction of a point, so the plain rule stays. In particular, letting corner outfielders play centre and second basemen play short (which table 2b shows clubs do) does not help the chart say what a club will get there.

### 2d. The designated hitter

Games at designated hitter per club, from the appearance file, and whether the chart gives the league a DH slot.

| season | AL: DH games per club | AL chart has a DH | NL: DH games per club | NL chart has a DH |
|---|---|---|---|---|
| 1972 | 0 | no | 0 | no |
| 1973 | 193 | yes | 0 | no |
| 1985 | 197 | yes | 0 | no |
| 1996 | 185 | yes | 0 | no |
| 1997 | 182 | yes | 9 | no |
| 2010 | 174 | yes | 8 | no |
| 2019 | 167 | yes | 12 | no |
| 2020 | 68 | yes | 70 | no |
| 2021 | 164 | yes | 11 | no |
| 2022 | 182 | yes | 185 | yes |
| 2023 | 179 | yes | 181 | yes |

The National League's few DH games from 1997 are interleague games in American League parks: no slot. **Judgement call:** the 2020 National League played with a DH, but the rule was announced after that winter's decisions were made and the game asks no in-season 2020 question, so the 2020 NL chart has no DH slot.

## 3. Question 1: how much does each place on the chart count?

The chart has to turn a list of men into a number for each position and unit. The question is how much of each man's projection to count, given where he stands. Three ways of asking the data were tried. They do not agree in every detail, and the differences decided the design.

Data: every club's chart on Opening Day morning, 1969-2019 (1408 club-seasons), built only from what was known that morning, set beside what the club then got. A club-season of a position player is split over the positions he played in proportion to games; a pitcher's between rotation and bullpen in proportion to estimated outs in each role. All figures are wins above replacement in 162-game seasons. A '±' is one standard error throughout; a 95% interval is given where it was computed by resampling whole seasons.

### 3a. View one: position by position

What a club got at a position, against the chart's first, second and third string there (11915 club-positions):

> wins at the position = 0.80 + **0.82** (± 0.013) x first string + **0.09** (± 0.068) x second string -0.53 (± 0.208) x third string   (explains 24% of the spread)

The first-string man is what matters at a position. The backup the chart puts there adds nothing that can be told from zero **at that position** (and a well-projected third string is, if anything, a sign of a position in dispute). So the earlier draft of this layer, which made each position worth 'first string + 0.35 x second + 0.15 x third', was dropped: those weights were guesses, and this is the evidence against them. **A position is its first-string man.**

### 3b. View two: the whole club

The backups do not vanish: they play all over the field. Add up each club's projections by string and set them beside what its hitters produced in total (1408 club-seasons):

> lineup wins = 1.56 + **1.03** (± 0.04) x all first strings + **1.07** (± 0.21) x all second strings -1.75 (± 0.46) x third strings and the rest   (explains 37%)

Taken at face value, a win of second-string projection shows up for the club as fully as a win of first-string projection, though it is 5 times less certain. The negative figure for the fringe is not believable as it stands: clubs with many fringe men are clubs in turmoil. With the head-count of fringe men added to the equation its coefficient is -0.20 ± 0.09 wins a head and the fringe projection's becomes -0.73 ± 0.64. This view is too noisy and too tangled to set weights from.

The same for pitching (the club's whole pitching staff as the target, because men the chart has as relievers start games and the other way round):

> pitching wins = 0.30 + **1.13** (± 0.06) x the top 5 starters +0.05 (± 0.22) x spare starters + **1.38** (± 0.19) x the top 7 relievers -0.36 (± 0.27) x spare relievers   (explains 22%)

With rotation wins alone as the target, the top-7 relievers' projection still carries +0.79 ± 0.15: some of the men the chart calls relievers end up starting.

### 3c. View three (the one used): man by man

Follow each man instead of each position. For every man on every chart: his projection that morning, and the wins he then delivered **for that club** that season. The rate is wins delivered per win projected, added up over everyone at that place (a man who was cut or traded delivers little; that is the point).

**Hitters, by string**

| string | men | projected wins per man | delivered for the club per man | rate | 95% interval for the rate |
|---|---|---|---|---|---|
| first string | 11915 | 1.86 | 1.94 | 1.04 | 1.02 to 1.05 |
| second string | 11393 | 0.34 | 0.26 | 0.77 | 0.72 to 0.81 |
| third string | 6715 | 0.10 | 0.05 | 0.53 | 0.39 to 0.65 |
| the rest | 1636 | 0.07 | 0.02 | 0.25 | -0.07 to 0.60 |

**Starters, by place in the queue**

| place | men | projected wins per man | delivered for the club per man | rate | 95% interval for the rate |
|---|---|---|---|---|---|
| 1st | 1408 | 2.74 | 2.90 | 1.06 | 1.02 to 1.10 |
| 2nd | 1408 | 1.88 | 1.88 | 1.00 | 0.95 to 1.06 |
| 3rd | 1406 | 1.36 | 1.33 | 0.98 | 0.89 to 1.05 |
| 4th | 1401 | 0.97 | 0.95 | 0.98 | 0.91 to 1.06 |
| 5th | 1362 | 0.66 | 0.58 | 0.89 | 0.77 to 1.00 |
| 6th | 1248 | 0.43 | 0.33 | 0.76 | 0.62 to 0.88 |
| 7th | 1038 | 0.31 | 0.23 | 0.72 | 0.57 to 0.90 |
| 8th | 792 | 0.24 | 0.18 | 0.76 | 0.53 to 1.02 |
| 9th | 532 | 0.21 | 0.13 | 0.63 | 0.35 to 0.96 |
| 10th | 330 | 0.18 | 0.07 | 0.40 | 0.14 to 0.75 |
| 11th and beyond | 407 | 0.16 | 0.01 | 0.08 | -0.17 to 0.38 |

**Relievers, by place in the queue**

| place | men | projected wins per man | delivered for the club per man | rate | 95% interval for the rate |
|---|---|---|---|---|---|
| 1st | 1408 | 0.99 | 1.11 | 1.12 | 1.05 to 1.19 |
| 2nd | 1408 | 0.72 | 0.80 | 1.10 | 1.00 to 1.21 |
| 3rd | 1408 | 0.56 | 0.58 | 1.03 | 0.92 to 1.15 |
| 4th | 1405 | 0.45 | 0.40 | 0.89 | 0.77 to 1.01 |
| 5th | 1399 | 0.36 | 0.32 | 0.88 | 0.72 to 1.03 |
| 6th | 1388 | 0.29 | 0.28 | 0.97 | 0.82 to 1.13 |
| 7th | 1342 | 0.23 | 0.22 | 0.96 | 0.81 to 1.14 |
| 8th | 1255 | 0.20 | 0.12 | 0.63 | 0.48 to 0.77 |
| 9th | 1156 | 0.17 | 0.11 | 0.68 | 0.46 to 0.91 |
| 10th | 1028 | 0.14 | 0.10 | 0.67 | 0.45 to 0.90 |
| 11th and beyond | 4140 | 0.10 | 0.07 | 0.65 | 0.54 to 0.77 |

**The weights** are these rates relative to the regulars (the first string; the top 5 starters as a group; the top 7 relievers as a group), smoothed so that a weight can only fall as you go down the queue, and never above 1:

| unit | weights by place | everyone further down |
|---|---|---|
| lineup (first, second, third string) | 1.00, 0.74, 0.51 | 0.24 |
| rotation (1st to 10th starter) | 1.00, 1.00, 0.97, 0.97, 0.88, 0.75, 0.73, 0.73, 0.62, 0.40 | 0.08 |
| bullpen (1st to 10th reliever) | 1.00, 1.00, 1.00, 0.89, 0.89, 0.89, 0.89, 0.64, 0.64, 0.64 | 0.63 |

**How the three views fit together.** A position's value is its first-string man (view one). The second and third strings and the rest form the bench, a unit of its own inside the lineup, each man at his weight (view three). So when a newcomer pushes a regular to the bench, the club is credited with the newcomer in full and keeps 74% of the regular's projection: the cost of the squeeze is 26% of the displaced man's projection, less whatever the man he in turn pushes down was worth.

**The views disagree on one thing, and it matters.** View two taken at face value (1.07 ± 0.21 per win of second-string projection) would mean a backup counts in full and crowding costs nothing. View three says a second-string man delivers 0.77 of his projection (0.72 to 0.81). The club-level figure is the less trustworthy of the two (clubs with good backups are deeper in ways the projections do not see, and one equation is being asked to separate three things that move together), but the honest position is that the weights alone do not settle whether crowding costs wins. Section 6 does: it looks at the event itself, a good player arriving where there already was one.

### 3d. How steady are the weights?

Fitted separately on each half of the seasons:

| weights | lineup | rotation (first seven places) | bullpen (first eight places) |
|---|---|---|---|
| fitted on odd seasons | 1.00, 0.77, 0.49; rest 0.33 | 1.00, 1.00, 0.97, 0.97, 0.87, 0.80, 0.63 ... | 1.00, 1.00, 1.00, 0.84, 0.84, 0.84, 0.84, 0.66 ... |
| fitted on even seasons | 1.00, 0.71, 0.54; rest 0.16 | 1.00, 0.98, 0.98, 0.92, 0.89, 0.78, 0.78 ... | 1.00, 1.00, 0.98, 0.94, 0.94, 0.94, 0.93, 0.69 ... |

The second- and third-string weights move by a few hundredths between halves; the weight for 'the rest' is poorly pinned down (its interval in the table above is wide) and matters little, because those men project for almost nothing. Section 5 uses weights fitted on one half to predict the other.

### 3e. The discount for playing out of position

For each candidate discount, every chart was dealt again with it. Then: what did first-string men who were dealt to a position they had **not** played deliver, per win projected, relative to first-string men at a position of their own? The right discount is the one that reproduces itself.

| discount assumed | men dealt off position | delivered, relative to men at their own position | ... in the field | ... at designated hitter |
|---|---|---|---|---|
| 0.60 | 400 | 0.872 | 0.926 | 0.795 |
| 0.70 | 486 | 0.882 | 0.953 | 0.772 |
| 0.75 | 534 | 0.878 | 0.925 | 0.803 |
| 0.80 | 587 | 0.866 | 0.912 | 0.790 |
| 0.85 | 635 | 0.851 | 0.896 | 0.774 |
| 0.90 | 680 | 0.860 | 0.914 | 0.765 |
| 0.95 | 741 | 0.893 | 0.946 | 0.789 |
| 1.00 | 880 | 0.943 | 0.942 | 0.945 |

The answer barely depends on the assumption, and crosses it at **0.85**. Men moved down the spectrum in the field keep more than men made into designated hitters; one figure is used for both because the samples are a few hundred men each.

## 4. Question 2: how long does a chart's edge last?

A chart drawn today says something about next season and the one after, but less: men leave, get hurt, lose their jobs. The measure: per win of chart value today, how many wins show up h seasons on. For the lineup, what the club got at each position against the chart's first-string value there (the deal is redone with each man's projection for that later season, and only the men on today's chart). For pitching, the club's pitching wins against the chart's rotation and bullpen values together.

| unit | this season | next season | two on | three on | four on |
|---|---|---|---|---|---|
| lineup | 0.826 | 0.679 | 0.536 | 0.426 | 0.335 |
| rotation | 1.130 | 0.833 | 0.703 | 0.581 | 0.519 |
| bullpen | 1.018 | 0.561 | 0.447 | 0.347 | 0.194 |

Relative to this season (this is the **fade**; the chart uses the first three columns):

| unit | this season | next season | two on | three on | four on |
|---|---|---|---|---|---|
| lineup | 1.00 | 0.82 | 0.65 | 0.52 | 0.41 |
| rotation | 1.00 | 0.74 | 0.62 | 0.51 | 0.46 |
| bullpen | 1.00 | 0.55 | 0.44 | 0.34 | 0.19 |

How well pinned down (95% intervals from resampling whole seasons, and the fade refitted on each half):

| unit | next season | 95% interval | two on | 95% interval | odd seasons only (next, two on) | even seasons only (next, two on) |
|---|---|---|---|---|---|---|
| lineup | 0.82 | 0.77 to 0.86 | 0.65 | 0.60 to 0.70 | 0.83, 0.66 | 0.82, 0.64 |
| rotation | 0.74 | 0.59 to 0.86 | 0.62 | 0.48 to 0.75 | 0.75, 0.61 | 0.72, 0.64 |
| bullpen | 0.55 | 0.23 to 0.88 | 0.44 | 0.09 to 0.87 | 0.53, 0.28 | 0.58, 0.58 |

A lineup's shape lasts: 82% of today's edge at a position is still there next season and 65% the season after. A rotation's lasts a little less (74%, 62%). **A bullpen's does not last**: only 55% is left after a year, and its interval is wide. In `marginal()` the fade (times the squeeze of section 6) is the share of a later season's change that is taken from the chart; the rest is counted the old way (the player's own projection). Section 6e checks that use of it directly (does the cost of a squeeze still show a season later?).

## 5. Question 3a: does the chart predict better than adding up projections?

Three ways to say what a club will get at a position, or from a unit, set against what it got:

- **league average**: every club gets the same number (the average of the training seasons);
- **sum of projections** (the old way): add up the projections of the club's men. At a position: every hitter whose main position it is;
- **depth chart**: the chart's value for the position or unit.

Each of the last two is allowed one straight line (a level and a slope) fitted on the training seasons, so neither is punished for being on a different scale. **Out of sample throughout**: lines and chart weights fitted on odd seasons are tested on even seasons and the other way round, and the two halves are pooled (the off-position discount is the one figure not refitted by half; section 3e shows how little it matters). 'Typical miss' is the root-mean-square error in wins. 'Spread explained' is the share of the league-average error that a predictor removes.

### 5a. This season

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| C | 1408 | 1.86 | 1.65 | 1.64 | 21.3% | 22.2% | +0.9 |
| 1B | 1408 | 2.14 | 1.92 | 1.81 | 19.3% | 28.4% | +9.1 |
| 2B | 1407 | 2.12 | 1.89 | 1.83 | 19.7% | 25.5% | +5.7 |
| 3B | 1408 | 2.24 | 2.03 | 1.93 | 17.3% | 25.3% | +8.0 |
| SS | 1408 | 2.28 | 1.99 | 1.92 | 23.5% | 29.1% | +5.6 |
| LF | 1408 | 2.12 | 1.98 | 1.90 | 12.2% | 19.1% | +6.9 |
| CF | 1403 | 2.20 | 2.01 | 1.97 | 16.7% | 20.1% | +3.4 |
| RF | 1408 | 2.09 | 1.94 | 1.89 | 13.8% | 18.1% | +4.4 |
| DH | 657 | 1.55 | 1.50 | 1.53 | 6.7% | 3.0% | -3.7 |
| **any single position** | 11915 | 2.10 | 1.91 | 1.85 | 17.6% | 23.0% | +5.4 |
| lineup (all hitters) | 1408 | 8.43 | 6.80 | 6.75 | 35.0% | 35.9% | +0.8 |
| rotation | 1408 | 5.37 | 4.80 | 4.75 | 20.0% | 21.8% | +1.8 |
| bullpen | 1408 | 2.97 | 2.93 | 2.93 | 2.8% | 2.9% | +0.1 |
| all pitching | 1408 | 6.65 | 6.03 | 5.96 | 17.8% | 19.6% | +1.8 |
| **whole club** | 1408 | 10.71 | 8.48 | 8.39 | 37.3% | 38.6% | +1.4 |

### 5b. Next season

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| **any single position** | 11915 | 2.11 | 2.00 | 1.96 | 9.7% | 13.1% | +3.4 |
| lineup (all hitters) | 1408 | 8.42 | 7.49 | 7.45 | 20.9% | 21.7% | +0.8 |
| rotation | 1408 | 5.36 | 5.12 | 5.10 | 8.7% | 9.5% | +0.8 |
| bullpen | 1408 | 3.08 | 3.07 | 3.07 | 0.5% | 0.5% | -0.0 |
| all pitching | 1408 | 6.67 | 6.43 | 6.41 | 7.0% | 7.8% | +0.8 |
| **whole club** | 1408 | 10.75 | 9.47 | 9.43 | 22.3% | 23.0% | +0.7 |

### 5c. The season after next

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| **any single position** | 11915 | 2.10 | 2.05 | 2.03 | 5.1% | 6.9% | +1.8 |
| lineup (all hitters) | 1408 | 8.40 | 7.92 | 7.89 | 11.0% | 11.7% | +0.7 |
| rotation | 1408 | 5.39 | 5.26 | 5.24 | 5.0% | 5.4% | +0.4 |
| bullpen | 1408 | 3.09 | 3.08 | 3.08 | 0.7% | 0.5% | -0.1 |
| all pitching | 1408 | 6.74 | 6.60 | 6.59 | 4.1% | 4.4% | +0.3 |
| **whole club** | 1408 | 10.78 | 10.17 | 10.15 | 10.9% | 11.3% | +0.4 |

**Reading it.** At a single position the chart explains 23.0% of the spread between clubs against 17.6% for the sum of projections, and it is ahead at 8 of 9 positions. That is the chart's real use: saying **where** a club is strong or weak. It is behind at designated hitter (3.0% against 6.7%): who a club's DH will be is not something the deal can tell (table 2a), so a DH flag is weak too. For the whole club the gain is small (38.6% against 37.3%): how good a club is overall was already in the sum of its projections. For the bullpen neither predictor does much better than the league average (2.9% explained): **a bullpen 'strength' or 'weakness' flag is a weak statement and the later stage should word it softly or not show it.** Most of what happens at a position in one season is not predictable by anything here: the typical miss at a position is still 1.85 wins.

## 6. Question 3b: the acquisition test

The sharpest question for a trade game: **when a club brings in a good player at a position where it already has one, does it get less out of him than his projection says?** The old way says no (a win is a win); the chart says yes, by a stated amount.

**The cases.** Every trade and free-agent signing from 1969 to 2019 that brought a big leaguer to a new club and has an exact date: 9939 acquisitions of a man projecting for at least 0.3 wins. For each, the club's chart was drawn that morning (with the men it gave up in the same deal already gone) with and without him. Known that morning: his projection, where the chart puts him, the **incumbent** (the first-string man at his position; for a starter the club's fifth starter, for a reliever its 7th reliever), and the chart's **cost**: his projection minus what the chart says the club gains. Then what happened: what he and the incumbent did for the club that season.

Most of what follows is about **winter moves by established players** (projecting at least 1.0 win for a hitter or starter, 0.4 for a reliever): the season is whole, so before and after can be told apart. Section 7 covers moves made in season.

### 6a. Established hitters acquired in winter, by how good the incumbent was

1376 acquisitions. 'Rate' is wins delivered per win projected. Playing time is in full seasons (1.0 = 650 plate appearances).

| incumbent's projection | cases | newcomer: projected | delivered for the club | rate | playing time | incumbent: projected | delivered for the club | rate for the club | rate for any club | incumbent still played for the club |
|---|---|---|---|---|---|---|---|---|---|---|
| under 0.5 | 280 | 1.97 | 1.85 | 0.94 | 0.73 | 0.32 | 0.26 | 0.79 | 0.76 | 55% |
| 0.5 to 1.0 | 385 | 1.87 | 1.86 | 0.99 | 0.72 | 0.75 | 0.65 | 0.86 | 1.02 | 71% |
| 1.0 to 1.5 | 242 | 1.87 | 1.90 | 1.01 | 0.69 | 1.22 | 1.03 | 0.85 | 0.94 | 81% |
| 1.5 to 2.5 | 259 | 1.92 | 1.58 | 0.83 | 0.66 | 1.91 | 1.73 | 0.91 | 1.01 | 87% |
| 2.5 or more | 210 | 1.99 | 1.74 | 0.88 | 0.67 | 3.67 | 3.52 | 0.96 | 1.01 | 94% |

For comparison, the first-string men at the **other** positions on the same charts delivered 1.01 of their projection for the club (1.06 for any club).

Read across. Where the incumbent was weak (the top rows) the newcomer delivers about his projection, and the incumbent, who is often let go, falls well short of his own; that costs the club little, because he projected for little. Where the incumbent was good (the bottom rows) he nearly always stays and keeps most of his production, and the newcomer comes up shorter against his projection. Either way the two men together deliver less than their two projections added up, which is what the chart claims and the old way denies. The next two sections put numbers and error bars on it.

### 6b. Effect sizes: does the incumbent's strength matter beyond the newcomer's own projection?

Each line is one least-squares fit on the established hitters acquired in winter, with the newcomer's own projection always in the equation.

| effect of one more projected win of INCUMBENT on ... | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| the newcomer's wins for the club | 1376 | -0.056 ± 0.040 | -0.128 to +0.015 |
| the newcomer's playing time for the club (full seasons) | 1376 | -0.015 ± 0.006 | -0.025 to -0.005 |

Club production **at the newcomer's position** that season (all players there), on the chart's first-string value there before he came, his projection, and the two multiplied:

| term | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| per win of the man already there | 1376 | +0.815 ± 0.099 | +0.545 to +1.107 |
| per win of the newcomer's projection (when nobody was there) | 1376 | +0.845 ± 0.083 | +0.636 to +1.026 |
| change in the newcomer's effect per win of the man already there | 1376 | -0.190 ± 0.045 | -0.325 to -0.049 |

For the 1309 who land as first string, production at the position he lands at, on the chart's first-string value there after the move (the newcomer) and before it (the man he replaced):

| term | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| per win of the new first-string man | 1309 | +0.617 ± 0.054 | +0.500 to +0.721 |
| per win of the man he replaced | 1309 | +0.252 ± 0.060 | +0.127 to +0.370 |

**Reading it.** On the newcomer himself the incumbent's strength has a small effect in the direction the chart expects: -0.056 wins and -0.015 of a season of playing time per win of incumbent (the interval for wins includes zero; that for playing time excludes zero). The clear effect is at the position: the stronger the man already there, the less the newcomer adds to what the club gets there (-0.190 per win of incumbent per win of newcomer, interval excludes zero). And the replaced man still counts for something at that position: 0.25 per win of his projection against 0.62 for the new man, about 41% as much. The old way would have him count in full somewhere; a chart that forgot him entirely would have him count for nothing.

### 6c. Is the chart's cost real?

The chart says an acquisition costs the club something when it squeezes a man who was going to play. If the chart is right, each win of cost it predicts should show up as a win the club did not get: a coefficient of **-1**. If the old way is right, the coefficient is **0**.

Two outcomes. *The newcomer alone*: his wins for the club. *The pair*: his wins for the club plus the incumbent's shortfall, which is the incumbent's wins for the club minus what a man in his place normally delivers (for hitters, the rate of the first-string men at the other positions of the same charts; for pitchers, the fitted rate of the 5th starter and the 7th reliever). The pair is the right outcome, because the cost falls mostly on the incumbent. **Out of sample:** the weights that set each cost were fitted on the other half of the seasons.

| acquired | cases | average projection | average cost the chart predicts | cost at the 90th percentile | coefficient on cost: newcomer alone (95% interval) | coefficient on cost: the pair (95% interval) | the pair, also holding the unit's strength fixed | the pair, weights fitted on all seasons |
|---|---|---|---|---|---|---|---|---|
| hitters | 1376 | 1.92 | 0.23 | 0.42 | -0.53 ± 0.31 (-1.07 to -0.03) | -1.03 ± 0.43 (-1.96 to -0.08) | -1.06 ± 0.45 | -1.06 ± 0.43 |
| starters | 633 | 1.80 | 0.22 | 0.36 | +2.08 ± 0.85 (+0.33 to +3.79) | +2.40 ± 1.01 (+0.27 to +4.53) | +2.24 ± 1.27 | +2.52 ± 1.04 |
| relievers | 1102 | 0.61 | 0.10 | 0.15 | -1.92 ± 1.03 (-4.52 to +0.23) | -2.08 ± 1.16 (-4.96 to +0.48) | -0.75 ± 1.36 | -4.19 ± 1.46 |

**Hitters:** -1.03 ± 0.43 for the pair (the interval excludes zero and includes -1). The cost the chart predicts is, on this evidence, about the cost clubs paid. It is also small: 0.23 wins on an average projection of 1.92, above 0.30 for a quarter of these moves and above 0.42 for a tenth.

**Starters:** +2.40 ± 1.01 (the sign is the wrong way round). The cost the chart puts on a crowded rotation (0.22 wins on average) comes from small steps between the weights of neighbouring places in the queue, and the record does not bear it out: clubs with deeper rotations got more, not less, out of a new starter and the man he bumped. **No evidence that a crowded rotation costs wins; if anything the opposite.**

**Relievers:** -2.08 ± 1.16 (the interval includes zero). The direction agrees with the chart but the size is far from pinned down, and the cost itself is tiny (0.10 wins on average). **Weak evidence.**

**What is done with this (the `squeeze` constants).** The rule (written after seeing these results, so judge it on its merits, not as a prediction): the chart's cost counts in the blend for a unit only if the acquisition test finds it there out of sample (the 95% interval of the pair coefficient lies wholly below zero); the share is then the size found, at most 1. Result: lineup **1.00**, rotation **0.00**, bullpen **0.00**. So in `marginal()` the blend takes a hitter's value through the depth chart and a pitcher's the old way, from his own projection. The chart still ranks rotations and bullpens and still names who drops out of the rotation; it just does not claim that a crowded rotation costs wins, because the record does not show it. `marginal().chart` keeps the unblended chart figure for anyone who wants it.

The same for hitters without a regression, in four groups by the cost the chart predicted:

| cost predicted | cases | newcomer projected | chart says the club gains | cost | incumbent projected | newcomer delivered for the club | the pair delivered |
|---|---|---|---|---|---|---|---|
| lowest quarter | 344 | 1.94 | 1.86 | 0.07 | 0.85 | 1.96 | 1.90 |
| second | 344 | 1.88 | 1.72 | 0.15 | 1.07 | 1.74 | 1.69 |
| third | 344 | 1.79 | 1.54 | 0.24 | 1.50 | 1.52 | 1.33 |
| highest quarter | 344 | 2.08 | 1.64 | 0.43 | 2.22 | 1.95 | 1.67 |

### 6d. What became of the man who was pushed aside

Hitters who lost a first-string place to an established newcomer in winter, by where the chart moved them and how good they were (groups of at least 20):

| the chart moved him to | his projection | cases | projected | delivered for the club | rate for the club | rate for any club | playing time for the club |
|---|---|---|---|---|---|---|---|
| another regular place | under 0.5 | 35 | 0.37 | 0.27 | 0.73 | 0.66 | 0.28 |
| another regular place | 0.5 to 1.0 | 186 | 0.77 | 0.73 | 0.94 | 1.05 | 0.39 |
| another regular place | 1.0 to 2.0 | 240 | 1.43 | 1.28 | 0.90 | 0.99 | 0.56 |
| another regular place | 2.0 or more | 132 | 3.00 | 2.93 | 0.98 | 1.04 | 0.79 |
| the bench, as a backup | under 0.5 | 309 | 0.32 | 0.24 | 0.75 | 0.73 | 0.21 |
| the bench, as a backup | 0.5 to 1.0 | 309 | 0.72 | 0.55 | 0.76 | 0.90 | 0.37 |
| the bench, as a backup | 1.0 to 2.0 | 93 | 1.24 | 1.08 | 0.87 | 1.06 | 0.40 |

The case the weights are meant for: a real regular (projecting for a win or more) pushed to the bench. 98 such men delivered 0.83 of their projection for the club and 1.02 for any club. The chart's second-string weight is 0.74. (It was fitted on every second-string man on every Opening Day chart, not on these men.)

### 6e. Does the cost last into later seasons?

The chart is redrawn for each later season with each man's projection for that season. The coefficient is on the cost that later chart predicts; the outcome is the newcomer's own wins in that season, for the club and for any club (the pair cannot be followed as cleanly once a winter has passed). The last column is what `marginal()` assumes: all of the cost this season, and the faded share of it later.

| season | cases | average cost predicted | newcomer's wins for the club (95% interval) | newcomer's wins for any club (95% interval) | what the blend assumes (for the pair) |
|---|---|---|---|---|---|
| this season | 1376 | 0.23 | -0.53 ± 0.31 (-1.07 to -0.03) | -0.49 ± 0.32 (-1.01 to -0.05) | -1.00 |
| next season | 1376 | 0.21 | -0.80 ± 0.33 (-1.62 to +0.02) | -0.46 ± 0.34 (-1.28 to +0.43) | -0.82 |
| the season after | 1376 | 0.18 | -0.68 ± 0.34 (-1.45 to +0.08) | +0.14 ± 0.38 (-0.50 to +0.84) | -0.65 |

This season the newcomer's own line carries about half of the cost; the pair carries all of it (6c). A squeezed newcomer is still short of his projection for the club a season and two seasons later, by about what the faded cost says, though every one of these intervals is wide and the later two include zero. Much of the later shortfall is men acquired into a squeeze being moved on again: for any club, the effect is gone by the second season after.

### 6f. The other side: when a regular is traded away, does the next man up deliver?

615 first-string hitters projecting for at least 1.0 win who were traded away in winter. The chart names the man who takes the place (the 'after' chart includes whoever arrived in the same trade).

| the next man came from | cases | departing man projected | next man projected | next man delivered for the club | rate | next man's playing time | chart's value at the position after | club got at the position |
|---|---|---|---|---|---|---|---|---|
| another regular place | 252 | 2.00 | 1.60 | 1.57 | 0.99 | 0.61 | 1.58 | 2.10 |
| the bench (he was the backup) | 244 | 1.83 | 0.61 | 0.56 | 0.90 | 0.37 | 0.59 | 1.50 |
| arrives in the same move | 119 | 2.33 | 1.85 | 1.83 | 0.99 | 0.73 | 1.83 | 2.02 |

Production at the vacated position, on the chart's first-string value there after the trade and before it: +0.63 ± 0.07 per win of the next man (+0.48 to +0.80) and +0.09 ± 0.08 per win of the man who left (-0.05 to +0.26). Once a man is gone, his projection tells you nothing more about the position; the next man's does. A promoted backup delivers 0.90 of his projection for the club (244 cases), a little under a regular's rate: the chart counts him in full, which flatters the club slightly.

## 7. Question 4: what about a chart drawn in the middle of a season?

The source tables are season totals for each club a man played for. They are not daily. So for a date inside a season the chart knows who is on the club that morning (trades, signings, releases and debuts are dated), and nothing about how anybody has played since Opening Day, unless he is the man being traded that day (his line with the club he is leaving ended that day, so it is dated). Three things can still be checked.

### 7a. Membership in mid-season

From section 1: on 1 July, recall is 99.8% and ghosts hold 5.4% of projected wins, against 7.4% in spring. A mid-season chart has fewer ghosts, because the men cut in spring are gone from it.

### 7b. Is a chart drawn on 1 July any better about next season?

It knows three more months of moves and debuts than the Opening Day chart, and no results. Wins that showed up per win of chart value (the measure of section 4):

| unit | next season: Opening Day chart | 1 July chart | two seasons on: Opening Day chart | 1 July chart |
|---|---|---|---|---|
| lineup | 0.679 | 0.682 | 0.536 | 0.545 |
| rotation | 0.833 | 0.857 | 0.703 | 0.711 |
| bullpen | 0.561 | 0.594 | 0.447 | 0.521 |

| spread between clubs explained, out of sample | Opening Day chart | 1 July chart |
|---|---|---|
| any single position, next season | 13.1% | 13.3% |
| whole club, next season | 23.0% | 23.1% |
| any single position, two seasons on | 6.9% | 7.2% |

The July chart is about as good as the Opening Day chart and hardly better. So the same fade is used whatever the date. An idea that was tried and dropped: letting the fade for 'next season' slide toward 1.0 as the season runs out (on the argument that next season is nearer). These numbers do not support it.

### 7c. Players acquired during a season

A man's wins for his new club after an in-season move are in the data (that stint is all after the move), so the newcomer's half of the acquisition test can be run. Moves with between 15% and 90% of the season left; 'established' is scaled to the share of the season left; projections are for the rest of the season.

| acquired | cases | average share of season left | projected, rest of season | delivered for the new club | average cost the chart predicts | coefficient on cost: newcomer alone (95% interval) | playing time per win of incumbent |
|---|---|---|---|---|---|---|---|
| hitters | 452 | 0.46 | 0.82 | 0.76 | 0.13 | -0.04 ± 0.56 (-1.67 to +1.78) | -0.004 ± 0.011 |
| starters | 245 | 0.43 | 0.76 | 0.84 | 0.11 | -2.08 ± 1.41 (-5.10 to +0.93) | +0.024 ± 0.059 |
| relievers | 453 | 0.46 | 0.28 | 0.30 | 0.05 | +0.26 ± 1.54 (-3.19 to +3.53) | -0.323 ± 0.088 |

**Nothing can be seen here.** For hitters the coefficient is -0.04 ± 0.56: no sign that a newcomer squeezed in mid-season produces less himself, but the interval is so wide that it rules nothing in or out (it contains both 0 and -1, and the winter figure for the newcomer alone). The incumbent's half, where about half of the winter cost was found, cannot be measured in season at all (below). One reason to expect less of a squeeze in season: a club that trades for a man in July means to play him.

### 7d. What cannot be measured for a date inside a season

- **What the club got at a position after the date.** Games and WAR by position are season totals. The position-level tests of sections 3, 5 and 6 cannot be run from a mid-season date.
- **What the incumbent did after the date.** His season with the club is one row, covering before and after. So the 'pair' test of section 6c, the one that found the cost in winter, has no in-season version.
- **How anybody on the club has played so far this season.** A man hitting .340 on 1 July and a man hitting .190 look the same to the chart: both carry their projection from completed seasons. Only the man being moved is read up to the day.
- **Who is hurt.** Nothing in the sources dates an injury. A star lost for the year in May is on the July chart at full strength. This applies in winter too.
- **Call-ups and send-downs.** A man who has debuted is in the organisation for good as far as the chart knows; whether he is in the majors that week is not recorded.

So an in-season chart is the winter method applied to the roster of the day. The evidence that it means what it says is the winter evidence plus 7a to 7c; the in-season squeeze itself is **assumed, not shown**.

## 8. Limits and judgement calls

**Judgement calls (stated rules, not fitted).**

- *Staleness*: a man is dropped after 2 full seasons without a big-league game or a move (table 1c shows the trade-off on either side).
- *Eligibility*: 15 games and 10% of games in the field over 3 completed seasons; the defensive spectrum as listed in section 2. Corner outfielders are not moved to centre and second basemen not to short, though table 2b shows clubs sometimes do it; table 2c shows the chart is no better for allowing it.
- *Strength and weakness*: the top and bottom quarter of the league that morning (25%).
- *Soft flags*: bullpen, bench and designated hitter flags are marked as weak evidence (`roster.SOFT_FLAGS`; `DepthChart.solid_strengths` and `.solid_weaknesses` leave them out). Section 5 is why.
- *The 2020 National League has no DH slot* (section 2d).
- *The squeeze rule* (section 6c) was written after seeing the results. It is a plain rule, but it was not a prediction.
- *A man who debuted earlier this season* has no completed season, so whether he is a starter, a reliever or a shortstop is read from the appearance row of the club he debuted with. That row is a season total. It is used for his role only, never for his projection. This is the one place a roster member's season-in-progress is touched, and the time-machine test allows exactly that and nothing else.

**Limits (things the data cannot give).**

- *No injuries, no retirements before the fact, no minor-league options.* A man lost for the year, or about to retire, is on the chart at full strength. Ghosts hold 7% of a spring chart's projected wins.
- *Nothing about the season in progress* for anybody but the man being moved (section 7d).
- *Men who have not debuted are not on the chart.* A prospect about to take a job is invisible until his first game. `marginal()` accepts such a man with a projection supplied from the prospect rating, so a trade can still place him; the club's own prospects are missing from every chart.
- *Role comes from the last two seasons taken together* (`players.py`), so a reliever who became a starter last season can still be read as a reliever, and the other way round.
- *The deal is an optimiser, not a manager.* It can move three men to fit one newcomer. Real clubs are stickier. The first-string man took about half of his club's playing time at the position (table 2a).
- *A promoted backup is counted in full* as the new first string; in the record he delivered 0.90 of his projection.
- *The acquisition test is observational.* Clubs choose whom to acquire. A club that knows its incumbent is hurt will look strong on the chart and trade for a replacement anyway; that pushes the measured cost toward the chart's side. The control group (the other first-string men on the same charts) guards against club-wide effects only.
- *Projected wins only.* Salary, years of control, the standings and the discount for later seasons are the grade's business. This layer hands it three seasons of numbers, three ways.

## 9. Fifteen charts

Ten are clubs on the morning of a famous move (the list of moves is an editorial pick of names and a year; the club, the date and everything in the chart are looked up). Five are random picks (seed 1969): a season, a club and a time of year. 'Projected wins' is the pipeline's projection for that season from completed seasons only, in wins above replacement; a position's value is its first-string man. League rank is among the clubs of the same league on the same morning; the top and bottom quarter are flagged.

**Chart 1. The club that traded for Larry Andersen**

Boston Red Sox, morning of 30 August 1990: AL, in season, 19% of the 1990 schedule left (projections are for the rest of it). 42 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Tony Peña, 33 | 0.1 | John Marzano 0.1 | 13th of 14 | **weakness** |
| 1B | Mike Marshall, 30 | 0.1 | Rick Lancellotti 0.0 | 12th of 14 | **weakness** |
| 2B | Jody Reed, 27 | 0.5 | Marty Barrett 0.1 | 3rd of 14 | **strength** |
| 3B | Wade Boggs, 32 | 1.1 | Jim Pankovits 0.0 | 1st of 14 | **strength** |
| SS | Luis Rivera, 26 | 0.1 | Tim Naehring 0.1 | 14th of 14 | **weakness** |
| LF | Mike Greenwell, 26 | 0.8 | Danny Heep 0.0 | 2nd of 14 | **strength** |
| CF | Ellis Burks, 25 | 0.7 | Randy Kutcher 0.1 | 2nd of 14 | **strength** |
| RF | Tom Brunansky, 29 | 0.2 | Carlos Quintana 0.0 | 8th of 14 |  |
| DH | Dwight Evans, 38 | 0.3 | Phil Plantier 0.1 | 3rd of 14 | **strength** |
| SP1 | Roger Clemens, 27 | 0.9 |  | 2nd of 14 | **strength** |
| SP2 | Mike Boddicker, 32 | 0.4 |  | 6th of 14 |  |
| SP3 | John Dopson, 26 | 0.3 |  | 5th of 14 |  |
| SP4 | Wes Gardner, 29 | 0.1 |  | 14th of 14 | **weakness** |
| SP5 | Steve Curry, 24 | 0.0 |  | 14th of 14 | **weakness** |
| bullpen | Rob Murphy 0.2, Dennis Lamp 0.2, Greg Harris 0.1 ... (12 relievers) | 0.8 |  | 7th of 14 |  |

Units: lineup 4.4 (2nd of 14); bench 0.4 (12th of 14); rotation 1.8 (5th of 14); bullpen 0.8 (7th of 14); club 7.0 (2nd of 14).

Strengths: the lineup as a whole, the club overall, second base, third base, left field, centre field, designated hitter, no. 1 starter. Weaknesses: the bench, catcher, first base, shortstop, no. 4 starter, no. 5 starter.

What the whole trade does to this club:

*Boston Red Sox* (that morning: strengths the lineup as a whole, the club overall, second base, third base, left field, centre field, no. 1 starter; weaknesses catcher, first base, shortstop, no. 4 starter, no. 5 starter)

- Gets Larry Andersen (RP, 37), projected 0.2 / 0.6 / 0.4: lands at **RP1**, which pushes Zach Crouch (0.0) down to spare reliever 8.
- League ranks, before to after: bullpen 7th to 3rd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1990 (rest of) | +0.17 | +0.15 | +0.17 | +0.00 |
| 1991 | +0.64 | +0.55 | +0.64 | +0.00 |
| 1992 | +0.44 | +0.37 | +0.44 | +0.00 |
| three seasons | +1.26 | +1.07 | +1.26 | +0.00 |

**Chart 2. The club that traded for Aroldis Chapman**

Chicago Cubs, morning of 25 July 2016: NL, in season, 38% of the 2016 schedule left (projections are for the rest of it). 58 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Kyle Schwarber, 23 | 0.5 | Miguel Montero 0.3 | 8th of 15 |  |
| 1B | Anthony Rizzo, 26 | 1.8 | Jeimer Candelario 0.1 | 2nd of 15 | **strength** |
| 2B | Addison Russell, 22 | 0.9 | Tommy La Stella 0.1 | 3rd of 15 | **strength** |
| 3B | Kris Bryant, 24 | 1.5 | Kristopher Negron 0.2 | 2nd of 15 | **strength** |
| SS | Ben Zobrist, 35 | 0.8 | Javier Baez 0.2 | 3rd of 15 | **strength** |
| LF | Chris Coghlan, 31 | 0.3 | Juan Perez 0.1 | 11th of 15 |  |
| CF | Dexter Fowler, 30 | 0.6 | Albert Almora 0.2 | 9th of 15 |  |
| RF | Jason Heyward, 26 | 2.1 | Jorge Soler 0.4 | 2nd of 15 | **strength** |
| SP1 | Jake Arrieta, 30 | 1.7 |  | 3rd of 15 | **strength** |
| SP2 | John Lackey, 37 | 0.8 |  | 5th of 15 |  |
| SP3 | Jon Lester, 32 | 0.7 |  | 1st of 15 | **strength** |
| SP4 | Kyle Hendricks, 26 | 0.6 |  | 2nd of 15 | **strength** |
| SP5 | Jason Hammel, 33 | 0.4 |  | 2nd of 15 | **strength** |
| bullpen | Adam Warren 0.4, Hector Rondon 0.3, Pedro Strop 0.2 ... (24 relievers) | 2.1 |  | 2nd of 15 | **strength** |

Units: lineup 9.7 (1st of 15); bench 1.3 (4th of 15); rotation 4.5 (1st of 15); bullpen 2.1 (2nd of 15); club 16.3 (1st of 15).

Strengths: the lineup as a whole, the bench, the rotation as a whole, the bullpen, the club overall, first base, second base, third base, shortstop, right field, no. 1 starter, no. 3 starter, no. 4 starter, no. 5 starter. Weaknesses: none.

What the whole trade does to this club:

*Chicago Cubs* (that morning: strengths the lineup as a whole, the rotation as a whole, the club overall, first base, second base, third base, shortstop, right field, no. 1 starter, no. 3 starter, no. 4 starter, no. 5 starter; weaknesses none)

- Gets Aroldis Chapman (RP, 28), projected 0.4 / 0.8 / 0.7: lands at **RP1**, in place of Adam Warren (0.2), who leaves in the same move.
- Gives Adam Warren (RP, 28), projected 0.2 / 0.5 / 0.4: held **RP3**; his place goes to Aroldis Chapman (0.4), who arrives in the same move.
- League ranks, before to after: no rank moves by two places or more.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2016 (rest of) | +0.14 | +0.14 | +0.14 | +0.00 |
| 2017 | +0.32 | +0.32 | +0.32 | +0.00 |
| 2018 | +0.28 | +0.28 | +0.28 | +0.00 |
| three seasons | +0.73 | +0.73 | +0.73 | +0.00 |

**Chart 3. The club that traded for Steve Carlton**

Philadelphia Phillies, morning of 25 February 1972: NL, before the 1972 season. 40 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Tim McCarver, 30 | 1.1 | Mike Ryan 0.3 | 8th of 12 |  |
| 1B | Greg Luzinski, 21 | 1.4 | Greg Goossen 0.5 | 9th of 12 |  |
| 2B | Terry Harmon, 28 | 0.4 | Denny Doyle 0.0 | 12th of 12 | **weakness** |
| 3B | Don Money, 25 | 1.8 | John Vukovich 0.1 | 7th of 12 |  |
| SS | Larry Bowa, 26 | 1.6 |  | 4th of 12 |  |
| LF | Deron Johnson, 33 | 1.2 | Joe Lis 0.4 | 9th of 12 |  |
| CF | Mike Anderson, 21 | 0.9 | Oscar Gamble 0.2 | 12th of 12 | **weakness** |
| RF | Willie Montanez, 24 | 1.7 | Roger Freed 0.3 | 8th of 12 |  |
| SP1 | Rick Wise, 26 | 3.1 |  | 6th of 12 |  |
| SP2 | Woodie Fryman, 32 | 1.1 |  | 11th of 12 | **weakness** |
| SP3 | Chris Short, 34 | 0.9 |  | 9th of 12 |  |
| SP4 | Ken Reynolds, 25 | 0.6 |  | 10th of 12 | **weakness** |
| SP5 | Ray Peters, 25 | 0.2 |  | 11th of 12 | **weakness** |
| bullpen | Barry Lersch 1.1, Joe Hoerner 0.9, Bill Champion 0.6 ... (9 relievers) | 4.3 |  | 5th of 12 |  |

Units: lineup 12.2 (12th of 12); bench 2.0 (10th of 12); rotation 6.0 (10th of 12); bullpen 4.3 (5th of 12); club 22.5 (11th of 12).

Strengths: none. Weaknesses: the lineup as a whole, the bench, the rotation as a whole, the club overall, second base, centre field, no. 2 starter, no. 4 starter, no. 5 starter.

What the whole trade does to this club:

*Philadelphia Phillies* (that morning: strengths none; weaknesses the lineup as a whole, the rotation as a whole, the club overall, second base, centre field, no. 2 starter, no. 4 starter, no. 5 starter)

- Gets Steve Carlton (SP, 27), projected 3.4 / 3.0 / 2.6: lands at **SP1**, in place of Rick Wise (3.1), who leaves in the same move.
- Gives Rick Wise (SP, 26), projected 3.1 / 2.8 / 2.5: held **SP1**; his place goes to Steve Carlton (3.4), who arrives in the same move.
- League ranks, before to after: the rotation as a whole 10th to 9th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | +0.32 | +0.32 | +0.32 | +0.00 |
| 1973 | +0.17 | +0.17 | +0.17 | +0.00 |
| 1974 | +0.13 | +0.13 | +0.13 | +0.00 |
| three seasons | +0.62 | +0.62 | +0.62 | +0.00 |

**Chart 4. The club that traded for Miguel Cabrera**

Detroit Tigers, morning of 4 December 2007: AL, before the 2008 season. 45 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Ivan Rodriguez, 36 | 1.2 | Vance Wilson 0.2 | 8th of 14 |  |
| 1B | Carlos Guillen, 32 | 2.9 | Chris Shelton 0.6 | 2nd of 14 | **strength** |
| 2B | Placido Polanco, 32 | 3.8 |  | 2nd of 14 | **strength** |
| 3B | Brandon Inge, 31 | 2.2 |  | 3rd of 14 | **strength** |
| SS | Edgar Renteria, 31 | 2.3 | Erick Almonte 0.1 | 4th of 14 | **strength** |
| LF | Gary Sheffield, 39 (at the discount: not his position) | 1.1 | Cameron Maybin 0.4 | 9th of 14 |  |
| CF | Curtis Granderson, 27 | 4.8 | Jacque Jones 0.4 | 2nd of 14 | **strength** |
| RF | Magglio Ordonez, 34 | 3.1 | Ryan Raburn 0.3 | 5th of 14 |  |
| DH | Ramon Santiago, 28 (at the discount: not a DH before) | 0.6 | Marcus Thames 0.4 | 10th of 14 |  |
| SP1 | Justin Verlander, 25 | 2.9 |  | 10th of 14 |  |
| SP2 | Jeremy Bonderman, 25 | 1.5 |  | 12th of 14 | **weakness** |
| SP3 | Nate Robertson, 30 | 1.2 |  | 7th of 14 |  |
| SP4 | Kenny Rogers, 43 | 0.9 |  | 5th of 14 |  |
| SP5 | Andrew Miller, 23 | 0.4 |  | 8th of 14 |  |
| bullpen | Joel Zumaya 0.8, Chad Durbin 0.6, Zach Miner 0.6 ... (16 relievers) | 4.6 |  | 5th of 14 |  |

Units: lineup 24.3 (1st of 14); bench 2.2 (5th of 14); rotation 7.4 (9th of 14); bullpen 4.6 (5th of 14); club 36.3 (3rd of 14).

Strengths: the lineup as a whole, the club overall, first base, second base, third base, shortstop, centre field. Weaknesses: no. 2 starter.

What the whole trade does to this club:

*Detroit Tigers* (that morning: strengths the lineup as a whole, the club overall, first base, second base, third base, shortstop, centre field; weaknesses no. 2 starter)

- Gets Miguel Cabrera (3B, 25), projected 4.1 / 4.2 / 4.1: lands at **LF**, ahead of Gary Sheffield (1.3), who goes to DH.
- Gets Dontrelle Willis (SP, 26), projected 2.9 / 2.6 / 2.3: lands at **SP2**, in place of Andrew Miller (0.5), who leaves in the same move.
- Gives Cameron Maybin (LF, 21), projected 0.4 / 0.6 / 0.7: held **LF backup**; next man up Brent Clevlen (0.3), from RF third string.
- Gives Andrew Miller (SP, 23), projected 0.5 / 0.5 / 0.6: held **SP5**; his place goes to Dontrelle Willis (2.9), who arrives in the same move.
- Gives Frankie De La Cruz (RP, 24), projected 0.1 / 0.1 / 0.1: held **spare reliever 14**.
- Gives Mike Rabelo (C, 28), projected 0.1 / 0.1 / 0.1: held **DH third string**.
- League ranks, before to after: left field 9th to 1st of 14 (strength); designated hitter 10th to 7th of 14; no. 2 starter 12th to 2nd of 14 (strength); no. 3 starter 7th to 3rd of 14 (strength); no. 4 starter 5th to 3rd of 14 (strength); no. 5 starter 8th to 4th of 14 (strength); the bench 5th to 2nd of 14 (strength); the rotation as a whole 9th to 4th of 14 (strength); the club overall 3rd to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2008 | +5.86 | +6.16 | +6.18 | +0.32 |
| 2009 | +5.45 | +5.51 | +5.49 | +0.04 |
| 2010 | +4.87 | +4.94 | +4.89 | +0.03 |
| three seasons | +16.18 | +16.61 | +16.56 | +0.39 |

**Chart 5. The club that traded for Randy Johnson**

Houston Astros, morning of 31 July 1998: NL, in season, 33% of the 1998 schedule left (projections are for the rest of it). 46 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Brad Ausmus, 29 | 0.5 | Tony Eusebio 0.1 | 5th of 16 |  |
| 1B | Jeff Bagwell, 30 | 1.7 | Russ Johnson 0.1 | 1st of 16 | **strength** |
| 2B | Craig Biggio, 32 | 1.7 | Andujar Cedeno 0.0 | 1st of 16 | **strength** |
| 3B | Bill Spiers, 32 | 0.6 | Sean Berry 0.2 | 9th of 16 |  |
| SS | Tim Bogar, 31 | 0.4 | Ricky Gutierrez 0.0 | 8th of 16 |  |
| LF | Moises Alou, 31 | 0.5 | Dave Clark 0.1 | 6th of 16 |  |
| CF | Derek Bell, 29 | 0.6 | Richard Hidalgo 0.2 | 6th of 16 |  |
| RF | Carl Everett, 27 | 0.3 | Rob Butler 0.1 | 12th of 16 |  |
| SP1 | Mike Hampton, 25 | 0.6 |  | 12th of 16 |  |
| SP2 | Shane Reynolds, 30 | 0.4 |  | 10th of 16 |  |
| SP3 | Chris Holt, 26 | 0.3 |  | 9th of 16 |  |
| SP4 | Pete Schourek, 29 | 0.2 |  | 10th of 16 |  |
| SP5 | Sid Fernandez, 35 | 0.1 |  | 10th of 16 |  |
| bullpen | Billy Wagner 0.2, Ramon Garcia 0.2, Jay Powell 0.2 ... (15 relievers) | 1.3 |  | 7th of 16 |  |

Units: lineup 6.9 (2nd of 16); bench 0.7 (10th of 16); rotation 1.8 (11th of 16); bullpen 1.3 (7th of 16); club 10.0 (5th of 16).

Strengths: the lineup as a whole, first base, second base. Weaknesses: none.

What the whole trade does to this club:

*Houston Astros* (that morning: strengths the lineup as a whole, first base, second base; weaknesses none)

- Gets Randy Johnson (SP, 34), projected 1.0 / 2.6 / 2.2: lands at **SP1**, which pushes Sid Fernandez (0.1) down to spare starter 6.
- League ranks, before to after: no. 1 starter 12th to 5th of 16; no. 2 starter 10th to 6th of 16; no. 3 starter 9th to 7th of 16; no. 4 starter 10th to 7th of 16; no. 5 starter 10th to 6th of 16; the rotation as a whole 11th to 6th of 16; the club overall 5th to 3rd of 16 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1998 (rest of) | +1.02 | +0.96 | +1.02 | +0.00 |
| 1999 | +2.62 | +2.43 | +2.62 | +0.00 |
| 2000 | +2.15 | +1.98 | +2.15 | +0.00 |
| three seasons | +5.80 | +5.37 | +5.80 | +0.00 |

**Chart 6. The club that traded for Ryne Sandberg**

Chicago Cubs, morning of 27 January 1982: NL, before the 1982 season. 38 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jody Davis, 25 | 1.3 | Keith Moreland 0.4 | 9th of 12 |  |
| 1B | Bill Buckner, 32 | 0.9 | Bill Hayes 0.3 | 9th of 12 |  |
| 2B | Junior Kennedy, 31 | 0.5 | Scott Fletcher 0.5 | 11th of 12 | **weakness** |
| 3B | Ty Waller, 25 | 0.5 | Pat Tabler 0.3 | 11th of 12 | **weakness** |
| SS | Ivan de Jesus, 29 | 0.1 |  | 12th of 12 | **weakness** |
| LF | Steve Henderson, 29 | 1.2 | Jerry Morales 0.0 | 9th of 12 |  |
| CF | Mel Hall, 21 | 0.4 | Carlos Lezcano 0.1 | 12th of 12 | **weakness** |
| RF | Leon Durham, 24 | 1.9 | Gary Woods 0.2 | 4th of 12 |  |
| SP1 | Randy Martz, 26 | 1.8 |  | 8th of 12 |  |
| SP2 | Mike Griffin, 25 | 0.7 |  | 12th of 12 | **weakness** |
| SP3 | Fergie Jenkins, 39 | 0.6 |  | 11th of 12 | **weakness** |
| SP4 | Allen Ripley, 29 | 0.5 |  | 10th of 12 | **weakness** |
| SP5 | Dan Larson, 27 | 0.4 |  | 8th of 12 |  |
| bullpen | Doug Bird 1.3, Lee Smith 1.0, Bill Caudill 0.9 ... (10 relievers) | 5.2 |  | 1st of 12 | **strength** |

Units: lineup 8.3 (12th of 12); bench 1.6 (11th of 12); rotation 4.4 (11th of 12); bullpen 5.2 (1st of 12); club 17.9 (12th of 12).

Strengths: the bullpen. Weaknesses: the lineup as a whole, the bench, the rotation as a whole, the club overall, second base, third base, shortstop, centre field, no. 2 starter, no. 3 starter, no. 4 starter.

What the whole trade does to this club:

*Chicago Cubs* (that morning: strengths none; weaknesses the lineup as a whole, the rotation as a whole, the club overall, second base, third base, shortstop, centre field, no. 2 starter, no. 3 starter, no. 4 starter)

- Gets Larry Bowa (SS, 36), projected 0.9 / 0.6 / 0.3: lands at **SS**, in place of Ivan de Jesus (0.1), who leaves in the same move.
- Gets Ryne Sandberg (SS, 22), projected 0.3 / 0.5 / 0.6: lands at **SS backup**, an empty place.
- Gives Ivan de Jesus (SS, 29), projected 0.1 / 0.1 / 0.0: held **SS**; his place goes to Larry Bowa (0.9), who arrives in the same move.
- League ranks, before to after: shortstop 12th to 6th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1982 | +1.20 | +1.11 | +1.11 | -0.09 |
| 1983 | +1.04 | +0.91 | +0.93 | -0.11 |
| 1984 | +0.93 | +0.85 | +0.88 | -0.05 |
| three seasons | +3.17 | +2.87 | +2.92 | -0.25 |

**Chart 7. The club that signed Greg Maddux**

Atlanta Braves, morning of 9 December 1992: NL, before the 1993 season. 30 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Greg Olson, 32 | 0.5 | Javy Lopez 0.5 | 9th of 14 |  |
| 1B | David Justice, 27 | 3.0 | Sid Bream 0.8 | 3rd of 14 | **strength** |
| 2B | Mark Lemke, 27 | 0.3 |  | 13th of 14 | **weakness** |
| 3B | Terry Pendleton, 32 | 3.1 |  | 3rd of 14 | **strength** |
| SS | Jeff Blauser, 27 | 1.4 | Rafael Belliard 0.0 | 5th of 14 |  |
| LF | Ron Gant, 28 | 2.6 | Melvin Nieves 0.5 | 4th of 14 | **strength** |
| CF | Deion Sanders, 25 | 1.5 |  | 9th of 14 |  |
| RF | Otis Nixon, 34 | 1.7 | Keith Mitchell 0.4 | 6th of 14 |  |
| SP1 | Tom Glavine, 27 | 3.6 |  | 2nd of 14 | **strength** |
| SP2 | John Smoltz, 26 | 3.0 |  | 1st of 14 | **strength** |
| SP3 | Steve Avery, 23 | 2.6 |  | 1st of 14 | **strength** |
| SP4 | Charlie Leibrandt, 36 | 1.7 |  | 1st of 14 | **strength** |
| SP5 | Pete Smith, 27 | 0.8 |  | 1st of 14 | **strength** |
| bullpen | Kent Mercker 0.8, Mark Wohlers 0.6, Mike Stanton 0.5 ... (6 relievers) | 2.5 |  | 11th of 14 | **weakness** |

Units: lineup 16.3 (6th of 14); bench 2.2 (3rd of 14); rotation 11.7 (1st of 14); bullpen 2.5 (11th of 14); club 30.5 (3rd of 14).

Strengths: the bench, the rotation as a whole, the club overall, first base, third base, left field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter. Weaknesses: the bullpen, second base.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*Atlanta Braves* (that morning: strengths the rotation as a whole, the club overall, first base, third base, left field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter; weaknesses second base)

- Gets Greg Maddux (SP, 27), projected 4.5 / 3.9 / 3.5: lands at **SP1**, which pushes Pete Smith (0.9) down to spare starter 6.
- League ranks, before to after: the club overall 3rd to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1993 | +4.45 | +4.09 | +4.45 | +0.00 |
| 1994 | +3.93 | +3.62 | +3.93 | +0.00 |
| 1995 | +3.46 | +3.20 | +3.46 | +0.00 |
| three seasons | +11.85 | +10.91 | +11.85 | +0.00 |

**Chart 8. The club that signed Barry Bonds**

San Francisco Giants, morning of 8 December 1992: NL, before the 1993 season. 31 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Kirt Manwaring, 27 | 1.8 | Craig Colbert 0.2 | 3rd of 14 | **strength** |
| 1B | Will Clark, 29 | 3.0 | Jim McNamara 0.1 | 4th of 14 | **strength** |
| 2B | Robby Thompson, 31 | 2.8 | John Patterson 0.0 | 4th of 14 | **strength** |
| 3B | Matt Williams, 27 | 2.9 | Greg Litton 0.1 | 4th of 14 | **strength** |
| SS | Royce Clayton, 23 | 1.0 | Mike Benjamin 0.3 | 8th of 14 |  |
| LF | Mark Leonard, 28 | 0.3 | Ted Wood 0.1 | 13th of 14 | **weakness** |
| CF | Darren Lewis, 25 | 0.6 |  | 11th of 14 | **weakness** |
| RF | Willie McGee, 34 | 1.8 | Steve Hosey 0.1 | 3rd of 14 | **strength** |
| SP1 | Trevor Wilson, 27 | 0.6 |  | 13th of 14 | **weakness** |
| SP2 | Buddy Black, 36 | 0.6 |  | 12th of 14 | **weakness** |
| SP3 | Kevin Rogers, 24 | 0.4 |  | 12th of 14 | **weakness** |
| SP4 | John Burkett, 28 | 0.3 |  | 12th of 14 | **weakness** |
| SP5 | Larry Carter, 28 | 0.3 |  | 10th of 14 |  |
| bullpen | Bill Swift 1.8, Rod Beck 1.4, Jeff Brantley 0.8 ... (9 relievers) | 5.6 |  | 1st of 14 | **strength** |

Units: lineup 15.0 (8th of 14); bench 0.7 (13th of 14); rotation 2.5 (12th of 14); bullpen 5.6 (1st of 14); club 23.1 (9th of 14).

Strengths: the bullpen, catcher, first base, second base, third base, right field. Weaknesses: the bench, the rotation as a whole, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*San Francisco Giants* (that morning: strengths catcher, first base, second base, third base, right field; weaknesses the rotation as a whole, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter)

- Gets Barry Bonds (LF, 28), projected 7.2 / 6.5 / 5.8: lands at **LF**, ahead of Mark Leonard (0.3), who goes to LF backup.
- League ranks, before to after: left field 13th to 1st of 14 (strength); the lineup as a whole 8th to 1st of 14 (strength); the bench 13th to 11th of 14; the club overall 9th to 4th of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1993 | +7.23 | +7.15 | +7.15 | -0.08 |
| 1994 | +6.51 | +6.43 | +6.44 | -0.06 |
| 1995 | +5.84 | +5.77 | +5.79 | -0.04 |
| three seasons | +19.57 | +19.35 | +19.38 | -0.19 |

**Chart 9. The club that signed Alex Rodriguez**

Texas Rangers, morning of 26 January 2001: AL, before the 2001 season. 45 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Ivan Rodriguez, 29 | 4.6 | Bill Haselman 0.6 | 1st of 14 | **strength** |
| 1B | Frank Catalanotto, 27 | 0.9 | Andres Galarraga 0.8 | 11th of 14 | **weakness** |
| 2B | Randy Velarde, 38 | 1.9 | Michael Young 0.3 | 4th of 14 | **strength** |
| 3B | Ken Caminiti, 38 | 0.8 | Mike Lamb 0.3 | 10th of 14 |  |
| SS | Scott Sheldon, 32 | 0.2 | Kelly Dransfeldt 0.2 | 14th of 14 | **weakness** |
| LF | Rusty Greer, 32 | 1.7 | Ricky Ledee 0.4 | 8th of 14 |  |
| CF | Ruben Mateo, 23 | 1.4 | Chad Curtis 0.6 | 11th of 14 | **weakness** |
| RF | Gabe Kapler, 25 | 1.7 | Mike Simms 0.3 | 7th of 14 |  |
| DH | Rafael Palmeiro, 36 | 2.5 | Edwin Diaz 0.2 | 3rd of 14 | **strength** |
| SP1 | Kenny Rogers, 36 | 3.0 |  | 4th of 14 | **strength** |
| SP2 | Rick Helling, 30 | 2.4 |  | 4th of 14 | **strength** |
| SP3 | Darren Oliver, 30 | 0.6 |  | 14th of 14 | **weakness** |
| SP4 | Ryan Glynn, 26 | 0.5 |  | 14th of 14 | **weakness** |
| SP5 | Justin Thompson, 28 | 0.4 |  | 12th of 14 | **weakness** |
| bullpen | Doug Davis 0.9, Mike Venafro 0.7, Jeff Zimmerman 0.7 ... (17 relievers) | 5.0 |  | 2nd of 14 | **strength** |

Units: lineup 18.5 (8th of 14); bench 2.7 (3rd of 14); rotation 7.4 (9th of 14); bullpen 5.0 (2nd of 14); club 30.9 (6th of 14).

Strengths: the bench, the bullpen, catcher, second base, designated hitter, no. 1 starter, no. 2 starter. Weaknesses: first base, shortstop, centre field, no. 3 starter, no. 4 starter, no. 5 starter.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*Texas Rangers* (that morning: strengths catcher, second base, no. 1 starter, no. 2 starter; weaknesses first base, shortstop, centre field, no. 3 starter, no. 4 starter, no. 5 starter)

- Gets Alex Rodriguez (SS, 25), projected 7.2 / 7.1 / 6.7: lands at **SS**, ahead of Scott Sheldon (0.2), who goes to SS backup.
- League ranks, before to after: shortstop 14th to 1st of 14 (strength); the lineup as a whole 8th to 1st of 14 (strength); the club overall 6th to 2nd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2001 | +7.20 | +7.11 | +7.11 | -0.08 |
| 2002 | +7.05 | +6.97 | +6.99 | -0.06 |
| 2003 | +6.66 | +6.59 | +6.62 | -0.04 |
| three seasons | +20.91 | +20.68 | +20.72 | -0.19 |

**Chart 10. The club that signed Jason Giambi**

New York Yankees, morning of 18 December 2001: AL, before the 2002 season. 34 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jorge Posada, 31 | 2.4 | Todd Greene 0.0 | 2nd of 14 | **strength** |
| 1B | Bobby Estalella, 27 (at the discount: not his position) | 0.7 | Nick Johnson 0.4 | 13th of 14 | **weakness** |
| 2B | Alfonso Soriano, 26 | 0.4 | Enrique Wilson 0.0 | 14th of 14 | **weakness** |
| 3B | Robin Ventura, 34 | 2.0 |  | 5th of 14 |  |
| SS | Derek Jeter, 28 | 4.3 | Erick Almonte 0.4 | 2nd of 14 | **strength** |
| LF | Rondell White, 30 | 1.7 | Gerald Williams 0.2 | 4th of 14 | **strength** |
| CF | Bernie Williams, 33 | 3.7 | Clay Bellinger 0.0 | 3rd of 14 | **strength** |
| RF | John Vander Wal, 36 | 0.8 | Juan Rivera 0.3 | 12th of 14 | **weakness** |
| DH | Shane Spencer, 30 | 1.0 | Scott Seabol 0.2 | 9th of 14 |  |
| SP1 | Mike Mussina, 33 | 3.9 |  | 2nd of 14 | **strength** |
| SP2 | Roger Clemens, 39 | 2.8 |  | 3rd of 14 | **strength** |
| SP3 | Andy Pettitte, 30 | 2.1 |  | 3rd of 14 | **strength** |
| SP4 | Orlando Hernandez, 36 | 1.3 |  | 3rd of 14 | **strength** |
| SP5 | Ted Lilly, 26 | 0.4 |  | 10th of 14 |  |
| bullpen | Mariano Rivera 1.3, Steve Karsay 1.0, Ramiro Mendoza 0.9 ... (8 relievers) | 4.5 |  | 2nd of 14 | **strength** |

Units: lineup 18.0 (6th of 14); bench 1.1 (13th of 14); rotation 11.3 (3rd of 14); bullpen 4.5 (2nd of 14); club 33.8 (4th of 14).

Strengths: the rotation as a whole, the bullpen, the club overall, catcher, shortstop, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter. Weaknesses: the bench, first base, second base, right field.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*New York Yankees* (that morning: strengths the rotation as a whole, the club overall, catcher, shortstop, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter; weaknesses first base, second base, right field)

- Gets Jason Giambi (1B, 31), projected 6.0 / 5.1 / 4.2: lands at **1B**, ahead of Bobby Estalella (0.8), who goes to C backup.
- League ranks, before to after: first base 13th to 1st of 14 (strength); the lineup as a whole 6th to 2nd of 14 (strength); the bench 13th to 8th of 14 (no longer a weakness); the club overall 4th to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2002 | +5.96 | +5.88 | +5.88 | -0.08 |
| 2003 | +5.12 | +4.97 | +5.00 | -0.12 |
| 2004 | +4.23 | +4.16 | +4.19 | -0.05 |
| three seasons | +15.31 | +15.01 | +15.06 | -0.25 |

**Chart 11. Random pick**

Houston Astros, morning of 15 December 1970: NL, before the 1971 season. 37 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jack Hiatt, 28 | 1.1 | Johnny Edwards 0.8 | 7th of 12 |  |
| 1B | John Mayberry, 22 | 0.8 | Larry Howard 0.6 | 9th of 12 |  |
| 2B | Joe Morgan, 27 | 2.7 | Julio Gotay 0.0 | 2nd of 12 | **strength** |
| 3B | Doug Rader, 26 | 2.5 | Marty Martinez 0.0 | 6th of 12 |  |
| SS | Denis Menke, 30 | 2.2 | Roger Metzger 0.3 | 1st of 12 | **strength** |
| LF | Jim Wynn, 29 | 4.4 | Bob Watson 0.6 | 1st of 12 | **strength** |
| CF | Cesar Cedeno, 20 | 2.1 | Don Bosch 0.0 | 6th of 12 |  |
| RF | Norm Miller, 25 | 0.8 | Keith Lampard 0.4 | 11th of 12 | **weakness** |
| SP1 | Larry Dierker, 24 | 3.9 |  | 4th of 12 |  |
| SP2 | Denny Lemaster, 32 | 1.8 |  | 8th of 12 |  |
| SP3 | Don Wilson, 26 | 1.5 |  | 7th of 12 |  |
| SP4 | Tom Griffin, 23 | 1.2 |  | 6th of 12 |  |
| SP5 | Ken Forsch, 24 | 0.3 |  | 10th of 12 | **weakness** |
| bullpen | Jim Ray 1.2, Ron Cook 1.0, Jack Billingham 0.7 ... (13 relievers) | 4.9 |  | 2nd of 12 | **strength** |

Units: lineup 18.7 (6th of 12); bench 2.1 (9th of 12); rotation 8.7 (6th of 12); bullpen 4.9 (2nd of 12); club 32.4 (7th of 12).

Strengths: the bullpen, second base, shortstop, left field. Weaknesses: right field, no. 5 starter.

**Chart 12. Random pick**

Baltimore Orioles, morning of 20 March 2012: AL, before the 2012 season. 57 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Matt Wieters, 26 | 3.4 | Ronny Paulino 0.3 | 1st of 14 | **strength** |
| 1B | Mark Reynolds, 28 | 0.9 | Taylor Teagarden 0.2 | 11th of 14 | **weakness** |
| 2B | Brian Roberts, 34 | 0.5 | Blake Davis 0.2 | 13th of 14 | **weakness** |
| 3B | Robert Andino, 28 | 1.3 | Wilson Betemit 0.4 | 9th of 14 |  |
| SS | J. J. Hardy, 29 | 1.9 | Steven Tolleson 0.2 | 8th of 14 |  |
| LF | Endy Chavez, 34 | 0.4 |  | 14th of 14 | **weakness** |
| CF | Adam Jones, 26 | 2.6 |  | 6th of 14 |  |
| RF | Nick Markakis, 28 | 1.9 | Jai Miller 0.2 | 5th of 14 |  |
| DH | Nolan Reimold, 28 | 0.8 | Ryan Adams 0.2 | 10th of 14 |  |
| SP1 | Tommy Hunter, 25 | 1.2 |  | 14th of 14 | **weakness** |
| SP2 | Jason Hammel, 29 | 1.0 |  | 13th of 14 | **weakness** |
| SP3 | Zack Britton, 24 | 0.9 |  | 11th of 14 | **weakness** |
| SP4 | Jake Arrieta, 26 | 0.8 |  | 7th of 14 |  |
| SP5 | Brad Bergesen, 26 | 0.6 |  | 3rd of 14 | **strength** |
| bullpen | Jim Johnson 0.9, Alfredo Simon 0.5, Luis Ayala 0.4 ... (20 relievers) | 4.5 |  | 7th of 14 |  |

Units: lineup 15.4 (11th of 14); bench 1.6 (13th of 14); rotation 5.5 (12th of 14); bullpen 4.5 (7th of 14); club 25.4 (11th of 14).

Strengths: catcher, no. 5 starter. Weaknesses: the lineup as a whole, the bench, the rotation as a whole, the club overall, first base, second base, left field, no. 1 starter, no. 2 starter, no. 3 starter.

**Chart 13. Random pick**

Colorado Rockies, morning of 1 July 1999: NL, in season, 52% of the 1999 schedule left (projections are for the rest of it). 52 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jeff Reed, 36 | 0.5 | Mark Strittmatter 0.0 | 5th of 16 |  |
| 1B | Todd Helton, 25 | 1.1 | Mike Kelly 0.1 | 5th of 16 |  |
| 2B | Mike Lansing, 31 | 0.6 | Chris Sexton 0.1 | 9th of 16 |  |
| 3B | Vinny Castilla, 31 | 1.6 | Chris Petersen 0.1 | 5th of 16 |  |
| SS | Neifi Perez, 26 | 0.2 | Kurt Abbott 0.0 | 15th of 16 | **weakness** |
| LF | Derrick Gibson, 24 | 0.3 | Dante Bichette 0.2 | 16th of 16 | **weakness** |
| CF | Darryl Hamilton, 34 | 0.7 | Pat Watkins 0.2 | 12th of 16 |  |
| RF | Larry Walker, 32 | 2.7 | Edgard Clemente 0.2 | 2nd of 16 | **strength** |
| SP1 | John Thomson, 25 | 1.0 |  | 13th of 16 | **weakness** |
| SP2 | Darryl Kile, 30 | 1.0 |  | 5th of 16 |  |
| SP3 | Brian Bohanon, 30 | 0.8 |  | 4th of 16 | **strength** |
| SP4 | Jamey Wright, 24 | 0.5 |  | 4th of 16 | **strength** |
| SP5 | Pedro Astacio, 30 | 0.5 |  | 1st of 16 | **strength** |
| bullpen | Chuck McElroy 0.5, Dave Veres 0.4, Mike DeJean 0.4 ... (14 relievers) | 2.2 |  | 9th of 16 |  |

Units: lineup 8.4 (9th of 16); bench 0.8 (16th of 16); rotation 4.7 (5th of 16); bullpen 2.2 (9th of 16); club 15.4 (6th of 16).

Strengths: right field, no. 3 starter, no. 4 starter, no. 5 starter. Weaknesses: the bench, shortstop, left field, no. 1 starter.

**Chart 14. Random pick**

St. Louis Cardinals, morning of 1 July 1980: NL, in season, 54% of the 1980 schedule left (projections are for the rest of it). 35 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Ted Simmons, 30 | 1.9 | Terry Kennedy 0.2 | 4th of 12 |  |
| 1B | Keith Hernandez, 26 | 2.5 | Ken Reitz 0.1 | 1st of 12 | **strength** |
| 2B | Tom Herr, 24 | 0.2 | Mike Phillips 0.1 | 10th of 12 | **weakness** |
| 3B | Ken Oberkfell, 24 | 1.3 | Wayne Garrett 0.2 | 5th of 12 |  |
| SS | Garry Templeton, 24 | 2.0 | Mike Ramsey 0.1 | 1st of 12 | **strength** |
| LF | Tony Scott, 28 | 0.4 | Keith Smith 0.2 | 11th of 12 | **weakness** |
| CF | George Hendrick, 30 | 1.3 |  | 6th of 12 |  |
| RF | Bobby Bonds, 34 | 1.4 | Leon Durham 0.2 | 5th of 12 |  |
| SP1 | Pete Vuckovich, 27 | 1.2 |  | 11th of 12 | **weakness** |
| SP2 | John Fulgham, 24 | 1.1 |  | 5th of 12 |  |
| SP3 | Silvio Martinez, 24 | 0.9 |  | 4th of 12 |  |
| SP4 | Bob Forsch, 30 | 0.8 |  | 1st of 12 | **strength** |
| SP5 | Bob Sykes, 25 | 0.2 |  | 6th of 12 |  |
| bullpen | Mark Littell 0.5, Don Hood 0.4, Roy Thomas 0.3 ... (10 relievers) | 2.0 |  | 6th of 12 |  |

Units: lineup 12.0 (3rd of 12); bench 1.0 (11th of 12); rotation 4.1 (8th of 12); bullpen 2.0 (6th of 12); club 18.1 (5th of 12).

Strengths: the lineup as a whole, first base, shortstop, no. 4 starter. Weaknesses: the bench, second base, left field, no. 1 starter.

**Chart 15. Random pick**

Texas Rangers, morning of 15 December 1982: AL, before the 1983 season. 44 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jim Sundberg, 32 | 3.0 | Bob Johnson 0.3 | 2nd of 14 | **strength** |
| 1B | Nick Capra, 25 (at the discount: not his position) | 0.4 | Dave Hostetler 0.3 | 14th of 14 | **weakness** |
| 2B | Mark Wagner, 29 (at the discount: not his position) | 0.4 | Mike Richardt 0.3 | 14th of 14 | **weakness** |
| 3B | Buddy Bell, 31 | 5.7 | Bill Stein 0.3 | 1st of 14 | **strength** |
| SS | Bucky Dent, 31 | 0.9 | Ramon Aviles 0.1 | 8th of 14 |  |
| LF | Pete O'Brien, 25 | 0.5 | Larry Parrish 0.1 | 12th of 14 | **weakness** |
| CF | George Wright, 24 | 1.6 | Terry Bogener 0.1 | 7th of 14 |  |
| RF | Billy Sample, 28 | 1.4 | Bob Jones 0.3 | 8th of 14 |  |
| DH | Mickey Rivers, 34 (at the discount: not a DH before) | 0.6 | Pat Putnam 0.2 | 13th of 14 | **weakness** |
| SP1 | Charlie Hough, 35 | 1.4 |  | 14th of 14 | **weakness** |
| SP2 | Frank Tanana, 29 | 1.2 |  | 13th of 14 | **weakness** |
| SP3 | Jon Matlack, 33 | 1.0 |  | 11th of 14 | **weakness** |
| SP4 | Rick Honeycutt, 29 | 0.9 |  | 9th of 14 |  |
| SP5 | John Butcher, 26 | 0.7 |  | 6th of 14 |  |
| bullpen | Dave Schmidt 1.1, Danny Darwin 0.8, Tom Henke 0.4 ... (11 relievers) | 3.2 |  | 11th of 14 | **weakness** |

Units: lineup 16.1 (11th of 14); bench 1.6 (10th of 14); rotation 6.2 (12th of 14); bullpen 3.2 (11th of 14); club 25.6 (12th of 14).

Strengths: catcher, third base. Weaknesses: the lineup as a whole, the rotation as a whole, the bullpen, the club overall, first base, second base, left field, designated hitter, no. 1 starter, no. 2 starter, no. 3 starter.

## 10. Ten trades, the old way and the new way

Seven famous trades and three random ones (seed 1969; two-club trades in which each club gets at least one big leaguer projected for a win or more the next season). For each club: where each man it gets would play and whom he pushes aside, who steps in for each man it gives up, and the change in the club's projected wins for three seasons, three ways. **Old way**: the players' own projections added up, the same for any club. **Through the depth chart**: the club rebuilt with and without the move. **Blend**: the fitted mix (hitters through the chart, fading over the later seasons; pitchers the old way; section 6). These are projected wins only. Salary, years of control, the standings and minor leaguers belong to the grade, not to this layer, so none of these numbers is a verdict on a trade.

**Trade 1. 10 December 1971: the Nolan Ryan / Jim Fregosi trade**

*California Angels* (that morning: strengths first base, second base, shortstop, no. 5 starter; weaknesses catcher, left field, right field)

- Gets Nolan Ryan (SP, 25), projected 0.9 / 0.9 / 0.9: lands at **SP5**, which pushes Alan Foster (0.8) down to spare starter 6.
- Gets Don Rose (RP, 25), projected 0.1 / 0.1 / 0.1: lands at **RP6**, which pushes Harvey Shank (0.1) down to spare reliever 8.
- Gets Leroy Stanton (RF, 26), projected 0.2 / 0.2 / 0.2: lands at **RF third string**, ahead of Tommie Reynolds (0.3), who goes to LF backup.
- Gets Frank Estrada (C, 24), projected 0.3 / 0.5 / 0.5: lands at **C**, ahead of Art Kusnyer (0.1), who goes to C backup.
- Gives Jim Fregosi (SS, 30), projected 2.6 / 2.3 / 1.9: held **SS**; next man up Leo Cardenas (2.2), from 3B.
- League ranks, before to after: first base 3rd to 9th of 12 (no longer a strength); third base 9th to 6th of 12; the lineup as a whole 8th to 11th of 12 (weakness); the bench 3rd to 8th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | -1.01 | -0.34 | +0.03 | +1.04 |
| 1973 | -0.51 | -0.53 | -0.23 | +0.29 |
| 1974 | -0.19 | -0.29 | -0.04 | +0.15 |
| three seasons | -1.71 | -1.16 | -0.24 | +1.48 |

*New York Mets* (that morning: strengths the rotation as a whole, shortstop, left field, centre field, no. 1 starter, no. 4 starter, no. 5 starter; weaknesses first base, third base, right field)

- Gets Jim Fregosi (SS, 30), projected 2.6 / 2.3 / 1.9: lands at **3B**, ahead of Wayne Garrett (1.1), who goes to 3B backup.
- Gives Nolan Ryan (SP, 25), projected 0.9 / 0.9 / 0.9: held **SP5**; next man up Jim McAndrew (0.6), from spare starter 6.
- Gives Don Rose (RP, 25), projected 0.1 / 0.1 / 0.1: held **RP6**; next man up Jerry Robertson (0.0), from spare reliever 8.
- Gives Leroy Stanton (RF, 26), projected 0.2 / 0.2 / 0.2: held **RF third string**; next man up George Spriggs (0.0), from the end of the bench.
- Gives Frank Estrada (C, 24), projected 0.3 / 0.5 / 0.5: held **1B backup**; next man up Mike Jorgensen (0.4), from RF backup.
- League ranks, before to after: third base 10th to 6th of 12 (no longer a weakness); no. 5 starter 3rd to 7th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | +1.01 | +0.77 | +0.55 | -0.46 |
| 1973 | +0.51 | +0.33 | +0.17 | -0.34 |
| 1974 | +0.19 | +0.09 | -0.02 | -0.20 |
| three seasons | +1.71 | +1.19 | +0.70 | -1.01 |

**Trade 2. 29 November 1971: the Joe Morgan / Lee May trade**

*Cincinnati Reds* (that morning: strengths the lineup as a whole, the club overall, catcher, first base, third base; weaknesses second base, no. 2 starter)

- Gets Joe Morgan (2B, 28), projected 3.5 / 3.1 / 2.8: lands at **2B**, in place of Tommy Helms (0.4), who leaves in the same move.
- Gets Denis Menke (SS, 31), projected 1.1 / 0.9 / 0.7: lands at **SS**, ahead of Dave Concepcion (1.1), who goes to SS backup.
- Gets Jack Billingham (SP, 29), projected 1.0 / 0.8 / 0.7: lands at **SP4**, which pushes Jim Merritt (0.6) down to spare starter 6.
- Gets Cesar Geronimo (LF, 24), projected 0.1 / 0.2 / 0.3: lands at **LF third string**, ahead of Willie Smith (0.0), who goes to RF third string.
- Gives Lee May (1B, 29), projected 2.8 / 2.5 / 2.2: held **1B**; next man up George Foster (1.8), from CF backup.
- Gives Tommy Helms (2B, 31), projected 0.4 / 0.3 / 0.2: held **2B**; his place goes to Joe Morgan (3.5), who arrives in the same move.
- Gives Jimmy Stewart (LF, 33), projected 0.1 / 0.1 / 0.0: held **2B backup**; next man up Darrel Chaney (0.1), from SS third string.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Ed Armbrister)
- League ranks, before to after: first base 3rd to 6th of 12 (no longer a strength); second base 11th to 1st of 12 (strength); no. 5 starter 7th to 5th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | +2.34 | +2.11 | +2.28 | -0.06 |
| 1973 | +2.24 | +2.00 | +2.18 | -0.06 |
| 1974 | +2.06 | +1.88 | +2.04 | -0.03 |
| three seasons | +6.64 | +6.00 | +6.50 | -0.14 |

*Houston Astros* (that morning: strengths second base, no. 2 starter, no. 3 starter; weaknesses catcher, first base, left field)

- Gets Lee May (1B, 29), projected 2.8 / 2.5 / 2.2: lands at **1B**, in place of Denis Menke (1.1), who leaves in the same move.
- Gets Tommy Helms (2B, 31), projected 0.4 / 0.3 / 0.2: lands at **2B**, in place of Joe Morgan (3.5), who leaves in the same move.
- Gets Jimmy Stewart (LF, 33), projected 0.1 / 0.1 / 0.0: lands at **3B backup**, an empty place.
- Gives Joe Morgan (2B, 28), projected 3.5 / 3.1 / 2.8: held **2B**; his place goes to Tommy Helms (0.4), who arrives in the same move.
- Gives Denis Menke (SS, 31), projected 1.1 / 0.9 / 0.7: held **1B**; his place goes to Lee May (2.8), who arrives in the same move.
- Gives Jack Billingham (SP, 29), projected 1.0 / 0.8 / 0.7: held **SP4**; next man up J. R. Richard (0.4), from spare starter 6.
- Gives Cesar Geronimo (LF, 24), projected 0.1 / 0.2 / 0.3: was at **the end of the bench**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Ed Armbrister)
- League ranks, before to after: first base 10th to 4th of 12 (no longer a weakness); second base 1st to 11th of 12 (weakness); centre field 4th to 7th of 12; no. 4 starter 7th to 12th of 12 (weakness); the lineup as a whole 6th to 8th of 12; the club overall 7th to 9th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | -2.34 | -2.15 | -2.29 | +0.05 |
| 1973 | -2.24 | -1.92 | -2.09 | +0.14 |
| 1974 | -2.06 | -1.83 | -2.01 | +0.06 |
| three seasons | -6.64 | -5.90 | -6.39 | +0.25 |

**Trade 3. 15 June 1977: the Tom Seaver / Pat Zachry trade**

*Cincinnati Reds* (that morning: strengths the lineup as a whole, the club overall, catcher, second base, shortstop, left field, centre field, right field; weaknesses the rotation as a whole, no. 1 starter, no. 5 starter)

- Gets Tom Seaver (SP, 32), projected 2.4 / 3.3 / 2.8: lands at **SP1**, in place of Pat Zachry (1.0), who leaves in the same move.
- Gives Pat Zachry (SP, 25), projected 1.0 / 1.6 / 1.5: held **SP3**; his place goes to Tom Seaver (2.4), who arrives in the same move.
- Gives Doug Flynn (2B, 26), projected 0.4 / 0.7 / 0.7: held **SS backup**; next man up Rudy Meoli (0.1), from 1B backup.
- Not valued by this layer (no big-league record on the day): also gives 2 minor leaguers (Steve Henderson, Dan Norman)
- League ranks, before to after: no. 1 starter 12th to 4th of 12 (no longer a weakness); the rotation as a whole 11th to 7th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1977 (rest of) | +1.01 | +1.11 | +1.12 | +0.11 |
| 1978 | +1.05 | +1.25 | +1.22 | +0.16 |
| 1979 | +0.70 | +0.89 | +0.82 | +0.12 |
| three seasons | +2.75 | +3.26 | +3.15 | +0.40 |

*New York Mets* (that morning: strengths the rotation as a whole, no. 1 starter, no. 2 starter, no. 3 starter; weaknesses right field)

- Gets Pat Zachry (SP, 25), projected 1.0 / 1.6 / 1.5: lands at **SP3**, in place of Tom Seaver (2.4), who leaves in the same move.
- Gets Doug Flynn (2B, 26), projected 0.4 / 0.7 / 0.7: lands at **2B backup**, ahead of Doug Clarey (0.2), who goes to 2B third string.
- Gives Tom Seaver (SP, 32), projected 2.4 / 3.3 / 2.8: held **SP1**; his place goes to Pat Zachry (1.0), who arrives in the same move.
- Not valued by this layer (no big-league record on the day): also gets 2 minor leaguers (Steve Henderson, Dan Norman)
- League ranks, before to after: no. 3 starter 1st to 7th of 12 (no longer a strength); the rotation as a whole 2nd to 4th of 12 (no longer a strength); the club overall 6th to 8th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1977 (rest of) | -1.01 | -1.14 | -1.16 | -0.15 |
| 1978 | -1.05 | -1.29 | -1.26 | -0.21 |
| 1979 | -0.70 | -0.93 | -0.85 | -0.15 |
| three seasons | -2.75 | -3.36 | -3.27 | -0.52 |

**Trade 4. 15 June 1983: the Keith Hernandez / Neil Allen trade**

*New York Mets* (that morning: strengths none; weaknesses the lineup as a whole, the club overall, first base, third base, no. 1 starter, no. 2 starter, no. 3 starter)

- Gets Keith Hernandez (1B, 29), projected 2.3 / 3.4 / 3.0: lands at **1B**, ahead of Ron Hodges (0.5), who goes to C backup.
- Gives Neil Allen (RP, 25), projected 0.6 / 1.0 / 0.9: held **RP3**; next man up Steve Ratzer (0.0), from spare reliever 8.
- Gives Rick Ownbey (SP, 25), projected 0.4 / 0.6 / 0.6: held **SP4**; next man up Walt Terrell (0.2), from spare starter 6.
- League ranks, before to after: first base 11th to 2nd of 12 (strength); no. 5 starter 4th to 9th of 12; bullpen 5th to 8th of 12; the lineup as a whole 11th to 9th of 12 (no longer a weakness); the rotation as a whole 9th to 10th of 12 (weakness); the club overall 12th to 9th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1983 (rest of) | +1.30 | +1.27 | +1.14 | -0.16 |
| 1984 | +1.74 | +1.62 | +1.48 | -0.26 |
| 1985 | +1.49 | +1.31 | +1.26 | -0.23 |
| three seasons | +4.53 | +4.21 | +3.89 | -0.64 |

*St. Louis Cardinals* (that morning: strengths the lineup as a whole, the club overall, first base, second base, shortstop, left field, no. 4 starter, no. 5 starter; weaknesses none)

- Gets Neil Allen (RP, 25), projected 0.6 / 1.0 / 0.9: lands at **RP1**, which pushes Dave Von Ohlen (0.1) down to spare reliever 8.
- Gets Rick Ownbey (SP, 25), projected 0.4 / 0.6 / 0.6: lands at **spare starter 6**, an empty place.
- Gives Keith Hernandez (1B, 29), projected 2.3 / 3.4 / 3.0: held **1B**; next man up David Green (0.8), from CF.
- League ranks, before to after: first base 1st to 9th of 12 (no longer a strength); bullpen 11th to 9th of 12 (no longer a weakness); the lineup as a whole 2nd to 4th of 12 (no longer a strength); the bench 8th to 11th of 12 (weakness); the club overall 3rd to 5th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1983 (rest of) | -1.30 | -1.37 | -1.23 | +0.07 |
| 1984 | -1.74 | -1.83 | -1.61 | +0.13 |
| 1985 | -1.49 | -1.60 | -1.42 | +0.07 |
| three seasons | -4.53 | -4.80 | -4.26 | +0.27 |

**Trade 5. 5 December 1990: the Roberto Alomar / Fred McGriff trade**

*San Diego Padres* (that morning: strengths the rotation as a whole, catcher, second base, shortstop, no. 1 starter, no. 2 starter, no. 3 starter; weaknesses third base, left field, centre field, no. 5 starter)

- Gets Fred McGriff (1B, 27), projected 4.9 / 4.6 / 4.1: lands at **1B**, ahead of Jack Clark (2.1), who goes to 1B backup.
- Gets Tony Fernandez (SS, 29), projected 3.2 / 2.9 / 2.5: lands at **SS**, ahead of Bip Roberts (3.9), who goes to 3B.
- Gives Joe Carter (CF, 31), projected 0.3 / 0.2 / 0.1: held **CF backup**; next man up Shawn Abner (0.0), from CF third string.
- Gives Roberto Alomar (2B, 23), projected 4.1 / 4.6 / 4.8: held **2B**; next man up Paul Faries (0.4), from 3B.
- League ranks, before to after: first base 7th to 1st of 12 (strength); second base 2nd to 12th of 12 (weakness); third base 12th to 1st of 12 (strength); shortstop 3rd to 4th of 12 (no longer a strength); the lineup as a whole 7th to 2nd of 12 (strength); the bench 9th to 5th of 12; the club overall 5th to 2nd of 12 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1991 | +3.76 | +3.32 | +3.32 | -0.44 |
| 1992 | +2.60 | +2.31 | +2.36 | -0.24 |
| 1993 | +1.72 | +1.53 | +1.60 | -0.12 |
| three seasons | +8.08 | +7.15 | +7.27 | -0.81 |

*Toronto Blue Jays* (that morning: strengths the lineup as a whole, the club overall, first base, third base, shortstop; weaknesses right field, no. 5 starter)

- Gets Joe Carter (CF, 31), projected 0.3 / 0.2 / 0.1: lands at **CF backup**, ahead of Rob Ducey (0.5), who goes to LF backup.
- Gets Roberto Alomar (2B, 23), projected 4.1 / 4.6 / 4.8: lands at **2B**, ahead of Manuel Lee (1.2), who goes to SS.
- Gives Fred McGriff (1B, 27), projected 4.9 / 4.6 / 4.1: held **1B**; next man up John Olerud (1.8), from DH.
- Gives Tony Fernandez (SS, 29), projected 3.2 / 2.9 / 2.5: held **SS**; next man up Manuel Lee (1.2), from 2B.
- League ranks, before to after: catcher 5th to 13th of 14 (weakness); first base 1st to 9th of 14 (no longer a strength); second base 10th to 1st of 14 (strength); shortstop 3rd to 9th of 14 (no longer a strength); the lineup as a whole 2nd to 4th of 14; the bench 5th to 7th of 14; the club overall 2nd to 5th of 14 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1991 | -3.76 | -3.65 | -3.65 | +0.11 |
| 1992 | -2.60 | -2.43 | -2.46 | +0.14 |
| 1993 | -1.72 | -1.51 | -1.59 | +0.13 |
| three seasons | -8.08 | -7.60 | -7.70 | +0.38 |

**Trade 6. 31 July 1997: the Mark McGwire / T. J. Mathews trade**

*Oakland Athletics* (that morning: strengths first base; weaknesses the lineup as a whole, the rotation as a whole, the club overall, catcher, shortstop, centre field, right field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter)

- Gets Eric Ludwick (RP, 25), projected 0.0 / 0.1 / 0.1: lands at **spare reliever 17**, an empty place.
- Gets T. J. Mathews (RP, 27), projected 0.2 / 0.6 / 0.5: lands at **RP4**, which pushes Aaron Small (0.1) down to spare reliever 8.
- Gives Mark McGwire (1B, 33), projected 1.5 / 3.6 / 2.7: held **1B**; next man up Scott Spiezio (0.2), from 3B backup.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Blake Stein)
- League ranks, before to after: first base 2nd to 14th of 14 (weakness); the lineup as a whole 11th to 14th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1997 (rest of) | -1.20 | -1.22 | -1.16 | +0.04 |
| 1998 | -2.81 | -2.84 | -2.69 | +0.13 |
| 1999 | -2.05 | -2.02 | -1.93 | +0.12 |
| three seasons | -6.06 | -6.08 | -5.78 | +0.28 |

*St. Louis Cardinals* (that morning: strengths third base, shortstop, centre field, right field, no. 3 starter; weaknesses first base, second base, no. 4 starter, no. 5 starter)

- Gets Mark McGwire (1B, 33), projected 1.5 / 3.6 / 2.7: lands at **1B**, ahead of John Mabry (0.3), who goes to RF backup.
- Gives Eric Ludwick (RP, 25), projected 0.0 / 0.1 / 0.1: held **spare reliever 8**.
- Gives T. J. Mathews (RP, 27), projected 0.2 / 0.6 / 0.5: held **RP1**; next man up Rigo Beltran (0.0), from spare reliever 9.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Blake Stein)
- League ranks, before to after: first base 13th to 2nd of 14 (strength); bullpen 12th to 14th of 14; the lineup as a whole 5th to 1st of 14 (strength); the bench 4th to 2nd of 14; the club overall 6th to 3rd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1997 (rest of) | +1.20 | +1.14 | +1.11 | -0.09 |
| 1998 | +2.81 | +2.57 | +2.54 | -0.27 |
| 1999 | +2.05 | +1.80 | +1.85 | -0.20 |
| three seasons | +6.06 | +5.52 | +5.50 | -0.57 |

**Trade 7. 28 November 2014: the Josh Donaldson / Brett Lawrie trade**

*Oakland Athletics* (that morning: strengths the lineup as a whole, the club overall, catcher, third base, right field, no. 5 starter; weaknesses second base, shortstop, centre field)

- Gets Brett Lawrie (3B, 25), projected 2.7 / 2.8 / 2.7: lands at **3B**, in place of Josh Donaldson (4.8), who leaves in the same move.
- Gets Sean Nolin (SP, 25), projected 0.2 / 0.2 / 0.2: lands at **spare starter 8**, an empty place.
- Gets Kendall Graveman (RP, 24), projected 0.2 / 0.2 / 0.2: lands at **RP7**, which pushes Evan Scribner (0.2) down to spare reliever 8.
- Gives Josh Donaldson (3B, 29), projected 4.8 / 4.3 / 3.8: held **3B**; his place goes to Brett Lawrie (2.7), who arrives in the same move.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Franklin Barreto)
- League ranks, before to after: third base 1st to 5th of 15 (no longer a strength); bullpen 8th to 6th of 15; the lineup as a whole 3rd to 9th of 15 (no longer a strength); the club overall 2nd to 9th of 15 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2015 | -1.73 | -1.97 | -1.73 | -0.00 |
| 2016 | -1.11 | -1.33 | -1.11 | +0.00 |
| 2017 | -0.74 | -0.93 | -0.74 | +0.00 |
| three seasons | -3.58 | -4.23 | -3.58 | +0.00 |

*Toronto Blue Jays* (that morning: strengths catcher, first base, shortstop, right field, no. 4 starter; weaknesses second base, left field, centre field)

- Gets Josh Donaldson (3B, 29), projected 4.8 / 4.3 / 3.8: lands at **3B**, in place of Brett Lawrie (2.7), who leaves in the same move.
- Gives Brett Lawrie (3B, 25), projected 2.7 / 2.8 / 2.7: held **3B**; his place goes to Josh Donaldson (4.8), who arrives in the same move.
- Gives Sean Nolin (SP, 25), projected 0.2 / 0.2 / 0.2: held **spare starter 8**.
- Gives Kendall Graveman (RP, 24), projected 0.2 / 0.2 / 0.2: held **spare reliever 9**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Franklin Barreto)
- League ranks, before to after: third base 6th to 2nd of 15 (strength); the lineup as a whole 5th to 3rd of 15 (strength); the club overall 7th to 2nd of 15 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2015 | +1.73 | +1.87 | +1.73 | +0.00 |
| 2016 | +1.11 | +1.26 | +1.11 | -0.00 |
| 2017 | +0.74 | +0.87 | +0.74 | +0.00 |
| three seasons | +3.58 | +4.00 | +3.58 | +0.00 |

**Trade 8. 13 December 1999: random pick (Colorado Rockies and Tampa Bay Devil Rays)**

*Colorado Rockies* (that morning: strengths right field, no. 5 starter; weaknesses the lineup as a whole, catcher, second base, shortstop, centre field)

- Gets Rolando Arrojo (SP, 34), projected 1.8 / 1.5 / 1.2: lands at **SP3**, which pushes Bobby Jones (0.8) down to spare starter 6.
- Gets Aaron Ledesma (SS, 29), projected 0.7 / 0.6 / 0.5: lands at **3B**, in place of Vinny Castilla (1.7), who leaves in the same move.
- Gives Vinny Castilla (3B, 32), projected 1.7 / 1.4 / 1.0: held **3B**; his place goes to Aaron Ledesma (0.7), who arrives in the same move.
- League ranks, before to after: third base 8th to 15th of 16 (weakness); no. 3 starter 7th to 3rd of 16 (strength); no. 4 starter 9th to 3rd of 16 (strength); the rotation as a whole 7th to 3rd of 16 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2000 | +0.79 | +0.41 | +0.79 | +0.00 |
| 2001 | +0.74 | +0.41 | +0.74 | +0.00 |
| 2002 | +0.70 | +0.42 | +0.70 | -0.00 |
| three seasons | +2.23 | +1.25 | +2.23 | +0.00 |

*Tampa Bay Devil Rays* (that morning: strengths none; weaknesses the lineup as a whole, the club overall, catcher, third base, shortstop, left field, centre field, right field, no. 1 starter)

- Gets Vinny Castilla (3B, 32), projected 1.7 / 1.4 / 1.0: lands at **3B**, in place of Aaron Ledesma (0.7), who leaves in the same move.
- Gives Rolando Arrojo (SP, 34), projected 1.8 / 1.5 / 1.2: held **SP1**; next man up Bryan Rekar (0.4), from spare starter 6.
- Gives Aaron Ledesma (SS, 29), projected 0.7 / 0.6 / 0.5: held **3B**; his place goes to Vinny Castilla (1.7), who arrives in the same move.
- League ranks, before to after: third base 14th to 5th of 14 (no longer a weakness); no. 2 starter 9th to 13th of 14 (weakness); no. 3 starter 5th to 13th of 14 (weakness); no. 4 starter 8th to 12th of 14 (weakness); the rotation as a whole 8th to 13th of 14 (weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2000 | -0.79 | -0.51 | -0.79 | +0.00 |
| 2001 | -0.74 | -0.48 | -0.74 | -0.00 |
| 2002 | -0.70 | -0.48 | -0.70 | +0.00 |
| three seasons | -2.23 | -1.47 | -2.23 | +0.00 |

**Trade 9. 31 August 1992: random pick (Oakland Athletics and Texas Rangers)**

*Oakland Athletics* (that morning: strengths the lineup as a whole, first base, left field, centre field, right field; weaknesses the rotation as a whole, third base, no. 3 starter, no. 4 starter, no. 5 starter)

- Gets Ruben Sierra (RF, 26), projected 0.6 / 3.0 / 2.8: lands at **RF**, in place of Jose Canseco (0.6), who leaves in the same move.
- Gets Jeff Russell (RP, 30), projected 0.2 / 0.8 / 0.7: lands at **RP1**, which pushes Rich Gossage (0.1) down to spare reliever 8.
- Gets Bobby Witt (SP, 28), projected 0.2 / 0.7 / 0.6: lands at **SP4**, which pushes Joe Slusarski (0.1) down to spare starter 6.
- Gives Jose Canseco (RF, 27), projected 0.6 / 3.1 / 2.8: held **RF**; his place goes to Ruben Sierra (0.6), who arrives in the same move.
- League ranks, before to after: no. 4 starter 11th to 7th of 14 (no longer a weakness); no. 5 starter 13th to 6th of 14 (no longer a weakness); bullpen 6th to 3rd of 14 (strength); the rotation as a whole 11th to 10th of 14 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1992 (rest of) | +0.25 | +0.20 | +0.25 | -0.00 |
| 1993 | +1.34 | +1.12 | +1.34 | -0.00 |
| 1994 | +1.23 | +1.02 | +1.23 | -0.00 |
| three seasons | +2.83 | +2.35 | +2.83 | -0.00 |

*Texas Rangers* (that morning: strengths first base, second base, right field, no. 3 starter; weaknesses third base, shortstop, left field, no. 4 starter)

- Gets Jose Canseco (RF, 27), projected 0.6 / 3.1 / 2.8: lands at **RF**, in place of Ruben Sierra (0.6), who leaves in the same move.
- Gives Ruben Sierra (RF, 26), projected 0.6 / 3.0 / 2.8: held **RF**; his place goes to Jose Canseco (0.6), who arrives in the same move.
- Gives Jeff Russell (RP, 30), projected 0.2 / 0.8 / 0.7: held **RP1**; next man up Barry Manuel (0.1), from spare reliever 8.
- Gives Bobby Witt (SP, 28), projected 0.2 / 0.7 / 0.6: held **SP4**; next man up Brian Bohanon (0.1), from spare starter 6.
- League ranks, before to after: no. 4 starter 7th to 12th of 14 (weakness); no. 5 starter 6th to 9th of 14; bullpen 5th to 9th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1992 (rest of) | -0.25 | -0.19 | -0.25 | +0.00 |
| 1993 | -1.34 | -1.04 | -1.34 | +0.00 |
| 1994 | -1.23 | -0.95 | -1.23 | +0.01 |
| three seasons | -2.83 | -2.18 | -2.82 | +0.01 |

**Trade 10. 12 December 1980: random pick (Milwaukee Brewers and St. Louis Cardinals)**

*Milwaukee Brewers* (that morning: strengths the lineup as a whole, the club overall, first base, second base, shortstop, left field, right field, no. 2 starter, no. 3 starter; weaknesses no. 4 starter)

- Gets Pete Vuckovich (SP, 28), projected 1.9 / 1.7 / 1.4: lands at **SP3**, in place of Lary Sorensen (2.3), who leaves in the same move.
- Gets Rollie Fingers (RP, 34), projected 0.6 / 0.5 / 0.4: lands at **RP1**, which pushes Dwight Bernard (0.1) down to spare reliever 8.
- Gets Ted Simmons (C, 31), projected 3.8 / 3.2 / 2.6: lands at **C**, ahead of Charlie Moore (1.3), who goes to C backup.
- Gives Sixto Lezcano (RF, 27), projected 2.7 / 2.5 / 2.3: held **RF**; next man up Ben Oglivie (3.8), from LF.
- Gives Lary Sorensen (SP, 25), projected 2.3 / 2.2 / 2.1: held **SP3**; his place goes to Pete Vuckovich (1.9), who arrives in the same move.
- Gives Dave LaPoint (SP, 21), projected 0.3 / 0.3 / 0.4: held **spare starter 7**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (David Green)
- League ranks, before to after: catcher 9th to 1st of 14 (strength); left field 3rd to 12th of 14 (weakness); right field 3rd to 1st of 14; no. 3 starter 1st to 4th of 14; the rotation as a whole 7th to 9th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1981 | +1.02 | +0.94 | +0.91 | -0.12 |
| 1982 | +0.25 | +0.16 | +0.13 | -0.12 |
| 1983 | -0.28 | -0.43 | -0.42 | -0.14 |
| three seasons | +1.00 | +0.67 | +0.62 | -0.38 |

*St. Louis Cardinals* (that morning: strengths the lineup as a whole, the club overall, catcher, first base, shortstop; weaknesses second base, left field, right field, no. 1 starter)

- Gets Sixto Lezcano (RF, 27), projected 2.7 / 2.5 / 2.3: lands at **RF**, ahead of Bobby Bonds (0.9), who goes to LF.
- Gets Lary Sorensen (SP, 25), projected 2.3 / 2.2 / 2.1: lands at **SP1**, in place of Pete Vuckovich (1.9), who leaves in the same move.
- Gets Dave LaPoint (SP, 21), projected 0.3 / 0.3 / 0.4: lands at **spare starter 8**, an empty place.
- Gives Pete Vuckovich (SP, 28), projected 1.9 / 1.7 / 1.4: held **SP1**; his place goes to Lary Sorensen (2.3), who arrives in the same move.
- Gives Rollie Fingers (RP, 34), projected 0.6 / 0.5 / 0.4: held **RP3**; next man up Donnie Moore (0.2), from spare reliever 8.
- Gives Ted Simmons (C, 31), projected 3.8 / 3.2 / 2.6: held **C**; next man up Gene Tenace (3.5), from 1B backup.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (David Green)
- League ranks, before to after: right field 11th to 5th of 12 (no longer a weakness); no. 1 starter 10th to 5th of 12 (no longer a weakness); bullpen 7th to 10th of 12 (weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1981 | -1.02 | -0.19 | -0.20 | +0.82 |
| 1982 | -0.25 | +0.46 | +0.36 | +0.61 |
| 1983 | +0.28 | +0.92 | +0.72 | +0.45 |
| three seasons | -1.00 | +1.19 | +0.88 | +1.88 |

## 11. Using the layer (for the stage that wires it into the grade and the cards)

```
roster.members(team: str, date: pd.Timestamp) -> list
    the organisation's big leaguers that morning: Member(pid, name, how, since, last_played)
roster.where(pid: str, date: pd.Timestamp) -> str | None
roster.chart(team: str, date: pd.Timestamp, consts: dict | None = None) -> DepthChart
    .slots[slot] / .units[unit] -> Standing(value, rank, of, flag)    flag: 'strength', 'weakness' or ''
    .strengths, .weaknesses, .solid_strengths, .solid_weaknesses      lists of slot and unit names
    .men(slot, h=0) -> [(Entry, credited projection)]  first string first;  .card / .cards[h]
roster.league(team_or_league: str, date: pd.Timestamp, consts: dict | None = None) -> dict
    every club of the league that morning: {club code: DepthChart}
roster.marginal(team: str, date: pd.Timestamp, add=(), remove=(), consts: dict | None = None) -> Marginal
    add / remove: Lahman ids, moves.Asset objects, roster.Piece objects or dicts of Piece fields
    .old[h]    the players' own projections added up (h = 0, 1, 2: this season, next, the one after)
    .chart[h]  the change through the depth chart        .blend[h]  the fitted mix: the number to use
    .fit[h]    blend - old: what this club's roster adds or takes away
    .by_unit[h], .old_by_unit[h], .share[h], .fade[h]     the same split by lineup / rotation / bullpen
    .added[i]   {name, pos, age, proj, slot, regular, displaces, displaced_to}
    .removed[i] {name, pos, age, proj, slot, regular, next_up, next_up_from}
    .skipped    players it could not place (no big-league record and no projection given)
    .before, .after   the club without and with the move, each ranked against the rest of the league
roster.Piece(pid=None, from_team=None, to_team=None, proj=None, kind=None, pos=None, name=None, control=5, moving=True)
```

A minor leaguer or any man with a value from elsewhere: `Piece(pid=None, name=..., proj=[w0, w1, w2], kind='H', pos='SS')`. A what-if about a man who did not really move that day: `Piece(pid=..., moving=False)`. Years of control: `Piece(..., control=n)` zeroes his seasons from the n-th on.

