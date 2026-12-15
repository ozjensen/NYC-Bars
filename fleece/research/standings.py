"""TOPIC "standings": a club's situation on any date, playoff odds, and what one more win
is worth to it.

Run from the project root:   python3 research/standings.py
Re-runnable end to end (about half a minute); it rewrites research/standings.md. Nothing here is
imported by the pipeline; the functions are prototypes to be lifted into it, and importing this
module computes nothing.

Entry points
  formats()                      postseason format of every season, worked out from the flags
  daily_table()                  every club on every in-season date, 1966-2021 (the lookup table)
  standings_on(team, date)       one club's line that morning (record through the previous day)
  talent_edge(...)               current record regressed to the pre-season expectation
  p_inseason(...), lev_inseason(...)     in-season playoff odds and their derivative per win
  p_offseason(...), lev_offseason(...)   the same before a season starts
  future_edge(...)               the club's expected edge k seasons ahead
  payroll_table()                payroll rank by club-season, with completeness flags
  fitted_constants()             every fitted constant as one dict (the CONSTANTS block below)

Rule assumptions taken from general knowledge, NOT read from the data (each is labelled where
it is used, and tested against the data where the data can see it):
  * the schedule was 162 games in 1981 and 1994 (the logs only hold the games actually played)
  * the 1981 split was decided during the strike, so clubs did not know of it before 12 June
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import sources  # noqa: E402

FIRST_YEAR, LAST_YEAR = 1969, 2020
NO_OUTCOME = {1994}                 # no postseason was played: nothing to fit on
SPLIT = {1981}                      # two half-seasons, each with its own division winners
SCHEDULE_ASSUMED = {1981: 162, 1994: 162}   # rule assumption (general knowledge), see module docstring

# ----------------------------------------------------------------------------------------
# Fitted constants.  This block is rewritten by hand from the output of main(); main() refits
# everything and fails loudly (see check_constants) if the block has drifted from the data.
# ----------------------------------------------------------------------------------------
CONSTANTS: dict = dict(
    # what a club's record says about its future (least squares, normal seasons 1969-2020)
    k0=69.0,       # games of .500 ball that a record with nothing else known is regressed by
    beta1=0.423,   # next season's win differential per win of last season's ...
    beta2=0.155,   # ... and of the season before
    exp1=-19.6,    # first-year expansion club: expected wins above .500 (10 clubs)
    k=118.0,       # games the pre-season expectation counts for against this season's record
    sd_E=6.1,      # spread of the pre-season expectation across clubs (wins)
    # playoff odds: logit P = (logit(share) + a) sqrt(gl/sched) + b (margin + gl T) / (gl+1)^gamma
    a=-0.20,       # pinned by Opening-Day rows
    b=3.54,        # all in-season rows, a held
    gamma=0.60,    # chosen on a grid (see the profile table)
    # how fast a club's edge fades from one season to the next
    phi=0.68,
)


# ----------------------------------------------------------------------------------------
# 1. Game results, one row per club per game, dated when the result was known
# ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def _log_extras() -> pd.DataFrame:
    """Two game-log fields the shared loader drops: 14 (a suspended game's completion date)
    and 15 (forfeit: V/H = the winner, T = no decision). Read straight from the raw logs."""
    frames = []
    for path in sorted((sources.RAW / "retrosheet" / "gamelogs").glob("gl*.txt")):
        g = pd.read_csv(path, header=None, usecols=[0, 1, 3, 6, 13, 14], dtype=str,
                        encoding="latin-1", keep_default_na=False)
        g.columns = ["date", "dh", "vis", "home", "completion", "forfeit"]
        frames.append(g[(g.completion != "") | (g.forfeit != "")])
    x = pd.concat(frames, ignore_index=True)
    x["date"] = pd.to_datetime(x.date, format="%Y%m%d")
    x["done"] = pd.to_datetime(x.completion.str[:8], format="%Y%m%d", errors="coerce")
    return x


@functools.lru_cache(maxsize=None)
def club_games(fix: bool = True) -> pd.DataFrame:
    """One row per club per game: year, team, date (when the result was known), w, l, t, rs, ra.

    fix=True applies the two corrections the shared loader cannot make: a forfeit goes to the
    club it was awarded to whatever the score says, and a suspended game counts from the day
    it was finished, not the day it began."""
    g = sources.games().copy()
    g["known"] = g.date
    g["vw"] = (g.vis_r > g.home_r).astype(int)
    g["hw"] = (g.home_r > g.vis_r).astype(int)
    if fix:
        x = _log_extras()
        key = pd.MultiIndex.from_frame(g[["date", "dh", "vis", "home"]])
        ext = x.set_index(["date", "dh", "vis", "home"])
        done = ext.done.reindex(key).values
        ff = ext.forfeit.reindex(key).fillna("").values
        same_year = pd.notna(done) & (pd.DatetimeIndex(done).year == g.year.values)
        g.loc[same_year, "known"] = done[same_year]
        g.loc[ff == "V", ["vw", "hw"]] = [1, 0]
        g.loc[ff == "H", ["vw", "hw"]] = [0, 1]
    tie = ((g.vw == 0) & (g.hw == 0)).astype(int)
    vis = pd.DataFrame({"year": g.year, "team": g.vis, "date": g.known, "w": g.vw, "l": g.hw, "t": tie,
                        "rs": g.vis_r, "ra": g.home_r})
    home = pd.DataFrame({"year": g.year, "team": g.home, "date": g.known, "w": g.hw, "l": g.vw, "t": tie,
                         "rs": g.home_r, "ra": g.vis_r})
    return pd.concat([vis, home], ignore_index=True).sort_values(["year", "team", "date"], kind="stable") \
        .reset_index(drop=True)


# ----------------------------------------------------------------------------------------
# 2. Postseason formats, worked out from the division-winner and wild-card flags
# ----------------------------------------------------------------------------------------
# The 2020 flags fit two rules equally well (see formats()); this picks between them.
# RULE ASSUMPTION from general knowledge, not read from the data: in 2020 the top two clubs of
# each division qualified, plus the two best remaining records in each league.
FORMAT_TIEBREAK = {2020: (2, 2)}


def _rule_violations(grp: pd.DataFrame, made: pd.Series, k_div: int, n_wc: int) -> int:
    """Flagged clubs the rule leaves strictly outside, plus unflagged clubs it puts strictly
    inside, judged on the final standings. Ties (margin 0) are never violations: they were
    settled by head-to-head records the standings do not hold."""
    bad = 0
    for _, lg in grp.groupby("lg"):
        x = (lg.w - lg.l).values[None, :].astype(float)
        dm, wm = _league_margins(x, lg["div"].values, k_div, n_wc)[:2]
        margin = np.fmax(dm, wm)[0]
        m = made.loc[lg.index].values
        bad += int((m & (margin < 0)).sum() + (~m & (margin > 0)).sum())
    return bad


@functools.lru_cache(maxsize=None)
def formats() -> pd.DataFrame:
    """One row per season 1966-2021: clubs and divisions per league, qualifiers per league as
    flagged, and the (k_div, n_wc) rule that reproduces the flagged clubs from the final
    standings: k_div automatic places per division plus n_wc wild cards per league.

    Nothing is assumed about eras: for each season every (k_div, n_wc) with
    k_div x divisions + n_wc = flagged qualifiers per league is tried against the final
    standings (`violations` = clubs on the wrong side of the rule's cut line; `rules_ok` = how
    many candidate rules have none). Where two rules both fit (2020 only) FORMAT_TIEBREAK
    decides. 1994 has no flags; it takes the rule of the next season with the same divisions
    and is marked no_outcome. 1981 has two flags per division (one per half) and is marked
    split: each half was a one-winner-per-division race."""
    t = sources.teams()
    t = t[(t.year >= 1966) & (t.year <= 2021)]
    rows = []
    for year, grp in t.groupby("year"):
        year = int(year)
        n_div = int(grp[grp["div"] != ""].groupby("lg")["div"].nunique().max()) if (grp["div"] != "").any() else 1
        made = (grp.div_win | grp.wc_win) if n_div > 1 else grp.lg_win
        q = int(made.sum() // 2)
        cands = []
        if year not in SPLIT and q > 0:
            for k_div in range(1, 4):
                n_wc = q - k_div * n_div
                if n_wc >= 0:
                    cands.append((_rule_violations(grp, made, k_div, n_wc), k_div, n_wc))
        ok = [c for c in cands if c[0] == 0]
        best = min(cands) if cands else (np.nan, np.nan, np.nan)
        if year in FORMAT_TIEBREAK and len(ok) > 1:
            best = [c for c in ok if (c[1], c[2]) == FORMAT_TIEBREAK[year]][0]
        rows.append(dict(year=year, clubs=len(grp), n_div=n_div, q_flagged=q, k_div=best[1], n_wc=best[2],
                         violations=best[0], rules_ok=len(ok), split=year in SPLIT, no_outcome=q == 0))
    f = pd.DataFrame(rows).set_index("year")
    for year in f.index[f.no_outcome]:                       # 1994: rule of the next like season
        nxt = f[(f.index > year) & (f.n_div == f.at[year, "n_div"]) & ~f.no_outcome].iloc[0]
        f.loc[year, ["k_div", "n_wc"]] = [nxt.k_div, nxt.n_wc]
    for year in f.index[f.split]:                            # 1981: each half is a one-winner race
        f.loc[year, ["k_div", "n_wc"]] = [1, 0]
    f["k_div"] = f.k_div.astype(int)
    f["n_wc"] = f.n_wc.astype(int)
    f["spots"] = f.k_div * f.n_div + f.n_wc                  # per league, under the rule
    f["share"] = 2 * f.spots / f.clubs                       # a random club's chance
    return f


# ----------------------------------------------------------------------------------------
# 3. The daily table
# ----------------------------------------------------------------------------------------
def _kth_of_others(xs: np.ndarray, k: int) -> np.ndarray:
    """xs: [dates, clubs]. For each club, the k-th best value among the OTHER clubs (1 = best).
    -inf where there are fewer than k others."""
    n = xs.shape[1]
    s = -np.sort(-xs, axis=1)
    pad = np.full((xs.shape[0], 1), -np.inf)
    s = np.hstack([s, pad, pad])
    if k > n - 1:
        return np.full(xs.shape, -np.inf)
    sk, sk1 = s[:, [k - 1]], s[:, [k]]
    return np.where(xs >= sk, sk1, sk)


def _league_margins(x: np.ndarray, div: np.ndarray, k_div: int, n_wc: int):
    """x: games over .500, [dates, clubs of one league]; div: division label per club.
    Returns per club and date (all in games):
      div_margin  games ahead of the best other club in the division (minus = games behind);
                  with k_div > 1, ahead of the k_div-th best other club
      wc_margin   games ahead of the club that would hold the last wild card if this club
                  were not in the race (nan when there is no wild card)
      rank        place in the division (1 + clubs strictly ahead)
      n_pass      clubs strictly ahead of it on its better route, beyond the places on offer
                  (0 = in position)
      first_margin  games ahead of the best other club in the division (what a standings page
                  prints as the lead, or as games behind); equals div_margin when k_div = 1"""
    nd, n = x.shape
    div_margin = np.zeros((nd, n))
    first_margin = np.zeros((nd, n))
    rank = np.zeros((nd, n), int)
    for d in np.unique(div):
        idx = np.where(div == d)[0]
        xs = x[:, idx]
        div_margin[:, idx] = (xs - _kth_of_others(xs, k_div)) / 2.0
        first_margin[:, idx] = (xs - _kth_of_others(xs, 1)) / 2.0
        rank[:, idx] = 1 + (xs[:, None, :] > xs[:, :, None]).sum(axis=2)
    wc_margin = np.full((nd, n), np.nan)
    wc_ahead = np.zeros((nd, n), int)
    if n_wc > 0:
        for i in range(n):
            pool = []
            for d in np.unique(div):
                idx = np.array([j for j in np.where(div == d)[0] if j != i])
                s = -np.sort(-x[:, idx], axis=1)
                pool.append(s[:, k_div:])          # everyone but the automatic qualifiers
            pool = -np.sort(-np.hstack(pool), axis=1)
            wc_margin[:, i] = (x[:, i] - pool[:, n_wc - 1]) / 2.0
            wc_ahead[:, i] = (pool > x[:, [i]]).sum(axis=1)
    div_pass = np.maximum(rank - k_div, 0)
    if n_wc > 0:
        wc_pass = np.maximum(wc_ahead - (n_wc - 1), 0)
        n_pass = np.where(wc_margin > div_margin, wc_pass, np.where(wc_margin < div_margin, div_pass,
                                                                   np.minimum(wc_pass, div_pass)))
    else:
        n_pass = div_pass
    return div_margin, wc_margin, rank, n_pass, first_margin


def _season_table(year: int, cg: pd.DataFrame, teams: pd.DataFrame, fmt: pd.Series) -> pd.DataFrame:
    cg = cg[cg.year == year]
    tm = teams[teams.year == year].sort_values(["lg", "div", "team"]).reset_index(drop=True)
    clubs = list(tm.team)
    ci = {c: i for i, c in enumerate(clubs)}
    first, last = cg.date.min(), cg.date.max()
    dates = pd.date_range(first, last + pd.Timedelta(days=1), freq="D")
    nd, n = len(dates), len(clubs)
    di = (cg.date.values - np.datetime64(first)).astype("timedelta64[D]").astype(int) + 1   # counts from next morning
    ti = cg.team.map(ci).values
    cum = {}
    for col in ("w", "l", "t", "rs", "ra"):
        a = np.zeros((nd, n))
        np.add.at(a, (di, ti), cg[col].values)
        cum[col] = a.cumsum(axis=0)
    W, L = cum["w"], cum["l"]
    final_dec = (W[-1] + L[-1])
    # scheduled decisions: what the club expected to play, not what it ended up playing
    if year in SCHEDULE_ASSUMED:
        sched = np.full(n, float(SCHEDULE_ASSUMED[year]))
    elif year == 1972:
        sched = final_dec.copy()          # the strike ended before Opening Day; the lost games were never to be played
    else:
        sched = np.full(n, float(pd.Series(final_dec).mode().iloc[0]))
    half = np.ones(nd, int)
    clinched = np.zeros((nd, n), bool)
    Wr, Lr = W, L                         # the record the race is decided on
    sched_r = np.tile(sched, (nd, 1))
    if year in SPLIT:
        played = np.sort(cg.date.unique())
        gap = np.diff(played).astype("timedelta64[D]").astype(int)
        j = int(gap.argmax())
        resume = pd.Timestamp(played[j + 1])            # first game of the second half
        r0 = int(np.searchsorted(dates.values, np.datetime64(resume)))   # morning of the restart: record 0-0
        half = np.where(np.arange(nd) >= r0, 2, 1)
        Wr = np.where(half[:, None] == 2, W - W[r0], W)
        Lr = np.where(half[:, None] == 2, L - L[r0], L)
        # second half: the remaining schedule was simply played out, so the games actually played are the schedule
        sched_r = np.where(half[:, None] == 2, (W[-1] + L[-1]) - (W[r0] + L[r0]), sched_r)
        # first-half winners (already in) = the clubs leading their division at the stoppage
        x0 = W[r0] - L[r0]
        for (_, _), idx in tm.groupby(["lg", "div"]).groups.items():
            idx = np.array(list(idx))
            lead = idx[np.argmax(x0[idx])]
            clinched[r0:, lead] = True
    x = Wr - Lr
    out = {k: np.zeros((nd, n)) for k in ("div_margin", "wc_margin", "first_margin")}
    rank = np.zeros((nd, n), int)
    n_pass = np.zeros((nd, n), int)
    div_size = np.zeros(n, int)
    for lg in tm.lg.unique():
        idx = np.where(tm.lg.values == lg)[0]
        dv = tm["div"].values[idx]
        dm, wm, rk, npass, fm = _league_margins(x[:, idx], dv, int(fmt.k_div), int(fmt.n_wc))
        out["div_margin"][:, idx], out["wc_margin"][:, idx], out["first_margin"][:, idx] = dm, wm, fm
        rank[:, idx], n_pass[:, idx] = rk, npass
        for d in np.unique(dv):
            div_size[idx[dv == d]] = int((dv == d).sum())
    margin = np.fmax(out["div_margin"], out["wc_margin"])
    gl = np.maximum(sched_r - (Wr + Lr), 0.0)
    gl_log = (W[-1] + L[-1])[None, :] - (W + L)          # games actually played afterwards: the FUTURE, diagnostics only
    made = (tm.div_win | tm.wc_win).values if fmt.n_div > 1 else tm.lg_win.values
    rep = lambda v: np.tile(np.asarray(v), (nd, 1)).ravel()      # noqa: E731
    df = pd.DataFrame({
        "year": year, "date": np.repeat(dates.values, n), "team": rep(clubs),
        "lg": rep(tm.lg.values), "div": rep(tm["div"].values), "franch": rep(tm.franch.values),
        "w": W.ravel().astype(int), "l": L.ravel().astype(int), "t": cum["t"].ravel().astype(int),
        "rs": cum["rs"].ravel().astype(int), "ra": cum["ra"].ravel().astype(int),
        "half": np.repeat(half, n), "w_race": Wr.ravel().astype(int), "l_race": Lr.ravel().astype(int),
        "gl": gl.ravel().astype(int), "gl_log": gl_log.ravel().astype(int),
        "div_rank": rank.ravel(), "div_size": rep(div_size),
        "first_margin": out["first_margin"].ravel(),
        "div_margin": out["div_margin"].ravel(), "wc_margin": out["wc_margin"].ravel(),
        "margin": margin.ravel(), "n_pass": n_pass.ravel(), "clinched": clinched.ravel(),
        "k_div": int(fmt.k_div), "n_wc": int(fmt.n_wc), "n_div": int(fmt.n_div), "share": float(fmt.share),
        "sched": sched_r.ravel().astype(int), "made": rep(made),
    })
    df["day"] = np.repeat(np.arange(nd), n)
    df["final"] = np.repeat(np.arange(nd) == nd - 1, n)
    return df


@functools.lru_cache(maxsize=None)
def daily_table(fix: bool = True) -> pd.DataFrame:
    """Every club on every date from its season's first game to the morning after the last,
    1966-2021 (about 280,000 rows). A row is the standings page that MORNING: everything in it
    counts games whose result was known before the date. Columns:

      w, l, t            record (ties are games called level and replayed; they are not decisions)
      rs, ra             runs scored and allowed to date
      half, w_race, l_race   1981 only: second-half rows carry the second-half record the race ran on
      gl                 scheduled decisions left = schedule - (w + l); never read from the future
      gl_log             games actually played after the date (uses the future: diagnostics only)
      div_rank, div_size place in the division (ties share a place)
      first_margin       games ahead of the next club if first, minus games behind first otherwise
      div_margin         the same against the division's last automatic place (= first_margin
                         except in 2020, when the top two of each division went through)
      wc_margin          the same against the last wild-card place (nan before the wild card)
      margin             the better of the two: distance from the postseason cut line
      n_pass             clubs it must still pass on its better route (0 = in position)
      clinched           1981 second half: first-half winners, already in
      k_div, n_wc, n_div, share, sched   that season's format (see formats())
      made               whether the club reached the postseason - the OUTCOME, for fitting only
      final              the morning after the season's last game (the final standings)"""
    cg = club_games(fix)
    t = sources.teams()
    f = formats()
    frames = [_season_table(int(y), cg, t, f.loc[y]) for y in sorted(cg.year.unique())]
    return pd.concat(frames, ignore_index=True)


@functools.lru_cache(maxsize=None)
def _lookup():
    d = daily_table()
    key = pd.MultiIndex.from_arrays([d.team.values, d.date.values])
    return pd.Series(np.arange(len(d)), index=key), d


def standings_on(team: str, date) -> dict | None:
    """The club's line on the morning of `date` (record through the previous day), or None
    when the date is outside that club's season (offseason: use last_season())."""
    date = pd.Timestamp(date).normalize()
    idx, d = _lookup()
    try:
        r = d.iloc[int(idx.loc[(team, date)])]
    except KeyError:
        return None
    lead = r.first_margin if r.div_rank == 1 else None
    return dict(team=team, date=date, year=int(r.year), w=int(r.w), l=int(r.l), ties=int(r.t),
                games_left=int(r.gl), div_rank=int(r.div_rank), div_size=int(r.div_size),
                games_behind_div=float(max(-r.first_margin, 0.0)), div_lead=None if lead is None else float(lead),
                div_margin=float(r.div_margin),
                wc_margin=None if np.isnan(r.wc_margin) else float(r.wc_margin),
                cut_margin=float(r.margin), n_pass=int(r.n_pass),
                half=int(r.half), w_race=int(r.w_race), l_race=int(r.l_race), clinched=bool(r.clinched),
                k_div=int(r.k_div), n_wc=int(r.n_wc), odd=int(r.year) in (SPLIT | NO_OUTCOME | {2020}))




# ----------------------------------------------------------------------------------------
# 4. What was known before the season: the club's last two seasons
# ----------------------------------------------------------------------------------------
def _sig(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -40, 40)))


def _logit(p):
    return np.log(p / (1.0 - p))


def short_season_factor(decisions, k0: float):
    """How much a season of `decisions` games counts next to a full one: its record is a
    noisier reading of the club, so it is shrunk by [g/(g+k0)] / [162/(162+k0)] (1.0 at 162;
    0.66 for the 60 games of 2020, 0.89 for the 114 of 1994)."""
    g = np.asarray(decisions, float)
    return (g / (g + k0)) / (162.0 / (162.0 + k0))


@functools.lru_cache(maxsize=None)
def club_seasons() -> pd.DataFrame:
    """One row per club-season, 1966 on: final record, win differential per 162 games
    (wd = (pct - .5) x 162), whether it reached the postseason, the format share, and the
    same franchise's two previous seasons (wd1/dec1, wd2/dec2; nan for a new club)."""
    t = sources.teams()
    t = t[t.year >= 1964].copy()
    t["dec"] = t.w + t.l
    t["wd"] = (t.w / t.dec - 0.5) * 162.0
    t["pyth"] = (t.r ** 1.83 / (t.r ** 1.83 + t.ra ** 1.83) - 0.5) * 162.0
    t["made"] = np.where(t["div"] != "", t.div_win | t.wc_win, t.lg_win).astype(float)
    by = {(r.year, r.franch): r for r in t.itertuples(index=False)}
    for k in (1, 2):
        prev = [by.get((y - k, f)) for y, f in zip(t.year, t.franch)]
        t[f"wd{k}"] = [p.wd if p is not None else np.nan for p in prev]
        t[f"dec{k}"] = [p.dec if p is not None else np.nan for p in prev]
        t[f"pyth{k}"] = [p.pyth if p is not None else np.nan for p in prev]
    f = formats()
    flagged = t.groupby("year").made.mean()
    t["share"] = [f.at[y, "share"] if y in f.index else flagged.get(y, np.nan) for y in t.year]
    t.loc[t.year.isin(list(NO_OUTCOME)), "made"] = np.nan
    return t[t.year >= 1966].reset_index(drop=True)


def expected_edge(wd1, dec1, wd2, dec2, c: dict | None = None):
    """Expected win differential per 162 games for the coming season, from the last two
    completed seasons: E = beta1 x wd1' + beta2 x wd2', each season shrunk if it was short.
    A club with one season of history uses it twice; a brand-new club gets `exp1`."""
    c = c or CONSTANTS
    wd1, dec1, wd2, dec2 = (np.asarray(v, float) for v in (wd1, dec1, wd2, dec2))
    a1 = wd1 * short_season_factor(np.where(np.isnan(dec1), 162, dec1), c["k0"])
    a2 = np.where(np.isnan(wd2), a1, wd2 * short_season_factor(np.where(np.isnan(dec2), 162, dec2), c["k0"]))
    return np.where(np.isnan(wd1), c["exp1"], c["beta1"] * a1 + c["beta2"] * a2)


def talent_edge(w, l, E, c: dict | None = None):
    """The club's per-game edge over .500 for the rest of this season: its record so far
    regressed toward the pre-season expectation, which counts as `k` games:
    T = (n x (pct - .5) + k x E/162) / (n + k)."""
    c = c or CONSTANTS
    n = np.asarray(w, float) + np.asarray(l, float)
    return (np.asarray(w, float) - n / 2.0 + c["k"] * np.asarray(E, float) / 162.0) / (n + c["k"])


# ----------------------------------------------------------------------------------------
# 5. The models
# ----------------------------------------------------------------------------------------
def p_inseason(margin, gl, T, share, sched=162, c: dict | None = None):
    """P(postseason) on an in-season date.

        logit P = (logit(share) + a) x sqrt(gl / sched)  +  b x (margin + gl x T) / (gl + 1)^gamma

    margin  games ahead of (+) or behind (-) the postseason cut line that morning
    gl      scheduled games left;  sched = the season's scheduled length
    T       talent_edge(): per-game edge for the rest of the season
    share   postseason places / clubs under that season's format
    margin + gl x T is where the club expects to finish against a cut line that plays .500."""
    c = c or CONSTANTS
    gl = np.asarray(gl, float)
    z = (np.asarray(margin, float) + gl * np.asarray(T, float)) / (gl + 1.0) ** c["gamma"]
    return _sig((_logit(np.asarray(share, float)) + c["a"]) * np.sqrt(gl / sched) + c["b"] * z)


def lev_inseason(margin, gl, T, share, sched=162, c: dict | None = None):
    """Change in P(postseason) per additional win (a loss turned into a win), in season:
    dP/dmargin = b / (gl + 1)^gamma x P x (1 - P)."""
    c = c or CONSTANTS
    p = p_inseason(margin, gl, T, share, sched, c)
    return c["b"] / (np.asarray(gl, float) + 1.0) ** c["gamma"] * p * (1.0 - p)


def p_offseason(E, share, sched=162, c: dict | None = None):
    """P(postseason) before a season starts = the in-season formula on Opening Day
    (margin 0, every game left, talent = E/162):  logit P = logit(share) + a + beta x E,
    beta = b x sched / (sched + 1)^gamma / 162  (0.164 per expected win for 162 games)."""
    c = c or CONSTANTS
    return p_inseason(0.0, sched, np.asarray(E, float) / 162.0, share, sched, c)


def lev_offseason(E, share, sched=162, c: dict | None = None):
    """Change in P(postseason) per additional expected win, before the season."""
    c = c or CONSTANTS
    return lev_inseason(0.0, sched, np.asarray(E, float) / 162.0, share, sched, c)


_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(15)
_GH_W = _GH_W / _GH_W.sum()


def future_edge(E0, k, c: dict | None = None):
    """Expected win differential k seasons after the one E0 describes: E0 x phi^k."""
    c = c or CONSTANTS
    return np.asarray(E0, float) * c["phi"] ** k


def _future(fn, E0, k, share, sched, c):
    c = c or CONSTANTS
    mu = np.atleast_1d(future_edge(E0, k, c))
    sd = c["sd_E"] * np.sqrt(max(1.0 - c["phi"] ** (2 * k), 0.0))
    e = mu[:, None] + sd * _GH_X[None, :]
    out = (fn(e, share, sched, c) * _GH_W[None, :]).sum(axis=1)
    return out if np.ndim(E0) else float(out[0])


def p_future(E0, k, share, sched=162, c: dict | None = None):
    """P(postseason) in the season k after the one E0 describes. By then the club will have
    a new expectation E_k; today it is only known to centre on E0 x phi^k with spread
    sd_E x sqrt(1 - phi^2k), so the Opening-Day formula is averaged over that spread."""
    return _future(p_offseason, E0, k, share, sched, c)


def lev_future(E0, k, share, sched=162, c: dict | None = None):
    """Change in P(postseason) per additional win in the season k after the one E0 describes."""
    return _future(lev_offseason, E0, k, share, sched, c)


def lev_average(share, sched=162, c: dict | None = None):
    """The yardstick: leverage of the league-average club-season under a format = the
    Opening-Day leverage averaged over the spread of clubs' expectations (E ~ N(0, sd_E))."""
    c = c or CONSTANTS
    e = c["sd_E"] * _GH_X
    return float((lev_offseason(e, share, sched, c) * _GH_W).sum())


def win_leverage(lev, share, sched=162, c: dict | None = None):
    """A leverage in probability per win -> multiple of the league-average club-season (1.0)."""
    return np.asarray(lev, float) / lev_average(share, sched, c)


def situation_odds(team: str, date, c: dict | None = None) -> dict | None:
    """Everything the grade needs for an in-season date: the standings line, the talent
    estimate, P(postseason), leverage per win, and the multiple of the league average."""
    c = c or CONSTANTS
    s = standings_on(team, date)
    if s is None:
        return None
    cs = club_seasons()
    row = cs[(cs.year == s["year"]) & (cs.team == team)].iloc[0]
    E = float(expected_edge(row.wd1, row.dec1, row.wd2, row.dec2, c))
    idx, d = _lookup()
    r = d.iloc[int(idx.loc[(team, pd.Timestamp(date).normalize())])]
    T = float(talent_edge(s["w"], s["l"], E, c))
    if s["clinched"]:
        p, lev = 1.0, 0.0
    else:
        p = float(p_inseason(s["cut_margin"], s["games_left"], T, r.share, r.sched if r.half == 1 else max(r.sched, 1), c))
        lev = float(lev_inseason(s["cut_margin"], s["games_left"], T, r.share, r.sched if r.half == 1 else max(r.sched, 1), c))
    s.update(E=E, T=T, p=p, lev=lev, leverage=float(win_leverage(lev, r.share, 162 if s["year"] in SCHEDULE_ASSUMED else int(r.sched), c)))
    return s


# ----------------------------------------------------------------------------------------
# 6. Fitting (league-wide history only; nothing here knows which moves the game asks about)
# ----------------------------------------------------------------------------------------
GAMMA_GRID = (0.50, 0.55, 0.60, 0.65, 0.70)
GAMMA = 0.60                       # chosen from the profile in fit_inseason(); see the note
FIT_SKIP = SPLIT | NO_OUTCOME | {2020}     # seasons whose standings did not mean what they usually mean


def _irls(X, y, off=None, w=None, iters=60):
    """Logistic regression by Newton steps; `off` is a fixed offset, `w` case weights."""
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


def _nll(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def _brier(p, y):
    return float(np.mean((p - y) ** 2))


@functools.lru_cache(maxsize=None)
def model_frame() -> pd.DataFrame:
    """daily_table() plus what was known before the season (wd1, dec1, wd2, dec2) and the
    in-season quantities the models use (n, cur = pct - .5, pyth = the same from runs)."""
    d = daily_table()
    cs = club_seasons()[["year", "team", "wd1", "dec1", "wd2", "dec2"]]
    d = d.merge(cs, on=["year", "team"], how="left")
    d["n"] = d.w + d.l
    d["cur"] = np.where(d.n > 0, d.w / d.n.clip(lower=1) - 0.5, 0.0)
    rs, ra = d.rs.values.astype(float) ** 1.83, d.ra.values.astype(float) ** 1.83
    d["pyth"] = np.where((rs + ra) > 0, rs / np.where(rs + ra > 0, rs + ra, 1.0) - 0.5, 0.0)
    d["ls"] = _logit(d.share.values)
    d["frac"] = np.sqrt(d.gl / d.sched.clip(lower=1))
    d["y"] = d.made.astype(float)
    return d


def _fit_rows(d: pd.DataFrame) -> pd.DataFrame:
    return d[(d.year >= FIRST_YEAR) & (d.year <= LAST_YEAR) & ~d.year.isin(list(FIT_SKIP)) & ~d.final]


def fit_priors() -> dict:
    """k0, beta1, beta2, exp1, k: how a club's record carries from season to season and
    within a season. All least squares on normal seasons 1969-2020."""
    from scipy.optimize import minimize_scalar
    d = model_frame()
    fin = d[d.final][["year", "team", "w", "l"]].rename(columns={"w": "wf", "l": "lf"})
    z = _fit_rows(d).merge(fin, on=["year", "team"])
    z["rn"] = z.wf + z.lf - z.n
    z = z[z.rn > 0].copy()
    z["ros"] = (z.wf - z.w) / z.rn - 0.5
    # k0: record so far against the rest of the season, nothing else known
    k0 = minimize_scalar(lambda k: float((z.rn * (z.ros - z.n / (z.n + k) * z.cur) ** 2).sum()),
                         bounds=(20, 200), method="bounded").x
    # beta1, beta2: next season's win differential on the last two (short seasons shrunk)
    cs = club_seasons()
    tgt = cs[(cs.year >= FIRST_YEAR) & (cs.year <= LAST_YEAR) & ~cs.year.isin(list(FIT_SKIP))]
    new = tgt[tgt.wd1.isna()]
    old = tgt[tgt.wd1.notna()]
    a1 = old.wd1.values * short_season_factor(old.dec1.values, k0)
    a2 = np.where(old.wd2.isna(), a1, old.wd2.values * short_season_factor(old.dec2.fillna(162).values, k0))
    X = np.column_stack([a1, a2])
    beta = np.linalg.lstsq(X, old.wd.values, rcond=None)[0]
    resid = old.wd.values - X @ beta
    c = dict(k0=float(k0), beta1=float(beta[0]), beta2=float(beta[1]), exp1=float(new.wd.mean()))
    # the short-season shrink, tested where it bites: seasons that follow 1981, 1994 and 2020
    aft = cs[cs.year.isin([1982, 1995, 2021]) & cs.wd1.notna()]
    raw = beta[0] * aft.wd1 + beta[1] * aft.wd2.fillna(aft.wd1)
    shr = expected_edge(aft.wd1, aft.dec1, aft.wd2, aft.dec2, c)
    # k: record so far against the rest of the season, given the pre-season expectation
    E = expected_edge(z.wd1, z.dec1, z.wd2, z.dec2, c)

    def sse(k):
        T = (z.n * z.cur + k * E / 162.0) / (z.n + k)
        return float((z.rn * (z.ros - T) ** 2).sum())

    k = minimize_scalar(sse, bounds=(20, 400), method="bounded").x
    tot = float((z.rn * (z.ros - np.average(z.ros, weights=z.rn)) ** 2).sum())
    c["k"] = float(k)
    cs_all = cs[(cs.year >= FIRST_YEAR) & (cs.year <= LAST_YEAR)]
    c["sd_E"] = float(np.std(expected_edge(cs_all.wd1, cs_all.dec1, cs_all.wd2, cs_all.dec2, c)))
    report = dict(
        n_next=len(old), r2_next=float(1 - resid.var() / old.wd.values.var()), resid_sd_next=float(resid.std()),
        n_new=len(new), new_sd=float(new.wd.std()),
        r2_ros_k0=float(1 - (z.rn * (z.ros - z.n / (z.n + k0) * z.cur) ** 2).sum() / tot),
        r2_ros_k=float(1 - sse(k) / tot),
        k_profile={int(v): round(1 - sse(v) / tot, 4) for v in (60, 90, 120, 150, 200)},
        short_rmse_raw=float(np.sqrt(np.mean((aft.wd - raw) ** 2))),
        short_rmse_shrunk=float(np.sqrt(np.mean((aft.wd - shr) ** 2))), short_n=len(aft),
    )
    # does anything else known before the season clearly help? (odd/even out-of-sample RMSE)
    alt = []
    old = old.assign(a1=a1, a2=a2, p1=old.pyth1.values * short_season_factor(old.dec1.values, k0),
                     p2=np.where(old.pyth2.isna(), old.pyth1, old.pyth2))
    for name, cols in (("last season only", ["a1"]), ("last two seasons (shipped)", ["a1", "a2"]),
                       ("last two, runs-based records instead", ["p1", "p2"]),
                       ("last two + last season's runs-based record", ["a1", "a2", "p1"])):
        res = []
        for tr, te in ((old[old.year % 2 == 1], old[old.year % 2 == 0]), (old[old.year % 2 == 0], old[old.year % 2 == 1])):
            bb = np.linalg.lstsq(tr[cols].values, tr.wd.values, rcond=None)[0]
            res.append(te.wd.values - te[cols].values @ bb)
        alt.append(dict(predictors=name, rmse_out_of_sample=round(float(np.sqrt(np.mean(np.concatenate(res) ** 2))), 2)))
    report["alternatives"] = pd.DataFrame(alt)
    return dict(constants=c, report=report)


def _T(d: pd.DataFrame, c: dict, use: str = "cur", prior: bool = True, k: float | None = None):
    E = expected_edge(d.wd1, d.dec1, d.wd2, d.dec2, c) if prior else 0.0
    k = c["k"] if k is None else k
    return (d.n.values * d[use].values + k * E / 162.0) / (d.n.values + k)


def _design(d: pd.DataFrame, c: dict, variant: str, gamma: float):
    """(X, offset) for one candidate form. `shipped` is p_inseason()."""
    den = (d.gl.values + 1.0) ** gamma
    frac, ls, m, gl = d.frac.values, d.ls.values, d.margin.values, d.gl.values
    if variant == "pipeline":       # the form now in pipeline/fit.py
        return np.column_stack([np.ones(len(d)), m / np.sqrt(gl + 1.0), d.cur.values * np.sqrt(gl),
                                (d.n_wc > 0).values.astype(float), (d.n_wc > 1).values.astype(float)]), np.zeros(len(d))
    if variant == "margin":
        return np.column_stack([frac, m / den]), ls * frac
    if variant == "record":
        return np.column_stack([frac, (m + gl * _T(d, c, prior=False, k=c["k0"])) / den]), ls * frac
    z = (m + gl * _T(d, c)) / den
    if variant == "shipped":
        return np.column_stack([frac, z]), ls * frac
    if variant == "runs":
        return np.column_stack([frac, (m + gl * _T(d, c, use="pyth")) / den]), ls * frac
    if variant == "pass":
        return np.column_stack([frac, z, d.n_pass.values / den]), ls * frac
    if variant == "route":
        other = np.where(d.n_wc.values > 0, np.fmin(d.div_margin.values, np.nan_to_num(d.wc_margin.values, nan=0.0)) - m, 0.0)
        return np.column_stack([frac, z, np.maximum(other, -15.0) / den]), ls * frac
    if variant == "two slopes":
        return np.column_stack([frac, m / den, gl * _T(d, c) / den]), ls * frac
    if variant == "format dummies":
        f0, f1, f2 = ((d.n_wc.values == v).astype(float) for v in (0, 1, 2))
        return np.column_stack([f0 * frac, f1 * frac, f2 * frac, z]), np.zeros(len(d))
    raise ValueError(variant)


def _oos(d: pd.DataFrame, c: dict, variant: str, gamma: float):
    """Fit on odd seasons and predict even, and the reverse. Returns (coefs on all, p_oos)."""
    X, off = _design(d, c, variant, gamma)
    y, odd = d.y.values, (d.year.values % 2 == 1)
    p = np.zeros(len(d))
    for tr in (odd, ~odd):
        b = _irls(X[tr], y[tr], off[tr])
        p[~tr] = _sig(off[~tr] + X[~tr] @ b)
    return _irls(X, y, off), p


def _fit_ab(d: pd.DataFrame, c: dict, gamma: float, w=None, parts=None):
    """The shipped two-step fit. a: a logistic fit on Opening-Day rows alone (every club 0-0,
    margin 0, so logit P = logit(share) + a + beta x E with beta free). b: all in-season rows
    with a held at that value. Returns (a, b, beta_free)."""
    X, off, y, day0 = parts if parts is not None else _parts(d, c, gamma)
    w = np.ones(len(y)) if w is None else w
    E = expected_edge(d.wd1.values[day0], d.dec1.values[day0], d.wd2.values[day0], d.dec2.values[day0], c)
    a, beta = _irls(np.column_stack([np.ones(day0.sum()), E]), y[day0], d.ls.values[day0], w[day0])
    b = _irls(X[:, [1]], y, off + a * X[:, 0], w)[0]
    return float(a), float(b), float(beta)


def _parts(d: pd.DataFrame, c: dict, gamma: float):
    X, off = _design(d, c, "shipped", gamma)
    return X, off, d.y.values, (d.day.values == 0)


def fit_inseason(c: dict, boot: int = 100, seed: int = 7) -> dict:
    """a, b (and the profile over gamma) of p_inseason(), with odd/even validation."""
    d = _fit_rows(model_frame())
    y = d.y.values
    profile = []
    for g in GAMMA_GRID:
        b, p = _oos(d, c, "shipped", g)
        X, off = _design(d, c, "shipped", g)
        stage = []
        for lo, hi in ((0, 20), (20, 50), (50, 90), (90, 130), (130, 200)):
            s = ((d.gl >= lo) & (d.gl < hi)).values
            stage.append(round(float(_irls(X[s], y[s], off[s])[1]), 2))
        profile.append(dict(gamma=g, a_free=round(float(b[0]), 3), b=round(float(b[1]), 3),
                            nll_out_of_sample=round(_nll(p, y), 5), brier_out_of_sample=round(_brier(p, y), 5),
                            b_by_stage=" ".join(f"{v:.2f}" for v in stage)))
    parts = _parts(d, c, GAMMA)
    X, off, _, _ = parts
    a, b, beta_free = _fit_ab(d, c, GAMMA, parts=parts)
    free = _irls(X, y, off)
    odd = (d.year.values % 2 == 1)
    halves = {}
    p_oos = np.zeros(len(d))
    for name, tr in (("odd", odd), ("even", ~odd)):
        ha, hb, _ = _fit_ab(d, c, GAMMA, w=tr.astype(float), parts=parts)
        halves[name] = (ha, hb)
        p_oos[~tr] = _sig(off[~tr] + ha * X[~tr, 0] + hb * X[~tr, 1])
    # season-block bootstrap: resample whole seasons, refit both steps
    rng = np.random.default_rng(seed)
    years = np.sort(d.year.unique())
    yi = np.searchsorted(years, d.year.values)
    bs, bs_free = [], []
    for _ in range(boot):
        w = np.bincount(rng.integers(0, len(years), len(years)), minlength=len(years)).astype(float)[yi]
        bs.append(_fit_ab(d, c, GAMMA, w=w, parts=parts))
        bs_free.append(_irls(X, y, off, w=w))
    bs, bs_free = np.array(bs), np.array(bs_free)
    alts = []
    labels = (("share", "base rate only (postseason places / clubs)"),
              ("pipeline", "form now in pipeline/fit.py"),
              ("margin", "margin and games left only"),
              ("record", "+ this season's record regressed to .500"),
              ("shipped", "+ last two seasons as the pre-season expectation (shipped form, a free)"),
              ("pinned", "shipped: the same with a pinned at Opening Day"),
              ("two slopes", "shipped form, separate slopes for margin and talent"),
              ("format dummies", "shipped form, a free term per format instead of logit(share)"),
              ("pass", "shipped form + clubs still to pass"),
              ("route", "shipped form + margin on the club's other route"),
              ("runs", "shipped form, talent from runs scored and allowed instead of the record"))
    for key, label in labels:
        if key == "share":
            p, coef = d.share.values, []
        elif key == "pinned":
            p, coef = p_oos, [a, b]
        else:
            coef, p = _oos(d, c, key, 0.5 if key == "pipeline" else GAMMA)
        alts.append(dict(model=label, nll=round(_nll(p, y), 4), brier=round(_brier(p, y), 4),
                         coefficients=" ".join(f"{v:.3f}" for v in coef)))
    p_in = _sig(off + a * X[:, 0] + b * X[:, 1])
    return dict(a=a, b=b, beta_free=beta_free, se_a=float(bs[:, 0].std()), se_b=float(bs[:, 1].std()),
                se_beta_free=float(bs[:, 2].std()), a_free=float(free[0]), b_free=float(free[1]),
                se_a_free=float(bs_free[:, 0].std()), nll_pinned_in=_nll(p_in, y),
                nll_free_in=_nll(_sig(off + X @ free), y), halves=halves, p_oos=p_oos, p_in=p_in, frame=d,
                profile=pd.DataFrame(profile), alternatives=pd.DataFrame(alts))


def offseason_frame(c: dict) -> pd.DataFrame:
    cs = club_seasons()
    o = cs[(cs.year >= FIRST_YEAR) & (cs.year <= 2025)].copy()
    o["E"] = expected_edge(o.wd1, o.dec1, o.wd2, o.dec2, c)
    o["ls"] = _logit(o.share.values)
    return o


def offseason_eval(c: dict) -> pd.DataFrame:
    """Club-seasons 1969-2020 (normal seasons) with the shipped Opening-Day probability `p`,
    and `p_oos` = the same with a and b fitted on the other half of the seasons."""
    o = offseason_frame(c)
    m = o[(o.year <= LAST_YEAR) & ~o.year.isin(list(FIT_SKIP))].copy()
    m["p"] = p_offseason(m.E.values, m.share.values, 162, c)
    m["lev"] = lev_offseason(m.E.values, m.share.values, 162, c)
    return m


def fit_persistence(c: dict, horizons: int = 10, boot: int = 300, seed: int = 5) -> dict:
    """How fast a club's edge regresses. Slope of the win differential h seasons later on
    (i) this season's win differential and (ii) the expectation E held before a season;
    phi = the one-number summary: E's slope h seasons on is phi^h (fitted over h = 1..6)."""
    from scipy.optimize import minimize_scalar
    o = offseason_frame(c)
    wd = {(r.year, r.franch): r.wd for r in club_seasons().itertuples(index=False)}
    base = o[(o.year <= LAST_YEAR)]
    rng = np.random.default_rng(seed)
    years = np.arange(FIRST_YEAR, LAST_YEAR + 1)
    rows, pairs_E = [], {}
    for h in range(0, horizons + 1):
        fut = np.array([wd.get((y + h, f), np.nan) for y, f in zip(base.year, base.franch)])
        ok = ~np.isnan(fut) & (base.year.values + h <= 2025)
        e, w0, yr, fu = base.E.values[ok], base.wd.values[ok], base.year.values[ok], fut[ok]
        pairs_E[h] = (e, fu, yr)
        sl_E = np.polyfit(e, fu, 1)[0]
        sl_w = np.polyfit(w0, fu, 1)[0] if h > 0 else 1.0
        bs_E, bs_w = [], []
        for _ in range(boot):
            pick = rng.choice(years, len(years))
            idx = np.concatenate([np.where(yr == p)[0] for p in pick])
            bs_E.append(np.polyfit(e[idx], fu[idx], 1)[0])
            bs_w.append(np.polyfit(w0[idx], fu[idx], 1)[0])
        rows.append(dict(seasons_ahead=h, pairs=int(ok.sum()),
                         slope_on_wd=round(float(sl_w), 3), se_wd=round(float(np.std(bs_w)), 3) if h else 0.0,
                         slope_on_E=round(float(sl_E), 3), se_E=round(float(np.std(bs_E)), 3)))

    def sse(phi, hs=range(1, 7), sel=None):
        return sum(float(((pairs_E[h][1] - phi ** h * pairs_E[h][0]) ** 2)[slice(None) if sel is None else sel[h]].sum()) for h in hs)

    phi = minimize_scalar(sse, bounds=(0.3, 0.95), method="bounded").x
    bs_phi = []
    for _ in range(boot):
        pick = rng.choice(years, len(years))
        sel = {h: np.concatenate([np.where(pairs_E[h][2] == p)[0] for p in pick]) for h in range(1, 7)}
        bs_phi.append(minimize_scalar(lambda v: sse(v, sel=sel), bounds=(0.3, 0.95), method="bounded").x)
    era = {}
    for lab, lo, hi in (("1969-1993", 1969, 1993), ("1994-2020", 1994, 2020)):
        sel = {h: np.where((pairs_E[h][2] >= lo) & (pairs_E[h][2] <= hi))[0] for h in range(1, 7)}
        era[lab] = float(minimize_scalar(lambda v: sse(v, sel=sel), bounds=(0.3, 0.95), method="bounded").x)
    t = pd.DataFrame(rows)
    t["phi_power"] = [round(phi ** h, 3) for h in t.seasons_ahead]
    return dict(phi=float(phi), se_phi=float(np.std(bs_phi)), table=t, phi_by_era=era)


# ----------------------------------------------------------------------------------------
# 7. Payroll rank (Lahman salaries, 1985-2016)
# ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def payroll_table() -> pd.DataFrame:
    """One row per club-season 1985-2016: payroll (sum of Lahman salary rows), players with a
    salary row, rank (1 = highest) and clubs that season, plus completeness measures:
      coverage   share of the club's player-games played by men with a salary row for it
      thin       fewer than 70% of that season's median number of salary rows, or coverage
                 under 0.60: the total is missing real money and the rank is not to be shown
      rank_br    rank from the second source (Baseball-Reference salaries on the stint file,
                 summed over players whose first stint that season was with the club)"""
    from pipeline import metric
    s = sources.salaries()
    g = s.groupby(["year", "team"]).salary.agg(payroll="sum", players="size").reset_index()
    g["rank"] = g.groupby("year").payroll.rank(ascending=False, method="min").astype(int)
    g["clubs"] = g.groupby("year").team.transform("size")
    g["median_players"] = g.groupby("year").players.transform("median")
    ap = sources.appearances()
    ap = ap[(ap.year >= 1985) & (ap.year <= 2016)][["pid", "year", "team", "G_all"]]
    ap = ap.merge(s[["pid", "year", "team"]].drop_duplicates().assign(has=1), on=["pid", "year", "team"], how="left")
    cov = ap.assign(cg=ap.G_all * ap.has.fillna(0)).groupby(["year", "team"]).agg(cg=("cg", "sum"), g=("G_all", "sum")).reset_index()
    cov["coverage"] = cov.cg / cov.g
    g = g.merge(cov[["year", "team", "coverage"]], on=["year", "team"], how="left")
    g["thin"] = (g.players < 0.7 * g.median_players) | (g.coverage < 0.60)
    st = metric.player_stints()
    st = st[(st.year >= 1985) & (st.year <= 2016) & (st.stint == 1) & st.salary.notna()]
    br = st.groupby(["year", "team"]).salary.agg(payroll_br="sum", players_br="size").reset_index()
    br["rank_br"] = br.groupby("year").payroll_br.rank(ascending=False, method="min").astype(int)
    return g.merge(br, on=["year", "team"], how="left")


def payroll_rank_on(team: str, date, in_season: bool, season: int) -> dict | None:
    """The payroll line that was knowable on `date`: this season's Opening-Day payroll once
    the season has started, otherwise the last completed season's. `season` is the season the
    date belongs to (the coming one in the offseason). None outside 1985-2016 or when thin."""
    p = payroll_table()
    year = season if in_season else season - 1
    r = p[(p.year == year) & (p.team == team)]
    if r.empty or bool(r.iloc[0].thin):
        return None
    r = r.iloc[0]
    return dict(year=int(year), rank=int(r["rank"]), clubs=int(r.clubs), payroll=float(r.payroll))


# ----------------------------------------------------------------------------------------
# 8. Checks
# ----------------------------------------------------------------------------------------
def sanity_checks() -> dict:
    t = sources.teams()
    out = {}
    for fix in (True, False):
        cg = club_games(fix)
        rec = cg.groupby(["year", "team"])[["w", "l"]].sum().reset_index()
        m = rec.merge(t[["year", "team", "w", "l", "g"]], on=["year", "team"], suffixes=("", "_teams"))
        bad = m[(m.w != m.w_teams) | (m.l != m.l_teams)]
        out[f"records_fix_{fix}"] = (len(m), bad[["year", "team", "w", "l", "w_teams", "l_teams"]])
    out["club_seasons_missing_from_logs"] = int(len(t[(t.year >= 1966) & (t.year <= 2021)]) - out["records_fix_True"][0])
    x = _log_extras()
    out["forfeits"] = x[x.forfeit != ""][["date", "vis", "home", "forfeit"]]
    susp = x[x.done.notna()]
    out["suspended"] = len(susp)
    out["suspended_days_median"] = float(((susp.done - susp.date).dt.days).median())
    out["suspended_days_max"] = int(((susp.done - susp.date).dt.days).max())
    a, b = daily_table(True), daily_table(False)
    out["club_dates"] = len(a)
    out["club_dates_changed_by_fix"] = int(((a.w.values != b.w.values) | (a.l.values != b.l.values)).sum())
    d = a[(a.year >= FIRST_YEAR) & (a.year <= LAST_YEAR)]
    fin = d[d.final & ~d.year.isin(list(SPLIT))].merge(t[["year", "team", "rank"]], on=["year", "team"])
    mis = fin[fin.div_rank != fin["rank"]]
    x_over = fin.assign(x=fin.w - fin.l).groupby(["year", "lg", "div"]).x.transform(lambda v: v.duplicated(keep=False))
    out["rank_n"] = len(fin)
    out["rank_mismatch"] = len(mis)
    tied = x_over.loc[mis.index].values.astype(bool)
    out["rank_mismatch_tied"] = int(tied.sum())
    out["rank_mismatch_other"] = mis[~tied][["year", "team", "w", "l", "div_rank", "rank"]]
    g = sources.games()
    out["first_game"] = {int(y): g[g.year == y].date.min() for y in (1971, 1972, 1973)}
    out["last_game_1994"] = g[g.year == 1994].date.max()
    d81 = np.sort(g[g.year == 1981].date.unique())
    out["gap_1981_days"] = int(np.diff(d81).astype("timedelta64[D]").astype(int).max())
    dec = t[t.year.isin([1972, 1995, 2020])].assign(dec=lambda v: v.w + v.l).groupby("year").dec.agg(["min", "max"])
    out["decisions"] = {int(y): (int(r["min"]), int(r["max"])) for y, r in dec.iterrows()}
    fin2 = d[d.final & ~d.year.isin(list(SPLIT | NO_OUTCOME))]
    out["cut_n"] = len(fin2)
    out["cut_violations"] = int((fin2.made & (fin2.margin < 0)).sum() + (~fin2.made & (fin2.margin > 0)).sum())
    out["cut_ties"] = fin2[fin2.margin == 0][["year", "team", "w", "l", "made"]]
    # 1981: first-half leaders + second-half winners against the eight flagged clubs
    s81 = a[a.year == 1981]
    last = s81[s81.final]
    got = set(last[last.clinched].team) | set(last[(last.div_rank == 1)].team)
    out["split_flags"] = (sorted(got), sorted(t[(t.year == 1981) & t.div_win].team))
    out["split_restart"] = s81[s81.half == 2].date.min()
    # schedule-based games left against the games actually played afterwards (the future)
    n = d[~d.year.isin(list(SPLIT | NO_OUTCOME)) & ~d.final]
    diff = (n.gl - n.gl_log)
    out["gl_differs"] = float((diff != 0).mean())
    out["gl_diff_counts"] = diff.value_counts().sort_index().to_dict()
    odd = d[d.year.isin([1981, 1994]) & ~d.final & (d.half == 1)]
    out["gl_strike_mean_gap"] = float((odd.gl - odd.gl_log).mean())
    # 2020: the two rules the flags cannot tell apart
    y20 = d[d.year == 2020]
    alt = _season_table(2020, club_games(True), t, formats().loc[2020].copy().pipe(
        lambda r: r.where(~r.index.isin(["k_div", "n_wc"]), [1 if i == "k_div" else 5 for i in r.index])))
    out["fmt2020_differs"] = float((np.abs(alt.margin.values - y20.margin.values) > 0).mean())
    out["fmt2020_mean_abs"] = float(np.abs(alt.margin.values - y20.margin.values).mean())
    return out


def compare_with_pipeline(n: int = 1500, seed: int = 3) -> dict:
    """The line pipeline/standings.py gives against this one on a random sample of club-dates."""
    from pipeline import standings as ps
    S = ps.table()
    d = daily_table()
    d = d[(d.year >= FIRST_YEAR) & (d.year <= LAST_YEAR) & ~d.final & (d.day > 0)]
    smp = d.sample(n, random_state=seed)
    rows = []
    for r in smp.itertuples(index=False):
        s = S.situation(r.team, pd.Timestamp(r.date))
        rows.append((r.year, s.w == r.w and s.l == r.l, s.games_left - r.gl, s.margin - r.margin, s.div_place == r.div_rank))
    x = pd.DataFrame(rows, columns=["year", "record_same", "gl_diff", "margin_diff", "place_same"])
    norm = ~x.year.isin([1981, 1994, 2020])
    return dict(n=n, record_same=float(x.record_same.mean()), place_same=float(x.place_same.mean()),
                gl_same_normal=float((x.gl_diff[norm] == 0).mean()), margin_same_normal=float((x.margin_diff[norm] == 0).mean()),
                gl_same_odd=float((x.gl_diff[~norm] == 0).mean()), margin_same_odd=float((x.margin_diff[~norm] == 0).mean()),
                n_odd=int((~norm).sum()), gl_mean_abs_odd=float(x.gl_diff[~norm].abs().mean()),
                margin_mean_abs_2020=float(x.margin_diff[x.year == 2020].abs().mean()) if (x.year == 2020).any() else np.nan)


# ----------------------------------------------------------------------------------------
# 9. Report
# ----------------------------------------------------------------------------------------
ERAS = ((0, "two divisions, winners only (1969-93)"), (1, "three divisions + 1 wild card (1995-2011)"),
        (2, "three divisions + 2 wild cards (2012-19)"))
FORMAT_EXAMPLES = (("1977-92", 2 / 13), ("1998-2011", 4 / 15), ("2012-19", 5 / 15))
TOLERANCE = dict(k0=3, beta1=0.01, beta2=0.01, exp1=0.5, k=6, sd_E=0.1, a=0.01, b=0.05, phi=0.01)


def fitted_constants() -> dict:
    return dict(CONSTANTS)


def fit_all(boot: int = 100) -> dict:
    pr = fit_priors()
    c = dict(pr["constants"], gamma=GAMMA)
    fi = fit_inseason(c, boot=boot)
    c.update(a=fi["a"], b=fi["b"])
    pe = fit_persistence(c)
    c["phi"] = pe["phi"]
    return dict(constants=c, priors=pr["report"], inseason=fi, persistence=pe)


def check_constants(fitted: dict) -> list:
    """Differences between the CONSTANTS block and a fresh fit that exceed TOLERANCE."""
    return [f"{k}: block {CONSTANTS.get(k)} vs fitted {fitted[k]:.4f}" for k, tol in TOLERANCE.items()
            if k not in CONSTANTS or abs(CONSTANTS[k] - fitted[k]) > tol]


def _md(df: pd.DataFrame, fmt: dict | None = None) -> str:
    fmt = fmt or {}
    cols = list(df.columns)

    def cell(c, v):
        if isinstance(v, (float, np.floating)) and np.isnan(v):
            return "-"
        if c in fmt:
            return fmt[c].format(v)
        if isinstance(v, (float, np.floating)):
            return f"{v:.3f}"
        return str(v)

    lines = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join(cell(c, v) for c, v in zip(cols, r)) + " |")
    return "\n".join(lines)


def _calib(p, y, bins) -> pd.DataFrame:
    g = pd.DataFrame({"p": p, "y": y, "b": pd.cut(p, bins, include_lowest=True)}).groupby("b", observed=True)
    t = g.agg(club_dates=("y", "size"), predicted=("p", "mean"), actual=("y", "mean")).reset_index()
    t["b"] = t.b.astype(str)
    return t.rename(columns={"b": "predicted range"})


def _era_table(d: pd.DataFrame, p, by, labels) -> pd.DataFrame:
    rows = []
    for key, lab in labels:
        s = (by == key)
        if not s.any():
            continue
        y, q, sh = d.y.values[s], p[s], d.share.values[s]
        rows.append({"group": lab, "club_dates": int(s.sum()), "seasons": int(d.year[s].nunique()),
                     "predicted": q.mean(), "actual": y.mean(), "brier": _brier(q, y), "log_loss": _nll(q, y),
                     "log_loss_base_rate": _nll(sh, y), "skill": 1 - _nll(q, y) / _nll(sh, y)})
    return pd.DataFrame(rows)


def _typical_T(d: pd.DataFrame, c: dict, gl: int, margin: float) -> float:
    s = d[(d.gl >= gl - 6) & (d.gl <= gl + 6) & (d.margin >= margin - 1) & (d.margin <= margin + 1)]
    E = expected_edge(s.wd1, s.dec1, s.wd2, s.dec2, c)
    return float(np.mean(talent_edge(s.w, s.l, E, c)))


def scenario_table(d: pd.DataFrame, c: dict) -> pd.DataFrame:
    rows = []
    for when, gl, margins in (("June draft day, 108 left", 108, (4, 0, -4, -8)),
                              ("trade deadline, 59 left", 59, (10, 5, 2, 0, -2, -5, -10)),
                              ("1 September, 29 left", 29, (3, 0, -3))):
        for m in margins:
            T = _typical_T(d, c, gl, m)
            lab = "level with the cut line" if m == 0 else (f"{m} up" if m > 0 else f"{-m} back")
            row = {"situation": f"{when}: {lab}", "typical talent (wins/162)": 162 * T}
            for name, share in FORMAT_EXAMPLES:
                p = float(p_inseason(m, gl, T, share, 162, c))
                lev = float(lev_inseason(m, gl, T, share, 162, c))
                row[f"P {name}"], row[f"x {name}"] = p, lev / lev_average(share, 162, c)
            rows.append(row)
    for wins in (100, 95, 88, 81, 74, 65):
        E = (c["beta1"] + c["beta2"]) * (wins - 81)
        row = {"situation": f"offseason: {wins} wins in each of the last two seasons", "typical talent (wins/162)": E}
        for name, share in FORMAT_EXAMPLES:
            p = float(p_offseason(E, share, 162, c))
            row[f"P {name}"], row[f"x {name}"] = p, float(lev_offseason(E, share, 162, c)) / lev_average(share, 162, c)
        rows.append(row)
    return pd.DataFrame(rows)


def fade_table(c: dict, share: float = 4 / 15) -> pd.DataFrame:
    rows = []
    base = lev_average(share, 162, c)
    for k in range(0, 9):
        row = {"seasons ahead": k, "share of edge left": c["phi"] ** k}
        for wins in (95, 65):
            E0 = (c["beta1"] + c["beta2"]) * (wins - 81)
            m0 = float(lev_offseason(E0, share, 162, c)) / base
            row[f"{wins}-win club: expected wins"] = 81 + future_edge(E0, k, c)
            row[f"{wins}: P"] = p_future(E0, k, share, 162, c)
            row[f"{wins}: leverage"] = lev_future(E0, k, share, 162, c) / base
            row[f"{wins}: shortcut"] = 1 + (m0 - 1) * c["phi"] ** k
        rows.append(row)
    return pd.DataFrame(rows)


def future_calibration(c: dict) -> pd.DataFrame:
    o = offseason_frame(c)
    key = {(r.year, r.franch): (r.made, r.share) for r in o.itertuples(index=False)}
    base = o[o.year <= LAST_YEAR]
    rows = []
    for h in (0, 1, 2, 3, 5):
        fut = [key.get((y + h, f), (np.nan, np.nan)) for y, f in zip(base.year, base.franch)]
        made, share = np.array([v[0] for v in fut]), np.array([v[1] for v in fut])
        ok = ~np.isnan(made) & ~np.isin(base.year.values + h, [1981, 1994, 2020])
        p = np.array([p_future(e, h, s, 162, c) for e, s in zip(base.E.values[ok], share[ok])])
        y = made[ok]
        q = pd.qcut(p, 4, labels=False, duplicates="drop")
        row = {"seasons ahead": h, "club_seasons": int(ok.sum()), "brier": _brier(p, y), "brier_base_rate": _brier(share[ok], y)}
        for i, lab in enumerate(("lowest quarter", "second", "third", "highest quarter")):
            row[lab] = f"{p[q == i].mean():.3f} / {y[q == i].mean():.3f}"
        rows.append(row)
    return pd.DataFrame(rows)


def leverage_checks(fi: dict, c: dict) -> dict:
    d = fi["frame"]
    lev = lev_inseason(d.margin.values, d.gl.values, _T(d, c), d.share.values, 162, c)
    base = np.array([lev_average(s, 162, c) for s in np.unique(d.share.values)])
    mult = lev / base[np.searchsorted(np.unique(d.share.values), d.share.values)]
    stage = pd.cut(d.gl, [-1, 10, 30, 60, 90, 120, 150, 163]).astype(str).values
    rows = []
    for st in pd.unique(stage[np.argsort(-d.gl.values)]):
        row = {"games left": st}
        for key, lab in ERAS:
            s = (stage == st) & (d.n_wc.values == key)
            row[lab] = mult[s].mean()
        row["all"] = mult[stage == st].mean()
        rows.append(row)
    flat = pd.DataFrame(rows)
    # model-free: how many club-seasons finish within a few games of the cut line
    fin = daily_table()
    fin = fin[fin.final & (fin.year >= FIRST_YEAR) & (fin.year <= LAST_YEAR) & ~fin.year.isin(list(FIT_SKIP))]
    rows = []
    for key, lab in ERAS:
        f = fin[fin.n_wc == key]
        dd = d[d.n_wc == key]
        row = {"format": lab, "club_seasons": len(f)}
        for w in (1.5, 3.0, 5.0):
            share = (f.margin.abs() <= w).mean()
            width = 2 * w + 0.5
            row[f"within {w:g} games"] = f"{share / width:.4f} +/- {np.sqrt(share * (1 - share) / len(f)) / width:.4f}"
        row["model: mean in-season leverage"] = lev[d.n_wc.values == key].mean()
        row["model: league-average yardstick"] = float(np.mean([lev_average(s, 162, c) for s in dd.share.values[::500]]))
        rows.append(row)
    return dict(flat=flat, density=pd.DataFrame(rows), overall_mean_multiple=float(mult.mean()))


def odd_season_tests(c: dict) -> dict:
    d = model_frame()
    out = {}
    s = d[(d.year == 2020) & ~d.final]
    p = p_inseason(s.margin.values, s.gl.values, _T(s, c), s.share.values, s.sched.values, c)
    out["2020"] = dict(n=len(s), nll=_nll(p, s.y.values), brier=_brier(p, s.y.values), nll_base=_nll(s.share.values, s.y.values),
                       brier_base=_brier(s.share.values, s.y.values), mean_p=float(p.mean()), actual=float(s.y.mean()),
                       calib=_calib(p, s.y.values, [0, .1, .3, .5, .7, .9, 1.0]))
    s = d[(d.year == 1981) & (d.half == 2) & ~d.final & ~d.clinched]
    p = p_inseason(s.margin.values, s.gl.values, _T(s, c), s.share.values, s.sched.values.clip(min=1), c)
    out["1981"] = dict(n=len(s), nll=_nll(p, s.y.values), brier=_brier(p, s.y.values), mean_p=float(p.mean()),
                       actual=float(s.y.mean()), brier_base=_brier(np.full(len(s), s.y.mean()), s.y.values),
                       calib=_calib(p, s.y.values, [0, .1, .3, .6, 1.0]))
    return out


def build_report(boot: int = 100) -> str:
    fa = fit_all(boot)
    drift = check_constants(fa["constants"])
    c, fc = CONSTANTS, fa["constants"]
    fi, pe, pr = fa["inseason"], fa["persistence"], fa["priors"]
    d, y, p = fi["frame"], fi["frame"].y.values, fi["p_oos"]
    sc = sanity_checks()
    cmp_ = compare_with_pipeline()
    f = formats()
    L = []
    w = L.append

    # ---------------------------------------------------------------- header
    w("# Standings: a club's situation on any date, playoff odds, and what a win is worth\n")
    w("Working code: `research/standings.py`. Run `python3 research/standings.py` from the project root "
      "(about half a minute); it refits everything and rewrites this note, so every number below comes from the pinned raw "
      "data. Game results are Retrosheet game logs 1966-2021; divisions, final records and postseason flags are "
      "Lahman `Teams` through `sources.teams()`.\n")
    if drift:
        w("**WARNING - the CONSTANTS block in the code no longer matches a fresh fit:** " + "; ".join(drift) + "\n")
    w("Rule assumptions taken from general knowledge, not read from the data: (1) the schedule was 162 games in 1981 "
      "and 1994 (the logs only hold the games that were played); (2) clubs did not know before 12 June 1981 that the "
      "season would be split; (3) in 2020 the top two clubs of each division went through plus two more per league "
      "(the flags fit that rule and one other equally, see 1a); (4) a winter's decisions are made under the format of "
      "the season to come, except the winter before 2020, which expected the 2019 format and 162 games.\n")

    # ---------------------------------------------------------------- summary
    beta = c["b"] / 163 ** c["gamma"]
    w("## Summary\n")
    w("```\nE  = 0.423 x wd1 + 0.155 x wd2                      pre-season expectation, wins above .500 per 162\n"
      "T  = ((W - L)/2 + 118 x E/162) / (W + L + 118)       per-game edge for the rest of the season\n"
      "logit P = (logit(share) - 0.20) x sqrt(gl/sched) + 3.54 x (margin + gl x T) / (gl + 1)^0.6\n"
      "dP/dwin = 3.54 / (gl + 1)^0.6 x P x (1 - P)          leverage = dP/dwin / L(share)\n"
      "offseason: the same with margin 0, gl = sched, T = E/162;   later seasons: E x 0.68^k\n```\n")
    w(f"- One formula covers in-season and offseason dates and every format: the format enters only through `share` "
      f"(postseason places / clubs). Out of sample (fit on odd seasons, scored on even, and the reverse) log loss is "
      f"{_nll(p, y):.3f} and Brier {_brier(p, y):.3f} over {len(d):,} club-dates, against 0.321 and 0.102 for the form now in "
      "`pipeline/fit.py`. It was not fitted on 2020 and calibrates there.\n"
      f"- Before the season the formula reduces to logit P = logit(share) - 0.20 + {beta:.3f} x E; a free fit of that gives "
      f"{fi['beta_free']:.3f} (se {fi['se_beta_free']:.3f}).\n"
      f"- A club keeps {pe['phi']:.0%} of its expected edge each season (se {pe['se_phi']:.2f}); nothing measurable is left after seven.\n"
      "- Leverage (league-average club-season = 1.0) runs from about 0.2 for clubs ten games out to 2.5-3.7 for clubs "
      "at the cut line at the deadline and 3.8-5.4 on 1 September; offseason 0.25-0.4 (65 wins) to 1.1-2.0 (95-100 wins). "
      "By the time a draft pick arrives every club is within 0.1 of 1.0.\n"
      f"- Soft spots: b is known to about {fi['se_b'] / fi['b']:.0%} and the two halves of the seasons disagree on it (3.17 and "
      "4.02); clubs given 30-45% make it about three points more often than predicted; in-season leverage averages 0.93 "
      "of the yardstick rather than 1.00; payroll rank is good to about three places and seven club-seasons are too thin to rank.\n")

    # ---------------------------------------------------------------- 1
    w("## 1. `standings_on(team, date)`\n")
    w("Returns the standings page of that morning: record through the previous day (`w`, `l`, `ties`), `div_rank` "
      "and `div_size`, `games_behind_div` or `div_lead`, `wc_margin` (games ahead of or behind the last wild card), "
      "`cut_margin` (the better of the division and wild-card margins: distance from the postseason cut line under "
      "that season's format), `n_pass` (clubs still to pass) and `games_left`. It reads one row of `daily_table()`, "
      f"which holds every club on every date of every season 1966-2021 ({sc['club_dates']:,} rows, built in about three seconds).\n")
    w("Definitions. Games ahead = ((W - L) - (W' - L')) / 2. Division margin = games ahead of the best other club in "
      "the division (negative = games behind). Wild-card margin = games ahead of the club that would hold the last "
      "wild card if this club were not in the race: the division leaders are taken out first (recomputed without this "
      "club, so a division leader's wild-card margin is its cushion if it lost the lead). `games_left` = scheduled "
      "decisions minus (W + L); ties were replayed, so they do not use up schedule.\n")
    w("### 1a. Formats, worked out from the flags\n")
    w("For each season every rule of the form 'k automatic places per division + n wild cards per league' with the "
      "flagged number of qualifiers was tested against the final standings; `violations` counts clubs on the wrong "
      "side of the rule's cut line (ties at the line are not violations).\n")
    era = f.reset_index()
    era = era[(era.year >= FIRST_YEAR) & (era.year <= 2021)]
    era["key"] = list(zip(era.clubs, era.n_div, era.k_div, era.n_wc, era.split, era.no_outcome))
    era["grp"] = (era.key != era.key.shift()).cumsum()
    rows = []
    for _, g in era.groupby("grp"):
        r = g.iloc[0]
        rows.append({"seasons": f"{g.year.min()}-{g.year.max()}" if len(g) > 1 else str(g.year.min()), "clubs": r.clubs,
                     "divisions per league": r.n_div, "automatic per division": r.k_div, "wild cards per league": r.n_wc,
                     "places / clubs": f"{2 * r.spots}/{r.clubs} = {r.share:.3f}",
                     "violations": "-" if (r.split or r.no_outcome) else int(g.violations.sum()),
                     "rules that fit": "-" if (r.split or r.no_outcome) else int(g.rules_ok.max())})
    w(_md(pd.DataFrame(rows)) + "\n")
    w(f"Every season's flags are reproduced with no violations ({sc['cut_n']:,} club-seasons, "
      f"{sc['cut_violations']} on the wrong side; {len(sc['cut_ties'])} tied exactly at the line: "
      + ", ".join(f"{r.year} {r.team} {r.w}-{r.l} ({'in' if r.made else 'out'})" for r in sc["cut_ties"].itertuples()) + ").\n")
    w("### 1b. The oddities\n")
    w("| season | what the data show | treatment |\n|---|---|---|")
    w(f"| 1972 | clubs played {sc['decisions'][1972][0]}-{sc['decisions'][1972][1]} games; the first game is {sc['first_game'][1972]:%d %B} "
      f"({sc['first_game'][1971]:%d %B} the year before, {sc['first_game'][1973]:%d %B} the year after) and there is no gap after it | "
      "the games were lost before the season began, so each club's own total is its schedule |")
    w(f"| 1981 | a {sc['gap_1981_days']}-day gap in the logs; eight division flags | before the gap: ordinary full-season standings with 162 "
      f"scheduled (rule assumption 2). From the restart ({sc['split_restart']:%d %B}): `half` = 2, the race columns "
      "restart at 0-0 (`w_race`, `l_race`; `w`, `l` stay the full-season record), `games_left` = second-half games, and "
      "the four clubs leading at the stoppage are `clinched`. Check: those four plus the four second-half winners = "
      f"the eight flagged clubs ({'yes' if sc['split_flags'][0] == sc['split_flags'][1] else 'NO'}). Not used in any fit; marked `odd` |")
    w(f"| 1994 | three divisions, no flags, logs stop on {sc['last_game_1994']:%d %B} | standings under the three-division, one-wild-card "
      "rule of 1995 (the same divisions), 162 scheduled (rule assumption 1). No outcome, so not in any fit; the model is "
      "applied as fitted. Marked `odd` |")
    w(f"| 1995 | clubs played {sc['decisions'][1995][0]}-{sc['decisions'][1995][1]} | schedule = 144 (the modal club total), read from the data |")
    w(f"| 2020 | clubs played {sc['decisions'][2020][0]}-{sc['decisions'][2020][1]}; 16 of 30 clubs flagged | schedule = 60. The flags fit two rules equally - top two per division "
      f"+ 2, or division winners + 5 - and rule assumption 3 picks the first. The choice moves the cut-line margin on "
      f"{sc['fmt2020_differs']:.0%} of 2020 club-dates, by {sc['fmt2020_mean_abs']:.2f} games on average. Not in any fit; used as "
      "a test (2e). Marked `odd` |\n")
    w("### 1c. Checks against `sources.teams()`\n")
    bad = sc["records_fix_False"][1]
    w(f"- **Final records.** {sc['records_fix_True'][0]:,} club-seasons 1966-2021, none missing from the logs. With the two "
      f"corrections below: {len(sc['records_fix_True'][1])} mismatches. Straight from `sources.games()`: {len(bad)} "
      "club-seasons are off by one (" + ", ".join(f"{r.year} {r.team} {r.w}-{r.l} vs {r.w_teams}-{r.l_teams}" for r in bad.itertuples())
      + "), all from forfeits.")
    w(f"- **Forfeits** (game-log field 15, which the shared loader does not read): {len(sc['forfeits'])} games; three have a "
      "score that does not name the winner (" + ", ".join(f"{r.date:%Y-%m-%d} {r.vis} at {r.home}" for r in sc["forfeits"].itertuples()
                                                         if r.date.year in (1971, 1974, 1979)) + ").")
    w(f"- **Suspended games** (field 14): {sc['suspended']} games are logged on the day they began but were finished later "
      f"(median {sc['suspended_days_median']:.0f} day, longest {sc['suspended_days_max']} days). Counting them from the day they "
      f"ended changes {sc['club_dates_changed_by_fix']:,} of {sc['club_dates']:,} club-dates ({sc['club_dates_changed_by_fix'] / sc['club_dates']:.1%}); "
      "without the fix those mornings show a result that had not happened yet.")
    other = "; ".join(f"{r.year} {r.team} {r.w}-{r.l}: place {r.div_rank} here, {r.rank} in Lahman" for r in sc["rank_mismatch_other"].itertuples())
    w(f"- **Division place.** {sc['rank_n']:,} club-seasons 1969-2020 outside 1981: {sc['rank_mismatch']} differ from Lahman's "
      f"`rank`. {sc['rank_mismatch_tied']} are ties in games behind that Lahman breaks and this table does not (ties share a "
      f"place). The rest: {other or 'none'}. In 1981 Lahman's `rank` is the full-season place; the table's final 1981 rows "
      "are second-half places.")
    w(f"- **Games left.** Schedule-based `games_left` differs from the games the club actually went on to play on "
      f"{sc['gl_differs']:.1%} of club-dates in normal seasons (rain-outs never made up, tie-break games), almost always by "
      f"one. Before the stoppages of 1981 and 1994 the gap averages {sc['gl_strike_mean_gap']:.0f} games: counting games "
      "actually played afterwards would tell the model about the strike.")
    w(f"- **Against `pipeline/standings.py`** ({cmp_['n']:,} random club-dates): same record on {cmp_['record_same']:.1%} "
      f"(forfeits and suspended games), same place on {cmp_['place_same']:.1%}. In normal seasons `games_left` agrees on "
      f"{cmp_['gl_same_normal']:.1%} (the pipeline counts games actually played later, ties included) and the cut-line margin on "
      f"{cmp_['margin_same_normal']:.1%}: the pipeline keeps a division leader's own runner-up in the wild-card pool, so a leader "
      "one game up on a strong second-place club is shown one game from elimination when it would still be the wild card. "
      f"In 1981, 1994 and 2020 ({cmp_['n_odd']} sampled) games left differ by {cmp_['gl_mean_abs_odd']:.0f} on average, and the "
      f"pipeline gives 2020 no wild cards (margins differ by {cmp_['margin_mean_abs_2020']:.1f} games on average).\n")

    # ---------------------------------------------------------------- 2
    w("## 2. In-season playoff probability\n")
    w("### 2a. The club's talent: record regressed to the pre-season expectation\n")
    w("```\nE = beta1 x wd1 + beta2 x wd2            expected wins above .500 per 162, from the last two seasons\n"
      "                                        (wd = (pct - .5) x 162; a short season is shrunk, see below)\n"
      "T = (W - L)/2 + k x E/162\n    -----------------------             per-game edge for the rest of this season\n            W + L + k\n```\n")
    w(f"| constant | fitted | shipped | fitted on |\n|---|---|---|---|\n"
      f"| beta1 | {fc['beta1']:.3f} | {c['beta1']} | next season's win differential on the last two; {pr['n_next']:,} club-seasons, R2 {pr['r2_next']:.3f}, residual sd {pr['resid_sd_next']:.1f} wins |\n"
      f"| beta2 | {fc['beta2']:.3f} | {c['beta2']} | same regression |\n"
      f"| exp1 | {fc['exp1']:.1f} | {c['exp1']} | mean first season of the {pr['n_new']} expansion clubs (sd {pr['new_sd']:.1f}) |\n"
      f"| k | {fc['k']:.0f} | {c['k']:.0f} | rest-of-season winning percentage on T, every club-date, weighted by games left; R2 {pr['r2_ros_k']:.3f} "
      f"(flat: {', '.join(f'k={a} {b:.3f}' for a, b in pr['k_profile'].items())}) |\n"
      f"| k0 | {fc['k0']:.0f} | {c['k0']:.0f} | the same with no pre-season expectation (R2 {pr['r2_ros_k0']:.3f}); used only to shrink short seasons |\n"
      f"| sd_E | {fc['sd_E']:.2f} | {c['sd_E']} | standard deviation of E over club-seasons 1969-2020 |\n")
    w(f"Short seasons: a record over g games counts [g/(g+k0)] / [162/(162+k0)] of a full one (0.66 for 2020, 0.89 for 1994, "
      f"0.87 for 1981). The data neither support nor reject this: over the {pr['short_n']} club-seasons that follow 1981, 1994 and "
      f"2020 the error of E is {pr['short_rmse_shrunk']:.2f} wins with the shrink and {pr['short_rmse_raw']:.2f} without. It is "
      "kept on principle and matters only for the winters after those seasons.\n")
    w("Does anything else known before the season clearly help? Out-of-sample error of next season's win differential "
      "(fit on odd seasons, scored on even, and the reverse):\n")
    w(_md(pr["alternatives"], {"rmse_out_of_sample": "{:.2f}"}) + "\n")
    w("Run-based records help by about 0.1 wins of error; not enough to carry a second number per club-season.\n")
    w("### 2b. The model\n")
    w("```\nlogit P = (logit(share) + a) x sqrt(gl / sched)  +  b x (margin + gl x T) / (gl + 1)^gamma\n```\n")
    w("`margin` = games ahead of (+) or behind (-) the cut line that morning; `gl` = scheduled games left; `sched` = "
      "the schedule; `share` = postseason places / clubs that season; `T` from 2a. Reading: `margin + gl x T` is where the "
      "club expects to finish against a cut line that plays .500 from here; it is divided by the spread of what can "
      "still happen, which grows a little faster than the square root of games left because the club's true quality is "
      "itself uncertain. The first term is the cut line's own drift: with every game still to play an average club's "
      "chance is just under the format's share, and the term dies away as the season runs out.\n")
    w(f"| constant | fitted | se (season bootstrap) | shipped | how |\n|---|---|---|---|---|\n"
      f"| a | {fi['a']:.3f} | {fi['se_a']:.3f} | {c['a']} | Opening-Day rows only (one per club-season), so that the formula is calibrated before a game is played |\n"
      f"| b | {fi['b']:.3f} | {fi['se_b']:.3f} | {c['b']} | every club on every date, a held |\n"
      f"| gamma | - | - | {c['gamma']} | grid, see below |\n")
    w(f"Fit rows: {len(d):,} club-dates, {d.year.nunique()} seasons (1969-2020 without 1981, 1994, 2020). Halves: odd seasons "
      f"a {fi['halves']['odd'][0]:.3f}, b {fi['halves']['odd'][1]:.2f}; even seasons a {fi['halves']['even'][0]:.3f}, b {fi['halves']['even'][1]:.2f}. "
      f"The two halves disagree on b by more than the bootstrap error suggests (about two standard errors each way); "
      f"predictions made with one half's constants still calibrate on the other (2c). Left free in season, a comes out at "
      f"{fi['a_free']:.3f} (se {fi['se_a_free']:.3f}) and log loss improves by {fi['nll_pinned_in'] - fi['nll_free_in']:.4f}; pinning it "
      "costs that much and buys a formula that is right on Opening Day and joins the offseason model without a step.\n")
    w("gamma, and why not a square root. `b by stage` refits b alone inside five bands of games left (0-19, 20-49, 50-89, "
      "90-129, 130+); the right exponent is the one where it does not trend.\n")
    w(_md(fi["profile"], {"gamma": "{:.2f}", "nll_out_of_sample": "{:.5f}", "brier_out_of_sample": "{:.5f}"}) + "\n")
    w("What each ingredient is worth (log loss and Brier score out of sample: fit on odd seasons, scored on even, and the reverse):\n")
    w(_md(fi["alternatives"], {"nll": "{:.4f}", "brier": "{:.4f}"}) + "\n")
    w("The pre-season expectation is the big gain. Clubs still to pass, the second route and separate slopes add "
      "nothing. Run differential in place of the record is worth another 1% of log loss; left out so that the answer "
      "key rests on the record the question shows.\n")
    w("### 2c. Calibration, out of sample\n")
    w("Each season is predicted with constants fitted on the other half of the seasons (odd/even).\n")
    dec = pd.qcut(p, 10, labels=False)
    t = pd.DataFrame({"p": p, "y": y, "decile": dec + 1}).groupby("decile").agg(
        club_dates=("y", "size"), lowest=("p", "min"), highest=("p", "max"), predicted=("p", "mean"), actual=("y", "mean")).reset_index()
    w(_md(t, {"lowest": "{:.4f}", "highest": "{:.4f}", "predicted": "{:.4f}", "actual": "{:.4f}"}) + "\n")
    w(_md(_calib(p, y, [0, .02, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, .95, .98, 1])) + "\n")
    w(f"Overall: log loss {_nll(p, y):.4f}, Brier {_brier(p, y):.4f}. The middle runs two to four points low "
      "(predicted 0.35, actual 0.39) and the top one to two points high; 2d shows where.\n")
    w("### 2d. Fit quality by era and by stage of the season\n")
    w(_md(_era_table(d, p, d.n_wc.values, ERAS)) + "\n")
    stage = pd.cut(d.gl, [-1, 14, 44, 75, 120, 163]).astype(str).values
    order = pd.unique(stage[np.argsort(-d.gl.values)])
    et = _era_table(d, p, stage, [(s, f"games left {s}") for s in order])
    w(_md(et.drop(columns=["seasons"])) + "\n")
    rows = []
    for s_ in order:
        m = stage == s_
        cal = _calib(p[m], y[m], [0, .05, .15, .3, .45, .6, .75, .9, 1])
        rows.append(dict({"games left": s_}, **{r["predicted range"]: f"{r.predicted:.3f} / {r.actual:.3f}" for _, r in cal.iterrows()}))
    w("Predicted / actual by stage:\n")
    w(_md(pd.DataFrame(rows)) + "\n")
    w("Two things to know. Before mid-season the model is about one point low on average: it measures every club against "
      "the current leader and also charges the full drift of the cut line, which double-counts a little while the "
      "standings are still mostly luck. And clubs given 30-45% make it about three points more often than that at every "
      "stage; an asymmetric slope (one for clubs above the line, one for clubs below) does not remove it. Elsewhere the "
      "bands are within a point or two from mid-season on. Neither matters much to leverage, which moves by under 3% for "
      "a three-point error in P.\n")
    w("### 2e. The odd seasons as tests\n")
    ot = odd_season_tests(c)
    t20, t81 = ot["2020"], ot["1981"]
    w(f"**2020** was not in the fit and has a format and a schedule the fit never saw; the formula takes them through "
      f"`share` = 16/30 and `sched` = 60. {t20['n']:,} club-dates: mean predicted {t20['mean_p']:.3f}, actual {t20['actual']:.3f}; "
      f"Brier {t20['brier']:.3f} (base rate {t20['brier_base']:.3f}); log loss {t20['nll']:.3f} (base rate {t20['nll_base']:.3f}).\n")
    w(_md(t20["calib"]) + "\n")
    w(f"**1981, second half** (clubs not already in; {t81['n']:,} club-dates, one season, 22 clubs): mean predicted "
      f"{t81['mean_p']:.3f}, actual {t81['actual']:.3f}; Brier {t81['brier']:.3f} against {t81['brier_base']:.3f} for the base rate. "
      "The model is low here because `share` does not know that the first-half winners had left the field. One season "
      "cannot fix that; 1981 in-season moves are best left out or shown without a grade for the club's situation.\n")
    w("**1994** has no outcome to test against.\n")

    # ---------------------------------------------------------------- 3
    w("## 3. Offseason\n")
    beta = c["b"] * 162 / 163 ** c["gamma"] / 162
    w("Before a season starts the in-season formula has margin 0, every game left and T = E/162, which leaves\n")
    w(f"```\nlogit P = logit(share) + a + beta x E        beta = b / 163^gamma = {beta:.4f} per expected win (162-game season)\n```\n")
    w(f"A free logistic fit of the same data (Opening-Day rows: {int((d.day == 0).sum()):,} club-seasons) gives a = {fi['a']:.3f} "
      f"(se {fi['se_a']:.3f}), which is where the shipped a comes from, and beta = {fi['beta_free']:.4f} (se {fi['se_beta_free']:.4f}). "
      "The in-season slope b, fitted on rows of which Opening Day is half of one percent, implies the same beta to "
      "within a fifth of its standard error, so one set of constants serves both and the odds do not jump on Opening Day.\n")
    o = offseason_eval(c)
    d0 = (d.day.values == 0)
    w("Calibration (club-seasons; `predicted` uses constants fitted on the other half of the seasons):\n")
    w(_md(_calib(p[d0], y[d0], [0, .05, .1, .15, .2, .3, .4, .5, 1]).rename(columns={"club_dates": "club_seasons"})) + "\n")
    w(_md(_era_table(d[d0], p[d0], d.n_wc.values[d0], ERAS).rename(columns={"club_dates": "club_seasons"})) + "\n")
    w("The record explains about an eighth of the log loss before the season, against 40-47% over the whole season: most of "
      "what decides a race is not known in the winter.\n")
    w("### 3a. How fast a club's edge fades\n")
    w(f"Slope of the win differential h seasons later on (i) this season's win differential and (ii) the expectation E "
      f"held before a season (h = 0 is that season). Standard errors from resampling seasons. `phi_power` = phi^h with "
      f"phi = {pe['phi']:.3f} (se {pe['se_phi']:.3f}), fitted over h = 1..6.\n")
    w(_md(pe["table"]) + "\n")
    w(f"So a club keeps half of this season's edge next season, a third the season after, an eighth after four, and "
      f"nothing measurable after seven. By era phi is {pe['phi_by_era']['1969-1993']:.2f} (1969-93) and "
      f"{pe['phi_by_era']['1994-2020']:.2f} (1994-2020); the slopes at 8-10 seasons sit a little above phi^h (about 0.08 "
      "against 0.03), a hint of a permanent part that the errors do not let one pin down.\n")
    w("**Use.** Edge k seasons after the one E describes: `E x phi^k`. From an in-season date the current season's edge "
      "is 162 x T and the same fade applies. By then the club will have a new expectation; today it is only known to "
      "centre on E x phi^k with spread sd_E x sqrt(1 - phi^2k), so `p_future` and `lev_future` average the Opening-Day "
      "formula over that spread. Check, predicted / actual by quarter of predicted probability:\n")
    w(_md(future_calibration(c)) + "\n")
    w("Five seasons out the forecast is no better than the base rate.\n")

    # ---------------------------------------------------------------- 4
    w("## 4. Win leverage\n")
    w("```\nin season      dP/dwin = b / (gl + 1)^gamma x P x (1 - P)\noffseason      dP/dwin = beta x P x (1 - P)                   (the same expression at gl = sched)\n"
      "future season  the offseason expression averaged over the spread of the club's edge by then (lev_future)\n"
      "leverage       = dP/dwin / L(share),   L(share) = the offseason expression averaged over E ~ N(0, sd_E)\n```\n")
    w("One additional win is a loss turned into a win: one game of margin, whether banked or expected. `L(share)` is the "
      "league-average club-season under that format:\n")
    rows = []
    for lab, sh, sch in (("2/12 (1969-76)", 2 / 12, 162), ("2/13 (1977-92)", 2 / 13, 162), ("2/14 (1993)", 2 / 14, 162),
                         ("4/14 (1994-97)", 4 / 14, 162), ("4/15 (1998-2011)", 4 / 15, 162), ("5/15 (2012-19)", 5 / 15, 162),
                         ("8/15, 60 games (2020 in season)", 8 / 15, 60)):
        emp = o[np.isclose(o.share, sh)].lev.mean() if sch == 162 else np.nan
        rows.append({"places per league (seasons)": lab, "L(share)": lev_average(sh, sch, c), "mean over that era's actual clubs": emp})
    w(_md(pd.DataFrame(rows), {"L(share)": "{:.4f}", "mean over that era's actual clubs": "{:.4f}"}) + "\n")
    lc = leverage_checks(fi, c)
    w("Two checks on the level. First, with no model at all: the chance that one win changes the outcome is the density "
      "of final margins at the cut line, estimated as the share of club-seasons finishing within w games of it divided by "
      "the width of that window.\n")
    w(_md(lc["density"], {"model: mean in-season leverage": "{:.4f}", "model: league-average yardstick": "{:.4f}"}) + "\n")
    w("Second, the average leverage of all clubs should not depend on the date (what is gained by clubs in a race is lost "
      "by clubs out of it). Mean leverage of every club-date, as a multiple of L(share):\n")
    w(_md(lc["flat"]) + "\n")
    w(f"The average is {lc['overall_mean_multiple']:.2f} rather than 1.00 and sags in the last ten games (a logistic curve "
      "is a poor fit to races that are nearly settled). In-season leverage is therefore about 7% low against offseason "
      f"leverage, roughly one and a half standard errors of b ({fi['se_b'] / fi['b']:.1%}). It is left uncorrected and reported here.\n")
    w("### 4a. Typical values\n")
    w("`P` = chance of the postseason, `x` = leverage (league-average club-season = 1.0), under three formats. In-season "
      "rows use the average talent of clubs actually found in that spot (a club five up at the deadline is, on average, "
      "a good club).\n")
    stab = scenario_table(d, c)
    w(_md(stab, {"typical talent (wins/162)": "{:+.1f}", **{k: "{:.2f}" for k in stab.columns if k.startswith(("P ", "x "))}}) + "\n")
    w("Leverage peaks near even odds: about 3.5 times average at the deadline in the two-division era and 2.5 with two "
      "wild cards, 3.8 to 5.4 times on 1 September. Clubs ten up or ten back are at 0.2-0.6. More places flatten the "
      "curve: a win is worth less to the best clubs and more to the middle. The pipeline's multiplier "
      "(0.5 + 0.5 x leverage, capped at 2.5) reaches its cap at a leverage of 4, so the cap binds only for clubs near "
      "the line from late August on.\n")
    w("### 4b. Future seasons (what matters for draft picks and long contracts)\n")
    w("Share 4/15 (1998-2011). `leverage` uses `lev_future`; `shortcut` = 1 + (today's leverage - 1) x phi^k.\n")
    ft = fade_table(c)
    w(_md(ft, {k: "{:.2f}" for k in ft.columns if k != "seasons ahead"}) + "\n")
    err = max(np.abs(ft["95: leverage"] - ft["95: shortcut"]).max(), np.abs(ft["65: leverage"] - ft["65: shortcut"]).max())
    w(f"The shortcut is within {err:.2f} of the full calculation. Three seasons out a 95-win club is at about 1.15 and a "
      "65-win club at 0.8; by the time a draft pick reaches the majors (four seasons or more) every club is within 0.1 of "
      "1.0. A club's place in the standings on draft day says almost nothing about what the pick's wins will be worth.\n")
    w("For a move worth several wins use the difference P(margin + wins) - P(margin) rather than wins x dP/dwin: the curve "
      "bends within the size of a large acquisition.\n")

    # ---------------------------------------------------------------- 5
    w("## 5. Payroll rank (Lahman salaries, 1985-2016)\n")
    pt = payroll_table()
    both = pt[pt.rank_br.notna()]
    dr = (both["rank"] - both.rank_br).abs()
    yr = pt.groupby("year").agg(clubs=("team", "size"), players_min=("players", "min"), players_median=("players", "median"),
                                coverage_min=("coverage", "min"), coverage_median=("coverage", "median"), thin=("thin", "sum")).reset_index()
    w(f"`payroll_table()`: payroll = sum of the club's salary rows; rank 1 = highest. Every one of the {len(pt)} club-seasons "
      f"1985-2016 has rows, but not all are whole. `coverage` = share of the club's player-games played by men with a salary "
      f"row for it (median {pt.coverage.median():.2f}; a row set taken around Opening Day cannot cover later call-ups). "
      f"`thin` = fewer than 70% of that season's median number of rows, or coverage under 0.60: {int(pt.thin.sum())} club-seasons, "
      "listed below, where the total is missing real money and the rank should not be shown.\n")
    w(_md(pt[pt.thin][["year", "team", "players", "median_players", "coverage", "payroll", "rank", "rank_br"]],
          {"coverage": "{:.2f}", "payroll": "{:,.0f}", "median_players": "{:.0f}", "rank_br": "{:.0f}"}) + "\n")
    w(f"Second source: Baseball-Reference salaries on the stint file, summed over players whose first stint was with the "
      f"club. Ranks agree exactly for {(dr == 0).mean():.0%} of club-seasons, within one place for {(dr <= 1).mean():.0%}, within "
      f"three for {(dr <= 3).mean():.0%} (worst {int(dr.max())}; that source is patchier and holds placeholder amounts); yearly rank correlation "
      f"{both.groupby('year').apply(lambda g: g['rank'].corr(g.rank_br, method='spearman')).min():.2f} to "
      f"{both.groupby('year').apply(lambda g: g['rank'].corr(g.rank_br, method='spearman')).max():.2f}. Good enough for "
      "'top five', 'middle', 'bottom five'; not for an exact place.\n")
    w(_md(yr, {"players_median": "{:.0f}", "coverage_min": "{:.2f}", "coverage_median": "{:.2f}"}) + "\n")
    w("Knowable when: the rows are salaries for that season with the club the player opened it with (95.6% match the "
      "first stint of the season). So season y's rank is known from Opening Day of y; a winter decision before season y "
      "may use only y-1 (`payroll_rank_on`).\n")

    # ---------------------------------------------------------------- 6
    w("## 6. Table design for the build step\n")
    w("One table, one row per (season, club, date), 1969-2020: about 250,000 rows, built by `daily_table()` in about three "
      "seconds from the game logs and `sources.teams()`. Key = (team, date); a lookup is one dictionary hit. Columns to "
      "store: `w l t gl sched half w_race l_race div_rank div_size first_margin div_margin wc_margin margin n_pass "
      "clinched k_div n_wc share`, plus the derived `E T p lev leverage` (five vectorised lines from the functions "
      "here). A date with no row is offseason: take the last completed season from `club_seasons()` (`wd1 dec1 wd2 "
      "dec2`, followed by franchise code so that moves and renames carry over), then `expected_edge`, `p_offseason`, "
      "`lev_offseason`, and `p_future` / `lev_future` for later seasons. `payroll_table()` is a third small table keyed "
      "(season, club).\n")
    w("Season boundaries: rows run from the morning of the season's first game to the morning after its last; the first "
      "is 0-0 for every club and the last is the final standings. The strike gap of 1981 has rows (frozen standings).\n")

    # ---------------------------------------------------------------- 7
    w("## 7. What each input leans on\n")
    w("- **Record, place, margins**: games whose result was known before the date (suspended games count from the day "
      "they ended). No later information.\n"
      "- **Games left**: the schedule minus decisions so far. The schedule length is the modal club total of that season "
      "(a later fact, but it equals what was announced before the season) except 1981 and 1994, where it is assumed.\n"
      "- **Format (`share`, `k_div`, `n_wc`)**: read from who qualified at the end of that same season, so it is a later "
      "record standing in for a rule that was public beforehand. That it was public before the date is rule assumption 4 "
      "(and 2 for 1981); the data cannot confirm when a format was announced.\n"
      "- **E**: final records of the two completed seasons before the date.\n"
      "- **T**: E and the record to date.\n"
      "- **Constants**: fitted on all clubs, 1969-2020, including the seasons the game asks about. A question from 1975 "
      "is graded with constants that saw 1975-2020. With 49 seasons no single one moves a constant by more than a "
      "fraction of its error, but it is not a strict walk-forward fit.\n"
      "- **Payroll rank**: season y's Opening-Day salaries; usable in season y, and in the winter after it.\n")
    alt = fi["alternatives"]
    alt_ship = alt[alt.model.str.contains("a free")].iloc[0]
    alt_runs = alt[alt.model.str.contains("runs scored")].iloc[0]
    tail = float(pe["table"][pe["table"].seasons_ahead >= 8].slope_on_E.mean())
    E95 = (c["beta1"] + c["beta2"]) * 14
    e = E95 * tail + c["sd_E"] * np.sqrt(1 - tail ** 2) * _GH_X
    tail_lev = float((lev_offseason(e, 4 / 15, 162, c) * _GH_W).sum()) / lev_average(4 / 15, 162, c)
    tail_phi = lev_future(E95, 8, 4 / 15, 162, c) / lev_average(4 / 15, 162, c)
    w("## 8. Where it is soft, and the options\n")
    w(f"- **b ({fi['b']:.2f}, se {fi['se_b']:.2f}; halves {fi['halves']['odd'][1]:.2f} and {fi['halves']['even'][1]:.2f}).** Every leverage "
      "scales with b, so all of them carry about 5%. Option: show leverage in bands (under 0.5, 0.5-1.5, 1.5-3, over 3) "
      "rather than to a decimal; no verdict should turn on a 5% change in it.\n"
      "- **In-season leverage averages 0.93 of the yardstick.** Options: leave it (shipped), or divide in-season leverage "
      "by 0.93 so that both parts of the year average 1.0.\n"
      "- **The 30-45% band is three points low.** Options: leave it (leverage is barely affected), or show playoff odds "
      "rounded to the nearest 5%.\n"
      f"- **Run differential** would cut log loss by another 1% ({alt_ship.nll:.3f} to {alt_runs.nll:.3f}). Option: use the "
      f"runs-based record in T (`_T(..., use='pyth')`; a and b refit to {alt_runs.coefficients}); runs scored and allowed "
      "to date are already in the table.\n"
      "- **1981 second half, 1994, 2020.** One season each, and 1994 has no outcome. Option taken by the project already: "
      "no in-season questions from them. The table still gives a correct standings line for display.\n"
      f"- **Edge beyond six seasons.** Slopes of 0.05-0.10 with errors of 0.05, where phi^k says 0.02-0.05. For a 95-win "
      f"club eight seasons out that is a leverage of {tail_lev:.2f} instead of {tail_phi:.2f} (share 4/15).\n"
      "- **Payroll rank.** Good to about three places against a second source. Option: show thirds (top, middle, bottom) "
      "and nothing for the seven thin club-seasons.\n")
    w("## 9. Problems found in shared code (not edited)\n")
    w("- `sources.games()` reads 8 of the 161 log fields and drops field 14 (completion of a suspended game) and field 15 "
      "(forfeit). Six final records are wrong by one and 1.8% of club-dates show a result early. `club_games()` here "
      "re-reads the two fields from the raw logs.\n"
      "- `pipeline/standings.py`: games left counts games actually played after the date; 2020 is given no wild cards and "
      "1981 full-season standings throughout; a division leader's wild-card margin is measured with its own runner-up "
      "still in the pool (section 1c).\n"
      "- `pipeline/fit.py` in-season form: log loss 0.321 out of sample against 0.295 here (2b); its intercept does not "
      "move with games left, so a club level with the cut line is given the same odds in April and in September.\n")
    return "\n".join(L)


def main() -> None:
    import time
    t0 = time.time()
    text = build_report()
    out = Path(__file__).resolve().with_suffix(".md")
    out.write_text(text + "\n")
    print(f"wrote {out} ({len(text.splitlines())} lines) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
