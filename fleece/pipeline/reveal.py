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

import functools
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


one_in = explain.one_in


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
    return f"Rated like him: {one_in(reached)} reached the majors, {one_in(regular).replace('about ', '')} became a regular."


def short_card(av, consts: dict) -> str:
    """A one-line version of his card: 'SP, 34: 7.5 WAR last season' / 'LHP, 26, High-A (Fringe)'."""
    if av.kind == "mlb":
        st = av.state
        lw = explain.printed_war(st.past[0]) if st.past else None
        w = f"{explain.w1(lw)} WAR last year" if lw is not None else "no big-league games last year"
        return f"{st.pos}, {int(st.age)}: {w}"
    if av.kind == "minor" and av.prospect is not None:
        c = cards.prospect_card(av, consts)
        lvl = c["head"].split(":")[0].rstrip(".")
        bits = [c["pos"]] + ([str(c["age"])] if c.get("age") is not None else []) + ([lvl] if not lvl.startswith(("Age ", "Minor")) else [])
        return f"{', '.join(bits)} ({c['scout']})"
    return "player to be named"


def _span(n: int, in_season: bool) -> str:
    if in_season:
        return "Rest of that season" if n == 1 else f"That season and {n - 1} more"
    return "Next season" if n == 1 else f"Next {n} seasons"


def _after(av, res: dict, date: pd.Timestamp, to_name: str, consts: dict) -> dict:
    """One player's reveal: who he was, a one-line card, what he went on to do."""
    a = av.asset
    out = {"name": a.name, "type": av.kind, "card": short_card(av, consts)}
    if av.kind == "mlb":
        n = res["seasons"]
        career = outcomes.career_after(a.pid, date, a.from_team, a.to_team)
        out.update({"proj": round(res["projected"], 1), "actual": round(res["war_window"], 1), "n": n,
                    "career": round(career, 1)})
        out["text"] = (f"{_span(n, av.state.in_season)}: projected {explain.w1(res['projected'])} WAR, "
                       f"produced {explain.w1(res['war_window'])}.")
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
        fate = "Never reached the majors."
    elif res["seasons"] == 0:
        fate = "No big-league games in the next eight seasons."
    else:
        n = res["seasons"]
        fate = (f"Reached the majors: {explain.w1(res['war_window'])} WAR in his first season." if n == 1 else
                f"Reached the majors: {explain.w1(res['war_window'])} WAR in his first {n} seasons.")
    out["text"] = f"{lead}{fate}"
    odds = odds_line(av) if av.kind == "minor" else None
    if odds:
        out["odds"] = odds
    return out


def _result_text(club_name: str, res: dict) -> str:
    net = res["net"]
    if res["sign"] > 0:
        return f"By what they went on to do: {abs(net):.1f} wins ahead."
    if res["sign"] < 0:
        return f"By what they went on to do: {abs(net):.1f} wins behind."
    return "By what they went on to do: close to a wash."


# ---------------------------------------------------------------- the ledger (pass 3, section 3b)
LEDGER_CAPTION = "What each man adds or costs you, in wins after pay"
LEDGER_HEADS = {"in": "You get", "out": "You give up"}   # trades: a heading over each side's rows
FOOT_LABEL = {"fit": "Roster fit", "race": "Your place in the race"}


def signed(x: float) -> str:
    """How the ledger prints a worth: '+0.5', '-1.3', '0.0'."""
    v = round(float(x), 1)
    if v == 0:
        return "0.0"
    return f"{v:+.1f}"


def ledger_span(n: int, in_season: bool, years: int | None = None) -> str:
    """The table's short span (pass 4: each row on its two lines at 390 px): '3-year deal', 'This season',
    'Next season', '7 seasons' (in season the first of them is what is left of it)."""
    if years:
        return f"{years}-year deal"
    if n == 1:
        return "This season" if in_season else "Next season"
    return f"{n} seasons"


def _fate_short(av, res: dict, after_reach: bool = True) -> str:
    """What a minor leaguer or a player to be named went on to do, for the table's detail line (after 'About 1 in
    2 reach the majors;' when `after_reach`)."""
    a = av.asset
    pid = realized.career_pid(a) if av.kind == "minor" else a.pid
    if res["seasons"] == 0:
        if pid is None:
            return "he never did" if after_reach else "never in the majors"
        return "not in his next 8 seasons" if after_reach else "no big-league games"
    return f"then {explain.w1(res['war_window'])} WAR"


def _fate(av, res: dict) -> str:
    """What a minor leaguer or a player to be named went on to do (outcome side), short."""
    a = av.asset
    pid = realized.career_pid(a) if av.kind == "minor" else a.pid
    if pid is None and res["seasons"] == 0:
        return "Never reached the majors."
    if res["seasons"] == 0:
        return "No big-league games in the next eight seasons."
    n = res["seasons"]
    return f"Then {explain.w1(res['war_window'])} WAR in his first {'season' if n == 1 else f'{n} seasons'}."


def _minor_label(av, consts: dict) -> str:
    """'LHP, 26, High-A': his card's position, age and level."""
    c = cards.prospect_card(av, consts)
    lvl = c["head"].split(":")[0].rstrip(".")
    bits = [c["pos"]] + ([str(c["age"])] if c.get("age") is not None else []) + ([lvl] if not lvl.startswith(("Age ", "Minor")) else [])
    return ", ".join(bits)


def pay_words(av, pay: float) -> str:
    """'pay 1.2 wins'; under the reserve clause, where the grade charges no pay, say so rather than print 'pay 0.0
    wins' as if he played for nothing (15 December check)."""
    if explain.is_reserve(av) and explain.w1(pay) == explain.w1(0.0):
        return RESERVE_PAY
    return f"pay {explain.w1(pay)} wins"


RESERVE_PAY = "pay not counted (no free agency yet)"
NAME_LINE_CHARS = 34          # name and label on the table's name line (measured at 390 px in every look; longer drops the level; pass 4 fix: 35 broke in the plain look)
RESERVE_ROW = "pay not counted"            # the table's row; the reason goes once under the table (RESERVE_NOTE)
RESERVE_NOTE = "Pay is not counted for a man with no free agency yet."
# pass 4 check: "7 seasons: 10.8 WAR, pay 3.5 wins" beside -5.8 reads as a sum gone wrong; each later season
# counts 8% less (grade.DISCOUNT), said once under the table when a row's worth is 0.5 or more off WAR less pay
LATER_NOTE = "Each later season counts 8% less, so a long stay is worth less than its WAR less pay."
LATER_GAP = 0.5


def later_gap(r: dict) -> bool:
    """A big leaguer's ledger row (explain.ledger) whose printed worth is LATER_GAP or more off his printed WAR less
    pay (signed for his side), because later seasons count less."""
    if r.get("kind") != "mlb" or r.get("seasons", 1) < 2:
        return False
    sign = 1 if r["side"] == "in" else -1
    plain = sign * (round(r["war"], 1) - round(r["pay"], 1))
    return abs(plain - r["worth"]) >= LATER_GAP - 1e-9


def _ledger_row(av, row: dict, res: dict, consts: dict, years: int | None = None) -> dict:
    """One man's two lines: his name, what he is ('CF, 29'), his worth; then where the worth comes from and
    what he went on to do."""
    a = av.asset
    out = {"side": row["side"], "w": row["worth"], "worth": signed(row["worth"])}
    if av.kind == "mlb":
        out["name"] = a.name
        out["label"] = f"{av.state.pos}, {int(av.state.age)}"
        span = ledger_span(row["seasons"], row["in_season"], years)
        pay = pay_words(av, row["pay"])
        if pay == RESERVE_PAY:
            pay = RESERVE_ROW
            out["reserve"] = True
        out["detail"] = f"{span}: {explain.w1(row['war'])} WAR, {pay}; made {explain.w1(res['war_window'])}."
    elif av.kind == "minor" and row.get("reach"):
        # pass 4: each row on its two lines at 390 px. The scout's band was on his card before the answer; the table
        # keeps the chance of arriving it stands for (the band is kept in the data for the validator, not shown)
        out["name"] = a.name
        lab = _minor_label(av, consts)
        if len(a.name) + len(lab) > NAME_LINE_CHARS:      # the name line must stay one line at 390 px
            lab = ", ".join(lab.split(", ")[:2])
        out["label"] = lab
        out["band"] = row["band"]
        out["detail"] = f"{row['reach'][0].upper()}{row['reach'][1:]} reach the majors; {_fate_short(av, res)}."
    else:
        out["name"] = (a.name if a.name and a.name != "PTBNL" else "Player to be named")
        out["label"] = "player to be named" if av.kind == "ptbnl" else "minor leaguer"
        out["detail"] = f"Counted as the usual one; {_fate_short(av, res, False)}."
    return out


def ledger(g, res: dict, consts: dict) -> dict | None:
    """The reveal's ledger: explain.ledger's numbers (from the Grade alone) with names and what each man then
    did. The printed worths, the roster fit and the race line add up to the printed net."""
    L = explain.ledger(g, consts)
    if L is None:
        return None
    avs = {"in": g.gets, "out": g.gives}
    rs = {"in": res["gets"], "out": res.get("gives", [])}
    years = int(g.extra["years"]) if g.kind == "fa" else None
    rows = [_ledger_row(avs[r["side"]][r["i"]], r, rs[r["side"]][r["i"]], consts, years) for r in L["rows"]]
    foot = []
    if L["fit"] is not None:
        foot.append({"k": "fit", "label": FOOT_LABEL["fit"], "w": L["fit"], "worth": signed(L["fit"])})
    foot.append({"k": "race", "label": FOOT_LABEL["race"], "w": L["race"], "worth": signed(L["race"])})
    foot.append({"k": "net", "label": f"Net: {L['verdict']}", "w": L["net"], "worth": signed(L["net"])})
    out = {"caption": LEDGER_CAPTION, "rows": rows, "foot": foot}
    notes = []
    if any(r.get("reserve") for r in rows):
        notes.append(RESERVE_NOTE)
    if any(later_gap(r) and not row.get("reserve") for r, row in zip(L["rows"], rows)):
        notes.append(LATER_NOTE)
    if notes:
        out["note"] = " ".join(notes)
    if g.kind == "trade":
        out["heads"] = dict(LEDGER_HEADS)
    return out


def finish_line(team: str, season: int) -> str | None:
    """How the club's season ended. An OUTCOME, so it lives on this side of the wall."""
    from . import standings
    r = standings.table().last_season(team, season)
    if r is None:
        return None
    if not _had_postseason(season):      # 1994: the season ended early and no club reached a postseason
        return f"finished {r['w']}-{r['l']}; the season ended early and no postseason was played"
    extra = (" and won the World Series" if r["title"] else " and won the pennant" if r["pennant"]
             else " and made the postseason" if r["playoffs"] else " and missed the postseason")
    return f"finished {r['w']}-{r['l']}{extra}"


@functools.lru_cache(maxsize=None)
def _had_postseason(season: int) -> bool:
    """Whether any club reached a postseason in that season (read from the standings file, not from memory)."""
    from . import standings
    t = standings.table()._teams
    rows = t[t.year == season]
    if rows.empty:
        return True
    return bool(any(bool(a or b or c) for a, b, c in zip(rows.div_win, rows.wc_win, rows.lg_win)))


def _club_after(g, team_name: str) -> str | None:
    fin = finish_line(g.team, g.club.season)
    if not fin:
        return None
    when = "that season" if g.club.in_season else "the next season"
    if "; " in fin:                     # "finished 70-43; the season ended early ...": the season named first
        a, b = fin.split("; ", 1)
        return f"Your club {a} {when}; {b}."
    return f"Your club {fin} {when}."


def stance(g) -> str:
    """The club's stance, said only after the answer (reading the standings is part of the test)."""
    p = g.club.odds_now
    band = explain.odds_band(p)          # the same words as the memo's race sentence
    odds = "under 3%" if p < 0.03 else f"about {round(p * 100)}%"
    return f"{band[0].upper()}{band[1:]}: playoff odds {odds}."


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
           "reasons": [{"f": r["f"], "tpl": r["tpl"], "dir": r["dir"]} for r in rs],
           "short": short_headline(d, g)}
    if d.kind == "trade":
        other = explain.team_name(g.extra["other"], g.date.year)
        out["them"] = other
        out["headline"] = f"The {me} got {_names(g.gets)} from the {other} for {_names(g.gives)}."
        out["get"] = [_after(v, r, g.date, me, consts) for v, r in zip(g.gets, res["gets"])]
        out["give"] = [_after(v, r, g.date, other, consts) for v, r in zip(g.gives, res["gives"])]
        out["ledger"] = ledger(g, res, consts)
        return fit_memo(out, rs)
    elif d.kind == "fa":
        av, r = g.gets[0], res["gets"][0]
        yrs = int(g.extra["years"])
        then = market.money_text(g.extra["aav"])
        now = market.money_text(market.todays_money(g.extra["paid_wins"], consts))
        out["headline"] = (f"{av.asset.name} signed with the {me}: {yrs} years at about {then} a year ({now} today)."
                           if yrs != 1 else f"{av.asset.name} signed with the {me}: 1 year at about {then} ({now} today).")
        career = outcomes.career_after(av.asset.pid, g.date, None, g.team)
        out["player"] = {"name": av.asset.name, "type": "mlb", "card": short_card(av, consts),
                         "proj": round(r["projected"], 1), "actual": round(r["war_window"], 1), "n": yrs,
                         "career": round(career, 1), "paid_for": round(float(sum(av.cost)), 1),
                         "text": f"Over the deal: projected {explain.w1(r['projected'])} WAR, produced {explain.w1(r['war_window'])}."}
        out["ledger"] = ledger(g, res, consts)
    else:
        av, r = g.gets[0], res["gets"][0]
        pick = d.source
        frm = explain.team_name(pick["from_team"], g.date.year)
        via = ""
        if pick.get("passed_on"):
            via = f" (taken first by the {explain.team_name(pick['drafted_by'], g.date.year)})"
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
             "text": f"{fate} Next six seasons: {explain.w1(r['war_window'])} WAR."}
        odds = odds_line(av) if av.kind == "minor" else None
        if odds:
            p["odds"] = odds
        out["player"] = p
    return fit_memo(out, rs)


def fit_memo(out: dict, rs: list) -> dict:
    """P1: the memo behind the tap holds at most 160 words (counted as the page shows it, by
    validate.memo_words). When it runs over, the least needed parts go first, in this order: the club strip
    after the move, the fairness line, the odds line of every prospect but the first, a second bullet on a
    side when it is not the key, the club's stance, each man's one-line card. Nothing is reworded; a part is
    shown whole or not at all. Last of all, on the biggest trades, the club's finish and then all bullets but
    one (the key's side first), and the arithmetic line."""
    from .words import MEMO_MAX, memo_words
    q = {"reasons": [{"f": r["f"], "text": r["text"]} for r in rs]}
    m = out["memo"]
    # with a ledger the men's one-line cards are not drawn in the memo (the ledger carries them)
    men = [] if out.get("ledger") else out.get("get", []) + out.get("give", []) + ([out["player"]] if out.get("player") else [])

    def drop_after():
        return m.pop("club_after", None) is not None

    def drop_fair():
        m.get("tpl", {}).pop("fair", None)
        return m.pop("fair", None) is not None

    def drop_odds():
        with_odds = [x for x in men if x.get("odds")]
        if len(with_odds) <= 1:
            return False
        with_odds[-1].pop("odds")
        return True

    def drop_bullet():
        for side in ("against", "for"):
            lst = m.get(side, [])
            if len(lst) > 1 and lst[-1]["f"] not in out["key"]:
                lst.pop()
                return True
        return False

    def drop_stance():
        return out.pop("stance", None) is not None

    def drop_card():
        for x in reversed(men):
            if x.get("card"):
                x["card"] = ""
                return True
        return False

    budget = MEMO_MAX - 4          # a little room for the page's own counting
    def drop_all_odds():
        for x in reversed(men):
            if x.pop("odds", None):
                return True
        return False

    def drop_bullet_any():
        for side in ("against", "for"):
            lst = m.get(side, [])
            keep = [b for b in lst if b["f"] in out["key"]] or lst[:1]
            if len(lst) > len(keep):
                m[side] = keep
                return True
        return False

    def drop_last_bullet():
        # the summary above already says the key: with a ledger, the last bullet can go too
        if not out.get("ledger"):
            return False
        for sd in ("against", "for"):
            if m.get(sd):
                m[sd] = []
                return True
        return False

    def drop_math():
        return m.pop("math", None) is not None

    def drop_finish():
        return out.pop("club_after", None) is not None

    def drop_side():
        sides = [sd for sd in ("against", "for") if m.get(sd)]
        if len(sides) < 2 and sum(len(m.get(sd, [])) for sd in sides) <= 1:
            return False
        for sd in sides:
            if len(m[sd]) > 1:
                m[sd] = m[sd][:1]
                return True
        # one bullet each side: keep the side that holds the key
        lose = "for" if m["against"][0]["f"] in out["key"] else "against"
        m[lose] = []
        return True

    steps = (drop_after, drop_fair, drop_odds, drop_bullet, drop_bullet, drop_stance, drop_card,
                 drop_all_odds, drop_bullet_any, drop_bullet_any, drop_finish, drop_side, drop_side, drop_side,
                 drop_last_bullet, drop_math)
    for step in steps:
        while memo_words(out, q) > budget and step():
            DROPS[step.__name__] += 1
            if step in (drop_after, drop_fair, drop_stance, drop_finish, drop_side, drop_math):
                break
    return out


from collections import Counter
DROPS: Counter = Counter()      # what fit_memo dropped to keep memos under budget (reported by days.py)


TWO_WORD = ("Red Sox", "White Sox", "Blue Jays", "Devil Rays")
PLACE_TAILS = (" of Anaheim",)      # 'Los Angeles Angels of Anaheim' (2005 on) ends in a place, not in its nickname


def nickname(club: str) -> str:
    """'New York Yankees' -> 'Yankees'; 'Boston Red Sox' -> 'Red Sox'; 'Los Angeles Angels of Anaheim' -> 'Angels'.
    (The end screen once read 'Weaver to the Anaheim'; tests/test_words.py now walks every club name since 1969.)"""
    for tail in PLACE_TAILS:
        if club.endswith(tail):
            club = club[:-len(tail)]
    for t in TWO_WORD:
        if club.endswith(t):
            return t
    return club.split()[-1] if club else club


def surname(av) -> str:
    """The memo's one surname rule (explain.surname): the official last-name column ('John Vander Wal' -> 'Vander
    Wal'), else the printed name's last word."""
    return explain.surname(av)


def headline_man(g):
    """The man the recap row names: of the men coming to the club in the chair, the one with the biggest line in the
    table (pass 5: the old rule took the most projected WAR, so 'Vander Wal to the Giants' beside a bigger line for
    Schmidt); never a player to be named."""
    named = [av for av in g.gets if av.kind != "ptbnl" and av.asset.name and av.asset.name != "PTBNL"]
    if not named:
        return None
    return max(named, key=lambda av: (round(abs(explain.worth_typical(av)), 1), av.kind == "mlb"))


def short_headline(d, g) -> str:
    """The end screen's recap row: 'Pavano to the Yankees'."""
    me = nickname(explain.team_name(g.team, g.date.year))
    main = headline_man(g)
    if main is None:
        return f"A deal by the {me}"
    return f"{surname(main)} to the {me}"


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
