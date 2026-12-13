# FLEECED: backtest of the process grade

**Question:** across all past moves, do better process grades come with better outcomes on average?

**How to read it.** The process grade is the model's answer using only what was known that day. The real result is the same calculation with the players' actual later WAR swapped in for the projection, so both are in wins of surplus to the club in the chair. 'Worked' means the real result was better than +0.5 wins, 'burned' worse than -0.5 (Rule 5: 0.15).

## Trades (each trade scored from both clubs' chairs)

1,412 decisions. Correlation between process grade and real result: 0.21 (rank correlation 0.18).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 398 | +2.88 | +1.72 | 56% | 35% |
| Lean yes | 319 | +1.17 | -0.31 | 41% | 48% |
| Lean no | 329 | -1.14 | +0.16 | 49% | 40% |
| Walk away | 366 | -3.04 | -1.93 | 35% | 57% |

Following the grader (yes on the top two verdicts, no on the bottom two): the deals it said yes to returned +0.82 wins on average; the ones it said no to returned -0.94.

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1969-76 (reserve clause) | 423 | 0.16 | +1.51 | -2.10 |
| 1977-85 | 86 | 0.04 | +0.00 | -0.63 |
| 1986-95 | 216 | 0.29 | +1.93 | -1.76 |
| 1996-2005 | 296 | 0.27 | +1.72 | -1.69 |
| 2006-20 | 391 | 0.29 | +2.20 | -2.33 |

## Free-agent signings

702 decisions. Correlation between process grade and real result: 0.35 (rank correlation 0.26).

| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |
|---|---:|---:|---:|---:|---:|
| Do it | 142 | +2.28 | +2.40 | 65% | 23% |
| Lean yes | 159 | +0.49 | +0.84 | 55% | 30% |
| Lean no | 214 | -0.56 | +0.29 | 37% | 48% |
| Walk away | 187 | -2.23 | -0.39 | 33% | 53% |

| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |
|---|---:|---:|---:|---:|
| 1986-95 | 214 | 0.47 | +2.94 | -0.62 |
| 1996-2005 | 224 | 0.30 | +2.44 | -0.17 |
| 2006-20 | 261 | 0.24 | +1.82 | -0.40 |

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
| Good call that worked | 28% | 30% | 45% |
| Good call, bad beat | 23% | 13% | 55% |
| Bad call that got away with it | 23% | 23% | 0% |
| Bad call that burned | 27% | 33% | 0% |

## Which factor decides

Share of qualifying decisions where each factor is the key factor:

| Factor | Trades | Signings | Rule 5 |
|---|---:|---:|---:|
| the price | 52% | 39% |  |
| age | 23% | 10% | 18% |
| years of control | 10% |  |  |
| contract length |  | 25% |  |
| risk | 14% | 18% | 70% |
| the club's record | 1% | 8% | 3% |
| the roster spot |  |  | 9% |

## Honest limits

- The link is real but loose (correlations of 0.2 to 0.35). That is baseball: a single move's result is mostly luck, which is the premise of the game. The two strong verdicts separate clearly (about 2.5 wins apart for trades and signings). The two 'lean' verdicts on trades are a coin flip in results, which is what a close call should be; on signings they still separate.
- Free-agent results look rosier than the true market because the data cannot show the length of deals that ended in a release, so those deals are not in the pool. The grade is unaffected; the 'real result' column is flattered.
- Rule 5: in this data no pick grades as a 'no'. The roster spot costs about a tenth of a win and the average pick returns more than that, so the only honest verdicts are 'Do it' and 'Lean yes'. Picks who never reached the majors are missing from the transaction file, which flatters the average a little.
- The constants were fitted on the same seasons they are tested on. They are a few dozen league-wide numbers fitted on about 100,000 player-seasons, so the flattering effect is small, but this is not a pure out-of-sample test.
- Before 1985 there is little salary data, so most veterans are assumed to be paid what they are worth; the grade is noisier there (see the era rows).