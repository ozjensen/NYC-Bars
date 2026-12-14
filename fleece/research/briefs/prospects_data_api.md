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