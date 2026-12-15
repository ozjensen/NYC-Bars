"""The sealed half of a question: the answer key, the memo, and what really happened.

Shown only AFTER the player answers. Two parts that never mix:
  * the process grade (verdict, key input, the front-office memo): built from the Grade alone by explain.py,
    which only knows the decision day;
  * what actually happened (names, clubs, date, later performance, the result): built from the result
    record. This module is allowed to look at the future; grade.py, explain.py and cards.py are not.

The reveal is a punchline (playtest P1): one line with your call against the sharp call, then the real names
in large type, then the memo's one-sentence summary and the what-if, and everything else folded under "Read
the memo". Every sentence is assembled from the data. Nothing about any particular move is written by hand.
"""
from __future__ import annotations

import math

import pandas as pd

from . import cards, explain, market, outcomes, realized

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def date_text(d: pd.Timestamp) -> str:
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def money(x: float) -> str:
    if x >= 1e6:
        return f"${x / 1e6:.1f} million"
    return f"${x:,.0f}"


def _names(avs) -> str:
    parts = []
    for av in avs:
        if av.kind == "ptbnl":
            parts.append(f"a player to be named ({av.asset.name})" if av.asset.name and av.asset.name != "PTBNL"
                         else "a player to be named")
        else:
            parts.append(av.asset.name)
    return explain.join_and(parts)


def one_in(p: float) -> str:
    """0.23 -> 'about 1 in 4'."""
    if p is None or p <= 0:
        return "none"
    if p < 0.01:
        return "fewer than 1 in 100"
    if p >= 0.67:
        return f"about {round(p * 10)} in 10"
    return f"about 1 in {max(2, round(1 / p))}"


def odds_line(av) -> str | None:
    """How a minor leaguer was rated on the day: what became of players rated like him."""
    r = av.rating
    if r is None or not r.comps or not r.comps.get("like_him"):
        return None
    lk = r.comps["like_him"]
    reached, regular = lk.get("reached"), lk.get("regular")
    if reached is None or regular is None:
        return None
    who = "traded minor leaguers" if r.comps.get("reading") == "traded" else "minor leaguers"
    return (f"Of {who} rated like him that day, {one_in(reached)} reached the majors and "
            f"{one_in(regular)} became a regular.")


def short_card(av, consts: dict) -> str:
    """A one-line version of his card: 'SP, 34: 7.5 WAR last season' / 'LHP, 26, High-A (Fringe)'."""
    if av.kind == "mlb":
        st = av.state
        lw = explain.printed_war(st.past[0]) if st.past else None
        w = f"{explain.w1(lw)} WAR last season" if lw is not None else "no big-league games last season"
        return f"{st.pos}, {int(st.age)}: {w}"
    if av.kind == "minor" and av.prospect is not None:
        c = cards.prospect_card(av, consts)
        head = c["head"].split(":")[0].rstrip(".")
        return f"{head} ({c['scout']})"
    return "player to be named"


def _span(n: int, in_season: bool) -> str:
    if in_season:
        return "the rest of that season" if n == 1 else f"the rest of that season and the next {n - 1}"
    return "the next season" if n == 1 else f"the next {n} seasons"


def _after(av, res: dict, date: pd.Timestamp, to_name: str, consts: dict) -> dict:
    """One player's reveal: who he was, a one-line card, what he went on to do."""
    a = av.asset
    out = {"name": a.name, "type": av.kind, "card": short_card(av, consts)}
    if av.kind == "mlb":
        n = res["seasons"]
        career = outcomes.career_after(a.pid, date, a.from_team, a.to_team)
        out.update({"proj": round(res["projected"], 1), "actual": round(res["war_window"], 1), "n": n,
                    "career": round(career, 1)})
        out["text"] = (f"Projected {res['projected']:.1f} WAR over {_span(n, av.state.in_season)}; he produced "
                       f"{res['war_window']:.1f} ({res['war_new_club']:.1f} of it for the {to_name}). "
                       f"Career from then on: {career:.1f} WAR.")
        return out
    out.update({"proj": None, "actual": round(res["war_window"], 1), "n": res["seasons"]})
    lead = ""
    if av.kind == "ptbnl" and a.named_on:
        try:
            nd = pd.Timestamp(year=int(a.named_on[:4]), month=int(a.named_on[4:6]), day=max(int(a.named_on[6:8]), 1))
            lead = f"Named on {date_text(nd)}. "
        except Exception:
            lead = ""
    pid = realized.career_pid(a) if av.kind == "minor" else a.pid
    if pid is None and res["seasons"] == 0:
        fate = "He never reached the majors."
    elif res["seasons"] == 0:
        fate = "He did not play in the majors in the next eight seasons."
    else:
        n = res["seasons"]
        fate = (f"He reached the majors: {res['war_window']:.1f} WAR over his first {n} big-league "
                f"season{'s' if n != 1 else ''}.")
    out["text"] = f"{lead}{fate}"
    odds = odds_line(av) if av.kind == "minor" else None
    if odds:
        out["odds"] = odds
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


def stance(g) -> str:
    """The club's stance, said only after the answer (reading the standings is part of the test)."""
    p = g.club.odds_now
    if p >= 0.5:
        return f"A buyer: playoff odds about {round(p * 100)}%."
    if p <= 0.1:
        return f"A seller: playoff odds {'under 3%' if p < 0.03 else f'about {round(p * 100)}%'}."
    return f"On the fence: playoff odds about {round(p * 100)}%."


def answer(d, consts: dict) -> dict:
    """Everything the game shows after the player has answered question `d`."""
    g, res = d.grade, d.result
    me = explain.team_name(g.team, g.date.year)
    rs = explain.reasons(g, consts)
    out = {"id": d.id, "kind": d.kind, "verdict": int(g.verdict), "key": list(g.key),
           "net": round(float(g.net), 2), "date": g.date.strftime("%Y-%m-%d"), "date_text": date_text(g.date),
           "me": me, "result": int(res["sign"]), "result_net": round(float(res["net"]), 1),
           "result_text": _result_text(me, res), "club_after": _club_after(g, me), "stance": stance(g),
           "memo": explain.memo(g, consts),
           "reasons": [{"f": r["f"], "tpl": r["tpl"], "dir": r["dir"]} for r in rs]}
    if d.kind == "trade":
        other = explain.team_name(g.extra["other"], g.date.year)
        out["them"] = other
        out["headline"] = f"The {me} got {_names(g.gets)} from the {other} for {_names(g.gives)}."
        out["get"] = [_after(v, r, g.date, me, consts) for v, r in zip(g.gets, res["gets"])]
        out["give"] = [_after(v, r, g.date, other, consts) for v, r in zip(g.gives, res["gives"])]
    elif d.kind == "fa":
        av, r = g.gets[0], res["gets"][0]
        yrs = int(g.extra["years"])
        then = market.money_text(g.extra["aav"])
        now = market.money_text(market.todays_money(g.extra["paid_wins"], consts))
        out["headline"] = (f"{av.asset.name} signed with the {me}: {yrs} year{'s' if yrs != 1 else ''} at about "
                           f"{then} a year ({now} today).")
        career = outcomes.career_after(av.asset.pid, g.date, None, g.team)
        out["player"] = {"name": av.asset.name, "type": "mlb", "card": short_card(av, consts),
                         "proj": round(r["projected"], 1), "actual": round(r["war_window"], 1), "n": yrs,
                         "career": round(career, 1), "paid_for": round(float(sum(av.cost)), 1),
                         "text": (f"Projected {r['projected']:.1f} WAR over the deal and paid for {sum(av.cost):.1f}; "
                                  f"he produced {r['war_window']:.1f}. Career from then on: {career:.1f} WAR.")}
    else:
        av, r = g.gets[0], res["gets"][0]
        pick = d.source
        frm = explain.team_name(pick["from_team"], g.date.year)
        via = ""
        if pick.get("passed_on"):
            via = f" (the {explain.team_name(pick['drafted_by'], g.date.year)} had taken him and passed him on)"
        out["them"] = frm
        out["headline"] = f"The {me} took {av.asset.name} from the {frm} in the Rule 5 draft{via}."
        if pick.get("returned"):
            back = pick.get("returned_on")
            when = f" on {date_text(back)}" if back is not None and not pd.isna(back) else ""
            fate = f"He did not stick: he was offered back{when}."
        else:
            fate = "He stuck with the club."
        p = {"name": av.asset.name, "type": av.kind, "card": short_card(av, consts), "proj": None,
             "actual": round(r["war_window"], 1), "n": 6, "kept": bool(r.get("kept")),
             "text": f"{fate} Over the next six seasons he produced {r['war_window']:.1f} WAR in the majors."}
        odds = odds_line(av) if av.kind == "minor" else None
        if odds:
            p["odds"] = odds
        out["player"] = p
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
