"""Fit the depth-chart constants (pipeline/roster.py) on league-wide history.

Run:  python -m pipeline.roster_fit        fits, prints the constants and saves them to constants.json
                                           under "roster" and "_roster_report" (other keys untouched)

THIS MODULE LOOKS AT WHAT HAPPENED AFTER EACH CHART DATE. That is what fitting is: a chart
built from what was known before a season is set beside what the club then got. So it
sits on the fitting side, like fit.py, and roster.py must never import it.

Nothing here looks at which moves the game asks about: every club-season is used.

What is fitted, and on what
  lineup weights     what a club got from the second and third man at a position, relative to
                     the first, per win of projection (club-seasons, charts on Opening Day morning)
  rotation, bullpen  the same by place in the queue of starters and of relievers
  off_position       what a man is worth at a position he has not played, relative to his own
  fade               how much of a chart's edge at a slot is still there one and two seasons on
The study that chose the forms, with the out-of-sample checks, is research/roster.py -> roster.md.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from . import metric, projection, roster, seasons, sources

FIT_FIRST, FIT_LAST = 1969, 2019      # chart seasons used (the transaction file is complete through 2021)
DATA_LAST = 2025                      # last season with both WAR and games by position
BUCKETS = roster.FIELD + ("DH", "PH", "SP", "RP")
LINEUP_BUCKETS = roster.FIELD + ("DH", "PH")
MAX_H = roster.PROJ_SEASONS


# =============================================================================== what clubs actually got
@functools.lru_cache(maxsize=None)
def role_outs() -> dict:
    """season -> (outs per start, outs per relief appearance), by least squares on every pitcher
    stint of the season. Used only to split a swingman's WAR between rotation and bullpen."""
    st = metric.player_stints()
    ap = sources.appearances()[["pid", "year", "team", "G_p"]]
    d = st[(st.ipouts > 0) & (st.year >= 1960)].groupby(["pid", "year", "team"], as_index=False)[["ipouts", "gs_p"]].sum()
    d = d.merge(ap, on=["pid", "year", "team"], how="left")
    d["rel"] = (d.G_p.fillna(d.gs_p) - d.gs_p).clip(lower=0)
    out = {}
    for y, g in d.groupby("year"):
        X = np.column_stack([g.gs_p.values, g.rel.values]).astype(float)
        coef = np.linalg.lstsq(X, g.ipouts.values.astype(float), rcond=None)[0]
        out[int(y)] = (float(coef[0]), float(coef[1]))
    return out


@functools.lru_cache(maxsize=None)
def actual() -> pd.DataFrame:
    """What every club got from every player at every slot: one row per season, franchise, player
    and bucket (C ... RF, DH, PH = hitters' games with no position, SP, RP), WAR scaled to 162 games.

    How a player's WAR is split. A club-season of a position player goes to the positions he
    played in proportion to games at each (Lahman Appearances: C, 1B, 2B, 3B, SS, LF, CF, RF,
    DH; a game at two positions counts at both). A pitcher's goes to rotation and bullpen in
    proportion to estimated outs in each role: starts x that season's outs per start against
    relief appearances x outs per relief appearance. A pitcher's batting stays with his
    pitching; a position player's rare mound work goes to the bullpen."""
    st = metric.player_stints()
    st = st[(st.year >= 1966) & (st.year <= DATA_LAST)]
    s = st.groupby(["pid", "year", "team"], as_index=False)[["war", "war_bat", "war_pitch", "pa", "ipouts", "gs_p"]].sum()
    ap = sources.appearances()
    cols = [c for c, _ in roster.POS_COLS]
    s = s.merge(ap[["pid", "year", "team", "G_p"] + cols], on=["pid", "year", "team"], how="left")
    s[["G_p"] + cols] = s[["G_p"] + cols].fillna(0.0)
    ro = role_outs()
    rows = []
    for r in s.itertuples(index=False):
        sc = projection.season_scale(int(r.year))
        fr = roster.franchise(r.team)
        games = np.array([getattr(r, c) for c in cols], dtype=float)
        gsum = games.sum()
        ops, opr = ro.get(int(r.year), (18.0, 4.0))
        so = r.gs_p * ops
        rel = max(r.G_p - r.gs_p, 0.0) * opr
        share_sp = so / (so + rel) if (so + rel) > 0 else (1.0 if r.gs_p > 0 else 0.0)
        pitcher = r.ipouts > 0 and (gsum == 0 or r.ipouts > r.pa * 0.75)
        bat, pit = r.war_bat * sc, r.war_pitch * sc
        if pitcher:
            pit, bat = pit + bat, 0.0
        if pit != 0.0 or r.ipouts > 0:
            if not pitcher:
                share = 0.0                       # a position player on the mound: bullpen
            else:
                share = share_sp
            if share > 0:
                rows.append((int(r.year), fr, r.pid, "SP", pit * share, r.ipouts * share / 600.0 * sc))
            if share < 1:
                rows.append((int(r.year), fr, r.pid, "RP", pit * (1 - share), r.ipouts * (1 - share) / 600.0 * sc))
        if not pitcher and (bat != 0.0 or r.pa > 0):
            if gsum > 0:
                for (c, label), g in zip(roster.POS_COLS, games):
                    if g > 0:
                        rows.append((int(r.year), fr, r.pid, label, bat * g / gsum, r.pa * g / gsum / 650.0 * sc))
            else:
                rows.append((int(r.year), fr, r.pid, "PH", bat, r.pa / 650.0 * sc))
    return pd.DataFrame(rows, columns=["year", "fr", "pid", "bucket", "war", "pt"])


@functools.lru_cache(maxsize=None)
def actual_index() -> dict:
    """Fast lookups into actual(): by (year, franchise, bucket) -> {pid: war}; by (year, franchise, pid) -> war."""
    a = actual()
    by_slot: dict = {}
    by_man: dict = {}
    pt_man: dict = {}
    for y, fr, pid, b, w, pt in zip(a.year, a.fr, a.pid, a.bucket, a.war, a.pt):
        by_slot.setdefault((y, fr, b), {})[pid] = by_slot.get((y, fr, b), {}).get(pid, 0.0) + w
        by_man[(y, fr, pid)] = by_man.get((y, fr, pid), 0.0) + w
        pt_man[(y, fr, pid)] = pt_man.get((y, fr, pid), 0.0) + pt
    anywhere: dict = {}
    for (y, fr, pid), w in by_man.items():
        anywhere[(y, pid)] = anywhere.get((y, pid), 0.0) + w
    return {"slot": by_slot, "man": by_man, "pt": pt_man, "anywhere": anywhere}


# =============================================================================== charts before each season
def chart_date(season: int, when: str = "opening") -> pd.Timestamp:
    """The morning a study chart is drawn: Opening Day, or 1 July for the mid-season check."""
    if when == "opening":
        return seasons.season_bounds()[season][0]
    if when == "july":
        return pd.Timestamp(year=season, month=7, day=1)
    raise ValueError(when)


def frames(first: int = FIT_FIRST, last: int = FIT_LAST, when: str = "opening", off: float | None = None,
           consts: dict | None = None) -> dict:
    """Every club's chart on the chosen morning of every season, as long tables.

    cells   one row per season, club, horizon h, position and string: who was dealt there
            (pid, his projection for season+h, the credited value, native = he has played there)
    bench   hitters left over after three strings
    arms    starters and relievers in queue order
    men     every member with his role, main position and projections
    The deal for horizon h uses the projections for season+h, as roster.marginal does."""
    consts, rc, key = roster._resolve(consts)
    off = rc["off_position"] if off is None else off
    cells, bench, arms, men = [], [], [], []
    for S in range(first, last + 1):
        date = chart_date(S, when)
        D = roster._ymd(date)
        sp, frac_left = roster._season_point(date)
        for lg in ("AL", "NL"):
            dh = roster.has_dh(lg, S)
            slots = roster.FIELD + (("DH",) if dh else ())
            for fr in roster.league_clubs(lg, S):
                entries = [roster._base(m.pid, sp.season, key) for m in roster._members(fr, D)]
                for e in entries:
                    men.append((S, fr, e.pid, e.kind, e.pos, e.age) + tuple(e.proj))
                hitters = [e for e in entries if e.kind == "H"]
                for h in range(MAX_H):
                    strings, left = roster._deal_hitters(hitters, slots, h, off)
                    for s, lst in strings.items():
                        for k, (e, v) in enumerate(lst):
                            cells.append((S, fr, h, s, k + 1, e.pid, e.proj[h], v, s in e.elig, e.pos))
                    for e in left:
                        bench.append((S, fr, h, e.pid, e.proj[h]))
                    for kind in ("SP", "RP"):
                        q = sorted((e for e in entries if e.kind == kind), key=lambda e: (-e.proj[h], e.pid))
                        for k, e in enumerate(q):
                            arms.append((S, fr, h, kind, k + 1, e.pid, e.proj[h]))
    pc = [f"p{h}" for h in range(MAX_H)]
    return {
        "cells": pd.DataFrame(cells, columns=["S", "fr", "h", "slot", "k", "pid", "proj", "v", "native", "pos"]),
        "bench": pd.DataFrame(bench, columns=["S", "fr", "h", "pid", "proj"]),
        "arms": pd.DataFrame(arms, columns=["S", "fr", "h", "kind", "k", "pid", "proj"]),
        "men": pd.DataFrame(men, columns=["S", "fr", "pid", "kind", "pos", "age"] + pc),
        "when": when, "off": off,
    }


def club_seasons(first: int = FIT_FIRST, last: int = FIT_LAST) -> list:
    out = []
    for S in range(first, last + 1):
        for lg in ("AL", "NL"):
            for fr in roster.league_clubs(lg, S):
                out.append((S, fr, lg))
    return out
