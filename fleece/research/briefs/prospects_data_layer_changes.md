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
