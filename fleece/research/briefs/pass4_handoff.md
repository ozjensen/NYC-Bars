# FLEECED pass 4: hand-off from the lead (15 December 2026)

Read all of this before touching code. Where it conflicts with older notes, this wins.

## 1. Where the build stands

Pass 3 is in the repo and checked: 100 days, 304 tests, `python -m pipeline.validate --deep` clean,
the live day played in both looks. Every trade reason is about the man `Grade.parts` says carries
it; the answer names him; the memo holds a per-man table that adds up. Reports:
`research/briefs/reasons_v3_{build_report,review,fix_report}.json` (read the fix report's
`not_fixed` list: this pass exists because of it). CLAUDE.md, section "What pass 3 left", has the
lead's measurements.

Three things are wrong with where pass 3 ended. They are connected.

**A. The reasons can be used as a hint for the call.** In `site/js/app.js` the reasons appear after
the first call tap, and `choose()` can then be called again, so a player may read the four reasons
and change the call. Because each reason now names the man who matters, "more reasons about the man
you get" meant yes 72 times of 82. Pass 3 kept lazy play under 55 only by choosing which questions
are scored (`days.py` `SIDE_AIM`, the side model in `lazy.py`), which cut the scored trades keyed on
talent from 85 to 57 and still left a thin margin. That is tuning around a leak. Close the leak.

**B. Good questions are being left out for layout reasons, not truth reasons.** 118 days became 100.
Lead's measurements on the 716 qualifying trades (scripts: `lead/wrongman.py`, `lead/budget_why2.py`
in the scratch folder):
- 91 trades are left out as "wrong man": some reason could only be written with an old side-based
  template, which `about_right_man` rejects. 104 such reasons in all (keys among them: risk 12,
  talent 6, control 2). Two causes, measured by switching `explain.fits` off (`lead/wrongman2.py`):
  for 57 of them the right-man sentence exists but does not fit ONE line at 390 px; for the other
  47 no right-man template holds at all, mostly because the same-fact guards (`_risk_same_man`,
  `_risk_thin_same_man`, `_short_career_same_man`) leave nothing to say about the man: for example
  T60628-PHI and T60818-SDN (talent, one man, "The man you give up had 2.3 WAR last year."),
  T61222-CIN (money), T60889-SLN (risk, a side).
- 151 trades are over the question-screen limit of 120 words: median 6 words over, 105 of them by
  10 or fewer. The limit is the same for a one-for-one and a seven-player deal.
- 81 trades are over the memo limit of 160 words because the per-man table is counted as prose
  (median 13 over). The table also pushed other memo content out 1,691 times.
- 47 trades and 29 signings are over the 90-word reveal limit, median 3 words (signings at most 3).
Bigger deals are the most interesting questions in the pool. They should be in the game.

**C. A few sentence types still read wrong** (section 3c).

## 2. Decisions the lead has taken (do not reopen; report disagreement with evidence)

1. **The call locks when it is tapped.** Two taps per question is the owner's own rule ("the call,
   then the one factor that matters most"). A setting `lock_call` in `site/config.json` (true) lets
   the owner turn it back; with it false the game behaves as it does today.
2. **Lazy play is measured on what a player can actually do.** With the call locked, a call can only
   use what is on the question screen before the call: the club panel, the GET / GIVE row, the
   cards, the ask, the month. A reason choice may use everything, including the player's own call.
3. **Reading limits scale with the size of the deal, and the table is a table.** Numbers in 3b.
4. **A reason may take two lines at 390 px.** One line is preferred, never three. A true sentence
   about the right man always beats a shorter sentence about the wrong one.
5. **Valuation stays as it is**, including the reserve-clause years (no pay counted, seven seasons;
   the table says "pay not counted (no free agency yet)"). `grade.py`, `pool.py`, `roster*.py`,
   `prospects.py`, `prospect_value.py`, `projection.py`, `context.py`, `control.py`, `market.py`,
   `fit*.py`, `constants.json` are read-only and the pool is not rebuilt.
6. **Need stays at its measured size.** It is shown and said truthfully; it is never claimed to
   decide a deal it does not decide.

## 3. What this pass must do

### 3a. Lock the call (site/js/app.js, site/config.json, site/index.html, tests/e2e)

- `site/config.json`: add `"lock_call": true`.
- With `lock_call` true: the first tap on a call button sets the call for good. The other three
  buttons become disabled (the `disabled` attribute, visibly dimmed, not focusable, number keys 1 to
  4 no longer change the call) and the chosen one stays marked. Then the reasons appear, as now.
- The locked call survives a reload. Today nothing is saved until the reason is tapped, so a player
  could tap a call, read the reasons, reload and choose again. Save the pending call when it is
  tapped (in the day's progress in `store`, for example `pending: {i, call}`), and when the question
  is drawn again restore it: call locked, reasons showing. Clear it when the answer is committed.
  The same holds for the Extra innings.
- Wording: the "How it works" line and the intro say that the call locks when you tap it. Keep it
  to a few words ("Make the call. It locks when you tap."). No new screen, no confirm step, no
  timer.
- Looks: a locked, not-chosen call button must be plainly dimmed and the chosen one plainly marked
  in base, cardboard and nightgame, with text contrast of the chosen one at least 4.5 to 1.
- `tests/e2e/play_day.cjs`: on the first scored question, tap a call, then try to tap another:
  the call must not change; reload: the call is still locked and the reasons are showing. With
  `lock_call` false (the test may serve a patched config) the call can still be changed. Keep every
  existing check.
- Screen-reader text: the group's label or a short live message says the call is locked.

### 3b. Limits that fit the deal (pipeline/days.py, pipeline/words.py, pipeline/validate.py, tests/e2e/render_check.cjs)

One definition, in one place (put the numbers in `words.py` and have `days.py`, `validate.py` and
the render check read the same rule; the render check may carry its own copy of the numbers if a
test proves the two agree). `men` = players in the deal, counting a player to be named.

| Screen | Limit |
|---|---|
| Question, prose before any tap | 120 words for a signing, a Rule 5 pick or a deal of two men; 12 more for each further man; never more than 168 |
| Open cards on the question screen | 4, as now |
| Reveal before any tap | 95 words; 5 more for each man beyond two; never more than 115 |
| Memo prose behind "Read the memo" | 160 words, NOT counting the per-man table |
| The per-man table | at most 8 men; each row within its two lines at 390 px (the name line and the detail line); a deal of more men than 8 is left out |
| A reason | at most two lines at 390 px and 430 px, at most three at 360 px; one line preferred |

- With the table out of the prose count, put back memo content that was dropped only to make room
  for it, in the reverse of the drop order the pass-3 builder reported (last bullet, a side's
  bullets, the club's finish, the club's stance, a second bullet, the fairness line, the club strip
  after the move), as far as 160 words allow. The summary and the what-if are never dropped.
- Reasons: try the right-man templates at one line first, then at two lines, before any other
  wording. Where the same-fact guards leave no fact for a man, give the templates another fact that
  is printed on his card and is not the other reason's fact: his OPS+ or ERA+ last season, his
  plate appearances or innings last season, his career WAR and seasons, his age with his seasons in
  the majors. Each new form is a registered template with a truth condition, and
  `words.same_fact_twins` must still pass. Retire the old side-based trade templates as a fallback:
  if no true sentence about the right man can be written in two lines, the question is left out and
  counted. Expect that count to be near zero; report it with the ids.
- Nothing wider than the window, no clipped text, at 360, 390 and 430 px in all three looks, as now.
- The two-line reason must look intended in both looks (line height, the number badge aligned to the
  first line, tap target at least 44 px high).

### 3c. Wording (pipeline/explain.py; reveal.py only if needed)

Every sentence stays a template with a truth condition that the validator re-derives.

1. **"that decides it" only when it does.** Today the tail is "that decides it" whenever switching
   the key input off changes the call at all (`_tail`, `k in g.hinges`), including Walk away to Lean
   no. New rule:
   - switching it off crosses from yes to no or no to yes: "that decides it";
   - it only changes the strength on the same side: "that is what makes this a Walk away, not a Lean
     no" (the call, then the what-if call);
   - it pulls against the call: "that is what keeps this from being a Do it" (as now);
   - it changes nothing: "that is the biggest reason" / "the biggest point against the call" (as now).
   The same rule in the plural forms and in the generic sentence.
2. **Talent in a one-for-one of big leaguers is a comparison.** Always "You get the better player:
   X, x WAR projected next season, against y for Y" or "You give up the better player: ...", never
   "You give up the weakest player in the deal". In bigger deals, when the man who carries talent is
   the weak one, say what he is in plain words ("You give up little in Gonzalez: 0.1 WAR projected
   next season") and never let a throw-in be "the weakest player in the deal ... that decides it".
3. **The signing price sentence is too long.** "Paid like a 0.9-win player, while Fletcher's record
   as it stands, before aging, is worth about 3.8 WAR in the playing time he can expect." It must
   stay true (pass 3's review: the figure is his rate as it stands times the playing time the
   projection expects, not an average of his seasons, so it may not be called one) and it must pass
   `words.record_claims`. Aim for something a fan says: "Paid like a 0.9-win player; on his record
   as it stands he plays like a 3.8-win one." Choose the shortest wording that is true; 22 words at
   most.
4. **A key about a man with no visible record.** When the day builder chooses the scored five,
   prefer questions whose key sentence is about a man whose card shows a record (a soft preference,
   after the hard rules).
5. Read 25 scored trades and 10 signings of the rebuilt days end to end and fix what a front-office
   person would not say. Report five sentences before and after.

### 3d. Lazy play with a locked call (pipeline/lazy.py, pipeline/validate.py, pipeline/days.py)

- A lazy player is now a pair: a call rule that sees only the question screen, and a reason rule
  that sees everything. Rebuild `lazy.players()` on that footing.
  - Call rules (question screen only), each a single cue, no weighing: always Do it / Lean yes /
    Lean no / Walk away; random; deal shape (more prospects in or out); kind (yes to trades and no
    to signings, and the reverse); the side with more last-season WAR; the younger side; the side
    with more seasons of control; a winning club says yes; a cheap signing says yes (pay-as-wins
    under his last-season WAR). Use the strong form (Do it / Walk away) and the lean form of each.
  - Reason rules: first reason; commonest-key order; the reason about the side the call favours;
    the reason with the biggest number; a held-out wording model for the key given the call (fitted
    on half the days, scored on the other half, four splits as now).
  - The limit of 55 applies to every pairing of a call rule with a reason rule, on the scored sets.
    State every score.
  - For information only, with no limit: a held-out model that WEIGHS the card (kind, month, counts
    of men and prospects each way, ages, last-season WAR in and out, control and pay tags, the
    club's record band and strong / weak flags, contract years and pay-as-wins). Weighing the card is
    playing the game, not dodging it; its score says how much of the sharp call can be read off the
    question screen, which the owner will want to know. Report it per kind.
- The players that read the reasons to choose the call ("read the reasons", the two side players,
  the side model, the wording model's call) are no longer possible in the app. Keep them in a
  separate table, "only if the call could be changed", printed by the validator for information,
  with no limit. Drop the read-gap limit for the same reason.
- `days.py`: take out what existed only to fight that leak: the side model's term (`SIDE_AIM`), the
  read-gap term (`GAP_AIM`, `W_GAP`, `READ_GAP_TARGET`). Keep the terms that fight card-only cues
  (deal shape and the rest) and add the card model if it is needed to stay under 55. Then raise the
  scoreable share as far as the limits allow.
- Target: at least 118 days of 5 scored + 5 extra, more if the pool allows; every hard rule of the
  day builder as before (no repeats, Rule 5 never scored and at most one a day, the mix rules, two
  different players with the same name never on one day). Report days, questions used by kind,
  questions left out by cause, and the key mix in the scored five (the talent share should come back
  toward its natural level).

### 3e. Guards

- `python -m pipeline.days`, then `python -m pipeline.validate` and `--deep`, both clean.
- The FULL pytest suite (about 14 minutes; run it in the background and keep working). New tests:
  the limits table (a deal of four men gets 144 question words, and so on), the tail rule (a key
  that only changes strength never says "decides it"), the one-for-one comparison, the lock setting
  present in the config, the lazy pairing table under 55.
- `tests/e2e/play_day.cjs` on the live day (day 3 by `launch_date` 2026-12-13) and one practice day,
  in nightgame and cardboard; `tests/e2e/render_check.cjs` through `validate --deep`.
- The text-only checks from pass 3 (`words.record_claims`, `words.same_fact_twins`), the truth check
  of every reason, memo sentence and table number, and the blindness check must still pass. Do not
  weaken a guard to make it pass. If a class of question cannot be told truthfully, leave it out and
  count it.

## 4. What the owner must never see

- A sentence about the wrong man, or a number that is not on the page or cannot be re-derived.
- A name, club, league, park or year before the answer.
- "that decides it" about something that does not change yes to no.
- A table that does not add up to the printed net.
- A call that can be changed after the reasons are showing (with the setting on).
- A page wider than the phone, clipped text, or a reason on three lines at 390 px.
- Two reasons that are the same fact.
