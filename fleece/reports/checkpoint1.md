# FLEECED: checkpoint 1 (pipeline, backtest, famous moves)

Companion files: `famous_moves.md` (44 moves, every number looked up) and `backtest.md`.

## What exists now

A Python pipeline that downloads the four sources, rebuilds what each club and player looked
like on any date, grades every trade, free-agent signing and Rule 5 pick from 1969 to 2020 using
only that day's information, and separately records what actually happened.

| Step | What it does | Checked how |
|---|---|---|
| Download | 90 files, Lahman pinned to 2025 | Re-runnable script; manifest written |
| Standings on any date | From game logs | Final records match Lahman in 1,432 of 1,438 club-seasons (the 6 are off by one game) |
| Playoff odds | From record, games back, games left | Out-of-sample error (Brier) 0.088; well calibrated |
| Projection | Recent seasons weighted, regressed, aged, with playing time | Beats "same as last year" out of sample (error 1.15 vs 1.36 WAR) |
| Service time and control | Estimated from debut and games played | Tuned against 1,190 players' first free agency and the arbitration pay jump |
| Free-agent contracts | Rebuilt from the next free agency plus salaries | Independent study: 91% exact on length in the trusted tier, 48% outside it |
| Price of a win | That winter's dollars / projected WAR | $183k in 1977, $1.6M in 1990, $3.9M in 2000, $9.9M in 2015; the 1985-87 collusion dip shows |
| Process grade | Verdict + key factor | See the two reports |

## How many questions

| | In the data | Graded | Fit to be a question |
|---|---:|---:|---:|
| Trades | 4,715 | 4,715 | **1,273** |
| Free-agent signings | 13,071 | 5,164 | **748** |
| Rule 5 picks | 647 | 647 | **642** |

That is about **210 days** of ten-a-day content with no question ever repeating: each day five
to seven trades, three or four signings, and a Rule 5 pick about three days a week.

Why moves drop out. Trades: too little value changing hands (2,583), mostly minor leaguers
(1,958), cash involved (622), a veteran whose contract length the data cannot pin down (342).
Signings: no salary on record (8,185, mostly minor-league deals), too small (3,914), ended in a
release so the length is unknown (2,650).

Levers that add content later: letting smaller trades in adds about 290; smaller signings about
330; a hand-checked list of veteran contract lengths adds about 170 trades and the famous long
free-agent deals.

## The ten moves you named

| Move | In the chair | Process grade | What happened |
|---|---|---|---|
| Ryan for Fregosi, 1971 | Mets | Lean yes (+1.0) | -33 wins: good call, bad beat |
| | Angels | Lean no (-0.8) | +31 wins: bad call that got away with it |
| Bagwell for Andersen, 1990 | Red Sox | Lean no (-0.2) | -18 wins: bad call that burned |
| | Astros | Lean yes (+0.5) | +17 wins: good call that worked |
| Smoltz for Alexander, 1987 | Tigers | Do it (+1.7) | -0.7 wins: good call, bad beat (a wash) |
| | Braves | Lean yes (+0.1) | +6.6 wins: good call that worked |
| Chapman for Torres, 2016 | Cubs | Walk away (-2.7) | -8.9 wins, and a World Series |
| | Yankees | Do it (+2.5) | +8.5 wins: good call that worked |
| Maddux to the Braves, 1992 | Braves | Do it (+8.2) | +36 wins: good call that worked |
| Hampton to the Rockies, 2000 | Rockies | Lean no (-2.8) | -13.5 wins: bad call that burned |
| Zito to the Giants, 2006 | Giants | Walk away (-5.3) | -11.9 wins: bad call that burned |
| George Bell, Rule 5, 1980 | Blue Jays | Do it (+0.4) | +3.8 wins: good call that worked |
| Johan Santana, Rule 5, 1999 | Twins | Lean yes (+0.3) | +11.1 wins: good call that worked |
| Josh Hamilton, Rule 5, 2006 | Reds | Do it (+1.0) | +14.4 wins: good call that worked |

Disasters that grade as defensible, as you expected: the Mets giving up Ryan, the Tigers giving
up Smoltz, the Expos giving up Lee, Sizemore and Phillips for Colon ("Do it", -15.7 wins), the
Mets giving up Kazmir ("Do it", -10.8), the Yankees signing Pavano ("Lean yes", -7.4).

## Backtest in one table

Trades, scored from both clubs' chairs (2,545 decisions):

| Process verdict | Avg real result |
|---|---:|
| Do it | +1.15 wins |
| Lean yes | -0.09 |
| Lean no | +0.09 |
| Walk away | -1.35 |

Signings (748): +2.30, +0.67, +0.12, -0.46. Better grades do come with better results on
average. The two "lean" verdicts on trades are a coin flip in results, which is what a close
call should be. The link is loose (correlation about 0.2 for trades, 0.35 for signings):
one move's result is mostly luck, which is the premise of the game.

## What the data forced me to change

1. **Rule 5 is nearly a free ticket.** The roster spot measures at about a tenth of a win, and no
   pick in the data grades as a "no". So Rule 5 runs about three days a week, graded between
   "Do it" and "Lean yes", with the key factor doing most of the testing.
2. **Amateur-draft questions are not possible fairly with these sources.** The file lists a draft
   pick only if he later reached the majors, so any player shown would be a known success.
   It needs a complete draft list from another source.
3. **Prospects in trades all carry one identical card** ("minor leaguer"), valued at the average
   traded minor leaguer. Pedigree exists only for players who made it, so showing it would leak.
4. **Veteran contract lengths are the weak spot.** See the decision below.
5. **1981, 1994 and 2020 in-season moves are out**: the standings meant something different.
6. **"My record" matters but is rarely the single biggest factor** (1% of trades, 8% of signings).
   It still changes what a win is worth by up to 2.5 times and is always offered when relevant.

## Decisions for you

**A. Long and uncertain contracts.** The rebuild is right about 91% of the time for one-year
deals and two-to-five-year deals that ran their course. It is right about half the time for
deals over five years (an extension looks like one long contract: Bonds shows as 9 years,
Randy Johnson to Arizona as 10) and cannot see the length of deals that ended in a release.
Options:
1. *What I have done:* use only the trusted deals. Costs the famous mega-contracts (Hampton and
   Zito happen to rebuild correctly but are flagged) and tilts results rosy, because the deals
   that ended worst are the ones left out.
2. Add a short hand-checked list (a few hundred contracts and veteran trade cases), each with a
   cited public source. Brings back the famous deals. It is typing, not modelling.
3. License contract data. Cleanest, costs money.

**B. Baseball-Reference WAR has no stated licence** (the footer says all rights reserved).
Fine for building; needs permission or a swap before a public launch. The code reads it in one
module so the swap is contained.

**C. The repository.** I could not create a private `fleece` repo or push: the Claude GitHub App
does not have that access on your account. Everything is committed locally in a `fleece/` folder
of NYC-Bars. If you create an empty private repo named `fleece` and give the Claude app access
to it, I will move the history there.
