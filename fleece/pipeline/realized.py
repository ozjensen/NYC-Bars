"""What a move turned out to be worth, measured the same way the grade measures it.

The grade says: value = sum of discount^k x (PROJECTED war x win-multiplier - cost).
Here the projected WAR is swapped for ACTUAL WAR and nothing else changes, so the
process grade and the result are in the same units and a move can be called a
good call / bad beat fairly.

This module looks at the future on purpose. grade.py must never import it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import control, grade, outcomes, projection

TOKEN_SEASONS = 8      # how far to follow a minor leaguer or player to be named
MIN_WASH = 0.5         # results inside +/- this many wins count as a wash


def _scaled(year: int, war: float) -> float:
    """Short seasons are scaled to 162 games, the same way the projection treats them."""
    return war * projection.season_scale(year)


def asset_result(av: grade.AssetValue, date: pd.Timestamp, club, consts: dict) -> dict:
    """Realised surplus wins for one asset, plus the plain numbers shown in the reveal."""
    a = av.asset
    if av.kind == "mlb" and av.state is not None and av.proj:
        n = len(av.proj)
        act = outcomes.after(a.pid, date, n, a.from_team, a.to_team)
        war = [_scaled(x["year"], x["war"]) for x in act]
        value = sum((grade.DISCOUNT ** k) * (war[k] * av.mult[k] - av.cost[k]) for k in range(n))
        return {"value": float(value), "war_window": float(sum(x["war"] for x in act)), "seasons": n,
                "war_new_club": float(sum(x["war_new"] for x in act)), "projected": float(sum(av.proj)),
                "war_by_season": [round(x["war"], 1) for x in act]}
    # tokens: follow him for eight seasons; he is a cheap, controlled player when he arrives
    act = outcomes.after(a.pid, date, TOKEN_SEASONS, a.from_team, a.to_team)
    played = [(k, x) for k, x in enumerate(act) if x["played"]][:6]
    avg_cost = control.prospect_cost_share(date, club.season, consts)
    value = sum((grade.DISCOUNT ** k) * _scaled(x["year"], x["war"]) * (1 - avg_cost) * club.multiplier(k) for k, x in played)
    return {"value": float(value), "war_window": float(sum(x["war"] for _, x in played)), "seasons": len(played),
            "war_new_club": float(sum(x["war_new"] for _, x in played)), "projected": None,
            "war_by_season": [round(x["war"], 1) for _, x in played]}


def trade_result(g: grade.Grade, consts: dict) -> dict:
    gets = [asset_result(v, g.date, g.club, consts) for v in g.gets]
    gives = [asset_result(v, g.date, g.club, consts) for v in g.gives]
    net = sum(x["value"] for x in gets) - sum(x["value"] for x in gives)
    return {"net": float(net), "gets": gets, "gives": gives, "sign": sign(net)}


def fa_result(g: grade.Grade, consts: dict) -> dict:
    r = asset_result(g.gets[0], g.date, g.club, consts)
    return {"net": r["value"], "gets": [r], "gives": [], "sign": sign(r["value"])}


def rule5_result(g: grade.Grade, pick: dict, consts: dict) -> dict:
    """If he was offered back, the club is out the fee and nothing else. If he stuck:
    this season's WAR at today's win value, later seasons as a cheap controlled player,
    minus the roster spot."""
    r5 = consts["rule5"]
    a = g.gets[0].asset
    act = outcomes.after(a.pid, g.date, 6, a.from_team, a.to_team)
    avg_cost = control.prospect_cost_share(g.date, g.club.season, consts, (1, 2, 3, 4, 5))
    if pick.get("returned"):
        value = -r5["fee_wins"] / 2.0
        kept = False
    else:
        kept = True
        y1 = _scaled(act[0]["year"], act[0]["war"]) * g.club.multiplier(0)
        later = sum((grade.DISCOUNT ** k) * _scaled(x["year"], x["war"]) * (1 - avg_cost) * g.club.multiplier(k)
                    for k, x in enumerate(act) if k >= 1)
        value = y1 + later - r5["roster_spot_wins"] * g.club.multiplier(0) - r5["fee_wins"]
    res = {"value": float(value), "war_window": float(sum(x["war"] for x in act)), "seasons": 6,
           "war_new_club": float(sum(x["war_new"] for x in act)), "projected": None,
           "war_by_season": [round(x["war"], 1) for x in act], "kept": kept}
    return {"net": float(value), "gets": [res], "gives": [], "sign": sign(value, wash=0.15)}


def sign(net: float, wash: float = MIN_WASH) -> int:
    if net > wash:
        return 1
    if net < -wash:
        return -1
    return 0
