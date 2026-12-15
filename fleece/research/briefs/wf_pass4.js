export const meta = {
  name: 'fleeced-pass-4',
  description: 'FLEECED pass 4: the call locks when tapped, reading limits that fit the size of the deal so the bigger trades come back, last wording fixes; rebuild the days; independent check; fixes',
  phases: [
    { title: 'Build', detail: 'lock the call, limits by deal size, right-man reasons on two lines, wording, lazy play on a locked call, days rebuilt', model: 'opus' },
    { title: 'Verify', detail: 'independent: the lock in a real browser, truth of every sentence and table, rendered pages, lazy play, a fresh read as a fan' },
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
context: its "Hard rules" bind this work, and its section "What pass 3 left" is the reason for this pass. The
owner is an analyst, not an engineer. Their words: "We need to improve everything. I don't love the logic and
descriptions. It doesn't account for team strengths/weaknesses when that is a component of trade. I also don't
love the reasons for trades can we improve that?" and "Try to make sure the game is something people will want
to play" and "Want to make this as fun / as good a baseball IQ tester as humanly possible" and, from the
original brief, "Everything shown must come from the data. Never write facts from memory."

READ FIRST, ALL OF IT: ${SCRATCH}/words_v4/HANDOFF.md
It says where the build stands after pass 3, the decisions the lead has taken, and exactly what this pass must
do (sections 3a to 3e) and what the owner must never see (section 4). Where it conflicts with older notes, it
wins. Background: the three reports of pass 3 in ${ROOT}/research/briefs/reasons_v3_build_report.json,
reasons_v3_review.json and reasons_v3_fix_report.json; the pass 3 hand-off reasons_v3_handoff.md in the same
folder (how Grade.parts and the talent switch work); the grade's own description at the top of
${ROOT}/pipeline/grade.py.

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
  6. Scratch files go under ${SCRATCH}/words_v4/ (or the folder your stage names), never in the repo. Use
     absolute paths for every scratch output so nothing lands in the project by mistake.
  7. Plain words for an analyst who is not an engineer, in everything the player reads and in your report.
     No arrows, no em dashes, no jargon like "delta", "neutralised", "surplus", "the model".
`

const PROGRESS = (file) => `
KEEP A PROGRESS NOTE. As you work, keep ${SCRATCH}/words_v4/${file} up to date (what is done, what is next,
any decision you took and why). If you are cut off, the next agent starts from that note. If the note already
exists when you start, read it and CONTINUE from where it stops instead of starting again.
`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string', description: 'Plain-English account of what changed for a player, with three full examples copied from the rebuilt day files (a trade of four or more men, a one-for-one trade keyed on talent, a signing keyed on price): public half, reasons, summary with its ending, what-if, memo points, the table' },
    lock: { type: 'string', description: 'How the call lock works (tap, disabled buttons, keys, reload, extras, the setting off), which files, what the e2e test now proves' },
    limits: { type: 'string', description: 'The limits rule as implemented and where it lives; how many trades and signings each old limit left out and how many the new ones leave out, by cause; reasons on one / two lines; how many questions still have no right-man sentence, with ids; memo content put back' },
    wording: { type: 'string', description: 'Each item of section 3c: the rule now, counts of each ending over the scored questions, five sentences before and after' },
    lazy: { type: 'string', description: 'Every call rule paired with every reason rule on the scored sets (the full table of scores), the held-out wording model, the for-information tables (only if the call could be changed; the model that weighs the card, per kind), what was removed from days.py and what the scoreable share is now' },
    days: { type: 'string', description: 'Days and questions built, used by kind, left out by cause, key mix in the scored five (before and after), yes/no splits' },
    checks: { type: 'string', description: 'Exactly what was run and the result on the FINAL files: validate plain and --deep, full pytest (counts), e2e play (which days, which looks), render check lines' },
    files_changed: { type: 'array', items: { type: 'string' } },
    open_issues: { type: 'string', description: 'Anything not done, anything you disagree with in the brief, anything the lead should decide' },
  },
  required: ['summary', 'lock', 'limits', 'wording', 'lazy', 'days', 'checks', 'files_changed', 'open_issues'],
}

const BUILD = `${COMMON}
YOUR JOB: BUILD PASS 4 (sections 3a to 3e of the hand-off file).

WAIT BEFORE EDITING. The lead's own full test run is still using the files as they are. Do not edit, create or
delete anything under ${ROOT}/pipeline, ${ROOT}/site or ${ROOT}/tests until the LAST line of
${SCRATCH}/lead/pytest_after_v3.log starts with "exit" (check it with tail -1; it should be there by about
14:15 UTC; if it is still missing at 14:40 UTC go ahead anyway and say so in your report). Use the wait to read
and plan: nothing below needs an edit before step 3.

Order of work:
  1. Read the hand-off file. Read the pass 3 fix report's not_fixed list. Then read, in the day files as they
     stand, 12 scored trades and 5 scored signings end to end: ${SCRATCH}/lead/brief.py prints them
     (\`python ${SCRATCH}/lead/brief.py trade 1 8 scored\`; it reads site/days). ${SCRATCH}/lead/why.py <id ...>
     prints a decision's grade: every input's effect and what the call would be without it.
     ${SCRATCH}/lead/wrongman2.py and ${SCRATCH}/lead/budget_why2.py are the lead's measurements of what is left
     out and why: run them, they are your before numbers.
  2. Read the code you will change: site/js/app.js, view.js, store.js, core.js, site/config.json, index.html;
     pipeline/explain.py (reason_for, fits, _named_forms, the t.* templates and their same-fact guards, _tail),
     words.py, days.py (Item, the limits, the scoreable choice and its aims), lazy.py, validate.py;
     tests/e2e/play_day.cjs and render_check.cjs.
  3. 3a, the lock: app.js, store, config, the How it works text, the three looks' styles for a locked call,
     play_day.cjs. Play a day yourself in a browser afterwards.
  4. 3b, the limits: one rule in words.py used by days.py, validate.py and the render check; the table out of
     the memo prose count; reasons on up to two lines; the further card facts for a man the same-fact guards
     leave bare; the old side-based trade templates retired as a fallback.
  5. 3c, the wording: the ending rule, the one-for-one comparison, the price sentence, the soft preference.
  6. 3d, lazy play on a locked call: lazy.py, validate.py, days.py; then rebuild the days and tune only what
     the hand-off allows. Aim for at least 118 days.
  7. 3e, the guards: \`python -m pipeline.validate --deep\`, the FULL pytest suite (about 14 minutes: run it in
     the background and keep working), tests/e2e/play_day.cjs on the live day (3) and one practice day in
     nightgame and cardboard (NODE_PATH=/opt/node-tools/node_modules node tests/e2e/play_day.cjs <day> mixed
     <shots-dir> <look>).
  8. Reading pass: print 25 rebuilt scored trades (at least 8 of them deals of four or more men) and 10
     signings and read them as the owner would. Is the key reason about the right man, would a front-office
     person say it this way, does the ending claim only what is true, is every number on the page, does the
     table add up? Fix what fails and read again.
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
    read_as_a_fan: { type: 'string', description: 'For the 30 questions you read end to end: how many had a key reason about the right man, said the way a front office would, with an ending that claims only what is true; the five best and five worst sentences now, verbatim with day and question' },
  },
  required: ['verdict', 'summary', 'findings', 'checks_passed', 'read_as_a_fan'],
}

const VERIFY = (built) => `${COMMON}
YOUR JOB: CHECK THE BUILD INDEPENDENTLY. You did not write it. Assume nothing it says about itself is true
until you have seen it. You edit NO file in the repo (checksum pipeline/, site/ and tests/ at the start and at
the end and report that they match). Your scripts, logs and screenshots go in ${SCRATCH}/words_v4_verify/,
always by absolute path.

The builder's report:
${JSON.stringify(built, null, 1).slice(0, 26000)}

The pass 3 reviewer left working scripts in ${SCRATCH}/words_v3_verify/ (tv3_reasons.py and tv3_memo.py: truth
of reasons and memo by recomputation; blind_v3.py; same_fact.py; price_sentence.py; risk_sentence.py;
wording_counts.py; lazy/; browser/full.cjs, contrast.cjs, shots.cjs, myplay.cjs; breaks/; grade_check.py).
Reuse and adapt them; write your own where the structure changed.

WHAT TO CHECK
  1. THE LOCK, in a real browser at 390 x 844, in nightgame and cardboard, on a scored question and on an
     Extra inning: after the first call tap, can the call be changed by tapping or clicking another button, by
     the number keys, by Tab and Enter or Space, by calling .click() on a disabled button from the page, by
     reloading, by reloading twice, by going to another day and back, by opening the same day in a second tab?
     Are the reasons hidden until a call is made (in the page as drawn; the day file's public half holds them
     and that is accepted)? With "lock_call": false served from a scratch copy of the site, does the old
     behaviour return? Is a locked, not-chosen button plainly dimmed and the chosen one readable (contrast)?
     Does the progress saved in the browser stay sane (a pending call is cleared on commit; no question is
     left half-answered after a full day)?
  2. TRUTH, by your own recomputation from the pool (python: pipeline.pool.load(), each Decision has .grade),
     for all questions: every reason, the summary and ITS ENDING, the what-if, every memo point, every table
     cell. In particular: (a) each sentence about an input is about the man Grade.parts says carries it and
     says the right direction; (b) "that decides it" appears only where switching the key off crosses between
     yes and no, the "makes this a X, not a Y" ending names the right two calls, and "keeps this from being"
     likewise; (c) every "better player" comparison is true by projection and a one-for-one of big leaguers
     keyed on talent always uses it; (d) the price sentence is true and claims no averaging; (e) the table rows
     plus fit and race lines add up to the printed net; (f) no two reasons on a question are the same fact,
     counting the new card facts (OPS+ or ERA+, playing time, career) against each other and against the
     others; (g) any new fact printed in a reason is on that man's card on the question screen.
  3. BLINDNESS: no name, club, league, park or year anywhere in the public half; real names in the sealed half.
  4. THE RENDERED PAGE, un-emulated (isMobile false), at 360, 390 and 430 px, in nightgame and cardboard, for
     every question and reveal: nothing wider than the window, no clipped text, and the hand-off's limits table
     as rendered (question prose by size of deal, 4 open cards, reveal, memo prose without the table, table rows
     within two lines and at most 8 men, reasons on at most two lines at 390 and 430 and three at 360). Check
     the limits rule in words.py against the hand-off table yourself, number by number. Look at screenshots
     yourself for at least: the live day's five questions and reveals with the memo open, a deal of six or more
     men (question and memo), a question with a two-line reason in each look, one in the reserve-clause era.
  5. PLAY: tests/e2e/play_day.cjs on the live day and two practice days in both looks; then play one full day
     yourself (five scored, the end screen, share text, then the extras) and report console errors and
     anything a player would trip on, including how the lock feels on a mis-tap.
  6. LAZY PLAY on the scored questions, with the call chosen from the question screen only: write your own
     single-cue call rules (the hand-off lists them; add any you think of) and reason rules, score every
     pairing, and compare with the validator's table. Limit 55. Separately, for information: your own held-out
     model that weighs the card, per kind, and the old "only if the call could be changed" players.
  7. THE DAYS: count; 5 scored + 5 extra each; no decision twice; Rule 5 never scored and at most one a day;
     no two different players with the same name on one day; key mix and yes / no mix of the scored five; how
     many deals of four or more men are in the scored five now against the pass 3 build
     (${ROOT}/research/briefs/reasons_v3_fix_report.json has its numbers; the pass 3 day files are in git
     history, which you must not touch: use the reports).
  8. GUARDS: validate (plain and --deep) exit 0; full pytest; plant eight faults on scratch copies (a wrong
     man in a memo sentence; a table cell that breaks the sum; a real name in a reason; "that decides it" on a
     key that only changes strength; a duplicated fact; a number not on the page; a reason long enough for
     three lines at 390; a deal of nine men) and report which the PLAIN validator catches and which only the
     deep one does.
  9. READ AS A FAN: 30 questions end to end (20 scored trades across different days, at least 8 of four or
     more men, and 10 signings). Quote the five best and five worst sentences.

Verdict "unsound" if a false sentence, a wrong-man sentence, a table that does not add up, a name before the
answer, a broken page, or a call that can be changed after the reasons show (with the setting on) reaches a
player on the scored questions; "sound_with_fixes" if only smaller faults.
${PROGRESS('PROGRESS_VERIFY.md')}`

const FIXED = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    fixes: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, action: { type: 'string' }, evidence: { type: 'string' } }, required: ['finding', 'action', 'evidence'] } },
    not_fixed: { type: 'array', items: { type: 'string' } },
    examples: { type: 'string', description: 'Three full questions from the final day files (a trade of four or more men, a one-for-one trade keyed on talent, a signing keyed on price): public half, reasons, summary with its ending, what-if, memo points, the table' },
    checks: { type: 'string', description: 'validate plain and --deep, full pytest counts, e2e, render check, the lazy table, days and questions by kind, on the FINAL files' },
    files_changed: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'fixes', 'not_fixed', 'examples', 'checks', 'files_changed'],
}

const FIX = (built, review) => `${COMMON}
YOUR JOB: FIX WHAT THE INDEPENDENT CHECK FOUND, then rebuild and rerun everything.

The builder's report (shortened):
${JSON.stringify({ summary: built.summary, lock: built.lock, limits: built.limits, lazy: built.lazy, days: built.days, open_issues: built.open_issues }, null, 1).slice(0, 14000)}

The independent check:
${JSON.stringify(review, null, 1).slice(0, 32000)}

Its scripts and screenshots are in ${SCRATCH}/words_v4_verify/. Rerun the ones that failed after your fixes.
Fix every blocker and major finding. Fix a minor one when it is cheap. Where you disagree with a finding, say
why with evidence instead of changing the code. The same file limits as the builder: valuation files are
read-only. Do not weaken a guard to make it pass. If a class of question cannot be told truthfully, leave those
questions out of the days and say how many.
Finish with: \`python -m pipeline.days\`, \`python -m pipeline.validate --deep\`, the FULL pytest suite,
tests/e2e/play_day.cjs on the live day and one practice day in nightgame and cardboard, and screenshots at
deviceScaleFactor 2 of: a trade question with a call locked and the reasons showing, its reveal with the memo
open, a deal of five or more men with the memo open, a signing reveal with the memo open, and the end screen,
in both looks, into ${SCRATCH}/words_v4/shots_final/.
${PROGRESS('PROGRESS_FIX.md')}`

phase('Build')
const built = await agent(BUILD, { label: 'build:pass-4', phase: 'Build', schema: BUILT, model: 'opus' })
if (!built) return { error: 'the builder returned nothing: read words_v4/PROGRESS.md and resume' }

phase('Verify')
const review = await agent(VERIFY(built), { label: 'verify:pass-4', phase: 'Verify', schema: REVIEW })
if (!review) return { built, error: 'the verifier returned nothing: resume the run' }

phase('Fix')
const needsFix = review.findings.some((f) => f.severity !== 'minor') || review.verdict !== 'sound'
const fixed = needsFix
  ? await agent(FIX(built, review), { label: 'fix:pass-4', phase: 'Fix', schema: FIXED, model: 'opus' })
  : null
return { built, review, fixed }
