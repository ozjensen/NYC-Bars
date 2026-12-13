"""THE value metric. This is the only file that knows where "wins" come from.

Today it reads Baseball-Reference WAR (bWAR). To swap the metric (FanGraphs WAR,
WARP, your own), replace the body of `player_stints()` so it returns the same
columns; nothing else in the pipeline reads the WAR files.

Columns returned by player_stints(), one row per player / season / team stint:
    pid        Lahman player id
    year       season
    stint      1, 2, ... in the order he played for clubs that season
    team       Retrosheet team code (None if the club code can't be mapped)
    age        baseball age that season
    war        total wins above replacement for the stint (batting + pitching rows)
    war_bat    position-player part      war_pitch  pitching part
    pa         plate appearances         ipouts     outs recorded as a pitcher
    g, gs_p    games; games started as a pitcher
    ops_plus   OPS+ for the stint (NaN if no PA)
    era_plus   ERA+ for the stint (NaN if no innings)
    salary     salary in dollars where the source has one (NaN otherwise)
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from . import sources

METRIC_NAME = "bWAR"
METRIC_CREDIT = "WAR, OPS+ and ERA+ from Baseball-Reference.com (baseball-reference.com/data)"


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.replace("NULL", np.nan), errors="coerce")


@functools.lru_cache(maxsize=None)
def player_stints() -> pd.DataFrame:
    raw = sources.RAW / "bref"
    bat = pd.read_csv(raw / "war_daily_bat.txt", dtype=str, keep_default_na=False, encoding="utf-8", encoding_errors="replace")
    pit = pd.read_csv(raw / "war_daily_pitch.txt", dtype=str, keep_default_na=False, encoding="utf-8", encoding_errors="replace")
    bat = bat[bat.lg_ID.isin(["AL", "NL"])]
    pit = pit[pit.lg_ID.isin(["AL", "NL"])]

    b = pd.DataFrame({
        "bbref_id": bat.player_ID, "year": bat.year_ID.astype(int), "stint": bat.stint_ID.astype(int),
        "team_br": bat.team_ID, "age": _num(bat.age), "war_bat": _num(bat.WAR).fillna(0.0),
        "pa": _num(bat.PA).fillna(0), "g_bat": _num(bat.G).fillna(0), "ops_plus": _num(bat.OPS_plus),
        "salary_b": _num(bat.salary),
    })
    p = pd.DataFrame({
        "bbref_id": pit.player_ID, "year": pit.year_ID.astype(int), "stint": pit.stint_ID.astype(int),
        "team_br": pit.team_ID, "age_p": _num(pit.age), "war_pitch": _num(pit.WAR).fillna(0.0),
        "ipouts": _num(pit.IPouts).fillna(0), "g_p": _num(pit.G).fillna(0), "gs_p": _num(pit.GS).fillna(0),
        "era_plus": _num(pit.ERA_plus), "salary_p": _num(pit.salary),
    })
    key = ["bbref_id", "year", "stint", "team_br"]
    m = b.merge(p, on=key, how="outer")
    m["age"] = m.age.fillna(m.age_p)
    for c in ("war_bat", "war_pitch", "pa", "ipouts", "g_bat", "g_p", "gs_p"):
        m[c] = m[c].fillna(0.0)
    m["war"] = m.war_bat + m.war_pitch
    m["g"] = np.maximum(m.g_bat, m.g_p)
    m["salary"] = m.salary_b.fillna(m.salary_p)
    m.loc[m.pa <= 0, "ops_plus"] = np.nan
    m.loc[m.ipouts <= 0, "era_plus"] = np.nan
    m["pid"] = m.bbref_id.map(sources.bbref_to_pid())
    m = m[m.pid.notna()].copy()
    m["team"] = [sources.br_team_to_retro(y, t) for y, t in zip(m.year, m.team_br)]
    cols = ["pid", "year", "stint", "team", "age", "war", "war_bat", "war_pitch", "pa", "ipouts",
            "g", "gs_p", "ops_plus", "era_plus", "salary"]
    return m[cols].sort_values(["pid", "year", "stint"]).reset_index(drop=True)


def _wavg(values: pd.Series, weights: pd.Series) -> float:
    ok = values.notna() & (weights > 0)
    if not ok.any():
        return np.nan
    return float(np.average(values[ok], weights=weights[ok]))


@functools.lru_cache(maxsize=None)
def player_seasons() -> pd.DataFrame:
    """Stints rolled up to one row per player-season (same columns, no stint/team;
    adds n_stints, is_pitcher and last_team)."""
    s = player_stints()
    g = s.groupby(["pid", "year"], sort=True)
    out = g.agg(age=("age", "first"), war=("war", "sum"), war_bat=("war_bat", "sum"),
                war_pitch=("war_pitch", "sum"), pa=("pa", "sum"), ipouts=("ipouts", "sum"),
                g=("g", "sum"), gs_p=("gs_p", "sum"), n_stints=("stint", "count"),
                last_team=("team", "last"), salary=("salary", "max")).reset_index()
    s2 = s.assign(_o=s.ops_plus.fillna(0) * s.pa, _e=s.era_plus.fillna(0) * s.ipouts,
                  _pa=s.pa.where(s.ops_plus.notna(), 0), _ip=s.ipouts.where(s.era_plus.notna(), 0))
    w = s2.groupby(["pid", "year"], sort=True)[["_o", "_e", "_pa", "_ip"]].sum().reset_index()
    out["ops_plus"] = np.where(w._pa > 0, w._o / w._pa.replace(0, np.nan), np.nan)
    out["era_plus"] = np.where(w._ip > 0, w._e / w._ip.replace(0, np.nan), np.nan)
    # the source repeats a full salary on each stint in some seasons (so: max, not sum), carries stray
    # 0 and 1 values, and from 2018 a $100,000 placeholder for minor-league deals: none are real salaries
    out.loc[(out.salary <= 1000) | ((out.salary == 100000) & (out.year >= 2018)), "salary"] = np.nan
    # a pitcher-season is one where he recorded more outs on the mound than he had PA x 0.75 at the plate
    out["is_pitcher"] = out.ipouts > out.pa * 0.75
    return out
