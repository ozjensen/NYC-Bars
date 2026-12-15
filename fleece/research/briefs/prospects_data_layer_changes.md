# Prospect data layer: changes and warnings since the description was written (14 December)

An independent review of pipeline/prospects.py finished. Verdict: pass with fixes. A fixer is changing the module
WHILE YOU WORK. The module stays importable and its public names stay the same. If an import fails for a moment,
wait a minute and try again. Do not patch prospects.py yourself.

## What held up (you may rely on it)
- Clean-room rebuild of 40 records from the raw downloads: 99 completed-season lines, 20 to-date lines, 399 indexes,
  0 differences. state() and league_state() agree on 1,619 of 1,619 offseason stats-era records.
- The reviewer's own time machine: completed-season lines never change when the future is destroyed.
- Identity: 0 wrong in 28 name-only identities judged by hand.

## What is being changed now (write your code so it does not depend on the old behaviour)
1. THE "THIS SEASON TO DATE" LINE. It was the whole-season total with the leaving organisation, which in a few cases
   contains games played after the decision day. After the fix: from 2005 on it is built from dated game logs (games
   before the day only); before 2005 there is no to-date line at all (ProspectState.current is None, with a note).
   The fields todate_ok, todate_partial and current_due carry the future or will go away: NEVER use them as features.
   A rating must therefore work with completed seasons only, and may use a to-date line when one is present.
2. A HITTER'S POSITION FROM THE PERSON FILE. That label reflects his later career and differs between men who made
   it and men who did not (label-only hitters: "OF" is a never-made-it man 63% of the time). After the fix a
   position exists only where it comes from dated games by position (position_source == "fielding"); otherwise a
   hitter has no position. Treat every position whose position_source is not "fielding" as UNKNOWN in the fit and in
   rate(), today. Pitcher or hitter (role) is fine.
3. Whole-year ages; a 1 January birth date is a placeholder and means "year only".

## Warnings for the rating (binding)
- league_state() never produces a to-date line, so a fit on it cannot learn what "to_date" means. A folded in-season
  record reads as a short season (median 320 PA against 449). Fit and apply on RATES and INDEXES, with playing time
  as a weight or scaled to a full season. Use season_age, not age: fold_current() keeps the decision-day age but
  moves season_age on a year, and league_state() ages are as of 1 November.
- A to-date line is indexed against the league's LAST completed season, a completed line against its own season.
- Index directions differ: higher is better for ops_index, bb_index, ra_index, era_index, pk_index; higher is WORSE
  for k_index (hitter strikeouts) and pbb_index (pitcher walks).
- Many indexes rest on almost no playing time: of 8,764 season lines, 686 carry an OPS index on under 20 PA (up to
  471 on 1 PA), 570 OPS indexes are below 0, 51 run indexes sit at the 999 cap, 108 run indexes rest on under 5
  innings, 872 pitcher seasons carry a batting index. Shrink or weight by playing time, mask the batting block for
  pitchers. Mexican League lines have no ladder rank (NaN).
- The outcome label: "never reached the majors" in the transaction file means "not by February 2022" (Blake Perkins,
  traded 2018, debuted 2023). Take outcomes from the WAR files through register().bbref, never from whether the
  transaction file gives an id. A few careers are split across two ids (Juan LeBron: 435875 and 150238).
- Records from November 2019 on: ten men had not played a game yet (2020 minor-league season cancelled). "Has not
  played yet" is a complete record: the rating must return a sensible value from pedigree alone.
- At equal experience, men who made it have three season lines a little more often (4 completed seasons: 95.7%
  against 88.7%). The number of lines present is therefore not a clean feature: do not let "a season is missing"
  carry weight of its own.

## DONE (14 December, fixer finished). Exactly what changed in behaviour

Unchanged: every public name and signature that existed, the keys and order of `features()`, `CACHE_VERSION` (3) and
every cached table that existed. New cache files only: `data/derived/prospects/gamelogs.pkl`, `season_positions.pkl`.
Tests: 64 pass. Report regenerated: `reports/prospects_data.md`.

1. THIS SEASON TO DATE (`ProspectState.current`)
   - In-season decision, season 2005 or later: the sum of his games DATED BEFORE the decision day FOR THE CLUBS OF THE
     ORGANISATION HE IS LEAVING (`from_team`), from the game-by-game files. A game on the day itself is not counted.
     Checked against the reviewer's own logs: 729 of 729 lines equal exactly those games.
   - Games before the day for any other club are NOT on the line (13 of 823 men already have a game for the club they
     are joining dated before the file's day: the file's day is sometimes late). When such games exist,
     `todate_partial` is True and `todate_note` says on how many days (18 records). It is read from the dated games,
     nothing later.
   - In-season decision before 2005: `current` is None for everyone, `todate_ok` False, `todate_note == NO_DATES_NOTE`.
     Switch for the owner: `UNDATED_TODATE = False` (it was called UNDATED_TO_DATE for a few hours; that name is gone).
     With it on, the old season total with the leaving club comes back, minus totals the calendar cannot hold.
   - No record reads a row of the transaction file dated after the day any more. `returned_later()` still exists but
     nothing in a record calls it (it is a helper for the pool, needed only if the owner turns the switch on).
   - `current_due`, `todate_ok`, `todate_partial`, `todate_note` are KEPT as attributes. They now depend only on the
     date, the identity and games dated before the day. They are still not features (`features()` leaves them out).
   - `dated_rows()` returns `(done, current, todate_ok, note, partial)`: the fifth item is now a bool.
2. POSITION
   - A hitter's `position` exists only when `position_source == "fielding"` (games by position before the date, 2005
     on; for the season in progress only games before the day for the leaving organisation's clubs). Otherwise it is
     None and `position_source == ""`. The person-file label is never returned or printed. A pitcher is "P" (source
     "lines", or "primary position" when he has no playing time yet: that reads only "pitcher or not").
   - The position printed on each season row was tested as a dated source and turned down: from 2005 it matches games
     played (95.3% for men who made it, 95.0% for men who did not) but adds nothing; before 2005 it is a placeholder
     ("DH" on 54% of rows). `season_row_positions()` holds it for the report only.
3. AGES
   - `age` is an int: whole years on the date. `Draft.age` is an int. `fold_current()` gives the whole-year age on
     1 November of the season (the same number `league_state()` gives). `features()["age"]` is that whole number.
   - A birth date of 1 January is read as a birth year: `age_source` is then
     "register (year only: 1 January is a placeholder)". With whole-year ages this changes no number.
   - Season ages on lines for a man with only a birth year are now season minus birth year (they used the season
     file's age before).
4. "HAS NOT PLAYED YET"
   - New field `ProspectState.record_kind`, one of `RECORD_KINDS`: "season lines", "has not played yet",
     "first season under way", "no line on record", "pedigree era", "no MLB id", "not identified".
   - "has not played yet": `note == NOT_PLAYED_NOTE` (one fixed sentence), `lines == ()`, no games to date. It is a
     complete record (11 in the stats era, 9 of them from November 2019 on): rate it from age and pedigree.
   - "first season under way": moved during his first season before 2005; no completed season and no dated games
     (3 records). It cannot say "has not played yet" because he may have.
   - Old notes that changed wording: "no minor-league games on record before this date" is now NOT_PLAYED_NOTE.
5. DIRECTION
   - `Identity.direction_suspect` (new field, default False) is set by `resolve()` when the man played for the club he
     is said to leave only in the season after the move. 10 moves, all in the stats era, Nate Hyatt among them.
     `universe()` has the column too. Nothing in a record depends on it; the pool should drop those moves.
     `Identity(...)` built by hand with seven positional values still works.
6. INDEXES
   - New: `INDEX_DIRECTION`, `INDEX_TIME`, `index_reading(line, name) -> (value, playing time, unit, direction)`.
     `describe()` prints a legend saying which way each index points, on every record that has a line.
7. New helper names: `direction_suspect()`, `whole_years()`, `season_row_positions()`, `NO_ORG_NOTE`,
   `PLACEHOLDER_BIRTHDAY`, `NOT_PLAYED_NOTE`, `RECORD_KINDS`.

What this means for the rating: fit on completed seasons as before. A to-date line, when present, is now clean but
covers only the leaving club's games; if `todate_partial` is True, prefer not to use it. Treat `record_kind ==
"has not played yet"` as its own case. Use `season_age`; `age` is now a whole number.
