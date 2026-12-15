# FLEECED: grade v2

_Generated from the built question pool, the pool as it stood before this work (`data/derived/pool_v1.pkl`) and `pipeline/constants.json`. Every number below is computed from the data; nothing is typed in._

## 1. What changed in the logic

The grade still asks one question: how many wins of surplus does this move give my club, using only what was known that morning? Three things are new. **Minor leaguers are rated, not averaged**: each one gets his own dated record (age, level, recent seasons, draft slot) and a rating fitted on every minor leaguer, so a top prospect is no longer worth the same as an organisation filler. **The club's needs count**: the club's depth chart is rebuilt that morning, with the move in and out, and the grade adds what the move does to this roster (a hole filled, a better man blocked) compared with what the same move does for a typical club. **The reasons are the real inputs of a trade**: the talent changing hands, the club's needs, its place in the race, years of control, the money, age and risk. Each is switched off in turn; the one that moves the VERDICT most is the key reason: first an input that carries the verdict across the line between yes and no, then by verdict steps, then by wins (section 9; "price", which was everything at once, is gone for trades). The verdict bars were refitted so the four answers stay about equally common among trades. Trades with a minor leaguer before 1 November 1990 are kept out (no record existed then for most who never made it), and trades during a season that a stoppage was about to cut short are kept out.

## 2. Twelve worked examples (chosen by rule, not by hand)

Rules: the 3 trades where the club's need moved the answer most (largest need delta); the 3 where the minor leaguers' ratings moved it most against the old flat value; the 3 July-August trades by a club with 15-85% playoff odds where the race mattered most; the 3 where the verdict moved two or more steps from the old grade (largest change in net). Names, charts and results are shown here for the analyst; the game shows the cards without names.

### Need moved the answer most

#### 2006-11-08: SDN (winter) - need delta -0.59

- Club that morning: playoff odds 33%, a win worth 1.16 of the average club's.
- Gets: Andrew Brown (RP, age 26, projected 0.2 WAR this season, 6 season(s) of control) value to the club +0.62 wins | what happened: 0.6 WAR over the next 6 season(s), realised +0.45 wins
- Gets: Kevin Kouzmanoff (DH, age 25, projected 0.3 WAR this season, 6 season(s) of control) value to the club +1.31 wins | what happened: 7.3 WAR over the next 6 season(s), realised +6.70 wins
- Gives: Josh Barfield (2B, age 24, projected 2.3 WAR this season, 5 season(s) of control) value to the club +8.91 wins | what happened: -0.5 WAR over the next 5 season(s), realised -3.44 wins
- In: Andrew Brown goes to RP7, ahead of Justin Hampson (projected 0.1 WAR). RP before: 4.2 WAR, rank 3 of 16 (strength); after: 4.3, rank 1 (strength).
- In: Kevin Kouzmanoff goes to bench.
- Out: Josh Barfield leaves 2B. 2B before: 2.3 WAR, rank 3 of 16 (strength); after: 0.0, rank 16 (weakness).
- Need: FIT -0.35 wins for this club against +0.24 for the typical club (need delta -0.59).
- Deltas (wins; positive pushed toward yes): talent -10.36, need -0.59, race -0.71, control -1.57, money +2.41, age -3.07, risk +4.90
- Verdict: old Walk away (net -6.98, key price/risk); new **Walk away** (net -7.33, key talent). What-if: without talent -> Lean yes, without age -> Lean no

What happened (kept apart from the grade): realised +10.59 wins for this club.

#### 2016-12-07: WAS (winter) - need delta +0.50

- Club that morning: playoff odds 54%, a win worth 1.22 of the average club's.
- Gets: Adam Eaton (CF, age 28, projected 4.4 WAR this season, 3 season(s) of control) value to the club +8.52 wins | what happened: 3.4 WAR over the next 3 season(s), realised -0.93 wins
- Gives: Lucas Giolito (SP, age 22, projected 0.3 WAR this season, 6 season(s) of control) value to the club +1.52 wins | what happened: 11.2 WAR over the next 6 season(s), realised +10.37 wins
- Gives: Reynaldo Lopez (SP, age 23, projected 0.4 WAR this season, 6 season(s) of control) value to the club +1.89 wins | what happened: 5.2 WAR over the next 6 season(s), realised +3.33 wins
- Gives: Dane Dunning (minor leaguer, pitcher, age 21, top level Short-season A in 2016; rated 2.85 WAR over six seasons, 63% chance to arrive; the usual player of his kind 0.33) value to the club +1.49 wins | what happened: 3.9 WAR over the next 5 season(s), realised +2.11 wins
- In: Adam Eaton goes to RF, ahead of Bryce Harper (projected 4.1 WAR). RF before: 4.1 WAR, rank 1 of 15 (strength); after: 4.4, rank 1 (strength).
- Out: Lucas Giolito leaves spare starter 7.
- Out: Reynaldo Lopez leaves spare starter 6.
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need: FIT -0.04 wins for this club against -0.54 for the typical club (need delta +0.50).
- Deltas (wins; positive pushed toward yes): talent +15.91, need +0.50, race +1.22, control -1.12, money -2.84, age -1.74, risk -4.13
- Verdict: old Do it (net +4.53, key price); new **Lean yes** (net +3.58, key talent). What-if: without talent -> Walk away, without money -> Do it, without age -> Do it, without risk -> Do it

What happened (kept apart from the grade): realised -16.73 wins for this club.

#### 1972-11-27: CLE (winter) - need delta -0.41

- Club that morning: playoff odds 6%, a win worth 0.70 of the average club's.
- Gets: John Ellis (1B, age 24, projected 0.8 WAR this season, 7 season(s) of control) value to the club +4.48 wins | what happened: 3.7 WAR over the next 7 season(s), realised +2.66 wins
- Gets: Jerry Kenney (3B, age 28, projected 1.2 WAR this season, 7 season(s) of control) value to the club +3.87 wins | what happened: 0.2 WAR over the next 7 season(s), realised +0.16 wins
- Gets: Charlie Spikes (RF, age 22, projected 0.3 WAR this season, 7 season(s) of control) value to the club +2.51 wins | what happened: 0.8 WAR over the next 7 season(s), realised +0.64 wins
- Gets: Rusty Torres (RF, age 24, projected 0.4 WAR this season, 7 season(s) of control) value to the club +3.12 wins | what happened: -0.2 WAR over the next 7 season(s), realised -0.23 wins
- Gives: Graig Nettles (3B, age 28, projected 4.6 WAR this season, 7 season(s) of control) value to the club +15.83 wins | what happened: 37.0 WAR over the next 7 season(s), realised +25.58 wins
- Gives: Jerry Moses (C, age 26, projected 0.5 WAR this season, 7 season(s) of control) value to the club +2.20 wins | what happened: -0.1 WAR over the next 7 season(s), realised -0.11 wins
- In: John Ellis goes to DH, ahead of Jerry Moses (projected 0.5 WAR). C before: 2.6 WAR, rank 4 of 12; after: 2.6, rank 4.
- In: Jerry Kenney goes to 3B, ahead of Graig Nettles (projected 4.6 WAR). SS before: 1.5 WAR, rank 5 of 12; after: 1.5, rank 5.
- In: Charlie Spikes goes to RF third string. RF before: 2.2 WAR, rank 4 of 12; after: 2.2, rank 4.
- In: Rusty Torres goes to 1B backup, ahead of Walt Williams (projected 0.3 WAR). RF before: 2.2 WAR, rank 4 of 12; after: 2.2, rank 4.
- Out: Graig Nettles leaves 3B; next up Jerry Kenney (projected 1.2 WAR). 3B before: 4.6 WAR, rank 2 of 12 (strength); after: 1.2, rank 10 (weakness).
- Out: Jerry Moses leaves DH; next up John Ellis (projected 0.8 WAR). C before: 2.6 WAR, rank 4 of 12; after: 2.6, rank 4.
- Need: FIT -0.31 wins for this club against +0.10 for the typical club (need delta -0.41).
- Deltas (wins; positive pushed toward yes): talent -19.65, need -0.41, race +1.24, control -0.45, money +0.00, age +7.63, risk +4.24
- Verdict: old Lean no (net -4.05, key price/age); new **Lean no** (net -4.36, key talent). What-if: without talent -> Do it, without age -> Walk away

What happened (kept apart from the grade): realised -22.24 wins for this club.

### Prospect ratings moved it most

#### 2010-12-06: SDN (winter) - rating shift +3.70 wins against the flat value

- Club that morning: playoff odds 32%, a win worth 1.15 of the average club's.
- Gets: Casey Kelly (minor leaguer, pitcher, age 21, top level Double-A in 2010; rated 3.11 WAR over six seasons, 75% chance to arrive; the usual player of his kind 0.49) value to the club +1.77 wins | what happened: -1.4 WAR over the next 4 season(s), realised -0.88 wins
- Gets: Anthony Rizzo (minor leaguer, hitter, age 21, top level Double-A in 2010; rated 2.88 WAR over six seasons, 75% chance to arrive; the usual player of his kind 0.42) value to the club +1.67 wins | what happened: 22.2 WAR over the next 6 season(s), realised +12.68 wins
- Gets: Rey Fuentes (minor leaguer, hitter, age 19, top level Single-A in 2010; rated 3.67 WAR over six seasons, 74% chance to arrive; the usual player of his kind 0.24) value to the club +1.95 wins | what happened: -0.6 WAR over the next 3 season(s), realised -0.33 wins
- Gets: a player to be named value to the club +0.55 wins | what happened: -0.3 WAR over the next 1 season(s), realised -0.22 wins
- Gives: Adrian Gonzalez (1B, age 29, projected 3.7 WAR this season, 1 season(s) of control) value to the club +2.19 wins | what happened: 6.9 WAR over the next 1 season(s), realised +5.93 wins
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: Adrian Gonzalez leaves 1B; next up Will Venable (projected 1.6 WAR). 1B before: 3.7 WAR, rank 3 of 16 (strength); after: 1.5, rank 7.
- Need: FIT -0.04 wins for this club against +0.14 for the typical club (need delta -0.19).
- Deltas (wins; positive pushed toward yes): talent +2.62, need -0.19, race -0.28, control +2.82, money -0.01, age +3.42, risk -1.27
- Verdict: old Lean yes (net +0.05, key price/control) [was not a question]; new **Do it** (net +3.71, key age/control). What-if: without talent -> Lean yes, without control -> Lean yes, without age -> Lean yes

What happened (kept apart from the grade): realised +5.31 wins for this club.

#### 2011-12-17: CIN (winter) - rating shift -3.56 wins against the flat value

- Club that morning: playoff odds 32%, a win worth 1.07 of the average club's.
- Gets: Mat Latos (SP, age 24, projected 1.9 WAR this season, 4 season(s) of control) value to the club +4.91 wins | what happened: 7.9 WAR over the next 4 season(s), realised +5.72 wins
- Gives: Yonder Alonso (LF, age 25, projected 0.4 WAR this season, 5 season(s) of control) value to the club +1.63 wins | what happened: 5.6 WAR over the next 5 season(s), realised +4.51 wins
- Gives: Edinson Volquez (SP, age 28, projected 0.1 WAR this season, 3 season(s) of control) value to the club +0.21 wins | what happened: 0.5 WAR over the next 3 season(s), realised +0.29 wins
- Gives: Brad Boxberger (minor leaguer, pitcher, age 23, top level Triple-A in 2011; rated 3.39 WAR over six seasons, 82% chance to arrive; the usual player of his kind 0.57) value to the club +1.99 wins | what happened: 2.5 WAR over the next 6 season(s), realised +1.54 wins
- Gives: Yasmani Grandal (minor leaguer, hitter, age 23, top level Double-A in 2011; rated 4.65 WAR over six seasons, 91% chance to arrive; the usual player of his kind 0.43) value to the club +2.68 wins | what happened: 10.9 WAR over the next 6 season(s), realised +6.66 wins
- In: Mat Latos goes to SP1, ahead of Bronson Arroyo (projected 0.5 WAR).
- Out: Yonder Alonso leaves LF backup; next up Dave Sappelt (projected 0.4 WAR). LF before: 1.3 WAR, rank 9 of 16; after: 1.3, rank 9.
- Out: Edinson Volquez leaves spare starter 6.
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need: FIT +0.34 wins for this club against +0.09 for the typical club (need delta +0.25).
- Deltas (wins; positive pushed toward yes): talent +1.54, need +0.25, race +0.07, control +0.24, money +0.17, age -1.27, risk +0.85
- Verdict: old Lean yes (net +1.97, key price); new **Lean no** (net -1.26, key age). What-if: without age -> Lean yes

What happened (kept apart from the grade): realised -7.28 wins for this club.

#### 2015-12-09: ATL (winter) - rating shift +3.50 wins against the flat value

- Club that morning: playoff odds 13%, a win worth 0.78 of the average club's.
- Gets: Ender Inciarte (CF, age 25, projected 4.0 WAR this season, 5 season(s) of control) value to the club +10.33 wins | what happened: 9.7 WAR over the next 5 season(s), realised +2.74 wins
- Gets: Aaron Blair (minor leaguer, pitcher, age 23, top level Triple-A in 2015; rated 3.62 WAR over six seasons, 84% chance to arrive; the usual player of his kind 0.52) value to the club +1.86 wins | what happened: -2.0 WAR over the next 2 season(s), realised -1.17 wins
- Gets: Dansby Swanson (minor leaguer, hitter, age 21, top level Short-season A in 2015; rated 4.90 WAR over six seasons, 91% chance to arrive; the usual player of his kind 0.27) value to the club +2.35 wins | what happened: 9.3 WAR over the next 6 season(s), realised +7.36 wins
- Gives: Shelby Miller (SP, age 25, projected 2.6 WAR this season, 3 season(s) of control) value to the club +3.14 wins | what happened: -1.2 WAR over the next 3 season(s), realised -3.61 wins
- Gives: Gabe Speier (minor leaguer, pitcher, age 20, top level Single-A in 2015; rated 0.42 WAR over six seasons, 35% chance to arrive; the usual player of his kind 0.33) value to the club +0.19 wins | what happened: 1.1 WAR over the next 5 season(s), realised +0.32 wins
- In: Ender Inciarte goes to LF, ahead of Joey Terdoslavich (projected 0.1 WAR). RF before: 0.9 WAR, rank 11 of 15; after: 0.9, rank 11.
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: Shelby Miller leaves SP1; next up Bud Norris (projected 0.3 WAR).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need withheld: another move by the club the same day that the file cannot order (the chart's own fit would have been -0.05 wins of projection); need is the typical club's.
- Need: FIT -0.40 wins for this club against -0.40 for the typical club (need delta +0.00).
- Deltas (wins; positive pushed toward yes): talent +5.83, need +0.00, race -1.17, control +2.53, money -3.02, age +2.87, risk -4.39
- Verdict: old Do it (net +7.71, key price); new **Do it** (net +10.81, key talent). What-if: without talent -> Lean yes

What happened (kept apart from the grade): realised +12.23 wins for this club.

### Deadline deals by a club in a race

#### 1993-07-31: TOR (in season) - race delta +2.26

- Club that morning: playoff odds 46%, a win worth 2.50 of the average club's.
- Gets: Rickey Henderson (LF, age 34, projected 1.7 WAR this season, 1 season(s) of control) value to the club +3.59 wins | what happened: 0.5 WAR over the next 1 season(s), realised +0.68 wins
- Gives: Steve Karsay (minor leaguer, pitcher, age 21, top level Single-A in 1991; rated 1.40 WAR over six seasons, 64% chance to arrive; the usual player of his kind 0.16) value to the club +0.77 wins | what happened: 6.6 WAR over the next 6 season(s), realised +4.86 wins
- Gives: a player to be named value to the club +0.59 wins | what happened: -0.7 WAR over the next 2 season(s), realised -0.40 wins
- In: Rickey Henderson goes to LF, ahead of Turner Ward (projected 0.1 WAR). LF before: 0.1 WAR, rank 13 of 14; after: 1.7, rank 2 (strength).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need: FIT -0.01 wins for this club against -0.14 for the typical club (need delta +0.13).
- Deltas (wins; positive pushed toward yes): talent +2.09, need +0.13, race +2.26, control -4.26, money -0.00, age -0.79, risk -0.83
- Verdict: old Do it (net +2.42, key price); new **Do it** (net +2.21, key race). What-if: without talent -> Lean yes, without need -> Lean yes, without race -> Lean no

What happened (kept apart from the grade): realised -3.79 wins for this club.

#### 1995-07-28: NYA (in season) - race delta +1.55

- Club that morning: playoff odds 38%, a win worth 1.75 of the average club's.
- Gets: David Cone (SP, age 32, projected 2.2 WAR this season, 1 season(s) of control) value to the club +2.04 wins | what happened: 2.6 WAR over the next 1 season(s), realised +3.42 wins
- Gives: Marty Janzen (minor leaguer, pitcher, age 22, top level Single-A in 1994; rated 0.84 WAR over six seasons, 47% chance to arrive; the usual player of his kind 0.17) value to the club +0.44 wins | what happened: -0.5 WAR over the next 2 season(s), realised -0.41 wins
- Gives: Jason Jarvis (minor leaguer, pitcher, age 21, top level Short-season A in 1994; rated 1.32 WAR over six seasons, 55% chance to arrive; the usual player of his kind 0.17) value to the club +0.67 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- Gives: Mike Gordon (minor leaguer, pitcher, age 22, top level Single-A in 1994; rated 0.40 WAR over six seasons, 42% chance to arrive; the usual player of his kind 0.17) value to the club +0.19 wins | what happened: 0.0 WAR over the next 0 season(s), realised +0.00 wins
- In: David Cone goes to SP1, ahead of Jimmy Key (projected 1.5 WAR).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need withheld: another move by the club the same day that the file cannot order (the chart's own fit would have been +0.00 wins of projection); need is the typical club's.
- Need: FIT +0.00 wins for this club against +0.00 for the typical club (need delta +0.00).
- Deltas (wins; positive pushed toward yes): talent +2.37, need +0.00, race +1.55, control -0.77, money -1.25, age -0.38, risk +0.48
- Verdict: old Lean yes (net +0.47, key price/record) [was not a question]; new **Lean yes** (net +0.74, key talent). What-if: without talent -> Walk away, without race -> Lean no, without control -> Do it, without money -> Do it

What happened (kept apart from the grade): realised +3.83 wins for this club.

#### 2012-07-23: DET (in season) - race delta +1.51

- Club that morning: playoff odds 64%, a win worth 1.95 of the average club's.
- Gets: Omar Infante (2B, age 30, projected 0.7 WAR this season, 2 season(s) of control) value to the club +2.46 wins | what happened: 3.4 WAR over the next 2 season(s), realised +3.41 wins
- Gets: Anibal Sanchez (SP, age 28, projected 0.8 WAR this season, 2 season(s) of control) value to the club +2.20 wins | what happened: 7.4 WAR over the next 2 season(s), realised +7.63 wins
- Gives: Rob Brantly (minor leaguer, hitter, age 23, top level High-A in 2011; rated 2.23 WAR over six seasons, 95% chance to arrive; the usual player of his kind 0.42) value to the club +1.32 wins | what happened: -1.3 WAR over the next 5 season(s), realised -0.65 wins
- Gives: Jacob Turner (SP, age 21, projected 0.1 WAR this season, 7 season(s) of control) value to the club +1.55 wins | what happened: -2.0 WAR over the next 7 season(s), realised -1.32 wins
- Gives: Brian Flynn (minor leaguer, pitcher, age 22, top level Single-A in 2011; rated 0.83 WAR over six seasons, 52% chance to arrive; the usual player of his kind 0.33) value to the club +0.41 wins | what happened: 1.1 WAR over the next 6 season(s), realised +0.38 wins
- In: Omar Infante goes to 2B, ahead of Ramon Santiago (projected 0.5 WAR). 2B before: 0.5 WAR, rank 10 of 14; after: 0.8, rank 6.
- In: Anibal Sanchez goes to SP3, ahead of Jacob Turner (projected 0.1 WAR).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: Jacob Turner leaves SP5; next up Anibal Sanchez (projected 0.8 WAR).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need: FIT -0.05 wins for this club against -0.09 for the typical club (need delta +0.04).
- Deltas (wins; positive pushed toward yes): talent +5.88, need +0.04, race +1.51, control -2.19, money -0.87, age -2.10, risk -2.38
- Verdict: old Do it (net +1.96, key price); new **Lean yes** (net +1.33, key talent). What-if: without talent -> Walk away, without race -> Lean no, without control -> Do it, without money -> Do it, without age -> Do it, without risk -> Do it

What happened (kept apart from the grade): realised +12.63 wins for this club.

### Verdict moved two or more steps

#### 2002-06-27: CLE (in season) - old net -1.83, new +0.53

- Club that morning: playoff odds 7%, a win worth 0.79 of the average club's.
- Gets: Lee Stevens (1B, age 34, projected 0.0 WAR this season, 1 season(s) of control) value to the club -0.51 wins | what happened: 0.3 WAR over the next 1 season(s), realised -0.25 wins
- Gets: Brandon Phillips (minor leaguer, hitter, age 20, top level Double-A in 2001; rated 3.25 WAR over six seasons, 86% chance to arrive; the usual player of his kind 0.27) value to the club +1.79 wins | what happened: 4.0 WAR over the next 6 season(s), realised +1.88 wins
- Gets: Cliff Lee (minor leaguer, pitcher, age 23, top level High-A in 2001; rated 1.55 WAR over six seasons, 74% chance to arrive; the usual player of his kind 0.24) value to the club +0.83 wins | what happened: 4.9 WAR over the next 6 season(s), realised +2.92 wins
- Gets: Grady Sizemore (minor leaguer, hitter, age 19, top level Single-A in 2001; rated 2.91 WAR over six seasons, 77% chance to arrive; the usual player of his kind 0.17) value to the club +1.43 wins | what happened: 27.9 WAR over the next 6 season(s), realised +14.39 wins
- Gives: Bartolo Colon (SP, age 29, projected 2.0 WAR this season, 2 season(s) of control) value to the club +2.32 wins | what happened: 7.2 WAR over the next 2 season(s), realised +4.02 wins
- Gives: Tim Drew (SP, age 23, projected 0.1 WAR this season, 6 season(s) of control) value to the club +0.66 wins | what happened: -0.7 WAR over the next 6 season(s), realised -0.90 wins
- In: Lee Stevens goes to 1B backup. 1B before: 2.0 WAR, rank 2 of 14 (strength); after: 2.0, rank 2 (strength).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: Bartolo Colon leaves SP1; next up Jaret Wright (projected 0.2 WAR).
- Out: Tim Drew leaves spare starter 8 (he held no regular place: idle or no real time).
- Need: FIT -0.02 wins for this club against -0.01 for the typical club (need delta -0.01).
- Deltas (wins; positive pushed toward yes): talent +4.21, need -0.01, race +0.33, control +2.65, money +0.80, age +1.85, risk -1.16
- Verdict: old Walk away (net -1.83, key price); new **Lean yes** (net +0.53, key talent). What-if: without talent -> Walk away, without control -> Walk away, without money -> Lean no, without age -> Lean no

What happened (kept apart from the grade): realised +15.83 wins for this club.

#### 2017-12-14: OAK (winter) - old net +1.28, new -1.08

- Club that morning: playoff odds 16%, a win worth 0.85 of the average club's.
- Gets: Stephen Piscotty (RF, age 27, projected 1.2 WAR this season, 4 season(s) of control) value to the club +2.33 wins | what happened: 3.4 WAR over the next 4 season(s), realised +1.84 wins
- Gives: Max Schrock (minor leaguer, hitter, age 23, top level Double-A in 2017; rated 3.97 WAR over six seasons, 75% chance to arrive; the usual player of his kind 0.40) value to the club +2.07 wins | what happened: -0.2 WAR over the next 3 season(s), realised -0.06 wins
- Gives: Yairo Munoz (minor leaguer, hitter, age 22, top level Triple-A in 2017; rated 2.41 WAR over six seasons, 84% chance to arrive; the usual player of his kind 0.45) value to the club +1.29 wins | what happened: 0.1 WAR over the next 5 season(s), realised +0.68 wins
- In: Stephen Piscotty goes to RF, ahead of Matt Joyce (projected 0.9 WAR). RF before: 0.9 WAR, rank 11 of 15; after: 1.2, rank 9.
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Need: FIT -0.05 wins for this club against -0.07 for the typical club (need delta +0.03).
- Deltas (wins; positive pushed toward yes): talent -3.85, need +0.03, race -0.11, control +0.29, money +0.12, age -1.49, risk +0.39
- Verdict: old Do it (net +1.28, key price); new **Lean no** (net -1.08, key talent). What-if: without talent -> Do it, without age -> Lean yes

What happened (kept apart from the grade): realised +1.22 wins for this club.

#### 2010-12-06: TOR (winter) - old net -1.46, new +0.48

- Club that morning: playoff odds 25%, a win worth 1.05 of the average club's.
- Gets: Brett Lawrie (minor leaguer, hitter, age 20, top level Double-A in 2010; rated 4.43 WAR over six seasons, 89% chance to arrive; the usual player of his kind 0.42) value to the club +2.53 wins | what happened: 15.6 WAR over the next 6 season(s), realised +10.18 wins
- Gives: Shaun Marcum (SP, age 29, projected 1.9 WAR this season, 2 season(s) of control) value to the club +2.01 wins | what happened: 4.5 WAR over the next 2 season(s), realised +2.93 wins
- In: the minor leaguer, not on the big-league card this season (not yet expected in the majors).
- Out: Shaun Marcum leaves SP2; next up Jesse Litsch (projected 0.4 WAR).
- Need: FIT -0.04 wins for this club against -0.04 for the typical club (need delta +0.00).
- Deltas (wins; positive pushed toward yes): talent +1.92, need +0.00, race -0.09, control +0.58, money +0.75, age +1.58, risk +0.21
- Verdict: old Walk away (net -1.46, key price); new **Lean yes** (net +0.48, key talent/age). What-if: without talent -> Lean no, without control -> Lean no, without money -> Lean no, without age -> Lean no

What happened (kept apart from the grade): realised +7.25 wins for this club.

## 3. The key reason, before and after

Share of qualifying decisions whose first key reason is each input (old pool on the left of each pair).

| Input | Trades before | Trades after | Signings before | Signings after | Rule 5 before | Rule 5 after |
|---|---:|---:|---:|---:|---:|---:|
| age | 164 (23%) | 192 (27%) | 73 (10%) | 67 (10%) | 117 (18%) | 194 (30%) |
| control | 70 (10%) | 96 (13%) |  |  |  |  |
| length |  |  | 174 (25%) | 174 (25%) |  |  |
| money |  | 49 (7%) |  |  |  |  |
| need |  | 1 (0%) |  |  |  |  |
| price | 373 (52%) |  | 271 (39%) | 322 (46%) |  |  |
| race |  | 17 (2%) |  | 60 (9%) |  | 155 (24%) |
| record | 7 (1%) |  | 55 (8%) |  | 19 (3%) |  |
| risk | 98 (14%) | 74 (10%) | 129 (18%) | 78 (11%) | 448 (70%) | 266 (41%) |
| roster |  |  |  |  | 58 (9%) | 27 (4%) |
| talent |  | 287 (40%) |  |  |  |  |

Qualifying decisions: trades 712 before, 716 after; signings 702 / 701; Rule 5 642 / 642.

## 4. How often each input is key, and the verdict mix

Trades: how often each input is an accepted key reason (one or two per trade) and how often it is among the two biggest movers.

| Input | Key | In the top two |
|---|---:|---:|
| talent | 311 (43%) | 490 (68%) |
| need | 1 (0%) | 0 (0%) |
| race | 21 (3%) | 10 (1%) |
| control | 132 (18%) | 212 (30%) |
| money | 56 (8%) | 148 (21%) |
| age | 246 (34%) | 308 (43%) |
| risk | 95 (13%) | 264 (37%) |

Signings:

| Input | Key | In the top two |
|---|---:|---:|
| price | 345 (49%) | 457 (65%) |
| need | 0 (0%) | 1 (0%) |
| race | 82 (12%) | 138 (20%) |
| length | 205 (29%) | 254 (36%) |
| age | 91 (13%) | 210 (30%) |
| risk | 95 (14%) | 342 (49%) |

Verdict bars (a 'strong' verdict needs net beyond BOTH the absolute bar and the share of the decision's size):

| | Absolute bar before | Share before | Absolute bar after | Share after |
|---|---:|---:|---:|---:|
| trade | 1.0 | 0.5 | 1.129 | 0.564 |
| fa | 0.75 | 0.3 | 0.699 | 0.28 |
| rule5 | 0.35 | 0.0 | 0.35 | 0.0 |

The shape of the bar (absolute part : share part) is the old design choice; one scale was fitted so that half the qualifying decisions clear it (trades: scale 1.1289, signings 0.9318).

| Verdict mix | Do it | Lean yes | Lean no | Walk away |
|---|---:|---:|---:|---:|
| Trades, old pool | 206 | 160 | 164 | 182 |
| Trades, new grade, the bars before (left of the table above) | 211 | 163 | 156 | 186 |
| Trades, new grade, new bars | 187 | 187 | 171 | 171 |
| Signings, old pool | 142 | 159 | 214 | 187 |
| Signings, new grade, the bars before | 131 | 158 | 221 | 191 |
| Signings, new grade, new bars | 141 | 148 | 203 | 209 |
| Rule 5, old pool | 272 | 370 | 0 | 0 |
| Rule 5, new | 272 | 370 | 0 | 0 |

Signings cannot be made even on the yes/no split without moving the zero point: more signings come out below zero than above it, and a bar only decides strong against lean on each side.

## 5. Fairness: old grade and new grade on the same decisions

The same decisions (qualifying in both pools, graded from the same chair), each grade set beside what really happened (realised surplus, the backtest's measure). The full both-chairs backtest is in `reports/backtest.md`.

| | Decisions | Correlation old | Correlation new | Rank corr. old | Rank corr. new | Yes minus no, old | Yes minus no, new |
|---|---:|---:|---:|---:|---:|---:|---:|
| trade | 626 | 0.236 | 0.260 | 0.182 | 0.208 | +1.95 | +2.32 |
| fa | 701 | 0.354 | 0.347 | 0.259 | 0.255 | +1.60 | +1.57 |
| rule5 | 642 | 0.069 | 0.069 | -0.080 | -0.080 | n/a (no 'no' verdicts) | n/a (no 'no' verdicts) |

Average real result by verdict, trades (same decisions):

| Verdict | Old: decisions | Old: avg real | New: decisions | New: avg real |
|---|---:|---:|---:|---:|
| Do it | 183 | +1.89 | 159 | +2.07 |
| Lean yes | 139 | -0.98 | 161 | -0.39 |
| Lean no | 140 | -0.78 | 158 | -1.01 |
| Walk away | 164 | -1.74 | 148 | -1.99 |

Of these 626 trades, 98 changed verdict (4 by two or more steps).

## 6. What need is worth

The depth-chart story was drawn for 716 of 716 qualifying trades and 701 of 701 signings.

| Trades | 10th pct | 25th | Median | 75th | 90th | Mean |
|---|---:|---:|---:|---:|---:|---:|
| FIT (wins) | -0.113 | -0.043 | +0.000 | +0.041 | +0.159 | +0.015 |
| Need delta = FIT - FIT typical | -0.068 | -0.012 | +0.000 | +0.019 | +0.073 | +0.002 |
| |need delta| / size of deal | +0.000 | +0.000 | +0.004 | +0.011 | +0.027 | +0.009 |

- |need delta| above half a win: 2 of 716 trades; above one win: 0.
- Switching need off changes the verdict of 17 of 716 trades (2.4%) and 11 of 701 signings.
- Need is an accepted key reason in 1 trades and among the top two inputs in 0 (0.0%); for signings 0 and 1.
- Signings: median need delta +0.000, 90th percentile of its size 0.113.
- Why it is small: the roster study measured the depth chart's effect at between a quarter and all of its cost, so it enters at the fitted shares of the chart's figure for hitters: 0.70 / 0.56 / 0.44 in winter (this season, next, the one after) and 0.35 / 0.28 / 0.22 in season (in-season share 0.5); pitchers 0 (the record cannot show a cost of crowding a staff, so a pitcher carries no need term). Need shows mostly on the screen (the club strip, who steps in), and enters the number at its measured size.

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
| minor leaguer identified without confirmation | 1 | 0 |
| minor leaguer's record: no MLB id | 1 | 0 |

### Why trades are out (all reasons; a trade can have several)

| Reason | Trades |
|---|---:|
| no established player in the deal | 2621 |
| too small | 2577 |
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
| ptbnl_open | 39 |
| this-season stats cannot be split at the trade date | 39 |
| too many players | 39 |
| season cut short by a stoppage that had not happened yet | 25 |
| minor leaguer's record: this season's line leaves out games for another club | 18 |
| void | 13 |
| minor leaguer not identified | 10 |
| bad_date | 9 |
| minor leaguer traded back within the season | 7 |
| minor leaguer listed on the wrong side of the trade | 4 |
| minor leaguer's record: first season under way | 3 |
| age unknown | 2 |
| minor leaguer's record: no line on record | 2 |
| one_sided | 2 |
| same player on both sides | 2 |
| minor leaguer identified without confirmation | 1 |
| minor leaguer's record: no MLB id | 1 |

### Prospects for veterans: mean net for the club getting the veteran(s), by five-year period

Qualifying trades where one side is only big leaguers and the other only minor leaguers (and at most a player to be named). The pool grades one chair per trade; when that chair is the prospect side, its net is turned round (an approximation: the other club's win values differ). Old pool: the veteran side ahead in 8 of 8 periods (+0.71 to +3.16). New grade: ahead in 2 of 6 (-1.07 to +0.32).

| Period | Old pool: trades | Old: mean net | New: trades | New: mean net |
|---|---:|---:|---:|---:|
| 1970-1974 | 5 | +3.16 | 0 |  |
| 1975-1979 | 2 | +1.76 | 0 |  |
| 1990-1994 | 4 | +0.71 | 7 | +0.32 |
| 1995-1999 | 7 | +1.60 | 15 | -0.17 |
| 2000-2004 | 7 | +1.33 | 15 | +0.04 |
| 2005-2009 | 6 | +1.24 | 17 | -0.27 |
| 2010-2014 | 6 | +1.76 | 15 | -0.57 |
| 2015-2019 | 8 | +1.20 | 31 | -1.07 |

Share of those trades graded yes (Do it or Lean yes) for the chair in the question, by which side that chair is on (old pool and new grade):

| Period | Prospect side: trades | old yes | new yes | Veteran side: trades | old yes | new yes |
|---|---:|---:|---:|---:|---:|---:|
| 1970-1974 | 5 / 0 | 0% | - | 0 / 0 | - | - |
| 1975-1979 | 0 / 0 | - | - | 2 / 0 | 100% | - |
| 1990-1994 | 2 / 4 | 50% | 75% | 2 / 3 | 100% | 67% |
| 1995-1999 | 2 / 8 | 0% | 88% | 5 / 7 | 100% | 71% |
| 2000-2004 | 2 / 6 | 0% | 67% | 5 / 9 | 80% | 56% |
| 2005-2009 | 3 / 7 | 0% | 57% | 3 / 10 | 100% | 60% |
| 2010-2014 | 3 / 7 | 0% | 71% | 3 / 8 | 100% | 38% |
| 2015-2019 | 3 / 16 | 0% | 88% | 5 / 15 | 80% | 27% |

### Season calendar change

`seasons.season_bounds()` now ends a season on the last day a quarter of the clubs played, so a lone tie-break or make-up game no longer stretches it. Seasons whose last day moved: 1973, 1978, 1980, 1981, 1995, 1998, 1999, 2007, 2008, 2009, 2013, 2018. Regrading the 763 qualifying decisions dated in those seasons or the winter after: largest change in net 0.050 wins (a late-July 2008-09 trade: a day's change in 'games left'), mean 0.0007; verdicts changed 0, key reasons changed 0.

### Seasons cut short (found from the game logs)

- 1972: 155 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.
- 1981: 107 games a club; stopped and resumed; in-season decisions kept out: 1981-04-08 to 1981-08-09.
- 1994: 114 games a club; stopped and never resumed; in-season decisions kept out: 1994-04-03 to 1994-10-02.
- 1995: 144 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.
- 2020: 60 games a club; began late, shorter schedule known from Opening Day; in-season decisions kept out: none.

### Same-day moves

Qualifying trades where an earlier move of the same club that day (by the file's time field) was applied before drawing the chart: 2. Trades with other same-day moves the file cannot order: 198 (when one of them moves a big-league hitter, need is withheld: section 8).

## 8. What the independent review found, and what was changed

An independent reviewer tried to break grade v2. The arithmetic and the wall held. These were fixed; the numbers compare the pool as the review found it with the pool now.

**A newcomer always took the starting job in season.** The chart gave a man arriving in the move the job at his own position whoever was there (a backup catcher 'displacing' Thurman Munson). Now he takes it only if he projects within `newcomer_margin` = 0.0 wins of the man who has been starting there. The margin was fitted on who really started: every in-season trade that brought a hitter, 1970-2019, the chart's first-string man at the newcomer's position against the man who started most there over the club's next thirty games.

| Rule | Cases | Chart right | Newcomer made first string | Newcomer really started most |
|---|---:|---:|---:|---:|
| margin -1.0 | 1669 | 53.9% | 2.3% | 27.7% |
| margin -0.5 | 1669 | 56.7% | 6.8% | 27.7% |
| margin -0.25 | 1669 | 58.8% | 12.8% | 27.7% |
| margin 0.0 | 1669 | 59.0% | 27.4% | 27.7% |
| margin 0.25 | 1669 | 55.5% | 48.4% | 27.7% |
| margin 0.5 | 1669 | 50.8% | 61.9% | 27.7% |
| margin 0.75 | 1669 | 48.1% | 69.1% | 27.7% |
| margin 1.0 | 1669 | 45.0% | 75.2% | 27.7% |
| margin 1.5 | 1669 | 41.5% | 80.3% | 27.7% |
| always takes the job (the old rule) | 1669 | 37.0% | 87.5% | 27.7% |

In qualifying trades, big-league hitters added in season and made first string: 138 of 153 before, 76 of 153 now. Added hitters made first string over a man projected 0.25 wins or more better: 46 before, 13 now (any that remain are winter moves where the chart moved the better man to another position, or a newcomer within the margin).

**A hurt or benched regular leaving was booked as 'need'.** A departing hitter who held no regular place on his club's card (idle in season, or no real time last season) is a bench man on any club's chart, so the typical club now gets the same discount for him (`hitter_removed_sidelined`: 0.64 per win of his projection, 196 departures in season and 129 in winter) and the other departures are averaged without him. Trades where such a hitter leaves: 30 before with mean need +0.184 wins (largest +0.935); 30 now with mean +0.006 (largest +0.148). The discount itself stays in the club's net, through FIT.

**Minor leaguers were seated on big-league charts.** A minor leaguer is now off the big-league card until the season his rating expects him to arrive (no place, no value, no fit before then), takes no stay-at-home margin, and is never said to take, or lose, a named big leaguer's job. A man in the move is also off the card after his control ends. Minor leaguers holding a regular place in a stored story: 81 of 510 before, 0 of 510 now.

**Another move by the club the same day.** When the club moved a big-league hitter the same day in a move the file cannot order, its chart may miss the move that matters (Seattle signed a shortstop the day it traded one), so need is now the typical club's and the story is marked withheld: 110 of 716 trades and 130 of 701 signings (other same-day moves at all, ordered or not: 198 trades, 223 signings).

**The key reason was not always the hinge.** As reviewed, the key was the input that moved the most wins; a hinge is an input whose switching-off changes the verdict (`Grade.hinges`). The rule for the key was changed after the review (section 9): the first key is now a hinge in 641 of 716 trades, and no single input changes the verdict in the other 75. The write-up should say 'take away X and this is a Walk away' only for a hinge.

**Need as a reason.** Need is an accepted key reason in 0 trades before and 1 now, and in the top two in 1 before and 0 now. This follows the rule the owner set (the key reason is the input that moves the verdict most) and the measured size of roster fit; changing it is the owner's decision. Pitchers carry no need term.

**Rule 5.** Every pick is a yes, yet the key reason pushes toward no in 387 of 642 picks, every input offered pushes toward no (or not at all) in 256, and every input does in 256. The words stage needs its own framing for Rule 5 (the standing reason for yes is that a pick is nearly free) and its check that the mix of reasons does not give the answer away must treat Rule 5 separately.

Verdicts that changed between the reviewed pool and now, among trades qualifying in both: 7.

## 9. Changed by the lead after the review: how the key reason is chosen

The owner's rule: the key reason is the input that moves the verdict most when it is switched off. As first built, that was read as 'moves the most wins'. The review showed what that does: the key reason pulled AGAINST the verdict in nearly half of trades (a 'Do it' whose key reason was the player's age), and in a third of trades switching it off left the verdict where it was. The rule now reads the owner's words literally (`grade.key_factors`): inputs are ordered by whether switching one off carries the verdict across the line between yes and no, then by how many verdict steps it moves, then (only among inputs that move the verdict nowhere) by pushing toward the verdict's own side, then by wins. A second input is accepted when it is close: the same on the first and third tests, moving the verdict if the first does, and at least 75% of the wins.

| | first key pulls against the verdict | first key changes the verdict | first key carries it across yes/no |
|---|---:|---:|---:|
| trades: most wins (as reviewed) | 308 (43%) | 507 (71%) | 253 (35%) |
| trades: moves the verdict most (now) | 53 (7%) | 641 (90%) | 370 (52%) |
| signings: most wins (as reviewed) | 133 (19%) | 547 (78%) | 267 (38%) |
| signings: moves the verdict most (now) | 35 (5%) | 634 (90%) | 358 (51%) |
| Rule 5: most wins (as reviewed) | 641 (100%) | 177 (28%) | 0 (0%) |
| Rule 5: moves the verdict most (now) | 387 (60%) | 205 (32%) | 0 (0%) |

First key reason under each rule (trades):

| input | most wins (as reviewed) | moves the verdict most (now) |
|---|---:|---:|
| talent | 350 (49%) | 287 (40%) |
| need | 0 (0%) | 1 (0%) |
| race | 0 (0%) | 17 (2%) |
| control | 65 (9%) | 96 (13%) |
| money | 61 (9%) | 49 (7%) |
| age | 140 (20%) | 192 (27%) |
| risk | 100 (14%) | 74 (10%) |

Signings: price 266 -> 322, need 0 -> 0, race 54 -> 60, length 176 -> 174, age 74 -> 67, risk 131 -> 78.

Nothing else in a grade changed: nets, verdicts, deltas and what-ifs are the same; the key reason and the chips offered follow from them (`pool.restamp`).

**Could need ever be the reason? Not at any size the roster study supports.** Need for hitters counts at 0.7 of the chart's figure, and half of that for a move made in season (the roster study's range for the first number runs from 0.29 to 1.00; the second is a stated judgment). Both this club's figure and the typical club's are proportional to those shares, so the table below is the stored need times a factor, with every verdict and key reason redone.

| setting | trades: need is the first key | need changes the verdict | verdicts that differ from the game's | median need (wins) | largest | above half a win |
|---|---:|---:|---:|---:|---:|---:|
| as built (0.7 of the chart, 0.5 of that in season) | 1 of 716 | 17 | 0 | 0.016 | 0.59 | 2 |
| top of the study's range (all of it, in season too) | 1 of 716 | 25 | 8 | 0.030 | 0.84 | 5 |
| three times that (beyond anything measured) | 8 of 716 | 57 | 40 | 0.091 | 2.53 | 100 |

Signings, same three settings, need is the first key: 0, 0, 5 of 701.

Why it is small: the roster study measured that a regular pushed to the bench by a newcomer still gave his club about 91% of his projection (136 cases), and the chart's weights say the same (a second-string hitter counts at 0.88 of his projection). Clubs find playing time for good players. So crowding costs little, a typical club loses under a tenth of a win per win of hitter it adds, and a club with a hole gains about that much over the typical club. Pitchers carry no need term at all (the study could not test one). The club's strengths and weaknesses are shown on every question and written into the reasons; they rarely decide the answer, and the game should not say they do.

## 10. Changed by the lead on 15 December: what 'talent switched off' means

Reading the rebuilt questions as a fan, the lead found lopsided trades whose key reason was a side issue: a 36-year-old reliever projected for 0.4 WAR for a centre fielder projected for 1.5 was a Walk away whose key reason came out as the pennant race. The cause was the talent switch. As first built it kept each man's own playing time and gave him only the rate of an average regular of his kind, so a part-timer stayed a part-timer and a reliever a reliever: most of a talent gap survived the switch, talent seldom moved the verdict, and weaker inputs were named instead.

Now (`grade.talent_level`): when both sides hold a big leaguer, switching talent off makes every big leaguer in the deal the same player, worth the deal's average full-season projection, each then following the age path of an average regular of his kind. Only the number of men, their years, pay and ages still differ: 'if the players on both sides were equally good'. When only one side holds a big leaguer there is nobody to equalise him with, and he becomes an average everyday regular (2.0 WAR in a full season). Of the 716 qualifying trades, 605 are of the first kind and 111 of the second. Minor leaguers are treated as before.

Nothing that is graded moved: no net and no verdict changed for any decision. Only which input is named as the key reason: 224 of 716 qualifying trades have a different accepted set, 169 a different first key.

| first key reason (trades) | talent switch as first built | now |
|---|---:|---:|
| talent | 190 (27%) | 287 (40%) |
| need | 2 (0%) | 1 (0%) |
| race | 27 (4%) | 17 (2%) |
| control | 108 (15%) | 96 (13%) |
| money | 62 (9%) | 49 (7%) |
| age | 247 (34%) | 192 (27%) |
| risk | 80 (11%) | 74 (10%) |
| key pulls against the verdict | 83 (12%) | 53 (7%) |
| key changes the verdict when switched off | 607 (85%) | 641 (90%) |

The tables of section 9 are recomputed with the switch as it is now.

**Who an input is about.** Every trade's grade now also carries `parts`: each input's effect split by player and roster fit (the pieces add up to the input's effect exactly). The words use it to name the man a reason is really about. It matters: the man who carries most of the key input's effect is not his side's biggest piece in a share of trades, and in many no single man carries 60% of it:

* the top man is not his side's biggest piece: 93 of 716 trades;
* the top man carries under 60% of the effect: 277 of 716.

