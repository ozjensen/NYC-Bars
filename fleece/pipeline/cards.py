"""The public half of a question: my club's situation, the strip, the anonymous cards and the reasons.

Everything here is shown BEFORE the player answers, so it must contain no name, no club, no league or
ballpark, no year, and nothing that was not known on the decision day. This module therefore never imports
outcomes.py, realized.py or reveal.py (tests/test_no_leak.py checks), and reads only the Grade (and the
decision's own date and source facts), which itself only knows the decision day.

Card rules (owner's decisions and the 15 December playtest):
  * Big leaguer: position, age, WAR first for this season to date and the last three seasons, playing time,
    OPS+ or ERA+ (the words "a cup of coffee" under 30 PA or 10 innings), career WAR, honours, a short
    control tag and a pay TAG, never a pay sentence. The main player of each side also gets a FIT line
    from the club's depth chart (explain.fit_line).
  * Minor leaguer ("prospect" card): one headline line, a one-word scout's line (a band from his league-wide
    rating, defined in How it works), and his record behind a tap: pedigree in relative time, standing, and
    up to three completed seasons plus this season so far. Never a league, a club, a year or his name.
    The card is the same shape for every prospect of the stats era; a missing season reads "not on record"
    (or "not yet a pro" before his first professional season), never "did not play".
  * A season the league cut short (under 150 games) is shown at a 162-game pace and starred.
  * Anything true of every player in a deal (the reserve clause) is said once, in the club panel.
"""
from __future__ import annotations

import math

from . import explain, market, prospects, seasons

SHORT_SEASON_GAMES = explain.SHORT_SEASON_GAMES
ROLE = {"H": "Hitter", "SP": "Starter", "RP": "Reliever"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
RULE5_RULE = ("Rule 5 draft: a small fee, and he must stay on your big-league roster all season or be offered "
              "back. A pick costs almost nothing: how sure a yes is it?")
PTBNL_NOTE = "A player to be named later: you do not know who yet."
RESERVE_NOTE = "Reserve-clause era: no free agency yet."
RULE5_GIVE = "A roster spot and a small fee"
PEDIGREE_ERA_NOTE = "Minor-league stat lines are not on record this far back."
INDEX_NOTE_H = "vs lg: his OPS against his league's, 100 = average, higher is better."
INDEX_NOTE_P = "vs lg: runs allowed against his league's, 100 = average, higher is better."
HEADING = "What decides it?"
ASK = {"trade": "Do you make this trade?",
       "fa": "Do you sign him on these terms?",
       "rule5": "He was left unprotected. Do you draft him?"}


def _r1(x) -> float | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(float(x), 1) + 0.0


def _int(x) -> int | None:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return int(round(float(x)))


def innings(ipouts: float) -> str:
    """Outs as innings the way a box score writes them: 187.1 is 187 and a third."""
    o = int(round(ipouts))
    return f"{o // 3}.{o % 3}"


# ================================================================== big leaguers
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
    if explain.is_coffee(l, kind):
        row["rate"] = None
        row["coffee"] = True                # the card prints "a cup of coffee" instead of a rate on a tiny sample
    if short:
        row["prorated"] = True
    if l.partial:
        row["partial"] = True
    return row


def _honours(st) -> list:
    """Before the answer: the All-Star count and how many major awards, never which (an 'MVP · Cy Young' line
    names a star; blindness review, 15 December)."""
    out = []
    if st.allstar:
        out.append(f"All-Star x{st.allstar}" if st.allstar > 1 else "All-Star")
    n = sum(1 for _year, award in st.honours if award in ("MVP", "Cy Young", "Rookie of the Year"))
    if n:
        out.append(f"{n} major award{'s' if n != 1 else ''}")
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


def mlb_card(av, consts: dict, D=None, fit=None) -> dict:
    card = _stat_block(av.state)
    if explain.is_reserve(av):
        card["control"] = None if (D is not None and D.reserve) else "Reserve clause: no free agency"
    else:
        card["control"] = explain.control_tag(av)
    card["pay"] = explain.pay_tag(av, consts)
    card["fit"] = fit.text if fit else None
    return card


# ================================================================== minor leaguers
def _pick_words(dr) -> str:
    rnd = dr.round_num
    if rnd is None or (isinstance(rnd, float) and math.isnan(rnd)):
        return "Drafted"
    rnd = int(rnd)
    if rnd == 1:
        return f"First-round pick ({explain.ordinal(dr.pick)} overall)" if dr.pick else "First-round pick"
    word = explain.ordinal_word(rnd) if rnd <= 10 else explain.ordinal(rnd)
    return f"{word[:1].upper() + word[1:]}-round pick"


def _drafts_ago(dr, date) -> str:
    """Relative time, never a year: 'last June', 'two drafts ago'."""
    last = date.year if date.month >= 7 else date.year - 1     # the June draft most recently held
    k = last - int(dr.year)
    if k <= 0:
        return "last June" if date.year > int(dr.year) or date.month >= 7 else "in the latest draft"
    return f"{explain.number_word(k + 1)} drafts ago"


SCHOOL = {"high school": "out of high school", "four-year college": "out of college",
          "junior college": "out of junior college"}


def pedigree_text(ps) -> str:
    """'Second-round pick, three drafts ago, out of college' / 'Signed as an amateur free agent'."""
    if ps.draft is not None:
        dr = ps.draft
        school = SCHOOL.get(dr.school_kind or "", "")
        return f"{_pick_words(dr)}, {_drafts_ago(dr, ps.date)}" + (f", {school}" if school else "")
    if ps.draft_status == "not drafted":
        return "Signed as an amateur free agent (in no June draft list)"
    if ps.draft_status == "not in the June lists":
        return "Not in the June draft lists (signed when other draft phases were still held)"
    return "Draft record not on file"


def _pedigree_short(ps) -> str:
    if ps.draft is not None:
        return f"{_pick_words(ps.draft)}, {_drafts_ago(ps.draft, ps.date)}"
    if ps.draft_status == "not drafted":
        return "Signed as an amateur free agent"
    if ps.draft_status == "not in the June lists":
        return "Not in the June draft lists"
    return "Draft record not on file"


def _pos_text(ps) -> str:
    if ps.role == "pitcher":
        return {"R": "RHP", "L": "LHP"}.get(ps.throws or "", "Pitcher")
    if ps.position and ps.position != "P":
        return ps.position
    return "Hitter"


def _seasons_text(ps) -> str:
    n = ps.pro_seasons
    if n is None:
        return ""
    if ps.in_season:
        return f"In his {explain.ordinal_word(int(n))} professional season."
    if int(n) == 0:
        return "His first professional season is ahead of him."
    return f"{explain.number_word(int(n))[:1].upper() + explain.number_word(int(n))[1:]} professional season" \
           f"{'s' if int(n) != 1 else ''} behind him."


def _levels(sl) -> str:
    lv = sorted({p.level for p in sl.parts if p.level}, key=lambda x: explain.LEVEL_LADDER.get(x, 0))
    return "/".join(explain.LEVEL_SHORT.get(x, "?") for x in lv) or "?"


def _pline(label: str, sl, pitcher: bool) -> dict:
    t = sl.total
    if pitcher:
        idx, pt, so, bb = t.ra_index, innings(t.outs), t.pk_pct, t.pbb_pct
    else:
        idx, pt, so, bb = t.ops_index, str(int(t.pa)), t.k_pct, t.bb_pct
    return {"label": label, "lvl": _levels(sl), "age": sl.age, "pt": pt,
            "idx": None if idx is None else int(round(min(idx, prospects.INDEX_CAP))),
            "so": None if so is None else int(round(so * 100)), "bb": None if bb is None else int(round(bb * 100))}


def _perf(ps, pitcher: bool) -> str | None:
    """'hit 30% better than his league' from his latest line with real playing time."""
    cands = []
    if ps.current is not None and ps.todate_ok and ps.current.games > 0:
        cands.append((ps.current, True))
    cands += [(l, False) for l in ps.lines]
    for sl, now in cands:
        t = sl.total
        real = (t.outs >= prospects.REAL_OUTS) if pitcher else (t.pa >= prospects.REAL_PA)
        if not real:
            continue
        idx = t.ra_index if pitcher else t.ops_index
        if idx is None:
            continue
        when = " so far" if now else (" last season" if sl.seasons_ago == 1 else f" {explain.number_word(sl.seasons_ago)} seasons ago")
        if pitcher:
            if idx >= 105:
                s = f"allowed {round(100 - 10000 / idx)}% fewer runs than his league"
            elif idx <= 95:
                s = f"allowed {round(10000 / idx - 100)}% more runs than his league"
            else:
                s = "allowed about as many runs as his league"
        else:
            if idx >= 105:
                s = f"hit {round(idx - 100)}% better than his league"
            elif idx <= 95:
                s = f"hit {round(100 - idx)}% worse than his league"
            else:
                s = "hit about as well as his league"
        if now:
            s = s.replace("allowed", "allowing").replace("hit ", "hitting ", 1)
        return s + when
    return None


def prospect_card(av, consts: dict) -> dict:
    """The minor leaguer's card (P4): headline, scout's line, and the record behind a tap."""
    ps = av.prospect
    pitcher = ps.role == "pitcher"
    pos = _pos_text(ps)
    age = int(ps.age) if ps.age is not None else None
    stats_era = ps.era == "stats"
    lvl = explain.prospect_level(ps) if stats_era else None
    # position and age sit in the card's title line; the headline starts at his level (15 December review:
    # "RHP, 22" was printed twice)
    head = explain.LEVEL_WORD[lvl] if lvl else ("Minor leaguer" if age is None else f"Age {age}")
    perf = _perf(ps, pitcher) if stats_era else None
    head += f": {perf}." if perf else "."
    if not stats_era or not perf:          # with no line to read, the draft is the headline; else it waits behind the tap
        head += f" {_pedigree_short(ps)}."
    top = explain.prospect_top(ps)
    standing = []
    if stats_era:
        if ps.record_kind == "has not played yet":
            standing.append("Has not played a professional game yet.")
        elif top:
            standing.append(f"Highest level: {explain.LEVEL_WORD[top]}.")
    sn = _seasons_text(ps)
    if sn:
        standing.append(sn)
    card = {"type": "prospect", "role": "Pitcher" if pitcher else "Hitter", "pos": pos, "age": age,
            "bats": ps.bats or None, "throws": ps.throws or None, "head": head,
            "scout": explain.prospect_band(av, consts), "pedigree": pedigree_text(ps) + ".",
            "standing": " ".join(standing)}
    if not stats_era:
        card["note"] = PEDIGREE_ERA_NOTE
        card["lines"] = []
        return card
    rows = []
    if ps.current_due:
        if ps.current is not None and ps.todate_ok and ps.current.games > 0:
            rows.append(_pline("This season so far", ps.current, pitcher))
        else:
            rows.append({"label": "This season so far", "missing": "not on record"})
    by_ago = {l.seasons_ago: l for l in ps.lines}
    labels = {1: "Last season", 2: "2 seasons ago", 3: "3 seasons ago"}
    for k in (1, 2, 3):
        if k in by_ago:
            rows.append(_pline(labels[k], by_ago[k], pitcher))
        else:
            season = ps.season - k if ps.in_season else ps.season - k
            first = ps.first_pro_season
            before = first is not None and season < int(first)
            rows.append({"label": labels[k], "missing": "not yet a pro" if before else "not on record"})
    card.update({"lines": rows, "pt_label": "IP" if pitcher else "PA", "idx_label": "vs lg",
                 "idx_note": INDEX_NOTE_P if pitcher else INDEX_NOTE_H})
    return card


def player_card(av, consts: dict, D=None, fit=None) -> dict:
    """Card for one asset."""
    if av.kind == "minor":
        if av.prospect is None:
            return {"type": "ptbnl", "title": "Minor leaguer", "note": "Not identified."}
        return prospect_card(av, consts)
    if av.kind == "ptbnl":
        return {"type": "ptbnl", "title": "Player to be named", "note": PTBNL_NOTE}
    return mlb_card(av, consts, D, fit)


def summary_token(av, card: dict) -> str:
    """One item of the GET / GIVE row: 'SP 28, 4.0 WAR' (last year's) / 'SS 21, AA' / 'player to be named'."""
    if card["type"] == "mlb":
        lw = explain.printed_war(av.state.past[0]) if av.state.past else None
        war = f"{explain.w1(lw)} WAR" if lw is not None else "no games"   # last year's, as the row's label says
        return f"{card['pos']} {card['age']}, {war}"
    if card["type"] == "prospect":
        lvl = explain.prospect_level(av.prospect) if av.prospect.era == "stats" else None
        bits = [f"{card['pos']} {card['age']}" if card.get("age") is not None else card["pos"]]
        bits.append(explain.LEVEL_SHORT[lvl] if lvl else "minors")
        return ", ".join(bits)
    return "player to be named"


# ================================================================== my club
def club_block(g, D) -> dict:
    """My club's situation and the strip of strengths and weaknesses (bands only, never ranks)."""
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
        out.update({"when": "Last season", "record": record, "detail": detail[:1].upper() + detail[1:],
                    "w": int(c.last["w"]), "l": int(c.last["l"]), "place": int(c.last["rank"]),
                    "of": int(c.last["div_size"])})
    cells = explain.strip_cells(g)
    if cells:
        out["strip"] = {"cells": cells, "line": explain.strip_line(cells), "caption": explain.STRIP_CAPTION}
    if D.reserve:
        out["note"] = RESERVE_NOTE
    return out


# ================================================================== the three question types
def _side_cards(D, avs, way: str, consts: dict) -> list:
    main = D.main_in if way == "added" else D.main_out
    out = []
    for av in avs:
        fit = explain.fit_line(D.g, av, way) if (av is main and av.kind == "mlb") else None
        out.append(player_card(av, consts, D, fit))
    return out


def _public_reasons(g, consts: dict) -> list:
    return [{"f": r["f"], "text": r["text"]} for r in explain.reasons(g, consts)]


def trade_question(d, consts: dict) -> dict:
    g = d.grade
    D = explain.Deal(g, consts)
    get = _side_cards(D, g.gets, "added", consts)
    give = _side_cards(D, g.gives, "removed", consts)
    return {"kind": "trade", "club": club_block(g, D), "ask": ASK["trade"],
            "sum": {"get": [summary_token(a, c) for a, c in zip(g.gets, get)],
                    "give": [summary_token(a, c) for a, c in zip(g.gives, give)]},
            "get": get, "give": give, "heading": HEADING, "reasons": _public_reasons(g, consts)}


def fa_question(d, consts: dict) -> dict:
    g = d.grade
    D = explain.Deal(g, consts)
    av = g.gets[0]
    card = mlb_card(av, consts, D, explain.fit_line(g, av, "added"))
    card["control"] = None             # the contract block says it
    card["pay"] = None
    years = int(g.extra["years"])
    paid = float(g.extra["paid_wins"])
    share = float(d.source["salary_share"])
    age = int(av.state.age)
    contract = {"years": years, "paid_wins": round(paid, 1), "payroll_share": round(share * 100),
                "today": market.money_text(market.todays_money(paid, consts)),
                "ages": f"{age} to {explain.fa_end_age(g)}" if years > 1 else str(age),
                "text": (f"Paid like {explain.an(f'{paid:.1f}')}-win player{' a year' if years != 1 else ''} "
                         f"({explain.today_money(paid, consts)} today).")}
    return {"kind": "fa", "club": club_block(g, D), "ask": ASK["fa"],
            "sum": {"get": [summary_token(av, card)], "give": [f"{years}-year deal"]},
            "player": card, "contract": contract, "heading": HEADING, "reasons": _public_reasons(g, consts)}


def rule5_question(d, consts: dict) -> dict:
    g = d.grade
    D = explain.Deal(g, consts)
    av = g.gets[0]
    if av.kind == "mlb":
        card = mlb_card(av, consts, D, None)
        card["control"] = None
        card["pay"] = None
    else:
        card = prospect_card(av, consts)
    return {"kind": "rule5", "club": club_block(g, D), "ask": ASK["rule5"], "rule": RULE5_RULE,
            "player": card, "sum": {"get": [summary_token(av, card)], "give": [RULE5_GIVE]},
            "heading": HEADING, "reasons": _public_reasons(g, consts)}


def fold_cards(q: dict) -> dict:
    """P2: a question screen shows at most 120 words before the reasons. On a big trade the GET / GIVE row
    already names every man, so the last cards of the longer side fold behind one tap ("2 more players")
    until the open screen fits, keeping at least one card a side open. q["open"] = [cards open on GET, on GIVE]
    is written only when something folds (site/js/view.js reads it)."""
    from .words import PROSE_MAX, keep_counts, prose_words
    n_get, n_give = len(q["get"]), len(q["give"])
    kg, kv = keep_counts(n_get, n_give)
    room = PROSE_MAX - 2                     # the day may add a two-word label ("The closer")
    while prose_words({**q, "open": [kg, kv]}) > room and (kg > 1 or kv > 1):
        if kv > 1 and (kv >= kg or kg <= 1):
            kv -= 1
        else:
            kg -= 1
    if (kg, kv) != (n_get, n_give):
        q["open"] = [kg, kv]
    return q


def question(d, consts: dict) -> dict:
    """The public part of one question (no names, clubs or years)."""
    if d.kind == "trade":
        return fold_cards(trade_question(d, consts))
    if d.kind == "fa":
        return fa_question(d, consts)
    if d.kind == "rule5":
        return rule5_question(d, consts)
    raise ValueError(d.kind)
