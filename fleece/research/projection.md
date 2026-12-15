# Projection: a Marcel-style WAR projection with multi-year aging

Working code: `research/projection.py`. Run `python3 research/projection.py` from the project root (about two minutes); it refits every constant from the raw data and rewrites this note, so every number below comes from the pinned files. WAR is Baseball-Reference WAR as loaded by `pipeline/metric.py`. Nothing in this study looks at which moves the game asks about.

## The formula in two sentences

**Level:** a player's WAR per full season over his last three seasons (most recent counted most, with a slug of league-average play mixed in so a thin record is pulled to the mean) times his expected playing time (mostly last season's, partly the one before). **Path:** for each season ahead, multiply by a keep-rate that falls with every year past the peak age, add a fixed amount for every year he is younger than the peak (or take a little off for every year older), and never go below zero.

```
rate = (W1 + a2*W2 + a3*W3 + R*mu) / (P1 + a2*P2 + a3*P3 + R)        W = WAR, P = playing time in full seasons
v    = rate * (c1*P1 + c2*P2)                                        (650 PA / 200 IP / 65 IP = one full season)
each season ahead, at age a:   y = max(peak - a, 0),  o = max(a - peak, 0)
v    = max(0, v*(keep - fade*o) + grow*y*active - drop*o)            active = 1 if he played in the majors last season, else 0.4
```

Ten fitted constants per player type. `mu` is not fitted by the projection: it is total WAR / total playing time of that player type. `active`'s 0.4 is one shared number (fitted separately it came out 0.37 hitters / 0.45 starters / 0.39 relievers).

| constant | meaning | hitters | starters | relievers | H range over 5 fits | SP range over 5 fits | RP range over 5 fits |
|---|---|---|---|---|---|---|---|
| a2 | weight of season t-2 (t-1 = 1) | 0.579 | 0.557 | 0.425 | 0.570-0.588 | 0.523-0.588 | 0.374-0.468 |
| a3 | weight of season t-3 | 0.447 | 0.427 | 0.288 | 0.425-0.471 | 0.384-0.491 | 0.214-0.360 |
| R | ballast: full seasons of league-average play mixed in | 0.279 | 0.646 | 4.099 | 0.246-0.312 | 0.570-0.709 | 3.564-4.866 |
| mu | league-average WAR per full season (measured, not fitted) | 2.135 | 2.055 | 0.517 |  |  |  |
| c1 | share of last season's playing time expected again | 0.720 | 0.632 | 0.894 | 0.713-0.724 | 0.608-0.651 | 0.879-0.915 |
| c2 | share of the season before's | 0.210 | 0.252 | 0.179 | 0.203-0.220 | 0.243-0.263 | 0.161-0.199 |
| keep | share of value kept each year at or below the peak age | 0.964 | 0.894 | 0.892 | 0.956-0.970 | 0.888-0.899 | 0.887-0.897 |
| fade | extra share lost per year of age past the peak | 0.018 | 0.005 | 0.018 | 0.014-0.021 | 0.003-0.009 | 0.016-0.020 |
| grow | WAR added per year of age under the peak (each season) | 0.080 | 0.055 | 0.045 | 0.076-0.084 | 0.044-0.061 | 0.041-0.048 |
| drop | WAR taken off per year of age past the peak (each season) | 0.026 | 0.013 | 0.000 | 0.022-0.033 | 0.008-0.017 | 0.000-0.000 |
| peak | peak age | 27.673 | 28.230 | 27.488 | 27.503-27.906 | 28.012-28.468 | 27.340-27.648 |

The last three columns are the lowest and highest value across five fits that each leave out a different fifth of the players: a wide range means the data do not pin that constant down (the ballast `R` and the old-age terms move most; they trade off against each other with little change in the projections).

**How much is shrunk, as a function of playing time** (the rate only; playing time and aging come after):

| type | record | weight on his own rate | weight on the league rate |
|---|---|---|---|
| hitters | one full season | 0.78 | 0.22 |
| hitters | three full seasons | 0.88 | 0.12 |
| hitters | a third of a season | 0.54 | 0.46 |
| hitters | three weeks (0.1) | 0.26 | 0.74 |
| starters | one full season | 0.61 | 0.39 |
| starters | three full seasons | 0.75 | 0.25 |
| starters | a third of a season | 0.34 | 0.66 |
| starters | three weeks (0.1) | 0.13 | 0.87 |
| relievers | one full season | 0.20 | 0.80 |
| relievers | three full seasons | 0.29 | 0.71 |
| relievers | a third of a season | 0.08 | 0.92 |
| relievers | three weeks (0.1) | 0.02 | 0.98 |

## 1. The modelling table

`build_table()`: one row per player and season t, for every season from the one after his first in the majors to three after his last (so at least one of t-1, t-2, t-3 is on record). History is read from 1952 on (seasons from 1955 are needed for t-3 only from 1958; the fit starts at t = 1969). Inputs are WAR and playing time in t-1, t-2, t-3 (zero when he did not play), age, and player type from the last two seasons he played (pitcher if outs > 0.75 x PA; starter if he started half his games). Targets are WAR in t ... t+7.

- **Absent seasons are zeros, never dropped.** A man who is released, hurt or retired counts as 0 WAR for that season, so nobody is flattered by survivorship.
- **Shortened seasons.** WAR and playing time are scaled to 162 games (162 / games the median club played, from the game logs). A scaled-up target is noisier, so the fit weights it by 1 / scale (a 2020 target counts 0.37). In the rate, the record is used unscaled: 60 games are 60 games of evidence.
- **The still-active tail.** A target later than the last season on file is missing (not zero) and carries no weight. **2026 is a complete season in the WAR file** (183,849 PA and 129,239 outs against 182,926 and 129,225 in 2025), but 261 of its player rows have no Lahman id yet (the pinned Lahman is 2025) and are dropped by the loader: they are the 2026 debutants (76 WAR). No row of this table needs them (a row needs earlier big-league time), so 2026 is usable as a target. It was kept out of the fit as an untouched test (section 2e): constants are fitted on targets 1969-2025.

| type | rows (t 1969-2025) | players | no big-league time in t-1 | did not play in t | did not play in t+4 | mean WAR t-1 | mean WAR t | mean WAR t+4 |
|---|---|---|---|---|---|---|---|---|
| hitters | 45,470 | 5,823 | 0.28 | 0.37 | 0.65 | 0.68 | 0.67 | 0.42 |
| starters | 14,401 | 2,717 | 0.21 | 0.29 | 0.58 | 1.03 | 0.93 | 0.56 |
| relievers | 28,868 | 5,268 | 0.34 | 0.49 | 0.77 | 0.23 | 0.25 | 0.15 |

About three rows in ten describe a man who was not in the majors the season before, and they are easy to project (near zero). They are part of the truth (a traded player can be one of them) but they flatter every accuracy number, so section 2b repeats the comparison for players who did play last season.

## 2. Fit and out-of-sample accuracy

Least squares on every row and every horizon at once. **Out of sample by player:** the players are split into five groups by a hash of their id; each group is projected with constants fitted on the other four. Baselines: (1) last season's WAR carried forward; (2) the unregressed 5/4/3 weighted average of the last three seasons, carried forward. RMSE and correlation in WAR per 162 games.

### 2a. All rows

**Hitters**

| season ahead | n | RMSE last year carried | RMSE 5/4/3 | RMSE projection | corr last year | corr 5/4/3 | corr projection | mean projected - mean actual | RMSE 100-term benchmark | RMSE current pipeline form |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 45,470 | 1.345 | 1.240 | 1.132 | 0.639 | 0.653 | 0.695 | 0.006 | 1.128 | 1.132 |
| 2 | 44,522 | 1.454 | 1.359 | 1.175 | 0.572 | 0.571 | 0.646 | -0.005 | 1.172 | 1.172 |
| 3 | 43,556 | 1.529 | 1.436 | 1.167 | 0.512 | 0.499 | 0.614 | -0.014 | 1.166 | 1.167 |
| 4 | 42,623 | 1.582 | 1.480 | 1.129 | 0.457 | 0.438 | 0.586 | -0.016 | 1.130 | 1.130 |
| 5 | 41,751 | 1.616 | 1.505 | 1.069 | 0.411 | 0.386 | 0.564 | -0.019 | 1.068 | 1.069 |
| 6 | 40,885 | 1.640 | 1.523 | 0.998 | 0.367 | 0.336 | 0.543 | -0.024 | 0.999 | 0.999 |
| 7 | 39,989 | 1.661 | 1.539 | 0.923 | 0.327 | 0.288 | 0.521 | -0.032 | 0.921 | 0.920 |
| 8 | 39,096 | 1.689 | 1.555 | 0.847 | 0.280 | 0.240 | 0.494 | -0.039 | 0.848 | 0.846 |

**Starters**

| season ahead | n | RMSE last year carried | RMSE 5/4/3 | RMSE projection | corr last year | corr 5/4/3 | corr projection | mean projected - mean actual | RMSE 100-term benchmark | RMSE current pipeline form |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 14,401 | 1.855 | 1.658 | 1.527 | 0.520 | 0.541 | 0.570 | 0.000 | 1.532 | 1.531 |
| 2 | 14,070 | 1.969 | 1.758 | 1.547 | 0.447 | 0.461 | 0.501 | 0.001 | 1.550 | 1.544 |
| 3 | 13,740 | 2.049 | 1.826 | 1.524 | 0.389 | 0.397 | 0.453 | -0.003 | 1.527 | 1.522 |
| 4 | 13,429 | 2.089 | 1.853 | 1.459 | 0.348 | 0.354 | 0.423 | 0.001 | 1.463 | 1.457 |
| 5 | 13,117 | 2.120 | 1.879 | 1.384 | 0.314 | 0.310 | 0.397 | -0.009 | 1.390 | 1.382 |
| 6 | 12,831 | 2.136 | 1.895 | 1.303 | 0.283 | 0.271 | 0.364 | -0.024 | 1.310 | 1.301 |
| 7 | 12,535 | 2.160 | 1.909 | 1.209 | 0.245 | 0.232 | 0.340 | -0.043 | 1.217 | 1.209 |
| 8 | 12,230 | 2.176 | 1.915 | 1.111 | 0.222 | 0.206 | 0.319 | -0.051 | 1.118 | 1.112 |

**Relievers**

| season ahead | n | RMSE last year carried | RMSE 5/4/3 | RMSE projection | corr last year | corr 5/4/3 | corr projection | mean projected - mean actual | RMSE 100-term benchmark | RMSE current pipeline form |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 28,868 | 0.976 | 0.852 | 0.776 | 0.311 | 0.325 | 0.388 | 0.004 | 0.777 | 0.780 |
| 2 | 28,010 | 1.014 | 0.883 | 0.784 | 0.247 | 0.254 | 0.327 | -0.004 | 0.785 | 0.785 |
| 3 | 27,110 | 1.026 | 0.882 | 0.756 | 0.205 | 0.210 | 0.303 | -0.005 | 0.757 | 0.757 |
| 4 | 26,271 | 1.019 | 0.868 | 0.719 | 0.184 | 0.182 | 0.290 | -0.009 | 0.722 | 0.721 |
| 5 | 25,448 | 1.007 | 0.842 | 0.667 | 0.156 | 0.157 | 0.269 | -0.008 | 0.671 | 0.668 |
| 6 | 24,637 | 0.975 | 0.806 | 0.601 | 0.149 | 0.142 | 0.262 | -0.005 | 0.604 | 0.602 |
| 7 | 23,833 | 0.966 | 0.786 | 0.547 | 0.125 | 0.112 | 0.238 | -0.002 | 0.552 | 0.548 |
| 8 | 23,049 | 0.959 | 0.772 | 0.501 | 0.100 | 0.085 | 0.217 | -0.005 | 0.504 | 0.501 |

The 100-term benchmark is a separate regression for every horizon with a dummy and two slopes for every age (also out of sample by player). It is not proposed; it shows that a much bigger model buys under 1% of RMSE. 'Current pipeline form' is `pipeline/projection.py` with the 14 constants per type now in `constants.json` (fitted there on these seasons, so in-sample for it).

### 2b. Players who were in the majors last season

| type | season ahead | n | RMSE last year carried | RMSE 5/4/3 | RMSE projection | corr last year | corr 5/4/3 | corr projection |
|---|---|---|---|---|---|---|---|---|
| hitters | 1 | 32,963 | 1.568 | 1.438 | 1.316 | 0.617 | 0.630 | 0.673 |
| hitters | 3 | 31,662 | 1.779 | 1.663 | 1.351 | 0.487 | 0.469 | 0.591 |
| hitters | 5 | 30,315 | 1.886 | 1.749 | 1.240 | 0.386 | 0.355 | 0.546 |
| starters | 1 | 11,435 | 2.066 | 1.835 | 1.696 | 0.492 | 0.511 | 0.539 |
| starters | 3 | 10,913 | 2.275 | 2.017 | 1.680 | 0.361 | 0.364 | 0.422 |
| starters | 5 | 10,395 | 2.365 | 2.085 | 1.530 | 0.289 | 0.278 | 0.372 |
| relievers | 1 | 18,916 | 1.193 | 1.029 | 0.943 | 0.287 | 0.294 | 0.348 |
| relievers | 3 | 17,836 | 1.245 | 1.056 | 0.907 | 0.184 | 0.178 | 0.268 |
| relievers | 5 | 16,705 | 1.228 | 1.012 | 0.802 | 0.137 | 0.128 | 0.242 |

### 2c. Out of sample by era

Constants fitted on decisions through 1994 projecting 1995 on, and the reverse, against the by-player test on the same rows.

| type | RMSE h1 by player | RMSE h1 across eras | RMSE h3 by player | RMSE h3 across eras | RMSE h5 by player | RMSE h5 across eras |
|---|---|---|---|---|---|---|
| hitters | 1.132 | 1.132 | 1.167 | 1.168 | 1.069 | 1.071 |
| starters | 1.527 | 1.527 | 1.524 | 1.523 | 1.384 | 1.383 |
| relievers | 0.776 | 0.778 | 0.756 | 0.758 | 0.667 | 0.668 |

| type | decisions | a2 | a3 | R | c1 | c2 | keep | fade | grow | drop | peak |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hitters | 1969-1994 | 0.576 | 0.478 | 0.302 | 0.745 | 0.188 | 0.975 | 0.019 | 0.075 | 0.022 | 27.442 |
| hitters | 1995-2025 | 0.584 | 0.423 | 0.239 | 0.690 | 0.236 | 0.952 | 0.016 | 0.093 | 0.029 | 27.805 |
| starters | 1969-1994 | 0.626 | 0.446 | 0.759 | 0.662 | 0.227 | 0.905 | 0.010 | 0.047 | 0.006 | 28.313 |
| starters | 1995-2025 | 0.512 | 0.418 | 0.511 | 0.606 | 0.266 | 0.879 | 0.000 | 0.060 | 0.020 | 28.374 |
| relievers | 1969-1994 | 0.321 | 0.362 | 5.660 | 0.960 | 0.100 | 0.875 | 0.018 | 0.032 | 0.000 | 28.666 |
| relievers | 1995-2025 | 0.472 | 0.205 | 3.130 | 0.841 | 0.257 | 0.916 | 0.020 | 0.069 | 0.000 | 26.464 |

### 2d. Does it hold for players who were actually traded or signed?

A check only (nothing is fitted on it): rows for players who were traded, or signed as free agents, in the offseason before season t (every such transaction in the file, 15 October - 31 March). Out-of-sample projections against what happened.

| type | group | n | proj h1 | actual h1 | proj h2 | actual h2 | proj h3 | actual h3 |
|---|---|---|---|---|---|---|---|---|
| hitters | traded that winter | 2,375 | 0.78 | 0.75 | 0.71 | 0.72 | 0.62 | 0.61 |
| hitters | signed as a free agent that winter | 7,249 | 0.33 | 0.29 | 0.24 | 0.22 | 0.17 | 0.16 |
| hitters | neither | 35,903 | 0.74 | 0.74 | 0.70 | 0.71 | 0.64 | 0.65 |
| starters | traded that winter | 778 | 1.04 | 1.11 | 0.96 | 0.87 | 0.84 | 0.78 |
| starters | signed as a free agent that winter | 1,825 | 0.64 | 0.59 | 0.51 | 0.48 | 0.40 | 0.40 |
| starters | neither | 11,807 | 0.96 | 0.97 | 0.89 | 0.90 | 0.81 | 0.82 |
| relievers | traded that winter | 1,295 | 0.38 | 0.38 | 0.35 | 0.34 | 0.31 | 0.24 |
| relievers | signed as a free agent that winter | 4,799 | 0.19 | 0.17 | 0.15 | 0.14 | 0.12 | 0.12 |
| relievers | neither | 22,798 | 0.26 | 0.26 | 0.24 | 0.24 | 0.21 | 0.22 |

### 2e. The untouched season: 2026

No 2026 result was used to fit anything. Projections made with the final constants for every row whose target season is 2026:

| type | season ahead | n | RMSE | RMSE by-player test, all years | mean projected | mean actual |
|---|---|---|---|---|---|---|
| hitters | 1 | 910 | 1.074 | 1.132 | 0.659 | 0.587 |
| hitters | 2 | 948 | 1.052 | 1.175 | 0.586 | 0.496 |
| hitters | 3 | 966 | 1.072 | 1.167 | 0.524 | 0.438 |
| hitters | 5 | 872 | 0.839 | 1.069 | 0.371 | 0.256 |
| starters | 1 | 326 | 1.410 | 1.527 | 0.695 | 0.754 |
| starters | 2 | 331 | 1.314 | 1.547 | 0.609 | 0.584 |
| starters | 3 | 330 | 1.243 | 1.524 | 0.531 | 0.492 |
| starters | 5 | 312 | 1.070 | 1.384 | 0.393 | 0.359 |
| relievers | 1 | 843 | 0.611 | 0.776 | 0.182 | 0.167 |
| relievers | 2 | 858 | 0.569 | 0.784 | 0.156 | 0.147 |
| relievers | 3 | 900 | 0.521 | 0.756 | 0.124 | 0.115 |
| relievers | 5 | 823 | 0.542 | 0.667 | 0.095 | 0.087 |

## 3. Short track records

The formula needs no special case. A season before his debut is a season with no playing time: it adds nothing to the rate, so the ballast dominates (table at the top: three weeks of play leaves 26% / 13% / 2% of the weight on his own rate), and expected playing time is `c1` x what he has actually played. What a short record cannot shrink is the age term: a 23-year-old who has reached the majors gets the growth of the average 23-year-old big leaguer. Out-of-sample accuracy by how long he had been in the majors and how much he played last season:

| type | record | n | proj h1 | actual h1 | RMSE h1 | RMSE h1 last year carried | corr h1 | proj h3 | actual h3 | RMSE h3 | corr h3 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hitters | debuted last season, a few weeks (under 0.15 of a season) | 3,427 | 0.28 | 0.19 | 0.85 | 0.92 | 0.16 | 0.52 | 0.46 | 1.29 | 0.23 |
| hitters | debuted last season, part-time (0.15-0.5) | 1,140 | 0.53 | 0.58 | 1.29 | 1.40 | 0.38 | 0.75 | 0.98 | 1.71 | 0.38 |
| hitters | debuted last season, regular (0.5+) | 399 | 1.43 | 1.66 | 1.85 | 2.05 | 0.45 | 1.64 | 1.85 | 2.11 | 0.49 |
| hitters | two seasons since debut, played last season | 3,656 | 0.71 | 0.76 | 1.33 | 1.47 | 0.59 | 0.81 | 0.93 | 1.54 | 0.52 |
| hitters | three or more, played last season | 24,341 | 1.06 | 1.05 | 1.36 | 1.65 | 0.69 | 0.77 | 0.77 | 1.30 | 0.63 |
| starters | debuted last season, a few weeks (under 0.15 of a season) | 753 | 0.29 | 0.22 | 0.97 | 1.08 | 0.14 | 0.49 | 0.40 | 1.20 | 0.17 |
| starters | debuted last season, part-time (0.15-0.5) | 767 | 0.49 | 0.47 | 1.25 | 1.44 | 0.19 | 0.65 | 0.71 | 1.51 | 0.19 |
| starters | debuted last season, regular (0.5+) | 377 | 1.08 | 1.24 | 1.97 | 2.18 | 0.32 | 1.12 | 1.29 | 1.97 | 0.27 |
| starters | two seasons since debut, played last season | 1,395 | 0.90 | 0.90 | 1.62 | 1.93 | 0.41 | 0.92 | 0.88 | 1.61 | 0.36 |
| starters | three or more, played last season | 8,143 | 1.34 | 1.34 | 1.78 | 2.20 | 0.55 | 1.00 | 0.99 | 1.73 | 0.44 |
| relievers | debuted last season, a few weeks (under 0.15 of a season) | 1,416 | 0.13 | 0.12 | 0.63 | 0.68 | 0.07 | 0.20 | 0.20 | 0.83 | 0.14 |
| relievers | debuted last season, part-time (0.15-0.5) | 1,428 | 0.20 | 0.17 | 0.74 | 0.85 | 0.15 | 0.25 | 0.27 | 0.88 | 0.17 |
| relievers | debuted last season, regular (0.5+) | 949 | 0.48 | 0.44 | 1.12 | 1.32 | 0.33 | 0.46 | 0.45 | 1.14 | 0.21 |
| relievers | two seasons since debut, played last season | 2,628 | 0.36 | 0.34 | 0.93 | 1.17 | 0.33 | 0.33 | 0.36 | 1.01 | 0.25 |
| relievers | three or more, played last season | 12,495 | 0.41 | 0.42 | 0.98 | 1.26 | 0.35 | 0.29 | 0.28 | 0.87 | 0.29 |

Tested and not adopted: treating the seasons before a debut as 'missing' in the playing-time line (re-using the debut season's playing time for the season before). It turned the under-projection of first-year regulars into an over-projection of the same size and left RMSE unchanged.

## 4. In-season (trade deadline) version

**Rule.** Slide the three-season window forward to today. With a share f of the season played, this season to date is the newest 'season' (its WAR and playing time added in full), and each older season is counted partly at its old weight and partly at the next weight down (last season at `1 - f + f*a2`, the one before at `(1-f)*a2 + f*a3`, the one before that at `(1-f)*a3`); playing time is slid the same way. The level `v` is then computed as usual. The rest of this season is `(1-f)` of a season at a level between the chain's first value (f = 0) and `v` itself (f = 1); each later season is the same mix of the chain started this season and the chain started next season. At f = 0 this is exactly the offseason projection, and at f = 1 it is exactly the offseason projection made the day the season ends, so nothing jumps.

**Test data.** The WAR file is by stint, not by date, so 'to date' can only be seen for players who changed clubs. `build_inseason()` takes every player-season 1966-2021 (1981, 1994, 1995 and 2020 left out) with exactly two stints and a dated move between those two clubs inside the season: 4,210 player-seasons (2,806 trades, 487 waiver claims, 333 purchases, 530 release then signing). Stint 1 is the record on the day, stint 2 is the rest of the season. f is the share of the calendar between the first and last game of the season.

**The blend weight.** One free number was tried: kappa, the weight of this season's record relative to a completed season's (1 = the rule above). Squared error relative to kappa = 1, averaged over the three player types:

| kappa | rest-of-season squared error (1.0 = kappa 1) | next-season squared error (1.0 = kappa 1) |
|---|---|---|
| 0.4 | 1.0089 | 1.0110 |
| 0.6 | 1.0048 | 1.0051 |
| 0.8 | 1.0019 | 1.0016 |
| 1.0 | 1.0000 | 1.0000 |
| 1.2 | 0.9990 | 0.9997 |
| 1.4 | 0.9986 | 1.0005 |
| 1.6 | 0.9987 | 1.0019 |
| 2.0 | 1.0000 | 1.0063 |

The curve is flat: the best kappa is 1.4 for the rest of the season and 1.1 for next season, and each beats kappa = 1 by 0.14% and 0.03% of squared error. **Recommendation: kappa = 1, no fitted constant.**

**Accuracy.** 'This season ignored' is the offseason projection made before the season; 'pace to date' is WAR to date x (1-f)/f; 'simple variant' is the same window with the rest of the season = (1-f) x the chain's first value and later seasons = the following values (no blending of the two chains); 'knowing the full season' is the ordinary offseason projection made after the season (a floor for next season).

| type | n | target | mean actual | mean projected | RMSE this season ignored | RMSE pace to date | RMSE sliding window | RMSE simple variant | RMSE knowing the full season | corr sliding window |
|---|---|---|---|---|---|---|---|---|---|---|
| hitters | 2,049 | rest of season | 0.262 | 0.320 | 0.748 | 1.071 | 0.725 | 0.722 |  | 0.454 |
| hitters | 2,049 | next season | 0.503 | 0.613 | 1.180 |  | 1.132 | 1.123 | 1.095 | 0.498 |
| starters | 717 | rest of season | 0.404 | 0.419 | 0.968 | 1.528 | 0.955 | 0.957 |  | 0.443 |
| starters | 717 | next season | 0.849 | 0.866 | 1.617 |  | 1.569 | 1.572 | 1.512 | 0.450 |
| relievers | 1,444 | rest of season | 0.196 | 0.184 | 0.645 | 1.087 | 0.637 | 0.638 |  | 0.211 |
| relievers | 1,444 | next season | 0.326 | 0.349 | 0.993 |  | 0.975 | 0.973 | 0.947 | 0.137 |

**Calibration by group** (mean WAR):

| type | group | n | rest of season: projected | rest of season: actual | next season: projected | next season: actual |
|---|---|---|---|---|---|---|
| hitters | traded | 1,396 | 0.40 | 0.35 | 0.78 | 0.69 |
| hitters | waived, sold or released | 653 | 0.16 | 0.07 | 0.25 | 0.11 |
| hitters | before 35% of the season | 415 | 0.45 | 0.37 | 0.50 | 0.44 |
| hitters | 35-60% | 579 | 0.35 | 0.27 | 0.57 | 0.48 |
| hitters | 60-72% (the deadline) | 631 | 0.33 | 0.27 | 0.81 | 0.65 |
| hitters | after 72% | 424 | 0.13 | 0.13 | 0.49 | 0.38 |
| starters | traded | 524 | 0.49 | 0.49 | 1.04 | 1.05 |
| starters | waived, sold or released | 193 | 0.22 | 0.18 | 0.40 | 0.29 |
| starters | before 35% of the season | 119 | 0.59 | 0.46 | 0.67 | 0.59 |
| starters | 35-60% | 192 | 0.50 | 0.42 | 0.82 | 0.78 |
| starters | 60-72% (the deadline) | 275 | 0.40 | 0.45 | 1.00 | 1.08 |
| starters | after 72% | 131 | 0.19 | 0.25 | 0.82 | 0.69 |
| relievers | traded | 886 | 0.22 | 0.25 | 0.42 | 0.42 |
| relievers | waived, sold or released | 558 | 0.13 | 0.11 | 0.24 | 0.18 |
| relievers | before 35% of the season | 282 | 0.31 | 0.32 | 0.34 | 0.41 |
| relievers | 35-60% | 389 | 0.22 | 0.21 | 0.35 | 0.32 |
| relievers | 60-72% (the deadline) | 501 | 0.16 | 0.15 | 0.38 | 0.34 |
| relievers | after 72% | 272 | 0.06 | 0.13 | 0.30 | 0.22 |

## 5. Uncertainty and the risk factor

All from out-of-sample errors (actual minus projected WAR, 162-game basis).

### 5a. Spread by player type, age and horizon

| type | who | age | n | mean projected h1 | SD h1 | SD h2 | SD h3 | SD h5 | SD h7 |
|---|---|---|---|---|---|---|---|---|---|
| hitters | all | 25 or under | 7,992 | 0.83 | 1.39 | 1.60 | 1.71 | 1.69 | 1.61 |
| hitters | all | 26-28 | 12,592 | 0.77 | 1.20 | 1.26 | 1.25 | 1.18 | 0.98 |
| hitters | all | 29-31 | 11,373 | 0.71 | 1.12 | 1.11 | 1.07 | 0.88 | 0.68 |
| hitters | all | 32-34 | 7,537 | 0.61 | 1.02 | 0.95 | 0.85 | 0.63 | 0.40 |
| hitters | all | 35 and up | 6,886 | 0.34 | 0.77 | 0.66 | 0.55 | 0.33 | 0.15 |
| hitters | projected 1.5+ WAR next season | 25 or under | 1,277 | 2.81 | 2.10 | 2.25 | 2.33 | 2.32 | 2.35 |
| hitters | projected 1.5+ WAR next season | 26-28 | 2,360 | 2.87 | 1.98 | 2.08 | 2.04 | 2.04 | 1.76 |
| hitters | projected 1.5+ WAR next season | 29-31 | 2,115 | 2.80 | 1.93 | 1.97 | 1.96 | 1.68 | 1.34 |
| hitters | projected 1.5+ WAR next season | 32-34 | 1,193 | 2.70 | 1.83 | 1.79 | 1.74 | 1.37 | 0.89 |
| hitters | projected 1.5+ WAR next season | 35 and up | 572 | 2.39 | 1.78 | 1.73 | 1.51 | 0.96 | 0.47 |
| starters | all | 25 or under | 3,616 | 0.85 | 1.59 | 1.70 | 1.73 | 1.69 | 1.59 |
| starters | all | 26-28 | 4,266 | 0.95 | 1.55 | 1.57 | 1.55 | 1.42 | 1.24 |
| starters | all | 29-31 | 3,059 | 0.99 | 1.56 | 1.54 | 1.51 | 1.33 | 1.08 |
| starters | all | 32-34 | 1,916 | 0.99 | 1.56 | 1.53 | 1.47 | 1.18 | 0.95 |
| starters | all | 35 and up | 1,870 | 0.80 | 1.32 | 1.22 | 1.08 | 0.83 | 0.52 |
| starters | projected 1.5+ WAR next season | 25 or under | 600 | 2.42 | 2.38 | 2.33 | 2.44 | 2.37 | 2.16 |
| starters | projected 1.5+ WAR next season | 26-28 | 1,037 | 2.49 | 2.26 | 2.29 | 2.33 | 2.11 | 1.92 |
| starters | projected 1.5+ WAR next season | 29-31 | 819 | 2.50 | 2.23 | 2.25 | 2.25 | 2.03 | 1.70 |
| starters | projected 1.5+ WAR next season | 32-34 | 504 | 2.54 | 2.24 | 2.19 | 2.22 | 1.90 | 1.51 |
| starters | projected 1.5+ WAR next season | 35 and up | 406 | 2.49 | 2.19 | 2.12 | 1.97 | 1.59 | 1.01 |
| relievers | all | 25 or under | 3,902 | 0.35 | 1.01 | 1.16 | 1.15 | 1.11 | 0.98 |
| relievers | all | 26-28 | 9,061 | 0.26 | 0.81 | 0.80 | 0.81 | 0.70 | 0.56 |
| relievers | all | 29-31 | 8,005 | 0.23 | 0.76 | 0.73 | 0.66 | 0.53 | 0.44 |
| relievers | all | 32-34 | 4,731 | 0.23 | 0.69 | 0.65 | 0.57 | 0.47 | 0.29 |
| relievers | all | 35 and up | 4,012 | 0.17 | 0.60 | 0.53 | 0.44 | 0.28 | 0.15 |
| relievers | projected 0.5+ WAR next season | 25 or under | 753 | 0.88 | 1.59 | 1.66 | 1.57 | 1.54 | 1.44 |
| relievers | projected 0.5+ WAR next season | 26-28 | 1,534 | 0.86 | 1.36 | 1.28 | 1.32 | 1.11 | 0.86 |
| relievers | projected 0.5+ WAR next season | 29-31 | 1,369 | 0.82 | 1.33 | 1.26 | 1.15 | 0.95 | 0.81 |
| relievers | projected 0.5+ WAR next season | 32-34 | 801 | 0.78 | 1.24 | 1.14 | 0.99 | 0.82 | 0.57 |
| relievers | projected 0.5+ WAR next season | 35 and up | 437 | 0.73 | 1.24 | 1.11 | 0.95 | 0.59 | 0.36 |

### 5b. A formula for the spread

The spread depends mostly on **how much is projected**, not on age as such: an older player's spread at long horizons is small only because his projection is. Fitted on 20 equal-count buckets of next season's projection:

```
SD of one season, h seasons ahead   = (s0 + s1*sqrt(max(projected WAR, 0))) * (1 + sh*(h-1))
SD of the total over several seasons = sqrt((1-rho)*sum(SD^2) + rho*sum(SD)^2)      (a player's errors move together)
```

| type | s0 | s1 | sh | rho | SD at 1 WAR | SD at 3 WAR |
|---|---|---|---|---|---|---|
| hitters | 0.45 | 0.95 | 0.03 | 0.44 | 1.40 | 2.09 |
| starters | 0.42 | 1.21 | 0.03 | 0.39 | 1.63 | 2.52 |
| relievers | 0.11 | 1.38 | 0.02 | 0.32 | 1.49 | 2.50 |

| type | season ahead | projected WAR | n | mean projected | actual spread (RMS error) | formula |
|---|---|---|---|---|---|---|
| hitters | 1 | (-1.0, 0.1] | 19,616 | 0.01 | 0.42 | 0.51 |
| hitters | 1 | (0.1, 0.5] | 10,585 | 0.28 | 0.95 | 0.95 |
| hitters | 1 | (0.5, 1.0] | 4,980 | 0.71 | 1.40 | 1.25 |
| hitters | 1 | (1.0, 2.0] | 5,048 | 1.45 | 1.68 | 1.59 |
| hitters | 1 | (2.0, 3.0] | 2,756 | 2.44 | 1.97 | 1.93 |
| hitters | 1 | (3.0, 4.5] | 1,867 | 3.61 | 2.07 | 2.25 |
| hitters | 1 | (4.5, 30.0] | 618 | 5.36 | 2.22 | 2.64 |
| hitters | 5 | (-1.0, 0.1] | 25,618 | 0.00 | 0.44 | 0.53 |
| hitters | 5 | (0.1, 0.5] | 5,503 | 0.28 | 1.08 | 1.07 |
| hitters | 5 | (0.5, 1.0] | 4,301 | 0.73 | 1.48 | 1.42 |
| hitters | 5 | (1.0, 2.0] | 4,255 | 1.40 | 1.92 | 1.77 |
| hitters | 5 | (2.0, 3.0] | 1,332 | 2.41 | 2.33 | 2.16 |
| hitters | 5 | (3.0, 4.5] | 625 | 3.55 | 2.35 | 2.52 |
| hitters | 5 | (4.5, 30.0] | 117 | 5.23 | 2.69 | 2.95 |
| starters | 1 | (-1.0, 0.1] | 3,000 | 0.02 | 0.51 | 0.57 |
| starters | 1 | (0.1, 0.5] | 3,919 | 0.29 | 1.04 | 1.07 |
| starters | 1 | (0.5, 1.0] | 2,499 | 0.73 | 1.57 | 1.45 |
| starters | 1 | (1.0, 2.0] | 2,905 | 1.45 | 1.97 | 1.88 |
| starters | 1 | (2.0, 3.0] | 1,337 | 2.44 | 2.27 | 2.31 |
| starters | 1 | (3.0, 4.5] | 606 | 3.56 | 2.45 | 2.70 |
| starters | 1 | (4.5, 30.0] | 135 | 5.15 | 2.83 | 3.16 |
| starters | 5 | (-1.0, 0.1] | 4,366 | 0.01 | 0.58 | 0.54 |
| starters | 5 | (0.1, 0.5] | 3,258 | 0.29 | 1.09 | 1.18 |
| starters | 5 | (0.5, 1.0] | 2,867 | 0.73 | 1.54 | 1.61 |
| starters | 5 | (1.0, 2.0] | 2,156 | 1.37 | 2.14 | 2.04 |
| starters | 5 | (2.0, 3.0] | 406 | 2.32 | 2.64 | 2.51 |
| starters | 5 | (3.0, 4.5] | 63 | 3.36 | 2.86 | 2.92 |
| starters | 5 | (4.5, 30.0] | 1 | 5.61 | 2.39 | 3.64 |
| relievers | 1 | (-1.0, 0.05] | 10,012 | 0.01 | 0.25 | 0.25 |
| relievers | 1 | (0.05, 0.2] | 7,052 | 0.12 | 0.57 | 0.58 |
| relievers | 1 | (0.2, 0.5] | 7,007 | 0.33 | 0.91 | 0.90 |
| relievers | 1 | (0.5, 1.0] | 3,782 | 0.69 | 1.27 | 1.25 |
| relievers | 1 | (1.0, 30.0] | 1,015 | 1.36 | 1.67 | 1.72 |
| relievers | 5 | (-1.0, 0.05] | 11,636 | 0.01 | 0.26 | 0.26 |
| relievers | 5 | (0.05, 0.2] | 7,558 | 0.11 | 0.61 | 0.62 |
| relievers | 5 | (0.2, 0.5] | 4,784 | 0.31 | 0.95 | 0.96 |
| relievers | 5 | (0.5, 1.0] | 1,326 | 0.67 | 1.41 | 1.34 |
| relievers | 5 | (1.0, 30.0] | 144 | 1.26 | 2.32 | 1.80 |

**Multi-season totals** for players projected 1.5+ WAR next season (0.5+ for relievers). The spread of a total is far wider than independent errors would give:

| type | seasons | n | mean projected total | actual spread of the total | formula | if errors were independent |
|---|---|---|---|---|---|---|
| hitters | 1 | 7,366 | 2.78 | 1.96 | 2.03 | 2.03 |
| hitters | 2 | 7,221 | 5.30 | 3.31 | 3.43 | 2.85 |
| hitters | 3 | 7,084 | 7.51 | 4.59 | 4.76 | 3.47 |
| hitters | 4 | 6,943 | 9.39 | 5.85 | 6.03 | 3.95 |
| hitters | 5 | 6,798 | 10.95 | 7.02 | 7.22 | 4.35 |
| hitters | 6 | 6,655 | 12.18 | 8.07 | 8.32 | 4.66 |
| starters | 1 | 3,320 | 2.49 | 2.26 | 2.33 | 2.33 |
| starters | 2 | 3,274 | 4.70 | 3.76 | 3.84 | 3.25 |
| starters | 3 | 3,223 | 6.62 | 5.25 | 5.25 | 3.93 |
| starters | 4 | 3,172 | 8.25 | 6.66 | 6.59 | 4.46 |
| starters | 5 | 3,116 | 9.63 | 7.97 | 7.86 | 4.90 |
| starters | 6 | 3,069 | 10.75 | 9.19 | 9.04 | 5.26 |
| relievers | 1 | 4,797 | 0.83 | 1.36 | 1.37 | 1.37 |
| relievers | 2 | 4,716 | 1.54 | 2.16 | 2.17 | 1.89 |
| relievers | 3 | 4,633 | 2.15 | 2.88 | 2.89 | 2.26 |
| relievers | 4 | 4,552 | 2.66 | 3.52 | 3.55 | 2.54 |
| relievers | 5 | 4,462 | 3.08 | 4.12 | 4.16 | 2.76 |
| relievers | 6 | 4,367 | 3.43 | 4.68 | 4.72 | 2.94 |

### 5c. How often a projection busts

Same players, three-season totals: share whose actual total was under half the projected total (bust) or over one and a half times it (boom).

| type | age | n | mean projected (3 seasons) | mean actual | bust (under half) | boom (over 1.5x) | SD / projected |
|---|---|---|---|---|---|---|---|
| hitters | 27 or under | 2,634 | 8.43 | 8.96 | 0.20 | 0.24 | 0.59 |
| hitters | 28-31 | 2,765 | 7.56 | 7.35 | 0.26 | 0.20 | 0.59 |
| hitters | 32 and up | 1,685 | 5.97 | 5.48 | 0.32 | 0.20 | 0.67 |
| starters | 27 or under | 1,258 | 6.90 | 6.98 | 0.31 | 0.26 | 0.80 |
| starters | 28-31 | 1,094 | 6.59 | 6.49 | 0.33 | 0.23 | 0.78 |
| starters | 32 and up | 871 | 6.23 | 5.96 | 0.36 | 0.23 | 0.81 |
| relievers | 27 or under | 1,679 | 2.48 | 2.49 | 0.44 | 0.28 | 1.30 |
| relievers | 28-31 | 1,788 | 2.10 | 2.04 | 0.43 | 0.29 | 1.33 |
| relievers | 32 and up | 1,166 | 1.76 | 1.68 | 0.46 | 0.27 | 1.38 |

### 5d. The face-value gap

`face_value()` is the same projection with no ballast (R = 0): his rate is exactly his weighted WAR per full season. The gap (face value minus projection, three-season totals) is what a buyer who believes the record overpays by. Same players as above, split by the size of the gap:

| type | face-value gap | n | mean gap (WAR, 3 seasons) | mean projected | actual minus projected | spread of actual minus projected |
|---|---|---|---|---|---|---|
| hitters | smallest third | 2,362 | 0.14 | 5.14 | -0.19 | 4.13 |
| hitters | middle third | 2,361 | 0.49 | 6.78 | -0.04 | 4.56 |
| hitters | largest third | 2,361 | 1.07 | 10.59 | 0.22 | 5.05 |
| starters | smallest third | 1,075 | 0.16 | 4.94 | -0.30 | 4.72 |
| starters | middle third | 1,074 | 0.68 | 6.14 | -0.18 | 5.19 |
| starters | largest third | 1,074 | 1.54 | 8.76 | 0.25 | 5.79 |
| relievers | smallest third | 1,545 | -0.15 | 1.79 | -0.15 | 2.84 |
| relievers | middle third | 1,544 | 0.97 | 1.93 | -0.10 | 2.62 |
| relievers | largest third | 1,544 | 2.40 | 2.74 | 0.13 | 3.14 |

If the regression is right, 'actual minus projected' is near zero in every row (the gap is money a face-value buyer loses on average, and the projection has already taken it out).

### 5e. Proposed definition of risk

Two numbers, both in WAR over the seasons the club is buying, both computed from the decision-day record only (`risk()` in the code):

1. **Spread**: the SD of actual minus projected total WAR from the formula in 5b. This is the honest width of the bet. It is what should decide how firmly a verdict is stated: a difference between two sides of a deal that is a small fraction of the spread is a coin flip.
2. **Face-value gap**: projected total with the record at face value minus the projection (5d). This is the part of a face-value price that history says is not there. It is the natural 'neutralise the risk input' switch for the key-factor test: re-grade the deal with `face_value()` in place of `project()` and see how far the answer moves.

One summary number if the game wants one: `risk_index = spread / (spread + projected)`, between 0 and 1 (the share of the bet that is noise). Typical sizes, three-season window, players projected as regulars:

| type | age | n | median projected (3 seasons) | median spread | median risk index | median face-value gap | gap, 10th-90th percentile |
|---|---|---|---|---|---|---|---|
| hitters | 27 or under | 2,753 | 7.51 | 4.79 | 0.39 | 0.54 | +0.0 to +1.3 |
| hitters | 28-31 | 2,889 | 6.77 | 4.60 | 0.40 | 0.49 | +0.1 to +1.1 |
| hitters | 32 and up | 1,736 | 5.31 | 4.17 | 0.44 | 0.42 | +0.1 to +0.9 |
| starters | 27 or under | 1,286 | 6.26 | 5.15 | 0.45 | 0.71 | +0.0 to +1.8 |
| starters | 28-31 | 1,140 | 5.89 | 5.02 | 0.46 | 0.65 | +0.1 to +1.6 |
| starters | 32 and up | 895 | 5.57 | 4.90 | 0.47 | 0.71 | +0.1 to +1.6 |
| relievers | 27 or under | 1,732 | 2.17 | 2.91 | 0.57 | 0.85 | -0.7 to +2.9 |
| relievers | 28-31 | 1,859 | 1.83 | 2.69 | 0.60 | 1.00 | -0.2 to +2.7 |
| relievers | 32 and up | 1,221 | 1.53 | 2.47 | 0.62 | 1.05 | +0.0 to +2.3 |

For the rest of a season in a deadline deal, use `sqrt(1-f)` x the one-season spread at his full-season level; against the split-stint data that formula is 0.90 / 0.92 / 0.96 of the measured spread's size (measured / formula; hitters / starters / relievers).

## 6. Reference implementation

```python
project(history, age, kind, horizon_years, in_season=None) -> list of projected WAR by season
#   history   [(war, playing_time[, season_games]), ...]  last three completed seasons, most recent first
#             playing time = PA for hitters, innings for pitchers; a season he did not play is (0, 0) or left off
#   age       baseball age (30 June) in the season the decision is about;  kind  'H' | 'SP' | 'RP'
#   in_season {'war': WAR to date, 'pt': PA or IP to date, 'frac': share of the season played}
#   returns   offseason: [season t, t+1, ...];  in season: [rest of this season, t+1, ...]
face_value(...)   same arguments: the record taken at face value (no ballast)
spread(kind, projected, h=1), spread_total(kind, [projected by season])   SD of actual minus projected
risk(...)         {'projected', 'sd', 'face_gap', 'risk_war', 'risk_index'}
CONSTANTS         every fitted constant in one dict;  check_examples()  runs the examples below and the invariants
```

| example | call | result |
|---|---|---|
| steady 4-WAR everyday hitter at 28 | project([(4.0, 650), (4.0, 650), (4.0, 650)], 28, 'H', 5) | [3.35, 3.12, 2.81, 2.46, 2.07] |
| same record at 34 | project([(4.0, 650), (4.0, 650), (4.0, 650)], 34, 'H', 5) | [2.82, 2.16, 1.54, 0.98, 0.5] |
| breakout: 6 WAR after 2 and 2, age 26 | project([(6.0, 680), (2.0, 600), (2.0, 550)], 26, 'H', 5) | [3.66, 3.59, 3.43, 3.19, 2.88] |
| rookie, one season, 3 WAR in 600 PA, age 23 | project([(3.0, 600)], 23, 'H', 6) | [2.29, 2.51, 2.64, 2.68, 2.63, 2.51] |
| a few weeks: 0.5 WAR in 60 PA, age 23 | project([(0.5, 60)], 23, 'H', 6) | [0.57, 0.84, 1.03, 1.13, 1.14, 1.09] |
| a few weeks: -0.3 WAR in 60 PA, age 23 | project([(-0.3, 60)], 23, 'H', 6) | [0.43, 0.71, 0.9, 1.0, 1.02, 0.97] |
| missed last season, 3 WAR the two before, age 30 | project([(0.0, 0), (3.0, 620), (3.0, 640)], 30, 'H', 3) | [0.47, 0.34, 0.19] |
| ace: 6, 5, 5 WAR in 200+ IP, age 29 | project([(6.0, 215), (5.0, 205), (5.0, 210)], 29, 'SP', 5) | [3.72, 3.27, 2.84, 2.44, 2.06] |
| one good half-season starter, age 24 | project([(2.0, 90)], 24, 'SP', 6) | [1.0, 1.08, 1.08, 1.04, 0.94, 0.83] |
| closer: 2.5, 2.0, 1.5 WAR in 65 IP, age 30 | project([(2.5, 68), (2.0, 65), (1.5, 62)], 30, 'RP', 3) | [0.95, 0.79, 0.64] |
| deadline: 4-WAR hitter at 28 with 3.0 WAR in 430 PA, two-thirds through | project([(4.0, 650), (4.0, 650), (4.0, 650)], 28, 'H', 3, {'war': 3.0, 'pt': 430, 'frac': 0.667}) | [1.19, 3.33, 3.01] |
| deadline: same hitter with 0.5 WAR in 430 PA | project([(4.0, 650), (4.0, 650), (4.0, 650)], 28, 'H', 3, {'war': 0.5, 'pt': 430, 'frac': 0.667}) | [0.86, 2.4, 2.15] |
| deadline: rookie starter, no earlier record, 2.0 WAR in 110 IP, age 24 | project([], 24, 'SP', 4, {'war': 2.0, 'pt': 110, 'frac': 0.667}) | [0.34, 1.08, 1.09, 1.04] |

These are computed with the `CONSTANTS` written in the file. Invariants asserted by `check_examples()`: results are never negative; more WAR in the record raises every season; an older man with the same record is lower in every season; f = 0 with nothing played equals the offseason answer; f = 1 leaves nothing this season and equals the offseason answer with this season moved into the record; face value is above the projection for a good record and below it for a poor one; a short season's playing time is scaled up; the spread grows with the projection and the number of seasons.

## 7. Calibration: mean projected against mean actual

Out-of-sample projections, WAR per 162 games, seasons 1, 3 and 5 ahead. Deciles are of next season's projection (ties at zero merge the lowest groups).

**Hitters, by age in season t**

| age | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| 23 or under | 2,377 | 0.86 | 0.94 | 1.36 | 1.43 | 1.52 | 1.46 |
| 24-25 | 5,480 | 0.81 | 0.87 | 0.98 | 1.04 | 0.89 | 0.88 |
| 26-27 | 8,063 | 0.78 | 0.83 | 0.71 | 0.74 | 0.53 | 0.59 |
| 28-29 | 8,356 | 0.74 | 0.73 | 0.57 | 0.59 | 0.37 | 0.37 |
| 30-31 | 7,034 | 0.71 | 0.69 | 0.46 | 0.44 | 0.23 | 0.25 |
| 32-33 | 5,286 | 0.65 | 0.58 | 0.34 | 0.33 | 0.13 | 0.16 |
| 34-35 | 3,865 | 0.50 | 0.44 | 0.21 | 0.22 | 0.05 | 0.07 |
| 36 and up | 5,009 | 0.30 | 0.23 | 0.07 | 0.07 | 0.01 | 0.02 |

**Hitters, by size of next season's projection**

| group | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| group 1 of 7 | 18,188 | 0.01 | 0.01 | 0.00 | 0.03 | 0.00 | 0.02 |
| group 2 of 7 | 4,547 | 0.13 | 0.11 | 0.10 | 0.16 | 0.06 | 0.13 |
| group 3 of 7 | 4,547 | 0.27 | 0.20 | 0.29 | 0.29 | 0.23 | 0.26 |
| group 4 of 7 | 4,547 | 0.47 | 0.43 | 0.53 | 0.55 | 0.50 | 0.51 |
| group 5 of 7 | 4,547 | 0.87 | 0.85 | 0.66 | 0.71 | 0.46 | 0.54 |
| group 6 of 7 | 4,547 | 1.64 | 1.62 | 1.23 | 1.17 | 0.78 | 0.76 |
| group 7 of 7 | 4,547 | 3.37 | 3.44 | 2.72 | 2.71 | 1.96 | 1.92 |

**Starters, by age in season t**

| age | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| 23 or under | 1,118 | 0.84 | 0.94 | 1.10 | 1.19 | 1.10 | 1.06 |
| 24-25 | 2,446 | 0.86 | 0.90 | 0.90 | 0.87 | 0.76 | 0.75 |
| 26-27 | 2,878 | 0.95 | 0.95 | 0.81 | 0.82 | 0.60 | 0.62 |
| 28-29 | 2,421 | 0.98 | 0.98 | 0.74 | 0.76 | 0.50 | 0.52 |
| 30-31 | 1,852 | 1.00 | 1.01 | 0.71 | 0.70 | 0.44 | 0.48 |
| 32-33 | 1,340 | 1.01 | 0.98 | 0.67 | 0.67 | 0.38 | 0.40 |
| 34-35 | 962 | 0.94 | 0.88 | 0.56 | 0.56 | 0.29 | 0.28 |
| 36 and up | 1,384 | 0.77 | 0.72 | 0.40 | 0.36 | 0.16 | 0.18 |

**Starters, by size of next season's projection**

| group | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| group 1 of 9 | 2,888 | 0.02 | 0.05 | 0.01 | 0.08 | 0.01 | 0.06 |
| group 2 of 9 | 1,433 | 0.15 | 0.16 | 0.13 | 0.16 | 0.09 | 0.13 |
| group 3 of 9 | 1,440 | 0.29 | 0.27 | 0.32 | 0.33 | 0.26 | 0.25 |
| group 4 of 9 | 1,440 | 0.45 | 0.36 | 0.49 | 0.57 | 0.42 | 0.52 |
| group 5 of 9 | 1,440 | 0.67 | 0.61 | 0.59 | 0.61 | 0.43 | 0.50 |
| group 6 of 9 | 1,440 | 0.99 | 1.04 | 0.79 | 0.77 | 0.55 | 0.53 |
| group 7 of 9 | 1,440 | 1.41 | 1.36 | 1.09 | 0.99 | 0.76 | 0.68 |
| group 8 of 9 | 1,440 | 1.99 | 1.94 | 1.51 | 1.35 | 1.05 | 0.90 |
| group 9 of 9 | 1,440 | 3.28 | 3.43 | 2.50 | 2.54 | 1.80 | 1.85 |

**Relievers, by age in season t**

| age | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| 23 or under | 898 | 0.41 | 0.46 | 0.61 | 0.59 | 0.60 | 0.55 |
| 24-25 | 2,957 | 0.34 | 0.33 | 0.37 | 0.38 | 0.30 | 0.30 |
| 26-27 | 5,665 | 0.28 | 0.27 | 0.22 | 0.24 | 0.16 | 0.19 |
| 28-29 | 6,127 | 0.23 | 0.23 | 0.17 | 0.19 | 0.11 | 0.14 |
| 30-31 | 4,775 | 0.23 | 0.24 | 0.16 | 0.17 | 0.09 | 0.09 |
| 32-33 | 3,332 | 0.24 | 0.23 | 0.14 | 0.12 | 0.08 | 0.09 |
| 34-35 | 2,216 | 0.22 | 0.19 | 0.12 | 0.12 | 0.06 | 0.06 |
| 36 and up | 2,898 | 0.16 | 0.15 | 0.08 | 0.06 | 0.03 | 0.02 |

**Relievers, by size of next season's projection**

| group | n | proj h1 | actual h1 | proj h3 | actual h3 | proj h5 | actual h5 |
|---|---|---|---|---|---|---|---|
| group 1 of 9 | 5,774 | 0.00 | 0.01 | 0.00 | 0.02 | 0.00 | 0.01 |
| group 2 of 9 | 2,887 | 0.02 | 0.03 | 0.01 | 0.03 | 0.01 | 0.02 |
| group 3 of 9 | 2,886 | 0.05 | 0.06 | 0.04 | 0.04 | 0.03 | 0.04 |
| group 4 of 9 | 2,887 | 0.10 | 0.10 | 0.08 | 0.10 | 0.06 | 0.09 |
| group 5 of 9 | 2,887 | 0.17 | 0.15 | 0.15 | 0.17 | 0.11 | 0.14 |
| group 6 of 9 | 2,886 | 0.25 | 0.22 | 0.23 | 0.25 | 0.18 | 0.15 |
| group 7 of 9 | 2,887 | 0.37 | 0.35 | 0.30 | 0.28 | 0.22 | 0.24 |
| group 8 of 9 | 2,887 | 0.54 | 0.52 | 0.39 | 0.39 | 0.26 | 0.25 |
| group 9 of 9 | 2,887 | 1.00 | 1.03 | 0.73 | 0.70 | 0.49 | 0.50 |

**Where it is off, by recent playing time and age** (actual minus projected, hitters; the pattern is the same but smaller for pitchers):

| played last season | season ahead | 23 or under | 24-25 | 26-27 | 28-30 | 31-33 | 34 and up |
|---|---|---|---|---|---|---|---|
| did not play last season | 1 | -0.17 | -0.06 | -0.02 | 0.01 | 0.01 | 0.01 |
| did not play last season | 3 | -0.04 | -0.04 | 0.02 | 0.02 | 0.01 | 0.01 |
| did not play last season | 5 | 0.04 | -0.05 | 0.04 | 0.01 | 0.00 | 0.00 |
| under 0.15 of a season | 1 | -0.14 | -0.08 | -0.04 | 0.02 | -0.02 | -0.00 |
| under 0.15 of a season | 3 | -0.13 | -0.12 | 0.06 | 0.07 | 0.01 | 0.01 |
| under 0.15 of a season | 5 | -0.29 | -0.08 | 0.11 | 0.06 | 0.00 | 0.01 |
| 0.15-0.5 | 1 | 0.22 | 0.11 | 0.03 | 0.02 | -0.04 | -0.07 |
| 0.15-0.5 | 3 | 0.29 | 0.19 | 0.05 | 0.05 | 0.06 | 0.02 |
| 0.15-0.5 | 5 | 0.19 | 0.16 | 0.11 | 0.11 | 0.05 | -0.00 |
| 0.5 or more | 1 | 0.49 | 0.25 | 0.16 | -0.05 | -0.15 | -0.20 |
| 0.5 or more | 3 | 0.37 | 0.20 | -0.02 | -0.07 | -0.12 | -0.01 |
| 0.5 or more | 5 | 0.15 | -0.03 | -0.00 | -0.08 | 0.05 | 0.06 |

## 8. What was tried, and where the projection is weak

Forms compared on the same rows (all fitted jointly on eight horizons; RMSE differences between them are under 1%):

- *The current pipeline form* (rate x playing time with playing time only ever shrinking; 14 constants). Same RMSE; its one playing-time line has to serve every horizon, so next season comes out compressed: the top tenth is projected low and players who did not play last season high (column in 2a, and the decile tables it produces are worse at season 1).
- *Aging on the rate, decay on playing time, with playing time drifting toward a long-run share* (14 constants): no better.
- *The form adopted* with one keep-rate for all ages, with a young-player multiplier, with growth proportional to playing time, with a free ballast mean: each within 0.3% of RMSE; dropped for simplicity or because the ballast stopped meaning anything.
- *Floor at zero inside the chain*: kept. It is what lets old marginal players fall away faster than old stars without another constant.

Known weak spots (all visible in the tables above):

- **Young regulars are projected low, old regulars high, in the first season.** Hitters 23 or under who played half a season or more: +0.49 WAR (actual minus projected) in season 1, +0.37 in season 3; 34 and up: -0.20 in season 1. The age bands as a whole are within the gaps listed in section 7.
- **A man who missed all of last season after a good one** is projected at about half of what such players produced: hitters 0.40 projected against 0.85 actual (n = 46; only 57% played at all), starters 0.55 against 0.73 (n = 52; 62% played). A club that trades for or signs such a man knows he is coming back; the projection does not. These moves are rare and easy to flag.
- **Relievers are close to unpredictable** (correlation under 0.4 one season ahead); the projection is mostly the league rate times expected innings.
- **Players who are moved are not a random sample** (2d and section 4).
- No minor-league record, no position, no injury report, no split of WAR into bat and glove: two players with the same three WAR lines, playing time and age get the same projection.

## Constants

```json
{
 "full_season": {
  "H": 650.0,
  "SP": 600.0,
  "RP": 195.0
 },
 "gamma": 0.4,
 "kappa": 1.0,
 "H": {
  "a2": 0.579,
  "a3": 0.447,
  "R": 0.279,
  "c1": 0.72,
  "c2": 0.21,
  "keep": 0.964,
  "fade": 0.018,
  "grow": 0.08,
  "drop": 0.026,
  "peak": 27.67,
  "mu": 2.135
 },
 "SP": {
  "a2": 0.557,
  "a3": 0.427,
  "R": 0.646,
  "c1": 0.632,
  "c2": 0.252,
  "keep": 0.894,
  "fade": 0.005,
  "grow": 0.055,
  "drop": 0.013,
  "peak": 28.23,
  "mu": 2.055
 },
 "RP": {
  "a2": 0.425,
  "a3": 0.288,
  "R": 4.099,
  "c1": 0.894,
  "c2": 0.179,
  "keep": 0.892,
  "fade": 0.018,
  "grow": 0.045,
  "drop": 0.0,
  "peak": 27.49,
  "mu": 0.517
 },
 "spread": {
  "H": {
   "s0": 0.45,
   "s1": 0.95,
   "sh": 0.03,
   "rho": 0.44
  },
  "SP": {
   "s0": 0.42,
   "s1": 1.21,
   "sh": 0.03,
   "rho": 0.39
  },
  "RP": {
   "s0": 0.11,
   "s1": 1.38,
   "sh": 0.02,
   "rho": 0.32
  }
 }
}
```

`CONSTANTS` in `research/projection.py` DIFFERS from this refit: spread.H.sh: file 0.05 vs refit 0.03; spread.H.rho: file 0.4 vs refit 0.44; spread.SP.s0: file 0.43 vs refit 0.42; spread.SP.s1: file 1.2 vs refit 1.21; spread.SP.sh: file 0.05 vs refit 0.03; spread.SP.rho: file 0.35 vs refit 0.39; spread.RP.sh: file 0.04 vs refit 0.02; spread.RP.rho: file 0.28 vs refit 0.32

