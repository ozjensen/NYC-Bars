"""Estimated major-league service time. Service is not in any source, so it is
rebuilt from what is: when he debuted and how much he played each season.

Rules (constants tuned in research/control.py against two things the data does
show: the autumn players first filed for free agency, and the pay jump at
arbitration; see research/control.md):

  * A year of service is 172 days on a big-league roster.
  * "Roster share" of a season is estimated from games: an everyday hitter appears
    in most of his club's games, a bench player in fewer, so games are divided by
    the share of club games a man with his plate appearances per game would play.
    Pitchers: starts and relief outings are converted to roster days.
  * Debut season: credited from the debut date to the end of the season, times
    his roster share over those games.
  * Later seasons: a player with under 2.5 years is credited his roster share (he
    may have been sent down); an established player gets the full year (an absence
    is assumed to be the injured list, which earns service).
  * A wholly missed season counts if he was established (4+ years) or was up
    nearly all of the season before.

Nothing here reads a season that is not yet complete on the decision date.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from . import metric, seasons, sources

PARAMS = dict(year_days=172.0, c_pa=0.15, r_min=0.30, r_max=0.80, w_start=6.0, w_relief=3.5, theta_pit=0.85,
              k_established=2.5, k_gap=4.0, gap_prev_credit=0.8)
FA_YEARS = 6.0
TOL = 0.05                      # about nine days: the estimate cannot tell 5.95 from 6.0
ARB_YEARS = 3.0
ARB_YEARS_THROUGH_1986 = 2.0    # arbitration came after two years through the 1986 season


def arb_years(season: int) -> float:
    return ARB_YEARS_THROUGH_1986 if season <= 1986 else ARB_YEARS


def roster_share(g: float, gs_p: float, pa: float, is_pitcher: bool, club_games: float) -> float:
    """Share of a stretch of `club_games` he was on the active roster, estimated from games."""
    p = PARAMS
    club_games = max(float(club_games), 1.0)
    if is_pitcher:
        sh = (p["w_start"] * gs_p + p["w_relief"] * max(g - gs_p, 0.0)) / club_games / p["theta_pit"]
    else:
        r = min(max(p["c_pa"] * pa / max(g, 1.0), p["r_min"]), p["r_max"])
        sh = g / (club_games * r)
    return float(min(max(sh, 0.0), 1.0))


@functools.lru_cache(maxsize=None)
def _history() -> dict:
    """pid -> list of (year, credit, service_after), one per season from debut to his last in the file."""
    ps = metric.player_seasons()
    people = sources.people().set_index("pid")
    bounds = seasons.season_bounds()
    p = PARAMS
    rows: dict = {}
    for r in ps.itertuples(index=False):
        rows.setdefault(r.pid, {})[int(r.year)] = r
    out: dict = {}
    for pid, by_year in rows.items():
        debut = people.at[pid, "debut"] if pid in people.index else pd.NaT
        first = debut.year if not pd.isna(debut) else min(by_year)
        last = max(by_year)
        svc, last_credit, hist = 0.0, 0.0, []
        for year in range(first, last + 1):
            r = by_year.get(year)
            start, end, club_games = bounds.get(year, (pd.Timestamp(year=year, month=4, day=5),
                                                       pd.Timestamp(year=year, month=10, day=1), 162))
            played = r is not None and (r.g or 0) > 0
            if not played:
                credit = 1.0 if (svc >= p["k_gap"] or last_credit >= p["gap_prev_credit"]) else 0.0
                last_credit = 0.0
            else:
                is_p = bool(r.ipouts > 0.75 * r.pa and r.ipouts > 0)
                if year == first and not pd.isna(debut):
                    season_days = max((end - start).days + 1, 1)
                    days_left = max((end - max(debut, start)).days + 1, 0)
                    full = p["year_days"] if season_days >= p["year_days"] else season_days * p["year_days"] / 183.0
                    window = min(max(days_left / full, 0.0), 1.0)
                    games = club_games * min(max(days_left / season_days, 0.02), 1.0)
                    credit = window * roster_share(r.g, r.gs_p, r.pa, is_p, games)
                elif svc >= p["k_established"]:
                    credit = 1.0
                else:
                    credit = roster_share(r.g, r.gs_p, r.pa, is_p, club_games)
                last_credit = credit
            svc += credit
            hist.append((year, credit, svc))
        out[pid] = hist
    return out


def before_season(pid: str, season: int, params: dict | None = None) -> float:
    """Estimated service at the START of `season` (uses only seasons before it)."""
    hist = _history().get(pid)
    if not hist:
        return 0.0
    p = PARAMS
    svc, last_year, last_credit = 0.0, None, 0.0
    for year, credit, after in hist:
        if year >= season:
            break
        svc, last_year, last_credit = after, year, credit
    if last_year is None:
        return 0.0
    gap = (season - 1) - last_year          # completed seasons after his last one in the file
    if gap >= 1:
        if svc >= p["k_gap"] or last_credit >= p["gap_prev_credit"]:
            svc += 1.0
        if svc >= p["k_gap"]:
            svc += max(gap - 1, 0)
    return float(svc)


def end_of_season(st, svc_in: float) -> float:
    """Estimated service once the decision season is complete, assuming he stays in the majors
    from the decision date on. `st` is a players.PlayerState."""
    if not st.in_season or svc_in >= PARAMS["k_established"] or st.current is None:
        return svc_in + 1.0
    _, _, club_games = seasons.season_bounds().get(st.season, (None, None, 162))
    c = st.current
    is_p = st.kind in ("SP", "RP")
    so_far = st.frac_played * roster_share(c.g, c.gs_p, c.pa, is_p, club_games * max(st.frac_played, 0.02))
    if st.debut is not None and not pd.isna(st.debut) and st.debut.year == st.season:
        so_far = min(so_far, max((st.date - st.debut).days, 0) / PARAMS["year_days"])
    return svc_in + min(1.0, so_far + (1.0 - st.frac_played))
