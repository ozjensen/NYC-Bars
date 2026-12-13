"""The playoff-odds formula: a club's chance of reaching the postseason, and how much
one more win moves it.

One formula serves every date and every postseason format (it was built and checked in
research/standings.md: out of sample its log loss is 0.295, against 0.321 for the form
the pipeline used before). In words:

  1. Before a season, a club is expected to finish E wins above or below .500. E comes
     from its last two final records, each pulled most of the way back to .500:
         E = beta1 x (last season's wins above .500) + beta2 x (the season before's)
     A short season (1981, 1994, 2020) says less about a club, so it is shrunk further.
     A brand-new club gets the average first season of an expansion club (exp1).

  2. During a season the club's strength for the games still to play is its record so
     far blended with that expectation, the expectation counting as k games:
         T = ((W - L)/2 + k x E/162) / (W + L + k)       (edge per game; 0 = a .500 club)

  3. The chance of reaching the postseason:
         logit P = (logit(share) + a) x sqrt(gl / sched)  +  b x (margin + gl x T) / (gl + 1)^gamma
     margin  games ahead of (+) or behind (-) the postseason cut line this morning
     gl      scheduled games left;  sched = the length of the schedule
     share   postseason places / clubs under that season's format
     `margin + gl x T` is where the club expects to finish against a cut line that plays
     .500 from here. It is divided by the spread of what can still happen. The first
     term is the cut line's own drift; it fades away as the season runs out, so a club
     level with the line is close to even money in September but not in April.

  4. Before a season starts the same formula applies with margin 0, every game left and
     T = E/162. So the odds do not jump on Opening Day.

  5. For a later season the club's edge fades: k seasons on it is expected to be
     E x phi^k, but by then nobody knows exactly where the club will stand, so the
     Opening-Day formula is averaged over that uncertainty.

  6. What one more win does: turning a loss into a win adds one game of margin, so
         dP/dwin = b / (gl + 1)^gamma x P x (1 - P)
     "Leverage" is that number divided by the same thing for the league-average club on
     Opening Day (`lev_average`), so 1.0 = an ordinary club-season.

Every function takes the fitted constants `c` (constants.json: "odds", written by
fit.py). Nothing here looks at a result: the inputs are standings and past seasons.
"""
from __future__ import annotations

import numpy as np

FULL_SEASON = 162


def _sig(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -40, 40)))


def _logit(p):
    return np.log(p / (1.0 - p))


# ---------------------------------------------------------------- what was known before the season
def win_diff(w, l):
    """A final record as wins above .500 per 162 games: (pct - .5) x 162."""
    return (np.asarray(w, float) / (np.asarray(w, float) + np.asarray(l, float)) - 0.5) * 162.0


def short_season_factor(decisions, k0: float):
    """How much a season of `decisions` games counts next to a full one. Its record is a
    noisier reading of the club, so it is shrunk by [g/(g+k0)] / [162/(162+k0)]: 1.0 at 162
    games, about 0.66 for the 60 games of 2020."""
    g = np.asarray(decisions, float)
    return (g / (g + k0)) / (162.0 / (162.0 + k0))


def expected_edge(wd1, dec1, wd2, dec2, c: dict):
    """E: expected wins above .500 (per 162 games) for the coming season, from the last two
    completed seasons. wd1/dec1 = last season's win differential and decisions, wd2/dec2 =
    the season before (nan where the club did not exist). A club with one season of history
    uses it twice; a brand-new club gets `exp1`."""
    wd1, dec1, wd2, dec2 = (np.asarray(v, float) for v in (wd1, dec1, wd2, dec2))
    a1 = wd1 * short_season_factor(np.where(np.isnan(dec1), 162, dec1), c["k0"])
    a2 = np.where(np.isnan(wd2), a1, wd2 * short_season_factor(np.where(np.isnan(dec2), 162, dec2), c["k0"]))
    return np.where(np.isnan(wd1), c["exp1"], c["beta1"] * a1 + c["beta2"] * a2)


def talent_edge(w, l, E, c: dict):
    """T: the club's edge per game for the rest of this season: its record so far pulled
    toward the pre-season expectation, which counts as `k` games."""
    w, l = np.asarray(w, float), np.asarray(l, float)
    n = w + l
    return (w - n / 2.0 + c["k"] * np.asarray(E, float) / 162.0) / (n + c["k"])


# ---------------------------------------------------------------- the formula
def p_inseason(margin, gl, T, share, sched, c: dict):
    """P(postseason) on an in-season morning. See the module docstring, step 3."""
    gl = np.asarray(gl, float)
    z = (np.asarray(margin, float) + gl * np.asarray(T, float)) / (gl + 1.0) ** c["gamma"]
    return _sig((_logit(np.asarray(share, float)) + c["a"]) * np.sqrt(gl / sched) + c["b"] * z)


def lev_inseason(margin, gl, T, share, sched, c: dict):
    """How much one more win (a loss turned into a win) adds to P(postseason), in season."""
    p = p_inseason(margin, gl, T, share, sched, c)
    return c["b"] / (np.asarray(gl, float) + 1.0) ** c["gamma"] * p * (1.0 - p)


def p_offseason(E, share, c: dict, sched=FULL_SEASON):
    """P(postseason) before a season starts: the in-season formula on Opening-Day morning
    (margin 0, every game left, talent = E/162)."""
    return p_inseason(0.0, sched, np.asarray(E, float) / 162.0, share, sched, c)


def lev_offseason(E, share, c: dict, sched=FULL_SEASON):
    """How much one more expected win adds to P(postseason), before the season."""
    return lev_inseason(0.0, sched, np.asarray(E, float) / 162.0, share, sched, c)


# ---------------------------------------------------------------- later seasons and the yardstick
# 15-point Gauss-Hermite rule: averages a function over a bell curve exactly enough for this
_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(15)
_GH_W = _GH_W / _GH_W.sum()


def future_edge(E0, k: int, c: dict):
    """Expected wins above .500 k seasons after the one E0 describes: E0 x phi^k."""
    return np.asarray(E0, float) * c["phi"] ** k


def _future(fn, E0, k: int, share, sched, c: dict) -> float:
    mu = float(future_edge(E0, k, c))
    sd = c["sd_E"] * np.sqrt(max(1.0 - c["phi"] ** (2 * k), 0.0))
    return float((fn(mu + sd * _GH_X, share, c, sched) * _GH_W).sum())


def p_future(E0, k: int, share, c: dict, sched=FULL_SEASON) -> float:
    """P(postseason) in the season k after the one E0 describes. By then the club will have a
    new expectation; today it is only known to centre on E0 x phi^k with a spread of
    sd_E x sqrt(1 - phi^2k), so the Opening-Day formula is averaged over that spread.
    k = 0 is the Opening-Day formula itself."""
    return _future(p_offseason, E0, k, share, sched, c)


def lev_future(E0, k: int, share, c: dict, sched=FULL_SEASON) -> float:
    """How much one more win adds to P(postseason) in the season k after the one E0 describes."""
    return _future(lev_offseason, E0, k, share, sched, c)


def lev_average(share, c: dict, sched=FULL_SEASON) -> float:
    """The yardstick: what one more win adds for the league-average club-season under a
    format. It is the Opening-Day figure averaged over the spread of clubs' expectations
    (E spread around 0 with standard deviation sd_E)."""
    return float((lev_offseason(c["sd_E"] * _GH_X, share, c, sched) * _GH_W).sum())


def p_average(share, c: dict, sched=FULL_SEASON) -> float:
    """The league-average club's Opening-Day P(postseason), averaged the same way as lev_average."""
    return float((p_offseason(c["sd_E"] * _GH_X, share, c, sched) * _GH_W).sum())
