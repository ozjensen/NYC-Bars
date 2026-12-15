# Free-agent contracts and the market price of a win

Research note for FLEECED. Code: `research/contracts.py` (run `python3 research/contracts.py` from the project
root, about 10 seconds, prints the numbers behind every table below). Outputs: `data/derived/research_fa_contracts.csv` (20,419
signings, 1969-2020) and `data/derived/research_price_of_win.csv` (45 winters, first seasons 1977-2021).
Nothing in `pipeline/` was edited; problems seen in the shared loaders are listed in section 8.

Values marked `*` are **reference from general knowledge, test only**: publicly reported contract terms and the
reasons a deal ended early or ran long, written down from memory to test the reconstruction. They are not data,
the reconstruction never reads them, and they must not be shipped.

## 1. What the table is

One row per Retrosheet type-`F` transaction (free-agent signing). 20,419 rows are dated 1969-2020: 13,522 follow
a grant of free agency, 6,795 follow a release, 102 follow something else. For each row:

- **First season covered**: the signing date against that year's schedule (first and last game dates). A signing
  during a season covers that season and is flagged `in_season` (5.9% of rows that follow a grant).
- **Length**: seasons from the first season to the last one before the player next left the club's control. Walk
  forward through his later transactions; trades, waiver claims and purchases do not end a contract. `end_how`
  records what did: `fa` (free agency granted after a season), `fa_midseason`, `release`, `next_signing`,
  `retired` (no later transaction, career over), `sold_abroad`, `censored` (still under contract when the
  transaction file stops, 27 Feb 2022).
- **Money**: first-year salary from the salary list of the first season (Lahman 1985-2016, Baseball-Reference
  otherwise); `est_aav` is the mean of the salary rows over the reconstructed seasons, `est_aav_capped` over the
  first five only. `salary_cov` says whether every season, only some, or none had a row.
- **Flags**: `resigned_same_club`, `likely_minor` with the reasons, `entry_grant` (how he became free:
  minor-league free-agent day / normal autumn window / late non-tender or termination / mid-season).
- **`length_conf`**: the rule set's verdict on the length (section 3).

## 2. Spot check against reported terms

The three required deals, found by player id and date:

| player | signed | from | to | first season | est. years | ended by | verdict | first-year $M | est. AAV $M (first 5 seasons) | ref years* | ref AAV $M* |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Greg Maddux | 1992-12-09 | CHN | ATL | 1993 | 10 | fa 2002-10-29 | over_cap_extension_suspected | 5.875 | 6.16 | 5 | 5.60 |
| Mike Hampton | 2000-12-12 | NYN | COL | 2001 | 8 | fa 2008-11-05 | over_cap_extension_suspected | 10.500 | 12.68 | 8 | 15.12 |
| Barry Zito | 2006-12-29 | OAK | SFN | 2007 | 7 | fa 2013-11-02 | over_cap_extension_suspected | 10.000 | 16.00 | 7 | 18.00 |

All three are found and all three are flagged rather than trusted, because the reconstruction runs past five
seasons. Maddux is the failure the flag exists for: the file shows no free agency until October 2002, so the
1997 extension* is invisible and ten seasons are read as one deal. Hampton and Zito happen to be exact, but a
reconstruction of seven or eight seasons is right only about half the time (below), so they stay flagged too.
The five-season AAV understates back-loaded long deals (Hampton -16%, Zito -11% against the reported figure*).

239 reference deals*, first seasons 1977-2020, all located in the file:

| group | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| all 239 | 239 | 69.0% | 86.6% | 1.8% |

| tier | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| flagged | 123 | 48.0% | 77.2% | 3.2% |
| trusted (verdict ok) | 116 | 91.4% | 96.6% | 0.7% |

By verdict:

| verdict | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| club_control_risk | 1 | 100.0% | 100.0% | 0.1% |
| late_grant_end | 1 | 0.0% | 100.0% | 21.1% |
| lower_bound_censored | 23 | 21.7% | 60.9% | 3.5% |
| lower_bound_release | 50 | 50.0% | 90.0% | 3.4% |
| lower_bound_retired | 13 | 69.2% | 76.9% | 1.5% |
| ok | 116 | 91.4% | 96.6% | 0.7% |
| over_cap_extension_suspected | 35 | 54.3% | 68.6% | 3.2% |

By reported length*, all deals and then the trusted tier only:

| reported years* | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| 1 | 16 | 93.8% | 93.8% | 0.0% |
| 2-3 | 42 | 81.0% | 97.6% | 1.2% |
| 4-5 | 134 | 68.7% | 87.3% | 1.8% |
| 6+ | 47 | 51.1% | 72.3% | 3.0% |

| reported years* | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| 1 | 14 | 100.0% | 100.0% | 0.0% |
| 2-3 | 33 | 87.9% | 100.0% | 0.7% |
| 4-5 | 68 | 92.6% | 95.6% | 1.0% |
| 6+ | 1 | 0.0% | 0.0% | 2.0% |

By reconstructed length (what the game would actually see) and by era:

| reconstructed years | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| 1 | 16 | 93.8% | 100.0% | 0.0% |
| 2-3 | 59 | 57.6% | 79.7% | 1.9% |
| 4-5 | 114 | 80.7% | 94.7% | 1.5% |
| 6+ | 50 | 48.0% | 72.0% | 3.2% |

| first season | n | exact | within_one | median_abs_aav_err |
|---|---|---|---|---|
| 1977-89 | 13 | 61.5% | 76.9% | 0.8% |
| 1990-99 | 52 | 82.7% | 86.5% | 1.1% |
| 2000-09 | 71 | 69.0% | 90.1% | 2.2% |
| 2010-20 | 103 | 63.1% | 85.4% | 1.9% |

Where the length is exact (163 deals) the AAV is within 0.6% at the median, 3.7% at the 75th percentile and 7.9%
at the 90th; the mean signed error is -2.4%, because salary lists leave out signing bonuses, deferrals and
buyouts. First-year salary runs at a median 0.86 of reported AAV* on this megadeal-heavy list (0.92 on the 910
trusted multi-year deals in the table), which is why the win price is given on both bases in section 4.

Why the 74 misses missed (reason codes*: `rel` released with years left, `cen` runs past the end of the file,
`ext` extension before reaching free agency, `opt` option year added, `out` opt-out used, `ret` retired or
stopped playing with years left):

| reason | flagged tier | trusted tier | all |
|---|---|---|---|
| rel | 21 | 0 | 21 |
| cen | 16 | 0 | 16 |
| ext | 16 | 0 | 16 |
| opt | 6 | 5 | 11 |
| out | 1 | 5 | 6 |
| ret | 4 | 0 | 4 |

The ten misses left in the trusted tier are all option years (one season too long) or opt-outs (too short, by
two or three seasons in four of the five cases). Both are invisible in the transaction file and both depend on
how the player did after signing.

Why the cap is five seasons: trusting longer reconstructions adds few deals and starts letting extensions in.

| cap | reference deals trusted | exact | within one | too long by 2+ | game-pool deals trusted |
|---|---|---|---|---|---|
| 3 | 34 | 85.3% | 88.2% | 0 | 739 |
| 4 | 72 | 88.9% | 94.4% | 0 | 859 |
| 5 | 102 | 90.2% | 96.1% | 0 | 939 |
| 6 | 113 | 87.6% | 95.6% | 1 | 967 |
| 7 | 125 | 86.4% | 94.4% | 2 | 984 |
| 8 | 130 | 85.4% | 93.1% | 4 | 991 |
| 10 | 134 | 82.8% | 90.3% | 8 | 1001 |

Every miss:

| player | signed | club | ref years* | est. | verdict | reason* |
|---|---|---|---|---|---|---|
| Pete Rose | 1978-12-05 | PHI | 4 | 5 | lower_bound_release | opt: fifth year (1983) added before he reached free agency |
| Nolan Ryan | 1979-11-19 | HOU | 4 | 9 | over_cap_extension_suspected | ext: extensions with Houston through 1988 |
| Dave Winfield | 1980-12-15 | NYA | 10 | 11 | over_cap_extension_suspected | ext: traded 1990, stayed with California for 1991 without filing |
| Rick Sutcliffe | 1984-12-14 | CHN | 5 | 7 | over_cap_extension_suspected | ext: extension before reaching free agency |
| Andre Dawson | 1987-03-09 | CHN | 1 | 6 | over_cap_extension_suspected | ext: kept by the Cubs on new contracts without reaching free agency |
| Mark Langston | 1989-12-01 | CAL | 5 | 8 | over_cap_extension_suspected | ext: extension before reaching free agency |
| Brett Butler | 1990-12-14 | LAN | 3 | 4 | ok | opt: fourth year added (option or extension) |
| Barry Bonds | 1992-12-08 | SFN | 6 | 14 | over_cap_extension_suspected | ext: extensions, and his 2001-02 re-signing is not in the file |
| Greg Maddux | 1992-12-09 | ATL | 5 | 10 | over_cap_extension_suspected | ext: extension signed August 1997 |
| Mark McGwire | 1992-12-24 | OAK | 5 | 9 | lower_bound_retired | ext: traded 1997, extension with St. Louis |
| Larry Walker | 1995-04-08 | COL | 4 | 11 | over_cap_extension_suspected | ext: extension signed 1999 |
| Albert Belle | 1996-11-19 | CHA | 5 | 2 | ok | out: escape clause used after two seasons |
| Bobby Bonilla | 1996-11-22 | FLO | 4 | 3 | lower_bound_release | rel: released with a year left |
| Randy Johnson | 1998-12-10 | ARI | 4 | 10 | over_cap_extension_suspected | ext: option year, then extensions |
| Alex Rodriguez | 2001-01-26 | TEX | 10 | 7 | over_cap_extension_suspected | out: opted out after seven seasons |
| Denny Neagle | 2000-12-04 | COL | 5 | 4 | late_grant_end | rel: contract terminated with a year left |
| Jim Thome | 2002-12-02 | PHI | 6 | 7 | over_cap_extension_suspected | opt: option year exercised |
| Tom Glavine | 2002-12-05 | NYN | 3 | 4 | ok | opt: vesting option year |
| Vladimir Guerrero | 2004-01-14 | ANA | 5 | 6 | over_cap_extension_suspected | opt: club option exercised |
| Ivan Rodriguez | 2004-02-06 | DET | 4 | 5 | ok | opt: club option exercised |
| Gary Sheffield | 2003-12-19 | NYA | 3 | 5 | lower_bound_release | ext: option year, then extension on trade to Detroit |
| Carlos Delgado | 2005-01-26 | FLO | 4 | 5 | ok | opt: club option exercised |
| Magglio Ordonez | 2005-02-07 | DET | 5 | 6 | over_cap_extension_suspected | opt: vesting option year |
| J. D. Drew | 2004-12-23 | LAN | 5 | 2 | ok | out: opted out after two seasons |
| Russ Ortiz | 2004-12-11 | ARI | 4 | 2 | lower_bound_release | rel: released in second season |
| A. J. Burnett | 2005-12-07 | TOR | 5 | 3 | ok | out: opted out after three seasons |
| B. J. Ryan | 2005-11-29 | TOR | 5 | 4 | lower_bound_release | rel: released in fourth season |
| Gil Meche | 2006-12-13 | KCA | 5 | 4 | lower_bound_retired | ret: retired, giving up the last year |
| Gary Matthews | 2006-11-22 | ANA | 5 | 4 | lower_bound_release | rel: released in fourth season |
| Ted Lilly | 2006-12-15 | CHN | 4 | 7 | lower_bound_release | ext: extension after trade |
| Alex Rodriguez | 2007-12-13 | NYA | 10 | 9 | lower_bound_release | rel: released in ninth season |
| Carlos Silva | 2007-12-20 | SEA | 4 | 3 | lower_bound_release | rel: released before fourth season |
| Aaron Rowand | 2007-12-12 | SFN | 5 | 4 | lower_bound_release | rel: released in fourth season |
| Andruw Jones | 2007-12-06 | LAN | 2 | 1 | lower_bound_release | rel: released after one season |
| CC Sabathia | 2008-12-20 | NYA | 7 | 9 | over_cap_extension_suspected | ext: extension in place of opt-out |
| Oliver Perez | 2009-02-02 | NYN | 3 | 2 | lower_bound_release | rel: released before third season |
| John Lackey | 2009-12-14 | BOS | 5 | 6 | over_cap_extension_suspected | opt: injury-clause option year |
| Chone Figgins | 2009-12-08 | SEA | 4 | 3 | lower_bound_release | rel: released with a year left |
| Jason Bay | 2009-12-29 | NYN | 4 | 3 | lower_bound_release | rel: contract terminated with a year left |
| Carl Crawford | 2010-12-11 | BOS | 7 | 6 | lower_bound_release | rel: released in sixth season |
| Adrian Beltre | 2011-01-05 | TEX | 5 | 8 | over_cap_extension_suspected | ext: vesting option, then extension |
| Rafael Soriano | 2011-01-18 | NYA | 3 | 2 | ok | out: opted out after two seasons |
| Prince Fielder | 2012-01-26 | DET | 9 | 6 | lower_bound_release | ret: career ended by injury 2016, released 2017 |
| Jose Reyes | 2011-12-07 | FLO | 6 | 5 | lower_bound_release | rel: released in fifth season |
| Jonathan Papelbon | 2011-11-14 | PHI | 4 | 5 | lower_bound_release | opt: vesting option year |
| Aramis Ramirez | 2011-12-13 | MIL | 3 | 4 | ok | opt: mutual option exercised |
| Zack Greinke | 2012-12-10 | LAN | 6 | 3 | ok | out: opted out after three seasons |
| Josh Hamilton | 2012-12-15 | ANA | 5 | 4 | lower_bound_release | rel: released in fourth season |
| Nick Swisher | 2013-01-03 | CLE | 4 | 3 | lower_bound_release | rel: released before fourth season |
| Edwin Jackson | 2013-01-02 | CHN | 4 | 3 | lower_bound_release | rel: released in third season |
| Robinson Cano | 2013-12-12 | SEA | 10 | 9 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Jacoby Ellsbury | 2013-12-07 | NYA | 7 | 6 | lower_bound_release | rel: released with a year left |
| Pablo Sandoval | 2014-11-25 | BOS | 5 | 3 | lower_bound_release | rel: released in third season |
| Jason Heyward | 2015-12-15 | CHN | 8 | 7 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Chris Davis | 2016-01-21 | BAL | 7 | 5 | lower_bound_retired | ret: retired 2021 with a year left |
| Justin Upton | 2016-01-20 | DET | 6 | 7 | lower_bound_censored | ext: new deal with the Angels in place of opt-out |
| Wei-Yin Chen | 2016-01-19 | MIA | 5 | 4 | lower_bound_release | rel: released with a year left |
| Scott Kazmir | 2015-12-30 | LAN | 3 | 2 | lower_bound_release | rel: released before third season |
| Ian Desmond | 2016-12-13 | COL | 5 | 3 | lower_bound_retired | ret: sat out 2020 and 2021, nothing on file |
| Aroldis Chapman | 2016-12-15 | NYA | 5 | 6 | lower_bound_censored | ext: extension in place of opt-out |
| Eric Hosmer | 2018-02-19 | SDN | 8 | 5 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Yu Darvish | 2018-02-13 | CHN | 6 | 5 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Bryce Harper | 2019-03-02 | PHI | 13 | 4 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Manny Machado | 2019-02-21 | SDN | 10 | 4 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Patrick Corbin | 2018-12-07 | WAS | 6 | 4 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Gerrit Cole | 2019-12-18 | NYA | 9 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Stephen Strasburg | 2019-12-09 | WAS | 7 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Anthony Rendon | 2019-12-13 | ANA | 7 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Zack Wheeler | 2019-12-09 | PHI | 5 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Madison Bumgarner | 2019-12-17 | ARI | 5 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Hyun Jin Ryu | 2019-12-27 | TOR | 4 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Josh Donaldson | 2020-01-22 | MIN | 4 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Yasmani Grandal | 2019-11-21 | CHA | 4 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |
| Mike Moustakas | 2019-12-05 | CIN | 4 | 3 | lower_bound_censored | cen: runs past the end of the transaction file (Feb 2022) |

Caveats on this check: the list is mine, from memory, and leans to famous multi-year deals (16 one-year deals
only); the rules were tuned with this list in view, so 91% is partly in-sample. Two deals I wanted could not be
tested at all: a Barry Bonds re-signing with San Francisco in the 2001-02 winter* has no `F` row in the
transaction file, and Kosuke Fukudome's signing is type `Fo`, outside the table.

## 3. Noise sources, how often, and the rules

| noise source | measured frequency | rule |
|---|---|---|
| Minor-league deals recorded as ordinary `F` rows | 64.7% of the 13,522 rows that follow a grant. Evidence: not on the first season's salary list in a year with a full list (7,885), gone before opening day (1,516), in-season with no salary (632), salary within 15% of the league minimum (390), no salary and no big-league games (284), Baseball-Reference $100,000 placeholder (64), later minor-league/Rule 5 draft (39) | drop when any evidence is present (`likely_minor`) |
| Signing follows a release, not a grant | 6,795 of 20,419 rows | keep in the table, exclude from the game and from the win price (the old club is usually still paying) |
| Signed during a season | 5.9% of rows that follow a grant | exclude |
| Date not exact | 0.12% | exclude |
| Deal ends in a release | 24.8% of the 4,656 real off-season deals | length is a lower bound. Salary lists drop released players (0.8% of 485 one-season releases still listed the next year), so remaining years cannot be recovered |
| Retired / stopped playing | 3.5% | lower bound |
| Still running when the file stops | 1.7% overall; of multi-year eligible deals 16% (signed 2018), 47% (2019), 75% (2020) | lower bound |
| Mid-season free agency (outrighted, elected) | 1.4% | lower bound |
| Club control mistaken for contract years (a non-six-year player kept by reserve or arbitration after a one-year deal) | 5.5% of real off-season deals are multi-season reconstructions with this risk | flag when the first-year salary is at most 2.5x the league minimum, or when he did not become free in the normal autumn window and has under six seasons of estimated service |
| Extension before reaching free agency | reconstructions over five seasons are 1.5% of real off-season deals; 16 of 239 reference deals* | flag over five seasons. Extensions that keep the total at five or fewer are not caught |
| Option year exercised | 11 of 239 reference deals* (5 inside the trusted tier) | not detectable; one season too long |
| Opt-out used | 6 of 239 reference deals* (5 inside the trusted tier) | not detectable; too short |
| Contract ends by a late grant (21 Nov to spring: non-tender or termination) | 0.6% | flag |
| First-year salary missing for a real deal | on file for 45.8% of off-season signings who played that season in 1977-84 (n=286), 64.9% in 1985-2016, 54.8% in 2017-19, 40.9% in 2020-21 | no money, no question |
| Salary sources disagree | Lahman and Baseball-Reference agree on 98.6% of 25,317 shared player-seasons | Lahman first in 1985-2016 |

Verdicts over the 4,656 real off-season deals: `ok` 61.0%, `lower_bound_release` 24.8%, `club_control_risk` 5.5%,
`lower_bound_retired` 3.5%, `lower_bound_censored` 1.7%, `over_cap_extension_suspected` 1.5%,
`lower_bound_fa_midseason` 1.4%, `late_grant_end` 0.6%.

**The trust rule.** A length is trusted (`ok`) when the deal ended with a grant of free agency after a season and
either (a) it covered one season, or (b) it covered two to five seasons, shows no club-control risk and did not
end on a late grant. Everything else is a lower bound or a suspect and needs a lookup before it can be shown as
"N years".

**The rule has a cost: it selects on how the deal turned out.** Deals that end in a release went badly, and the
rule sets them aside. First-season WAR minus the projection, game-eligible deals:

| verdict | n | proj_war | surprise |
|---|---|---|---|
| club_control_risk | 182 | 0.52 | +0.66 |
| late_grant_end | 26 | 2.08 | -0.51 |
| lower_bound_censored | 47 | 2.01 | -0.25 |
| lower_bound_fa_midseason | 45 | 0.25 | -0.59 |
| lower_bound_next_signing | 1 | 1.09 | -0.51 |
| lower_bound_release | 977 | 0.80 | -0.60 |
| lower_bound_retired | 130 | 1.31 | -0.60 |
| ok | 2582 | 0.96 | -0.02 |
| over_cap_extension_suspected | 68 | 3.04 | +0.47 |

All 4,058 eligible deals average -0.15 WAR against the projection; the 2,582 trusted ones average -0.02. A game
built only from trusted deals shows a history in which free agents disappoint less than they really did. One
partial repair is measured in the code (`survivor_bias`): re-admit deals that covered one season, were cut short
and were cheap (first-year salary under half a win at that winter's rate) as "one year, cut short". That adds
483 deals and moves the pool average to -0.11, at the price of an unmeasured length error: among equally cheap
deals that ended normally, 22% ran past one season, most of them club-control cases, so 22% is a ceiling.

## 4. Market price of a win

Pool: off-season signings that follow a grant of free agency, not a likely minor-league deal, with a first-year
salary. Rate for a winter = total first-year dollars / total projected WAR, where the projection is the
placeholder 0.8 x (5 WAR[y-1] + 4 WAR[y-2] + 3 WAR[y-3]) / 12, missing seasons 0, floored at 0. **The level only
means something next to that projection; if the pipeline's projection changes, the series must be recomputed.**

Columns: `raw_m` the ratio as defined; `se_log` bootstrap standard error of its log; `war_coverage` share of all
that winter's free-agent projected WAR that has a salary on file; `star_factor` the thin-winter correction
(below); `recommended_m` the winter's own corrected rate shrunk toward a fit made from the neighbouring winters
(uses later winters); `filtered_m` the same idea using that winter and earlier ones only; `prior_m` a forecast
from strictly earlier winters. The last two columns repeat `recommended_m` and `prior_m` with five-season AAV in
the numerator. $M per projected WAR.

| first season | winter | n | war_coverage | raw_m | se_log | star_factor | recommended_m | filtered_m | prior_m | aav_recommended_m | aav_prior_m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1977 | 1976-77 | 20 | 1.00 | 0.096 | 0.09 | 1.00 | 0.107 | 0.096 |  | 0.109 |  |
| 1978 | 1977-78 | 17 | 0.77 | 0.174 | 0.11 | 0.87 | 0.179 | 0.158 | 0.103 | 0.174 | 0.105 |
| 1979 | 1978-79 | 20 | 0.79 | 0.175 | 0.13 | 0.87 | 0.205 | 0.188 | 0.170 | 0.208 | 0.166 |
| 1980 | 1979-80 | 24 | 0.88 | 0.305 | 0.17 | 1.00 | 0.283 | 0.247 | 0.202 | 0.286 | 0.202 |
| 1981 | 1980-81 | 15 | 0.58 | 0.325 | 0.15 | 0.85 | 0.353 | 0.325 | 0.265 | 0.367 | 0.264 |
| 1982 | 1981-82 | 9 | 0.49 | 0.355 | 0.14 | 0.84 | 0.405 | 0.392 | 0.350 | 0.419 | 0.359 |
| 1983 | 1982-83 | 16 | 0.62 | 0.616 | 0.18 | 0.85 | 0.528 | 0.538 | 0.422 | 0.558 | 0.431 |
| 1984 | 1983-84 | 8 | 0.21 | 0.462 | 0.26 | 0.87 | 0.494 | 0.563 | 0.579 | 0.549 | 0.598 |
| 1985 | 1984-85 | 31 | 0.90 | 0.561 | 0.12 | 1.00 | 0.543 | 0.572 | 0.606 | 0.606 | 0.648 |
| 1986 | 1985-86 | 28 | 0.83 | 0.461 | 0.11 | 1.00 | 0.488 | 0.501 | 0.616 | 0.524 | 0.688 |
| 1987 | 1986-87 | 42 | 0.91 | 0.510 | 0.08 | 1.00 | 0.528 | 0.516 | 0.539 | 0.595 | 0.577 |
| 1988 | 1987-88 | 68 | 0.99 | 0.535 | 0.07 | 1.00 | 0.552 | 0.538 | 0.555 | 0.642 | 0.613 |
| 1989 | 1988-89 | 62 | 0.90 | 0.721 | 0.09 | 1.00 | 0.731 | 0.679 | 0.579 | 0.818 | 0.660 |
| 1990 | 1989-90 | 65 | 0.95 | 0.911 | 0.10 | 1.00 | 0.904 | 0.853 | 0.731 | 1.093 | 0.815 |
| 1991 | 1990-91 | 75 | 0.88 | 1.284 | 0.08 | 1.00 | 1.226 | 1.200 | 0.918 | 1.320 | 1.112 |
| 1992 | 1991-92 | 86 | 0.86 | 1.509 | 0.08 | 1.00 | 1.432 | 1.462 | 1.291 | 1.469 | 1.417 |
| 1993 | 1992-93 | 142 | 0.93 | 1.368 | 0.06 | 1.00 | 1.350 | 1.398 | 1.573 | 1.466 | 1.618 |
| 1994 | 1993-94 | 111 | 0.88 | 1.261 | 0.07 | 1.00 | 1.272 | 1.302 | 1.504 | 1.362 | 1.615 |
| 1995 | 1994-95 | 167 | 0.92 | 1.207 | 0.07 | 1.00 | 1.236 | 1.238 | 1.401 | 1.372 | 1.500 |
| 1996 | 1995-96 | 163 | 0.93 | 1.260 | 0.06 | 1.00 | 1.287 | 1.269 | 1.332 | 1.478 | 1.467 |
| 1997 | 1996-97 | 134 | 0.90 | 1.796 | 0.06 | 1.00 | 1.774 | 1.715 | 1.366 | 1.940 | 1.565 |
| 1998 | 1997-98 | 158 | 0.94 | 1.847 | 0.06 | 1.00 | 1.840 | 1.846 | 1.845 | 2.073 | 2.023 |
| 1999 | 1998-99 | 142 | 0.94 | 1.967 | 0.05 | 1.00 | 1.966 | 1.970 | 1.987 | 2.304 | 2.228 |
| 2000 | 1999-00 | 100 | 0.88 | 2.253 | 0.06 | 1.00 | 2.228 | 2.229 | 2.119 | 2.451 | 2.478 |
| 2001 | 2000-01 | 107 | 0.89 | 2.934 | 0.06 | 1.00 | 2.815 | 2.838 | 2.398 | 3.156 | 2.653 |
| 2002 | 2001-02 | 115 | 0.88 | 2.339 | 0.08 | 1.00 | 2.329 | 2.477 | 3.053 | 2.809 | 3.412 |
| 2003 | 2002-03 | 135 | 0.88 | 1.828 | 0.07 | 1.00 | 1.905 | 1.949 | 2.665 | 2.120 | 3.230 |
| 2004 | 2003-04 | 182 | 0.87 | 1.968 | 0.06 | 1.00 | 2.026 | 1.984 | 2.096 | 2.384 | 2.336 |
| 2005 | 2004-05 | 163 | 0.92 | 2.719 | 0.05 | 1.00 | 2.722 | 2.638 | 2.135 | 3.172 | 2.499 |
| 2006 | 2005-06 | 137 | 0.86 | 3.115 | 0.06 | 1.00 | 3.098 | 3.066 | 2.838 | 3.545 | 3.302 |
| 2007 | 2006-07 | 144 | 0.91 | 3.968 | 0.06 | 1.00 | 3.874 | 3.865 | 3.298 | 4.448 | 3.790 |
| 2008 | 2007-08 | 110 | 0.87 | 4.151 | 0.05 | 1.00 | 4.074 | 4.152 | 4.158 | 4.358 | 4.788 |
| 2009 | 2008-09 | 131 | 0.86 | 3.849 | 0.07 | 1.00 | 3.823 | 3.970 | 4.467 | 4.179 | 4.814 |
| 2010 | 2009-10 | 142 | 0.87 | 3.260 | 0.06 | 1.00 | 3.342 | 3.401 | 4.271 | 3.562 | 4.633 |
| 2011 | 2010-11 | 162 | 0.87 | 3.783 | 0.06 | 1.00 | 3.824 | 3.765 | 3.659 | 4.236 | 3.887 |
| 2012 | 2011-12 | 132 | 0.84 | 4.105 | 0.06 | 1.00 | 4.147 | 4.095 | 4.050 | 4.644 | 4.467 |
| 2013 | 2012-13 | 127 | 0.85 | 4.646 | 0.06 | 1.00 | 4.657 | 4.608 | 4.406 | 5.076 | 4.940 |
| 2014 | 2013-14 | 127 | 0.82 | 5.828 | 0.06 | 1.00 | 5.731 | 5.694 | 4.957 | 6.032 | 5.425 |
| 2015 | 2014-15 | 114 | 0.83 | 6.085 | 0.07 | 1.00 | 5.973 | 6.092 | 6.126 | 6.601 | 6.456 |
| 2016 | 2015-16 | 135 | 0.84 | 5.628 | 0.06 | 1.00 | 5.629 | 5.748 | 6.555 | 6.152 | 7.187 |
| 2017 | 2016-17 | 121 | 0.85 | 6.500 | 0.06 | 1.00 | 6.397 | 6.448 | 6.184 | 6.809 | 6.769 |
| 2018 | 2017-18 | 109 | 0.80 | 6.005 | 0.07 | 1.00 | 5.980 | 6.163 | 6.937 | 6.135 | 7.408 |
| 2019 | 2018-19 | 117 | 0.82 | 5.309 | 0.07 | 1.00 | 5.393 | 5.514 | 6.630 | 5.920 | 6.793 |
| 2020 | 2019-20 | 107 | 0.77 | 5.763 | 0.05 | 1.00 | 5.777 | 5.784 | 5.932 | 6.059 | 6.456 |
| 2021 | 2020-21 | 147 | 0.79 | 6.185 | 0.07 | 1.00 | 6.101 | 6.192 | 6.223 | 6.508 | 6.538 |

How good the numbers are:

- Winters with a full salary list (first seasons 1986-2019): sampling error of the raw rate is 6% (median
  `se_log` 0.064). The rate really does jump about its trend by about 17% a winter (fitted 0.173), so heavy
  smoothing would erase real market swings; the recommended series keeps 73-92% weight on the winter itself.
- A strictly-earlier-winters forecast (`prior_m`, random walk with drift 7.3% a year and a fitted
  winter-to-winter shock of 13%) misses the winter's raw rate by 18% rms and the recommended rate by 16% (within
  10% of it in 41% of winters, within 20% in 71%; worst are the 2001-02 and 2002-03 winters, 32% and 41% too
  high, and 1990-91 and 1996-97, about 25% too low). Last winter's raw rate times the drift does about as well
  (16% against raw). That is the size of what a club could not know going in.
- One deal moves its own winter's rate by 0.3% at the median and at most 4.9% from 1985 on; before 1985 by 2.0%
  at the median, 6.9% at the 90th percentile and up to 23%.
- AAV basis runs a median 10.5% above first-year basis (interquartile 7.5-14.1%). Divide a first-year salary by
  the first-year series and an AAV by the AAV series, never across.
- Including near-minimum deals changes the rate by under 0.1% on average.

Extension to thin winters (1977-78 to 1983-84: 8 to 24 signings with a salary, 21-88% of projected WAR covered).
Salaries survive for the stars, and in full-list winters a stars-only rate runs below the full rate (median
ratio 0.84-0.87, measured by keeping only the best players until they hold 25-90% of the WAR). So: divide the
raw rate by that ratio, read off at the winter's coverage (`star_factor`), then shrink toward the neighbouring
winters in proportion to the winter's own noise. Tested by making each full-list winter thin on purpose (keep
the stars holding half the WAR, a median 22 signings): raw error 22% rms with a -19% bias; corrected 11%;
corrected and shrunk 9%; neighbours alone 17%. The real thin winters are thinner than the test (`se_log` 0.10
to 0.26), and 1983-84 (8 signings, 21% coverage) is mostly interpolation (own weight 0.30).

Where there is no rate: the file has one qualifying signing before the 1976-77 winter, so no rate can be
computed for earlier winters and that signing gets none. The 2021-22 winter is cut off by the end of the file and is left out.
`prior_m` runs low in 1978-85 (17% on average) because the market was then growing faster than the long-run
drift; learning the drift from earlier winters only removes the bias but not the spread (29% rms either way), so
before about 1986 no pre-winter rate is reliable.

"Share of club payroll" needs a full club list for the season before the signing: 26-36 players a club in
1986-2019, 20.5 in 1985, 3-12 before 1985, 14.5 in 2020. It is not available for signings before the 1985-86
winter and is thin for that one.

## 5. How many questions

Filters: follows a grant of free agency, exact date, off-season, not a likely minor-league deal, first-year
salary on file, and a track record (300 PA or 80 innings over the previous three seasons).

| filter | signings left |
|---|---|
| all F rows 1969-2020 | 20419 |
| follows a grant of free agency | 13522 |
| exact date | 13506 |
| signed in an off-season | 12707 |
| not a likely minor-league deal | 4655 |
| money on file | 4349 |
| big-league track record | 4058 |

Game-eligible signings by decade of signing:

| signed | one_year | multi_year_trusted | needs_lookup | all |
|---|---|---|---|---|
| 1970s | 1 | 14 | 64 | 79 |
| 1980s | 66 | 78 | 177 | 321 |
| 1990s | 441 | 305 | 373 | 1119 |
| 2000s | 537 | 272 | 433 | 1242 |
| 2010s | 559 | 267 | 402 | 1228 |
| 2020s | 39 | 3 | 27 | 69 |
| total | 1643 | 939 | 1476 | 4058 |

Paid like a one-win player or better (AAV / that winter's AAV-basis rate >= 1), and two wins or better:

| signed | one_year | multi_year_trusted | needs_lookup | all |
|---|---|---|---|---|
| 1970s | 0 | 9 | 39 | 48 |
| 1980s | 6 | 48 | 79 | 133 |
| 1990s | 68 | 190 | 100 | 358 |
| 2000s | 75 | 174 | 114 | 363 |
| 2010s | 93 | 165 | 111 | 369 |
| 2020s | 8 | 2 | 8 | 18 |
| total | 250 | 588 | 451 | 1289 |

| signed | one_year | multi_year_trusted | needs_lookup | all |
|---|---|---|---|---|
| 1970s | 0 | 2 | 17 | 19 |
| 1980s | 1 | 14 | 15 | 30 |
| 1990s | 12 | 90 | 57 | 159 |
| 2000s | 22 | 88 | 56 | 166 |
| 2010s | 28 | 65 | 58 | 151 |
| 2020s | 3 | 1 | 2 | 6 |
| total | 66 | 260 | 205 | 531 |

By reconstructed length, and why the lookup pile needs a lookup:

| reconstructed years | one_year | multi_year_trusted | needs_lookup |
|---|---|---|---|
| 1 | 1643 | 0 | 683 |
| 2 | 0 | 501 | 365 |
| 3 | 0 | 238 | 186 |
| 4 | 0 | 120 | 90 |
| 5 | 0 | 80 | 49 |
| 6+ | 0 | 0 | 103 |

| verdict | eligible deals |
|---|---|
| lower_bound_release | 977 |
| club_control_risk | 182 |
| lower_bound_retired | 130 |
| over_cap_extension_suspected | 68 |
| lower_bound_censored | 47 |
| lower_bound_fa_midseason | 45 |
| late_grant_end | 26 |
| lower_bound_next_signing | 1 |

Half of all eligible deals cost less than 0.58 wins at the going rate; the 90th percentile is 2.3 wins.

## 6. What is knowable on the decision date

| input | knowable then? |
|---|---|
| signing date, clubs, re-signed flag, how he became free | yes, all on file at or before the signing |
| first season covered | yes (date against the schedule) |
| projected WAR, track record, service estimate | yes, completed earlier seasons only |
| first-year salary | terms were public at signing; read from a list compiled the following season. Runs about 2% low against reported AAV* when the length is right (bonuses, deferrals) |
| contract length | public at signing; here recovered from LATER transactions. Trusted tier wrong on 8.6% of reference deals*, all options or opt-outs, both of which depend on later performance. Flagged tiers wrong on 52% |
| AAV | later seasons' salary rows carry later amendments; capped at five seasons; 0.7% median error in the trusted tier |
| league minimum | set in advance by the labour agreement; read from the season's list |
| `likely_minor` and the trust verdict | NOT knowable then: both use what happened afterwards. They choose which deals are shown, they are not grade inputs, but the trust verdict biases the pool toward deals that worked (section 3) |
| win price, `recommended_m` | no: includes the deal itself, later signings that winter and later winters |
| win price, `filtered_m` | no: includes the deal itself and later signings that winter |
| win price, `prior_m` | yes, apart from two league-wide constants (drift and shock size) fitted on 1986-2019 |
| club payroll | previous season's only; the first season's payroll is not known at signing |

## 7. Recommendation

Good enough to ship: the signing itself (who, when, from where), the first-year salary where on file, and the
length for the trusted tier, 2,582 eligible deals (1,643 one-year, 939 of two to five years). Use `prior_m` for
anything that feeds the grade and `filtered_m` or `recommended_m` only on the reveal.

Too noisy to ship as "N years": the 1,476 eligible deals outside the trusted tier, including nearly every
famous long contract (reconstructions of six or more seasons are right 48% of the time), every deal that ended
in a release, most multi-year deals signed 2018-20, and the 1970s (79 eligible deals, 14 trusted multi-year).
Options, cheapest first:

1. Ship the trusted tier only and say the pool leaves out deals that ended in a release (it flatters outcomes
   by about 0.13 WAR a deal in the first season).
2. Show flagged deals as "at least N years" and grade only the first-year price.
3. Re-admit cheap one-season deals that were cut short (483 deals; up to 22% may really have been longer, a
   ceiling borrowed from deals that ended normally, not measured on the released deals themselves).
4. Key in reported terms by hand for the deals that matter: 103 eligible reconstructions of six or more
   seasons, 47 censored, and the 205 flagged deals paid like two wins or more (the three sets overlap). A few
   hundred lookups, each needing a cited source.
5. Leave out multi-year deals signed 2018-20 until a transaction file that runs past February 2022 is in hand.

## 8. Problems seen in the shared loaders (not edited)

- `metric.player_seasons()` sums salary across stints; Baseball-Reference repeats the full salary on each stint
  in 11 player-seasons from 1969 on, so those double.
- Baseball-Reference carries a $100,000 placeholder for minor-league deals (139 rows, 2018-22) and stray
  salaries of 0 and 1; they pass through as real salaries.
- Baseball-Reference salary coverage is thinner than assumed in 1975-76 (8-12% of rows), 1978-84 (14-21%) and
  2020-22 (33-36%).
- Lahman has 105 player-years with two salary rows.
- One transaction row has type `FG` (a typo for `Fg`).
- International signings (types `Fo` and `P`) are outside this table.
