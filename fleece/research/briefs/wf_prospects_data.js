export const meta = {
  name: 'fleeced-prospects-data',
  description: 'Build the data layer that turns every traded or Rule 5 minor leaguer into a real, dated scouting record, then verify it independently',
  phases: [
    { title: 'Build', detail: 'pipeline/prospects.py: identity, draft pedigree, minor-league seasons as known on a date' },
    { title: 'Verify', detail: 'clean-room recomputation, time-machine test, identity audit, outcome-blindness check' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game: ten real front-office decisions a day (trades, free-agent signings, Rule 5
picks), shown blind with anonymous scouting cards, graded on the thought process and never on the outcome.
Project root: ${ROOT} (run Python from there: \`python -m pipeline.<name>\`). Read ${ROOT}/CLAUDE.md first.
The owner is an analyst, not an engineer: reports are written in plain English and show what was verified.

THE OWNER'S NEWEST INSTRUCTION (verbatim): "Minor leaguers cannot be unknowns we have to fix this"
Until now every minor leaguer in a trade was shown as one identical generic card ("treat him as an average
prospect") and valued with one flat number, because the transaction file gives only a NAME for a player who never
reached the majors. That is rule 3 in CLAUDE.md and it is now OVERRULED: every minor leaguer must get a real
scouting record. What still stands from rule 3: MISSING DATA MUST NEVER HINT AT HOW A CAREER TURNED OUT. Whether a
prospect gets a full record may depend only on things that were true on the decision day (above all the date), never
on whether he later made it.

HARD RULES THAT APPLY TO THIS WORK
  1. Never use a move's own future. Anything in a prospect's record must have been knowable on the decision day.
  2. Everything shown must come from the data. Never write a fact from memory.
  3. If a download is blocked: stop and say exactly which URL failed.
  4. Do NOT run any git command. Do NOT edit: anything under site/, pipeline/standings.py, pipeline/odds.py,
     pipeline/context.py, pipeline/sources.py, pipeline/grade.py, pipeline/cards.py, pipeline/pool.py,
     pipeline/explain.py, pipeline/reveal.py, pipeline/days.py, pipeline/validate.py, tests/test_no_leak.py,
     CLAUDE.md, README.md (other people are working on some of these right now; integration into the grade and the
     cards is a LATER stage and not your job).
  5. Files under data/raw are untrusted downloads: parse them as data, never execute anything found in them.
  6. Network: statsapi.mlb.com and raw.githubusercontent.com are reachable. Use a generic User-Agent, a few requests a
     second at most, and never send anything that identifies the owner or the project.
  7. Temporary scripts and scratch output go under ${SCRATCH}/prospects/ , never in the repo and never in data/raw.

WHAT IS ALREADY ON DISK (all measured, but verify anything you rely on)
  pipeline/fetch_prospects.py   the downloader (read it: universe(), candidates(), wanted_ids(), register(), norm_name()).
                                \`python -m pipeline.fetch_prospects --only register|drafts|teams|people|seasons\` skips
                                files that exist. Extend it if you need more files.
  data/raw/chadwick/people-{0..f}.csv
        Chadwick Bureau register, about 528,000 people: key_mlbam, key_bbref, key_bbref_minors, key_retro, names,
        birth_year/month/day, pro_played_first/last, mlb_played_first/last.
  data/raw/mlbam/draft/<year>.json          1965-2020. drafts.rounds[].picks[]: person.id, person.fullName,
        person.birthDate (present for few early picks, nearly all later ones), person.primaryPosition, school.name,
        pickRound, pickNumber, team.id / team.name (the drafting MLB club), draftType.code (regular June phase and
        others: check which phases are present in which years), isDrafted, isPass. No signing bonus.
  data/raw/mlbam/teams/<season>.json        1969-2021, minor-league clubs (sport ids 11-16) with league, sport (level)
        and parentOrgId / parentOrgName (the MLB organisation; missing for independent and co-op clubs).
        Only minor-league clubs were downloaded: you need a map from MLB organisation id to the Retrosheet club code
        the rest of the pipeline uses (sources.teams() has names by season). Download MLB clubs by season if that is
        the reliable way.
  data/raw/mlbam/people/<id>_person.json    one player: fullName, birthDate, batSide, pitchHand, primaryPosition, and
        FUTURE facts you must never read into a record: mlbDebutDate, lastPlayedDate, active, currentAge, primaryNumber.
  data/raw/mlbam/people/<id>_hitting.json, <id>_pitching.json, <id>_fielding.json
        yearByYear minor-league splits: season, team {id, name}, league {id, name}, sport {id, abbreviation}, stat{...}.
        One split per club; rows without a team are season aggregates. The fielding files are still arriving while you
        start (a background job is fetching them; when \`ls data/raw/mlbam/people | wc -l\` stops growing, run
        \`python -m pipeline.fetch_prospects --only people\` once more to be sure nothing is missing).
        Only players the game can ask about were fetched: 4,094 minor leaguers (3,447 in trades, 647 Rule 5 picks),
        3,591 distinct MLB ids found through the register. Players found by other means need fetching too.
  data/raw/mlbam/seasons/<group>_<level>_<season>.json.gz     group hitting|pitching|fielding, level 11..16, 1988-2019
        EVERY minor leaguer's season totals at that level (one row per player per level per season, clubs combined,
        with stat.age = his age that season, league, and a position field). A background job is finishing this
        download as you start; check that all 576 files exist before relying on them.
        Known holes, confirmed against the service itself: nothing at all before 1988; no short-season (15) or Rookie
        (16) rows for 1989; no fielding rows before 2005; no minor-league season in 2020.
  Level codes: 11 Triple-A, 12 Double-A, 13 High-A, 14 Single-A, 15 short-season A, 16 Rookie. The Mexican League is
  classed Triple-A but is independent; Rookie includes foreign summer leagues in later years. Check league ids.
  Each service response carries MLB Advanced Media's copyright line: licensing is the owner's call and is being
  flagged separately. Keep every read of these files inside pipeline/prospects.py so the source can be swapped.

HOW A MINOR LEAGUER REACHES THE GAME
  pipeline/moves.py: an Asset has kind "mlb" (played in the majors before the date), "minor" (had not) or "ptbnl"
  (player to be named: stays unknown, that is what it was). For kind "minor": pid = Lahman id if he LATER reached the
  majors, None if he never did; name; from_team and to_team (Retrosheet club codes). Rule 5 picks come from
  market.rule5_picks() (all have a pid). fetch_prospects.universe() lists them all.
`

const BUILD = `${COMMON}

YOUR JOB: build pipeline/prospects.py, the data layer. (A later stage fits a rating model on it and puts it on the
cards. Do not touch grade.py or cards.py; design the layer so those stages are easy.)

A. LOADERS. Zero-argument functions cached with functools.lru_cache, each returning a pandas DataFrame, exactly in
   the style of pipeline/sources.py and metric.player_stints(), so that the no-future-data test can later swap in a
   wrecked copy of each table. Suggested set (rename if you find better):
     register()          people in pro ball (identity work only)
     draft_picks()       one row per pick: year, phase, round, overall pick, MLB id, name, position at the draft, school
                         name, school kind (high school / four-year college / junior college / unknown: derive from what
                         the file really holds and say how reliable it is), drafting club (MLB id and Retrosheet code)
     affiliates()        season, minor-league club id, level, league, parent organisation (MLB id and Retrosheet code)
     player_lines()      (MLB id, season, club id, group) rows from the per-player files, with the counting stats
     player_fielding()   (MLB id, season, club id, position, games)
     league_lines()      (MLB id, season, level, league, group) rows from the whole-season files: every minor leaguer
     league_baselines()  per (season, league, level): league on-base and slugging for NON-PITCHERS, runs and earned
                         runs per nine innings, strikeout and walk rates. Computed from league_lines().
   Parsing 576 season files and ~14,000 player files must not be repeated on every import: cache parsed tables under
   data/derived/ (git-ignored) keyed on the raw files' sizes/mtimes, and make the cache safe to delete.

B. IDENTITY. resolve(name, pid, date, from_team) -> Identity(mlbam, how, ...).
     * pid given: Lahman id -> Baseball-Reference id (sources.people().bbref_id) -> register -> MLB id. Exact.
     * name only: register candidates of that name who were professionals that year and had no big-league time
       before it. Settle ties, and CONFIRM single candidates where the data allows, by organisation: did this
       candidate play for an affiliate of from_team's organisation in that season or the one before (from 1988 on)?
       was he drafted by that organisation in the previous eight or so drafts? A candidate who demonstrably belonged
       to a different organisation is a wrong match, not a match.
     * From 1988 on, a name the register cannot settle may be found directly among the players of from_team's
       affiliates (whole-season files give a club for one-club players; per-player files give every club). Fetch any
       newly found player's files through fetch_prospects (extend wanted_ids()).
     * Unresolved stays unresolved, with the reason. Never guess. A wrong identity puts another man's record on a card.
   Identity work may use later facts (it only answers "who was this"); the RECORD built from an identity may not.

C. THE RECORD ON A DATE. state(name, pid, date, from_team) -> ProspectState, containing only what was on record
   that morning:
     * age on the date (birth date: register first, the MLB file second; say which)
     * hitter or pitcher, and position. Position must come from data dated before the decision where such data exists
       (fielding rows from 2005; the position recorded at the draft); otherwise the file's primary position, which is
       an already-documented exception ("a not-yet-debuted player's position"). Record which source was used.
     * bats / throws
     * draft pedigree: year, round, overall pick, phase, age at the draft, school kind; or the finding that he is in
       no draft list (signed as an amateur free agent). Take it ONLY from the MLB draft lists, for everyone, so that
       players who made it and players who did not are treated identically (the Retrosheet file has draft rows only
       for players who reached the majors: do not use it here).
     * professional experience: first professional season, seasons played before the date
     * his minor-league seasons: up to the last three COMPLETED seasons before the date, most recent first, and, for an
       in-season date, this season to date. Each line: season, the levels he played at with playing time at each,
       season age, and for hitters G, PA, AB, H, 2B, 3B, HR, BB, SO, HBP, SF, SB; for pitchers G, GS, outs, H, R, ER,
       BB, SO, HR. Plus era-neutral rates measured against HIS OWN LEAGUE that season (league_baselines()):
       a hitter's OPS index = 100 x (OBP / league OBP + SLG / league SLG - 1); a pitcher's run-prevention index =
       100 x league rate / his rate; strikeout and walk rates. Not park-adjusted: say so wherever it is described.
       When a man played at several levels in a season keep the parts AND a combined line (playing-time-weighted).
     * "This season to date" is the hard part. The source has season totals per CLUB, not per day. A split with an
       affiliate of the organisation he is LEAVING, in the season of the move, was necessarily compiled before the move,
       so those splits are his season to date. Splits that season with any other organisation are the future: never
       read them. Cases that cannot be split cleanly (he returned to the same organisation later that season; the club
       has no known parent; the organisation map is missing for that season) must be detected and flagged
       (todate_ok = False), not guessed. An offseason date has no current line; seasons after the date never appear.
     * era: "stats" if the decision is late enough for minor-league seasons to be on record, "pedigree" before that.
       This must depend ONLY on the date. Propose the cut-off from the coverage you measure (candidates: decisions
       from 1 November 1989, when two completed seasons exist) and keep it as one named constant.
     * A resolved player in the stats era with no line at all (just drafted, hurt all year) is a real state: say so,
       do not treat it as missing data.
   Split the work into a pure builder (identity facts + lines + date -> ProspectState) and the line providers, so that
   the SAME builder can also produce league_state(mlbam, season): the end-of-season record of ANY minor leaguer from
   the whole-season files. The next stage fits the rating model on every minor leaguer through league_state(), then
   applies it to traded players through state(); the two must describe the same player the same way. Check it: for
   traded players at an offseason date both routes exist; report how often age, levels, playing time and the indexes
   agree, and explain every kind of disagreement.
   Provide features(state) -> a flat dict of numbers the model stage will need (age, highest level with real playing
   time, playing time, indexes for the last seasons, draft pick, years since the draft, seasons as a pro, ...).

D. REPORT. \`python -m pipeline.prospects\` writes reports/prospects_data.md, in plain English with tables:
     * how many of the 4,094 were identified, by decade and by kind of evidence
     * for the stats era: share with at least one season line, with a to-date line where one is due, with position,
       age, draft finding
     * THE OUTCOME-BLINDNESS TABLE: every coverage number above split by "later reached the majors" / "never did"
       (pid is None). State plainly how big the gap is and what it would let a player of the game infer. (This report
       may use the outcome; pipeline/prospects.py's record-building code may not.)
     * the agreement check between state() and league_state()
     * known holes in the source and what the layer does about each
     * twenty example records picked by a fixed random seed, printed in full, for a human to eyeball
   Every number in the report must be computed by the code that writes it.

E. TESTS. tests/test_prospects.py (pytest, fast): parsing, the to-date rule, no line after the date, the forbidden
   person-file fields are never read (assert on the loader's columns), identity on a few hand-checkable cases chosen
   from the data, baselines sane (a league's playing-time-weighted mean index is 100 by construction).
   Also a time-machine check of your own: for a sample of prospects and dates, delete or scramble every row dated
   after the date (later seasons; that season's rows with other organisations) and show state() does not change.

Work method: measure before you design (look at real files), and keep notes of every surprising thing you find in the
data. When something cannot be done cleanly, say so in the report rather than papering over it.

Return: what you built, the public API with signatures, the headline numbers of the report, and every open issue or
judgement call that the owner or the next stage should know about.`

const VERIFY = (built) => `${COMMON}

YOU ARE THE INDEPENDENT VERIFIER. Someone else has just built pipeline/prospects.py (the data layer that gives each
traded or Rule 5 minor leaguer a dated scouting record), tests/test_prospects.py and reports/prospects_data.md.
Their own summary is below; treat it as a claim, not as evidence. Your job is to find what is WRONG. Do not edit
pipeline/ or tests/ files: write your own scripts under ${SCRATCH}/prospects/verify/ and report.

BUILDER'S SUMMARY
${JSON.stringify(built, null, 1)}

CHECKS (do all of them; add any others you think of)
 1. CLEAN ROOM. Without importing pipeline.prospects, write your own reader of the raw JSON for a random sample of at
    least 300 (prospect, date) pairs from fetch_prospects.universe(), spread over decades, in-season and offseason.
    Recompute age, the completed seasons that should be listed, playing time, and the to-date line from first
    principles, and compare with prospects.state(). Explain every difference.
 2. NO FUTURE. (a) Static: read the code. Does any path let a fact dated after the decision into a ProspectState
    or into features()? Look for mlbDebutDate, lastPlayedDate, active, currentAge, mlb_played_*, pro_played_last,
    career totals, "primary" position, splits from the season of the move with other organisations, seasons after
    the date, league baselines of later seasons. (b) Dynamic: build a wrecked copy of the loaders' tables where
    everything after a date is scrambled, and show state() is identical for at least 200 pairs. (c) Hunt for the
    awkward cases on purpose: a man moved twice in one season; moved back to the same organisation; moved in
    September after the minor-league season; moved in April; a player to be named; a Rule 5 pick in December.
 3. IDENTITY. Sample at least 120 name-only resolutions (players who never reached the majors) across eras and judge
    each against all the evidence you can find in the raw files: is this really the man who was with from_team's
    organisation then? Estimate the wrong-match rate with its uncertainty. Look especially at common names, fathers
    and sons, brothers, and names matched by nickname. Then sample unresolved names: could they have been resolved?
 4. OUTCOME-BLINDNESS. Recompute the report's split by "later reached the majors / never did" yourself. In the stats
    era, is there any field whose presence or absence differs between the two groups by more than a couple of points?
    Would the proposed era cut-off make card completeness depend on anything other than the date?
 5. BASELINES. Recompute a few league baselines by hand from the season files. Are pitchers' batting lines kept out of
    the hitter baseline? Do indexes average 100? Are the Mexican League and foreign rookie leagues handled sensibly?
 6. THE TWO ROUTES. Re-derive the state() versus league_state() agreement on your own sample.
 7. TESTS AND REPORT. Run pytest tests/test_prospects.py. Recompute five headline numbers of the report. Does the
    report say anything the data does not support, or state a fact from memory?
 8. ROBUSTNESS. Delete the derived cache and rebuild; call state() for every one of the 4,094: any crash, any
    impossible value (age under 15 or over 40, negative playing time, an index of infinity)?

Report every defect with: severity (blocker = a wrong or future fact can reach a card; major; minor), what is wrong,
the exact evidence (ids, dates, numbers, the command that shows it), and a suggested fix. Also list what you checked
that held up, with the numbers. Do not soften findings and do not pad them.`

const FIX = (built, review) => `${COMMON}

You built pipeline/prospects.py earlier (your summary is below). An independent verifier has now reviewed it. Fix
every blocker and major defect, and every minor one that is cheap; for anything you decide NOT to fix, say exactly why.
A defect you believe is not real must be answered with evidence, not opinion. After fixing: run
pytest tests/test_prospects.py, regenerate reports/prospects_data.md with \`python -m pipeline.prospects\`, and re-run
the verifier's own failing cases to show they now pass (its scripts are under ${SCRATCH}/prospects/verify/).
The same file restrictions apply as before.

YOUR EARLIER SUMMARY
${JSON.stringify(built, null, 1)}

THE VERIFIER'S REPORT
${JSON.stringify(review, null, 1)}

Return: each defect and what you did about it, the final public API of pipeline/prospects.py with signatures (the
next stage will be given this text and nothing else about the module, so make it complete and exact), the final
headline numbers of the report, and anything still open.`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    api: { type: 'string', description: 'public functions and dataclasses with signatures and one line each' },
    headline_numbers: { type: 'string' },
    era_cutoff: { type: 'string', description: 'the proposed stats-era cut-off and the evidence for it' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'files_changed', 'api', 'headline_numbers', 'open_issues'],
}
const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['pass', 'pass with fixes', 'fail'] },
    held_up: { type: 'array', items: { type: 'string' } },
    defects: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
          what: { type: 'string' },
          evidence: { type: 'string' },
          suggested_fix: { type: 'string' },
        },
        required: ['severity', 'what', 'evidence'],
      },
    },
    wrong_identity_rate: { type: 'string' },
    outcome_blindness: { type: 'string' },
  },
  required: ['verdict', 'held_up', 'defects'],
}
const FIXED = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    defects_handled: { type: 'array', items: { type: 'string' } },
    not_fixed: { type: 'array', items: { type: 'string' } },
    api: { type: 'string' },
    headline_numbers: { type: 'string' },
    era_cutoff: { type: 'string' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'defects_handled', 'api', 'headline_numbers', 'open_issues'],
}

phase('Build')
const RESUME = `

IMPORTANT: YOU ARE PICKING UP AN INTERRUPTED JOB
An earlier worker on this exact brief was cut off part-way by a usage limit and returned nothing. What it had written is still on disk: pipeline/prospects.py (about 1,660 lines) and edits to pipeline/fetch_prospects.py, plus any scratch scripts and outputs under ${SCRATCH}/prospects/ . Nobody has reviewed that work. Start by reading it critically against this brief: keep what is right, fix what is wrong, and finish everything that is missing (report, tests, constants, anything not yet written). Do not throw it away and start again unless you find it is built on a wrong idea, and say so if you do. Work in an order that leaves the repo importable at every step, and write files as you go, so that a second interruption loses little.
`
const FOCUS = `
BUDGET AND FOCUS (from the lead; this overrides the length of the checklist below)
Usage is limited, so spend it where an independent eye adds most. The builder's own suite (51 tests, 40 seconds)
and its full time-machine pass (2,968 records, all identical, with three planted leaks caught) are on record: rerun
the suite once, but do NOT repeat a full pass. Put your effort, in this order, into:
  1. Your OWN small time machine: 40 records on 20 dates you choose, built without the builder's helper functions.
  2. Twenty records checked by hand against the raw downloaded files (identity, age, draft, every stat line and index).
  3. Outcome-blindness: recompute the share with a full record for those who reached the majors against those who
     never did, by five-year period, from the cut-off on; and look for any FIELD whose presence or wording differs
     between the two groups (the builder found one: the exact position label).
  4. Hazards for the people who will use this next (the rating and the grade): what could they call wrongly?
Aim to finish in about fifty tool calls. A short, exact report beats a long one.
`
const built = await agent(BUILD + RESUME, { label: 'build:prospects-data', phase: 'Build', schema: BUILT })
if (!built) return { error: 'the builder returned nothing' }

phase('Verify')
const review = await agent(FOCUS + VERIFY(built), { label: 'verify:prospects-data', phase: 'Verify', schema: REVIEW })
if (!review) return { built, review: null, note: 'the verifier returned nothing: the build is UNVERIFIED' }

const needsFix = review.defects.some(d => d.severity !== 'minor') || review.verdict !== 'pass'
if (!needsFix && review.defects.length === 0) return { built, review, fixed: null }

const DECISIONS = `
DECISIONS ALREADY TAKEN BY THE PROJECT LEAD (follow them; they exist to keep this stage short and bounded)
Work budget: about 80 tool calls. After each finished item append one line to ${SCRATCH}/prospects/fix/PROGRESS.md
(what changed, which test covers it), so that a successor can pick up if you are cut off. If that file already has
entries when you start, an earlier fixer was cut off: read it and the current code, and continue; do not redo.

ANOTHER AGENT IS IMPORTING pipeline/prospects.py WHILE YOU WORK (it fits the rating on league_state()). Therefore:
keep the module importable at every save; keep every public name and signature; do NOT bump CACHE_VERSION and do NOT
rewrite the existing cached tables under data/derived/prospects/ (put new tables, such as game logs, in new cache
files). The other agent has been told what you are changing: ${SCRATCH}/prospects/DATA_LAYER_CHANGES.md . Read it,
and when you finish, append a section "DONE" to it listing exactly what changed in behaviour.

 1. The "this season to date" line (blocker).
    - From 2005 on: build it from dated game logs of the same service (the reviewer's script
      ${SCRATCH}/prospects/verify/gamelog_check.py shows the request). Count only games dated BEFORE the decision
      day, with the leaving organisation's clubs. Fetch politely (generic User-Agent, a pause between requests,
      cache every response under data/raw/mlbam/gamelogs/, list them in the manifest) for every in-season record
      from 2005 on. Where a man has no game log, there is no to-date line and the note says so.
    - Before 2005 there is no dated source: NO to-date line is shown or used. Keep the old whole-season reading
      behind one module switch, UNDATED_TODATE = False, so the owner can turn it on later; with the switch on, the
      calendar test (games no more than the calendar allows) must still apply.
    - With dated logs the trade-back guard is no longer needed: remove todate_ok and the reading of later trade
      rows. Keep the attribute names on ProspectState if removing them would break importers, but they must no
      longer depend on anything after the date; say which you kept.
    - Extend the time machine: a planted game dated after the decision day must not change any record.
    - Correct the sentence in the report and the module notes that said these lines "were necessarily compiled
      before he left".
 2. Position from the person file (major). First test the reviewer's idea: do the per-league season rows carry a
    position that is that season's position (compare with games by position where both exist, 2005 on)? If it
    agrees well and is equally present for men who made it and men who did not, use it as a dated source and name
    it in position_source. Otherwise a hitter's position exists only from dated games by position; everything
    else is "no position" (role "hitter" only). The person-file label is never shown and never returned. Rerun the
    outcome-blindness table for position and report it.
 3. "Has not played yet" (records from November 2019 on, and any other man with no game before the date) is a
    complete record with its own fixed wording, not a thin one. Report completeness by five-year period.
 4. Add Identity.direction_suspect = True when the man played for the club he "left" only in the season after the
    move (the Nate Hyatt case), so the pool stage can drop those moves. Do not reverse anything yourself.
 5. Ages are shown in whole years; a 1 January birth date is treated as year-only (age_source says so).
 6. Never print or return an index without its playing time; describe() states which way each index points.
 7. Finish with: pytest tests/test_prospects.py ; python -m pipeline.prospects (regenerates the report). Rerun only
    the reviewer's failing cases, not its whole script set.
`

phase('Fix')
const fixed = await agent(DECISIONS + FIX(built, review), { label: 'fix:prospects-data', phase: 'Fix', schema: FIXED })
return { built, review, fixed }
