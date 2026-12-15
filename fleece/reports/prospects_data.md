# Minor leaguers: the data layer

*Written by `python -m pipeline.prospects`. Every number below is computed by that run from the files in `data/raw`; nothing is typed in by hand. The layer itself is `pipeline/prospects.py`.*

The owner's rule: **"Minor leaguers cannot be unknowns."** This report says how far the data can honour that, where it cannot, and whether a record gives away how a career turned out.

## The short version

- The game can ask about **4,094 minor leaguers**: 3,447 in trades and 647 Rule 5 picks. **4,075 are identified (99.5%)**; 19 stay unknown, each with a stated reason. 163 of the identified rest on a name alone and are marked unconfirmed.
- The method that puts a name to a player was tested on the 2,345 players whose identity is certain (the file gives their id): pretending it had only their names, it named 1,961 of them through the clubs they played for or the club that drafted them, and was **right 1,959 times out of 1,961 (99.90%)**.
- **From 1 November 1990 on (the "stats era", 3,002 minor leaguers)** a record has real minor-league seasons: 98.5% have at least one completed season line, 99.7% an age (shown in whole years), 99.6% a draft finding, and 99.1% are called a pitcher or a hitter from their own playing record. **99.4% have a full record**; that counts the 11 men who had not played a professional game on the day, whose record says exactly that in one fixed wording.
- **This season to date** (for a move made during a season). From the 2005 season on the source dates every game, so the line is his games dated before the decision day for the clubs of the organisation he is leaving: 823 of the 823 such records have it (66 of them empty: no game of his for those clubs is dated before the day; 18 say he also has games before the day for another club, which are not on the line). Before 2005 the source has only season totals, and a total cannot be cut at a date, so **the 550 in-season records of 1991-2004 show completed seasons only**, every one of them alike. Section 4 has the alternative and what it risks (the owner's call).
- **A hitter's position** is shown only from games by position played before the date, which the source has from 2005: 99.1% of the hitters at dates where that is possible. At earlier dates no hitter has a position, whoever he is. MLB's whole-career position label is no longer used for it (section 5).
- **Before that (the "pedigree era", 1,092 minor leaguers)** the source holds no usable seasons, so a record is age, handedness, pitcher or hitter and draft pedigree. Only **68.5%** have all of those.
- **Outcome-blindness.** In the stats era a full record goes to 99.6% of the players who later reached the majors and 99.1% of those who never did: a gap of 0.5 points. In the pedigree era it is 100.0% against 28.0%: a gap of **72.0 points**. Before the stats era a thin card would tell the player the man never made it. Section 5 has every number and what to do about it.
- The two ways of building a record (by club for traded players, by league for every minor leaguer) **agree on everything compared in 1,617 of 1,619 cases (99.88%)**.
- Not park-adjusted. Every index compares a player with his own league in his own season (a to-date line: with that league's last completed season), never with his home park.

### What the independent review changed

An independent reviewer rebuilt the records from the raw files and downloaded the dated games for itself. What it found, and what this build does about each:

1. **Games from after the decision could reach a card.** The first design showed, for a move during a season, the man's season total with the clubs of the organisation he was leaving, reasoning that such a total must have been compiled before he left. It is not always so: the transaction file's date is sometimes weeks before the man actually changed clubs. Measured in this run against the dated games: of the 801 in-season records from 2005 on, that total held a game played AFTER the day for 2 (Danny Christensen (2007-07-13); Sean Danielson (2007-07-31)), a game played ON the day for 33, and it left out games already played for another organisation's clubs for 18. **Now:** from 2005 the line is built from dated games and holds exactly his games before the day for the clubs of the organisation he is leaving; before 2005, where no game is dated, no this-season line is shown at all. The trade-back guard of the first design is gone with it: no record reads a row of the transaction file dated after the day.
2. **The position label gave the outcome away even when shown only as catcher / infielder / outfielder.** The label is one position for a whole career, and how well it fits the position a man was playing at the time differs between those who reached the majors and those who never did. **Now:** a hitter's position comes only from games played before the date. Section 5 has the measurement.
3. **Smaller things, now on the record instead of hidden in it:** `age_conflict` (the two sources of a birth date disagree: 30 stats-era records, 11 by more than half a year); `Identity.direction_suspect` (he played for the club he is said to leave only in the season after the move, so the file may have the move the wrong way round, or it did not stick: 10 in all, 10 in the stats era; the pool stage should drop them); ages in whole years, with a 1 January birth date read as a birth year; "has not played yet" as a record of its own kind; a legend in every printed record saying which way each index points; `season_share` (how much of the season had gone by, so a part-season line is not read as a short season); and the numbers handed to the rating no longer include a pitcher's batting line or any flag that describes the source and not the player. Section 9 is written for whoever builds the rating.

## 1. What a record holds

`state(name, pid, date, from_team)` returns what was on record on the morning of the decision:

- **age** on the day, in whole years (birth date from the Chadwick register; from MLB's file when the register has none; a birth date of 1 January is the sources' placeholder and is read as a birth year, and `age_source` says so);
- **pitcher or hitter**: from his own playing record before the date. Only a man with no playing time on record before the date is called one or the other by MLB's person file, and then only by whether that file calls him a pitcher or something else; when it gives no position he has no role (section 5 has the measurement that allows this one exception);
- **position**: a pitcher is a pitcher. A hitter's position is the one he played most in the latest season on the record, from games by position before the date. The source has those from 2005; at earlier dates no hitter has a position, and a card should leave the line out for everyone (`position_on_record(date)` says which dates);
- **bats / throws**;
- **draft pedigree**: year, round, overall pick, school kind, age at the draft, or the finding that he is in no June draft list. Taken only from MLB's draft lists, the same way for everyone;
- **experience**: first professional season, seasons since. A first season that was not yet over on the day is given only when games of his that season are on record before the date (the register knows the year a man first played even when that was still ahead of him);
- **his minor-league seasons** (stats era only): each of the last 3 completed seasons he played in, by level and combined, and for an in-season move his season to date. Hitters: G, PA, AB, H, 2B, 3B, HR, BB, SO, HBP, SF, SB. Pitchers: G, GS, outs, H, R, ER, BB, SO, HR. Plus the same thing measured against his league (100 = league average): an OPS index for hitters, a run-prevention index for pitchers, strikeout and walk rates and their indexes.

**This season to date**, for a move made during a season. From the 2005 season on the source lists every game with its date. The line is the sum of his games dated before the decision day (not on it: the record is that morning's) for the clubs of the organisation he is leaving, measured against each league's averages of the last completed season, because this season's averages were not known on the day.

Why only the leaving organisation's clubs. The day in the transaction file is sometimes a day or more late. Measured in this run: of the 759 such records with a game before the day, **12 already have a game for a club of the organisation the man is joining dated before the day in the file**, after games for the club he is leaving (Asdrubal Cabrera (2006-06-30); Jesse Chavez (2006-07-31); Calvin Medlock (2007-07-28); Sebastien Boucher (2007-08-09); Ruben Flores (2009-08-19); Ezequiel Carrera (2010-06-26); Julio Rodriguez (2011-07-20); Thomas Neal (2011-07-30); J. B. Wendelken (2013-07-30); Michael Almanzar (2014-08-30); Nathan Lukes (2016-08-01); Jean Carmona (2018-07-31)). Those games were played after he really moved: they are the future of the decision, and they are left out. The price is that a few men's earlier games that season for a third organisation are left out too (3: Tim Collins (2010-07-31); Drew Smith (2017-07-27); Connor Joe (2017-09-24)), and games for a club with no parent in the club lists (1: Bryan Connell (2018-08-31)). 2 more have games before the day but none for the club they are leaving (Anthony Gose (2010-07-29); Luis Castillo (2016-08-01)): men moved twice within days, whose line is empty. In every such case the record says so (`todate_partial`, with the number of days in `todate_note`), from the dated games themselves. **For the pool stage:** a move whose record is `todate_partial` is best left out of the questions, since its this-season line is not the whole of what was known.

Before 2005 the source has only a season total per club, and a total cannot be cut at a date. For a move during one of those seasons the record shows his completed seasons and no this-season line, for every player alike: it depends on the date and on nothing else. `UNDATED_TODATE` in `pipeline/prospects.py` switches the first design's lines back on; section 4 measures both sides of that choice.

`season_share` says how much of the major-league season's calendar had gone by on the day (the minor-league calendar is not in the data), so a to-date line can be read for what it is: part of a season.

## 2. Who was identified, and on what evidence

The transaction file gives an id for a player who later reached the majors and only a name for one who never did. An id is followed through the register to MLB's id: exact. A bare name is looked up in the register (professionals of that name that year with no big-league time yet) and then **checked against the clubs of the move**: did this man play for an affiliate of the club he left or the club he joined in the seasons around the move (possible from 1988), or was he drafted by the club he left in the previous 8 drafts? A candidate who demonstrably played those seasons for another organisation is rejected, not accepted. When the register cannot settle a name, the players of the clubs' affiliates and the club's draft lists are searched directly. Nothing is ever guessed.

| Decision years | Minor leaguers | id in the file | name + clubs he played for | name + club that drafted him | found on the clubs' affiliates | found in the club's draft list | name only, unconfirmed | NOT identified | identified |
|---|---|---|---|---|---|---|---|---|---|
| 1969-79 | 426 | 264 | 0 | 81 | 0 | 0 | 78 | 3 | 99.3% |
| 1980-89 | 614 | 323 | 73 | 123 | 5 | 0 | 84 | 6 | 99.0% |
| 1990-99 | 805 | 454 | 340 | 0 | 7 | 0 | 1 | 3 | 99.6% |
| 2000-09 | 951 | 548 | 396 | 0 | 1 | 0 | 0 | 6 | 99.4% |
| 2010-20 | 1298 | 756 | 539 | 0 | 0 | 2 | 0 | 1 | 99.9% |
| **All** | 4094 | 2345 | 1348 | 204 | 13 | 2 | 163 | 19 | 99.5% |

| Kind | Minor leaguers | id in the file (later reached the majors) | name only (never did) | identified |
|---|---|---|---|---|
| trade | 3447 | 1698 | 1749 | 99.4% |
| rule 5 | 647 | 647 | 0 | 100.0% |

Distinct people identified: 3,555 with an MLB id, plus 101 entries identified in the register only (the register knows the man but has no MLB id for him, so nothing but his birth date and first season can be looked up).

**The ones left unknown** (they stay unknown; the reason is recorded on the record):

| Name in the file | Date | Move | Why not identified |
|---|---|---|---|
| Gerardo Rodriguez | 1971-12-13 | PHI to CHA | 2 men of that name in the register and nothing ties one of them to the clubs |
| William Wood | 1973-12-04 | BAL to CIN | 2 men of that name in the register and nothing ties one of them to the clubs |
| Gene Martin | 1973-12-15 | PHI to SDN | the register's only professional of that name had already played in the majors: the transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all |
| Mike King | 1982-11-03 | CHN to KCA | 2 men of that name in the register and nothing ties one of them to the clubs |
| Jose Rivera | 1982-12-22 | PIT to NYA | 2 men of that name in the register and nothing ties one of them to the clubs |
| Luis Rosado | 1985-05-21 | BAL to DET | the register's only professional of that name had already played in the majors: the transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all |
| Gary Jones | 1986-01-17 | CHN to OAK | 2 men of that name in the register and nothing ties one of them to the clubs |
| Ricky Jones | 1987-05-30 | BAL to MIN | the register's only professional of that name had already played in the majors: the transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all |
| Todd Fischer | 1987-10-16 | CAL to CHN | the register's only professional of that name had already played in the majors: the transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all |
| Ty Narcisse | 1995-12-04 | FLO to MIL | the one man of that name in the register played those seasons for another organisation |
| Jonny Tucker | 1998-07-31 | LAN to MON | no professional of that name in the register, on the clubs' affiliates or in the club's draft lists |
| Jared Camp | 1999-12-13 | MIN to FLO | the one man of that name in the register played those seasons for another organisation |
| Doug Johns | 2000-04-14 | MIL to CHN | the register's only professional of that name had already played in the majors: the transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all |
| Francisco Alvarez | 2000-06-12 | MIN to TOR | no professional of that name in the register, on the clubs' affiliates or in the club's draft lists |
| Buddy Hernandez | 2002-12-16 | SDN to OAK | the one man of that name in the register played those seasons for another organisation |
| Victor Hall | 2002-12-16 | COL to HOU | the one man of that name in the register played those seasons for another organisation |
| Tack Wilson | 2003-05-19 | PHI to SFN | no professional of that name in the register, on the clubs' affiliates or in the club's draft lists |
| Adam Donachie | 2006-12-07 | PHI to BAL | the one man of that name in the register played those seasons for another organisation |
| Jose Martinez | 2015-12-02 | KCA to SLN | 2 men of that name are tied to the clubs equally |

5 of these are a separate finding: the only professional of that name had ALREADY played in the majors. The transaction file names him instead of giving his id, so the pipeline counts him as a minor leaguer when he probably was not. That is a matter for `pipeline/moves.py`, not for this layer.

### How often is a name matched to the right man?

A test with a known answer. The 2,345 players whose id the file gives were put through the name-only method as if the file had given only their names. (For such a player the name-only method is handicapped on purpose: a bare name normally means the man never reached the majors, so a register entry of a later big leaguer is accepted only when the clubs confirm it.)

| Evidence the name-only method ended on | Players | Right man | Wrong man | Right |
|---|---|---|---|---|
| name + clubs he played for | 1772 | 1772 | 0 | 100.00% |
| name + club that drafted him | 188 | 186 | 2 | 98.94% |
| found on the clubs' affiliates | 1 | 1 | 0 | 100.00% |
| name only, unconfirmed | 12 | 0 | 12 | 0.00% |
| NOT identified | 372 |  |  |  |

- Confirmed by clubs or draft: 1,959 right, 2 wrong.
- "Name only, unconfirmed": 12 cases, all wrong **by construction of this test** (the right man is the later big leaguer the method was told to set aside, so whoever else carries the name is wrong). What they show is real, though: when the true man is not among the candidates, a lone namesake gets accepted. That is why the 163 real records of this kind carry `identity.confirmed = False`; almost all are from before 1988, when there are no club records to check a name against.
- The wrong matches among the confirmed kinds:

| Name | Date | Move | Evidence | What was found |
|---|---|---|---|---|
| Mike Adams | 1971-03-29 | DET to MIN | name + club that drafted him | drafted by the club he left |
| Tony Walker | 1983-03-31 | CIN to HOU | name + club that drafted him | drafted by the club he left |

## 3. Where the stats era starts

`STATS_ERA_START = 1990-11-01`. Decisions on or after that day show season lines; earlier ones show age and pedigree only. The rule depends on the date and nothing else, so it cannot hint at an outcome.

The source holds minor-league seasons from 1988 only, and 1989 is incomplete. Rows on record (hitting lines, one per player, level and league):

| Season | Triple-A | Double-A | High-A | Single-A | Short-season A | Rookie | Foreign rookie | Mexican League |
|---|---|---|---|---|---|---|---|---|
| 1988 | 770 | 679 | 748 | 555 | 375 | 705 | 0 | 0 |
| 1989 | 770 | 698 | 705 | 303 | 0 | 0 | 0 | 0 |
| 1990 | 788 | 675 | 700 | 534 | 413 | 764 | 0 | 0 |
| 1991 | 805 | 703 | 694 | 576 | 396 | 733 | 0 | 0 |
| 1992 | 804 | 721 | 201 | 565 | 410 | 784 | 0 | 0 |
| 1993 | 881 | 725 | 676 | 576 | 397 | 769 | 0 | 0 |

What a record would hold if the stats era began earlier, measured on the minor leaguers actually moved (each row: decisions from 1 November of that year to the end of the next season):

| Decisions | Identified minor leaguers | with a line for that last season | with any completed-season line | lines per record | no line at all |
|---|---|---|---|---|---|
| after the 1987 season | 66 | 0.0% | 0.0% | 0.00 | 100.0% |
| after the 1988 season | 76 | 96.1% | 96.1% | 0.96 | 3.9% |
| after the 1989 season | 87 | 86.2% | 95.4% | 1.77 | 4.6% |
| after the 1990 season | 71 | 98.6% | 100.0% | 2.49 | 0.0% |
| after the 1991 season | 51 | 100.0% | 100.0% | 2.37 | 0.0% |
| after the 1992 season | 85 | 87.1% | 100.0% | 2.67 | 0.0% |

Why 1 November 1990 and not 1 November 1989: after the 1989 season the most recent season on record is the incomplete one. The source has no 1989 lines at all for short-season, Rookie or South Atlantic League clubs, which is where the youngest prospects play, so a record would say "did not play last season" about men who did. After the 1990 season the most recent season is complete at every level. The cost of the later date is the 87 minor leaguers moved between the two dates, who get a pedigree record. It is one constant; the owner can move it.

## 4. What the stats era records hold

All 3,002 minor leaguers in decisions from 1990-11-01 on (1,625 offseason, 1,377 in season).

|  | Records it applies to | Yes | Share |
|---|---|---|---|
| identified | 3002 | 2992 | 99.7% |
| identity confirmed by a second source | 3002 | 2991 | 99.6% |
| has an MLB id (needed for everything but age) | 3002 | 2991 | 99.6% |
| age known (shown in whole years) | 3002 | 2992 | 99.7% |
| ... from a full birth date, not a birth year alone | 3002 | 2987 | 99.5% |
| bats / throws on file | 3002 | 2991 | 99.6% |
| pitcher or hitter known | 3002 | 2991 | 99.6% |
| pitcher or hitter from his own playing record | 3002 | 2974 | 99.1% |
| a hitter's position, where one can be on record (2005 on) | 669 | 663 | 99.1% |
| draft finding given (drafted, or in no list) | 3002 | 2991 | 99.6% |
| in a June draft list | 3002 | 2166 | 72.2% |
| first professional season known | 3002 | 2971 | 99.0% |
| at least one completed-season line | 3002 | 2956 | 98.5% |
| a line of any kind (completed or to date) | 3002 | 2974 | 99.1% |
| this season to date given, where games are dated (2005 on) | 823 | 823 | 100.0% |
| ... and it has games | 823 | 757 | 92.0% |
| FULL RECORD (identified, age, bats/throws, pitcher or hitter, draft finding, and EITHER a season line with a hitter's position from 2005 on OR the fixed record "has not played yet") | 3002 | 2984 | 99.4% |
| ... of which: with a season line | 3002 | 2973 | 99.0% |
| ... of which: "has not played yet" (no game before the date) | 3002 | 11 | 0.4% |
| full record, counting also "first season under way" (moved during his first season, before 2005: no dated games) | 3002 | 2987 | 99.5% |

Where "pitcher or hitter" comes from:

| Source | Records | Share |
|---|---|---|
| lines | 2974 | 99.4% |
| primary position | 17 | 0.6% |
| not known | 1 | 0.0% |

"lines" = his own playing time before the date. "primary position" = he has no playing time on record before the date, so the record takes whether MLB's person file calls him a pitcher or something else (a man the file gives no position stays without a role): the one documented exception to the no-future rule (measured in section 5).

**A hitter's position.** 669 of the 1,192 hitters are at a date where games by position can be on record (the 2005 season or later); 663 of them have a position from those games and 6 do not (Fernando Tatis, 2016-06-04: has not played a professional game yet: no game on record before this date; Yordan Alvarez, 2016-08-01: no minor-league line on record (the register has him a professional since 2013); Owen Caissie, 2020-12-29: has not played a professional game yet: no game on record before this date; Reginald Preciado, 2020-12-29: has not played a professional game yet: no game on record before this date; Ismael Mena, 2020-12-29: has not played a professional game yet: no game on record before this date; Alexi Ogando, 2005-12-08: season lines on record). The other 523 are at earlier dates and none of them has a position: a card of such a date has no position line for any hitter.

**This season to date** is due for 1,373 in-season moves (823 in seasons from 2005, 550 earlier):

| Outcome | Records | Share |
|---|---|---|
| his games dated before the day for the clubs of the organisation he is leaving | 741 | 54.0% |
| NOT SHOWN: the source has no game dates before 2005: his games this season cannot be told from games played after the move, so none are shown | 549 | 40.0% |
| given and empty: no game of his for those clubs is dated before the day | 64 | 4.7% |
| his games dated before the day for the clubs of the organisation he is leaving; he also has games before the day for another club, not on the line | 16 | 1.2% |
| given and empty: no game of his for those clubs is dated before the day; he also has games before the day for another club, not on the line | 2 | 0.1% |
| NOT SHOWN: no MLB id, so no playing record can be looked up | 1 | 0.1% |

An empty line is a true statement about the day, not missing data: 19 of the 66 are from 2020, when no minor-league season was played, and 41 of the other 47 are dated before July (the major-league season, which decides "in season" here, opens before the minor leagues do, and short-season and Rookie leagues start in mid-June). Where a source hole touches the season the record says so in `gaps`.

**The game-by-game files.** 3,541 files were downloaded for 1,361 player-seasons: every identified minor leaguer moved during a season, for that season (hitting and pitching; games by position from 2005). The service returns dated games for 0 of the 542 player-seasons before 2005 and for 797 of the 819 from 2005 on (2020 had no season). The dated games run from 2005-04-07 to 2019-09-02; every one is a regular-season game (types on file: R). Added up over a whole season, the dated games equal the season total the service gives for the same man in **1,000 of 1,000** cases, on every one of the 16 counting numbers but games played (hitting and pitching separately; from 2005 on, a season total with no dated games behind it, or the reverse: 0). So a to-date line is the same kind of number as a completed season's line, stopped at a date. The games column is the one exception: in 191 of the 1,000 (batting lines: 191) the dated file has fewer games than the season total (more: 0), because it lists only the games in which a man came to bat. Most are pitchers. A to-date line's count of games as a hitter can therefore be a game or two short; games are shown, never used in an index.

**How much of a season a to-date line holds** (seen with hindsight the record-builder does not use: his playing time before the day as a share of his whole season in the dated games):

| Level he mostly played at | Lines with games | `season_share` (median) | share of his season on the line (median) | middle half |
|---|---|---|---|---|
| Triple-A to Single-A (full-season leagues) | 677 | 64% | 75% | 66% to 83% |
| Short-season A, Rookie, foreign rookie | 80 | 66% | 62% | 53% to 90% |
| All | 757 | 64% | 75% | 64% to 83% |

`season_share` follows the major-league calendar, which starts with the full-season minor leagues and ends about four weeks after them; short-season and Rookie leagues start in mid-June. Whoever scales a to-date line to a whole season should use the measured column, not `season_share` alone.

**The owner's call: a move during a season before 2005** (549 identified records).

- *As built* (`UNDATED_TODATE = False`): completed seasons only. 545 of the 549 have at least one; 4 have none and show age and pedigree alone (4 of them are called a pitcher or a hitter by the label). Nothing on these cards can come from after the day, and how complete one is depends only on its date.
- *With the switch on*: 544 would also show his season total with the clubs of the organisation he was leaving (504 with games; 7 marked short because the file shows him joining that club during the season). 5 would still show none: 5 because the total holds more games than had been played by that date (Homer Bush (1997-04-22); Gordie Amerson (1997-04-22); Geoff Goetz (1998-05-22); Josh McKinley (2004-04-03); Brian Myrow (2004-05-15)).
- *What the switch risks.* The total is right only if the man really left on the day the transaction file gives. Where that can be checked (2005 on) 2 of 801 totals held games from after the day and 33 a game on the day. Before 2005 the calendar proves 5 impossible, and the rest cannot be checked by anything in the sources: a total that holds a week of later games looks like any other. That is a piece of the future on a card (rule 1), rarely. And with the switch on, the 3 trades that send a man back to the same club later that season (`returned_later()`) must be kept out of the question pool by the pool stage: their totals certainly hold later games, and the record-builder no longer looks at later trade rows to withhold them.

Identified, in the stats era, and no line at all (a real state, not missing data, unless a hole is listed):

| Record note | Records |
|---|---|
| has not played a professional game yet: no game on record before this date | 11 |
| no completed minor-league season on record, and this season's games cannot be shown | 3 |
| identified in the register only: no MLB id, so no season lines or draft record can be looked up | 1 |
| no minor-league line on record (the register has him a professional since 2000) | 1 |
| no minor-league line on record (the register has him a professional since 2013) | 1 |
| no minor-league games on record in the last 3 seasons (last line: 2001) | 1 |

Draft finding in the stats era: drafted: 2166 (72.4%); not drafted: 795 (26.6%); not in the June lists: 30 (1.0%); unknown: 1 (0.0%).

## 5. The outcome-blindness table

The rule that still stands from the first design: **missing data must never hint at how a career turned out.** So every coverage number is split here by the one outcome fact the files carry: did the player later reach the majors (the file gives his id) or never (name only)? If the two columns differ, a player of the game could learn something from how complete a card is.

### Stats era (decisions from 1990-11-01)

|  | Later reached the majors | Never did | Gap (points) |
|---|---|---|---|
| identified | 100.0% of 1,731 | 99.2% of 1,271 | +0.8 |
| identity confirmed by a second source | 100.0% of 1,731 | 99.1% of 1,271 | +0.9 |
| has an MLB id (needed for everything but age) | 100.0% of 1,731 | 99.1% of 1,271 | +0.9 |
| age known (shown in whole years) | 100.0% of 1,731 | 99.2% of 1,271 | +0.8 |
| ... from a full birth date, not a birth year alone | 99.9% of 1,731 | 98.9% of 1,271 | +1.0 |
| bats / throws on file | 100.0% of 1,731 | 99.1% of 1,271 | +0.9 |
| pitcher or hitter known | 100.0% of 1,731 | 99.1% of 1,271 | +0.9 |
| pitcher or hitter from his own playing record | 99.6% of 1,731 | 98.3% of 1,271 | +1.2 |
| a hitter's position, where one can be on record (2005 on) | 99.2% of 376 | 99.0% of 293 | +0.2 |
| draft finding given (drafted, or in no list) | 100.0% of 1,731 | 99.1% of 1,271 | +0.9 |
| in a June draft list | 73.8% of 1,731 | 69.9% of 1,271 | +4.0 |
| first professional season known | 99.8% of 1,731 | 97.9% of 1,271 | +1.9 |
| at least one completed-season line | 99.2% of 1,731 | 97.5% of 1,271 | +1.7 |
| a line of any kind (completed or to date) | 99.6% of 1,731 | 98.3% of 1,271 | +1.2 |
| this season to date given, where games are dated (2005 on) | 100.0% of 414 | 100.0% of 409 | +0.0 |
| ... and it has games | 93.7% of 414 | 90.2% of 409 | +3.5 |
| FULL RECORD (identified, age, bats/throws, pitcher or hitter, draft finding, and EITHER a season line with a hitter's position from 2005 on OR the fixed record "has not played yet") | 99.6% of 1,731 | 99.1% of 1,271 | +0.5 |
| ... of which: with a season line | 99.5% of 1,731 | 98.3% of 1,271 | +1.2 |
| ... of which: "has not played yet" (no game before the date) | 0.1% of 1,731 | 0.8% of 1,271 | -0.7 |
| full record, counting also "first season under way" (moved during his first season, before 2005: no dated games) | 99.8% of 1,731 | 99.1% of 1,271 | +0.6 |

What a player of the game could infer in this era: 57.7% of these minor leaguers later reached the majors. Among the 2,984 with a full record it is 57.8%; among the 18 without one it is 38.9% (11 of the 18 never made it).

### Pedigree era (decisions before 1990-11-01)

|  | Later reached the majors | Never did | Gap (points) |
|---|---|---|---|
| identified | 100.0% of 614 | 98.1% of 478 | +1.9 |
| identity confirmed by a second source | 100.0% of 614 | 64.2% of 478 | +35.8 |
| has an MLB id (needed for everything but age) | 100.0% of 614 | 77.2% of 478 | +22.8 |
| age known (shown in whole years) | 100.0% of 614 | 97.1% of 478 | +2.9 |
| ... from a full birth date, not a birth year alone | 99.7% of 614 | 92.5% of 478 | +7.2 |
| bats / throws on file | 100.0% of 614 | 28.5% of 478 | +71.5 |
| pitcher or hitter known | 100.0% of 614 | 70.1% of 478 | +29.9 |
| draft finding given (drafted, or in no list) | 100.0% of 614 | 77.2% of 478 | +22.8 |
| in a June draft list | 62.5% of 614 | 65.9% of 478 | -3.4 |
| first professional season known | 99.5% of 614 | 96.0% of 478 | +3.5 |
| FULL RECORD (identified, age, bats/throws, pitcher or hitter, draft finding) | 100.0% of 614 | 28.0% of 478 | +72.0 |

What a player of the game could infer in this era: 56.2% of these minor leaguers later reached the majors. Among the 748 with a full record it is 82.1%; among the 344 without one it is 0.0% (344 of the 344 never made it).

### By period

| Decisions | Reached the majors | full record | full, or first season under way | Never did | full record | full, or first season under way | of them, identified |
|---|---|---|---|---|---|---|---|
| 1969-79 | 264 | 100.0% | n/a | 162 | 1.9% | n/a | 98.1% |
| 1980-87 | 246 | 100.0% | n/a | 221 | 25.3% | n/a | 97.3% |
| 1988 to Oct 1990 | 104 | 100.0% | n/a | 95 | 78.9% | n/a | 100.0% |
| Nov 1990 to 1994 | 185 | 100.0% | 100.0% | 107 | 99.1% | 99.1% | 100.0% |
| 1995-99 | 242 | 99.6% | 100.0% | 219 | 98.6% | 98.6% | 98.6% |
| 2000-04 | 286 | 98.6% | 99.3% | 211 | 97.6% | 97.6% | 97.6% |
| 2005-09 | 262 | 99.6% | 99.6% | 192 | 99.5% | 99.5% | 99.5% |
| 2010-14 | 302 | 100.0% | 100.0% | 180 | 100.0% | 100.0% | 100.0% |
| 2015 to Oct 2019 | 404 | 99.8% | 99.8% | 302 | 99.7% | 99.7% | 99.7% |
| Nov 2019 on | 50 | 100.0% | 100.0% | 60 | 100.0% | 100.0% | 100.0% |

A full record includes "has not played yet" (see below). "First season under way" is the one kind left over: a man moved DURING his first professional season before 2005, when the source dates no games. He has no completed season and his games that summer cannot be shown, so his record is age, hand, pitcher-or-hitter and draft, and it cannot say "has not played yet" because he may have. There are 3 such records (3 of men who reached the majors, 0 of men who did not); the second column counts them as full.

### Put plainly

- **Stats era: the gap is small.** 99.6% against 99.1% full records. Every one of the 18 records that fall short, by cause:

| Why the record is not full | Later reached the majors | Never did |
|---|---|---|
| not identified | 0 | 10 |
| first season under way: no completed minor-league season on record, and this season's games cannot be shown | 3 | 0 |
| a hitter whose lines on the record have no games by position | 1 | 0 |
| identified in the register only (no MLB id) | 0 | 1 |
| no line on record: no minor-league games on record in the last 3 seasons (last line: 2001) | 1 | 0 |
| no line on record: no minor-league line on record (the register has him a professional since 2000) | 1 | 0 |
| no line on record: no minor-league line on record (the register has him a professional since 2013) | 1 | 0 |

  A name that could not be identified is always a man who never made it (an id is exact), which is why nothing from `identity` may reach a card. The other causes are states of the day, not missing data.
- **"Has not played yet" is a full record of its own kind.** 11 stats-era men had no game on record before the date (1 later reached the majors, 10 did not). Their record is age, hand, pitcher or hitter, draft, and one fixed sentence: "has not played a professional game yet: no game on record before this date". That was true on the day, so it is not missing data and is counted as full; a card for it must be laid out as its own kind, never as a thin version of the usual one. 9 of them are dated from 1 November 2019 on (Zach Peek (2019-12-04); Kyle Brnovich (2019-12-04); Case Williams (2020-11-25); Garrett Stallings (2020-12-02); Jose Corniell (2020-12-15); Owen Caissie (2020-12-29); Reginald Preciado (2020-12-29); Ismael Mena (2020-12-29); Cole Wilcox (2020-12-29)), 9 of those men who never reached the majors: 2019 and 2020 draftees and signings, moved when no minor-league season was being played. "Never reached the majors" here only means "not by February 2022", when the transaction file ends. The rating must give such a man a sensible value from age and pedigree alone.
- **Pedigree era: the gap is large and cannot be engineered away.** 100.0% against 28.0%. The reason is in the sources, not in the code: MLB's files hold a full person record (bats, throws, birth date) for every man who reached the majors, but for a man who did not, and who played before the 1988 seasons the service holds, there is often only a draft-list stub or nothing. If pedigree-era cards showed every field they have, a thin card would mean "never made it" almost every time.
- **MLB's position label is a whole-career label, and a hitter's position is no longer taken from it.** The first version of this report said a leak in the labels had been closed by showing the label only as catcher / infielder / outfielder. The independent review showed that was not enough, and this run measures it on every minor-league hitter-season 2005-2019 with 100 or more plate appearances: the label against the position the man actually played most that season.

|  | Later reached the majors | Never did |
|---|---|---|
| hitter-seasons | 12,664 | 33,837 |
| the label's group (catcher / infield / outfield) is the one he played most | 90.4% | 92.6% |
| label says outfielder: he played the outfield most | 85.1% | 93.9% |
| label says catcher: he caught most | 94.9% | 88.4% |
| he caught most: the label says catcher | 94.8% | 95.6% |

  The label is one position for a whole career, and it fits the two groups differently: for a man it calls an outfielder it is right more often when he never made it, for a man it calls a catcher more often when he did. Either way the same label is a different fact for the two groups. The exact labels differ even more; hitters on file who are professionals in the register:

| Label in the person file | of the 4,739 who reached the majors | of the 30,473 who never did |
|---|---|---|
| OF | 2.6% | 20.7% |
| IF | 0.0% | 5.1% |
| LF | 13.0% | 3.3% |
| CF | 10.5% | 5.4% |
| RF | 10.0% | 3.2% |
| DH | 2.3% | 0.6% |
| X | 0.0% | 4.8% |
| 1B | 11.0% | 8.4% |
| 2B | 12.0% | 8.7% |
| 3B | 11.1% | 7.9% |
| SS | 10.8% | 13.0% |
| C | 16.4% | 18.7% |

  So a hitter's position comes from games by position played before the date (2005 on) and from nothing else. At earlier dates no hitter has one: that is a fact about the date, the same for everybody.

  **One more source was tested and turned down: the position printed on each SEASON ROW** of the season files (the reviewer's idea: it might be that season's position, and so a dated source for the years before 2005). Measured on every hitting row with 50 or more plate appearances whose row position is not pitcher:

|  | Later reached the majors | Never did |
|---|---|---|
| 2005-2019: rows with 20 or more games at one position | 12,682 | 32,894 |
| ... the row's position is the one he played most that season | 95.3% | 95.0% |
| ... same catcher / infield / outfield group | 97.8% | 97.2% |
| 1988-2004: rows | 14,167 | 33,358 |
| ... the row says "DH" | 53.7% | 54.6% |
| ... the row names a fielding position (catcher, an infield or an outfield spot) | 12.2% | 9.0% |

  From 2005 the row position is that season's position, the same for both groups, but it is worked out from the same games by position a record already uses, so it adds nothing. Before 2005, where a dated source is missing, it is a placeholder: "DH" on most rows, a real fielding position on few, and on those few more often for men who reached the majors. It is therefore not used. `position_source` is "fielding" for every hitter who has a position.
- **What is still read from the label: pitcher or not, and only for a man with no playing time on record before the date.** Measured on every minor leaguer's first season on record (30 or more plate appearances and outs together): the label's "pitcher or not" is what he did that season for 98.64% of the 8,219 who later reached the majors and 98.16% of the 44,940 who never did. It is used for 17 stats-era records (7 who reached the majors, 10 who did not) and for every pedigree-era record, where there are no lines to go by. When the file gives no position at all the man has no role: that happens to 0 and 0 identified stats-era records with an MLB id (reached / never), and to 0 and 34 in the pedigree era, where it is part of the gap already shown.
- **What the next stage should do** (the owner's call where marked):
  1. Never put anything from `state.identity` on a card or into the rating: how a man was identified is itself the outcome.
  2. Ages are whole years already (a few never-made-it players have only a birth year; for 30 stats-era records the two sources of a birth date disagree: `age_conflict`).
  3. Stats era: use the full record. Leave the position line out for every hitter at a date where `position_on_record(date)` is False, and lay out `record_kind == "has not played yet"` as a card of its own kind with its fixed wording. Never show an index without the playing time under it: `index_reading(line, name)` hands over the value, the playing time and which way the index points.
  4. Resolve each name once, when the pool is built, and call `record()` with the stored identity from then on. Drop the 10 stats-era move(s) whose identity is `direction_suspect` (Geno Morones, 1995-07-21, listed KCA to NYN; Nick Ortiz, 2000-08-11, listed KCA to NYA; Kyle Winkler, 2015-06-25, listed TBA to ANA; Nate Hyatt, 2015-01-08, listed ANA to ATL; Craig Worthington, 1994-12-05, listed CIN to PHI; Julio Santana, 2000-12-11, listed SFN to NYN; Rontrez Johnson, 2002-12-16, listed TEX to OAK; Alfredo Simon, 2006-12-07, listed TEX to PHI; Jose Capellan, 2007-12-06, listed COL to SFN; Anthony Gose, 2017-12-14, listed TEX to HOU), and consider dropping moves whose record is `todate_partial`.
  5. Pedigree era (**owner's call**): either (a) keep trades with a minor leaguer before 1990-11-01 out of the question pool, as is already done for other data that cannot be trusted, or (b) show such a man with a fixed short card that every identified player can fill (see the single-field rows above for which fields come closest), accepting the gap printed here. What must not happen is a card whose completeness varies from man to man.
     What (a) would cost: 649 of the 1,732 trades dated before 1990-11-01 include at least one minor leaguer (37.5%); in the stats era it is 1,805 of 2,983 (60.5%). 204 Rule 5 picks are dated before it too. (All trades in the transaction file, before any other reason for keeping one out of the pool.)

## 6. Do the two routes describe a player the same way?

The rating will be fitted on every minor leaguer through `league_state(mlbam, season)` (season files, one row per player, level and league) and applied to traded players through `state()` (one-player files, one row per club). Both end in the same function, `build_state()`. For a traded player at an offseason date both routes exist, so they can be compared field by field: season age, role, position and its source, bats/throws, draft finding, experience, which seasons have a line, the levels in each, playing time and every counting stat at each level, leagues, number of clubs, and every index.

**1,617 of 1,619 records agree on all of it (99.88%).**

| What differs | Records | Which |
|---|---|---|
| games played | 2 | Andre King (1995-12-04); Juan Melo (2000-03-23) |

Explanation of each kind:

- **games played**: the service's own games column is not consistent between its two answers for a few player-seasons (see the cross-check below); every other number on those lines agrees. Games are shown, never used in an index.

This agreement was not free. Asked for a whole level at once, the service adds a player's clubs at that level together even when they were in different leagues and files the sum under one of them: 7,425 of 312,667 player-season-level rows (2.4%). That would have measured part of a man's season against the wrong league and bent the league averages themselves. The season files are therefore fetched one league at a time, where each row is exact.

### The three copies of the season totals, against one another

- League-by-league files against whole-level files: the same 312,667 player-season-level rows in both (yes); every counting stat adds up to the same total in every row, except: g in 411 rows.
- One-player files against league-by-league files, seasons 1988-2019: 36,683 player-season-level-league rows are in both; they differ in: g in 41 rows.
- Rows only in the one-player files: 49 (Mexican League: 49; 49 of them are the 2018 Mexican League, which the service files as two half-seasons and leaves out of its season answer). Rows only in the league files: 0.
  A record built by club therefore occasionally holds a line the league route does not. The Mexican League is independent and is kept off the ladder of levels in both routes.

## 7. Known holes in the sources, and what the layer does about each

| Hole | Measured | What the layer does |
|---|---|---|
| No minor-league season before 1988 | first season in the league files: 1988; in the one-player files: 1988 | Decisions before the stats era show age and pedigree only. `seasons_played` counts seasons on record, not seasons played: for a man who turned professional before 1988 it undercounts, and `pro_seasons` (from his first professional season) is the honest number. |
| 1989: no short-season A, Rookie or South Atlantic League lines | see the table in section 3 | The stats era starts after the 1990 season. A record whose seasons include 1989 carries the hole in `gaps`. |
| 1992: no Carolina League or Florida State League lines | High-A hitting rows: 694 in 1991, 201 in 1992, 676 in 1993 | Listed in `gaps` on every record whose seasons include 1992; a missing 1992 line on such a record must not be read as "did not play". |
| Foreign and independent leagues start late | Mexican League: 2005-2019 (missing 2018); Dominican Summer League: 2006-2019; Venezuelan Summer League: 2005-2015; American Association: 1988-1997 | Dominican and Venezuelan Summer League lines are a level of their own ("Foreign rookie", below Rookie); the Mexican League is kept off the ladder. A man who was in a summer league before it is on record shows no line, and `gaps` says so. |
| No games by position before 2005 | first season with fielding rows: 2005 | At a date before them no hitter has a position on a record (`position_on_record(date)` is False), for every player alike. The person file's label is not used. |
| No 2020 minor-league season | rows for 2020: 0 | Decisions in the 2020-21 offseason show 2019 and earlier; `gaps` says why 2020 is empty. |
| The draft lists hold the regular June draft only | 66,052 picks, 1965-2020, phase codes present: JR | The January drafts and secondary phases (held through 1986) are not there. A man who turned professional by 1987 and is in no June list gets "not in the June lists", never "not drafted". There is no signing bonus and no position recorded at the draft (the pick's position is the same whole-career label as the person file's). |
| Some picks are filed under an id of their own | 861 of 66,052 picks (1.3%) carry an id the register does not know | 351 of them are given to the registered player they belong to (same name, first professional season in the draft year or the next, no pick of his own that year, age fits the school kind, and unique both ways). The rest stay unlinked: such a man reads "not drafted" although he was. |
| School kind is mostly not in the lists | the list states a school class for 2,876 of 66,052 picks (1998-2020 only). For the rest it is worked out: name: 58,602, age: 2,500, marked elsewhere: 2,074 | The kind is read from the school's name ("HS", "CC" ...), from the same school being marked a junior college on another pick, and, where the name says nothing, from the pick's age at the draft (under 18.9 a high school, under 20.4 a junior college). Run on the 2,874 picks whose kind the list states, the name alone is right 93.6% of the time and name plus age 97.3% (four-year college: 99.7%; high school: 99.8%; junior college: 77.8%). Junior colleges are the weak spot. An age is on file for 87% of all picks but only 46% of those before 1980, and the check itself covers recent drafts only: treat the kind as reliable for high school against college, less so for junior college against four-year. Median age at the draft by kind: four-year college 21.8, high school 18.3, junior college 19.8, unknown 20.8. |
| Some clubs have no known parent | 4.5% of minor-league club-seasons 1988-2019 (co-op and independent clubs; all Mexican League clubs) | Does not touch a record as built: a dated to-date line counts every game before the day, whatever the club. It would matter only with `UNDATED_TODATE` on (a line with such a club cannot be tied to the organisation he is leaving). Completed seasons are not affected. |
| Games are dated only from the 2005 season | dated games for 0 of 542 player-seasons before 2005; for 797 of 819 from 2005 on | From 2005 a to-date line is his games dated before the day. Before it none is shown: 550 in-season records show completed seasons only (section 4; the owner's call). |
| A league's averages are not known until the season ends | from one season to the next a league's hitting baseline moves by a median of 4.4 index points (9 in 10 moves are under 10.2); its run baseline by 4.7 (11.3) | A to-date line is measured against the league's last completed season (up to 3 seasons back for a league with a gap). That is the price of not using the future. |
| Two sources of a birth date | 64,759 players have one in both; identical for 99.1%, same year for 99.7% | The register is used first, MLB's file second; `age_source` says which. When both exist and differ the record says by how much (`age_conflict`, in years): 30 stats-era records, 11 by more than half a year. Nothing in the sources says which of the two is right. |
| The same man could be filed under two ids | same name and same birth date under two ids, both with minor-league lines: 2 names in the whole person file, 0 among the players moved | Not repaired (nothing to repair among the players moved). A career split under two ids whose birth dates also differ could not be told from two men of the same name, and is not looked for. |
| Not park-adjusted | no park data in the sources | Every index compares a man with his league, not with his home park. Said wherever an index is described. |

## 8. Twenty records, picked by a fixed random seed (20261213)

Printed in full for a human to check against any reference. Real names appear here because this is an internal report; on a card the name and the identity line are sealed until the answer.

```
[trade: NYN to MON; never reached the majors]
Don Koonce | 03 Dec 1971 (offseason before 1972) | pedigree era
  identity: the only professional of that name in the register that year; NOT confirmed by anything else. the only professional of that name that year; nothing on record to check him against.
  age 23 (in whole years; birth date from: register) | role unknown | bats ?, throws ?
  draft: unknown (no MLB id to look him up by)
  experience: professional since 1968 (4 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[trade: NYN to CIN; later reached the majors]
Eddie Williams | 15 Jun 1984 (in season 1984) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 124305]. id given by the transaction file.
  age 19 (in whole years; birth date from: register) | hitter, position not on record (role from: primary position) | bats R, throws R
  draft: 1983 June draft, round 1, pick 4 overall, out of a high school, aged 18 (drafted 2 times; this is the latest)
  experience: professional since 1983 (pro season number 2)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[trade: CHN to PIT; never reached the majors]
Greg Kallevig | 01 Sep 1990 (in season 1990) | pedigree era
  identity: by name in the register, confirmed by the clubs he played for [MLB id 456237]. played for an affiliate of the club he left.
  age 26 (in whole years; birth date from: register) | pitcher (role from: primary position) | bats R, throws R
  draft: 1985 June draft, round 10, pick 260 overall, out of a four-year college, aged 21
  experience: professional since 1985 (pro season number 6)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[trade: NYN to KCA; never reached the majors]
Al Shirley | 19 Dec 1995 (offseason before 1996) | stats era
  identity: by name in the register, confirmed by the clubs he played for [MLB id 440954]. played for an affiliate of the club he left and the club he joined.
  age 22 (in whole years; birth date from: register) | hitter, position not on record (role from: lines) | bats R, throws R
  draft: 1991 June draft, round 1, pick 18 overall, out of a high school, aged 17
  experience: professional since 1991 (5 pro seasons behind him)
  minor-league record: 5 completed season(s) with a line on record; highest level with real playing time: High-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  completed seasons:
    1995 (age 21)  all levels       63 G 230 PA 198 AB  39 H  8 2B  3 3B  5 HR  26 BB  98 SO  5 HBP  1 SF 11 SB | OBP .304 SLG .343 | OPS index 93  SO 42.6% (index 247)  BB 11.3% (index 124)
                   High-A           59 G 212 PA 183 AB  34 H  6 2B  3 3B  5 HR  23 BB  94 SO  5 HBP  1 SF  8 SB | OBP .292 SLG .333 | OPS index 85  SO 44.3% (index 258)  BB 10.8% (index 119)
                   Rookie            4 G  18 PA  15 AB   5 H  2 2B  0 3B  0 HR   3 BB   4 SO  0 HBP  0 SF  3 SB | OBP .444 SLG .467 | OPS index 183  SO 22.2% (index 115)  BB 16.7% (index 181)
    1994 (age 20)  Single-A        127 G 498 PA 437 AB  93 H 14 2B  5 3B 23 HR  50 BB 208 SO  6 HBP  3 SF 23 SB | OBP .300 SLG .426 | OPS index 107  SO 41.8% (index 212)  BB 10.0% (index 112)
    1993 (age 19)  all levels      115 G 475 PA 373 AB  59 H 14 2B  5 3B  4 HR  92 BB 178 SO  6 HBP  1 SF 18 SB | OBP .333 SLG .255 | OPS index 69  SO 37.5% (index 198)  BB 19.4% (index 193)
                   Single-A         72 G 292 PA 240 AB  35 H  9 2B  4 3B  4 HR  50 BB 121 SO  2 HBP  0 SF 12 SB | OBP .298 SLG .267 | OPS index 65  SO 41.4% (index 218)  BB 17.1% (index 175)
                   Rookie           43 G 183 PA 133 AB  24 H  5 2B  1 3B  0 HR  42 BB  57 SO  4 HBP  1 SF  6 SB | OBP .389 SLG .233 | OPS index 76  SO 31.1% (index 166)  BB 23.0% (index 221)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: BOS to MON; later reached the majors]
Shayne Bennett | 10 Jan 1996 (offseason before 1996) | stats era
  identity: the transaction file gives his id (exact) [MLB id 110875]. id given by the transaction file.
  age 23 (in whole years; birth date from: register) | pitcher (role from: lines) | bats R, throws R
  draft: 1993 June draft, round 25, pick 695 overall, out of a four-year college, aged 21 (drafted 2 times; this is the latest)
  experience: professional since 1993 (3 pro seasons behind him)
  minor-league record: 3 completed season(s) with a line on record; highest level with real playing time: High-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    1995 (age 23)  all levels       62 G   0 GS   70.1 IP   66 H  29 R  23 ER  24 BB  75 SO  3 HR | RA9  3.71  ERA  2.94 | run index 118 (earned 121)  SO 24.8% (index 144)  BB 7.9% (index 86)
                   Double-A         10 G   0 GS   10.2 IP   16 H   6 R   6 ER   3 BB   6 SO  0 HR | RA9  5.06  ERA  5.06 | run index 93 (earned 79)  SO 12.5% (index 73)  BB 6.2% (index 66)
                   High-A           52 G   0 GS   59.2 IP   50 H  23 R  17 ER  21 BB  69 SO  3 HR | RA9  3.47  ERA  2.56 | run index 124 (earned 134)  SO 27.1% (index 158)  BB 8.2% (index 90)
    1994 (age 22)  High-A           15 G   8 GS   48.1 IP   46 H  31 R  24 ER  27 BB  28 SO  1 HR | RA9  5.77  ERA  4.47 | run index 76 (earned 81)  SO 13.0% (index 77)  BB 12.5% (index 139)
    1993 (age 21)  all levels       25 G   1 GS   38.1 IP   28 H   9 R   7 ER  12 BB  27 SO  2 HR | RA9  2.11  ERA  1.64 | run index 209 (earned 218)  SO 17.6% (index 112)  BB 7.8% (index 86)
                   High-A           23 G   0 GS   31.1 IP   26 H   8 R   6 ER  11 BB  23 SO  1 HR | RA9  2.30  ERA  1.72 | run index 192 (earned 210)  SO 18.0% (index 116)  BB 8.6% (index 95)
                   Rookie            2 G   1 GS    7.0 IP    2 H   1 R   1 ER   1 BB   4 SO  1 HR | RA9  1.29  ERA  1.29 | run index 357 (earned 258)  SO 16.0% (index 91)  BB 4.0% (index 41)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: SFN to NYA; later reached the majors]
Chris Singleton | 11 Nov 1997 (offseason before 1998) | stats era
  identity: the transaction file gives his id (exact) [MLB id 150334]. id given by the transaction file.
  age 25 (in whole years; birth date from: register) | hitter, position not on record (role from: lines) | bats L, throws L
  draft: 1993 June draft, round 2, pick 48 overall, out of a four-year college, aged 20 (drafted 2 times; this is the latest)
  experience: professional since 1993 (5 pro seasons behind him)
  minor-league record: 5 completed season(s) with a line on record; highest level with real playing time: Double-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  completed seasons:
    1997 (age 24)  Double-A        126 G 500 PA 464 AB 147 H 26 2B 10 3B  9 HR  22 BB  50 SO  1 HBP  9 SF 27 SB | OBP .343 SLG .474 | OPS index 108  SO 10.0% (index 63)  BB 4.4% (index 48)
    1996 (age 23)  all levels      138 G 575 PA 532 AB 153 H 31 2B  9 3B  5 HR  25 BB  60 SO  6 HBP  8 SF 27 SB | OBP .322 SLG .408 | OPS index 91  SO 10.4% (index 69)  BB 4.3% (index 49)
                   Triple-A          9 G  34 PA  32 AB   4 H  0 2B  0 3B  0 HR   1 BB   2 SO  0 HBP  0 SF  0 SB | OBP .152 SLG .125 | OPS index -28  SO 5.9% (index 37)  BB 2.9% (index 32)
                   Double-A        129 G 541 PA 500 AB 149 H 31 2B  9 3B  5 HR  24 BB  58 SO  6 HBP  8 SF 27 SB | OBP .333 SLG .426 | OPS index 99  SO 10.7% (index 71)  BB 4.4% (index 50)
    1995 (age 22)  High-A           94 G 441 PA 405 AB 112 H 13 2B  5 3B  2 HR  17 BB  49 SO  5 HBP  1 SF 33 SB | OBP .313 SLG .348 | OPS index 78  SO 11.1% (index 62)  BB 3.9% (index 41)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: FLO to NYA; later reached the majors]
Ed Yarnall | 01 Feb 1999 (offseason before 1999) | stats era
  identity: the transaction file gives his id (exact) [MLB id 150097]. id given by the transaction file.
  age 23 (in whole years; birth date from: register) | pitcher (role from: lines) | bats L, throws L
  draft: 1996 June draft, round 3, pick 78 overall, out of a four-year college, aged 20 (drafted 2 times; this is the latest)
  experience: professional since 1997 (2 pro seasons behind him)
  minor-league record: 2 completed season(s) with a line on record; highest level with real playing time: Triple-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    1998 (age 22)  all levels       24 G  22 GS  131.2 IP  108 H  70 R  55 ER  60 BB 114 SO 13 HR | RA9  4.78  ERA  3.76 | run index 106 (earned 120)  SO 20.1% (index 112)  BB 10.6% (index 113) | also 15 PA as a hitter
                   Triple-A         15 G  13 GS   69.2 IP   79 H  60 R  48 ER  39 BB  47 SO 11 HR | RA9  7.75  ERA  6.20 | run index 66 (earned 74)  SO 14.2% (index 83)  BB 11.8% (index 125) | also 10 PA as a hitter
                   Double-A          9 G   9 GS   62.0 IP   29 H  10 R   7 ER  21 BB  67 SO  2 HR | RA9  1.45  ERA  1.02 | run index 328 (earned 404)  SO 28.4% (index 153)  BB 8.9% (index 98) | also 5 PA as a hitter
    1997 (age 21)  all levels       24 G  24 GS  142.2 IP  124 H  52 R  48 ER  48 BB 148 SO  8 HR | RA9  3.28  ERA  3.03 | run index 149 (earned 136)  SO 25.0% (index 142)  BB 8.1% (index 90) | also 6 PA as a hitter
                   Triple-A          1 G   1 GS    5.0 IP   11 H   8 R   8 ER   7 BB   2 SO  1 HR | RA9 14.40  ERA 14.40 | run index 35 (earned 30)  SO 6.9% (index 38)  BB 24.1% (index 252) | also 1 PA as a hitter
                   Double-A          5 G   5 GS   32.1 IP   20 H  11 R  11 ER  11 BB  32 SO  2 HR | RA9  3.06  ERA  3.06 | run index 171 (earned 146)  SO 25.2% (index 142)  BB 8.7% (index 89) | also 5 PA as a hitter
                   High-A           18 G  18 GS  105.1 IP   93 H  33 R  29 ER  30 BB 114 SO  5 HR | RA9  2.82  ERA  2.48 | run index 169 (earned 158)  SO 26.2% (index 148)  BB 6.9% (index 80)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: ATL to CHN; later reached the majors]
Ruben Quevedo | 31 Jul 1999 (in season 1999) | stats era
  identity: the transaction file gives his id (exact) [MLB id 275935]. id given by the transaction file.
  age 20 (in whole years; birth date from: register) | pitcher (role from: lines) | bats R, throws R
  draft: in no June draft list (signed as an amateur free agent)
  experience: professional since 1996 (pro season number 4)
  minor-league record: 3 completed season(s) with a line on record; highest level with real playing time: High-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  this season to date: NOT SHOWN: the source has no game dates before 2005: his games this season cannot be told from games played after the move, so none are shown
  completed seasons:
    1998 (age 19)  all levels       31 G  21 GS  144.2 IP  142 H  72 R  52 ER  44 BB 152 SO 15 HR | RA9  4.48  ERA  3.24 | run index 108 (earned 123)  SO 24.8% (index 120)  BB 7.2% (index 85)
                   High-A            6 G   6 GS   32.2 IP   28 H  22 R  13 ER  13 BB  35 SO  2 HR | RA9  6.06  ERA  3.58 | run index 73 (earned 103)  SO 24.5% (index 121)  BB 9.1% (index 112)
                   Single-A         25 G  15 GS  112.0 IP  114 H  50 R  39 ER  31 BB 117 SO 13 HR | RA9  4.02  ERA  3.13 | run index 126 (earned 131)  SO 24.9% (index 120)  BB 6.6% (index 76)
    1997 (age 18)  Rookie           13 G  11 GS   68.1 IP   46 H  37 R  27 ER  27 BB  78 SO  6 HR | RA9  4.87  ERA  3.56 | run index 128 (earned 137)  SO 27.3% (index 126)  BB 9.4% (index 101)
    1996 (age 17)  Rookie           10 G  10 GS   55.0 IP   50 H  19 R  14 ER   9 BB  49 SO  1 HR | RA9  3.11  ERA  2.29 | run index 152 (earned 156)  SO 22.2% (index 113)  BB 4.1% (index 49)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: HOU to NYN; never reached the majors]
Adam Seuss | 27 Aug 2004 (in season 2004) | stats era
  identity: by name in the register, confirmed by the clubs he played for [MLB id 454463]. played for an affiliate of the club he left and the club he joined.
  age 23 (in whole years; birth date from: register) | hitter, position not on record (role from: lines) | bats L, throws R
  draft: 2002 June draft, round 36, pick 1091 overall, out of a four-year college, aged 21
  experience: professional since 2002 (pro season number 3)
  minor-league record: 2 completed season(s) with a line on record; highest level with real playing time: Short-season A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  this season to date: NOT SHOWN: the source has no game dates before 2005: his games this season cannot be told from games played after the move, so none are shown
  completed seasons:
    2003 (age 22)  Short-season A   73 G 298 PA 255 AB  71 H 17 2B  1 3B  6 HR  32 BB  50 SO  5 HBP  4 SF  3 SB | OBP .365 SLG .424 | OPS index 135  SO 16.8% (index 85)  BB 10.7% (index 124)
    2002 (age 21)  Short-season A   69 G 271 PA 243 AB  53 H 10 2B  2 3B  4 HR  22 BB  32 SO  3 HBP  2 SF  3 SB | OBP .289 SLG .325 | OPS index 82  SO 11.8% (index 61)  BB 8.1% (index 95)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: COL to BOS; later reached the majors]
Chris Narveson | 30 Mar 2005 (offseason before 2005) | stats era
  identity: the transaction file gives his id (exact) [MLB id 429780]. id given by the transaction file.
  age 23 (in whole years; birth date from: register) | pitcher (role from: lines) | bats L, throws L
  draft: 2000 June draft, round 2, pick 53 overall, out of a high school, aged 18
  experience: professional since 2000 (5 pro seasons behind him)
  minor-league record: 5 completed season(s) with a line on record; highest level with real playing time: Double-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    2004 (age 22)  Double-A         27 G  27 GS  147.2 IP  130 H  78 R  66 ER  64 BB 135 SO 12 HR | RA9  4.75  ERA  4.02 | run index 96 (earned 98)  SO 21.6% (index 110)  BB 10.2% (index 118) | also 48 PA as a hitter
    2003 (age 21)  all levels       25 G  24 GS  148.1 IP  139 H  55 R  48 ER  45 BB  99 SO 10 HR | RA9  3.34  ERA  2.91 | run index 127 (earned 122)  SO 16.1% (index 88)  BB 7.3% (index 82) | also 15 PA as a hitter
                   Double-A         10 G  10 GS   57.0 IP   56 H  21 R  19 ER  26 BB  34 SO  6 HR | RA9  3.32  ERA  3.00 | run index 131 (earned 122)  SO 13.8% (index 72)  BB 10.5% (index 117) | also 15 PA as a hitter
                   High-A           15 G  14 GS   91.1 IP   83 H  34 R  29 ER  19 BB  65 SO  4 HR | RA9  3.35  ERA  2.86 | run index 124 (earned 122)  SO 17.6% (index 98)  BB 5.1% (index 58)
    2002 (age 20)  all levels       15 G  15 GS   60.2 IP   72 H  36 R  31 ER  14 BB  52 SO  7 HR | RA9  5.34  ERA  4.60 | run index 91 (earned 86)  SO 19.5% (index 101)  BB 5.2% (index 56)
                   Single-A          9 G   9 GS   42.1 IP   49 H  24 R  21 ER   8 BB  36 SO  5 HR | RA9  5.10  ERA  4.46 | run index 89 (earned 83)  SO 19.6% (index 103)  BB 4.3% (index 50)
                   Rookie            6 G   6 GS   18.1 IP   23 H  12 R  10 ER   6 BB  16 SO  2 HR | RA9  5.89  ERA  4.91 | run index 95 (earned 93)  SO 19.3% (index 97)  BB 7.2% (index 72)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
  source hole that touches these seasons: no games by position on record before 2005: a hitter's position is not known from those seasons
```

```
[trade: SEA to BAL; later reached the majors]
Chris Tillman | 08 Feb 2008 (offseason before 2008) | stats era
  identity: the transaction file gives his id (exact) [MLB id 501957]. id given by the transaction file.
  age 19 (in whole years; birth date from: register) | pitcher (role from: lines) | bats R, throws R
  draft: 2006 June draft, round 2, pick 49 overall, out of a high school, aged 18
  experience: professional since 2006 (2 pro seasons behind him)
  minor-league record: 2 completed season(s) with a line on record; highest level with real playing time: High-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    2007 (age 19)  all levels       28 G  28 GS  135.2 IP  138 H 100 R  73 ER  61 BB 139 SO 13 HR | RA9  6.63  ERA  4.84 | run index 81 (earned 96)  SO 22.5% (index 118)  BB 9.9% (index 112)
                   High-A           20 G  20 GS  102.2 IP  107 H  79 R  60 ER  48 BB 105 SO 12 HR | RA9  6.93  ERA  5.26 | run index 82 (earned 92)  SO 22.2% (index 118)  BB 10.2% (index 113)
                   Single-A          8 G   8 GS   33.0 IP   31 H  21 R  13 ER  13 BB  34 SO  1 HR | RA9  5.73  ERA  3.55 | run index 79 (earned 107)  SO 23.4% (index 118)  BB 9.0% (index 109)
    2006 (age 18)  all levels       10 G   5 GS   30.2 IP   34 H  21 R  18 ER  20 BB  45 SO  4 HR | RA9  6.16  ERA  5.28 | run index 78 (earned 72)  SO 31.0% (index 159)  BB 13.8% (index 155)
                   Short-season A    5 G   5 GS   19.2 IP   25 H  17 R  17 ER  15 BB  29 SO  4 HR | RA9  7.78  ERA  7.78 | run index 60 (earned 49)  SO 29.9% (index 154)  BB 15.5% (index 181)
                   Rookie            5 G   0 GS   11.0 IP    9 H   4 R   1 ER   5 BB  16 SO  0 HR | RA9  3.27  ERA  0.82 | run index 174 (earned 562)  SO 33.3% (index 170)  BB 10.4% (index 102)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
```

```
[trade: TEX to COL; never reached the majors]
Chad Tracy | 05 Jan 2012 (offseason before 2012) | stats era
  identity: by name in the register, confirmed by the clubs he played for [MLB id 501913]. played for an affiliate of the club he left and the club he joined.
  age 26 (in whole years; birth date from: register) | hitter, 1B (role from: lines; position from: games by position before the date) | bats R, throws R
  draft: 2006 June draft, round 3, pick 88 overall, out of a four-year college, aged 20
  experience: professional since 2006 (6 pro seasons behind him)
  minor-league record: 6 completed season(s) with a line on record; highest level with real playing time: Triple-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)
  completed seasons:
    2011 (age 25)  Triple-A        134 G 602 PA 526 AB 136 H 32 2B  2 3B 26 HR  55 BB 104 SO 13 HBP  8 SF  4 SB | OBP .339 SLG .475 | OPS index 98  SO 17.3% (index 100)  BB 9.1% (index 96)
    2010 (age 24)  all levels       79 G 328 PA 284 AB  74 H 14 2B  1 3B 17 HR  35 BB  53 SO  4 HBP  4 SF  5 SB | OBP .346 SLG .496 | OPS index 112  SO 16.2% (index 94)  BB 10.7% (index 118)
                   Triple-A         78 G 325 PA 281 AB  74 H 14 2B  1 3B 17 HR  35 BB  52 SO  4 HBP  4 SF  5 SB | OBP .349 SLG .502 | OPS index 114  SO 16.0% (index 94)  BB 10.8% (index 119)
                   Rookie            1 G   3 PA   3 AB   0 H  0 2B  0 3B  0 HR   0 BB   1 SO  0 HBP  0 SF  0 SB | OBP .000 SLG .000 | OPS index -100  SO 33.3% (index 143)  BB 0.0% (index 0)
    2009 (age 23)  Double-A        136 G 594 PA 535 AB 149 H 32 2B  1 3B 26 HR  46 BB 103 SO  3 HBP 10 SF  5 SB | OBP .333 SLG .488 | OPS index 122  SO 17.3% (index 107)  BB 7.7% (index 84)
```

```
[trade: PIT to NYA; later reached the majors]
Diego Moreno | 19 Feb 2012 (offseason before 2012) | stats era
  identity: the transaction file gives his id (exact) [MLB id 514981]. id given by the transaction file.
  age 24 (in whole years; birth date from: register) | pitcher (role from: lines) | bats R, throws R
  draft: in no June draft list (signed as an amateur free agent)
  experience: professional since 2007 (5 pro seasons behind him)
  minor-league record: 5 completed season(s) with a line on record; highest level with real playing time: High-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    2011 (age 23)  all levels       41 G   0 GS   44.2 IP   36 H  20 R  18 ER  18 BB  45 SO  3 HR | RA9  4.03  ERA  3.63 | run index 114 (earned 110)  SO 23.4% (index 122)  BB 9.4% (index 114)
                   Double-A          7 G   0 GS   11.0 IP   10 H   6 R   6 ER   3 BB  14 SO  1 HR | RA9  4.91  ERA  4.91 | run index 94 (earned 83)  SO 29.2% (index 146)  BB 6.2% (index 75)
                   High-A           34 G   0 GS   33.2 IP   26 H  14 R  12 ER  15 BB  31 SO  2 HR | RA9  3.74  ERA  3.21 | run index 122 (earned 123)  SO 21.5% (index 113)  BB 10.4% (index 127)
    2010 (age 22)  all levels       35 G   0 GS   46.0 IP   24 H  12 R  11 ER   8 BB  69 SO  4 HR | RA9  2.35  ERA  2.15 | run index 192 (earned 184)  SO 39.7% (index 201)  BB 4.6% (index 55)
                   Double-A          7 G   0 GS    7.2 IP   10 H   6 R   6 ER   3 BB  12 SO  1 HR | RA9  7.04  ERA  7.04 | run index 67 (earned 60)  SO 34.3% (index 183)  BB 8.6% (index 98)
                   High-A           28 G   0 GS   38.1 IP   14 H   6 R   5 ER   5 BB  57 SO  3 HR | RA9  1.41  ERA  1.17 | run index 306 (earned 313)  SO 41.0% (index 206)  BB 3.6% (index 44)
    2009 (age 21)  all levels       20 G   0 GS   50.0 IP   33 H  17 R  14 ER  15 BB  61 SO  4 HR | RA9  3.06  ERA  2.52 | run index 147 (earned 147)  SO 30.5% (index 148)  BB 7.5% (index 94)
                   Single-A         18 G   0 GS   45.0 IP   29 H  16 R  13 ER  14 BB  57 SO  3 HR | RA9  3.20  ERA  2.60 | run index 141 (earned 143)  SO 31.5% (index 152)  BB 7.7% (index 98)
                   Short-season A    2 G   0 GS    5.0 IP    4 H   1 R   1 ER   1 BB   4 SO  1 HR | RA9  1.80  ERA  1.80 | run index 241 (earned 194)  SO 21.1% (index 103)  BB 5.3% (index 61)
```

```
[trade: NYA to CHA; never reached the majors]
Ed Ricks | 12 Dec 1977 (offseason before 1978) | pedigree era
  identity: by name in the register, confirmed by the club that drafted him [MLB id 565855]. drafted by the club he left.
  age 26 (in whole years; birth date from: register) | pitcher (role from: primary position) | bats ?, throws ?
  draft: 1972 June draft, round 6, pick 134 overall, out of a four-year college, aged 21
  experience: professional since 1972 (6 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: SLN to MIN; later reached the majors]
John Sutton | 05 Dec 1977 (offseason before 1978) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 123008]. id given by the transaction file.
  age 25 (in whole years; birth date from: register) | pitcher (role from: primary position) | bats R, throws R
  draft: not in the June draft lists; he turned professional when January and secondary drafts were still held, which the lists do not cover
  experience: professional since 1974 (4 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: LAN to OAK; later reached the majors]
German Rivera | 06 Dec 1982 (offseason before 1983) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 121246]. id given by the transaction file.
  age 22 (in whole years; birth date from: register) | hitter, position not on record (role from: primary position) | bats R, throws R
  draft: not in the June draft lists; he turned professional when January and secondary drafts were still held, which the lists do not cover
  experience: professional since 1978 (5 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: PIT to CHA; later reached the majors]
Bobby Bonilla | 10 Dec 1985 (offseason before 1986) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 111199]. id given by the transaction file.
  age 22 (in whole years; birth date from: register) | hitter, position not on record (role from: primary position) | bats S, throws R
  draft: not in the June draft lists; he turned professional when January and secondary drafts were still held, which the lists do not cover
  experience: professional since 1981 (5 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: PIT to SDN; later reached the majors]
Bip Roberts | 10 Dec 1985 (offseason before 1986) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 121280]. id given by the transaction file.
  age 22 (in whole years; birth date from: register) | hitter, position not on record (role from: primary position) | bats S, throws R
  draft: 1981 June draft, round 5, pick 117 overall, out of a high school, aged 17
  experience: professional since 1982 (4 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: NYN to BAL; later reached the majors]
Jose Bautista | 07 Dec 1987 (offseason before 1988) | pedigree era
  identity: the transaction file gives his id (exact) [MLB id 110713]. id given by the transaction file.
  age 23 (in whole years; birth date from: register) | pitcher (role from: primary position) | bats R, throws R
  draft: not in the June draft lists; he turned professional when January and secondary drafts were still held, which the lists do not cover
  experience: professional since 1981 (7 pro seasons behind him)
  pedigree era: age and pedigree only (decisions before the stats era show no season lines)
```

```
[rule 5: CHN to FLO; later reached the majors]
Adalberto Mendez | 06 Dec 2007 (offseason before 2008) | stats era
  identity: the transaction file gives his id (exact) [MLB id 458657]. id given by the transaction file.
  age 25 (in whole years; birth date from: register) | pitcher (role from: lines) | bats R, throws R
  draft: in no June draft list (signed as an amateur free agent)
  experience: professional since 2003 (5 pro seasons behind him)
  minor-league record: 5 completed season(s) with a line on record; highest level with real playing time: Double-A
  indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he walks more batters)
  completed seasons:
    2007 (age 25)  all levels       45 G   5 GS   86.2 IP   82 H  55 R  49 ER  49 BB  66 SO 16 HR | RA9  5.71  ERA  5.09 | run index 82 (earned 79)  SO 16.9% (index 88)  BB 12.6% (index 142) | also 3 PA as a hitter
                   Double-A         40 G   0 GS   59.2 IP   52 H  36 R  32 ER  33 BB  50 SO 10 HR | RA9  5.43  ERA  4.83 | run index 86 (earned 84)  SO 18.9% (index 97)  BB 12.5% (index 137) | also 3 PA as a hitter
                   High-A            5 G   5 GS   27.0 IP   30 H  19 R  17 ER  16 BB  16 SO  6 HR | RA9  6.33  ERA  5.67 | run index 74 (earned 70)  SO 12.7% (index 70)  BB 12.7% (index 152)
    2006 (age 24)  all levels       53 G   0 GS   71.0 IP   54 H  22 R  16 ER  21 BB  78 SO  4 HR | RA9  2.79  ERA  2.03 | run index 165 (earned 190)  SO 27.3% (index 142)  BB 7.3% (index 86)
                   Triple-A          2 G   0 GS    2.1 IP    2 H   2 R   2 ER   1 BB   3 SO  0 HR | RA9  7.71  ERA  7.71 | run index 64 (earned 56)  SO 33.3% (index 186)  BB 11.1% (index 126)
                   Double-A          8 G   0 GS    9.2 IP    4 H   0 R   0 ER   3 BB  11 SO  0 HR | RA9  0.00  ERA  0.00 | run index 999 (earned 999)  SO 30.6% (index 154)  BB 8.3% (index 94)
                   High-A           43 G   0 GS   59.0 IP   48 H  20 R  14 ER  17 BB  64 SO  4 HR | RA9  3.05  ERA  2.14 | run index 150 (earned 178)  SO 26.6% (index 138)  BB 7.1% (index 83)
    2005 (age 23)  all levels       48 G   0 GS   60.1 IP   64 H  34 R  31 ER  36 BB  59 SO  3 HR | RA9  5.07  ERA  4.62 | run index 95 (earned 89)  SO 21.1% (index 113)  BB 12.9% (index 153)
                   Triple-A          3 G   0 GS    3.0 IP    1 H   0 R   0 ER   1 BB   3 SO  0 HR | RA9  0.00  ERA  0.00 | run index 999 (earned 999)  SO 27.3% (index 152)  BB 9.1% (index 99)
                   High-A           23 G   0 GS   28.1 IP   37 H  24 R  21 ER  25 BB  32 SO  2 HR | RA9  7.62  ERA  6.67 | run index 62 (earned 60)  SO 21.8% (index 113)  BB 17.0% (index 209)
                   Single-A         22 G   0 GS   29.0 IP   26 H  10 R  10 ER  10 BB  24 SO  1 HR | RA9  3.10  ERA  3.10 | run index 162 (earned 138)  SO 19.7% (index 109)  BB 8.2% (index 90)
  source hole that touches these seasons: no Dominican Summer League lines before 2006 (Venezuelan: before 2005)
```

## 9. For whoever builds the rating and the cards

Things in a record that are easy to misread. The counts are over the 8,220 season lines on the stats-era records of this report.

- **The indexes do not all point the same way.** Higher is better for the player on `ops_index`, `bb_index` (a hitter's walks), `ra_index`, `era_index` and `pk_index` (a pitcher's strikeouts). Higher is WORSE on `k_index` (a hitter's strikeouts) and `pbb_index` (a pitcher's walks).
- **An index is only as good as the playing time under it.** 610 of the 4,096 lines with a hitting index rest on fewer than 20 plate appearances (829 on fewer than 50); 99 of the 4,892 with a pitching index rest on fewer than five innings (248 on fewer than 15). 48 pitching lines allowed no run at all and carry the cap, 999. Weight or shrink every index by `pa` or `outs`, and never show one without them.
- **A pitcher's batting line is not a hitter's line.** 781 pitcher-seasons carry a hitting index from a handful of plate appearances. The record keeps the numbers, because they are true. `features()` gives each season one side of the ball (`s1_pitcher` says which) and blanks the other; pitcher-seasons that still carry a batting index in `features()`: 0.
- **The Mexican League is off the ladder of levels.** 7 lines are entirely in it: `top_level` and the `*_rank` features are empty for them, which means "not on the ladder", not "level unknown".
- **A to-date line is part of a season.** `league_state()`, the route the rating is fitted on, never produces one, so a rating fitted there has never seen a part-season. After `fold_current()` the line sits where last season would, still marked `to_date`, with `season_share` beside it. Its counting numbers (games, plate appearances, home runs, innings) are for part of a season and will read as a short season unless they are scaled (section 4 has the measured sizes) or left out in favour of rates and indexes. `fold_current()` also moves the age to 1 November of that season, where `league_state()` measures it.
- **Flags that describe the source and the date, not the player, stay out of the rating**: `current_due`, `todate_ok`, `todate_partial`, `gaps`, `note`, and everything in `identity`. `features()` leaves them out.
- **"Never reached the majors" in this report means "not by February 2022"**, when the transaction file ends. That is good enough to measure outcome-blindness. It is not an outcome to fit a rating on: outcomes belong to the value files, reached through `register().bbref`.
- **Ages.** `age`, the age on each season line and the age at the draft are whole years. A birth date of 1 January is read as a birth YEAR (the project lead's decision; `age_source` then says "year only: 1 January is a placeholder"). Because ages are whole years, this changes no number on any record: a man born on 1 January has the same whole-year age all year as a man of whom only the year is known. For the record, the measurement: of the 149,828 professionals with a full birth date in the register, 463 were born on 1 January (0.31%), against 385 on 2 January and 396 on 1 July; one day in a year is 0.27%. Among the stats-era records here it is 1 of 1,731 who reached the majors and 4 of 1,261 who did not. From a birth year alone an age can be one year out. Where the two sources disagree, `age_conflict` says so.

## 10. Other checks

**Draft findings against the transaction file.** The transaction file has draft rows only for men who reached the majors, so it cannot feed a record, but it can check one. Of the 1,668 such players it shows drafted in a regular June draft before the move, the layer finds a June pick for 1,654 (99.2%); the same year in 99.2% of those and the same round in 94.7%. It finds a pick the transaction file does not have for 8 players.

**League averages.** 552 league-seasons. Non-pitchers' on-base average runs from 0.311 to 0.382 (median 0.334), slugging from 0.302 to 0.484 (median 0.380), runs per nine innings from 3.82 to 7.17 (median 4.81). By construction a league's own combined line scores exactly 100 on every index (tested in `tests/test_prospects.py`).

**The time machine.** `tests/test_prospects.py` rebuilds a sample of records inside a copy of the data in which everything dated after the decision has been destroyed: later seasons deleted from every table (lines, games by position, league totals, club lists, draft lists); every season total of the season in progress deleted or overwritten with nonsense; every dated game played on the day or after it deleted or overwritten; the register's later facts (last season, big-league seasons, a first season still ahead) removed or scrambled; every hitter's position label in the person file swapped for another at random; and the transaction file set to fail if it is opened at all. The record, the numbers handed to the rating and the printed record must all come out identical. Identification is done before the wrecking and handed in: who a man is may be settled with later seasons (section 2); what was on record about him may not. A second test points the machine at records that DO need the destroyed years and checks that it notices. With `UNDATED_TODATE` on, a machine of its own spares what that mode needs: the man's totals with the club he is leaving, and the transaction file.

**A move the transaction file may have the wrong way round.** `Identity.direction_suspect` (and the column of the same name in `universe()`) is True when the man played for the club the file says he LEFT only in the season AFTER the move: in the last completed season before it he has lines, none with that organisation, and in the first whole season after it he has a line with it and none with the club the file says he joined. The same test for every traded player, id or name: 10 of 4,094 (6 who reached the majors, 4 who did not; 10 in the stats era: Geno Morones, 1995-07-21, listed KCA to NYN; Nick Ortiz, 2000-08-11, listed KCA to NYA; Kyle Winkler, 2015-06-25, listed TBA to ANA; Nate Hyatt, 2015-01-08, listed ANA to ATL; Craig Worthington, 1994-12-05, listed CIN to PHI; Julio Santana, 2000-12-11, listed SFN to NYN; Rontrez Johnson, 2002-12-16, listed TEX to OAK; Alfredo Simon, 2006-12-07, listed TEX to PHI; Jose Capellan, 2007-12-06, listed COL to SFN; Anthony Gose, 2017-12-14, listed TEX to HOU). A stricter form, `universe().reversed`, also requires that he WAS with the joining club before the move: 1. Not every flagged move is a reversed one (a man sent back after a move that did not stick looks the same), so nothing is turned round here: the pool stage should drop these moves. Rule 5 picks are not tested.

*Built in 50 seconds.*
