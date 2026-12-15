export const meta = {
  name: 'fleeced-words-and-screens-v2',
  description: 'Rewrite what the FLEECED player reads: reasons as facts about the deal, a memo-style write-up, club strengths and weaknesses, real prospect cards; rebuild the days; verify by playing',
  phases: [
    { title: 'Build', detail: 'explain / cards / reveal / days / validate / site: chips as facts, memo, strengths strip, prospect cards' },
    { title: 'Verify', detail: 'truth-check every sentence against the data, blindness, lazy play, a full day at phone width' },
    { title: 'Fix', detail: 'repair what the verifier proved wrong' },
  ],
}

const ROOT = '/home/user/NYC-Bars/fleece'
const SCRATCH = '/tmp/claude-0/s/458394714326/scratchpad'
const A = args || {}

const COMMON = `
PROJECT
FLEECED is a daily baseball-GM game ("Wordle for wannabe GMs"): ten real front-office decisions a day (trades,
free-agent signings, Rule 5 picks), shown blind with anonymous scouting cards. Two taps per question: the call
(Do it / Lean yes / Lean no / Walk away), then the one thing that decides it. The player is graded on the THOUGHT
PROCESS, never on the outcome. Static site, plain HTML/CSS/JS, no build step, phone first.
Project root: ${ROOT} (run Python from there: \`python -m pipeline.<name>\`). CLAUDE.md there is already in your
context: its "Hard rules" and "Grade v2" sections bind this work. The owner is an analyst, not an engineer, and
has said: "Looks matter to me" and wants the game "as fun/ as good a baseball IQ tester as humanly possible".

THE OWNER'S FEEDBACK THIS WORK ANSWERS (verbatim)
"We need to improve everything. I don't love the logic and descriptions. It doesn't account for team
strengths/weaknesses when that is a component of trade. I also don't love the reasons for trades can we improve
that? Still needs a lot of work. I want you to look at OOTP forums for inspiration."
and earlier: "Minor leaguers cannot be unknowns we have to fix this".

WHAT THE PLAYER READ UNTIL NOW (the thing being replaced)
  * Reason chips were five abstract labels: "The price", "Years of control", "Risk", "His age", "My record".
  * The write-up was model-speak: "Measured against every player coming with the same 3 seasons, that moved the
    answer 1.4 wins toward no." "Aging curves moved the answer 15.0 wins toward no."
  * The club panel showed a record and a payroll rank. Nothing about the roster.
  * Every minor leaguer was the same card: "treat him as an average prospect."

THE LOGIC HAS JUST BEEN REBUILT (grade v2: built, independently reviewed, fixed). You build on it; you do not
change it. READ THIS FILE FIRST, ALL OF IT, BEFORE ANYTHING ELSE: ${SCRATCH}/words_v2/GRADE_HANDOFF.md
It says where the grade stands, how the key reason is chosen (changed on 15 December), the truth about team needs
(they are shown and said, and almost never decide a deal: the words must not claim otherwise), why Rule 5 picks
never count toward the score, the shortcuts the validator must play, what a Grade carries, and the pool's counts.
WHERE THAT FILE CONFLICTS WITH THE DESIGN OR THE PLAYABILITY SECTIONS BELOW, THE FILE WINS.
${A.note || ''}
The pool is built (data/derived/pool.pkl, 716 trades, 701 signings, 642 Rule 5 picks). Do not rebuild it unless
you must; if you do, run \`python -m pipeline.pool\` and nothing else from the fitting chain.

RESEARCH TO READ FIRST: ${ROOT}/research/ootp_forum_brief.md, above all its sections 2 (how needs are shown),
3 (a menu of 53 reasons in front-office language), 4 (wording) and 5 (pitfalls). Its wording advice in one line:
every sentence names a fact the reader can check; a motive is never asserted without the number behind it.

HARD RULES FOR THIS WORK
  1. BLINDNESS. Nothing shown before the answer may carry a name, a club, a league name, a ballpark, a year, or
     anything not known on the decision day. The public half of a question is built ONLY from the Grade.
     cards.py and explain.py's public functions must never import outcomes.py, realized.py or reveal.py.
  2. Everything shown must come from the data. No sentence is written by hand about a particular move. Every
     sentence is a template filled from the Grade, and every template has a stated condition under which it is
     true. Never write a fact from memory.
  3. Do NOT change how anything is valued: pipeline/grade.py, roster.py, prospects.py, prospect_value.py,
     projection.py, context.py, control.py, market.py, fit*.py and constants.json are read-only for you. If you
     find a real bug there, stop short of fixing it: report it with evidence.
  4. Scoring does not change: 7 / 4 / 1 / 0 for the call by steps off, +3 when the chosen reason's input is one of
     the accepted keys. site/js/core.js and pipeline/scoring.py must stay in step (tests/test_scoring_parity.py).
  5. Do NOT run any git command. Scratch files go under ${SCRATCH}/words_v2/ , never in the repo.
  6. The site has a strict content policy (netlify.toml): everything self-hosted, no inline script or style, all
     text placed with textContent. Keep it that way.
  7. site/css/theme-cardboard.css and theme-nightgame.css are two visual directions awaiting the owner's choice.
     Do not redesign them. You MUST keep the game usable in all three looks (plain, #cardboard, #nightgame): give
     every new element sensible structure and class names, style it fully in base.css / theme.css (the plain
     look), and add only the minimum to the two themes so nothing is broken, unreadable or overflowing at 390
     pixels wide. A designer will do the proper pass afterwards: leave them a list of the new elements and classes.
`

const DESIGN = `
THE DESIGN (decided by the lead; build this, and where you find it cannot work as written, do the nearest sound
thing and report the difference)

1. REASONS ARE FACTS ABOUT THIS DEAL
   Each question offers 3 or 4 reasons (Grade.chips, one per input). A reason is now an object
       {"f": "<input id>", "text": "<one sentence>"}
   and the sentence is a FACT the player can check on the screen in front of them. Examples of the register (write
   the real templates from the data you have; these only show the voice):
       need      "Shortstop is one of your weakest spots; he would start."      "You already have a 4.2-WAR shortstop."
                 "Nobody behind him: trading him opens a hole in centre."       "You are deep in starters."
       race      "2 games back with 58 to play."      "14 games out."     "You won 97 games last season."
       control   "He is a free agent this autumn."    "You would have him for 4 more seasons."
                 "The three you give up come with 17 seasons of club control."
       money     "He is paid like a 4.1-win player."  "The players you give up are paid almost nothing."
       age       "He is 34."       "You get younger: 24 and 25 for a 33-year-old."
       risk      "His big year stands alone: 5.0 WAR after 1.2 and 0.8."   "Neither prospect has played above Class A."
       talent    "He is the best player in the deal: 5.1 WAR last season."   "You give up the best player in the deal."
       price (signings)   "Paid like a 3.1-win player; he has averaged 4.2 WAR the last three seasons."
       length (signings)  "Four years, taking him to age 37."
       roster (Rule 5)    "He must stay on your 25-man roster all season."
   Rules:
     * One sentence, plain words, at most 80 characters (aim for under 60). No model output (no "wins toward yes"),
       no verdict words (cheap, overpay, worth it, too old, steal), no advice. The fact carries the argument.
     * Every number in a reason must already be on the question screen (club panel, a card, the contract block).
     * Several templates per input; pick by WHAT DROVE that input's delta in this deal (which player, which side,
       which position), so the sentence is about the thing that actually moved the answer.
     * Each template has a truth condition written next to it in code, and a function that checks it from the
       Grade. "One of your weakest spots" needs the rank band to say so; "the best player in the deal" needs it to
       be true by the projection AND by last season's WAR as printed, or use a different template.
     * The heading over the reasons: "What decides it?"
   The old labels stay in site/config.json only as short names for the recap and for accessibility.

2. THE WRITE-UP IS A FRONT-OFFICE MEMO (sealed; shown after the answer)
   In this order, all built from the Grade:
     verdict      the sharp call.
     summary      ONE sentence in plain English that a baseball person would say, chosen by the key input and its
                  direction, with the deal's facts in it. e.g. "Two months of him for seventeen seasons of them." /
                  "You were two games out, and he is worth most to a club in that spot." Never generic. A summary
                  about the club's hole or surplus ("He filled your weakest spot") ONLY when need is in the key or
                  the hinges (hand-off file, section 3).
     for / against  up to two bullets each: the inputs pushing toward yes and toward no, biggest first. Each
                  bullet = the fact, then what it did, with the numbers: "Shortstop was your weakest position (27th
                  of 30). He projects for 3.1 WAR a season; the man he replaces, 0.4." and a small tag "+1.6 wins".
                  Exact ranks, playoff odds and projections may be shown here (the answer is in).
     hinge        the key input stated as a what-if from Grade.what_if, exactly when g.key[0] is in g.hinges:
                  "Take away his age and this is a Do it." / "Without the race you are in, this is a Walk away."
                  When g.hinges is empty, say so honestly ("Nothing flips this one on its own. The biggest reason
                  for it: three more seasons of him").
     math         two or three short lines so the reader can see it add up: what you get is worth X wins to your
                  club, what you give up Y, net Z on a deal this size.
     club_after   the club's strengths-and-weaknesses strip as it stands after the deal (see 3).
   Then, clearly separated as now, "What actually happened" (names, clubs, date, later performance, the result
   tag). For each minor leaguer the reveal now says how he was rated on the day ("about 1 in 4 players with his
   record became a regular") next to what he went on to do.
   A club that is all but in (playoff odds above about 90%) still gets a raised value on a win, because the grade
   counts what a better roster does in October. Say THAT ("You were all but in; what he adds counts in October"),
   never "odds were over 97%, so each win was worth 1.7 times a normal win", which does not follow as written.
   When Club.last["october_known"] is False (a decision dated in the weeks after the season, before the World
   Series result could be known) the club line may say "made the postseason" but never who won the pennant or the
   Series: explain.situation() already does this; keep it.
   Banned in every sentence: "neutralise", "delta", "factor", "token", "multiplier", "surplus", "in a vacuum",
   "face value", "regression". Write for a fan who knows baseball and not statistics. WAR, OPS+ and ERA+ are fine.

3. THE CLUB PANEL SHOWS STRENGTHS AND WEAKNESSES (public)
   From the club's depth chart on the day (Grade carries it):
     strip   one cell per position and unit in a fixed order: C 1B 2B 3B SS LF CF RF (DH when the league has one)
             SP RP. Each cell: the label, a band (strong / fine / weak, the depth chart's own top and bottom bands),
             and touched = true when this deal adds or removes a player there. Bands only, never the exact rank,
             before the answer (an exact rank with the number of clubs helps identify the club). The band must be
             carried by a shape or letter as well as colour.
     line    the same in words for people who cannot see the strip: "Strong: rotation, catcher. Weak: shortstop,
             bullpen." If nothing is strong or weak, say so.
     caption "On paper, against the rest of the league" (the chart is built from projections, not from this
             season's results; say that in How it works).
   Do NOT show a stance (buyer, seller): reading the standings is part of the test. The memo says it.

4. CARDS
     big leaguer   as now, plus one FIT line from the depth chart:
                   coming in:  "At your club: starts at shortstop, ahead of a 0.4-WAR regular."
                               "At your club: a backup behind a 3.1-WAR regular."
                               "At your club: third starter; a 0.6-WAR starter drops out of the rotation."
                   going out:  "Behind him: a 1.1-WAR backup steps in."  "Behind him: nobody proven."
                   The WAR figures in FIT lines are projections for the season in question: say "projected" once
                   in the line or in a caption, whichever reads better at phone width.
     prospect      (type "prospect"; replaces the old identical "minor" card). Built from prospects.record() (a
                   ProspectState; prospects.describe(state) prints everything it holds). On the card:
                     header     pitcher or hitter with his position group (C / IF / OF, or the exact position where
                                the record has it), age in WHOLE years, bats / throws.
                     pedigree   in words and RELATIVE time, never a year: "16th-round pick three drafts ago, out of
                                college" / "First-round pick (12th overall) last June, out of high school" / "Signed
                                as an amateur free agent" (when he is in no draft list: use the data layer's own
                                wording for what that finding means and does not mean).
                     standing   "Highest level: Double-A. Fourth professional season."
                     table      this season so far (in-season moves; say "so far") and up to three completed
                                seasons, one row each (the combined line, labelled with its main level, e.g. "A+/AA"):
                                hitters   level, PA, OPS against his league (index, 100 = league average), SO%, BB%
                                pitchers  level, IP, runs allowed against his league (index, 100 = average, higher
                                          is better; say so in the column note), SO%, BB%
                                Age that season may be shown if it fits; nothing else. A caption explains the index
                                in one line. A season the source cannot have (a known hole in state.gaps) is marked
                                as "not on record", never as "did not play".
                   NEVER on the card: a league name, club name, Draft.team, the calendar year, his name, anything from
                   state.identity. Level in words or the usual short forms (AAA, AA, A+, A, A-, Rk).
                   The card must be the same SHAPE for every prospect of the stats era; a player's missing fields
                   read "not on record" in the same place.
                   Trades before the minor-league record begins never reach you (kept out of the pool). A Rule 5 pick
                   dated before it gets the pedigree card: header, pedigree, standing, and one fixed sentence saying
                   minor-league stat lines are not on record that early.
     player to be named   unchanged.
     Rule 5        the player card is a prospect card when he has no big-league time.

5. HOW IT WORKS, CREDITS
   Rewrite the How-it-works dialog in site/index.html for the new game: what the strip means, what the reasons
   are, how prospects are rated, pay (keep the existing Pay section and the #today-note span), "graded on the
   thinking". Remove the sentence that says every minor leaguer's card is the same. Add the Chadwick Bureau
   register credit to the footer (licence text in licenses/chadwick_register_license.txt; keep the Retrosheet
   notice exactly as it is).

6. DAYS (pipeline/days.py)
   * A reason is {"f","text"} in the public question; "key" in the sealed answer stays a list of input ids.
   * The day's mix: ten in all (see P5 for the scored five and the five extra innings). Scored questions are
     trades and signings only; a Rule 5 pick, at most one, only among the extras. Never the same mix three days
     running. Deadline-style deals (a veteran for prospects) now qualify: spread them, from both chairs.
   * Variety inside a day: at least three different key inputs among the ten questions, no input the key more
     than four times; in the scored five both yes and no appear and the split varies from day to day.
   * Bump the day-file version to 2 and SEED to "fleeced-v2". No day has been published (ledger locked_through is
     0): rebuild every day from scratch. No question may repeat.

7. VALIDATOR (pipeline/validate.py) AND TESTS
   Every day file must pass, and the validator must FAIL on a deliberately broken file for each check:
     * shape; blindness (names, clubs, league and club names of the minors, years, player ids) on every public
       string including the new ones; no repeats; --deep rebuild-and-compare.
     * TRUTH: every reason's sentence and every memo sentence is re-derived from the Grade by its template's
       truth function; every number in a reason is found on the public question; no banned word appears.
     * LENGTH: reasons at most 80 characters; summary at most 140.
     * NO GIVEAWAY: over all days, report the score of lazy players: always the same call; a random reason; the
       FIRST reason; "read the reasons": count reasons whose fact points toward yes against toward no (you know
       each reason's direction from the Grade) and answer with the majority, picking the reason on the majority
       side. None of these may average above 55 out of 100, and "read the reasons" may not beat "always Lean yes"
       by more than 5 points. If it does, the fault is in how reasons are chosen: report it, do not hide it.
     * VARIETY: how often each input is the key overall and per day.
   tests/test_days.py: bring it up to date. tests/test_words.py (new): every template's truth function on built
   questions; a toy Grade for each template; the banned-word list; number-on-screen rule.
   tests/e2e/play_day.cjs: update for the new reasons and write-up; it must still play a whole day at 390 x 844
   and report zero console errors, in all three looks.

8. SCREENS (site/)
   * Reasons become a vertical list of full-width buttons (sentences do not fit in pills). Tapping a call shows
     them under the heading "What decides it?"; tapping a reason commits. Keyboard: 1-4 for calls, then 1-4.
   * The strip sits in the club panel; cells are at least 28 pixels wide at 390; touched cells are outlined.
   * Prospect card and FIT line as above. The memo replaces the old "why" list on the reveal screen; the strip
     after the deal sits with it.
   * Nothing may overflow or need sideways scrolling at 360 to 430 pixels wide; check at 390 and 360.
   * No new dependencies, no build step, no inline styles or scripts.
`

const PLAYABILITY = `
=====================================================================================================================
PLAYABILITY: DECISIONS FROM THE PLAYTEST OF 15 DECEMBER. WHERE THESE CONFLICT WITH ANYTHING ABOVE, THESE WIN.
=====================================================================================================================
The owner's instruction, verbatim: "Try to make sure the game is something people will want to play". Three
independent testers (a casual fan with three minutes, a daily-game designer, a stat-head on day five) each played
two full days of the old build at 390x844 and read the plan above. Their full reports:
${SCRATCH}/playtest/reports.json . They agreed on almost everything. What they found: a day took 9 to 17 minutes
(the dailies people keep take 2 to 5); question screens ran 100 to 440 words; reveals 300 to 830 words; the real
names, which all three called the whole reason to play, sat below the fold under the Next button; the plan above
ADDS reading to every screen and removes none. So:

P1. THE REVEAL IS A PUNCHLINE, NAMES FIRST. Order on the reveal screen, top to bottom:
      (1) one line: your call against the sharp call, and your points;
      (2) THE HEADLINE in large type: the real names, clubs and date, with the outcome tag beside it
          ("Good call, bad beat"). It must sit wholly inside the first 844 px at 390 wide and must not be covered by
          the sticky Next bar. Test this in the browser on every reveal of three days;
      (3) the memo's one-sentence summary, then the hinge as a what-if (this is the "I should have seen that" line);
      (4) EVERYTHING ELSE (for and against bullets, the math, the club strip after, what each player went on to do in
          detail, the full cards) folded under one disclosure, "Read the memo", closed by default.
    Words visible on a reveal before any tap: at most 90. The memo behind the tap: at most 160 words. The full stat
    cards are NOT repeated in the reveal; name the man on a one-line version of his card.
P2. A LENGTH BUDGET, ENFORCED BY THE VALIDATOR, measured on the rendered page at 390 wide:
      a question screen has at most 120 words of prose outside stat cells, at most 4 player cards, and both sides of
      a trade are visible in summary before the call buttons can be used: a compact GET / GIVE row at the top
      ("GET: SP 28, 4.0 WAR last year | GIVE: SS 22, AA + a minor leaguer"), full cards below.
      validate.py fails any day that breaks a budget; report the measured distribution.
P3. CARDS, SHORTER. Pay is a tag, never a sentence: "Pay: near the minimum", "Pay: like a 1.5-win player (about $12M
    today)", "Pay: below his market" with the explanation in How it works. Anything true of every player in a deal
    (reserve-clause era, no free agency yet) is said ONCE in the club panel, never on each card. All the stats the
    owner specified stay (OPS+ or ERA+, WAR for the last three seasons and this season to date, career WAR, years of
    control) but in a compact layout that reads in five seconds, WAR first. A rate stat on a tiny sample (under 30 PA
    or 10 innings) is replaced by the words "a cup of coffee". The fit line appears only on the main player of
    each side.
P4. A PROSPECT CARD IS ONE HEADLINE LINE PLUS A ONE-WORD SCOUT'S LINE; the table is behind a tap.
      headline: "SS, 21, Double-A: hit 30% better than his league. Second-round pick, three years ago."
      scout's line: a band from his rating among all minor leaguers of his kind, in words only, with the bands
      defined once in How it works and fixed in code (for example "Blue-chip", "Real prospect", "Fringe",
      "Organisational depth"; choose the cut-offs from the rating's distribution and say what share of each band
      reached the majors and became regulars). This is the one place a card shows the game's own read before the
      answer: a real GM had scouting reports, and a fan cannot read A-ball stats. No number from the model on the
      card. In the reveal, beside what he went on to do, print the odds: "About 1 in 4 with his record became a
      regular." That sentence is what makes a bad beat feel fair.
P5. THE DAY HAS A SHAPE AND IS SHORT. Each day file still holds 10 questions, ordered:
      slots 1-5 are "Today's five", the scored set; slots 6-10 are "Extra innings": optional, offered by one button
      on the end screen, shown with their own score, never counted in the day's score, streak or averages.
      config.json gains "scored_per_day": 5 (the owner may set it to 10; everything must work for both, and with 10
      there are no extra innings). Points scale so a scored day is out of 100 either way (with five: the call is
      worth 14 / 8 / 2 / 0 and the reason 6).
      Slot 1 is the shortest read of the day (a signing or a one-for-one trade, at most 2 cards). Reading load rises.
      The last scored slot is the MARQUEE: a move from the famous-moves list where one exists that day, else the
      move with the best-known names (most career WAR among its players); the question screen may call it
      "The closer". At most 4 cards on any scored question; bigger deals go to extra innings (at most 6 cards) or
      are not used.
      Variety inside the scored five: at least two kinds of move; no more than two questions whose key input is the
      same; at most two whose key is talent or price; at least one whose accepted key or hinge is the race when
      the pool allows, and a decision where need is a hinge about one day in five (there are only 28: see the
      hand-off file, section 3); at most one "twist" (the sharp call is three steps from what the plain
      buyer-or-seller reading of the standings suggests), and its reveal is labelled "The twist".
      Rule 5 picks are never scored (every one of the 642 is a yes: hand-off file, section 4): at most one a day,
      in extra innings only, with the question saying plainly that a pick costs almost nothing.
P6. REASONS. One line each at 390 wide (at most 60 characters). They appear INLINE under the cards after the call is
    tapped (scroll to them), never in a fixed dock that covers the cards. Call first, then reason, in every look.
    Every question has at least one reason that is true, vivid and NOT the key, so that "pick the scariest
    sentence" does not work. New lazy players for the validator, none of which may average above 55 or hit the key
    reason much above chance: "always the money or talent reason", "the reason with the biggest number in it",
    "the reason containing best, worst, weakest or free agent".
P7. FAIRNESS IN WORDS. When the race or the club's need did NOT decide it, the summary says so in a fan's words
    ("You were 14 back, but even a contender takes this"; "Your hole at third barely moves it: he is half a win
    better than the man you have"). When a pair of numbers would look absurd to a fan (a 23-year-old with a poor
    record valued like a proven regular because the club controls him for seven seasons), the memo explains it in
    one plain sentence or the question is not used; add a validator check that finds such pairs.
P8. FIRST MINUTE. The intro stays as short as it is. After the first reveal of a player's first day only, a
    two-line coach mark: "Do it = clearly worth it. Lean yes = a small win. The reason that counts is the one that
    would flip the answer if you took it away." Stored in localStorage; shown once.
P9. THE SHARE STRING STARTS A CONVERSATION. Squares are coloured by the CALL alone: green sharp, yellow one step
    off, orange two, red three. Then a line for the reasons ("Reasons: 3/5"), a line "Bad beats: 2" (good calls
    that lost) when there are any, and one spoiler-free hook ("Toughest: #4", the number of your worst square).
    No "Luck: 3/9" wording. The link carries ?day=N when the set is not today's. Still no names, clubs or years.
P10. THE END SCREEN GIVES A REASON TO COME BACK. Order: score and title; the share button with the countdown to the
    next set under it and a teaser of tomorrow built only from tomorrow's public mix ("Tomorrow: two deadline deals
    and a signing"); then "Today's five" as short rows (names only, "Pavano to the Yankees", a readable outcome tag
    on a white chip, tap to reopen that reveal); then the Extra innings button; then stats. Never show a row of
    zeros: hide tiles that are 0, label practice sets "Practice: not counted". Beside today's title show a career
    line from the lifetime average once three days are played ("Career: Assistant GM, 6 days").
    Leave a slot in the reveal layout for "how others answered" (later, needs a server); build nothing for it.
P11. THE TWO LOOKS. All three testers preferred Nightgame for play; Cardboard's end screen was liked. Keep both for
    the owner to choose. In Nightgame the reasons had been drawn above the call buttons: fix the order. Do not ship
    the plain default look: the site opens in Nightgame unless the URL says otherwise.
`

const BUILT = {
  type: 'object',
  properties: {
    summary: { type: 'string', description: 'Plain-English account of what the player now sees, with three complete real examples (a trade, a signing, a Rule 5 pick): the public question as text, then the memo.' },
    templates: { type: 'string', description: 'Every reason template and memo template with its truth condition, grouped by input.' },
    lazy_scores: { type: 'string', description: 'The lazy-player table from the validator.' },
    variety: { type: 'string', description: 'How often each input is the key, overall and the worst day.' },
    new_dom: { type: 'string', description: 'For the designer: every new element and class, where it appears, and what was added to each theme file.' },
    departures: { type: 'string' },
    screenshots: { type: 'array', items: { type: 'string' }, description: 'Absolute paths of phone-width screenshots: question (trade, signing, Rule 5), reasons open, reveal, end screen.' },
    files_changed: { type: 'array', items: { type: 'string' } },
    commands_run: { type: 'array', items: { type: 'string' }, description: 'Each command with its final line(s) of output.' },
    open_issues: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'templates', 'lazy_scores', 'variety', 'new_dom', 'departures', 'screenshots', 'files_changed', 'commands_run', 'open_issues'],
}

const BUILD = `${COMMON}
YOUR JOB: REWRITE WHAT THE PLAYER READS AND SEES, AND REBUILD THE DAYS.
${DESIGN}
${PLAYABILITY}
HOW TO WORK
  1. Read pipeline/grade.py (docstring and Grade), explain.py, cards.py, reveal.py, days.py, validate.py,
     scoring.py, site/index.html, site/js/*.js, site/css/base.css and theme.css, tests/, and the research brief.
     Print ten graded trades of different shapes with every Grade field before writing a single template: the
     templates must come from what is really there.
  2. Order: explain.py (templates + truth functions) -> cards.py -> reveal.py -> days.py -> rebuild days ->
     validate.py -> site -> tests -> e2e. Keep the package importable at each step; write files as you go.
  3. Then READ twenty complete questions end to end as a player would (public half, then memo), from different
     days, and fix every sentence that is clumsy, repetitive, obscure or that a baseball person would not say.
     This reading pass is the heart of the job. Do it twice.
  4. Play a full day at 390 x 844 with tests/e2e/play_day.cjs in each look; take screenshots (deviceScaleFactor 2)
     into ${SCRATCH}/words_v2/shots/ and LOOK at them: nothing cut off, nothing overflowing, the strip readable.
  5. Run: python -m pipeline.days ; python -m pipeline.validate --deep ; the full pytest suite ; the e2e in three
     looks. Paste final lines.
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
          evidence: { type: 'string', description: 'What you ran or read and what it showed: day and question number, the exact sentence, the number that contradicts it.' },
          fix: { type: 'string' },
        },
        required: ['severity', 'title', 'evidence', 'fix'],
      },
    },
    checks_passed: { type: 'array', items: { type: 'string' } },
    best_and_worst: { type: 'string', description: 'The five best and five worst sentences you read, quoted, with why.' },
  },
  required: ['verdict', 'summary', 'findings', 'checks_passed', 'best_and_worst'],
}

const VERIFY = (built) => `${COMMON}
YOUR JOB: TRY TO BREAK THE NEW WORDS AND SCREENS. You did not build them. Do not edit any file in the repo (scratch
under ${SCRATCH}/words_v2_verify/ only). Trust nothing in the builder's report.
${DESIGN}
${PLAYABILITY}
THE BUILDER'S REPORT
${JSON.stringify(built, null, 1)}

CHECKS (do all; report numbers and quote sentences)
  1. TRUTH, independently. Write your own checker that does NOT use explain.py's truth functions: for 300 questions
     across all days, parse each reason and each memo sentence and confirm it against the Grade and the source
     tables yourself (rank bands, games back, ages, control years, pay, WAR figures, levels, pedigree). Every
     number in a reason must be on the public question. Report every miss.
  2. BLINDNESS. For every public string in every day file: no player, club, league, minor-league club or ballpark
     name, no year, no id. Then try to IDENTIFY the club or a player for 30 questions using only the public half
     and general knowledge of baseball history; report how many you could pin down and what gave them away.
     Check that which kind of prospect card is shown depends on the date alone (tabulate card kind against whether
     the prospect later reached the majors, by era).
  3. NO GIVEAWAY. Recompute the lazy-player scores yourself from the day files and sealed answers, including
     "read the reasons". Also: can the verdict be guessed from the NUMBER of reasons, their order, their length,
     or which inputs are offered? Fit a simple model on half the days and test on the other half; report its score
     against always answering the commonest call.
  4. READ AS THE OWNER. Read forty complete questions (public half, then memo) across kinds and eras. For each:
     does the summary say something a sharp baseball person would say about THIS deal? Do the bullets support the
     verdict, or does the detail contradict it? Is anything model-speak, repetitive across questions, or simply
     dull? Is the hinge sentence true (recompute the what-if) and does it read naturally? Quote the worst.
  5. NEED IS TOLD TRUTHFULLY (hand-off file, section 3). Find every question in the day files where need is in
     the key or the hinges, and thirty more where a position the deal touches is flagged weak or strong. For each:
     can the player see the roster fact before answering (strip, fit line)? Does any public or sealed sentence say
     or imply that the club's need decided the deal when need is NOT in the key or hinges? Does the roster-fit
     line state a size that matches Grade.deltas["need"]? Is anything printed that the story marks not printable,
     withheld, off the card or sidelined? Quote every miss.
  6. PLAY IT. Run tests/e2e/play_day.cjs for three different days in each of the three looks at 390 x 844 and at
     360 wide; zero console errors. Take screenshots (deviceScaleFactor 1) of every screen kind and LOOK at them:
     overflow, clipped sentences, unreadable strip, cramped reasons, tap targets under 44 pixels, focus order.
  7. Run python -m pipeline.validate --deep and the full pytest suite; then break a copy of a day file six
     different ways (a name in a reason, a false reason, a repeated question, a too-long reason, a banned word, a
     number not on screen) and confirm the validator catches each.
  8. Scoring parity (core.js against scoring.py) still holds with the new reason objects, for scored_per_day 5
     and 10.
  9. THE PLAYABILITY DECISIONS, ONE BY ONE (P1 to P11), measured in the browser at 390 x 844 on three days: the
     real names sit inside the first screen of every reveal and are not under the Next bar; words visible on a
     reveal before any tap (at most 90) and behind "Read the memo" (at most 160); prose words on each question
     screen (at most 120) and cards (at most 4 on a scored question); the GET / GIVE row; reasons one line each and
     inline; the coach mark shows once; the share string has no name, club or year and colours squares by the call;
     the end screen order; extra innings never touch the score, streak or averages; the site opens in Nightgame.
     Report the measured distribution for each budget, not a yes or no.
 10. THE SCORED SETS. No Rule 5 pick is ever scored. Recompute on the scored questions only: the split of yes and
     no by day (never 5-0, not always 3-2), how often each input is the key per day, and the three shortcuts of
     the hand-off file's section 5 (a, b, c) plus the builder's own lazy players. Report each average out of 100.
     Then over every run of ten days: how often the club getting the prospects is a yes, and the club getting the
     veteran.
Return the structured review. A finding needs evidence you produced yourself.
`

const FIXED = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    fixes: { type: 'array', items: { type: 'object', properties: { finding: { type: 'string' }, action: { type: 'string' }, evidence: { type: 'string' } }, required: ['finding', 'action', 'evidence'] } },
    not_fixed: { type: 'array', items: { type: 'string' } },
    examples: { type: 'string', description: 'Three complete real questions after the fixes (a trade, a signing, a Rule 5 pick): public half as text, then the memo.' },
    lazy_scores: { type: 'string' },
    new_dom: { type: 'string', description: 'FINAL list for the designer of every new element and class.' },
    screenshots: { type: 'array', items: { type: 'string' } },
    files_changed: { type: 'array', items: { type: 'string' } },
    commands_run: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'fixes', 'not_fixed', 'examples', 'lazy_scores', 'new_dom', 'screenshots', 'files_changed', 'commands_run'],
}

const FIX = (built, review) => `${COMMON}
YOUR JOB: FIX WHAT AN INDEPENDENT REVIEWER FOUND IN THE NEW WORDS AND SCREENS, then rebuild and rerun everything.
${DESIGN}
${PLAYABILITY}
THE BUILDER'S REPORT
${JSON.stringify(built, null, 1)}

THE REVIEW
${JSON.stringify(review, null, 1)}

Rules: reproduce each finding first. Fix every blocker and major finding and every minor one that is cheap; the
reviewer's "worst sentences" are findings too: rewrite those templates. If you disagree with a finding, show the
evidence and leave it. Then: python -m pipeline.days ; python -m pipeline.validate --deep ; the full pytest suite ;
the e2e in three looks with fresh screenshots (deviceScaleFactor 2) in ${SCRATCH}/words_v2/shots_final/ . Return
the final examples, lazy scores and designer list in full.
`

phase('Build')
const PROGRESS = `

IF YOU ARE CUT OFF, A SUCCESSOR MUST BE ABLE TO PICK UP. Keep a progress note at
${SCRATCH}/words_v2/PROGRESS.md : one line per finished item (what changed, which test or check covers it, what is
still open). If that file already exists when you start, an earlier worker on this same job was cut off: read it and
the current code first, and CONTINUE from there; do not start over and do not redo finished items.
`
const built = await agent(BUILD + PROGRESS, { label: 'build:words-v2', phase: 'Build', schema: BUILT, model: 'opus' })
if (!built) return { error: 'the builder returned nothing' }

phase('Verify')
const review = await agent(VERIFY(built), { label: 'verify:words-v2', phase: 'Verify', schema: REVIEW })
if (!review) return { built, review: null, note: 'the verifier returned nothing' }
if (!review.findings.length) return { built, review, fixed: null }

phase('Fix')
const fixed = await agent(FIX(built, review) + PROGRESS.replace('PROGRESS.md', 'PROGRESS_FIX.md'), { label: 'fix:words-v2', phase: 'Fix', schema: FIXED, model: 'opus' })
return { built, review, fixed }
