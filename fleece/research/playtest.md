# Playtest, 15 December 2026

Three independent testers each played two full days of the old build at phone width (390 x 844)
and read the plan for the new screens. Their full reports are in `research/playtest_reports.json`.

| Tester | Days played | Time for one day | Would come back? |
|---|---|---|---|
| Casual fan, three minutes on a train | 58 and 18 | about 9 minutes | "Maybe, but not as it stands" |
| Daily-game designer | 134 and 74 | about 17 minutes | "Maybe, but not as a daily habit" |
| Stat-head on day five | 37 and 112 | about 9 minutes | "Maybe for another week" |

## What all three said

- **The reveal of the real names is the whole game**, and it sat below the fold, under the Next
  button. Best moments quoted: Greinke for Segura, Pavano to the Yankees graded "good call, bad
  beat", Montanez for Maddox.
- **A day is far too long.** Question screens ran 100 to 440 words, reveals 300 to 830. The daily
  games people keep take 2 to 5 minutes.
- **The plan for the new screens added reading everywhere and removed none.**
- **The outcome tags** ("good call, bad beat") are the game's identity. Keep them.
- **All three preferred the Nightgame look** for play; Cardboard's end screen was liked.

## What else they found

- On a trade, "you give up" was off screen while the call buttons were already live.
- The stat-head scored 57 a day with a lazy rule (always "Lean yes" and "The price"), only 19
  below his careful play. "The price" was the key reason on 44% of questions.
- Some grades felt like traps: nothing on the screen let the player see the answer coming.
- A Rule 5 pick could never grade as a "no", so it was free points.
- The share squares mixed the call and the reason, so five exact calls showed one green square.
- The end screen gave no reason to come back tomorrow.

## What was decided (all in the brief for the screens stage, section "Playability")

1. Reveal order: your points, then the real names and outcome tag in large type on the first
   screen, then one sentence and the what-if. Everything else behind "Read the memo".
2. A length budget the validator enforces: 120 words on a question screen, at most 4 player
   cards, both sides of a trade summarised before the buttons work, 90 words on a reveal before
   any tap.
3. Shorter cards: pay as a short tag; era boilerplate said once; all the specified stats kept in a
   compact layout. A prospect is one headline line plus a one-word scout's line, table on tap.
4. The day has a shape: a short opener, rising load, a marquee closer. No more than two questions
   a day with the same key reason; at most one "twist".
5. **Five scored questions ("Today's five") plus five optional "Extra innings"**, switchable to
   ten scored with one setting. *This changes the original spec of ten; the owner decides.*
6. Reasons are one line each, shown under the cards (not in a dock that covers them), with at
   least one vivid but wrong reason per question. Three new lazy strategies in the validator.
7. The memo says plainly when the race or the club's need did not matter.
8. A one-time, two-line coach mark after the first reveal.
9. Share string: squares coloured by the call alone, a line for reasons, "Bad beats: 2", one
   spoiler-free hook ("Toughest: #4").
10. End screen: share button and countdown first, a teaser of tomorrow's mix, short recap rows
    that reopen each reveal, no rows of zeros, a career title after three days.

## Left for later (needs a server or was already on the Later list)

- How other players answered each question.
- An archive page and a hard mode.
