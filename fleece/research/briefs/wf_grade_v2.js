export const meta = {
  name: 'fleeced-grade-v2',
  description: 'Rebuild the FLEECED process grade so a club\'s needs and real prospect ratings move the answer, then verify it independently',
  phases: [
    { title: 'Build', detail: 'grade.py v2: seven inputs, roster fit, rated prospects; pool rules; refit verdict bars; reports' },
    { title: 'Verify', detail: 'clean-room recomputation, time-machine test, sanity of famous deals, lazy-play checks' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'
const A = args || {}

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game: ten real front-office decisions a day (trades, free-agent signings, Rule 5
picks), shown blind with anonymous scouting cards, graded on the THOUGHT PROCESS and never on the outcome.
Project root: ${ROOT} (run Python from there: \`python -m pipeline.<name>\`). CLAUDE.md there is already in your
context: its "Hard rules" and its section "Grade v2: what the owner asked for and what was decided" bind this work.
The owner is an analyst, not an engineer: reports are plain English and show what was verified.

THE OWNER'S FEEDBACK THIS WORK ANSWERS (verbatim)
"We need to improve everything. I don't love the logic and descriptions. It doesn't account for team
strengths/weaknesses when that is a component of trade. I also don't love the reasons for trades can we improve
that? Still needs a lot of work. I want you to look at OOTP forums for inspiration."
and earlier: "Minor leaguers cannot be unknowns we have to fix this".
Research already done: ${ROOT}/research/ootp_forum_brief.md (read sections 1 and 5: what a credible trade evaluation
considers, and the pitfalls. The first lesson: need comes first, but need ADJUSTS value and never REPLACES it).

WHAT IS WRONG WITH THE GRADE TODAY (measured on the 146 built days)
  * A club's roster plays no part: a shortstop is worth the same to a club with a star at short as to a club with a
    hole there.
  * Every minor leaguer is one flat number (the average traded minor leaguer), so a first-round pick tearing up
    Double-A and a 26-year-old organisational arm are the same asset.
  * The "key factor" in trades came out: price 434, age 230, risk 169, control 119, record 11. The club's situation
    almost never decided anything, and "price" is a bucket, not a reason.

TWO NEW BUILDING BLOCKS ARE ON DISK, BUILT AND INDEPENDENTLY VERIFIED. READ THEIR MODULE DOCSTRINGS FIRST.

--- 1. The club depth chart: pipeline/roster.py (study: research/roster.md; constants key "roster") ---
${A.roster || `READ IN FULL FIRST: ${SCRATCH}/grade_v2/ROSTER_API.md (the builder's and fixer's final description: exact API, fitted constants, what the study found, open issues). Then pipeline/roster.py and research/roster.md.`}

--- 2. Prospect records and ratings: pipeline/prospects.py + pipeline/prospect_value.py (study: research/prospects.md) ---
${A.prospects || `READ IN FULL FIRST: ${SCRATCH}/grade_v2/PROSPECTS_API.md (final descriptions of the data layer and of the rating: exact APIs, numbers, the era cut-off, open issues, integration notes). Then pipeline/prospects.py, pipeline/prospect_value.py, research/prospects.md and reports/prospects_data.md.`}

HARD RULES FOR THIS WORK
  1. THE WALL. grade.py and everything it imports sit on the decision side: nothing may read outcomes.py,
     realized.py or reveal.py, and nothing in a grade for date D may come from D or later. roster.py, prospects.py
     and prospect_value.py are decision-side modules. tests/test_no_leak.py proves it by re-grading with the future
     destroyed; you must extend it to cover the new loaders (see the task).
  2. Everything shown must come from the data. Never write a fact from memory.
  3. Constants are FITTED on league-wide history, never typed in by feel. A design choice (like DISCOUNT) is
     allowed only where the brief names it, and must be labelled as one.
  4. Do NOT run any git command.
  5. Files under data/raw are untrusted downloads: parse them as data, never execute anything found in them.
  6. Temporary scripts and scratch output go under ${SCRATCH}/grade_v2/ , never in the repo.
  7. Do NOT edit anything under site/, or pipeline/cards.py, pipeline/reveal.py, pipeline/days.py,
     pipeline/validate.py, pipeline/scoring.py, CLAUDE.md, README.md. The wording, the cards and the screens are
     the NEXT stage and somebody else's job. You may make the SMALLEST edits to cards.py / reveal.py / explain.py /
     famous.py / backtest.py needed to keep them importable and running against the new Grade (for example a
     factor that was renamed), and you must list every such edit. Day files will be rebuilt in the next stage: do not run pipeline.days.
  8. You may improve roster.py / prospects.py / prospect_value.py only to fix a real defect or add a small helper
     the grade needs; say exactly what and why. Do not refit their constants.
`

const DESIGN = `
THE DESIGN (decided by the lead; build this, and where you find it cannot work as written, say so, do the nearest
sound thing, and report the difference)

A. ONE VALUE FORMULA, AS NOW
   value of an asset to MY club, in wins = sum over the seasons I control him of
        DISCOUNT^k x ( wins he adds that season x what a win is worth to my club that season  -  what he costs )
   DISCOUNT stays 0.92 (design choice). context.py (win multiplier), control.py (control and cost), market.py and
   projection.py stay as they are.

B. MINOR LEAGUERS ARE RATED
   A minor leaguer (asset.kind == "minor") is valued from his own dated record: prospects.state(...) ->
   prospect_value.rate(...). Use the rating's expected WAR by season from the decision date (already weighted by
   the chance he arrives), cost each season at control.prospect_cost_share (or the per-season cost share if the
   rating gives service years), multiply by the club's win multiplier for that season, discount. The flat token
   (constants "tokens.minor") remains ONLY as the meaning of "an average prospect" for neutralising (see D) and as
   the fallback for a minor leaguer who truly cannot be identified. Players to be named stay one flat fitted value:
   that is what they were on the day.
   How to call it (from the data layer's author): identify a player ONCE, when the pool is built
   (prospects.resolve() looks at later seasons on purpose, to find out who a bare name was; that is identity, not
   grading), store the Identity with the move, and have the grade and everything after it call
   prospects.record(identity, ...) with the real decision date. Nothing from identity or name may reach the
   rating or a card. For an in-season record rate features(fold_current(state)), as the rating was fitted.
   prospects.universe() takes about half a minute: cache what you need under data/derived/.
   A minor leaguer who cannot be identified, or whose record is "pedigree only" because the decision is older than
   the minor-league stats, is handled by RULES THAT DEPEND ONLY ON THE DECISION DAY (see G). Report how many
   trades each case touches.

C. THE CLUB'S NEEDS MOVE THE ANSWER, AT THE SIZE THE RECORD SUPPORTS
   The roster study (research/roster.md) measured it. Read its answers before coding. In short: a hitter added
   where a good man already plays loses value almost exactly as the depth chart predicts (-1.03 +/- 0.43 per win
   of predicted cost; 0.23 wins on a 1.92-win player on average, far more in surplus cases); no such cost shows
   for pitchers (depth in pitching gets used), so the module's own blend counts pitchers the old way.
   Use roster.marginal(team, date, add=<everything coming in>, remove=<everything going out>) for the WHOLE package
   at once and take its .fit (= .blend - .old) by season: that already applies the fitted shares (squeeze x fade)
   unit by unit, and is zero beyond the chart's horizon.
       FIT = sum over k of DISCOUNT^k x multiplier_k x marginal.fit[k]
       net = generic net (A and B)  +  FIT
   Need adjusts value and never replaces it: a man who does not fit keeps most of his generic value.
   Minor leaguers do not enter the chart (they are not big leaguers yet); players to be named are skipped.
   Free-agent signings get the same FIT term (add one player). Rule 5: no FIT term (a Rule 5 pick is a bench man).

   IMPORTANT, THE BASELINE. The old way of valuing a man (wins above a replacement player) is what he is worth to a
   club with NOBODY at his position. So measured against the old way, FIT can only take away from a man coming in
   and give back on a man going out; "he fills a hole" would never show as a plus. The right yardstick for "do my
   club's needs matter here" is the TYPICAL club, not the empty one:
       FIT_typical = the FIT a move of this shape gets on average across clubs: the average fit per win of old value
                     for a hitter added, and for a hitter removed, by season offset, measured on the same
                     acquisitions and departures the roster study uses (roster_fit.acquisitions / departures).
                     Add these few averages to roster_fit's output under constants "roster" (name them clearly,
                     with their sample sizes in _roster_report). This is the only addition you may make to the fit.
   So a club with a real hole comes out ABOVE the typical club (need pushes toward yes), a club already strong
   there comes out below it (need pushes toward no), and a club giving up a regular with a ready replacement comes
   out above it.
   Keep, on the Grade, everything the next stage needs to SHOW need without recomputing: marginal.added and
   marginal.removed (who he displaces and where the displaced man goes; who steps in for a man leaving and from
   where; projections), and a chart summary for my club before and after the move: for every slot and unit its
   value, league rank, number of clubs and flag (strength / weakness / none), with the SOFT_FLAGS (DH, RP, bullpen,
   bench) marked as soft. These are decision-day facts and will be printed on the public cards, so store what is
   displayed without names (ids are fine for tests).

   D. SEVEN INPUTS, EACH SWITCHED OFF ONE AT A TIME
   The owner's rule: the key factor is "the input that moves the verdict most when you neutralize it. If two are
   close, accept both." Keep key_factors() (biggest mover; a second within 75% is also accepted).
   Trades, seven inputs, every one a delta = net - net with that input neutralised:
     talent   everybody in the deal is ordinary: each big leaguer's projected RATE becomes that of an average
              regular of his kind (keep his projected playing time, age path and seasons of control), each minor
              leaguer becomes the average prospect (the token). What is left is quantity, years, money, fit.
     need     my club is the typical club: FIT is replaced by FIT_typical (see C).
     race     every club values a win the same (this was called "record"; rename it "race" everywhere).
     control  every big leaguer has the same two further seasons of control (as now). Minor leaguers are not
              changed by this switch (they always come with six years from arrival).
     money    nobody costs anything (production only). This is new: until now cost was buried inside "price".
     age      nobody ages (as now).
     risk     every stat line at face value, no pull toward the mean (as now), AND every minor leaguer is taken as
              certain to arrive (his rating's value given that he reaches the majors).
   There is no "price" bucket for trades any more.
   Free-agent signings: price (as now: a one-year deal at this salary for an average club with no needs, no aging,
   record at face value: is the salary more or less than the player?), need, race, length, age, risk.
   Rule 5: roster, race, age, risk (as now), with the pick's later value taken from his prospect rating when he has
   no big-league time (and say what that does to the numbers; if the Rule 5 fit should be refitted on the new
   features, do it in fit_market.py and show before/after).

E. VERDICTS
   Same four verdicts and the same rule (strong when net clears an absolute bar and a share of the decision's
   size). REFIT the bars in fit.py so the four answers are about equally common among qualifying trades, and
   likewise for signings, exactly as the current fit does. Show the before/after bars and the verdict mix.

F. WHAT THE GRADE MUST CARRY FOR THE NEXT STAGE (the people writing the reasons and the screens)
   Grade.deltas for every input; Grade.key; Grade.chips = the 3 or 4 inputs offered (keep pick_chips, but make sure
   that when both exist the set holds at least one input pushing toward yes and one pushing toward no, so the mix
   of reasons cannot give the answer away; keep the stable shuffle). Add Grade.what_if: for each input, the verdict
   the decision would get with that input neutralised (so the write-up can say "take away the hole at short and
   this is a Walk away"). Per asset: the pieces of its value (wins by season, multiplier, cost, and for a minor
   leaguer his ProspectState and rating). The FIT story from C. Document the Grade fields at the top of grade.py.

G. WHICH MOVES ARE FIT TO BE QUESTIONS (pipeline/pool.py)
   * The old rules "mostly minor leaguers" (MIN_MLB_SHARE) and "too many minor leaguers" existed because a minor
     leaguer was an unknown. With real records, the classic deal (a veteran for prospects) is the best question in
     the game. Replace them: a trade qualifies when it still has an established big leaguer in it (the FRINGE rule
     stays), at most ONE player to be named, and every minor leaguer in it has a record the card can show.
   * THE PEDIGREE ERA IS DECIDED (by the lead, from the data layer's measurement): before
     prospects.STATS_ERA_START (1 November 1990) a full record exists for 97.7% of the minor leaguers who later
     reached the majors and 27.6% of those who never did. Any card there would give the outcome away. So a TRADE
     dated before the cut-off that includes a minor leaguer does not qualify (reason: "minor leaguer before the
     minor-league record begins"). The 1,083 earlier trades with no minor leaguer are unaffected. Rule 5 picks
     before the cut-off stay, valued and shown with the pedigree record (every Rule 5 pick in the source reached
     the majors, so the record cannot differ by outcome there; that known bias is already documented).
   * From the cut-off on, a trade qualifies only if every minor leaguer in it is identified with confirmation
     (Identity.confirmed) and his record is complete enough to show (define "complete" once, in one function, from
     decision-day fields). Then MEASURE the selection: among minor leaguers in otherwise-qualifying trades, the
     share kept for those who later reached the majors against those who never did, by five-year period. The data
     layer measured 99.2% against 97.9% overall; if any period shows a gap above three points, say so loudly.
   * Keep out: the five trades where a minor leaguer was traded back to the same club within the season
     (prospects.returned_later(); its use of a later row is identity-like, so apply it when the pool is built and
     store the flag, never inside the grade); a "minor leaguer" who is really a veteran with earlier big-league time
     or whose club is not a major-league organisation (the data layer's report names them); more than one player
     to be named.
   * Everything else in pool.py stays (contract-length rules, odd seasons, size, ages).
   * Two small repairs while you are in there (found by the standings review):
       - five free-agent ids occur twice in the pool for different deals (F6878, F65399, F65908, F70829, F85472):
         make Decision.id unique (keep the old id for the first, add a suffix for the second, deterministically)
         and assert uniqueness when the pool is built.
       - pipeline/seasons.py season_bounds(): a season's end is taken as the date of the last game played, so a
         one-game tie-break moves the calendar by a day in nine seasons (1978, 1980, 1995, 1998, 1999, 2007, 2008,
         2009, 2013). Take the end as the last date on which at least a quarter of the clubs played, confirm it
         changes only those seasons, and report the effect on grades (expected: under 0.03 wins).
   * Print, for trades: how many qualified before and after, and why the rest are out (counts by reason).
   * ADDED AFTER THE INDEPENDENT REVIEWS OF THE TWO LAYERS (14 December). These are decided:
       - A STRIKE THAT HAD NOT HAPPENED YET. seasons.season_bounds() takes a season's end and its games per club
         from the whole game log, so on a July 1994 morning the code "knows" the season ends on 11 August, and
         projection.py scales a mover's line to date by 162/114. The same holds in 1981 before play resumed. This
         reaches the games-left line, the odds, the projection and the depth chart. Decision: in-season decisions
         of a season cut short by a stoppage that had not yet happened are NOT questions. Find the seasons from the
         game logs themselves (a season whose clubs played far fewer games than that year's schedule called for,
         and the dates of the gap), print the evidence, and keep out: every in-season 1994 decision, and every
         in-season 1981 decision dated before play resumed. 1972 and 1995 began late with the shorter schedule
         already known, and 2020's 60 games were known from its first day: those stay (say so, with the dates
         from the logs).
       - A trade is out if any minor leaguer in it has Identity.direction_suspect (he played for the club he
         "left" only in the season after: the file has the direction wrong).
       - A minor leaguer's "this season to date" line exists only from 2005 on (dated game logs). Before 2005 an
         in-season record has completed seasons only; that is a complete record (the card says this season's
         games are not on dated record) and the trade still qualifies.
       - "Has not played yet" is a complete record.
       - Keep out a trade in which any minor leaguer's record is todate_partial (18 in-season records: his line
         leaves out games before the day for another club, mostly a late date in the transaction file), or is a
         "first season under way" record (3 men moved during their first season before 2005: no completed season
         and no dated games).
       - A hitter has a position only where prospects says one is on record (dated games by position, 2005 on);
         before that the card has no position line and the chart treats him as a bench piece.
       - SAME-DAY MOVES: when a club made another dated move the same day (22.9% of trade sides), its chart that
         morning does not include it. If roster.marginal() accepts also=[...], pass the club's other moves of
         that day that the file orders earlier; otherwise leave it and report how many pool trades are affected.
       - IN SEASON the depth chart cannot see injuries or this season's play by men who did not move (the Mets
         had a hurt catcher when they traded for Piazza; the chart calls catcher a strength). The roster layer
         therefore scales in-season fit by roster.in_season_share and marks in-season flags soft. Use what the
         layer returns; do not add a second discount.
       - When you quote the chart in any stored text or number, use the by-unit figures the layer provides; the
         blended total can sit outside the range between the old number and the chart number.
       - A minor leaguer enters marginal() as Piece(proj=[...]) built from his rating's by_year, with his role
         and (only where the dated record gives one) his position; a hitter with no dated position is a bench
         piece for the chart, never a named first-string man.

H. REPORTS (regenerate; these are how the owner judges the logic)
   * reports/grade_v2.md (new, plain English, the main deliverable for the owner). In this order:
       1. One paragraph: what changed in the logic.
       2. Twelve worked examples chosen by rule, not by taste: the three trades where need moved the answer most,
          the three where the prospects' ratings moved it most (against the flat value), three deadline deals by a
          club in a race, three where the verdict flipped by two steps or more from the old grade. For each: the
          deal with real names and date, the club's chart at the positions involved, each input's delta, old and
          new verdict, and (after the grade) what actually happened, clearly separated.
       3. The key-factor table before and after, for trades and signings.
       4. How often each input is the key, and the verdict mix.
       5. A fairness section: does the new grade agree better with what later happened than the old one? Use the
          existing backtest measures on the SAME set of trades, old grade against new (results never feed the
          grade; this is only a check that the sharper logic is not noise). Report honestly if it does not.
       6. What need is worth: the distribution of FIT in wins and as a share of the deal, and how often it changed
          the verdict.
   * python -m pipeline.famous and python -m pipeline.backtest must run clean and regenerate their reports.

I. TESTS
   * tests/test_no_leak.py: extend the time machine (the World class) so every loader roster.py, prospects.py and
     prospect_value.py read is wrecked after the decision date (tests/test_prospects.py already has wrecked_tables()
     and Wrecked for the prospect tables, and tests/test_roster.py has its own time machine: reuse them. A full pass
     over every record takes half an hour, so sample: the whole suite must stay under ten minutes) (transactions, seasons, minor-league season rows,
     draft lists are history and may stay, the register's "last played" style columns must not matter). Then prove
     the test BITES: grades on the day identical in the wrecked world, and a control showing that a date thirty
     days later is NOT identical.
   * tests/test_grade_v2.py (new): the neutralisation identities (neutralising everything a second time changes
     nothing; the need delta is zero when the club's FIT equals FIT_typical, positive for a hitter added at a position where the club has nobody, negative where it has a better man; a prospect rated exactly average has zero talent
     delta), verdict monotonic in net, chips hold both directions when both exist, what_if matches a direct
     recomputation, a hand-built toy trade where the answers are known.
   * The existing suites must pass: pytest tests/test_scoring.py tests/test_scoring_parity.py tests/test_no_leak.py
     tests/test_roster.py tests/test_prospects.py (test_days.py will be updated in the next stage: report its
     status but do not rewrite it).
   * Speed: python -m pipeline.pool must finish in about fifteen minutes or less on this machine. Cache depth
     charts by date; say how long it took.
`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string', description: 'Plain-English account of what was built and what changed in the grades (numbers).' },
    grade_fields: { type: 'string', description: 'Exact description of every field on Grade and AssetValue and the need/fit story, with types and one real example, for the people who will write the wording and screens next.' },
    pool_counts: { type: 'string', description: 'Qualifying questions by kind before and after, reasons for exclusion, verdict mix, key-factor mix.' },
    outcome_blindness: { type: 'string', description: 'The measured share of minor leaguers with a usable record, for those who later arrived against those who never did, by era, and the rule adopted.' },
    departures: { type: 'string', description: 'Every place the build departs from the brief and why.' },
    files_changed: { type: 'array', items: { type: 'string' } },
    commands_run: { type: 'array', items: { type: 'string' }, description: 'Each command with its final line(s) of output and time taken.' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'grade_fields', 'pool_counts', 'outcome_blindness', 'departures', 'files_changed', 'commands_run', 'open_issues'],
}

const BUILD = `${COMMON}
YOUR JOB: BUILD GRADE V2.
${DESIGN}
HOW TO WORK
  1. Read: pipeline/grade.py, explain.py, pool.py, projection.py, players.py, control.py, context.py, market.py,
     fit.py, fit_market.py, roster.py, roster_fit.py, prospects.py, prospect_value.py, tests/test_no_leak.py,
     research/roster.md, research/prospects.md, reports/backtest.md. Save a copy of the current pool
     (data/derived/pool.pkl -> data/derived/pool_v1.pkl) BEFORE you change anything: every before/after in your
     report needs it.
  2. Build in an order that keeps the package importable. Write files as you go.
  3. Run everything in section H and I yourself and paste the final lines.
  4. Your final message is the structured report. Be exact in grade_fields: the next team builds on it blind.
`

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['sound', 'sound_with_fixes', 'unsound'] },
    summary: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['blocker', 'major', 'minor'] },
          title: { type: 'string' },
          evidence: { type: 'string', description: 'What you ran and what it showed, with numbers and file:line.' },
          fix: { type: 'string' },
        },
        required: ['severity', 'title', 'evidence', 'fix'],
      },
    },
    checks_passed: { type: 'array', items: { type: 'string' }, description: 'Each check that passed, with the numbers.' },
  },
  required: ['verdict', 'summary', 'findings', 'checks_passed'],
}

const VERIFY = (built) => `${COMMON}
YOUR JOB: TRY TO BREAK GRADE V2. You did not build it. Assume it is wrong until your own runs say otherwise. Do not
edit any file in the repo (scratch scripts under ${SCRATCH}/grade_v2_verify/ only). Trust no number in the
builder's report: recompute.
${DESIGN}
THE BUILDER'S REPORT
${JSON.stringify(built, null, 1)}

CHECKS (do all; report numbers)
  1. The wall. Imports reachable from pipeline.grade: none of outcomes, realized, reveal, research. Run
     tests/test_no_leak.py. Then your OWN time machine on 60 random qualifying decisions (20 per kind where
     possible): rebuild every loader's data with everything dated after the decision removed or scrambled, re-grade,
     and require identical net, verdict, deltas, key and FIT story. Then show your machine bites (a later date
     differs).
  2. Clean-room recomputation of 25 trades spread over eras and shapes (a veteran for prospects, a one-for-one,
     a big package): rebuild net, every delta, the key and what_if from the public functions of projection,
     control, context, roster and prospect_value, WITHOUT calling grade.py's own valuation functions. Differences
     must be rounding only.
  3. Does need behave? (a) For 200 random club-dates, add an average shortstop to a club whose shortstop ranks in
     the bottom quarter and to one in the top quarter: the first must gain more, and the size must be within the
     bounds the roster study gives. Do the same with an average starting pitcher: by the study's finding the two
     clubs must come out the SAME (pitching depth is counted the old way); say so plainly if not. (b) FIT can never exceed the generic value it adjusts by more than the blend
     allows; find the largest |FIT| / generic scale in the pool and look at those deals by hand. (c) List the ten
     qualifying trades where need changed the verdict and judge, as a baseball person, whether each is sensible
     from the club's chart on the day (no hindsight).
  4. Do prospects behave? Among qualifying trades, the prospects' values must spread (report the distribution) and
     must order sensibly by age, level and draft slot within a level. Check ten by hand against their records.
     Check the outcome-blindness numbers in the builder's report by recomputing them.
  5. Verdict mix and key-factor mix among qualifiers, recomputed. Flag any input that is the key in more than 40%
     of trades or fewer than 3%. Flag if "need" or "race" is still almost never the key and say why.
  6. Lazy play: with the pool's qualifying trades, what would a player score who always answers the same call, or
     who reads the direction of the offered chips (count of inputs pushing toward yes against toward no) and
     answers with the majority? The second must not beat the first by more than a few points; report both.
  7. The famous deals (reports/famous_moves.md): read every verdict change from the previous report and say which
     now look better or worse to a baseball person judging ONLY with what was known on the day.
  8. Run every command the builder lists and the test suites; confirm they pass and how long the pool takes.
  9. Read reports/grade_v2.md as the owner would: is every claim supported by a number you could reproduce? Is
     anything stated that is not from the data?
Return the structured review. A finding needs evidence you produced yourself.
`

const FIXED = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    fixes: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, action: { type: 'string' }, evidence: { type: 'string' } }, required: ['finding', 'action', 'evidence'] } },
    not_fixed: { type: 'array', items: { type: 'string' } },
    grade_fields: { type: 'string', description: 'The FINAL exact description of Grade / AssetValue / fit story fields after fixes (complete, not a diff).' },
    pool_counts: { type: 'string', description: 'FINAL qualifying counts, verdict mix and key-factor mix after fixes.' },
    files_changed: { type: 'array', items: { type: 'string' } },
    commands_run: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'fixes', 'not_fixed', 'grade_fields', 'pool_counts', 'files_changed', 'commands_run'],
}

const FIX = (built, review) => `${COMMON}
YOUR JOB: FIX WHAT AN INDEPENDENT REVIEWER PROVED WRONG IN GRADE V2, then rerun everything.
${DESIGN}
THE BUILDER'S REPORT
${JSON.stringify(built, null, 1)}

THE REVIEW
${JSON.stringify(review, null, 1)}

Rules: reproduce each finding before you touch code. Fix every blocker and major finding and every minor one that
is cheap. If you disagree with a finding, show the run that proves it wrong and leave the code alone. After the
fixes: rebuild the pool, regenerate reports/grade_v2.md, famous and backtest, run all the suites in section I, and
return the FINAL grade_fields and pool_counts in full (the next team reads only your report).
`

phase('Build')
const PROGRESS = `

THE RATING IS UNDER INDEPENDENT REVIEW WHILE YOU WORK. If ${SCRATCH}/grade_v2/RATING_CHANGES.md exists (look when you
start and again before your final fit, pool and reports), read it and rerun whatever it affects, once.

IF YOU ARE CUT OFF, A SUCCESSOR MUST BE ABLE TO PICK UP. Keep a progress note at
${SCRATCH}/grade_v2/PROGRESS.md : one line per finished item (what changed, which test or check covers it, what is
still open). If that file already exists when you start, an earlier worker on this same job was cut off: read it and
the current code first, and CONTINUE from there; do not start over and do not redo finished items.
`
const built = await agent(BUILD + PROGRESS, { label: 'build:grade-v2', phase: 'Build', schema: BUILT, model: 'opus' })
if (!built) return { error: 'the builder returned nothing' }

phase('Verify')
const review = await agent(VERIFY(built), { label: 'verify:grade-v2', phase: 'Verify', schema: REVIEW })
if (!review) return { built, review: null, note: 'the verifier returned nothing' }

const needsFix = review.findings.some(f => f.severity !== 'minor') || review.findings.length > 0
if (!needsFix) return { built, review, fixed: null }

phase('Fix')
const fixed = await agent(FIX(built, review) + PROGRESS.replace('PROGRESS.md', 'PROGRESS_FIX.md'), { label: 'fix:grade-v2', phase: 'Fix', schema: FIXED, model: 'opus' })
return { built, review, fixed }
