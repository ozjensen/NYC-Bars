"""Free-agent contract reconstruction and the market price of a win.

Run from the project root:   python3 research/contracts.py
Writes data/derived/research_fa_contracts.csv and data/derived/research_price_of_win.csv
and prints every table quoted in research/contracts.md (well under a minute).

The Retrosheet transaction file has no contract terms. This module rebuilds, for every
free-agent signing (type F), (a) the length of the deal from the NEXT time the player
left the club's control (free agency granted, release, new signing, retirement) and
(b) the money from season salary lists (Lahman 1985-2016, Baseball-Reference elsewhere).

Everything here that looks past the signing date does so only to RECOVER a fact that was
public on the signing date (how many years, how much money). contracts.md says how often
that recovery is contaminated by later events (extensions, options, opt-outs, releases).

All functions are plain and importable; nothing runs at import.
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import metric, sources  # noqa: E402

FIRST_YEAR, LAST_YEAR = 1969, 2020          # signing years used by the game
LAHMAN_SAL = (1985, 2016)                   # seasons with a Lahman salary list
BREF_LISTLIKE = (2017, 2019)                # seasons where B-R coverage ~ an opening-day list
MILB_PLACEHOLDER = 100_000.0                # B-R writes $100,000 for minor-league deals, 2018+
CENSOR_SEASON = 2022                        # the transaction file stops in Feb 2022

# --- the rule set (constants chosen in this study; contracts.md section 3) -------------
MAX_TRUSTED_LEN = 5        # reconstructed lengths above this are flagged, never trusted
SERVICE_FOR_FA = 6.0       # estimated years of big-league service that make a six-year free agent
CHEAP_MULT = 2.5           # a "multi-year" deal starting at <= this x league minimum is club control
NEAR_MIN_MULT = 1.15       # first-year salary <= this x league minimum => "near minimum"
LATE_FA_MMDD = 1121        # a grant of free agency on/after Nov 21 is a non-tender or termination
MASS_DAY_MIN_N = 20        # a date with >= this many grants ...
MASS_DAY_MAX_PLAYED = 0.70 # ... of whom < this share played in the majors = minor-league FA day
PAID_THROUGH_MIN = 0.5     # a later salary-list row counts as the same contract if >= this x prior pay
PROJ_SHRINK = 0.8          # placeholder projection: 0.8 * (5,4,3)/12 weighted prior WAR
PROJ_W = (5, 4, 3)
TRACK_PA, TRACK_OUTS = 300, 240   # "big-league track record": PA or outs over the prior 3 seasons

_END_FA = {"Fg", "FG"}
_END_OTHER = {"R": "release", "F": "next_signing", "Fo": "next_signing", "Z": "retired", "Hv": "retired"}
_MOVES = {"T", "P", "W", "C", "X", "A", "U", "L", "D", "Dm", "Tp", "Wf"}   # contract travels with him


# ------------------------------------------------------------------------- calendar
@functools.lru_cache(maxsize=None)
def season_calendar() -> dict:
    """{year: (first regular-season game, last regular-season game)} from the game logs."""
    g = sources.games()
    cal = g.groupby("year").date.agg(["min", "max"])
    return {int(y): (r["min"], r["max"]) for y, r in cal.iterrows()}


def _bounds(year: int):
    cal = season_calendar()
    if year in cal:
        return cal[year]
    return pd.Timestamp(year, 4, 5), pd.Timestamp(year, 10, 1)   # seasons outside the game logs


def tran_timestamp(date: str) -> tuple[pd.Timestamp, bool]:
    """'yyyymmdd' -> (timestamp, exact?). Unknown day -> the 15th; unknown month -> Feb 15
    (the readme says '0000' means 'some time before the start of that season')."""
    y, m, d = int(date[:4]), int(date[4:6]), int(date[6:8])
    exact = m > 0 and d > 0
    if m == 0:
        m, d = 2, 15
    elif d == 0:
        d = 15
    return pd.Timestamp(y, m, d), exact


def season_phase(ts: pd.Timestamp) -> tuple[int, str]:
    """(calendar year, 'pre' | 'in' | 'post') relative to that year's regular season."""
    first, last = _bounds(ts.year)
    if ts < first:
        return ts.year, "pre"
    if ts <= last:
        return ts.year, "in"
    return ts.year, "post"


def first_season_covered(ts: pd.Timestamp) -> tuple[int, bool]:
    """Season a deal signed on `ts` first covers, and whether it was signed in-season."""
    y, ph = season_phase(ts)
    return (y + 1, False) if ph == "post" else (y, ph == "in")


def last_season_covered(ts: pd.Timestamp) -> tuple[int, bool]:
    """Last season covered by a deal that ended on `ts`, and whether it ended in-season."""
    y, ph = season_phase(ts)
    return (y - 1, False) if ph == "pre" else (y, ph == "in")


# ------------------------------------------------------------------------- salaries
@functools.lru_cache(maxsize=None)
def salary_rows() -> pd.DataFrame:
    """Long salary table: pid, year, team, salary, src ('lahman' | 'bref' | 'bref_milb').

    Lahman is used wherever it has the player-season; Baseball-Reference fills the rest.
    B-R's $100,000 rows from 2018 on are a placeholder for minor-league contracts; they are
    kept as src='bref_milb' and treated everywhere as 'no major-league salary'.
    """
    lah = sources.salaries().copy()
    lah = lah[lah.salary > 0]
    lah["src"] = "lahman"
    st = metric.player_stints()
    br = st[st.salary.notna() & (st.salary > 1)][["pid", "year", "team", "salary"]].copy()
    br["src"] = "bref"
    br.loc[(br.year >= 2018) & (br.salary == MILB_PLACEHOLDER), "src"] = "bref_milb"
    have = set(zip(lah.pid, lah.year))
    br = br[[(p, y) not in have for p, y in zip(br.pid, br.year)]]
    out = pd.concat([lah[["pid", "year", "team", "salary", "src"]], br], ignore_index=True)
    return out.sort_values(["pid", "year"]).reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def _salary_index() -> dict:
    idx: dict = {}
    for pid, year, team, salary, src in salary_rows().itertuples(index=False):
        idx.setdefault((pid, int(year)), []).append((team, float(salary), src))
    return idx


def salary_for(pid: str, year: int, team: str | None = None):
    """(salary, src) for a player-season; prefers the row for `team`, else the largest row
    (a released player re-signed at the minimum shows up twice). (nan, None) if no row."""
    rows = _salary_index().get((pid, int(year)))
    if not rows:
        return np.nan, None
    if team is not None:
        for t, s, src in rows:
            if t == team:
                return s, src
    t, s, src = max(rows, key=lambda r: r[1])
    return s, src


@functools.lru_cache(maxsize=None)
def league_minimum() -> pd.Series:
    """League minimum salary by season, read off the salary lists themselves: the most
    common value in the bottom third of a full list. Thin lists (before 1985, 2020-22) use
    the 2nd percentile / interpolation. Only used for the cheap-deal flags."""
    sr = salary_rows()
    sr = sr[sr.src != "bref_milb"]
    out = {}
    for y, s in sr.groupby("year").salary:
        if y < 1960:
            continue
        vc = s[s <= s.quantile(0.35)].value_counts()
        if len(s) >= 500 and vc.iloc[0] >= 15 and vc.index[0] <= 1.05 * s.quantile(0.10):
            out[int(y)] = float(vc.index[0])
        elif y < 1985:
            out[int(y)] = float(s.quantile(0.02))
        else:
            out[int(y)] = np.nan
    m = pd.Series(out).sort_index()
    m = m.reindex(range(int(m.index.min()), int(m.index.max()) + 1)).interpolate()
    m.loc[:1984] = m.loc[:1984].cummax()
    return m


# ------------------------------------------------------------------- playing record
@functools.lru_cache(maxsize=None)
def _season_index() -> dict:
    ps = metric.player_seasons()
    return {(p, int(y)): (w, pa, ip, g, gs, isp) for p, y, w, pa, ip, g, gs, isp in
            zip(ps.pid, ps.year, ps.war, ps.pa, ps.ipouts, ps.g, ps.gs_p, ps.is_pitcher)}


@functools.lru_cache(maxsize=None)
def _player_years() -> dict:
    ps = metric.player_seasons()
    return ps.groupby("pid").year.apply(lambda s: sorted(int(y) for y in s)).to_dict()


@functools.lru_cache(maxsize=None)
def _stint_teams() -> dict:
    st = metric.player_stints()
    d: dict = {}
    for p, y, t in zip(st.pid, st.year, st.team):
        d.setdefault((p, int(y)), set()).add(t)
    return d


@functools.lru_cache(maxsize=None)
def _schedule_scale() -> dict:
    """Season length relative to 162 games (strike years, 2020)."""
    t = sources.teams()
    return (t.groupby("year").g.max() / 162.0).clip(upper=1.0).to_dict()


def projected_war(pid: str, season: int) -> float:
    """Placeholder projection for `season` from the three completed seasons before it:
    0.8 * (5*WAR[y-1] + 4*WAR[y-2] + 3*WAR[y-3]) / 12, missing seasons = 0, floored at 0."""
    idx = _season_index()
    tot = sum(w * idx.get((pid, season - k - 1), (0.0,))[0] for k, w in enumerate(PROJ_W))
    return max(0.0, PROJ_SHRINK * tot / sum(PROJ_W))


def track_record(pid: str, season: int) -> tuple[float, float, int]:
    """(PA, outs pitched, seasons played) over the three seasons before `season`."""
    idx = _season_index()
    pa = ip = n = 0
    for k in (1, 2, 3):
        r = idx.get((pid, season - k))
        if r:
            pa += r[1]; ip += r[2]; n += 1
    return pa, ip, n


def service_estimate(pid: str, season: int) -> float:
    """Rough years of big-league service before `season`, from games played: a season counts
    in full at 120 games (hitter), 26 starts or 50 appearances (pitcher), pro rata below
    that, scaled for short seasons. Time on the injured list is NOT seen and bench players
    are short-changed, so this runs low; it is only used where the way a player became free
    already casts doubt (see _club_control_risk)."""
    idx, scale = _season_index(), _schedule_scale()
    tot = 0.0
    for y in _player_years().get(pid, ()):
        if y >= season:
            break
        _w, _pa, _ip, g, gs, isp = idx[(pid, y)]
        k = scale.get(y, 1.0)
        full = max(gs / (26 * k), g / (50 * k)) if isp else g / (120 * k)
        tot += min(1.0, full)
    return tot


# ------------------------------------------------------- free-agency grant classes
@functools.lru_cache(maxsize=None)
def minor_league_fa_days() -> frozenset:
    """Dates on which a block of minor-league free agents was declared: >= 20 grants of
    which fewer than 70% had played in the majors that season. (1983-2021: one or two days
    a year, Oct 15 until 2006, late October / early November since.)"""
    t = sources.transactions()
    fg = t[t.type.isin(_END_FA) & t.pid.notna()]
    idx = _season_index()
    played = np.array([(p, y) in idx for p, y in zip(fg.pid, fg.year)])
    d = pd.DataFrame({"date": fg.date.values, "played": played}).groupby("date").played.agg(["size", "mean"])
    return frozenset(d[(d["size"] >= MASS_DAY_MIN_N) & (d["mean"] < MASS_DAY_MAX_PLAYED)].index)


def grant_class(ts: pd.Timestamp) -> str:
    """Class of a free-agency grant by its date alone (knowable on that date):
    'minor_fa_day' block declaration of minor-league free agents (from 2007 the same day
                   is sometimes used for major-league free agents, so service breaks the tie),
    'window'       the normal post-season window up to Nov 20,
    'late'         Nov 21 - spring: non-tender or contract termination,
    'midseason'    during a season (elected free agency after an outright)."""
    if ts.strftime("%Y%m%d") in minor_league_fa_days():
        return "minor_fa_day"
    _y, ph = season_phase(ts)
    if ph == "in":
        return "midseason"
    if ph == "pre" or ts.month * 100 + ts.day >= LATE_FA_MMDD:
        return "late"
    return "window"


# ------------------------------------------------------------------ reconstruction
@functools.lru_cache(maxsize=None)
def _player_events() -> dict:
    """{pid: [(ts, exact, type, from_team, to_team), ...]} in time order."""
    t = sources.transactions()
    t = t[t.pid.notna()]
    rows = []
    for i, (date, time, typ, frm, to, pid) in enumerate(zip(t.date, t.time, t.type, t.from_team, t.to_team, t.pid)):
        ts, exact = tran_timestamp(date)
        rows.append((pid, ts, time or "0", i, exact, typ, frm, to))
    rows.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    ev: dict = {}
    for pid, ts, _time, _i, exact, typ, frm, to in rows:
        ev.setdefault(pid, []).append((ts, exact, typ, frm, to))
    return ev


@functools.lru_cache(maxsize=None)
def _mlb_codes() -> frozenset:
    return frozenset(sources.teams().team.dropna())


def _find_end(events: list, i: int):
    """Walk forward from signing events[i] to whatever ended that contract.
    Returns (end_how, end_ts, n_moves, minors_draft, last_club)."""
    mlb = _mlb_codes()
    sign_ts, club = events[i][0], events[i][4]
    n_moves, minors_draft = 0, False
    for ts, _exact, typ, _frm, to in events[i + 1:]:
        if typ in _END_FA:
            return "fa", ts, n_moves, minors_draft, club
        if typ == "Fv" and (ts - sign_ts).days <= 150 and n_moves == 0:
            return "voided", ts, n_moves, minors_draft, club
        if typ in _END_OTHER:
            return _END_OTHER[typ], ts, n_moves, minors_draft, club
        if typ in _MOVES:
            if to and to not in mlb:
                return "sold_abroad", ts, n_moves, minors_draft, club
            if typ in ("D", "Dm"):
                minors_draft = True
            if to:
                n_moves += 1
                club = to
    return "no_event", None, n_moves, minors_draft, club


def _paid_through(pid: str, club: str, after_season: int, stop_before: int) -> int:
    """Last consecutive season after `after_season` in which `club` still carried the player
    on a Lahman salary list at >= half his previous pay (released, retired and injured
    players stay on those lists while the contract pays; a buyout or a minimum-salary
    return does not count). `stop_before` = first season of his next deal with that club."""
    idx = _salary_index()
    y = after_season
    prev = salary_for(pid, y)[0]
    while y + 1 < stop_before and y + 1 <= LAHMAN_SAL[1]:
        rows = [s for t, s, src in idx.get((pid, y + 1), ()) if t == club and src == "lahman"]
        if not rows or (prev == prev and max(rows) < PAID_THROUGH_MIN * prev):
            break
        y, prev = y + 1, max(rows)
    return y


def _club_control_risk(entry: str, entry_grant: str, service: float, sal1: float, mn: float) -> bool:
    """Could the seasons after year one be the club keeping a player it controlled (reserve
    clause / arbitration) rather than years of the contract he signed? Uses only facts on
    file at signing: how he became free, his games played, the first-year salary."""
    if sal1 == sal1 and mn == mn and sal1 <= CHEAP_MULT * mn:
        return True                                    # real multi-year deals do not start this cheap
    if entry == "fa" and entry_grant == "window" and sal1 == sal1:
        return False                                   # declared in the six-year window, paid like it
    return service < SERVICE_FOR_FA                    # non-tender / minor-league FA / release / no salary


def reconstruct_contracts(first_year: int = FIRST_YEAR, last_year: int = LAST_YEAR) -> pd.DataFrame:
    """One row per free-agent signing (type F) dated first_year..last_year.

    est_length = seasons from the first season the deal covers to the last season before
    the player next left the club's control. `end_how` says what ended it:
      fa            free agency granted after a season      -> length is a real estimate
      fa_midseason  elected free agency during a season     -> lower bound
      release       released                                -> lower bound
      next_signing  a new signing with no recorded exit     -> lower bound
      retired       no later transaction, career over       -> lower bound
      sold_abroad   sold to a club outside the majors       -> lower bound
      censored      no end on file by Feb 2022, still active-> lower bound
    For release / retired ends the length is extended through later seasons in which the
    club still carried him on a Lahman salary list (`paid_through_used`).

    `length_conf` is the rule set's verdict: 'ok', or the reason the length is not trusted.
    """
    ev = _player_events()
    years = _player_years()
    lmin = league_minimum()
    teams_of = _stint_teams()
    names = sources.people().set_index("pid").name.to_dict()
    recs = []
    for pid, events in ev.items():
        yrs = years.get(pid, [])
        last_played = yrs[-1] if yrs else 0
        for i, (ts, exact, typ, _frm, to) in enumerate(events):
            if typ != "F" or not (first_year <= ts.year <= last_year):
                continue
            # ---- how he came to be free (all of it on file before the signing)
            prev = events[i - 1] if i > 0 else None
            prev_type = prev[2] if prev else ""
            from_club = prev[3] if prev and prev[2] in (_END_FA | {"R"}) else ""
            entry = "fa" if prev_type in _END_FA else ("release" if prev_type == "R" else "other")
            entry_grant = grant_class(prev[0]) if entry == "fa" else ""
            days_free = (ts - prev[0]).days if entry in ("fa", "release") else np.nan
            # ---- seasons covered
            s1, in_season = first_season_covered(ts)
            end_how, end_ts, n_moves, minors_draft, last_club = _find_end(events, i)
            if end_how == "voided":
                continue
            end_grant = ""
            if end_ts is not None:
                sN, end_mid = last_season_covered(end_ts)
                if end_how == "fa":
                    end_grant = grant_class(end_ts)
                    if end_mid:
                        end_how = "fa_midseason"
            elif last_played >= 2021:               # still playing when the file stops
                end_how, sN = "censored", max(CENSOR_SEASON, s1)
            else:
                end_how, sN = "retired", max(last_played, s1 - 1)
            paid_used, event_length = False, max(0, sN - s1 + 1)
            if end_how not in ("fa", "censored") and sN >= s1:
                nxt = [first_season_covered(e[0])[0] for e in events[i + 1:] if e[2] == "F" and e[4] == last_club]
                pt = _paid_through(pid, last_club, sN, min(nxt) if nxt else 9999)
                if pt > sN:
                    sN, paid_used = pt, True
            length = max(0, sN - s1 + 1)
            # ---- money
            sal1, src1 = salary_for(pid, s1, to)
            milb_marker = src1 == "bref_milb"
            if milb_marker:
                sal1 = np.nan
            sals = []
            for y in range(s1, s1 + min(length, 15)):
                s, src = salary_for(pid, y, to if y == s1 else None)
                sals.append(np.nan if src == "bref_milb" else s)
            got = [s for s in sals if s == s]
            got_cap = [s for s in sals[:MAX_TRUSTED_LEN] if s == s]
            if length == 0 or not got:
                cov = "none"
            elif len(got) == length:
                cov = "full"
            elif sal1 == sal1:
                cov = "partial_with_first"
            else:
                cov = "partial_no_first"
            # ---- playing record known on the signing date
            proj = projected_war(pid, s1)
            pa3, ip3, n3 = track_record(pid, s1)
            service = service_estimate(pid, s1)
            played_s1 = (pid, s1) in teams_of
            # ---- minor-league-deal evidence
            listed_year = LAHMAN_SAL[0] <= s1 <= LAHMAN_SAL[1] or BREF_LISTLIKE[0] <= s1 <= BREF_LISTLIKE[1]
            mn = lmin.get(s1, np.nan)
            near_min = bool(sal1 == sal1 and mn == mn and sal1 <= NEAR_MIN_MULT * mn)
            reasons = []
            if length == 0:
                reasons.append("gone_before_opening_day")
            if milb_marker:
                reasons.append("bref_minor_league_marker")
            if minors_draft:
                reasons.append("later_minor_league_or_rule5_draft")
            if sal1 != sal1 and listed_year and not milb_marker:
                reasons.append("not_on_salary_list")
            if sal1 != sal1 and not listed_year and not played_s1:
                reasons.append("no_salary_no_mlb_games")
            if near_min:
                reasons.append("near_minimum_salary")
            if in_season and sal1 != sal1:
                reasons.append("in_season_no_salary")
            # ---- the rule set's verdict on the length
            if length == 0:
                conf = "no_season_covered"
            elif end_how != "fa":
                conf = "lower_bound_" + end_how
            elif length == 1:
                conf = "ok"
            elif _club_control_risk(entry, entry_grant, service, sal1, mn):
                conf = "club_control_risk"
            elif end_grant == "late":
                conf = "late_grant_end"
            elif length > MAX_TRUSTED_LEN:
                conf = "over_cap_extension_suspected"
            else:
                conf = "ok"
            recs.append(dict(
                signing_date=ts.strftime("%Y-%m-%d"), date_exact=exact, pid=pid, name=names.get(pid, ""),
                from_club=from_club, to_club=to, entry=entry, entry_grant=entry_grant, days_free=days_free,
                resigned_same_club=bool(from_club and from_club == to), in_season=in_season,
                first_season=s1, last_season=sN, est_length=length, event_length=event_length,
                end_how=end_how, end_date=end_ts.strftime("%Y-%m-%d") if end_ts is not None else "",
                end_grant=end_grant, paid_through_used=paid_used, n_moves=n_moves, length_conf=conf,
                first_year_salary=sal1, salary_src=src1 or "",
                est_aav=float(np.mean(got)) if got else np.nan,
                est_aav_capped=float(np.mean(got_cap)) if got_cap else np.nan,
                n_salary_years=len(got), salary_cov=cov, league_min=mn, near_min=near_min,
                likely_minor=bool(reasons), minor_reasons=";".join(reasons),
                proj_war=round(proj, 3), service_est=round(service, 2),
                pa_prev3=pa3, ipouts_prev3=ip3, seasons_prev3=n3, played_first_season=played_s1,
            ))
    df = pd.DataFrame(recs)
    df["winter"] = df.first_season - 1                      # winter 1992 = the 1992-93 off-season
    return df.sort_values(["signing_date", "pid"]).reset_index(drop=True)


# ------------------------------------------------------------------- game filters
def game_pool(c: pd.DataFrame) -> pd.DataFrame:
    """Signings that could be shown as a question: a real major-league deal for a player
    with a big-league track record, signed on a known date in an off-season after he was
    granted free agency, with the money on file."""
    track = (c.pa_prev3 >= TRACK_PA) | (c.ipouts_prev3 >= TRACK_OUTS)
    money = c.first_year_salary.notna() & c.salary_cov.isin(["full", "partial_with_first"])
    yr = pd.to_numeric(c.signing_date.str[:4])
    return c[(c.entry == "fa") & c.date_exact & ~c.in_season & ~c.likely_minor & money & track
             & yr.between(FIRST_YEAR, LAST_YEAR)].copy()


def length_bucket(c: pd.DataFrame) -> pd.Series:
    """'one_year' / 'multi_year_trusted' / 'needs_lookup' under the rule set."""
    ok = c.length_conf.eq("ok")
    return pd.Series(np.select([ok & (c.est_length == 1), ok & (c.est_length >= 2)],
                               ["one_year", "multi_year_trusted"], default="needs_lookup"), index=c.index)


# ------------------------------------------------------------------- spot check
# REFERENCE FROM GENERAL KNOWLEDGE, TEST ONLY. Publicly reported terms of well-known deals,
# written down from memory to TEST the reconstruction. Not data: never read by the pipeline,
# never an input to a grade, and individual figures may be off.
# (pid, first season, signing club, reported years, reported total $M or None, complication)
# Complication codes: ext extension / stayed without reaching free agency, opt option year
# added, out opt-out or escape clause, rel released or terminated early, ret retired or
# stopped playing. The text after the code is likewise general knowledge, test only.
REFERENCE_TEST_ONLY = [
    ("jacksre01", 1977, "NYA", 5, 2.96, ""),  # Reggie Jackson
    ("gossari01", 1978, "NYA", 6, 2.75, ""),  # Rich Gossage
    ("rosepe01", 1979, "PHI", 4, 3.2, "opt: fifth year (1983) added before he reached free agency"),  # Pete Rose
    ("ryanno01", 1980, "HOU", 4, 4.5, "ext: extensions with Houston through 1988"),  # Nolan Ryan
    ("winfida01", 1981, "NYA", 10, 23.0, "ext: traded 1990, stayed with California for 1991 without filing"),  # Dave Winfield
    ("garvest01", 1983, "SDN", 5, 6.6, ""),  # Steve Garvey
    ("gossari01", 1984, "SDN", 5, None, ""),  # Rich Gossage
    ("suttebr01", 1985, "ATL", 6, None, ""),  # Bruce Sutter
    ("sutclri01", 1985, "CHN", 5, 9.5, "ext: extension before reaching free agency"),  # Rick Sutcliffe
    ("lynnfr01", 1985, "BAL", 5, 6.8, ""),  # Fred Lynn
    ("dawsoan01", 1987, "CHN", 1, 0.5, "ext: kept by the Cubs on new contracts without reaching free agency"),  # Andre Dawson
    ("gibsoki01", 1988, "LAN", 3, 4.5, ""),  # Kirk Gibson
    ("hornebo01", 1988, "SLN", 1, 0.95, ""),  # Bob Horner
    ("henderi01", 1990, "OAK", 4, 12.0, ""),  # Rickey Henderson
    ("yountro01", 1990, "MIL", 3, 9.6, ""),  # Robin Yount
    ("hrbekke01", 1990, "MIN", 5, 14.0, ""),  # Kent Hrbek
    ("langsma01", 1990, "CAL", 5, 16.0, "ext: extension before reaching free agency"),  # Mark Langston
    ("davisma01", 1990, "KCA", 4, 13.0, ""),  # Mark Davis
    ("strawda01", 1991, "LAN", 5, 20.25, ""),  # Darryl Strawberry
    ("colemvi01", 1991, "NYN", 4, 11.95, ""),  # Vince Coleman
    ("mcgeewi01", 1991, "SFN", 4, 13.0, ""),  # Willie McGee
    ("butlebr01", 1991, "LAN", 3, 10.0, "opt: fourth year added (option or extension)"),  # Brett Butler
    ("bellge02", 1991, "CHN", 3, 9.8, ""),  # George Bell
    ("welchbo01", 1991, "OAK", 4, 13.8, ""),  # Bob Welch
    ("bonilbo01", 1992, "NYN", 5, 29.0, ""),  # Bobby Bonilla
    ("tartada01", 1992, "NYA", 5, 25.5, ""),  # Danny Tartabull
    ("candito01", 1992, "LAN", 4, 15.5, ""),  # Tom Candiotti
    ("violafr01", 1992, "BOS", 3, 13.9, ""),  # Frank Viola
    ("morrija02", 1992, "TOR", 2, 10.85, ""),  # Jack Morris
    ("winfida01", 1992, "TOR", 1, 2.3, ""),  # Dave Winfield
    ("bondsba01", 1993, "SFN", 6, 43.75, "ext: extensions, and his 2001-02 re-signing is not in the file"),  # Barry Bonds
    ("maddugr01", 1993, "ATL", 5, 28.0, "ext: extension signed August 1997"),  # Greg Maddux
    ("coneda01", 1993, "KCA", 3, 18.0, ""),  # David Cone
    ("puckeki01", 1993, "MIN", 5, 30.0, ""),  # Kirby Puckett
    ("molitpa01", 1993, "TOR", 3, 13.0, ""),  # Paul Molitor
    ("boggswa01", 1993, "NYA", 3, 11.0, ""),  # Wade Boggs
    ("drabedo01", 1993, "HOU", 4, 19.5, ""),  # Doug Drabek
    ("swindgr01", 1993, "HOU", 4, 17.0, ""),  # Greg Swindell
    ("guzmajo01", 1993, "CHN", 4, 14.35, ""),  # Jose Guzman
    ("mcgwima01", 1993, "OAK", 5, 28.0, "ext: traded 1997, extension with St. Louis"),  # Mark McGwire
    ("sierrru01", 1993, "OAK", 5, 28.0, ""),  # Ruben Sierra
    ("stewada01", 1993, "TOR", 2, 8.5, ""),  # Dave Stewart
    ("santibe01", 1993, "FLO", 2, 7.2, ""),  # Benito Santiago
    ("palmera01", 1994, "BAL", 5, 30.35, ""),  # Rafael Palmeiro
    ("clarkwi02", 1994, "TEX", 5, 30.0, ""),  # Will Clark
    ("jeffegr01", 1995, "PHI", 4, 20.0, ""),  # Gregg Jefferies
    ("walkela01", 1995, "COL", 4, 22.5, "ext: extension signed 1999"),  # Larry Walker
    ("alomaro01", 1996, "BAL", 3, 18.0, ""),  # Roberto Alomar
    ("belleal01", 1997, "CHA", 5, 55.0, "out: escape clause used after two seasons"),  # Albert Belle
    ("bonilbo01", 1997, "FLO", 4, 23.3, "rel: released with a year left"),  # Bobby Bonilla
    ("aloumo01", 1997, "FLO", 5, 25.0, ""),  # Moises Alou
    ("fernaal01", 1997, "FLO", 5, 35.0, ""),  # Alex Fernandez
    ("wettejo01", 1997, "TEX", 4, 23.0, ""),  # John Wetteland
    ("navarja01", 1997, "CHA", 4, 20.0, ""),  # Jaime Navarro
    ("brownke01", 1999, "LAN", 7, 105.0, ""),  # Kevin Brown
    ("vaughmo01", 1999, "ANA", 6, 80.0, ""),  # Mo Vaughn
    ("willibe02", 1999, "NYA", 7, 87.5, ""),  # Bernie Williams
    ("belleal01", 1999, "BAL", 5, 65.0, ""),  # Albert Belle
    ("johnsra05", 1999, "ARI", 4, 52.4, "ext: option year, then extensions"),  # Randy Johnson
    ("venturo01", 1999, "NYN", 4, 32.0, ""),  # Robin Ventura
    ("jordabr01", 1999, "ATL", 5, 40.0, ""),  # Brian Jordan
    ("palmera01", 1999, "TEX", 5, 45.0, ""),  # Rafael Palmeiro
    ("clarkwi02", 1999, "BAL", 2, 11.0, ""),  # Will Clark
    ("offerjo01", 1999, "BOS", 4, 26.0, ""),  # Jose Offerman
    ("stottto01", 1999, "ARI", 4, 32.0, ""),  # Todd Stottlemyre
    ("rodrial01", 2001, "TEX", 10, 252.0, "out: opted out after seven seasons"),  # Alex Rodriguez
    ("ramirma02", 2001, "BOS", 8, 160.0, ""),  # Manny Ramirez
    ("hamptmi01", 2001, "COL", 8, 121.0, ""),  # Mike Hampton
    ("mussimi01", 2001, "NYA", 6, 88.5, ""),  # Mike Mussina
    ("neaglde01", 2001, "COL", 5, 51.0, "rel: contract terminated with a year left"),  # Denny Neagle
    ("dreifda01", 2001, "LAN", 5, 55.0, ""),  # Darren Dreifort
    ("gonzaju03", 2001, "CLE", 1, 10.0, ""),  # Juan Gonzalez
    ("giambja01", 2002, "NYA", 7, 120.0, ""),  # Jason Giambi
    ("parkch01", 2002, "TEX", 5, 65.0, ""),  # Chan Ho Park
    ("damonjo01", 2002, "BOS", 4, 31.0, ""),  # Johnny Damon
    ("cedenro01", 2002, "NYN", 4, 18.0, ""),  # Roger Cedeno
    ("martiti02", 2002, "SLN", 3, 21.0, ""),  # Tino Martinez
    ("gonzaju03", 2002, "TEX", 2, 24.0, ""),  # Juan Gonzalez
    ("thomeji01", 2003, "PHI", 6, 85.0, "opt: option year exercised"),  # Jim Thome
    ("glavito02", 2003, "NYN", 3, 35.0, "opt: vesting option year"),  # Tom Glavine
    ("rodriiv01", 2003, "FLO", 1, 10.0, ""),  # Ivan Rodriguez
    ("guerrvl01", 2004, "ANA", 5, 70.0, "opt: club option exercised"),  # Vladimir Guerrero
    ("tejadmi01", 2004, "BAL", 6, 72.0, ""),  # Miguel Tejada
    ("rodriiv01", 2004, "DET", 4, 40.0, "opt: club option exercised"),  # Ivan Rodriguez
    ("pettian01", 2004, "HOU", 3, 31.5, ""),  # Andy Pettitte
    ("clemero02", 2004, "HOU", 1, 5.0, ""),  # Roger Clemens
    ("colonba01", 2004, "ANA", 4, 51.0, ""),  # Bartolo Colon
    ("maddugr01", 2004, "CHN", 3, 24.0, ""),  # Greg Maddux
    ("sheffga01", 2004, "NYA", 3, 39.0, "ext: option year, then extension on trade to Detroit"),  # Gary Sheffield
    ("beltrca01", 2005, "NYN", 7, 119.0, ""),  # Carlos Beltran
    ("martipe02", 2005, "NYN", 4, 53.0, ""),  # Pedro Martinez
    ("beltrad01", 2005, "SEA", 5, 64.0, ""),  # Adrian Beltre
    ("delgaca01", 2005, "FLO", 4, 52.0, "opt: club option exercised"),  # Carlos Delgado
    ("ordonma01", 2005, "DET", 5, 75.0, "opt: vesting option year"),  # Magglio Ordonez
    ("sexsori01", 2005, "SEA", 4, 50.0, ""),  # Richie Sexson
    ("drewjd01", 2005, "LAN", 5, 55.0, "out: opted out after two seasons"),  # J. D. Drew
    ("renteed01", 2005, "BOS", 4, 40.0, ""),  # Edgar Renteria
    ("cabreor01", 2005, "ANA", 4, 32.0, ""),  # Orlando Cabrera
    ("pavanca01", 2005, "NYA", 4, 39.95, ""),  # Carl Pavano
    ("ortizru01", 2005, "ARI", 4, 33.0, "rel: released in second season"),  # Russ Ortiz
    ("miltoer01", 2005, "CIN", 3, 25.5, ""),  # Eric Milton
    ("lowede01", 2005, "LAN", 4, 36.0, ""),  # Derek Lowe
    ("damonjo01", 2006, "NYA", 4, 52.0, ""),  # Johnny Damon
    ("burneaj01", 2006, "TOR", 5, 55.0, "out: opted out after three seasons"),  # A. J. Burnett
    ("ryanbj01", 2006, "TOR", 5, 47.0, "rel: released in fourth season"),  # B. J. Ryan
    ("konerpa01", 2006, "CHA", 5, 60.0, ""),  # Paul Konerko
    ("millwke01", 2006, "TEX", 5, 60.0, ""),  # Kevin Millwood
    ("wagnebi02", 2006, "NYN", 4, 43.0, ""),  # Billy Wagner
    ("furcara01", 2006, "LAN", 3, 39.0, ""),  # Rafael Furcal
    ("leeca01", 2007, "HOU", 6, 100.0, ""),  # Carlos Lee
    ("soriaal01", 2007, "CHN", 8, 136.0, ""),  # Alfonso Soriano
    ("zitoba01", 2007, "SFN", 7, 126.0, ""),  # Barry Zito
    ("drewjd01", 2007, "BOS", 5, 70.0, ""),  # J. D. Drew
    ("suppaje01", 2007, "MIL", 4, 42.0, ""),  # Jeff Suppan
    ("mechegi01", 2007, "KCA", 5, 55.0, "ret: retired, giving up the last year"),  # Gil Meche
    ("schmija01", 2007, "LAN", 3, 47.0, ""),  # Jason Schmidt
    ("pierrju01", 2007, "LAN", 5, 44.0, ""),  # Juan Pierre
    ("matthga02", 2007, "ANA", 5, 50.0, "rel: released in fourth season"),  # Gary Matthews
    ("ramirar01", 2007, "CHN", 5, 75.0, ""),  # Aramis Ramirez
    ("lillyte01", 2007, "CHN", 4, 40.0, "ext: extension after trade"),  # Ted Lilly
    ("maddugr01", 2007, "SDN", 1, 10.0, ""),  # Greg Maddux
    ("rodrial01", 2008, "NYA", 10, 275.0, "rel: released in ninth season"),  # Alex Rodriguez
    ("hunteto01", 2008, "ANA", 5, 90.0, ""),  # Torii Hunter
    ("silvaca01", 2008, "SEA", 4, 48.0, "rel: released before fourth season"),  # Carlos Silva
    ("rowanaa01", 2008, "SFN", 5, 60.0, "rel: released in fourth season"),  # Aaron Rowand
    ("cordefr01", 2008, "CIN", 4, 46.0, ""),  # Francisco Cordero
    ("jonesan01", 2008, "LAN", 2, 36.2, "rel: released after one season"),  # Andruw Jones
    ("sabatcc01", 2009, "NYA", 7, 161.0, "ext: extension in place of opt-out"),  # CC Sabathia
    ("teixema01", 2009, "NYA", 8, 180.0, ""),  # Mark Teixeira
    ("burneaj01", 2009, "NYA", 5, 82.5, ""),  # A. J. Burnett
    ("lowede01", 2009, "ATL", 4, 60.0, ""),  # Derek Lowe
    ("perezol01", 2009, "NYN", 3, 36.0, "rel: released before third season"),  # Oliver Perez
    ("ibanera01", 2009, "PHI", 3, 31.5, ""),  # Raul Ibanez
    ("rodrifr03", 2009, "NYN", 3, 37.0, ""),  # Francisco Rodriguez
    ("woodke02", 2009, "CLE", 2, 20.5, ""),  # Kerry Wood
    ("dunnad01", 2009, "WAS", 2, 20.0, ""),  # Adam Dunn
    ("hollima01", 2010, "SLN", 7, 120.0, ""),  # Matt Holliday
    ("lackejo01", 2010, "BOS", 5, 82.5, "opt: injury-clause option year"),  # John Lackey
    ("figgich01", 2010, "SEA", 4, 36.0, "rel: released with a year left"),  # Chone Figgins
    ("bayja01", 2010, "NYN", 4, 66.0, "rel: contract terminated with a year left"),  # Jason Bay
    ("beltrad01", 2010, "BOS", 1, 10.0, ""),  # Adrian Beltre
    ("werthja01", 2011, "WAS", 7, 126.0, ""),  # Jayson Werth
    ("crawfca02", 2011, "BOS", 7, 142.0, "rel: released in sixth season"),  # Carl Crawford
    ("leecl02", 2011, "PHI", 5, 120.0, ""),  # Cliff Lee
    ("beltrad01", 2011, "TEX", 5, 80.0, "ext: vesting option, then extension"),  # Adrian Beltre
    ("dunnad01", 2011, "CHA", 4, 56.0, ""),  # Adam Dunn
    ("martivi01", 2011, "DET", 4, 50.0, ""),  # Victor Martinez
    ("soriara01", 2011, "NYA", 3, 35.0, "out: opted out after two seasons"),  # Rafael Soriano
    ("penaca01", 2011, "CHN", 1, 10.0, ""),  # Carlos Pena
    ("pujolal01", 2012, "ANA", 10, 240.0, ""),  # Albert Pujols
    ("fieldpr01", 2012, "DET", 9, 214.0, "ret: career ended by injury 2016, released 2017"),  # Prince Fielder
    ("reyesjo01", 2012, "FLO", 6, 106.0, "rel: released in fifth season"),  # Jose Reyes
    ("wilsocj01", 2012, "ANA", 5, 77.5, ""),  # C. J. Wilson
    ("buehrma01", 2012, "FLO", 4, 58.0, ""),  # Mark Buehrle
    ("papeljo01", 2012, "PHI", 4, 50.0, "opt: vesting option year"),  # Jonathan Papelbon
    ("bellhe01", 2012, "FLO", 3, 27.0, ""),  # Heath Bell
    ("ramirar01", 2012, "MIL", 3, 36.0, "opt: mutual option exercised"),  # Aramis Ramirez
    ("cuddymi01", 2012, "COL", 3, 31.5, ""),  # Michael Cuddyer
    ("greinza01", 2013, "LAN", 6, 147.0, "out: opted out after three seasons"),  # Zack Greinke
    ("hamiljo03", 2013, "ANA", 5, 125.0, "rel: released in fourth season"),  # Josh Hamilton
    ("bournmi01", 2013, "CLE", 4, 48.0, ""),  # Michael Bourn
    ("swishni01", 2013, "CLE", 4, 56.0, "rel: released before fourth season"),  # Nick Swisher
    ("uptonbj01", 2013, "ATL", 5, 75.25, ""),  # B. J. Upton
    ("jacksed01", 2013, "CHN", 4, 52.0, "rel: released in third season"),  # Edwin Jackson
    ("sanchan01", 2013, "DET", 5, 80.0, ""),  # Anibal Sanchez
    ("martiru01", 2013, "PIT", 2, 17.0, ""),  # Russell Martin
    ("canoro01", 2014, "SEA", 10, 240.0, ""),  # Robinson Cano
    ("ellsbja01", 2014, "NYA", 7, 153.0, "rel: released with a year left"),  # Jacoby Ellsbury
    ("choosh01", 2014, "TEX", 7, 130.0, ""),  # Shin-Soo Choo
    ("grandcu01", 2014, "NYN", 4, 60.0, ""),  # Curtis Granderson
    ("mccanbr01", 2014, "NYA", 5, 85.0, ""),  # Brian McCann
    ("beltrca01", 2014, "NYA", 3, 45.0, ""),  # Carlos Beltran
    ("garzama01", 2014, "MIL", 4, 50.0, ""),  # Matt Garza
    ("jimenub01", 2014, "BAL", 4, 50.0, ""),  # Ubaldo Jimenez
    ("peraljh01", 2014, "SLN", 4, 53.0, ""),  # Jhonny Peralta
    ("cruzne02", 2014, "BAL", 1, 8.0, ""),  # Nelson Cruz
    ("scherma01", 2015, "WAS", 7, 210.0, ""),  # Max Scherzer
    ("lestejo01", 2015, "CHN", 6, 155.0, ""),  # Jon Lester
    ("martiru01", 2015, "TOR", 5, 82.0, ""),  # Russell Martin
    ("sandopa01", 2015, "BOS", 5, 95.0, "rel: released in third season"),  # Pablo Sandoval
    ("ramirha01", 2015, "BOS", 4, 88.0, ""),  # Hanley Ramirez
    ("cruzne02", 2015, "SEA", 4, 57.0, ""),  # Nelson Cruz
    ("shielja02", 2015, "SDN", 4, 75.0, ""),  # James Shields
    ("martivi01", 2015, "DET", 4, 68.0, ""),  # Victor Martinez
    ("headlch01", 2015, "NYA", 4, 52.0, ""),  # Chase Headley
    ("santaer01", 2015, "MIN", 4, 55.0, ""),  # Ervin Santana
    ("cabreme01", 2015, "CHA", 3, 42.0, ""),  # Melky Cabrera
    ("priceda01", 2016, "BOS", 7, 217.0, ""),  # David Price
    ("greinza01", 2016, "ARI", 6, 206.5, ""),  # Zack Greinke
    ("heywaja01", 2016, "CHN", 8, 184.0, ""),  # Jason Heyward
    ("zobribe01", 2016, "CHN", 4, 56.0, ""),  # Ben Zobrist
    ("zimmejo02", 2016, "DET", 5, 110.0, ""),  # Jordan Zimmermann
    ("cuetojo01", 2016, "SFN", 6, 130.0, ""),  # Johnny Cueto
    ("davisch02", 2016, "BAL", 7, 161.0, "ret: retired 2021 with a year left"),  # Chris Davis
    ("uptonju01", 2016, "DET", 6, 132.75, "ext: new deal with the Angels in place of opt-out"),  # Justin Upton
    ("samarje01", 2016, "SFN", 5, 90.0, ""),  # Jeff Samardzija
    ("leakemi01", 2016, "SLN", 5, 80.0, ""),  # Mike Leake
    ("gordoal01", 2016, "KCA", 4, 72.0, ""),  # Alex Gordon
    ("chenwe02", 2016, "MIA", 5, 80.0, "rel: released with a year left"),  # Wei-Yin Chen
    ("kenneia01", 2016, "KCA", 5, 70.0, ""),  # Ian Kennedy
    ("kazmisc01", 2016, "LAN", 3, 48.0, "rel: released before third season"),  # Scott Kazmir
    ("cespeyo01", 2017, "NYN", 4, 110.0, ""),  # Yoenis Cespedes
    ("desmoia01", 2017, "COL", 5, 70.0, "ret: sat out 2020 and 2021, nothing on file"),  # Ian Desmond
    ("fowlede01", 2017, "SLN", 5, 82.5, ""),  # Dexter Fowler
    ("encared01", 2017, "CLE", 3, 60.0, ""),  # Edwin Encarnacion
    ("chapmar01", 2017, "NYA", 5, 86.0, "ext: extension in place of opt-out"),  # Aroldis Chapman
    ("janseke01", 2017, "LAN", 5, 80.0, ""),  # Kenley Jansen
    ("turneju01", 2017, "LAN", 4, 64.0, ""),  # Justin Turner
    ("melanma01", 2017, "SFN", 4, 62.0, ""),  # Mark Melancon
    ("martijd02", 2018, "BOS", 5, 110.0, ""),  # J. D. Martinez
    ("hosmeer01", 2018, "SDN", 8, 144.0, ""),  # Eric Hosmer
    ("darviyu01", 2018, "CHN", 6, 126.0, ""),  # Yu Darvish
    ("cainlo01", 2018, "MIL", 5, 80.0, ""),  # Lorenzo Cain
    ("arrieja01", 2018, "PHI", 3, 75.0, ""),  # Jake Arrieta
    ("santaca01", 2018, "PHI", 3, 60.0, ""),  # Carlos Santana
    ("daviswa01", 2018, "COL", 3, 52.0, ""),  # Wade Davis
    ("cobbal01", 2018, "BAL", 4, 57.0, ""),  # Alex Cobb
    ("lynnla01", 2018, "MIN", 1, 12.0, ""),  # Lance Lynn
    ("moustmi01", 2018, "KCA", 1, 6.5, ""),  # Mike Moustakas
    ("harpebr03", 2019, "PHI", 13, 330.0, ""),  # Bryce Harper
    ("machama01", 2019, "SDN", 10, 300.0, ""),  # Manny Machado
    ("corbipa01", 2019, "WAS", 6, 140.0, ""),  # Patrick Corbin
    ("donaljo02", 2019, "ATL", 1, 23.0, ""),  # Josh Donaldson
    ("brantmi02", 2019, "HOU", 2, 32.0, ""),  # Michael Brantley
    ("grandya01", 2019, "MIL", 1, 18.25, ""),  # Yasmani Grandal
    ("eovalna01", 2019, "BOS", 4, 68.0, ""),  # Nathan Eovaldi
    ("mccutan01", 2019, "PHI", 3, 50.0, ""),  # Andrew McCutchen
    ("colege01", 2020, "NYA", 9, 324.0, ""),  # Gerrit Cole
    ("strasst01", 2020, "WAS", 7, 245.0, ""),  # Stephen Strasburg
    ("rendoan01", 2020, "ANA", 7, 245.0, ""),  # Anthony Rendon
    ("wheelza01", 2020, "PHI", 5, 118.0, ""),  # Zack Wheeler
    ("bumgama01", 2020, "ARI", 5, 85.0, ""),  # Madison Bumgarner
    ("ryuhy01", 2020, "TOR", 4, 80.0, ""),  # Hyun Jin Ryu
    ("donaljo02", 2020, "MIN", 4, 92.0, ""),  # Josh Donaldson
    ("grandya01", 2020, "CHA", 4, 73.0, ""),  # Yasmani Grandal
    ("moustmi01", 2020, "CIN", 4, 64.0, ""),  # Mike Moustakas
    ("ozunama01", 2020, "ATL", 1, 18.0, ""),  # Marcell Ozuna
    ("gregodi01", 2020, "PHI", 1, 14.0, ""),  # Didi Gregorius
    ("polloaj01", 2019, "LAN", 4, 55.0, ""),  # AJ Pollock
]


def spot_check(c: pd.DataFrame) -> pd.DataFrame:
    """Reconstruction against REFERENCE_TEST_ONLY; one row per reference deal."""
    key = {(p, s, t): i for i, (p, s, t) in enumerate(zip(c.pid, c.first_season, c.to_club))}
    rows = []
    for pid, s1, club, ref_y, ref_tot, note in REFERENCE_TEST_ONLY:
        i = key.get((pid, s1, club))
        if i is None:
            rows.append(dict(pid=pid, first_season=s1, club=club, ref_years=ref_y, found=False))
            continue
        r = c.iloc[i]
        ref_aav = ref_tot * 1e6 / ref_y if ref_tot else np.nan
        diff = int(r.est_length - ref_y)
        if diff == 0:
            why = ""
        elif note:
            why = note
        elif r.end_how == "censored":
            why = "cen: runs past the end of the transaction file (Feb 2022)"
        else:
            why = "unexplained"
        rows.append(dict(
            pid=pid, name=r["name"], signing_date=r.signing_date, first_season=s1, club=club, found=True,
            ref_years=ref_y, est_length=int(r.est_length), diff=diff, end_how=r.end_how,
            length_conf=r.length_conf, ref_aav=ref_aav, est_aav=r.est_aav, est_aav_capped=r.est_aav_capped,
            first_year_salary=r.first_year_salary, salary_cov=r.salary_cov,
            aav_err=abs(r.est_aav / ref_aav - 1) if ref_aav == ref_aav and r.est_aav == r.est_aav else np.nan,
            aav_capped_err=abs(r.est_aav_capped / ref_aav - 1) if ref_aav == ref_aav and r.est_aav_capped == r.est_aav_capped else np.nan,
            ref_total_m=ref_tot, why=why, kind=(why.split(":")[0] if why else "")))
    return pd.DataFrame(rows)


def spot_summary(sc: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """n, share exact, share within one year, median absolute AAV error (optionally by group)."""
    def one(d):
        return pd.Series(dict(n=len(d), exact=(d["diff"] == 0).mean(), within_one=(d["diff"].abs() <= 1).mean(),
                              median_abs_aav_err=d.aav_err.median(), n_aav=int(d.aav_err.notna().sum())))
    sc = sc[sc.found]
    if by is None:
        return one(sc).to_frame("all").T
    return sc.groupby(by).apply(one, include_groups=False)


# ------------------------------------------------------------------- noise catalogue
def noise_catalogue(c: pd.DataFrame) -> dict:
    """Measured frequency of each contamination source. Tables keyed by name."""
    out = {}
    fa = c[(c.entry == "fa")]
    out["all_F_rows_by_entry"] = c.entry.value_counts()
    out["fa_rows_likely_minor_share"] = fa.likely_minor.mean()
    out["minor_reason_counts"] = (fa[fa.likely_minor].minor_reasons.str.split(";").explode().value_counts())
    real = fa[~fa.likely_minor & ~fa.in_season]
    out["n_real_offseason_deals"] = len(real)
    out["end_how_share"] = real.end_how.value_counts(normalize=True).round(3)
    lb = real.est_length.clip(upper=6).map({1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6+"})
    out["conf_by_length"] = pd.crosstab(lb, real.length_conf)
    out["conf_share"] = real.length_conf.value_counts(normalize=True).round(3)
    g = game_pool(c)
    out["game_pool_conf_by_length"] = pd.crosstab(
        g.est_length.clip(upper=6).map({1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6+"}), g.length_conf)
    yr = pd.to_numeric(g.signing_date.str[:4])
    multi = g[g.est_length >= 2]
    out["censored_share_of_multi_by_signing_year"] = (
        multi.assign(y=yr[multi.index]).groupby("y").apply(lambda d: (d.end_how == "censored").mean(), include_groups=False)
        .loc[2012:].round(2))
    out["date_not_exact_share"] = 1 - fa.date_exact.mean()
    out["in_season_share_of_fa_rows"] = fa.in_season.mean()
    # salary coverage of off-season FA signings who then played in the majors that season
    pl = fa[~fa.in_season & fa.played_first_season]
    era = pd.cut(pl.first_season, [1968, 1976, 1984, 2016, 2019, 2022],
                 labels=["1969-76", "1977-84", "1985-2016", "2017-19", "2020-21"])
    out["first_year_salary_coverage_by_era"] = pl.groupby(era, observed=True).first_year_salary.agg(
        n="size", with_salary=lambda s: round(s.notna().mean(), 3))
    # back-loading: first-year salary relative to the average over the deal
    m = g[(g.est_length.between(2, MAX_TRUSTED_LEN)) & (g.length_conf == "ok") & (g.salary_cov == "full")]
    out["first_year_over_aav_multi_year"] = (m.first_year_salary / m.est_aav).describe(percentiles=[.25, .5, .75]).round(3)
    # the two salary sources against each other
    lah = sources.salaries().groupby(["pid", "year"]).salary.max().rename("lah")
    st = metric.player_stints()
    br = st[st.salary.notna()].groupby(["pid", "year"]).salary.max().rename("br")
    both = pd.concat([lah, br], axis=1).dropna()
    out["lahman_vs_bref_agree_share"] = float(np.isclose(both.lah, both.br, rtol=0.005).mean())
    out["lahman_vs_bref_n"] = len(both)
    # B-R double entries: same salary repeated on two stints (player_seasons() sums them)
    ms = st[st.year >= FIRST_YEAR].groupby(["pid", "year"]).salary.agg(lambda s: s.notna().sum() > 1 and s.dropna().nunique() == 1)
    out["bref_same_salary_on_two_stints"] = int(ms.sum())
    out["bref_minor_league_marker_rows"] = int((salary_rows().src == "bref_milb").sum())
    return out


# ------------------------------------------------------------------- price of a win
FULL_LIST_WINTERS = (1986, 2019)   # first seasons with a full salary list both that year and the year before
LAST_MARKET_SEASON = LAST_YEAR + 1 # winter 2020-21 is the last one a 2020 signing can belong to


def market_pool(c: pd.DataFrame, include_minor: bool = False) -> pd.DataFrame:
    """Off-season signings of players granted free agency, with a first-year salary."""
    m = c[(c.entry == "fa") & ~c.in_season & c.first_year_salary.notna() & (c.first_season <= LAST_MARKET_SEASON)]
    return m if include_minor else m[~m.likely_minor]


def _boot_se_log_ratio(d: np.ndarray, w: np.ndarray, n_boot: int, rng) -> float:
    idx = rng.integers(0, len(d), size=(n_boot, len(d)))
    r = d[idx].sum(1) / np.maximum(w[idx].sum(1), 1e-9)
    return float(np.std(np.log(r)))


def price_of_win_raw(c: pd.DataFrame, basis: str = "first_year", n_boot: int = 500, seed: int = 11) -> pd.DataFrame:
    """Per winter: total dollars / total projected WAR over the market pool.

    basis='first_year' -> first-season salary (the definition asked for);
    basis='aav'        -> average salary over the reconstructed deal, capped at 5 seasons.
    Index = first season covered (winter 1992-93 -> 1993). se_log is a bootstrap standard
    error of log(rate) from resampling that winter's signings. war_coverage is the share of
    the projected WAR of ALL that winter's free-agent signings that has a salary on file."""
    col = "first_year_salary" if basis == "first_year" else "est_aav_capped"
    rng = np.random.default_rng(seed)
    allfa = c[(c.entry == "fa") & ~c.in_season]
    war_all = allfa.groupby("first_season").proj_war.sum()
    rows = []
    for s1, d in market_pool(c).groupby("first_season"):
        d = d[d[col].notna()]
        dollars, war = d[col].to_numpy(), d.proj_war.to_numpy()
        solid = d[d.proj_war >= 1]
        rows.append(dict(
            first_season=int(s1), winter=f"{s1 - 1}-{str(s1)[2:]}", n=len(d),
            dollars_m=dollars.sum() / 1e6, proj_war=war.sum(),
            raw_m=dollars.sum() / war.sum() / 1e6 if war.sum() > 0 else np.nan,
            se_log=_boot_se_log_ratio(dollars, war, n_boot, rng) if len(d) >= 5 and war.sum() > 0 else np.nan,
            war_coverage=war.sum() / war_all.get(s1, np.nan),
            median_ratio_m=float((solid[col] / solid.proj_war).median() / 1e6) if len(solid) >= 5 else np.nan))
    return pd.DataFrame(rows).set_index("first_season")


def thin_sample_bias(c: pd.DataFrame, lo: int = FULL_LIST_WINTERS[0], hi: int = FULL_LIST_WINTERS[1],
                     shares=(0.25, 0.5, 0.75, 0.9)) -> pd.DataFrame:
    """Does a star-heavy sample over- or under-state the rate? In winters with a full salary
    list, recompute $/WAR keeping only the best players until they hold a given share of
    that winter's projected WAR, and divide by the full-sample rate."""
    rows = []
    for s1, d in market_pool(c).groupby("first_season"):
        if not lo <= s1 <= hi:
            continue
        d = d.sort_values("proj_war", ascending=False)
        full = d.first_year_salary.sum() / d.proj_war.sum()
        cum = d.proj_war.cumsum() / d.proj_war.sum()
        r = dict(first_season=s1)
        for share in shares:
            k = d[cum <= share] if (cum <= share).any() else d.head(1)
            r[share] = (k.first_year_salary.sum() / k.proj_war.sum()) / full
        rows.append(r)
    return pd.DataFrame(rows).set_index("first_season")


def star_selection_factor(cov_rel: float, curve: pd.Series) -> float:
    """Expected (star-only rate / full rate) when only `cov_rel` of a winter's projected
    WAR has a salary on file; `curve` = median of thin_sample_bias() by share."""
    xs = np.array(list(curve.index) + [1.0]); ys = np.array(list(curve.values) + [1.0])
    return float(np.interp(min(max(cov_rel, xs[0]), 1.0), xs, ys))


def local_linear(x, y, w, x0: float, h: float) -> float:
    """Kernel-weighted straight-line fit of y on x evaluated at x0 (Gaussian kernel, width h)."""
    x, y, w = np.asarray(x, float), np.asarray(y, float), np.asarray(w, float)
    k = np.exp(-0.5 * ((x - x0) / h) ** 2) * w
    if (k > 1e-12).sum() < 3:
        return np.nan
    X = np.c_[np.ones_like(x), x - x0]
    A = X.T @ (k[:, None] * X)
    return float(np.linalg.solve(A, X.T @ (k * y))[0])


def price_of_win(c: pd.DataFrame, basis: str = "first_year", h: float = 2.5, se_floor: float = 0.04,
                 min_n: int = 5, thin_before: int = LAHMAN_SAL[0], factor_sd: float = 0.05) -> pd.DataFrame:
    """Raw, adjusted, smoothed and recommended $M per projected WAR by winter.

    raw_m          total dollars / total projected WAR, that winter's signings
    adj_m          raw_m corrected for star-only salary coverage (winters before 1985 only)
    smooth_m       two-sided local-linear fit of log(adj) on year, weighted by precision
    recommended_m  the winter's own (adjusted) rate shrunk toward the fit made WITHOUT that
                   winter, in proportion to how noisy the winter is; a winter with no data
                   gets the fit
    prior_m        one-step-ahead forecast from EARLIER winters only (random walk with
                   drift, filtered forward): what a club could have pencilled in before
                   the winter opened
    filtered_m     the same filter after seeing the winter itself (no later winters)
    """
    raw = price_of_win_raw(c, basis)
    curve = thin_sample_bias(c).median()
    full_cov = raw.war_coverage.loc[FULL_LIST_WINTERS[0]:LAHMAN_SAL[1]].median()
    raw["cov_rel"] = (raw.war_coverage / full_cov).clip(upper=1.0)
    raw["star_factor"] = [star_selection_factor(cr, curve) if s1 < thin_before else 1.0
                          for s1, cr in zip(raw.index, raw.cov_rel)]
    raw["adj_m"] = raw.raw_m / raw.star_factor
    ok = raw[(raw.n >= min_n) & raw.adj_m.notna() & raw.se_log.notna()]
    x, y = ok.index.to_numpy(float), np.log(ok.adj_m.to_numpy())
    s2 = np.maximum(ok.se_log.to_numpy(), se_floor) ** 2 + np.where(ok.star_factor.to_numpy() < 1, factor_sd ** 2, 0.0)
    tau2 = 0.02
    for _ in range(8):                        # year-to-year variance of the true rate about the trend
        w = 1.0 / (s2 + tau2)
        loo = np.array([local_linear(np.delete(x, i), np.delete(y, i), np.delete(w, i), x[i], h) for i in range(len(x))])
        tau2 = max(0.003, float(np.nansum(w * ((y - loo) ** 2 - s2)) / np.nansum(w)))
    w = 1.0 / (s2 + tau2)
    grid = np.arange(int(x.min()), LAST_MARKET_SEASON + 1)
    out = raw.reindex(grid)
    out["winter"] = [f"{g - 1}-{str(g)[2:]}" for g in grid]
    out["smooth_m"] = [np.exp(local_linear(x, y, w, g, h)) for g in grid]
    pos = {int(v): i for i, v in enumerate(x)}
    own = [((1 / s2[pos[g]]) / (1 / s2[pos[g]] + 1 / tau2)) if g in pos else 0.0 for g in grid]
    out["own_weight"] = own
    out["recommended_m"] = [np.exp(o * y[pos[g]] + (1 - o) * loo[pos[g]]) if g in pos else out.smooth_m.loc[g]
                            for g, o in zip(grid, own)]
    # ---- what was knowable BEFORE each winter: a random walk with drift, filtered forward.
    # Two league-wide constants: the drift and the winter-to-winter shock variance q, both
    # fitted on the full-list winters. Everything else in prior_m comes from earlier winters.
    fl = out.loc[FULL_LIST_WINTERS[0]:FULL_LIST_WINTERS[1]]
    drift = float(np.polyfit(fl.index.to_numpy(float), np.log(fl.raw_m.to_numpy()), 1)[0])
    fs2 = np.array([s2[pos[g]] for g in fl.index])
    q = max(0.005, float(np.var(np.diff(np.log(fl.raw_m.to_numpy())), ddof=1) - np.mean(fs2[1:] + fs2[:-1])))
    prior, filt, mu, P = [], [], None, None
    for g in grid:
        if mu is None:                       # first winter on file: nothing earlier to lean on
            prior.append(np.nan)
            mu, P = y[pos[g]], s2[pos[g]]
            filt.append(np.exp(mu))
            continue
        mu, P = mu + drift, P + q
        prior.append(np.exp(mu))
        if g in pos:
            k = P / (P + s2[pos[g]])
            mu, P = mu + k * (y[pos[g]] - mu), (1 - k) * P
        filt.append(np.exp(mu))
    out["prior_m"], out["filtered_m"] = prior, filt
    out.attrs.update(tau=float(np.sqrt(tau2)), drift=drift, shock_sd=float(np.sqrt(q)), full_cov=float(full_cov),
                     curve=curve.round(3).to_dict(), loo=dict(zip(x.astype(int), loo)), basis=basis)
    return out


def thin_winter_emulation(c: pd.DataFrame, pw: pd.DataFrame, keep_share: float = 0.5, n_boot: int = 300,
                          factor_sd: float = 0.05) -> pd.DataFrame:
    """Pretend each full-list winter were thin: keep only the stars holding `keep_share` of
    the projected WAR, then rebuild that winter's rate four ways and compare with the truth
    (the full-sample rate). Log errors, one row per winter."""
    rng = np.random.default_rng(5)
    tau2, loo = pw.attrs["tau"] ** 2, pw.attrs["loo"]
    f = star_selection_factor(keep_share, pd.Series(pw.attrs["curve"]))
    rows = []
    for s1, d in market_pool(c).groupby("first_season"):
        if not FULL_LIST_WINTERS[0] <= s1 <= FULL_LIST_WINTERS[1]:
            continue
        truth = np.log(d.first_year_salary.sum() / d.proj_war.sum() / 1e6)
        d = d.sort_values("proj_war", ascending=False)
        k = d[(d.proj_war.cumsum() / d.proj_war.sum()) <= keep_share]
        thin = np.log(k.first_year_salary.sum() / k.proj_war.sum() / 1e6)
        se2 = _boot_se_log_ratio(k.first_year_salary.to_numpy(), k.proj_war.to_numpy(), n_boot, rng) ** 2 + factor_sd ** 2
        o = (1 / se2) / (1 / se2 + 1 / tau2)
        fit = loo[s1]
        rows.append(dict(first_season=s1, n_kept=len(k), thin_raw=thin - truth, thin_corrected=thin - np.log(f) - truth,
                         corrected_and_shrunk=o * (thin - np.log(f)) + (1 - o) * fit - truth, neighbours_only=fit - truth))
    return pd.DataFrame(rows).set_index("first_season")


def own_deal_influence(c: pd.DataFrame) -> pd.DataFrame:
    """How far one deal moves its own winter's raw rate: |log(rate with the deal /
    rate without it)| for every game-eligible signing. This is the size of the leak when
    a same-winter rate is used to grade a deal that is itself part of that rate."""
    mp = market_pool(c).groupby("first_season")
    tot, war = mp.first_year_salary.sum(), mp.proj_war.sum()
    g = game_pool(c)
    g = g[g.first_season.isin(tot.index)]
    d, w = g.first_season.map(tot), g.first_season.map(war)
    return pd.DataFrame({"first_season": g.first_season,
                         "abs_log_change": np.log((d / w) / ((d - g.first_year_salary) / (w - g.proj_war))).abs()})


def prior_recursive_drift(pw: pd.DataFrame, n0: float = 5.0, window: int | None = 8, se_floor: float = 0.04,
                          factor_sd: float = 0.05) -> pd.Series:
    """The earlier-winters-only forecast again, but with the drift itself learnt from the
    earlier winters (mean growth of the filtered rate over the last `window` winters,
    shrunk toward the league-wide drift with weight n0). A check on prior_m, not a
    replacement: see the comparison printed by main()."""
    ok = pw[pw.raw_m.notna() & pw.se_log.notna()]
    y = np.log(ok.adj_m)
    s2 = np.maximum(ok.se_log, se_floor) ** 2 + np.where(ok.star_factor < 1, factor_sd ** 2, 0.0)
    d0, q = pw.attrs["drift"], pw.attrs["shock_sd"] ** 2
    mu = P = None
    prior, filt = {}, []
    for g in ok.index:
        if mu is None:
            mu, P = y[g], s2[g]
            filt.append(mu)
            continue
        gr = np.diff(filt)[-window:] if window else np.diff(filt)
        d = (n0 * d0 + gr.sum()) / (n0 + len(gr))
        mu, P = mu + d, P + q
        prior[g] = float(np.exp(mu))
        k = P / (P + s2[g])
        mu, P = mu + k * (y[g] - mu), (1 - k) * P
        filt.append(mu)
    return pd.Series(prior)


def wins_bought(aav: float, first_season: int, pw: pd.DataFrame, col: str = "recommended_m") -> float:
    """'Paid like an X-win player at that winter's going rate': X = AAV / rate."""
    if first_season not in pw.index:          # before the 1976-77 winter there was no market
        return np.nan
    return aav / 1e6 / pw.loc[first_season, col]


# ------------------------------------------------------------------- club payrolls
def club_payroll_coverage() -> pd.DataFrame:
    """Per season: clubs, median players per club with a salary on file, league total $M.
    A 'share of club payroll' line needs a full list (about 25+ players a club)."""
    sr = salary_rows()
    sr = sr[(sr.src != "bref_milb") & sr.team.notna() & (sr.year >= FIRST_YEAR - 1) & (sr.year <= LAST_YEAR + 1)]
    per = sr.groupby(["year", "team"]).salary.agg(["size", "sum"])
    return per.groupby("year").agg(clubs=("size", "size"), median_players=("size", "median"),
                                   min_players=("size", "min"), league_total_m=("sum", lambda s: s.sum() / 1e6))


# ------------------------------------------------------------------- counts
def game_counts(c: pd.DataFrame) -> pd.DataFrame:
    g = game_pool(c)
    dec = (pd.to_numeric(g.signing_date.str[:4]) // 10 * 10).astype(str) + "s"
    t = pd.crosstab(dec, length_bucket(g))
    t["all"] = t.sum(axis=1)
    t.loc["total"] = t.sum()
    return t


def survivor_bias(c: pd.DataFrame, pw: pd.DataFrame | None = None) -> dict:
    """The trust rule looks at how a deal ENDED, and deals that end in a release went badly.
    Measures what that does to the pool: mean first-season WAR minus the projection, by
    bucket and by verdict. With `pw`, also sizes the one repair on offer: re-admit deals
    that covered one season, ended in a release / retirement / mid-season free agency and
    were cheap (first-year salary under half a win at that winter's rate), as 'one year,
    cut short'; `multi_share_fa_ended_cheap` is how often a deal that cheap and ended by a
    normal grant ran past one season (an upper bound on the length error of the repair,
    because it counts club-control cases)."""
    g = game_pool(c)
    idx = _season_index()
    g["surprise"] = [idx.get((p, s), (0.0,))[0] for p, s in zip(g.pid, g.first_season)] - g.proj_war
    g["bucket"] = length_bucket(g)
    agg = dict(n=("pid", "size"), proj_war=("proj_war", "mean"), surprise=("surprise", "mean"))
    out = {"by_bucket": g.groupby("bucket").agg(**agg), "by_verdict": g.groupby("length_conf").agg(**agg),
           "all_eligible": (len(g), round(float(g.surprise.mean()), 3)),
           "trusted": (int((g.bucket != "needs_lookup").sum()), round(float(g[g.bucket != "needs_lookup"].surprise.mean()), 3))}
    if pw is not None:
        g = g[g.first_season.isin(pw.index)]
        wins1 = g.first_year_salary / 1e6 / g.first_season.map(pw.recommended_m)
        cut = g.end_how.isin(["release", "retired", "fa_midseason"]) & (g.est_length == 1)
        cand = g[cut & (wins1 < 0.5)]
        cheap_fa = g[(g.end_how == "fa") & (wins1 < 0.5)]
        both = pd.concat([g[g.bucket != "needs_lookup"], cand])
        out["repair"] = dict(one_season_cut_short=int(cut.sum()), of_which_cheap=len(cand),
                             multi_share_fa_ended_cheap=round(float((cheap_fa.est_length >= 2).mean()), 3),
                             pool_after=len(both), surprise_after=round(float(both.surprise.mean()), 3),
                             added_by_decade=cand.groupby(pd.to_numeric(cand.signing_date.str[:4]) // 10 * 10).size().to_dict())
    return out


def filter_funnel(c: pd.DataFrame) -> pd.Series:
    yr = pd.to_numeric(c.signing_date.str[:4])
    d = c[yr.between(FIRST_YEAR, LAST_YEAR)]
    steps = {"all F rows 1969-2020": len(d)}
    d = d[d.entry == "fa"]; steps["follows a grant of free agency"] = len(d)
    d = d[d.date_exact]; steps["exact date"] = len(d)
    d = d[~d.in_season]; steps["signed in an off-season"] = len(d)
    d = d[~d.likely_minor]; steps["not a likely minor-league deal"] = len(d)
    d = d[d.first_year_salary.notna() & d.salary_cov.isin(["full", "partial_with_first"])]; steps["money on file"] = len(d)
    d = d[(d.pa_prev3 >= TRACK_PA) | (d.ipouts_prev3 >= TRACK_OUTS)]; steps["big-league track record"] = len(d)
    return pd.Series(steps)


# ------------------------------------------------------------------- report
CSV_COLS = ["signing_date", "date_exact", "pid", "name", "from_club", "to_club", "entry", "entry_grant",
            "resigned_same_club", "in_season", "first_season", "last_season", "est_length", "end_how",
            "end_date", "paid_through_used", "length_conf", "first_year_salary", "est_aav", "est_aav_capped",
            "n_salary_years", "salary_cov", "salary_src", "league_min", "likely_minor", "minor_reasons",
            "proj_war", "service_est", "pa_prev3", "ipouts_prev3", "n_moves", "winter"]


def _p(title: str, obj) -> None:
    print(f"\n=== {title} ===")
    print(obj.to_string() if hasattr(obj, "to_string") else obj)


def _rms(s) -> float:
    s = pd.Series(s).dropna()
    return round(float(np.sqrt((s ** 2).mean())), 3)


def main() -> None:
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60); pd.set_option("display.max_rows", 500)
    pd.set_option("display.float_format", lambda v: f"{v:,.3f}")
    c21 = reconstruct_contracts(FIRST_YEAR, LAST_YEAR + 1)      # winter 2020-21 runs into 2021
    c = c21[pd.to_numeric(c21.signing_date.str[:4]) <= LAST_YEAR].reset_index(drop=True)
    sources.DERIVED.mkdir(parents=True, exist_ok=True)
    out_csv = c[CSV_COLS].copy()
    out_csv["game_eligible"] = c.index.isin(game_pool(c).index)
    out_csv["length_bucket"] = length_bucket(c)
    out_csv.to_csv(sources.DERIVED / "research_fa_contracts.csv", index=False)

    # 1. the table
    _p("1. reconstructed signings", f"{len(c)} F rows 1969-2020 -> data/derived/research_fa_contracts.csv")
    need = c[c.pid.isin(["maddugr01", "hamptmi01", "zitoba01"]) & c.signing_date.isin(["1992-12-09", "2000-12-12", "2006-12-29"])]
    _p("required three", need[["signing_date", "name", "from_club", "to_club", "first_season", "est_length", "end_how",
                                "end_date", "length_conf", "first_year_salary", "est_aav", "est_aav_capped", "salary_cov"]])

    # 2. spot check
    sc = spot_check(c21)
    _p("2. spot check: reference deals not found", sc[~sc.found][["pid", "first_season", "club"]] if (~sc.found).any() else "none")
    scf = sc[sc.found].copy()
    _p("spot check, all reference deals", spot_summary(sc))
    _p("spot check by rule-set verdict", spot_summary(sc, "length_conf"))
    scf["trusted"] = np.where(scf.length_conf == "ok", "trusted (ok)", "flagged")
    _p("spot check trusted vs flagged", spot_summary(scf, "trusted"))
    scf["ref_bucket"] = pd.cut(scf.ref_years, [0, 1, 3, 5, 20], labels=["1", "2-3", "4-5", "6+"])
    _p("spot check by reported length", spot_summary(scf, "ref_bucket"))
    _p("trusted only, by reported length", spot_summary(scf[scf.length_conf == "ok"], "ref_bucket"))
    scf["est_bucket"] = pd.cut(scf.est_length, [0, 1, 3, 5, 20], labels=["1", "2-3", "4-5", "6+"])
    _p("spot check by RECONSTRUCTED length", spot_summary(scf, "est_bucket"))
    scf["era"] = pd.cut(scf.first_season, [1970, 1989, 1999, 2009, 2021], labels=["1977-89", "1990-99", "2000-09", "2010-20"])
    _p("spot check by era", spot_summary(scf, "era"))
    gp = game_pool(c)
    rows = []
    for cap in (3, 4, 5, 6, 7, 8, 10):
        def trusted(d, cap=cap):
            return (d.length_conf.isin(["ok", "over_cap_extension_suspected"])) & (d.est_length <= cap)
        t = scf[trusted(scf) & (scf.est_length >= 2)]
        rows.append(dict(cap=cap, ref_multi_year_trusted=len(t), exact=round(float((t["diff"] == 0).mean()), 3),
                         within_one=round(float((t["diff"].abs() <= 1).mean()), 3),
                         too_long_by_2plus=int((t["diff"] >= 2).sum()),
                         game_pool_multi_year_trusted=int((trusted(gp) & (gp.est_length >= 2)).sum())))
    _p("choice of the length cap (multi-year deals that would be trusted at each cap)", pd.DataFrame(rows).set_index("cap"))
    _p("reference deals by complication (all 'kind' codes, hit or miss)",
       pd.Series([n.split(":")[0] if n else "none" for *_x, n in REFERENCE_TEST_ONLY]).value_counts())
    _p("why the misses missed (all)", scf[scf["diff"] != 0].kind.value_counts())
    _p("why the misses missed (trusted only)", scf[(scf["diff"] != 0) & (scf.length_conf == "ok")].kind.value_counts())
    _p("AAV error where the length is exact", scf[scf["diff"] == 0].aav_err.describe(percentiles=[.5, .75, .9]))
    _p("AAV error, capped AAV, all with money", scf.aav_capped_err.describe(percentiles=[.5, .75, .9]))
    _p("signed est/ref AAV - 1 where length exact", (scf[scf["diff"] == 0].est_aav / scf[scf["diff"] == 0].ref_aav - 1).describe(percentiles=[.1, .5, .9]))
    _p("first-year salary / reported AAV (all)", (scf.first_year_salary / scf.ref_aav).describe(percentiles=[.25, .5, .75]))
    miss = scf[scf["diff"] != 0][["name", "signing_date", "club", "ref_years", "est_length", "end_how", "length_conf", "why"]]
    _p("every miss", miss)
    _p("full spot-check table", scf.assign(ref_aav_m=scf.ref_aav / 1e6, est_aav_m=scf.est_aav / 1e6)[
        ["name", "signing_date", "club", "ref_years", "est_length", "diff", "length_conf", "ref_aav_m", "est_aav_m", "aav_err"]])

    # 3. noise catalogue
    for k, v in noise_catalogue(c).items():
        _p("3. noise: " + k, v)
    yrs = sorted(d[:4] + "-" + d[4:6] + "-" + d[6:] for d in minor_league_fa_days() if d >= "1969")
    _p("minor-league free-agent days found", ", ".join(yrs))
    g = game_pool(c)
    rel = g[(g.end_how == "release") & (g.event_length == 1) & g.first_season.between(LAHMAN_SAL[0], LAHMAN_SAL[1] - 1)]
    _p("released after one season (Lahman years): share still on the club's salary list the next year",
       (len(rel), round(float(rel.paid_through_used.mean()), 3)))
    _p("club salary lists by season", club_payroll_coverage())

    # 4. price of a win
    pw = price_of_win(c21)
    pwa = price_of_win(c21, basis="aav")
    out = pw.join(pwa[["raw_m", "adj_m", "smooth_m", "recommended_m", "prior_m", "filtered_m"]].add_prefix("aav_"))
    out.to_csv(sources.DERIVED / "research_price_of_win.csv")
    _p("4. price of a win, first-year dollars ($M per projected WAR)",
       pw[["winter", "n", "dollars_m", "proj_war", "war_coverage", "raw_m", "se_log", "star_factor", "adj_m",
           "median_ratio_m", "smooth_m", "recommended_m", "own_weight", "prior_m", "filtered_m"]])
    _p("same on an AAV basis", pwa[["winter", "n", "raw_m", "adj_m", "smooth_m", "recommended_m", "prior_m", "filtered_m"]])
    _p("constants", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in pw.attrs.items() if k != "loo"})
    _p("constants, AAV basis", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in pwa.attrs.items() if k != "loo"})
    lo, hi = FULL_LIST_WINTERS
    full = pw.loc[lo:hi]
    _p("median bootstrap se of log(raw), full-list winters / before 1985",
       (round(float(full.se_log.median()), 3), round(float(pw.loc[:1984].se_log.median()), 3)))
    _p("raw vs smooth, full-list winters: rms log gap", _rms(np.log(full.raw_m / full.smooth_m)))
    _p("raw vs prior (earlier winters only), full-list winters: rms / mean log gap",
       (_rms(np.log(full.raw_m / full.prior_m)), round(float(np.log(full.raw_m / full.prior_m).mean()), 3)))
    _p("recommended vs prior, full-list winters: rms log gap", _rms(np.log(full.recommended_m / full.prior_m)))
    _p("raw vs (last winter's raw x drift), full-list winters: rms log gap",
       _rms(np.log(pw.raw_m / (pw.raw_m.shift(1) * np.exp(pw.attrs["drift"]))).loc[lo:hi]))
    early = pw.loc[1978:1985]
    _p("recommended vs prior, 1978-85: rms / mean log gap",
       (_rms(np.log(early.recommended_m / early.prior_m)), round(float(np.log(early.recommended_m / early.prior_m).mean()), 3)))
    _p("share of full-list winters where recommended is within 10% / 20% of prior",
       (round(float((np.log(full.recommended_m / full.prior_m).abs() < np.log(1.1)).mean()), 2),
        round(float((np.log(full.recommended_m / full.prior_m).abs() < np.log(1.2)).mean()), 2)))
    _p("largest gaps recommended/prior", (full.recommended_m / full.prior_m).sort_values().round(2).iloc[[0, 1, 2, -3, -2, -1]])
    _p("filtered (no later winters) vs recommended: rms log gap, full-list winters / before 1985",
       (_rms(np.log(full.filtered_m / full.recommended_m)), _rms(np.log(pw.loc[:1984].filtered_m / pw.loc[:1984].recommended_m))))
    _p("filtered vs prior, full-list winters / 1978-85: rms log gap",
       (_rms(np.log(full.filtered_m / full.prior_m)), _rms(np.log(early.filtered_m / early.prior_m))))
    rd = prior_recursive_drift(pw)
    _p("prior with a drift learnt only from earlier winters (n0=5, window=8) vs recommended: rms / mean log gap, 1978-85 then full-list",
       ((_rms(np.log(early.recommended_m / rd)), round(float(np.log(early.recommended_m / rd).mean()), 3)),
        (_rms(np.log(full.recommended_m / rd)), round(float(np.log(full.recommended_m / rd).mean()), 3))))
    odi = own_deal_influence(c21)
    _p("how far one deal moves its own winter's raw rate (|log change|), game-eligible deals",
       pd.DataFrame({"before_1985": odi[odi.first_season < 1985].abs_log_change.describe(percentiles=[.5, .9, .99]),
                     "1985_on": odi[odi.first_season >= 1985].abs_log_change.describe(percentiles=[.5, .9, .99])}))
    mpool = market_pool(c21).groupby("first_season")
    topshare = mpool.first_year_salary.apply(lambda v: v.max() / v.sum())
    _p("largest single deal's share of the winter's first-year dollars: median before 1985 / median and max 1986-2019",
       (round(float(topshare.loc[:1984].median()), 3), round(float(topshare.loc[lo:hi].median()), 3), round(float(topshare.loc[lo:hi].max()), 3)))
    _p("AAV-basis / first-year-basis raw rate, full-list winters", (pwa.raw_m / pw.raw_m).loc[lo:hi].describe(percentiles=[.25, .5, .75]))
    _p("thin-sample bias: star-only rate / full rate (share of projected WAR kept)",
       thin_sample_bias(c21).describe(percentiles=[.25, .5, .75]).loc[["25%", "50%", "75%"]])
    emu = thin_winter_emulation(c21, pw)
    _p("thin-winter emulation (keep stars with 50% of WAR): rms / mean log error vs the full-sample rate",
       pd.DataFrame({"rms": emu.drop(columns="n_kept").apply(_rms), "mean": emu.drop(columns="n_kept").mean().round(3)}))
    _p("emulation: median signings kept", emu.n_kept.median())
    allm = market_pool(c21, include_minor=True).groupby("first_season").apply(
        lambda d: d.first_year_salary.sum() / d.proj_war.sum() / 1e6, include_groups=False)
    _p("rate with near-minimum deals included / main rate, full-list winters", (allm / pw.raw_m).loc[lo:hi].describe(percentiles=[.5]))
    off = c21[(c21.entry == "fa") & ~c21.in_season & c21.played_first_season]
    for a, b in ((1978, 1984), (2017, 2019), (2020, 2021)):
        o = off[off.first_season.between(a, b)]
        _p(f"{a}-{b} off-season FA signings who played: n and mean projected WAR by salary on file",
           o.groupby(o.first_year_salary.notna()).proj_war.agg(["size", "mean"]))

    # 5. counts
    _p("5. filter funnel", filter_funnel(c))
    _p("game-eligible signings by decade", game_counts(c))
    _p("eligible, needs-lookup reasons", g[length_bucket(g) == "needs_lookup"].length_conf.value_counts())
    _p("eligible by reconstructed length", pd.crosstab(g.est_length.clip(upper=8), length_bucket(g)))
    _p("eligible: salary source", g.salary_src.value_counts())
    yr = pd.to_numeric(g.signing_date.str[:4])
    _p("eligible by signing-year block and salary source", pd.crosstab(pd.cut(yr, [1968, 1975, 1983, 2015, 2018, 2020]), g.salary_src))
    big = g[g.proj_war >= 2.0]
    _p("eligible with projected WAR >= 2", pd.crosstab((pd.to_numeric(big.signing_date.str[:4]) // 10 * 10), length_bucket(big)))
    g["usd_m"] = g.est_aav_capped / 1e6
    g["wins_paid_for"] = [wins_bought(a, s, pwa) for a, s in zip(g.est_aav_capped, g.first_season)]
    _p("eligible: 'paid like an X-win player' (AAV / AAV-basis rate) quantiles", g.wins_paid_for.describe(percentiles=[.1, .25, .5, .75, .9]))
    _p("eligible and paid like a 1+ win player, by decade",
       pd.crosstab(pd.to_numeric(g[g.wins_paid_for >= 1].signing_date.str[:4]) // 10 * 10, length_bucket(g[g.wins_paid_for >= 1]), margins=True))
    _p("eligible and paid like a 2+ win player, by decade",
       pd.crosstab(pd.to_numeric(g[g.wins_paid_for >= 2].signing_date.str[:4]) // 10 * 10, length_bucket(g[g.wins_paid_for >= 2]), margins=True))
    _p("eligible by decade and verdict", pd.crosstab(pd.to_numeric(g.signing_date.str[:4]) // 10 * 10, g.length_conf))
    for k, v in survivor_bias(c, pw).items():
        _p("survivor bias of the trust rule (first-season WAR minus projection): " + k, v)
    top = g[g.est_length >= 6]
    _p("eligible deals reconstructed at 6+ seasons (the hand-lookup list), by decade",
       pd.crosstab(pd.to_numeric(top.signing_date.str[:4]) // 10 * 10, top.length_conf))


if __name__ == "__main__":
    main()
