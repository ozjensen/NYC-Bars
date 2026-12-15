export const meta = {
  name: 'fleeced-depth-chart',
  description: 'Rebuild every club\'s depth chart as it stood on any date, measure how much a club\'s existing depth changes what a player is worth to it, and verify independently',
  phases: [
    { title: 'Build', detail: 'pipeline/roster.py: who a club had on a date, strength by position, league ranks, value of a change' },
    { title: 'Verify', detail: 'clean-room roster check, time-machine test, refit of the study, face-validity cases' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game: ten real front-office decisions a day (trades, free-agent signings, Rule 5
picks), shown blind with anonymous scouting cards and the club's situation, graded on the thought process and never on
the outcome. Project root: ${ROOT} (run Python from there: \`python -m pipeline.<name>\`). Read ${ROOT}/CLAUDE.md first,
then pipeline/grade.py, projection.py, players.py, context.py, sources.py, metric.py and moves.py.
The owner is an analyst, not an engineer: reports are in plain English and show what was verified.

THE OWNER'S NEWEST FEEDBACK (verbatim)
"We need to improve everything. I don't love the logic and descriptions. It doesn't account for team strengths/
weaknesses when that is a component of trade. I also don't love the reasons for trades can we improve that?"

WHAT IS WRONG TODAY
pipeline/grade.py values every player against a generic replacement player: value = sum over controlled seasons of
discount^k x (projected WAR x what a win is worth to my club - cost). The club enters only through its record
(playoff odds). So a shortstop is worth the same to a club with a star shortstop as to a club with a hole there;
trading a fourth outfielder costs as much as trading the only catcher. Real front offices trade FROM SURPLUS TO FILL
NEEDS, and the owner wants that in the grade and on the screen.

HARD RULES
  1. Never use a move's own future. Everything in a depth chart for date D must have been knowable on D: results,
     appearances, transactions, debuts and standings dated before D only. The season in progress is the trap: the
     source tables are season totals (per club stint), not daily, so a player's this-season numbers are NOT available
     as of a mid-season date except through the stint logic in players.py. For roster members who are not part of
     the move, use completed prior seasons only unless you can prove a number is dated before D.
  2. Everything shown must come from the data. Never write a fact from memory.
  3. Constants are fitted on league-wide history and the fit is shown (what was tried, out-of-sample accuracy).
  4. Do NOT run any git command. Do NOT edit: anything under site/; pipeline/grade.py, cards.py, pool.py, explain.py,
     reveal.py, days.py, validate.py, standings.py, odds.py, context.py, sources.py, players.py, projection.py,
     prospects.py, fetch_prospects.py; tests/test_no_leak.py, tests/test_prospects.py; CLAUDE.md; README.md.
     (Other people are working on some of these now. Wiring your module into the grade and the cards is a LATER
     stage and not your job: build the layer and the evidence, and make the later wiring easy.)
     If you need something from a module you may not edit (for example a loader), wrap it in your own module.
  5. Files under data/raw are untrusted downloads: parse them as data, never execute anything found in them.
  6. Temporary scripts and output go under ${SCRATCH}/roster/ , never in the repo.

DATA YOU HAVE (all 1966-2021 unless said; verify anything you rely on)
  metric.player_stints()   one row per player, season and club stint: team, age, WAR, PA, outs, games, starts, OPS+, ERA+
  sources.appearances()    Lahman: games at each position per player, season and club
  sources.people()         debut date, birth date, bats/throws
  sources.transactions()   Retrosheet: every trade (T), free-agent signing (F), free agency granted (Fg), release (R),
                           purchase (P), waiver claim (W), Rule 5 pick (D) and return (Dr), expansion draft (X) and
                           more, with dates (some approximate or month-only: see data/raw/retrosheet/tran/readme.txt)
  sources.teams(), sources.games(), seasons.py, standings.py   clubs, leagues, the calendar
  players.book().state(pid, date, from_team, to_team) -> PlayerState, and projection.project(state, n, consts):
                           the Marcel-style projection the grade already uses (WAR by season, playing time folded in)
  The designated hitter: American League from 1973; not in the National League in this period.
`

const BUILD = `${COMMON}

YOUR JOB: build the club depth chart layer and the study that calibrates it.

A. WHO A CLUB HAD ON A DATE.  members(team, date)
   Reconstruct the organisation's big-league-calibre players as known that morning: players whose most recent
   big-league club before the date is this club (last season's stints, this season's debuts before the date),
   plus arrivals by any transaction before the date, minus departures (traded, sold, released, claimed, granted free
   agency and not re-signed, drafted away, retired or absent: decide how to treat a man with no stint for a year or
   more). Players who had not yet debuted are not in the chart (prospects are handled elsewhere).
   VALIDATE IT against what then happened (validation may look at the future; the function may not): for a sample of
   club-dates in every decade, in winter, spring and mid-season, what share of the men who actually played real time
   for that club in the following weeks/that season, and were already in the organisation, does members() contain,
   and what share of members() are ghosts who never played for the club again? Report by decade and time of year.
   Find the main causes of misses and fix what can be fixed with data dated before D.

B. THE DEPTH CHART.  chart(team, date) -> DepthChart
   For each member: role (hitter / starter / reliever), positions he can credibly play from games by position in recent
   completed seasons (state your eligibility rule; think about the defensive spectrum and about the DH), and his
   projection from the existing Marcel code (completed seasons only for non-moving players).
   Slots: C, 1B, 2B, 3B, SS, LF, CF, RF, DH where the league has one, five starters, a bullpen.
   Deployment: assign members to slots to maximise projected production; the bench and the sixth starter matter because
   starters get hurt. The exact weights (what share of a slot's production comes from the best man, the second, the
   third; how five rotation slots and a bullpen draw on the sorted list of arms) are CONSTANTS TO BE FITTED in part D,
   not guessed.
   For each slot and each unit (lineup, rotation, bullpen, whole club): projected value, and rank among the clubs of
   its league on that date (all clubs' charts on the same date, same method). Flag the club's clear strengths and
   clear weaknesses with a rule you state (for example top or bottom quarter of the league).

C. WHAT A CHANGE IS WORTH TO THIS CLUB.  marginal(team, date, add=[...], remove=[...]) -> a breakdown
   The change in the club's projected production when players are added and removed TOGETHER (a trade does both at
   once), for this season (the rest of it, if in season), next season and the one after, plus for each player
   added: whom he would displace and that man's projection ("replaces a 0.4-win shortstop"), and for each player
   removed: the next man up and his projection. \`add\` must accept players not in the organisation, given by player
   id (their PlayerState comes from players.book().state with the move's clubs, exactly as grade.py does it), and
   must be able to take an explicit projection for a player (a prospect or a free agent valued elsewhere).
   Also return the same change computed the OLD way (sum of the players' own projections, no depth chart) so the
   later stage can blend the two.

D. THE STUDY (research/roster.py writes research/roster.md; fitted numbers go into pipeline/constants.json under a
   new key "roster" plus "_roster_report", added through fit.save() or by a function fit.py's style would accept; do
   not disturb the other keys).
   Questions to answer with league-wide history, out of sample (fit on some seasons, test on others):
   1. Deployment weights. Regress what a club ACTUALLY got at each position/unit in season Y (WAR by position from
      stints and appearances; define it carefully and say how multi-position players are split) on the sorted
      projections of the members our chart had before the season. How much of the best man's projection shows up, the
      second man's, the third's? Same for rotation and bullpen.
   2. Persistence. Repeat for season Y+1 and Y+2 using the chart from before season Y. How fast does a chart stop
      predicting? This gives the fade: how much of a player's value to a club should run through "whom he replaces
      here" this season, next season, the one after, and from when he should be valued generically again.
   3. Does it help? Compare three predictors of a club's next-season WAR by position and in total: (a) sum of
      individual projections, (b) the depth chart with fitted weights, (c) league average. And the test that matters
      for trades: for every acquisition of an established player 1969-2019 (trade or free-agent signing), does the
      incumbent's strength at his position, known beforehand, predict how much the acquired player then played and
      produced for the new club, and how much the club's production at that position actually changed, beyond his
      own projection? Report effect sizes with uncertainty, not just significance.
   4. In-season. The same checks for a mid-season date (the rest of that season) as far as the data allows; be
      explicit about what cannot be measured because the source has no daily player data.
   Say plainly if the evidence for any part is weak. A small, honest effect is a fine result; an overfitted one is not.

E. TESTS. tests/test_roster.py (pytest, fast): the membership rules on hand-checkable cases chosen from the data;
   a trade's marginal value is zero when add == remove; adding a star at a position of strength is worth less than
   at a position of weakness, all else equal; league ranks are a permutation; and a time-machine check: for a sample
   of club-dates, build a second copy of the loader tables in which everything dated on or after the date is deleted
   or scrambled (the pattern is in tests/test_no_leak.py: World), and show chart() and marginal() are identical.

F. REPORT. research/roster.md in plain English with tables: the validation of members(), the fitted weights and
   fade with their out-of-sample accuracy, the three-way comparison, the acquisition test, the limits, and
   fifteen example charts and ten example trades (pick famous ones from reports/famous_moves.md plus a random handful
   by fixed seed) showing the club's strengths and weaknesses on the day and what the trade was worth the old way and
   the new way, so a baseball person can judge whether the new numbers make more sense. Every number is computed by
   the code that writes the report.

Performance: charts for every club in a league are needed for ranks; a full rebuild of the question pool will ask for
several thousand club-dates. Cache sensibly (in memory and, if needed, under data/derived/, safe to delete).

Return: what you built, the public API with exact signatures, the fitted constants and their accuracy, the answers to
the four study questions in one or two sentences each, and every open issue or judgement call.`

const VERIFY = (built) => `${COMMON}

YOU ARE THE INDEPENDENT VERIFIER. Someone else has just built pipeline/roster.py (club depth charts on any date and
the value of a roster change), research/roster.py with its report research/roster.md, fitted constants under "roster"
in pipeline/constants.json, and tests/test_roster.py. Their summary is below; treat it as a claim, not evidence.
Find what is WRONG. Do not edit pipeline/, research/ or tests/ files: write your own scripts under
${SCRATCH}/roster/verify/ and report.

BUILDER'S SUMMARY
${JSON.stringify(built, null, 1)}

CHECKS (do all; add your own)
 1. MEMBERSHIP, CLEAN ROOM. Without importing pipeline.roster, write your own reconstruction of who a club had on a
    date for at least 150 club-dates across decades and times of year, straight from the stints, debuts and
    transactions. Compare with roster.members(). Explain every class of difference. Then measure both against what
    actually happened afterwards (recall of real contributors, share of ghosts).
 2. NO FUTURE. (a) Read the code for any path by which something dated on or after D reaches chart() or marginal():
    this-season stints or appearances for non-moving players, a debut after D, a transaction after D, final_game or
    last season played, career totals, next season's league membership, constants are fine. (b) Run your own
    time-machine: scramble everything on or after D in the loader tables and show outputs identical for at least 150
    club-dates, in season and out. (c) Hunt awkward cases: a player traded twice in a week, month-only transaction
    dates, a club that moved or changed league, expansion years, strike years, a man who sat out a season.
 3. THE STUDY. Refit the deployment weights and the fade yourself on a different train/test split. Do you get the
    same numbers within noise? Is anything overfitted (weights that flip sign, a fade that is not monotone)?
    Recompute the acquisition test. Is the claimed effect of incumbent strength real, and is it the right size?
    Look for leakage of the outcome into the predictors.
 4. FACE VALIDITY. For twenty trades where a baseball person knows the motive was need or surplus (choose from
    reports/famous_moves.md and from the data: e.g. a contender adding a position where its incumbent projected
    worst in the league), does marginal() move the answer the right way? List the cases where it does not and why.
    Also look for absurdities: a club's chart with no catcher, a 45-year-old starter, a slot filled by a man who was
    traded away the week before, ranks that do not match the values.
 5. TESTS AND REPORT. Run pytest tests/test_roster.py. Recompute five headline numbers in research/roster.md. Does
    the report claim more than the evidence supports?
 6. SPEED AND ROBUSTNESS. Time 300 club-dates cold and warm. Delete any derived cache and rebuild. Call chart() for
    every club on 1 July and 15 December of every season 1969-2020: any crash or impossible value?

Report every defect with severity (blocker = a future fact can reach the grade, or the roster is wrong often enough to
mislead; major; minor), the exact evidence, and a suggested fix. List what held up, with numbers. No softening, no padding.`

const FIX = (built, review) => `${COMMON}

You built pipeline/roster.py and its study earlier (your summary is below). An independent verifier has reviewed it.
Fix every blocker and major defect, and every cheap minor one; for anything you decide not to fix, say exactly why,
with evidence. Then: run pytest tests/test_roster.py, re-run the study and regenerate research/roster.md, and re-run the
verifier's failing cases (its scripts are under ${SCRATCH}/roster/verify/) to show they pass. Same file restrictions.

YOUR EARLIER SUMMARY
${JSON.stringify(built, null, 1)}

THE VERIFIER'S REPORT
${JSON.stringify(review, null, 1)}

Return: each defect and what you did; the final public API of pipeline/roster.py with exact signatures (the next
stage is given this text and nothing else about the module, so make it complete); the final constants and accuracy;
the final answers to the four study questions; anything still open.`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    api: { type: 'string' },
    constants: { type: 'string' },
    study_answers: { type: 'array', items: { type: 'string' } },
    membership_accuracy: { type: 'string' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'files_changed', 'api', 'study_answers', 'open_issues'],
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
    face_validity: { type: 'string' },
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
    constants: { type: 'string' },
    study_answers: { type: 'array', items: { type: 'string' } },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'defects_handled', 'api', 'study_answers', 'open_issues'],
}

phase('Build')
const RESUME = `

IMPORTANT: YOU ARE PICKING UP AN INTERRUPTED JOB
An earlier worker on this exact brief was cut off part-way by a usage limit and returned nothing. What it had written is still on disk: pipeline/roster.py (about 940 lines) and pipeline/roster_fit.py, plus any scratch scripts and outputs under ${SCRATCH}/roster/ . Nobody has reviewed that work. Start by reading it critically against this brief: keep what is right, fix what is wrong, and finish everything that is missing (report, tests, constants, anything not yet written). Do not throw it away and start again unless you find it is built on a wrong idea, and say so if you do. Work in an order that leaves the repo importable at every step, and write files as you go, so that a second interruption loses little.
`
const FOCUS = `
BUDGET AND FOCUS (from the lead; this overrides the length of the checklist below)
Usage is limited, so spend it where an independent eye adds most. The builder's suite (44 tests) and its time
machine (162 charts and 66 trade sides rebuilt with the future destroyed, a planted leak caught) are on record:
rerun the suite once, but do NOT redo the whole study. Put your effort, in this order, into:
  1. Your OWN time machine on 30 club-dates and 20 real trades, written without the builder's test helpers.
  2. Membership by hand: 12 club-dates across eras checked against the raw transaction file and season tables.
  3. The headline finding (a hitter added where a good man already plays loses value almost one for one; nothing for
     pitchers): rebuild the acquisition test yourself from marginal() and the season tables on a fresh split. Does
     the hitter effect survive? Is the "pitchers: none" rule an artefact of how the test was built?
  4. Ten trades read as a baseball person: does the chart's story of who displaces whom make sense on the day?
  5. Hazards for the grade, which will call marginal() on thousands of trades: speed, shared cached objects, mixed
     hitter-and-pitcher packages, in-season pieces.
Aim to finish in about fifty tool calls. A short, exact report beats a long one.
`
const built = await agent(BUILD + RESUME, { label: 'build:depth-chart', phase: 'Build', schema: BUILT })
if (!built) return { error: 'the builder returned nothing' }

phase('Verify')
const review = await agent(FOCUS + VERIFY(built), { label: 'verify:depth-chart', phase: 'Verify', schema: REVIEW })
if (!review) return { built, review: null, note: 'the verifier returned nothing: the build is UNVERIFIED' }
if (review.verdict === 'pass' && review.defects.length === 0) return { built, review, fixed: null }

const DECISIONS = `
DECISIONS ALREADY TAKEN BY THE PROJECT LEAD (follow them; they exist to keep this stage short and bounded)
Work budget: about 70 tool calls. After each finished item append one line to ${SCRATCH}/roster/fix/PROGRESS.md
(what changed, which test covers it), so that a successor can pick up if you are cut off. If that file already
exists when you start, an earlier fixer was cut off: read it and the current code, and continue; do not redo.

 1. Strike calendar (blocker). NOT yours to fix in seasons.py or projection.py. The pool stage will keep in-season
    1981 (before the strike ended) and in-season 1994 decisions out of the game. Your part: say so in the module
    docstring and in research/roster.md, and make sure the study's fitted constants do not depend on in-season 1981
    or 1994 charts (they are fitted on Opening Day charts, so say that).
 2. This-season debutants (major). In an IN-SEASON chart a man with no big-league game before the season in progress
    holds no slot and adds nothing: he is listed as a member, flagged "debuted this season", never first string,
    never named as displaced or next up. No season-total row of the season in progress may be read for anyone except
    a mover's own finished stint. Fix the docstring. Extend your time machine to wreck those rows and show 0 changes.
 3. Flags and names (major). (a) A man stays at the position he played most last season unless moving him gains
    more than a set margin (fit or choose the margin; state it). (b) A position is called a WEAKNESS only if the
    best man the club has for it, wherever the deal put him, is weak; a STRENGTH only if the man holding it played
    it as a main position or for real time last season. (c) The off-position cost may depend on the pair of
    positions if the data support it cheaply; otherwise keep 0.85 and forbid moves up the defensive spectrum that
    the man has not played. Make the reviewer's cases tests: Cubs 1 July 1969 (LF with Billy Williams), Blue Jays
    27 Aug 1992 (1B with Olerud), Braves 18 July 1993 (1B, McGriff must not "displace Justice at 1B" and 1B must not
    be a strength beforehand).
 4. Idle and retired men (major). A man holds a regular place only if he played real time for a big-league club last
    season (set the floor from the data); stricter for men of 40 and over. In season, flags carry a field
    soft=True so that the screen can show them quietly. Add to every name the chart can print a field
    "printable": true only if the man is in the move, or was acquired on a dated move, or played real time last
    season. Tests from the reviewer's cases: Mets 1 July 1974 (Mays), Houston 31 July 1998 (Sid Fernandez).
    The Hundley / Piazza case (an injured regular) cannot be seen in this data: say so plainly in the report.
 5. Size of the effect (major). Use the accounting that counts both men wherever they played (the incumbent who is
    moved on is not lost wins). Set the lineup squeeze to that estimate rounded (the reviewer found about 0.65),
    and report the honest range (about a quarter to all of the chart's cost). For pitchers write "cannot be tested
    with this design, so pitchers are counted the old way", never "no cost". Keep rotation and bullpen at 0.
    OPTIONAL, only if it takes under 15 tool calls: test the squeeze IN SEASON on the newcomer's own line with his
    new club (the stint rows give it without any leak): does predicted crowding lower what he delivers for the rest
    of that season? Report whatever comes out. Add a single constant roster.in_season_share (default 0.5 unless
    that test supports another value) that scales the fit for in-season moves, and say it is a judgment call.
 6. Bare ids (major). In season, a bare player id for a mover raises a clear error unless both clubs are given;
    moving=False must be explicit for a man who did not move. Add tests.
 7. Minor ones: an unknown club code raises; clubs with no members are left out of league ranks; marginal() accepts
    also=[...] (the club's other moves of the same day, applied first) and otherwise documents the limit. Do the
    first two; do the third only if it is cheap.
 8. Add to Marginal a by-unit breakdown that a write-up can quote safely (the old number, the chart number and the
    blend for each unit), because the blended total can sit outside the range of the other two.
 9. Rerun the study ONCE at the end (python research/roster.py --save), then python -m pipeline.roster_fit, then
    pytest tests/test_roster.py. Do not rerun the reviewer's whole script set: rerun only the cases named above.
`

phase('Fix')
const fixed = await agent(DECISIONS + FIX(built, review), { label: 'fix:depth-chart', phase: 'Fix', schema: FIXED, model: 'opus' })
return { built, review, fixed }
