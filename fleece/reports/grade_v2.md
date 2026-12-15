# FLEECED: grade v2

_Generated from the built question pool, the pool as it stood before this work (`data/derived/pool_v1.pkl`) and `pipeline/constants.json`. Every number below is computed from the data; nothing is typed in._

## 1. What changed in the logic

The grade still asks one question: how many wins of surplus does this move give my club, using only what was known that morning? Three things are new. **Minor leaguers are rated, not averaged**: each one gets his own dated record (age, level, recent seasons, draft slot) and a rating fitted on every minor leaguer, so a top prospect is no longer worth the same as an organisation filler. **The club's needs count**: the club's depth chart is rebuilt that morning, with the move in and out, and the grade adds what the move does to this roster (a hole filled, a better man blocked) compared with what the same move does for a typical club. **The reasons are the real inputs of a trade**: the talent changing hands, the club's needs, its place in the race, years of control, the money, age and risk. Each is switched off in turn; the one that moves the answer most is the key reason ("price", which was everything at once, is gone for trades). The verdict bars were refitted so the four answers stay about equally common among trades. Trades with a minor leaguer before 1 November 1990 are kept out (no record existed then for most who never made it), and trades during a season that a stoppage was about to cut short are kept out.

## 2. Twelve worked examples (chosen by rule, not by hand)

Rules: the 3 trades where the club's need moved the answer most (largest need delta); the 3 where the minor leaguers' ratings moved it most against the old flat value; the 3 July-August trades by a club with 15-85% playoff odds where the race mattered most; the 3 where the verdict moved two or more steps from the old grade (largest change in net). Names, charts and results are shown here for the analyst; the game shows the cards without names.

### Need moved the answer most

#### 2016-08-01: SFN (in season) - need delta +0.94

- Club that morning: playoff odds 86%, a win worth 1.92 of the average club's.
- Gets: Matt Moore (SP, age 27, projected 0.3 WAR this season, 4 season(s) of control) value to the club +1.85 wins | what happened: 0.0 WAR over the next 4 season(s), realised -0.21 wins
- Gives: Matt Duffy (3B, age 25, projected 0.8 WAR this season, 5 season(s) of control) value to the club +7.56 wins | what happened: 3.0 WAR over the next 5 season(s), realised +0.26 wins
- Gives: Lucius Fox (minor leaguer, hitter, age 19, top level no completed season; rated 1.14 WAR over six seasons, 47% chance to arrive; the usual player of his kind 0.09) value to the club +0.52 wins | what happened: -0.6 WAR over the next 1 season(s), realised -0.26 wins
- Gives: Michael Santos (minor leaguer, pitcher, age 21, top level Single-A in 2015; rated 0.49 WAR over six seasons, 32% chance to arrive; the usual player of his kind 0.15) value to the club +0.24 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- In: Matt Moore goes to SP5, ahead of Matt Cain (projected 0.0 WAR).
- Out: Matt Duffy leaves bench. 3B before: 0.1 WAR, rank 13 of 15 (weakness); after: 0.1, rank 13 (weakness).
- Out: the minor leaguer leaves SS third string. SS before: 1.1 WAR, rank 1 of 15 (strength); after: 1.1, rank 1 (strength).
- Out: the minor leaguer leaves spare starter 6.
- Need: FIT +1.15 wins for this club against +0.21 for the typical club (need delta +0.94).
- Deltas (wins; positive pushed toward yes): talent -1.62, need +0.94, race -0.76, control -1.70, money +1.97, age -3.35, risk +3.87
- Verdict: old Walk away (net -6.87, key price); new **Walk away** (net -5.32, key risk/age). What-if: without talent -> Lean no, without control -> Lean no, without age -> Lean no

What happened (kept apart from the grade): realised -0.20 wins for this club.

#### 1985-06-27: SDN (in season) - need delta +0.88

- Club that morning: playoff odds 71%, a win worth 2.21 of the average club's.
- Gets: Roy Lee Jackson (RP, age 31, projected 0.2 WAR this season, 1 season(s) of control) value to the club +0.29 wins | what happened: 0.7 WAR over the next 1 season(s), realised +1.48 wins
- Gets: a player to be named value to the club +0.50 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- Gives: Alan Wiggins (2B, age 27, projected 1.0 WAR this season, 3 season(s) of control) value to the club +3.77 wins | what happened: -0.6 WAR over the next 3 season(s), realised -2.61 wins
- In: Roy Lee Jackson goes to RP5, ahead of Marty Decker (projected 0.1 WAR). RP before: 2.0 WAR, rank 5 of 12; after: 2.1, rank 2 (strength).
- Out: Alan Wiggins leaves bench. 2B before: 0.5 WAR, rank 10 of 12 (weakness); after: 0.5, rank 10 (weakness).
- Need: FIT +1.09 wins for this club against +0.20 for the typical club (need delta +0.88).
- Deltas (wins; positive pushed toward yes): talent -0.10, need +0.88, race -1.25, control -0.28, money +1.54, age -0.60, risk +1.36
- Verdict: old Walk away (net -2.98, key record/price); new **Lean no** (net -1.89, key money/risk). What-if: without need -> Walk away, without money -> Walk away, without risk -> Walk away

What happened (kept apart from the grade): realised +4.08 wins for this club.

#### 1969-12-12: NYN (winter) - need delta +0.71

- Club that morning: playoff odds 34%, a win worth 1.39 of the average club's.
- Gets: Ray Sadecki (SP, age 29, projected 1.0 WAR this season, 7 season(s) of control) value to the club +4.48 wins | what happened: 8.5 WAR over the next 7 season(s), realised +8.65 wins
- Gets: Dave Marshall (LF, age 27, projected 0.1 WAR this season, 7 season(s) of control) value to the club +0.42 wins | what happened: -0.5 WAR over the next 7 season(s), realised -0.58 wins
- Gives: Bob Heise (SS, age 23, projected 0.5 WAR this season, 7 season(s) of control) value to the club +4.41 wins | what happened: 0.9 WAR over the next 7 season(s), realised +0.84 wins
- Gives: Jim Gosger (CF, age 27, projected 0.2 WAR this season, 7 season(s) of control) value to the club +1.16 wins | what happened: -1.0 WAR over the next 7 season(s), realised -0.21 wins
- In: Ray Sadecki goes to SP5, ahead of Nolan Ryan (projected 1.0 WAR).
- In: Dave Marshall goes to LF backup, ahead of Rod Gaspar (projected 0.7 WAR). LF before: 4.0 WAR, rank 1 of 12 (strength); after: 4.0, rank 1 (strength).
- Out: Bob Heise leaves bench. SS before: 1.5 WAR, rank 5 of 12; after: 1.5, rank 5.
- Out: Jim Gosger leaves CF backup; next up Rod Gaspar (projected 0.7 WAR). CF before: 3.0 WAR, rank 4 of 12; after: 3.0, rank 4.
- Need: FIT +0.84 wins for this club against +0.13 for the typical club (need delta +0.71).
- Deltas (wins; positive pushed toward yes): talent -2.96, need +0.71, race +0.25, control -1.08, money +0.00, age -3.93, risk +4.90
- Verdict: old Lean no (net -0.67, key risk/age); new **Lean yes** (net +0.18, key risk/age). What-if: without need -> Lean no, without race -> Lean no, without age -> Do it, without risk -> Walk away

What happened (kept apart from the grade): realised +7.43 wins for this club.

### Prospect ratings moved it most

#### 2015-12-09: ATL (winter) - rating shift +3.74 wins against the flat value

- Club that morning: playoff odds 13%, a win worth 0.78 of the average club's.
- Gets: Ender Inciarte (CF, age 25, projected 4.0 WAR this season, 5 season(s) of control) value to the club +10.33 wins | what happened: 9.7 WAR over the next 5 season(s), realised +2.74 wins
- Gets: Aaron Blair (minor leaguer, pitcher, age 23, top level Triple-A in 2015; rated 3.83 WAR over six seasons, 84% chance to arrive; the usual player of his kind 0.55) value to the club +1.97 wins | what happened: -2.0 WAR over the next 2 season(s), realised -1.17 wins
- Gets: Dansby Swanson (minor leaguer, hitter, age 21, top level Short-season A in 2015; rated 5.18 WAR over six seasons, 91% chance to arrive; the usual player of his kind 0.27) value to the club +2.49 wins | what happened: 9.3 WAR over the next 6 season(s), realised +7.36 wins
- Gives: Shelby Miller (SP, age 25, projected 2.6 WAR this season, 3 season(s) of control) value to the club +3.14 wins | what happened: -1.2 WAR over the next 3 season(s), realised -3.61 wins
- Gives: Gabe Speier (minor leaguer, pitcher, age 20, top level Single-A in 2015; rated 0.44 WAR over six seasons, 34% chance to arrive; the usual player of his kind 0.34) value to the club +0.20 wins | what happened: 1.1 WAR over the next 5 season(s), realised +0.32 wins
- In: Ender Inciarte goes to LF, ahead of Joey Terdoslavich (projected 0.1 WAR). RF before: 0.9 WAR, rank 11 of 15; after: 0.9, rank 11.
- In: the minor leaguer goes to spare starter 7.
- In: the minor leaguer goes to SS backup. SS before: 1.5 WAR, rank 5 of 15; after: 1.5, rank 5.
- Out: Shelby Miller leaves SP1; next up Bud Norris (projected 0.3 WAR).
- Out: the minor leaguer leaves spare reliever 19. RP before: 3.1 WAR, rank 13 of 15 (weakness); after: 3.1, rank 13 (weakness).
- Need: FIT -0.05 wins for this club against -0.41 for the typical club (need delta +0.36).
- Deltas (wins; positive pushed toward yes): talent +6.61, need +0.36, race -1.26, control +2.53, money -3.11, age +2.91, risk -4.40
- Verdict: old Do it (net +7.71, key price); new **Do it** (net +11.39, key talent). What-if: without talent -> Lean yes

What happened (kept apart from the grade): realised +12.23 wins for this club.

#### 2010-12-06: SDN (winter) - rating shift +3.70 wins against the flat value

- Club that morning: playoff odds 32%, a win worth 1.15 of the average club's.
- Gets: Casey Kelly (minor leaguer, pitcher, age 21, top level Double-A in 2010; rated 3.11 WAR over six seasons, 75% chance to arrive; the usual player of his kind 0.49) value to the club +1.77 wins | what happened: -1.4 WAR over the next 4 season(s), realised -0.88 wins
- Gets: Anthony Rizzo (minor leaguer, hitter, age 21, top level Double-A in 2010; rated 2.88 WAR over six seasons, 75% chance to arrive; the usual player of his kind 0.42) value to the club +1.67 wins | what happened: 22.2 WAR over the next 6 season(s), realised +12.68 wins
- Gets: Rey Fuentes (minor leaguer, hitter, age 19, top level Single-A in 2010; rated 3.67 WAR over six seasons, 74% chance to arrive; the usual player of his kind 0.24) value to the club +1.95 wins | what happened: -0.6 WAR over the next 3 season(s), realised -0.33 wins
- Gets: a player to be named value to the club +0.55 wins | what happened: -0.3 WAR over the next 1 season(s), realised -0.22 wins
- Gives: Adrian Gonzalez (1B, age 29, projected 3.7 WAR this season, 1 season(s) of control) value to the club +2.19 wins | what happened: 6.9 WAR over the next 1 season(s), realised +5.93 wins
- In: the minor leaguer goes to SP4, ahead of Josh Geer (projected 0.2 WAR).
- In: the minor leaguer goes to 1B backup, ahead of Aaron Cunningham (projected 0.4 WAR). 1B before: 3.7 WAR, rank 3 of 16 (strength); after: 1.5, rank 7.
- In: the minor leaguer goes to CF third string. CF before: 1.3 WAR, rank 13 of 16 (weakness); after: 1.3, rank 13 (weakness).
- Out: Adrian Gonzalez leaves 1B; next up Will Venable (projected 1.6 WAR). 1B before: 3.7 WAR, rank 3 of 16 (strength); after: 1.5, rank 7.
- Need: FIT -0.13 wins for this club against +0.18 for the typical club (need delta -0.31).
- Deltas (wins; positive pushed toward yes): talent +3.85, need -0.31, race -0.29, control +2.82, money -0.01, age +3.43, risk -1.26
- Verdict: old Lean yes (net +0.05, key price/control) [was not a question]; new **Do it** (net +3.62, key talent/age). What-if: without talent -> Lean no, without control -> Lean yes, without age -> Lean yes

What happened (kept apart from the grade): realised +5.31 wins for this club.

#### 2011-12-17: CIN (winter) - rating shift -3.56 wins against the flat value

- Club that morning: playoff odds 32%, a win worth 1.07 of the average club's.
- Gets: Mat Latos (SP, age 24, projected 1.9 WAR this season, 4 season(s) of control) value to the club +4.91 wins | what happened: 7.9 WAR over the next 4 season(s), realised +5.72 wins
- Gives: Yonder Alonso (LF, age 25, projected 0.4 WAR this season, 5 season(s) of control) value to the club +1.63 wins | what happened: 5.6 WAR over the next 5 season(s), realised +4.51 wins
- Gives: Edinson Volquez (SP, age 28, projected 0.1 WAR this season, 3 season(s) of control) value to the club +0.21 wins | what happened: 0.5 WAR over the next 3 season(s), realised +0.29 wins
- Gives: Brad Boxberger (minor leaguer, pitcher, age 23, top level Triple-A in 2011; rated 3.39 WAR over six seasons, 82% chance to arrive; the usual player of his kind 0.56) value to the club +1.99 wins | what happened: 2.5 WAR over the next 6 season(s), realised +1.54 wins
- Gives: Yasmani Grandal (minor leaguer, hitter, age 23, top level Double-A in 2011; rated 4.65 WAR over six seasons, 91% chance to arrive; the usual player of his kind 0.43) value to the club +2.68 wins | what happened: 10.9 WAR over the next 6 season(s), realised +6.66 wins
- In: Mat Latos goes to SP1, ahead of Bronson Arroyo (projected 0.5 WAR).
- Out: Yonder Alonso leaves LF backup; next up Dave Sappelt (projected 0.4 WAR). LF before: 1.3 WAR, rank 9 of 16; after: 1.3, rank 9.
- Out: Edinson Volquez leaves spare starter 6.
- Out: the minor leaguer leaves spare reliever 9. RP before: 3.4 WAR, rank 13 of 16 (weakness); after: 3.2, rank 13 (weakness).
- Out: the minor leaguer leaves C third string. C before: 1.4 WAR, rank 7 of 16; after: 1.4, rank 7.
- Need: FIT +0.36 wins for this club against +0.13 for the typical club (need delta +0.23).
- Deltas (wins; positive pushed toward yes): talent -2.43, need +0.23, race +0.07, control +0.24, money +0.17, age -1.27, risk +0.84
- Verdict: old Lean yes (net +1.97, key price); new **Lean no** (net -1.23, key talent). What-if: without talent -> Lean yes, without age -> Lean yes

What happened (kept apart from the grade): realised -7.28 wins for this club.

### Deadline deals by a club in a race

#### 1993-07-31: TOR (in season) - race delta +2.26

- Club that morning: playoff odds 46%, a win worth 2.50 of the average club's.
- Gets: Rickey Henderson (LF, age 34, projected 1.7 WAR this season, 1 season(s) of control) value to the club +3.59 wins | what happened: 0.5 WAR over the next 1 season(s), realised +0.68 wins
- Gives: Steve Karsay (minor leaguer, pitcher, age 21, top level Single-A in 1991; rated 1.43 WAR over six seasons, 65% chance to arrive; the usual player of his kind 0.17) value to the club +0.79 wins | what happened: 6.6 WAR over the next 6 season(s), realised +4.86 wins
- Gives: a player to be named value to the club +0.59 wins | what happened: -0.7 WAR over the next 2 season(s), realised -0.40 wins
- In: Rickey Henderson goes to LF, ahead of Turner Ward (projected 0.1 WAR). LF before: 0.1 WAR, rank 13 of 14; after: 1.7, rank 2 (strength).
- Out: the minor leaguer leaves spare starter 6.
- Need: FIT -0.01 wins for this club against -0.23 for the typical club (need delta +0.21).
- Deltas (wins; positive pushed toward yes): talent +1.81, need +0.21, race +2.26, control -4.26, money +0.00, age -0.80, risk -0.84
- Verdict: old Do it (net +2.42, key price); new **Do it** (net +2.19, key control). What-if: without talent -> Lean yes, without need -> Lean yes, without race -> Lean no

What happened (kept apart from the grade): realised -3.79 wins for this club.

#### 1995-07-28: NYA (in season) - race delta +1.55

- Club that morning: playoff odds 38%, a win worth 1.75 of the average club's.
- Gets: David Cone (SP, age 32, projected 2.2 WAR this season, 1 season(s) of control) value to the club +2.04 wins | what happened: 2.6 WAR over the next 1 season(s), realised +3.42 wins
- Gives: Marty Janzen (minor leaguer, pitcher, age 22, top level Single-A in 1994; rated 0.85 WAR over six seasons, 47% chance to arrive; the usual player of his kind 0.17) value to the club +0.45 wins | what happened: -0.5 WAR over the next 2 season(s), realised -0.41 wins
- Gives: Jason Jarvis (minor leaguer, pitcher, age 21, top level Short-season A in 1994; rated 1.34 WAR over six seasons, 56% chance to arrive; the usual player of his kind 0.17) value to the club +0.68 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- Gives: Mike Gordon (minor leaguer, pitcher, age 22, top level Single-A in 1994; rated 0.40 WAR over six seasons, 42% chance to arrive; the usual player of his kind 0.17) value to the club +0.20 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- In: David Cone goes to SP1, ahead of a minor leaguer (projected 0.0 WAR).
- Out: the minor leaguer leaves SP5; next up David Cone (projected 2.3 WAR).
- Out: the minor leaguer leaves spare reliever 10. RP before: 1.7 WAR, rank 4 of 14 (strength); after: 1.7, rank 4 (strength).
- Out: the minor leaguer leaves spare starter 6.
- Need: FIT +0.00 wins for this club against +0.00 for the typical club (need delta +0.00).
- Deltas (wins; positive pushed toward yes): talent +1.11, need +0.00, race +1.55, control -0.77, money -1.24, age -0.38, risk +0.46
- Verdict: old Lean yes (net +0.47, key price/record) [was not a question]; new **Lean yes** (net +0.72, key race/money). What-if: without talent -> Lean no, without race -> Lean no, without control -> Do it, without money -> Do it

What happened (kept apart from the grade): realised +3.83 wins for this club.

#### 2012-07-23: DET (in season) - race delta +1.52

- Club that morning: playoff odds 64%, a win worth 1.95 of the average club's.
- Gets: Omar Infante (2B, age 30, projected 0.7 WAR this season, 2 season(s) of control) value to the club +2.46 wins | what happened: 3.4 WAR over the next 2 season(s), realised +3.41 wins
- Gets: Anibal Sanchez (SP, age 28, projected 0.8 WAR this season, 2 season(s) of control) value to the club +2.20 wins | what happened: 7.4 WAR over the next 2 season(s), realised +7.63 wins
- Gives: Rob Brantly (minor leaguer, hitter, age 23, top level High-A in 2011; rated 2.18 WAR over six seasons, 95% chance to arrive; the usual player of his kind 0.40) value to the club +1.29 wins | what happened: -1.3 WAR over the next 5 season(s), realised -0.65 wins
- Gives: Jacob Turner (SP, age 21, projected 0.1 WAR this season, 7 season(s) of control) value to the club +1.55 wins | what happened: -2.0 WAR over the next 7 season(s), realised -1.32 wins
- Gives: Brian Flynn (minor leaguer, pitcher, age 22, top level Single-A in 2011; rated 0.82 WAR over six seasons, 52% chance to arrive; the usual player of his kind 0.33) value to the club +0.41 wins | what happened: 1.1 WAR over the next 6 season(s), realised +0.38 wins
- In: Omar Infante goes to 2B, ahead of Ramon Santiago (projected 0.5 WAR). 2B before: 0.5 WAR, rank 10 of 14; after: 0.8, rank 6.
- In: Anibal Sanchez goes to SP3, ahead of Jacob Turner (projected 0.1 WAR).
- Out: the minor leaguer leaves 1B backup. C before: 1.2 WAR, rank 4 of 14 (strength); after: 1.2, rank 4 (strength).
- Out: Jacob Turner leaves SP5; next up Anibal Sanchez (projected 0.8 WAR).
- Out: the minor leaguer leaves spare starter 6.
- Need: FIT -0.05 wins for this club against -0.11 for the typical club (need delta +0.06).
- Deltas (wins; positive pushed toward yes): talent -0.24, need +0.06, race +1.52, control -2.19, money -0.88, age -2.08, risk -2.38
- Verdict: old Do it (net +1.96, key price); new **Lean yes** (net +1.36, key risk/control). What-if: without race -> Lean no, without control -> Do it, without money -> Do it, without age -> Do it, without risk -> Do it

What happened (kept apart from the grade): realised +12.63 wins for this club.

### Verdict moved two or more steps

#### 2017-12-14: OAK (winter) - old net +1.28, new -1.47

- Club that morning: playoff odds 16%, a win worth 0.85 of the average club's.
- Gets: Stephen Piscotty (RF, age 27, projected 1.2 WAR this season, 4 season(s) of control) value to the club +2.33 wins | what happened: 3.4 WAR over the next 4 season(s), realised +1.84 wins
- Gives: Max Schrock (minor leaguer, hitter, age 23, top level Double-A in 2017; rated 4.47 WAR over six seasons, 74% chance to arrive; the usual player of his kind 0.44) value to the club +2.33 wins | what happened: -0.2 WAR over the next 3 season(s), realised -0.06 wins
- Gives: Yairo Munoz (minor leaguer, hitter, age 22, top level Triple-A in 2017; rated 2.72 WAR over six seasons, 84% chance to arrive; the usual player of his kind 0.50) value to the club +1.45 wins | what happened: 0.1 WAR over the next 5 season(s), realised +0.68 wins
- In: Stephen Piscotty goes to RF, ahead of Matt Joyce (projected 0.9 WAR). RF before: 0.9 WAR, rank 11 of 15; after: 1.2, rank 9.
- Out: the minor leaguer leaves 2B backup; next up Chad Pinder (projected 0.7 WAR). 2B before: 1.2 WAR, rank 12 of 15 (weakness); after: 1.2, rank 12 (weakness).
- Out: the minor leaguer leaves 3B backup. SS before: 1.7 WAR, rank 8 of 15; after: 1.7, rank 8.
- Need: FIT -0.01 wins for this club against -0.03 for the typical club (need delta +0.02).
- Deltas (wins; positive pushed toward yes): talent -4.03, need +0.02, race -0.09, control +0.29, money +0.28, age -1.75, risk +0.53
- Verdict: old Do it (net +1.28, key price); new **Lean no** (net -1.47, key talent). What-if: without talent -> Do it, without age -> Lean yes

What happened (kept apart from the grade): realised +1.22 wins for this club.

#### 2002-06-27: CLE (in season) - old net -1.83, new +0.52

- Club that morning: playoff odds 7%, a win worth 0.79 of the average club's.
- Gets: Lee Stevens (1B, age 34, projected 0.0 WAR this season, 1 season(s) of control) value to the club -0.51 wins | what happened: 0.3 WAR over the next 1 season(s), realised -0.25 wins
- Gets: Brandon Phillips (minor leaguer, hitter, age 20, top level Double-A in 2001; rated 3.26 WAR over six seasons, 87% chance to arrive; the usual player of his kind 0.26) value to the club +1.79 wins | what happened: 4.0 WAR over the next 6 season(s), realised +1.88 wins
- Gets: Cliff Lee (minor leaguer, pitcher, age 23, top level High-A in 2001; rated 1.55 WAR over six seasons, 74% chance to arrive; the usual player of his kind 0.24) value to the club +0.84 wins | what happened: 4.9 WAR over the next 6 season(s), realised +2.92 wins
- Gets: Grady Sizemore (minor leaguer, hitter, age 19, top level Single-A in 2001; rated 2.92 WAR over six seasons, 77% chance to arrive; the usual player of his kind 0.17) value to the club +1.43 wins | what happened: 27.9 WAR over the next 6 season(s), realised +14.39 wins
- Gives: Bartolo Colon (SP, age 29, projected 2.0 WAR this season, 2 season(s) of control) value to the club +2.32 wins | what happened: 7.2 WAR over the next 2 season(s), realised +4.02 wins
- Gives: Tim Drew (SP, age 23, projected 0.1 WAR this season, 6 season(s) of control) value to the club +0.66 wins | what happened: -0.7 WAR over the next 6 season(s), realised -0.90 wins
- In: Lee Stevens goes to 1B backup. 1B before: 2.0 WAR, rank 2 of 14 (strength); after: 2.0, rank 2 (strength).
- In: the minor leaguer goes to DH backup.
- In: the minor leaguer goes to SP5, ahead of Bartolo Colon (projected 2.1 WAR).
- In: the minor leaguer goes to DH third string.
- Out: Bartolo Colon leaves SP1; next up a minor leaguer (projected 0.0 WAR).
- Out: Tim Drew leaves spare starter 8.
- Need: FIT -0.05 wins for this club against -0.02 for the typical club (need delta -0.03).
- Deltas (wins; positive pushed toward yes): talent +2.59, need -0.03, race +0.33, control +2.65, money +0.80, age +1.86, risk -1.15
- Verdict: old Walk away (net -1.83, key price); new **Lean yes** (net +0.52, key control/talent). What-if: without talent -> Walk away, without control -> Walk away, without money -> Lean no, without age -> Lean no

What happened (kept apart from the grade): realised +15.83 wins for this club.

#### 2010-12-06: TOR (winter) - old net -1.46, new +0.46

- Club that morning: playoff odds 25%, a win worth 1.05 of the average club's.
- Gets: Brett Lawrie (minor leaguer, hitter, age 20, top level Double-A in 2010; rated 4.43 WAR over six seasons, 90% chance to arrive; the usual player of his kind 0.42) value to the club +2.53 wins | what happened: 15.6 WAR over the next 6 season(s), realised +10.18 wins
- Gives: Shaun Marcum (SP, age 29, projected 1.9 WAR this season, 2 season(s) of control) value to the club +2.01 wins | what happened: 4.5 WAR over the next 2 season(s), realised +2.93 wins
- In: the minor leaguer goes to 2B backup, ahead of Mike McCoy (projected 0.1 WAR). 2B before: 1.7 WAR, rank 8 of 14; after: 1.7, rank 8.
- Out: Shaun Marcum leaves SP2; next up Jesse Litsch (projected 0.4 WAR).
- Need: FIT -0.06 wins for this club against -0.05 for the typical club (need delta -0.01).
- Deltas (wins; positive pushed toward yes): talent +1.70, need -0.01, race -0.09, control +0.58, money +0.75, age +1.58, risk +0.22
- Verdict: old Walk away (net -1.46, key price); new **Lean yes** (net +0.46, key talent/age). What-if: without talent -> Lean no, without control -> Lean no, without money -> Lean no, without age -> Lean no

What happened (kept apart from the grade): realised +7.25 wins for this club.

## 3. The key reason, before and after

Share of qualifying decisions whose first key reason is each input (old pool on the left of each pair).

| Input | Trades before | Trades after | Signings before | Signings after | Rule 5 before | Rule 5 after |
|---|---:|---:|---:|---:|---:|---:|
| age | 164 (23%) | 160 (22%) | 73 (10%) | 74 (11%) | 117 (18%) | 117 (18%) |
| control | 70 (10%) | 104 (14%) |  |  |  |  |
| length |  |  | 174 (25%) | 176 (25%) |  |  |
| money |  | 91 (13%) |  |  |  |  |
| price | 373 (52%) |  | 271 (39%) | 266 (38%) |  |  |
| race |  | 2 (0%) |  | 54 (8%) |  | 19 (3%) |
| record | 7 (1%) |  | 55 (8%) |  | 19 (3%) |  |
| risk | 98 (14%) | 135 (19%) | 129 (18%) | 131 (19%) | 448 (70%) | 448 (70%) |
| roster |  |  |  |  | 58 (9%) | 58 (9%) |
| talent |  | 226 (31%) |  |  |  |  |

Qualifying decisions: trades 712 before, 718 after; signings 702 / 701; Rule 5 642 / 642.

## 4. How often each input is key, and the verdict mix

Trades: how often each input is an accepted key reason (one or two per trade) and how often it is among the two biggest movers.

| Input | Key | In the top two |
|---|---:|---:|
| talent | 285 (40%) | 370 (52%) |
| need | 0 (0%) | 2 (0%) |
| race | 7 (1%) | 22 (3%) |
| control | 152 (21%) | 234 (33%) |
| money | 117 (16%) | 165 (23%) |
| age | 242 (34%) | 345 (48%) |
| risk | 197 (27%) | 298 (42%) |

Signings:

| Input | Key | In the top two |
|---|---:|---:|
| price | 333 (48%) | 455 (65%) |
| need | 0 (0%) | 1 (0%) |
| race | 78 (11%) | 139 (20%) |
| length | 220 (31%) | 255 (36%) |
| age | 118 (17%) | 210 (30%) |
| risk | 206 (29%) | 342 (49%) |

Verdict bars (a 'strong' verdict needs net beyond BOTH the absolute bar and the share of the decision's size):

| | Absolute bar before | Share before | Absolute bar after | Share after |
|---|---:|---:|---:|---:|
| trade | 1.0 | 0.5 | 1.137 | 0.569 |
| fa | 0.75 | 0.3 | 0.699 | 0.28 |
| rule5 | 0.35 | 0.0 | 0.35 | 0.0 |

The shape of the bar (absolute part : share part) is the old design choice; one scale was fitted so that half the qualifying decisions clear it (trades: scale 1.1374, signings 0.9318).

| Verdict mix | Do it | Lean yes | Lean no | Walk away |
|---|---:|---:|---:|---:|
| Trades, old pool | 206 | 160 | 164 | 182 |
| Trades, new grade, old bars | 188 | 188 | 169 | 173 |
| Trades, new grade, new bars | 186 | 190 | 169 | 173 |
| Signings, old pool | 142 | 159 | 214 | 187 |
| Signings, new grade, old bars | 141 | 149 | 202 | 209 |
| Signings, new grade, new bars | 141 | 149 | 202 | 209 |
| Rule 5, old pool | 272 | 370 | 0 | 0 |
| Rule 5, new | 272 | 370 | 0 | 0 |

Signings cannot be made even on the yes/no split without moving the zero point: more signings come out below zero than above it, and a bar only decides strong against lean on each side.

## 5. Fairness: old grade and new grade on the same decisions

The same decisions (qualifying in both pools, graded from the same chair), each grade set beside what really happened (realised surplus, the backtest's measure). The full both-chairs backtest is in `reports/backtest.md`.

| | Decisions | Correlation old | Correlation new | Rank corr. old | Rank corr. new | Yes minus no, old | Yes minus no, new |
|---|---:|---:|---:|---:|---:|---:|---:|
| trade | 626 | 0.236 | 0.261 | 0.182 | 0.206 | +1.95 | +2.38 |
| fa | 701 | 0.354 | 0.350 | 0.259 | 0.256 | +1.60 | +1.61 |
| rule5 | 642 | 0.069 | 0.069 | -0.080 | -0.080 | n/a (no 'no' verdicts) | n/a (no 'no' verdicts) |

Average real result by verdict, trades (same decisions):

| Verdict | Old: decisions | Old: avg real | New: decisions | New: avg real |
|---|---:|---:|---:|---:|
| Do it | 183 | +1.89 | 156 | +2.12 |
| Lean yes | 139 | -0.98 | 165 | -0.33 |
| Lean no | 140 | -0.78 | 155 | -1.05 |
| Walk away | 164 | -1.74 | 150 | -2.00 |

Of these 626 trades, 104 changed verdict (4 by two or more steps).

## 6. What need is worth

The depth-chart story was drawn for 718 of 718 qualifying trades and 701 of 701 signings.

| Trades | 10th pct | 25th | Median | 75th | 90th | Mean |
|---|---:|---:|---:|---:|---:|---:|
| FIT (wins) | -0.116 | -0.046 | +0.000 | +0.048 | +0.165 | +0.015 |
| Need delta = FIT - FIT typical | -0.114 | -0.039 | +0.000 | +0.040 | +0.140 | +0.008 |
| |need delta| / size of deal | +0.000 | +0.002 | +0.009 | +0.022 | +0.040 | +0.016 |

- |need delta| above half a win: 11 of 718 trades; above one win: 0.
- Switching need off changes the verdict of 22 of 718 trades (3.1%) and 14 of 701 signings.
- Need is an accepted key reason in 0 trades and among the top two inputs in 2 (0.3%); for signings 0 and 1.
- Signings: median need delta +0.000, 90th percentile of its size 0.142.
- Why it is small: the roster study measured the depth chart's effect at between a quarter and all of its cost, so it enters at the fitted shares (about a third this season, fading over two more, halved in season). Need shows mostly on the screen (the club strip, who steps in), and enters the number at its measured size.

## 7. Other checks

### Minor leaguers: does the rule for showing one depend on how his career turned out?

Every minor leaguer in a two-club trade from 1 November 1990 on. 'Shown' = no minor-leaguer reason keeps the trade out; 'complete' = his record is complete (`pool.record_gap`). Reaching the majors is read only for this check (`realized.career_pid`). A gap over 3 points would be flagged.

| Period | Reached majors | Shown | Complete | Never did | Shown | Complete | Gap (shown) | Gap (complete) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1990-1994 | 121 | 100.0% | 100.0% | 108 | 99.1% | 99.1% | +0.9 | +0.9 |
| 1995-1999 | 184 | 98.9% | 99.5% | 221 | 97.7% | 98.6% | +1.2 | +0.8 |
| 2000-2004 | 211 | 97.2% | 98.6% | 210 | 96.7% | 97.6% | +0.5 | +1.0 |
| 2005-2009 | 192 | 99.0% | 99.0% | 188 | 97.3% | 97.9% | +1.6 | +1.1 |
| 2010-2014 | 243 | 97.9% | 97.9% | 184 | 98.4% | 98.9% | -0.4 | -1.0 |
| 2015-2019 | 380 | 98.4% | 98.7% | 262 | 98.5% | 98.9% | -0.1 | -0.2 |
| 2020-2024 | 21 | 100.0% | 100.0% | 19 | 100.0% | 100.0% | +0.0 | +0.0 |
| all | 1352 | 98.4% | 98.8% | 1192 | 97.9% | 98.5% | +0.5 | +0.3 |

Flags raised: 0.

### How many trades each minor-leaguer rule touches

| Rule | Trades it applies to | Trades kept out by it alone |
|---|---:|---:|
| minor leaguer before the minor-league record begins | 647 | 95 |
| minor leaguer's record: this season's line leaves out games for another club | 18 | 3 |
| minor leaguer not identified | 10 | 1 |
| minor leaguer traded back within the season | 7 | 1 |
| minor leaguer listed on the wrong side of the trade | 4 | 1 |
| minor leaguer's record: first season under way | 3 | 1 |
| minor leaguer's record: no line on record | 2 | 1 |
| minor leaguer's record: no MLB id | 1 | 0 |
| minor leaguer identified without confirmation | 1 | 0 |

### Why trades are out (all reasons; a trade can have several)

| Reason | Trades |
|---|---:|
| no established player in the deal | 2621 |
| too small | 2574 |
| minor leaguer before the minor-league record begins | 647 |
| cash | 622 |
| veteran contract end not on record | 461 |
| veteran contract length uncertain | 342 |
| one club gave nothing | 149 |
| no_players_one_way | 147 |
| several players to be named | 107 |
| other_consid | 86 |
| odd season (standings not comparable) | 73 |
| multi_team | 46 |
| this-season stats cannot be split at the trade date | 39 |
| too many players | 39 |
| ptbnl_open | 39 |
| season cut short by a stoppage that had not happened yet | 25 |
| minor leaguer's record: this season's line leaves out games for another club | 18 |
| void | 13 |
| minor leaguer not identified | 10 |
| bad_date | 9 |
| minor leaguer traded back within the season | 7 |
| minor leaguer listed on the wrong side of the trade | 4 |
| minor leaguer's record: first season under way | 3 |
| same player on both sides | 2 |
| minor leaguer's record: no line on record | 2 |
| age unknown | 2 |
| one_sided | 2 |
| minor leaguer identified without confirmation | 1 |
| minor leaguer's record: no MLB id | 1 |

### Prospects for veterans: mean net for the club getting the veteran(s), by five-year period

Qualifying trades where one side is only big leaguers and the other only minor leaguers (and at most a player to be named). The pool grades one chair per trade; when that chair is the prospect side, its net is turned round (an approximation: the other club's win values differ). Under the old flat value a veteran side came out ahead in every period; with rated prospects the two sides are close to even.

| Period | Old pool: trades | Old: mean net | New: trades | New: mean net |
|---|---:|---:|---:|---:|
| 1970-1974 | 5 | +3.16 | 0 |  |
| 1975-1979 | 2 | +1.76 | 0 |  |
| 1990-1994 | 4 | +0.71 | 7 | +0.31 |
| 1995-1999 | 7 | +1.60 | 16 | -0.20 |
| 2000-2004 | 7 | +1.33 | 15 | +0.06 |
| 2005-2009 | 6 | +1.24 | 17 | -0.26 |
| 2010-2014 | 6 | +1.76 | 15 | -0.55 |
| 2015-2019 | 8 | +1.20 | 32 | -1.21 |

### Season calendar change

`seasons.season_bounds()` now ends a season on the last day a quarter of the clubs played, so a lone tie-break or make-up game no longer stretches it. Seasons whose last day moved: 1973, 1978, 1980, 1981, 1995, 1998, 1999, 2007, 2008, 2009, 2013, 2018. Regrading the 764 qualifying decisions dated in those seasons or the winter after: largest change in net 0.050 wins (a late-July 2008-09 trade: a day's change in 'games left'), mean 0.0007; verdicts changed 0, key reasons changed 0.

### Seasons cut short (found from the game logs)

- 1972: 155 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.
- 1981: 107 games a club; stopped and resumed; in-season decisions kept out: 1981-04-08 to 1981-08-09.
- 1994: 114 games a club; stopped and never resumed; in-season decisions kept out: 1994-04-03 to 1994-10-02.
- 1995: 144 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.
- 2020: 60 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.

### Same-day moves

Qualifying trades where an earlier move of the same club that day (by the file's time field) was applied before drawing the chart: 2. Trades with other same-day moves the file cannot order: 198 (those are left out of the chart, the old behaviour).

