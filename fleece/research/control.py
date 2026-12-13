"""TOPIC "control": years of club control for traded players, service time, and what
controlled seasons cost.

Run from the project root:   python3 research/control.py
Re-runnable end to end (about 15 seconds); it rewrites research/control.md. Nothing here is
imported by the pipeline; the functions are prototypes to be lifted into it, and importing this
module computes nothing.

Entry points:
  service_frame()                  estimated service for every player-season (credit, before, after)
  service_entering(pids, seasons)  estimated service entering a season, from completed seasons only
  control_years(pid, date, ...)    (seasons of control after the reference season, basis)
  classify_control(frame)          the same for a frame of moves
  pre_trade_stints(...)            which stints of the season came before an in-season move
  salary_shares()                  salary as a share of the market rate, by service class
  fitted_constants()               every fitted constant as one dict

Rule assumptions (collective-bargaining rules, general knowledge, NOT read from the data;
each is tested against the data where the data can see it, see control.md):
  * a year of service = 172 days on a major-league roster or injured list; a season has ~183
  * six years of service -> free agency, from the 1976-77 offseason on
  * salary arbitration at three years of service (two years before the 1987 season)
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import metric, sources  # noqa: E402

FIRST_YEAR, LAST_YEAR = 1969, 2020

# ----------------------------------------------------------------------------------------
# Fitted / chosen constants.  Everything a caller needs is in this block.
# ----------------------------------------------------------------------------------------
SERVICE_PARAMS = dict(
    year_days=172,        # days that make one year of service (rule)
    c_pa=0.15,            # non-pitchers: share of club games he plays while on the roster = c_pa x PA/G ...
    r_min=0.30,           # ... floored here (bench / defensive replacement)
    r_max=0.80,           # ... capped here (never binds at c_pa = 0.15; kept for clarity)
    w_start=6.0,          # pitchers: roster-days proxy per start
    w_relief=3.5,         # pitchers: roster-days proxy per relief appearance
    theta_pit=0.85,       # pitchers: share of club game-days at which the whole window is credited
    full_at=1.0,          # a roster share at or above this is rounded up to the whole window (1.0 = off)
    k_established=2.5,    # prior service at/above which any season with a game is credited in full
    k_est_prev=99.0,      # (OFF - tested, no net gain) ... or this much service AND an everyday regular the
    reg_hit=0.70,         #     season before, everyday = this share of the club's games (non-pitchers),
    reg_gs=0.15,          #     this many starts per club game (24 per 162), or
    reg_rel=0.30,         #     this many relief games per club game (49 per 162)
    k_gap=4.0,            # prior service at/above which a wholly missed season is credited (injured list) ...
    k_gap_prev=0.0,       # ... or prior service at/above this AND ...
    gap_prev_credit=0.8,  # ... credited at least this much the season before
    fa_years=6.0,         # service needed for free agency (rule)
    fa_tol=0.05,          # tolerance on service thresholds (about 9 days): players the estimate puts at
                          # 5.95-5.99 file for free agency at the same rate as those at exactly 6.0
)
ARB_YEARS = 3.0                 # service for salary arbitration (rule) ...
ARB_YEARS_PRE1987 = 2.0         # ... two years through the 1986 season (rule; the salary data agree, see s4)
FREE_AGENCY_START = pd.Timestamp("1976-11-01")   # first offseason with six-year free agency
RESERVE_VALUE_SEASONS = 6       # seasons to value for a reserve-era acquisition (see control.md s2)
FA_CONTRACT_CAP = 3             # cap on seasons-after-this-one inferred from the next Fg (see s3)


# ----------------------------------------------------------------------------------------
# Season calendars
# ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def season_calendar() -> pd.DataFrame:
    """One row per season: start/end (median club's first and last game, so one-off overseas
    openers and tie-break games do not stretch the season), days, club games.
    Seasons outside the game logs (before 1966, after 2021) get a default calendar."""
    g = sources.games()
    long = pd.concat([g[["year", "vis", "date"]].rename(columns={"vis": "team"}),
                      g[["year", "home", "date"]].rename(columns={"home": "team"})])
    per = long.groupby(["year", "team"]).date.agg(first="min", last="max", n="size").reset_index()
    cal = per.groupby("year").agg(start=("first", "median"), end=("last", "median"), team_games=("n", "median"))
    cal["start"] = cal.start.dt.normalize()
    cal["end"] = cal.end.dt.normalize()
    rows = []
    for y in range(1940, 2031):
        if y in cal.index:
            r = cal.loc[y]
            rows.append((y, r.start, r.end, float(r.team_games), True))
        else:   # default calendar: assumption, flagged
            rows.append((y, pd.Timestamp(y, 4, 8 if y < 1998 else 1), pd.Timestamp(y, 10, 1),
                         154.0 if y < 1961 else 162.0, False))
    out = pd.DataFrame(rows, columns=["year", "start", "end", "team_games", "from_gamelogs"]).set_index("year")
    out["days"] = (out.end - out.start).dt.days + 1
    return out


@functools.lru_cache(maxsize=None)
def team_game_dates() -> dict:
    """(year, team) -> sorted numpy array of that club's game dates (regular season)."""
    g = sources.games()
    long = pd.concat([g[["year", "vis", "date"]].rename(columns={"vis": "team"}),
                      g[["year", "home", "date"]].rename(columns={"home": "team"})])
    return {k: np.sort(v.values) for k, v in long.groupby(["year", "team"]).date}


def season_of(date: pd.Timestamp) -> tuple[int, bool]:
    """The 'reference season' of a date and whether the date falls inside it.

    In season (first game .. last regular-season game): that season, True.
    After the last game through 31 December: NEXT season, False.  January .. opening day: that
    calendar year's season, False."""
    cal = season_calendar()
    y = date.year
    c = cal.loc[y]
    if date < c.start:
        return y, False
    if date <= c.end:
        return y, True
    return y + 1, False


# ----------------------------------------------------------------------------------------
# 1. Service-time estimator
# ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def player_season_games() -> pd.DataFrame:
    """pid, year, g, gs_p, pa, ipouts, is_pitcher for every player-season (from the stint file)."""
    s = metric.player_seasons()[["pid", "year", "g", "gs_p", "pa", "ipouts", "is_pitcher"]].copy()
    return s


def roster_share(g, gs_p, pa, is_pitcher, team_games, prm=SERVICE_PARAMS):
    """Games-based proxy for the share of a window a player was on the active roster, in [0, 1].

    Non-pitchers: games / (club games x r), where r is the share of club games a man of his usage
    appears in while on the roster: r = clip(c_pa x PA per game, r_min, r_max) - an everyday player
    (4 PA a game) plays ~90% of the games, a bench player (2 PA a game) under half.
    Pitchers: (w_start x starts + w_relief x relief games) / club games / theta_pit."""
    g = np.asarray(g, float)
    gs = np.asarray(gs_p, float)
    pa = np.asarray(pa, float)
    tg = np.maximum(np.asarray(team_games, float), 1.0)
    r = np.clip(prm["c_pa"] * pa / np.maximum(g, 1.0), prm["r_min"], prm["r_max"])
    hit = g / (tg * r)
    pit = (prm["w_start"] * gs + prm["w_relief"] * np.maximum(g - gs, 0)) / tg / prm["theta_pit"]
    sh = np.clip(np.where(np.asarray(is_pitcher, bool), pit, hit), 0.0, 1.0)
    return np.where(sh >= prm["full_at"], 1.0, sh)


def _season_credit(first_season, window_frac, share, prior, prev_regular, prm):
    """Credit for one completed season in which he played.  window_frac = service-year share
    available from his debut to the end of the season (1 after the debut season).
    A man with k_established years, or with k_est_prev years who was an everyday regular the season
    before, is presumed hurt rather than demoted when he plays little, and gets the whole season."""
    est = (prior >= prm["k_established"]) | ((prior >= prm["k_est_prev"]) & prev_regular)
    return np.where(first_season, window_frac * share, np.where(est, 1.0, share))


def everyday(g, gs_p, is_pitcher, team_games, prm=SERVICE_PARAMS):
    """An everyday regular that season: reg_hit of the club's games, or a pitcher with reg_gs starts
    / reg_rel relief games per club game."""
    g = np.asarray(g, float)
    gs = np.asarray(gs_p, float)
    tg = np.maximum(np.asarray(team_games, float), 1.0)
    return np.where(np.asarray(is_pitcher, bool), (gs >= prm["reg_gs"] * tg) | ((g - gs) >= prm["reg_rel"] * tg),
                    g >= prm["reg_hit"] * tg)


@functools.lru_cache(maxsize=None)
def _base_grid() -> pd.DataFrame:
    """Parameter-free part of the estimator: one row per player-season from the debut season to his
    last season in the file, INCLUDING wholly missed seasons (g = 0)."""
    cal = season_calendar()
    ppl = sources.people()[["pid", "debut"]].dropna()
    s = player_season_games().merge(ppl, on="pid", how="inner")
    s = s[s.year >= s.debut.dt.year].copy()        # guard against data oddities
    span = s.groupby("pid").year.agg(["min", "max"])
    grid = pd.DataFrame({"pid": np.repeat(span.index.values, (span["max"] - span["min"] + 1).values)})
    grid["year"] = grid.groupby("pid").cumcount() + grid.pid.map(span["min"])
    s = grid.merge(s.drop(columns="debut"), on=["pid", "year"], how="left")
    s["debut"] = s.pid.map(ppl.set_index("pid").debut)
    for c in ("g", "gs_p", "pa", "ipouts"):
        s[c] = s[c].fillna(0.0)
    s["is_pitcher"] = s.is_pitcher.fillna(False).astype(bool)
    s["missed"] = s.g <= 0
    c = cal.reindex(s.year.values)
    s["season_days"] = c.days.values
    s["team_games"] = c.team_games.values
    s["first_season"] = s.year.values == s.debut.dt.year.values
    days_left = (c.end.values - np.maximum(s.debut.values, c.start.values)).astype("timedelta64[D]").astype(float) + 1
    s["days_left"] = np.clip(days_left, 0, None)
    s = s.sort_values(["pid", "year"]).reset_index(drop=True)
    s["k"] = s.groupby("pid").cumcount()
    return s


def debut_window(days_left, season_days, prm=SERVICE_PARAMS):
    """Share of a service year available from the debut date to the end of the season.
    A full year is 172 days; in a shortened season (1972, 1994, 1995, 2020) the whole schedule counts as one."""
    season_days = np.asarray(season_days, float)
    full = np.where(season_days >= prm["year_days"], float(prm["year_days"]), season_days * prm["year_days"] / 183.0)
    return np.clip(np.asarray(days_left, float) / full, 0.0, 1.0)


@functools.lru_cache(maxsize=64)
def _service_frame(key: tuple = None) -> pd.DataFrame:
    prm = dict(key) if key else SERVICE_PARAMS
    s = _base_grid()
    first = s.first_season.values
    window = np.where(first, debut_window(s.days_left.values, s.season_days.values, prm), 1.0)
    # club games inside the window (proportional to days)
    win_games = np.where(first, s.team_games.values * np.clip(s.days_left.values / s.season_days.values, 0.02, 1),
                         s.team_games.values)
    share = roster_share(s.g.values, s.gs_p.values, s.pa.values, s.is_pitcher.values, win_games, prm)
    missed = s.missed.values
    # sequential pass over career-season index (credit depends on service already banked)
    k = s.k.values
    order = np.argsort(k, kind="stable")
    bounds = np.searchsorted(k[order], np.arange(k.max() + 2))
    codes = pd.factorize(s.pid.values)[0]
    acc = np.zeros(codes.max() + 1)
    credit = np.zeros(len(s))
    before = np.zeros(len(s))
    regular = everyday(s.g.values, s.gs_p.values, s.is_pitcher.values, s.team_games.values, prm)
    last_credit = np.zeros(codes.max() + 1)
    last_regular = np.zeros(codes.max() + 1, bool)
    for i in range(k.max() + 1):
        rows = order[bounds[i]:bounds[i + 1]]
        cd = codes[rows]
        prior = acc[cd]
        cr = _season_credit(first[rows], window[rows], share[rows], prior, last_regular[cd], prm)
        # a wholly missed season counts (injured list) if he had the service, or was up all of the year before
        gap_ok = (prior >= prm["k_gap"]) | ((last_credit[cd] >= prm["gap_prev_credit"]) & (prior >= prm["k_gap_prev"]))
        cr = np.where(missed[rows], np.where(gap_ok, 1.0, 0.0), cr)
        credit[rows] = cr
        before[rows] = prior
        acc[cd] = prior + cr
        last_credit[cd] = np.where(missed[rows], 0.0, cr)
        last_regular[cd] = regular[rows] & ~missed[rows]
    out = s[["pid", "year", "g", "gs_p", "is_pitcher", "missed", "first_season"]].copy()
    out["window_frac"] = window
    out["share"] = share
    out["credit"] = credit
    out["svc_before"] = before
    out["svc_after"] = before + credit
    return out


def service_frame(prm: dict | None = None) -> pd.DataFrame:
    """Estimated service for every player-season from debut on: credit for the season,
    svc_before (entering the season) and svc_after (once it is complete)."""
    return _service_frame(tuple(sorted(prm.items())) if prm else None)


# ----------------------------------------------------------------------------------------
# Transactions helpers
# ----------------------------------------------------------------------------------------
def _to_date(date_str: pd.Series) -> pd.Series:
    """'yyyymmdd' -> Timestamp.  Unknown day -> the 15th; unknown month ('0000' = some time before
    the season, possibly late the previous year) -> 15 January (an offseason date)."""
    y = date_str.str[:4].astype(int)
    m = date_str.str[4:6].astype(int)
    d = date_str.str[6:8].astype(int)
    m2 = m.where(m > 0, 1)
    d2 = d.where(d > 0, 15)
    return pd.to_datetime(dict(year=y, month=m2, day=d2), errors="coerce")


@functools.lru_cache(maxsize=None)
def events() -> pd.DataFrame:
    """Every transaction row of a player who reached the majors, dated and ordered."""
    t = sources.transactions()
    t = t[t.pid.notna()].copy()
    t["dt"] = _to_date(t.date)
    t["date_exact"] = (t.month > 0) & (t.day > 0)
    t["debut"] = t.pid.map(sources.people().set_index("pid").debut)
    return t.sort_values(["pid", "dt", "time", "tid"]).reset_index(drop=True)


def fa_offseason(dt: pd.Series) -> pd.Series:
    """The last season covered when a contract ends with an Fg/R on this date: October-December ->
    that year; January-March -> the year before; in season -> that year."""
    return np.where(dt.dt.month <= 3, dt.dt.year - 1, dt.dt.year)


@functools.lru_cache(maxsize=None)
def trades() -> pd.DataFrame:
    """One row per PLAYER per trade, 1969-2020 (type T).  Adds dt, ref season, in_season,
    who he is (major leaguer by then / reaches the majors later / never does)."""
    t = sources.transactions()
    t = t[(t.type == "T") & (t.year >= FIRST_YEAR) & (t.year <= LAST_YEAR) & (t.player != "")].copy()
    t["dt"] = _to_date(t.date)
    t["date_exact"] = (t.month > 0) & (t.day > 0)
    t["debut"] = t.pid.map(sources.people().set_index("pid").debut)
    ref = [season_of(d) for d in t.dt]
    t["ref"] = [r[0] for r in ref]
    t["in_season"] = [r[1] for r in ref]
    t.loc[t.month == 0, "in_season"] = False
    t["who"] = np.where(t.pid.isna(), "never reached the majors (name only)",
                        np.where(t.debut.notna() & (t.debut <= t.dt), "major leaguer", "reached the majors later"))
    return t.reset_index(drop=True)


# ----------------------------------------------------------------------------------------
# 6. "This season to date" from stint-level data
# ----------------------------------------------------------------------------------------
def _games_before(year, team, date, cache=team_game_dates) -> float:
    d = cache().get((year, team))
    if d is None:
        return np.nan
    return float(np.searchsorted(d, np.datetime64(date), side="left"))


def pre_trade_stints(pid: str, date: pd.Timestamp, from_team: str, to_team: str, stints: pd.DataFrame | None = None):
    """Map an in-season move (date, from_team, to_team) onto the player's stints of that season.

    Returns (k, case): the stints numbered 1..k were played before the move ("this season to date").
    Rule, in order:
      A  from_team's stint is immediately followed by to_team's stint (one such pair)  -> k = that from-stint
      B  he played for from_team but never (afterwards) for to_team that season        -> k = last from-stint
      C  he played for to_team but not for from_team before it                          -> k = stint before his first to-stint
      D  he played for neither                                                          -> k = 0 if he has no stints at
         all that season, else ambiguous
    The answer is then checked against the calendar: the games in stints 1..k may not exceed the games
    from_team had played before the date (case A/B), and the to-stint may not exceed what to_team had left.
    case strings: 'A', 'B', 'C', 'D-none', and '?...' for the ambiguous ones (k is the best guess)."""
    if stints is None:
        s = metric.player_stints()
        stints = s[(s.pid == pid) & (s.year == date.year)]
    st = stints.sort_values("stint")
    teams = list(st.team)
    n = len(teams)
    if n == 0:
        return 0, "D-none"
    pairs = [i for i in range(n - 1) if teams[i] == from_team and teams[i + 1] == to_team]
    if len(pairs) == 1:
        return pairs[0] + 1, "A"
    if len(pairs) > 1:
        return pairs[0] + 1, "?A-multi"
    f_idx = [i for i, tm in enumerate(teams) if tm == from_team]
    t_idx = [i for i, tm in enumerate(teams) if tm == to_team]
    if f_idx and t_idx:
        # both clubs, not adjacent in the right order (a third club or a return trip in between)
        later = [j for j in t_idx if j > f_idx[0]]
        if later:
            return f_idx[0] + 1, "?A-gap"
        return t_idx[0], "?C-back"          # he played for to_team first, then from_team: this move brought him back?
    if f_idx:
        return f_idx[-1] + 1, "B" if len(f_idx) == 1 else "?B-multi"
    if t_idx:
        return t_idx[0], "C" if len(t_idx) == 1 else "?C-multi"
    return 0, "?D-other"


@functools.lru_cache(maxsize=None)
def trade_stint_map() -> pd.DataFrame:
    """pre_trade_stints() for every in-season trade of a player who had debuted, 1969-2020, with
    the to-date totals and the calendar consistency check."""
    tr = trades()
    tr = tr[(tr.who == "major leaguer") & tr.in_season].copy()
    s = metric.player_stints()
    by = {k: v for k, v in s[s.year.between(FIRST_YEAR, LAST_YEAR)].groupby(["pid", "year"])}
    rows = []
    for r in tr.itertuples():
        st = by.get((r.pid, r.ref))
        if st is None:
            rows.append((r.Index, 0, "D-none", 0, 0.0, 0.0, 0.0, 0.0, np.nan, np.nan, True))
            continue
        st = st.sort_values("stint")
        k, case = pre_trade_stints(r.pid, r.dt, r.from_team, r.to_team, st)
        pre = st.iloc[:k]
        gb = _games_before(r.ref, r.from_team, r.dt)
        ok = True
        if case in ("A", "B", "?A-multi", "?A-gap", "?B-multi") and k >= 1 and not np.isnan(gb):
            # games in his from-stint cannot exceed what the club had played (+1 for same-day games)
            ok = st.iloc[k - 1].g <= gb + 1
        if ok and case in ("A", "C") and k < len(st):
            d = team_game_dates().get((r.ref, r.to_team))
            if d is not None:
                left = len(d) - np.searchsorted(d, np.datetime64(r.dt), side="left")
                ok = st.iloc[k].g <= left + 1
        rows.append((r.Index, k, case, len(st), pre.g.sum(), pre.gs_p.sum(), pre.pa.sum(), pre.ipouts.sum(),
                     pre.war.sum(), gb, bool(ok)))
    m = pd.DataFrame(rows, columns=["idx", "k", "case", "n_stints", "pre_g", "pre_gs", "pre_pa", "pre_ipouts",
                                    "pre_war", "from_games_before", "calendar_ok"]).set_index("idx")
    return tr.join(m)


# ----------------------------------------------------------------------------------------
# Service as of a date (batch) and 2. control_years
# ----------------------------------------------------------------------------------------
def service_entering(pids, ref_seasons, prm=SERVICE_PARAMS) -> np.ndarray:
    """Estimated service entering season `ref` (all completed seasons before it), for arrays of
    pid / ref.  Seasons after his last one in the file are handled with the missed-season rule, so
    the answer uses nothing dated on or after the first day of `ref`."""
    sf = service_frame(prm if prm is not SERVICE_PARAMS else None)
    q = pd.DataFrame({"pid": list(pids), "ref": np.asarray(ref_seasons, int)})
    q["_o"] = np.arange(len(q))
    left = q.dropna(subset=["pid"]).sort_values("ref")
    right = sf[["pid", "year", "svc_after", "credit", "missed"]].rename(columns={"year": "last"}).sort_values("last")
    left["key"] = left.ref - 1
    m = pd.merge_asof(left, right, left_on="key", right_on="last", by="pid", direction="backward")
    gap = (m.key - m["last"]).fillna(0).values          # seasons since his last row (only past his final season)
    svc = m.svc_after.fillna(0.0).values
    last_credit = np.where(m.missed.fillna(True), 0.0, m.credit.fillna(0.0).values)
    first_gap = (gap >= 1) & ((svc >= prm["k_gap"]) | ((last_credit >= prm["gap_prev_credit"]) & (svc >= prm["k_gap_prev"])))
    svc = svc + np.where(first_gap, 1.0, 0.0)
    svc = svc + np.where(svc >= prm["k_gap"], np.clip(gap - 1, 0, None), 0.0)
    out = np.full(len(q), np.nan)
    out[m._o.values] = svc
    return out


def classify_control(tr: pd.DataFrame, prm=SERVICE_PARAMS, cap: int = FA_CONTRACT_CAP,
                     reserve_seasons: int = RESERVE_VALUE_SEASONS) -> pd.DataFrame:
    """Batch control_years for a frame with pid, dt, ref, in_season, debut, from_team, to_team (as
    trades() / trade_stint_map() give).  Adds:
        svc_in      estimated service entering the reference season
        svc_end     projected service at the end of the reference season
        basis       'reserve' | 'pre-arb' | 'arb' | 'fa-contract' | 'unknown' | 'not-debuted'
        n_after     seasons of control after the reference season (float; NaN for unknown)
        n_raw       the uncapped inference behind n_after (fa-contract only)
        evidence    what the fa-contract number rests on
    """
    t = tr.copy()
    cal = season_calendar().reindex(t.ref.values)
    thr = prm["fa_years"] - prm["fa_tol"]
    debuted = (t.debut.notna() & (t.debut <= t.dt)).values
    svc_in = np.where(debuted, service_entering(t.pid, t.ref, prm), 0.0)
    svc_in = np.nan_to_num(svc_in)
    # ---- projected credit for the reference season
    yd = prm["year_days"]
    days = cal.days.values.astype(float)
    full = np.where(days >= yd, float(yd), days * yd / 183.0)
    start = np.maximum(cal.start.values, np.where(debuted & (t.debut.dt.year.values == t.ref.values),
                                                  t.debut.values.astype("datetime64[ns]"), cal.start.values))
    elapsed = np.clip((t.dt.values - start).astype("timedelta64[D]").astype(float), 0, None)
    remaining = np.clip((cal.end.values - t.dt.values).astype("timedelta64[D]").astype(float) + 1, 0, None)
    established = svc_in >= prm["k_established"]
    if "pre_g" in t:
        gb = np.where(np.isnan(t.from_games_before.values.astype(float)), 1.0, t.from_games_before.values.astype(float))
        window_games = gb * np.clip(elapsed / np.maximum((t.dt.values - cal.start.values).astype("timedelta64[D]").astype(float), 1), 0.02, 1)
        share = roster_share(t.pre_g.fillna(0).values, t.pre_gs.fillna(0).values, t.pre_pa.fillna(0).values,
                             (t.pre_ipouts.fillna(0).values > 0.75 * t.pre_pa.fillna(0).values), window_games, prm)
    else:
        share = np.zeros(len(t))
    pre_credit = elapsed / full * np.where(established, 1.0, share)
    cur = np.where(t.in_season.values, np.clip(pre_credit + remaining / full, 0, 1), 1.0)
    svc_end = svc_in + np.where(debuted, cur, 0.0)
    t["svc_in"] = svc_in
    t["svc_end"] = svc_end
    # ---- bases
    arb_thr = np.where(t.ref.values <= 1986, ARB_YEARS_PRE1987, ARB_YEARS) - prm["fa_tol"]
    n_service = np.clip(np.ceil(thr - svc_end - 1e-9), 0, None)
    basis = np.where(~debuted, "not-debuted", np.where(svc_in >= thr, "fa-contract", np.where(svc_in >= arb_thr, "arb", "pre-arb")))
    n_after = np.where(~debuted, 6.0, np.where(svc_in >= thr, np.nan, n_service))
    reserve = (t.dt < FREE_AGENCY_START).values
    # ---- free-agent contracts: seasons until the next Fg / R after the move
    ev = events()
    nxt = ev[ev.type.isin(["Fg", "R"])][["pid", "dt", "type"]].rename(columns={"dt": "end_dt", "type": "end_type"})
    q = t[["pid", "dt"]].copy()
    q["_o"] = np.arange(len(t))
    q = q.dropna(subset=["pid"]).sort_values("dt")
    m = pd.merge_asof(q, nxt.sort_values("end_dt"), left_on="dt", right_on="end_dt", by="pid",
                      direction="forward", allow_exact_matches=False)
    end_dt = pd.Series(pd.NaT, index=np.arange(len(t)), dtype="datetime64[ns]")
    end_type = pd.Series(None, index=np.arange(len(t)), dtype=object)
    end_dt.iloc[m._o.values] = m.end_dt.values
    end_type.iloc[m._o.values] = m.end_type.values
    end_season = pd.Series(fa_offseason(end_dt), index=end_dt.index).where(end_dt.notna())
    n_raw = (end_season.values - t.ref.values).astype(float)
    n_raw = np.where(n_raw < 0, 0.0, n_raw)          # e.g. released in spring before the reference season
    t["end_dt"] = end_dt.values
    t["end_type"] = end_type.values
    t["n_raw"] = np.where(basis == "fa-contract", n_raw, np.nan)
    fa = basis == "fa-contract"
    n_after = np.where(fa, np.minimum(n_raw, cap), n_after)
    basis = np.where(fa & np.isnan(n_raw), "unknown", basis)
    evidence = np.where(fa & ~np.isnan(n_raw), np.where(end_type.values == "Fg", "next Fg", "next R"), "")
    # ---- reserve era overrides everything for a man already in the majors or not
    played_out = reserve & (t.dt.dt.year.values == 1976) & (end_type.values == "Fg") & (end_season.values == 1976)
    basis = np.where(reserve & ~played_out, "reserve", basis)
    n_after = np.where(reserve & ~played_out, float(reserve_seasons), n_after)
    basis = np.where(played_out, "fa-contract", basis)
    n_after = np.where(played_out, 0.0, n_after)
    evidence = np.where(reserve & ~played_out, "", evidence)
    evidence = np.where(played_out, "next Fg (1976 option year)", evidence)
    t["basis"] = basis
    t["n_after"] = n_after
    t["evidence"] = evidence
    return t


def control_years(pid: str, date, from_team: str | None = None, to_team: str | None = None):
    """(seasons of control remaining after the reference season, basis) for one player on one date.

    Reference season = the season in progress, or the next one to be played if the date is in the
    offseason; the reference season itself is an additional (part-)season of control.
    basis: 'reserve' (before the 1976-77 offseason; value RESERVE_VALUE_SEASONS seasons),
           'pre-arb' / 'arb' (from estimated service; six years to free agency),
           'fa-contract' (six-plus years: seasons until his next Fg / R, capped at FA_CONTRACT_CAP),
           'not-debuted' (six seasons from whenever he arrives), 'unknown'.
    from_team/to_team (optional, in-season moves) let the current season's games to date be read
    from his stints; without them the current season is projected from the calendar alone."""
    date = pd.Timestamp(date)
    ref, ins = season_of(date)
    ppl = sources.people().set_index("pid")
    if pid not in ppl.index:
        return None, "unknown"
    row = pd.DataFrame([dict(pid=pid, dt=date, ref=ref, in_season=ins, debut=ppl.debut.get(pid, pd.NaT),
                             from_team=from_team, to_team=to_team)])
    if ins and from_team is not None:
        s = metric.player_stints()
        st = s[(s.pid == pid) & (s.year == ref)].sort_values("stint")
        k, _ = pre_trade_stints(pid, date, from_team, to_team, st)
        pre = st.iloc[:k]
        row = row.assign(pre_g=pre.g.sum(), pre_gs=pre.gs_p.sum(), pre_pa=pre.pa.sum(), pre_ipouts=pre.ipouts.sum(),
                         from_games_before=_games_before(ref, from_team, date))
    out = classify_control(row).iloc[0]
    return (None if pd.isna(out.n_after) else int(out.n_after)), out.basis


@functools.lru_cache(maxsize=None)
def classified_trades() -> pd.DataFrame:
    """trades() with the stint map (in-season moves of debuted players) and classify_control()."""
    tr = trades()
    m = trade_stint_map()
    cols = ["k", "case", "n_stints", "pre_g", "pre_gs", "pre_pa", "pre_ipouts", "pre_war", "from_games_before", "calendar_ok"]
    return classify_control(tr.join(m[cols]))


# ----------------------------------------------------------------------------------------
# 1. Validation of the service estimator
# ----------------------------------------------------------------------------------------
def _is_regular(g, gs, is_pitcher, team_games):
    """Parameter-free screen used only in validation: half the club's games, or a pitcher with
    15 starts / 35 games per 162."""
    tg = np.asarray(team_games, float)
    return np.where(is_pitcher, (gs >= 15 / 162 * tg) | (g >= 35 / 162 * tg), g >= 0.5 * tg).astype(bool)


@functools.lru_cache(maxsize=None)
def first_free_agency() -> pd.DataFrame:
    """Each player's first Fg after his debut: date, offseason, whether a release came first, and
    whether he was a regular in the season before it (parameter-free: 81+ games, or a pitcher with
    15+ starts or 35+ games)."""
    ev = events()
    ev = ev[ev.debut.notna() & (ev.dt >= ev.debut)]
    fg = ev[ev.type == "Fg"].groupby("pid").first().reset_index()[["pid", "dt", "debut"]]
    r = ev[ev.type == "R"].groupby("pid").dt.min()
    fg["released_first"] = (fg.pid.map(r) < fg.dt).fillna(False)
    fg["off"] = fa_offseason(fg.dt)
    # the free-agent filing window: October to 20 November (late-November/December Fg are non-tenders)
    fg["autumn"] = (fg.dt.dt.month == 10) | ((fg.dt.dt.month == 11) & (fg.dt.dt.day <= 20))
    b = _base_grid().set_index(["pid", "year"])
    j = fg.join(b[["g", "gs_p", "is_pitcher", "missed"]], on=["pid", "off"])
    fg["played"] = (j.missed == False).values  # noqa: E712
    tg = season_calendar().team_games.reindex(fg.off.values).values
    fg["regular"] = _is_regular(j.g.fillna(0).values, j.gs_p.fillna(0).values, j.is_pitcher.fillna(False).values.astype(bool), tg)
    return fg


def validation_players() -> pd.DataFrame:
    """Players who 'first reached free agency by service': debut 1972 or later, first Fg in the filing
    window (1 October - 20 November) of 1977-2021, at least five seasons after the debut season, never
    released before it, and a regular in the season just ended (half the club's games, or a pitcher
    with 15 starts / 35 games per 162) - which screens out minor-league, outright and non-tender
    free agents."""
    f = first_free_agency()
    dy = f.debut.dt.year
    return f[(dy >= 1972) & (f.off >= 1977) & (f.off <= 2021) & f.autumn & ~f.released_first
             & (f.off - dy >= 5) & f.regular].copy()


def predicted_fa_offseason(sf: pd.DataFrame, prm=SERVICE_PARAMS) -> pd.Series:
    """pid -> first season after which estimated service is at least six years."""
    thr = prm["fa_years"] - prm["fa_tol"]
    return sf[sf.svc_after >= thr].groupby("pid").year.min()


def fa_error_distribution(sf: pd.DataFrame, prm=SERVICE_PARAMS) -> pd.DataFrame:
    """Validation players with err = (offseason of first Fg) - (offseason the estimate reaches 6.0).
    err > 0: he stayed past six years (multi-year deal / re-signed without filing) or over-credit.
    err < 0: free agent before the estimate says he could be - under-credit (or a non-service Fg)."""
    v = validation_players()
    v["pred"] = v.pid.map(predicted_fa_offseason(sf, prm))
    v["err"] = v.off - v.pred
    return v


def fa_hazard_table(sf: pd.DataFrame, bins=None) -> pd.DataFrame:
    """Share of at-risk player-seasons (1977-2020, no earlier Fg or release, a game played, regular
    that season) that end in a first October-November Fg, by estimated service at season's end."""
    f = first_free_agency().set_index("pid")
    ev = events()
    ev = ev[ev.debut.notna() & (ev.dt >= ev.debut)]
    ry = ev[ev.type == "R"].groupby("pid").dt.min().dt.year
    x = sf[(sf.year >= 1977) & (sf.year <= 2020) & ~sf.missed].copy()
    x["fg_off"] = x.pid.map(f.off)
    x["fg_autumn"] = x.pid.map(f.autumn)
    x["r_year"] = x.pid.map(ry)
    reg = _is_regular(x.g.values, x.gs_p.values, x.is_pitcher.values, season_calendar().team_games.reindex(x.year.values).values)
    x = x[(x.fg_off.isna() | (x.fg_off >= x.year)) & (x.r_year.isna() | (x.r_year > x.year)) & reg]
    x["event"] = (x.fg_off == x.year) & (x.fg_autumn == True)  # noqa: E712
    if bins is None:
        bins = [0, 3, 4, 4.5, 5, 5.25, 5.5, 5.75, 5.95, 6.15, 6.3, 6.5, 7, 7.5, 8, 10, 30]
    out = x.groupby(pd.cut(x.svc_after, bins, right=False), observed=True).event.agg(n="size", first_fg="sum", rate="mean")
    return out


def _ll(e: np.ndarray, grp: np.ndarray) -> float:
    tot = 0.0
    for gv in np.unique(grp):
        m = grp == gv
        n, k = m.sum(), e[m].sum()
        if 0 < k < n:
            pr = k / n
            tot += k * np.log(pr) + (n - k) * np.log(1 - pr)
    return tot


@functools.lru_cache(maxsize=None)
def _objective_data():
    f = first_free_agency().set_index("pid")
    ev = events()
    ev = ev[ev.debut.notna() & (ev.dt >= ev.debut)]
    ry = ev[ev.type == "R"].groupby("pid").dt.min().dt.year
    b = _base_grid()
    fg_off, fg_aut, r_year = b.pid.map(f.off), b.pid.map(f.autumn), b.pid.map(ry)
    since = b.year - b.debut.dt.year
    mask = ((b.year >= 1977) & (b.year <= 2020) & ~b.missed & (fg_off.isna() | (fg_off >= b.year))
            & (r_year.isna() | (r_year > b.year)) & (since >= 4) & (since <= 9)).values
    event = ((fg_off == b.year) & (fg_aut == True)).values  # noqa: E712
    sal = sources.salaries()
    sal = sal[sal.salary > 0].groupby(["pid", "year"]).salary.max().reset_index()
    sal["rel"] = sal.salary / sal.year.map(sal.groupby("year").salary.quantile(0.03))
    sal = sal[sal.year >= 2000]
    dy = sal.year - sal.pid.map(sources.people().set_index("pid").debut).dt.year
    sal = sal[(dy >= 1) & (dy <= 7)]
    return mask, event, sal


def objectives(sf: pd.DataFrame, prm=SERVICE_PARAMS) -> dict:
    """Two step-likelihood scores (higher = sharper).  A: does 'estimate >= 6' separate the seasons
    that end in a first free agency from those that do not (player-seasons 4-9 years after debut).
    B: does the estimate entering a season (<2.6, 2.6-3, >=3) separate salaries above 1.5x the
    minimum, 2000-2016 (the arbitration step)."""
    mask, event, sal = _objective_data()
    s = sf.svc_after.values[mask]
    e = event[mask]
    ok = sf.share.values[mask] >= 0.5 if "share" in sf else np.ones(len(s), bool)
    s, e = s[ok], e[ok]
    g = (s >= prm["fa_years"] - prm["fa_tol"]).astype(int)
    a = _ll(e, g) - _ll(e, np.zeros(len(e)))
    x = sal.merge(sf[["pid", "year", "svc_before"]], on=["pid", "year"])
    hi = (x.rel > 1.5).values
    sb = x.svc_before.values
    g2 = np.where(sb >= 3.0, 2, np.where(sb >= 2.6, 1, 0))
    bb = _ll(hi, g2) - _ll(hi, np.zeros(len(hi)))
    def rate(m):
        return float(hi[m].mean()) if m.any() else np.nan
    return dict(ll_fa=a, fa_rate_6plus=e[g == 1].mean(), fa_rate_under6=e[g == 0].mean(),
                ll_arb=bb, paid_3plus=rate(g2 == 2), paid_26_30=rate(g2 == 1), paid_under26=rate(g2 == 0))


def naive_service_frame() -> pd.DataFrame:
    """Baseline: one full year for every season with a game, debut season included."""
    b = _base_grid()
    out = b[["pid", "year", "g", "gs_p", "is_pitcher", "missed", "first_season"]].copy()
    out["credit"] = (~b.missed).astype(float)
    out["svc_after"] = out.groupby("pid").credit.cumsum()
    out["svc_before"] = out.svc_after - out.credit
    out["share"] = 1.0
    return out


VARIANTS = {
    "tuned (shipped)": {},
    "naive: 1 per season played": None,
    "debut date only (every later season full)": dict(k_established=0.0),
    "no 'established' rule (always games-based)": dict(k_established=99.0),
    "established at 1.0": dict(k_established=1.0),
    "established at 4.0": dict(k_established=4.0),
    "no PA/G adjustment (40% of club games = full)": dict(c_pa=0.0, r_min=0.40),
    "near-full seasons rounded up (0.9) + everyday-regular route at 1.5": dict(full_at=0.9, k_est_prev=1.5, reg_hit=0.8),
    "missed seasons never credited": dict(k_gap=99.0, k_gap_prev=99.0),
    "missed seasons credited at 1.0+": dict(k_gap=1.0),
    "pitcher weights 5 / 2.5, full at 1.0": dict(w_start=5.0, w_relief=2.5, theta_pit=1.0),
    "generous (all partial-season rules loosened)": dict(k_established=1.0, c_pa=0.10, r_min=0.20, w_start=7.0, w_relief=4.5,
                                                        theta_pit=0.70, k_gap=1.0, fa_tol=0.10),
    "stingy (all partial-season rules tightened)": dict(k_established=99.0, c_pa=0.225, r_min=0.40, r_max=0.90, w_start=5.0,
                                                       w_relief=2.5, theta_pit=1.0, k_gap=99.0, k_gap_prev=99.0, fa_tol=0.0),
}


def variant_frame(name: str):
    v = VARIANTS[name]
    if v is None:
        return naive_service_frame(), SERVICE_PARAMS
    prm = dict(SERVICE_PARAMS, **v)
    return service_frame(prm), prm


def tuning_table() -> pd.DataFrame:
    rows = []
    for name in VARIANTS:
        sf, prm = variant_frame(name)
        d = objectives(sf, prm)
        v = fa_error_distribution(sf, prm)
        e = v.err
        d.update(variant=name, exact=(e == 0).mean(), late=(e > 0).mean(), early=((e < 0) | e.isna()).mean(),
                 within1=(e.abs() <= 1).mean())
        rows.append(d)
    return pd.DataFrame(rows).set_index("variant")


def arb_step_table(sf: pd.DataFrame) -> pd.DataFrame:
    """Share of salaried players paid at least 1.5x that season's minimum, by estimated service
    entering the season, in three eras (arbitration came at two years of service through 1986)."""
    sal = sources.salaries()
    sal = sal[sal.salary > 0].groupby(["pid", "year"]).salary.max().reset_index()
    sal["rel"] = sal.salary / sal.year.map(sal.groupby("year").salary.quantile(0.03))
    x = sal.merge(sf[["pid", "year", "svc_before"]], on=["pid", "year"])
    x["hi"] = x.rel > 1.5
    x["era"] = pd.cut(x.year, [1984, 1986, 1999, 2016], labels=["1985-86", "1987-99", "2000-16"])
    bins = [0, 0.5, 1, 1.5, 2, 2.3, 2.6, 2.95, 3.3, 3.6, 4, 5, 6, 30]
    t = x.groupby([pd.cut(x.svc_before, bins, right=False), "era"], observed=True).hi.agg(["size", "mean"]).unstack()
    t.columns = [f"{b} {a}" for a, b in t.columns]
    return t


def sensitivity_on_trades() -> pd.DataFrame:
    """How much the partial-season rules matter for the product: re-classify every traded major
    leaguer (free-agency era) under the generous and the stingy variant and compare with the tuned one."""
    base = classified_trades()
    base = base[(base.who == "major leaguer") & (base.dt >= FREE_AGENCY_START)]
    tr = trades().join(trade_stint_map()[["pre_g", "pre_gs", "pre_pa", "pre_ipouts", "from_games_before"]])
    rows = []
    for name in ("generous (all partial-season rules loosened)", "stingy (all partial-season rules tightened)",
                 "naive: 1 per season played"):
        v = VARIANTS[name]
        if v is None:
            # naive: service entering = seasons played before the reference season
            b = _base_grid()
            seasons = b[~b.missed].groupby("pid").year.apply(list)
            svc = np.array([sum(1 for y in seasons.get(p, []) if y < r) for p, r in zip(base.pid, base.ref)], float)
            thr = 6.0
            alt_basis = np.where(svc >= thr, "fa", np.where(svc >= np.where(base.ref <= 1986, 2, 3), "arb", "pre-arb"))
            alt_n = np.clip(np.ceil(thr - (svc + 1)), 0, None)
        else:
            prm = dict(SERVICE_PARAMS, **v)
            alt = classify_control(tr.loc[base.index], prm)
            alt_basis = np.where(alt.basis.isin(["fa-contract", "unknown"]), "fa", alt.basis)
            alt_n = alt.n_after.values
        b0 = np.where(base.basis.isin(["fa-contract", "unknown"]), "fa", base.basis)
        svc_side = (b0 != "fa") | (alt_basis != "fa")
        same_basis = b0 == alt_basis
        both_svc = (b0 != "fa") & (alt_basis != "fa")
        dn = alt_n - base.n_after.values
        rows.append(dict(variant=name, n=len(base), same_basis=same_basis.mean(),
                         fa_vs_service_flip=((b0 == "fa") != (alt_basis == "fa")).mean(),
                         prearb_vs_arb_flip=(both_svc & ~same_basis).mean(),
                         n_after_same_given_both_service=(dn[both_svc] == 0).mean(),
                         n_after_off_by_1=(np.abs(dn[both_svc]) == 1).mean(),
                         n_after_off_by_2plus=(np.abs(dn[both_svc]) >= 2).mean()))
    return pd.DataFrame(rows).set_index("variant")


# ----------------------------------------------------------------------------------------
# 2. Reserve era: how many seasons to value
# ----------------------------------------------------------------------------------------
def reserve_horizon() -> dict:
    """Major leaguers traded 1960-1970 (every following season through 1976 is reserve-era).
    tenure: seasons after the reference season he went on playing for the acquiring club.
    cum_all: share of his positive WAR over the following 12 seasons that came within k seasons.
    cum_club: the same for the WAR he produced for the acquiring club."""
    t = sources.transactions()
    x = t[(t.type == "T") & (t.year >= 1960) & (t.year <= 1970) & t.pid.notna()].copy()
    x["dt"] = _to_date(x.date)
    x["debut"] = x.pid.map(sources.people().set_index("pid").debut)
    x = x[x.debut.notna() & (x.debut <= x.dt)]
    x["ref"] = [season_of(d)[0] for d in x.dt]
    st = metric.player_stints()
    st = st[(st.year >= 1960) & (st.year <= 1985)]
    tw = st.assign(pos=st.war).groupby(["pid", "year", "team"]).pos.sum()
    pw = st.groupby(["pid", "year"]).war.sum()
    K = 12
    allw = np.zeros((len(x), K))
    clubw = np.zeros((len(x), K))
    tenure = np.zeros(len(x))
    twd, pwd = tw.to_dict(), pw.to_dict()
    for i, r in enumerate(x.itertuples()):
        run = True
        for k in range(1, K + 1):
            allw[i, k - 1] = max(pwd.get((r.pid, r.ref + k), 0.0), 0.0)
            c = twd.get((r.pid, r.ref + k, r.to_team))
            clubw[i, k - 1] = 0.0 if c is None else max(c, 0.0)
            if run and c is not None:
                tenure[i] = k
            else:
                run = False
    return dict(n=len(x), tenure=pd.Series(tenure).value_counts(normalize=True).sort_index().cumsum(),
                mean_tenure=tenure.mean(),
                cum_all=pd.Series(allw.sum(0).cumsum() / allw.sum(), index=range(1, K + 1)),
                cum_club=pd.Series(clubw.sum(0).cumsum() / clubw.sum(), index=range(1, K + 1)),
                club_share=clubw.sum() / allw.sum())


# ----------------------------------------------------------------------------------------
# 3. Veterans: contract length from the next Fg / R
# ----------------------------------------------------------------------------------------
# REFERENCE FROM GENERAL KNOWLEDGE, TEST ONLY.  Publicly reported contract status of well-known
# traded players, written from memory to TEST the reconstruction; never an input to any grade.
# (name, trade date, guaranteed seasons after the reference season as known at the trade, note)
REFERENCE_CONTRACTS = [
    ("Alex Rodriguez", "2004-02-16", 6, "10-yr deal 2001-10 with an opt-out after 2007"),
    ("Mike Hampton", "2002-11-16", 5, "8-yr deal 2001-08"),
    ("Mike Hampton", "2002-11-18", 5, "8-yr deal 2001-08"),
    ("Vernon Wells", "2011-01-21", 3, "7-yr deal 2008-14; released with a year left"),
    ("Adrian Gonzalez", "2012-08-25", 6, "7-yr deal 2012-18; released with a year left"),
    ("Carl Crawford", "2012-08-25", 5, "7-yr deal 2011-17; released mid-deal"),
    ("Josh Beckett", "2012-08-25", 2, "4-yr extension 2011-14"),
    ("Zack Greinke", "2010-12-19", 1, "4-yr deal 2009-12 (runs past six years of service)"),
    ("Zack Greinke", "2012-07-27", 0, "walk year"),
    ("Zack Greinke", "2019-07-31", 2, "6-yr deal 2016-21"),
    ("CC Sabathia", "2008-07-07", 0, "walk year"),
    ("Cliff Lee", "2009-12-16", 0, "walk year (2010)"),
    ("Cliff Lee", "2010-07-09", 0, "walk year"),
    ("Roy Halladay", "2009-12-16", 0, "one year left; a 3-yr extension was signed as part of the trade (3 with it)"),
    ("Giancarlo Stanton", "2017-12-11", 9, "13-yr deal 2015-27 with an opt-out after 2020"),
    ("Prince Fielder", "2013-11-20", 6, "9-yr deal 2012-20; career ended by injury, released"),
    ("Ian Kinsler", "2013-11-20", 3, "5-yr deal 2013-17 plus a 2018 club option (exercised)"),
    ("Miguel Tejada", "2007-12-12", 1, "6-yr deal 2004-09"),
    ("Scott Rolen", "2008-01-14", 2, "8-yr deal 2003-10; extended by his next club before filing"),
    ("Jake Peavy", "2009-07-31", 3, "extension 2010-12 plus 2013 option; extended again before filing"),
    ("Manny Ramirez", "2008-07-31", 0, "options dropped as part of the trade"),
    ("Mike Piazza", "1998-05-14", 0, "walk year; re-signed with the acquiring club before filing"),
    ("Mike Piazza", "1998-05-22", 0, "walk year; re-signed with the acquiring club before filing"),
    ("Mark McGwire", "1997-07-31", 0, "walk year; extended by the acquiring club in September"),
    ("Kevin Brown", "1997-12-15", 0, "3-yr deal 1996-98"),
    ("Kevin Brown", "2003-12-13", 1, "7-yr deal 1999-2005"),
    ("Gary Sheffield", "1998-05-14", 5, "6-yr extension 1998-2003"),
    ("Gary Sheffield", "2002-01-15", 1, "6-yr extension 1998-2003"),
    ("Carlos Beltran", "2011-07-28", 0, "7-yr deal 2005-11, walk year"),
    ("Hanley Ramirez", "2012-07-25", 2, "6-yr deal 2009-14"),
    ("Jose Reyes", "2012-11-19", 4, "6-yr deal 2012-17; released mid-deal"),
    ("Mark Buehrle", "2012-11-19", 2, "4-yr deal 2012-15"),
    ("Troy Tulowitzki", "2015-07-28", 5, "deal through 2020; released with two years left"),
    ("Cole Hamels", "2015-07-31", 3, "6-yr deal 2013-18 plus a 2019 option (exercised)"),
    ("David Price", "2015-07-30", 0, "walk year"),
    ("Justin Verlander", "2017-08-31", 2, "deal through 2019; extended in March 2019"),
    ("Robinson Cano", "2018-12-03", 4, "10-yr deal 2014-23"),
    ("Paul Goldschmidt", "2018-12-05", 0, "walk year (2019); extended in March 2019"),
    ("Evan Longoria", "2017-12-20", 4, "deal through 2022"),
    ("Andrew McCutchen", "2018-01-15", 0, "walk year (2018)"),
    ("Matt Kemp", "2014-12-18", 4, "8-yr deal 2012-19"),
    ("Mark Teixeira", "2008-07-29", 0, "walk year"),
    ("Randy Johnson", "1998-07-31", 0, "walk year"),
    ("David Cone", "1992-08-27", 0, "walk year"),
    ("David Cone", "1995-07-28", 0, "walk year"),
    ("Mark Langston", "1989-05-25", 0, "walk year"),
    ("Rickey Henderson", "1993-07-31", 0, "walk year"),
    ("Yoenis Cespedes", "2015-07-31", 0, "walk year by contract clause (short of six years of service)"),
    ("John Lackey", "2014-07-31", 1, "deal through 2014 plus a 2015 minimum-salary year"),
    ("Jon Lester", "2014-07-31", 0, "walk year"),
    ("Aroldis Chapman", "2016-07-25", 0, "walk year"),
    ("Andrew Miller", "2016-07-31", 2, "4-yr deal 2015-18"),
    ("Yu Darvish", "2017-07-31", 0, "walk year"),
    ("J. D. Martinez", "2017-07-18", 0, "walk year"),
    ("Manny Machado", "2018-07-18", 0, "walk year"),
    ("Matt Holliday", "2008-11-10", 0, "walk year (2009)"),
    ("Matt Holliday", "2009-07-24", 0, "walk year"),
    ("Miguel Cabrera", "2007-12-04", 1, "two arbitration years left (2008, 2009)"),
    ("Justin Upton", "2013-01-24", 2, "6-yr deal 2010-15 (runs past six years of service)"),
]


def reference_test() -> pd.DataFrame:
    c = classified_trades()
    names = sources.people().set_index("pid").name
    c = c.assign(name=c.pid.map(names))
    rows = []
    for nm, d, true, note in REFERENCE_CONTRACTS:
        x = c[(c.name == nm) & (c.dt == pd.Timestamp(d))]
        if len(x) == 0:
            continue
        r = x.iloc[0]
        raw = r.n_raw if r.basis == "fa-contract" else r.n_after
        if r.basis == "unknown":
            verdict = "no Fg/R in file"
        elif raw == true:
            verdict = "exact"
        elif raw > true:
            verdict = "too long"
        else:
            verdict = "too short"
        rows.append(dict(player=nm, date=d, est_service=round(r.svc_in, 2), basis=r.basis,
                         inferred=None if pd.isna(raw) else int(raw),
                         shipped=None if pd.isna(r.n_after) else int(r.n_after),
                         reference=true, verdict=verdict, evidence=r.evidence, note=note))
    return pd.DataFrame(rows)


def salary_breaks(lo: float = 2 / 3, hi: float = 1.5) -> pd.DataFrame:
    """Extension signal for traded veterans, 1985-2016: within the seasons the next-Fg rule treats
    as one contract, a year-on-year salary change outside [lo, hi] marks a NEW contract (a six-plus
    veteran has no arbitration raises).  break_at = seasons after the reference season at which the
    first new contract starts (NaN = none).  Needs a salary in every season of the span."""
    c = classified_trades()
    fa = c[(c.who == "major leaguer") & (c.basis == "fa-contract") & (c.dt >= FREE_AGENCY_START) & (c.n_raw >= 1)
           & (c.ref >= 1985) & (c.ref + c.n_raw <= 2016)]
    sal = sources.salaries()
    S = sal[sal.salary > 0].groupby(["pid", "year"]).salary.max().to_dict()
    rows = []
    for r in fa.itertuples():
        s = [S.get((r.pid, y), np.nan) for y in range(r.ref, int(r.ref + r.n_raw) + 1)]
        if any(np.isnan(s)):
            rows.append((r.Index, r.n_raw, False, np.nan, r.end_type))
            continue
        brk = np.nan
        for i in range(1, len(s)):
            if not (lo <= s[i] / s[i - 1] <= hi):
                brk = i
                break
        rows.append((r.Index, r.n_raw, True, brk, r.end_type))
    return pd.DataFrame(rows, columns=["idx", "n_raw", "complete", "break_at", "end_type"]).set_index("idx")


def fa_contract_study() -> dict:
    c = classified_trades()
    ml = c[(c.who == "major leaguer") & (c.dt >= FREE_AGENCY_START)]
    fa = ml[ml.basis == "fa-contract"]
    out = {}
    out["n_fa"] = len(fa)
    out["n_unknown"] = int((ml.basis == "unknown").sum())
    d = pd.crosstab(fa.n_raw.clip(upper=7).astype(int), [fa.in_season.map({True: "in season", False: "offseason"})], margins=True)
    out["dist"] = d
    out["dist_evidence"] = pd.crosstab(fa.n_raw.clip(upper=7).astype(int), fa.end_type, margins=True)
    ins = fa[fa.in_season]
    out["rental_share"] = (ins.n_raw == 0).mean()
    out["rental_fg_share"] = ((ins.n_raw == 0) & (ins.end_type == "Fg")).mean()
    out["rental_r_share"] = ((ins.n_raw == 0) & (ins.end_type == "R")).mean()
    out["n_in_season"] = len(ins)
    off = fa[~fa.in_season]
    out["off_one_year_share"] = (off.n_raw == 0).mean()
    out["n_offseason"] = len(off)
    b = salary_breaks()
    bc = b[b.complete]
    out["breaks_n"] = len(bc)
    out["breaks_cov"] = b.complete.mean()
    g = bc.assign(n=bc.n_raw.clip(upper=4).astype(int), est_true=np.where(bc.break_at.notna(), bc.break_at - 1, bc.n_raw))
    out["breaks"] = g.groupby("n").agg(moves=("n_raw", "size"), any_new_contract=("break_at", lambda s: s.notna().mean()),
                                       mean_inferred=("n_raw", "mean"), mean_before_first_break=("est_true", "mean"))
    rows = []
    for lo, hi in ((0.8, 1.25), (2 / 3, 1.5), (0.5, 2.0)):
        bb = salary_breaks(lo, hi)
        bb = bb[bb.complete]
        rows.append(dict(band=f"{lo:.2f}-{hi:.2f}", any_new_contract=bb.break_at.notna().mean(),
                         n1=bb[bb.n_raw == 1].break_at.notna().mean(), n2=bb[bb.n_raw == 2].break_at.notna().mean(),
                         n3plus=bb[bb.n_raw >= 3].break_at.notna().mean()))
    out["breaks_sens"] = pd.DataFrame(rows).set_index("band")
    # unknowns
    unk = ml[ml.basis == "unknown"].copy()
    fin = sources.people().set_index("pid").final_game
    unk["final_year"] = unk.pid.map(fin).dt.year
    out["unknown_split"] = pd.Series({
        "still without an Fg/R when the file ends (reference season 2015 or later)": int((unk.ref >= 2015).sum()),
        "career ended with no Fg/R on file": int((unk.ref < 2015).sum())})
    out["unknown_last_minus_ref"] = (unk.final_year - unk.ref).clip(lower=-1, upper=5).value_counts().sort_index()
    # how many trades lean on a long inference
    out["tids_total"] = c.tid.nunique()
    out["tids_fa_ge2"] = fa[fa.n_raw >= 2].tid.nunique()
    out["tids_fa_ge3"] = fa[fa.n_raw >= 3].tid.nunique()
    out["rows_fa_ge1"] = int((fa.n_raw >= 1).sum())
    out["rows_fa_ge2"] = int((fa.n_raw >= 2).sum())
    out["rows_fa_ge3"] = int((fa.n_raw >= 3).sum())
    out["rows_fa_gt_cap"] = int((fa.n_raw > FA_CONTRACT_CAP).sum())
    return out


def service_basis_outcomes() -> pd.DataFrame:
    """League-wide diagnostic (not a grade input): for traded players on the service basis
    (reference season 1977-2014), the seasons that actually passed before his next Fg/R minus the
    seasons of control the estimate gave.  Negative = he left earlier than the club had to let him."""
    c = classified_trades()
    x = c[(c.who == "major leaguer") & c.basis.isin(["pre-arb", "arb"]) & (c.ref <= 2014)].copy()
    end = pd.to_datetime(x.end_dt)
    actual = (pd.Series(fa_offseason(end), index=x.index) - x.ref).where(end.notna())
    x["diff"] = (actual.clip(lower=0) - x.n_after).clip(-3, 3)
    mth = end.dt.month
    x["how"] = np.where(end.isna(), "no Fg/R on file",
                        np.where(x.end_type == "R", "released",
                                 np.where(mth.isin([10, 11]), "Fg Oct-Nov", np.where(mth.isin([12, 1, 2, 3]), "Fg Dec-Mar", "Fg in season"))))
    lab = {-3: "3+ sooner", -2: "2 sooner", -1: "1 sooner", 0: "as estimated", 1: "1 later", 2: "2 later", 3: "3+ later"}
    x["outcome"] = x["diff"].map(lab).fillna("no Fg/R on file")
    t = pd.crosstab(x.outcome, [x.basis, x.how])
    order = [(b, h) for b in ("arb", "pre-arb") for h in ("Fg Oct-Nov", "Fg Dec-Mar", "Fg in season", "released", "no Fg/R on file")]
    t = t.reindex(columns=[c for c in order if c in t.columns])
    return t.reindex([v for v in lab.values()] + ["no Fg/R on file"]).fillna(0).astype(int)


# ----------------------------------------------------------------------------------------
# 4. What controlled seasons cost
# ----------------------------------------------------------------------------------------
def salary_shares(source: str = "lahman") -> dict:
    """Salary as a share of the going market rate for the same production, by service class.

    Market rate of season Y = total salary / total positive WAR of players entering Y with six or
    more estimated years.  share(class) = sum salary / (rate x sum positive WAR) over the class.
    source 'lahman' = Lahman Salaries 1985-2016; 'bref' = the salary column of the WAR file (used
    only as a rough check outside 1985-2016, where its coverage is partial)."""
    prm = SERVICE_PARAMS
    if source == "lahman":
        sal = sources.salaries()
        S = sal[sal.salary > 0].groupby(["pid", "year"]).salary.max().reset_index()
    else:
        st = metric.player_stints()
        S = st[st.salary > 0].groupby(["pid", "year"]).salary.max().reset_index()
        S = S[(S.year >= 1977) & (S.year <= 2019)]
    ps = metric.player_seasons()[["pid", "year", "war"]]
    x = S.merge(ps, on=["pid", "year"], how="left")
    x["war"] = x.war.fillna(0.0)                       # paid but did not play: salary counts, WAR 0
    x["svc"] = service_entering(x.pid, x.year)
    x = x[x.svc.notna()].copy()
    x["cls"] = np.minimum(np.floor(x.svc + prm["fa_tol"]), 6).astype(int)
    x["pos"] = x.war.clip(lower=0)
    mk = x[x.cls >= 6].groupby("year").agg(salary=("salary", "sum"), pos_war=("pos", "sum"), players=("pos", "size"))
    mk["rate"] = mk.salary / mk.pos_war
    x["mkt"] = x.pos * x.year.map(mk.rate)
    x["rel_min"] = x.salary / x.year.map(S.groupby("year").salary.quantile(0.03))

    def tab(d):
        g = d.groupby("cls").agg(n=("salary", "size"), salary=("salary", "sum"), mkt=("mkt", "sum"),
                                 median_x_minimum=("rel_min", "median"))
        g["share"] = g.salary / g.mkt
        return g[["n", "share", "median_x_minimum"]]

    yearly = x.groupby(["year", "cls"]).apply(lambda d: d.salary.sum() / d.mkt.sum(), include_groups=False).unstack()
    return dict(market=mk, x=x, tab=tab, yearly=yearly)


def bootstrap_shares(x: pd.DataFrame, y0: int, y1: int, n_boot: int = 200, seed: int = 0) -> pd.DataFrame:
    """Season-block bootstrap of the pooled class shares over [y0, y1] (resample seasons)."""
    d = x[(x.year >= y0) & (x.year <= y1)]
    agg = d.groupby(["year", "cls"]).agg(s=("salary", "sum"), m=("mkt", "sum")).unstack()
    years = agg.index.values
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        pick = rng.choice(years, len(years))
        a = agg.loc[pick]
        out.append((a["s"].sum() / a["m"].sum()).values)
    out = np.array(out)
    return pd.DataFrame({"lo": np.percentile(out, 5, 0), "hi": np.percentile(out, 95, 0)}, index=agg["s"].columns)


def crossing_hazard(sf: pd.DataFrame, prm=SERVICE_PARAMS) -> pd.DataFrame:
    """In the season the estimate first reaches six years: share who file that autumn, by how far
    past 6.0 the estimate lands.  If the estimator over-credited, the just-over group would file less."""
    thr = prm["fa_years"] - prm["fa_tol"]
    f = first_free_agency().set_index("pid")
    ev = events()
    ev = ev[ev.debut.notna() & (ev.dt >= ev.debut)]
    ry = ev[ev.type == "R"].groupby("pid").dt.min().dt.year
    x = sf[(sf.svc_after >= thr) & (sf.svc_before < thr) & (sf.year >= 1977) & (sf.year <= 2020) & ~sf.missed].copy()
    x["fg_off"] = x.pid.map(f.off)
    x["fg_autumn"] = x.pid.map(f.autumn)
    x["r_year"] = x.pid.map(ry)
    reg = _is_regular(x.g.values, x.gs_p.values, x.is_pitcher.values, season_calendar().team_games.reindex(x.year.values).values)
    x = x[(x.fg_off.isna() | (x.fg_off >= x.year)) & (x.r_year.isna() | (x.r_year > x.year)) & reg]
    x["files_now"] = (x.fg_off == x.year) & (x.fg_autumn == True)  # noqa: E712
    x["files_next"] = (x.fg_off == x.year + 1) & (x.fg_autumn == True)  # noqa: E712
    bins = [5.95, 6.05, 6.2, 6.4, 6.6, 6.8, 6.96]
    return x.groupby(pd.cut(x.svc_after, bins, right=False), observed=True).agg(
        n=("files_now", "size"), files_that_autumn=("files_now", "mean"), files_a_year_later=("files_next", "mean"))


# ----------------------------------------------------------------------------------------
# 5 / 6. Counts and stint-map report
# ----------------------------------------------------------------------------------------
def basis_counts() -> dict:
    c = classified_trades()
    out = {}
    out["who"] = c.who.value_counts()
    ml = c[c.who == "major leaguer"]
    out["basis"] = ml.basis.value_counts()
    out["basis_by_decade"] = pd.crosstab((ml.dt.dt.year // 10 * 10).astype(str) + "s", ml.basis, margins=True)
    out["n_after"] = pd.crosstab(ml.basis, ml.n_after.fillna(-1).astype(int).replace(-1, "unknown"), margins=True)
    out["trades"] = c.tid.nunique()
    out["trades_with_major_leaguer"] = ml.tid.nunique()
    out["trades_by_basis"] = ml.groupby("basis").tid.nunique()
    out["later"] = c[c.who == "reached the majors later"].basis.value_counts()
    out["transition_1976"] = int(((ml.dt.dt.year == 1976) & (ml.dt < FREE_AGENCY_START)).sum())
    out["played_out_1976"] = int((ml.evidence == "next Fg (1976 option year)").sum())
    out["inexact_dates"] = int((~c.date_exact).sum())
    return out


def stint_map_report() -> dict:
    m = trade_stint_map()
    label = {"A": "A  from-stint then to-stint, adjacent", "B": "B  played for from-club only",
             "C": "C  played for to-club only (was in from-club's minors)", "D-none": "D  no stints at all that season",
             "?A-multi": "?  same pair of clubs twice", "?A-gap": "?  both clubs, another club in between",
             "?C-back": "?  to-club stint comes BEFORE from-club stint", "?B-multi": "?  two from-club stints, no to-club",
             "?C-multi": "?  two to-club stints, no from-club", "?D-other": "?  stints that season, but for neither club"}
    t = m.case.map(label).value_counts().to_frame("moves")
    t["share"] = t.moves / len(m)
    amb = m.case.str.startswith("?")
    has_pre = m.k > 0
    return dict(n=len(m), table=t, ambiguous=int(amb.sum()), ambiguous_share=amb.mean(),
                calendar_fail=int((~m.calendar_ok).sum()), with_stats_to_date=has_pre.mean(),
                offseason=int((~trades()[trades().who == "major leaguer"].in_season).sum()),
                multi_same_season=int(m.groupby(["pid", "ref"]).size().gt(1).sum()))


# ----------------------------------------------------------------------------------------
# Report
# ----------------------------------------------------------------------------------------
def md_table(df: pd.DataFrame, fmt: dict | None = None, index: bool = True, default: str = "{:.3f}") -> str:
    fmt = fmt or {}
    d = df.reset_index() if index else df.copy()
    cols = [str(c) if not isinstance(c, tuple) else " / ".join(str(x) for x in c if str(x) != "") for c in d.columns]

    def cell(v, c):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return ""
        if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
            return f"{int(v):,}" if abs(int(v)) >= 10000 else str(int(v))
        if isinstance(v, (float, np.floating)):
            f = fmt.get(c, default)
            return f.format(v)
        return str(v)

    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in d.itertuples(index=False):
        lines.append("| " + " | ".join(cell(v, c) for v, c in zip(row, cols)) + " |")
    return "\n".join(lines)


def pct(x: float, nd: int = 0) -> str:
    return f"{100 * x:.{nd}f}%"


SHARE_ERAS = {"1985-86 (arbitration at two years)": (1985, 1986), "1987-99": (1987, 1999), "2000-16": (2000, 2016),
              "1987-2016 pooled": (1987, 2016)}


def fitted_constants() -> dict:
    """Every fitted constant, short keys.  Service-estimator parameters are SERVICE_PARAMS."""
    sh = salary_shares()
    out = {f"svc_{k}": v for k, v in SERVICE_PARAMS.items()}
    out.update(arb_years=ARB_YEARS, arb_years_through_1986=ARB_YEARS_PRE1987,
               free_agency_start=str(FREE_AGENCY_START.date()), reserve_value_seasons=RESERVE_VALUE_SEASONS,
               fa_contract_cap=FA_CONTRACT_CAP, not_debuted_seasons=6)
    for era, (a, b) in (("1985_86", (1985, 1986)), ("1987_99", (1987, 1999)), ("2000_16", (2000, 2016)), ("1987_2016", (1987, 2016))):
        t = sh["tab"](sh["x"][(sh["x"].year >= a) & (sh["x"].year <= b)])
        for c in range(6):
            out[f"share_{era}_class{c}"] = round(float(t.share[c]), 3)
        for c in range(3):
            out[f"x_min_{era}_class{c}"] = round(float(t.median_x_minimum[c]), 2)
    for y, r in sh["market"].rate.items():
        out[f"market_rate_{y}"] = int(round(r, -3))
    return out


def write_report(path: Path | None = None) -> dict:
    import time
    t0 = time.time()
    path = path or Path(__file__).with_suffix(".md")
    prm = SERVICE_PARAMS
    sf = service_frame()
    L = []
    w = L.append

    # ------------------------------------------------------------------ gather
    tune = tuning_table()
    haz = fa_hazard_table(sf)
    cross = crossing_hazard(sf)
    v = fa_error_distribution(sf)
    e = v.err
    arb = arb_step_table(sf)
    sens = sensitivity_on_trades()
    counts = basis_counts()
    fa = fa_contract_study()
    ref = reference_test()
    sbo = service_basis_outcomes()
    res = reserve_horizon()
    sh = salary_shares()
    shb = salary_shares("bref")
    stm = stint_map_report()
    c = classified_trades()
    key = {}
    thr = prm["fa_years"] - prm["fa_tol"]

    err_tab = pd.DataFrame({"players": e.clip(-3, 6).value_counts().sort_index()})
    err_tab.index = [("3+ early" if i == -3 else "6+ late" if i == 6 else f"{int(i):+d}") for i in err_tab.index]
    err_tab.loc["estimate never reaches six years"] = int(e.isna().sum())
    err_tab["share"] = err_tab.players / len(v)
    err_tab.index.name = "first Fg minus estimate (seasons)"
    v["era"] = pd.cut(v.off, [1976, 1989, 1999, 2009, 2021], labels=["1977-89", "1990-99", "2000-09", "2010-21"])
    era_tab = v.groupby("era", observed=True).err.agg(
        players="size", exact=lambda x: (x == 0).mean(), late_by_1=lambda x: (x == 1).mean(), late_by_2_or_more=lambda x: (x >= 2).mean(),
        early_or_never=lambda x: ((x < 0) | x.isna()).mean())
    exact, late, early = (e == 0).mean(), (e > 0).mean(), ((e < 0) | e.isna()).mean()
    key.update(v_n=len(v), v_exact=exact, v_late=late, v_late1=(e == 1).mean(), v_early=early, v_within1=(e.abs() <= 1).mean())

    w("# Control: service time, years of club control, and what controlled seasons cost")
    w("")
    w("Working code: `research/control.py`. Run `python3 research/control.py` from the project root (about 15 seconds); it rewrites this note, "
      "so every number below comes from the pinned raw data. Moves are type `T` rows of the Retrosheet transaction file, 1969-2020, one row per player per trade.")
    w("")
    w("Rule assumptions taken from general knowledge, not read from the data: a service year is 172 days of a roughly 183-day "
      "season; six years of service bring free agency from the 1976-77 offseason on; salary arbitration comes at three "
      "years (two years through the 1986 season). The data can see the last two and agree: first free agencies step up "
      "at an estimate of 6.0 (section 1b), pay steps up at 3.0, and at 2.0 in 1985-86 (sections 1c and 4).")
    w("")
    # ------------------------------------------------------------------ 1
    w("## 1. Service-time estimator")
    w("")
    w("**Inputs** (all dated before the decision): debut date (`sources.people`), games / starts / plate appearances by "
      "completed season (stint file), season calendars (`sources.games`: the median club's first and last game).")
    w("")
    w("**Rule** (`service_frame`, `service_entering`):")
    w("")
    w(f"- *Debut season.* Service-year share available = days from debut to season's end / {prm['year_days']}, capped at 1 "
      "(a shortened season counts in full). Multiply by the roster share below, computed over the club games left after the debut.")
    w(f"- *Roster share from games.* Non-pitchers: games / (club games x r), r = clip({prm['c_pa']} x PA per game, "
      f"{prm['r_min']}, {prm['r_max']}) - an everyday player (about 4 PA a game) is credited the whole window once he appears "
      f"in 60% of the club's games, a bench player (2 PA a game) at 30%. Pitchers: ({prm['w_start']:.0f} x starts + "
      f"{prm['w_relief']} x relief games) / club games / {prm['theta_pit']} - 23 starts or 40 relief games fill a 162-game season. Capped at 1.")
    w(f"- *Later seasons.* Under {prm['k_established']} years banked: credit = roster share (a short season is read as time in the "
      f"minors). At {prm['k_established']} years or more: any season with a game = 1.0 (a short season is read as the injured list).")
    w(f"- *Wholly missed seasons* count 1.0 if he was credited at least {prm['gap_prev_credit']} the season before or has "
      f"{prm['k_gap']:.0f}+ years banked (a year on the injured list); otherwise 0.")
    w(f"- *Thresholds* carry a tolerance of {prm['fa_tol']} years (about nine days): free agency at an estimate of "
      f"{thr:.2f}, arbitration at {ARB_YEARS - prm['fa_tol']:.2f}.")
    w("")
    w("September call-ups need no special rule: the debut-date window gives them about 0.15, and later short stints are credited in proportion to games.")
    w("")
    w("### 1a. How it was tuned")
    w("")
    w("The data hold no service-time ground truth, so two indirect targets were used, each scored as the log-likelihood "
      "gain of a step at the rule's threshold. (A) Does 'estimate of six years' separate player-seasons that end in a first "
      "`Fg` in the filing window (1 October - 20 November) from those that do not (seasons 4-9 years after debut, 1977-2020, no earlier `Fg`/`R`)? "
      "(B) Does the estimate entering a season separate salaries above 1.5x the minimum (Lahman, 2000-2016, players 1-7 years "
      "after debut) - the arbitration step? The two pull in opposite directions on the injured-or-demoted question (A wants short "
      "early seasons credited in full, B does not). The shipped set came from coordinate descent on the two scores, each scaled "
      "by its own best value; a further re-tune moved the combined score by about 1%, so the simpler set was kept. The surface is "
      "flat near it, and the table shows what each rule is worth. "
      "Columns: files = share of those player-seasons ending in a first `Fg`; paid = share paid above 1.5x the minimum; "
      "the last three are the validation of 1b.")
    w("")
    tt = tune[["ll_fa", "ll_arb", "fa_rate_6plus", "fa_rate_under6", "paid_3plus", "paid_under26", "exact", "late", "early"]].copy()
    tt.columns = ["score A", "score B", "files, est 6+", "files, est under 6", "paid, est 3+", "paid, est under 2.6",
                  "exact", "late", "early"]
    w(md_table(tt, fmt={"score A": "{:.0f}", "score B": "{:.0f}"}, default="{:.1%}"))
    w("")
    w("### 1b. Validation against first free agency")
    w("")
    w(f"Validation players: debut 1972 or later; first `Fg` in the filing window of 1977-2021, at least five seasons after the debut "
      f"season; never released before it; a regular in the season just ended (half the club's games, or a pitcher with 15 starts / 35 "
      f"games per 162 - this screens out minor-league, outright and non-tender free agents). n = {len(v):,}. Error = offseason of the "
      f"first `Fg` minus the first offseason in which the estimate is at least {thr:.2f}.")
    w("")
    w(md_table(err_tab, fmt={"share": "{:.1%}"}))
    w("")
    w(f"Exact {pct(exact)}, late {pct(late)}, early {pct(early)}; within one season {pct(key['v_within1'])}. "
      "**The late tail is mostly not estimator error.** A player who reaches six years under a multi-year deal, or re-signs "
      "before filing, has no `Fg` that autumn: the tables below show that only a quarter to four in ten file in the autumn "
      "the estimate first clears six years. Early errors are the estimator's own (he was a free agent before the estimate "
      "allows), apart from a few non-service free agencies that pass the screen.")
    w("")
    w(md_table(era_tab, fmt={c_: "{:.1%}" for c_ in era_tab.columns}))
    w("")
    w("Share of at-risk regulars (no earlier `Fg` or release) whose season ends in a first `Fg`, by estimated service at season's end - the step at six years:")
    w("")
    hz = haz.copy()
    hz.index = [f"{i.left:g} to {i.right:g}" for i in hz.index]
    hz.index.name = "estimated service after the season"
    hz.columns = ["player-seasons", "first Fg that autumn", "rate"]
    w(md_table(hz, fmt={"rate": "{:.1%}"}))
    w("")
    w("The season in which the estimate first clears six years, by where it lands:")
    w("")
    cr = cross.copy()
    cr.index = [f"{i.left:g} to {i.right:g}" for i in cr.index]
    cr.index.name = "estimate after that season"
    cr.columns = ["player-seasons", "files that autumn", "files a year later"]
    w(md_table(cr, fmt={"files that autumn": "{:.1%}", "files a year later": "{:.1%}"}))
    w("")
    base_rate = haz.loc[[i for i in haz.index if i.left >= 4 and i.right <= 5]].pipe(lambda d: d.first_fg.sum() / d.n.sum())
    near = haz.loc[[i for i in haz.index if i.left >= 5.25 and i.right <= 5.95]].pipe(lambda d: d.first_fg.sum() / d.n.sum())
    far = haz.loc[[i for i in haz.index if i.left >= 6.3 and i.right <= 7]].pipe(lambda d: d.first_fg.sum() / d.n.sum())
    marg = cross.iloc[:2].pipe(lambda d: (d.files_that_autumn * d.n).sum() / d.n.sum())
    comf = cross.iloc[2:].pipe(lambda d: (d.files_that_autumn * d.n).sum() / d.n.sum())
    under = (near - base_rate) / far
    over = 1 - marg / comf
    key.update(haz_base=base_rate, haz_near=near, haz_far=far, under_credit_near=under, over_credit_marginal_max=over,
               cross_marg=marg, cross_comf=comf)
    w(f"Reading: the filing rate is {pct(base_rate, 1)} at an estimate of 4-5 years, {pct(near, 1)} at 5.25-5.95 and "
      f"{pct(far, 1)} at 6.3-7.0. If the excess just under the line is all under-credit, about {pct(under)} of the player-seasons the "
      f"estimate puts at 5.25-5.95 have really reached six years. Just over the line (5.95-6.2) the filing rate is {pct(marg)} against "
      f"{pct(comf)} further past it, and more of the just-over group file a year later. Read as over-credit, that is at most "
      f"{pct(over)} of the just-over group - but it is confounded: a man who lands on exactly 6.0 debuted on opening day and "
      "never went down, the profile most often signed to a long deal. Over-credit cannot be separated from contracts with this data.")
    w("")
    w("### 1c. Validation against the arbitration pay step")
    w("")
    w("Share of salaried players paid more than 1.5x that season's minimum, by estimated service entering the season "
      "(Lahman salaries; n = player-seasons). Before 2000 clubs routinely paid pre-arbitration players well above the minimum, so only the "
      "2000-16 column is a clean test of the three-year line; the 1985-86 column shows the two-year rule.")
    w("")
    ab = arb.copy()
    ab.index = [f"{i.left:g} to {i.right:g}" for i in ab.index]
    ab.index.name = "estimated service entering the season"
    ab = ab[[c_ for era in ("1985-86", "1987-99", "2000-16") for c_ in (f"{era} size", f"{era} mean")]]
    ab.columns = [c_.replace(" size", " n").replace(" mean", " paid above") for c_ in ab.columns]
    w(md_table(ab, fmt={c_: ("{:.0f}" if c_.endswith(" n") else "{:.0%}") for c_ in ab.columns}))
    w("")
    w("### 1d. How much the uncertain rules move the answer")
    w("")
    w("Every traded major leaguer of the free-agency era re-classified with all the partial-season rules loosened at once, "
      "tightened at once, and with a naive count of seasons played. The first two are deliberate extremes, so they bound the error:")
    w("")
    sn = sens.drop(columns="n").T
    sn.index = ["same basis as shipped", "flips between service basis and six-plus", "flips between pre-arb and arb",
                "seasons of control unchanged (both on service basis)", "off by one season", "off by two or more"]
    sn.index.name = f"{int(sens.n.iloc[0]):,} traded major leaguers, 1976-77 on"
    w(md_table(sn, default="{:.1%}"))
    w("")
    g_same, s_same = sens.n_after_same_given_both_service.iloc[0], sens.n_after_same_given_both_service.iloc[1]
    key.update(sens_generous_same=g_same, sens_stingy_same=s_same, sens_generous_2plus=sens.n_after_off_by_2plus.iloc[0],
               sens_stingy_2plus=sens.n_after_off_by_2plus.iloc[1], sens_generous_off1=sens.n_after_off_by_1.iloc[0],
               sens_stingy_off1=sens.n_after_off_by_1.iloc[1])
    w(f"The seasons-of-control number is unchanged for {pct(s_same)}-{pct(g_same)} of service-basis players even under the "
      f"extremes, off by one for {pct(key['sens_generous_off1'])}-{pct(key['sens_stingy_off1'])} and off by two or more for about "
      f"{pct(max(key['sens_generous_2plus'], key['sens_stingy_2plus']))}. The true error rate cannot be measured here; it lies under those "
      f"bounds, and the validation's early share ({pct(early)}) is the one direct reading of under-credit. **Working figure, a judgment: "
      "plus or minus one season for roughly one service-basis player in five; two or more is rare.** The players at risk are those "
      f"with up-and-down early seasons or a long injury before {prm['k_established']} years. A regular who came up and stayed is exact "
      "to the day from his debut date.")
    w("")
    # ------------------------------------------------------------------ 2
    w("## 2. `control_years(pid, date)`")
    w("")
    w("Returns `(seasons of control after the reference season, basis)`. The reference season is the season in progress, or "
      "the next season to be played when the date falls in the offseason (from the day after the last regular-season game, the reference "
      "season is next year's). The reference season itself is one more season, or part-season, of control. Prototypes: `control_years` "
      "(one player) and `classify_control` (batch).")
    w("")
    w("| basis | when | seasons after the reference season | reads |")
    w("|---|---|---|---|")
    w(f"| `reserve` | date before {FREE_AGENCY_START.date()} | fixed at {RESERVE_VALUE_SEASONS}, a valuation horizon (below) | the date |")
    w(f"| `pre-arb` | service entering the reference season under {ARB_YEARS - prm['fa_tol']:.2f} ({ARB_YEARS_PRE1987 - prm['fa_tol']:.2f} through 1986) | "
      f"ceil({thr:.2f} - projected service at the end of the reference season) | service estimate |")
    w(f"| `arb` | service from there up to {thr:.2f} | same formula | service estimate |")
    w(f"| `fa-contract` | service {thr:.2f} or more | seasons until his next `Fg` or `R`, capped at {FA_CONTRACT_CAP} | his next Fg/R row - a later record (section 3) |")
    w("| `not-debuted` | no major-league game yet | 6: the clock has not started, so this is a floor | debut date |")
    w("| `unknown` | six-plus years and no later `Fg`/`R` in the file | none; flag it | - |")
    w("")
    w("Projected service at the end of the reference season: for an offseason date, service entering + 1.0 (it assumes he spends the year "
      "in the majors); for an in-season date, service entering + credit to date + the rest of the calendar. Credit to date is the "
      "elapsed share of the season, times the roster share of his pre-trade stints (section 6) unless he is established. "
      "In 1976 a traded player whose next record is an `Fg` that November is treated as playing out his option: 0 seasons after.")
    w("")
    w("**Reserve era.** Clubs held players for as long as they wanted them. For major leaguers traded 1960-1970 "
      f"(n = {res['n']:,}; every following season through 1976 is still reserve-era):")
    w("")
    ten = res["tenure"].reindex(range(0, 13)).ffill()
    rt = pd.DataFrame({"share of his next-12-season positive WAR produced by then": res["cum_all"],
                       "same, counting only WAR for the acquiring club": res["cum_club"],
                       "still playing for the acquiring club that season": [1 - ten[k - 1] for k in range(1, 13)]})
    rt.index.name = "seasons after the reference season"
    w(md_table(rt.loc[[1, 2, 3, 4, 5, 6, 8, 10]], default="{:.0%}"))
    w("")
    key.update(reserve_n=res["n"], reserve_cum6=float(res["cum_all"][6]), reserve_cum6_club=float(res["cum_club"][6]),
               reserve_mean_tenure=res["mean_tenure"], reserve_club_share=res["club_share"])
    w(f"Mean stay with the acquiring club after the reference season: {res['mean_tenure']:.1f} seasons. {pct(res['club_share'])} of "
      "the player's later value was produced for that club; the rest went to clubs it later moved him to. **Recommendation:** present the "
      "basis as \"Reserve clause: the club keeps him as long as it wants\" and value "
      f"{RESERVE_VALUE_SEASONS} seasons after the reference season. {pct(res['cum_all'][6])} of the remaining twelve-year value and "
      f"{pct(res['cum_club'][6])} of what acquiring clubs actually received fall inside that window, and it equals the most a modern "
      "club controls of a player on the day he debuts, so reserve-era and modern trades sit on one scale. There was no market wage "
      "to price against (section 4), so grade reserve-era trades on production alone.")
    w("")
    # ------------------------------------------------------------------ 3 (veterans)
    w("## 3. Veterans: contract length from the next `Fg` / `R`")
    w("")
    w(f"{fa['n_fa']:,} traded major leaguers had six-plus estimated years (free-agency era); {fa['n_unknown']} more have no later "
      "`Fg`/`R` at all. Seasons after the reference season until the next `Fg`/`R`:")
    w("")
    d = fa["dist"].copy()
    d.index = [("7+" if i == 7 else i) for i in d.index]
    d.index.name = "seasons after"
    d.columns = ["traded in season", "traded in offseason", "all"]
    d["ended by Fg"] = fa["dist_evidence"]["Fg"].values
    d["ended by R"] = fa["dist_evidence"]["R"].values
    w(md_table(d))
    w("")
    key.update(fa_n=fa["n_fa"], fa_unknown=fa["n_unknown"], rental_share=fa["rental_share"], rental_fg=fa["rental_fg_share"],
               rental_r=fa["rental_r_share"], off_one_year=fa["off_one_year_share"],
               fa_share_0=fa["dist"].loc[0, "All"] / fa["n_fa"], fa_share_1=fa["dist"].loc[1, "All"] / fa["n_fa"],
               fa_rows_ge2=fa["rows_fa_ge2"], fa_tids_ge2=fa["tids_fa_ge2"], fa_rows_ge3=fa["rows_fa_ge3"], fa_tids_ge3=fa["tids_fa_ge3"],
               fa_rows_gt_cap=fa["rows_fa_gt_cap"])
    w(f"- **In-season deals:** {pct(fa['rental_share'])} of the {fa['n_in_season']:,} veterans traded in season were gone that same "
      f"autumn ({pct(fa['rental_fg_share'])} granted free agency, {pct(fa['rental_r_share'])} released). Offseason deals: "
      f"{pct(fa['off_one_year_share'])} of {fa['n_offseason']} had only the coming season left.")
    w("- A zero is safe: an `Fg` the same autumn cannot be produced by a later extension. Every longer number can be.")
    w("")
    bt2 = fa["breaks"].copy()
    key.update(breaks_n=fa["breaks_n"], break_1=float(bt2.any_new_contract[1]), break_2=float(bt2.any_new_contract[2]),
               break_3=float(bt2.any_new_contract[3]), break_4plus=float(bt2.any_new_contract[4]))
    w(f"**Extension signal from salaries (1985-2016).** {fa['breaks_n']} of these moves have one or more seasons inferred and a "
      f"Lahman salary in every season of the span ({pct(fa['breaks_cov'])} of those in range). A six-plus veteran has no arbitration raises, so a "
      "year-on-year salary change outside x0.67 to x1.5 inside the span marks a new contract that the next-`Fg` rule has silently absorbed:")
    w("")
    bt2.index = [("4+" if i == 4 else i) for i in bt2.index]
    bt2.index.name = "seasons inferred"
    bt2.columns = ["moves", "span contains a new contract", "mean seasons inferred", "mean seasons before the first new contract"]
    w(md_table(bt2, fmt={"span contains a new contract": "{:.0%}", "mean seasons inferred": "{:.2f}", "mean seasons before the first new contract": "{:.2f}"}))
    w("")
    w("The signal is a proxy and moves with the band (share of spans with a break):")
    w("")
    bs_ = fa["breaks_sens"].copy()
    bs_.index.name = "salary ratio band"
    bs_.columns = ["all spans", "1 season inferred", "2 seasons", "3 or more"]
    w(md_table(bs_, default="{:.0%}"))
    w("")
    w("A break at the first transition can also be an extension signed BEFORE the trade taking effect (known at the time), and "
      "an extension at level money leaves no break. Read these as order of magnitude: roughly one inferred span in ten is "
      "contaminated at one season, one in five at two, and about four in ten at three or more.")
    w("")
    w("**Reference test.** *Reference from general knowledge, test only*: publicly reported contract status of well-known traded "
      "players, written from memory, used only to test the reconstruction and never as an input (`REFERENCE_CONTRACTS`). "
      "'Inferred' is the uncapped number; 'shipped' is after the cap.")
    w("")
    vc = pd.crosstab(ref.basis, ref.verdict)
    vc.index.name = "basis the script assigned"
    w(md_table(vc))
    w("")
    rr = ref[ref.verdict != "exact"][["player", "date", "basis", "inferred", "shipped", "reference", "verdict", "note"]].copy()
    for col in ("inferred", "shipped"):
        rr[col] = [("" if pd.isna(x) else str(int(x))) for x in rr[col]]
    w(md_table(rr, index=False))
    w("")
    fa_ref = ref[ref.basis == "fa-contract"]
    key.update(ref_n=len(ref), ref_exact=int((ref.verdict == "exact").sum()), ref_fa_n=len(fa_ref),
               ref_fa_exact=int((fa_ref.verdict == "exact").sum()),
               ref_fa_long=int((fa_ref.verdict == "too long").sum()), ref_fa_short=int((fa_ref.verdict == "too short").sum()),
               ref_unknown=int((ref.basis == "unknown").sum()),
               ref_walk_exact=int(((fa_ref.reference == 0) & (fa_ref.verdict == "exact")).sum()), ref_walk_n=int((fa_ref.reference == 0).sum()))
    w(f"The list over-samples famous long contracts, so its error rate is not the population's. What it shows: walk years are "
      f"right ({key['ref_walk_exact']} of {key['ref_walk_n']} on this basis; the miss is an extension signed as part of the trade). Errors run both "
      f"ways: too long when the acquiring club extended him before he filed ({key['ref_fa_long']}), too short when he was released "
      f"mid-contract or opted out ({key['ref_fa_short']}). And the service basis protects walk-year players short of six years from the worst "
      "case (Piazza 1998: seven seasons by the next-`Fg` rule, zero by service).")
    w("")
    w(f"**Recommended rule.** For six-plus veterans: seasons after the reference season = min(seasons to the next `Fg`/`R`, {FA_CONTRACT_CAP}); "
      f"`unknown` when there is no later `Fg`/`R`. The cap binds on {fa['rows_fa_gt_cap']} rows ({pct(fa['rows_fa_gt_cap'] / fa['n_fa'], 1)} of the "
      "basis). It limits how much of a post-trade extension can leak in, and years four and later of a veteran contract carry "
      "little surplus either way.")
    w("")
    w("**Is the residual noise acceptable?** For 0 and 1 seasons, yes: that is "
      f"{pct(key['fa_share_0'] + key['fa_share_1'])} of the basis; the zero is exact and the one is wrong about one time in ten "
      "(4% to 23% across the bands above). "
      f"For 2 and 3+ it is not good enough to ship unmarked: {fa['rows_fa_ge2']} rows in {fa['tids_fa_ge2']} trades "
      f"({pct(fa['tids_fa_ge2'] / fa['tids_total'], 1)} of all trades), of which {fa['rows_fa_ge3']} rows in {fa['tids_fa_ge3']} trades are 3+. "
      "Options: (a) keep those trades out of the daily pool; (b) hand-check the contract for the ones that make the pool, a few hundred "
      "lookups at most; (c) ship with the cap and an 'approximate' flag, accepting an error of a season or more on roughly a third of them.")
    w("")
    w(f"The {fa['n_unknown']} unknowns: " + "; ".join(f"{k}: {v_}" for k, v_ in fa["unknown_split"].items()) +
      ". Do not back-fill them from his last game: that is his future, not his contract.")
    w("")
    w("**The service basis on the same footing** (a league-wide diagnostic, not an input): traded players on the service basis, "
      "reference season through 2014. Seasons that actually passed before the next `Fg`/`R`, against the estimate:")
    w("")
    sbo.index.name = "he left"
    w(md_table(sbo))
    w("")
    w("Control is an option, not a forecast: most traded pre-arbitration players are let go before the six years are up. "
      "On the arbitration basis, 'later' rows are deals that ran past six years (or over-credit); 'sooner' with an October-November `Fg` "
      "is under-credit or outright free agency; a December-March `Fg` is a non-tender.")
    w("")
    # ------------------------------------------------------------------ 4 (cost)
    w("## 4. What controlled seasons cost")
    w("")
    w("Market rate of a season = total salary / total positive WAR of players entering it with six or more estimated years "
      "(Lahman salaries; a paid player with no WAR row counts with zero). Share(class) = class salary / (rate x class positive WAR). "
      "Class = whole years of estimated service entering the season.")
    w("")
    rows = {}
    for era, (a, b) in SHARE_ERAS.items():
        t = sh["tab"](sh["x"][(sh["x"].year >= a) & (sh["x"].year <= b)])
        rows[era] = t.share.reindex(range(6))
    st_ = pd.DataFrame(rows).T
    st_.columns = [f"class {i}" for i in range(6)]
    st_.index.name = "seasons"
    w(md_table(st_, default="{:.2f}"))
    w("")
    bs = bootstrap_shares(sh["x"], 2000, 2016)
    bs2 = bootstrap_shares(sh["x"], 1987, 1999)
    yr = sh["yearly"].loc[1987:2016, range(6)]
    ci = pd.DataFrame({"2000-16, 90% interval": [f"{bs.lo[i]:.2f}-{bs.hi[i]:.2f}" for i in range(6)],
                       "1987-99, 90% interval": [f"{bs2.lo[i]:.2f}-{bs2.hi[i]:.2f}" for i in range(6)],
                       "single seasons 1987-2016, min-max": [f"{yr[i].min():.2f}-{yr[i].max():.2f}" for i in range(6)]},
                      index=[f"class {i}" for i in range(6)])
    ci.index.name = "service class"
    w("Intervals from a bootstrap that resamples whole seasons, and the spread of single-season values:")
    w("")
    w(md_table(ci))
    w("")
    xm, ns = {}, {}
    for era, (a, b) in SHARE_ERAS.items():
        t = sh["tab"](sh["x"][(sh["x"].year >= a) & (sh["x"].year <= b)])
        xm[era] = t.median_x_minimum.reindex(range(6))
        ns[era] = t.n.reindex(range(7))
    xm = pd.DataFrame(xm).T
    xm.columns = [f"class {i}" for i in range(6)]
    xm.index.name = "seasons"
    w("Pre-arbitration pay is close to flat rather than proportional to production, so a multiple of the minimum is the better "
      "model for classes 0-2. Median salary as a multiple of that season's minimum (the 3rd percentile of listed salaries):")
    w("")
    w(md_table(xm, default="{:.2f}"))
    w("")
    nn = pd.DataFrame(ns).T
    nn.columns = [f"class {i}" for i in range(6)] + ["six-plus"]
    nn.index.name = "seasons"
    w("Player-seasons behind each cell:")
    w("")
    w(md_table(nn.astype(int)))
    w("")
    mk = sh["market"]
    mkt = pd.DataFrame({"$ million per positive WAR": mk.rate / 1e6}).T
    mkt.index.name = "season"
    w("Market rate among six-plus players:")
    w("")
    w(md_table(mkt.loc[:, [y for y in mk.index if y % 2 == 1 or y == 2016]], default="{:.2f}"))
    w("")
    rows = {}
    for era, (a, b) in {"1977-84 (15-30% of players covered)": (1977, 1984), "1985-86": (1985, 1986),
                        "2000-16": (2000, 2016), "2017-19 (about 60% covered)": (2017, 2019)}.items():
        t = shb["tab"](shb["x"][(shb["x"].year >= a) & (shb["x"].year <= b)])
        rows[era] = t.share.reindex(range(6))
    sb_ = pd.DataFrame(rows).T
    sb_.columns = [f"class {i}" for i in range(6)]
    sb_.index.name = "seasons, B-Ref salary column"
    key.update({f"bref_2017_19_c{i}": float(sb_.iloc[3, i]) for i in (3, 4, 5)})
    w("Rough check outside 1985-2016 with the salary column of the WAR file (partial, non-random coverage; not for fitting):")
    w("")
    w(md_table(sb_, default="{:.2f}"))
    w("")
    key.update({f"share_2000_16_c{i}": float(st_.loc["2000-16"].iloc[i]) for i in range(6)})
    key.update({f"share_1987_99_c{i}": float(st_.loc["1987-99"].iloc[i]) for i in range(6)})
    key.update({f"share_1985_86_c{i}": float(st_.loc["1985-86 (arbitration at two years)"].iloc[i]) for i in range(6)})
    w("**Recommendation.** Use the era rows as the constants: 2000-16 for reference seasons 2000 on, 1987-99 for 1987-1999, and the "
      "1985-86 row (where class 2 is already an arbitration year) for 1977-1986. Arbitration-class shares fell by a quarter to a third "
      "between the two modern eras, so one pooled number would misprice both; the rough 2017-19 check suggests they kept falling, so the "
      "2000-16 row may overstate arbitration cost for the last few seasons of the game. The 1985-86 row rests on two seasons and "
      "1977-84 has no usable salary data: treat costs before 1985 as approximate. Before the 1976-77 offseason there "
      "is no market rate to take a share of.")
    w("")
    # ------------------------------------------------------------------ 5 (counts)
    w("## 5. Counts by basis (trades 1969-2020)")
    w("")
    who = counts["who"]
    w(f"{counts['trades']:,} trades, {len(c):,} player rows: {who['major leaguer']:,} had already debuted, "
      f"{who['reached the majors later']:,} debuted later, {who['never reached the majors (name only)']:,} never did (name only). "
      f"{counts['inexact_dates']} rows have an incomplete date (day unknown is read as the 15th, month unknown as an offseason date).")
    w("")
    bt = counts["basis_by_decade"].copy()
    bt.index.name = "traded major leaguers"
    w(md_table(bt))
    w("")
    w("Seasons of control after the reference season, traded major leaguers:")
    w("")
    w(md_table(counts["n_after"]))
    w("")
    tb = counts["trades_by_basis"]
    bc = counts["basis"]
    key.update(trades=counts["trades"], player_rows=len(c), major_leaguers=int(who["major leaguer"]),
               debuted_later=int(who["reached the majors later"]), never=int(who["never reached the majors (name only)"]),
               **{f"basis_{k.replace('-', '_')}": int(v_) for k, v_ in bc.items()})
    w("Trades with at least one player on each basis: " + ", ".join(f"{k} {int(v_):,}" for k, v_ in tb.items()) +
      f" (of {counts['trades_with_major_leaguer']:,} trades that include a major leaguer). "
      f"{counts['transition_1976']} of the reserve rows are 1976 trades, made when the end of the reserve system was in sight but before "
      f"the first free-agent class; {counts['played_out_1976']} of them are caught by the option-year rule. Present 1976 with care.")
    w("")
    # ------------------------------------------------------------------ 6
    w("## 6. \"This season to date\" from stints")
    w("")
    w("The WAR file has one row per player-season-club stint, in playing order. For a move dated inside a season, "
      "`pre_trade_stints(pid, date, from_team, to_team)` returns k: stints 1..k are the season to date. Rule, in order:")
    w("")
    w("- A: the from-club's stint is immediately followed by the to-club's stint. k is that from-stint.")
    w("- B: he played for the from-club but not afterwards for the to-club. k is his last from-stint.")
    w("- C: he played for the to-club but not before it for the from-club (he was in its minors). k is the stint before his first to-stint, usually 0.")
    w("- D: no stints at all that season. k = 0.")
    w("")
    w("Then a calendar check: the from-stint's games may not exceed the games the from-club had played before the date, nor the "
      "to-stint's the games the to-club had left. For offseason moves the season to date is empty and the last completed season is the form line.")
    w("")
    w(f"All {stm['n']:,} in-season trades of players who had debuted, 1969-2020:")
    w("")
    w(md_table(stm["table"], fmt={"share": "{:.1%}"}))
    w("")
    key.update(stint_amb=stm["ambiguous_share"], stint_n=stm["n"], stint_amb_n=stm["ambiguous"], stint_cal_fail=stm["calendar_fail"],
               stint_with_stats=stm["with_stats_to_date"], stint_case_a=float(stm["table"].share.iloc[0]))
    w(f"Ambiguous: {stm['ambiguous']} of {stm['n']:,} ({pct(stm['ambiguous_share'], 1)}); the calendar check fails on {stm['calendar_fail']} more. "
      f"{pct(stm['with_stats_to_date'])} of in-season moves have major-league stats to date. The rest were in the minors, so "
      "the card has no current-season line for them. One limit the rule cannot see: under case B, a player sent to the "
      "to-club's minors who came back to the from-club later the same season would have his whole from-stint counted as 'to date', because "
      "the file splits stints by club, not by date. Flag ambiguous and failed rows rather than guessing.")
    w("")
    # ------------------------------------------------------------------ leak notes
    w("## 7. What is knowable on the decision date")
    w("")
    w("- Debut date, and games / starts / PA of completed seasons: public record on the date. The estimator reads only "
      "seasons before the reference season; for an in-season move it adds only the stints that ended at or before the move.")
    w("- Season calendar: the schedule is published before the season. For 1972, 1981, 1994, 1995 and 2020 the script uses the season as "
      "played and scales it to one full year. A trade made before a stoppage would have assumed a normal calendar; the only number that "
      "moves is a rookie's projected service for that season, by at most about 0.15 years. Whether strike days earned service is a rule "
      "question the data cannot answer: if they did, a mid-1994 debutant is under-credited by up to that much.")
    w("- Reserve or free-agency era: the date itself.")
    w("- Next `Fg`/`R` for six-plus veterans: NOT knowable on the date. It stands in for the contract's known end date and is wrong when "
      "the contract changed after the trade (section 3 measures how often). It is the only input here that reads the move's own future.")
    w("- Salary shares and the service-estimator constants: league-wide fits on 1977-2021 seasons. No single move drives them, but "
      "they are fit on the same seasons the game draws from.")
    w("- A not-yet-debuted player who has an id rather than a bare name is one who later reached the majors. The basis does "
      "not use that: named-only minor leaguers get the same 'not-debuted, six seasons' answer.")
    w("")
    w("## 8. Constants")
    w("")
    w("`fitted_constants()` returns these (plus the yearly market rate). Service-estimator parameters carry the `svc_` prefix; "
      "`share_<era>_class<k>` is salary as a share of the market rate; `x_min_<era>_class<k>` is the median pre-arbitration salary as a multiple of the minimum.")
    w("")
    w("```json")
    import json
    w(json.dumps({k: v_ for k, v_ in fitted_constants().items() if not k.startswith("market_rate_")}, indent=1))
    w("```")
    w("")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    key["seconds"] = time.time() - t0
    return key


def main() -> None:
    key = write_report()
    out = Path(__file__).with_suffix(".md")
    print(f"wrote {out}")
    for k, v in key.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")
    print("constants:")
    for k, v in fitted_constants().items():
        if not k.startswith("market_rate_"):
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
