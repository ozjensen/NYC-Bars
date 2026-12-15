"""The second half of the fit: constants that need projections to exist first.

  market.price        dollars per projected WAR, by season, from that winter's free agents
  control.cost_share  what a controlled season costs, as a share of market value, by service class
  tokens              the value of "a minor leaguer" and "a player to be named" in a trade
  rule5               chance a pick sticks, what he is worth if he does, the cost of the roster spot
  verdict             where the four verdicts are cut

Run through `python -m pipeline.fit` (which calls main() here last).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import control, fit, market, metric, moves, players, projection, seasons, service, sources

DISCOUNT = 0.92   # keep equal to grade.DISCOUNT (grade.py is not imported here to keep fit independent of grading)

FULL_WINTER_DEALS = 60     # a winter with fewer clean signings than this is incomplete in the file


# ------------------------------------------------------------------ price of a win
def clean_fa_deals() -> pd.DataFrame:
    """Free-agent deals solid enough to price the market with."""
    d = market.fa_deals()
    bad = {"no_salary", "never_played", "bad_date", "in_season", "lower_bound", "midseason_grant", "late_grant",
           "club_control_risk",
           "long_unverified", "split_at_pay_reset"}
    keep = d[[not (t & bad) for t in d.tags]].copy()
    keep = keep[keep.aav >= 1.5 * keep.minimum.fillna(0)]
    return keep.reset_index(drop=True)


def fit_price(consts: dict) -> dict:
    book = players.book()
    d = clean_fa_deals()
    rows = []
    for r in d.itertuples(index=False):
        st = book.state(r.pid, r.date, None, r.team)
        if not st.debuted:
            continue
        proj = projection.project(st, r.years, consts)
        disc = [DISCOUNT ** k for k in range(r.years)]
        rows.append((r.season, sum(p * w for p, w in zip(proj, disc)), sum(r.aav * w for w in disc), r.years))
    df = pd.DataFrame(rows, columns=["season", "war", "dollars", "years"])
    lo, hi = int(df.season.min()), int(df.season.max())
    raw, cnt = {}, {}
    for y in range(lo, hi + 1):
        # a season with few clean deals borrows its neighbours (up to two seasons either side)
        for half in (0, 1, 2):
            x = df[(df.season - y).abs() <= half]
            if len(x) >= 12 and x.war.sum() > 8:
                break
        else:
            continue
        raw[y] = float(x.dollars.sum() / x.war.sum())
        cnt[y] = int((df.season == y).sum())
    seasons_ = sorted(raw)
    logp = pd.Series({y: np.log(raw[y]) for y in seasons_})
    n = pd.Series({y: max(cnt[y], 4) for y in seasons_})
    smooth = {}
    for i, s in enumerate(seasons_):
        idx = [j for j in (i - 1, i, i + 1) if 0 <= j < len(seasons_) and abs(seasons_[j] - s) <= 1]
        w = np.array([n.iloc[j] * (2.0 if j == i else 1.0) for j in idx], dtype=float)
        smooth[int(s)] = float(np.exp(np.sum(w * logp.iloc[idx].values) / w.sum()))
    by = pd.DataFrame({"n": pd.Series(cnt)})
    raw = pd.Series(raw)
    growth = float(np.exp(np.polyfit(seasons_, np.log([smooth[int(s)] for s in seasons_]), 1)[0]) - 1)
    # "today's money": the latest season with a full winter of signings behind its rate (the transaction
    # file stops part-way through the last winter, which leaves that season with a thin sample)
    full = [int(y) for y in seasons_ if cnt[y] >= FULL_WINTER_DEALS]
    return {"market": {"price": {str(k): round(v) for k, v in smooth.items()},
                       "today": max(full),
                       "growth": 0.0,       # see note in market.py: the rate is per win over the whole deal
                       "trend_growth_per_year": round(growth, 4)},
            "_market_report": {"deals_used": int(len(df)),
                               "by_season": {str(int(s)): {"n": int(by.n[s]), "raw": round(float(raw[s])),
                                                           "smoothed": round(smooth[int(s)])} for s in seasons_}}}


# ------------------------------------------------------------------ cost of controlled seasons
SHARE_ERAS = {"through_1986": (1985, 1986), "1987_1999": (1987, 1999), "2000_on": (2000, 2016)}


def fit_cost_shares(consts: dict, table: pd.DataFrame | None = None) -> dict:
    """Salary actually paid / market price of the projected wins, by whole years of service entering
    the season, in three eras (arbitration came after two years through 1986; the shares also drift).
    Seasons with full salary lists only (Lahman, 1985-2016); 1977-84 borrows the 1985-86 shares."""
    table = fit.projection_table(1) if table is None else table
    sal = sources.salaries().groupby(["pid", "year"]).salary.max()
    num = {e: [0.0] * 7 for e in SHARE_ERAS}
    den = {e: [0.0] * 7 for e in SHARE_ERAS}
    cnt = {e: [0] * 7 for e in SHARE_ERAS}
    for kind in ("H", "SP", "RP"):
        d = table[(table.kind == kind) & (table.t >= 1985) & (table.t <= 2016)]
        params = [consts["projection"][kind][k] for k in projection.PARAM_NAMES]
        proj = projection.curve(d[["w1", "w2", "w3"]].values, d[["p1", "p2", "p3"]].values,
                                d.age.values.astype(float), params, n=1)[:, 0]
        for pid, t, pr in zip(d.pid.values, d.t.values, proj):
            sv = sal.get((pid, int(t)))
            if sv is None or not sv > 0:
                continue
            era = control.share_era(int(t))
            svc = service.before_season(pid, int(t))
            cls = 6 if svc >= service.FA_YEARS - service.TOL else int(min(svc + service.TOL, 5.0))
            num[era][cls] += sv
            den[era][cls] += market.price_per_win(int(t), consts) * max(pr, 0.0)
            cnt[era][cls] += 1
    share = {e: [round(num[e][c] / den[e][c], 3) for c in range(6)] for e in SHARE_ERAS}
    fa = {e: round(num[e][6] / den[e][6], 3) for e in SHARE_ERAS}
    return {"control": {"cost_share": share, "contract_cap": 3},
            "_control_report": {"player_seasons": cnt, "veterans_share_of_price": fa}}


# ------------------------------------------------------------------ tokens
def fit_tokens(consts: dict) -> dict:
    book = players.book()
    rows = []
    for tr in moves.trades():
        if tr.flags & {"multi_team", "void", "bad_date"} or tr.date.year > 2015:
            continue
        season = seasons.locate(tr.date).season
        for a in tr.assets:
            if a.kind == "mlb":
                continue
            if a.pid is None:
                war = []
            else:
                ys = sorted(y for y in book.years_played(a.pid) if y >= season)[:6]
                war = [book.season_line(a.pid, y).war for y in ys]
            rows.append((a.kind, sum(war), a.pid is not None))
    df = pd.DataFrame(rows, columns=["kind", "war6", "reached"])
    out, rep = {}, {}
    for kind, arrives in (("minor", 3), ("ptbnl", 2)):
        x = df[df.kind == kind]
        mean = float(x.war6.mean())
        # "war": average WAR over his first six big-league seasons (zero if he never arrived).
        # grade.value_token turns it into surplus with that era's cost of controlled seasons.
        out[kind] = {"war": round(mean, 3), "arrives_in": arrives}
        rep[kind] = {"n": int(len(x)), "mean_war_next_six_seasons": round(mean, 3),
                     "share_reached_majors": round(float(x.reached.mean()), 3),
                     "share_zero_or_less": round(float((x.war6 <= 0).mean()), 3),
                     "share_five_plus": round(float((x.war6 >= 5).mean()), 3)}
    return {"tokens": out, "_tokens_report": rep}


# ------------------------------------------------------------------ an ordinary regular (grade v2: "talent" switched off)
REGULAR_PT = 0.5      # a regular: at least half a full season of playing time in the season before (design choice)


def fit_talent(consts: dict, table: pd.DataFrame | None = None) -> dict:
    """The projected RATE (WAR per full season, after the projection's own weighting and pull toward the
    mean, before aging) of an average regular of each kind: every player-season 1969-2020 in the
    projection's own table whose playing time the season before was at least REGULAR_PT full seasons,
    weighted by that playing time. grade.py puts this rate in place of a man's own when 'talent' is
    switched off, keeping his playing time, his age path and his seasons of control."""
    table = fit.projection_table() if table is None else table
    out, rep = {}, {}
    for kind in ("H", "SP", "RP"):
        d = table[(table.kind == kind) & (table.p1 >= REGULAR_PT)]
        c = consts["projection"][kind]
        num = d.w1 + c["w2"] * d.w2 + c["w3"] * d.w3 + c["R"] * c["mu"]
        den = d.p1 + c["w2"] * d.p2 + c["w3"] * d.p3 + c["R"]
        rate = num / den
        out[kind] = round(float(np.average(rate, weights=d.p1)), 4)
        rep[kind] = {"player_seasons": int(len(d)), "rate": out[kind],
                     "rate_middle_half": [round(float(rate.quantile(0.25)), 3), round(float(rate.quantile(0.75)), 3)]}
    rep["rule"] = ("average projected rate of regulars (>= %.1f full seasons the season before), weighted by that "
                   "playing time, seasons %d-%d" % (REGULAR_PT, fit.FIT_FIRST, fit.FIT_LAST))
    return {"talent": out, "_talent_report": rep}


# ------------------------------------------------------------------ Rule 5
def rule5_table(last_year: int = 2019) -> pd.DataFrame:
    """One row per Rule 5 pick with what was known on the day and what followed."""
    book = players.book()
    picks = market.rule5_picks()
    picks = picks[(picks.date.dt.year >= 1969) & (picks.date.dt.year <= last_year)]
    rows = []
    for r in picks.itertuples(index=False):
        st = book.state(r.pid, r.date, r.from_team, r.team)
        if st.age < 17 or st.age > 40:
            continue
        season = st.season
        war = [book.season_line(r.pid, season + k).war * projection.season_scale(season + k) for k in range(6)]
        x = market.rule5_features(r._asdict(), st)
        rows.append(dict(pid=r.pid, year=r.date.year, returned=bool(r.returned), y1=war[0], later=sum(war[1:]),
                         all6=sum(war), **x))
    return pd.DataFrame(rows)


def last_man_war() -> float:
    """Average WAR of the 24th and 25th most-used players on each club-season, 1969-2020."""
    st = metric.player_stints()
    st = st[(st.year >= 1969) & (st.year <= 2020) & st.team.notna()].copy()
    st["use"] = st.pa / 650.0 + st.ipouts / 600.0
    vals = []
    for _, grp in st.groupby(["year", "team"]):
        g = grp.sort_values("use", ascending=False)
        if len(g) >= 25:
            vals.extend(g.war.iloc[23:25].tolist())
    return float(np.mean(vals))


def _ols(y, X: pd.DataFrame, names: list) -> tuple:
    A = np.column_stack([np.ones(len(y))] + [X[c].values.astype(float) for c in names])
    b = np.linalg.solve(A.T @ A, A.T @ y)
    e = y - A @ b
    se = np.sqrt(np.diag((e @ e) / (len(y) - A.shape[1]) * np.linalg.inv(A.T @ A)))
    keys = ["const"] + names
    return ({k: round(float(v), 4) for k, v in zip(keys, b)},
            {k: round(float(v / s), 2) for k, v, s in zip(keys, b, se)})


def fit_rule5(consts: dict) -> dict:
    """Three small straight-line fits on every Rule 5 pick in the file:
         does he stick?            ~ first-round pedigree, big-league time, pitcher
         WAR this season if kept   ~ age, big-league time
         WAR seasons 2-6 if kept   ~ age, first-round pedigree, pitcher
    Only inputs that showed a real relationship are kept (t-values in the report)."""
    d = rule5_table()
    kept = d[~d.returned]
    stick, t_stick = _ols((~d.returned).values.astype(float), d, ["first_round", "mlb_time", "pitcher"])
    year1, t_year1 = _ols(kept.y1.values, kept, ["age", "mlb_time"])
    later, t_later = _ols(kept.later.values, kept, ["age", "first_round", "pitcher"])
    lm = last_man_war()
    fee = 50000.0
    return {"rule5": {"stick": stick, "year1": year1, "later": later, "later_floor": 0.1,
                      "roster_spot_wins": round(lm, 3), "arrives_in": 2,
                      "fee_wins": round(fee / market.price_per_win(2000, consts), 3)},
            "_rule5_report": {"picks": int(len(d)), "kept": int(len(kept)),
                              "returned_share": round(float(d.returned.mean()), 3),
                              "t_values": {"stick": t_stick, "year1": t_year1, "later": t_later},
                              "mean_war_year1_if_kept": round(float(kept.y1.mean()), 3),
                              "mean_war_years2to6_if_kept": round(float(kept.later.mean()), 3),
                              "share_of_all_picks_with_zero_or_less_over_six": round(float((d.all6 <= 0).mean()), 3),
                              "share_of_all_picks_with_5plus_over_six": round(float((d.all6 >= 5).mean()), 3),
                              "last_man_war": round(lm, 3)}}


RATING_T_MIN = 2.0     # the pick's own rating is used only if it predicts what picks delivered (|t| above this)


def rule5_rating_table(last_year: int = 2019) -> pd.DataFrame:
    """Every Rule 5 pick with NO big-league time on the day, with his rating that morning (the league-wide
    reading, prospect_value.rate(traded=False)): ratio = war6 / typical_war6, and what he delivered."""
    from . import pool as _pool, prospect_value, prospects
    book = players.book()
    rows_id = _pool.identities()
    picks = market.rule5_picks()
    picks = picks[(picks.date.dt.year >= 1969) & (picks.date.dt.year <= last_year)]
    out = []
    for r in picks.itertuples(index=False):
        st = book.state(r.pid, r.date, r.from_team, r.team)
        if st.debuted or st.age < 17 or st.age > 40:
            continue
        pick = _pool.attach_pick_identity(r._asdict(), rows_id)
        ident = pick["identity"]
        if ident is None or not ident.resolved:
            continue
        rec = prospects.record(ident, pick["name"], r.pid, r.date, r.from_team)
        pv = prospect_value.rate(rec, consts_cache(), traded=False)
        season = st.season
        war = [book.season_line(r.pid, season + k).war * projection.season_scale(season + k) for k in range(6)]
        x = market.rule5_features(pick, st)
        out.append(dict(pid=r.pid, year=r.date.year, era=rec.era, returned=bool(r.returned), y1=war[0],
                        later=sum(war[1:]), all6=sum(war), war6=pv.war6, typical=pv.typical_war6,
                        ratio=pv.war6 / pv.typical_war6 if pv.typical_war6 > 1e-9 else np.nan, **x))
    return pd.DataFrame(out)


_CONSTS: dict = {}


def consts_cache() -> dict:
    if not _CONSTS:
        _CONSTS.update(fit.load())
    return _CONSTS


def fit_rule5_rating(consts: dict) -> dict:
    """Does a pick's own minor-league rating predict what Rule 5 picks with no big-league time went on to
    deliver, beyond the existing fit (age, first-round pedigree, pitcher)? The ratio is kept inside its 5th and
    95th percentiles (the bounds). Least squares of WAR in seasons 2-6 (picks who were kept) on the existing
    inputs plus (ratio - 1); the rating moves the value only if |t| > RATING_T_MIN and the sign is positive.
    Also scored out of sample (fit on odd years, test on even, and the reverse). Returns the updated "rule5"."""
    _CONSTS.clear()
    _CONSTS.update(consts)
    d = rule5_rating_table()
    d = d[np.isfinite(d.ratio)].copy()
    lo, hi = float(d.ratio.quantile(0.05)), float(d.ratio.quantile(0.95))
    d["rx"] = d.ratio.clip(lo, hi) - 1.0
    kept = d[~d.returned]
    base_cols, cols = ["age", "first_round", "pitcher"], ["age", "first_round", "pitcher", "rx"]
    coef, t = _ols(kept.later.values, kept, cols)
    coef0, _ = _ols(kept.later.values, kept, base_cols)

    def oos(cs):
        err = []
        for par in (0, 1):
            tr, te = kept[kept.year % 2 == par], kept[kept.year % 2 != par]
            c, _ = _ols(tr.later.values, tr, cs)
            pred = c["const"] + sum(c[k] * te[k].values for k in cs)
            err.append(((te.later.values - pred) ** 2).sum())
        return float(np.sqrt(sum(err) / len(kept)))
    corr = float(np.corrcoef(kept.rx, kept.later)[0, 1]) if len(kept) > 2 else float("nan")
    used = bool(t["rx"] > RATING_T_MIN)
    r5 = dict(consts["rule5"])
    r5["rating"] = {"used": used, "coef": coef["rx"] if used else 0.0, "bounds": [round(lo, 3), round(hi, 3)]}
    rep = dict(consts.get("_rule5_report", {}))
    rep["rating"] = {"picks_without_big_league_time": int(len(d)), "kept": int(len(kept)),
                     "by_era": d.era.value_counts().to_dict(),
                     "coef_ratio": coef["rx"], "t_ratio": t["rx"], "coefs_with_ratio": coef, "coefs_without": coef0,
                     "corr_ratio_later": round(corr, 3),
                     "rmse_out_of_sample_without": round(oos(base_cols), 4), "rmse_out_of_sample_with": round(oos(cols), 4),
                     "rule": f"used only if t > {RATING_T_MIN}; ratio bounded to its 5th-95th percentiles",
                     "used": used}
    return {"rule5": r5, "_rule5_report": rep}


# ------------------------------------------------------------------ verdict cut points
def verdict_thresholds() -> dict:
    """Design choices, not fits. A verdict is 'strong' (Do it / Walk away) when the net
    surplus clears BOTH an absolute bar (in wins) and a share of the size of the decision
    (trades: root-sum-square of the piece values; signings: the wins paid for).
    Set so the four answers come up about equally often for trades and so that, in the
    backtest, each step down in verdict comes with worse real results on average.
    Rule 5: the data never supports a 'no' (see reports/backtest.md), so the cut is
    between a strong ticket and an ordinary one."""
    return {"verdict": {"trade": {"abs": 1.0, "rel": 0.50}, "fa": {"abs": 0.75, "rel": 0.30},
                        "rule5": {"abs": 0.35, "rel": 0.0}}}


def main() -> None:
    consts = fit.load()
    print("price of a win ...")
    consts = fit.save(fit_price(consts))
    print("cost of controlled seasons ...")
    consts = fit.save(fit_cost_shares(consts))
    print("tokens ...")
    consts = fit.save(fit_tokens(consts))
    print("rule 5 ...")
    consts = fit.save(fit_rule5(consts))
    print("an ordinary regular (talent switched off) ...")
    consts = fit.save(fit_talent(consts))
    print("rule 5: does the pick's own rating predict? ...")
    consts = fit.save(fit_rule5_rating(consts))
    if "_verdict_report" not in consts:
        # the bars are refitted on the built pool by python -m pipeline.pool (fit.fit_verdict_bars); these
        # design values are only the starting point before a pool exists
        fit.save(verdict_thresholds())


if __name__ == "__main__":
    main()
