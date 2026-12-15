# FLEECED: backtest of the process grade

**Question:** across all past moves, do better process grades come with better outcomes on average?

**How to read it.** The process grade is the model's answer using only what was known that day. The real result is the same calculation with the players' actual later WAR swapped in for the projection, so both are in wins of surplus to the club in the chair. 'Worked' means the real result was better than +0.5 wins, 'burned' worse than -0.5 (Rule 5: 0.15).

## Trades (each trade scored from both clubs' chairs)

1,422 decisions. Correlation between process grade and real result: 0.28 (rank correlation 0.21).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 367 | +2.91 | +2.00 | 56% | 33% |
| Lean yes | 357 | +1.14 | +0.30 | 44% | 44% |
| Lean no | 364 | -1.09 | -0.42 | 42% | 44% |
| Walk away | 334 | -3.08 | -2.10 | 37% | 56% |

Following the grader (yes on the top two verdicts, no on the bottom two): the deals it said yes to returned +1.16 wins on average; the ones it said no to returned -1.23.

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1969-76 (reserve clause) | 339 | 0.23 | +1.69 | -2.24 |
| 1977-85 | 51 | -0.15 | -0.64 | -0.37 |
| 1986-95 | 197 | 0.26 | +1.73 | -1.36 |
| 1996-2005 | 338 | 0.31 | +1.86 | -1.83 |
| 2006-20 | 497 | 0.37 | +2.62 | -2.67 |

## Free-agent signings

701 decisions. Correlation between process grade and real result: 0.35 (rank correlation 0.26).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 141 | +2.19 | +2.35 | 65% | 26% |
| Lean yes | 148 | +0.46 | +0.85 | 55% | 28% |
| Lean no | 203 | -0.53 | +0.33 | 39% | 46% |
| Walk away | 209 | -2.13 | -0.31 | 32% | 54% |

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1986-95 | 213 | 0.46 | +2.87 | -0.55 |
| 1996-2005 | 224 | 0.29 | +2.37 | +0.06 |
| 2006-20 | 261 | 0.24 | +1.79 | -0.44 |

## Rule 5 picks

642 decisions. Correlation between process grade and real result: 0.07 (rank correlation -0.08).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 272 | +0.56 | +0.40 | 25% | 36% |
| Lean yes | 370 | +0.22 | +0.26 | 27% | 28% |
| Lean no | 0 | | | | |
| Walk away | 0 | | | | |

## The four reveal tags

How often each tag comes up among qualifying decisions (washes left out):

| | Trades | Signings | Rule 5 |
|---|---:|---:|---:|
| Good call that worked | 29% | 29% | 45% |
| Good call, bad beat | 22% | 13% | 55% |
| Bad call that got away with it | 22% | 24% | 0% |
| Bad call that burned | 27% | 34% | 0% |

## Which factor decides

Share of qualifying decisions where each factor is the key factor:

| Factor | Trades | Signings | Rule 5 |
|---|---:|---:|---:|
| the talent changing hands | 40% |  |  |
| the club's needs | 0% |  |  |
| the club's place in the race | 2% | 9% | 24% |
| years of control | 14% |  |  |
| the money | 7% |  |  |
| age | 27% | 10% | 30% |
| risk | 10% | 11% | 41% |
| the price |  | 46% |  |
| contract length |  | 25% |  |
| the roster spot |  |  | 4% |

## Honest limits

- The link is real but loose (correlations of 0.2 to 0.35). That is baseball: a single move's result is mostly luck, which is the premise of the game. The two strong verdicts separate clearly (about 2.5 wins apart for trades and signings). The two 'lean' verdicts on trades are a coin flip in results, which is what a close call should be; on signings they still separate.
- Free-agent results look rosier than the true market because the data cannot show the length of deals that ended in a release, so those deals are not in the pool. The grade is unaffected; the 'real result' column is flattered.
- Rule 5: in this data no pick grades as a 'no'. The roster spot costs about a tenth of a win and the average pick returns more than that, so the only honest verdicts are 'Do it' and 'Lean yes'. Picks who never reached the majors are missing from the transaction file, which flatters the average a little.
- The constants were fitted on the same seasons they are tested on. They are a few dozen league-wide numbers fitted on about 100,000 player-seasons, so the flattering effect is small, but this is not a pure out-of-sample test.
- Before 1985 there is little salary data, so most veterans are assumed to be paid what they are worth; the grade is noisier there (see the era rows).