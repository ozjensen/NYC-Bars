"""Fit every constant the grading model uses, on league-wide history, and write
pipeline/constants.json.

Run:  python -m pipeline.fit

Each fit_* function is independent and returns a plain dict. Nothing here looks at
which moves the game asks about: constants come from all players and all clubs.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, minimize

from . import metric, projection, seasons, sources, standings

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
def inseason_table() -> pd.DataFrame:
    """Every club every seventh day of every normal season: its situation and whether it made it."""
    S = standings.table()
    bounds = seasons.season_bounds()
    rows = []
    for year in range(FIT_FIRST, FIT_LAST + 1):
        if year in standings.ODD_SEASONS:
            continue
        start, end, _ = bounds[year]
        d = start + pd.Timedelta(days=21)
        while d <= end:
            for team in S.clubs[year]:
                if (year, team) not in S.div:
                    continue
                s = S.situation(team, d)
                rows.append((year, team, s.w, s.l, s.games_left, s.margin, s.n_wc, S.made[(year, team)]))
            d += pd.Timedelta(days=7)
    df = pd.DataFrame(rows, columns=["year", "team", "w", "l", "gl", "margin", "n_wc", "made"])
    df["pct"] = df.w / (df.w + df.l).clip(lower=1)
    return df


def inseason_logit(params, margin, gl, pct, n_wc):
    a, b, c, d1, d2 = params
    return a + b * margin / np.sqrt(gl + 1.0) + c * (pct - 0.5) * np.sqrt(gl) + d1 * (n_wc > 0) + d2 * (n_wc > 1)


def fit_inseason_odds(df: pd.DataFrame | None = None) -> dict:
    df = inseason_table() if df is None else df

    def fit(d):
        y = d.made.values.astype(float)

        def nll(p):
            lg = inseason_logit(p, d.margin.values, d.gl.values, d.pct.values, d.n_wc.values)
            return np.sum(np.logaddexp(0, lg) - y * lg)

        return minimize(nll, np.array([-1.0, 2.5, 0.3, 0.4, 0.1]), method="BFGS").x

    params = fit(df)
    odd = fit(df[df.year % 2 == 1])
    test = df[df.year % 2 == 0]
    p = 1 / (1 + np.exp(-inseason_logit(odd, test.margin.values, test.gl.values, test.pct.values, test.n_wc.values)))
    bins = pd.cut(p, [0, .05, .15, .30, .50, .70, .85, .95, 1.0])
    calib = pd.DataFrame({"p": p, "y": test.made.values.astype(float)}).groupby(bins, observed=True).agg(
        n=("y", "size"), predicted=("p", "mean"), actual=("y", "mean"))
    return {"odds_in": {k: round(float(v), 4) for k, v in zip("abcde", params)},
            "_odds_in_report": {"brier_out_of_sample": round(float(np.mean((p - test.made.values) ** 2)), 4),
                                "calibration": [{"n": int(r.n), "predicted": round(float(r.predicted), 3),
                                                 "actual": round(float(r.actual), 3)} for r in calib.itertuples()]}}


def offseason_table() -> pd.DataFrame:
    t = sources.teams()
    t = t[t.year >= 1966].copy()
    t["wd"] = (t.w / (t.w + t.l) - 0.5) * 162
    fr = {(r.year, r.franch): r for r in t.itertuples(index=False)}
    rows = []
    for r in t.itertuples(index=False):
        if not (FIT_FIRST <= r.year <= 2021) or r.year in standings.ODD_SEASONS:
            continue
        p1, p2 = fr.get((r.year - 1, r.franch)), fr.get((r.year - 2, r.franch))
        if p1 is None:
            continue
        rows.append(dict(year=r.year, franch=r.franch, wd=r.wd, made=int(r.div_win or r.wc_win),
                         w1=p1.wd, w2=p2.wd if p2 is not None else 0.0))
    return pd.DataFrame(rows)


def fit_offseason_odds() -> dict:
    d = offseason_table()
    X = np.column_stack([d.w1, d.w2])
    beta = np.linalg.lstsq(X, d.wd, rcond=None)[0]
    d["E"] = X @ beta
    base = d.groupby("year").made.mean()
    d["off"] = np.log(base / (1 - base)).reindex(d.year).values

    def nll(p):
        lg = d.off + p[0] + p[1] * d.E
        return np.sum(np.logaddexp(0, lg) - d.made * lg)

    a, b = minimize(nll, [0.0, 0.1]).x
    p = 1 / (1 + np.exp(-(d.off + a + b * d.E)))
    lev = b * p * (1 - p)   # reported below for reference
    # how fast a club's edge fades: slope of win differential k seasons later on today's
    t = sources.teams()
    t = t[t.year >= 1966].copy()
    t["wd"] = (t.w / (t.w + t.l) - 0.5) * 162
    fr = {(r.year, r.franch): r.wd for r in t.itertuples(index=False)}
    slopes = []
    for k in (1, 2, 3, 4, 5):
        pairs = np.array([(wd, fr[(y + k, f)]) for (y, f), wd in fr.items() if (y + k, f) in fr])
        slopes.append(float(np.polyfit(pairs[:, 0], pairs[:, 1], 1)[0]))
    fade = float(np.mean([slopes[i + 1] / slopes[i] for i in range(4)]))
    bins = pd.cut(p, [0, .08, .16, .26, .40, .55, 1.0])
    calib = pd.DataFrame({"p": p, "y": d.made.astype(float)}).groupby(bins, observed=True).agg(
        n=("y", "size"), predicted=("p", "mean"), actual=("y", "mean"))
    base_by_year = {int(y): round(float(v), 4) for y, v in base.items()}
    # the deep-run term: among clubs that reached the postseason, how much does each extra
    # regular-season win (relative to that year's field) raise the odds of a pennant?
    tt = sources.teams()
    tt = tt[(tt.year >= FIT_FIRST) & (tt.year <= 2021) & ~tt.year.isin(list(standings.ODD_SEASONS))].copy()
    tt["wd"] = (tt.w / (tt.w + tt.l) - 0.5) * 162
    po = tt[tt.div_win | tt.wc_win].copy()
    pbase = po.groupby("year").lg_win.mean()
    poff = np.log(pbase / (1 - pbase)).reindex(po.year).values
    px = po.wd.values - po.groupby("year").wd.transform("mean").values
    py = po.lg_win.astype(float).values

    def pnll(q):
        lg = poff + q[0] + q[1] * px
        return np.sum(np.logaddexp(0, lg) - py * lg)

    pslope = float(minimize(pnll, [0.0, 0.05]).x[1])
    kappa = 0.5 * pslope * (1 - float(py.mean()))
    return {"odds_off": {"beta1": round(float(beta[0]), 4), "beta2": round(float(beta[1]), 4),
                         "a": round(float(a), 4), "b": round(float(b), 4), "fade": round(fade, 3),
                         "resid_sd_wins": round(float(np.std(d.wd - d.E)), 2),
                         "pennant_logit_per_win": round(pslope, 4), "kappa": round(kappa, 4)},
            "playoff_share_by_year": base_by_year,
            "_odds_off_report": {"persistence_slopes_1_to_5_years": [round(s, 3) for s in slopes],
                                 "mean_leverage_by_era": {
                                     "1969-93": round(float(lev[d.year <= 1993].mean()), 4),
                                     "1995-2011": round(float(lev[(d.year > 1994) & (d.year <= 2011)].mean()), 4),
                                     "2012-21": round(float(lev[d.year >= 2012].mean()), 4)},
                                 "calibration": [{"n": int(r.n), "predicted": round(float(r.predicted), 3),
                                                  "actual": round(float(r.actual), 3)} for r in calib.itertuples()]}}


# ============================================================ driver
def load() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {}


def save(update: dict) -> dict:
    consts = load()
    consts.update(update)
    OUT.write_text(json.dumps(consts, indent=1, sort_keys=True) + "\n")
    return load()      # re-read so callers always see exactly what is on disk (string keys)


def main() -> None:
    print("projection ...")
    save(fit_projection())
    print("in-season playoff odds ...")
    save(fit_inseason_odds())
    print("offseason playoff odds ...")
    save(fit_offseason_odds())
    from . import fit_market   # the pieces that need projections and odds to exist first
    fit_market.main()
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
