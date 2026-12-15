# Prospect rating: what changed for the grade stage (fix run, 15 December)

rate(state, consts, neutral=frozenset(), traded=True) -> ProspectValue: same name, same arguments, same
fields, same meanings. Constants refitted (`python -m pipeline.fit_prospects`, about 1 min 50 s).
RERUN your fits, the pool and your reports: every traded prospect's number has moved.

## Behaviour changes

1. **No cap at 3.22 any more.** The traded reading now has a flat top on the VALUE (a league-wide
   value-if-arrived above 4 WAR counts as 4) instead of a cap on war6. The highest traded war6 is now
   about 6.1 (was 3.2151). Inside the top, the order follows the chance, and value-if-arrived NEVER runs
   backwards any more: risk-neutral (neutral={"risk"}) keeps the order among equals. The lead's note
   "inside the cap value-if-arrived = cap / chance, so the risk-neutral value is higher for the riskier
   man" NO LONGER APPLIES. Among the 85 highest-rated trades, risk-neutral vs chance correlation is -0.38
   (was -0.99); that remainder comes from the day lines and era, not from a cap.
2. **Facts of the decision day enter the traded reading**: in season at Triple-A; in season on 1 August
   or later; the era (log of new big leaguers per season over the ten seasons before the decision
   season, clipped to the 1991-2014 range). Deadline-and-later minor leaguers and in-season Triple-A men
   are now rated about half of before (0.70 -> 0.38 for the 299 such trades; delivered 0.32).
3. **No trade is rated with its own outcome**: a decision in 1991-2014 (stats era) or before 1991
   (pedigree era) is read with the reading fitted WITHOUT its five-year block of decision seasons
   (`prospect_value.traded_reading_for`). Decisions from 2015 on use the reading fitted on all.
   Consequence: two otherwise identical prospects in different seasons get slightly different readings.
4. **Every stats-era decision uses the stats-era reading**, including a man rated on his pedigree (no
   season line). Before, those 19 used the pre-1990 reading.
5. **A short this-season line no longer swings the rating.** Below 50 plate appearances (45 outs) the
   to-date line is ignored (rated on his record through last season); from 50 to 250 it is phased in
   (`prospect_value.TODATE_RAMP`). comps["basis"] then says "weighted N% against his record through last
   season", and comps["todate_weight"] holds N. Home-run and steal rates are now taken over the three
   weighted seasons with 100 PA at the league's usual rate mixed in.
6. **NEW comps["typical_traded"]** = {"what", "n", "p_reach", "war6", "war6_if_reached"}: the usual
   TRADED minor leaguer at his level group (Triple-A 0.80, Double-A 1.15, High-A 1.01, Single-A or
   below 0.86; "all" 0.97). Use THIS for the "talent" switch of a prospect in a trade, not typical_war6.
   typical_war6 is the usual minor leaguer in the whole league (mean 0.43 on traded prospects against a
   mean rating of 1.09): using it takes about 0.65 WAR off the average traded prospect and makes talent
   the hinge of nearly every prospect deal in one direction. pipeline/grade.py lines ~316-319 currently
   use rating.typical_war6 for that switch; research/briefs/prospects_api.md line 13 says to (the lead's
   file; I did not edit it). With neutral={"risk"}, typical_traded has p_reach 1 and war6 = war6_if_reached.
   It is a plain average (not the same day), so spread it with the player's own years_to.
   typical_war6 is unchanged in meaning: keep it for card wording ("against the usual Double-A hitter").
7. **comps["like_him"] for traded players** is now built from what rate() returns (bands merged until
   each has 30+ players and delivery rises band to band). Top band (rated 3.0+): 108 trades, 86% reached,
   31% regulars, 8% stars, 4.13 WAR on average (was 29 players, 0% stars beside a 3.22 rating).
   Bands (from): 0, 0.2, 0.35, 0.5, 1.0, 1.5, 2.0, 3.0.
8. Constants gained keys: prospects.era, prospects.traded_usual; traded.stats gained bend, reach_day,
   value_day, form, blocks (and lost cap, cap_players, cap_from_rating). Never copy these into code.

## Numbers (stats-era trades to 2014, 1,784; each read out of block)
- average rating 0.973, delivered 0.952; correlation 0.317 (was 0.260); top tenth holds 39% of the WAR.
- bands rated/delivered: top 1% (18) 4.54/3.78; top 5% 3.82/4.43; top 10% 3.31/3.73; 10-25% 1.75/1.56;
  25-50% 0.93/0.70 (+1.8 se, the worst band); bottom half 0.29/0.34.
- in season at Triple-A 0.43/0.36; 1 August on 0.31/0.25; other in-season 1.12/1.08; off season 1.07/1.08.
- by decision seasons (all; top quarter): 1991-95 0.59/0.52 (1.45/0.79); 1996-2000 0.83/0.69 (2.14/1.17);
  2001-05 0.91/1.15 (2.10/2.84); 2006-10 1.24/1.15 (2.87/3.54); 2011-14 1.26/1.18 (2.83/3.50).
  The averages are now within 1.4 standard errors, but TOP-QUARTER prospects are still rated about
  0.7-1.0 WAR high in 1991-2000 and 0.7 low in 2001-2014. Do not let a verdict rest on a top
  prospect's exact number in those years.
- League-wide (traded=False) is unchanged in structure: out of fold AUC 0.842, correlation 0.392.

## Preconditions the grade must enforce
- rate() is for men with NO big-league game before the day. It does not check. 66 stats-era Rule 5
  picks had played in the majors; send such men to the major-league projection.
- Never use the MLB id or the name for any card, id, order or tie-break: in 1990-97 training rows a
  lower id alone predicts reaching the majors with AUC 0.996 (verifier).
