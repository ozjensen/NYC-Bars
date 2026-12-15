"""Fit every constant the grading model uses, on league-wide history, and write
pipeline/constants.json.

Run:  python -m pipeline.fit          everything (several minutes)
      python -m pipeline.fit odds     the playoff-odds constants only (about ten seconds)

Each fit_* function is independent and returns a plain dict. Nothing here looks at
which moves the game asks about: constants come from all players and all clubs.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from . import metric, odds, projection, sources, standings

OUT = Path(__file__).resolve().parent / "constants.json"
FIT_FIRST, FIT_LAST = 1969, 2020      # decision seasons used for fitting
DATA_LAST = 2025                      # last complete season in every source


# ============================================================ projection
def projection_table(horizons: int = 8) -> pd.DataFrame:
    """One row per (player, season t): what was known before t, and what happened in t, t+1, ..."""
    ps = metric.player_seasons()
    ps = ps[(ps.year >= 1955) & (ps.year <= DATA_LAST)].copy()
    ps["sc"] = [projection.season_scale(int(y)) for y in ps.year]
    ps["w"] = ps.war * ps.sc
    by = {(r.pid, r.year): r for r in ps.itertuples(index=False)}
    people = sources.people().set_index("pid")
    span = ps.groupby("pid").year.agg(["min", "max"])
    rows = []
    for pid, (y0, y1) in span.iterrows():
        if pid not in people.index or pd.isna(people.at[pid, "birth_year"]):
            continue
        by_year, by_month = people.at[pid, "birth_year"], people.at[pid, "birth_month"]
        for t in range(max(int(y0) + 1, FIT_FIRST), min(int(y1) + 4, FIT_LAST) + 1):
            hist = [by.get((pid, t - k)) for k in (1, 2, 3)]
            if all(h is None for h in hist):
                continue
            recent = [h for h in hist[:2] if h is not None] or [h for h in hist if h is not None]
            ipo, pa = sum(h.ipouts for h in recent), sum(h.pa for h in recent)
            if ipo > pa * 0.75 and ipo > 0:
                kind = "SP" if sum(h.gs_p for h in recent) / max(sum(h.g for h in recent), 1) >= 0.5 else "RP"
            else:
                kind = "H"
            full = projection.FULL[kind]
            pt = [((h.pa if kind == "H" else h.ipouts) * h.sc / full) if h is not None else 0.0 for h in hist]
            age = t - by_year - (1 if by_month > 6 else 0)
            row = [pid, t, kind, age] + [(h.w if h is not None else 0.0) for h in hist] + pt
            for k in range(horizons):
                y = t + k
                if y > DATA_LAST:
                    row.append(np.nan)
                else:
                    f = by.get((pid, y))
                    row.append(f.w if f is not None else 0.0)   # absent = zero, never dropped
            rows.append(row)
    cols = ["pid", "t", "kind", "age", "w1", "w2", "w3", "p1", "p2", "p3"] + [f"y{k}" for k in range(horizons)]
    return pd.DataFrame(rows, columns=cols)


_X0 = np.array([0.7, 0.5, 1.0, 1.0, 0.1, 0.5, 0.1, 0.05, 28.0, 0.2, 0.03, 0.9, 0.03, 31.0])
_LB = [0, 0, 0.05, -2, -0.5, 0, 0, -0.2, 22, 0, 0, 0.5, 0, 26]
_UB = [1.5, 1.5, 6, 6, 0.8, 1.2, 0.8, 0.5, 32, 1, 1, 1.0, 0.2, 36]


def _fit_kind(d: pd.DataFrame, horizons: int) -> np.ndarray:
    y = d[[f"y{k}" for k in range(horizons)]].values
    w = d[["w1", "w2", "w3"]].values
    p = d[["p1", "p2", "p3"]].values
    age = d.age.values.astype(float)

    def resid(params):
        e = projection.curve(w, p, age, params, n=horizons) - y
        e[np.isnan(y)] = 0.0
        return e.ravel()

    return least_squares(resid, _X0, bounds=(_LB, _UB), max_nfev=400).x


def fit_projection(table: pd.DataFrame | None = None, horizons: int = 8) -> dict:
    table = projection_table(horizons) if table is None else table
    out, report = {}, {}
    for kind in ("H", "SP", "RP"):
        d = table[table.kind == kind]
        params = _fit_kind(d, horizons)
        out[kind] = {k: round(float(v), 4) for k, v in zip(projection.PARAM_NAMES, params)}
        # honest accuracy: fit on odd seasons, score on even seasons
        odd = _fit_kind(d[d.t % 2 == 1], horizons)
        test = d[d.t % 2 == 0]
        pred = projection.curve(test[["w1", "w2", "w3"]].values, test[["p1", "p2", "p3"]].values,
                                test.age.values.astype(float), odd, n=horizons)
        rep = {}
        for h in (0, 2, 4):
            actual = test[f"y{h}"].values
            ok = ~np.isnan(actual)
            carry = test.w1.values[ok]
            rep[f"h{h + 1}"] = {
                "n": int(ok.sum()),
                "rmse_model": round(float(np.sqrt(np.mean((pred[ok, h] - actual[ok]) ** 2))), 3),
                "rmse_last_year_carried": round(float(np.sqrt(np.mean((carry - actual[ok]) ** 2))), 3),
                "corr_model": round(float(np.corrcoef(pred[ok, h], actual[ok])[0, 1]), 3),
                "corr_last_year_carried": round(float(np.corrcoef(carry, actual[ok])[0, 1]), 3),
                "mean_projected": round(float(pred[ok, h].mean()), 3),
                "mean_actual": round(float(actual[ok].mean()), 3),
            }
        # spread of outcomes around the projection (one season ahead), for the risk note
        allp = projection.curve(d[["w1", "w2", "w3"]].values, d[["p1", "p2", "p3"]].values,
                                d.age.values.astype(float), params, n=horizons)
        sd = {}
        for h in (0, 2, 4):
            actual = d[f"y{h}"].values
            ok = ~np.isnan(actual)
            sd[f"h{h + 1}"] = round(float(np.std(actual[ok] - allp[ok, h])), 3)
        out[kind]["sd"] = sd
        report[kind] = rep
    return {"projection": out, "_projection_report": report}


# ============================================================ playoff odds
# The formula itself lives in odds.py; this section fits its constants. It is the fit from
# research/standings.md brought into the pipeline, step for step, so that it gives the same
# numbers. Everything is league-wide: every club on every morning of every normal season.
#
# ODDS_GAMMA is the one constant that is chosen rather than fitted. It says how fast the
# spread of what can still happen grows with games left. A plain square root (0.50) makes
# the slope b drift across the season; at 0.60 one slope fits April and September alike
# (the report written below shows b refitted inside five bands of games left for each
# candidate, and the out-of-sample score, which is flat across 0.55-0.65).
ODDS_GAMMA = 0.60
ODDS_GAMMA_GRID = (0.50, 0.55, 0.60, 0.65, 0.70)
ODDS_SKIP = standings.ODD_SEASONS           # seasons whose standings did not mean what they usually mean
ODDS_NO_OUTCOME = {1994}                    # no postseason was played: nothing to fit on
ODDS_ROUNDING = {"k0": 0, "beta1": 3, "beta2": 3, "exp1": 1, "k": 0, "sd_E": 1, "a": 2, "b": 2, "phi": 2}
RETIRED_KEYS = ("odds_in", "_odds_in_report", "odds_off", "_odds_off_report", "playoff_share_by_year")


def _sig(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -40, 40)))


def _irls(X, y, off=None, w=None, iters=60):
    """Logistic regression by Newton steps. `off` is a fixed offset, `w` case weights."""
    X = np.asarray(X, float)
    off = np.zeros(len(y)) if off is None else off
    w = np.ones(len(y)) if w is None else w
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = _sig(off + X @ b)
        h = w * p * (1 - p) + 1e-12
        step = np.linalg.solve(X.T @ (X * h[:, None]) + 1e-9 * np.eye(len(b)), X.T @ (w * (y - p)))
        b = b + step
        if np.abs(step).max() < 1e-9:
            break
    return b


def _log_loss(p, y) -> float:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def _brier(p, y) -> float:
    return float(np.mean((p - y) ** 2))


@functools.lru_cache(maxsize=None)
def club_seasons() -> pd.DataFrame:
    """One row per club-season, 1966 on: final record, win differential per 162 games (wd),
    whether it reached the postseason (made; THE OUTCOME, used for fitting only), the
    format's share of places, and the same franchise's two previous seasons (wd1/dec1,
    wd2/dec2; nan for a new club)."""
    t = sources.teams()
    t = t[t.year >= 1964].copy()
    t["dec"] = t.w + t.l
    t["wd"] = (t.w / t.dec - 0.5) * 162.0
    t["made"] = np.where(t["div"] != "", t.div_win | t.wc_win, t.lg_win).astype(float)
    by = {(r.year, r.franch): r for r in t.itertuples(index=False)}
    for k in (1, 2):
        prev = [by.get((y - k, f)) for y, f in zip(t.year, t.franch)]
        t[f"wd{k}"] = [p.wd if p is not None else np.nan for p in prev]
        t[f"dec{k}"] = [p.dec if p is not None else np.nan for p in prev]
    f = standings.formats()
    flagged = t.groupby("year").made.mean()
    t["share"] = [f[y].share if y in f else flagged.get(y, np.nan) for y in t.year]
    t.loc[t.year.isin(list(ODDS_NO_OUTCOME)), "made"] = np.nan
    return t[t.year >= 1966].reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def odds_frame() -> pd.DataFrame:
    """Every club on every in-season morning (standings.daily_frame) with what was known
    before the season (wd1, dec1, wd2, dec2) and whether the club made it (y)."""
    d = standings.daily_frame()
    cs = club_seasons()[["year", "team", "wd1", "dec1", "wd2", "dec2", "made"]]
    d = d.merge(cs, on=["year", "team"], how="left")
    d["n"] = d.w + d.l
    d["cur"] = np.where(d.n > 0, d.w / d.n.clip(lower=1) - 0.5, 0.0)
    d["ls"] = np.log(d.share.values / (1.0 - d.share.values))
    d["frac"] = np.sqrt(d.gl / d.sched.clip(lower=1))
    d["y"] = d.made.astype(float)
    return d


def _odds_fit_rows(d: pd.DataFrame) -> pd.DataFrame:
    """Normal seasons 1969-2020, every morning but the one after the last game."""
    return d[(d.year >= FIT_FIRST) & (d.year <= FIT_LAST) & ~d.year.isin(list(ODDS_SKIP)) & ~d.final]


def fit_odds_priors() -> tuple:
    """How a club's record carries from season to season and within a season (least squares):
      k0            games of .500 ball a record is regressed by when nothing else is known
                    (used only to shrink short seasons)
      beta1, beta2  next season's win differential on the last two seasons'
      exp1          the average first season of an expansion club
      k             games the pre-season expectation counts for against this season's record
      sd_E          spread of the pre-season expectation across clubs
    Returns (constants, report)."""
    from scipy.optimize import minimize_scalar
    d = odds_frame()
    fin = d[d.final][["year", "team", "w", "l"]].rename(columns={"w": "wf", "l": "lf"})
    z = _odds_fit_rows(d).merge(fin, on=["year", "team"])
    z["rn"] = z.wf + z.lf - z.n                       # decisions still to come
    z = z[z.rn > 0].copy()
    z["ros"] = (z.wf - z.w) / z.rn - 0.5              # rest-of-season winning percentage, minus .500
    k0 = minimize_scalar(lambda k: float((z.rn * (z.ros - z.n / (z.n + k) * z.cur) ** 2).sum()),
                         bounds=(20, 200), method="bounded").x
    cs = club_seasons()
    tgt = cs[(cs.year >= FIT_FIRST) & (cs.year <= FIT_LAST) & ~cs.year.isin(list(ODDS_SKIP))]
    new, old = tgt[tgt.wd1.isna()], tgt[tgt.wd1.notna()]
    a1 = old.wd1.values * odds.short_season_factor(old.dec1.values, k0)
    a2 = np.where(old.wd2.isna(), a1, old.wd2.values * odds.short_season_factor(old.dec2.fillna(162).values, k0))
    X = np.column_stack([a1, a2])
    beta = np.linalg.lstsq(X, old.wd.values, rcond=None)[0]
    resid = old.wd.values - X @ beta
    c = dict(k0=float(k0), beta1=float(beta[0]), beta2=float(beta[1]), exp1=float(new.wd.mean()))
    E = odds.expected_edge(z.wd1, z.dec1, z.wd2, z.dec2, c)

    def sse(k):
        T = (z.n * z.cur + k * E / 162.0) / (z.n + k)
        return float((z.rn * (z.ros - T) ** 2).sum())

    c["k"] = float(minimize_scalar(sse, bounds=(20, 400), method="bounded").x)
    tot = float((z.rn * (z.ros - np.average(z.ros, weights=z.rn)) ** 2).sum())
    cs_all = cs[(cs.year >= FIT_FIRST) & (cs.year <= FIT_LAST)]
    c["sd_E"] = float(np.std(odds.expected_edge(cs_all.wd1, cs_all.dec1, cs_all.wd2, cs_all.dec2, c)))
    report = {"club_seasons_next_season_fit": int(len(old)),
              "r2_next_season": round(float(1 - resid.var() / old.wd.values.var()), 3),
              "resid_sd_wins_next_season": round(float(resid.std()), 2),
              "expansion_clubs": int(len(new)),
              "r2_rest_of_season": round(float(1 - sse(c["k"]) / tot), 3),
              "r2_rest_of_season_by_k": {str(v): round(1 - sse(v) / tot, 4) for v in (60, 90, 120, 150, 200)}}
    return c, report


def _odds_design(d: pd.DataFrame, c: dict, gamma: float) -> tuple:
    """The two columns of the formula (see odds.p_inseason) and its fixed offset."""
    E = odds.expected_edge(d.wd1, d.dec1, d.wd2, d.dec2, c)
    T = (d.n.values * d.cur.values + c["k"] * E / 162.0) / (d.n.values + c["k"])
    z = (d.margin.values + d.gl.values * T) / (d.gl.values + 1.0) ** gamma
    return np.column_stack([d.frac.values, z]), d.ls.values * d.frac.values


def _fit_ab(d: pd.DataFrame, c: dict, parts: tuple, w=None) -> tuple:
    """The two-step fit of a and b.
      a: from Opening-Day rows alone (every club 0-0 and level with the line), so that the
         formula is right before a game is played;
      b: from every club on every morning, with a held at that value.
    Returns (a, b, the slope per expected win that Opening-Day rows give on their own)."""
    X, off = parts
    y = d.y.values
    day0 = d.day.values == 0
    w = np.ones(len(y)) if w is None else w
    E = odds.expected_edge(d.wd1.values[day0], d.dec1.values[day0], d.wd2.values[day0], d.dec2.values[day0], c)
    a, beta = _irls(np.column_stack([np.ones(int(day0.sum())), E]), y[day0], d.ls.values[day0], w[day0])
    b = _irls(X[:, [1]], y, off + a * X[:, 0], w)[0]
    return float(a), float(b), float(beta)


def fit_odds_fade(c: dict) -> tuple:
    """phi: the share of its expected edge a club keeps from one season to the next. The
    win differential h seasons later is regressed on the expectation E held before a
    season; phi is the one number for which the slope h seasons on is phi^h (h = 1..6)."""
    from scipy.optimize import minimize_scalar
    cs = club_seasons()
    o = cs[(cs.year >= FIT_FIRST) & (cs.year <= DATA_LAST)].copy()
    o["E"] = odds.expected_edge(o.wd1, o.dec1, o.wd2, o.dec2, c)
    wd = {(r.year, r.franch): r.wd for r in cs.itertuples(index=False)}
    base = o[o.year <= FIT_LAST]
    pairs, slopes = {}, {}
    for h in range(0, 9):
        fut = np.array([wd.get((y + h, f), np.nan) for y, f in zip(base.year, base.franch)])
        ok = ~np.isnan(fut) & (base.year.values + h <= DATA_LAST)
        pairs[h] = (base.E.values[ok], fut[ok])
        slopes[str(h)] = round(float(np.polyfit(pairs[h][0], pairs[h][1], 1)[0]), 3)
    phi = minimize_scalar(lambda v: sum(float(((pairs[h][1] - v ** h * pairs[h][0]) ** 2).sum()) for h in range(1, 7)),
                          bounds=(0.3, 0.95), method="bounded").x
    return float(phi), {"slope_of_later_win_differential_on_E_by_seasons_ahead": slopes}


def fit_deep_run() -> tuple:
    """The deep-run term: among clubs that reached the postseason, how much does each extra
    regular-season win (relative to that year's field) raise the odds of a pennant?
    kappa turns that into the same units as playoff odds per win: half of
    slope x (1 - share of playoff clubs that win the pennant). The half is a design
    choice: getting further in October counts half as much as getting there."""
    tt = sources.teams()
    tt = tt[(tt.year >= FIT_FIRST) & (tt.year <= 2021) & ~tt.year.isin(list(ODDS_SKIP))].copy()
    tt["wd"] = (tt.w / (tt.w + tt.l) - 0.5) * 162
    po = tt[tt.div_win | tt.wc_win].copy()
    pbase = po.groupby("year").lg_win.mean()
    poff = np.log(pbase / (1 - pbase)).reindex(po.year).values
    px = po.wd.values - po.groupby("year").wd.transform("mean").values
    py = po.lg_win.astype(float).values
    X = np.column_stack([np.ones(len(py)), px])
    coef = _irls(X, py, poff)
    p = _sig(poff + X @ coef)
    se = float(np.sqrt(np.linalg.inv(X.T @ (X * (p * (1 - p))[:, None]))[1, 1]))
    pslope = float(coef[1])
    kappa = 0.5 * pslope * (1 - float(py.mean()))
    return ({"pennant_logit_per_win": round(pslope, 4), "kappa": round(kappa, 4)},
            {"playoff_clubs": int(len(po)), "pennant_logit_per_win_se": round(se, 4),
             "share_of_playoff_clubs_winning_pennant": round(float(py.mean()), 3)})


def fit_odds() -> dict:
    """Fit every constant of the playoff-odds formula. Returns {"odds": ..., "_odds_report": ...}.

    Order: the priors (how records carry over), then a and b with the priors as fitted,
    then the fade. The constants are then rounded to what their standard errors support
    (b is only known to about +/-0.16; see the study) and the rounded values are the ones
    the pipeline uses. The report keeps the unrounded values and how the formula scores
    on seasons it was not fitted on."""
    priors, prior_report = fit_odds_priors()
    c = dict(priors, gamma=ODDS_GAMMA)
    d = _odds_fit_rows(odds_frame())
    y = d.y.values
    parts = _odds_design(d, c, ODDS_GAMMA)
    X, off = parts
    a, b, beta_free = _fit_ab(d, c, parts)
    c.update(a=a, b=b)
    phi, fade_report = fit_odds_fade(c)
    c["phi"] = phi
    deep, deep_report = fit_deep_run()

    # honest accuracy: fit on odd seasons and score on even seasons, and the reverse
    odd = d.year.values % 2 == 1
    p_oos = np.zeros(len(d))
    halves = {}
    for name, tr in (("odd_seasons", odd), ("even_seasons", ~odd)):
        ha, hb, _ = _fit_ab(d, c, parts, w=tr.astype(float))
        halves[name] = {"a": round(ha, 3), "b": round(hb, 3)}
        p_oos[~tr] = _sig(off[~tr] + ha * X[~tr, 0] + hb * X[~tr, 1])
    # the same test for the form the pipeline used before this one
    m, gl = d.margin.values, d.gl.values
    X_old = np.column_stack([np.ones(len(d)), m / np.sqrt(gl + 1.0), d.cur.values * np.sqrt(gl),
                             (d.n_wc > 0).values.astype(float), (d.n_wc > 1).values.astype(float)])
    p_old = np.zeros(len(d))
    for tr in (odd, ~odd):
        p_old[~tr] = _sig(X_old[~tr] @ _irls(X_old[tr], y[tr]))
    # why gamma = 0.60: for each candidate, the out-of-sample score and b refitted by stage of the season
    profile = {}
    for g in ODDS_GAMMA_GRID:
        Xg, offg = _odds_design(d, c, g)
        pg = np.zeros(len(d))
        for tr in (odd, ~odd):
            pg[~tr] = _sig(offg[~tr] + Xg[~tr] @ _irls(Xg[tr], y[tr], offg[tr]))
        stage = []
        for lo, hi in ((0, 20), (20, 50), (50, 90), (90, 130), (130, 200)):
            s = ((d.gl >= lo) & (d.gl < hi)).values
            stage.append(round(float(_irls(Xg[s], y[s], offg[s])[1]), 2))
        profile[f"{g:.2f}"] = {"log_loss_out_of_sample": round(_log_loss(pg, y), 5),
                               "b_by_games_left_0_19__20_49__50_89__90_129__130_up": stage}
    bins = pd.cut(p_oos, [0, .02, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, .95, .98, 1.0], include_lowest=True)
    calib = pd.DataFrame({"p": p_oos, "y": y}).groupby(bins, observed=True).agg(
        n=("y", "size"), predicted=("p", "mean"), actual=("y", "mean"))
    rounded = {k: round(float(c[k]), nd) for k, nd in ODDS_ROUNDING.items()}
    rounded["gamma"] = ODDS_GAMMA
    rounded.update(deep)
    report = {"club_dates": int(len(d)), "seasons": int(d.year.nunique()),
              "fitted_before_rounding": {k: round(float(c[k]), 4) for k in ODDS_ROUNDING},
              "opening_day_slope_per_expected_win": {"fitted_on_opening_day_rows": round(beta_free, 4),
                                                     "implied_by_b": round(b / 163.0 ** ODDS_GAMMA, 4)},
              "halves": halves,
              "log_loss_out_of_sample": round(_log_loss(p_oos, y), 4),
              "brier_out_of_sample": round(_brier(p_oos, y), 4),
              "log_loss_out_of_sample_previous_form": round(_log_loss(p_old, y), 4),
              "brier_out_of_sample_previous_form": round(_brier(p_old, y), 4),
              "log_loss_base_rate": round(_log_loss(d.share.values, y), 4),
              "calibration_out_of_sample": [{"n": int(r.n), "predicted": round(float(r.predicted), 3),
                                             "actual": round(float(r.actual), 3)} for r in calib.itertuples()],
              "gamma_profile": profile, "priors": prior_report, "fade": fade_report, "deep_run": deep_report}
    return {"odds": rounded, "_odds_report": report}


# ============================================================ driver
def load() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {}


def save(update: dict) -> dict:
    """Merge `update` into constants.json. Every other key is written back exactly as it was
    (the file is always written the same way, so untouched keys do not change by a byte).
    Keys of fits that no longer exist are dropped so that nothing stale lingers."""
    consts = load()
    consts.update(update)
    for key in RETIRED_KEYS:
        consts.pop(key, None)
    OUT.write_text(json.dumps(consts, indent=1, sort_keys=True) + "\n")
    return load()      # re-read so callers always see exactly what is on disk (string keys)


VERDICT_SHAPE = {"trade": {"abs": 1.0, "rel": 0.50}, "fa": {"abs": 0.75, "rel": 0.30}}
"""The SHAPE of the 'strong' bar (design choice, unchanged from the first build): an absolute bar in wins and a
share of the decision's size, in this ratio. fit_verdict_bars() scales both by one fitted number."""


V1_VERDICT = {"trade": {"abs": 1.0, "rel": 0.5}, "fa": {"abs": 0.75, "rel": 0.3}}   # the bars of the v1 grade
#                                                         (constants.json before grade v2), kept to report the mix


def fit_verdict_bars(pool: list, consts: dict) -> dict:
    """The verdict bars, refitted on the decisions of a built pool that are fit to be questions (whether or not
    their printed contract terms have passed the record checks) so that, among those trades,
    half the nets clear the 'strong' bar (Do it / Walk away) and half do not (Lean yes / Lean no): with the
    sign split by the grade itself, the four answers come out about equally common. Likewise for signings.
    The shape of the bar (VERDICT_SHAPE: absolute part to relative part) is kept; one scale is fitted, the
    median of |net| / max(abs, rel x size). Rule 5 keeps its bar (no pick grades as a no).
    Fitted on the grades only: nothing here looks at how a move turned out."""
    old = dict(consts.get("verdict", {}))
    out = {"rule5": old.get("rule5", {"abs": 0.35, "rel": 0.0})}
    prev = consts.get("_verdict_report") or {}
    mixes, rep_scale = {}, {}
    for kind, shape in VERDICT_SHAPE.items():
        # bar_ok: fit to be a question apart from the record checks (pool.CHECK_REASONS), so that checking more
        # contracts later never moves a bar, and with it somebody else's grade
        x = [d.grade for d in pool if getattr(d, "bar_ok", d.ok) and d.kind == kind and d.grade is not None]
        net = np.array([g.net for g in x])
        size = np.array([g.extra["spread"] if kind == "trade" else g.scale for g in x])
        ratio = np.abs(net) / np.maximum(shape["abs"], shape["rel"] * size)
        lam = float(np.median(ratio)) if len(ratio) else 1.0
        out[kind] = {"abs": round(shape["abs"] * lam, 3), "rel": round(shape["rel"] * lam, 3)}
        rep_scale[kind] = round(lam, 4)

        def mix(bars, net=net, size=size):
            strong = np.maximum(bars["abs"], bars["rel"] * size)
            v = np.where(net >= strong, 0, np.where(net >= 0, 1, np.where(net > -strong, 2, 3)))
            return {int(k): int((v == k).sum()) for k in range(4)}
        mixes[kind] = (x, mix)
    # "before" = the bars this refit replaced. A rerun that refits the same bars keeps the "before" of the run
    # that last changed them, so rerunning the pool does not rewrite the file (review of grade v2)
    unchanged = all(out[k] == old.get(k) for k in VERDICT_SHAPE) and prev.get("before")
    before = prev["before"] if unchanged else old
    rep = {"shape": VERDICT_SHAPE, "before": before, "v1": V1_VERDICT}
    for kind, (x, mix) in mixes.items():
        rep[kind] = {"decisions": int(len(x)), "scale": round(float(out[kind]["abs"] / VERDICT_SHAPE[kind]["abs"]), 4)
                     if not len(x) else rep_scale[kind],
                     "mix_with_bars_before": mix(before.get(kind, VERDICT_SHAPE[kind])) if len(x) else {},
                     "mix_with_v1_bars": mix(V1_VERDICT[kind]) if len(x) else {},
                     "mix_with_new_bars": mix(out[kind]) if len(x) else {}}
    return {"verdict": out, "_verdict_report": rep}


def refit_odds_only() -> dict:
    """Refit just the playoff-odds constants ("odds" and "_odds_report") and leave every
    other key in constants.json as it is. About ten seconds, against several minutes for
    the full fit. It calls the same fit_odds() that main() calls, on the same data, and
    that fit reads no other constant, so a full fit writes the same odds constants."""
    return save(fit_odds())


def main() -> None:
    print("projection ...")
    save(fit_projection())
    print("playoff odds ...")
    save(fit_odds())
    from . import fit_market   # the pieces that need projections and odds to exist first
    fit_market.main()
    print(f"wrote {OUT}")


if __name__ == "__main__":
    import sys
    # run through the package so the cached tables are shared with the modules fit imports
    from pipeline import fit as _fit
    if sys.argv[1:] == ["odds"]:          # python -m pipeline.fit odds   -> playoff-odds constants only
        print("playoff odds only ...")
        _fit.refit_odds_only()
        print(f"updated {OUT}")
    else:
        _fit.main()
