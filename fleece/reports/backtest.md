# FLEECED: backtest of the process grade

**Question:** across all past moves, do better process grades come with better outcomes on average?

**How to read it.** The process grade is the model's answer using only what was known that day. The real result is the same calculation with the players' actual later WAR swapped in for the projection, so both are in wins of surplus to the club in the chair. 'Worked' means the real result was better than +0.5 wins, 'burned' worse than -0.5 (Rule 5: 0.15).

## Trades (each trade scored from both clubs' chairs)

2,545 decisions. Correlation between process grade and real result: 0.19 (rank correlation 0.13).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 660 | +2.48 | +1.15 | 50% | 38% |
| Lean yes | 635 | +0.88 | -0.09 | 38% | 44% |
| Lean no | 622 | -0.87 | +0.09 | 45% | 37% |
| Walk away | 628 | -2.56 | -1.35 | 37% | 50% |

Following the grader (yes on the top two verdicts, no on the bottom two): the deals it said yes to returned +0.54 wins on average; the ones it said no to returned -0.63.

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1969-76 (reserve clause) | 745 | 0.15 | +0.81 | -1.19 |
| 1977-85 | 209 | 0.09 | +0.19 | -0.73 |
| 1986-95 | 394 | 0.21 | +0.92 | -1.01 |
| 1996-2005 | 550 | 0.26 | +1.47 | -1.54 |
| 2006-20 | 647 | 0.25 | +1.65 | -1.70 |

## Free-agent signings

748 decisions. Correlation between process grade and real result: 0.35 (rank correlation 0.26).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 150 | +2.30 | +2.30 | 64% | 25% |
| Lean yes | 169 | +0.53 | +0.67 | 53% | 31% |
| Lean no | 237 | -0.58 | +0.12 | 36% | 50% |
| Walk away | 192 | -2.31 | -0.46 | 31% | 53% |

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1986-95 | 228 | 0.44 | +2.69 | -0.54 |
| 1996-2005 | 246 | 0.35 | +2.34 | -0.58 |
| 2006-20 | 271 | 0.21 | +1.80 | -0.26 |

## Rule 5 picks

642 decisions. Correlation between process grade and real result: 0.06 (rank correlation -0.08).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 267 | +0.56 | +0.42 | 24% | 37% |
| Lean yes | 375 | +0.22 | +0.24 | 27% | 27% |
| Lean no | 0 | | | | |
| Walk away | 0 | | | | |

## The four reveal tags

How often each tag comes up among qualifying decisions (washes left out):

| | Trades | Signings | Rule 5 |
|---|---:|---:|---:|
| Good call that worked | 26% | 29% | 45% |
| Good call, bad beat | 24% | 14% | 55% |
| Bad call that got away with it | 24% | 23% | 0% |
| Bad call that burned | 25% | 34% | 0% |

## Which factor decides

Share of qualifying decisions where each factor is the key factor:

| Factor | Trades | Signings | Rule 5 |
|---|---:|---:|---:|
| the price | 39% | 39% |  |
| age | 30% | 10% | 18% |
| years of control | 8% |  |  |
| contract length |  | 25% |  |
| risk | 22% | 19% | 67% |
| the club's record | 1% | 8% | 5% |
| the roster spot |  |  | 9% |

## Honest limits

- The link is real but loose (correlations of 0.2 to 0.35). That is baseball: a single move's result is mostly luck, which is the premise of the game. The two strong verdicts separate clearly (about 2.5 wins apart for trades and signings). The two 'lean' verdicts on trades are a coin flip in results, which is what a close call should be; on signings they still separate.
- Free-agent results look rosier than the true market because the data cannot show the length of deals that ended in a release, so those deals are not in the pool. The grade is unaffected; the 'real result' column is flattered.
- Rule 5: in this data no pick grades as a 'no'. The roster spot costs about a tenth of a win and the average pick returns more than that, so the only honest verdicts are 'Do it' and 'Lean yes'. Picks who never reached the majors are missing from the transaction file, which flatters the average a little.
- The constants were fitted on the same seasons they are tested on. They are a few dozen league-wide numbers fitted on about 100,000 player-seasons, so the flattering effect is small, but this is not a pure out-of-sample test.
- Before 1985 there is little salary data, so most veterans are assumed to be paid what they are worth; the grade is noisier there (see the era rows).