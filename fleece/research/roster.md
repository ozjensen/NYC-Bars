# The club depth chart: what it is and the evidence behind it

Working code: `pipeline/roster.py` (the chart; decision side, never sees a result), `pipeline/roster_fit.py` (fits its constants; fitting side), `research/roster.py` (this study). Run `python research/roster.py` from the project root to rebuild every number here from the raw data; it rewrites this file. Nothing below is typed in by hand except the wording and the list of which famous moves to show.

Constants: saved by this run to `pipeline/constants.json` (keys `roster` and `_roster_report`; no other key touched).

## The short version

**What was built.** For any club on any date from 1969: who was in the organisation that morning, who has first claim on each position, how each position and unit ranks in the league that day, and what adding or removing players is worth to that club in particular, next to the old club-blind figure. Sections 9 and 10 show fifteen charts and ten trades.

**The chart never sees its own future.** It reads completed seasons, moves and debuts dated before the day, and the starting lineups of games played before the day. `tests/test_roster.py` proves it the hard way: it destroys everything dated on or after a sample of winter, spring and mid-season dates, rebuilds every club's chart and the value of that day's real trades, and requires identical answers (and it checks that a planted leak is caught).

**What the evidence says, plainly.**

1. *Who is on the club* is solid. Of the men who went on to play real time for a club, the chart names 99.8% in winter, 99.8% in spring and 99.8% in mid-season, the same in every decade (worst cell 99.7%). Its weak side is ghosts: 28% of the names on a winter chart (22% in mid-season) did not play for the club that season or the next, but they hold only 9% (winter) to 6% (mid-season) of its projected wins.
2. *Where a club is strong or weak* is the chart's real gain. Out of sample it explains 23% of the spread between clubs at a position against 18% for adding up projections. For a club's total it adds almost nothing (39% against 37%), and for bullpens nothing predicts much (3%).
3. *Roster fit for hitters points the way the chart says, is small, and is not pinned down.* When a club brings in an established hitter where it already has one, the chart predicts a cost. Counting both men wherever they played that season (an incumbent who is moved on is not lost wins): -0.72 ± 0.93 wins per win of predicted cost (95% interval -2.53 to +0.91; -1 would be all of it, 0 none of it), on 1351 winter acquisitions, out of sample. The honest range is from the newcomer's own line alone (-0.29 ± 0.67) to what the club itself got from the two men (-1.66 ± 0.90, interval -3.43 to +0.07). All three readings point the same way, and none of the three intervals excludes zero: the sign is suggested, not established. The share used is 0.70. The cost averages 0.10 wins on a 1.92-win player; a real regular pushed to the bench still gives his club about 91% of his projection (136 cases).
4. *For pitchers the cost of crowding cannot be tested with this design, so pitchers are counted the old way.* The cost the chart predicts for a pitcher is tied up with how deep the staff already is (its correlation with the projection of the man pushed aside is 0.55 for starters and 0.70 for relievers, against 0.48 for hitters), and a deep staff gets more from its pitchers for reasons that have nothing to do with crowding. The test cannot separate the two: for starters it gives +1.66 ± 0.87, the wrong sign. That is not a finding that crowding pitchers is free.
5. *In mid-season the chart knows who is playing, not how well, and the squeeze cannot be tested.* Who has been starting comes from the dated lineups in the game logs; a man who has stopped starting holds no place, and by decision neither does a man who debuted this season. What an incumbent did after a July date cannot be separated from what he did before it, so for a move made in season every share is multiplied by `in_season_share` = 0.50: a judgment call, stated as one.
6. *An independent review found defects; section 0 lists each one, what was decided and what the layer does now, with the review's own cases rebuilt.*

**The fitted constants** (`pipeline/constants.json`, key `roster`):

| constant | value | what it is |
|---|---|---|
| lineup weights | 1.00, 0.88, 0.61; rest 0.36 | share of his projection counted for a first-, second-, third-string hitter and anyone further down |
| rotation weights | 1.00, 0.99, 0.97, 0.97, 0.90, 0.87, 0.68, 0.68, 0.41, 0.24; rest 0.05 | the same for starters, by place in the queue |
| bullpen weights | 1.00, 1.00, 1.00, 0.89, 0.89, 0.89, 0.89, 0.64, 0.64, 0.64; rest 0.63 | the same for relievers |
| off position | 0.96 | share of his projection a hitter keeps at a position he has not played, or at DH |
| fade | lineup 1.00, 0.80, 0.63; rotation 1.00, 0.73, 0.62; bullpen 1.00, 0.55, 0.44 | how much of a chart's edge is still there this season, next, and the one after |
| home margin | 0.75 | wins a move must gain before a man is taken off the position he played most last season |
| squeeze | lineup 0.70; rotation 0.00; bullpen 0.00 | share of the chart's cost of crowding that counts in the blend. Hitters: the acquisition test counting both men wherever they played. Pitchers: 0 because it cannot be tested with this design, not because it is free |
| in-season share | 0.50 | stated, not fitted: what every share is multiplied by for a move made during a season |


## 0. After the independent review: what was found, what was decided, what the layer does now

An independent reviewer rebuilt the checks from scratch. Membership, the weights, the fade, the out-of-sample gain and the no-future proof held up. It also found defects, and the project lead decided how each was to be handled. They are listed here; the table at the end rebuilds each of the review's cases from the data.

**1. A strike that had not happened yet (1981, 1994).** `seasons.py` and `projection.py` read the length of a season off the whole game log, so the grade's own numbers for a move dated inside 1981 before play resumed, or inside 1994, know that the season will be cut short. Those files are not this layer's to change. **Decision: the pool stage keeps those in-season decisions out of the game.** This layer's own calendar (section 7a) is built from games already played and does not know either strike. And no fitted constant can depend on those charts: every constant is fitted on Opening Day charts and winter moves, 1969-2019.

**2. Men who debuted this season.** Their role used to be read from a season-total row, which is not dated. **Decision: in an in-season chart a man with no big-league game before that season holds no place and adds nothing.** He is listed (`DepthChart.debutants`), flagged 'debuted this season', never first string, never named as displaced or next up. No season-total row of the season in progress is read for anybody on a roster; the time-machine test scrambles every such row and requires identical charts.

**3. Flags and names that were artefacts of the optimiser.** (a) A man stays at the position he played most last season unless moving him gains the club more than 0.75 wins (`home_margin`, fitted: section 2e). (b) A position is called a weakness only if the best man the club has for it, wherever the chart has him, would also be in the bottom quarter; a strength only if the man holding it has it as his main position, played 20 games there last season, or has been starting there (section 2g). (c) One discount for a position a man has not played (0.96; section 2f asks whether the pair of positions matters), and no move up the defensive spectrum to a position he has not played.

**4. Idle and retired men.** A man holds a regular place only if he played real time in the majors last season: 50 plate appearances or 20 innings, and 200 or 60 from the age of 40 (section 1g). In season the dated starting lineups come first: a man who has been with the club through its last twenty games without starting one holds no place (section 7c). Every flag of an in-season chart carries `soft=True`. Every name a story can print carries `printable`: true only if the man is in the move, was acquired on a dated move, or played real time last season.

**An injured regular cannot be seen as such.** No file says a man is hurt. On a winter chart, and for a man hurt in the last few days, the layer knows nothing about it. In season it sees only that a man has stopped starting, and only once twenty games have gone by. In the review's case that happens to be enough: Todd Hundley had not started any of the Mets' last twenty games before 22 May 1998, so the chart no longer has him at catcher (table below). It would not have been enough in the first three weeks of his absence, and it says nothing about when he will be back.

**5. The size of the effect.** Counting both men wherever they played (an incumbent who is moved on is not lost wins), the hitters' figure is -0.72 ± 0.93 wins per win of predicted cost (95% interval -2.53 to +0.91). Kept between 0 and 1 and rounded, that is the lineup squeeze: **0.70**. The honest range: from 0.29 of the chart's cost (the newcomer's own line) to 1.00 (what the club itself got from the two men). For pitchers it cannot be tested with this design, so pitchers are counted the old way. For a move made in season every share is multiplied by `in_season_share` = 0.50, a judgment call. Section 6c has the evidence.

**6. Bare ids.** In season a bare player id for a man in a move raises an error unless both clubs are given; a what-if about a man who is not moving must say `moving=False`.

**7. Smaller ones.** An unknown club code raises an error. A club with fewer than 15 men is left out of the league ranks. `marginal(..., also=[...])` applies the club's other moves of the same day first; without it each move of a day is valued as if it were the club's only one.

**8. A breakdown that can be quoted.** `Marginal.units` gives the old number, the chart number and the blend for each unit. A blended total can lie outside the range of the other two totals when a move mixes hitters and pitchers (the review counted 12% of trade sides), so a write-up quotes units, never the three totals side by side.

**The review's cases, rebuilt by this run:**

| what the review found | what the layer says now |
|---|---|
| Cubs, 1 July 1969: left field a 'weakness' with Billy Williams dealt to right field | Billy Williams: RF. Left field: Willie Smith, rank 11 of 12, flag: none (withheld: better man of his own) |
| Blue Jays, 27 August 1992: first base ranked last of 14 with John Olerud at DH | First base: John Olerud, rank 6 of 14, flag: none |
| Braves, 18 July 1993: first base a 'strength' held by David Justice, so Fred McGriff 'displaced' him and the position's rank got worse | David Justice: RF (his last season with a game at first base: 1990). First base beforehand: Sid Bream, rank 10 of 14, flag: none. Fred McGriff takes 1B from Sid Bream; first base goes from rank 10 to 5 |
| Mets, 1 July 1974: Willie Mays first-string centre fielder | Centre field: Don Hahn. Willie Mays (last season played: 1973): idle, no start this season, bench |
| Houston, 31 July 1998: Randy Johnson 'displaces' Sid Fernandez | Randy Johnson takes SP1 and displaces Sean Bergman (4 starts in the club's last 20 games). Sid Fernandez: idle: True, spare starter 7, name printable: False |
| Mets, 22 May 1998: catcher a 'strength' (Todd Hundley, who was hurt), so Mike Piazza was docked 0.74 wins that season | Catcher beforehand: Alberto Castillo, rank 13 of 16, flag: none (withheld: better man of his own). Todd Hundley: idle (no start in the club's last 20 games), bench. Mike Piazza this season: the old way 3.93, the blend 3.90; catcher goes from rank 13 to 2 |
| Seattle, 1 July 2001: Ichiro Suzuki a backup behind Jay Buhner; right field a 'weakness' | Ichiro Suzuki: a debutant, on no card (18 starts in right field in the club's last 20 games). Jay Buhner: idle, bench. Right field: Stan Javier, rank 14 of 14, flag: none (withheld: a debutant is starting there) |
| 21 June 1989, Rickey Henderson to Oakland: a bare id was silently read 29% low | A bare id raises an error that says what to give. With the club he is leaving, his three seasons are 2.99, 4.58, 3.92; as a what-if (`moving=False`, completed seasons only) 2.80, 4.29, 3.67 |
| An unknown club code gave an empty chart; expansion clubs with no players took the bottom ranks | 'XYZ' raises an error. American League, 20 October 1976: 12 clubs ranked, 2 left out (SEA, TOR) |

## 1. Who is on a club: `members(team, date)`

**The rule.** Start from the club each man last played for in a completed season. Walk his transactions forward to the date: a trade, purchase, waiver claim, draft pick or signing moves him; a release or a grant of free agency takes him off every club until somebody signs him. A transaction dated only to the month counts from the first of the next month, one dated only to the year once a game of that season has been played (the file's own note: such a move was made 'sometime prior to the start of the season'). A man who debuted earlier this season belongs to the club he debuted with. A man who has died is on no club. A man with no big-league game for 2 full seasons and no move on record since is dropped as stale. Nothing dated on or after the chart's date is read.

**The check.** Three dates around every season from 1970 to 2019: 15 December before it (winter), 20 March (spring), 1 July (mid-season; not in 1981 or 1994). *Recall*: of the men who went on to play real time for the club that season (50 plate appearances or 20 innings), were already big leaguers on the date, had not yet left, and were not acquired later, how many does `members()` name? *Ghosts*: of the men it names, how many did not play for the club in that season or the next? Ghosts are counted two ways: by head, and by their share of the club's projected wins (a ghost who projects for nothing does not bend a chart).

### 1a. All seasons, by time of year

| time of year | club-dates | members per club | men expected | found | recall | recall, weighted by playing time | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|---|---|---|---|
| winter | 1384 | 38.5 | 31567 | 31492 | 99.8% | 99.9% | 28.0% | 9.1% |
| spring | 1384 | 43.6 | 35573 | 35497 | 99.8% | 99.9% | 27.2% | 7.4% |
| mid-season | 1330 | 46.2 | 38718 | 38649 | 99.8% | 99.9% | 21.7% | 5.5% |

### 1b. By decade and time of year

| decade | time of year | men expected | recall | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|---|
| 1970s | winter | 5522 | 99.7% | 30.1% | 9.2% |
| 1970s | spring | 5722 | 99.7% | 27.6% | 7.5% |
| 1970s | mid-season | 6479 | 99.7% | 22.3% | 5.1% |
| 1980s | winter | 5882 | 99.7% | 28.3% | 9.2% |
| 1980s | spring | 6368 | 99.7% | 24.7% | 7.2% |
| 1980s | mid-season | 6487 | 99.8% | 18.9% | 4.8% |
| 1990s | winter | 6231 | 99.7% | 26.7% | 9.2% |
| 1990s | spring | 7043 | 99.8% | 23.9% | 6.8% |
| 1990s | mid-season | 7276 | 99.8% | 18.9% | 5.0% |
| 2000s | winter | 6752 | 99.8% | 29.1% | 10.1% |
| 2000s | spring | 8026 | 99.9% | 29.7% | 8.0% |
| 2000s | mid-season | 8995 | 99.9% | 24.0% | 6.5% |
| 2010s | winter | 7180 | 99.8% | 25.9% | 8.1% |
| 2010s | spring | 8414 | 99.9% | 28.8% | 7.2% |
| 2010s | mid-season | 9481 | 99.9% | 22.9% | 5.9% |

The worst cell of the table has recall 99.7%. Recall does not depend on the decade or the time of year.

### 1c. The one judgement call: how long a man may be out of sight

A man who has not played in the majors for a while is usually in the minors, hurt or retired, and the file does not say which. Keep him and the chart collects ghosts; drop him and it misses the men who come back.

| dropped after this long without a game or a move | recall | men missed | ghosts (by head) | ghosts (share of projected wins) |
|---|---|---|---|---|
| 1 season | 98.24% | 1865 | 20.3% | 6.5% |
| 2 seasons (used) | 99.79% | 220 | 25.5% | 7.7% |
| 3 seasons | 99.95% | 49 | 29.5% | 8.5% |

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
- **Month-only and year-only dates** are counted from the first day they are certainly in the past (the first of the next month; the morning after that season's first game). A test covers each.
- **Deaths** come from the Lahman People table by date. A test covers one.
- The remaining misses (table 1d) are men the file itself loses track of. They cannot be fixed with data dated before the chart without guessing.

### 1g. Ghosts in regular places: the floor of real playing time

A ghost on the end of the bench bends nothing. A ghost in the lineup or the rotation does: a newcomer is then said to push aside a man who was never going to play. So the same count was made for the places that matter: every first-string place and the first five rotation places on every club's chart on 15 December, 1968-2018 (for the season after). First with the chart dealt purely on projections, grouped by how much the man had played in the majors the season before:

**First-string hitters**

| big-league play the season before | men in a regular place | projected wins per man | did not play for the club that season (ghosts) | did not play in the majors at all that season | delivered for the club per win projected |
|---|---|---|---|---|---|
| none | 170 | 0.33 | 58.8% | 55.9% | 0.57 |
| 1 to 49 plate appearances | 398 | 0.37 | 31.9% | 25.4% | 0.76 |
| 50 to 99 | 285 | 0.49 | 20.7% | 14.7% | 1.08 |
| 100 to 199 | 680 | 0.69 | 12.2% | 6.8% | 0.96 |
| 200 to 399 | 2379 | 1.12 | 10.6% | 4.0% | 1.01 |
| 400 or more | 8000 | 2.23 | 4.4% | 0.9% | 1.03 |

**Rotation places one to five**

| big-league play the season before | men in a regular place | projected wins per man | did not play for the club that season (ghosts) | did not play in the majors at all that season | delivered for the club per win projected |
|---|---|---|---|---|---|
| none | 254 | 0.39 | 62.2% | 58.7% | 0.43 |
| under 20 innings | 214 | 0.43 | 35.0% | 31.8% | 0.84 |
| 20 to 59 | 584 | 0.59 | 21.6% | 17.6% | 0.91 |
| 60 to 99 | 721 | 0.82 | 19.7% | 13.7% | 0.85 |
| 100 or more | 5175 | 1.79 | 6.6% | 2.9% | 0.99 |

**The floor (set from these tables).** A man holds a regular place only if he played *real time* in the majors last season: **50 plate appearances or 20 innings**. The step is at that line: below it a regular was a ghost in a third to three fifths of cases and delivered clearly less than his projection; above it the share of ghosts falls band by band and what is delivered is about what was projected (for starters the delivery column is noisier than the ghost column). A hitter below the floor counts with the end of the bench; a starter queues behind every starter above it. A man arriving in the move being valued is exempt (the club is getting him to play). In season the dated lineups decide first (section 7c) and the floor applies only to a man who has not started a game in the window.

**Stricter from the age of 40** (the project lead's decision; the record does not contradict it, on few cases): from that age the floor is **200 plate appearances or 60 innings**.

| regulars aged 40 or more | men in a regular place | projected wins per man | did not play for the club that season (ghosts) | did not play in the majors at all that season | delivered for the club per win projected |
|---|---|---|---|---|---|
| under 200 plate appearances / 60 innings the season before | 13 | 0.74 | 76.9% | 69.2% | 0.75 |
| at or above it | 168 | 1.43 | 13.1% | 8.9% | 1.00 |

What no floor can do is date a retirement. Willie Mays came to the plate 239 times in 1973 and did not play again; on the Mets' chart of 15 December 1973 he is still the first-string centre fielder (aged 43 for the season to come), because nothing dated before that morning says otherwise. On 1 July 1974 the lineups show he has not started a game, and he holds no place (section 0).

With the floor and without it:

| regular places on 15 December charts | places | held by a ghost: without the floor | with the floor | delivered for the club per win projected: without | with |
|---|---|---|---|---|---|
| first-string hitters | 11912 | 8.2% | 7.2% | 1.02 | 1.02 |
| rotation places one to five | 6948 | 12.1% | 11.7% | 0.98 | 0.98 |

**What is left, and why it cannot be cured.** Of the 1818 ghosts in regular places without the floor, 56% were moved by a transaction dated after the chart (traded, sold, released, or left as free agents later that winter or the next season) and 44% were not moved and did not play in the majors at all (retired, hurt, or sent down for good; nothing dated before the chart says which). With the floor 1665 remain, 62% of them men moved later: a December chart is the club before its winter was over, and it is right about that morning. **A consumer should treat 'he displaces X' on a winter chart as 'X held that place that morning', not as 'X would have played'**, and should print X's name only when `printable` is true (section 0).

## 2. Roles and positions

**Role.** Hitter, starter or reliever comes from the pipeline's own reading of the last completed seasons (`players.py`): a pitcher who started at least half his games is a starter. A man who debuted this season has no completed season and, by the decision taken after the review, holds no place on an in-season chart (sections 0 and 7c).

**His own position.** Where he played most last season, if he played 20 games in the field; otherwise `players.py`'s reading of his last two seasons. In season, once he has started 10 games, where he has started most this season.

**Positions a hitter may be given at full value.** His main position, and any position where he has at least 15 games and 10% of his games in the field over the last 3 completed seasons. This is a stated rule, not a fitted one.

**Positions at a discount.** One step down the defensive spectrum from a position he has played, and designated hitter for anybody. The steps allowed: SS to 2B or 3B; 2B to 3B; 3B to 1B; CF to LF or RF; LF to RF or 1B; RF to LF or 1B; C to 1B. The discount is fitted in section 3 (0.96 of his projection).

**The deal, out of season.** The nine (or eight) are placed to maximise projected wins, each man at one position, with every man kept at his own position unless moving him gains the club more than a fitted margin (0.75 wins; section 2e). Then the best backups from who is left, then a third string. A man who played no big-league game last season holds no regular place (section 1g).

**The deal, in season.** The starting lineups of the club's last twenty games decide who holds each position; projections only settle what the lineups leave open (section 7c).

### 2a. Did the first-string man play where the chart put him?

Every club's chart on Opening Day morning, 1969-2019 (1408 club-seasons), against that season's games by position.

| the chart gave him | men | played for the club that season | of those: it was his most-played position | of those: share of his playing time spent there | share of the club's playing time at the position that he took |
|---|---|---|---|---|---|
| a position he had played | 11513 | 95.9% | 84.2% | 81.9% | 52.0% |
| a position down the spectrum | 224 | 95.1% | 28.2% | 26.5% | 15.0% |
| designated hitter (had not been one) | 156 | 96.2% | 6.7% | 11.6% | 6.1% |
| all first-string men | 11893 | 95.9% | 82.1% | 80.2% | 50.7% |

The chart is a statement about who has the first claim on a position, not a forecast of who plays every day: the last column is what the weights in section 3 have to absorb.

### 2b. How often does a man play a position the rule did not give him?

Games in the field that season by the hitters on Opening Day charts, split by what the rule said about the man and the position beforehand.

| position | games | by men who had played it (full value) | by men one step up the spectrum (discount) | by men the rule would not put there |
|---|---|---|---|---|
| C | 243758 | 98.8% | 0.0% | 1.2% |
| 1B | 247914 | 83.8% | 13.8% | 2.4% |
| 2B | 238623 | 88.1% | 7.6% | 4.4% |
| 3B | 243042 | 85.8% | 10.4% | 3.7% |
| SS | 235854 | 93.8% | 0.0% | 6.2% |
| LF | 259147 | 77.8% | 15.2% | 7.1% |
| CF | 240477 | 86.5% | 0.0% | 13.5% |
| RF | 251764 | 79.8% | 15.7% | 4.5% |
| all | 1960579 | 86.7% | 8.0% | 5.4% |

The commonest moves to a new position (by the man's main position; a utility man can reach a position through any position he has played, so the last column is about the main position only):

| main position to new position | games | share of all new-position games | allowed by the spectrum from his main position |
|---|---|---|---|
| CF to RF | 18593 | 7.1% | yes |
| CF to LF | 17796 | 6.8% | yes |
| RF to LF | 17637 | 6.7% | yes |
| LF to RF | 17120 | 6.5% | yes |
| SS to 2B | 15028 | 5.7% | yes |
| LF to CF | 12861 | 4.9% | no |
| SS to 3B | 12082 | 4.6% | yes |
| RF to CF | 11712 | 4.5% | no |
| 2B to 3B | 11269 | 4.3% | yes |
| 3B to 1B | 10924 | 4.2% | yes |
| 3B to 2B | 9195 | 3.5% | no |
| LF to 1B | 8068 | 3.1% | yes |
| 2B to SS | 7859 | 3.0% | no |
| RF to 1B | 5845 | 2.2% | yes |

### 2c. Does the exact rule matter?

The rule is stated, not fitted, so it was checked for sensitivity instead: every Opening Day chart redone under four other rules, each scored out of sample exactly as in section 5 (share of the spread between clubs that the chart explains).

| rule | any single position, this season | any single position, next season | centre field | shortstop | whole club |
|---|---|---|---|---|---|
| the rule as shipped | 23.44% | 12.89% | 21.82% | 29.21% | 38.64% |
| also allow moves UP the spectrum (LF or RF to CF, 2B to SS, 3B to 2B) | 23.44% | 12.89% | 21.82% | 29.21% | 38.64% |
| no moves to a new position at all (except to DH) | 23.44% | 12.89% | 21.82% | 29.21% | 38.64% |
| 5 games are enough to be trusted at a position | 23.44% | 12.89% | 21.82% | 29.21% | 38.64% |
| 40 games are needed | 23.44% | 12.89% | 21.82% | 29.21% | 38.64% |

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

### 2e. Keeping a man at his own position

Dealt purely to maximise projected wins, the chart shuffles men about more than clubs do: a left fielder goes to first base to make room for a slightly better left fielder, and the club then looks 'weak in left' with its own left fielder standing at first. The cure is a margin: a man leaves his own position only if the move gains the club more than so many projected wins. Each candidate margin was used to deal every Opening Day chart, 1969-2019, and scored out of sample as in section 5.

| margin (wins) | spread between clubs explained at a position, out of sample | typical miss (wins) | first-string men not at their own position | ... at a position they had never played | first-string men who then played regularly for the club: played mostly where the chart had them |
|---|---|---|---|---|---|
| 0.00 (no margin) | 22.65% | 1.851 | 18.9% | 6.0% | 79.5% |
| 0.25 | 23.24% | 1.844 | 12.4% | 5.0% | 81.9% |
| 0.50 | 23.27% | 1.843 | 9.5% | 3.9% | 82.7% |
| 0.75 (used) | 23.44% | 1.841 | 7.4% | 3.2% | 83.5% |
| 1.00 | 23.29% | 1.843 | 6.1% | 2.6% | 83.7% |
| 2.00 | 23.12% | 1.845 | 4.5% | 1.8% | 84.3% |

The margin that predicts best is **0.75** (chosen by the first column; its neighbours are within a hundredth of a point, so the exact figure is not pinned down, only that some margin beats none). With it 7.4% of first-string men are off their own position against 18.9% with no margin, and the chart is a better guide to where men then played. A very large margin (nobody ever moves) predicts worse again: clubs do move men.

### 2f. Is one discount enough for every kind of move?

The review of this layer asked whether a flat discount is right: a shortstop moved to second is not a catcher moved to first. With the margin in place few first-string men are dealt to a position they have not played, so the question can only be put to small groups:

| first-string man dealt to | men | projected wins per man | delivered for the club per win projected | relative to men at a position they had played | one standard error (rough) |
|---|---|---|---|---|---|
| a position he had played | 11513 | 1.84 | 1.05 | 1.00 | ± 0.01 |
| designated hitter (not one before) | 156 | 1.37 | 0.98 | 0.94 | ± 0.09 |
| a corner outfield (from centre or the other corner) | 90 | 1.61 | 1.14 | 1.09 | ± 0.11 |
| first base (from catcher, third or a corner outfield) | 88 | 1.39 | 0.93 | 0.88 | ± 0.12 |
| second or third base (from short or second) | 46 | 1.18 | 0.87 | 0.83 | ± 0.17 |

The groups of men moved in the field number in the dozens and their rates differ by less than their own error bars. **The data cannot tell the kinds of move apart, so one discount stays** (0.96; section 3e). What matters more than the size of the discount is how seldom it is now used.

### 2g. Flags that are withheld

A rank is arithmetic; a flag is a statement to the player of the game. Four situations were found in which the rank would give a flag that the chart itself, not the club, is responsible for. The flag is then withheld and `Standing.held` says why:

- **better man of his own** (a weakness): the club's best man OF that position is not the man the chart has there (he is dealt to another position, or the lineups show another man starting ahead of him) and he would not rank in the bottom quarter;
- **not his usual position** (a strength): the man holding the position is not at his own position, did not play 20 games there last season and has not started there lately;
- **a debutant is starting there** (either, in season): a man who debuted this season, who by decision holds no place, has started at least half of the club's last twenty games at the position;
- **no record** (either): the man there has no completed big-league season, so his projection is the one any such man gets and says nothing about him;
- **thin roster**: the club has fewer than 15 men (an expansion club before its draft). It is not ranked at all, and the other clubs are ranked without it.

| charts drawn on | club charts | strength flags shown | weakness flags shown | withheld: better man of his own | withheld: not his usual position | withheld: no record | withheld: a debutant is starting there | first-string men not at their own position | ... where they have never played or started |
|---|---|---|---|---|---|---|---|---|---|
| 15 December | 1408 | 4985 | 5007 | 65 | 87 | 0 | 0 | 7.1% | 3.1% |
| 1 July | 1354 | 4840 | 3829 | 831 | 0 | 0 | 238 | 6.8% | 0.2% |

Every club and season 1969-2019 (positions and rotation places; the bullpen is a unit). Where a flag is withheld for a debutant, the chart knows somebody is playing there and admits it does not know how good he is. Every flag of a 1 July chart is in any case soft (`Standing.soft`).

### 2h. A position with nobody in it

49 first-string places are empty on the 15 December charts and 4 on the 1 July charts (out of 11921 and 11461; the designated hitter is not counted). Each was checked against the transaction file: is the hole real, or has the chart lost somebody?

| chart | club | empty place | last season's man there, and the file's dated moves for him since | men on the chart who could be put there |
|---|---|---|---|---|
| 15 December 1968 | Kansas City Royals | C | nobody played there for the club last season | Ellie Rodriguez, Hawk Taylor |
| 15 December 1968 | San Diego Padres | C | nobody played there for the club last season | nobody |
| 15 December 1968 | San Diego Padres | 2B | nobody played there for the club last season | Bobby Klaus, Roberto Peña |
| 15 December 1971 | Minnesota Twins | SS | Leo Cardenas (153 games there in 1971): 19711130 T MIN to CAL | Jose Arcia, Jim Kennedy |
| 15 December 1976 | Seattle Mariners | 3B | nobody played there for the club last season | Kurt Bevacqua, Craig Reynolds, Bill Stein |
| 15 December 1976 | Seattle Mariners | SS | nobody played there for the club last season | Craig Reynolds |
| 15 December 1976 | Toronto Blue Jays | 2B | nobody played there for the club last season | Dave Hilton, Jim Mason |
| 15 December 1976 | Toronto Blue Jays | CF | nobody played there for the club last season | Steve Bowling, Gary Woods |
| 15 December 1980 | Boston Red Sox | SS | Rick Burleson (155 games there in 1980): 19801210 T BOS to CAL | Julio Valdez |
| 15 December 1982 | Chicago White Sox | 3B | Aurelio Rodriguez (117 games there in 1982): 19821110 Fg CHA to nobody; 19820402 T TOR to CHA | Tony Bernazard, Lorenzo Gray, Vance Law, Ty Waller |
| 15 December 1982 | Pittsburgh Pirates | CF | Omar Moreno (157 games there in 1982): 19821110 Fg PIT to nobody; 19821210 F - to HOU | nobody |
| 15 December 1985 | Cleveland Indians | 2B | Tony Bernazard (147 games there in 1985): 19851112 Fg CLE to nobody | Julio Franco, Junior Noboa, Dan Rohn |
| 15 December 1985 | New York Yankees | C | Butch Wynegar (98 games there in 1985): 19851102 Fg NYA to nobody | Juan Espino |
| 15 December 1986 | Toronto Blue Jays | C | Ernie Whitt (129 games there in 1986): 19861112 Fg TOR to nobody | Jeff Hearron |
| 15 December 1987 | Cleveland Indians | CF | Brett Butler (136 games there in 1987): 19871109 Fg CLE to nobody; 19871201 F - to SFN | nobody |
| 15 December 1991 | Minnesota Twins | C | Brian Harper (119 games there in 1991): 19911104 Fg MIN to nobody | Lenny Webster |
| 15 December 1992 | California Angels | 2B | Luis Sojo (96 games there in 1992): 19921208 T CAL to TOR | Gary Disarcina, Kevin Flora |
| 15 December 1992 | Milwaukee Brewers | 2B | Scott Fletcher (106 games there in 1992): 19921030 Fg MIL to nobody; 19921201 F - to BOS | Pat Listach, Bill Spiers, William Suero, Jose Valentin |
| 15 December 1992 | Milwaukee Brewers | 3B | Kevin Seitzer (146 games there in 1992): 19920326 R KCA to nobody; 19920405 F - to MIL; 19921027 Fg MIL to nobody | Pat Listach, Bill Spiers, William Suero, Jose Valentin |
| 15 December 1992 | Toronto Blue Jays | SS | Manuel Lee (128 games there in 1992): 19921104 Fg TOR to nobody | Eddie Zosky |
| 15 December 1994 | Kansas City Royals | LF | Vince Coleman (99 games there in 1994): 19941020 Fg KCA to nobody | Tom Goodwin, Brian McRae, Keith Miller |
| 15 December 1994 | Kansas City Royals | RF | Felix Jose (98 games there in 1994): 19941212 Fg KCA to nobody | Tom Goodwin, Brian McRae, Keith Miller |
| 15 December 1994 | Florida Marlins | C | Benito Santiago (97 games there in 1994): 19941020 Fg FLO to nobody | Steve Decker, Charles Johnson, Mitch Lyden, Bob Natal |
| 15 December 1994 | Los Angeles Dodgers | CF | Brett Butler (111 games there in 1994): 19941021 Fg LAN to nobody | Raul Mondesi |
| 15 December 1995 | San Francisco Giants | SS | Royce Clayton (136 games there in 1995): 19951214 T SFN to SLN | Rich Aurilia, Kim Batiste |
| 15 December 1996 | Cleveland Indians | 2B | Carlos Baerga (100 games there in 1996): 19960729 T CLE to NYN | Mario Diaz, Damian Jackson, Omar Vizquel |
| 15 December 1996 | Texas Rangers | SS | Kevin Elster (157 games there in 1996): 19961031 Fg TEX to nobody | Benji Gil |
| 15 December 1996 | Pittsburgh Pirates | 2B | Carlos Garcia (77 games there in 1996): 19961114 T PIT to TOR | Joe Randa, Tony Womack |
| 15 December 1996 | Pittsburgh Pirates | SS | Jay Bell (151 games there in 1996): 19961213 T PIT to KCA | nobody |
| 15 December 2003 | Oakland Athletics | SS | Miguel Tejada (162 games there in 2003): 20031027 Fg OAK to nobody | Bobby Crosby |
| 15 December 2003 | Colorado Rockies | SS | Juan Uribe (74 games there in 2003): 20031202 T COL to CHA | Clint Barmes |
| 15 December 2004 | Boston Red Sox | SS | Pokey Reese (71 games there in 2004): 20041101 Fg BOS to nobody | nobody |
| 15 December 2004 | Cleveland Indians | SS | Omar Vizquel (147 games there in 2004): 20041029 Fg CLE to nobody; 20041116 F - to SFN | Erick Almonte, Jose Morban, Jhonny Peralta |
| 15 December 2004 | New York Yankees | 2B | Miguel Cairo (113 games there in 2004): 20041028 Fg NYA to nobody | Homer Bush, Felix Escalona, Derek Jeter, Alex Rodriguez |
| 15 December 2004 | St. Louis Cardinals | 2B | Tony Womack (133 games there in 2004): 20041101 Fg SLN to nobody; 20040321 T BOS to SLN | Bo Hart, Hector Luna |
| 15 December 2005 | Boston Red Sox | CF | Johnny Damon (147 games there in 2005): 20051028 Fg BOS to nobody | nobody |
| 15 December 2005 | Florida Marlins | 2B | Luis Castillo (120 games there in 2005): 20051202 T FLO to MIN | Alfredo Amezaga, Robert Andino, Joe Dillon, Hanley Ramirez |
| 15 December 2005 | Florida Marlins | 3B | Mike Lowell (135 games there in 2005): 20051124 T FLO to BOS | Alfredo Amezaga, Robert Andino, Miguel Cabrera, Joe Dillon |
| 15 December 2005 | Florida Marlins | CF | Juan Pierre (160 games there in 2005): 20051207 T FLO to CHN | Mark Little |
| 15 December 2006 | Chicago Cubs | CF | Juan Pierre (162 games there in 2006): 20061030 Fg CHN to nobody; 20061122 F - to LAN | Buck Coats |
| 15 December 2008 | Boston Red Sox | C | Jason Varitek (131 games there in 2008): 20081030 Fg BOS to nobody | George Kottaras, Doug Mirabelli |
| 15 December 2010 | San Diego Padres | 2B | David Eckstein (113 games there in 2010): 20101101 Fg SDN to nobody | Everth Cabrera, Gregorio Petit |
| 15 December 2012 | Minnesota Twins | CF | Denard Span (125 games there in 2012): 20121129 T MIN to WAS | nobody |
| 15 December 2012 | New York Yankees | LF | Raul Ibanez (80 games there in 2012): 20121029 Fg NYA to nobody | Chris Dickerson, Brett Gardner, Curtis Granderson, Melky Mesa |
| 15 December 2012 | New York Yankees | RF | Nick Swisher (109 games there in 2012): 20121029 Fg NYA to nobody | Chris Dickerson, Brett Gardner, Curtis Granderson, Melky Mesa |
| 15 December 2013 | Boston Red Sox | SS | Stephen Drew (124 games there in 2013): 20131031 Fg BOS to nobody | Mike McCoy |
| 15 December 2015 | Chicago White Sox | SS | Alexei Ramirez (152 games there in 2015): 20151104 Fg CHA to nobody | Leury Garcia, Andy Parrino |
| 15 December 2015 | Washington Nationals | SS | Ian Desmond (155 games there in 2015): 20151102 Fg WAS to nobody | nobody |
| 15 December 2016 | Washington Nationals | SS | Danny Espinosa (157 games there in 2016): 20161210 T WAS to ANA | nobody |
| 1 July 1989 | Seattle Mariners | SS | Rey Quinones (135 games there in 1988): 19890421 T SEA to PIT | Mario Diaz, Paul Noce |
| 1 July 1996 | Pittsburgh Pirates | C | Mark Parent (67 games there in 1995): 19950831 C PIT to CHN; 19951031 Fg CHN to nobody; 19951213 F - to DET | Angelo Encarnacion, Lance Parrish |
| 1 July 2013 | Miami Marlins | 2B | Omar Infante (83 games there in 2012): 20120723 T MIA to DET | Matt Downs, Nick Green, Adeiny Hechavarria, Donovan Solano |
| 1 July 2015 | Chicago Cubs | 3B | Luis Valbuena (124 games there in 2014): 20150119 T CHN to HOU | Arismendy Alcantara, Javier Baez, Starlin Castro, Jonathan Herrera |

In every case the man who played the position has a dated move away (most often `Fg`, a grant of free agency) and the club had not yet replaced him with anyone who had played the position in the majors: the hole is real on that morning. The men listed in the last column either hold another position on the chart or did not play last season (section 1g). An empty place is worth nothing, ranks last and is flagged a weakness, which is what it was that day.

## 3. Question 1: how much does each place on the chart count?

The chart has to turn a list of men into a number for each position and unit. The question is how much of each man's projection to count, given where he stands. Three ways of asking the data were tried. They do not agree in every detail, and the differences decided the design.

Data: every club's chart on Opening Day morning, 1969-2019 (1408 club-seasons), built only from what was known that morning, set beside what the club then got. A club-season of a position player is split over the positions he played in proportion to games; a pitcher's between rotation and bullpen in proportion to estimated outs in each role. All figures are wins above replacement in 162-game seasons. A '±' is one standard error throughout; a 95% interval is given where it was computed by resampling whole seasons.

### 3a. View one: position by position

What a club got at a position, against the chart's first, second and third string there (11893 club-positions):

> wins at the position = 0.82 + **0.81** (± 0.013) x first string + **0.08** (± 0.052) x second string -0.60 (± 0.325) x third string   (explains 25% of the spread)

The first-string man is what matters at a position. The backup the chart puts there adds nothing that can be told from zero **at that position** (and a well-projected third string is, if anything, a sign of a position in dispute). So the earlier draft of this layer, which made each position worth 'first string + 0.35 x second + 0.15 x third', was dropped: those weights were guesses, and this is the evidence against them. **A position is its first-string man.**

### 3b. View two: the whole club

The backups do not vanish: they play all over the field. Add up each club's projections by string and set them beside what its hitters produced in total (1408 club-seasons):

> lineup wins = 2.45 + **1.05** (± 0.04) x all first strings + **0.70** (± 0.16) x all second strings -0.39 (± 0.27) x third strings and the rest   (explains 37%)

Taken at face value, a win of second-string projection shows up for the club as fully as a win of first-string projection, though it is 4 times less certain. The negative figure for the fringe is not believable as it stands: clubs with many fringe men are clubs in turmoil. With the head-count of fringe men added to the equation its coefficient is -0.18 ± 0.09 wins a head and the fringe projection's becomes +0.10 ± 0.36. This view is too noisy and too tangled to set weights from.

The same for pitching (the club's whole pitching staff as the target, because men the chart has as relievers start games and the other way round):

> pitching wins = 0.36 + **1.13** (± 0.06) x the top 5 starters +0.06 (± 0.22) x spare starters + **1.38** (± 0.19) x the top 7 relievers -0.35 (± 0.27) x spare relievers   (explains 22%)

With rotation wins alone as the target, the top-7 relievers' projection still carries +0.80 ± 0.15: some of the men the chart calls relievers end up starting.

### 3c. View three (the one used): man by man

Follow each man instead of each position. For every man on every chart: his projection that morning, and the wins he then delivered **for that club** that season. The rate is wins delivered per win projected, added up over everyone at that place (a man who was cut or traded delivers little; that is the point).

**Hitters, by string**

| string | men | projected wins per man | delivered for the club per man | rate | 95% interval for the rate |
|---|---|---|---|---|---|
| first string | 11893 | 1.83 | 1.91 | 1.05 | 1.03 to 1.06 |
| second string | 8894 | 0.36 | 0.33 | 0.92 | 0.85 to 0.97 |
| third string | 848 | 0.12 | 0.08 | 0.63 | 0.28 to 1.04 |
| the rest | 10014 | 0.19 | 0.07 | 0.38 | 0.32 to 0.45 |

**Starters, by place in the queue**

| place | men | projected wins per man | delivered for the club per man | rate | 95% interval for the rate |
|---|---|---|---|---|---|
| 1st | 1408 | 2.74 | 2.90 | 1.06 | 1.02 to 1.10 |
| 2nd | 1408 | 1.87 | 1.88 | 1.00 | 0.95 to 1.06 |
| 3rd | 1406 | 1.35 | 1.33 | 0.98 | 0.90 to 1.06 |
| 4th | 1401 | 0.96 | 0.94 | 0.98 | 0.91 to 1.05 |
| 5th | 1361 | 0.64 | 0.58 | 0.91 | 0.79 to 1.02 |
| 6th | 1246 | 0.42 | 0.37 | 0.88 | 0.73 to 1.03 |
| 7th | 1040 | 0.32 | 0.22 | 0.69 | 0.52 to 0.83 |
| 8th | 792 | 0.27 | 0.18 | 0.70 | 0.49 to 0.89 |
| 9th | 532 | 0.23 | 0.10 | 0.41 | 0.23 to 0.63 |
| 10th | 330 | 0.21 | 0.05 | 0.24 | 0.08 to 0.43 |
| 11th and beyond | 406 | 0.18 | 0.01 | 0.05 | -0.15 to 0.29 |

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
| 8th | 1254 | 0.20 | 0.12 | 0.63 | 0.48 to 0.78 |
| 9th | 1156 | 0.17 | 0.11 | 0.68 | 0.45 to 0.90 |
| 10th | 1027 | 0.14 | 0.10 | 0.68 | 0.46 to 0.91 |
| 11th and beyond | 4140 | 0.10 | 0.07 | 0.65 | 0.54 to 0.77 |

**The weights** are these rates relative to the regulars (the first string; the top 5 starters as a group; the top 7 relievers as a group), smoothed so that a weight can only fall as you go down the queue, and never above 1:

| unit | weights by place | everyone further down |
|---|---|---|
| lineup (first, second, third string) | 1.00, 0.88, 0.61 | 0.36 |
| rotation (1st to 10th starter) | 1.00, 0.99, 0.97, 0.97, 0.90, 0.87, 0.68, 0.68, 0.41, 0.24 | 0.05 |
| bullpen (1st to 10th reliever) | 1.00, 1.00, 1.00, 0.89, 0.89, 0.89, 0.89, 0.64, 0.64, 0.64 | 0.63 |

**How the three views fit together.** A position's value is its first-string man (view one). The second and third strings and the rest form the bench, a unit of its own inside the lineup, each man at his weight (view three). So when a newcomer pushes a regular to the bench, the club is credited with the newcomer in full and keeps 88% of the regular's projection: the cost of the squeeze is 12% of the displaced man's projection, less whatever the man he in turn pushes down was worth.

**The views disagree on one thing, and it matters.** View two taken at face value (0.70 ± 0.16 per win of second-string projection) would mean a backup counts in full and crowding costs nothing. View three says a second-string man delivers 0.92 of his projection (0.85 to 0.97). The club-level figure is the less trustworthy of the two (clubs with good backups are deeper in ways the projections do not see, and one equation is being asked to separate three things that move together), but the honest position is that the weights alone do not settle whether crowding costs wins. Section 6 does: it looks at the event itself, a good player arriving where there already was one.

### 3d. How steady are the weights?

Fitted separately on each half of the seasons:

| weights | lineup | rotation (first seven places) | bullpen (first eight places) |
|---|---|---|---|
| fitted on odd seasons | 1.00, 0.88, 0.53; rest 0.41 | 1.00, 1.00, 0.98, 0.98, 0.91, 0.91, 0.54 ... | 1.00, 1.00, 1.00, 0.84, 0.84, 0.84, 0.84, 0.66 ... |
| fitted on even seasons | 1.00, 0.87, 0.69; rest 0.32 | 1.00, 0.99, 0.99, 0.91, 0.88, 0.84, 0.84 ... | 1.00, 1.00, 0.98, 0.94, 0.94, 0.94, 0.93, 0.69 ... |

The second- and third-string weights move by a few hundredths between halves; the weight for 'the rest' is poorly pinned down (its interval in the table above is wide) and matters little, because those men project for almost nothing. Section 5 uses weights fitted on one half to predict the other.

### 3e. The discount for playing out of position

For each candidate discount, every chart was dealt again with it. Then: what did first-string men who were dealt to a position they had **not** played deliver, per win projected, relative to first-string men at a position of their own? The right discount is the one that reproduces itself.

| discount assumed | men dealt off position | delivered, relative to men at their own position | ... in the field | ... at designated hitter |
|---|---|---|---|---|
| 0.60 | 194 | 0.887 | 0.928 | 0.842 |
| 0.70 | 235 | 0.928 | 0.951 | 0.900 |
| 0.75 | 264 | 0.936 | 0.955 | 0.911 |
| 0.80 | 288 | 0.978 | 0.999 | 0.948 |
| 0.85 | 309 | 0.988 | 1.001 | 0.969 |
| 0.90 | 343 | 0.974 | 0.992 | 0.947 |
| 0.95 | 371 | 0.964 | 0.979 | 0.942 |
| 1.00 | 408 | 0.914 | 0.894 | 0.946 |

The answer barely depends on the assumption, and crosses it at **0.96**: a first-string man dealt to a position he has not played gives his club nearly what a man at his own position gives. (The margin of section 2e was chosen first with the discount held at 0.85, then the discount with that margin, then the margin checked again with that discount; the fit repeats the round if the second check moves the margin.) One figure is used for the field and for designated hitter because the samples are a few hundred men each; section 2f looks at the kinds of move one by one.

## 4. Question 2: how long does a chart's edge last?

A chart drawn today says something about next season and the one after, but less: men leave, get hurt, lose their jobs. The measure: per win of chart value today, how many wins show up h seasons on. For the lineup, what the club got at each position against the chart's first-string value there (the deal is redone with each man's projection for that later season, and only the men on today's chart). For pitching, the club's pitching wins against the chart's rotation and bullpen values together.

| unit | this season | next season | two on | three on | four on |
|---|---|---|---|---|---|
| lineup | 0.813 | 0.651 | 0.509 | 0.406 | 0.322 |
| rotation | 1.130 | 0.828 | 0.699 | 0.578 | 0.519 |
| bullpen | 1.025 | 0.564 | 0.447 | 0.346 | 0.193 |

Relative to this season (this is the **fade**; the chart uses the first three columns):

| unit | this season | next season | two on | three on | four on |
|---|---|---|---|---|---|
| lineup | 1.00 | 0.80 | 0.63 | 0.50 | 0.40 |
| rotation | 1.00 | 0.73 | 0.62 | 0.51 | 0.46 |
| bullpen | 1.00 | 0.55 | 0.44 | 0.34 | 0.19 |

How well pinned down (95% intervals from resampling whole seasons, and the fade refitted on each half):

| unit | next season | 95% interval | two on | 95% interval | odd seasons only (next, two on) | even seasons only (next, two on) |
|---|---|---|---|---|---|---|
| lineup | 0.80 | 0.75 to 0.84 | 0.63 | 0.58 to 0.67 | 0.81, 0.65 | 0.79, 0.61 |
| rotation | 0.73 | 0.58 to 0.86 | 0.62 | 0.48 to 0.75 | 0.75, 0.60 | 0.71, 0.64 |
| bullpen | 0.55 | 0.23 to 0.88 | 0.44 | 0.09 to 0.87 | 0.52, 0.28 | 0.58, 0.58 |

A lineup's shape lasts: 80% of today's edge at a position is still there next season and 63% the season after. A rotation's lasts a little less (73%, 62%). **A bullpen's does not last**: only 55% is left after a year, and its interval is wide. In `marginal()` the fade (times the squeeze of section 6) is the share of a later season's change that is taken from the chart; the rest is counted the old way (the player's own projection). Section 6e checks that use of it directly (does the cost of a squeeze still show a season later?).

## 5. Question 3a: does the chart predict better than adding up projections?

Three ways to say what a club will get at a position, or from a unit, set against what it got:

- **league average**: every club gets the same number (the average of the training seasons);
- **sum of projections** (the old way): add up the projections of the club's men. At a position: every hitter whose main position it is;
- **depth chart**: the chart's value for the position or unit.

Each of the last two is allowed one straight line (a level and a slope) fitted on the training seasons, so neither is punished for being on a different scale. **Out of sample throughout**: lines and chart weights fitted on odd seasons are tested on even seasons and the other way round, and the two halves are pooled (the off-position discount is the one figure not refitted by half; section 3e shows how little it matters). 'Typical miss' is the root-mean-square error in wins. 'Spread explained' is the share of the league-average error that a predictor removes.

### 5a. This season

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| C | 1404 | 1.86 | 1.65 | 1.63 | 21.3% | 23.3% | +2.1 |
| 1B | 1408 | 2.14 | 1.92 | 1.82 | 19.8% | 28.1% | +8.3 |
| 2B | 1404 | 2.12 | 1.89 | 1.82 | 20.5% | 25.7% | +5.2 |
| 3B | 1406 | 2.24 | 2.01 | 1.93 | 19.5% | 25.9% | +6.4 |
| SS | 1402 | 2.28 | 1.99 | 1.92 | 23.5% | 29.2% | +5.7 |
| LF | 1407 | 2.12 | 1.98 | 1.92 | 12.7% | 17.8% | +5.1 |
| CF | 1398 | 2.20 | 2.01 | 1.94 | 16.4% | 21.8% | +5.4 |
| RF | 1407 | 2.09 | 1.94 | 1.89 | 13.8% | 18.3% | +4.6 |
| DH | 657 | 1.55 | 1.49 | 1.49 | 7.0% | 7.7% | +0.7 |
| **any single position** | 11893 | 2.10 | 1.90 | 1.84 | 18.1% | 23.4% | +5.3 |
| lineup (all hitters) | 1408 | 8.43 | 6.80 | 6.75 | 35.0% | 35.9% | +0.9 |
| rotation | 1408 | 5.37 | 4.80 | 4.74 | 20.0% | 21.9% | +2.0 |
| bullpen | 1408 | 2.97 | 2.93 | 2.93 | 2.8% | 2.9% | +0.1 |
| all pitching | 1408 | 6.65 | 6.03 | 5.95 | 17.8% | 19.8% | +1.9 |
| **whole club** | 1408 | 10.71 | 8.48 | 8.39 | 37.2% | 38.6% | +1.4 |

### 5b. Next season

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| **any single position** | 11893 | 2.11 | 2.00 | 1.97 | 9.6% | 12.9% | +3.3 |
| lineup (all hitters) | 1408 | 8.42 | 7.49 | 7.45 | 20.9% | 21.8% | +0.9 |
| rotation | 1408 | 5.36 | 5.12 | 5.10 | 8.7% | 9.5% | +0.8 |
| bullpen | 1408 | 3.08 | 3.07 | 3.07 | 0.5% | 0.5% | -0.0 |
| all pitching | 1408 | 6.67 | 6.43 | 6.41 | 7.1% | 7.8% | +0.7 |
| **whole club** | 1408 | 10.75 | 9.47 | 9.43 | 22.3% | 23.1% | +0.8 |

### 5c. The season after next

| target | test cases | typical miss: league average | sum of projections | depth chart | spread explained: sum of projections | depth chart | chart's gain (points) |
|---|---|---|---|---|---|---|---|
| **any single position** | 11893 | 2.10 | 2.04 | 2.03 | 5.3% | 6.7% | +1.4 |
| lineup (all hitters) | 1408 | 8.40 | 7.92 | 7.88 | 11.0% | 12.0% | +1.0 |
| rotation | 1408 | 5.39 | 5.26 | 5.24 | 5.0% | 5.4% | +0.4 |
| bullpen | 1408 | 3.09 | 3.08 | 3.08 | 0.7% | 0.5% | -0.1 |
| all pitching | 1408 | 6.74 | 6.60 | 6.59 | 4.1% | 4.4% | +0.3 |
| **whole club** | 1408 | 10.78 | 10.17 | 10.14 | 10.9% | 11.5% | +0.6 |

**Reading it.** At a single position the chart explains 23.4% of the spread between clubs against 18.1% for the sum of projections, and it is ahead at 9 of 9 positions. That is the chart's real use: saying **where** a club is strong or weak. For the whole club the gain is small (38.6% against 37.2%): how good a club is overall was already in the sum of its projections. For the bullpen neither predictor does much better than the league average (2.9% explained): **a bullpen 'strength' or 'weakness' flag is a weak statement and the later stage should word it softly or not show it.** Most of what happens at a position in one season is not predictable by anything here: the typical miss at a position is still 1.84 wins.

## 6. Question 3b: the acquisition test

The sharpest question for a trade game: **when a club brings in a good player at a position where it already has one, does it get less out of him than his projection says?** The old way says no (a win is a win); the chart says yes, by a stated amount.

**The cases.** Every trade and free-agent signing from 1969 to 2019 that brought a big leaguer to a new club and has an exact date: 10320 acquisitions of a man projecting for at least 0.3 wins. For each, the club's chart was drawn that morning (with the men it gave up in the same deal already gone) with and without him. Known that morning: his projection, where the chart puts him, the **incumbent** (the first-string man at his position; for a starter the club's fifth starter, for a reliever its 7th reliever), and the chart's **cost**: his projection minus what the chart says the club gains. Then what happened: what he and the incumbent did for the club that season.

Most of what follows is about **winter moves by established players** (projecting at least 1.0 win for a hitter or starter, 0.4 for a reliever): the season is whole, so before and after can be told apart. Section 7 covers moves made in season.

### 6a. Established hitters acquired in winter, by how good the incumbent was

1351 acquisitions. 'Rate' is wins delivered per win projected. Playing time is in full seasons (1.0 = 650 plate appearances).

| incumbent's projection | cases | newcomer: projected | delivered for the club | rate | playing time | incumbent: projected | delivered for the club | rate for the club | rate for any club | incumbent still played for the club |
|---|---|---|---|---|---|---|---|---|---|---|
| under 0.5 | 329 | 1.94 | 1.77 | 0.91 | 0.73 | 0.27 | 0.20 | 0.75 | 0.64 | 56% |
| 0.5 to 1.0 | 329 | 1.84 | 1.93 | 1.05 | 0.72 | 0.75 | 0.64 | 0.85 | 1.03 | 72% |
| 1.0 to 1.5 | 222 | 1.91 | 1.86 | 0.97 | 0.68 | 1.23 | 1.07 | 0.87 | 0.98 | 79% |
| 1.5 to 2.5 | 261 | 1.95 | 1.57 | 0.80 | 0.66 | 1.92 | 1.67 | 0.87 | 0.99 | 87% |
| 2.5 or more | 210 | 1.96 | 1.76 | 0.90 | 0.67 | 3.63 | 3.49 | 0.96 | 1.00 | 94% |

For comparison, the first-string men at the **other** positions on the same charts delivered 1.01 of their projection for the club (1.06 for any club).

Read across. Where the incumbent was weak (the top rows) the newcomer delivers about his projection, and the incumbent, who is often let go, falls well short of his own; that costs the club little, because he projected for little. Where the incumbent was good (the bottom rows) he nearly always stays and keeps most of his production, and the newcomer comes up shorter against his projection. Either way the two men together deliver less than their two projections added up, which is what the chart claims and the old way denies. The next two sections put numbers and error bars on it.

### 6b. Effect sizes: does the incumbent's strength matter beyond the newcomer's own projection?

Each line is one least-squares fit on the established hitters acquired in winter, with the newcomer's own projection always in the equation.

| effect of one more projected win of INCUMBENT on ... | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| the newcomer's wins for the club | 1351 | -0.049 ± 0.040 | -0.109 to +0.010 |
| the newcomer's playing time for the club (full seasons) | 1351 | -0.018 ± 0.006 | -0.028 to -0.007 |

Club production **at the newcomer's position** that season (all players there), on the chart's first-string value there before he came, his projection, and the two multiplied:

| term | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| per win of the man already there | 1351 | +0.822 ± 0.096 | +0.578 to +1.075 |
| per win of the newcomer's projection (when nobody was there) | 1351 | +0.788 ± 0.083 | +0.609 to +0.964 |
| change in the newcomer's effect per win of the man already there | 1351 | -0.176 ± 0.044 | -0.308 to -0.055 |

For the 1198 who land as first string, production at the position he lands at, on the chart's first-string value there after the move (the newcomer) and before it (the man he replaced):

| term | cases | estimate ± one standard error | 95% interval |
|---|---|---|---|
| per win of the new first-string man | 1198 | +0.628 ± 0.057 | +0.489 to +0.742 |
| per win of the man he replaced | 1198 | +0.235 ± 0.070 | +0.069 to +0.390 |

**Reading it.** On the newcomer himself the incumbent's strength has a small effect in the direction the chart expects: -0.049 wins and -0.018 of a season of playing time per win of incumbent (the interval for wins includes zero; that for playing time excludes zero). The clear effect is at the position: the stronger the man already there, the less the newcomer adds to what the club gets there (-0.176 per win of incumbent per win of newcomer, interval excludes zero). And the replaced man still counts for something at that position: 0.23 per win of his projection against 0.63 for the new man, about 37% as much. The old way would have him count in full somewhere; a chart that forgot him entirely would have him count for nothing.

### 6c. Is the chart's cost real?

The chart says an acquisition costs the club something when it squeezes a man who was going to play. If the chart is right, each win of cost it predicts should show up as a win the club did not get: a coefficient of **-1**. If the old way is right, the coefficient is **0**.

Three outcomes are set against the cost. *The newcomer alone*: his wins for the club. *The pair, for the club*: his wins for the club plus the incumbent's shortfall, which is the incumbent's wins for the club minus what a man in his place normally delivers (for hitters, the rate of the first-string men at the other positions of the same charts; for pitchers, the fitted rate of the 5th starter and the 7th reliever). *The pair, wherever they played*: the same with both men's wins for any club. The first pair reading overstates the cost (a man pushed aside and traded on looks like a total loss, though the club got something for him); the second understates it (what he did for somebody else is not this club's). The truth is between them. **Out of sample throughout:** the weights that set each cost were fitted on the other half of the seasons.

| acquired | cases | average projection | average cost the chart predicts | cost at the 90th percentile | coefficient on cost: newcomer alone (95% interval) | the pair, for the club | the pair, wherever they played | the pair for the club, with the incumbent's own projection held fixed | how closely the cost follows the incumbent's projection (correlation) | the pair for the club, weights fitted on all seasons |
|---|---|---|---|---|---|---|---|---|---|---|
| hitters | 1351 | 1.92 | 0.10 | 0.19 | -0.29 ± 0.67 (-1.35 to +0.66) | -1.66 ± 0.90 (-3.43 to +0.07) | -0.72 ± 0.93 (-2.53 to +0.91) | -1.06 ± 1.03 (-3.16 to +1.04) | 0.48 | -1.72 ± 0.93 |
| starters | 635 | 1.80 | 0.21 | 0.38 | +1.61 ± 0.73 (+0.05 to +3.20) | +1.66 ± 0.87 (-0.03 to +3.45) | +2.09 ± 0.89 (+0.45 to +3.98) | +1.20 ± 1.05 (-0.69 to +3.15) | 0.55 | +1.84 ± 0.96 |
| relievers | 1115 | 0.61 | 0.10 | 0.15 | -1.53 ± 1.01 (-4.04 to +0.57) | -1.66 ± 1.14 (-4.41 to +0.86) | -1.15 ± 1.21 (-3.77 to +1.38) | +1.88 ± 1.62 (-2.02 to +5.30) | 0.70 | -3.67 ± 1.43 |

**How steady is the hitters' figure?** The same two pair readings on parts of the sample:

| established hitters acquired in winter | cases | average cost predicted | the pair, for the club | the pair, wherever they played |
|---|---|---|---|---|
| all | 1351 | 0.10 | -1.66 ± 0.90 | -0.72 ± 0.93 |
| every third season, set 1 | 458 | 0.10 | +0.07 ± 1.55 | -0.06 ± 1.61 |
| every third season, set 2 | 457 | 0.10 | -4.42 ± 1.57 | -2.45 ± 1.64 |
| every third season, set 3 | 436 | 0.10 | -0.76 ± 1.58 | +0.10 ± 1.57 |
| odd seasons | 714 | 0.10 | -1.78 ± 1.26 | -0.75 ± 1.28 |
| even seasons | 637 | 0.10 | -1.56 ± 1.29 | -0.73 ± 1.35 |
| 1969-1993 | 488 | 0.11 | -2.17 ± 1.45 | -1.61 ± 1.47 |
| 1994-2019 | 863 | 0.09 | -0.94 ± 1.15 | +0.25 ± 1.19 |
| trades | 647 | 0.10 | -1.01 ± 1.31 | +0.33 ± 1.36 |
| free-agent signings | 704 | 0.10 | -2.23 ± 1.24 | -1.70 ± 1.26 |

And without any regression, by the size of the cost the chart predicted:

| cost predicted | cases | average cost | newcomer: projected | delivered for the club | delivered anywhere | incumbent: projected | delivered for the club | delivered anywhere |
|---|---|---|---|---|---|---|---|---|
| none (under 0.02) | 142 | 0.01 | 1.87 | 1.66 | 1.76 | 0.66 | 0.73 | 0.71 |
| small (to 0.15) | 930 | 0.08 | 1.89 | 1.83 | 1.90 | 1.22 | 1.07 | 1.15 |
| medium (to 0.35) | 271 | 0.20 | 2.02 | 1.70 | 1.79 | 2.30 | 2.15 | 2.43 |
| large | 8 | 0.41 | 2.23 | 1.81 | 1.81 | 2.58 | 0.61 | 1.04 |

(First-string men at the other positions of the same charts delivered 1.01 of their projection for the club and 1.06 for any club: that is what 'normal' means for the incumbent.)

**Hitters: every reading points the way the chart says, and none is pinned down.** The club reading is -1.66 ± 0.90 (-3.43 to +0.07), the wherever-they-played reading -0.72 ± 0.93 (-2.53 to +0.91). Neither interval lies wholly below zero (the first misses by a little), and with the incumbent's own projection held fixed the club reading is -1.06 ± 1.03 (-3.16 to +1.04). On the chart as it now stands the cost it predicts is small and varies little from move to move, which leaves the test little to work with. Look at the parts too: on thirds of the seasons the club reading runs from +0.07 to -4.42 and the other from +0.10 to -2.45. An honest summary is 'probably part of the chart's cost, possibly all of it, and none of it cannot be ruled out'. The table by size of cost above is the same evidence without a regression. And the cost is small: 0.10 wins on an average projection of 1.92, above 0.14 for a quarter of these moves and above 0.19 for a tenth.

**Starters and relievers: this design cannot test it.** For a pitcher the cost the chart predicts is tied up with how good the man at the end of the staff already is (the correlation column: 0.55 for starters, 0.70 for relievers, against 0.48 for hitters), and it is tiny (0.21 and 0.10 wins on average), because the weights of neighbouring places in a queue differ by a few hundredths. A club with a good fifth starter gets more from its staff for reasons that have nothing to do with crowding, and the test cannot separate the two. The estimates say so themselves: for starters +1.66 ± 0.87 (-0.03 to +3.45) for the club and +2.09 ± 0.89 (+0.45 to +3.98) wherever they played (the WRONG sign: deeper rotations got more), and with the fifth starter's projection held fixed +1.20 ± 1.05 (-0.69 to +3.15), an interval that tells us nothing; for relievers -1.66 ± 1.14 (-4.41 to +0.86) and, held fixed, +1.88 ± 1.62 (-2.02 to +5.30). **So the finding for pitchers is 'not found, and not testable this way', not 'shown to be zero'.**

**What is done with this (the `squeeze` constants).** LINEUP: the acquisition test read the way that counts both men (the newcomer and the man he pushed aside) wherever they played that season: wins lost per win of cost the chart predicted, kept between 0 and 1 and rounded to the nearest 0.05. An incumbent who is moved on and plays elsewhere is not lost wins; that is trading from surplus. The honest range runs from the newcomer's own line alone (the low end) to the reading that counts only what the club itself got from the two men (the high end). ROTATION and BULLPEN: 0, stated and not fitted. The cost of crowding a staff cannot be tested with this design (the cost the chart predicts for a pitcher is small and tied up with how deep the staff already is, and the test cannot separate depth from crowding), so pitchers are counted the old way. That is not a finding that crowding pitchers costs nothing. IN SEASON: every share is multiplied by in_season_share, stated at 0.5: the test needs whole seasons and cannot be run for a move inside one, and an in-season chart cannot see injuries or this season's form. A judgment call. Result: lineup **0.70**, rotation **0.00**, bullpen **0.00**; in-season share **0.50**.

- *Lineup 0.70.* The reading that counts both men wherever they played is -0.72 ± 0.93 (-2.53 to +0.91) wins per win of cost the chart predicted; kept between 0 and 1 and rounded, that is the constant. **The honest range** runs from 0.29 of the chart's cost (what shows in the newcomer's own line: -0.29 ± 0.67 (-1.35 to +0.66)) to 1.00 (what the club itself got from the two men: -1.66 ± 0.90 (-3.43 to +0.07)). The independent review, on the chart as it stood before the changes of section 0, put the both-men reading at about -0.65 (-1.57 to +0.19) and the range at 'about a quarter to all of the chart's cost'; those figures are the review's and are not recomputed here. The chart has changed since (men are kept at their own positions, and a man without real playing time last season holds no regular place): it now predicts 0.10 wins of crowding on average where the review measured 0.22, so the test has less to work with and its intervals are wider. `marginal()` reports the chart's figure and the old one unit by unit (`Marginal.units`), so the share can be changed without touching this layer.
- *Rotation and bullpen 0.* Stated, not fitted. The cost of crowding a staff cannot be tested with this design, so pitchers are counted the old way. That is not a finding that crowding pitchers costs nothing. It matters little either way: the chart's own cost for a pitcher averages 0.21 wins (starters) and 0.10 (relievers). The chart still ranks rotations and bullpens and still names who drops out of the rotation.
- *In season 0.50.* One stated number, a judgment call (section 7e): every share above is multiplied by it for a move made during a season.

The same for hitters without a regression, in four groups by the cost the chart predicted:

| cost predicted | cases | newcomer projected | chart says the club gains | cost | incumbent projected | newcomer delivered for the club | the pair delivered |
|---|---|---|---|---|---|---|---|
| lowest quarter | 338 | 1.94 | 1.91 | 0.02 | 0.72 | 1.78 | 1.74 |
| second | 338 | 1.90 | 1.83 | 0.07 | 1.05 | 1.79 | 1.59 |
| third | 337 | 1.83 | 1.72 | 0.11 | 1.54 | 1.83 | 1.62 |
| highest quarter | 338 | 2.00 | 1.81 | 0.20 | 2.21 | 1.74 | 1.56 |

### 6d. What became of the man who was pushed aside

Hitters who lost a first-string place to an established newcomer in winter, by where the chart moved them and how good they were (groups of at least 20):

| the chart moved him to | his projection | cases | projected | delivered for the club | rate for the club | rate for any club | playing time for the club |
|---|---|---|---|---|---|---|---|
| another regular place | under 0.5 | 20 | 0.33 | 0.57 | 1.76 | 1.35 | 0.28 |
| another regular place | 0.5 to 1.0 | 60 | 0.80 | 0.62 | 0.78 | 0.91 | 0.38 |
| another regular place | 1.0 to 2.0 | 173 | 1.45 | 1.37 | 0.95 | 1.02 | 0.56 |
| another regular place | 2.0 or more | 95 | 2.79 | 2.80 | 1.00 | 1.06 | 0.80 |
| the bench, as a backup | under 0.5 | 401 | 0.25 | 0.17 | 0.67 | 0.56 | 0.23 |
| the bench, as a backup | 0.5 to 1.0 | 308 | 0.73 | 0.60 | 0.83 | 1.05 | 0.37 |
| the bench, as a backup | 1.0 to 2.0 | 131 | 1.29 | 1.18 | 0.92 | 1.18 | 0.43 |

The case the weights are meant for: a real regular (projecting for a win or more) pushed to the bench. 136 such men delivered 0.91 of their projection for the club and 1.16 for any club. The chart's second-string weight is 0.88. (It was fitted on every second-string man on every Opening Day chart, not on these men.)

### 6e. Does the cost last into later seasons?

The chart is redrawn for each later season with each man's projection for that season. The coefficient is on the cost that later chart predicts; the outcome is the newcomer's own wins in that season, for the club and for any club (the pair cannot be followed as cleanly once a winter has passed). The last column is what `marginal()` assumes: all of the cost this season, and the faded share of it later.

| season | cases | average cost predicted | newcomer's wins for the club (95% interval) | newcomer's wins for any club (95% interval) | what the blend assumes (for the pair) |
|---|---|---|---|---|---|
| this season | 1351 | 0.10 | -0.29 ± 0.67 (-1.35 to +0.66) | -0.32 ± 0.68 (-1.36 to +0.59) | -1.00 |
| next season | 1351 | 0.09 | -0.95 ± 0.70 (-2.30 to +0.56) | -0.42 ± 0.72 (-2.04 to +1.16) | -0.80 |
| the season after | 1351 | 0.08 | -1.33 ± 0.71 (-2.90 to +0.12) | -0.72 ± 0.81 (-2.26 to +0.60) | -0.63 |

This season the newcomer's own line carries -0.29 per win of cost for the club (interval includes zero); the pair carries the rest (6c). A season later the figure is -0.95 (includes zero) and two seasons later -1.33 (includes zero); for any club -0.42 and -0.72. Every one of these intervals is wide. They do not contradict the fade the blend assumes (last column), and they could not confirm it either: the later seasons rest on the fade measured in section 4, on every club's chart, not on this table.

### 6f. The other side: when a regular is traded away, does the next man up deliver?

571 first-string hitters projecting for at least 1.0 win who were traded away in winter. The chart names the man who takes the place (the 'after' chart includes whoever arrived in the same trade).

| the next man came from | cases | departing man projected | next man projected | next man delivered for the club | rate | next man's playing time | chart's value at the position after | club got at the position |
|---|---|---|---|---|---|---|---|---|
| the bench (he was the backup) | 311 | 1.82 | 0.60 | 0.63 | 1.05 | 0.39 | 0.59 | 1.71 |
| another regular place | 132 | 2.15 | 1.78 | 2.00 | 1.13 | 0.66 | 1.76 | 2.35 |
| arrives in the same move | 128 | 2.36 | 1.74 | 1.58 | 0.91 | 0.70 | 1.73 | 2.02 |

Production at the vacated position, on the chart's first-string value there after the trade and before it: +0.56 ± 0.08 per win of the next man (+0.36 to +0.73) and +0.04 ± 0.09 per win of the man who left (-0.12 to +0.22). Once a man is gone, his projection tells you nothing more about the position; the next man's does. A promoted backup delivers 1.05 of his projection for the club (311 cases), a little under a regular's rate: the chart counts him in full, which flatters the club slightly.

## 7. Question 4: what about a chart drawn in the middle of a season?

The WAR and games-by-position tables are season totals for each club a man played for. They are not daily, so nothing in them can be used for a season in progress, except the line of a man being traded that day (his time with the club he is leaving ended that day, so it is dated). Two things about a season in progress ARE dated, and the chart now uses both: the games played so far (the calendar, 7a) and who started them (the lineups, 7c).

### 7a. The calendar a chart may use

**What was wrong.** The review of this layer found that an in-season chart knew how the season would end. The pipeline's calendar (`seasons.locate()`) takes a season's first day, last day and length from the whole game log of that season. For a finished season that is harmless. For the season in progress it is the future, and in 1981 and 1994 it gave the strike away: on 20 July 1994 the chart believed the season was five-sixths over.

**What is used now** (`roster.season_point()`). Only games played BEFORE the date are read. How much season is left is an estimate anyone could have made that morning: the days remaining until the day the last 5 seasons usually ended, times the games per day they usually played, and never more than a full season less the games already played. A season counts as over once no game has been played for more than 3 days within 7 days of that usual last day.

| morning of | games the typical club had played | share of the season left: this layer's estimate | the pipeline's calendar | what was really left (counted afterwards from the whole log) | scale applied to a line to date: this layer | the pipeline (162 over the games the season ran to) |
|---|---|---|---|---|---|---|
| 20 July 1994 | 93 | 42.1% | 16.9% | 18.8% | 1.008 | 1.415 |
| 20 May 1981 | 35 | 77.9% | 76.7% | 67.4% | 1.025 | 1.507 |
| 15 August 1981 | 61 | 42.1% | 28.3% | 43.3% | 1.538 | 1.507 |
| 1 July 1972 | 66 | 55.9% | 55.2% | 57.4% | 1.082 | 1.045 |
| 31 July 1995 | 86 | 40.2% | 39.4% | 40.3% | 1.126 | 1.125 |
| 31 August 2020 | 34 | 44.8% | 40.9% | 43.3% | 2.630 | 2.700 |
| 20 July 1993 | 92 | 42.4% | 41.4% | 43.2% | 1.015 | 1.000 |
| 20 July 2019 | 97 | 40.1% | 36.8% | 40.1% | 1.000 | 1.000 |

'What was really left' is the answer, which the estimate must NOT match in a season that was cut short: on 20 July 1994 nobody knew. In seasons that ran their course the estimate is close: over the 1st and 15th of each month from May to September, 48 seasons, it is off by 0.6% of a season on average and 3.3% at worst (the pipeline's calendar, which counts days not games: 1.5% and 4.4%). In 1972, 1981, 1994, 1995, 2020, which did not run to the usual length, it is off by 4.9% on average and 26.2% at worst, as it should be: those are the seasons whose length was not knowable.

**The 'season over' rule was checked on every season in the game logs (1966-2021).** On 0 days did it call a season over, or not begun, while games remained. It calls the season over 4 days after the last game in every season but 1994, where it takes 47 days (the season stopped on 11 August 1994; a chart drawn in late August 1994 still expects baseball, as people then did).

**Where the old calendar still lives.** `seasons.py`, `players.py` and `projection.py` are not this stage's to edit, and `grade.py` reads a mover's season to date through them. So the same fault is still in the grade for in-season decisions (it matters in 1981 and 1994, which the game leaves out, and slightly in every season through the scale and the share played). `roster.mover_projection()` is this layer's reading of a man changing clubs on the honest calendar; the grade stage can call it instead. In a normal season the two differ by a few hundredths of a win.

### 7b. Membership in mid-season

From section 1: on 1 July, recall is 99.8% and ghosts hold 5.5% of projected wins, against 7.4% in spring. A mid-season chart has fewer ghosts, because the men cut in spring are gone from it.

### 7c. Who is playing: the dated lineups

**What was wrong.** Dealt from completed seasons only, a 1 July chart gave regular places to men who had stopped playing (retired over the winter, hurt, sent down) and sat rookies who had been starting every day since April. The review counted them; they made 'who displaces whom' unreliable in season. And a man who debuted this season had his role read from his season-total row, which is not dated.

**The one dated source on a season in progress.** The Retrosheet game logs carry, for every game, the starting pitcher and the nine starters of each club with their fielding positions. Coverage 1969-2019: 112271 games, 2245420 starter entries, 20 blank, 0 with an id that is not in the player register. The chart reads the entries dated before its date and nothing else from the season in progress. They say who is playing where. They say nothing about how well: a .340 hitter and a .190 hitter with the same starts look the same.

**How far back to look?** On 1 July of every season: is the man with the most starts at a position over the club's last W games also the man with the most starts there over its NEXT thirty? And of the pitchers who start one of the next thirty games, how many started one of the last W?

| window W (the club's last games) | top starter at a position stays the top starter | club-positions | next thirty games' starters who started in the window |
|---|---|---|---|
| 10 | 77.4% | 11321 | 74.1% |
| 15 | 77.3% | 11339 | 76.1% |
| 20 (used) | 76.9% | 11375 | 77.7% |
| 30 | 76.8% | 11393 | 79.7% |
| 45 | 75.9% | 11407 | 81.8% |
| the whole season to date | 74.9% | 11416 | 83.8% |

For hitters a short window is best and the differences are small; for starting pitchers a longer one catches more of the men who will start. **20 games** is used for both: about four turns of a rotation. Until a club has played 10 games the lineups are not read and the chart is the winter one.

**From a window to a first string.** Four rules were tried, each dealing the same clubs on 1 July, scored by whether the chart's first-string man was the club's top starter at the position over its next thirty games:

| rule | first string = top starter of the next thirty games | debutants who started half the window's games and are first string (by decision none is seated) |
|---|---|---|
| no lineups: the winter deal on projections (what the layer did before) | 67.1% |  |
| the lineup that accounts for the most starts (used) | 75.6% | 0 of 0 |
| first claim with half the window's starts at the position, second with any | 75.9% | 0 of 0 |
| the same, plus: an everyday man has first claim where he started most | 75.1% | 0 of 0 |
| three levels of claim | 75.5% | 0 of 0 |

The four rules that read the lineups are within a point of one another and all far ahead of not reading them. The one used is the simplest to state: **the first string is the lineup that accounts for the most starts over the club's last twenty games**, each man at a position he started in them; where two lineups account for equally many the better projection wins; a position nobody started goes to a man who can play it. A man arriving in the move being valued claims his own position as if he had started all twenty: the club is getting him to play.

**The rotation** is the starters who have started in the window, best projection first; the chart's five cover 65.7% of the pitchers who start one of the next thirty games (58.5% when the lineups are not read). A reliever with 2 starts in the window is counted in the rotation.

**Idle men.** A man who has been with the club all through the window and has not started one of its games is *idle*: hurt, retired, sent down or benched, the data cannot say which, but he is not playing. He holds no regular place: an idle hitter counts with the end of the bench, an idle starter goes to the back of the queue. (A man who arrived during the window is not idle: he has not had twenty games.) On the 1 July charts:

| per club chart, 1 July | figure |
|---|---|
| members | 46.1 |
| idle hitters | 8.7 |
| idle starters | 3.6 |
| men who debuted this season: listed, on no card (`DepthChart.debutants`) | 3.14 |
| first-string hitters who did not play for the club at all that season | 2 of 11457 |
| rotation places one to five held by a man who did not pitch for the club that season | 83 of 6759 (1.23%) |
| first-string hitters with no completed season (rookies who are starting) | 0 of 11457 |

Before the lineups were read the review found 1.8% of first-string hitters and 6.4% of rotation places on 1 July charts held by men who never played for the club that season.

**A man who debuted this season** has no completed season, so nothing dated says how good he is. **The decision taken after the review: he holds no place and adds nothing.** He is listed in `DepthChart.debutants`, flagged 'debuted this season' with the games he has started (dated), is on no card, is never first string and is never named as displaced or next up. No season-total row of the season in progress is read for him or for anybody else on the roster. **That is a real limit:** a rookie having a great first half is invisible in the numbers; where he has started at least half of the club's last twenty games at a position, the flag there is withheld ('a debutant is starting there', section 2g) so that the screen does not call a hole what a rookie is filling. (`roster.DEBUTANTS_HOLD_PLACES = True` would seat him from his dated starts, valued as any man with no record; that path is built and tested but is not the decided behaviour.)

### 7d. Next season, seen from 1 July

**Idle men next season.** Is a man who is not playing on 1 July a fair bet for a regular place next season? Every hitter and starter on the 1 July charts, by whether he was idle, with what he did the season after:

| on the 1 July chart | men | projected for next season, per man | delivered for the club next season, per win projected | for any club | played in the majors next season |
|---|---|---|---|---|---|
| hitters, playing | 18351 | 1.12 | 0.89 | 1.06 | 87% |
| ... of them, good enough for a regular place on next season's card | 10032 | 1.78 | 0.89 | 1.05 | 95% |
| hitters, idle | 11577 | 0.30 | 0.35 | 0.46 | 38% |
| ... of them, good enough for a regular place on next season's card | 1237 | 1.12 | 0.55 | 0.70 | 74% |
| starters, playing | 6930 | 1.23 | 0.92 | 1.14 | 89% |
| ... of them, good enough for a regular place on next season's card | 5202 | 1.52 | 0.88 | 1.09 | 93% |
| starters, idle | 4865 | 0.49 | 0.41 | 0.52 | 46% |
| ... of them, good enough for a regular place on next season's card | 1438 | 1.03 | 0.41 | 0.50 | 67% |

An idle man gives his club less than half of what the same projection gives from a man who is playing, even when he projects well enough to start. **So on a chart drawn in season an idle man holds no regular place on next season's card or the one after, either.**

**Should next season's card follow this season's lineups?** Two ways of dealing it (idle men out in both), scored by whether its first-string man was the club's top starter at the position over the whole of the next season:

| next season's card | first string = the club's top starter there next season | club-positions | his wins for the club next season per win credited |
|---|---|---|---|
| dealt as a plan, on projections (used) | 47.0% | 10549 | 0.92 |
| dealt from this season's lineups | 47.7% | 10550 | 0.98 |

Nothing in it: this season's lineups name next season's regular a point more often and credit a little less value. The later cards stay a plan dealt on projections, the same as a winter chart.

**Is a chart drawn on 1 July any better about next season than an Opening Day chart?** Wins that showed up per win of chart value (the measure of section 4), and the spread between clubs explained out of sample:

| unit | next season: Opening Day chart | 1 July chart | two seasons on: Opening Day chart | 1 July chart |
|---|---|---|---|---|
| lineup | 0.651 | 0.662 | 0.509 | 0.500 |
| rotation | 0.828 | 0.872 | 0.699 | 0.698 |
| bullpen | 0.564 | 0.501 | 0.447 | 0.505 |

| spread between clubs explained, out of sample | Opening Day chart | 1 July chart |
|---|---|---|
| any single position, next season | 12.9% | 13.6% |
| whole club, next season | 23.1% | 22.4% |
| any single position, two seasons on | 6.7% | 6.6% |

So the same fade is used whatever the date. An idea that was tried and dropped: letting the fade for 'next season' slide toward 1.0 as the season runs out (on the argument that next season is nearer). These numbers do not support it.

### 7e. Players acquired during a season

A man's wins for his new club after an in-season move are in the data (that stint is all after the move), so the newcomer's half of the acquisition test can be run. Moves with between 15% and 90% of the season left (by this layer's calendar); 'established' is scaled to the share of the season left; projections are for the rest of the season. The incumbent is now the man the lineups show at the position.

| acquired | cases | average share of season left | projected, rest of season | delivered for the new club | average cost the chart predicts | coefficient on cost: newcomer alone (95% interval) | playing time per win of incumbent |
|---|---|---|---|---|---|---|---|
| hitters | 478 | 0.46 | 0.82 | 0.69 | 0.07 | -1.39 ± 0.61 (-2.51 to +0.27) | +0.004 ± 0.010 |
| starters | 281 | 0.43 | 0.75 | 0.77 | 0.14 | +0.62 ± 0.63 (-0.80 to +2.13) | -0.051 ± 0.037 |
| relievers | 557 | 0.46 | 0.27 | 0.22 | 0.05 | -0.91 ± 1.29 (-3.50 to +1.68) | -0.396 ± 0.080 |

**Nothing can be concluded here.** For hitters the coefficient is -1.39 ± 0.61 with a 95% interval from -2.51 to +0.27: it contains both 0 and -1. The incumbent's half, where most of the winter cost was found, cannot be measured in season at all (below). One reason to expect less of a squeeze in season: a club that trades for a man in July means to play him. **So the winter share is not simply carried over. For a move made in season every share is multiplied by `in_season_share` = 0.50: a stated judgment call (half), not a fitted number.** The test cannot be run inside a season, and an in-season chart cannot see injuries or how anybody is playing; this table gives no reason to move the number either way.

### 7f. What still cannot be known for a date inside a season

- **How anybody on the club has played so far this season.** The lineups say who is playing, not how well. Everybody carries his projection from completed seasons; only the man being moved is read up to the day.
- **What the club got at a position after the date, and what the incumbent did after it.** Games and WAR by position are season totals, so the position-level tests of sections 3, 5 and 6 have no in-season version.
- **Why a man is idle.** Hurt for a week, out for the year, retired or in the minors all look the same: no start in twenty games. A star back from two weeks on the injured list the day before a trade is idle on that morning's chart.
- **Relievers who are not pitching.** A reliever does not start games, so the lineups cannot show that he has stopped playing (pitchers of record are too few to tell). The bullpen queue in season is still the winter one.
- **A club's other moves of the same day.** A chart is the club that morning. `same_day()` lists the day's other moves and `marginal(..., earlier_add=, earlier_remove=)` applies the ones the caller knows came first; the file orders only some of them.

## 8. Limits and judgement calls

**Judgement calls (stated rules, not fitted).**

- *Staleness*: a man is dropped after 2 full seasons without a big-league game or a move (table 1c shows the trade-off on either side).
- *Eligibility*: 15 games and 10% of games in the field over 3 completed seasons; the defensive spectrum as listed in section 2. Corner outfielders are not moved to centre and second basemen not to short, though table 2b shows clubs sometimes do it; table 2c shows the chart is no better for allowing it.
- *Strength and weakness*: the top and bottom quarter of the league that morning (25%).
- *Soft flags*: `Standing.soft` is true for every flag of a chart drawn in season (it cannot see injuries or this season's form) and for bullpen, bench and designated hitter flags at any time (`roster.SOFT_FLAGS`; section 5 is why). `DepthChart.solid_strengths` and `.solid_weaknesses` leave soft flags out, so they are empty in season. Show soft flags quietly.
- *The 2020 National League has no DH slot* (section 2d).
- *The squeeze* (section 6c): for hitters the reading that counts both men wherever they played; for pitchers 0 by statement, because the design cannot test it. *The in-season share* (0.5) is a judgment call.
- *Real playing time*: 50 plate appearances or 20 innings last season to hold a regular place; 200 or 60 from the age of 40 (section 1g).
- *A man who debuted this season* holds no place on an in-season chart and adds nothing (the decision after the review; sections 0 and 7c). No season-total row of the season in progress is read for any roster member. The one exception is the one the grade already makes: a man in the move itself, whose line with the club he is leaving ended that day.
- *The strike seasons*: this layer's calendar does not know a strike before it happens, but `seasons.py` and `projection.py` do (section 0). The pool stage keeps in-season 1981 (before play resumed) and in-season 1994 decisions out of the game.

**Limits (things the data cannot give).**

- *No injuries, no retirements before the fact, no minor-league options.* No file says a man is hurt, has retired or has been sent down. On a winter chart such a man is there at full strength unless he fell below the floor of real playing time last season. Ghosts hold 7% of a spring chart's projected wins. In season the chart sees only the consequence, and late: a man who has been with the club through its last twenty games without starting one holds no place. A regular hurt last week is still first string. Section 0 shows what that means for the review's injured-catcher case.
- *Names*: a chart can name a man who was not really there. Every name in a story carries `printable` (in the move, acquired on a dated move, or real playing time last season); print no other.
- *Same-day moves*: a chart for the morning of a date knows nothing dated that day, so each move of a day is valued as if it were the club's only one unless the caller passes the earlier ones (`also=`).
- *Nothing about the season in progress* for anybody but the man being moved, except who started which game (section 7f).
- *Men who have not debuted are not on the chart.* A prospect about to take a job is invisible until his first game. `marginal()` accepts such a man with a projection supplied from the prospect rating, so a trade can still place him; the club's own prospects are missing from every chart.
- *Role comes from the last two seasons taken together* (`players.py`), so a reliever who became a starter last season can still be read as a reliever, and the other way round.
- *The deal is an optimiser, not a manager.* It can move three men to fit one newcomer. Real clubs are stickier. The first-string man took about half of his club's playing time at the position (table 2a).
- *A promoted backup is counted in full* as the new first string; in the record he delivered 1.05 of his projection.
- *The acquisition test is observational.* Clubs choose whom to acquire. A club that knows its incumbent is hurt will look strong on the chart and trade for a replacement anyway; that pushes the measured cost toward the chart's side. The control group (the other first-string men on the same charts) guards against club-wide effects only.
- *Projected wins only.* Salary, years of control, the standings and the discount for later seasons are the grade's business. This layer hands it three seasons of numbers, three ways.

## 9. Fifteen charts

Ten are clubs on the morning of a famous move (the list of moves is an editorial pick of names and a year; the club, the date and everything in the chart are looked up). Five are random picks (seed 1969): a season, a club and a time of year. 'Projected wins' is the pipeline's projection for that season from completed seasons only, in wins above replacement; a position's value is its first-string man. League rank is among the clubs of the same league on the same morning; the top and bottom quarter are flagged.

**Chart 1. The club that traded for Larry Andersen**

Boston Red Sox, morning of 30 August 1990: AL, in season, 20% of the 1990 schedule left (projections are for the rest of it). 38 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Tony Peña, 33 | 0.1 | John Marzano 0.1 | 12th of 14 | **weakness** |
| 1B | Carlos Quintana, 24 | 0.0 | Rick Lancellotti 0.0 | 13th of 14 |  |
| 2B | Jody Reed, 27 | 0.5 | Marty Barrett 0.1 | 3rd of 14 | **strength** |
| 3B | Wade Boggs, 32 | 1.1 |  | 1st of 14 | **strength** |
| SS | Luis Rivera, 26 | 0.1 |  | 13th of 14 | **weakness** |
| LF | Mike Greenwell, 26 | 0.9 |  | 2nd of 14 | **strength** |
| CF | Ellis Burks, 25 | 0.7 |  | 1st of 14 | **strength** |
| RF | Tom Brunansky, 29 | 0.2 | Kevin Romine 0.0 | 7th of 14 |  |
| DH | Dwight Evans, 38 | 0.4 | Mike Marshall 0.1 | 3rd of 14 | **strength** |
| SP1 | Roger Clemens, 27 | 0.9 |  | 1st of 14 | **strength** |
| SP2 | Mike Boddicker, 32 | 0.4 |  | 4th of 14 | **strength** |
| SP3 | Greg Harris, 34 | 0.2 |  | 7th of 14 |  |
| SP4 | Tom Bolton, 28 | 0.0 |  | 14th of 14 | **weakness** |
| SP5 | John Dopson, 26 | 0.3 |  | 3rd of 14 | **strength** |
| bullpen | Rob Murphy 0.2, Dennis Lamp 0.2, Jeff Reardon 0.1 ... (9 relievers) | 0.6 |  | 10th of 14 |  |

Units: lineup 4.4 (2nd of 14); bench 0.3 (13th of 14); rotation 2.0 (4th of 14); bullpen 0.6 (10th of 14); club 7.0 (2nd of 14).

Strengths: the lineup as a whole, the rotation as a whole, the club overall, second base, third base, left field, centre field, designated hitter, no. 1 starter, no. 2 starter, no. 5 starter. Weaknesses: the bench, catcher, shortstop, no. 4 starter.

What the whole trade does to this club:

*Boston Red Sox* (that morning (in season: every flag is soft): strengths the lineup as a whole, the rotation as a whole, the club overall, second base, third base, left field, centre field, no. 1 starter, no. 2 starter, no. 5 starter; weaknesses catcher, shortstop, no. 4 starter)

- Gets Larry Andersen (RP, 37), projected 0.2 / 0.6 / 0.4: lands at **RP1**, which pushes Mike Rochford (0.0) down to spare reliever 8.
- League ranks, before to after: bullpen 10th to 3rd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1990 (rest of) | +0.18 | +0.16 | +0.18 | +0.00 |
| 1991 | +0.65 | +0.57 | +0.65 | +0.00 |
| 1992 | +0.45 | +0.39 | +0.45 | +0.00 |
| three seasons | +1.27 | +1.12 | +1.27 | +0.00 |

**Chart 2. The club that traded for Aroldis Chapman**

Chicago Cubs, morning of 25 July 2016: NL, in season, 37% of the 2016 schedule left (projections are for the rest of it). 54 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Miguel Montero, 32 | 0.3 | David Ross 0.0 | 11th of 15 |  |
| 1B | Anthony Rizzo, 26 | 1.7 |  | 2nd of 15 | **strength** |
| 2B | Javier Baez, 23 | 0.2 |  | 13th of 15 |  |
| 3B | Kris Bryant, 24 | 1.4 | Tommy La Stella 0.1 | 2nd of 15 | **strength** |
| SS | Addison Russell, 22 | 0.9 |  | 2nd of 15 | **strength** |
| LF | Matt Szczur, 26 | 0.0 |  | 13th of 15 |  |
| CF | Jason Heyward, 26 | 2.1 | Dexter Fowler 0.6 | 1st of 15 | **strength** |
| RF | Ben Zobrist, 35 | 0.8 | Chris Coghlan 0.3 | 4th of 15 | **strength** |
| SP1 | Jake Arrieta, 30 | 1.7 |  | 2nd of 15 | **strength** |
| SP2 | John Lackey, 37 | 0.8 |  | 4th of 15 | **strength** |
| SP3 | Jon Lester, 32 | 0.7 |  | 1st of 15 | **strength** |
| SP4 | Kyle Hendricks, 26 | 0.6 |  | 2nd of 15 | **strength** |
| SP5 | Jason Hammel, 33 | 0.4 |  | 4th of 15 | **strength** |
| bullpen | Adam Warren 0.4, Hector Rondon 0.3, Pedro Strop 0.2 ... (23 relievers) | 2.0 |  | 1st of 15 | **strength** |

Units: lineup 8.8 (1st of 15); bench 1.4 (7th of 15); rotation 4.5 (1st of 15); bullpen 2.0 (1st of 15); club 15.3 (1st of 15).

Strengths: the lineup as a whole, the rotation as a whole, the bullpen, the club overall, first base, third base, shortstop, centre field, right field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter. Weaknesses: none.

What the whole trade does to this club:

*Chicago Cubs* (that morning (in season: every flag is soft): strengths the lineup as a whole, the rotation as a whole, the club overall, first base, third base, shortstop, centre field, right field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter; weaknesses none)

- Gets Aroldis Chapman (RP, 28), projected 0.4 / 0.8 / 0.7: lands at **RP1**, in place of Adam Warren (0.2), who leaves in the same move.
- Gives Adam Warren (RP, 28), projected 0.2 / 0.5 / 0.4: held **RP3**; his place goes to Aroldis Chapman (0.4), who arrives in the same move.
- League ranks, before to after: no rank moves by two places or more.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2016 (rest of) | +0.14 | +0.14 | +0.14 | +0.00 |
| 2017 | +0.33 | +0.33 | +0.33 | +0.00 |
| 2018 | +0.29 | +0.29 | +0.29 | +0.00 |
| three seasons | +0.76 | +0.76 | +0.76 | +0.00 |

**Chart 3. The club that traded for Steve Carlton**

Philadelphia Phillies, morning of 25 February 1972: NL, before the 1972 season. 40 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Tim McCarver, 30 | 1.1 | Mike Ryan 0.3 | 8th of 12 |  |
| 1B | Greg Luzinski, 21 | 1.4 | Byron Browne 0.1 | 8th of 12 |  |
| 2B | Terry Harmon, 28 | 0.4 | Denny Doyle 0.0 | 11th of 12 | **weakness** |
| 3B | Don Money, 25 | 1.8 | John Vukovich 0.1 | 7th of 12 |  |
| SS | Larry Bowa, 26 | 1.6 |  | 3rd of 12 | **strength** |
| LF | Joe Lis, 25 | 0.4 | Oscar Gamble 0.2 | 12th of 12 | **weakness** |
| CF | Willie Montanez, 24 | 1.7 | Mike Anderson 0.9 | 9th of 12 |  |
| RF | Deron Johnson, 33 (at the discount: not his position) | 1.2 | Roger Freed 0.3 | 10th of 12 | **weakness** |
| SP1 | Rick Wise, 26 | 3.1 |  | 6th of 12 |  |
| SP2 | Woodie Fryman, 32 | 1.1 |  | 11th of 12 | **weakness** |
| SP3 | Chris Short, 34 | 0.9 |  | 9th of 12 |  |
| SP4 | Ken Reynolds, 25 | 0.6 |  | 10th of 12 | **weakness** |
| SP5 | Jim Bunning, 40 | 0.1 |  | 12th of 12 | **weakness** |
| bullpen | Barry Lersch 1.1, Joe Hoerner 0.9, Bill Champion 0.6 ... (9 relievers) | 4.3 |  | 5th of 12 |  |

Units: lineup 12.0 (11th of 12); bench 2.3 (9th of 12); rotation 6.0 (10th of 12); bullpen 4.3 (5th of 12); club 22.3 (11th of 12).

Strengths: shortstop. Weaknesses: the lineup as a whole, the rotation as a whole, the club overall, second base, left field, right field, no. 2 starter, no. 4 starter, no. 5 starter.

What the whole trade does to this club:

*Philadelphia Phillies* (that morning: strengths shortstop; weaknesses the lineup as a whole, the rotation as a whole, the club overall, second base, left field, right field, no. 2 starter, no. 4 starter, no. 5 starter)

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
| C | Ivan Rodriguez, 36 | 1.2 | Mike Rabelo 0.1 | 9th of 14 |  |
| 1B | Carlos Guillen, 32 | 2.9 | Mike Hessman 0.2 | 2nd of 14 | **strength** |
| 2B | Placido Polanco, 32 | 3.8 |  | 2nd of 14 | **strength** |
| 3B | Brandon Inge, 31 | 2.2 |  | 3rd of 14 | **strength** |
| SS | Edgar Renteria, 31 | 2.3 | Ramon Santiago 0.8 | 4th of 14 | **strength** |
| LF | Marcus Thames, 31 | 0.4 | Cameron Maybin 0.4 | 13th of 14 | **weakness** |
| CF | Curtis Granderson, 27 | 4.8 | Jacque Jones 0.4 | 2nd of 14 | **strength** |
| RF | Magglio Ordonez, 34 | 3.1 | Ryan Raburn 0.3 | 4th of 14 | **strength** |
| DH | Gary Sheffield, 39 | 1.3 | Timo Perez 0.0 | 6th of 14 |  |
| SP1 | Justin Verlander, 25 | 2.9 |  | 10th of 14 |  |
| SP2 | Jeremy Bonderman, 25 | 1.4 |  | 12th of 14 | **weakness** |
| SP3 | Nate Robertson, 30 | 1.2 |  | 7th of 14 |  |
| SP4 | Kenny Rogers, 43 | 0.9 |  | 5th of 14 |  |
| SP5 | Andrew Miller, 23 | 0.4 |  | 8th of 14 |  |
| bullpen | Joel Zumaya 0.8, Chad Durbin 0.6, Zach Miner 0.6 ... (16 relievers) | 4.6 |  | 5th of 14 |  |

Units: lineup 24.5 (1st of 14); bench 2.4 (4th of 14); rotation 7.4 (9th of 14); bullpen 4.6 (5th of 14); club 36.4 (3rd of 14).

Strengths: the lineup as a whole, the bench, the club overall, first base, second base, third base, shortstop, centre field, right field. Weaknesses: left field, no. 2 starter.

What the whole trade does to this club:

*Detroit Tigers* (that morning: strengths the lineup as a whole, the club overall, first base, second base, third base, shortstop, centre field, right field; weaknesses left field, no. 2 starter)

- Gets Miguel Cabrera (3B, 25), projected 4.1 / 4.2 / 4.1: lands at **LF**, ahead of Marcus Thames (0.4), who goes to DH backup.
- Gets Dontrelle Willis (SP, 26), projected 2.9 / 2.6 / 2.3: lands at **SP2**, in place of Andrew Miller (0.5), who leaves in the same move.
- Gives Cameron Maybin (LF, 21), projected 0.4 / 0.6 / 0.7: held **LF backup**; next man up Timo Perez (0.0), from DH backup.
- Gives Andrew Miller (SP, 23), projected 0.5 / 0.5 / 0.6: held **SP5**; his place goes to Dontrelle Willis (2.9), who arrives in the same move.
- Gives Frankie De La Cruz (RP, 24), projected 0.1 / 0.1 / 0.1: held **spare reliever 14**.
- Gives Mike Rabelo (C, 28), projected 0.1 / 0.1 / 0.1: held **C backup**.
- League ranks, before to after: left field 13th to 1st of 14 (no longer a weakness); no. 2 starter 12th to 2nd of 14 (strength); no. 3 starter 7th to 3rd of 14 (strength); no. 4 starter 5th to 3rd of 14 (strength); no. 5 starter 8th to 5th of 14; the rotation as a whole 9th to 4th of 14 (strength); the club overall 3rd to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2008 | +5.86 | +5.83 | +5.86 | +0.00 |
| 2009 | +5.45 | +5.47 | +5.45 | +0.01 |
| 2010 | +4.87 | +4.90 | +4.87 | +0.00 |
| three seasons | +16.18 | +16.20 | +16.19 | +0.01 |

**Chart 5. The club that traded for Randy Johnson**

Houston Astros, morning of 31 July 1998: NL, in season, 34% of the 1998 schedule left (projections are for the rest of it). 42 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Brad Ausmus, 29 | 0.5 | Tony Eusebio 0.1 | 5th of 16 |  |
| 1B | Jeff Bagwell, 30 | 1.8 |  | 1st of 16 | **strength** |
| 2B | Craig Biggio, 32 | 1.7 |  | 1st of 16 | **strength** |
| 3B | Bill Spiers, 32 | 0.6 | Sean Berry 0.2 | 8th of 16 |  |
| SS | Ricky Gutierrez, 28 | 0.0 | Tim Bogar 0.4 | 15th of 16 |  |
| LF | Moises Alou, 31 | 0.5 | J. R. Phillips 0.0 | 3rd of 16 | **strength** |
| CF | Carl Everett, 27 | 0.3 | Richard Hidalgo 0.2 | 12th of 16 |  |
| RF | Derek Bell, 29 | 0.6 | Dave Clark 0.1 | 7th of 16 |  |
| SP1 | Mike Hampton, 25 | 0.6 |  | 12th of 16 |  |
| SP2 | Shane Reynolds, 30 | 0.4 |  | 10th of 16 |  |
| SP3 | Pete Schourek, 29 | 0.2 |  | 11th of 16 |  |
| SP4 | Jose Lima, 25 | 0.1 |  | 12th of 16 |  |
| SP5 | Sean Bergman, 28 | 0.1 |  | 12th of 16 |  |
| bullpen | Billy Wagner 0.2, Ramon Garcia 0.2, Jay Powell 0.2 ... (11 relievers) | 1.0 |  | 10th of 16 |  |

Units: lineup 7.1 (2nd of 16); bench 1.0 (9th of 16); rotation 1.9 (12th of 16); bullpen 1.0 (10th of 16); club 10.0 (4th of 16).

Strengths: the lineup as a whole, the club overall, first base, second base, left field. Weaknesses: none.

What the whole trade does to this club:

*Houston Astros* (that morning (in season: every flag is soft): strengths the lineup as a whole, the club overall, first base, second base, left field; weaknesses none)

- Gets Randy Johnson (SP, 34), projected 1.1 / 2.6 / 2.2: lands at **SP1**, which pushes Sean Bergman (0.1) down to spare starter 6.
- League ranks, before to after: no. 1 starter 12th to 5th of 16; no. 2 starter 10th to 6th of 16; no. 3 starter 11th to 8th of 16; no. 4 starter 12th to 9th of 16; the rotation as a whole 12th to 7th of 16.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1998 (rest of) | +1.06 | +0.93 | +1.06 | +0.00 |
| 1999 | +2.64 | +2.25 | +2.64 | +0.00 |
| 2000 | +2.17 | +1.83 | +2.17 | +0.00 |
| three seasons | +5.88 | +5.01 | +5.88 | +0.00 |

**Chart 6. The club that traded for Ryne Sandberg**

Chicago Cubs, morning of 27 January 1982: NL, before the 1982 season. 38 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jody Davis, 25 | 1.3 | Keith Moreland 0.4 | 8th of 12 |  |
| 1B | Bill Buckner, 32 | 0.9 | Ken Reitz 0.0 | 10th of 12 | **weakness** |
| 2B | Pat Tabler, 24 | 0.3 | Joe Strain 0.3 | 11th of 12 | **weakness** |
| 3B | Ty Waller, 25 | 0.5 | Mike Tyson 0.0 | 11th of 12 | **weakness** |
| SS | Ivan de Jesus, 29 | 0.1 |  | 12th of 12 | **weakness** |
| LF | Steve Henderson, 29 | 1.2 |  | 9th of 12 |  |
| CF | Jerry Morales, 33 | 0.0 | Scot Thompson 0.0 | 12th of 12 | **weakness** |
| RF | Leon Durham, 24 | 1.9 | Gary Woods 0.2 | 5th of 12 |  |
| SP1 | Randy Martz, 26 | 1.8 |  | 8th of 12 |  |
| SP2 | Mike Griffin, 25 | 0.7 |  | 12th of 12 | **weakness** |
| SP3 | Fergie Jenkins, 39 | 0.6 |  | 11th of 12 | **weakness** |
| SP4 | Allen Ripley, 29 | 0.5 |  | 10th of 12 | **weakness** |
| SP5 | Dan Larson, 27 | 0.4 |  | 7th of 12 |  |
| bullpen | Doug Bird 1.3, Lee Smith 1.0, Bill Caudill 0.9 ... (10 relievers) | 5.2 |  | 1st of 12 | **strength** |

Units: lineup 7.8 (12th of 12); bench 1.6 (10th of 12); rotation 4.4 (10th of 12); bullpen 5.2 (1st of 12); club 17.4 (12th of 12).

Strengths: the bullpen. Weaknesses: the lineup as a whole, the bench, the rotation as a whole, the club overall, first base, second base, third base, shortstop, centre field, no. 2 starter, no. 3 starter, no. 4 starter.

What the whole trade does to this club:

*Chicago Cubs* (that morning: strengths none; weaknesses the lineup as a whole, the rotation as a whole, the club overall, first base, second base, third base, shortstop, centre field, no. 2 starter, no. 3 starter, no. 4 starter)

- Gets Larry Bowa (SS, 36), projected 0.9 / 0.6 / 0.3: lands at **SS**, in place of Ivan de Jesus (0.1), who leaves in the same move.
- Gets Ryne Sandberg (SS, 22), projected 0.3 / 0.5 / 0.6: lands at **SS backup**, an empty place.
- Gives Ivan de Jesus (SS, 29), projected 0.1 / 0.1 / 0.0: held **SS**; his place goes to Larry Bowa (0.9), who arrives in the same move.
- League ranks, before to after: shortstop 12th to 6th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1982 | +1.20 | +1.16 | +1.17 | -0.03 |
| 1983 | +1.04 | +0.98 | +1.01 | -0.03 |
| 1984 | +0.93 | +0.90 | +0.92 | -0.02 |
| three seasons | +3.17 | +3.03 | +3.09 | -0.08 |

**Chart 7. The club that signed Greg Maddux**

Atlanta Braves, morning of 9 December 1992: NL, before the 1993 season. 30 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Greg Olson, 32 | 0.5 | Damon Berryhill 0.0 | 9th of 14 |  |
| 1B | Sid Bream, 32 | 0.8 | Brian Hunter 0.6 | 11th of 14 | **weakness** |
| 2B | Mark Lemke, 27 | 0.3 |  | 13th of 14 | **weakness** |
| 3B | Terry Pendleton, 32 | 3.1 |  | 3rd of 14 | **strength** |
| SS | Jeff Blauser, 27 | 1.4 | Rafael Belliard 0.0 | 5th of 14 |  |
| LF | Ron Gant, 28 | 2.6 |  | 5th of 14 |  |
| CF | Otis Nixon, 34 | 1.7 | Deion Sanders 1.5 | 9th of 14 |  |
| RF | David Justice, 27 | 3.0 |  | 3rd of 14 | **strength** |
| SP1 | Tom Glavine, 27 | 3.6 |  | 2nd of 14 | **strength** |
| SP2 | John Smoltz, 26 | 3.0 |  | 1st of 14 | **strength** |
| SP3 | Steve Avery, 23 | 2.6 |  | 1st of 14 | **strength** |
| SP4 | Charlie Leibrandt, 36 | 1.7 |  | 1st of 14 | **strength** |
| SP5 | Pete Smith, 27 | 0.8 |  | 1st of 14 | **strength** |
| bullpen | Kent Mercker 0.8, Mark Wohlers 0.6, Mike Stanton 0.5 ... (6 relievers) | 2.5 |  | 11th of 14 | **weakness** |

Units: lineup 16.0 (6th of 14); bench 2.7 (1st of 14); rotation 11.7 (1st of 14); bullpen 2.5 (11th of 14); club 30.2 (4th of 14).

Strengths: the bench, the rotation as a whole, the club overall, third base, right field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter. Weaknesses: the bullpen, first base, second base.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*Atlanta Braves* (that morning: strengths the rotation as a whole, the club overall, third base, right field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter, no. 5 starter; weaknesses first base, second base)

- Gets Greg Maddux (SP, 27), projected 4.5 / 3.9 / 3.5: lands at **SP1**, which pushes Pete Smith (0.9) down to spare starter 6.
- League ranks, before to after: the club overall 4th to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1993 | +4.45 | +4.21 | +4.45 | +0.00 |
| 1994 | +3.93 | +3.73 | +3.93 | +0.00 |
| 1995 | +3.46 | +3.28 | +3.46 | +0.00 |
| three seasons | +11.85 | +11.22 | +11.85 | +0.00 |

**Chart 8. The club that signed Barry Bonds**

San Francisco Giants, morning of 8 December 1992: NL, before the 1993 season. 31 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Kirt Manwaring, 27 | 1.8 | Craig Colbert 0.2 | 3rd of 14 | **strength** |
| 1B | Will Clark, 29 | 3.0 | Jim McNamara 0.1 | 3rd of 14 | **strength** |
| 2B | Robby Thompson, 31 | 2.8 | John Patterson 0.0 | 3rd of 14 | **strength** |
| 3B | Matt Williams, 27 | 2.9 | Greg Litton 0.1 | 4th of 14 | **strength** |
| SS | Royce Clayton, 23 | 1.0 | Mike Benjamin 0.3 | 8th of 14 |  |
| LF | Mark Leonard, 28 | 0.3 | Ted Wood 0.1 | 13th of 14 | **weakness** |
| CF | Darren Lewis, 25 | 0.6 |  | 12th of 14 | **weakness** |
| RF | Willie McGee, 34 | 1.8 | Steve Hosey 0.1 | 4th of 14 | **strength** |
| SP1 | Trevor Wilson, 27 | 0.6 |  | 13th of 14 | **weakness** |
| SP2 | Buddy Black, 36 | 0.6 |  | 12th of 14 | **weakness** |
| SP3 | Kevin Rogers, 24 | 0.4 |  | 12th of 14 | **weakness** |
| SP4 | John Burkett, 28 | 0.3 |  | 12th of 14 | **weakness** |
| SP5 | Larry Carter, 28 | 0.3 |  | 10th of 14 |  |
| bullpen | Bill Swift 1.8, Rod Beck 1.4, Jeff Brantley 0.8 ... (9 relievers) | 5.6 |  | 1st of 14 | **strength** |

Units: lineup 15.1 (7th of 14); bench 0.9 (10th of 14); rotation 2.5 (12th of 14); bullpen 5.6 (1st of 14); club 23.2 (9th of 14).

Strengths: the bullpen, catcher, first base, second base, third base, right field. Weaknesses: the rotation as a whole, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*San Francisco Giants* (that morning: strengths catcher, first base, second base, third base, right field; weaknesses the rotation as a whole, left field, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter)

- Gets Barry Bonds (LF, 28), projected 7.2 / 6.5 / 5.8: lands at **LF**, ahead of Mark Leonard (0.3), who goes to LF backup.
- League ranks, before to after: left field 13th to 1st of 14 (strength); the lineup as a whole 7th to 1st of 14 (strength); the bench 10th to 8th of 14; the club overall 9th to 3rd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1993 | +7.23 | +7.17 | +7.19 | -0.04 |
| 1994 | +6.51 | +6.45 | +6.48 | -0.03 |
| 1995 | +5.84 | +5.79 | +5.81 | -0.02 |
| three seasons | +19.57 | +19.41 | +19.48 | -0.09 |

**Chart 9. The club that signed Alex Rodriguez**

Texas Rangers, morning of 26 January 2001: AL, before the 2001 season. 45 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Ivan Rodriguez, 29 | 4.6 | Bill Haselman 0.6 | 1st of 14 | **strength** |
| 1B | Rafael Palmeiro, 36 | 2.5 | Andres Galarraga 0.8 | 5th of 14 |  |
| 2B | Randy Velarde, 38 | 1.9 |  | 4th of 14 | **strength** |
| 3B | Ken Caminiti, 38 | 0.8 | Mike Lamb 0.3 | 10th of 14 |  |
| SS | Scott Sheldon, 32 | 0.2 |  | 14th of 14 | **weakness** |
| LF | Rusty Greer, 32 | 1.7 | Ricky Ledee 0.4 | 8th of 14 |  |
| CF | Ruben Mateo, 23 | 1.4 | Chad Curtis 0.6 | 11th of 14 |  |
| RF | Gabe Kapler, 25 | 1.7 |  | 7th of 14 |  |
| DH | Frank Catalanotto, 27 | 0.9 | Ruben Sierra 0.0 | 8th of 14 |  |
| SP1 | Kenny Rogers, 36 | 3.0 |  | 4th of 14 | **strength** |
| SP2 | Rick Helling, 30 | 2.4 |  | 4th of 14 | **strength** |
| SP3 | Darren Oliver, 30 | 0.6 |  | 14th of 14 | **weakness** |
| SP4 | Ryan Glynn, 26 | 0.5 |  | 14th of 14 | **weakness** |
| SP5 | Brian Sikorski, 26 | 0.3 |  | 13th of 14 | **weakness** |
| bullpen | Doug Davis 0.9, Mike Venafro 0.7, Jeff Zimmerman 0.7 ... (17 relievers) | 5.0 |  | 2nd of 14 | **strength** |

Units: lineup 18.5 (8th of 14); bench 2.8 (3rd of 14); rotation 7.4 (9th of 14); bullpen 5.0 (2nd of 14); club 31.0 (6th of 14).

Strengths: the bench, the bullpen, catcher, second base, no. 1 starter, no. 2 starter. Weaknesses: shortstop, no. 3 starter, no. 4 starter, no. 5 starter.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*Texas Rangers* (that morning: strengths catcher, second base, no. 1 starter, no. 2 starter; weaknesses shortstop, no. 3 starter, no. 4 starter, no. 5 starter)

- Gets Alex Rodriguez (SS, 25), projected 7.2 / 7.1 / 6.7: lands at **SS**, ahead of Scott Sheldon (0.2), who goes to SS backup.
- League ranks, before to after: shortstop 14th to 1st of 14 (strength); the lineup as a whole 8th to 1st of 14 (strength); the club overall 6th to 2nd of 14 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2001 | +7.20 | +7.17 | +7.18 | -0.02 |
| 2002 | +7.05 | +7.04 | +7.04 | -0.01 |
| 2003 | +6.66 | +6.65 | +6.66 | -0.00 |
| three seasons | +20.91 | +20.86 | +20.88 | -0.03 |

**Chart 10. The club that signed Jason Giambi**

New York Yankees, morning of 18 December 2001: AL, before the 2002 season. 34 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jorge Posada, 31 | 2.4 | Bobby Estalella 0.8 | 2nd of 14 | **strength** |
| 1B | Nick Johnson, 23 | 0.4 |  | 14th of 14 | **weakness** |
| 2B | Alfonso Soriano, 26 | 0.4 |  | 14th of 14 | **weakness** |
| 3B | Robin Ventura, 34 | 2.0 | Clay Bellinger 0.0 | 6th of 14 |  |
| SS | Derek Jeter, 28 | 4.3 | Enrique Wilson 0.0 | 2nd of 14 | **strength** |
| LF | Rondell White, 30 | 1.7 |  | 5th of 14 |  |
| CF | Bernie Williams, 33 | 3.7 | Gerald Williams 0.2 | 3rd of 14 | **strength** |
| RF | John Vander Wal, 36 | 0.8 | Todd Greene 0.0 | 12th of 14 | **weakness** |
| DH | Shane Spencer, 30 | 1.0 |  | 9th of 14 |  |
| SP1 | Mike Mussina, 33 | 3.9 |  | 2nd of 14 | **strength** |
| SP2 | Roger Clemens, 39 | 2.8 |  | 3rd of 14 | **strength** |
| SP3 | Andy Pettitte, 30 | 2.1 |  | 3rd of 14 | **strength** |
| SP4 | Orlando Hernandez, 36 | 1.3 |  | 3rd of 14 | **strength** |
| SP5 | Ted Lilly, 26 | 0.4 |  | 9th of 14 |  |
| bullpen | Mariano Rivera 1.3, Steve Karsay 1.0, Ramiro Mendoza 0.9 ... (8 relievers) | 4.5 |  | 2nd of 14 | **strength** |

Units: lineup 17.8 (6th of 14); bench 1.2 (13th of 14); rotation 11.2 (3rd of 14); bullpen 4.5 (2nd of 14); club 33.5 (4th of 14).

Strengths: the rotation as a whole, the bullpen, the club overall, catcher, shortstop, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter. Weaknesses: the bench, first base, second base, right field.

What signing him does to this club (three seasons shown; the length of the contract is not this layer's business):

*New York Yankees* (that morning: strengths the rotation as a whole, the club overall, catcher, shortstop, centre field, no. 1 starter, no. 2 starter, no. 3 starter, no. 4 starter; weaknesses first base, second base, right field)

- Gets Jason Giambi (1B, 31), projected 6.0 / 5.1 / 4.2: lands at **1B**, ahead of Nick Johnson (0.4), who goes to 1B backup.
- League ranks, before to after: first base 14th to 1st of 14 (strength); the lineup as a whole 6th to 3rd of 14 (strength); the bench 13th to 11th of 14; the club overall 4th to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2002 | +5.96 | +5.91 | +5.93 | -0.03 |
| 2003 | +5.12 | +5.05 | +5.08 | -0.04 |
| 2004 | +4.23 | +4.15 | +4.20 | -0.03 |
| three seasons | +15.31 | +15.12 | +15.21 | -0.10 |

**Chart 11. Random pick**

Houston Astros, morning of 15 December 1970: NL, before the 1971 season. 37 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jack Hiatt, 28 | 1.1 | Johnny Edwards 0.8 | 7th of 12 |  |
| 1B | John Mayberry, 22 | 0.8 | Bob Watson 0.6 | 10th of 12 | **weakness** |
| 2B | Joe Morgan, 27 | 2.7 |  | 1st of 12 | **strength** |
| 3B | Doug Rader, 26 | 2.5 |  | 7th of 12 |  |
| SS | Denis Menke, 30 | 2.2 | Marty Martinez 0.0 | 1st of 12 | **strength** |
| LF | Jim Wynn, 29 | 4.4 | Keith Lampard 0.5 | 1st of 12 | **strength** |
| CF | Cesar Cedeno, 20 | 2.1 |  | 6th of 12 |  |
| RF | Norm Miller, 25 | 0.8 | Jesus Alou 0.0 | 9th of 12 |  |
| SP1 | Larry Dierker, 24 | 3.9 |  | 4th of 12 |  |
| SP2 | Denny Lemaster, 32 | 1.8 |  | 8th of 12 |  |
| SP3 | Don Wilson, 26 | 1.5 |  | 7th of 12 |  |
| SP4 | Tom Griffin, 23 | 1.2 |  | 6th of 12 |  |
| SP5 | Ken Forsch, 24 | 0.3 |  | 10th of 12 | **weakness** |
| bullpen | Jim Ray 1.2, Ron Cook 1.0, Jack Billingham 0.7 ... (13 relievers) | 4.9 |  | 2nd of 12 | **strength** |

Units: lineup 18.8 (6th of 12); bench 2.2 (10th of 12); rotation 8.7 (6th of 12); bullpen 4.9 (2nd of 12); club 32.5 (7th of 12).

Strengths: the bullpen, second base, shortstop, left field. Weaknesses: the bench, first base, no. 5 starter.

**Chart 12. Random pick**

Baltimore Orioles, morning of 20 March 2012: AL, before the 2012 season. 57 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Matt Wieters, 26 | 3.4 | Ronny Paulino 0.3 | 1st of 14 | **strength** |
| 1B | Chris Davis, 26 | 0.1 | Josh Bell 0.1 | 14th of 14 | **weakness** |
| 2B | Robert Andino, 28 | 1.3 | Blake Davis 0.2 | 10th of 14 |  |
| 3B | Mark Reynolds, 28 | 0.9 | Wilson Betemit 0.4 | 10th of 14 |  |
| SS | J. J. Hardy, 29 | 1.9 |  | 8th of 14 |  |
| LF | Nolan Reimold, 28 | 0.8 |  | 10th of 14 |  |
| CF | Adam Jones, 26 | 2.6 | Endy Chavez 0.4 | 5th of 14 |  |
| RF | Nick Markakis, 28 | 1.9 |  | 5th of 14 |  |
| DH | Brian Roberts, 34 (at the discount: not a DH before) | 0.5 | Ryan Adams 0.2 | 13th of 14 | **weakness** |
| SP1 | Tommy Hunter, 25 | 1.2 |  | 14th of 14 | **weakness** |
| SP2 | Jason Hammel, 29 | 0.9 |  | 13th of 14 | **weakness** |
| SP3 | Zack Britton, 24 | 0.9 |  | 11th of 14 | **weakness** |
| SP4 | Jake Arrieta, 26 | 0.8 |  | 7th of 14 |  |
| SP5 | Brad Bergesen, 26 | 0.6 |  | 3rd of 14 | **strength** |
| bullpen | Jim Johnson 0.9, Alfredo Simon 0.5, Luis Ayala 0.4 ... (20 relievers) | 4.5 |  | 7th of 14 |  |

Units: lineup 15.4 (11th of 14); bench 2.0 (12th of 14); rotation 5.4 (13th of 14); bullpen 4.5 (7th of 14); club 25.3 (11th of 14).

Strengths: catcher, no. 5 starter. Weaknesses: the lineup as a whole, the bench, the rotation as a whole, the club overall, first base, designated hitter, no. 1 starter, no. 2 starter, no. 3 starter.

**Chart 13. Random pick**

Colorado Rockies, morning of 1 July 1999: NL, in season, 51% of the 1999 schedule left (projections are for the rest of it). 49 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Henry Blanco, 27 | 0.1 | Jeff Reed 0.5 | 13th of 16 |  |
| 1B | Todd Helton, 25 | 1.1 | Kirt Manwaring 0.0 | 4th of 16 | **strength** |
| 2B | Kurt Abbott, 30 | 0.0 | Terry Shumpert 0.0 | 16th of 16 | **weakness** |
| 3B | Vinny Castilla, 31 | 1.6 | Lenny Harris 0.0 | 5th of 16 |  |
| SS | Neifi Perez, 26 | 0.2 |  | 13th of 16 | **weakness** |
| LF | Dante Bichette, 35 | 0.2 | Angel Echevarria 0.1 | 13th of 16 | **weakness** |
| CF | Darryl Hamilton, 34 | 0.7 | Edgard Clemente 0.2 | 9th of 16 |  |
| RF | Larry Walker, 32 | 2.7 |  | 2nd of 16 | **strength** |
| SP1 | Darryl Kile, 30 | 1.0 |  | 10th of 16 |  |
| SP2 | Brian Bohanon, 30 | 0.8 |  | 8th of 16 |  |
| SP3 | Pedro Astacio, 30 | 0.5 |  | 9th of 16 |  |
| SP4 | Bobby Jones, 27 | 0.4 |  | 6th of 16 |  |
| SP5 | Mark Brownson, 24 | 0.2 |  | 11th of 16 |  |
| bullpen | Chuck McElroy 0.5, Dave Veres 0.4, Mike DeJean 0.4 ... (13 relievers) | 2.2 |  | 2nd of 16 | **strength** |

Units: lineup 7.7 (10th of 16); bench 1.1 (13th of 16); rotation 4.5 (6th of 16); bullpen 2.2 (2nd of 16); club 14.4 (7th of 16).

Strengths: the bullpen, first base, right field. Weaknesses: the bench, second base, shortstop, left field.

**Chart 14. Random pick**

St. Louis Cardinals, morning of 1 July 1980: NL, in season, 54% of the 1980 schedule left (projections are for the rest of it). 33 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Ted Simmons, 30 | 1.9 |  | 3rd of 12 | **strength** |
| 1B | Keith Hernandez, 26 | 2.5 |  | 1st of 12 | **strength** |
| 2B | Ken Oberkfell, 24 | 1.3 | Tom Herr 0.2 | 2nd of 12 | **strength** |
| 3B | Ken Reitz, 29 | 0.2 | Mike Ramsey 0.1 | 11th of 12 | **weakness** |
| SS | Garry Templeton, 24 | 2.0 | Mike Phillips 0.1 | 1st of 12 | **strength** |
| LF | Terry Kennedy, 24 | 0.2 | Dane Iorg 0.0 | 10th of 12 |  |
| CF | George Hendrick, 30 | 1.3 | Tony Scott 0.4 | 4th of 12 |  |
| RF | Bobby Bonds, 34 | 1.4 |  | 5th of 12 |  |
| SP1 | Pete Vuckovich, 27 | 1.1 |  | 11th of 12 | **weakness** |
| SP2 | Bob Forsch, 30 | 0.8 |  | 8th of 12 |  |
| SP3 | Bob Sykes, 25 | 0.2 |  | 12th of 12 | **weakness** |
| SP4 | Jim Kaat, 41 | 0.1 |  | 12th of 12 | **weakness** |
| SP5 | John Fulgham, 24 | 1.0 |  | 1st of 12 | **strength** |
| bullpen | Mark Littell 0.5, Don Hood 0.4, Roy Thomas 0.3 ... (8 relievers) | 1.9 |  | 3rd of 12 | **strength** |

Units: lineup 11.7 (3rd of 12); bench 1.0 (10th of 12); rotation 3.9 (9th of 12); bullpen 1.9 (3rd of 12); club 17.6 (5th of 12).

Strengths: the lineup as a whole, the bullpen, catcher, first base, second base, shortstop, no. 5 starter. Weaknesses: the bench, third base, no. 1 starter, no. 3 starter, no. 4 starter.

**Chart 15. Random pick**

Texas Rangers, morning of 15 December 1982: AL, before the 1983 season. 44 big leaguers in the organisation.

| slot | first string | projected wins | backup | league rank |  |
|---|---|---|---|---|---|
| C | Jim Sundberg, 32 | 3.0 | Bob Johnson 0.3 | 2nd of 14 | **strength** |
| 1B | Dave Hostetler, 27 | 0.3 | Pat Putnam 0.2 | 14th of 14 | **weakness** |
| 2B | Bill Stein, 36 | 0.3 | Mike Richardt 0.3 | 14th of 14 | **weakness** |
| 3B | Buddy Bell, 31 | 5.7 | Wayne Tolleson 0.0 | 1st of 14 | **strength** |
| SS | Bucky Dent, 31 | 0.9 | Mark Wagner 0.4 | 7th of 14 |  |
| LF | Billy Sample, 28 | 1.4 | Pete O'Brien 0.5 | 10th of 14 |  |
| CF | George Wright, 24 | 1.6 | Mickey Rivers 0.7 | 7th of 14 |  |
| RF | Larry Parrish, 29 | 0.1 | Terry Bogener 0.1 | 14th of 14 | **weakness** |
| DH | Lamar Johnson, 32 | 0.1 | Johnny Grubb 0.0 | 14th of 14 | **weakness** |
| SP1 | Charlie Hough, 35 | 1.4 |  | 14th of 14 | **weakness** |
| SP2 | Frank Tanana, 29 | 1.2 |  | 13th of 14 | **weakness** |
| SP3 | Jon Matlack, 33 | 1.0 |  | 11th of 14 | **weakness** |
| SP4 | Rick Honeycutt, 29 | 0.9 |  | 8th of 14 |  |
| SP5 | John Butcher, 26 | 0.7 |  | 6th of 14 |  |
| bullpen | Dave Schmidt 1.1, Danny Darwin 0.8, Tom Henke 0.4 ... (11 relievers) | 3.2 |  | 11th of 14 | **weakness** |

Units: lineup 16.2 (10th of 14); bench 2.6 (1st of 14); rotation 6.2 (12th of 14); bullpen 3.2 (11th of 14); club 25.6 (12th of 14).

Strengths: the bench, catcher, third base. Weaknesses: the rotation as a whole, the bullpen, the club overall, first base, second base, right field, designated hitter, no. 1 starter, no. 2 starter, no. 3 starter.

## 10. Ten trades, the old way and the new way

Seven famous trades and three random ones (seed 1969; two-club trades in which each club gets at least one big leaguer projected for a win or more the next season). For each club: where each man it gets would play and whom he pushes aside, who steps in for each man it gives up, and the change in the club's projected wins for three seasons, three ways. **Old way**: the players' own projections added up, the same for any club. **Through the depth chart**: the club rebuilt with and without the move. **Blend**: the fitted mix (hitters through the chart, fading over the later seasons; pitchers the old way; section 6). These are projected wins only. Salary, years of control, the standings and minor leaguers belong to the grade, not to this layer, so none of these numbers is a verdict on a trade.

**Trade 1. 10 December 1971: the Nolan Ryan / Jim Fregosi trade**

*California Angels* (that morning: strengths second base, shortstop, no. 5 starter; weaknesses catcher, left field, right field)

- Gets Nolan Ryan (SP, 25), projected 0.9 / 0.9 / 0.9: lands at **SP5**, which pushes Alan Foster (0.8) down to spare starter 6.
- Gets Don Rose (RP, 25), projected 0.1 / 0.1 / 0.1: lands at **RP6**, which pushes Harvey Shank (0.1) down to spare reliever 8.
- Gets Leroy Stanton (RF, 26), projected 0.2 / 0.2 / 0.2: lands at **RF third string**, ahead of Frank Baker (0.0), who goes to LF third string.
- Gets Frank Estrada (C, 24), projected 0.3 / 0.5 / 0.5: lands at **C**, ahead of Jeff Torborg (0.0), who goes to C backup.
- Gives Jim Fregosi (SS, 30), projected 2.6 / 2.3 / 1.9: held **SS**; next man up Leo Cardenas (2.2), from SS backup.
- League ranks, before to after: the lineup as a whole 8th to 10th of 12 (weakness); the bench 2nd to 7th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | -1.01 | -1.17 | -0.86 | +0.15 |
| 1973 | -0.51 | -0.73 | -0.43 | +0.08 |
| 1974 | -0.19 | -0.40 | -0.14 | +0.05 |
| three seasons | -1.71 | -2.30 | -1.43 | +0.28 |

*New York Mets* (that morning: strengths the rotation as a whole, shortstop, left field, centre field, no. 1 starter, no. 4 starter, no. 5 starter; weaknesses first base, third base)

- Gets Jim Fregosi (SS, 30), projected 2.6 / 2.3 / 1.9: lands at **3B**, ahead of Wayne Garrett (1.1), who goes to 3B backup.
- Gives Nolan Ryan (SP, 25), projected 0.9 / 0.9 / 0.9: held **SP5**; next man up Jim McAndrew (0.6), from spare starter 6.
- Gives Don Rose (RP, 25), projected 0.1 / 0.1 / 0.1: held **RP6**; next man up Jerry Robertson (0.0), from spare reliever 8.
- Gives Leroy Stanton (RF, 26), projected 0.2 / 0.2 / 0.2: was at **the end of the bench**.
- Gives Frank Estrada (C, 24), projected 0.3 / 0.5 / 0.5: was at **the end of the bench**.
- League ranks, before to after: third base 10th to 6th of 12 (no longer a weakness); no. 5 starter 3rd to 7th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | +1.01 | +1.35 | +1.08 | +0.07 |
| 1973 | +0.51 | +0.92 | +0.61 | +0.10 |
| 1974 | +0.19 | +0.60 | +0.28 | +0.09 |
| three seasons | +1.71 | +2.87 | +1.97 | +0.25 |

**Trade 2. 29 November 1971: the Joe Morgan / Lee May trade**

*Cincinnati Reds* (that morning: strengths the club overall, catcher, third base; weaknesses second base, no. 2 starter)

- Gets Joe Morgan (2B, 28), projected 3.5 / 3.1 / 2.8: lands at **2B**, in place of Tommy Helms (0.4), who leaves in the same move.
- Gets Denis Menke (1B, 31), projected 1.1 / 0.9 / 0.7: lands at **1B**, in place of Lee May (2.8), who leaves in the same move.
- Gets Jack Billingham (SP, 29), projected 1.0 / 0.8 / 0.7: lands at **SP4**, which pushes Jim Merritt (0.6) down to spare starter 6.
- Gets Cesar Geronimo (LF, 24), projected 0.1 / 0.2 / 0.3: lands at **LF third string**, an empty place.
- Gives Lee May (1B, 29), projected 2.8 / 2.5 / 2.2: held **1B**; his place goes to Denis Menke (1.1), who arrives in the same move.
- Gives Tommy Helms (2B, 31), projected 0.4 / 0.3 / 0.2: held **2B**; his place goes to Joe Morgan (3.5), who arrives in the same move.
- Gives Jimmy Stewart (LF, 33), projected 0.1 / 0.1 / 0.0: held **2B backup**.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Ed Armbrister)
- League ranks, before to after: first base 4th to 9th of 12; second base 10th to 1st of 12 (strength); no. 5 starter 7th to 5th of 12; the lineup as a whole 4th to 2nd of 12 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | +2.34 | +2.21 | +2.32 | -0.02 |
| 1973 | +2.24 | +2.06 | +2.19 | -0.05 |
| 1974 | +2.06 | +1.91 | +2.03 | -0.03 |
| three seasons | +6.64 | +6.18 | +6.54 | -0.10 |

*Houston Astros* (that morning: strengths second base, no. 2 starter, no. 3 starter; weaknesses catcher, first base)

- Gets Lee May (1B, 29), projected 2.8 / 2.5 / 2.2: lands at **1B**, in place of Denis Menke (1.1), who leaves in the same move.
- Gets Tommy Helms (2B, 31), projected 0.4 / 0.3 / 0.2: lands at **2B**, in place of Joe Morgan (3.5), who leaves in the same move.
- Gets Jimmy Stewart (LF, 33), projected 0.1 / 0.1 / 0.0: lands at **3B backup**, an empty place.
- Gives Joe Morgan (2B, 28), projected 3.5 / 3.1 / 2.8: held **2B**; his place goes to Tommy Helms (0.4), who arrives in the same move.
- Gives Denis Menke (1B, 31), projected 1.1 / 0.9 / 0.7: held **1B**; his place goes to Lee May (2.8), who arrives in the same move.
- Gives Jack Billingham (SP, 29), projected 1.0 / 0.8 / 0.7: held **SP4**; next man up J. R. Richard (0.4), from spare starter 6.
- Gives Cesar Geronimo (LF, 24), projected 0.1 / 0.2 / 0.3: held **LF third string**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Ed Armbrister)
- League ranks, before to after: first base 10th to 5th of 12 (no longer a weakness); second base 1st to 10th of 12 (weakness); no. 4 starter 7th to 12th of 12 (weakness); the lineup as a whole 6th to 8th of 12; the club overall 6th to 8th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1972 | -2.34 | -2.18 | -2.32 | +0.02 |
| 1973 | -2.24 | -2.12 | -2.24 | -0.01 |
| 1974 | -2.06 | -1.97 | -2.07 | -0.01 |
| three seasons | -6.64 | -6.27 | -6.63 | +0.01 |

**Trade 3. 15 June 1977: the Tom Seaver / Pat Zachry trade**

*Cincinnati Reds* (that morning (in season: every flag is soft): strengths the lineup as a whole, the club overall, catcher, second base, shortstop, left field, centre field, right field; weaknesses the rotation as a whole, no. 1 starter, no. 5 starter)

- Gets Tom Seaver (SP, 32), projected 2.5 / 3.4 / 2.9: lands at **SP1**, in place of Pat Zachry (1.0), who leaves in the same move.
- Gives Pat Zachry (SP, 25), projected 1.0 / 1.6 / 1.5: held **SP3**; his place goes to Tom Seaver (2.5), who arrives in the same move.
- Gives Doug Flynn (2B, 26), projected 0.4 / 0.7 / 0.7: held **2B backup**.
- Not valued by this layer (no big-league record on the day): also gives 2 minor leaguers (Steve Henderson, Dan Norman)
- League ranks, before to after: no. 1 starter 12th to 3rd of 12 (strength); the rotation as a whole 11th to 8th of 12 (no longer a weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1977 (rest of) | +1.08 | +1.13 | +1.10 | +0.02 |
| 1978 | +1.10 | +1.18 | +1.12 | +0.02 |
| 1979 | +0.73 | +0.81 | +0.75 | +0.02 |
| three seasons | +2.91 | +3.12 | +2.96 | +0.06 |

*New York Mets* (that morning (in season: every flag is soft): strengths the rotation as a whole, first base, no. 1 starter, no. 2 starter, no. 3 starter; weaknesses right field, no. 4 starter, no. 5 starter)

- Gets Pat Zachry (SP, 25), projected 1.0 / 1.6 / 1.5: lands at **SP3**, in place of Tom Seaver (2.5), who leaves in the same move.
- Gets Doug Flynn (2B, 26), projected 0.4 / 0.7 / 0.7: lands at **2B**, ahead of Felix Millan (0.7), who goes to 2B backup.
- Gives Tom Seaver (SP, 32), projected 2.5 / 3.4 / 2.9: held **SP1**; his place goes to Pat Zachry (1.0), who arrives in the same move.
- Not valued by this layer (no big-league record on the day): also gets 2 minor leaguers (Steve Henderson, Dan Norman)
- League ranks, before to after: second base 6th to 8th of 12; no. 3 starter 1st to 6th of 12 (no longer a strength); the rotation as a whole 2nd to 4th of 12 (no longer a strength); the club overall 6th to 8th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1977 (rest of) | -1.08 | -1.14 | -1.11 | -0.03 |
| 1978 | -1.10 | -1.16 | -1.12 | -0.02 |
| 1979 | -0.73 | -0.80 | -0.75 | -0.02 |
| three seasons | -2.91 | -3.10 | -2.98 | -0.07 |

**Trade 4. 15 June 1983: the Keith Hernandez / Neil Allen trade**

*New York Mets* (that morning (in season: every flag is soft): strengths no. 5 starter; weaknesses the lineup as a whole, the club overall, catcher, first base, second base, third base, no. 1 starter)

- Gets Keith Hernandez (1B, 29), projected 2.4 / 3.4 / 3.0: lands at **1B**, ahead of Dave Kingman (0.2), who goes to 1B backup.
- Gives Neil Allen (SP, 25), projected 0.7 / 1.1 / 1.0: held **SP3**; next man up Scott Holman (0.4), from spare starter 6.
- Gives Rick Ownbey (SP, 25), projected 0.4 / 0.6 / 0.6: held **spare starter 7**.
- League ranks, before to after: first base 10th to 2nd of 12 (strength); no. 4 starter 4th to 10th of 12 (weakness); the lineup as a whole 12th to 10th of 12.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1983 (rest of) | +1.29 | +1.65 | +1.26 | -0.03 |
| 1984 | +1.65 | +2.24 | +1.62 | -0.03 |
| 1985 | +1.39 | +1.95 | +1.37 | -0.02 |
| three seasons | +4.34 | +5.84 | +4.25 | -0.08 |

*St. Louis Cardinals* (that morning (in season: every flag is soft): strengths the lineup as a whole, the club overall, first base, second base, shortstop, left field; weaknesses none)

- Gets Neil Allen (SP, 25), projected 0.7 / 1.1 / 1.0: lands at **SP3**, which pushes John Martin (0.4) down to spare starter 7.
- Gets Rick Ownbey (SP, 25), projected 0.4 / 0.6 / 0.6: lands at **spare starter 6**, an empty place.
- Gives Keith Hernandez (1B, 29), projected 2.4 / 3.4 / 3.0: held **1B**; next man up Dane Iorg (0.2), from LF backup.
- League ranks, before to after: first base 1st to 9th of 12 (no longer a strength); no. 5 starter 4th to 2nd of 12 (strength); the lineup as a whole 2nd to 5th of 12 (no longer a strength); the bench 10th to 12th of 12; the rotation as a whole 9th to 5th of 12; the club overall 3rd to 5th of 12 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1983 (rest of) | -1.29 | -1.60 | -1.28 | +0.01 |
| 1984 | -1.65 | -2.06 | -1.62 | +0.03 |
| 1985 | -1.39 | -1.75 | -1.36 | +0.03 |
| three seasons | -4.34 | -5.41 | -4.27 | +0.07 |

**Trade 5. 5 December 1990: the Roberto Alomar / Fred McGriff trade**

*San Diego Padres* (that morning: strengths the rotation as a whole, catcher, second base, third base, no. 1 starter, no. 2 starter, no. 3 starter; weaknesses shortstop, centre field, no. 5 starter)

- Gets Fred McGriff (1B, 27), projected 4.9 / 4.6 / 4.1: lands at **1B**, ahead of Jack Clark (2.1), who goes to 1B backup.
- Gets Tony Fernandez (SS, 29), projected 3.2 / 2.9 / 2.5: lands at **SS**, ahead of Garry Templeton (0.2), who goes to 2B.
- Gives Joe Carter (CF, 31), projected 0.3 / 0.2 / 0.1: held **CF backup**; next man up Shawn Abner (0.0), from RF backup.
- Gives Roberto Alomar (2B, 23), projected 4.1 / 4.6 / 4.8: held **2B**; next man up Garry Templeton (0.2), from SS.
- League ranks, before to after: first base 6th to 1st of 12 (strength); second base 2nd to 12th of 12 (weakness); shortstop 11th to 3rd of 12 (strength); the lineup as a whole 7th to 2nd of 12 (strength); the bench 11th to 3rd of 12 (strength); the club overall 5th to 2nd of 12 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1991 | +3.76 | +3.53 | +3.60 | -0.16 |
| 1992 | +2.60 | +2.45 | +2.52 | -0.09 |
| 1993 | +1.72 | +1.61 | +1.67 | -0.05 |
| three seasons | +8.08 | +7.59 | +7.78 | -0.29 |

*Toronto Blue Jays* (that morning: strengths the lineup as a whole, the club overall, first base, third base, shortstop; weaknesses second base, left field, right field, no. 5 starter)

- Gets Joe Carter (CF, 31), projected 0.3 / 0.2 / 0.1: lands at **CF backup**, ahead of Mookie Wilson (1.0), who goes to 1B.
- Gets Roberto Alomar (2B, 23), projected 4.1 / 4.6 / 4.8: lands at **2B**, ahead of Manuel Lee (1.2), who goes to SS.
- Gives Fred McGriff (1B, 27), projected 4.9 / 4.6 / 4.1: held **1B**; next man up Mookie Wilson (1.0), from CF backup.
- Gives Tony Fernandez (SS, 29), projected 3.2 / 2.9 / 2.5: held **SS**; next man up Manuel Lee (1.2), from 2B.
- League ranks, before to after: first base 1st to 12th of 14 (weakness); second base 11th to 1st of 14 (strength); shortstop 3rd to 9th of 14 (no longer a strength); the lineup as a whole 2nd to 5th of 14 (no longer a strength); the club overall 2nd to 5th of 14 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1991 | -3.76 | -3.71 | -3.73 | +0.03 |
| 1992 | -2.60 | -2.58 | -2.59 | +0.01 |
| 1993 | -1.72 | -1.67 | -1.70 | +0.02 |
| three seasons | -8.08 | -7.97 | -8.01 | +0.06 |

**Trade 6. 31 July 1997: the Mark McGwire / T. J. Mathews trade**

*Oakland Athletics* (that morning (in season: every flag is soft): strengths first base, no. 5 starter; weaknesses the lineup as a whole, the rotation as a whole, the club overall, catcher, second base, centre field, right field, no. 1 starter, no. 2 starter, no. 3 starter)

- Gets Eric Ludwick (RP, 25), projected 0.0 / 0.1 / 0.1: lands at **spare reliever 14**, an empty place.
- Gets T. J. Mathews (RP, 27), projected 0.3 / 0.6 / 0.6: lands at **RP3**, which pushes Jay Witasick (0.1) down to spare reliever 8.
- Gives Mark McGwire (1B, 33), projected 1.6 / 3.6 / 2.7: held **1B**; next man up Dave Magadan (0.1), from 3B backup.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Blake Stein)
- League ranks, before to after: first base 3rd to 14th of 14 (weakness); bullpen 4th to 2nd of 14; the lineup as a whole 11th to 14th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1997 (rest of) | -1.28 | -1.32 | -1.27 | +0.01 |
| 1998 | -2.84 | -2.98 | -2.83 | +0.01 |
| 1999 | -2.07 | -2.21 | -2.06 | +0.00 |
| three seasons | -6.18 | -6.51 | -6.17 | +0.01 |

*St. Louis Cardinals* (that morning (in season: every flag is soft): strengths third base, shortstop, left field, centre field, no. 3 starter; weaknesses first base, second base, right field)

- Gets Mark McGwire (1B, 33), projected 1.6 / 3.6 / 2.7: lands at **1B**, ahead of Dmitri Young (0.1), who goes to 1B backup.
- Gives Eric Ludwick (RP, 25), projected 0.0 / 0.1 / 0.1: held **RP7**; next man up Brian Maxcy (0.0), from spare reliever 9.
- Gives T. J. Mathews (RP, 27), projected 0.3 / 0.6 / 0.6: held **RP1**; next man up John Frascatore (0.0), from spare reliever 8.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Blake Stein)
- League ranks, before to after: first base 12th to 2nd of 14 (strength); bullpen 11th to 14th of 14; the lineup as a whole 8th to 2nd of 14 (strength); the club overall 10th to 6th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1997 (rest of) | +1.28 | +1.30 | +1.27 | -0.00 |
| 1998 | +2.84 | +2.80 | +2.81 | -0.03 |
| 1999 | +2.07 | +2.02 | +2.04 | -0.02 |
| three seasons | +6.18 | +6.12 | +6.12 | -0.06 |

**Trade 7. 28 November 2014: the Josh Donaldson / Brett Lawrie trade**

*Oakland Athletics* (that morning: strengths the lineup as a whole, the club overall, catcher, third base, right field; weaknesses second base, shortstop, no. 5 starter)

- Gets Brett Lawrie (3B, 25), projected 2.7 / 2.8 / 2.7: lands at **3B**, in place of Josh Donaldson (4.8), who leaves in the same move.
- Gets Sean Nolin (SP, 25), projected 0.2 / 0.2 / 0.2: lands at **SP5**, which pushes Brad Mills (0.2) down to spare starter 6.
- Gets Kendall Graveman (RP, 24), projected 0.2 / 0.2 / 0.2: lands at **RP7**, which pushes Evan Scribner (0.2) down to spare reliever 8.
- Gives Josh Donaldson (3B, 29), projected 4.8 / 4.3 / 3.8: held **3B**; his place goes to Brett Lawrie (2.7), who arrives in the same move.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (Franklin Barreto)
- League ranks, before to after: third base 1st to 5th of 15 (no longer a strength); bullpen 8th to 6th of 15; the lineup as a whole 3rd to 8th of 15 (no longer a strength); the club overall 3rd to 9th of 15 (no longer a strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2015 | -1.73 | -2.11 | -1.73 | +0.00 |
| 2016 | -1.11 | -1.46 | -1.11 | -0.00 |
| 2017 | -0.74 | -1.04 | -0.74 | +0.00 |
| three seasons | -3.58 | -4.61 | -3.58 | +0.00 |

*Toronto Blue Jays* (that morning: strengths catcher, first base, shortstop, right field, no. 4 starter; weaknesses second base, left field, centre field)

- Gets Josh Donaldson (3B, 29), projected 4.8 / 4.3 / 3.8: lands at **3B**, in place of Brett Lawrie (2.7), who leaves in the same move.
- Gives Brett Lawrie (3B, 25), projected 2.7 / 2.8 / 2.7: held **3B**; his place goes to Josh Donaldson (4.8), who arrives in the same move.
- Gives Sean Nolin (SP, 25), projected 0.2 / 0.2 / 0.2: held **spare starter 9**.
- Gives Kendall Graveman (RP, 24), projected 0.2 / 0.2 / 0.2: held **spare reliever 9**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (Franklin Barreto)
- League ranks, before to after: third base 6th to 2nd of 15 (strength); the lineup as a whole 5th to 3rd of 15 (strength); the club overall 9th to 2nd of 15 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2015 | +1.73 | +1.93 | +1.73 | +0.00 |
| 2016 | +1.11 | +1.31 | +1.11 | -0.00 |
| 2017 | +0.74 | +0.92 | +0.74 | -0.00 |
| three seasons | +3.58 | +4.16 | +3.58 | -0.00 |

**Trade 8. 13 December 1999: random pick (Colorado Rockies and Tampa Bay Devil Rays)**

*Colorado Rockies* (that morning: strengths right field, no. 5 starter; weaknesses the lineup as a whole, catcher, second base, shortstop, centre field)

- Gets Rolando Arrojo (SP, 34), projected 1.8 / 1.5 / 1.2: lands at **SP3**, which pushes Bobby Jones (0.8) down to spare starter 6.
- Gets Aaron Ledesma (SS, 29), projected 0.7 / 0.6 / 0.5: lands at **3B**, in place of Vinny Castilla (1.7), who leaves in the same move.
- Gives Vinny Castilla (3B, 32), projected 1.7 / 1.4 / 1.0: held **3B**; his place goes to Aaron Ledesma (0.7), who arrives in the same move.
- League ranks, before to after: third base 8th to 13th of 16 (weakness); shortstop 16th to 16th of 16 (no longer a weakness); no. 3 starter 7th to 3rd of 16 (strength); no. 4 starter 7th to 3rd of 16 (strength); the lineup as a whole 13th to 15th of 16; the rotation as a whole 7th to 3rd of 16 (strength).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2000 | +0.79 | +0.43 | +0.79 | +0.00 |
| 2001 | +0.74 | +0.43 | +0.74 | +0.00 |
| 2002 | +0.70 | +0.43 | +0.70 | -0.00 |
| three seasons | +2.23 | +1.29 | +2.23 | +0.00 |

*Tampa Bay Devil Rays* (that morning: strengths none; weaknesses the lineup as a whole, the club overall, catcher, third base, shortstop, left field, centre field, right field, no. 1 starter)

- Gets Vinny Castilla (3B, 32), projected 1.7 / 1.4 / 1.0: lands at **3B**, ahead of Bob Smith (0.4), who goes to 3B backup.
- Gives Rolando Arrojo (SP, 34), projected 1.8 / 1.5 / 1.2: held **SP1**; next man up Bryan Rekar (0.4), from spare starter 6.
- Gives Aaron Ledesma (SS, 29), projected 0.7 / 0.6 / 0.5: held **SS backup**; next man up David Lamb (0.1), from DH backup.
- League ranks, before to after: third base 11th to 5th of 14 (no longer a weakness); no. 2 starter 9th to 13th of 14 (weakness); no. 3 starter 5th to 13th of 14 (weakness); no. 4 starter 8th to 12th of 14 (weakness); the rotation as a whole 8th to 13th of 14 (weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 2000 | -0.79 | -0.45 | -0.76 | +0.03 |
| 2001 | -0.74 | -0.45 | -0.73 | +0.01 |
| 2002 | -0.70 | -0.46 | -0.70 | +0.01 |
| three seasons | -2.23 | -1.36 | -2.19 | +0.04 |

**Trade 9. 31 August 1992: random pick (Oakland Athletics and Texas Rangers)**

*Oakland Athletics* (that morning (in season: every flag is soft): strengths the lineup as a whole, left field, right field; weaknesses centre field, no. 3 starter, no. 4 starter, no. 5 starter)

- Gets Ruben Sierra (RF, 26), projected 0.5 / 3.0 / 2.8: lands at **RF**, in place of Jose Canseco (0.6), who leaves in the same move.
- Gets Jeff Russell (RP, 30), projected 0.2 / 0.8 / 0.7: lands at **RP1**, which pushes Reggie Harris (0.0) down to spare reliever 8.
- Gets Bobby Witt (SP, 28), projected 0.2 / 0.7 / 0.6: lands at **SP3**, which pushes Kelly Downs (0.0) down to spare starter 6.
- Gives Jose Canseco (RF, 27), projected 0.6 / 3.1 / 2.8: held **RF**; his place goes to Ruben Sierra (0.5), who arrives in the same move.
- League ranks, before to after: no. 3 starter 12th to 10th of 14 (no longer a weakness); no. 4 starter 12th to 8th of 14 (no longer a weakness); no. 5 starter 14th to 8th of 14 (no longer a weakness); bullpen 8th to 4th of 14 (strength); the lineup as a whole 4th to 5th of 14 (no longer a strength); the club overall 8th to 6th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1992 (rest of) | +0.25 | +0.16 | +0.25 | +0.00 |
| 1993 | +1.37 | +0.92 | +1.37 | +0.00 |
| 1994 | +1.25 | +0.86 | +1.25 | -0.00 |
| three seasons | +2.87 | +1.94 | +2.87 | +0.00 |

*Texas Rangers* (that morning (in season: every flag is soft): strengths first base, right field, no. 3 starter; weaknesses third base)

- Gets Jose Canseco (RF, 27), projected 0.6 / 3.1 / 2.8: lands at **RF**, in place of Ruben Sierra (0.5), who leaves in the same move.
- Gives Ruben Sierra (RF, 26), projected 0.5 / 3.0 / 2.8: held **RF**; his place goes to Jose Canseco (0.6), who arrives in the same move.
- Gives Jeff Russell (RP, 30), projected 0.2 / 0.8 / 0.7: held **RP1**; next man up Barry Manuel (0.1), from spare reliever 8.
- Gives Bobby Witt (SP, 28), projected 0.2 / 0.7 / 0.6: held **SP4**; next man up Scott Chiamparino (0.1), from spare starter 6.
- League ranks, before to after: no. 4 starter 7th to 9th of 14; bullpen 5th to 9th of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1992 (rest of) | -0.25 | -0.20 | -0.25 | +0.00 |
| 1993 | -1.37 | -1.07 | -1.37 | +0.00 |
| 1994 | -1.25 | -0.97 | -1.25 | +0.00 |
| three seasons | -2.87 | -2.24 | -2.87 | +0.00 |

**Trade 10. 12 December 1980: random pick (Milwaukee Brewers and St. Louis Cardinals)**

*Milwaukee Brewers* (that morning: strengths the lineup as a whole, the club overall, first base, second base, shortstop, left field, right field, no. 2 starter, no. 3 starter; weaknesses no. 4 starter, no. 5 starter)

- Gets Pete Vuckovich (SP, 28), projected 1.9 / 1.7 / 1.4: lands at **SP3**, in place of Lary Sorensen (2.3), who leaves in the same move.
- Gets Rollie Fingers (RP, 34), projected 0.6 / 0.5 / 0.4: lands at **RP1**, which pushes Dwight Bernard (0.1) down to spare reliever 8.
- Gets Ted Simmons (C, 31), projected 3.8 / 3.2 / 2.6: lands at **C**, ahead of Charlie Moore (1.3), who goes to C backup.
- Gives Sixto Lezcano (RF, 27), projected 2.7 / 2.5 / 2.3: held **RF**; next man up John Poff (0.0), from RF backup.
- Gives Lary Sorensen (SP, 25), projected 2.3 / 2.2 / 2.1: held **SP3**; his place goes to Pete Vuckovich (1.9), who arrives in the same move.
- Gives Dave LaPoint (SP, 21), projected 0.3 / 0.3 / 0.4: held **spare starter 7**.
- Not valued by this layer (no big-league record on the day): also gives 1 minor leaguer (David Green)
- League ranks, before to after: catcher 9th to 1st of 14 (strength); right field 3rd to 14th of 14 (weakness); no. 3 starter 1st to 4th of 14; the bench 4th to 1st of 14.

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1981 | +1.02 | +0.91 | +0.91 | -0.11 |
| 1982 | +0.25 | +0.18 | +0.17 | -0.08 |
| 1983 | -0.28 | -0.31 | -0.33 | -0.06 |
| three seasons | +1.00 | +0.78 | +0.75 | -0.25 |

*St. Louis Cardinals* (that morning: strengths the lineup as a whole, the club overall, catcher, first base, shortstop; weaknesses left field, centre field, no. 1 starter)

- Gets Sixto Lezcano (RF, 27), projected 2.7 / 2.5 / 2.3: lands at **RF**, ahead of George Hendrick (2.4), who goes to CF.
- Gets Lary Sorensen (SP, 25), projected 2.3 / 2.2 / 2.1: lands at **SP1**, in place of Pete Vuckovich (1.9), who leaves in the same move.
- Gets Dave LaPoint (SP, 21), projected 0.3 / 0.3 / 0.4: lands at **spare starter 8**, an empty place.
- Gives Pete Vuckovich (SP, 28), projected 1.9 / 1.7 / 1.4: held **SP1**; his place goes to Lary Sorensen (2.3), who arrives in the same move.
- Gives Rollie Fingers (RP, 34), projected 0.6 / 0.5 / 0.4: held **RP3**; next man up Donnie Moore (0.2), from spare reliever 8.
- Gives Ted Simmons (C, 31), projected 3.8 / 3.2 / 2.6: held **C**; next man up Gene Tenace (3.5), from 1B backup.
- Not valued by this layer (no big-league record on the day): also gets 1 minor leaguer (David Green)
- League ranks, before to after: centre field 10th to 5th of 12 (no longer a weakness); no. 1 starter 10th to 5th of 12 (no longer a weakness); bullpen 7th to 10th of 12 (weakness).

| season | old way (own projections) | through the depth chart | blend (the number to use) | roster fit (blend minus old) |
|---|---|---|---|---|
| 1981 | -1.02 | -0.66 | -0.77 | +0.26 |
| 1982 | -0.25 | +0.01 | -0.08 | +0.17 |
| 1983 | +0.28 | +0.48 | +0.40 | +0.12 |
| three seasons | -1.00 | -0.17 | -0.46 | +0.54 |

## 11. Using the layer (for the stage that wires it into the grade and the cards)

```
roster.season_point(date: pd.Timestamp) -> Cal
    Cal(season, in_season, frac_left, last_season, played, to_come, scale, opened): the calendar from games
    already played (it does not know a strike before it happens)
roster.members(team: str, date: pd.Timestamp) -> list
    the organisation's big leaguers that morning: Member(pid, name, how, since, last_played)
roster.where(pid: str, date: pd.Timestamp) -> str | None
roster.chart(team: str, date: pd.Timestamp, consts: dict | None = None) -> DepthChart
    .slots[slot] / .units[unit] -> Standing(value, rank, of, flag, held, soft)
        flag: 'strength', 'weakness' or ''; held: why a flag is withheld; soft: show it quietly
        (every flag of an in-season chart, and bullpen / bench / DH at any time)
    .strengths, .weaknesses          lists of slot and unit names (withheld flags left out)
    .solid_strengths, .solid_weaknesses   the same without soft flags (empty in season)
    .held                            {slot: reason a flag was withheld}
    .men(slot, h=0) -> [(Entry, credited projection)]  first string first;  .card / .cards[h]
    .debutants                       [{pid, name, flag: 'debuted this season', how, since, starts, printable: False}]
    .in_season, .frac_left, .games_played, .window (games of lineups read; 0 = not read)
    Entry: pid, name, kind (H/SP/RP), pos, age, proj, elig, reach, recent (dated starts), idle, rookie,
           absent, real (real playing time last season), acquired, printable, printable_why
roster.league(team_or_league: str, date: pd.Timestamp, consts: dict | None = None) -> dict
    every club of the league that morning: {club code: DepthChart}; a club with too few men is not ranked
roster.marginal(team: str, date: pd.Timestamp, add=(), remove=(), consts: dict | None = None, earlier_add=(), earlier_remove=(), also=()) -> Marginal
    add / remove: Lahman ids, moves.Asset objects, roster.Piece objects or dicts of Piece fields
    IN SEASON a man in a move needs both clubs (a bare id raises ValueError); a what-if says moving=False
    also: the club's other moves of the same day that came first: rows of same_day() or ('in' | 'out', player)
    .old[h]    the players' own projections added up (h = 0, 1, 2: this season, next, the one after)
    .chart[h]  the change through the depth chart        .blend[h]  the fitted mix: the number to use
    .fit[h]    blend - old: what this club's roster adds or takes away
    .units     {unit: {old, chart, blend, fit, moved, between, seasons: [{season, old, chart, blend, share}]}}
               QUOTE THIS in a write-up, never total_old / total_chart / total_blend side by side
    .by_unit[h], .old_by_unit[h], .blend_by_unit[h], .share[h], .fade[h]   by lineup / rotation / bullpen
    .in_season_share   what the shares were multiplied by (the constant in season, 1.0 otherwise)
    .added[i]   {pid, name, pos, age, proj, slot, string, regular, displaces, displaced_to, printable}
    .removed[i] {pid, name, pos, age, proj, slot, string, regular, next_up, next_up_from, idle, printable}
                displaces / next_up: {pid, name, pos, age, proj, recent, idle, rookie, printable, printable_why}
                PRINT A NAME ONLY IF printable IS TRUE
    .skipped    players it could not place (no big-league record and no projection given)
    .before, .after   the club without and with the move, each ranked against the rest of the league
roster.mover_projection(pid: str, date: pd.Timestamp, from_team: str | None, to_team: str | None, consts: dict | None = None) -> list | None
    the projection of a man changing clubs, on this layer's calendar (None if he cannot be read)
roster.same_day(team: str, date: pd.Timestamp) -> list
    the club's moves dated that very day: [{pid, name, type, how, from_team, to_team, time, tid, way}]
roster.share_at(rc: dict, h: int, in_season: bool = False) -> dict    roster.fade_at(rc: dict, h: int) -> dict
roster.Piece(pid=None, from_team=None, to_team=None, proj=None, kind=None, pos=None, name=None, control=5, moving=None)
```

A minor leaguer or any man with a value from elsewhere: `Piece(pid=None, name=..., proj=[w0, w1, w2], kind='H', pos='SS')`. A what-if about a man who did not really move that day, or a free agent signed in season: `Piece(pid=..., moving=False)`. Years of control: `Piece(..., control=n)` zeroes his seasons from the n-th on.

