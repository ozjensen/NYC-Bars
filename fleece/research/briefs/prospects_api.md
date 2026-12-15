# Minor leaguers: the record (pipeline/prospects.py) and the rating (pipeline/prospect_value.py)

## THE LEAD'S RULINGS (15 December; these are decided)
- Both modules are FINISHED and FIXED for this stage. Do not edit either. The rating is being independently
  reviewed WHILE YOU WORK: its interface (rate(), ProspectValue) will not change, but the numbers in
  constants.json["prospects"] may be refitted. So: never copy a prospect constant into your own code, and before your
  final fit and reports check whether pipeline/constants.json or pipeline/prospect_value.py changed since you
  started; if so rerun your fits, the pool and the reports once. If an import fails for a moment, wait a minute.
- A minor leaguer in a TRADE is valued with rate(state, consts) (traded=True, the default). His value enters the
  one value formula as by_year (expected wins by season from the decision season on), with the win multiplier of
  each season and the cost of a pre-arbitration / arbitration player from the control constants once he arrives.
  Say exactly how you turned by_year into (wins, cost) by season, and test it on a hand-worked case.
- "talent" neutral for a prospect in a trade = the usual TRADED minor leaguer at his level group,
  rating.comps["typical_traded"] (NOT typical_war6, which is the usual minor leaguer in the whole league and about a
  third of a traded prospect; the lead's earlier note here was wrong and the rating's reviewer caught it).
  "age" neutral = rate(..., neutral={"age"}). "risk" neutral = rate(..., neutral={"risk"}).
- THE RATING WAS REVIEWED AND FIXED ON 15 DECEMBER (after this file was first written). Read
  /tmp/claude-0/s/458394714326/scratchpad/grade_v2/RATING_CHANGES.md : it is the current truth and overrides Part 2 below wherever they differ
  (no cap on war6 any more; day and era lines in the traded reading; each trade read with numbers fitted without its
  own five-year block; a short to-date line no longer swings a rating; like_him bands rebuilt). The grade, the pool,
  the verdict bars and the reports must all have been rebuilt AFTER that change (constants.json "prospects" gained
  the keys era and traded_usual).
- KNOWN SOFT SPOT, NOT FIXABLE NOW: top-quarter traded prospects are still rated about 0.7-1.0 WAR high in 1991-2000
  and about 0.7 low in 2001-2014 (the block averages are fine). So report, for trades of a veteran for prospects,
  the share graded "yes" for the side getting the prospects by five-year period; if 1991-2000 stands out, say so.
- RULE 5 PICKS. The source lists only picks who reached the majors, so the chance cannot be tested on them. Keep the
  existing league-wide Rule 5 base value (constants "rule5"). Let the pick's own record move it by the ratio of his
  league-wide rating to the usual player of his kind (rate(..., traded=False).war6 / typical_war6), bounded, ONLY IF
  that ratio predicts what Rule 5 picks went on to deliver (test it on all picks, report the test); otherwise leave
  the base alone and use the record for the card only. 156 of 647 picks had already played in the majors: those are
  valued as big leaguers, as now.
- OUTCOMES (reveal side only): 73 traded minor leaguers have a big-league career that only the register links
  (no id in the transaction file). Any reveal or backtest code must find a minor leaguer's later career through
  prospects.resolve(...).register_key -> register().bbref, never through the transaction file's id alone.
- An unidentified name is never in a question (pool rule). Before 1 November 1990 a trade with a minor leaguer is
  not a question (pool rule), so the weak pedigree model is used only for Rule 5 cards of that era.
- No era term in the rating (1990-94 prospects are rated about 31% high and 2010-13 about 23% low on average,
  league-wide). The reviewer is looking at whether that matters; do not correct for it yourself. Report the mean
  grade "net" of prospect-for-veteran trades by five-year period so that any drift is visible.

## PART 1. THE RECORD: final interface of pipeline/prospects.py (after the review's fixes)

All in `pipeline/prospects.py` unless noted. Run from `/home/user/NYC-Bars/fleece`. Signatures are exact.

**Constants**
- `STATS_ERA_START = pd.Timestamp(1990, 11, 1)`; `FIRST_STATS`, `LAST_STATS` (1988, 2019); `FIRST_FIELDING = 2005`; `FIRST_GAMELOG = 2005`.
- `UNDATED_TODATE = False` — the owner's switch. False: an in-season decision before 2005 has no to-date line. True: his season total with the leaving organisation's clubs, withheld when the calendar cannot hold it.
- `CALENDAR` (level -> earliest (month, day) of a game), `CALENDAR_SLACK = 2`, `DAYS_PER_START = 4.0` — used only with the switch on.
- `SEASONS_SHOWN = 3`, `DRAFT_LOOKBACK = 8`, `DRAFT_KNOWN_FROM = (6, 15)`, `REAL_PA = 50`, `REAL_OUTS = 45`, `PITCHER_SHARE = 0.75`, `INDEX_CAP = 999.0`, `BASELINE_LOOKBACK = 3`, `DRAFT_PHASES_LAST = 1986`, `NAME_ONLY_HORIZON = 2021`, `CHAIN_DAYS = 400`, `CACHE_VERSION = 3`.
- `PLACEHOLDER_BIRTHDAY = (1, 1)`.
- `LEVEL_NAME`, `LEVEL_RANK` — 11 Triple-A to 16 Rookie, plus 17 foreign rookie, 19 Mexican League (off the ladder).
- `SOURCE_GAPS`, `POS_GROUP` (exact position -> "C" | "IF" | "OF"), `PERSON_FIELDS`, `PERSON_FORBIDDEN`, `HIT`, `PIT`, `STAT_COLS`.
- `TRADE_ROWS = ("T", "Tp", "Tn", "Tr", "Tv")`.
- Fixed wordings: `NO_DATES_NOTE`, `NOT_FETCHED_NOTE`, `NO_ORG_NOTE`, `NOT_PLAYED_NOTE = "has not played a professional game yet: no game on record before this date"`.
- `RECORD_KINDS = ("season lines", "has not played yet", "first season under way", "no line on record", "pedigree era", "no MLB id", "not identified")`.
- `INDEX_DIRECTION` — ops_index, bb_index, ra_index, era_index, pk_index: "higher is better"; k_index, pbb_index: "higher is worse".
- `INDEX_TIME` — ops_index, bb_index, k_index: "pa"; ra_index, era_index: "outs"; pk_index, pbb_index: "bf".

**Loaders** (zero-argument, cached, each returns a DataFrame, swappable with `setattr`)
- `register()` — key, mlbam, bbref, names, birth y/m/d, pro_first, pro_last, mlb_first, mlb_last (the last three are later facts; identity work only).
- `persons()` — mlbam, name, name_first, name_last, name_use, birth_date, bats, throws, pos.
- `draft_picks()` — year, phase, round, round_num, pick, mlbam, name, nname, school, age, school_kind, kind_source, class_kind, team_mlbam, team.
- `affiliates()` — season, club, name, level, league, league_name, org, org_code.
- `player_lines()` — traded / Rule 5 players, season totals by club: mlbam, season, club, level, league, group, age + STAT_COLS.
- `player_fielding()` — mlbam, season, club, level, league, pos, g.
- `game_files()` — mlbam, season, group, games (one row per game-by-game file).
- `game_lines()` — mlbam, season, date, club, level, league, group, game_type + STAT_COLS (one row per game day; whole season, later games included).
- `game_fielding()` — mlbam, season, date, club, level, league, game_type, pos, g.
- `league_lines()` — every minor leaguer 1988-2019, one row per (mlbam, season, level, league, group).
- `league_fielding()` — mlbam, season, level, league, pos, g (2005-2019).
- `league_baselines()` — per (season, league, level): obp, slg, k, bb, ra9, era, pk, pbb.
- `level_lines()` — whole-level parse, cross-check only.
- `season_row_positions()` — mlbam, season, sport, pos, pa. Report only; never used in a record.

**Helpers**
- `school_kind(school: str, age=None, marked_jc=frozenset()) -> tuple`
- `org_id(team) -> int | None`; `org_code(org, season) -> str | None`
- `roster_ids() -> list`; `known_gaps(seasons_wanted) -> tuple`
- `era_of(date) -> "stats" | "pedigree"`
- `position_on_record(date: pd.Timestamp) -> bool` — can a hitter's position exist on this date (2005 on)? If False, a card should leave the position line out for everyone.
- `whole_years(birth: pd.Timestamp, day: pd.Timestamp) -> int`
- `index_reading(line: Line, name: str) -> tuple` — (value, playing time, unit, direction).

**Identity** (may look at later seasons; for the pool, never for a card or the rating)
- `@dataclass Identity(name, mlbam, how, confirmed, register_key, note, n_candidates, direction_suspect=False)`, with `.resolved`. `how`: pid, register+affiliate, register+draft, affiliate, draft, register, unresolved (and "mlbam" from `league_state`).
- `resolve(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None) -> Identity` — never guesses; sets `direction_suspect` when `to_team` is given.
- `direction_suspect(mlbam, date: pd.Timestamp, from_team: str, to_team=None) -> bool` — he has lines in the last completed season, none with the leaving organisation, and in the first whole season after he has a line with it and none with the joining one.
- `looks_reversed(mlbam, date: pd.Timestamp, from_team: str, to_team) -> bool` — stricter: he was also with the joining club before.
- `universe() -> DataFrame` — name, pid, date, from_team, to_team, why, kind, mlbam, how, confirmed, register_key, note, n_candidates, direction_suspect, reversed (about 33 seconds; cached in memory only).
- `found_ids() -> list`; `gamelog_wanted() -> list` of (MLB id, season); `draft_links() -> dict`.

**Record**
- `@dataclass Line` — one level-season or a combined line: season, level, clubs, leagues; hitting g pa ab h d2 d3 hr bb so hbp sf sb; pitching pg gs outs ph r er pbb pso phr bf; obp, slg, ops_index, k_pct, bb_pct, k_index, bb_index, ra9, era, ra_index, era_index, pk_pct, pbb_pct, pk_index, pbb_index, baseline.
- `@dataclass SeasonLine(season, seasons_ago, to_date, age, total, parts, top_level, main_level, baseline_season)`, with `.is_pitcher`, `.games`.
- `@dataclass Draft(year, round, round_num, pick, phase, school_kind, age, team)` — `age` is an int; `team` is for the reveal only.
- `@dataclass Facts(mlbam, birth, birth_year, birth_source, bats, throws, primary_pos, first_pro, drafts, birth_alt=None)`.
- `@dataclass ProspectState`, fields in order: name, date, identity, era, season, in_season, age, season_age, age_source, role, role_source, position, position_source, bats, throws, draft, draft_status, times_drafted, first_pro_season, pro_seasons, lines, current, current_due, todate_ok, todate_partial, todate_note, seasons_played, last_played, career_top_level, gaps, note, season_share, age_conflict, record_kind. Properties `.resolved`, `.has_lines`.
  - `name` and `identity` are for the reveal only.
  - `age`: int, whole years on the date.
  - `position`: "P" for a pitcher; for a hitter only from games by position (`position_source == "fielding"`), else None.
  - `current`: this season to date, or None.
  - `todate_ok`: None when not due; True when a line is given; False when none can be (the note says why).
  - `todate_partial`: he also has games before the day for another club, not on the line.
  - `record_kind`: one of `RECORD_KINDS`; `note` is that kind's wording.
- `facts(mlbam, register_key=None) -> Facts`
- `build_state(name: str, identity: Identity, who: Facts, date: pd.Timestamp, done_rows: np.ndarray, current_rows, fielding: list, todate_ok=None, todate_note: str = '', era: str | None = None, todate_partial: bool = False) -> ProspectState` — pure; the one place a record is assembled.
- `dated_rows(mlbam, name: str, pid, date: pd.Timestamp, from_team: str) -> tuple` — (done, current, todate_ok, note, partial); the fifth item is now a bool.
- `record(identity: Identity, name: str, pid, date: pd.Timestamp, from_team: str, era: str | None = None) -> ProspectState` — the record of an already identified player. `from_team` decides whose games the to-date line holds, so `date` must be the day he left it.
- `state(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None, era: str | None = None) -> ProspectState` — `resolve()` then `record()`.
- `league_state(mlbam: int, season: int, era: str | None = None) -> ProspectState` — any minor leaguer as of 1 November after `season`; pass `era="stats"` for 1988-89. Never has a to-date line.
- `league_players(season: int) -> list`
- `fold_current(s: ProspectState) -> ProspectState` — the to-date line becomes the latest season (still marked to_date); age becomes the whole-year age on 1 November. Unchanged when there is no to-date line with games.
- `features(s: ProspectState) -> dict` — 152 floats, NaN for not known, nothing from identity; leaves out current_due, todate_ok, todate_partial. Keys and order unchanged by this stage.
- `describe(s: ProspectState) -> str` — plain-text record with whole-year ages and the index legend.
- For the pool only: `returned_later(name: str, pid, date: pd.Timestamp, from_team: str) -> bool` (reads a later trade row; no record calls it).
- Used only with the switch on: `joined_this_season(name: str, pid, date: pd.Timestamp, from_team: str)`, `calendar_allows(rows: np.ndarray, date: pd.Timestamp) -> bool`.
- Report only: `unplaced_rows(mlbam, season: int) -> int`.
- `main()` — writes the report.

**`pipeline/prospects_report.py`**
- `build() -> str`, `main()`, and the measurements: `coverage(state)`, `compare(a, b)`, `identity_audit(u)`, `draft_check(u, states)`, `line_crosscheck()`, `baseline_drift()`, `school_check()`, `birth_check()`, `position_labels()`, `label_check()`, `gamelog_check(recs, states)`, `undated_check(recs, states)`, `elsewhere_check(recs, states)`, `row_position_check()`, `index_hazards(states)`, `birthday_check(states, made)`, `split_ids(u)`.

**`pipeline/fetch_prospects.py`** (not changed by me)
- `python -m pipeline.fetch_prospects --only register|drafts|teams|people|seasons|roster|gamelogs`; `gamelog_file(pid, season, group)`, `gamelog_keys()`, `fetch_gamelogs(force)`, `FIRST_GAMELOG`.

**`tests/test_prospects.py`** (reusable by the integration stage)
- `wrecked_tables(date, leaving, links, seed=0) -> {loader name: table}` — destroys everything after the date and plants fake games on and after the day.
- `Wrecked(tables, keep_transactions=False, until=None)` — context manager; by default the transaction file fails when opened; with `until` it is kept up to that day.
- `PLANTED` (counter of planted rows), `SAMPLE` (89 fixed decisions).

### Final numbers of the record layer

All from `reports/prospects_data.md` as regenerated by the final code (739 lines, built in 50 seconds), except where a scratch script is named.

**Who the game can ask about**
- 4,094 minor leaguers: 3,447 in trades, 647 Rule 5 picks.
- 4,075 identified (99.5%); 19 stay unknown; 163 rest on a name alone.
- Name-only method on the 2,345 known ids: right 1,959 of 1,961 (99.90%).

**Stats era (from 1 Nov 1990; 3,002 minor leaguers)**
- At least one completed-season line: 98.5%. Age (whole years): 99.7%. Draft finding: 99.6%.
- Full record: 99.4%, counting the 11 "has not played yet" records.

**Outcome-blindness: share with a full record**

| | Later reached the majors | Never did | Gap |
|---|---|---|---|
| Stats era, full record | 99.6% of 1,731 | 99.1% of 1,271 | 0.5 points |
| ... with a season line | 99.5% | 98.3% | 1.2 |
| ... "has not played yet" | 0.1% (1) | 0.8% (10) | -0.7 |
| Pedigree era | 100.0% of 614 | 28.0% of 478 | 72.0 points |

- 18 stats-era records fall short of full: 7 of men who made it, 11 of men who did not.
  - Never: 10 not identified, 1 with no MLB id.
  - Made: 3 "first season under way" (moved during their first season before 2005), 3 with no line on record, 1 hitter with no games by position.

**Full record by five-year period (made / never)**

| Decisions | Made | Never |
|---|---|---|
| Nov 1990-94 | 100.0% of 185 | 99.1% of 107 |
| 1995-99 | 99.6% of 242 | 98.6% of 219 |
| 2000-04 | 98.6% of 286 | 97.6% of 211 |
| 2005-09 | 99.6% of 262 | 99.5% of 192 |
| 2010-14 | 100.0% of 302 | 100.0% of 180 |
| 2015 to Oct 2019 | 99.8% of 404 | 99.7% of 302 |
| Nov 2019 on | 100.0% of 50 | 100.0% of 60 |

**This season to date (1,373 identified in-season moves)**
- 2005 on: 823 of 823 have a line.
  - 741 with games and nothing elsewhere.
  - 64 empty.
  - 16 with games and marked partial; 2 empty and marked partial.
- Before 2005: 549 not shown (no game dates), 1 with no MLB id.
- Game logs: 3,541 files for 1,361 player-seasons. Whole-season dated games equal the service's season total in 1,000 of 1,000 cases; no 2005-on season total lacks dated games.
- Reviewer's own logs (`fix2/verify_gamelog2.out`): 729 of 729 lines exact.
- With the switch on, 544 of the 549 earlier records would show a season total (504 with games); 5 are withheld by the calendar; 3 trade-backs would have to be dropped by the pool.

**Position (traded hitters only, `fix2/cases.py`)**

| | Made | Never |
|---|---|---|
| Dates where position can be on record: has one | 99.3% of 299 | 99.0% of 293 |
| ... catcher | 14.7% | 11.6% |
| ... infield | 51.2% | 49.8% |
| ... outfield | 33.4% | 37.5% |
| Earlier dates: has one | 0% of 206 | 0% of 232 |

- Among all traded players, "OF" now appears on 7.8% of made and 8.7% of never (the reviewer measured 5.5% against 9.5% with the label).
- Positions taken from the person-file label: 0.

**Other**
- `direction_suspect`: 10 moves (6 made, 4 never), all in the stats era. Strict form: 1 (Nate Hyatt).
- Birth dates: 5 stats-era records are 1 January placeholders; 30 have two sources that disagree, 11 by more than half a year.
- Two routes to a record agree in 1,617 of 1,619 offseason cases (99.88%).

**Tests and time machines**
- 64 tests pass (66 seconds on a quiet machine).
- Planted-game check over every in-season record from 2005 on (`fix2/planted_all.out`): 823 records, 364 dates, 79,720 planted rows, 0 changed.
- Reviewer's time machine on the final build (`fix2/verify_timemachine_v5.out`): 97 of 97 identical.

### Open points of the record layer (for the pool, the cards and the rating)

- POOL STAGE: drop the 10 moves whose identity is direction_suspect (listed in the report, last section). The flag also catches moves that did not stick, so do not reverse them.
- POOL STAGE: 18 in-season records are todate_partial (10 made it, 8 did not): the line leaves out games before the day for another club. Best kept out of the questions. Twelve are a late date in the transaction file; Gose 2010-07-29 and Castillo 2016-08-01 were moved twice within days and show an empty line.
- YOUR CALL: I followed 'leaving organisation's clubs only' to the letter. A slightly wider rule (count every game up to his last game for the leaving club) would give back the earlier games of Collins 2010, Smith 2017, Joe 2017 and Connell 2018 without letting in the 12 late-date games. It is about ten lines; say if you want it.
- OWNER'S CALL, before 2005: 550 in-season records show completed seasons only. UNDATED_TODATE = True brings totals back for 544 of them; the calendar proves 5 impossible and the rest cannot be checked. With the switch on, the pool must drop the 3 trades returned_later() finds, because a record no longer does.
- OWNER'S CALL, pedigree era: unchanged and still large (100.0% of those who made it against 28.0% of those who did not have a full record). Code cannot close it.
- 'First season under way': 3 records (all men who made it) of players moved during their first season before 2005. They have no completed season and no dated games, and cannot say 'has not played yet'. Not counted as full; the pool may drop them or give them a card of their own.
- Hitters before 2005 dates have no position at all (206 made, 232 never among traded hitters). Cards should leave the position line out for every hitter where position_on_record(date) is False.
- CARDS AND RATING: 'has not played yet' needs a card of its own kind and a value from age and pedigree alone (11 records).
- RATING, not fixed in this layer because it belongs to the fit: a folded in-season line reads as a short season and league_state() never produces one; a to-date line is indexed against last year's league; many indexes rest on tiny playing time (use index_reading or weight by pa / outs); take outcomes from the WAR files through register().bbref, not from whether the file gives an id.
- Number of season lines still differs at equal experience (reviewer: 95.7% against 88.7% have three lines at 4 completed seasons). No data cause found; do not let 'a season is missing' carry weight.
- Split careers stay split (Juan LeBron under ids 435875 and 150238). Not fixable from the sources without guessing.
- direction_suspect and looks_reversed can only see seasons from 1988, so no pedigree-era move is ever flagged.
- Not rerun: the 31-minute full time machine (FLEECED_LEAK_FULL=1). It now also plants games, so it will take longer. Worth one run before integration.
- CLAUDE.md is out of date in one place I may not edit: 'Holes' still says a hitter's position before 2005 is shown as C / IF / OF. It is now not shown at all.
- tests/test_no_leak.py and tests/test_roster.py no longer conflict with this layer over later transactions: a record reads none. The existing World still does not wreck the prospect tables; wrecked_tables() and Wrecked can be reused.
- Unchanged from before: 163 name-only identities, 19 unresolved names, draft lists cover June only, source holes (1989, 1992, summer leagues, 2020), no park adjustment, MLB stats-service licensing is the owner's decision.


## PART 2. THE RATING: the finisher's final report on pipeline/prospect_value.py

## summary

The prospect rating is finished and the overshoot at the top is fixed. All 16 tests pass in about 95 seconds, and research/prospects.md was regenerated from the final fit. That report confirms the constants on disk are the ones the run fits and that the two players rated by hand in section 3 come out the same as rate().

What this run did (earlier finishers had already moved to cohort folds, added the calibration tables and a cap, and refitted on the final data layer):

1. **League-wide calibration by band, out of sample, on the final fit.** Every top band agrees with what it delivered within 0.9 standard errors:
   - top 0.1%: rated 11.70, delivered 12.78
   - top 1%: 5.78 vs 5.90
   - top 5%: 2.86 vs 2.90
   - top 10%: 1.95 vs 1.97
   Further down, the worst bands are off by 1.9 and 2.1 standard errors (top 10–25%: 0.45 vs 0.41; bottom half: 0.02 vs 0.03).

2. **The overshoot was still there for traded players, and is now fixed.** The previous run capped the traded reading's value if he arrives at 3.93. That made the chance alone decide the order at the very top. Out of sample, the top 1% of traded prospects were rated 3.85 and delivered 1.43, and the twenty highest-rated averaged 3.8 against 1.5.
   - I tested capping value-if-arrived against capping the expected rating (war6), out of fold by blocks of decision seasons. Capping war6 won on every measure: squared error 18,079 vs 18,162, correlation 0.260 vs 0.250.
   - The cap now sits on war6 at 3.22: what the tenth of traded prospects rated highest actually delivered, never-arrived counted as zero. Where the cap binds, the value is lowered to cap ÷ chance, so war6 = p_reach × war6_if_reached still holds.
   - After the refit, every traded band is within 1.3 standard errors: top 1% rated 3.54 vs 2.86 delivered (18 trades), top 5% 3.06 vs 3.03, top 10% 2.70 vs 3.00.
   - The twenty highest-rated traded prospects now average 3.5 against 2.6 delivered (was 3.8 against 1.5). The highest rating any traded prospect gets is 3.6.
   - This changed read_traded in pipeline/prospect_value.py and fit_traded_one in pipeline/fit_prospects.py. Constants were refitted with `python -m pipeline.fit_prospects` (1 minute 40 seconds).

3. **rate() checks.** The tests confirm 2,000 ratings run in under 20 seconds with identical repeat results. Every one of the 4,094 players in the universe gets finite, non-negative outputs, by_year adds up to war6, and typical_war6 (the neutral "usual player of his kind" value) is filled in. The neutralisations behave, and the module imports only prospects.

4. **Tests and report fixes.** Three tests now limit the "value if he arrives" monotonicity checks to players below the cap. I repaired research/prospects.py, which crashed or was out of date in four places:
   - a function call that no longer matched the fit's return values (the pedigree out-of-fold step)
   - calls to as_traded(), which the previous run had removed
   - a constants check that falsely said "rerun the fit" because of fourth-decimal rounding
   - leftover wording from the old design

   I added the band tables for traded players (6b), a new 10d (the twenty highest by the traded reading), and a hand-rated example that walks through the cap.

I did not change prospects.py and found no new defect in it.

## files_changed

[
 "/home/user/NYC-Bars/fleece/pipeline/prospect_value.py",
 "/home/user/NYC-Bars/fleece/pipeline/fit_prospects.py",
 "/home/user/NYC-Bars/fleece/pipeline/constants.json",
 "/home/user/NYC-Bars/fleece/research/prospects.py",
 "/home/user/NYC-Bars/fleece/research/prospects.md",
 "/home/user/NYC-Bars/fleece/tests/test_prospect_value.py",
 "/home/user/NYC-Bars/fleece/data/derived/prospect_model/ (cached training and pedigree tables, unchanged this run)",
 "/tmp/claude-0/s/458394714326/scratchpad/prospect_model/PROGRESS.md"
]

## api

pipeline/prospect_value.py (decision side; imports only pipeline.prospects):

rate(state: prospects.ProspectState, consts: dict, neutral: frozenset = frozenset(), traded: bool = True) -> ProspectValue

@dataclass(frozen=True) class ProspectValue:
- war6: float — expected WAR over his first six big-league seasons, zero if he never arrives
- p_reach: float — chance he reaches the majors
- war6_if_reached: float — war6 = p_reach × war6_if_reached
- years_to: float — expected seasons from the decision season to his debut season (0 = that season)
- by_year: tuple — 12 floats: war6 spread over the decision season and the eleven after; they add up to war6
- model: str — "stats" or "pedigree"
- comps: dict
  - rule: "stats" | "pedigree" | "unknown"
  - basis: which rule rated him, in words
  - reading: "traded" | "league"
  - level, role: stats model only
  - like_him: n, rating range, and shares who reached the majors, became regulars (6 or more WAR over six seasons) and became stars (15 or more)
  - movers: the top three groups of facts moving him away from the usual player at his level, each as factor, times, direction
  - typical: what, war6, p_reach, war6_if_reached
  - in_season
- typical_war6: float — the same rating for the usual player of his kind (his role and level; pedigree: the usual professional), same day, same reading, same switches

neutral:
- "age": as if he were the usual age for his level (pedigree model: the usual age for his experience)
- "risk": certain to arrive (p_reach = 1, so war6 = war6_if_reached)

traded:
- True (default): the reading fitted on all trades, with the war6 cap
- False: the league-wide rating, for Rule 5 picks and anyone not in a trade

Helpers: calibrate(p, value, cal), read_traded(p, value, t), lift_in_season(...), spread(war6, years, table), as_rated(state). Constants: REGULAR_WAR6 = 6.0, STAR_WAR6 = 15.0, SPREAD = 12.

Fitting side: `python -m pipeline.fit_prospects` (about 1 minute 40 seconds, deterministic) writes constants.json["prospects"] (calibration, comps, fitted_on, in_season, pedigree, shape, spread, stats, traded, unknown, usual) and ["_prospects_report"] through fit.save(). `python -m research.prospects` (about 80 seconds with the cached tables) rewrites research/prospects.md.

## model

war6 = chance × value-if-he-arrives, each a score added up line by line from the record on the day, with separate tables for hitters and pitchers. Chance = 1/(1+e^-score); value = e^score. A third score gives expected seasons until he arrives.

The lines:
- starting number for his level last season (the highest level with real playing time)
- years older or younger than the usual age for that level (Triple-A 25, Double-A 24, High-A 23, Single-A 22, Short-season A 21, Rookie 20, Foreign rookie (summer leagues) 18, Mexican League 27)
- drafted; log(overall pick ÷ 300) × a fade that reaches zero seven years after the draft; drafted out of high school
- professional seasons beyond three
- split the season between levels
- playing time
- regressed indexes against his league over the last three seasons, weighted 1, ½, ¼ and by playing time, with league-average playing time mixed in:
  - hitters: OPS (300 PA mixed in), strikeouts (100 PA), walks (150 PA), plus HR and SB per (PA + 100)
  - pitchers: runs (450 outs), strikeouts (150 outs), walks (200 outs), and starter share
- handedness
- position, only from games by position on record (2005 on): catcher, outfield, shortstop, centre field

Example hitter weights (chance / value):
- each year older than usual for the level: −0.490 / −0.307 (×0.61 odds / ×0.74 value)
- each 10 points of regressed OPS index: +0.340 / +0.226
- pick 30 vs pick 300 in the first winter: −0.726 × −2.30 on the chance score

The raw scores are then read through two out-of-fold tables (raw chance → chance; raw value → value). The value table stops at 12.9 WAR, what its best band delivered.

For a minor leaguer in a trade (the default), the result is read once more, with numbers fitted on all 1,784 stats-era trades:
- chance score' = 0.380 + 0.695 × chance score
- value' = e^(0.146 + 0.808 × ln value)
- war6 = chance' × value', never more than 3.22 (value' is lowered to 3.22 ÷ chance' where that binds)

Pedigree model (decisions before 1 November 1990, or no line in the last three seasons): starting score, age up to 22 and age beyond 22, experience, drafted, draft slot, high school. In the stats era, a man who has not played yet is rated on it as a first-season professional. An unidentified name gets the average traded minor leaguer: 0.95 WAR, chance 0.50. During a season there is a fitted move by level and day of the year; a this-season-to-date line exists only from 2005 on.

## accuracy

All out of sample, five blocks by cohort.

**Every minor leaguer, 1990–2013** (130,865 player-winters, 42,592 players):

| | AUC (who arrives) | correlation with war6 | WAR held by top-rated tenth |
|---|---|---|---|
| Shipped transparent model | 0.842 | 0.392 | 64% |
| Benchmark: boosted trees, chance × value | 0.852 | 0.373 | 64% |
| Benchmark: boosted trees, war6 in one step | — | 0.317 | 62% |

The transparent model gives up nothing to the benchmark, so it is the one shipped. Average rating is 0.309 against 0.308 delivered. Calibrated by tenth and by top band (top 0.1% / 1% / 5% / 10%: 11.70/12.78, 5.78/5.90, 2.86/2.90, 1.95/1.97); the worst band is the bottom half, 2.1 standard errors low.

**Pedigree model, 1969–1989** (97,540 rows): AUC 0.739, correlation 0.19, top tenth holds 38% — much weaker than the stats model's 0.84 / 0.39 / 64%.

**Traded prospects** (1,784 stats-era trades to the 2014 season, read with numbers fitted without that block of seasons):
- traded reading: average rating 0.922, delivered 0.952; correlation 0.260; every band within 1.3 standard errors (top 1%: 3.54 vs 2.86 on 18 trades; top 5%: 3.06 vs 3.03; top 10%: 2.70 vs 3.00)
- the league-wide rating on the same players is off by up to 2.6 standard errors (top 1% 7.14 vs 3.68; bottom half 0.20 vs 0.33)
- a single "traded" level adjustment is not justified: the war6-to-rating ratio is 1.11 ± 0.09, and a level shift made the squared error worse

**Gain over the flat 0.95:**
- the top-rated tenth of traded prospects produced 33% of their WAR (31% under the traded reading), the top quarter 62% (flat value: 10% and 25%)
- who arrives: AUC 0.72 (flat value: 0.50)
- squared error 6.7% lower with the traded reading
- the twenty traded prospects who went on to the most WAR were rated 1.57 on the day against 0.88 for all traded prospects

**Influence of single players:** removing any one of the twelve heaviest careers moves no rating by more than 12.9%, and the median change is 0. Removing any one trade moves the traded reading by at most about 5%.

## open_issues

[
 "At the traded cap (war6 = 3.22, the top tenth of traded prospects), war6 is flat and war6_if_reached = 3.22 / p_reach. Inside that region, 'value if he arrives' falls as the chance rises, so a 'risk'-neutral comparison there favours the riskier man. The monotonicity tests on value-if-arrived are now limited to players below the cap. war6 and p_reach stay monotone everywhere. The grade stage should know this.",
 "Top of the traded scale: the top 1% (18 trades) are still rated 3.54 against 2.86 delivered. That is within the noise but leans high; the grade should not rest on the exact size of a top prospect's number.",
 "No era term, on purpose: 1990-94 prospects are rated about 31% too high and 2010-13 ones about 23% too low on average (league-wide). The order within a season is unaffected.",
 "Rule 5 picks: the source lists only picks who reached the majors, so the chance cannot be tested on them. The report recommends valuing them with neutral={'risk'} or the market's existing Rule 5 fit. 156 of 647 picks had already played in the majors and are outside the model.",
 "The pedigree model is weak (AUC 0.74, top tenth holds 38%). Its traded reading has a slope of only 0.22 on the chance, so in that era a traded prospect was close to a coin toss whatever his pedigree. This only matters if pre-1990 trades with minor leaguers return to the pool.",
 "During a season before 2005 there is no to-date line; the rating rests on last winter's record plus a fitted move, which is large for Triple-A players (odds x0.59, value x0.74 on 1 August). The in-season moves are measured on stand-ins.",
 "From the data layer: indexes are against his league, not his park; position is known only from 2005; a line two or three seasons old is read as last season's (30 of 2,532 stats-model traded players).",
 "73 traded minor leaguers are linked to big-league careers through the register but have no id in the transaction file. The report counts their careers; any outcome code that reads only the file's ids would call them busts.",
 "research/prospects.py compares the refitted in-season moves with the stored constants to within 0.00025, because it refits from the rounded model.",
 "In research/prospects.md I fixed one cosmetic trailing comma by hand after the last regeneration. The generating code has the same fix, so the next run produces identical text.",
 "A harmless numpy RuntimeWarning (a correlation on a constant column) appears in section 2 of the report run.",
 "Wiring the rating into grade.py and cards.py is the next stage. The traded=True default and the cap are new since the draft, and the stage is due for independent review."
]
