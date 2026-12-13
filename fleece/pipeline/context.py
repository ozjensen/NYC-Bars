"""My club's situation on the decision date, and what a win is worth to it.

Why a win is worth different amounts to different clubs: a win only changes a
season if it changes whether you reach October. So the value of a win is taken as
half "baseline" (every win sells tickets) and half "how much does one more win move
my playoff odds", with that second half measured against the average club.

    multiplier = 0.5 + 0.5 x (my October gain per win / the average club's)

"October gain per win" has two parts: how much one more win raises my odds of
reaching the postseason, plus a deep-run term for clubs likely to be there anyway
(among playoff clubs, each extra win of quality measurably raises pennant odds, so
a 95%-to-make-it club still has a reason to add talent).

A club five games out with ten to play gets almost nothing from one more win; a
club tied for the last spot in August gets about three times the average. Future
seasons use the same idea with the club's edge fading toward average each year.

Everything here is computed from standings on or before the date.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import seasons, sources, standings

PLAYOFF_SHARE_OF_WIN_VALUE = 0.5     # design choice, see module docstring
MULT_FLOOR, MULT_CEIL = 0.5, 2.5
HORIZON = 9


def _sig(x):
    return 1.0 / (1.0 + np.exp(-x))


@dataclass
class Club:
    team: str
    date: pd.Timestamp
    season: int
    in_season: bool
    sit: standings.Situation | None       # today's standings line (in season)
    last: dict | None                     # last completed season
    prev: dict | None                     # the season before that
    odds_now: float                       # chance of making the postseason in `season`
    exp_wd: list = field(default_factory=list)     # expected wins above/below 81, by season offset
    odds: list = field(default_factory=list)       # playoff odds by season offset
    mult: list = field(default_factory=list)       # win-value multiplier by season offset
    payroll: tuple | None = None          # (rank, clubs, dollars) for the most recent season with salary data
    odd_season: bool = False

    def multiplier(self, k: int, neutral: bool = False) -> float:
        if neutral:
            return 1.0
        return self.mult[min(k, len(self.mult) - 1)]


def _wd(line: dict | None) -> float:
    if not line or (line["w"] + line["l"]) == 0:
        return 0.0
    return (line["w"] / (line["w"] + line["l"]) - 0.5) * 162.0


def _base_logit(consts: dict, season: int) -> float:
    share = {str(k): v for k, v in consts["playoff_share_by_year"].items()}
    year = min(max(season, 1969), 2021)
    while str(year) not in share and year > 1969:   # odd seasons were left out of the fit: use the season before
        year -= 1
    p = share[str(year)]
    return float(np.log(p / (1 - p)))


@functools.lru_cache(maxsize=None)
def _season_mean_leverage(season: int, consts_key: str) -> float:
    """The average club's playoff-odds gain per win going into `season` (the yardstick)."""
    import json
    consts = json.loads(consts_key)
    S = standings.table()
    t = sources.teams()
    prev_map = standings.franchise_prev()
    o = consts["odds_off"]
    levs = []
    for r in t[t.year == min(season, 2021)].itertuples(index=False):
        p1 = prev_map.get((r.year, r.team))
        l1 = S.last_season(p1, r.year - 1) if p1 else None
        p2 = prev_map.get((r.year - 1, p1)) if p1 else None
        l2 = S.last_season(p2, r.year - 2) if p2 else None
        e = o["beta1"] * _wd(l1) + o["beta2"] * _wd(l2)
        p = _sig(_base_logit(consts, season) + o["a"] + o["b"] * e)
        levs.append(o["b"] * p * (1 - p) + o["kappa"] * p)
    return float(np.mean(levs)) if levs else 0.025


def _mult(lev_ratio: float) -> float:
    s = PLAYOFF_SHARE_OF_WIN_VALUE
    return float(np.clip((1 - s) + s * lev_ratio, MULT_FLOOR, MULT_CEIL))


def club(team: str, date: pd.Timestamp, consts: dict) -> Club:
    import json
    key = json.dumps({"odds_off": consts["odds_off"], "playoff_share_by_year": consts["playoff_share_by_year"]}, sort_keys=True)
    S = standings.table()
    sp = seasons.locate(date)
    o = consts["odds_off"]
    prev_map = standings.franchise_prev()

    # the two most recent completed seasons, following the franchise through moves
    code1 = team if (sp.last_season, team) in S.final else prev_map.get((sp.last_season + 1, team))
    last = S.last_season(code1, sp.last_season) if code1 else None
    code2 = prev_map.get((sp.last_season, code1)) if code1 else None
    prev = S.last_season(code2, sp.last_season - 1) if code2 else None

    mean_lev = _season_mean_leverage(sp.season, key)
    base = _base_logit(consts, sp.season)
    sit = None
    exp_wd, odds, mult = [], [], []

    if sp.in_season:
        sit = S.situation(team, date)
    if sp.in_season and sit is not None:
        a, b, c, d1, d2 = (consts["odds_in"][k] for k in "abcde")
        g = sit.w + sit.l
        lg = a + b * sit.margin / np.sqrt(sit.games_left + 1.0) + c * (sit.pct - 0.5) * np.sqrt(sit.games_left) \
            + d1 * (sit.n_wc > 0) + d2 * (sit.n_wc > 1)
        p0 = float(_sig(lg))
        # a rest-of-season win from a player is 1/(share of season left) wins of full-season quality,
        # which is what the deep-run term is measured in (capped so September deals do not explode)
        rate_per_ros_win = min(1.0 / max(1.0 - sp.frac_played, 1e-6), 4.0)
        lev0 = b / np.sqrt(sit.games_left + 1.0) * p0 * (1 - p0) + o["kappa"] * p0 * rate_per_ros_win
        odds.append(p0)
        mult.append(_mult(lev0 / mean_lev))
        # this season so far stands in for "last season", shrunk for the games not yet played
        pace = (sit.pct - 0.5) * 162.0 * (g / (g + 25.0)) if g else 0.0
        exp_wd.append(pace)
        e_next = o["beta1"] * pace + o["beta2"] * _wd(last)
        future_from = 1
    else:
        e_next = o["beta1"] * _wd(last) + o["beta2"] * _wd(prev)
        future_from = 0

    e = e_next
    for k in range(future_from, HORIZON):
        p = float(_sig(base + o["a"] + o["b"] * e))
        lev = o["b"] * p * (1 - p) + o["kappa"] * p
        exp_wd.append(float(e))
        odds.append(p)
        mult.append(_mult(lev / mean_lev))
        e *= o["fade"]

    pay = None
    ranks = standings.payroll_ranks()
    for y, code in ((sp.season, team), (sp.last_season, code1)):
        if code and (y, code) in ranks and (not sp.in_season or y <= sp.season):
            # in the offseason the coming season's payroll is not set yet: use last season's
            if y == sp.season and not sp.in_season:
                continue
            pay = ranks[(y, code)] + (y,)
            break
    return Club(team=team, date=date, season=sp.season, in_season=bool(sp.in_season and sit is not None), sit=sit,
                last=last, prev=prev, odds_now=odds[0], exp_wd=exp_wd, odds=odds, mult=mult, payroll=pay,
                odd_season=bool(sit.odd) if sit is not None else False)


def average_club(season: int, consts: dict) -> Club:
    """A perfectly average club (every multiplier 1.0): the 'my record does not matter' baseline."""
    return Club(team="AVG", date=pd.Timestamp(year=season, month=1, day=1), season=season, in_season=False,
                sit=None, last=None, prev=None, odds_now=float("nan"), exp_wd=[0.0] * HORIZON,
                odds=[float("nan")] * HORIZON, mult=[1.0] * HORIZON)
