"""TOPIC "projection": a Marcel-style WAR projection with multi-year aging, fitted on
league-wide history.

Run from the project root:   python3 research/projection.py
Re-runnable end to end (about two minutes on four cores); it refits everything from the raw
data and rewrites research/projection.md.  Nothing here is imported by the pipeline; the
functions are prototypes to be lifted into it, and importing this module computes nothing.

THE FORMULA (same for hitters "H", starters "SP", relievers "RP"; only the constants differ)

  1. Level.  rate = (W1 + a2*W2 + a3*W3 + R*mu) / (P1 + a2*P2 + a3*P3 + R)
             pt   = c1*P1 + c2*P2
             v    = rate * pt
     W = WAR in each of the last three seasons, P = playing time in full seasons (650 PA /
     200 IP / 65 IP).  R full seasons of a league-average (mu) player are mixed in, so a thin
     record is pulled to the mean and a long one is not.
  2. Each season ahead, at the age he will be that season:
             v = max(0, v * (keep - fade*o) + grow*y*active - drop*o)
     y = years younger than `peak`, o = years older.  `active` is 1 if he played in the majors
     last season (or this one), else GAMMA.

Entry points
  project(history, age, kind, horizon_years, in_season=None)   the reference implementation
  face_value(history, age, kind, horizon_years)                same, record taken at face value
  spread(kind, projected)                                      SD of actual minus projected, per season
  risk(history, age, kind, horizon_years, in_season=None)      the proposed risk numbers
  CONSTANTS                                                    every fitted constant
  build_table()                                                the modelling table
  fit_kind(), cv_predict()                                     the fit and its out-of-sample check
  build_inseason(), predict_inseason()                         the deadline (in-season) study
  check_examples()                                             unit-testable examples
"""
from __future__ import annotations

import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import metric, sources  # noqa: E402

HERE = Path(__file__).resolve().parent
KINDS = ("H", "SP", "RP")
KIND_NAME = {"H": "hitters", "SP": "starters", "RP": "relievers"}
FULL = {"H": 650.0, "SP": 600.0, "RP": 195.0}     # one "full season": PA, outs (200 IP), outs (65 IP)
HMAX = 8                                          # targets t .. t+7
FIRST_T = 1969                                    # first decision season in the fit
LAST_FIT_TARGET = 2025                            # last target season used to fit
LAST_DATA = 2026                                  # last season in the WAR file (see note: complete, minus 2026 debutants)
GAMMA = 0.4                                       # share of the young-player growth given to a man who did not
                                                  # play in the majors last season (fitted 0.37 / 0.45 / 0.39; one value kept)
PARAMS = ["a2", "a3", "R", "c1", "c2", "keep", "fade", "grow", "drop", "peak"]
ODD_SEASONS = (1981, 1994, 1995, 2020)            # shortened seasons left out of the in-season study

# ----------------------------------------------------------------------------------------
# Fitted constants.  Rewritten by hand from the last run of main(); main() refits and reports
# any drift (see "Constants" in projection.md).  Everything a caller needs is in this dict.
# ----------------------------------------------------------------------------------------
CONSTANTS = {
    "full_season": {"H": 650.0, "SP": 600.0, "RP": 195.0},   # PA, outs, outs
    "gamma": GAMMA,
    "H": {"a2": 0.579, "a3": 0.447, "R": 0.279, "mu": 2.135, "c1": 0.720, "c2": 0.210,
          "keep": 0.964, "fade": 0.018, "grow": 0.081, "drop": 0.026, "peak": 27.67},
    "SP": {"a2": 0.557, "a3": 0.427, "R": 0.646, "mu": 2.055, "c1": 0.632, "c2": 0.252,
           "keep": 0.894, "fade": 0.005, "grow": 0.055, "drop": 0.013, "peak": 28.23},
    "RP": {"a2": 0.425, "a3": 0.288, "R": 4.100, "mu": 0.517, "c1": 0.894, "c2": 0.179,
           "keep": 0.892, "fade": 0.018, "grow": 0.045, "drop": 0.000, "peak": 27.49},
    # in-season: weight of this season's WAR and playing time to date relative to a completed season
    "kappa": 1.0,
    # spread of outcomes: SD(actual - projected) for one season = s0 + s1*sqrt(max(projected, 0)),
    # times (1 + sh*(h-1)) for the h-th season ahead; rho = correlation of a player's errors across seasons
    "spread": {"H": {"s0": 0.45, "s1": 0.95, "sh": 0.05, "rho": 0.40},
               "SP": {"s0": 0.43, "s1": 1.20, "sh": 0.05, "rho": 0.35},
               "RP": {"s0": 0.11, "s1": 1.38, "sh": 0.04, "rho": 0.28}},
}


# ========================================================================================
# 1. The modelling table
# ========================================================================================
def season_games() -> dict:
    """year -> games the median club played (162 in a normal year), from the game logs
    (1966-2021).  Outside that range the season is taken as full length."""
    g = sources.games()
    out = {}
    for year, grp in g.groupby("year"):
        out[int(year)] = int(pd.concat([grp.vis, grp.home]).value_counts().median())
    return out


def season_scale(years, sg=None) -> np.ndarray:
    """162 / games played that season (1.0 in a normal year; 2.7 in 2020)."""
    sg = season_games() if sg is None else sg
    return np.array([162.0 / sg[int(y)] if int(y) in sg else 1.0 for y in np.atleast_1d(years)])


def _lookup(ps: pd.DataFrame):
    key = ps.set_index(["pid", "year"])

    def col(name, pids, years, fill=0.0):
        idx = pd.MultiIndex.from_arrays([np.asarray(pids), np.asarray(years)])
        return key[name].reindex(idx).fillna(fill).values

    return col


def classify(pa, ipo, g, gs) -> np.ndarray:
    """Hitter / starter / reliever from playing-time totals over the seasons being judged:
    a pitcher recorded more outs than 0.75 x his PA; a starter started half his games."""
    pit = (ipo > 0.75 * pa) & (ipo > 0)
    return np.where(~pit, "H", np.where(gs / np.maximum(g, 1) >= 0.5, "SP", "RP"))


def build_table(first_t: int = FIRST_T, last_y: int = LAST_DATA) -> pd.DataFrame:
    """One row per (player, season t): what was known before t, and what happened in t..t+7.

    A player has a row for every season from the one after his first big-league season to
    three seasons after his last (so every row has at least one of t-1, t-2, t-3 on record).
    Inputs: w1..w3 raw WAR, pa/ip/g/gs for t-1..t-3 (0 if he did not play), sc1..sc3 = 162 /
    games in that season.  Targets: y0..y7 = WAR in t..t+7 scaled to a 162-game season, 0 when
    he did not play, NaN only when the season is later than `last_y` (it has not happened);
    ysc0..7 the scale applied (the fit weights a scaled-up short season down by 1 / scale).
    """
    ps_all = metric.player_seasons()
    first_season = ps_all.groupby("pid").year.min()
    ps = ps_all[(ps_all.year >= 1952) & (ps_all.year <= last_y)]
    sg = season_games()
    off = (ps.age - ps.year).groupby(ps.pid).median()          # baseball age = season + offset
    span = ps.groupby("pid").year.agg(["min", "max"])
    n = (span["max"] + 3 - span["min"]).values.astype(int)
    g = pd.DataFrame({"pid": np.repeat(span.index.values, n),
                      "t": np.concatenate([np.arange(a + 1, b + 4) for a, b in zip(span["min"].values, span["max"].values)])})
    g = g[(g.t >= first_t) & (g.t <= last_y)].reset_index(drop=True)
    col = _lookup(ps)
    for k in (1, 2, 3):
        yr = g.t.values - k
        g[f"w{k}"] = col("war", g.pid, yr)
        g[f"pa{k}"] = col("pa", g.pid, yr)
        g[f"ip{k}"] = col("ipouts", g.pid, yr)
        g[f"g{k}"] = col("g", g.pid, yr)
        g[f"gs{k}"] = col("gs_p", g.pid, yr)
        g[f"sc{k}"] = season_scale(yr, sg)
    for h in range(HMAX):
        yr = g.t.values + h
        sc = season_scale(yr, sg)
        g[f"y{h}"] = np.where(yr <= last_y, col("war", g.pid, yr) * sc, np.nan)
        g[f"ysc{h}"] = sc
        if h in (0, 4):                                         # did he play at all that season?
            g[f"in{h}"] = np.where(yr <= last_y, (col("pa", g.pid, yr) + col("ipouts", g.pid, yr)) > 0, np.nan)
    g["age"] = g.t + g.pid.map(off)
    recent = (g.pa1 + g.ip1 + g.pa2 + g.ip2) > 0               # role from the last two seasons, else the third
    g["kind"] = classify(np.where(recent, g.pa1 + g.pa2, g.pa3), np.where(recent, g.ip1 + g.ip2, g.ip3),
                         np.where(recent, g.g1 + g.g2, g.g3), np.where(recent, g.gs1 + g.gs2, g.gs3))
    g["exp"] = g.t - g.pid.map(first_season)                   # seasons since his first big-league season
    return g


def arrays(d: pd.DataFrame, kind: str, last_target: int = LAST_FIT_TARGET) -> dict:
    """Numpy views of the rows of one kind: W, P (raw, in full seasons), SC, age, active,
    Y (targets, NaN past `last_target`), WT (fit weights), fold (5 folds by player)."""
    d = d[d.kind == kind]
    raw = d[["pa1", "pa2", "pa3"]].values if kind == "H" else d[["ip1", "ip2", "ip3"]].values
    P = raw / FULL[kind]
    Y = d[[f"y{h}" for h in range(HMAX)]].values.copy()
    T = d.t.values[:, None] + np.arange(HMAX)[None, :]
    Y[T > last_target] = np.nan
    WT = 1.0 / d[[f"ysc{h}" for h in range(HMAX)]].values
    WT[np.isnan(Y)] = 0.0
    return {"W": d[["w1", "w2", "w3"]].values.astype(float), "P": P, "SC": d[["sc1", "sc2", "sc3"]].values,
            "age": np.clip(d.age.values.astype(float), 19, 45), "active": (P[:, 0] > 0).astype(float),
            "Y": Y, "WT": WT, "T": T, "t": d.t.values, "exp": d.exp.values, "pid": d.pid.values,
            "fold": np.array([zlib.crc32(p.encode()) % 5 for p in d.pid.values])}


def _sub(A: dict, m) -> dict:
    return {k: v[m] for k, v in A.items()}


# ========================================================================================
# 2. The model (vectorised core, shared by the fit and the reference implementation)
# ========================================================================================
def _vec(c) -> np.ndarray:
    return np.array([c[k] for k in PARAMS], dtype=float)


def level(W, P, SC, p, mu, r_ballast=None):
    """(rate, pt): regressed WAR per full season and expected playing time (full seasons).
    The rate uses raw WAR and raw playing time (a 60-game season is 60 games of evidence);
    playing time is scaled to a 162-game season."""
    a2, a3, R, c1, c2 = p[:5]
    R = R if r_ballast is None else r_ballast
    rate = (W[:, 0] + a2 * W[:, 1] + a3 * W[:, 2] + R * mu) / np.maximum(P[:, 0] + a2 * P[:, 1] + a3 * P[:, 2] + R, 1e-9)
    pt = c1 * P[:, 0] * SC[:, 0] + c2 * P[:, 1] * SC[:, 1]
    return rate, pt


def chain(v, age, active, p, n, gamma=GAMMA):
    """Age a current level forward n seasons; `age` is his age in the first of them."""
    keep, fade, grow, drop, peak = p[5:10]
    act = np.where(active > 0, 1.0, gamma)
    out = np.zeros((len(v), n))
    for h in range(n):
        a = age + h
        y = np.maximum(peak - a, 0.0)
        o = np.maximum(a - peak, 0.0)
        v = np.maximum(v * (keep - fade * o) + grow * y * act - drop * o, 0.0)
        out[:, h] = v
    return out


def predict(A: dict, p, mu, n=HMAX, gamma=GAMMA) -> np.ndarray:
    """Projected WAR, shape (rows, n), for the offseason case."""
    rate, pt = level(A["W"], A["P"], A["SC"], p, mu)
    return chain(rate * pt, A["age"], A["active"], p, n, gamma)


# ---------------------------------------------------------------- in-season (deadline) version
def window(Wc, Pc, f, W, P, SC, kappa=1.0):
    """Slide the three-season window forward by the share f of this season already played.

    Season weights are interpolated by how old the data now is: this season to date counts
    kappa per unit of playing time (1 = like a completed season), last season 1-f of "most
    recent" and f of "one back", and so on.  Returns effective (W, P for the rate, PS for
    playing time), each shaped (N, 3)."""
    f = np.asarray(f, dtype=float)[:, None]
    PS = P * SC
    z = np.zeros((len(W), 1))
    Wo, Po, PSo = np.hstack([W, z]), np.hstack([P, z]), np.hstack([PS, z])
    We = (1 - f) * Wo[:, :3] + f * np.hstack([z, Wo[:, :2]])
    Pe = (1 - f) * Po[:, :3] + f * np.hstack([z, Po[:, :2]])
    PSe = (1 - f) * PSo[:, :3] + f * np.hstack([z, PSo[:, :2]])
    We[:, 0] += kappa * Wc
    Pe[:, 0] += kappa * Pc
    PSe[:, 0] += Pc                    # playing time to date is what it is (not re-weighted)
    return We, Pe, PSe


def predict_inseason(B: dict, p, mu, n=HMAX, kappa=1.0, gamma=GAMMA, simple=False):
    """Deadline projection.  Returns (rest-of-season WAR, array (rows, n) for seasons t+1..t+n).

    v0 is the current level from the slid window.  With f of the season gone the rest of this
    season is (1-f) of a season at a level between "one aging step from now" (f=0, identical
    to the offseason answer) and "no step" (f=1); each later season is the same blend of the
    chain started this year and the chain started next year, so the answer joins up with the
    offseason projection made the day the season ends.  simple=True is the cruder rule (rest
    of season = (1-f) x first chain value, later seasons = the following chain values)."""
    f = B["f"]
    We, Pe, PSe = window(B["Wc"], B["Pc"], f, B["W"], B["P"], B["SC"], kappa)
    a2, a3, R, c1, c2 = p[:5]
    rate = (We[:, 0] + a2 * We[:, 1] + a3 * We[:, 2] + R * mu) / np.maximum(Pe[:, 0] + a2 * Pe[:, 1] + a3 * Pe[:, 2] + R, 1e-9)
    v0 = rate * (c1 * PSe[:, 0] + c2 * PSe[:, 1])
    active = ((B["Pc"] > 0) | (B["P"][:, 0] > 0)).astype(float)
    now = chain(v0, B["age"], active, p, n + 1, gamma)          # chain started this season
    if simple:
        return (1 - f) * now[:, 0], now[:, 1:]
    nxt = chain(v0, B["age"] + 1, active, p, n, gamma)          # chain started next season
    ros = (1 - f) * ((1 - f) * now[:, 0] + f * np.maximum(v0, 0.0))
    return ros, (1 - f)[:, None] * now[:, 1:] + f[:, None] * nxt


# ========================================================================================
# 3. Reference implementation
# ========================================================================================
def _history_arrays(history, kind):
    """history: up to three entries, most recent completed season first.  Each entry is
    (war, playing_time) or (war, playing_time, season_games); playing time is PA for a
    hitter and innings pitched for a pitcher; season_games defaults to 162.  A season he did
    not play in (or had not yet reached the majors) is (0, 0) or simply left off the end."""
    W, P, SC = np.zeros((1, 3)), np.zeros((1, 3)), np.ones((1, 3))
    unit = FULL[kind] if kind == "H" else FULL[kind] / 3.0      # pitchers are given in innings
    for i, e in enumerate(list(history)[:3]):
        if e is None:
            continue
        W[0, i] = float(e[0])
        P[0, i] = float(e[1]) / unit
        SC[0, i] = 162.0 / float(e[2]) if len(e) > 2 and e[2] else 1.0
    return W, P, SC, unit


def project(history, age, kind, horizon_years, in_season=None, consts=None, face=False):
    """Projected WAR by season for a player with a big-league record.

    history        [(war, playing_time[, season_games]), ...] for the last three completed
                   seasons, most recent first (PA for hitters, IP for pitchers)
    age            his baseball age (age on 30 June) in the season the decision is about
    kind           "H", "SP" or "RP"
    horizon_years  number of seasons wanted
    in_season      None in the offseason; in season a dict with
                     war   WAR so far this season
                     pt    PA (hitters) or IP (pitchers) so far this season
                     frac  share of the season already played, 0..1
                     season_games (optional) length of this season if shortened

    Offseason: returns [season t, t+1, ...] (horizon_years values).
    In season: returns [rest of this season, season t+1, ...] (horizon_years values).
    Values are never negative: a club is not forced to play a man below replacement.
    face=True takes the record at face value (no regression to the mean); see face_value().
    """
    c = CONSTANTS if consts is None else consts
    p, mu = _vec(c[kind]), c[kind]["mu"]
    W, P, SC, unit = _history_arrays(history, kind)
    n = int(horizon_years)
    if n <= 0:
        return []
    if face:
        p = p.copy()
        p[2] = 1e-6                                              # no ballast
    age_arr = np.array([min(max(float(age), 19.0), 45.0)])
    if in_season is None:
        A = {"W": W, "P": P, "SC": SC, "age": age_arr, "active": (P[:, 0] > 0).astype(float)}
        if face and (P * np.array([[1.0, p[0], p[1]]])).sum() <= 0:
            return [0.0] * n
        return [float(x) for x in predict(A, p, mu, n, c.get("gamma", GAMMA))[0]]
    f = min(max(float(in_season["frac"]), 0.0), 1.0)
    sc_now = 162.0 / float(in_season.get("season_games") or 162.0)
    B = {"W": W, "P": P, "SC": SC, "age": age_arr, "f": np.array([f]),
         "Wc": np.array([float(in_season["war"])]), "Pc": np.array([float(in_season["pt"]) / unit])}
    # a shortened season: its games count for more when judging playing time, and the rest of
    # it is projected on a 162-game basis (multiply by games left / 162 x (1-f) outside if needed)
    B["SC"] = SC.copy()
    B["Pc_scale"] = sc_now
    ros, later = _predict_inseason_scaled(B, p, mu, max(n - 1, 0) or 1, c.get("kappa", 1.0), c.get("gamma", GAMMA))
    out = [float(ros[0])] + [float(x) for x in later[0][: n - 1]]
    return out[:n]


def _predict_inseason_scaled(B, p, mu, n, kappa, gamma):
    """predict_inseason() with this season's playing time scaled up if the season is short."""
    sc = B.get("Pc_scale", 1.0)
    if sc == 1.0:
        return predict_inseason(B, p, mu, n, kappa, gamma)
    f = B["f"]
    We, Pe, PSe = window(B["Wc"], B["Pc"], f, B["W"], B["P"], B["SC"], kappa)
    PSe[:, 0] += B["Pc"] * (sc - 1.0)
    a2, a3, R, c1, c2 = p[:5]
    rate = (We[:, 0] + a2 * We[:, 1] + a3 * We[:, 2] + R * mu) / np.maximum(Pe[:, 0] + a2 * Pe[:, 1] + a3 * Pe[:, 2] + R, 1e-9)
    v0 = rate * (c1 * PSe[:, 0] + c2 * PSe[:, 1])
    active = ((B["Pc"] > 0) | (B["P"][:, 0] > 0)).astype(float)
    now = chain(v0, B["age"], active, p, n + 1, gamma)
    nxt = chain(v0, B["age"] + 1, active, p, n, gamma)
    ros = (1 - f) * ((1 - f) * now[:, 0] + f * np.maximum(v0, 0.0))
    return ros, (1 - f)[:, None] * now[:, 1:] + f[:, None] * nxt


def face_value(history, age, kind, horizon_years, in_season=None, consts=None):
    """The same projection with the record taken at face value: no league-average ballast,
    so his rate is exactly his weighted WAR per full season.  Playing time and aging as usual."""
    return project(history, age, kind, horizon_years, in_season=in_season, consts=consts, face=True)


def spread(kind, projected, h=1, consts=None) -> float:
    """SD of (actual - projected) WAR for one season projected at `projected`, h seasons ahead."""
    s = (CONSTANTS if consts is None else consts)["spread"][kind]
    return float((s["s0"] + s["s1"] * np.sqrt(max(float(projected), 0.0))) * (1.0 + s["sh"] * (h - 1)))


def spread_total(kind, projections, consts=None, first_h=1) -> float:
    """SD of (actual - projected) for the SUM of the seasons in `projections` (errors of the
    same player in different seasons are positively correlated, rho)."""
    s = (CONSTANTS if consts is None else consts)["spread"][kind]
    sd = np.array([spread(kind, x, first_h + i, consts) for i, x in enumerate(projections)])
    if len(sd) == 0:
        return 0.0
    return float(np.sqrt((1 - s["rho"]) * np.sum(sd ** 2) + s["rho"] * np.sum(sd) ** 2))


def risk(history, age, kind, horizon_years, in_season=None, consts=None) -> dict:
    """The proposed risk numbers for one player over the seasons a club is buying.

    projected   total projected WAR
    sd          SD of actual minus projected total WAR (the outcome spread)
    face_gap    projected total with the record at face value, minus `projected`
                (how much of a face-value price rests on recent form being real)
    risk_war    sqrt(sd^2 + max(face_gap, 0)^2)  -- one number in WAR
    risk_index  sd / (sd + projected)  -- 0..1, the share of the bet that is noise
    """
    proj = project(history, age, kind, horizon_years, in_season, consts)
    face = face_value(history, age, kind, horizon_years, in_season, consts)
    sd = spread_total(kind, proj, consts)
    tot, gap = float(np.sum(proj)), float(np.sum(face) - np.sum(proj))
    return {"projected": tot, "sd": sd, "face_gap": gap, "risk_war": float(np.hypot(sd, max(gap, 0.0))),
            "risk_index": float(sd / (sd + tot)) if sd + tot > 0 else 0.0}


# ========================================================================================
# 4. Fitting (league-wide history only)
# ========================================================================================
X0 = np.array([0.60, 0.45, 0.50, 0.75, 0.20, 0.95, 0.02, 0.06, 0.02, 27.5])
LB = np.array([0.0, 0.0, 0.02, 0.0, 0.0, 0.5, 0.0, 0.0, 0.0, 22.0])
UB = np.array([1.5, 1.5, 8.0, 1.5, 0.8, 1.2, 0.2, 1.0, 0.5, 34.0])


def league_rate(A: dict) -> float:
    """mu: WAR per full season of all playing time by players of this kind (not fitted by the
    projection; it is simply total WAR / total playing time in the seasons before each row)."""
    m = A["t"] <= LAST_FIT_TARGET
    return float(A["W"][m, 0].sum() / A["P"][m, 0].sum())


def fit_kind(A: dict, mu: float, x0=None, max_nfev=200) -> np.ndarray:
    """Least squares over every row and every horizon that has happened (weights 1/scale)."""
    from scipy.optimize import least_squares
    Y0, sw = np.nan_to_num(A["Y"]), np.sqrt(A["WT"])

    def resid(p):
        return ((predict(A, p, mu) - Y0) * sw).ravel()

    x0 = X0 if x0 is None else np.clip(x0, LB + 1e-6, UB - 1e-6)
    return least_squares(resid, x0, bounds=(LB, UB), x_scale="jac", max_nfev=max_nfev).x


def cv_predict(A: dict, mu: float, x0) -> tuple:
    """Out-of-sample projections: five folds BY PLAYER (no player is in both the fit and the
    test), plus the constants each fold produced (a stability check)."""
    P = np.zeros((len(A["age"]), HMAX))
    fits = []
    for k in range(5):
        te = A["fold"] == k
        p = fit_kind(_sub(A, ~te), mu, x0=x0, max_nfev=80)
        P[te] = predict(_sub(A, te), p, mu)
        fits.append(p)
    return P, np.array(fits)


# ---------------------------------------------------------------- baselines and benchmarks
def base_carry(A: dict) -> np.ndarray:
    """Baseline 1: last season's WAR (162-game basis) carried forward unchanged."""
    return np.repeat((A["W"][:, 0] * A["SC"][:, 0])[:, None], HMAX, axis=1)


def base_543(A: dict) -> np.ndarray:
    """Baseline 2: unregressed 5/4/3 weighted average of the last three seasons, carried forward."""
    ws = A["W"] * A["SC"]
    return np.repeat(((5 * ws[:, 0] + 4 * ws[:, 1] + 3 * ws[:, 2]) / 12.0)[:, None], HMAX, axis=1)


def _rich_features(A: dict) -> np.ndarray:
    ws, ps = A["W"] * A["SC"], A["P"] * A["SC"]
    a = np.clip(np.round(A["age"]), 21, 40)
    ad = (a[:, None] == np.arange(21, 41)[None, :]).astype(float)
    e = np.clip(A["exp"], 1, 4)
    ed = (e[:, None] == np.arange(1, 4)[None, :]).astype(float)
    return np.column_stack([ws, ps, ad, ad * ws[:, [0]], ad * ps[:, [0]], ws ** 2 * np.sign(ws), ws[:, [0]] * ps[:, [0]],
                            ed, ed * ws[:, [0]], ed * ps[:, [0]]])


def bench_rich(A: dict) -> np.ndarray:
    """Benchmark (not proposed): a separate regression for every horizon on about 100 terms
    (three seasons of WAR and playing time, a dummy and two slopes for every age, experience
    terms), out of sample by the same player folds.  Shows what a much bigger model buys."""
    F = _rich_features(A)
    P = np.zeros((len(F), HMAX))
    for k in range(5):
        te = A["fold"] == k
        Ft = F[~te]
        for h in range(HMAX):
            w = A["WT"][~te, h]
            G = Ft.T @ (Ft * w[:, None]) + 1e-6 * np.eye(F.shape[1])
            P[te, h] = F[te] @ np.linalg.solve(G, Ft.T @ (w * np.nan_to_num(A["Y"][~te, h])))
    return P


def bench_pipeline(A: dict, kind: str):
    """Benchmark: the form now in pipeline/projection.py with the constants in
    pipeline/constants.json (14 per kind; fitted there on these same seasons, so this is
    in-sample for it)."""
    try:
        import json
        from pipeline import projection as pp
        c = json.loads((HERE.parent / "pipeline" / "constants.json").read_text())["projection"][kind]
        params = [c[k] for k in pp.PARAM_NAMES]
        return pp.curve(A["W"] * A["SC"], A["P"] * A["SC"], A["age"], params, n=HMAX)
    except Exception:
        return None


def score(P, A: dict) -> pd.DataFrame:
    """RMSE, correlation and mean error by horizon (weights as in the fit)."""
    rows = []
    for h in range(HMAX):
        ok = A["WT"][:, h] > 0
        w, e = A["WT"][ok, h], P[ok, h] - A["Y"][ok, h]
        rows.append({"h": h + 1, "n": int(ok.sum()), "rmse": np.sqrt(np.sum(w * e * e) / w.sum()),
                     "corr": np.corrcoef(P[ok, h], A["Y"][ok, h])[0, 1] if P[ok, h].std() > 0 else np.nan,
                     "bias": np.sum(w * e) / w.sum()})
    return pd.DataFrame(rows)


def calibration(P, A: dict, groups, hs=(1, 3, 5)) -> pd.DataFrame:
    """Mean projected vs mean actual by group at the given horizons."""
    rows = []
    for key, idx in pd.Series(np.arange(len(groups))).groupby(pd.Series(groups), observed=True).indices.items():
        r = {"group": str(key), "n": len(idx)}
        for h in hs:
            w = A["WT"][idx, h - 1]
            if w.sum() <= 0:
                r[f"proj h{h}"], r[f"actual h{h}"] = np.nan, np.nan
                continue
            r[f"proj h{h}"] = np.sum(P[idx, h - 1] * w) / w.sum()
            r[f"actual h{h}"] = np.sum(np.nan_to_num(A["Y"][idx, h - 1]) * w) / w.sum()
        rows.append(r)
    return pd.DataFrame(rows)


AGE_EDGES = [0, 23, 25, 27, 29, 31, 33, 35, 50]
AGE_LABELS = ["23 or under", "24-25", "26-27", "28-29", "30-31", "32-33", "34-35", "36 and up"]


def age_band(age):
    return pd.cut(age, AGE_EDGES, labels=AGE_LABELS)


def work_kind(args) -> dict:
    """Everything for one kind (run in its own process): fit, out-of-sample projections,
    era splits and benchmarks."""
    kind, d = args
    A = arrays(d, kind)
    mu = league_rate(A)
    x0 = _vec(CONSTANTS[kind]) if kind in CONSTANTS else X0
    p = fit_kind(A, mu, x0=x0)
    P_cv, folds = cv_predict(A, mu, p)
    early, late = A["t"] <= 1994, A["t"] >= 1995
    p_early = fit_kind(_sub(A, early), mu, x0=p, max_nfev=80)
    p_late = fit_kind(_sub(A, late), mu, x0=p, max_nfev=80)
    P_era = np.zeros_like(P_cv)
    P_era[late] = predict(_sub(A, late), p_early, mu)
    P_era[early] = predict(_sub(A, early), p_late, mu)
    return {"kind": kind, "mu": mu, "p": p, "folds": folds, "p_early": p_early, "p_late": p_late,
            "P_full": predict(A, p, mu), "P_cv": P_cv, "P_era": P_era, "P_rich": bench_rich(A),
            "P_pipe": bench_pipeline(A, kind)}


# ========================================================================================
# 5. In-season (trade deadline) study
# ========================================================================================
def season_bounds() -> dict:
    """year -> (first game, last regular-season game), 1966-2021."""
    g = sources.games()
    return {int(y): (grp.date.min(), grp.date.max()) for y, grp in g.groupby("year")}


def build_inseason() -> pd.DataFrame:
    """Every player-season 1966-2021 (shortened seasons left out) with exactly two stints and
    a dated move between the two clubs inside the season.  The first stint is "this season to
    date" on the day of the move; the second stint is the rest of the season.

    Uses only: the stint file (WAR, PA, outs by stint), the transaction file (date of the
    move), the game logs (season calendar).  to_date = stint 1, rest = stint 2.
    """
    st = metric.player_stints()
    ps = metric.player_seasons()
    bounds = season_bounds()
    n = st.groupby(["pid", "year"]).stint.transform("count")
    two = st[(n == 2) & st.year.isin([y for y in bounds if y not in ODD_SEASONS])]
    a = two[two.stint == 1].set_index(["pid", "year"])
    b = two[two.stint == 2].set_index(["pid", "year"])
    m = a.join(b, lsuffix="_a", rsuffix="_b", how="inner").reset_index()
    m = m[m.team_a.notna() & m.team_b.notna() & (m.team_a != m.team_b)]
    tr = sources.transactions()
    tr = tr[tr.pid.notna() & (tr.month > 0) & (tr.day > 0)]
    direct = tr[(tr.from_team != "") & (tr.to_team != "")][["pid", "year", "from_team", "to_team", "date", "type"]]
    direct = direct.sort_values("date").drop_duplicates(["pid", "year", "from_team", "to_team"])
    m = m.merge(direct, left_on=["pid", "year", "team_a", "team_b"], right_on=["pid", "year", "from_team", "to_team"], how="left")
    # released by the first club, later signed by the second: the release date ends "to date"
    rel = tr[(tr.type == "R") & (tr.from_team != "")][["pid", "year", "from_team", "date"]]
    rel = rel.sort_values("date").drop_duplicates(["pid", "year", "from_team"]).rename(columns={"date": "date_rel"})
    m = m.merge(rel, left_on=["pid", "year", "team_a"], right_on=["pid", "year", "from_team"], how="left", suffixes=("", "_r"))
    m["how"] = np.where(m.date.notna(), m.type, np.where(m.date_rel.notna(), "R", None))
    m["date"] = m.date.fillna(m.date_rel)
    m = m[m.date.notna()].copy()
    m["date"] = pd.to_datetime(m.date, format="%Y%m%d", errors="coerce")
    start = m.year.map(lambda y: bounds[y][0])
    end = m.year.map(lambda y: bounds[y][1])
    m = m[(m.date > start) & (m.date < end)].copy()
    m["f"] = ((m.date - start[m.index]).dt.days / (end[m.index] - start[m.index]).dt.days).clip(0.01, 0.99)
    col = _lookup(ps[ps.year >= 1952])
    out = pd.DataFrame({"pid": m.pid.values, "t": m.year.values, "f": m.f.values, "how": m.how.values,
                        "wc": m.war_a.values, "pac": m.pa_a.values, "ipc": m.ipouts_a.values,
                        "gc": m.g_a.values, "gsc": m.gs_p_a.values, "age": m.age_a.fillna(m.age_b).values,
                        "ros": m.war_b.values, "pa_ros": m.pa_b.values, "ip_ros": m.ipouts_b.values})
    sg = season_games()
    for k in (1, 2, 3):
        yr = out.t.values - k
        out[f"w{k}"] = col("war", out.pid, yr)
        out[f"pa{k}"] = col("pa", out.pid, yr)
        out[f"ip{k}"] = col("ipouts", out.pid, yr)
        out[f"g{k}"] = col("g", out.pid, yr)
        out[f"gs{k}"] = col("gs_p", out.pid, yr)
        out[f"sc{k}"] = season_scale(yr, sg)
    for h in range(1, HMAX):
        yr = out.t.values + h
        out[f"y{h}"] = np.where(yr <= LAST_FIT_TARGET, col("war", out.pid, yr) * season_scale(yr, sg), np.nan)
    # role on the day: this season to date and the two before it (else the third)
    pa = out.pac + out.pa1 + out.pa2
    ip = out.ipc + out.ip1 + out.ip2
    recent = (pa + ip) > 0
    out["kind"] = classify(np.where(recent, pa, out.pa3), np.where(recent, ip, out.ip3),
                           np.where(recent, out.gc + out.g1 + out.g2, out.g3),
                           np.where(recent, out.gsc + out.gs1 + out.gs2, out.gs3))
    return out[out.age.notna()].reset_index(drop=True)


def inseason_arrays(d: pd.DataFrame, kind: str) -> dict:
    d = d[d.kind == kind]
    raw = d[["pa1", "pa2", "pa3"]].values if kind == "H" else d[["ip1", "ip2", "ip3"]].values
    cur = d.pac.values if kind == "H" else d.ipc.values
    nxt = d[[f"y{h}" for h in range(1, HMAX)]].values
    return {"W": d[["w1", "w2", "w3"]].values.astype(float), "P": raw / FULL[kind], "SC": d[["sc1", "sc2", "sc3"]].values,
            "age": np.clip(d.age.values.astype(float), 19, 45), "f": d.f.values, "Wc": d.wc.values, "Pc": cur / FULL[kind],
            "ros": d.ros.values, "next": nxt, "t": d.t.values, "how": d.how.values, "pid": d.pid.values,
            "Pros": (d.pa_ros.values if kind == "H" else d.ip_ros.values) / FULL[kind]}


def fit_kappa(Bs: dict, consts: dict, grid=np.round(np.arange(0.4, 2.01, 0.1), 2)) -> pd.DataFrame:
    """Squared error of the rest-of-season and next-season projections for each weight kappa
    on this season's record, pooled over the three kinds (each kind's errors divided by that
    kind's error at kappa = 1 so no kind dominates)."""
    rows = []
    ref = {}
    for kappa in [1.0] + list(grid):
        r = {"kappa": kappa}
        tot_ros = tot_nxt = 0.0
        for kind, B in Bs.items():
            p, mu = _vec(consts[kind]), consts[kind]["mu"]
            ros, later = predict_inseason(B, p, mu, 2, kappa)
            e_ros = float(np.mean((ros - B["ros"]) ** 2))
            ok = ~np.isnan(B["next"][:, 0])
            e_nxt = float(np.mean((later[ok, 0] - B["next"][ok, 0]) ** 2))
            if kind not in ref:
                ref[kind] = (e_ros, e_nxt)
            r[f"{kind} ros"], r[f"{kind} next"] = np.sqrt(e_ros), np.sqrt(e_nxt)
            tot_ros += e_ros / ref[kind][0]
            tot_nxt += e_nxt / ref[kind][1]
        r["rel ros"], r["rel next"] = tot_ros / len(Bs), tot_nxt / len(Bs)
        rows.append(r)
    return pd.DataFrame(rows[1:])


# ========================================================================================
# 6. Uncertainty
# ========================================================================================
def fit_spread(P, A: dict) -> dict:
    """s0, s1: root-mean-square error against sqrt(projection) over 20 equal-count buckets of
    next season's projection.  sh: how much the same curve has to be scaled at longer
    horizons.  rho: the correlation that reproduces the spread of multi-season totals."""
    E = np.nan_to_num(A["Y"]) - P
    ok = A["WT"][:, 0] > 0
    q = pd.qcut(P[ok, 0], 20, duplicates="drop")
    g = pd.DataFrame({"q": q, "p": np.maximum(P[ok, 0], 0), "e2": E[ok, 0] ** 2}).groupby("q", observed=True).agg(p=("p", "mean"), v=("e2", "mean"))
    s1, s0 = np.polyfit(np.sqrt(g.p), np.sqrt(g.v), 1)
    ratio = []
    for h in range(HMAX - 1):
        ok = A["WT"][:, h] > 0
        model = s0 + s1 * np.sqrt(np.maximum(P[ok, h], 0))
        ratio.append(np.sqrt(np.mean(E[ok, h] ** 2) / np.mean(model ** 2)))
    hh = np.arange(HMAX - 1)
    sh = float(np.sum(hh * (np.array(ratio) - 1)) / np.sum(hh * hh))
    rhos = {}
    for n in range(2, 7):
        ok = (A["WT"][:, :n] > 0).all(axis=1)
        sd = (s0 + s1 * np.sqrt(np.maximum(P[ok, :n], 0))) * (1 + sh * np.arange(n))[None, :]
        tot = E[ok, :n].sum(axis=1)
        rhos[n] = float((np.mean(tot ** 2) - np.mean((sd ** 2).sum(axis=1))) / (np.mean(sd.sum(axis=1) ** 2) - np.mean((sd ** 2).sum(axis=1))))
    return {"s0": float(s0), "s1": float(s1), "sh": sh, "rho": float(np.median(list(rhos.values()))),
            "_ratio_by_h": [float(x) for x in ratio], "_rho_by_years": rhos}


def model_sd(P, kind_spread: dict) -> np.ndarray:
    """Per-season model SD for a matrix of projections (rows, horizons)."""
    s = kind_spread
    return (s["s0"] + s["s1"] * np.sqrt(np.maximum(P, 0))) * (1 + s["sh"] * np.arange(P.shape[1]))[None, :]


def face_matrix(A: dict, p, mu) -> np.ndarray:
    """Projection matrix with the record taken at face value (no ballast)."""
    q = np.array(p, dtype=float).copy()
    q[2] = 1e-6
    has = (A["P"] * np.array([[1.0, q[0], q[1]]])).sum(axis=1) > 0
    out = predict(A, q, mu)
    out[~has] = 0.0
    return out


# ========================================================================================
# 7. Examples (unit-testable) and the report
# ========================================================================================
# (description, history, age, kind, horizon_years, in_season, expected) -- expected values are
# the output of project() with the CONSTANTS above, rounded to 2 decimals.
EXAMPLES = [
    ("steady 4-WAR everyday hitter at 28", [(4.0, 650), (4.0, 650), (4.0, 650)], 28, "H", 5, None, None),
    ("same record at 34", [(4.0, 650), (4.0, 650), (4.0, 650)], 34, "H", 5, None, None),
    ("breakout: 6 WAR after 2 and 2, age 26", [(6.0, 680), (2.0, 600), (2.0, 550)], 26, "H", 5, None, None),
    ("rookie, one season, 3 WAR in 600 PA, age 23", [(3.0, 600)], 23, "H", 6, None, None),
    ("a few weeks: 0.5 WAR in 60 PA, age 23", [(0.5, 60)], 23, "H", 6, None, None),
    ("a few weeks: -0.3 WAR in 60 PA, age 23", [(-0.3, 60)], 23, "H", 6, None, None),
    ("missed last season, 3 WAR the two before, age 30", [(0.0, 0), (3.0, 620), (3.0, 640)], 30, "H", 3, None, None),
    ("ace: 6, 5, 5 WAR in 200+ IP, age 29", [(6.0, 215), (5.0, 205), (5.0, 210)], 29, "SP", 5, None, None),
    ("one good half-season starter, age 24", [(2.0, 90)], 24, "SP", 6, None, None),
    ("closer: 2.5, 2.0, 1.5 WAR in 65 IP, age 30", [(2.5, 68), (2.0, 65), (1.5, 62)], 30, "RP", 3, None, None),
    ("deadline: 4-WAR hitter at 28 with 3.0 WAR in 430 PA, two-thirds through",
     [(4.0, 650), (4.0, 650), (4.0, 650)], 28, "H", 3, {"war": 3.0, "pt": 430, "frac": 0.667}, None),
    ("deadline: same hitter with 0.5 WAR in 430 PA", [(4.0, 650), (4.0, 650), (4.0, 650)], 28, "H", 3,
     {"war": 0.5, "pt": 430, "frac": 0.667}, None),
    ("deadline: rookie starter, no earlier record, 2.0 WAR in 110 IP, age 24", [], 24, "SP", 4,
     {"war": 2.0, "pt": 110, "frac": 0.667}, None),
]
EXPECTED = {}     # filled from the last run; see the bottom of this file


def check_examples(expected=None) -> list:
    """Run the examples; assert the structural properties (and the stored numbers, when
    given).  Returns [(description, output)]."""
    out = []
    for desc, hist, age, kind, n, ins, _ in EXAMPLES:
        got = project(hist, age, kind, n, ins)
        assert len(got) == n and all(x >= 0 for x in got), desc
        out.append((desc, [round(x, 2) for x in got]))
    exp = EXPECTED if expected is None else expected
    for desc, got in out:
        if desc in exp:
            assert np.allclose(got, exp[desc], atol=0.011), (desc, got, exp[desc])
    h = [(4.0, 650), (3.0, 600), (2.0, 500)]
    base = project(h, 28, "H", 5)
    # more WAR in the record -> more projected, every season
    assert all(a > b for a, b in zip(project([(5.0, 650)] + h[1:], 28, "H", 5), base))
    # an older man with the same record projects lower in every season
    assert all(a < b for a, b in zip(project(h, 33, "H", 5), base))
    # opening day with nothing played is the offseason answer
    assert np.allclose(project(h, 28, "H", 5, {"war": 0.0, "pt": 0.0, "frac": 0.0}), base)
    # the last day of the season: nothing left this year, and next year is what the offseason
    # formula says with this season moved into the record
    end = project(h, 28, "H", 3, {"war": 5.0, "pt": 640, "frac": 1.0})
    nxt = project([(5.0, 640)] + h[:2], 29, "H", 2)
    assert abs(end[0]) < 1e-9 and np.allclose(end[1:], nxt)
    # the record at face value is above the projection for an above-average record, below for a poor one
    assert sum(face_value(h, 28, "H", 3)) > sum(base[:3])
    poor = [(0.2, 600), (0.3, 600), (0.1, 600)]
    assert sum(face_value(poor, 28, "H", 3)) < sum(project(poor, 28, "H", 3))
    # a short season is scaled: 1.5 WAR in 60 games of 2020 is treated as a full season's playing time
    assert project([(1.5, 240, 60)], 27, "H", 1)[0] > project([(1.5, 240)], 27, "H", 1)[0]
    # spread grows with the projection and with the number of seasons
    assert spread("H", 4.0) > spread("H", 1.0) and spread_total("SP", [3, 3, 3]) > spread_total("SP", [3, 3])
    return out


def md_table(df: pd.DataFrame, digits=2, int_cols=()) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        cells = []
        for c, v in zip(cols, row):
            if isinstance(v, str):
                cells.append(v)
            elif v is None or (isinstance(v, float) and np.isnan(v)):
                cells.append("")
            elif c in int_cols or isinstance(v, (int, np.integer)):
                cells.append(f"{int(v):,}")
            else:
                d = digits[c] if isinstance(digits, dict) and c in digits else (digits if not isinstance(digits, dict) else 2)
                cells.append(f"{v:.{d}f}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def check_last_season() -> dict:
    """Is the last season in the WAR file complete?  Compares it with the season before in the
    raw files, and counts players the loaders drop (no Lahman id yet)."""
    raw = sources.RAW / "bref"
    out = {}
    ids = set(sources.bbref_to_pid().keys())
    for name, ptcol in (("war_daily_bat.txt", "PA"), ("war_daily_pitch.txt", "IPouts")):
        df = pd.read_csv(raw / name, dtype=str, keep_default_na=False, encoding="utf-8", encoding_errors="replace",
                         usecols=["player_ID", "year_ID", "lg_ID", ptcol, "WAR"])
        df = df[df.lg_ID.isin(["AL", "NL"]) & df.year_ID.isin([str(LAST_DATA - 1), str(LAST_DATA)])]
        df["pt"] = pd.to_numeric(df[ptcol], errors="coerce").fillna(0)
        df["war"] = pd.to_numeric(df.WAR, errors="coerce").fillna(0)
        df["unmapped"] = ~df.player_ID.isin(ids)
        for y, g in df.groupby("year_ID"):
            out[(ptcol, int(y))] = {"total": float(g.pt.sum()), "war": float(g.war.sum()), "players": int(g.player_ID.nunique()),
                                    "unmapped_players": int(g[g.unmapped].player_ID.nunique()), "unmapped_war": float(g[g.unmapped].war.sum())}
    return out


def _wmean(x, w):
    return float(np.sum(x * w) / np.sum(w)) if np.sum(w) > 0 else np.nan


def _rmse(P, A, h, m=None):
    w = A["WT"][:, h - 1] * (1.0 if m is None else m)
    return float(np.sqrt(np.sum(w * (P[:, h - 1] - np.nan_to_num(A["Y"][:, h - 1])) ** 2) / np.sum(w))) if np.sum(w) > 0 else np.nan


def _corr(P, A, h, m=None):
    ok = (A["WT"][:, h - 1] > 0) & (True if m is None else m)
    if ok.sum() < 3 or P[ok, h - 1].std() == 0:
        return np.nan
    return float(np.corrcoef(P[ok, h - 1], A["Y"][ok, h - 1])[0, 1])


def offseason_moves() -> dict:
    """(pid, season) pairs for players traded / signed as free agents in the offseason before
    that season (15 Oct - 31 Mar), league-wide.  Used only to CHECK calibration, never to fit."""
    t = sources.transactions()
    t = t[t.pid.notna() & (t.month > 0) & t.type.isin(["T", "F"])]
    season = np.where(t.month >= 10, t.year + 1, np.where(t.month <= 3, t.year, -1))
    keep = (season > 0) & ~((t.month == 10) & (t.day < 15))
    out = {}
    for typ in ("T", "F"):
        m = keep & (t.type == typ).values
        out[typ] = set(zip(t.pid.values[m], season[m]))
    return out


def main() -> None:
    import json
    import time
    from concurrent.futures import ProcessPoolExecutor

    t0 = time.time()
    L = []                                                      # lines of the note
    add = L.append
    d = build_table()
    with ProcessPoolExecutor(3) as ex:
        res = {r["kind"]: r for r in ex.map(work_kind, [(k, d[d.kind == k]) for k in KINDS])}
    print(f"fits done {time.time() - t0:.0f}s")
    AA = {k: arrays(d, k) for k in KINDS}
    fitted = {k: {**{n: float(v) for n, v in zip(PARAMS, res[k]["p"])}, "mu": res[k]["mu"]} for k in KINDS}
    spread_fit = {k: fit_spread(res[k]["P_cv"], AA[k]) for k in KINDS}
    consts = {"full_season": dict(FULL), "gamma": GAMMA, "kappa": 1.0,
              **{k: {n: round(v, 3 if n != "peak" else 2) for n, v in fitted[k].items()} for k in KINDS},
              "spread": {k: {n: round(spread_fit[k][n], 2) for n in ("s0", "s1", "sh", "rho")} for k in KINDS}}

    add("# Projection: a Marcel-style WAR projection with multi-year aging")
    add("")
    add("Working code: `research/projection.py`. Run `python3 research/projection.py` from the project root (about two minutes); "
        "it refits every constant from the raw data and rewrites this note, so every number below comes from the pinned files. "
        "WAR is Baseball-Reference WAR as loaded by `pipeline/metric.py`. Nothing in this study looks at which moves the game asks about.")
    add("")
    add("## The formula in two sentences")
    add("")
    add("**Level:** a player's WAR per full season over his last three seasons (most recent counted most, with a slug of "
        "league-average play mixed in so a thin record is pulled to the mean) times his expected playing time (mostly last "
        "season's, partly the one before). **Path:** for each season ahead, multiply by a keep-rate that falls with every year past "
        "the peak age, add a fixed amount for every year he is younger than the peak (or take a little off for every year older), and never go below zero.")
    add("")
    add("```")
    add("rate = (W1 + a2*W2 + a3*W3 + R*mu) / (P1 + a2*P2 + a3*P3 + R)        W = WAR, P = playing time in full seasons")
    add("v    = rate * (c1*P1 + c2*P2)                                        (650 PA / 200 IP / 65 IP = one full season)")
    add("each season ahead, at age a:   y = max(peak - a, 0),  o = max(a - peak, 0)")
    add("v    = max(0, v*(keep - fade*o) + grow*y*active - drop*o)            active = 1 if he played in the majors last season, else 0.4")
    add("```")
    add("")
    add("Ten fitted constants per player type. `mu` is not fitted by the projection: it is total WAR / total playing time of that player type. "
        "`active`'s 0.4 is one shared number (fitted separately it came out 0.37 hitters / 0.45 starters / 0.39 relievers).")
    add("")
    rows = []
    meaning = {"a2": "weight of season t-2 (t-1 = 1)", "a3": "weight of season t-3", "R": "ballast: full seasons of league-average play mixed in",
               "mu": "league-average WAR per full season (measured, not fitted)", "c1": "share of last season's playing time expected again",
               "c2": "share of the season before's", "keep": "share of value kept each year at or below the peak age",
               "fade": "extra share lost per year of age past the peak", "grow": "WAR added per year of age under the peak (each season)",
               "drop": "WAR taken off per year of age past the peak (each season)", "peak": "peak age"}
    for n in ["a2", "a3", "R", "mu", "c1", "c2", "keep", "fade", "grow", "drop", "peak"]:
        r = {"constant": n, "meaning": meaning[n]}
        for k in KINDS:
            r[KIND_NAME[k]] = fitted[k][n]
        if n != "mu":
            i = PARAMS.index(n)
            for k in KINDS:
                f = res[k]["folds"][:, i]
                r[f"{k} range over 5 fits"] = f"{f.min():.3f}-{f.max():.3f}"
        else:
            for k in KINDS:
                r[f"{k} range over 5 fits"] = ""
        rows.append(r)
    add(md_table(pd.DataFrame(rows), digits=3))
    add("")
    add("The last three columns are the lowest and highest value across five fits that each leave out a different fifth of the players: "
        "a wide range means the data do not pin that constant down (the ballast `R` and the old-age terms move most; they trade off against each other with little change in the projections).")
    add("")
    own = []
    for k in KINDS:
        c = fitted[k]
        for label, pt in (("one full season", (1, 0, 0)), ("three full seasons", (1, 1, 1)), ("a third of a season", (1 / 3, 0, 0)), ("three weeks (0.1)", (0.1, 0, 0))):
            w = pt[0] + c["a2"] * pt[1] + c["a3"] * pt[2]
            own.append({"type": KIND_NAME[k], "record": label, "weight on his own rate": w / (w + c["R"]), "weight on the league rate": c["R"] / (w + c["R"])})
    add("**How much is shrunk, as a function of playing time** (the rate only; playing time and aging come after):")
    add("")
    add(md_table(pd.DataFrame(own)))
    add("")

    # ------------------------------------------------------------------ 1. table
    add("## 1. The modelling table")
    add("")
    chk = check_last_season()
    add(f"`build_table()`: one row per player and season t, for every season from the one after his first in the majors to three after his last "
        f"(so at least one of t-1, t-2, t-3 is on record). History is read from 1952 on (seasons from 1955 are needed for t-3 only from 1958; the fit starts at t = {FIRST_T}). "
        f"Inputs are WAR and playing time in t-1, t-2, t-3 (zero when he did not play), age, and player type from the last two seasons he played "
        f"(pitcher if outs > 0.75 x PA; starter if he started half his games). Targets are WAR in t ... t+7.")
    add("")
    add("- **Absent seasons are zeros, never dropped.** A man who is released, hurt or retired counts as 0 WAR for that season, so nobody is flattered by survivorship.")
    add("- **Shortened seasons.** WAR and playing time are scaled to 162 games (162 / games the median club played, from the game logs). "
        "A scaled-up target is noisier, so the fit weights it by 1 / scale (a 2020 target counts 0.37). In the rate, the record is used unscaled: 60 games are 60 games of evidence.")
    b25, b26 = chk[("PA", LAST_DATA - 1)], chk[("PA", LAST_DATA)]
    p25, p26 = chk[("IPouts", LAST_DATA - 1)], chk[("IPouts", LAST_DATA)]
    add(f"- **The still-active tail.** A target later than the last season on file is missing (not zero) and carries no weight. "
        f"**{LAST_DATA} is a complete season in the WAR file** ({b26['total']:,.0f} PA and {p26['total']:,.0f} outs against {b25['total']:,.0f} and {p25['total']:,.0f} in {LAST_DATA - 1}), "
        f"but {b26['unmapped_players'] + p26['unmapped_players']} of its player rows have no Lahman id yet (the pinned Lahman is {LAST_DATA - 1}) and are dropped by the loader: "
        f"they are the {LAST_DATA} debutants ({b26['unmapped_war'] + p26['unmapped_war']:.0f} WAR). No row of this table needs them (a row needs earlier big-league time), so {LAST_DATA} is usable as a target. "
        f"It was kept out of the fit as an untouched test (section 2e): constants are fitted on targets {FIRST_T}-{LAST_FIT_TARGET}.")
    add("")
    rows = []
    for k in KINDS:
        A = AA[k]
        dk = d[d.kind == k]
        m = A["t"] <= LAST_FIT_TARGET
        rows.append({"type": KIND_NAME[k], "rows (t 1969-2025)": int(m.sum()), "players": int(pd.Series(A["pid"][m]).nunique()),
                     "no big-league time in t-1": float((A["P"][m, 0] == 0).mean()),
                     "did not play in t": float(1 - np.nanmean(dk.in0.values[m])), "did not play in t+4": float(1 - np.nanmean(dk.in4.values[m & (A["t"] + 4 <= LAST_FIT_TARGET)])),
                     "mean WAR t-1": float((A["W"][m, 0] * A["SC"][m, 0]).mean()), "mean WAR t": _wmean(np.nan_to_num(A["Y"][m, 0]), A["WT"][m, 0]),
                     "mean WAR t+4": _wmean(np.nan_to_num(A["Y"][:, 4]), A["WT"][:, 4])})
    add(md_table(pd.DataFrame(rows)))
    add("")
    add("About three rows in ten describe a man who was not in the majors the season before, and they are easy to project (near zero). "
        "They are part of the truth (a traded player can be one of them) but they flatter every accuracy number, so section 2b repeats the comparison for players who did play last season.")
    add("")

    # ------------------------------------------------------------------ 2. accuracy
    add("## 2. Fit and out-of-sample accuracy")
    add("")
    add("Least squares on every row and every horizon at once. **Out of sample by player:** the players are split into five groups by a hash of their id; "
        "each group is projected with constants fitted on the other four. Baselines: (1) last season's WAR carried forward; "
        "(2) the unregressed 5/4/3 weighted average of the last three seasons, carried forward. RMSE and correlation in WAR per 162 games.")
    add("")
    add("### 2a. All rows")
    for k in KINDS:
        A = AA[k]
        sc_m, sc_c, sc_5 = score(res[k]["P_cv"], A), score(base_carry(A), A), score(base_543(A), A)
        sc_r = score(res[k]["P_rich"], A)
        t = pd.DataFrame({"season ahead": sc_m.h, "n": sc_m.n, "RMSE last year carried": sc_c.rmse, "RMSE 5/4/3": sc_5.rmse, "RMSE projection": sc_m.rmse,
                          "corr last year": sc_c["corr"], "corr 5/4/3": sc_5["corr"], "corr projection": sc_m["corr"],
                          "mean projected - mean actual": sc_m.bias, "RMSE 100-term benchmark": sc_r.rmse})
        if res[k]["P_pipe"] is not None:
            t["RMSE current pipeline form"] = score(res[k]["P_pipe"], A).rmse
        add("")
        add(f"**{KIND_NAME[k].capitalize()}**")
        add("")
        add(md_table(t, digits={"RMSE last year carried": 3, "RMSE 5/4/3": 3, "RMSE projection": 3, "corr last year": 3, "corr 5/4/3": 3,
                                "corr projection": 3, "mean projected - mean actual": 3, "RMSE 100-term benchmark": 3, "RMSE current pipeline form": 3}))
    add("")
    add("The 100-term benchmark is a separate regression for every horizon with a dummy and two slopes for every age (also out of sample by player). "
        "It is not proposed; it shows that a much bigger model buys under 1% of RMSE. "
        "'Current pipeline form' is `pipeline/projection.py` with the 14 constants per type now in `constants.json` (fitted there on these seasons, so in-sample for it).")
    add("")
    add("### 2b. Players who were in the majors last season")
    add("")
    rows = []
    for k in KINDS:
        A = AA[k]
        act = A["P"][:, 0] > 0
        for h in (1, 3, 5):
            rows.append({"type": KIND_NAME[k], "season ahead": h, "n": int((act & (A["WT"][:, h - 1] > 0)).sum()),
                         "RMSE last year carried": _rmse(base_carry(A), A, h, act), "RMSE 5/4/3": _rmse(base_543(A), A, h, act),
                         "RMSE projection": _rmse(res[k]["P_cv"], A, h, act), "corr last year": _corr(base_carry(A), A, h, act),
                         "corr 5/4/3": _corr(base_543(A), A, h, act), "corr projection": _corr(res[k]["P_cv"], A, h, act)})
    add(md_table(pd.DataFrame(rows), digits=3))
    add("")
    add("### 2c. Out of sample by era")
    add("")
    add("Constants fitted on decisions through 1994 projecting 1995 on, and the reverse, against the by-player test on the same rows.")
    add("")
    rows = []
    for k in KINDS:
        A = AA[k]
        r = {"type": KIND_NAME[k]}
        for h in (1, 3, 5):
            r[f"RMSE h{h} by player"] = _rmse(res[k]["P_cv"], A, h)
            r[f"RMSE h{h} across eras"] = _rmse(res[k]["P_era"], A, h)
        rows.append(r)
    add(md_table(pd.DataFrame(rows), digits=3))
    add("")
    rows = []
    for k in KINDS:
        for label, p in (("1969-1994", res[k]["p_early"]), ("1995-2025", res[k]["p_late"])):
            rows.append({"type": KIND_NAME[k], "decisions": label, **{n: float(v) for n, v in zip(PARAMS, p)}})
    add(md_table(pd.DataFrame(rows), digits=3))
    add("")
    add("### 2d. Does it hold for players who were actually traded or signed?")
    add("")
    add("A check only (nothing is fitted on it): rows for players who were traded, or signed as free agents, in the offseason before season t "
        "(every such transaction in the file, 15 October - 31 March). Out-of-sample projections against what happened.")
    add("")
    mv = offseason_moves()
    rows = []
    for k in KINDS:
        A = AA[k]
        key = list(zip(A["pid"], A["t"]))
        flags = {"traded that winter": np.array([x in mv["T"] for x in key]), "signed as a free agent that winter": np.array([x in mv["F"] for x in key])}
        flags["neither"] = ~(flags["traded that winter"] | flags["signed as a free agent that winter"])
        for label, m in flags.items():
            r = {"type": KIND_NAME[k], "group": label, "n": int((m & (A["WT"][:, 0] > 0)).sum())}
            for h in (1, 2, 3):
                w = A["WT"][:, h - 1] * m
                r[f"proj h{h}"], r[f"actual h{h}"] = _wmean(res[k]["P_cv"][:, h - 1], w), _wmean(np.nan_to_num(A["Y"][:, h - 1]), w)
            rows.append(r)
    moved_tab = pd.DataFrame(rows)
    add(md_table(moved_tab))
    add("")
    add(f"### 2e. The untouched season: {LAST_DATA}")
    add("")
    add(f"No {LAST_DATA} result was used to fit anything. Projections made with the final constants for every row whose target season is {LAST_DATA}:")
    add("")
    rows = []
    for k in KINDS:
        A26 = arrays(d, k, last_target=LAST_DATA)
        for h in (1, 2, 3, 5):
            m = (A26["T"][:, h - 1] == LAST_DATA)
            e = res[k]["P_full"][m, h - 1] - A26["Y"][m, h - 1]
            rows.append({"type": KIND_NAME[k], "season ahead": h, "n": int(m.sum()), "RMSE": float(np.sqrt(np.mean(e ** 2))),
                         "RMSE by-player test, all years": _rmse(res[k]["P_cv"], AA[k], h),
                         "mean projected": float(res[k]["P_full"][m, h - 1].mean()), "mean actual": float(A26["Y"][m, h - 1].mean())})
    add(md_table(pd.DataFrame(rows), digits=3))
    add("")

    # ------------------------------------------------------------------ 3. short records
    add("## 3. Short track records")
    add("")
    add("The formula needs no special case. A season before his debut is a season with no playing time: it adds nothing to the rate, so the ballast dominates "
        "(table at the top: three weeks of play leaves 26% / 13% / 2% of the weight on his own rate), and expected playing time is `c1` x what he has actually played. "
        "What a short record cannot shrink is the age term: a 23-year-old who has reached the majors gets the growth of the average 23-year-old big leaguer. "
        "Out-of-sample accuracy by how long he had been in the majors and how much he played last season:")
    add("")
    rows = []
    for k in KINDS:
        A = AA[k]
        ps1 = A["P"][:, 0] * A["SC"][:, 0]
        groups = [("debuted last season, a few weeks (under 0.15 of a season)", (A["exp"] == 1) & (ps1 > 0) & (ps1 < 0.15)),
                  ("debuted last season, part-time (0.15-0.5)", (A["exp"] == 1) & (ps1 >= 0.15) & (ps1 < 0.5)),
                  ("debuted last season, regular (0.5+)", (A["exp"] == 1) & (ps1 >= 0.5)),
                  ("two seasons since debut, played last season", (A["exp"] == 2) & (ps1 > 0)),
                  ("three or more, played last season", (A["exp"] >= 3) & (ps1 > 0))]
        for label, m in groups:
            r = {"type": KIND_NAME[k], "record": label, "n": int((m & (A["WT"][:, 0] > 0)).sum())}
            for h in (1, 3):
                w = A["WT"][:, h - 1] * m
                r[f"proj h{h}"], r[f"actual h{h}"] = _wmean(res[k]["P_cv"][:, h - 1], w), _wmean(np.nan_to_num(A["Y"][:, h - 1]), w)
                r[f"RMSE h{h}"] = _rmse(res[k]["P_cv"], A, h, m)
                if h == 1:
                    r["RMSE h1 last year carried"] = _rmse(base_carry(A), A, 1, m)
                r[f"corr h{h}"] = _corr(res[k]["P_cv"], A, h, m)
            rows.append(r)
    short_tab = pd.DataFrame(rows)
    add(md_table(short_tab))
    add("")
    add("Tested and not adopted: treating the seasons before a debut as 'missing' in the playing-time line (re-using the debut season's playing time for the season before). "
        "It turned the under-projection of first-year regulars into an over-projection of the same size and left RMSE unchanged.")
    add("")

    # ------------------------------------------------------------------ 4. in-season
    add("## 4. In-season (trade deadline) version")
    add("")
    ins = build_inseason()
    Bs = {k: inseason_arrays(ins, k) for k in KINDS}
    add("**Rule.** Slide the three-season window forward to today. With a share f of the season played, this season to date is the newest 'season' "
        "(its WAR and playing time added in full), and each older season is counted partly at its old weight and partly at the next weight down "
        "(last season at `1 - f + f*a2`, the one before at `(1-f)*a2 + f*a3`, the one before that at `(1-f)*a3`); playing time is slid the same way. "
        "The level `v` is then computed as usual. The rest of this season is `(1-f)` of a season at a level between the chain's first value (f = 0) and `v` itself (f = 1); "
        "each later season is the same mix of the chain started this season and the chain started next season. "
        "At f = 0 this is exactly the offseason projection, and at f = 1 it is exactly the offseason projection made the day the season ends, so nothing jumps.")
    add("")
    add(f"**Test data.** The WAR file is by stint, not by date, so 'to date' can only be seen for players who changed clubs. `build_inseason()` takes every player-season 1966-2021 "
        f"(1981, 1994, 1995 and 2020 left out) with exactly two stints and a dated move between those two clubs inside the season: {len(ins):,} player-seasons "
        f"({', '.join(f'{int((ins.how == h).sum()):,} {n}' for h, n in (('T', 'trades'), ('W', 'waiver claims'), ('P', 'purchases'), ('R', 'release then signing')))}). "
        f"Stint 1 is the record on the day, stint 2 is the rest of the season. f is the share of the calendar between the first and last game of the season.")
    add("")
    kap = fit_kappa(Bs, fitted)
    best_ros, best_nxt = kap.loc[kap["rel ros"].idxmin()], kap.loc[kap["rel next"].idxmin()]
    add("**The blend weight.** One free number was tried: kappa, the weight of this season's record relative to a completed season's (1 = the rule above). "
        "Squared error relative to kappa = 1, averaged over the three player types:")
    add("")
    add(md_table(kap[kap.kappa.isin([0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 2.0])][["kappa", "rel ros", "rel next"]].rename(
        columns={"rel ros": "rest-of-season squared error (1.0 = kappa 1)", "rel next": "next-season squared error (1.0 = kappa 1)"}), digits={"kappa": 1, "rest-of-season squared error (1.0 = kappa 1)": 4, "next-season squared error (1.0 = kappa 1)": 4}))
    add("")
    add(f"The curve is flat: the best kappa is {best_ros.kappa:.1f} for the rest of the season and {best_nxt.kappa:.1f} for next season, and each beats kappa = 1 by "
        f"{(1 - best_ros['rel ros']) * 100:.2f}% and {(1 - best_nxt['rel next']) * 100:.2f}% of squared error. **Recommendation: kappa = 1, no fitted constant.**")
    add("")
    rows, cal_rows = [], []

    def rm(e):
        return float(np.sqrt(np.nanmean(e ** 2)))

    ins_bias = {}
    for k in KINDS:
        B = Bs[k]
        p, mu = res[k]["p"], res[k]["mu"]
        f = B["f"]
        A0 = {"W": B["W"], "P": B["P"], "SC": B["SC"], "age": B["age"], "active": (B["P"][:, 0] > 0).astype(float)}
        off = predict(A0, p, mu, 3)
        ros, later = predict_inseason(B, p, mu, 2, 1.0)
        ros_s, later_s = predict_inseason(B, p, mu, 2, 1.0, simple=True)
        pace = B["Wc"] / np.maximum(f, 0.05) * (1 - f)
        Wn = np.column_stack([B["Wc"] + B["ros"], B["W"][:, :2]])
        Pn = np.column_stack([B["Pc"] + B["Pros"], B["P"][:, :2]])
        An = {"W": Wn, "P": Pn, "SC": np.column_stack([np.ones(len(f)), B["SC"][:, :2]]), "age": B["age"] + 1, "active": (Pn[:, 0] > 0).astype(float)}
        eos = predict(An, p, mu, 1)[:, 0]
        y1 = B["next"][:, 0]
        ok = ~np.isnan(y1)
        rows.append({"type": KIND_NAME[k], "n": len(f), "target": "rest of season", "mean actual": float(B["ros"].mean()), "mean projected": float(ros.mean()),
                     "RMSE this season ignored": rm((1 - f) * off[:, 0] - B["ros"]), "RMSE pace to date": rm(pace - B["ros"]),
                     "RMSE sliding window": rm(ros - B["ros"]), "RMSE simple variant": rm(ros_s - B["ros"]), "RMSE knowing the full season": np.nan,
                     "corr sliding window": float(np.corrcoef(ros, B["ros"])[0, 1])})
        rows.append({"type": KIND_NAME[k], "n": int(ok.sum()), "target": "next season", "mean actual": float(y1[ok].mean()), "mean projected": float(later[ok, 0].mean()),
                     "RMSE this season ignored": rm((off[:, 1] - y1)[ok]), "RMSE pace to date": np.nan, "RMSE sliding window": rm((later[:, 0] - y1)[ok]),
                     "RMSE simple variant": rm((later_s[:, 0] - y1)[ok]), "RMSE knowing the full season": rm((eos - y1)[ok]),
                     "corr sliding window": float(np.corrcoef(later[ok, 0], y1[ok])[0, 1])})
        full_level = ros / np.maximum(1 - f, 1e-9)
        sd_model = (spread_fit[k]["s0"] + spread_fit[k]["s1"] * np.sqrt(np.maximum(full_level, 0))) * np.sqrt(1 - f)
        ins_bias[k] = {"ros_sd_ratio": float(np.sqrt(np.mean((ros - B["ros"]) ** 2) / np.mean(sd_model ** 2)))}
        for label, m in (("traded", B["how"] == "T"), ("waived, sold or released", B["how"] != "T"),
                         ("before 35% of the season", f < 0.35), ("35-60%", (f >= 0.35) & (f < 0.6)), ("60-72% (the deadline)", (f >= 0.6) & (f < 0.72)), ("after 72%", f >= 0.72)):
            cal_rows.append({"type": KIND_NAME[k], "group": label, "n": int(m.sum()), "rest of season: projected": float(ros[m].mean()), "rest of season: actual": float(B["ros"][m].mean()),
                             "next season: projected": float(later[m & ok, 0].mean()), "next season: actual": float(y1[m & ok].mean())})
    add("**Accuracy.** 'This season ignored' is the offseason projection made before the season; 'pace to date' is WAR to date x (1-f)/f; "
        "'simple variant' is the same window with the rest of the season = (1-f) x the chain's first value and later seasons = the following values (no blending of the two chains); "
        "'knowing the full season' is the ordinary offseason projection made after the season (a floor for next season).")
    add("")
    ins_tab = pd.DataFrame(rows)
    add(md_table(ins_tab, digits=3))
    add("")
    add("**Calibration by group** (mean WAR):")
    add("")
    ins_cal = pd.DataFrame(cal_rows)
    add(md_table(ins_cal))
    add("")

    # ------------------------------------------------------------------ 5. uncertainty
    add("## 5. Uncertainty and the risk factor")
    add("")
    add("All from out-of-sample errors (actual minus projected WAR, 162-game basis).")
    add("")
    add("### 5a. Spread by player type, age and horizon")
    add("")
    thr = {"H": 1.5, "SP": 1.5, "RP": 0.5}
    rows = []
    for k in KINDS:
        A = AA[k]
        E = np.nan_to_num(A["Y"]) - res[k]["P_cv"]
        ab = pd.cut(A["age"], [0, 25, 28, 31, 34, 50], labels=["25 or under", "26-28", "29-31", "32-34", "35 and up"])
        for label, m in (("all", np.ones(len(ab), bool)), (f"projected {thr[k]}+ WAR next season", res[k]["P_cv"][:, 0] >= thr[k])):
            for band in ab.categories:
                mm = m & (ab == band)
                r = {"type": KIND_NAME[k], "who": label, "age": band, "n": int(mm.sum()), "mean projected h1": float(res[k]["P_cv"][mm, 0].mean())}
                for h in (1, 2, 3, 5, 7):
                    ok = mm & (A["WT"][:, h - 1] > 0)
                    r[f"SD h{h}"] = float(E[ok, h - 1].std()) if ok.sum() > 30 else np.nan
                rows.append(r)
    sd_tab = pd.DataFrame(rows)
    add(md_table(sd_tab))
    add("")
    add("### 5b. A formula for the spread")
    add("")
    add("The spread depends mostly on **how much is projected**, not on age as such: an older player's spread at long horizons is small only because his projection is. "
        "Fitted on 20 equal-count buckets of next season's projection:")
    add("")
    add("```")
    add("SD of one season, h seasons ahead   = (s0 + s1*sqrt(max(projected WAR, 0))) * (1 + sh*(h-1))")
    add("SD of the total over several seasons = sqrt((1-rho)*sum(SD^2) + rho*sum(SD)^2)      (a player's errors move together)")
    add("```")
    add("")
    add(md_table(pd.DataFrame([{"type": KIND_NAME[k], **{n: spread_fit[k][n] for n in ("s0", "s1", "sh", "rho")},
                                "SD at 1 WAR": spread_fit[k]["s0"] + spread_fit[k]["s1"], "SD at 3 WAR": spread_fit[k]["s0"] + spread_fit[k]["s1"] * np.sqrt(3)} for k in KINDS])))
    add("")
    rows = []
    for k in KINDS:
        A, P = AA[k], res[k]["P_cv"]
        E = np.nan_to_num(A["Y"]) - P
        edges = [-1, 0.1, 0.5, 1, 2, 3, 4.5, 30] if k != "RP" else [-1, 0.05, 0.2, 0.5, 1, 30]
        for h in (1, 3, 5):
            ok = A["WT"][:, h - 1] > 0
            b = pd.cut(P[ok, h - 1], edges)
            sdm = model_sd(P, spread_fit[k])[ok, h - 1]
            g = pd.DataFrame({"b": b, "e": E[ok, h - 1], "p": P[ok, h - 1], "m": sdm ** 2}).groupby("b", observed=True).agg(
                n=("e", "size"), p=("p", "mean"), sd=("e", lambda x: float(np.sqrt(np.mean(x ** 2)))), m=("m", lambda x: float(np.sqrt(np.mean(x)))))
            for key, r in g.iterrows():
                rows.append({"type": KIND_NAME[k], "season ahead": h, "projected WAR": str(key), "n": int(r.n), "mean projected": r.p, "actual spread (RMS error)": r.sd, "formula": r.m})
    sdp = pd.DataFrame(rows)
    add(md_table(sdp[sdp["season ahead"].isin([1, 5])]))
    add("")
    rows = []
    for k in KINDS:
        A, P = AA[k], res[k]["P_cv"]
        E = np.nan_to_num(A["Y"]) - P
        sdm = model_sd(P, spread_fit[k])
        s = spread_fit[k]
        for n in (1, 2, 3, 4, 5, 6):
            ok = (A["WT"][:, :n] > 0).all(axis=1) & (P[:, 0] >= thr[k])
            tot_m = np.sqrt((1 - s["rho"]) * (sdm[ok, :n] ** 2).sum(axis=1) + s["rho"] * sdm[ok, :n].sum(axis=1) ** 2)
            rows.append({"type": KIND_NAME[k], "seasons": n, "n": int(ok.sum()), "mean projected total": float(P[ok, :n].sum(axis=1).mean()),
                         "actual spread of the total": float(np.sqrt(np.mean(E[ok, :n].sum(axis=1) ** 2))), "formula": float(np.sqrt(np.mean(tot_m ** 2))),
                         "if errors were independent": float(np.sqrt(np.mean((sdm[ok, :n] ** 2).sum(axis=1))))})
    tot_tab = pd.DataFrame(rows)
    add(f"**Multi-season totals** for players projected {thr['H']}+ WAR next season ({thr['RP']}+ for relievers). The spread of a total is far wider than independent errors would give:")
    add("")
    add(md_table(tot_tab))
    add("")
    add("### 5c. How often a projection busts")
    add("")
    add("Same players, three-season totals: share whose actual total was under half the projected total (bust) or over one and a half times it (boom).")
    add("")
    rows = []
    for k in KINDS:
        A, P = AA[k], res[k]["P_cv"]
        ok = (A["WT"][:, :3] > 0).all(axis=1) & (P[:, 0] >= thr[k])
        act, proj = np.nan_to_num(A["Y"][:, :3]).sum(axis=1), P[:, :3].sum(axis=1)
        ab = pd.cut(A["age"], [0, 27, 31, 50], labels=["27 or under", "28-31", "32 and up"])
        for band in ab.categories:
            m = ok & (ab == band)
            rows.append({"type": KIND_NAME[k], "age": band, "n": int(m.sum()), "mean projected (3 seasons)": float(proj[m].mean()), "mean actual": float(act[m].mean()),
                         "bust (under half)": float((act[m] < 0.5 * proj[m]).mean()), "boom (over 1.5x)": float((act[m] > 1.5 * proj[m]).mean()),
                         "SD / projected": float((act[m] - proj[m]).std() / proj[m].mean())})
    bust_tab = pd.DataFrame(rows)
    add(md_table(bust_tab))
    add("")
    add("### 5d. The face-value gap")
    add("")
    add("`face_value()` is the same projection with no ballast (R = 0): his rate is exactly his weighted WAR per full season. "
        "The gap (face value minus projection, three-season totals) is what a buyer who believes the record overpays by. Same players as above, split by the size of the gap:")
    add("")
    rows = []
    gap_stats = {}
    for k in KINDS:
        A, P = AA[k], res[k]["P_cv"]
        F = face_matrix(A, res[k]["p"], res[k]["mu"])
        ok = (A["WT"][:, :3] > 0).all(axis=1) & (P[:, 0] >= thr[k])
        gap = (F[:, :3] - res[k]["P_full"][:, :3]).sum(axis=1)
        act, proj = np.nan_to_num(A["Y"][:, :3]).sum(axis=1), P[:, :3].sum(axis=1)
        q = pd.qcut(gap[ok], 3, labels=["smallest third", "middle third", "largest third"])
        g = pd.DataFrame({"q": q, "gap": gap[ok], "proj": proj[ok], "err": act[ok] - proj[ok]}).groupby("q", observed=True).agg(
            n=("gap", "size"), gap=("gap", "mean"), proj=("proj", "mean"), bias=("err", "mean"), sd=("err", "std"))
        gap_stats[k] = {"median": float(np.median(gap[ok])), "p10": float(np.percentile(gap[ok], 10)), "p90": float(np.percentile(gap[ok], 90)),
                        "share_of_proj": float(np.median(gap[ok] / proj[ok]))}
        for key, r in g.iterrows():
            rows.append({"type": KIND_NAME[k], "face-value gap": str(key), "n": int(r.n), "mean gap (WAR, 3 seasons)": r.gap, "mean projected": r.proj,
                         "actual minus projected": r.bias, "spread of actual minus projected": r.sd})
    gap_tab = pd.DataFrame(rows)
    add(md_table(gap_tab))
    add("")
    add("If the regression is right, 'actual minus projected' is near zero in every row (the gap is money a face-value buyer loses on average, and the projection has already taken it out).")
    add("")
    add("### 5e. Proposed definition of risk")
    add("")
    add("Two numbers, both in WAR over the seasons the club is buying, both computed from the decision-day record only (`risk()` in the code):")
    add("")
    add("1. **Spread**: the SD of actual minus projected total WAR from the formula in 5b. This is the honest width of the bet. It is what should decide how firmly a verdict is stated: a difference between two sides of a deal that is a small fraction of the spread is a coin flip.")
    add("2. **Face-value gap**: projected total with the record at face value minus the projection (5d). This is the part of a face-value price that history says is not there. "
        "It is the natural 'neutralise the risk input' switch for the key-factor test: re-grade the deal with `face_value()` in place of `project()` and see how far the answer moves.")
    add("")
    add("One summary number if the game wants one: `risk_index = spread / (spread + projected)`, between 0 and 1 (the share of the bet that is noise). Typical sizes, three-season window, players projected as regulars:")
    add("")
    rows = []
    for k in KINDS:
        A, P = AA[k], res[k]["P_full"]
        sdm = model_sd(P, spread_fit[k])
        s = spread_fit[k]
        F = face_matrix(A, res[k]["p"], res[k]["mu"])
        ok = (P[:, 0] >= thr[k]) & (A["t"] <= LAST_FIT_TARGET)
        ab = pd.cut(A["age"], [0, 27, 31, 50], labels=["27 or under", "28-31", "32 and up"])
        for band in ab.categories:
            m = ok & (ab == band)
            proj = P[m, :3].sum(axis=1)
            sd3 = np.sqrt((1 - s["rho"]) * (sdm[m, :3] ** 2).sum(axis=1) + s["rho"] * sdm[m, :3].sum(axis=1) ** 2)
            gap = (F[m, :3] - P[m, :3]).sum(axis=1)
            rows.append({"type": KIND_NAME[k], "age": band, "n": int(m.sum()), "median projected (3 seasons)": float(np.median(proj)), "median spread": float(np.median(sd3)),
                         "median risk index": float(np.median(sd3 / (sd3 + proj))), "median face-value gap": float(np.median(gap)),
                         "gap, 10th-90th percentile": f"{np.percentile(gap, 10):+.1f} to {np.percentile(gap, 90):+.1f}"})
    risk_tab = pd.DataFrame(rows)
    add(md_table(risk_tab))
    add("")
    add(f"For the rest of a season in a deadline deal, use `sqrt(1-f)` x the one-season spread at his full-season level; against the split-stint data that formula is "
        f"{ins_bias['H']['ros_sd_ratio']:.2f} / {ins_bias['SP']['ros_sd_ratio']:.2f} / {ins_bias['RP']['ros_sd_ratio']:.2f} of the measured spread's size (measured / formula; hitters / starters / relievers).")
    add("")

    # ------------------------------------------------------------------ 6. reference implementation
    add("## 6. Reference implementation")
    add("")
    add("```python")
    add("project(history, age, kind, horizon_years, in_season=None) -> list of projected WAR by season")
    add("#   history   [(war, playing_time[, season_games]), ...]  last three completed seasons, most recent first")
    add("#             playing time = PA for hitters, innings for pitchers; a season he did not play is (0, 0) or left off")
    add("#   age       baseball age (30 June) in the season the decision is about;  kind  'H' | 'SP' | 'RP'")
    add("#   in_season {'war': WAR to date, 'pt': PA or IP to date, 'frac': share of the season played}")
    add("#   returns   offseason: [season t, t+1, ...];  in season: [rest of this season, t+1, ...]")
    add("face_value(...)   same arguments: the record taken at face value (no ballast)")
    add("spread(kind, projected, h=1), spread_total(kind, [projected by season])   SD of actual minus projected")
    add("risk(...)         {'projected', 'sd', 'face_gap', 'risk_war', 'risk_index'}")
    add("CONSTANTS         every fitted constant in one dict;  check_examples()  runs the examples below and the invariants")
    add("```")
    add("")
    ex_rows = []
    for (desc, hist, age, kind, n, ins_arg, _), (_, out) in zip(EXAMPLES, check_examples(expected={})):
        ex_rows.append({"example": desc, "call": f"project({hist}, {age}, '{kind}', {n}" + (f", {ins_arg})" if ins_arg else ")"), "result": str(out)})
    add(md_table(pd.DataFrame(ex_rows)))
    add("")
    add("These are computed with the `CONSTANTS` written in the file. Invariants asserted by `check_examples()`: results are never negative; more WAR in the record raises every season; "
        "an older man with the same record is lower in every season; f = 0 with nothing played equals the offseason answer; f = 1 leaves nothing this season and equals the offseason answer with this season moved into the record; "
        "face value is above the projection for a good record and below it for a poor one; a short season's playing time is scaled up; the spread grows with the projection and the number of seasons.")
    add("")

    # ------------------------------------------------------------------ 7. calibration
    add("## 7. Calibration: mean projected against mean actual")
    add("")
    add("Out-of-sample projections, WAR per 162 games, seasons 1, 3 and 5 ahead. Deciles are of next season's projection (ties at zero merge the lowest groups).")
    cal_summary = {}
    for k in KINDS:
        A, P = AA[k], res[k]["P_cv"]
        fitrows = A["t"] <= LAST_FIT_TARGET
        ca = calibration(P[fitrows], _sub(A, fitrows), age_band(A["age"][fitrows]).astype(str))
        ca["group"] = pd.Categorical(ca.group, AGE_LABELS)
        ca = ca.sort_values("group")
        ca["group"] = ca.group.astype(str)
        dec = pd.qcut(P[fitrows, 0], 10, labels=False, duplicates="drop")
        cd = calibration(P[fitrows], _sub(A, fitrows), dec)
        cd["group"] = [f"decile {int(float(x)) + 1 + (10 - len(cd))}" if len(cd) == 10 else f"group {i + 1} of {len(cd)}" for i, x in enumerate(cd.group)]
        cal_summary[k] = {"age_max_gap_h1": float((ca["proj h1"] - ca["actual h1"]).abs().max()), "age_max_gap_h3": float((ca["proj h3"] - ca["actual h3"]).abs().max()),
                          "age_max_gap_h5": float((ca["proj h5"] - ca["actual h5"]).abs().max()),
                          "top_h1": (float(cd["proj h1"].iloc[-1]), float(cd["actual h1"].iloc[-1])), "top_h3": (float(cd["proj h3"].iloc[-1]), float(cd["actual h3"].iloc[-1])),
                          "top_h5": (float(cd["proj h5"].iloc[-1]), float(cd["actual h5"].iloc[-1])),
                          "dec_max_gap_h1": float((cd["proj h1"] - cd["actual h1"]).abs().max()), "dec_max_gap_h3": float((cd["proj h3"] - cd["actual h3"]).abs().max()),
                          "dec_max_gap_h5": float((cd["proj h5"] - cd["actual h5"]).abs().max())}
        add("")
        add(f"**{KIND_NAME[k].capitalize()}, by age in season t**")
        add("")
        add(md_table(ca.rename(columns={"group": "age"})))
        add("")
        add(f"**{KIND_NAME[k].capitalize()}, by size of next season's projection**")
        add("")
        add(md_table(cd))
    add("")
    add("**Where it is off, by recent playing time and age** (actual minus projected, hitters; the pattern is the same but smaller for pitchers):")
    add("")
    A, P = AA["H"], res["H"]["P_cv"]
    ps1, ps2 = A["P"][:, 0] * A["SC"][:, 0], A["P"][:, 1] * A["SC"][:, 1]
    st = np.where(ps1 == 0, "did not play last season", np.where(ps1 < 0.15, "under 0.15 of a season", np.where(ps1 < 0.5, "0.15-0.5", "0.5 or more")))
    ab = pd.cut(A["age"], [0, 23, 25, 27, 30, 33, 50], labels=["23 or under", "24-25", "26-27", "28-30", "31-33", "34 and up"]).astype(str)
    rows = []
    for s_ in ["did not play last season", "under 0.15 of a season", "0.15-0.5", "0.5 or more"]:
        for h in (1, 3, 5):
            r = {"played last season": s_, "season ahead": h}
            for a_ in ["23 or under", "24-25", "26-27", "28-30", "31-33", "34 and up"]:
                w = A["WT"][:, h - 1] * ((st == s_) & (ab == a_))
                r[a_] = _wmean(np.nan_to_num(A["Y"][:, h - 1]) - P[:, h - 1], w)
            rows.append(r)
    off_tab = pd.DataFrame(rows)
    add(md_table(off_tab))
    add("")
    w_miss = {}
    for k in ("H", "SP"):
        A, P = AA[k], res[k]["P_cv"]
        ps1, ps2 = A["P"][:, 0] * A["SC"][:, 0], A["P"][:, 1] * A["SC"][:, 1]
        m = (ps1 == 0) & (ps2 >= 0.6) & (A["W"][:, 1] * A["SC"][:, 1] >= 2.5) & (A["WT"][:, 0] > 0)
        w_miss[k] = (int(m.sum()), float(P[m, 0].mean()), float(A["Y"][m, 0].mean()), float(np.nanmean(d[d.kind == k].in0.values[m])))

    # ------------------------------------------------------------------ what was tried, caveats
    add("## 8. What was tried, and where the projection is weak")
    add("")
    add("Forms compared on the same rows (all fitted jointly on eight horizons; RMSE differences between them are under 1%):")
    add("")
    add("- *The current pipeline form* (rate x playing time with playing time only ever shrinking; 14 constants). Same RMSE; its one playing-time line has to serve every horizon, "
        "so next season comes out compressed: the top tenth is projected low and players who did not play last season high (column in 2a, and the decile tables it produces are worse at season 1).")
    add("- *Aging on the rate, decay on playing time, with playing time drifting toward a long-run share* (14 constants): no better.")
    add("- *The form adopted* with one keep-rate for all ages, with a young-player multiplier, with growth proportional to playing time, with a free ballast mean: each within 0.3% of RMSE; dropped for simplicity or because the ballast stopped meaning anything.")
    add("- *Floor at zero inside the chain*: kept. It is what lets old marginal players fall away faster than old stars without another constant.")
    add("")
    add("Known weak spots (all visible in the tables above):")
    add("")
    y_reg = off_tab[(off_tab["played last season"] == "0.5 or more")]
    add(f"- **Young regulars are projected low, old regulars high, in the first season.** Hitters 23 or under who played half a season or more: "
        f"{y_reg[y_reg['season ahead'] == 1]['23 or under'].iloc[0]:+.2f} WAR (actual minus projected) in season 1, {y_reg[y_reg['season ahead'] == 3]['23 or under'].iloc[0]:+.2f} in season 3; "
        f"34 and up: {y_reg[y_reg['season ahead'] == 1]['34 and up'].iloc[0]:+.2f} in season 1. The age bands as a whole are within the gaps listed in section 7.")
    add(f"- **A man who missed all of last season after a good one** is projected at about half of what such players produced: hitters {w_miss['H'][1]:.2f} projected against {w_miss['H'][2]:.2f} actual "
        f"(n = {w_miss['H'][0]}; only {w_miss['H'][3]:.0%} played at all), starters {w_miss['SP'][1]:.2f} against {w_miss['SP'][2]:.2f} (n = {w_miss['SP'][0]}; {w_miss['SP'][3]:.0%} played). "
        "A club that trades for or signs such a man knows he is coming back; the projection does not. These moves are rare and easy to flag.")
    add("- **Relievers are close to unpredictable** (correlation under 0.4 one season ahead); the projection is mostly the league rate times expected innings.")
    add("- **Players who are moved are not a random sample** (2d and section 4).")
    add("- No minor-league record, no position, no injury report, no split of WAR into bat and glove: two players with the same three WAR lines, playing time and age get the same projection.")
    add("")

    # ------------------------------------------------------------------ constants
    add("## Constants")
    add("")
    add("```json")
    add(json.dumps(consts, indent=1))
    add("```")
    add("")
    drift = []
    for k in KINDS:
        for n in PARAMS + ["mu"]:
            if abs(consts[k][n] - CONSTANTS[k][n]) > 0.0051:
                drift.append(f"{k}.{n}: file {CONSTANTS[k][n]} vs refit {consts[k][n]}")
        for n in ("s0", "s1", "sh", "rho"):
            if abs(consts["spread"][k][n] - CONSTANTS["spread"][k][n]) > 0.0051:
                drift.append(f"spread.{k}.{n}: file {CONSTANTS['spread'][k][n]} vs refit {consts['spread'][k][n]}")
    add("`CONSTANTS` in `research/projection.py` " + ("matches this refit to rounding." if not drift else "DIFFERS from this refit: " + "; ".join(drift)))
    add("")
    (HERE / "projection.md").write_text("\n".join(L) + "\n")
    print(json.dumps(consts))
    print("EXPECTED =", {desc: out for desc, out in check_examples(expected={})})
    print("drift:", drift or "none")
    print(f"wrote {HERE / 'projection.md'} in {time.time() - t0:.0f}s")
    return {"consts": consts, "res": res, "spread_fit": spread_fit, "kap": kap, "ins_tab": ins_tab, "ins_cal": ins_cal, "cal_summary": cal_summary,
            "moved_tab": moved_tab, "short_tab": short_tab, "tot_tab": tot_tab, "bust_tab": bust_tab, "risk_tab": risk_tab, "gap_tab": gap_tab, "sd_tab": sd_tab}


if __name__ == "__main__":
    main()
