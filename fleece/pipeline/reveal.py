"""The sealed half of a question: the answer key, the explanation, and what really happened.

Shown only AFTER the player answers. Two parts that never mix:
  * the process grade (verdict, key factor, reasons): built from the Grade alone,
    which only knows the decision day;
  * what actually happened (names, clubs, date, later performance): built from the
    result record. This module is allowed to look at the future; grade.py is not.

Every sentence is assembled from the data. Nothing about any particular move is
written by hand.
"""
from __future__ import annotations

import math

import pandas as pd

from . import explain, grade, market, outcomes

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def date_text(d: pd.Timestamp) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def money(x: float) -> str:
    if x >= 1e6:
        return f"${x / 1e6:.1f} million"
    return f"${x:,.0f}"


def _wins(x: float, places: int = 1) -> str:
    return f"{x:+.{places}f}"


def _names(avs) -> str:
    parts = []
    for av in avs:
        if av.kind == "ptbnl":
            parts.append(f"a player to be named ({av.asset.name})" if av.asset.name else "a player to be named")
        elif av.kind == "minor":
            parts.append(f"minor leaguer {av.asset.name}")
        else:
            parts.append(av.asset.name)
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _span(n: int, in_season: bool) -> str:
    if in_season:
        return "the rest of that season" if n == 1 else f"the rest of that season and the next {n - 1}"
    return "the next season" if n == 1 else f"the next {n} seasons"


def _asset_after(av, res: dict, date: pd.Timestamp, to_name: str) -> dict:
    """One player's reveal line: who he was, what the projection said, what he did."""
    a = av.asset
    out = {"name": a.name, "type": av.kind}
    if av.kind == "mlb":
        st = av.state
        n = res["seasons"]
        career = outcomes.career_after(a.pid, date, a.from_team, a.to_team)
        out.update({"proj": round(res["projected"], 1), "actual": round(res["war_window"], 1), "n": n,
                    "with_club": round(res["war_new_club"], 1), "career": round(career, 1)})
        out["text"] = (f"Projected {res['projected']:.1f} WAR over {_span(n, st.in_season)}; he produced "
                       f"{res['war_window']:.1f} ({res['war_new_club']:.1f} of it for the {to_name}). "
                       f"From the move to the end of his career: {career:.1f} WAR.")
        return out
    out.update({"proj": None, "actual": round(res["war_window"], 1), "n": res["seasons"]})
    word = "player to be named" if av.kind == "ptbnl" else "minor leaguer"
    lead = ""
    if av.kind == "ptbnl" and a.named_on:
        try:
            nd = pd.Timestamp(year=int(a.named_on[:4]), month=int(a.named_on[4:6]), day=max(int(a.named_on[6:8]), 1))
            lead = f"Named on {date_text(nd)}. "
        except Exception:
            lead = ""
    if a.pid is None and res["seasons"] == 0:
        fate = "He never reached the majors."
    elif res["seasons"] == 0:
        fate = "He did not play in the majors in the next eight seasons."
    else:
        n = res["seasons"]
        fate = (f"He produced {res['war_window']:.1f} WAR over his first {n} big-league "
                f"season{'s' if n != 1 else ''} after the move.")
    how = "Valued from his minor-league record" if getattr(av, "basis", "") == "rating" else f"Valued as an average {word}"
    out["text"] = f"{lead}{how}. {fate}"
    return out


def _result_text(club_name: str, res: dict) -> str:
    net = res["net"]
    if res["sign"] > 0:
        return f"Counted the same way as the grade, it came out {abs(net):.1f} wins ahead for the {club_name}."
    if res["sign"] < 0:
        return f"Counted the same way as the grade, it came out {abs(net):.1f} wins behind for the {club_name}."
    return f"Counted the same way as the grade, it was close to a wash for the {club_name} ({net:+.1f} wins)."


def finish_line(team: str, season: int) -> str | None:
    """How the club's season ended. An OUTCOME, so it lives on this side of the wall."""
    from . import standings
    r = standings.table().last_season(team, season)
    if r is None:
        return None
    extra = (", won the World Series" if r["title"] else ", won the pennant" if r["pennant"]
             else ", made the postseason" if r["playoffs"] else ", missed the postseason")
    return f"finished {r['w']}-{r['l']}{extra}"


def _club_after(g, team_name: str) -> str | None:
    fin = finish_line(g.team, g.club.season)
    if not fin:
        return None
    when = "that season" if g.club.in_season else "the next season"
    return f"The {team_name} {fin} {when}."


def _why(g) -> list:
    """Two or three reasons, biggest first, each tagged with its factor."""
    ranked = sorted(g.deltas.items(), key=lambda kv: -abs(kv[1]))
    out = []
    for f, dlt in ranked:
        if len(out) >= 3 or (out and abs(dlt) < 0.05):
            break
        s = explain.factor_sentence(g, f)
        if s:
            out.append({"factor": f, "text": s, "key": f in g.key})
    return out


def _verdict_line(g) -> str:
    if g.kind == "trade":
        return (f"You would get {explain._side(g.gets)} and give up {explain._side(g.gives)}. After salaries, aging and "
                f"what a win is worth to your club, that comes to {g.net:+.1f} wins for you.")
    if g.kind == "fa":
        av = g.gets[0]
        yrs = g.extra["years"]
        return (f"He projects for {sum(av.proj):.1f} WAR over the {yrs} year{'s' if yrs != 1 else ''}; the contract pays "
                f"for {sum(av.cost):.1f}. For your club that comes to {g.net:+.1f} wins.")
    return (f"About {round(g.extra['stick'] * 100)}% of picks like him last the season. Weighing what he might become "
            f"against the roster spot, the pick is worth {g.net:+.2f} wins.")


def answer(d, consts: dict) -> dict:
    """Everything the game shows after the player has answered question `d`."""
    g, res = d.grade, d.result
    year = g.club.season
    me = explain.team_name(g.team, g.date.year)
    out = {"id": d.id, "kind": d.kind, "verdict": int(g.verdict), "key": list(g.key),
           "net": round(float(g.net), 2), "verdict_line": _verdict_line(g), "why": _why(g),
           "date": g.date.strftime("%Y-%m-%d"), "date_text": date_text(g.date), "me": me,
           "result": int(res["sign"]), "result_net": round(float(res["net"]), 1),
           "result_text": _result_text(me, res), "club_after": _club_after(g, me)}
    if d.kind == "trade":
        other = explain.team_name(g.extra["other"], g.date.year)
        out["them"] = other
        out["headline"] = (f"{date_text(g.date)}: the {me} got {_names(g.gets)} from the {other} "
                           f"for {_names(g.gives)}.")
        out["get"] = [_asset_after(v, r, g.date, me) for v, r in zip(g.gets, res["gets"])]
        out["give"] = [_asset_after(v, r, g.date, other) for v, r in zip(g.gives, res["gives"])]
    elif d.kind == "fa":
        av, r = g.gets[0], res["gets"][0]
        yrs = int(g.extra["years"])
        then = market.money_text(g.extra["aav"])
        now = market.money_text(market.todays_money(g.extra["paid_wins"], consts))
        out["headline"] = (f"{date_text(g.date)}: {av.asset.name} signed with the {me} as a free agent. Rebuilt from "
                           f"salary records: {yrs} year{'s' if yrs != 1 else ''} at about {then} a year "
                           f"(about {now} a year in today's money).")
        career = outcomes.career_after(av.asset.pid, g.date, None, g.team)
        out["player"] = {"name": av.asset.name, "type": "mlb", "proj": round(r["projected"], 1),
                         "actual": round(r["war_window"], 1), "n": yrs, "career": round(career, 1),
                         "paid_for": round(float(sum(av.cost)), 1),
                         "text": (f"Projected {r['projected']:.1f} WAR over the deal and paid for {sum(av.cost):.1f}; "
                                  f"he produced {r['war_window']:.1f}. From the signing to the end of his career: "
                                  f"{career:.1f} WAR.")}
    else:
        av, r = g.gets[0], res["gets"][0]
        pick = d.source
        frm = explain.team_name(pick["from_team"], g.date.year)
        via = ""
        if pick.get("passed_on"):
            via = f" (drafted by the {explain.team_name(pick['drafted_by'], g.date.year)} and passed on the same day)"
        out["them"] = frm
        out["headline"] = f"{date_text(g.date)}: the {me} took {av.asset.name} from the {frm} in the Rule 5 draft{via}."
        if pick.get("returned"):
            back = pick.get("returned_on")
            when = f" on {date_text(back)}" if back is not None and not pd.isna(back) else ""
            fate = f"He did not stick: he was offered back{when}."
        else:
            fate = "He stuck with the club."
        out["player"] = {"name": av.asset.name, "type": av.kind, "proj": None, "actual": round(r["war_window"], 1),
                         "n": 6, "kept": bool(r.get("kept")),
                         "text": f"{fate} Over the next six seasons he produced {r['war_window']:.1f} WAR in the majors."}
    return out


def check_sane(ans: dict) -> None:
    """Fail loudly if a number that will be shown is not a number."""
    def walk(x, path=""):
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            raise ValueError(f"not a number at {path}")
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{path}.{k}")
        if isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
    walk(ans)
