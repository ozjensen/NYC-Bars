# Reasons pass 3: hand-off from the lead (15 December 2026)

Read all of this before touching anything. Where it conflicts with older notes
(`../words_v2/GRADE_HANDOFF.md`, the DESIGN / PLAYABILITY sections of the old brief), THIS FILE WINS.

## 1. Where things stand

The words-and-screens stage was built, independently reviewed ("unsound") and fixed. The three reports are in
`/home/user/NYC-Bars/fleece/research/briefs/words_v2_{build_report,review,fix_report}.json`. After the fix:
118 days, 1,180 questions, `validate --deep` clean, 295 tests passing, the phone budgets met on the rendered
page (prose 120, reveal 89, memo 156 words at most), every reason on one line at 390 px, lazy players at 51.1
or less. The fixer's work has NOT yet had its own independent check: this pass ends with one.

The lead then read the rebuilt questions as a sharp fan would, and found that the **trade reasons still do not
read like baseball**. The owner's complaint was exactly this: "I don't love the logic and descriptions ... I
also don't love the reasons for trades can we improve that?" Two root causes, one in the grade (now fixed by
the lead, section 2) and one in the words (your job, section 3).

## 2. What the lead changed in the grade (done; do not redo, do not undo)

### 2a. The talent switch
The key reason is the input that moves the verdict most when it is switched off. "Talent switched off" used to
mean: each big leaguer keeps his own playing time and gets the RATE of an average regular of his kind. That
left most of a talent gap in place (a part-timer for a regular, a reliever for an outfielder), so talent was
seldom the input that moved the verdict, and weaker inputs were named instead. Real case: a 36-year-old
reliever projected for 0.35 WAR for a centre fielder projected for 1.5 and 1.3 was a Walk away whose key
reason came out as "race".

Now (`pipeline/grade.py`: `talent_level()`, `ordinary_projection(level=)`, `REGULAR_WAR`):
* Both sides hold a big leaguer (`g.extra["talent_basis"] == "deal"`): with talent off, EVERY big leaguer in
  the deal is the same player, worth `g.extra["talent_level"]` WAR in a full first season (the average
  full-season projection of the deal's big leaguers), each then following the age path of an average regular
  of his kind. Only the number of men, their years, pay and ages still differ. In plain words: "if the
  players on both sides were equally good".
* Only one side holds a big leaguer (`"regular"`): he becomes an average everyday regular, 2.0 WAR in a full
  season (`grade.REGULAR_WAR`). In plain words: "if he were an average regular".
* Minor leaguers as before: the usual traded minor leaguer of his kind and level.

Effect on the 716 qualifying trades (verdicts and values did not move at all: 0 verdicts changed, nets
identical; 224 trades have a different accepted key set, 169 a different first key):

| first key | before | now |
|---|---|---|
| talent | 190 (27%) | 287 (40%) |
| age | 247 (34%) | 192 (27%) |
| control | 108 | 96 (13%) |
| risk | 80 | 74 (10%) |
| money | 62 | 49 (7%) |
| race | 27 | 17 (2%) |
| need | 2 | 1 |

Key pulls against the verdict: 83 (12%) before, 53 (7%) now. Key is a hinge (switching it off changes the
verdict): 607 (85%) before, 641 (90%) now. Lazy play on the whole pool: always pick talent when offered 1.30 of
3 (offered 90%); always age 1.03; always Lean yes 4.07 of 7. Signings and Rule 5 picks are untouched.

### 2b. Who an input is really about: `Grade.parts`
New field on every trade's Grade: `g.parts[input] = {"gets": [...], "gives": [...], "fit": x}`. It splits that
input's delta by man (same order as `g.gets` / `g.gives`) and roster fit. Signed like the delta: positive =
pushes toward yes. The entries of one input add up to its delta exactly (tested).

Why it matters. Real case, in today's build (day 1, question 2): you get a centre fielder (1.8, 2.0, 2.6 WAR)
for a third baseman (2.5 WAR last year) and a 26-year-old starter coming off -1.0 WAR with five cheap seasons
of control. Sharp call: Walk away; key: risk. The page says "His record says 1.9 WAR; the grade expects 1.4;
that decides it", about the centre fielder. But the centre fielder is not what the risk input is about here.
The man who carries it is the pitcher going out: at face value (last year -1.0) he is worth nothing, and it
is the projection, which does not believe one bad year, that makes him worth about 1.1 wins over his five
seasons. The true sentence is the old front-office one: the throw-in is not a throw-in. The page told the
wrong man's story because it always talks about each side's "main man".

Measured on the 716 trades (lead/drivers.py): the man carrying most of the key input's effect is NOT his
side's main man in 93; the top man carries under 60% of the effect in 277 (median share 0.66). So a sentence
about one fixed man is wrong or incomplete in a large share of trades.

The pool is rebuilt (`data/derived/pool.pkl`). `tests/test_grade_v2.py` passes (31). The day files are now
stale against the pipeline (keys changed): you rebuild them.

## 3. What to build

Files you may change: `pipeline/explain.py`, `cards.py`, `reveal.py`, `days.py`, `lazy.py`, `words.py`,
`validate.py`, `scoring.py` only if the share string needs it (keep js/py parity), `site/js/*`,
`site/index.html`, `site/css/base.css`, `site/css/theme.css`, and the two look files
(`theme-cardboard.css`, `theme-nightgame.css`) ONLY for the new elements; `tests/*` (not
`test_grade_v2.py`, `test_no_leak.py`, `test_prospects.py`, `test_prospect_value.py`, `test_roster.py`
except to add). Everything that values a player is read-only: `grade.py`, `roster*.py`, `prospects.py`,
`prospect_value.py`, `projection.py`, `context.py`, `control.py`, `market.py`, `fit*.py`,
`constants.json`, `pool.py`. If you believe one of them is wrong, say so in your report with the evidence;
do not edit it. Run no git command.

### 3a. Every sentence about an input names the man it is really about (trades)
Build one helper (say `explain.drivers(g, f)`) from `g.parts[f]`: the pieces whose sign matches the delta's,
biggest first, with each one's share of that same-signed total. Rules:
* One man carries 60% or more: the sentence is about him alone.
* Otherwise: about the top two, or about a side ("the two men going out") when the two are on one side.
* The roster fit is the biggest piece (need, sometimes race): say so; do not pin it on a man.
Before the answer a man is named by what is on his card and nothing else: "the starter going out", "the
29-year-old centre fielder", "the Double-A hitter". After the answer (summary, hinge, memo, ledger) use his
real last name: the sealed half may name people and should. "Straily's bad year" beats "the departing man's
record as it stands".

What each input's pieces mean, so the sentences can be true (c = that man's piece; positive = toward yes):
* talent, basis "deal". A man you GET with c > 0 projects above the deal's average; a man you GIVE with c < 0
  also projects above it (you lose a better-than-average player). Say who is the better player and by how
  much, in projected WAR a season, both numbers. Basis "regular": compare him with an average regular (about
  2 WAR a season) and say which side of it he is on. Minor leaguers: against the usual traded prospect of
  his level, with the scout band.
* risk. c compares his value with his value at face value (record taken as it stands; a prospect certain to
  arrive). The four stories, each with its truth test:
  - you GIVE a man whose projection is above his face value (c < 0): "do not sell low". His down year is the
    visible fact.
  - you GET a man whose projection is below face value (c < 0): "do not pay for the career year" (or simply:
    even a steady record is shaded toward average, when no single year stands out).
  - you GET a man whose projection is above face value (c > 0): "buy low".
  - you GIVE a man whose projection is below face value (c > 0): "sell high".
  Pick the wording from HIS three printed seasons: a down year (last season clearly his worst), a big year
  (clearly his best), thin playing time, or none of these. Never say "bad year" of a steady record.
  A prospect: "about 1 in N like him reach the majors".
* age. c compares his value with his value if nobody aged. Old man coming in (c < 0), old man going out
  (c > 0), young man coming in (c > 0), young man going out (c < 0). Use his age and the seasons you hold him.
* control. c compares with everybody having two more seasons. Name the man and his seasons: "five seasons of
  Straily", "Fowler is a free agent after one".
* money. c is minus his pay (plus, for a man going out). Name the man who carries the pay and put his pay
  next to what he projects.
* race. Keep it about the club: playoff odds, and whether the deal adds or costs wins in the seasons that
  count. Rewrite the current sentence ("Playoff odds the coming season about 14%: a win counted for less than
  usual, and this deal gives up wins the coming season") in plain speech, e.g. "You were long shots for next
  season (about 14%), so the wins this deal costs you next season hurt less than usual."
* need. As now: only the roster fit, at its true small size.

The reason choices on the question screen follow the same rule: each is a fact, on screen, about the man (or
men, or club) that input is really about. The risk reason in the example above becomes a fact about the
pitcher going out ("The starter going out: -1.0 WAR after 1.5 and 0.4"), not the centre fielder's seasons.
Keep every existing constraint on reasons (true, every number on screen, direction-neutral wording where the
fixer made it so, one line at 390 px in all three looks, no verdict words, no banned words).
Two reasons on one question must not be the same fact twice. Today a signing offers "Paid like a 1.7-win
player; WAR 4.3, 1.8, -0.3." next to "His last three seasons: 4.3, 1.8 and -0.3 WAR.": the player cannot
tell which one the game calls price and which risk. Make the facts different (pay against record).

### 3b. The ledger: show the arithmetic man by man
The memo's one-line arithmetic ("Worth to your club after pay: 0.2 wins in, 1.4 out; net -1.2.") hides the
whole case. Replace it, and the "what happened" list of men that repeats their cards, with ONE table that
does both jobs. One row per man:

    name, position, age | seasons you hold him | projected WAR over them | pay, in wins | worth | what he then did

and under it the lines that complete the sum: your place in the race, the roster fit when it is 0.05 or more
either way, and the net with the sharp call. Rules:
* "worth" in the row is his value to a TYPICAL club (race switched off for him: from `g.parts["race"]`), so a
  reader can check it against projected minus pay. Later seasons count a little less (8% a year): say so once
  in How it works, not in every memo.
* "Your place in the race" is whatever is left so that the rows, the fit and that line add up to the net.
  Round for display so the printed numbers add up to the printed net (carry the rounding into the race
  line), and test that they do on every question.
* Signings: one row (years, projected WAR over the deal, what the pay buys, worth), then race, fit, net.
* Rule 5: keep the short form it has.
* A minor leaguer's row: scout band, "about N in 10 reach the majors", worth. A player to be named: say it is
  the usual player to be named.
* At 360 px a six-column table will not fit. Use two lines per man (who he is; then the numbers) or stack
  the cells. It must pass the render check at 360, 390 and 430 in all three looks.
The memo still has to fit its 160-word budget as rendered. Numbers in table cells count as words; if the
budget cannot hold the ledger plus the for/against points, keep the ledger and the key reason and drop
secondary points first. Tell the lead what you dropped.

### 3c. Wording to fix (every one seen in today's build)
* Two different numbers under one name. "on his record as it stands, a 2.6-win player" (price: no aging) next
  to "His record as it stands says 2.0 WAR" (risk: with aging), on one signing. Give each quantity its own
  plain name and use it everywhere, e.g. "his last three seasons average about 2.6 WAR" and "after allowing
  for his age, 2.0; the projection, which also shades every record toward average, 1.6".
* "the grade expects" / "trusting it only in part": say "the projection". "Counted the grade's way": say what
  it is ("By what they went on to do: 3.5 wins behind").
* "Take away the doubt over the numbers": "Take every record at face value and this is a Lean no."
* "The talent changing hands holds it back." and "... is the biggest reason." with no fact: every summary
  carries its fact and its man.
* "Pay, in wins at the going rate: 0.7 in, 2.7 out." listed as a reason FOR, beside cards that say "near the
  minimum": say whose pay, over how many seasons.
* "Under the reserve clause every man here is bound for years, so the younger and better men are worth more
  of them.": plain: "No free agency yet: a club kept a player as long as it wanted him, so youth counts for
  more."
* Grammar: "a 8.1-WAR projection" (an), "Both main men are paid below his market" (their), "a backup at
  rotation", "Only the ages keep", "The man leaving played in all of the last three".
* "Next up: a 0.9-WAR projection." on a card: say what it is ("Behind him at third base: a man projected for
  0.9 WAR").
* The intro screen draws ten progress boxes for "five real decisions": draw five.

### 3d. Days
Rebuild them (`python -m pipeline.days`). The key mix changed (talent 40% of trades), so the lazy players
must be rerun and the day builder retuned if any is over 55: "always pick the talent reason" is now the
obvious one to watch. Keep: five scored (trades and signings only) plus five extra; Rule 5 never scored; no
question repeats. For the scored five prefer questions whose key reason is a hinge and where the fact for
the key is plainly on a card.

### 3e. Guards
* The validator's truth check must cover every new sentence and every ledger number, by default (not only
  with `--deep`): each sentence re-derived from the Grade, each ledger checked to add up.
* Names: no real name anywhere in the public half (already checked: keep it passing with the new text).
* `tests/e2e/play_day.cjs` now also passes on the live day (the lead fixed it): keep both paths working.
* The render check (`tests/e2e/render_check.cjs`) must cover the ledger.
* Full pytest must pass at the end, and `python -m pipeline.validate --deep` must be clean.

## 4. What the owner must never see
A sentence that is false. A number that is not on the page or in the data. A reason that is about the wrong
man. Two reasons that are the same fact. A name before the answer. If a rule above would force one of these
on some question, leave that question out of the days and say how many you left out.
