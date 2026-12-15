# Making team need count for more: what was measured (15 December 2026)

The owner, after seeing that roster need decides almost no real deal: *"I think we should make it count for
more. Maybe the issue is that they are real trades so the teams will be trading for need regardless. Should we
throw in some fake trades so that team need is relevant?"*

Two experiments, both on the pool as it stood that day (716 qualifying trades, 701 qualifying signings).
Nothing here changes the game; the scripts read the pool and print.

## 1. The same free agent, at his real contract, on every other club's desk (`desks_all.py`, `desks_report.py`)

Each of the 701 signings was regraded at every other club that existed that winter: 19,723 "other desks".
Only the club changes (its roster, its place in the race, its payroll); the player and contract are real.

| | At the club that really signed him | At some other club (best case per free agent) |
|---|---|---|
| Roster fit flips the answer between yes and no | 2 of 701 | 102 of 701 (all hitters; 356 of the 701 are hitters) |
| Roster fit changes the call by at least one step | 11 | 209 |
| Roster fit is the single biggest reason | 0 | 5 (10 if a close second counts) |
| The club's place in the race flips yes and no | 75 | 308 |
| The race is the single biggest reason | 60 | 312 |

- Across all other desks the sharp call differs from the real club's on 35%, and lands on the other side of
  yes/no on 15%. On 184 of the 701 free agents the desks genuinely disagree (between 20% and 80% say yes).
- A random other desk is still mostly unaffected by need (it changes the call on 475 of 19,723, 2.4%): the
  point is that the game gets to choose the desk.
- Size of the need effect at other desks: median 0.00 wins; one desk in twenty worse than -0.10; extremes
  -1.16 and +0.74. Where it bites, the newcomer lands on the bench or shares first base, right field, left
  field or DH. The clearest case in the first sample: a 37-year-old DH projected for 1.0 WAR, a Lean yes for
  the club that signed him, a Lean no at five clubs whose chart had no lineup place for him (docked about
  half a win).
- Pitchers carry no need term at all (the roster study could not measure crowding a staff), and 345 of the
  701 free agents are pitchers.

So the owner's diagnosis holds: real clubs sign men they have room for. The remedy that keeps every shown fact
real is a different real club, not an invented deal.

## 2. A weight on need (`weight_exp.py`; an estimate: the need effect is multiplied, everything else recomputed with the grade's own rules)

Real deals only:

| Need counted | Trades: biggest reason / call changes vs today (yes-no flips) | Signings: same |
|---|---|---|
| x1 (measured) | 1 / 0 | 0 / 0 |
| x1.43 (top of the range the roster study gives: the chart's full cost) | 1 / 6 (3) | 0 / 2 (0) |
| x2 | 2 / 12 (5) | 1 / 8 (2) |
| x3 | 5 / 16 (6) | 2 / 21 (6) |
| x5 | 11 / 35 (10) | 9 / 45 (14) |
| x8 | 20 / 74 (27) | 27 / 82 (28) |

With other desks, free agents who have a desk where need is the single biggest reason (a close second
counted): x1 5 (10); x1.43 10 (18); x2 21 (28); x3 47 (60).

A weight alone does little until it is large, and by then it is marking real calls differently for a reason the
data does not support.

## 3. Why invented trades were not recommended

- Hard rule 2: everything shown must come from the data. An invented trade has no real names, no date and
  nothing that "actually happened" for the reveal.
- A trade cannot be moved to another club the way a signing can: a club cannot give players it does not own.
- Need on its own is worth tenths of a win, so an invented even swap would be decided by a margin smaller
  than the projections can be trusted to.
