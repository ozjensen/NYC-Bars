"""The projection: recent seasons weighted, regressed to the mean, aged forward.

In two sentences: a player's talent is his WAR per full season over his last three
seasons, with the most recent counting most and a slug of league-average
performance mixed in so thin track records get pulled toward the mean. That rate is
multiplied by projected playing time (from his last two seasons), then aged one
year at a time: young players improve, older ones lose both rate and playing time.

All constants are fitted on league-wide history by fit.py (every player-season
1969-2020, with seasons he did not play counted as zero so nobody is flattered by
survivorship). See reports/backtest.md for accuracy.

Units: one "full season" of playing time is 650 PA for a hitter, 200 IP for a
starter, 65 IP for a reliever. Shortened seasons are scaled up to 162 games.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import seasons
from .players import PlayerState, SeasonLine

FULL = {"H": 650.0, "SP": 600.0, "RP": 195.0}   # PA, outs, outs
PARAM_NAMES = ["w2", "w3", "R", "mu", "c0", "c1", "c2", "c3", "a0", "s1", "s2", "q0", "q1", "qa"]
MAX_H = 9


def season_scale(year: int) -> float:
    """162 / games a club played that season (1.0 in a normal year)."""
    b = seasons.season_bounds().get(year)
    if not b or year < 1966:
        return 1.0
    return 162.0 / b[2]


def playing_time(line: SeasonLine, kind: str) -> float:
    if line is None or not line.played:
        return 0.0
    sc = season_scale(line.year) if not line.partial else 1.0
    raw = line.pa if kind == "H" else line.ipouts
    return raw * sc / FULL[kind]


def war162(line: SeasonLine) -> float:
    if line is None or not line.played:
        return 0.0
    sc = season_scale(line.year) if not line.partial else 1.0
    return line.war * sc


@dataclass
class Inputs:
    """The three 'effective seasons' the formula sees, most recent first."""
    w: tuple      # WAR in each
    p: tuple      # playing time (full seasons) in each
    age: float
    kind: str
    frac: float   # share of the current season already played (0 in the offseason)


def inputs_from_state(st: PlayerState) -> Inputs:
    """Offseason: the last three seasons. In season: a sliding window, so that a player
    80% through a season is judged on this season to date plus the last 20% of the
    weight of the season before, and so on down the line."""
    kind = st.kind
    s = [(war162(l), playing_time(l, kind)) for l in st.past]
    if st.in_season and st.current is not None:
        f = st.frac_played
        season_len = seasons.season_bounds()[st.season][2]
        sc = 162.0 / season_len           # a short season's games count for more
        cw, cp = st.current.war * sc, (st.current.pa if kind == "H" else st.current.ipouts) * sc / FULL[kind]
        eff = [(cw + (1 - f) * s[0][0], cp + (1 - f) * s[0][1]),
               (f * s[0][0] + (1 - f) * s[1][0], f * s[0][1] + (1 - f) * s[1][1]),
               (f * s[1][0] + (1 - f) * s[2][0], f * s[1][1] + (1 - f) * s[2][1])]
        return Inputs(tuple(e[0] for e in eff), tuple(e[1] for e in eff), float(st.age), kind, f)
    return Inputs(tuple(x[0] for x in s), tuple(x[1] for x in s), float(st.age), kind, 0.0)


def curve(w, p, age, params, n=MAX_H, neutral_age=False, face_value=False):
    """Vectorised core. w, p: arrays shaped (N, 3). Returns projected WAR, shape (N, n),
    for the next n full seasons."""
    w2, w3, R, mu, c0, c1, c2, c3, a0, s1, s2, q0, q1, qa = params
    w = np.atleast_2d(np.asarray(w, dtype=float))
    p = np.atleast_2d(np.asarray(p, dtype=float))
    age = np.atleast_1d(np.asarray(age, dtype=float))
    if face_value:
        R = 0.05      # take the record (almost) at face value: no pull toward the mean
    num = w[:, 0] + w2 * w[:, 1] + w3 * w[:, 2] + R * mu
    den = p[:, 0] + w2 * p[:, 1] + w3 * p[:, 2] + R
    rate = num / den
    if face_value:
        rate = np.clip(rate, -3.0, 12.0)
    pt = np.clip(c0 + c1 * p[:, 0] + c2 * p[:, 1] + c3 * rate, 0.0, 1.0)
    out = np.zeros((len(age), n))
    r = rate.copy()
    q = pt.copy()
    for h in range(n):
        a = np.full_like(age, a0) if neutral_age else age + h
        keep = np.clip((q0 if h > 0 else 1.0) - q1 * np.maximum(a - qa, 0.0), 0.0, 1.0)
        q = q * keep
        r = r + np.where(a < a0, s1 * (a0 - a), s2 * (a0 - a))
        out[:, h] = r * q
    return out


def project(st: PlayerState, n_seasons: int, consts: dict, *, neutral_age: bool = False,
            face_value: bool = False) -> list:
    """Projected WAR by season for a player with a big-league record.

    Entry 0 is the season the decision is about (only the REST of it for an in-season
    move); entries 1.. are the seasons after. Values are floored at zero: a club is
    never forced to play a man who projects below replacement.
    """
    if not st.debuted:
        raise ValueError("project() is for players with big-league time; minor leaguers are valued by token")
    inp = inputs_from_state(st)
    params = [consts["projection"][inp.kind][k] for k in PARAM_NAMES]
    full = curve([inp.w], [inp.p], [inp.age], params, n=n_seasons + 1, neutral_age=neutral_age,
                 face_value=face_value)[0]
    out = []
    for k in range(n_seasons):
        if inp.frac > 0:
            v = full[0] * (1.0 - inp.frac) if k == 0 else full[k]
        else:
            v = full[k]
        out.append(float(max(v, 0.0)))
    return out


def talent_rate(st: PlayerState, consts: dict, face_value: bool = False) -> float:
    """Regressed WAR per full season right now (for explanations)."""
    inp = inputs_from_state(st)
    w2, w3, R, mu = (consts["projection"][inp.kind][k] for k in ("w2", "w3", "R", "mu"))
    if face_value:
        R = 0.05
    num = inp.w[0] + w2 * inp.w[1] + w3 * inp.w[2] + R * mu
    den = inp.p[0] + w2 * inp.p[1] + w3 * inp.p[2] + R
    return float(num / den)
