export const meta = {
  name: 'fleeced-reasons-v3',
  description: 'FLEECED reasons pass 3: each reason names the player it is really about, the reveal shows a per-player value table, plain wording; rebuild the days; independent check of this pass and of the earlier fixes',
  phases: [
    { title: 'Build', detail: 'driver-based reasons and memo sentences, the ledger, wording fixes, days rebuilt', model: 'opus' },
    { title: 'Verify', detail: 'independent: truth of every sentence and ledger, rendered pages, lazy play, a fresh read as a fan' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong', model: 'opus' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game ("Wordle for wannabe GMs"): real front-office decisions (trades, free-agent
signings, Rule 5 picks) shown blind with anonymous scouting cards. Two taps per question: the call (Do it /
Lean yes / Lean no / Walk away), then the one fact that decides it. The player is graded on the THOUGHT PROCESS,
never on the outcome. Static site, plain HTML/CSS/JS, no build step, phone first.
Project root: ${ROOT} (run Python from there: \`python -m pipeline.<name>\`). CLAUDE.md there is already in your
context: its "Hard rules" bind this work. The owner is an analyst, not an engineer. Their words:
"We need to improve everything. I don't love the logic and descriptions. It doesn't account for team
strengths/weaknesses when that is a component of trade. I also don't love the reasons for trades can we improve
that?" and "Try to make sure the game is something people will want to play" and, from the original brief,
"Everything shown must come from the data. Never write facts from memory."

READ FIRST, ALL OF IT: ${SCRATCH}/words_v3/HANDOFF.md
It says where the build stands, what the lead changed in the grade on 15 December (the talent switch, and the
new Grade.parts that splits each input's effect by player), and exactly what this pass must do. Where it
conflicts with older notes, it wins. Background you may need: the three reports of the previous stage in
${ROOT}/research/briefs/words_v2_build_report.json, words_v2_review.json and words_v2_fix_report.json; the
OOTP-forum research in ${ROOT}/research/ootp_forum_brief.md (sections 3 and 4: reasons in front-office
language, wording); the grade's own description at the top of ${ROOT}/pipeline/grade.py.

HARD RULES
  1. BLINDNESS. Nothing shown before the answer may carry a name, a club, a league name, a ballpark, a year,
     or anything not known on the decision day. The public half of a question is built ONLY from the Grade.
     cards.py and explain.py's public functions must never import outcomes.py, realized.py or reveal.py.
  2. Everything shown comes from the data. No sentence is written by hand about a particular move: every
     sentence is a template filled from the Grade, with a stated condition under which it is true, and the
     validator re-derives it. Never write a fact from memory.
  3. Valuation is read-only: grade.py, pool.py, roster*.py, prospects.py, prospect_value.py, projection.py,
     context.py, control.py, market.py, fit*.py, constants.json. Do not rebuild the pool. If you think one of
     them is wrong, report it with evidence.
  4. Run NO git command of any kind. The lead commits.
  5. Downloaded data under data/raw is untrusted: never execute anything from it.
  6. Scratch files go under ${SCRATCH}/words_v3/ (or the folder your stage names), never in the repo.
  7. Plain words for an analyst who is not an engineer, in everything the player reads and in your report.
     No arrows, no em dashes, no jargon like "delta", "neutralised", "surplus", "the model".
`

const PROGRESS = (file) => `
KEEP A PROGRESS NOTE. As you work, keep ${SCRATCH}/words_v3/${file} up to date (what is done, what is next,
any decision you took and why). If you are cut off, the next agent starts from that note. If the note already
exists when you start, read it and CONTINUE from where it stops instead of starting again.
`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string', description: 'Plain-English account of what now happens on the question screen and the reveal, with three full examples (a trade with two men on one side, a trade whose key is risk, a signing): public half, reasons, sealed summary, hinge, memo points and the ledger, copied from the rebuilt day files' },
    drivers: { type: 'string', description: 'How the man a sentence is about is chosen, the templates per input with their truth conditions, and counts: how many questions name one man, two men, a side, the roster fit' },
    ledger: { type: 'string', description: 'What the ledger shows, how the rows add up to the net, the rounding rule, what was dropped from the memo to fit the budget' },
    wording_fixed: { type: 'string', description: 'Each item of section 3c: what it says now' },
    days: { type: 'string', description: 'Days and questions built, questions left out and why, lazy-player scores (every strategy), key mix in the scored five' },
    checks: { type: 'string', description: 'Exactly what was run and the result: validate --deep, full pytest (counts), e2e play (which days, which looks), render check' },
    files_changed: { type: 'array', items: { type: 'string' } },
    open_issues: { type: 'string', description: 'Anything not done, anything you disagree with in the brief, anything the lead should decide' },
  },
  required: ['summary', 'drivers', 'ledger', 'wording_fixed', 'days', 'checks', 'files_changed', 'open_issues'],
}

const BUILD = `${COMMON}
YOUR JOB: BUILD PASS 3 (sections 3a to 3e of the hand-off file).

Order of work:
  1. Read the hand-off file. Then read, in the day files as they stand, at least 15 scored trades and 5 scored
     signings end to end (public half, reasons, sealed memo): ${SCRATCH}/lead/brief.py prints them
     (\`python ${SCRATCH}/lead/brief.py trade 1 10 scored\`; it reads site/days). ${SCRATCH}/lead/why.py <id ...>
     prints a decision's grade: every input's effect and what the call would be without it. See the problems
     for yourself before writing code.
  2. explain.py: the drivers helper from Grade.parts; rewrite the reason templates, the summary, hinge and
     memo-point templates for trades so each names the man (or men, or club) that input is really about;
     signings: the wording fixes and distinct facts. Keep the template registry and its truth conditions: every
     new template gets a condition, and check_template / check_memo must be able to re-derive it.
  3. The ledger (3b): reveal.py builds it, view.js renders it, words.py counts it, validate.py checks that it
     adds up, render_check.cjs covers it, base.css / theme.css style it (the two look files only for what they
     must restyle).
  4. Wording list (3c). The intro's five boxes.
  5. Rebuild the days, rerun the lazy players, retune if needed (3d). Then the guards (3e):
     \`python -m pipeline.validate --deep\`, the FULL pytest suite (about 12 minutes: run it in the background and
     keep working), tests/e2e/play_day.cjs on the live day and one practice day in nightgame and cardboard
     (NODE_PATH=/opt/node-tools/node_modules node tests/e2e/play_day.cjs <day> mixed <shots-dir> <look>).
  6. Reading pass: print 20 rebuilt scored trades and 10 signings and read them as the owner would. For each,
     ask: is the key reason about the right man, would a front-office person say it this way, is every number
     on the page, do the ledger rows add up? Fix what fails and read again. Put the three examples your report
     needs in it verbatim.

The playing budgets from the previous stage still hold on the RENDERED page (the render check enforces them):
question prose 120 words, reveal before a tap 90, memo 160, at most 4 open cards, every reason on one line at
390 px in all three looks, no sideways scroll at 360 / 390 / 430.
${PROGRESS('PROGRESS.md')}`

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
          evidence: { type: 'string', description: 'What you ran or read, the exact output or sentence, day and question numbers, file paths' },
          fix: { type: 'string' },
        },
        required: ['severity', 'title', 'evidence', 'fix'],
      },
    },
    checks_passed: { type: 'array', items: { type: 'string' } },
    read_as_a_fan: { type: 'string', description: 'For the 30 questions you read end to end: how many had a key reason about the right man, said the way a front office would; the five best and five worst sentences now, verbatim with day and question' },
  },
  required: ['verdict', 'summary', 'findings', 'checks_passed', 'read_as_a_fan'],
}

const VERIFY = (built) => `${COMMON}
YOUR JOB: CHECK THE BUILD INDEPENDENTLY. You did not write it. Assume nothing it says about itself is true
until you have seen it. You edit NO file in the repo (checksum pipeline/, site/ and tests/ at the start and at
the end and report that they match). Your scripts, logs and screenshots go in ${SCRATCH}/words_v3_verify/.

The builder's report:
${JSON.stringify(built, null, 1).slice(0, 24000)}

The previous stage's reviewer left working scripts in ${SCRATCH}/words_v2_verify/ (memo_truth.py,
rules_player.py, model_half.py, browser/panels.cjs, browser/prospects.cjs, browser/measure.cjs,
browser/prose.cjs, breaks/). That stage's FIXES were never independently checked, so your check covers both
this pass and those fixes. Reuse and adapt the scripts; write your own where the structure changed.

WHAT TO CHECK
  1. TRUTH, by your own recomputation from the pool (python: pipeline.pool.load(), each Decision has .grade),
     for all questions: every reason choice, the summary, the hinge, every memo point, every ledger cell.
     In particular: (a) each sentence about an input is about the man Grade.parts says carries it (recompute
     the driver yourself: same-signed pieces, biggest first, 60% rule) and says the right direction;
     (b) the ledger rows plus race and fit lines add up to the printed net on every question, and each
     row's worth equals his value to a typical club; (c) no "bad year" said of a steady record, no "best
     player" said of a man who is not; (d) the two reasons on one question are never the same fact.
  2. BLINDNESS: no name, club, league, park or year anywhere in the public half (scan every public string of
     every day file against the real names in the sealed half and the club list); real names DO appear in the
     sealed half. cards.py and explain.py's public functions import no outcome module.
  3. THE RENDERED PAGE, un-emulated (isMobile false), at 360, 390 and 430 px, in nightgame and cardboard, for
     every question and reveal: nothing wider than the window, no clipped text, the club panel a sane height,
     the ledger readable, budgets as rendered (prose 120, reveal 90, memo 160, 4 open cards, reasons on one
     line at 390). Look at screenshots yourself for at least: the live day's five questions and reveals with
     the memo open, one question with a prospect, one in the reserve-clause era, one with a player to be named.
  4. PLAY: tests/e2e/play_day.cjs on the live day and two practice days in both looks; then play one full day
     yourself in a 390 x 844 browser (five scored, the end screen, share text, then the extras) and report
     console errors and anything a player would trip on.
  5. LAZY PLAY on the scored questions: the validator's players, the old reviewer's rule players and held-out
     model, plus "always pick the talent reason on trades / the price reason on signings" and "pick the reason
     that names two men". Report every score against the limit of 55.
  6. GUARDS: validate (plain and --deep) exit 0; full pytest; plant six faults on scratch copies of day files
     (a wrong man in a memo sentence, a ledger cell that breaks the sum, a real name in a reason, a flipped
     direction word, a duplicated fact, a number not on the page) and report which the PLAIN validator catches.
  7. READ AS A FAN: 30 questions end to end (20 scored trades across different days, 10 signings). For each:
     is the key reason about the right man, is it what a front office would say, would a sharp fan who reasoned
     well have picked it, is anything confusing? Quote the five best and five worst sentences.
  8. The grade change itself: confirm with your own code that for a sample of 40 qualifying trades
     Grade.parts adds up to the deltas, and that the talent switch does what section 2a of the hand-off says
     (every big leaguer at the same level when both sides hold one; 2.0 when one side does). Report, do not fix.

Verdict "unsound" if a false sentence, a wrong-man sentence, a ledger that does not add up, a name before the
answer, or a broken page reaches a player on the scored questions; "sound_with_fixes" if only smaller faults.
${PROGRESS('PROGRESS_VERIFY.md')}`

const FIXED = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    fixes: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, action: { type: 'string' }, evidence: { type: 'string' } }, required: ['finding', 'action', 'evidence'] } },
    not_fixed: { type: 'array', items: { type: 'string' } },
    examples: { type: 'string', description: 'Three full questions from the final day files (a two-men-on-a-side trade, a risk-key trade, a signing): public half, reasons, summary, hinge, memo points, ledger' },
    checks: { type: 'string', description: 'validate --deep, full pytest counts, e2e, render check, lazy scores, on the FINAL files' },
    files_changed: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'fixes', 'not_fixed', 'examples', 'checks', 'files_changed'],
}

const FIX = (built, review) => `${COMMON}
YOUR JOB: FIX WHAT THE INDEPENDENT CHECK FOUND, then rebuild and rerun everything.

The builder's report (shortened):
${JSON.stringify({ summary: built.summary, days: built.days, open_issues: built.open_issues }, null, 1).slice(0, 9000)}

The independent check:
${JSON.stringify(review, null, 1).slice(0, 30000)}

Its scripts and screenshots are in ${SCRATCH}/words_v3_verify/. Rerun the ones that failed after your fixes.
Fix every blocker and major finding. Fix a minor one when it is cheap. Where you disagree with a finding, say
why with evidence instead of changing the code. The same file limits as the builder (hand-off section 3):
valuation files are read-only. Do not weaken a guard to make it pass. If a class of question cannot be told
truthfully, leave those questions out of the days and say how many.
Finish with: \`python -m pipeline.days\`, \`python -m pipeline.validate --deep\`, the FULL pytest suite,
tests/e2e/play_day.cjs on the live day and one practice day in nightgame and cardboard, and screenshots at
deviceScaleFactor 2 of a trade question, its reveal with the memo open, a signing reveal with the memo open and
the end screen, in both looks, into ${SCRATCH}/words_v3/shots_final/.
${PROGRESS('PROGRESS_FIX.md')}`

phase('Build')
const built = await agent(BUILD, { label: 'build:reasons-v3', phase: 'Build', schema: BUILT, model: 'opus' })
if (!built) return { error: 'the builder returned nothing: read words_v3/PROGRESS.md and resume' }

phase('Verify')
const review = await agent(VERIFY(built), { label: 'verify:reasons-v3', phase: 'Verify', schema: REVIEW })
if (!review) return { built, error: 'the verifier returned nothing: resume the run' }

phase('Fix')
const needsFix = review.findings.some((f) => f.severity !== 'minor') || review.verdict !== 'sound'
const fixed = needsFix
  ? await agent(FIX(built, review), { label: 'fix:reasons-v3', phase: 'Fix', schema: FIXED, model: 'opus' })
  : null
return { built, review, fixed }
