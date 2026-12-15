# Pass 5: fix what the independent re-check of pass 4 found (15 December 2026)

Written by the lead for the pass-5 builders and checkers. Where this conflicts with older notes, this wins.

## Where the build stands

Pass 4 was built, checked, fixed, and then checked again by three independent agents on the final files
(122 days). Their full reports are in `research/briefs/pass4_recheck.json` (keys
`recheck:lock-and-screens`, `recheck:truth-lazy-days`, `recheck:fan`). **Read the report(s) your job names
in full before touching anything**: each finding carries its evidence (day and question numbers, script
paths under `/tmp/claude-0/s/458394714326/scratchpad/recheck/`) and a proposed fix.

What held: the scored-question lock (every attack failed), 4,880 page renders clean, every reason, summary,
what-if, memo point and table row true and about the right man, tables add up, blindness clean, the plain
validator caught all 14 planted faults.

What did not hold is the list below. The owner's words still govern: "We need to improve everything. I don't
love the logic and descriptions", "Try to make sure the game is something people will want to play",
"Everything shown must come from the data. Never write facts from memory."

## What the lead has already done (do not redo, do not edit these files)

`pipeline/pool.py` and `pipeline/fit.py` (lead's files) now apply **record checks** after every other rule
(`pool.CHECK_REASONS`):

1. **A multi-year signing is a question only when its length has been checked against a published report**
   (`pipeline/fa_checked.json`, read by `pool.fa_checked()`; a filter, never shown). The fan's blocker was
   right: a rebuilt length joins a contract to a later option year or extension about one time in eleven.
   The list is empty today, so **only one-year signings qualify: 190** (they were 701 with the multi-year
   ones). A separate job is checking the 511 multi-year deals; verified ones will come back later and the
   days will be dealt again then. Build everything so that it works with 190 signings now and about 600 later.
2. **A control line that rests on estimated service time must agree with the record of free-agency grants**
   (`pool.control_line_issue`): "club control ends after this season" needs a grant that autumn; "one more
   season" must not be followed by a grant this autumn; a December non-tender at or after the season the card
   calls his last keeps the trade out. 95 trades out (80 of them were in the 122 days, 36 scored), **621
   trades qualify**.
3. Decisions that fail only a record check still count when the verdict bars are fitted (`Decision.bar_ok`),
   so the bars and every grade are exactly as before (checked: 18,433 decisions, no verdict, net or key
   differs).

The pool on disk (`data/derived/pool.pkl`) is the new one. **The day files in `site/days/` are still the old
122-day set and no longer pass `validate --deep`** (they hold questions that no longer qualify) until the
days are rebuilt, which is the last builder's job, not the first two's.

## Lead's decisions on the findings

Numbers like "truth 3" are the finding's place in its report (listed at the end of this file).

### Decisions about rules

- **Lazy limit (truth 1).** The 55 limit is for play that does not read the card or reads ONE cue per kind
  (the table in `pipeline/lazy.py`). A rule that weighs three card facts (pay against his record, length,
  age) is reading the card: that is the skill being tested, and a player who does it steadily should land
  about where Scout starts. So: keep the existing table and limit as they are; add the reviewer's
  count-of-signs rules (three signs per kind, their two-sign versions, the two-cue signing table) to
  `lazy.py` as a second, **reported** family with its own alarm at **60.0** (half-way from Scout to
  Assistant GM), on the full scored set and on the held-out halves; print both families' top scores in the
  validator's output; say all this in `lazy.py`'s docstring. Do not squeeze the scored fives to push the
  reported family down: the alarm is there to tell us if the game ever becomes mechanical.
- **The pay of a bargain (truth 3).** By the grade's rule ("switch money off = nobody costs anything") the
  pay of a man projected above his pay can still be the biggest mover, but the reason then reads backwards
  ("paid below his market" as the accepted reason for a no). Decision: **a decision whose FIRST key is money
  carried by a man projected above his pay (the same test `explain.py` uses for "earns his pay") is not used
  in any day.** When such a money input is only the SECOND accepted key, keep the decision out of the days
  as well unless the money reason can be left off the screen and off the accepted list without touching
  `grade.py`. Report the counts either way. The grade itself is not changed.
- **Mis-taps (lock 2, 3, 4).** (a) Nothing moves under the finger at the tap: no `scrollIntoView` at the
  tap. (b) A short **grace** before a call locks: new setting `lock_grace_ms` in `site/config.json`
  (default **1200**; 0 = lock at once, as now). During the grace the tapped call shows that it is about to
  lock (a filling bar or ring and the words "Locking... tap another to change"), the reasons are NOT shown,
  nothing is saved, and tapping another call (or pressing another number key) switches and restarts the
  grace. When it runs out the existing lock path runs unchanged (same saving, same stale-tab guards).
  Closing the page during the grace means no call was made. (c) When the reasons appear they ignore taps and
  keys for `reason_delay_ms` (default **500**). (d) `e.repeat` key events are ignored; number keys do nothing
  while the How it works dialog is open. The lock tests must be extended to cover the grace: a second tab,
  a reload and a stale tab during the grace must not be able to produce two different locked calls.
- **Lean against Do it (fan 7).** No grade change. One sentence in How it works and one under the table.
  The numbers come from `pipeline/constants.json: verdict` (trade abs 1.129 / rel 0.564 of the deal's size;
  signing 0.699 / 0.28), never typed by hand: write them into the day index or the config when the days are
  built and have the page read them.
- **Seasons of control are an estimate (fan 2).** Say so in How it works in one plain sentence (no source
  lists service time; the game rebuilds it from debut date and playing time; trades where the record
  disagrees are left out).
- **Contract lengths (fan 1).** Say in How it works, in one plain sentence, that a signing's length and
  dollars are rebuilt from the public record and that multi-year deals are used only when a published report
  gives the same length.

### Screens builder (site/, tests/e2e/): lock 1 to 5, 7 to 9; fan 3, 7, 9 to 12, 14; truth 9

- lock 1 (BLOCKER): the Extra-innings stale-tab hole, both places, with tests E1 to E3 in `play_day.cjs`.
- lock 2 to 4: as decided above (grace, no jump, reason dead time, key guards).
- lock 5: Locked mark at 12 px or more; before the tap, four words under "Your call" ("One tap. It locks.",
  or with the grace on: wording that is still true).
- lock 7 / fan 9: end-screen rows and the Extra innings button styled in Night game (and Cardboard, cheaply);
  label "Extra innings: 5 more" with "not counted" beneath.
- lock 8: the memo's club strip on one row at 360 and 375 px; the two three-line table rows.
- lock 9 / fan 10: practice-day "Tomorrow" line; "coach seen" kept for the visit when it cannot be saved; a
  favicon (drawn, no marks or logos); heading "Wins after pay, man by man".
- fan 3: over the four reasons, say what is being asked: "Which of these moves the call the most? It can be
  the thing holding it back." Keep the coach line under the reasons for a player's first three days. On a
  reveal where the key pulls against the call, the score line says so ("The biggest mover here pulled toward
  yes"); the sealed data already says which way each input pushes (see the words builder for any field you
  need added, and write the request in the shared notes file).
- fan 11: one line under the title on the end screen, from the config's title ladder ("2 more points for
  GM"); the ladder in How it works.
- fan 12: get the four answers onto the first screen at 360x640 and 390x844 for an ordinary question where
  that can be done safely (smaller header and pips on question screens; the club strip folded to one line
  until tapped). Measure before and after on 20 questions; do not shrink text below 12 px.
- fan 14 / truth 9: How it works cut to one screen with a "More" fold; it must say: two taps, the call locks,
  what the reason question means (the reviewer's sentence: "The reason that counts is the one that moves the
  call the most if you take it away."), the Lean / Do it sentence, the ladder, the two estimate sentences
  above, results do not count. Remove or recompute the "17" figure (ask the words builder's validator, do not
  type a number by hand that nothing checks).

### Words builder (pipeline/explain.py, reveal.py, cards.py, words.py, validate.py and their tests):
### truth 2, 4 to 8, 10 to 12, 14, 15; fan 4, 5, 6, 13; lock 6

- truth 2: surnames from the official last-name column for every man (the particle list goes); one function,
  used by `explain` and `reveal`; test over every man in the pool.
- truth 4 / fan 13: one label per man through a question; levels written out; two men leaving are told apart
  by position and age.
- truth 5: "for his one season"; in season, the talent reason built from the row the card shows first (or
  both); no minimum-pay reason for a minor leaguer unless pay is on his card; reserve-era man of 35 or more:
  "for as long as he plays".
- truth 6: odds in tenths, one wording per man per question; no "is no sure thing" at 8 in 10 or better.
- truth 7 / fan 5a: a "points to" figure above (or below) every season quoted must say why in a few words
  from the grade's own inputs (playing time, age), or be left out.
- fan 5b, 5c: "little" never beside a table line of 1.0 or more without "more in later seasons"; the answer
  line quotes the same figure the table uses.
- truth 8 / lock 6 / fan 5d: the later-seasons note on reserve rows too when a row is 0.5 or more off its
  printed WAR; the rounding remainder in its own line or the largest row, never in the race line.
- truth 10, 11: talent reason about the man the summary names; "better player" only of the highest
  projection among those named; "a cup of coffee" and "N WAR last season" for one man and season are the
  same fact.
- truth 12 / fan 4: the two model-talk templates ("record says X; projection says Y", "How far to trust the
  record of X") reworded so the line says the direction and the plain cause, as the fan's example does.
- fan 6: reveal labels: the forecast is called the forecast ("Forecast on the day: Do it, +1.7 wins"), a
  man's row says "then produced 4.0 WAR", the last line reads "What happened: 0.5 wins ahead ..." with the
  short bracket the fan proposes. If a label lives in `site/js`, ask the screens builder through the shared
  notes file rather than editing it.
- truth 14: "MEX" as a plain level word; "in the league" when the league had no divisions (the wording, not
  `context.py`, which is the lead's: do it where the sentence is built).
- truth 15: the three direct validator rules, plus one for the new control sentence if you add any.
- A man's control line on the card when it rests on the estimate: leave the card as it is (the How it works
  sentence covers it), but the validator must fail a day file that holds a decision with `ok == False` in
  the pool (it already does under `--deep`).
- While you work, build days ONLY into a scratch folder
  (`python research/days_from_pool.py . data/derived/pool.pkl <scratch dir>`), never into `site/days`.

### Days builder and finisher (pipeline/days.py, lazy.py, then everything): truth 1, 3, 13; fan 8

- The lazy decision and the bargain-pay decision above.
- truth 13 / fan 8: at most three signings in a scored five (with 190 signings today the mix will lean to
  trades; let the pool decide the mix and report it); the opening question is not always a signing (vary by
  day from the seed, still a short read); at most three of one call in a scored five; one club and season at
  most once a day.
- Make as many days as the rules allow; report the count and what limits it. Then the full round on the
  final files: `python -m pipeline.validate`, `--deep`, the FULL pytest suite, `play_day.cjs` on the live
  day (3) and one practice day in Night game, the render check lines.
- Collect anything the first two builders left for you in the shared notes file.

## What nobody on this pass may do

- Edit the lead's files: `grade.py`, `pool.py`, `players.py`, `market.py`, `control.py`, `service.py`,
  `roster*.py`, `prospects.py`, `prospect_value.py`, `projection.py`, `context.py`, `fit*.py`,
  `constants.json`, `fa_checked.json`. Do not rebuild the pool. If one of them looks wrong, report it with
  evidence.
- Run any git command. Write a fact from memory. Put a name, club or year on the public half.
- Use an arrow, an em dash, or a word like "delta", "neutralised", "surplus" or "the model" in anything a
  player reads.

## Shared notes file

`/tmp/claude-0/s/458394714326/scratchpad/pass5/NOTES.md`: requests from one builder to another (a field one
needs the other to add, a label that lives in the other's files). Read it when you start and before you
finish. Each builder also keeps its own progress note in the same folder so a successor can continue.

## The findings by number (titles only; evidence and proposed fixes are in the reports)

`recheck:truth-lazy-days` (verdict: unsound)

- **truth 1** (blocker): Lazy play: a plain three-sign rule that is not in the validator's table scores 55.2 of 100, and the validator's own lazy check fails when it is given that rule (narrow margin)
- **truth 2** (major): John Vander Wal is printed as "Wal" on a scored answer
- **truth 3** (major): Fourteen scored questions turn on the pay of a man who is a bargain, and the reason the player must pick reads the opposite way to its plain sense
- **truth 4** (minor): Labels: the reviewer's finding 11 is not fixed (abbreviated levels, "The player leaving" with two men leaving, one man under two labels)
- **truth 5** (minor): Small wording slips left from the reviewer's finding 12
- **truth 6** (minor): Odds wording: "about 1 in 2" covers chances from 0.41 to 0.66, and "is no sure thing" is said of a man at 9 in 10
- **truth 7** (minor): Long form of the price sentence: in 6 scored uses the figure sits on the other side of his pay from every season printed on his card
- **truth 8** (minor): Tables: 55 scored tables have a reserve-clause row far from its printed WAR with no note, and the line "Your place in the race" carries the rounding
- **truth 9** (minor): "How it works" says the reason that counts is the one that "would flip the answer"; that is true of 306 of 610 scored keys
- **truth 10** (minor): Talent reasons and notes that pick a man the reader would not call the main one
- **truth 11** (minor): Two reasons on one man that rest on the same short season
- **truth 12** (minor): 36 summaries (24 scored) fall back to the last-resort wording, which says little
- **truth 13** (minor): The days: Q1 is a signing on all 122 days, two days have four of one call, and no trade of more than four men is scored
- **truth 14** (minor): Public half: two leftovers on Extra innings, and one club line that is loosely wrong
- **truth 15** (minor): Guards: two of the five checks rest only on building the sentence again with the same code

`recheck:lock-and-screens` (verdict: unsound)

- **lock 1** (blocker): Extra innings: a tab left on the end screen reopens a locked call and can wipe extras already played
- **lock 2** (major): The page jumps at the tap, so a second tap lands on a reason
- **lock 3** (minor): A held number key makes the call and picks a reason unread
- **lock 4** (minor): A number key pressed while "How it works" is open locks a call behind the dialog
- **lock 5** (minor): The Locked mark is 10 px, and the question screen says nothing about locking before the tap
- **lock 6** (minor): 111 reserve-era tables do not add up by eye and carry no note saying why (55 on scored questions, one on today's live day)
- **lock 7** (minor): End screen: the "Today's five" rows and the Extra innings button are the browser's own default grey buttons
- **lock 8** (minor): On 360 and 375 px phones the club strip in the memo drops one cell to a second row; at 360 two table rows run to three lines
- **lock 9** (minor): Smaller things seen while playing

`recheck:fan` (verdict: unsound)

- **fan 1** (blocker): Signings are shown with a contract length the player never signed (a short deal joined to a later option or extension)
- **fan 2** (major): A scored trade is keyed on "free agent after this season" for a player reports say the club still held for another year
- **fan 3** (major): The second tap (the reason) often feels like a coin flip or a trick
- **fan 4** (major): In about one scored reveal in six the one line under the answer is model talk that does not say why
- **fan 5** (major): Memo and table lines that contradict the numbers printed beside them
- **fan 6** (major): The two "what happened" figures cannot be squared and sometimes point opposite ways
- **fan 7** (major): Where a Lean ends and a Do it or Walk away begins is never said, and on screen it looks inconsistent
- **fan 8** (major): Signings are many and alike; by the third day I could answer some without reading
- **fan 9** (minor): End screen in Night game: recap rows and the Extra innings button are flat grey and read as switched off
- **fan 10** (minor): On a practice day the end screen says "Tomorrow:" about the next day in the calendar, not tomorrow's real set
- **fan 11** (minor): The end screen gives no next rung to chase
- **fan 12** (minor): The four answers are never on the first screen
- **fan 13** (minor): Small wording faults, each a one-line template change
- **fan 14** (minor): How it works is long and leaves out what a new player asks first
