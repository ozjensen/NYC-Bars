export const meta = {
  name: 'fleeced-prospect-rating',
  description: 'Fit a rating for minor leaguers on every minor leaguer in the record (what he is likely to be worth in the majors, how likely he is to arrive, how soon), then verify it independently',
  phases: [
    { title: 'Study', detail: 'training table from every minor leaguer 1988-2019 and every draft pick; candidate models; cross-validation' },
    { title: 'Verify', detail: 'independent refit, calibration on traded prospects, leak hunt, face validity' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'
const DATA_LAYER = (args && args.data_layer) || `READ THIS FILE IN FULL BEFORE ANYTHING ELSE: ${SCRATCH}/prospects/DATA_LAYER_DESCRIPTION.md
It is the data layer's public API with exact signatures, its headline numbers, the era cut-off, every open issue
and note left for your stage, and the lead's decision on the pedigree era. Then read pipeline/prospects.py itself.`

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game: ten real front-office decisions a day (trades, free-agent signings, Rule 5
picks), shown blind with anonymous scouting cards, graded on the thought process and never on the outcome.
Project root: ${ROOT} (run Python from there). Read ${ROOT}/CLAUDE.md first, then pipeline/prospects.py,
reports/prospects_data.md, pipeline/grade.py (value_token), pipeline/fit_market.py (fit_tokens), pipeline/metric.py,
pipeline/players.py and pipeline/fit.py (how constants are saved).
The owner is an analyst, not an engineer: reports are in plain English and show what was verified.

WHY THIS WORK EXISTS
The owner ruled: "Minor leaguers cannot be unknowns we have to fix this". Until now every minor leaguer in a trade
was worth one flat number (0.95 WAR: the average traded minor leaguer's production over his first six big-league
seasons, half of them never arriving). A teenage first-round pick tearing up Double-A and a 27-year-old organisational
arm were the same card and the same value. A data layer now gives every minor leaguer a dated scouting record. Your
job is the RATING: what such a player was worth on the day, from what was on record that day.

THE DATA LAYER YOU BUILD ON (its author's final description; verify anything you rely on)
${DATA_LAYER}

THE DATA LAYER IS STILL BEING REVIEWED WHILE YOU WORK
An independent reviewer is checking pipeline/prospects.py in parallel, and a fixer may change it. Changes made after
the description above was written are listed in ${SCRATCH}/prospects/DATA_LAYER_CHANGES.md . That file may not exist
yet. Look for it when you start, and again before your final fit and before you write your report: if it is there (or
has changed), read it, rebuild your training table from the current code, refit, and regenerate the report. Never
patch prospects.py yourself.
Keep everything quick to rerun: the fit a few minutes at most, tests/test_prospect_value.py under three minutes
(cache the training table under data/derived/; sample where a full pass adds nothing).

HARD RULES
  1. A rating for a decision on date D uses only what was on record on D. The FIT may use history (that is what
     "fitted on league-wide history" means) but the features of any one player are as of his date.
  2. Fit on EVERY minor leaguer, not on the traded ones: the traded ones are whom the rating is applied to, and a
     move's own future must not grade it. Report how little any single player moves the fit.
  3. Everything shown must come from the data. No facts from memory.
  4. Do NOT run any git command. Do NOT edit: anything under site/; pipeline/grade.py, cards.py, pool.py, explain.py,
     reveal.py, days.py, validate.py, standings.py, odds.py, context.py, sources.py, players.py, projection.py,
     roster.py, prospects.py (if you find a defect in prospects.py, report it with evidence; do not patch it);
     tests/test_no_leak.py; CLAUDE.md; README.md. Wiring the rating into the grade and the cards is a later stage.
  5. Temporary scripts and output go under ${SCRATCH}/prospect_model/ , never in the repo.
`

const STUDY = `${COMMON}

YOUR JOB

A. THE TRAINING TABLE (league-wide).
   One row per minor leaguer per "morning": the off-season after each season 1988-2019, for every player in the
   whole-season files who had not yet played in the majors (use prospects.league_state() so that features are computed
   by exactly the code that will compute them for traded players). Outcome columns, from the majors record
   (metric.py through players.book(); link MLB ids to the pipeline's player ids through the register):
     reached     did he ever play in the majors after that morning
     war6        WAR over his first six big-league seasons from then on, zero if he never arrived. This is the SAME
                 definition the flat value used (fit_market.fit_tokens), so the new rating drops into the same slot.
     years_to    seasons until his debut, where he arrived
   Mind the right-hand edge: a 2015 prospect's six seasons are not all in the data. Decide and justify which mornings
   are safe to train on, and check that the answer does not hinge on that choice.
   Also build the PEDIGREE table for the years before minor-league stat lines exist (decisions before the data
   layer's stats era): every professional in the register in each season 1969-1989 who had not reached the majors
   (first professional season on or before it, last on or after it), with age, seasons as a pro, pitcher or not where
   known, and his draft slot from the MLB draft lists (or "not drafted"); same outcomes.

B. THE RATING. Predict war6 (and reached, and years_to) from what the record shows on the morning:
   age relative to level; level; performance against his league (the indexes, regressed for sample size, several
   seasons weighted); strikeout and walk rates, especially for pitchers; playing time; draft slot and years since the
   draft; high school or college; position group; pitcher or hitter; seasons as a pro.
   Try at least: (1) a flexible benchmark (gradient boosting or similar) to learn how much signal exists;
   (2) a transparent model (a generalised linear model or a small table-plus-adjustments) that a baseball person
   can read. Ship the transparent one if it gets close to the benchmark out of sample; say how close.
   Validate out of sample by blocks of seasons. Report: calibration by decile (do players rated at 5 wins average 5?),
   discrimination (how concentrated is real value in the top-rated tenth), and calibration separately by level, by
   age band, pitchers and hitters, drafted and undrafted, by decade.
   Fit the pedigree-only model the same way for the earlier era, and say honestly how much weaker it is.
   A resolved player in the stats era with no season line gets the pedigree model with his age and draft slot.

C. DOES IT HOLD ON THE PLAYERS IT WILL BE USED ON? Using fetch_prospects.universe() and prospects.state():
   rate every traded minor leaguer and Rule 5 pick on his date, OUT OF FOLD (the model that rates him was fitted
   without his seasons' block). Compare predicted and actual war6: calibration, and separately for in-season dates
   (where a to-date line is used) and off-season dates. Traded prospects are a selected group: if they run
   systematically above or below the league-wide rating, measure it, and decide whether a single "traded" adjustment
   fitted on all trades is justified. Compare with the flat 0.95: how much better does the new rating separate
   the prospects who made it from those who did not?

D. WHAT THE GRADE NEEDS. Provide pipeline/prospect_value.py (decision side: imports prospects, never outcomes or
   realized) with:
     rate(state, consts, neutral=frozenset()) -> ProspectValue(
         war6,            expected WAR over his first six big-league seasons (zero if he never arrives), on the day
         p_reach,         chance he reaches the majors
         war6_if_reached,
         years_to,        expected seasons until he arrives (for discounting; replaces the flat "arrives in 3")
         by_year,         how war6 is expected to spread over the seasons from now (the grade discounts by season
                          and values near seasons differently for a contender)
         model,           "stats" or "pedigree"
         comps,           the plain facts the explanation needs: e.g. share of similar players who reached the majors,
                          became regulars (define it), became stars (define it); and the two or three features that
                          move his rating most, each with direction and size
     )
   and the neutralisations the grade uses to find the key factor, defined so that each is meaningful for a prospect:
     "age"   -> rate him as if he were the typical age for his level and experience
     "risk"  -> rate him as if he were certain to arrive (war6_if_reached)
     (the grade handles record and control itself)
   Constants go into pipeline/constants.json under "prospects" plus "_prospects_report" via fit.save(), written by a
   new pipeline/fit_prospects.py (\`python -m pipeline.fit_prospects\`), deterministic, a few minutes at most.

E. REPORT. research/prospects.md (written by research/prospects.py), plain English with tables: the training table and
   its right-edge rule; what was tried and the out-of-sample comparison; the chosen model written out so a reader can
   rate a player by hand; calibration tables; the traded-prospect check; the pedigree-era model; limits; and a face-
   validity page: for five seasons spread across the era, the twenty highest-rated prospects on the morning after the
   season (names are fine in this internal report) and how they turned out, plus twenty famous traded prospects
   with their rating on the day. Every number computed by the code that writes it.

F. TESTS. tests/test_prospect_value.py: rate() is monotone where it should be (younger at the same level and
   performance is better; a higher pick is better, all else equal), the neutralisations behave, outputs are finite and
   non-negative for every player in the universe, and the module does not import the outcome side.

Return: what you built, the public API with exact signatures, the model written out, headline accuracy numbers
(benchmark vs shipped; calibration on traded prospects; gain over the flat value), and every open issue.`

const VERIFY = (built) => `${COMMON}

YOU ARE THE INDEPENDENT VERIFIER of the prospect rating that someone else just built (pipeline/prospect_value.py,
pipeline/fit_prospects.py, research/prospects.py and its report research/prospects.md, constants under "prospects").
Their summary is below: a claim, not evidence. Find what is WRONG. Do not edit pipeline/, research/ or tests/: write
your own scripts under ${SCRATCH}/prospect_model/verify/.

BUILDER'S SUMMARY
${JSON.stringify(built, null, 1)}

CHECKS (all of them; add your own)
 1. LEAKS. Is any feature of a player computed from anything after his morning (a later season's line, a to-date line
    that includes games after a move, his debut, his final level, career totals, a league baseline of a later year)?
    Is the outcome leaking through identity (e.g. only players with a big-league id having some field filled)?
    Train a model on the features with the outcome SHUFFLED within season: accuracy must collapse. Train on features
    that should be useless (id, name length): must be useless.
 2. REFIT. Rebuild the training table yourself from prospects.league_state() and the majors record, refit the shipped
    model form with a different season split, and compare coefficients and out-of-sample accuracy with the report.
 3. CALIBRATION WHERE IT MATTERS. On traded minor leaguers and Rule 5 picks, out of fold: predicted vs actual by
    decile, by era, in-season vs off-season, pitchers vs hitters, top prospects vs the rest. Is the top end
    overconfident? Is the pedigree-era model calibrated at all? Is the "traded" adjustment (if any) justified?
 4. THE RIGHT EDGE. Does the choice of last training season change the ratings of recent prospects materially?
 5. FACE VALIDITY. Read the top-rated lists and the famous-prospect page as a baseball person. Anything absurd
    (a 26-year-old in Rookie ball rated a star; a great teenage pitcher rated at nothing; Mexican League or foreign
    rookie-league lines inflating a rating)? List specific players.
 6. THE API. Monotonicity and the neutralisations; rate() for every player in the universe; by_year sums to war6;
    p_reach x war6_if_reached equals war6; speed (the pool will call it several thousand times).
 7. TESTS AND REPORT. Run pytest tests/test_prospect_value.py; recompute five headline numbers; does the report
    overclaim?

Report every defect with severity (blocker / major / minor), exact evidence and a suggested fix; list what held up
with numbers. No softening, no padding.`

const FIX = (built, review) => `${COMMON}

You built the prospect rating earlier (summary below). An independent verifier reviewed it. Fix every blocker and
major defect and every cheap minor one; for anything not fixed, say exactly why with evidence. Then re-run the fit,
regenerate research/prospects.md, run pytest tests/test_prospect_value.py, and re-run the verifier's failing cases
(its scripts are under ${SCRATCH}/prospect_model/verify/). Same file restrictions.

YOUR EARLIER SUMMARY
${JSON.stringify(built, null, 1)}

THE VERIFIER'S REPORT
${JSON.stringify(review, null, 1)}

Return: each defect and what you did; the final public API of pipeline/prospect_value.py with exact signatures (the
next stage gets this text and nothing else about the module); the final model written out; final accuracy numbers;
anything still open.`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    api: { type: 'string' },
    model: { type: 'string' },
    accuracy: { type: 'string' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'files_changed', 'api', 'model', 'accuracy', 'open_issues'],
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
    model: { type: 'string' },
    accuracy: { type: 'string' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'defects_handled', 'api', 'model', 'accuracy', 'open_issues'],
}

phase('Study')
const RESUME = `

AN EARLIER RUN OF THIS SAME JOB WAS CUT OFF NEAR ITS END. DO NOT START OVER.
These files already exist and are close to complete: pipeline/prospect_value.py (519 lines),
pipeline/fit_prospects.py (939), research/prospects.py (1,289), research/prospects.md (822, written minutes before
the cut-off), tests/test_prospect_value.py (265), and the key "prospects" in pipeline/constants.json. Your job is
to FINISH: read them, check them against this brief, fix what is wrong, and return the report.
Work budget: about 70 tool calls. Keep a progress note at ${SCRATCH}/prospect_model/PROGRESS.md (one line per
finished item) so a successor can pick up if you are cut off; if it exists, read it first.

Do these in order:
 1. Read ${SCRATCH}/prospects/DATA_LAYER_CHANGES.md (it exists now) and apply every binding warning in it: no
    to-date flags as features, no position unless position_source is "fielding", rates and indexes with playing
    time as a weight, season_age, outcomes from the WAR files, a sensible value for a man who has not played yet.
 2. THE TOP OF THE SCALE OVERSHOOTS. The draft's own table says the twenty highest-rated traded prospects with six
    complete seasons averaged 4.1 WAR against an average rating of 9.6, and it rates single men at 17 WAR over six
    seasons. Check calibration OUT OF SAMPLE by rating band, top bands especially (top 1%, top 5%, top 10% of all
    minor leaguers and of traded ones), and repair it (shrink, cap or change the shape) until predicted and actual
    agree within the noise in every band. A rating is an expected value: the best prospect in the record cannot
    sensibly be worth much more than the best band actually delivered.
 3. Check that rate() is fast (thousands of calls in seconds), deterministic, and returns everything the brief
    asks for, including by_year and what a typical prospect of that kind is worth (the neutral value).
 4. Run the tests, regenerate research/prospects.md once, and return the report.
`

const RESUME2 = `

A SECOND FINISHER WAS ALSO CUT OFF (14 December, about 14:50 UTC). Its notes are in
${SCRATCH}/prospect_model/PROGRESS.md : read them first. It had found that the draft's folds were biased and moved
to cohort folds, added calibrate() and a cap, and rerun the fit on the FINAL data layer (the data-layer fixer has
finished; the section "DONE" of DATA_LAYER_CHANGES.md is final and prospects.py will not change again). What is left
is most likely: confirm calibration by band out of sample on the final fit, make the tests pass, regenerate
research/prospects.md once, and return the report. Do not redo finished items.
`
const built = await agent(STUDY + RESUME + RESUME2, { label: 'study:prospect-rating', phase: 'Study', schema: BUILT, model: 'opus' })
if (!built) return { error: 'the study returned nothing' }
// (the early return used on 15 December to get the study's report first has been removed)

phase('Verify')
const FOCUS = `
BUDGET AND FOCUS (from the project lead). About 60 tool calls. The grade stage is building on this module WHILE YOU
WORK: you edit nothing in the repo. Spend your effort, in this order, on:
 1. THE FUTURE. rate() for a decision on day D must not change when everything after D is destroyed. Use the
    record layer's own wrecking helpers (tests/test_prospects.py: wrecked_tables, Wrecked) with your own sample of
    60 traded minor leaguers across 1991-2019 (half in season, some from 2005 on with a to-date line), and prove
    the test bites with a control.
 2. CALIBRATION, REBUILT BY YOU, out of sample by cohort: league-wide by band (top 0.1%, 1%, 5%, 10%, by tenth), and
    the traded reading by band. The finisher says the top 1% of traded prospects are rated 3.54 against 2.86
    delivered (18 trades) and the cap on war6 is 3.22. Is the cap honest out of sample, or tuned on the cases it is
    judged on? Is the traded reading (fitted on the 1,784 stats-era trades themselves) consistent with the rule
    "a move's own future must not grade it"? Measure how far ONE trade can move its own rating (leave it out and
    refit) and say whether that is negligible.
 3. ERA DRIFT. The finisher reports no era term: 1990-94 prospects rated about 31% high, 2010-13 about 23% low,
    league-wide. Check it on the traded reading by five-year period. Would it make prospect-for-veteran trades of
    one era look systematically better than another's? If a correction is needed, it must be something knowable on
    the day (for example the trailing ten seasons' arrival rate), not a fit on that cohort's own future.
 4. THE IN-SEASON MOVE ("measured on stand-ins"): what exactly is it, and is a July rating of the same man
    sensibly related to his rating the winter before and after?
 5. FACE VALIDITY: rate 25 well-known traded prospects ON THE DAY (hits and busts; pick by rule, say the rule) and
    read the output as a baseball person would. Anything absurd?
 6. HAZARDS FOR THE GRADE: by_year (does it add up, is timing sensible for a Rookie-level teenager against a
    Triple-A 24-year-old), typical_war6, the neutral switches, the cap region, speed and determinism.
Do not rerun the 31-minute full time machine.
`
const review = await agent(FOCUS + VERIFY(built), { label: 'verify:prospect-rating', phase: 'Verify', schema: REVIEW })
if (!review) return { built, review: null, note: 'the verifier returned nothing: the rating is UNVERIFIED' }
if (review.verdict === 'pass' && review.defects.length === 0) return { built, review, fixed: null }

phase('Fix')
const FIXNOTE = `

FROM THE PROJECT LEAD. The grade stage is building on this module WHILE YOU WORK. Keep rate() and ProspectValue
exactly as they are (names, fields, meaning); keep the module importable at every save. Constants may be refitted.
Keep a progress note at ${SCRATCH}/prospect_model/PROGRESS_FIX.md (one line per finished item); if it exists when
you start, an earlier fixer was cut off: read it and continue. When you finish, write
${SCRATCH}/grade_v2/RATING_CHANGES.md : exactly what changed in behaviour and in numbers, for the grade stage.
About 60 tool calls.
`
const fixed = await agent(FIX(built, review) + FIXNOTE, { label: 'fix:prospect-rating', phase: 'Fix', schema: FIXED, model: 'opus' })
return { built, review, fixed }
