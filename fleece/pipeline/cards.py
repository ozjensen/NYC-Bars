"""The public half of a question: my club's situation and the anonymous scouting cards.

Everything here is shown BEFORE the player answers, so it must contain no name, no
club and no year, and nothing that was not known on the decision day. This module
therefore never imports outcomes.py or realized.py (tests/test_no_leak.py checks),
and reads only the Grade, which itself only knows the decision day.

Card rules (owner's decisions):
  * Big leaguers: position, age, the last three seasons and this season to date
    (playing time, OPS+ or ERA+, WAR), career WAR, honours, control or contract.
  * Minor leaguers: ONE generic card, the same for every minor leaguer, because the
    source has nothing but a name for players who never arrived. No pedigree, no
    position, no age: if some cards had them and others did not, the gap itself
    would give away who made it.
  * A season the league cut short (under 150 games) is shown prorated to 162 games
    and starred, which is exactly how the projection reads it.
"""
from __future__ import annotations

import math

from . import control, explain, market, seasons

SHORT_SEASON_GAMES = 150
ROLE = {"H": "Hitter", "SP": "Starter", "RP": "Reliever"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
RULE5_RULE = ("Rule 5 draft: you can claim him for a small fee, but he must stay on your big-league roster "
              "all season or be offered back to his old club.")
MINOR_NOTE = "No big-league record. Every minor leaguer in this game is the same unknown: treat him as an average prospect."
PTBNL_NOTE = "A player to be named later: you do not know who yet."


def _r1(x) -> float | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), 1)


def _int(x) -> int | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return int(round(float(x)))


def innings(ipouts: float) -> str:
    """Outs as innings the way a box score writes them: 187.1 is 187 and a third."""
    o = int(round(ipouts))
    return f"{o // 3}.{o % 3}"


def _line(label: str, l, kind: str) -> dict:
    """One row of the stat table."""
    if l is None or not l.played:
        row = {"label": label, "played": False}
        if l is not None and l.partial:
            row["partial"] = True          # "no big-league games yet this season", not "was not in the majors"
        return row
    sc = 1.0
    short = False
    if not l.partial:
        b = seasons.season_bounds().get(l.year)
        if b and b[2] < SHORT_SEASON_GAMES:
            sc, short = 162.0 / b[2], True
    row = {"label": label, "played": True, "war": _r1(l.war * sc)}
    if kind == "H":
        row["pt"] = str(_int(l.pa * sc))
        row["rate"] = _int(l.ops_plus)
    else:
        row["pt"] = innings(l.ipouts * sc)
        row["rate"] = _int(l.era_plus)
    if short:
        row["prorated"] = True
    if l.partial:
        row["partial"] = True
    return row


def _honours(st) -> list:
    out = []
    if st.allstar:
        out.append(f"All-Star x{st.allstar}" if st.allstar > 1 else "All-Star")
    counts: dict = {}
    for _year, award in st.honours:
        counts[award] = counts.get(award, 0) + 1
    for award in ("MVP", "Cy Young", "Rookie of the Year", "Gold Glove", "Silver Slugger"):
        n = counts.get(award, 0)
        if n:
            out.append(f"{award} x{n}" if n > 1 else award)
    return out


def _stat_block(st) -> dict:
    """Position, age and the stat table for a man with big-league time."""
    labels = ["Last season", "2 seasons ago", "3 seasons ago"]
    lines = []
    if st.in_season and st.current is not None:
        lines.append(_line("This season so far", st.current, st.kind))
    lines += [_line(lab, l, st.kind) for lab, l in zip(labels, st.past)]
    return {"type": "mlb", "pos": st.pos, "role": ROLE[st.kind], "age": int(st.age),
            "pt_label": "PA" if st.kind == "H" else "IP", "rate_label": "OPS+" if st.kind == "H" else "ERA+",
            "lines": lines, "career_war": _r1(st.career_war), "seasons": int(st.mlb_seasons),
            "honours": _honours(st)}


def _today(wins: float, consts: dict) -> str:
    """'about $14 million a year in today's money': the same pay at the latest winter's going rate."""
    return f"about {market.money_text(market.todays_money(wins, consts))} a year in today's money"


def _salary_note(av, consts: dict) -> str | None:
    """One line on what he costs. Always in the same two units: wins at the going rate, and today's money."""
    c = av.ctrl
    if c is None:
        return None
    st = av.state
    if c.basis == "reserve":
        return "Pay: no free agency yet, so there is no open-market salary to weigh against him"
    if c.basis in ("pre_arb", "arb"):
        share = round(100 * control.cost_share(c.service, st.season, consts))
        stage = "arbitration years" if c.basis == "arb" else "not yet eligible for arbitration"
        return (f"Pay: about {share}% of his open-market value this season ({stage}); "
                "the share rises each year until free agency")
    if c.salary is not None and c.salary > 0:
        wins = market.salary_to_wins(c.salary, st.season, consts)
        return f"Pay: like a {wins:.1f}-win player on the open market ({_today(wins, consts)})"
    return "Pay: salary not on record, so the grade assumes he is paid what he is worth"


def player_card(av, consts: dict) -> dict:
    """Card for one asset in a trade."""
    if av.kind == "minor":
        return {"type": "minor", "title": "Minor leaguer", "note": MINOR_NOTE}
    if av.kind == "ptbnl":
        return {"type": "ptbnl", "title": "Player to be named", "note": PTBNL_NOTE}
    st = av.state
    card = _stat_block(st)
    card["control"] = control.label(av.ctrl, st.in_season)
    card["money"] = _salary_note(av, consts)
    return card


# ------------------------------------------------------------------ my club
def club_block(g) -> dict:
    """My club's situation. `line` is the full sentence; `record`, `when` and `detail` are the same
    facts in pieces so the page can set the record in big type."""
    c = g.club
    line = explain.situation(c)
    out = {"line": line, "payroll": explain.payroll_line(c), "in_season": bool(c.in_season),
           "month": MONTHS[g.date.month - 1]}
    if c.in_season and c.sit is not None:
        s = c.sit
        record = f"{s.w}-{s.l}"
        detail = line[len(record) + 2:] if line.startswith(record + ", ") else line
        out.update({"when": "This season", "record": record, "detail": detail[:1].upper() + detail[1:],
                    "w": int(s.w), "l": int(s.l), "place": int(s.div_place), "of": int(s.div_size),
                    "left": int(s.games_left)})
    elif c.last is not None:
        record = f"{c.last['w']}-{c.last['l']}"
        lead = f"Last season: {record}, "
        detail = line[len(lead):] if line.startswith(lead) else line
        out.update({"when": "Last season", "record": record, "detail": "Finished " + detail,
                    "w": int(c.last["w"]), "l": int(c.last["l"]), "place": int(c.last["rank"]),
                    "of": int(c.last["div_size"])})
    return out


# ------------------------------------------------------------------ the three question types
def _pedigree_text(ped: dict | None) -> str:
    if not ped:
        return "Pedigree not on record"
    if ped.get("how") == "draft":
        rnd = ped.get("round")
        if rnd == 1:
            return "A first-round draft pick"
        if rnd:
            return f"Drafted in round {rnd}"
        return "Drafted (round not on record)"
    return "Signed as an amateur free agent"


def trade_question(d, consts: dict) -> dict:
    g = d.grade
    return {"kind": "trade", "club": club_block(g),
            "ask": "A trade is on the table. Do you make it?",
            "get": [player_card(v, consts) for v in g.gets],
            "give": [player_card(v, consts) for v in g.gives],
            "chips": list(g.chips)}


def fa_question(d, consts: dict) -> dict:
    g = d.grade
    av = g.gets[0]
    card = _stat_block(av.state)
    years = int(g.extra["years"])
    paid = float(g.extra["paid_wins"])
    share = float(d.source["salary_share"])
    contract = {"years": years, "paid_wins": round(paid, 1), "payroll_share": round(share * 100),
                "today": market.money_text(market.todays_money(paid, consts)),
                "text": (f"{years} year{'s' if years != 1 else ''}, paid like a {paid:.1f}-win player"
                         f"{' each year' if years != 1 else ''} at this winter's going rate: "
                         f"{_today(paid, consts)}. "
                         f"That is {round(share * 100)}% of your payroll last season.")}
    return {"kind": "fa", "club": club_block(g),
            "ask": "A free agent will sign for this. Do you sign him?",
            "player": card, "contract": contract, "chips": list(g.chips)}


def rule5_question(d, consts: dict) -> dict:
    g = d.grade
    st = g.gets[0].state
    feats = market.rule5_features(d.source, st)
    if feats["mlb_time"]:
        card = _stat_block(st)
    else:
        card = {"type": "prospect", "pos": st.pos, "role": "Pitcher" if st.kind != "H" else "Hitter",
                "age": int(st.age), "lines": [], "note": "No big-league time."}
    card["pedigree"] = _pedigree_text(d.source.get("pedigree"))
    return {"kind": "rule5", "club": club_block(g),
            "ask": "He was left unprotected. Do you draft him?",
            "rule": RULE5_RULE, "player": card, "chips": list(g.chips)}


def question(d, consts: dict) -> dict:
    """The public part of one question (no names, clubs or years)."""
    if d.kind == "trade":
        return trade_question(d, consts)
    if d.kind == "fa":
        return fa_question(d, consts)
    if d.kind == "rule5":
        return rule5_question(d, consts)
    raise ValueError(d.kind)
