"""Plain-English wording built from a grade: the club panel, the reasons, the fit lines and the memo.

Everything said here is computed from the Grade (which only knows the decision day). No sentence is
written by hand about any particular move: every sentence is a TEMPLATE with a stated condition under
which it is true, and a function that checks that condition from the Grade.

This module is on the decision side of the wall: it must never import outcomes.py, realized.py or
reveal.py (tests/test_no_leak.py checks). The memo it builds is shown only after the answer, but it too
is built from the Grade alone; what happened later is reveal.py's business.

THE REASON TEMPLATES (one sentence each, shown under "What decides it?")
------------------------------------------------------------------------
A reason is {"f": input, "text": sentence}. For each input offered (Grade.chips) the templates of that
input are tried in an order set by WHAT DROVE that input in this deal (which side, which player), and
the first whose truth function holds is used. Every template's truth function (`when`) re-derives its
facts from the Grade and returns None when the sentence would not be true; `text` renders the facts.
validate.py runs the same function on the stored template id and compares the sentence.

Rules every reason obeys (tests/test_words.py, validate.py):
  * one sentence, at most REASON_MAX characters; no banned word (BANNED); no verdict word;
  * every number in it is printed somewhere on the question screen (club panel, a card, the contract);
  * it states a fact, never a motive or advice.

Need (the club's strengths and weaknesses) is SHOWN on every question and said in the memo at its
real size, but a sentence implying it decided the deal is used only when "need" is in g.key or
g.hinges (see the hand-off: need moves a verdict in 28 of about 1,400 decisions).
"""
from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass

from . import control, grade, market, seasons, sources

VERDICTS = grade.VERDICTS
TAGS = {(True, 1): "good call that worked", (True, -1): "good call, bad beat",
        (False, 1): "bad call that got away with it", (False, -1): "bad call that burned",
        (True, 0): "good call, roughly a wash", (False, 0): "bad call, roughly a wash"}

REASON_MAX = 60          # characters: one line at 390 pixels (playtest P6)
SUMMARY_MAX = 140
BANNED = ("neutralis", "neutraliz", "delta", "factor", "token", "multiplier", "surplus", "in a vacuum",
          "face value", "regression")
VERDICT_WORDS = ("cheap", "overpa", "worth it", "too old", "steal", "bargain", "rip-off", "fleece")
SHORT_SEASON_GAMES = 150

POS_ORDER = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH", "SP", "RP")
POS_WORD = {"C": "catcher", "1B": "first base", "2B": "second base", "3B": "third base", "SS": "shortstop",
            "LF": "left field", "CF": "centre field", "RF": "right field", "DH": "designated hitter",
            "SP": "rotation", "RP": "bullpen", "OF": "outfield", "IF": "infield"}
POS_SUBJECT = {"C": "Catcher", "1B": "First base", "2B": "Second base", "3B": "Third base", "SS": "Shortstop",
               "LF": "Left field", "CF": "Centre field", "RF": "Right field", "DH": "Designated hitter",
               "SP": "The rotation", "RP": "The bullpen"}
STRIP_CAPTION = "On paper, against the rest of the league"
NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
ORDINAL_WORDS = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


# ================================================================== small words
@functools.lru_cache(maxsize=None)
def _team_names() -> dict:
    t = sources.teams()
    return {(int(r.year), r.team): r.name for r in t.itertuples(index=False)}


def team_name(code: str, year: int) -> str:
    names = _team_names()
    for y in (year, year - 1, year + 1, year - 2, year + 2):
        if (y, code) in names:
            return names[(y, code)]
    return code


def ordinal(n: int) -> str:
    n = int(n)
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def ordinal_word(n: int) -> str:
    return ORDINAL_WORDS[n] if 0 < n < len(ORDINAL_WORDS) else ordinal(n)


def number_word(n: int) -> str:
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else str(n)


def games(x: float) -> str:
    x = abs(float(x))
    whole, half = int(x), (x - int(x)) >= 0.5
    if whole == 0 and half:
        return "half a game"
    s = f"{whole}{'½' if half else ''}"
    return f"{s} game{'s' if (whole != 1 or half) else ''}"


def w1(x: float) -> str:
    """A WAR figure as printed everywhere: one decimal, never '-0.0'."""
    v = round(float(x), 1)
    return f"{0.0 if v == 0 else v:.1f}"


POS_NOUN = {"C": "catcher", "1B": "first baseman", "2B": "second baseman", "3B": "third baseman", "SS": "shortstop",
            "LF": "left fielder", "CF": "centre fielder", "RF": "right fielder", "DH": "hitter", "SP": "starter",
            "RP": "reliever", "OF": "outfielder", "IF": "infielder", "P": "pitcher", "H": "hitter"}


def noun(pos) -> str:
    return POS_NOUN.get(pos, "player")


def plural(n: int, word: str) -> str:
    if word == "more":
        return f"{n} more"
    return f"{n} {word}{'s' if n != 1 else ''}"


def join_and(parts: list) -> str:
    parts = [p for p in parts if p]
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# ================================================================== my club's situation (shown before the answer)
def situation(club) -> str:
    """The standings line on the card. No club name, no year."""
    if club.in_season and club.sit is not None:
        s = club.sit
        place = f"{ordinal(s.div_place)} of {s.div_size} in the division"
        if s.div_place == 1:
            gap = "tied for first" if s.div_margin <= 0 else f"{games(s.div_margin)} up"
        else:
            gap = f"{games(s.div_margin)} back"
        wc = ""
        if s.wc_margin is not None and s.div_place != 1:
            wc = (f"; {games(s.wc_margin)} out of a wild card" if s.wc_margin < 0
                  else "; holding a wild card" if s.wc_margin == 0 else f"; {games(s.wc_margin)} clear for a wild card")
        return f"{s.w}-{s.l}, {place}, {gap}{wc}. {s.games_left} games left."
    last = club.last
    if last is None:
        return "A new club: no last season to go on."
    finish = f"{ordinal(last['rank'])} of {last['div_size']}"
    known = last.get("october_known", True)      # False while that October is still being played
    extra = (" and won the World Series" if (last["title"] and known) else " and won the pennant" if (last["pennant"] and known)
             else " and made the postseason" if last["playoffs"] else "")
    return f"Last season: {last['w']}-{last['l']}, {finish} in the division{extra}."


def payroll_line(club) -> str | None:
    if club.payroll is None:
        return None
    rank, n, _dollars, _year = club.payroll
    return f"Payroll rank: {ordinal(rank)} of {n}"


# ================================================================== numbers exactly as the cards print them
def _scale(line) -> float:
    if line.partial:
        return 1.0
    b = seasons.season_bounds().get(line.year)
    return 162.0 / b[2] if (b and b[2] < SHORT_SEASON_GAMES) else 1.0


def printed_war(line) -> float | None:
    """A season's WAR as the card prints it (short seasons at a 162-game pace), or None if he did not play."""
    if line is None or not line.played:
        return None
    return round(float(line.war) * _scale(line), 1) + 0.0


def last_wars(st) -> list:
    """Printed WAR for last season, two ago, three ago (None where he did not play)."""
    return [printed_war(l) for l in st.past]


def control_seasons(av) -> int:
    """Seasons of club control the card states, this one included (winter: the coming season on)."""
    return len(av.proj)


def is_reserve(av) -> bool:
    return av.kind == "mlb" and av.ctrl is not None and av.ctrl.basis == "reserve"


def control_tag(av) -> str | None:
    """The card's control line, short. Every number in it is a number a reason may quote."""
    c = av.ctrl
    if c is None or c.basis == "reserve":
        return None
    in_season = av.state.in_season
    n = len(av.proj)
    if n <= 1:
        return "Free agent after this season" if in_season else "Free agent after the coming season"
    if in_season:
        return f"Yours for this season and {plural(n - 1, 'more')}"
    return f"Yours for {n} seasons"


def pay_wins(av, consts: dict) -> float | None:
    c = av.ctrl
    if c is None or c.basis in ("reserve", "pre_arb", "arb") or not (c.salary and c.salary > 0):
        return None
    return round(market.salary_to_wins(c.salary, av.state.season, consts), 1)


NEAR_MIN_WINS = 0.3


def pay_tag(av, consts: dict) -> str | None:
    """'Pay: like a 1.5-win player (about $12 million today)' and the other short forms (P3)."""
    c = av.ctrl
    if c is None or c.basis == "reserve":
        return None
    if c.basis == "pre_arb":
        return "Pay: near the minimum"
    if c.basis == "arb":
        return "Pay: below his market (arbitration)"
    w = pay_wins(av, consts)
    if w is None:
        return "Pay: not on record"
    if w < NEAR_MIN_WINS:
        return "Pay: near the minimum"
    return f"Pay: like a {w1(w)}-win player ({today_money(w, consts)} today)"


def today_money(wins: float, consts: dict) -> str:
    return "about " + market.money_text(market.todays_money(wins, consts))


# ================================================================== the prospect scout's line (P4)
SCOUT_BANDS = ("Blue-chip", "Real prospect", "Fringe", "Organisational depth")
SCOUT_TOP_SHARES = (0.03, 0.10, 0.30)
"""The bands are cut from the LEAGUE-WIDE rating's own distribution among every minor leaguer
(constants prospects.comps): roughly the top 3%, the next 7%, the next 20% and the rest, each cut placed at
the nearest edge of the fitted table. Never tuned on traded players. The share of each band that reached the
majors and became a regular is read from the same table (scout_bands())."""


def scout_bands(consts: dict, table: str = "stats") -> list:
    """[{band, from, to, share, reached, regular}] for one comps table, best band first."""
    t = consts["prospects"]["comps"][table]
    rows = t["rows"]
    total = sum(r["n"] for r in rows)
    cum, edges = 0.0, []
    tops = {}
    for r in reversed(rows):                  # best first
        cum += r["n"]
        tops[r["from"]] = cum / total
    cuts = []
    for share in SCOUT_TOP_SHARES:
        best = min(tops, key=lambda e: (abs(tops[e] - share), -e))
        cuts.append(best)
    cuts = sorted(set(cuts), reverse=True)
    while len(cuts) < 3:                      # a short table: fall back to its own edges
        cuts.append(0.0)
    out, hi = [], None
    lows = cuts + [None]
    for i, band in enumerate(SCOUT_BANDS):
        lo = lows[i] if i < 3 else 0.0
        members = [r for r in rows if r["from"] >= (lo or 0.0) and (hi is None or r["from"] < hi)]
        n = sum(r["n"] for r in members)
        out.append({"band": band, "from": lo, "to": hi, "share": n / total,
                    "reached": sum(r["n"] * r["reached"] for r in members) / max(n, 1),
                    "regular": sum(r["n"] * r["regular"] for r in members) / max(n, 1)})
        hi = lo
    return out


def scout_band(war6_league: float, consts: dict, table: str = "stats") -> str:
    for b in scout_bands(consts, table):
        if b["from"] is None or war6_league >= b["from"]:
            return b["band"]
    return SCOUT_BANDS[-1]


LEVEL_WORD = {11: "Triple-A", 12: "Double-A", 13: "High-A", 14: "Single-A", 15: "Short-season A",
              16: "Rookie ball", 17: "Rookie ball", 19: "the Mexican League"}
LEVEL_SHORT = {11: "AAA", 12: "AA", 13: "A+", 14: "A", 15: "A-", 16: "Rk", 17: "Rk", 19: "MEX"}
LEVEL_LADDER = {11: 6, 12: 5, 13: 4, 14: 3, 15: 2, 16: 1, 17: 0, 19: 6}


def prospect_level(ps) -> int | None:
    """His level on the card: the main level of his latest line (this season so far, else last season)."""
    lines = ([ps.current] if (ps.current is not None and ps.current.games > 0 and getattr(ps, "todate_ok", False))
             else []) + list(ps.lines)
    for ln in lines:
        lvl = ln.main_level or ln.top_level
        if lvl:
            return int(lvl)
    return None


def prospect_top(ps) -> int | None:
    """The highest rung he has played at: his career top with real playing time, or any level a line on his
    card shows, whichever is higher (so "has not played above" is never contradicted by his own card)."""
    lv = [int(ps.career_top_level)] if ps.career_top_level else []
    lines = list(ps.lines) + ([ps.current] if ps.current is not None and getattr(ps, "todate_ok", False) else [])
    lv += [int(p.level) for ln in lines for p in ln.parts if p.level]
    return max(lv, key=lambda x: LEVEL_LADDER.get(x, 0)) if lv else None


# ================================================================== the depth chart: strip and fit lines
def slot_cell(slot: str | None) -> str | None:
    """A chart slot ('SS', 'SS backup', 'SP3', 'spare reliever 8', 'bench') -> the strip cell it belongs to."""
    if not slot or slot.startswith("not on") or slot == "bench":
        return None
    if slot.startswith("spare starter") or re.fullmatch(r"SP\d*", slot):
        return "SP"
    if slot.startswith("spare reliever") or re.fullmatch(r"RP\d*", slot):
        return "RP"
    head = slot.split()[0]
    return head if head in POS_ORDER else None


def need_story(g) -> dict | None:
    n = g.need
    if not n or not n.get("ok") or not n.get("before"):
        return None
    return n


def fit_shown(g) -> bool:
    """The fit story (fit lines, touched cells, the strip after the deal) may be shown."""
    n = need_story(g)
    return bool(n) and not n.get("withheld")


def _band(st: dict | None) -> str:
    if not st or st.get("held"):
        return "fine"
    return {"strength": "strong", "weakness": "weak"}.get(st.get("flag") or "", "fine")


def strip_cells(g, after: bool = False) -> list | None:
    """One cell per position and unit: {pos, band, touched, soft}. Bands only, never ranks (public)."""
    n = need_story(g)
    if not n:
        return None
    chart = n["after"] if after else n["before"]
    if not chart:
        return None
    touched = touched_cells(g) if fit_shown(g) else set()
    out = []
    for pos in POS_ORDER:
        if pos == "DH" and not chart.get("dh"):
            continue
        st = (chart["units"].get("rotation") if pos == "SP" else chart["units"].get("bullpen") if pos == "RP"
              else chart["slots"].get(pos))
        if st is None:
            continue
        out.append({"pos": pos, "band": _band(st), "touched": pos in touched,
                    "soft": bool(st.get("soft")) and _band(st) != "fine"})
    return out


def touched_cells(g) -> set:
    n = need_story(g)
    if not n:
        return set()
    out = set()
    for e in list(n["added"]) + list(n["removed"]):
        if not e.get("on_card", True):
            continue
        c = slot_cell(e.get("slot"))
        if c:
            out.add(c)
    return out


def strip_line(cells: list) -> str:
    """The strip in words, for people who cannot see it."""
    strong = [c["pos"] for c in cells if c["band"] == "strong"]
    weak = [c["pos"] for c in cells if c["band"] == "weak"]
    if not strong and not weak:
        return "Nothing stands out as strong or weak."
    parts = []
    if strong:
        parts.append("Strong: " + ", ".join(strong) + ".")
    if weak:
        parts.append("Weak: " + ", ".join(weak) + ".")
    return " ".join(parts)


def _entry(g, av, way: str) -> dict | None:
    """The chart's story for one man in the move ('added' or 'removed'), or None."""
    n = need_story(g)
    if not n or av.kind != "mlb" or not av.asset.pid:
        return None
    for e in n[way]:
        if e.get("pid") == av.asset.pid:
            return e
    return None


def main_piece(avs):
    """The main player of a side: the big leaguer projected for the most WAR over his first three seasons
    with you; with no big leaguer, the best-rated minor leaguer."""
    mlb = [a for a in avs if a.kind == "mlb"]
    if mlb:
        return max(mlb, key=lambda a: (sum(a.proj[:3]), a.state.age))
    minors = [a for a in avs if a.kind == "minor" and a.rating is not None]
    if minors:
        return max(minors, key=lambda a: a.rating.war6)
    return avs[0] if avs else None


def _proj_text(x: float, in_season: bool) -> str:
    return f"{w1(x)} WAR"


ROTATION_WORDS = {1: "your top starter", 2: "your second starter", 3: "your third starter",
                  4: "your fourth starter", 5: "your fifth starter"}


@dataclass
class Fit:
    text: str            # the card's line
    kind: str            # starts_ahead | starts | backup | rotation | rotation_out | pen | bench | spare
    #                       out_next | out_none | out_idle | out_backup | out_pitcher
    pos: str | None
    other: float | None  # the projected WAR of the other man named in the line (printed), or None


def fit_line(g, av, way: str) -> Fit | None:
    """'At your club: starts at shortstop, ahead of a 0.4-WAR regular (projected).' for the main man of a
    side. Rules from the hand-off: no fit line when the story is withheld or the man is off the card; never
    the name or projection of a pitcher pushed out in season; a winter newcomer seated ahead of a BETTER man
    playing out of position gets 'starts at', not 'ahead of'."""
    if not fit_shown(g):
        return None
    e = _entry(g, av, way)
    if e is None or not e.get("on_card", True):
        return None
    st = av.state
    in_season = bool(st.in_season)
    when = "rest of season" if in_season else "this season"
    slot = e.get("slot") or ""
    cell = slot_cell(slot)
    n = need_story(g)
    mine = e["proj"][0] if e.get("proj") else 0.0
    if way == "added":
        if cell in POS_ORDER[:9] and e.get("string") == 1:
            d = e.get("displaces")
            if d and d.get("printable") and d.get("proj") is not None and float(d["proj"]) < float(mine):
                x = round(float(d["proj"]), 1)
                return Fit(f"Fit: starts at {POS_WORD[cell]}, ahead of a {w1(x)}-WAR projection "
                           f"({when}).", "starts_ahead", cell, x)
            return Fit(f"Fit: starts at {POS_WORD[cell]}.", "starts", cell, None)
        if cell in POS_ORDER[:9]:
            reg = n["before"]["slots"].get(cell)
            if reg and reg.get("value") is not None and float(reg["value"]) > 0:
                x = round(float(reg["value"]), 1)
                return Fit(f"Fit: a backup at {POS_WORD[cell]}, behind a {w1(x)}-WAR projection "
                           f"({when}).", "backup", cell, x)
            return Fit(f"Fit: a backup at {POS_WORD[cell]}.", "backup", cell, None)
        m = re.fullmatch(r"SP(\d)", slot)
        if m:
            k = int(m.group(1))
            d = e.get("displaces")
            if not in_season and d and d.get("printable") and d.get("proj") is not None:
                x = round(float(d["proj"]), 1)
                return Fit(f"Fit: {ROTATION_WORDS[k]}; a {w1(x)}-WAR starter drops out of "
                           f"the rotation.", "rotation", "SP", x)
            return Fit(f"Fit: {ROTATION_WORDS[k]}.", "rotation", "SP", None)
        if slot.startswith("spare starter"):
            return Fit("Fit: an extra starter, outside the top five.", "spare", "SP", None)
        if re.fullmatch(r"RP\d*", slot):
            k = int(slot[2:] or 9)
            return Fit("Fit: one of your top three relievers." if k <= 3 else
                       "Fit: a middle reliever.", "pen", "RP", None)
        if slot.startswith("spare reliever"):
            return Fit("Fit: an extra arm in the bullpen.", "spare", "RP", None)
        if slot == "DH":
            return Fit("Fit: the designated hitter.", "starts", "DH", None)
        return Fit("Fit: a bench player.", "bench", None, None)
    # going out
    if e.get("sidelined"):
        return Fit("He has not been in the lineup lately." if in_season else "He held no regular job last season.",
                   "out_idle", cell, None)
    if cell in POS_ORDER[:9] and e.get("regular"):
        nx = e.get("next_up")
        if e.get("next_up_from") == "arrives in the same move":
            return Fit("Next up: a man who comes in this deal.", "out_next", cell, None)
        if nx and nx.get("printable") and nx.get("proj") is not None:
            x = round(float(nx["proj"]), 1)
            return Fit(f"Next up: a {w1(x)}-WAR projection ({when}).", "out_next", cell, x)
        if nx is None:
            return Fit(f"Next up: no one else on the roster has played {POS_WORD[cell]}.", "out_none", cell, None)
        return Fit("Next up: a man with little big-league time.", "out_next", cell, None)
    m = re.fullmatch(r"SP(\d)", slot)
    if m:
        return Fit(f"Fit: {ROTATION_WORDS[int(m.group(1))]}.", "out_pitcher", "SP", None)
    if re.fullmatch(r"RP\d*", slot):
        k = int(slot[2:] or 9)
        return Fit("Fit: one of your top three relievers." if k <= 3 else "Fit: a middle reliever.",
                   "out_pitcher", "RP", None)
    if cell:
        return Fit(f"Fit: a backup at {POS_WORD[cell]}.", "out_backup", cell, None)
    return Fit("Fit: a bench player or spare arm.", "out_backup", None, None)


# ================================================================== the facts of a deal, gathered once
class Deal:
    """What the public question shows, in the shapes the templates need. Built from the Grade only."""

    def __init__(self, g, consts: dict):
        self.g = g
        self.consts = consts
        self.kind = g.kind
        self.ins = list(g.gets)
        self.outs = list(g.gives)
        self.main_in = main_piece(self.ins)
        self.main_out = main_piece(self.outs) if self.outs else None
        self.reserve = all(is_reserve(a) for a in self.ins + self.outs if a.kind == "mlb") and any(
            a.kind == "mlb" for a in self.ins + self.outs)

    # ---------------------------------------------------------------- pieces
    def mlb(self, side: str) -> list:
        return [a for a in (self.ins if side == "in" else self.outs) if a.kind == "mlb"]

    def minors(self, side: str) -> list:
        return [a for a in (self.ins if side == "in" else self.outs) if a.kind == "minor" and a.prospect is not None]

    def everyone(self) -> list:
        return self.ins + self.outs

    def ages(self, side: str) -> list:
        out = []
        for a in (self.ins if side == "in" else self.outs):
            if a.kind == "mlb":
                out.append(int(a.state.age))
            elif a.kind == "minor" and a.prospect is not None and a.prospect.age is not None:
                out.append(int(a.prospect.age))
        return out

    def last_war(self, av) -> float | None:
        if av is None or av.kind != "mlb" or not av.state.past:
            return None
        return printed_war(av.state.past[0])


# ================================================================== the reason templates
@dataclass
class Tpl:
    id: str
    f: str                     # the input it speaks for
    when: object               # (Deal) -> dict of facts, or None when the sentence would not be true
    text: object               # (facts) -> sentence
    note: str = ""             # the truth condition, in words


TEMPLATES: dict = {}


def tpl(id_, f, note=""):
    def deco(fn):
        def when(D):
            return fn(D)
        TEMPLATES[id_] = Tpl(id_, f, when, lambda x: x["text"], note)
        return fn
    return deco


def _ages_text(ages: list) -> str:
    ages = sorted(ages)
    if len(ages) > 3:
        return ", ".join(str(a) for a in ages[:3]) + " and more"
    return join_and([str(a) for a in ages])


def _who(D, av, side: str) -> str:
    """'He' when he is the only card on his side, else 'Your new <pos>' / 'The <pos> you give up'."""
    many = len(D.ins if side == "in" else D.outs) > 1
    if not many:
        return "He" if side == "in" else "The man you give up"
    pos = av.state.pos if av.kind == "mlb" else "prospect"
    return f"Your new {pos}" if side == "in" else f"The {pos} you give up"


# ---------------------------------------------------------------- talent
def _best(D):
    """(av, side) of the best big leaguer in the deal by projection AND by last season's printed WAR, or None."""
    mlb = [(a, "in") for a in D.mlb("in")] + [(a, "out") for a in D.mlb("out")]
    if len(mlb) < 2:
        return None
    by_proj = max(mlb, key=lambda t: t[0].proj[0] if t[0].proj else 0.0)
    wars = [(D.last_war(a), a) for a, _ in mlb]
    if any(w is None for w, _ in wars):
        return None
    top = max(w for w, _ in wars)
    tops = [a for w, a in wars if w == top]
    if len(tops) != 1 or tops[0] is not by_proj[0]:
        return None
    proj0 = sorted((a.proj[0] if a.proj else 0.0 for a, _ in mlb), reverse=True)
    if proj0[0] - proj0[1] < 1e-9:
        return None
    return by_proj


@tpl("talent.best_in", "talent", "the best big leaguer in the deal by this season's projection AND by last season's "
     "printed WAR (strictly) comes to you; he played last season")
def _t_best_in(D):
    b = _best(D)
    if not b or b[1] != "in":
        return None
    return {"text": f"You get the deal's best player: {w1(D.last_war(b[0]))} WAR last season."}


@tpl("talent.best_out", "talent", "the best big leaguer in the deal (as above) is one you give up")
def _t_best_out(D):
    b = _best(D)
    if not b or b[1] != "out":
        return None
    return {"text": f"You give up the deal's best player: {w1(D.last_war(b[0]))} WAR last season."}


@tpl("talent.pair", "talent", "one big leaguer each way, both played last season: their printed WAR")
def _t_pair(D):
    a, b = D.mlb("in"), D.mlb("out")
    if len(a) != 1 or len(b) != 1:
        return None
    x, y = D.last_war(a[0]), D.last_war(b[0])
    if x is None or y is None:
        return None
    lead = "He" if len(D.ins) == 1 else f"Your new {a[0].state.pos}"
    return {"text": f"Last season: {w1(x)} WAR for him, {w1(y)} for the man you give up."
            if lead == "He" else f"{lead} had {w1(x)} WAR last season; your man, {w1(y)}."}


@tpl("talent.band_in", "talent", "a minor leaguer coming to you carries the top scout's band in the deal (no "
     "prospect going out is rated as high)")
def _t_band_in(D):
    return _band_side(D, "in")


@tpl("talent.band_out", "talent", "a minor leaguer you give up carries the top scout's band in the deal")
def _t_band_out(D):
    return _band_side(D, "out")


def _band_rank(av, consts) -> int:
    b = prospect_band(av, consts)
    return SCOUT_BANDS.index(b) if b in SCOUT_BANDS else len(SCOUT_BANDS)


def _band_side(D, side: str):
    mine, theirs = D.minors(side), D.minors("out" if side == "in" else "in")
    if not mine:
        return None
    best = min(mine, key=lambda a: _band_rank(a, D.consts))
    r = _band_rank(best, D.consts)
    if r > 1 or any(_band_rank(a, D.consts) <= r for a in theirs):
        return None
    band = SCOUT_BANDS[r]
    if side == "in":
        return {"text": f"You get the deal's top-rated prospect: {band}."}
    return {"text": f"You give up the deal's top-rated prospect: {band}."}


@tpl("talent.main_in", "talent", "the main man coming in is a big leaguer who played last season: his printed WAR")
def _t_main_in(D):
    a = D.main_in
    if a is None or a.kind != "mlb" or D.last_war(a) is None:
        return None
    who = "He" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)}"
    return {"text": f"{who} had {w1(D.last_war(a))} WAR last season."}


@tpl("talent.main_out", "talent", "the main man going out is a big leaguer who played last season: his printed WAR")
def _t_main_out(D):
    a = D.main_out
    if a is None or a.kind != "mlb" or D.last_war(a) is None:
        return None
    who = "The man you give up" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up"
    return {"text": f"{who} had {w1(D.last_war(a))} WAR last season."}


@tpl("talent.prospect_in", "talent", "the main piece coming in is a minor leaguer: his scout's band")
def _t_prospect_in(D):
    a = D.main_in
    if a is None or a.kind != "minor" or a.prospect is None:
        return None
    return {"text": f"Your main piece is a prospect rated {prospect_band(a, D.consts)}."}


@tpl("talent.prospect_out", "talent", "the main piece going out is a minor leaguer: his scout's band")
def _t_prospect_out(D):
    a = D.main_out
    if a is None or a.kind != "minor" or a.prospect is None:
        return None
    return {"text": f"Your main piece going out is a prospect rated {prospect_band(a, D.consts)}."}


# ---------------------------------------------------------------- age
@tpl("age.younger", "age", "every player you get is younger than every player you give up (whole years on the cards)")
def _a_younger(D):
    a, b = D.ages("in"), D.ages("out")
    if not a or not b or max(a) >= min(b):
        return None
    if len(b) == 1:
        t = f"You get younger: {_ages_text(a)} for a {b[0]}-year-old."
    else:
        t = f"You get younger: {_ages_text(a)} for {_ages_text(b)}."
    return {"text": t}


@tpl("age.older", "age", "every player you get is older than every player you give up")
def _a_older(D):
    a, b = D.ages("in"), D.ages("out")
    if not a or not b or min(a) <= max(b):
        return None
    if len(a) == 1:
        t = f"You get older: a {a[0]}-year-old for {_ages_text(b)}."
    else:
        t = f"You get older: {_ages_text(a)} for {_ages_text(b)}."
    return {"text": t}


@tpl("age.his", "age", "one card on your side of the deal: his age on the card")
def _a_his(D):
    if len(D.ins) != 1:
        return None
    a = D.ins[0]
    age = a.state.age if a.kind == "mlb" else (a.prospect.age if a.prospect is not None else None)
    if age is None:
        return None
    return {"text": f"He is {int(age)}."}


@tpl("age.theirs", "age", "one card going out: his age on the card")
def _a_theirs(D):
    if len(D.outs) != 1:
        return None
    a = D.outs[0]
    age = a.state.age if a.kind == "mlb" else (a.prospect.age if a.prospect is not None else None)
    if age is None:
        return None
    return {"text": f"The man you give up is {int(age)}."}


@tpl("age.lists", "age", "the ages on the cards, each side")
def _a_lists(D):
    a, b = D.ages("in"), D.ages("out")
    if not a or not b:
        return None
    t = f"Ages: {_ages_text(a)} coming in, {_ages_text(b)} going out."
    return {"text": t} if len(t) <= REASON_MAX else {"text": f"Ages: {_ages_text(a)} in, {_ages_text(b)} out."}


@tpl("age.fa", "age", "a signing: his age on the card, and the age the deal runs to on the contract block")
def _a_fa(D):
    if D.kind != "fa":
        return None
    st = D.ins[0].state
    yrs = int(D.g.extra["years"])
    if yrs <= 1:
        return {"text": f"He is {int(st.age)}."}
    return {"text": f"He is {int(st.age)}; the deal runs to age {fa_end_age(D.g)}."}


def fa_end_age(g) -> int:
    """The age in the last season of a signing (contract block: 'Ages 31 to 34')."""
    return int(g.gets[0].state.age) + int(g.extra["years"]) - 1


# ---------------------------------------------------------------- control
def _ctrl_text(av, lead: str) -> str | None:
    n = control_seasons(av)
    ins = av.state.in_season
    if is_reserve(av):
        return None
    if n <= 1:
        return f"{lead} a free agent after {'this' if ins else 'the coming'} season."
    if ins:
        return f"{lead} yours for this season and {plural(n - 1, 'more')}."
    return f"{lead} yours for {n} seasons."


def _ctrl_first(av, leads):
    """The first of the leads whose sentence fits a reason button."""
    for lead in leads:
        t = _ctrl_text(av, lead)
        if t is None:
            return None
        if len(t) <= REASON_MAX:
            return {"text": t}
    return None


@tpl("control.in", "control", "the main big leaguer coming in: his seasons of control as on his card")
def _c_in(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    leads = ["He is"] if len(D.ins) == 1 else [f"Your new {noun(a.state.pos)} is", f"The {noun(a.state.pos)} arriving is",
                                                "The newcomer is"]
    return _ctrl_first(a, leads)


@tpl("control.out", "control", "the main big leaguer going out: his seasons of control as on his card")
def _c_out(D):
    a = D.main_out
    if a is None or a.kind != "mlb":
        return None
    leads = (["The man you give up is", "The man leaving is"] if len(D.outs) == 1 else
             [f"The {noun(a.state.pos)} you give up is", f"The {noun(a.state.pos)} leaving is"])
    return _ctrl_first(a, leads)


@tpl("control.pair", "control", "one big leaguer each way: both men's seasons of control as on the cards")
def _c_pair(D):
    a, b = D.mlb("in"), D.mlb("out")
    if len(a) != 1 or len(b) != 1 or is_reserve(a[0]) or is_reserve(b[0]):
        return None
    x, y = control_seasons(a[0]), control_seasons(b[0])
    if x == y:
        return None
    if a[0].state.in_season:
        return None
    return {"text": f"Control: {plural(x, 'season')} of him, {plural(y, 'season')} of your man."}


@tpl("control.reserve", "control", "every big leaguer in the deal is bound by the reserve clause")
def _c_reserve(D):
    if not D.reserve:
        return None
    return {"text": "The reserve clause binds every player here to his club."}


@tpl("control.prospects", "control", "minor leaguers go out (or come in) and the main man on the other side has "
     "at most two seasons of control on his card")
def _c_prospects(D):
    for side, other in (("out", "in"), ("in", "out")):
        mn = D.minors(side)
        big = D.main_in if other == "in" else D.main_out
        if mn and big is not None and big.kind == "mlb" and not is_reserve(big) and control_seasons(big) <= 2:
            n = control_seasons(big)
            span = ("this season" if big.state.in_season else "the coming season") if n == 1 else f"{n} seasons"
            if other == "in":
                return {"text": f"Prospects go out for {span} of him."}
            return {"text": f"Prospects come in for {span} of your man."}
    return None


# ---------------------------------------------------------------- money
def _pay_phrase(av, consts) -> str | None:
    c = av.ctrl
    if c is None or c.basis == "reserve":
        return None
    if c.basis == "pre_arb":
        return "paid near the minimum"
    if c.basis == "arb":
        return "paid below his market"
    w = pay_wins(av, consts)
    if w is None:
        return None
    if w < NEAR_MIN_WINS:
        return "paid near the minimum"
    return f"paid like a {w1(w)}-win player"


@tpl("money.in", "money", "the main big leaguer coming in: his pay tag")
def _m_in(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    p = _pay_phrase(a, D.consts)
    if not p:
        return None
    who = "He is" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)} is"
    return {"text": f"{who} {p}."}


@tpl("money.out", "money", "the main big leaguer going out: his pay tag")
def _m_out(D):
    a = D.main_out
    if a is None or a.kind != "mlb":
        return None
    p = _pay_phrase(a, D.consts)
    if not p:
        return None
    t = f"The man you give up is {p}." if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up is {p}."
    return {"text": t}


@tpl("money.all_low_out", "money", "every big leaguer you give up is pre-arbitration or arbitration (pay below the "
     "market), and at least one is")
def _m_low_out(D):
    b = D.mlb("out")
    if not b or not all(x.ctrl is not None and x.ctrl.basis in ("pre_arb", "arb") for x in b):
        return None
    return {"text": "Everyone you give up is paid below his market."}


@tpl("money.all_low_in", "money", "every big leaguer you get is pre-arbitration or arbitration, and at least one is")
def _m_low_in(D):
    a = D.mlb("in")
    if not a or not all(x.ctrl is not None and x.ctrl.basis in ("pre_arb", "arb") for x in a):
        return None
    return {"text": "Everyone you get is paid below his market."}


# ---------------------------------------------------------------- risk
def _three(av):
    w = last_wars(av.state)
    return w if len(w) == 3 and all(x is not None for x in w) else None


@tpl("risk.spike", "risk", "a big leaguer's last season (printed) is at least 2.0 WAR above both seasons before it")
def _r_spike(D):
    return _spike(D, up=True)


@tpl("risk.dip", "risk", "a big leaguer's last season (printed) is at least 2.0 WAR below both seasons before it")
def _r_dip(D):
    return _spike(D, up=False)


def _spike(D, up: bool):
    for side in ("in", "out"):
        main = D.main_in if side == "in" else D.main_out
        for a in ([main] if main is not None else []) + D.mlb(side):
            if a is None or a.kind != "mlb":
                continue
            w = _three(a)
            if not w:
                continue
            gap = (w[0] - max(w[1], w[2])) if up else (min(w[1], w[2]) - w[0])
            if gap >= 2.0:
                who = (("His" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)}'s") if side == "in" else
                       ("The man you give up has a" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up has a"))
                if side == "out":
                    lead = "The man you give up" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up"
                    t = f"{lead}: {w1(w[0])} WAR last season, after {w1(w[1])} and {w1(w[2])}."
                    if len(t) > REASON_MAX:
                        t = f"{lead}: {w1(w[0])} WAR after {w1(w[1])} and {w1(w[2])}."
                elif up:
                    t = f"{who} big year stands alone: {w1(w[0])} WAR after {w1(w[1])} and {w1(w[2])}."
                else:
                    t = f"{who} off year: {w1(w[0])} WAR after {w1(w[1])} and {w1(w[2])}."
                return {"text": t, "side": side}
    return None


@tpl("risk.thin", "risk", "the main big leaguer on one side has at most two seasons in the majors (card)")
def _r_thin(D):
    for side in ("in", "out"):
        a = D.main_in if side == "in" else D.main_out
        if a is None or a.kind != "mlb" or a.state.mlb_seasons > 2:
            continue
        n = int(a.state.mlb_seasons)
        if n == 0:
            lead0 = ("He is" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)} is") if side == "in" else (
                "The man you give up is" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up is")
            return {"text": f"{lead0} in his first big-league season."}
        lead = ("He has" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)} has") if side == "in" else (
            "The man you give up has" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up has")
        return {"text": f"{lead} {plural(n, 'season')} in the majors."}
    return None


def _top_word(av) -> str | None:
    t = prospect_top(av.prospect)
    return LEVEL_WORD.get(t) if t else None


@tpl("risk.prospects_low", "risk", "every minor leaguer on one side has a highest level below Triple-A, and that "
     "level (the highest among them) is the one printed on their cards")
def _r_low(D):
    for side in ("in", "out"):
        mn = D.minors(side)
        if not mn:
            continue
        tops = [prospect_top(a.prospect) for a in mn]
        if any(t is None for t in tops):
            continue
        best = min(tops, key=lambda t: -LEVEL_LADDER.get(t, 0))     # the highest rung reached by any of them
        if LEVEL_LADDER.get(best, 0) >= 6:
            continue
        word = LEVEL_WORD[best]
        if len(mn) == 1:
            who = "Your prospect" if side == "in" else "The prospect you give up"
            if len(D.ins if side == "in" else D.outs) == 1 and side == "in":
                who = "He"
            t = f"{who} has not played above {word}."
        else:
            who = "your" if side == "in" else "the"
            t = (f"None of {who} prospects has played above {word}." if len(mn) > 2 else
                 f"Neither of {who} prospects has played above {word}." if side == "in" else
                 f"Neither prospect you give up has played above {word}.")
        return {"text": t, "side": side}
    return None


@tpl("risk.three", "risk", "the main big leaguer of one side played all three seasons: his printed WAR for each")
def _r_three(D):
    for side in ("in", "out"):
        a = D.main_in if side == "in" else D.main_out
        if a is None or a.kind != "mlb":
            continue
        w = _three(a)
        if not w:
            continue
        lead = ("His" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)}'s") if side == "in" else (
            "Your departing man's" if len(D.outs) == 1 else f"The departing {noun(a.state.pos)}'s")
        return {"text": f"{lead} last three seasons: {w1(w[0])}, {w1(w[1])} and {w1(w[2])} WAR.", "side": side}
    return None


@tpl("risk.coffee", "risk", "the main big leaguer of one side had under 30 PA or 10 innings last season (the card "
     "says 'a cup of coffee')")
def _r_coffee(D):
    for side in ("in", "out"):
        a = D.main_in if side == "in" else D.main_out
        if a is None or a.kind != "mlb" or not a.state.past:
            continue
        ln = a.state.past[0]
        if ln.played and is_coffee(ln, a.state.kind):
            lead = ("He" if len(D.ins) == 1 else f"Your new {noun(a.state.pos)}") if side == "in" else (
                "The man you give up" if len(D.outs) == 1 else f"The {noun(a.state.pos)} you give up")
            return {"text": f"{lead} had only a cup of coffee in the majors last season.", "side": side}
    return None


def is_coffee(line, kind: str) -> bool:
    if kind == "H":
        return float(line.pa) < 30
    return float(line.ipouts) < 30


@tpl("risk.played", "risk", "the main big leaguer of one side: in how many of the last three seasons he played "
     "(a card row reads 'not in the majors' for the others)")
def _r_played(D):
    for side in ("in", "out"):
        for a in D.mlb(side)[:1]:
            if not a.state.past:
                continue
            k = sum(1 for l in a.state.past if l.played)
            n = len(a.state.past)
            if side == "in":
                leads = ["He"] if len(D.ins) == 1 else [f"Your new {noun(a.state.pos)}", "The newcomer"]
            else:
                leads = (["The man you give up", "The man leaving"] if len(D.outs) == 1 else
                         [f"The {noun(a.state.pos)} you give up", f"The {noun(a.state.pos)} leaving", "The man leaving"])
            if k == 0:
                forms = [f"{{}} has not played in the majors in {number_word(n)} seasons.",
                         f"{{}} has not played in the majors for {number_word(n)} seasons."]
            else:
                forms = [f"{{}} played in the majors in {number_word(k)} of the last {number_word(n)} seasons.",
                         f"{{}} played in {number_word(k)} of the last {number_word(n)} seasons."]
            t = next((f.format(l) for l in leads for f in forms if len(f.format(l)) <= REASON_MAX), None)
            if t is None:
                continue
            return {"text": t}
    return None


@tpl("risk.no_mlb", "risk", "a Rule 5 pick (or the main man coming in) with no big-league games on record")
def _r_no_mlb(D):
    a = D.main_in
    if a is None:
        return None
    if a.kind == "minor" or (a.kind == "mlb" and a.state.mlb_seasons == 0):
        return {"text": "He has never played in the majors."}
    return None


# ---------------------------------------------------------------- race
@tpl("race.standings", "race", "in season: the club's place, as on the club panel")
def _race_in(D):
    c = D.g.club
    if not c.in_season or c.sit is None:
        return None
    s = c.sit
    left = s.games_left
    if s.div_place == 1:
        t = (f"Tied for first with {left} to play." if s.div_margin <= 0 else
             f"First by {games(s.div_margin)} with {left} to play.")
    elif s.wc_margin is not None and s.wc_margin >= 0:
        t = (f"Holding a wild card with {left} to play." if s.wc_margin == 0 else
             f"{_cap(games(s.wc_margin))} clear for a wild card, {left} to play.")
    elif s.wc_margin is not None and abs(s.wc_margin) < abs(s.div_margin):
        t = f"{_cap(games(s.wc_margin))} out of a wild card with {left} to play."
    else:
        t = f"{_cap(games(s.div_margin))} back with {left} to play."
    return {"text": t}


@tpl("race.last", "race", "winter: last season's record and finish, as on the club panel")
def _race_last(D):
    c = D.g.club
    if c.in_season or c.last is None:
        return None
    L = c.last
    if L["playoffs"]:
        return {"text": f"You went {L['w']}-{L['l']} and made the postseason."}
    if L["w"] >= 90:
        return {"text": f"You won {L['w']} games last season."}
    if L["l"] >= 90:
        return {"text": f"You lost {L['l']} games last season."}
    return {"text": f"Last season: {L['w']}-{L['l']}, {ordinal(L['rank'])} of {L['div_size']} in the division."}


@tpl("race.new", "race", "winter, and the club has no last season (the club panel says so)")
def _race_new(D):
    c = D.g.club
    if c.in_season or c.last is not None:
        return None
    return {"text": "A new club: no last season to go on."}


@tpl("talent.count", "talent", "the number of cards on each side")
def _t_count(D):
    a, b = len(D.ins), len(D.outs)
    return {"text": f"You get {plural(a, 'player')} and give up {b}."}


# ---------------------------------------------------------------- need
def _slot_flag(D, cell: str, after: bool = False) -> dict | None:
    n = need_story(D.g)
    if not n:
        return None
    chart = n["after"] if after else n["before"]
    if cell == "SP":
        return chart["units"].get("rotation")
    if cell == "RP":
        return chart["units"].get("bullpen")
    return chart["slots"].get(cell)


def _hard_flag(st, flag: str) -> bool:
    """A flag a reason may state outright: set, not withheld, not soft (soft flags need a rank)."""
    return bool(st) and st.get("flag") == flag and not st.get("held") and not st.get("soft")


@tpl("need.weak_fill", "need", "the main man coming in starts at a position whose strip band is 'weak' (a hard flag: "
     "not withheld, not soft)")
def _n_weak_fill(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "added")
    if not f or f.kind not in ("starts", "starts_ahead") or not f.pos:
        return None
    if not _hard_flag(_slot_flag(D, f.pos), "weakness"):
        return None
    return {"text": f"{POS_SUBJECT[f.pos]} is a weak spot for you; he would start there."}


@tpl("need.strong_block", "need", "the main man coming in would be a backup behind a printed projection at his "
     "position (his fit line)")
def _n_block(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "added")
    if not f or f.kind != "backup" or f.other is None:
        return None
    return {"text": f"You already have a {w1(f.other)}-WAR {POS_WORD[f.pos]}, by projection."}


@tpl("need.ahead", "need", "the main man coming in starts ahead of a man with a printed projection (his fit line)")
def _n_ahead(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "added")
    if not f or f.kind != "starts_ahead":
        return None
    t = f"He would start at {POS_WORD[f.pos]}, ahead of a {w1(f.other)}-WAR man."
    return {"text": t if len(t) <= REASON_MAX else f"He would start, ahead of a {w1(f.other)}-WAR man."}


@tpl("need.hole_out", "need", "the main man going out is a regular; the man behind him has a printed projection, or "
     "nobody else on the roster has played the position (his fit line)")
def _n_hole(D):
    a = D.main_out
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "removed")
    if not f or f.kind not in ("out_next", "out_none") or not f.pos:
        return None
    if f.kind == "out_none":
        return {"text": f"Nobody else on your roster has played {POS_WORD[f.pos]}."}
    if f.other is None:
        return None
    return {"text": f"Behind him at {POS_WORD[f.pos]}: a {w1(f.other)}-WAR man, by projection."}


@tpl("need.strong_out", "need", "the main man going out leaves a position whose strip band is 'strong' (hard flag)")
def _n_strong_out(D):
    a = D.main_out
    if a is None or a.kind != "mlb":
        return None
    e = _entry(D.g, a, "removed")
    if not e or not fit_shown(D.g):
        return None
    cell = slot_cell(e.get("slot"))
    if not cell or not _hard_flag(_slot_flag(D, cell), "strength"):
        return None
    return {"text": f"{POS_SUBJECT[cell]} is a strong spot for you; he plays there."}


@tpl("need.fit_in", "need", "the main man coming in has a fit line on his card (where he would play)")
def _n_fit_in(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "added")
    if not f:
        return None
    where = {"starts": f"He would start at {POS_WORD.get(f.pos, '')}.", "rotation": "He would join your rotation.",
             "pen": "He would pitch in your bullpen.", "spare": "He would be an extra arm for you.",
             "bench": "He would come off your bench.",
             "backup": f"He would be a backup at {POS_WORD.get(f.pos, '')}.",
             "starts_ahead": f"He would start at {POS_WORD.get(f.pos, '')}."}.get(f.kind)
    return {"text": where} if where else None


@tpl("need.strip", "need", "the strip has a cell for the main man's position: its band")
def _n_strip(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    cells = strip_cells(D.g)
    if not cells:
        return None
    pos = a.state.pos
    cell = "SP" if pos == "SP" else "RP" if pos == "RP" else pos
    for c in cells:
        if c["pos"] == cell and not c["soft"]:
            return {"text": f"Your {POS_WORD[cell]} is rated {c['band']} on your roster strip."}
    return None


# ---------------------------------------------------------------- signings
@tpl("price.three", "price", "a signing: the pay in wins (contract block) and his printed WAR the last three seasons")
def _p_three(D):
    if D.kind != "fa":
        return None
    w = _three(D.ins[0])
    p = float(D.g.extra["paid_wins"])
    if not w:
        return None
    return {"text": f"Paid like a {w1(p)}-win player; {w1(w[0])}, {w1(w[1])}, {w1(w[2])} WAR lately."}


@tpl("price.last", "price", "a signing: the pay in wins and his printed WAR last season")
def _p_last(D):
    if D.kind != "fa":
        return None
    x = D.last_war(D.ins[0])
    if x is None:
        return None
    return {"text": f"Paid like a {w1(float(D.g.extra['paid_wins']))}-win player; {w1(x)} WAR last season."}


@tpl("price.plain", "price", "a signing: the pay in wins on the contract block")
def _p_plain(D):
    if D.kind != "fa":
        return None
    return {"text": f"He is paid like a {w1(float(D.g.extra['paid_wins']))}-win player each year."}


@tpl("length.years", "length", "a signing: the length (contract block) and the age the deal runs to (contract block)")
def _l_years(D):
    if D.kind != "fa":
        return None
    yrs = int(D.g.extra["years"])
    if yrs <= 1:
        return {"text": "It is a one-year deal."}
    return {"text": f"{_cap(number_word(yrs))} years, taking him to age {fa_end_age(D.g)}."}


# ---------------------------------------------------------------- Rule 5
@tpl("roster.rule", "roster", "a Rule 5 pick must stay on the big-league roster all season (the rule printed)")
def _ro_rule(D):
    if D.kind != "rule5":
        return None
    return {"text": "He must stay on your big-league roster all season."}


@tpl("roster.level", "roster", "a Rule 5 pick with a minor-league record: his highest level, printed on his card")
def _ro_level(D):
    if D.kind != "rule5":
        return None
    a = D.ins[0]
    if a.prospect is None or not prospect_top(a.prospect):
        return None
    return {"text": f"He has to stick in the majors straight from {LEVEL_WORD[prospect_top(a.prospect)]}."}


# ================================================================== which template, in which order
ORDER = {
    "talent": ("talent.best_in", "talent.best_out", "talent.band_in", "talent.band_out", "talent.pair",
               "talent.main_in", "talent.main_out", "talent.prospect_in", "talent.prospect_out", "talent.count"),
    "age": ("age.fa", "age.younger", "age.older", "age.his", "age.theirs", "age.lists"),
    "control": ("control.reserve", "control.prospects", "control.pair", "control.in", "control.out"),
    "money": ("money.in", "money.out", "money.all_low_out", "money.all_low_in"),
    "risk": ("risk.spike", "risk.dip", "risk.prospects_low", "risk.coffee", "risk.thin", "risk.three",
             "risk.played", "risk.no_mlb"),
    "race": ("race.standings", "race.last", "race.new"),
    "need": ("need.weak_fill", "need.strong_block", "need.ahead", "need.hole_out", "need.strong_out", "need.fit_in",
             "need.strip"),
    "price": ("price.three", "price.last", "price.plain"),
    "length": ("length.years",),
    "roster": ("roster.rule", "roster.level"),
}


def _side_of_push(D, f: str) -> str:
    """Which side's facts drove input f: 'in' when the push came from what you get, 'out' when from what you give.
    Read from the sign of the input and the shape of the deal (the grade keeps no per-player split)."""
    d = D.g.deltas.get(f, 0.0)
    if f in ("control", "talent"):
        return "in" if d > 0 else "out"
    if f == "money":
        return "out" if d > 0 else "in"
    if f == "age":
        return "in" if d > 0 else "out"
    if f == "risk":
        return "out" if d > 0 else "in"
    return "in"


def _ordered(D, f: str) -> list:
    """The templates of input f in the order that best describes what moved it in this deal."""
    names = list(ORDER.get(f, ()))
    side = _side_of_push(D, f)
    if D.kind == "trade" and f in ("talent", "control", "money"):
        first = [n for n in names if n.endswith("_" + side) or n.endswith("." + side)]
        names = first + [n for n in names if n not in first]
    if D.kind == "trade" and f == "risk":
        # a side's prospects first when that side holds them and the push points there
        if D.minors(side):
            names = ["risk.prospects_low"] + [n for n in names if n != "risk.prospects_low"]
    return names


def reason_for(D, f: str) -> tuple:
    """(template id, sentence) for input f in this deal."""
    for name in _ordered(D, f):
        facts = TEMPLATES[name].when(D)
        if facts and len(facts["text"]) <= REASON_MAX:
            return name, facts["text"]
    raise ValueError(f"no reason template holds for {f} in {D.g.extra.get('tid')}")


def reasons(g, consts: dict) -> list:
    """The reasons offered for a question: [{"f", "text", "tpl", "dir"}], one per chip, in chip order.
    dir is +1 when the input pushed toward yes, -1 toward no, 0 when it did not move."""
    D = Deal(g, consts)
    out = []
    for f in g.chips:
        name, text = reason_for(D, f)
        d = g.deltas.get(f, 0.0)
        out.append({"f": f, "text": text, "tpl": name, "dir": 1 if d > 1e-9 else -1 if d < -1e-9 else 0})
    return out


def check_template(g, consts: dict, tpl_id: str, text: str) -> str | None:
    """None when the template still holds for this grade and renders exactly `text`; else why not."""
    t = TEMPLATES.get(tpl_id)
    if t is None:
        return f"unknown template {tpl_id}"
    facts = t.when(Deal(g, consts))
    if not facts:
        return f"template {tpl_id} is not true for this deal"
    if facts["text"] != text:
        return f"template {tpl_id} now says {facts['text']!r}, the file says {text!r}"
    return None


# ================================================================== prospect band (public)
@functools.lru_cache(maxsize=4096)
def _league_war6(key) -> float:
    return _LEAGUE_CACHE[key]


_LEAGUE_CACHE: dict = {}


def prospect_band(av, consts: dict) -> str:
    """The scout's line for a minor leaguer: his LEAGUE-WIDE rating's band among all minor leaguers."""
    from . import prospect_value
    ps = av.prospect
    key = id(ps)
    if key not in _LEAGUE_CACHE:
        r = prospect_value.rate(ps, consts, traded=False)
        _LEAGUE_CACHE[key] = (r.war6, r.comps.get("rule", "stats"), ps)
    war6, rule, _keep = _LEAGUE_CACHE[key]
    return scout_band(war6, consts, "stats" if rule == "stats" else "pedigree")


# ================================================================== the memo (sealed; built from the Grade alone)
PHRASE = {"talent": "the talent gap", "need": "your roster's needs", "race": "your place in the race",
          "control": "the years of control", "money": "the money", "age": "the ages", "risk": "the doubt over the numbers",
          "price": "the price", "length": "the length of the deal", "roster": "the roster spot"}


def phrase(g, f: str) -> str:
    if f == "age" and len(g.gets) == 1 and not g.gives:
        return "his age"
    if f == "age" and len(g.gets) == 1 and len(g.gives) == 1:
        return "the ages"
    if f == "risk" and g.kind == "rule5":
        return "the chance he does not stick"
    return PHRASE[f]


def _wins(x: float) -> str:
    v = round(float(x), 1)
    v = 0.0 if v == 0 else v
    return f"{v:+.1f} win{'s' if abs(v) != 1.0 else ''}"


def pulls_against(g, f: str) -> bool:
    """The input pushes against the verdict's own side (it is what holds a yes back, or a no back)."""
    d = g.deltas.get(f, 0.0)
    return (g.verdict <= 1 and d < 0) or (g.verdict >= 2 and d > 0)


def hinge_line(g, consts: dict) -> str:
    """The key input as a what-if (only when it is a hinge), or the honest 'nothing flips it'."""
    k = g.key[0]
    if k in g.hinges:
        alt = VERDICTS[g.what_if[k]]
        if pulls_against(g, k):
            return f"Only {phrase(g, k)} keeps this from being a {alt}."
        return f"Take away {phrase(g, k)} and this is a {alt}."
    D = Deal(g, consts)
    _name, fact = reason_for(D, k)
    return f"Nothing flips this one on its own. The biggest reason: {fact[:1].lower() + fact[1:]}"


def _proj3(av) -> float:
    return float(sum(av.proj[:3])) if av.proj else 0.0


def _per_season(av, whole: bool = False) -> float:
    """Projected WAR a season: over the first three seasons of control, or (a signing) over the whole deal,
    so it agrees with the memo's 'over the deal' line."""
    n = max(1, len(av.proj) if whole else min(3, len(av.proj)))
    return float(sum(av.proj[:n])) / n


def memo_fact(g, f: str, consts: dict) -> str:
    """The fact behind an input in the memo: exact numbers allowed (the answer is in)."""
    D = Deal(g, consts)
    c = g.club
    if f == "race":
        when = "this season" if c.in_season else "the coming season"
        p = c.odds_now
        if p > 0.9:
            return f"You were all but in; what he adds counts in October ({round(p * 100)}% playoff odds)."
        m = c.multiplier(0)
        odds = "under 5%" if p < 0.05 else f"about {round(p * 100)}%"
        if m >= 1.1:
            return f"Your playoff odds {when} were {odds}, so a win {when} counted for more than usual."
        if m <= 0.9:
            return f"Your playoff odds {when} were {odds}, so a win {when} counted for less than usual."
        return f"Your playoff odds {when} were {odds}: a win counted about as much as for anyone."
    if f == "talent":
        a, b = D.main_in, D.main_out
        if a is not None and a.kind == "mlb" and b is not None and b.kind == "mlb":
            return (f"He projects for {w1(_per_season(a))} WAR a season; the main man you give up, "
                    f"{w1(_per_season(b))}.")
        if a is not None and a.kind == "mlb":
            return f"He projects for {w1(_per_season(a, whole=D.kind == 'fa'))} WAR a season."
        if b is not None and b.kind == "mlb":
            return f"The man you give up projects for {w1(_per_season(b))} WAR a season."
        return "The prospects' records, against the usual prospect at their level."
    if f == "control":
        if D.reserve:
            return ("Under the reserve clause every man here counts for six more seasons, so the younger and "
                    "better men are worth more of them.")
        a = sum(len(x.proj) for x in D.mlb("in") if not is_reserve(x))
        b = sum(len(x.proj) for x in D.mlb("out") if not is_reserve(x))
        mi, mo = len(D.minors("in")), len(D.minors("out"))
        if mo and not mi:
            return f"Seasons of control: {a} coming in, {b} going out, plus six for each prospect you give up."
        if mi and not mo:
            return f"Seasons of control: {a} coming in plus six for each prospect you get, {b} going out."
        return f"Seasons of control among the big leaguers: {a} coming in, {b} going out."
    if f == "money":
        a = sum(sum(x.cost[:len(x.proj)]) for x in D.mlb("in"))
        b = sum(sum(x.cost[:len(x.proj)]) for x in D.mlb("out"))
        return f"Pay, in wins at the going rate: {a:.1f} coming in, {b:.1f} going out."
    if f == "age":
        if D.kind == "trade":
            return (f"Ages {_ages_text(D.ages('in')) or 'none'} coming in, {_ages_text(D.ages('out')) or 'none'} going "
                    f"out: players decline after their late twenties.")
        # the age printed on his card (a prospect's card shows his prospect-record age)
        a = D.ins[0]
        age = a.prospect.age if (a.kind != "mlb" and a.prospect is not None) else a.state.age
        if int(age) < 27:
            return f"He is {int(age)}: players still improve until their late twenties."
        return f"He is {int(age)}: players decline after their late twenties."
    if f == "risk":
        if D.kind == "rule5":
            return f"About {round(g.extra['stick'] * 100)}% of picks like him stay the whole season."
        mn = D.minors("in") + D.minors("out")
        if mn:
            return "Prospects often never arrive, and records bounce: the grade expects that."
        return "Records bounce from year to year: the projection trusts a long record over one season."
    if f == "need":
        return need_sentence(g, consts) or "Where the players would fit on your roster."
    if f == "price":
        return (f"Paid like a {g.extra['paid_wins']:.1f}-win player; he projects for "
                f"{w1(_per_season(D.ins[0], whole=D.kind == "fa"))} WAR a season.")
    if f == "length":
        yrs = int(g.extra["years"])
        return f"{_cap(number_word(yrs))} year{'s' if yrs != 1 else ''}, to age {fa_end_age(g)}." if yrs > 1 else \
            "A one-year deal."
    if f == "roster":
        return "He has to spend the whole season on your big-league roster."
    return ""


def need_sentence(g, consts: dict) -> str | None:
    """One honest roster-fit line with its real size (P7 and the hand-off, section 3)."""
    if not fit_shown(g):
        return None
    D = Deal(g, consts)
    d = g.deltas.get("need", 0.0)
    a = D.main_in
    size = "barely moves it" if abs(d) < 0.1 else f"moves it {abs(d):.1f} wins"
    if a is not None and a.kind == "mlb":
        f = fit_line(g, a, "added")
        if f and f.kind in ("starts", "starts_ahead") and f.pos:
            st = _slot_flag(D, f.pos)
            if st and st.get("flag") == "weakness" and not st.get("held"):
                rank = f" ({ordinal(st['rank'])} of {st['of']})" if st.get("rank") else ""
                return f"He takes over a weak spot, {POS_WORD[f.pos]}{rank}; any club pays for that, and your hole {size}."
            if f.kind == "starts_ahead":
                return f"He would start ahead of a {w1(f.other)}-WAR man; the roster fit {size}."
        if f and f.kind == "backup":
            return f"He would back up a better man; clubs find at-bats for good players, so it {size}."
    b = D.main_out
    if b is not None and b.kind == "mlb":
        f = fit_line(g, b, "removed")
        if f and f.kind == "out_next" and f.other is not None:
            return f"A {w1(f.other)}-WAR man steps in behind him; the hole he leaves {size}."
    return None


def summary(g, consts: dict) -> str:
    """ONE sentence a baseball person would say, chosen by the key input and its direction."""
    s = _summary(g, consts)
    if g.key[0] not in g.hinges:
        s = (s.replace("and age is what decides it", "and age is the biggest reason")
             .replace("decides this one", "is the biggest reason here").replace("decides this", "is the biggest reason here")
             .replace("decides it", "is the biggest reason").replace("that is what carries this", "the biggest reason here")
             .replace("carry this one", "are the biggest reason here").replace("is what makes it", "is the biggest reason"))
    return s


def _summary(g, consts: dict) -> str:
    D = Deal(g, consts)
    k = g.key[0]
    d = g.deltas.get(k, 0.0)
    yes = g.verdict <= 1
    c = g.club
    a, b = D.main_in, D.main_out
    if k == "control":
        n_in = sum(len(x.proj) for x in D.mlb("in") if not is_reserve(x))
        n_out = sum(len(x.proj) for x in D.mlb("out") if not is_reserve(x))
        if D.kind == "trade" and n_in and n_out:
            return _fit(f"{_cap(plural(n_in, 'season'))} of control coming in against {n_out} going out: that is what "
                        f"carries this.")
        if D.minors("out") and a is not None and a.kind == "mlb":
            n = len(a.proj)
            return _fit(f"{_cap(plural(n, 'season'))} of him for prospects who would be yours for years.")
        return _fit("The years of control on each side carry this one.")
    if k == "age":
        ai, ao = D.ages("in"), D.ages("out")
        if D.kind == "fa":
            return _fit(f"At {int(D.ins[0].state.age)}, the years he is signed for are the problem."
                        if d < 0 else f"At {int(D.ins[0].state.age)}, he has his best years in front of him.")
        if D.kind == "rule5":
            return _fit(f"At {int(D.ins[0].state.age)}, his age is what holds this back." if d < 0 else
                        f"At {int(D.ins[0].state.age)}, he is young enough to grow into the spot.")
        if ai and ao:
            if d > 0:
                return _fit(f"You get younger ({_ages_text(ai)} for {_ages_text(ao)}), and age is what decides it.")
            return _fit(f"You get older ({_ages_text(ai)} for {_ages_text(ao)}), and age is what decides it.")
        return _fit("Age decides this one.")
    if k == "talent":
        if a is not None and a.kind == "mlb" and d > 0:
            return _fit(f"The best talent in the deal comes to you: {w1(_per_season(a, whole=D.kind == 'fa'))} projected WAR a season.")
        if b is not None and b.kind == "mlb" and d < 0:
            return _fit(f"You give up the better player: {w1(_per_season(b))} projected WAR a season.")
        return _fit("The talent changing hands decides this one.")
    if k == "money":
        return _fit("The money decides it: you take on more pay than the players are worth." if d < 0 else
                    "The money decides it: you shed more pay than you take on.")
    if k == "risk":
        if D.kind == "rule5":
            return _fit("A pick costs almost nothing; the question is whether he sticks.")
        if D.minors("in") and d < 0:
            return _fit("Prospects are a gamble, and this deal leans on yours arriving.")
        if D.minors("out") and d > 0:
            return _fit("Prospects are a gamble, and you are the one cashing yours in.")
        return _fit("One season can mislead; the longer record decides this.")
    if k == "race":
        if c.in_season and c.sit is not None:
            s = c.sit
            gap = (f"{games(s.div_margin)} up" if s.div_place == 1 and s.div_margin > 0 else
                   "tied for first" if s.div_place == 1 else f"{games(s.div_margin)} back")
            if d > 0:
                return _fit(f"You were {gap} with {s.games_left} to play, and a win now is worth most to a club in that spot.")
            return _fit(f"You were {gap} with {s.games_left} to play: wins this season were worth little to you.")
        if c.last is not None:
            L = c.last
            return _fit(f"Coming off {L['w']}-{L['l']}, your place in the race decides this." )
        return _fit("Your place in the race decides this.")
    if k == "need":
        s = need_sentence(g, consts)
        if a is not None and a.kind == "mlb":
            f = fit_line(g, a, "added")
            if f and f.kind in ("starts", "starts_ahead") and f.pos:
                return _fit(f"He fills a hole at {POS_WORD[f.pos]}, and here that is what decides it.")
            if f and f.kind == "backup":
                return _fit(f"You already had {POS_WORD[f.pos]} covered, and here that is what decides it.")
        return _fit(s or "Where the players fit on your roster decides this one.")
    if k == "price":
        p = float(g.extra["paid_wins"])
        x = _per_season(D.ins[0], whole=D.kind == "fa")
        if d > 0:
            return _fit(f"Paid like a {p:.1f}-win player, he projects for {w1(x)} WAR a season.")
        return _fit(f"Paid like a {p:.1f}-win player, he projects for only {w1(x)} WAR a season.")
    if k == "length":
        yrs = int(g.extra["years"])
        return _fit(f"{_cap(number_word(yrs))} years takes him to {fa_end_age(g)}: the length decides it." if d < 0
                    else f"{_cap(number_word(yrs))} years of a player this good is what makes it.")
    if k == "roster":
        return _fit("A pick costs almost nothing; the roster spot is all you risk.")
    return _fit("This one is decided by the numbers on the cards.")


def _fit(s: str) -> str:
    return s if len(s) <= SUMMARY_MAX else s[:SUMMARY_MAX - 1].rsplit(" ", 1)[0] + "."


def fairness_line(g, consts: dict) -> str | None:
    """P7: when the race or the roster did NOT decide it but looks as if it should, say so plainly."""
    keyish = set(g.key) | set(g.hinges)
    c = g.club
    if "race" not in keyish and g.kind != "rule5" and "race" in g.deltas:
        if c.in_season and c.sit is not None:
            s = c.sit
            far = s.div_place != 1 and abs(s.div_margin) >= 8 and (s.wc_margin is None or abs(s.wc_margin) >= 8)
            close = (s.div_place == 1 and s.div_margin < 3) or abs(s.div_margin) <= 3
            if far:
                return f"You were {games(s.div_margin)} back, but the race barely moves this one."
            if close:
                return "You were in a race, but it is not what decides this one."
        elif c.last is not None and (c.last["w"] >= 95 or c.last["l"] >= 95):
            return (f"You won {c.last['w']} last season, but the race barely moves this one." if c.last["w"] >= 95 else
                    f"You lost {c.last['l']} last season, but the race barely moves this one.")
    if "need" not in keyish:
        return need_sentence(g, consts)
    return None


def math_lines(g) -> list:
    """Two or three short lines so the reader can see it add up (wins to your club)."""
    if g.kind == "trade":
        a = sum(x.value for x in g.gets)
        b = sum(x.value for x in g.gives)
        out = [f"What you get: worth {a:.1f} wins to your club, after pay and aging.",
               f"What you give up: {b:.1f}."]
        if abs(g.fit) >= 0.05:
            out.append(f"Roster fit: {g.fit:+.1f}. Net {g.net:+.1f} wins on a deal this size.")
        else:
            out.append(f"Net {g.net:+.1f} wins on a deal this size.")
        return out
    if g.kind == "fa":
        av = g.gets[0]
        return [f"He projects for {sum(av.proj):.1f} WAR over the deal; the pay buys {sum(av.cost):.1f}.",
                f"Weighed for your club's place in the race: net {g.net:+.1f} wins."]
    return [f"About {round(g.extra['stick'] * 100)}% of picks like him stay the season.",
            f"What he might become, against the roster spot: {g.net:+.2f} wins."]


def bullets(g, consts: dict) -> tuple:
    """(for, against): up to two each, biggest first. Each {f, text, wins}."""
    ranked = sorted(g.deltas.items(), key=lambda kv: -abs(kv[1]))
    pro, con = [], []
    for f, d in ranked:
        if abs(d) < 0.05:
            continue
        if f == "need" and not fit_shown(g):
            continue
        item = {"f": f, "text": memo_fact(g, f, consts), "wins": _wins(d)}
        if not item["text"]:
            continue
        (pro if d > 0 else con).append(item)
    return pro[:2], con[:2]


TWIST_LABEL = "The twist"


def plain_reading(g) -> int | None:
    """What the plain buyer-or-seller reading of the standings suggests for a veteran-for-prospects trade:
    0 (Do it) or 3 (Walk away); None when the deal has no such shape or the club is in the middle."""
    if g.kind != "trade":
        return None
    vet_in = any(a.kind == "mlb" for a in g.gets) and any(a.kind == "minor" for a in g.gives) and \
        not any(a.kind == "minor" for a in g.gets)
    vet_out = any(a.kind == "mlb" for a in g.gives) and any(a.kind == "minor" for a in g.gets) and \
        not any(a.kind == "minor" for a in g.gives)
    if not (vet_in or vet_out):
        return None
    p = g.club.odds_now
    if p >= 0.5:
        buyer = True
    elif p <= 0.1:
        buyer = False
    else:
        return None
    return 0 if (buyer == vet_in) else 3


def is_twist(g) -> bool:
    p = plain_reading(g)
    return p is not None and abs(int(g.verdict) - p) == 3


def absurd_pair(g) -> dict | None:
    """P7: a young big leaguer with a poor record valued like a proven regular because of years of control.
    Returns the pair when found (validator reports; the memo explains)."""
    if g.kind != "trade":
        return None
    sides = [(g.gets, g.gives), (g.gives, g.gets)]
    for mine, other in sides:
        for y in mine:
            if y.kind != "mlb" or y.state.age > 25 or len(y.proj) < 4:
                continue
            lw = printed_war(y.state.past[0]) if y.state.past else None
            if lw is None or lw > 0.5:
                continue
            for p in other:
                if p.kind != "mlb":
                    continue
                pw = printed_war(p.state.past[0]) if p.state.past else None
                if pw is not None and pw >= 3.0 and y.value >= 0.8 * p.value:
                    return {"young": y, "proven": p}
    return None


def absurd_line(g) -> str | None:
    pr = absurd_pair(g)
    if not pr:
        return None
    y = pr["young"]
    return (f"Why a {int(y.state.age)}-year-old with a thin record counts for so much: "
            f"{len(y.proj)} seasons of control at low pay add up, even on a modest projection.")


def memo(g, consts: dict) -> dict:
    """The front-office memo, built from the Grade alone (sealed: shown after the answer)."""
    pro, con = bullets(g, consts)
    out = {"verdict": VERDICTS[g.verdict], "summary": summary(g, consts), "hinge": hinge_line(g, consts),
           "for": pro, "against": con, "math": math_lines(g)}
    fair = fairness_line(g, consts)
    if fair:
        out["fair"] = fair
    ab = absurd_line(g)
    if ab:
        out["why_young"] = ab
    if is_twist(g):
        out["twist"] = TWIST_LABEL
    if fit_shown(g):
        cells = strip_cells(g, after=True)
        if cells:
            out["club_after"] = {"cells": cells, "line": strip_line(cells)}
    return out


# ================================================================== reports (famous moves, backtest)
FACTOR_SHORT = {"race": "the club's place in the race", "age": "age", "control": "years of control",
                "length": "contract length", "price": "the price", "risk": "risk", "roster": "the roster spot",
                "talent": "the talent changing hands", "need": "the club's needs", "money": "the money"}


def _war(av) -> float:
    return float(sum(av.proj)) if av.proj else 0.0


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def _side(avs) -> str:
    war = sum(_war(av) for av in avs if av.kind == "mlb")
    minors = sum(1 for av in avs if av.kind == "minor")
    named = sum(1 for av in avs if av.kind == "ptbnl")
    parts = [f"{war:.1f} projected WAR"] if any(av.kind == "mlb" for av in avs) else []
    if minors:
        parts.append(_count(minors, "minor leaguer"))
    if named:
        parts.append(_count(named, "player") + " to be named")
    return " + ".join(parts) if parts else "nothing"


def win_value_phrase(club) -> str:
    m = club.multiplier(0)
    when = "now" if club.in_season else "next season"
    p = club.odds_now
    odds = f"{round(p * 100)}%" if 0.005 <= p <= 0.995 else ("under 1%" if p < 0.5 else "over 99%")
    return f"a win {when} worth {m:.1f}x normal to this club (playoff odds {odds})"


def one_line(g) -> str:
    """One line for reports: the numbers behind the verdict and the input that decided it."""
    key = " and ".join(FACTOR_SHORT[k] for k in g.key)
    if g.kind == "trade":
        return (f"Getting {_side(g.gets)}, giving {_side(g.gives)}; {win_value_phrase(g.club)}; "
                f"net {g.net:+.1f} wins after salary and aging. Hinge: {key}.")
    if g.kind == "fa":
        av = g.gets[0]
        yrs = g.extra["years"]
        return (f"Paid like a {g.extra['paid_wins']:.1f}-win player for {_count(yrs, 'year')}; projected "
                f"{_war(av):.1f} WAR over the deal against {g.extra['paid_wins'] * yrs:.1f} paid for; "
                f"{win_value_phrase(g.club)}; net {g.net:+.1f} wins. Hinge: {key}.")
    return (f"About {round(g.extra['stick'] * 100)}% of picks like him stick; expected {g.net:+.2f} wins after "
            f"the roster spot; {win_value_phrase(g.club)}. Hinge: {key}.")


def tag(verdict: int, sign: int) -> str:
    """The four reveal tags (plus 'wash' when the result was too close to call)."""
    return TAGS[(verdict <= 1, sign)]


def did_it(g) -> bool:
    """In real life the club always said yes: every move in the data happened."""
    return True


# ================================================================== checks used by the validator and tests
NUM = re.compile(r"\d+(?:\.\d+)?½?|½")


def numbers_in(s: str) -> list:
    return NUM.findall(s)


def banned_in(s: str) -> str | None:
    low = s.lower()
    for w in BANNED + VERDICT_WORDS:
        if w in low:
            return w
    return None
