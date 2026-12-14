(This is the BUILDER'S description, handed in a few minutes ago. An independent review of the data layer is running now.)

SUMMARY
The prospect data layer is finished: every minor leaguer in a trade or Rule 5 pick now gets a dated record built only from what was on record that morning. The 51 tests pass in 40 seconds, and the report is regenerated from the final code.

I picked up the interrupted job, kept the earlier worker's structure, and changed what was wrong. What exists now:

- **Loaders**: one cached, swappable table per source, with parsed copies under `data/derived/prospects/` (deleting them only costs a re-parse).
- **Identity**: `resolve()` never guesses; 19 names stay unknown, each with a stated reason.
- **Record**: `state()` for traded players and `league_state()` for every minor leaguer both end in one pure builder, `build_state()`.
- **Report**: `python -m pipeline.prospects` writes `reports/prospects_data.md` in about 45 seconds; every number in it is computed by that run.
- **Tests**: `tests/test_prospects.py`, including a time machine of my own.

Fixes made on review that change behaviour:

- **Season totals fetched league by league.** Asked for a whole level, the MLB service merges a player's clubs across leagues into one row (7,425 of 312,667 rows, 2.4%), which bent the league averages. I downloaded 1,104 per-league files instead.
- **To-date line reads only the leaving organisation's rows.** It previously also looked at whether the player had a line with a club of unknown parent, which may date from after the move. Cost: 10 in-season records may have a short to-date line, and 3 of those are empty.
- **Trade-back guard narrowed.** A to-date line is withheld only when the player is traded back to the same club before that season ends. Three returns that happened after the season were wrongly withheld before.
- **Only trade rows of the transaction file are read for those flags.** Signings and drafts are recorded only for men who reached the majors, so reading them raised a flag for one group and never the other.
- **First professional season is date-safe.** The register knows the year a man first played even when that was still ahead of him; such a year is no longer shown.
- **Position from the person file is shown only as C / IF / OF.** The exact label gave the outcome away: the file says "OF" for 20.7% of never-made-it hitters and 2.6% of those who made it.
- **Lines are the last three calendar seasons**, not the last three seasons played.
- **A to-date line is measured against the league's last completed season**, because this season's averages were not known on the day.

The time machine rebuilds records inside a copy of the data with everything after the decision destroyed. It passes on the fixed sample of 89 records across 16 dates. I also ran it once over every identified stats-era record (2,968 records on 1,305 dates, about 31 minutes): all identical. When I broke the builder on purpose in three ways, it caught each one. A fourth mutation, counting drafts not yet held, was not caught because no sampled player was drafted after his decision date; that case has its own unit test.

No git command was run. Nothing outside the prospect files, the new test file, the report and `data/` was edited.

PUBLIC API
All in `pipeline/prospects.py` unless noted. Run from `/home/user/NYC-Bars/fleece`.

**Constants (one place each)**
- `STATS_ERA_START = pd.Timestamp(1990, 11, 1)` — the era cut-off; the only thing `era_of()` reads.
- `SEASONS_SHOWN = 3`, `DRAFT_LOOKBACK = 8`, `DRAFT_KNOWN_FROM = (6, 15)`, `REAL_PA = 50`, `REAL_OUTS = 45`, `PITCHER_SHARE = 0.75`, `INDEX_CAP = 999.0`, `BASELINE_LOOKBACK = 3`, `FIRST_FIELDING = 2005`, `DRAFT_PHASES_LAST = 1986`, `SCHOOL_AGE_HS = 18.9`, `SCHOOL_AGE_JC = 20.4`, `NAME_ONLY_HORIZON = 2021`, `CHAIN_DAYS = 400`, `CACHE_VERSION = 3`.
- `TRADE_ROWS = ("T", "Tp", "Tn", "Tr", "Tv")` — the only transaction rows the to-date flags may read.
- `LEVEL_NAME`, `LEVEL_RANK` — levels 11 Triple-A to 16 Rookie, plus ours: 17 foreign rookie, 19 Mexican League (off the ladder).
- `SOURCE_GAPS`, `POS_GROUP`, `PERSON_FIELDS`, `PERSON_FORBIDDEN`.

**Loaders** (zero-argument, `functools.lru_cache`, each returns a DataFrame, swappable with `setattr`)
- `register()` — Chadwick register: key, mlbam, bbref, names, birth y/m/d, pro_first, pro_last, mlb_first, mlb_last. The last three are later facts; only identity work reads them.
- `persons()` — mlbam, name, name_first, name_last, name_use, birth_date, bats, throws, pos. No later fact is loaded.
- `draft_picks()` — year, phase, round, round_num, pick, mlbam, name, nname, school, age, school_kind, kind_source, class_kind, team_mlbam, team.
- `affiliates()` — season, club, name, level, league, league_name, org, org_code.
- `player_lines()` — traded / Rule 5 players by club: mlbam, season, club, level, league, group, age, then counting stats.
- `player_fielding()` — mlbam, season, club, level, league, pos, g.
- `league_lines()` — every minor leaguer 1988-2019, one row per (mlbam, season, level, league, group).
- `league_fielding()` — mlbam, season, level, league, pos, g.
- `league_baselines()` — per (season, league, level): obp, slg, k, bb for non-pitchers; ra9, era, pk, pbb for pitchers. Computed in memory from `league_lines()`.
- `level_lines()` — the old whole-level parse, kept only as a cross-check.

**Helpers**
- `school_kind(school, age=None, marked_jc=frozenset()) -> (kind, source)`
- `org_id(team) -> int | None` — Retrosheet code to MLB organisation id.
- `org_code(org, season) -> str | None`
- `roster_ids() -> list`
- `known_gaps(seasons_wanted) -> tuple`
- `era_of(date) -> "stats" | "pedigree"`

**Identity**
- `@dataclass Identity(name, mlbam, how, confirmed, register_key, note, n_candidates)`, with `.resolved`. `how` is one of pid, register+affiliate, register+draft, affiliate, draft, register, unresolved.
- `resolve(name, pid, date, from_team, to_team=None) -> Identity` — may look at later seasons; never guesses.
- `universe() -> DataFrame` — all 4,094 minor leaguers with identity columns (about 33 seconds).
- `found_ids() -> list`
- `draft_links() -> dict` — draft picks filed under an id of their own, linked to their registered player.

**Record**
- `@dataclass Line` — one level-season or a combined line: hitting g pa ab h d2 d3 hr bb so hbp sf sb; pitching pg gs outs ph r er pbb pso phr bf; obp, slg, ops_index, k_pct, bb_pct, k_index, bb_index, ra9, era, ra_index, era_index, pk_pct, pbb_pct, pk_index, pbb_index, baseline; plus season, level, clubs, leagues.
- `@dataclass SeasonLine(season, seasons_ago, to_date, age, total, parts, top_level, main_level, baseline_season)`, with `.is_pitcher`, `.games`.
- `@dataclass Draft(year, round, round_num, pick, phase, school_kind, age, team)`
- `@dataclass Facts(mlbam, birth, birth_year, birth_source, bats, throws, primary_pos, first_pro, drafts)`
- `@dataclass ProspectState(name, date, identity, era, season, in_season, age, season_age, age_source, role, role_source, position, position_source, bats, throws, draft, draft_status, times_drafted, first_pro_season, pro_seasons, lines, current, current_due, todate_ok, todate_partial, todate_note, seasons_played, last_played, career_top_level, gaps, note)`, with `.resolved`, `.has_lines`. `name` and `identity` are for the reveal only.
- `facts(mlbam, register_key=None) -> Facts`
- `build_state(name, identity, who, date, done_rows, current_rows, fielding, todate_ok=None, todate_note="", era=None, todate_partial=False) -> ProspectState` — pure; the one place a record is assembled.
- `dated_rows(mlbam, name, pid, date, from_team) -> (done, current, todate_ok, why, joined)`
- `returned_later(name, pid, date, from_team) -> bool` — the one later row the builder reads.
- `joined_this_season(name, pid, date, from_team) -> yyyymmdd | None`
- `unplaced_rows(mlbam, season) -> int` — report only.
- `record(identity, name, pid, date, from_team, era=None) -> ProspectState` — the record of an already identified player; `date` must be the day he left `from_team`.
- `state(name, pid, date, from_team, to_team=None, era=None) -> ProspectState` — `resolve()` then `record()`.
- `league_state(mlbam, season, era=None) -> ProspectState` — any minor leaguer when a season was over, as of 1 November; pass `era="stats"` for 1988-89.
- `league_players(season) -> list`
- `fold_current(state) -> ProspectState` — re-expresses an in-season record the way `league_state()` does.
- `features(state) -> dict` — 150 floats, NaN for not known, nothing from identity; for an in-season record use `features(fold_current(state))`.
- `describe(state) -> str` — plain-text record.
- `main()` — writes the report.

**`pipeline/prospects_report.py`**
- `build() -> str`, `main()`, and the measurements: `coverage(state)`, `compare(a, b)`, `identity_audit(u)`, `draft_check(u, states)`, `line_crosscheck()`, `baseline_drift()`, `school_check()`, `birth_check()`, `position_labels()`.

**`pipeline/fetch_prospects.py`** (additions)
- `league_season_file(group, level, league, season)`, `league_season_keys()`, `fetch_league_seasons(force)`, `LEAGUE_INDEX`.
- `python -m pipeline.fetch_prospects --only seasons` now also fetches the per-league files.

**`tests/test_prospects.py`** (reusable by the integration stage)
- `wrecked_tables(date, leaving, links, seed=0) -> {loader name: table}`
- `Wrecked(tables)` — context manager that swaps the loaders and restores them.
- `SAMPLE` — 89 fixed decisions.

HEADLINE NUMBERS
All from `reports/prospects_data.md` as generated by the final code, except the full time-machine run, which I ran once by hand.

**Who the game can ask about**
- 4,094 minor leaguers: 3,447 in trades, 647 Rule 5 picks.
- 4,075 identified (99.5%); 19 stay unknown.
- 163 of the identified rest on a name alone and are marked unconfirmed; 101 of those have no MLB id.

**How they were identified**

| Evidence | Players |
|---|---|
| id in the transaction file | 2,345 |
| name + clubs he played for | 1,348 |
| name + club that drafted him | 204 |
| found on the clubs' affiliates | 13 |
| found in the club's draft list | 2 |
| name only, unconfirmed | 163 |

- Name-only method tested on the 2,345 players whose id is known: right 1,959 of 1,961 times (99.90%) when clubs or draft confirm; 372 left unidentified rather than guessed.

**Stats era (from 1 Nov 1990; 3,002 minor leaguers: 1,625 offseason, 1,377 in season)**
- At least one completed-season line: 98.5%.
- Exact age: 99.7%. Position: 99.1%. Draft finding: 99.6%.
- Full record: 98.6%.
- To-date line due for 1,373 in-season moves; given for 1,367 (99.6%).
  - 1,252 clean; 103 clean with no games yet; 12 clean but short.
  - 5 withheld (traded back before the season ended); 1 has no MLB id.

**Pedigree era (before 1 Nov 1990; 1,092 minor leaguers)**
- Full record (age, bats/throws, role, position, draft finding): 67.0%.

**Outcome-blindness: share with a full record**

| Era | Later reached the majors | Never did | Gap |
|---|---|---|---|
| Stats | 99.2% of 1,731 | 97.9% of 1,271 | 1.3 points |
| Pedigree | 97.7% of 614 | 27.6% of 478 | 70.1 points |

- In the pedigree era, 346 of the 360 thin records belong to men who never made it.
- Never-made-it players with a full record by period: 1969-79 1.9%; 1980-87 24.9%; 1988 to Oct 1990 77.9%; later 97.5-98.2%.

**Two routes to a record**
- `state()` and `league_state()` agree on everything compared in 1,617 of 1,619 offseason stats-era records (99.88%). The other 2 differ only in games played.

**Source cross-checks**
- Whole-level files merge clubs across leagues in 7,425 of 312,667 rows (2.4%).
- Per-league files add up to the same totals in every row except games (411 rows).
- 552 league-seasons of averages; each league's own combined line scores exactly 100.
- League averages drift from one season to the next by a median of 4.4 index points for hitting and 4.7 for runs.

**Draft**
- 66,052 June picks, 1965-2020.
- 861 picks carry an id the register does not know; 351 are linked to their player.
- Against the transaction file's draft rows: 1,654 of 1,668 found (99.2%); same round in 94.7%.
- School kind checked on 2,874 picks whose kind the list states: 97.3% right (junior college 77.8%).

**Cost of keeping pedigree-era minor leaguers out of the pool**
- 649 of 1,732 trades before the cut-off include a minor leaguer (37.5%); 204 Rule 5 picks are also dated before it.
- For comparison, 1,805 of 2,983 stats-era trades include one (60.5%).

**Tests**
- 51 pass in 40 seconds.
- Time machine over every identified stats-era record: 2,968 records on 1,305 dates, all identical (31 minutes, `FLEECED_LEAK_FULL=1`).

THE ERA CUT-OFF
`STATS_ERA_START = 1990-11-01`, one named constant; `era_of(date)` reads nothing else. I kept the earlier worker's date after measuring it.

The source holds minor-league seasons from 1988 only, and 1989 is incomplete: it has no short-season A, Rookie or South Atlantic League lines at all. Hitting rows on record:

| Season | Triple-A | Double-A | High-A | Single-A | Short-season A | Rookie |
|---|---|---|---|---|---|---|
| 1988 | 770 | 679 | 748 | 555 | 375 | 705 |
| 1989 | 770 | 698 | 705 | 303 | 0 | 0 |
| 1990 | 788 | 675 | 700 | 534 | 413 | 764 |

What a record would hold if the stats era began earlier, measured on the minor leaguers actually moved:

| Decisions | Identified | Line for that last season | Any completed line | Lines per record |
|---|---|---|---|---|
| after the 1988 season | 76 | 96.1% | 96.1% | 0.96 |
| after the 1989 season | 87 | 86.2% | 95.4% | 1.77 |
| after the 1990 season | 71 | 98.6% | 100.0% | 2.49 |

Why not 1 November 1989: the most recent season on record would then be the incomplete one. A record would say "did not play last season" about young players who did, because the missing levels are where the youngest prospects play. After the 1990 season the latest season is complete at every level.

The cost of the later date is 87 minor leaguers moved between 1 Nov 1989 and 31 Oct 1990, who get a pedigree record. The owner can move the constant; the report recomputes everything.

One later hole remains: 1992 has no Carolina League or Florida State League lines (201 High-A hitting rows against 694 in 1991). After the 1992 season, 87.1% have a line for that season. The record carries this in `gaps`; it is not a reason to move the cut-off.

OPEN ISSUES AND NOTES FOR LATER STAGES
- OWNER'S CALL, pedigree era: before 1 Nov 1990 a full record goes to 97.7% of players who reached the majors and 27.6% of those who never did, and code cannot close that gap. Either keep those minor leaguers out of the pool (649 of 1,732 trades and 204 Rule 5 picks dated before the cut-off) or show a fixed short card every identified player can fill. A card whose completeness varies from man to man must not happen.
- INTEGRATION, identity: `resolve()` uses later seasons on purpose, so `state()` cannot pass a time machine. The pool stage should call `resolve()` once, store the Identity with the move, and have grade and cards call `record(identity, ...)`. Nothing from `state.identity` or `state.name` may reach a card or the rating; `features()` already leaves them out.
- INTEGRATION, trade-backs: `returned_later()` reads later trade rows, and `tests/test_no_leak.py` and `tests/test_roster.py` both delete later transactions. The 5 stats-era trades it flags must stay out of the pool, or those tests will see a to-date line appear in the wrecked copy. Only Mike Ziegler 2005 already carries the `void` flag; the others are David Cortes 1998, Mike Gonzalez and Anastacio Martinez 2003, and Luis Castillo 2016.
- INTEGRATION, time machine: the existing World does not wreck the prospect tables. `wrecked_tables()` and `Wrecked` in `tests/test_prospects.py` can be reused. Each wreck costs about 1 second of index rebuilding, so the full no-leak run gets about 30 minutes longer.
- `record()` is only right when `date` is the day the player really left `from_team`: the to-date line is his whole season total with that organisation's clubs. A hypothetical date would include later games.
- To-date lines can be short. 10 in-season records also have a line with a club of unknown parent that is never counted (3 are empty; they are named in section 4 of the report). 12 more are marked `todate_partial` because the player joined the club by trade during the season. 103 clean lines have no games.
- A to-date line is measured against the league's previous completed season, up to 3 seasons back. That costs a median of 4.4 index points of drift and is the price of not using the future.
- Position: before 2005 the source has no games by position, so a hitter's position comes from the person file and is shown only as C / IF / OF. A man the file calls a DH gets no position: 14 who reached the majors against 1 who did not in the pedigree era, 11 against 6 in the stats era. In the pedigree era, role itself comes from that whole-career label.
- Cards: show age in whole years (some never-made-it players have only a birth year). `Draft.team`, league ids and club counts on a line could identify the club, so keep them for the reveal.
- 163 identities rest on a name alone (`confirmed = False`), nearly all before 1988, and 101 of them have no MLB id. In the known-answer test this kind of match was wrong all 12 times by construction. Two confirmed matches were also wrong in that test: Mike Adams 1971 and Tony Walker 1983, both by draft club.
- For `pipeline/moves.py` (not mine to edit): 5 bare names are probably veterans who had already played in the majors and are counted as minor leaguers: Gene Martin 1973, Luis Rosado 1985, Ricky Jones 1987, Todd Fischer 1987, Doug Johns 2000. Four from_team values are not organisations (Jalisco, Mexico City Reds, Mexico City Tigers, Union Laguna).
- Draft pedigree comes from the June lists only. January and secondary phases through 1986 are absent, so those players read "not in the June lists". 510 picks filed under an unknown id stay unlinked, and such a man reads "not drafted" although he was. School kind is reliable for high school against college, weak for junior college (77.8%), and the check covers 1998-2020 only. There is no signing bonus in the lists.
- Remaining source holes: nothing before 1988; 1989 lacks short-season, Rookie and South Atlantic League; 1992 lacks Carolina League and Florida State League; Dominican Summer League from 2006; Venezuelan 2005-2015; 2018 Mexican League missing from the season files; no 2020 season. `seasons_played` undercounts for anyone who turned professional before 1988; `pro_seasons` is the honest number.
- The games-played column is inconsistent between the service's own answers (411 and 41 rows in the cross-checks). Games are shown but never used in an index.
- Not park-adjusted: every index compares a player with his league, not his home park.
- For the rating stage: fit on `league_state(mlbam, season)` and apply to in-season records with `features(fold_current(state))`. `league_state` follows the date, so seasons 1988-89 need `era="stats"`. Outcomes can be joined through `register().bbref`. Lines are the last three calendar seasons; a missing season is "did not play" unless `gaps` lists a hole.
- Rule 5 picks in the file all later reached the majors, so their records cannot be outcome-blind as a group. This was known before and is unchanged.
- MLB stats-service licensing is still the owner's decision before launch. All access stays in `pipeline/prospects.py` and `pipeline/fetch_prospects.py`.
- Docs I may not edit are now out of date. `CLAUDE.md` "Holes" should add the South Atlantic League in 1989, the two 1992 leagues, the summer-league start years, the per-league season files and the 1 Nov 1990 cut-off. `README.md` says "about 15,000 small files"; the fetch now also pulls 1,104 per-league files.
- `licenses/chadwick_register_license.txt` appeared during the session and I did not create it; I assume another worker did.
- `universe()` takes about 33 seconds and is cached only in memory; the pool stage may want to store its result.

DECISION BY THE LEAD ON THE PEDIGREE ERA: trades dated before prospects.STATS_ERA_START that include a minor leaguer will be kept OUT of the question pool (a full record there goes to 97.7% of the men who made it and 27.6% of those who did not, so any card would give the outcome away). Rule 5 picks before the cut-off stay in, with a pedigree card. So the pedigree-only model matters for Rule 5 picks before 1 Nov 1990 and as a fallback for a stats-era player with no line; spend your effort on the stats-era model accordingly.