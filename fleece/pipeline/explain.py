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

REASON_MAX = 48          # characters: one line at 390 pixels in every look (measured; playtest P6)
FIT_LINES = 1            # lines a reason may take while templates are tried: reason_for tries 1, then 2 (pass 4)


class NoReason(ValueError):
    """No true sentence about the right man fits two lines: the question is left out (pipeline.days counts it)."""


def fits(t: str | None, lines: int | None = None) -> bool:
    """A reason fits its button at 390 px in every look. One line (the first try, and the one preferred): at most
    REASON_MAX characters and no wider than words.LINE_WIDTH_MAX (measured in a browser, pass 3). Two lines (the
    second try, pass 4): its words wrapped at that width take at most two lines (words.reason_lines)."""
    from .words import LINE_WIDTH_MAX, line_width, reason_lines
    lines = FIT_LINES if lines is None else lines
    if not t:
        return False
    if lines <= 1:
        return len(t) <= REASON_MAX and line_width(t) <= LINE_WIDTH_MAX
    return reason_lines(t) <= lines


class _Lines:
    """with _Lines(2): templates are tried as if a reason may take two lines."""

    def __init__(self, n: int):
        self.n = n

    def __enter__(self):
        global FIT_LINES
        self.old, FIT_LINES = FIT_LINES, self.n
        return self

    def __exit__(self, *exc):
        global FIT_LINES
        FIT_LINES = self.old
        return False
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
STRIP_CAPTION = "Against the league"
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


def an(num: str) -> str:
    """'a 1.5' / 'an 8.1' / 'an 11.0': the article a printed number takes when read aloud."""
    t = num.lstrip("-")
    eight = t.startswith("8") or re.match(r"1[18](\.|$)", t)
    return f"{'an' if eight and not num.startswith('-') else 'a'} {num}"


POS_NOUN = {"C": "catcher", "1B": "first baseman", "2B": "second baseman", "3B": "third baseman", "SS": "shortstop",
            "LF": "left fielder", "CF": "centre fielder", "RF": "right fielder", "DH": "designated hitter", "SP": "starter",
            "RP": "reliever", "OF": "outfielder", "IF": "infielder", "P": "pitcher", "H": "hitter",
            "UT": "utility man"}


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
    # a band, never "11th of 26": the number of clubs dates the question (blindness review, 15 December)
    third = (rank - 1) * 3 // max(n, 1)
    return "Payroll: " + ("league's top third" if third == 0 else "league's middle third" if third == 1
                          else "league's bottom third")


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
        return "Free agent after this season" if in_season else "Free agent after next season"
    if in_season:
        return f"Yours: this season + {plural(n - 1, 'more')}"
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
        return "Pay: below market (arbitration)"
    w = pay_wins(av, consts)
    if w is None:
        return "Pay: not on record"
    if w < NEAR_MIN_WINS:
        return "Pay: near the minimum"
    return f"Pay: like {an(w1(w))}-win player ({today_money(w, consts).replace(' million', 'M')} today)"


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


# the Mexican League (code 19) is a Triple-A league: before the answer it is called by its level, never by its
# name (a league name is barred from the public half; pass 5, truth 14: "MEX" on a prospect row)
LEVEL_WORD = {11: "Triple-A", 12: "Double-A", 13: "High-A", 14: "Single-A", 15: "Short-season A",
              16: "Rookie ball", 17: "Rookie ball", 19: "Triple-A"}
LEVEL_SHORT = {11: "AAA", 12: "AA", 13: "A+", 14: "A", 15: "A-", 16: "Rk", 17: "Rk", 19: "AAA"}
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
        if pos == "DH" and not dh_known(g, chart):
            continue
        st = (chart["units"].get("rotation") if pos == "SP" else chart["units"].get("bullpen") if pos == "RP"
              else chart["slots"].get(pos))
        if st is None:
            continue
        out.append({"pos": pos, "band": _band(st), "touched": pos in touched,
                    "soft": bool(st.get("soft")) and _band(st) != "fine"})
    return out


def dh_known(g, chart) -> bool:
    """A designated-hitter cell only once the club's league had already played a season with one: in the
    winter before a league's first DH season the rule may not yet have been adopted on the decision day."""
    from . import roster
    lg = chart.get("league")
    if not lg or chart.get("in_season"):
        return True
    return roster.has_dh(lg, int(g.club.season) - 1)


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
    when = ""          # in season a projection is for the rest of the season (How it works says so)
    slot = e.get("slot") or ""
    cell = slot_cell(slot)
    n = need_story(g)
    mine = e["proj"][0] if e.get("proj") else 0.0
    if way == "added":
        if cell in POS_ORDER[:9] and e.get("string") == 1:
            d = e.get("displaces")
            if d and d.get("printable") and d.get("proj") is not None and float(d["proj"]) < float(mine):
                x = round(float(d["proj"]), 1)
                return Fit(f"Fit: starts at {POS_WORD[cell]} over {an(w1(x))}-WAR projection{when}.",
                           "starts_ahead", cell, x)
            return Fit(f"Fit: starts at {POS_WORD[cell]}.", "starts", cell, None)
        if cell in POS_ORDER[:9]:
            reg = n["before"]["slots"].get(cell)
            if reg and reg.get("value") is not None and float(reg["value"]) > 0:
                x = round(float(reg["value"]), 1)
                return Fit(f"Fit: a backup at {POS_WORD[cell]}, behind {an(w1(x))}-WAR projection{when}.",
                           "backup", cell, x)
            return Fit(f"Fit: a backup at {POS_WORD[cell]}.", "backup", cell, None)
        m = re.fullmatch(r"SP(\d)", slot)
        if m:
            k = int(m.group(1))
            d = e.get("displaces")
            if not in_season and d and d.get("printable") and d.get("proj") is not None:
                x = round(float(d["proj"]), 1)
                return Fit(f"Fit: {ROTATION_WORDS[k]}, bumping {an(w1(x))}-WAR starter.", "rotation", "SP", x)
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
            return Fit(f"Behind him at {POS_WORD[cell]}: a man who comes in this deal.", "out_next", cell, None)
        if nx and nx.get("printable") and nx.get("proj") is not None:
            x = round(float(nx["proj"]), 1)
            return Fit(f"Behind him at {POS_WORD[cell]}: a man projected for {w1(x)} WAR{when}.", "out_next", cell, x)
        if nx is None:
            return Fit(f"Behind him: no one else on the roster has played {POS_WORD[cell]}.", "out_none", cell, None)
        return Fit(f"Behind him at {POS_WORD[cell]}: a man with little big-league time.", "out_next", cell, None)
    m = re.fullmatch(r"SP(\d)", slot)
    if m:
        return Fit(f"Fit: {ROTATION_WORDS[int(m.group(1))]}.", "out_pitcher", "SP", None)
    if re.fullmatch(r"RP\d*", slot):
        k = int(slot[2:] or 9)
        return Fit("Fit: one of your top three relievers." if k <= 3 else "Fit: a middle reliever.",
                   "out_pitcher", "RP", None)
    if cell in ("SP", "RP"):
        return Fit("Fit: an extra arm on your staff.", "out_backup", cell, None)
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
    return {"text": f"Last year's WAR: {w1(x)} for him, {w1(y)} for your man."}


@tpl("talent.mains", "talent", "big leaguers both ways, the main man of each side played last season: both printed "
     "WAR figures (two-sided: says nothing about which way it cuts)")
def _t_mains(D):
    a, b = D.main_in, D.main_out
    if a is None or b is None or a.kind != "mlb" or b.kind != "mlb":
        return None
    x, y = D.last_war(a), D.last_war(b)
    if x is None or y is None:
        return None
    return {"text": f"Last year's WAR: {w1(x)} coming in, {w1(y)} going out."}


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
    return {"text": t} if fits(t) else {"text": f"Ages: {_ages_text(a)} in, {_ages_text(b)} out."}


@tpl("age.fa", "age", "a signing: his age on the card, and the age the deal runs to on the contract block (only his "
     "age when the length reason is also offered: it already says the age the deal runs to)")
def _a_fa(D):
    if D.kind != "fa":
        return None
    st = D.ins[0].state
    yrs = int(D.g.extra["years"])
    if yrs <= 1 or "length" in D.g.chips:
        return {"text": f"He is {int(st.age)}."}
    return {"text": f"He is {int(st.age)}; the deal runs to age {fa_end_age(D.g)}."}


def fa_end_age(g) -> int:
    """The age in the last season of a signing (contract block: 'Ages 31 to 34')."""
    return int(g.gets[0].state.age) + int(g.extra["years"]) - 1


# ---------------------------------------------------------------- control
def _ctrl_text(av, lead: str) -> str | None:
    """'He is a free agent after this season.' / 'Your man: under control for 4 seasons.'"""
    n = control_seasons(av)
    ins = av.state.in_season
    if is_reserve(av):
        return None
    if lead == "He is":
        if n <= 1:
            return f"He is a free agent after {'this' if ins else 'the coming'} season."
        if ins:
            return f"He is yours for this season and {plural(n - 1, 'more')}."
        return f"He is yours for {n} seasons."
    lead = lead[:-3] if lead.endswith(" is") else lead
    if n <= 1:
        return f"{lead}: a free agent after {'this' if ins else 'the coming'} season."
    if ins:
        t = f"{lead}: controlled this season and {plural(n - 1, 'more')}."
        return t if fits(t) else f"{lead}: this season and {plural(n - 1, 'more')}."
    return f"{lead}: under control for {n} seasons."


def _ctrl_first(av, leads):
    """The first of the leads whose sentence fits a reason button."""
    for lead in leads:
        t = _ctrl_text(av, lead)
        if t is None:
            return None
        if fits(shorten(t)):
            return {"text": t}
    return None


@tpl("control.in", "control", "the main big leaguer coming in: his seasons of control as on his card")
def _c_in(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    leads = ["He is"] if len(D.ins) == 1 else [f"Your new {noun(a.state.pos)}", "The newcomer", "Your main man"]
    return _ctrl_first(a, leads)


@tpl("control.out", "control", "the main big leaguer going out: his seasons of control as on his card")
def _c_out(D):
    a = D.main_out
    if a is None or a.kind != "mlb":
        return None
    leads = (["The man leaving", "Your man"] if len(D.outs) == 1 else
             [f"The {noun(a.state.pos)} leaving", "The man leaving", "Your main man"])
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
    return {"text": "The reserve clause binds every man here."}


@tpl("control.prospects", "control", "minor leaguers go out (or come in) and the main man on the other side has "
     "at most two seasons of control on his card")
def _c_prospects(D):
    for side, other in (("out", "in"), ("in", "out")):
        mn = D.minors(side)
        big = D.main_in if other == "in" else D.main_out
        if mn and big is not None and big.kind == "mlb" and not is_reserve(big) and control_seasons(big) <= 2:
            n = control_seasons(big)
            span = ("the rest of this season" if big.state.in_season else "one season") if n == 1 else f"{n} seasons"
            if other == "in":
                return {"text": f"Prospects out; he is yours for {span}."}
            return {"text": f"Prospects in; your man had {span} left."}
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
    return f"paid like {an(w1(w))}-win player"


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


@tpl("money.both", "money", "a big leaguer each way with a pay tag: both men's pay as on their cards (two-sided)")
def _m_both(D):
    a, b = D.main_in, D.main_out
    if a is None or b is None or a.kind != "mlb" or b.kind != "mlb":
        return None
    p, q = _pay_phrase(a, D.consts), _pay_phrase(b, D.consts)
    if not p or not q:
        return None
    p, q = p.replace("paid ", ""), q.replace("paid ", "")
    if p == q:
        return {"text": f"Both men are paid {p.replace(' his ', ' their ')}."}
    return {"text": f"Pay: {p} coming in, {q} going out."}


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


RECORD_SLACK = 0.5    # a figure said to come from his record ("points to", "his record says") lies within this of
                      # the range of his three printed seasons; otherwise the sentence names the playing time too


def in_record_range(av, f: float) -> bool:
    """True when f (rounded as printed) lies within RECORD_SLACK of his three printed seasons: a reader can then
    see the figure in his record. Pass 3 check: 'Heise's record (0.3, 0.1, then 0.1 WAR) points to 1.2 WAR' and
    '7.2, 9.8, then 7.9 come to about 6.5' were true of the projection's arithmetic (a rate per full season
    times the playing time it expects) but not of anything on his card."""
    w = _three(av)
    if not w:
        return False
    w = [round(round(x, 1) * 10) for x in w]
    t, sl = round(round(f, 1) * 10), round(RECORD_SLACK * 10)
    return min(w) - sl < t < max(w) + sl              # off by 0.5 or more (in printed tenths): not in it


def thin_record(av) -> bool:
    """Under one full season of playing time over his last three (PA or innings, as on his card)."""
    from . import projection
    try:
        return sum(projection.inputs_from_state(av.state).p) < 1.0
    except Exception:
        return True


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
                    if not fits(t):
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
                 f"Neither prospect leaving has played above {word}.")
        return {"text": t, "side": side}
    return None


@tpl("risk.three", "risk", "the main big leaguer of one side played all three seasons: his printed WAR for each, "
     "oldest first")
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
        t = f"{lead} last three seasons: {w1(w[2])}, {w1(w[1])}, then {w1(w[0])} WAR."
        if not fits(shorten(t)):
            t = f"{lead} last three: {w1(w[2])}, {w1(w[1])}, then {w1(w[0])} WAR."
        return {"text": t, "side": side}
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
            return {"text": f"{lead} had only a cup of coffee last season.", "side": side}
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
                         f"{{}} has not played in the majors for {number_word(n)} seasons.",
                         f"{{}}: no big-league games in {number_word(n)} seasons."]
            elif k == n:
                forms = [f"{{}} played in each of the last {number_word(n)} seasons.",
                         f"{{}}: in the majors each of the last {number_word(n)} seasons.",
                         f"{{}}: in the majors all {number_word(n)} seasons."]
            else:
                forms = [f"{{}} played in the majors in {number_word(k)} of the last {number_word(n)} seasons.",
                         f"{{}} played in {number_word(k)} of the last {number_word(n)} seasons.",
                         f"{{}} played in {number_word(k)} of the last {number_word(n)}."]
            t = next((f.format(l) for f in forms for l in leads if fits(shorten(f.format(l)))), None)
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
    st = _slot_flag(D, f.pos)
    if st and st.get("flag") == "weakness":
        return None                      # never call a weak spot covered
    if not f.other > (a.proj[0] if a.proj else 0.0):
        return None
    return {"text": f"You already have {an(w1(f.other))}-WAR {POS_NOUN.get(f.pos, 'man')} there."}


@tpl("need.ahead", "need", "the main man coming in starts ahead of a man with a printed projection (his fit line)")
def _n_ahead(D):
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(D.g, a, "added")
    if not f or f.kind != "starts_ahead":
        return None
    t = f"He would start at {POS_WORD[f.pos]}, ahead of {an(w1(f.other))}-WAR man."
    return {"text": t if fits(t) else f"He would start, ahead of {an(w1(f.other))}-WAR man."}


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
    return {"text": f"Behind him at {POS_WORD[f.pos]}: {an(w1(f.other))}-WAR man, by projection."}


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
@tpl("price.three", "price", "a signing: the pay in wins (contract block) and his printed WAR the last three seasons "
     "(not when the risk reason is also offered: it quotes his record)")
def _p_three(D):
    if D.kind != "fa" or "risk" in D.g.chips:
        return None
    w = _three(D.ins[0])
    p = float(D.g.extra["paid_wins"])
    if not w:
        return None
    return {"text": f"Paid like {an(w1(p))}-win player; WAR {w1(w[0])}, {w1(w[1])}, {w1(w[2])}."}


@tpl("price.last", "price", "a signing: the pay in wins and his printed WAR last season (not when the risk reason "
     "is also offered: it quotes his record)")
def _p_last(D):
    if D.kind != "fa" or "risk" in D.g.chips:
        return None
    x = D.last_war(D.ins[0])
    if x is None:
        return None
    return {"text": f"Paid like {an(w1(float(D.g.extra['paid_wins'])))}-win player; {w1(x)} WAR last season."}


@tpl("price.plain", "price", "a signing: the pay in wins on the contract block")
def _p_plain(D):
    if D.kind != "fa":
        return None
    each = " each year" if int(D.g.extra["years"]) > 1 else ""      # a one-year deal has no "each year"
    return {"text": f"He is paid like {an(w1(float(D.g.extra['paid_wins'])))}-win player{each}."}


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
    return {"text": "He must stay on your roster all season."}


@tpl("roster.level", "roster", "a Rule 5 pick with a minor-league record: his highest level, printed on his card")
def _ro_level(D):
    if D.kind != "rule5":
        return None
    a = D.ins[0]
    if a.prospect is None or not prospect_top(a.prospect):
        return None
    return {"text": f"He has to stick in the majors straight from {LEVEL_WORD[prospect_top(a.prospect)]}."}


# ================================================================== who an input is really about (Grade.parts)
# Grade.parts[input] splits that input's effect by man and by roster fit (signed like the effect: positive =
# toward yes; the pieces add up to the input's effect). A sentence about an input is about the pieces that push
# the way the input pushes, biggest first:
#   * one man carries SHARE_ONE (60%) or more of that same-signed total: the sentence is about him alone;
#   * otherwise the top two (or the side, "the two men leaving", when both are on one side);
#   * the roster fit is the biggest piece: the sentence is about the fit, never pinned on a man.
SHARE_ONE = 0.60


@dataclass
class Piece:
    side: str            # "in" | "out" | "fit"
    i: int               # index in g.gets / g.gives
    av: object           # the AssetValue (None for the fit)
    c: float             # his piece of the input's effect (positive = toward yes)
    share: float         # his share of the same-signed total


def drivers(g, f: str) -> list:
    """The pieces of input f that push the way f pushes, biggest first, each with its share."""
    part = (getattr(g, "parts", None) or {}).get(f)
    d = float(g.deltas.get(f, 0.0))
    if not part or abs(d) < 1e-9:
        return []
    items = ([("in", i, g.gets[i], float(x)) for i, x in enumerate(part["gets"])] +
             [("out", i, g.gives[i], float(x)) for i, x in enumerate(part["gives"])] +
             [("fit", 0, None, float(part.get("fit", 0.0)))])
    same = [it for it in items if it[3] * d > 1e-12]
    tot = sum(abs(it[3]) for it in same)
    if tot <= 0:
        return []
    order = {"in": 0, "out": 1, "fit": 2}
    same.sort(key=lambda it: (-abs(it[3]), order[it[0]], it[1]))
    return [Piece(s, i, av, c, abs(c) / tot) for s, i, av, c in same]


def focus(g, f: str) -> dict | None:
    """{"kind": one | two | side | fit, "pieces": [Piece]} (see the rules above), or None when f moved nothing."""
    P = drivers(g, f)
    if not P:
        return None
    top = P[0]
    if top.side == "fit":
        return {"kind": "fit", "pieces": [top]}
    if top.share >= SHARE_ONE or len(P) == 1 or P[1].side == "fit":
        return {"kind": "one", "pieces": [top]}
    a, b = P[0], P[1]
    return {"kind": "side" if a.side == b.side else "two", "pieces": [a, b]}


def top_man(g, f: str):
    """The single biggest same-signed man of input f (a Piece), or None (nothing moved, or the fit is biggest)."""
    F = focus(g, f)
    if not F or F["kind"] == "fit":
        return None
    return F["pieces"][0]


def full_war(av) -> float:
    """A big leaguer's projected WAR for a full first season (the rest of this season scaled up in season; the
    yardstick grade.talent_level() averages)."""
    from . import projection
    left = 1.0 - projection.inputs_from_state(av.state).frac
    if left >= 0.1:
        return float(av.proj[0]) / left
    return float(av.proj[1]) if len(av.proj) > 1 else float(av.proj[0]) / max(left, 0.02)


def face_full_war(av, consts) -> float | None:
    """The same figure with his record taken as it stands (no pull toward the average; aging kept)."""
    from . import projection
    if av.kind != "mlb" or not av.proj:
        return None
    try:
        n = len(av.proj)
        mine = projection.project(av.state, n, consts)
        if abs(mine[0] - av.proj[0]) > 1e-6:
            return None
        face = projection.project(av.state, n, consts, face_value=True)
    except Exception:
        return None
    left = 1.0 - projection.inputs_from_state(av.state).frac
    if left >= 0.1:
        return float(face[0]) / left
    return float(face[1]) if len(face) > 1 else float(face[0]) / max(left, 0.02)


def when_word(av) -> str:
    """'next season' (winter) / 'over a full season' (in season): what full_war() is a projection for."""
    return "over a full season" if av.state.in_season else "next season"


# ---------------------------------------------------------------- naming a man before the answer (his card only)
PROSPECT_NOUN = {"RHP": "pitcher", "LHP": "pitcher", "Pitcher": "pitcher", "Hitter": "hitter"}


def _prospect_pos(ps) -> str:
    if ps.role == "pitcher":
        return {"R": "RHP", "L": "LHP"}.get(ps.throws or "", "Pitcher")
    if ps.position and ps.position != "P":
        return ps.position
    return "Hitter"


def card_noun(av, short: bool = False) -> str | None:
    """What his card says he is: 'centre fielder' / 'CF'; a minor leaguer 'Double-A shortstop' / 'Double-A SS'.
    A level is always written out (pass 5, truth 4: 'The A- LF leaving')."""
    if av.kind == "mlb":
        return av.state.pos if short else noun(av.state.pos)
    if av.kind == "minor" and av.prospect is not None:
        ps = av.prospect
        pos = _prospect_pos(ps)
        what = PROSPECT_NOUN.get(pos) or (pos if short else noun(pos))
        lvl = prospect_level(ps) if ps.era == "stats" else None
        if lvl:
            return f"{LEVEL_WORD[lvl]} {what}"
        return f"{what} prospect" if what in ("pitcher", "hitter") else f"{what} prospect"
    if av.kind == "ptbnl":
        return "player to be named"
    return None


def card_age(av) -> int | None:
    if av.kind == "mlb":
        return int(av.state.age)
    if av.kind == "minor" and av.prospect is not None and av.prospect.age is not None:
        return int(av.prospect.age)
    return None


def _all_names(D, av, side: str) -> list:
    """Every way his card lets us name him (see pub_names), longest first, before any pin."""
    mates = [a for a in (D.ins if side == "in" else D.outs) if a is not av]
    plain, comp = [], []
    for short in (False, True):
        n = card_noun(av, short)
        if not n:
            return []
        clash = [m for m in mates if card_noun(m, short) == n]
        # a card with no stated position ('player'): with another man on his side, his age says which one he is
        # (pass 5, truth 4: 'The player leaving is 21' with two men leaving)
        if not clash and not (n == "player" and mates):
            plain.append(f"your new {n}" if side == "in" else f"the {n} leaving")
            continue
        age = card_age(av)
        if age is None or any(card_age(m) is None or card_age(m) == age for m in clash):
            return []
        plain.append(f"your new {age}-year-old {n}" if side == "in" else f"the {age}-year-old {n} leaving")
        if len(clash) == 1:
            word = "younger" if age < card_age(clash[0]) else "older"
            comp.append(f"the {word} {n} coming in" if side == "in" else f"the {word} {n} leaving")
    out = []
    for x in plain + comp:
        if x not in out:
            out.append(x)
    return out


def label_key(nm: str) -> str:
    """A label as one man's name, whichever template carries it: 'your new CF' and 'new CF' are the same label."""
    nm = nm.lower()
    for lead in ("your new ", "the "):
        if nm.startswith(lead):
            return ("new " + nm[len(lead):]) if lead == "your new " else nm[len(lead):]
    return nm


def _full_label(key: str) -> str:
    return ("your " + key) if key.startswith("new ") else ("the " + key)


def pub_names(D, av, side: str) -> list:
    """Ways to name a man before the answer, longest first, by what is on his card and the side he is on:
    'your new centre fielder' / 'the starter leaving'; with his age when another man on his side shares the
    noun ('the 26-year-old starter leaving'); card abbreviations as the short form ('your new CF'). Lower case
    (the template capitalises). [] when two men on his side cannot be told apart from their cards.
    Pass 5 (truth 4, fan 13): ONE label per man through a question. When the reasons of a question would name a man
    two ways ('The SS leaving' and 'The shortstop leaving'), settle_labels() pins him to one, and this returns it."""
    pins = getattr(D, "pins", None) or {}
    if id(av) in pins:
        return [_full_label(pins[id(av)])]
    return _all_names(D, av, side)


def _note(D, av, nm: str) -> None:
    used = getattr(D, "used", None)
    if used is not None:
        used.setdefault(id(av), set()).add(label_key(nm))


def pub_two(D, pieces: list) -> list:
    """Short labels for two men side by side in one sentence: ['new CF', 'SP leaving'] forms, longest first."""
    out = []
    for short in (False, True, "last"):      # "last": the shortest name each man has ('younger SP leaving')
        labs = []
        for p in pieces:
            names = pub_names(D, p.av, p.side)
            if not names:
                return out
            if len(names) == 1:              # pinned (or one name only): the same label every time
                nm = names[0]
            else:
                nm = names[-1] if short == "last" else names[1 if short else 0]
            labs.append(label_key(nm))
        if labs not in out:
            out.append(labs)
    return out


def _pair_forms(D, P, fmt):
    """The first pair sentence fmt(a, b) that fits, with both men's labels noted (one label per man)."""
    for a, b in pub_two(D, P):
        t = fmt(a, b)
        if t and fits(t):
            _note(D, P[0].av, a)
            _note(D, P[1].av, b)
            return {"text": t}
    return None


def side_name(D, side: str, n: int) -> str:
    """'the two men leaving' / 'two of the men you get'."""
    tot = len(D.ins if side == "in" else D.outs)
    who = "men you get" if side == "in" else "men leaving"
    if n == tot:
        return f"the {number_word(n)} {who}" if n > 1 else ("the man you get" if side == "in" else "the man leaving")
    return f"{number_word(n)} of the {who}"


def _fit_first(forms):
    """The first sentence that fits one line of a reason button as it stands (the man-by-man templates are never
    passed through shorten(): its 'The newcomer' would no longer say which man)."""
    for t in forms:
        if t and fits(t):
            return {"text": t}
    return None


def _named_forms(D, p, *fmts) -> dict | None:
    """Each fmt(label) -> sentence, tried with each public name of the man in piece p: the full name with every
    form first, then the card abbreviation. The label used is noted (settle_labels)."""
    for nm in pub_names(D, p.av, p.side):
        for fmt in fmts:
            t = fmt(_cap(nm))
            if t and fits(t):
                _note(D, p.av, nm)
                return {"text": t}
    return None


# ---------------------------------------------------------------- the trade reasons, man by man
def _short_career_same_man(D, av) -> bool:
    """The talent and the risk input are both about this big leaguer, and his whole career is at most his last
    three seasons: his three WAR figures and his career total would be the same fact twice, so the risk reason
    says how short his record is and the talent reason gives last season."""
    if "risk" not in D.g.chips or "talent" not in D.g.chips or av.kind != "mlb":
        return False
    r, t = top_man(D.g, "risk"), top_man(D.g, "talent")
    return r is not None and t is not None and r.av is av and t.av is av and int(av.state.mlb_seasons) <= 3


def _risk_same_man(D, av) -> bool:
    """The risk reason on this question quotes this man's last three seasons (the talent reason must then say
    another fact: his career)."""
    if "risk" not in D.g.chips:
        return False
    t = top_man(D.g, "risk")
    return t is not None and t.av is av and av.kind == "mlb" and bool(_three(av)) and not _short_career_same_man(D, av)


def _risk_thin_same_man(D, av) -> bool:
    """The risk reason on this question is about this big leaguer and says how short his record is (t.risk.thin:
    his seasons in the majors, his first season, a cup of coffee): the talent reason must then not state his
    length of service again ('-0.3 WAR in 1 season' beside 'has 1 season in the majors'; 'no big-league seasons
    yet' beside 'is in his first big-league season': 15 December check)."""
    if "risk" not in D.g.chips or av.kind != "mlb":
        return False
    t = top_man(D.g, "risk")
    return t is not None and t.av is av and (not _three(av) or _short_career_same_man(D, av))


def _risk_coffee_same_man(D, av) -> bool:
    """The risk reason on this question is about this big leaguer and says he had a cup of coffee last season (pass 5,
    truth 11: 'a cup of coffee last year' beside '0.4 WAR last season' is one short season told twice)."""
    if "risk" not in D.g.chips or av.kind != "mlb":
        return False
    t = top_man(D.g, "risk")
    st = av.state
    return (t is not None and t.av is av and bool(st.past) and st.past[0].played and is_coffee(st.past[0], st.kind)
            and not _three(av))


def _now_war(av) -> str | None:
    """His WAR this season so far, as the first row of his card prints it (in season, when he has played), else
    None."""
    if av.kind != "mlb":
        return None
    r = _card_row(av, "now")
    if r and r.get("played") and r.get("war") is not None:
        return w1(r["war"])
    return None


@tpl("t.talent.one", "talent", "one man carries 60%+ of the talent input (Grade.parts), a big leaguer who played last "
     "season: his printed WAR last season (not used when the risk reason is about the same man)")
def _tt_one(D):
    F = focus(D.g, "talent") if D.kind == "trade" else None
    if not F or F["kind"] != "one":
        return None
    p = F["pieces"][0]
    if p.av.kind != "mlb":
        return None
    now = _now_war(p.av)
    if now is not None:          # in season the card's first row is this season so far: quote that row (pass 5)
        return _named_forms(D, p, lambda who: f"{who} has {now} WAR so far this season.",
                            lambda who: f"{who}: {now} WAR so far this season.", lambda who: f"{who}: {now} WAR this season.")
    if D.last_war(p.av) is None or _risk_same_man(D, p.av) or _risk_coffee_same_man(D, p.av):
        return None
    x = w1(D.last_war(p.av))
    return _named_forms(D, p, lambda who: f"{who} had {x} WAR last season.", lambda who: f"{who}: {x} WAR last year.")


@tpl("t.talent.career", "talent", "one man carries 60%+ of the talent input, a big leaguer: his career WAR and big-league "
     "seasons as on his card (the form used when the risk reason is about him)")
def _tt_career(D):
    F = focus(D.g, "talent") if D.kind == "trade" else None
    if not F or F["kind"] != "one":
        return None
    p = F["pieces"][0]
    if p.av.kind != "mlb" or _now_war(p.av) is not None:
        return None
    if not (_risk_same_man(D, p.av) or _risk_coffee_same_man(D, p.av)) and D.last_war(p.av) is not None:
        return None
    if _risk_thin_same_man(D, p.av):
        return None
    st = p.av.state
    if st.career_war is None or int(st.mlb_seasons) < 1:
        return None
    cw, n = w1(st.career_war), int(st.mlb_seasons)
    return _named_forms(D, p, lambda who: f"{who}: {cw} WAR over his {plural(n, 'season')} so far.")


@tpl("t.talent.prospect", "talent", "one man carries 60%+ of the talent input, a minor leaguer: his scout's band")
def _tt_prospect(D):
    F = focus(D.g, "talent") if D.kind == "trade" else None
    if not F or F["kind"] != "one" or F["pieces"][0].av.kind != "minor" or F["pieces"][0].av.prospect is None:
        return None
    p = F["pieces"][0]
    band = prospect_band(p.av, D.consts)
    return _named_forms(D, p, lambda who: f"{who} is rated {band}.", lambda who: f"{who}: {band}.")


@tpl("t.talent.two", "talent", "no man carries 60% of the talent input: the top two (big leaguers who played last "
     "season), each one's printed WAR last season; when the risk reason quotes one of them, their career WAR, or "
     "(a career of three seasons or fewer) the other man's last season alone")
def _tt_two(D):
    F = focus(D.g, "talent") if D.kind == "trade" else None
    if not F or F["kind"] not in ("two", "side"):
        return None
    P = F["pieces"]
    if any(p.av.kind != "mlb" for p in P):
        return None
    nows = [_now_war(p.av) for p in P]
    if all(x is not None for x in nows):        # in season: the row each card shows first (pass 5)
        if F["kind"] == "side" and len(D.ins if P[0].side == "in" else D.outs) == 2:
            who = side_name(D, P[0].side, 2)
            return _fit_first([f"{_cap(who)}: {nows[0]} and {nows[1]} WAR so far this season."])
        return _pair_forms(D, P, lambda a, b: f"WAR this season: {a} {nows[0]}, {b} {nows[1]}.")
    if any(D.last_war(p.av) is None for p in P):
        return None
    if any(_risk_same_man(D, p.av) or _risk_thin_same_man(D, p.av) for p in P):
        # the risk reason quotes one of these men's last season (or his length of service): give the two men's
        # career totals instead, unless one man's career is only the seasons the risk reason prints
        if any(p.av.state.career_war is None or int(p.av.state.mlb_seasons) <= 3 for p in P):
            # the other of the two men, his last season: still a fact about a man who carries the input
            o = next((p for p in P if not (_risk_same_man(D, p.av) or _risk_thin_same_man(D, p.av))), None)
            if o is None:
                return None
            x = w1(D.last_war(o.av))
            return _named_forms(D, o, lambda who: f"{who} had {x} WAR last season.",
                                lambda who: f"{who}: {x} WAR last year.")
        cs = [w1(p.av.state.career_war) for p in P]
        return _pair_forms(D, P, lambda a, b: f"Career WAR: {a} {cs[0]}, {b} {cs[1]}.")
    xs = [w1(D.last_war(p.av)) for p in P]
    if F["kind"] == "side":
        who = side_name(D, P[0].side, 2)
        if len(D.ins if P[0].side == "in" else D.outs) == 2:
            return _fit_first([f"{_cap(who)}: {xs[0]} and {xs[1]} WAR last season."])
    return _pair_forms(D, P, lambda a, b: f"WAR last year: {a} {xs[0]}, {b} {xs[1]}.")


@tpl("t.risk.three", "risk", "the man carrying the most of the risk input (Grade.parts) played all of his last three "
     "seasons: his printed WAR for each, oldest to newest in the short form (said the same way for a down year, a "
     "big year or a steady record); not when those three are his whole career and the talent reason is about him")
def _tr_three(D):
    p = top_man(D.g, "risk") if D.kind == "trade" else None
    if p is None or p.av.kind != "mlb":
        return None
    w = _three(p.av)
    if not w or _short_career_same_man(D, p.av):
        return None
    a, b, c = (w1(x) for x in w)
    return _named_forms(D, p, lambda who: f"{who}: {a} WAR after {b} and {c}.",
                        lambda who: f"{who}: {c}, {b}, then {a} WAR.")


@tpl("t.risk.thin", "risk", "the man carrying the most of the risk input is a big leaguer with at most two seasons in "
     "the majors (card), or had a cup of coffee last season, or missed one of the last three (card: 'not in the "
     "majors'; 'no games last year' only when that season is the one missed); or he played all of the last three, "
     "they are his whole career and the talent reason is about him too (then: how many seasons he has)")
def _tr_thin(D):
    p = top_man(D.g, "risk") if D.kind == "trade" else None
    if p is None or p.av.kind != "mlb":
        return None
    st = p.av.state
    n = int(st.mlb_seasons)
    if _three(p.av):
        if not _short_career_same_man(D, p.av):
            return None
        return _named_forms(D, p, lambda who: f"{who} has {plural(n, 'season')} in the majors.")
    if st.past and st.past[0].played and is_coffee(st.past[0], st.kind):
        return _named_forms(D, p, lambda who: f"{who} had a cup of coffee last season.",
                            lambda who: f"{who}: a cup of coffee last year.",
                            lambda who: f"{who} had a cup of coffee.")
    if n == 0:
        return _named_forms(D, p, lambda who: f"{who} is in his first big-league season.")
    if n <= 2:
        return _named_forms(D, p, lambda who: f"{who} has {plural(n, 'season')} in the majors.")
    k = sum(1 for ln in st.past if ln.played)
    m = len(st.past)
    forms = [lambda who: f"{who} played in {number_word(k)} of the last {number_word(m)} seasons."]
    if st.past and not st.past[0].played:
        forms += [lambda who: f"{who}: no big-league games last season.", lambda who: f"{who}: no games last year."]
    return _named_forms(D, p, *forms)


@tpl("t.risk.prospect", "risk", "the man carrying the most of the risk input is a minor leaguer: his scout's band, or "
     "(when the talent reason already gives his band) the highest level printed on his card, when above his level now")
def _tr_prospect(D):
    p = top_man(D.g, "risk") if D.kind == "trade" else None
    if p is None or p.av.kind != "minor" or p.av.prospect is None:
        return None
    talent = top_man(D.g, "talent") if "talent" in D.g.chips else None
    if talent is None or talent.av is not p.av:
        band = prospect_band(p.av, D.consts)
        return _named_forms(D, p, lambda who: f"{who} is rated {band}.", lambda who: f"{who}: {band}.")
    t = prospect_top(p.av.prospect)
    if not t or t == prospect_level(p.av.prospect):
        return None
    return _named_forms(D, p, lambda who: f"{who} has played as high as {LEVEL_WORD[t]}.")


@tpl("t.age.one", "age", "one man carries 60%+ of the age input: his age on his card (never named by his age)")
def _ta_one(D):
    F = focus(D.g, "age") if D.kind == "trade" else None
    if not F or F["kind"] != "one":
        return None
    p = F["pieces"][0]
    age = card_age(p.av)
    if age is None:
        return None
    # a name that already carries his age ('the 23-year-old starter leaving') would say it twice
    names = [nm for nm in pub_names(D, p.av, p.side) if "-year-old" not in nm]
    for nm in names:
        t = f"{_cap(nm)} is {age}."
        if fits(t):
            _note(D, p.av, nm)
            return {"text": t}
    return None


@tpl("t.age.two", "age", "no man carries 60% of the age input and the top two are on different sides: the ages on the "
     "cards, each side (every man's age is in the list, the two who carry it among them)")
def _ta_two(D):
    F = focus(D.g, "age") if D.kind == "trade" else None
    if not F or F["kind"] != "two":
        return None
    for name in ("age.younger", "age.older", "age.lists"):
        r = TEMPLATES[name].when(D)
        if r and fits(shorten(r["text"])):
            return r
    return None


@tpl("t.age.side", "age", "no man carries 60% of the age input and the top two are on one side: their ages on the cards")
def _ta_side(D):
    F = focus(D.g, "age") if D.kind == "trade" else None
    if not F or F["kind"] != "side":
        return None
    P = F["pieces"]
    ages = [card_age(p.av) for p in P]
    if any(a is None for a in ages):
        return None
    ages = sorted(ages)
    who = side_name(D, P[0].side, 2)
    return _fit_first([f"{_cap(who)} are {ages[0]} and {ages[1]}."])


@tpl("t.control.one", "control", "one man carries 60%+ of the control input (outside the reserve clause): his seasons "
     "of control as on his card")
def _tc_one(D):
    F = focus(D.g, "control") if D.kind == "trade" else None
    if not F or F["kind"] != "one" or F["pieces"][0].av.kind != "mlb" or is_reserve(F["pieces"][0].av):
        return None
    p = F["pieces"][0]
    n = control_seasons(p.av)
    ins = p.av.state.in_season
    if n <= 1:
        when = "this season" if ins else "next season"
        return _named_forms(D, p, lambda who: f"{who} is a free agent after {when}.",
                            lambda who: f"{who}: a free agent after {when}.")
    if ins:
        return _named_forms(D, p, lambda who: f"{who}: this season and {plural(n - 1, 'more')}.")
    return _named_forms(D, p, lambda who: f"{who} is yours for {n} seasons.",
                        lambda who: f"{who}: yours for {n} seasons.")


@tpl("t.control.two", "control", "no man carries 60% of the control input: the top two big leaguers' seasons of "
     "control as on their cards")
def _tc_two(D):
    F = focus(D.g, "control") if D.kind == "trade" else None
    if not F or F["kind"] not in ("two", "side"):
        return None
    P = F["pieces"]
    if any(p.av.kind != "mlb" or is_reserve(p.av) for p in P) or P[0].av.state.in_season:
        return None
    ns = [control_seasons(p.av) for p in P]
    return _pair_forms(D, P, lambda a, b: f"Seasons of control: {a} {ns[0]}, {b} {ns[1]}.")


@tpl("t.money.one", "money", "the man carrying the most of the money input: his pay as on his card (when his card "
     "says 'not on record', the second of the two men carrying it)")
def _tm_one(D):
    F = focus(D.g, "money") if D.kind == "trade" else None
    if not F or F["kind"] == "fit":
        return None
    # the top man; when his pay is not on record, the second man of a pair
    for p in F["pieces"]:
        if p.av.kind == "minor":
            # no pay is printed on a minor leaguer's card: say only what the card shows (pass 5, truth 5)
            r = _named_forms(D, p, lambda who: f"{who} has no big-league pay yet.",
                             lambda who: f"{who}: no big-league pay yet.")
        elif p.av.kind == "mlb" and _pay_phrase(p.av, D.consts):
            ph = _pay_phrase(p.av, D.consts)
            short = {"paid near the minimum": "minimum pay", "paid below his market": "below-market pay"}.get(
                ph, ph.replace("paid like", "pay like"))
            r = _named_forms(D, p, lambda who: f"{who} is {ph}.", lambda who: f"{who}: {ph}.",
                             lambda who: f"{who}: {short}.")
        else:
            continue                      # his pay is not on record: the next man of the pair
        # his pay is on record: the sentence is about him or about no one at this line limit (pass 4 check: a
        # one-line sentence about the second man beat a two-line sentence about the top man)
        return r
    return None


@tpl("t.talent.top", "talent", "no sentence about the top two fits: the man carrying the most of the talent input: "
     "his printed WAR last season (unless the risk reason is about him), else his career WAR and seasons, else 'no "
     "big-league seasons' (card: 0 seasons); a minor leaguer his scout's band")
def _tt_top(D):
    p = top_man(D.g, "talent") if D.kind == "trade" else None
    if p is None:
        return None
    if p.av.kind == "minor" and p.av.prospect is not None:
        band = prospect_band(p.av, D.consts)
        return _named_forms(D, p, lambda who: f"{who} is rated {band}.", lambda who: f"{who}: {band}.")
    if p.av.kind != "mlb":
        return None
    st = p.av.state
    forms = []
    now = _now_war(p.av)
    if now is not None:          # in season: the card's first row (pass 5)
        forms.append(lambda who: f"{who} has {now} WAR so far this season.")
        forms.append(lambda who: f"{who}: {now} WAR so far this season.")
        forms.append(lambda who: f"{who}: {now} WAR this season.")
    elif D.last_war(p.av) is not None and not _risk_same_man(D, p.av) and not _risk_coffee_same_man(D, p.av):
        x = w1(D.last_war(p.av))
        forms.append(lambda who: f"{who} had {x} WAR last season.")
        forms.append(lambda who: f"{who}: {x} WAR last year.")
    if _risk_thin_same_man(D, p.av):
        pass                              # his length of service is the risk reason's fact
    elif int(st.mlb_seasons) >= 1 and st.career_war is not None:
        cw, n = w1(st.career_war), int(st.mlb_seasons)
        forms.append(lambda who: f"{who}: {cw} WAR over his {plural(n, 'season')} so far.")
    if int(st.mlb_seasons) == 0 and not _risk_thin_same_man(D, p.av):
        forms.append(lambda who: f"{who} has no big-league seasons behind him.")
        forms.append(lambda who: f"{who}: no big-league seasons yet.")
    return _named_forms(D, p, *forms) if forms else None


def _card_row(av, which: str = "last") -> dict | None:
    """A big leaguer's stat row exactly as his card prints it (cards._line): 'last' season or 'now' (this season so
    far, in season). None when the card has no such row."""
    from . import cards
    st = av.state
    if which == "now":
        if not (st.in_season and st.current is not None):
            return None
        return cards._line("This season so far", st.current, st.kind)
    if not st.past:
        return None
    return cards._line("Last season", st.past[0], st.kind)


@tpl("t.talent.card", "talent", "pass 4: the man carrying the most of the talent input is a big leaguer the same-fact "
     "guards leave bare (no last-season WAR to quote, or his record and service are the risk reason's facts): "
     "another fact printed on his card, the first that holds: his WAR this season so far (in season); his OPS+ "
     "or ERA+ last season; his plate appearances or innings last season; his career WAR (no count of seasons, so "
     "it never repeats a length of service)")
def _tt_card(D):
    p = top_man(D.g, "talent") if D.kind == "trade" else None
    if p is None or p.av.kind != "mlb":
        return None
    st = p.av.state
    forms = []
    now = _card_row(p.av, "now")
    if now and now.get("played") and now.get("war") is not None:
        x = w1(now["war"])
        forms += [lambda who: f"{who}: {x} WAR so far this season.", lambda who: f"{who}: {x} WAR this season."]
    last = _card_row(p.av, "last")
    if last and last.get("played") and not _risk_same_man(D, p.av):
        lab = "OPS+" if st.kind == "H" else "ERA+"
        if last.get("rate") is not None:
            r = int(last["rate"])
            forms += [lambda who: f"{who} had {an(str(r))} {lab} last season.", lambda who: f"{who}: {r} {lab} last year."]
        if last.get("pt"):
            pt = last["pt"]
            if st.kind == "H":
                forms += [lambda who: f"{who} had {pt} plate appearances last season.", lambda who: f"{who}: {pt} PA last year."]
            else:
                forms += [lambda who: f"{who} threw {pt} innings last season.", lambda who: f"{who}: {pt} innings last year."]
    if st.career_war is not None and int(st.mlb_seasons) >= 1 and not _risk_same_man(D, p.av):
        cw = w1(round(float(st.career_war), 1) + 0.0)
        forms += [lambda who: f"{who}: {cw} WAR in his career.", lambda who: f"{who}: career WAR {cw}."]
    return _named_forms(D, p, *forms) if forms else None


def prospect_perf(ps, pitcher: bool) -> str | None:
    """'hit 30% better than his league last season': his latest minor-league line with real playing time, as the
    headline of his card prints it (pipeline.cards uses this one function)."""
    from . import prospects
    cands = []
    if ps.current is not None and getattr(ps, "todate_ok", False) and ps.current.games > 0:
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
        when = " so far" if now else (" last season" if sl.seasons_ago == 1 else f" {number_word(sl.seasons_ago)} seasons ago")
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


@tpl("t.risk.prospect_line", "risk", "pass 4: the man carrying the most of the risk input is a minor leaguer whose band "
     "the talent reason already gives and who has played no higher than his level now: how he did against his "
     "league in his latest real line, as the headline of his card prints it")
def _tr_prospect_line(D):
    p = top_man(D.g, "risk") if D.kind == "trade" else None
    if p is None or p.av.kind != "minor" or p.av.prospect is None or p.av.prospect.era != "stats":
        return None
    ps = p.av.prospect
    perf = prospect_perf(ps, ps.role == "pitcher")
    if not perf:
        return None
    if perf.startswith(("hitting", "allowing")):
        perf = "is " + perf
    return _named_forms(D, p, lambda who: f"{who} {perf}.")


def key_man_has_record(g) -> bool:
    """The man the key sentence is about shows a record on his card (pass 4, 3c: a soft preference when the scored
    five are chosen): a big leaguer with a season played among the lines his card prints, or a minor leaguer whose
    card says how he did against his league. True when no man carries the key (the race, the roster)."""
    k = g.key[0]
    if g.kind == "trade":
        p = top_man(g, k)
        if p is None:
            return True
        av = p.av
    else:
        av = g.gets[0]
    if av.kind == "mlb":
        st = av.state
        now = st.in_season and st.current is not None and getattr(st.current, "played", False)
        return bool(now or any(getattr(ln, "played", False) for ln in st.past))
    if av.kind == "minor" and av.prospect is not None and av.prospect.era == "stats":
        return prospect_perf(av.prospect, av.prospect.role == "pitcher") is not None
    return False


@tpl("t.age.top", "age", "no sentence about the top two fits: the age of the man carrying the most of the age input")
def _ta_top(D):
    p = top_man(D.g, "age") if D.kind == "trade" else None
    if p is None or card_age(p.av) is None:
        return None
    age = card_age(p.av)
    return _named_forms(D, p, lambda who: None if "-year-old" in who else f"{who} is {age}.")


@tpl("t.control.top", "control", "no sentence about the top two fits: the seasons of control of the man carrying the "
     "most of the control input, as on his card")
def _tc_top(D):
    p = top_man(D.g, "control") if D.kind == "trade" else None
    if p is None or p.av.kind != "mlb" or is_reserve(p.av):
        return None
    n = control_seasons(p.av)
    ins = p.av.state.in_season
    if n <= 1:
        when = "this season" if ins else "next season"
        return _named_forms(D, p, lambda who: f"{who} is a free agent after {when}.",
                            lambda who: f"{who}: a free agent after {when}.")
    if ins:
        return _named_forms(D, p, lambda who: f"{who}: this season and {plural(n - 1, 'more')}.")
    return _named_forms(D, p, lambda who: f"{who} is yours for {n} seasons.",
                        lambda who: f"{who}: yours for {n} seasons.")


TRADE_ORDER = {
    "talent": ("t.talent.two", "t.talent.one", "t.talent.career", "t.talent.prospect", "t.talent.top", "t.talent.card"),
    "risk": ("t.risk.three", "t.risk.thin", "t.risk.prospect", "t.risk.prospect_line"),
    "age": ("t.age.one", "t.age.two", "t.age.side", "t.age.top"),
    "control": ("control.reserve", "t.control.one", "t.control.two", "t.control.top"),
    "money": ("t.money.one",),
}
DRIVER_TEMPLATES = frozenset(n for v in TRADE_ORDER.values() for n in v) | {
    "race.standings", "race.last", "race.new"} | {n for n in ()}


# ================================================================== which template, in which order
ORDER = {
    "talent": ("talent.pair", "talent.mains", "talent.best_in", "talent.best_out", "talent.band_in", "talent.band_out",
               "talent.main_in", "talent.main_out", "talent.prospect_in", "talent.prospect_out", "talent.count"),
    "age": ("age.fa", "age.younger", "age.older", "age.his", "age.theirs", "age.lists"),
    "control": ("control.reserve", "control.prospects", "control.pair", "control.in", "control.out"),
    "money": ("money.both", "money.in", "money.out", "money.all_low_out", "money.all_low_in"),
    "risk": ("risk.spike", "risk.dip", "risk.prospects_low", "risk.coffee", "risk.thin", "risk.three",
             "risk.played", "risk.no_mlb"),
    "race": ("race.standings", "race.last", "race.new"),
    "need": ("need.weak_fill", "need.strong_block", "need.ahead", "need.hole_out", "need.strong_out", "need.fit_in",
             "need.strip"),
    "price": ("price.last", "price.three", "price.plain"),
    "length": ("length.years",),
    "roster": ("roster.rule", "roster.level"),
}


def _coin(D, f: str) -> str:
    """A fixed coin per question and input ('in' or 'out'), from the decision's id: which side a one-sided
    sentence starts from when the input's own direction must not choose it (that would give the answer away:
    the 15 December review found 'You get the deal's best player' meant yes 88% of the time)."""
    import hashlib
    h = hashlib.sha256(f"{D.g.kind}/{D.g.extra.get('tid')}/{D.g.team}/{f}".encode()).digest()
    return "in" if h[0] % 2 == 0 else "out"


def _side_of_push(D, f: str) -> str:
    """Which side's facts to start from. For talent and money a fixed coin (see _coin): two-sided sentences
    come first anyway, and a one-sided one must not reveal the direction. For the rest: the side that drove
    the input, read from its sign and the shape of the deal."""
    d = D.g.deltas.get(f, 0.0)
    if f in ("talent", "money"):
        return _coin(D, f)
    if f == "control":
        return "in" if d > 0 else "out"
    if f == "age":
        return "in" if d > 0 else "out"
    if f == "risk":
        return "out" if d > 0 else "in"
    return "in"


def _ordered(D, f: str) -> list:
    """The templates of input f in the order that best describes what moved it in this deal."""
    names = list(ORDER.get(f, ()))
    if D.kind == "trade" and f in TRADE_ORDER:
        # the man (or men) the input is really about (Grade.parts). Pass 4: the older side-based templates are
        # retired as a fallback; they are used only when no man moved the input (focus is None: then every
        # sentence is about the right man). No true sentence about him in two lines: NoReason, and the question
        # is left out and counted (pipeline.days).
        if focus(D.g, f) is not None:
            return list(TRADE_ORDER[f])
        return [n for n in names if n not in TRADE_ORDER[f]]
    side = _side_of_push(D, f)
    if D.kind == "trade" and f in ("talent", "control", "money"):
        two = [n for n in names if n in ("talent.pair", "talent.mains", "money.both")]
        first = [n for n in names if n not in two and (n.endswith("_" + side) or n.endswith("." + side))]
        names = two + first + [n for n in names if n not in first and n not in two]
    if D.kind == "trade" and f == "risk":
        # a side's prospects first when that side holds them and the push points there
        if D.minors(side):
            names = ["risk.prospects_low"] + [n for n in names if n != "risk.prospects_low"]
    return names


SHORTER = (
    (re.compile(r" last season"), " last year"),
    (re.compile(r"\bThe man you give up\b"), "The man leaving"),
    (re.compile(r"\bThe ([a-z]+(?: [a-z]+)?) you give up\b"), r"The \1 leaving"),
    (re.compile(r"\bThe departing ([a-z]+(?: [a-z]+)?)'s\b"), r"The \1 leaving:"),
    (re.compile(r"\bYour departing man's\b"), "The man leaving:"),
    (re.compile(r"\bYour new ([a-z]+(?: [a-z]+)?)'s\b"), "The newcomer's"),
    (re.compile(r"\bYour new (?:" + "|".join(sorted({re.escape(v) for v in POS_NOUN.values()}, key=len, reverse=True))
                + r")\b"), "The newcomer"),
    (re.compile(r" coming in, "), " in, "),
    (re.compile(r" going out\."), " out."),
    (re.compile(r", by projection\."), " (projected)."),
    (re.compile(r" seasons in the majors\."), " years in the majors."),
    (re.compile(r"^None of the prospects has played above"), "No prospect here has played above"),
    (re.compile(r"\bThe [a-z]+ [a-z]+ leaving\b"), "The man leaving"),
    (re.compile(r" only a cup of coffee"), " a cup of coffee"),
    (re.compile(r"^You already have a (.+) there\.$"), r"You already have a \1."),
)


REASON_SOFT = 42     # shorten down to this when a fixed substitution can; REASON_MAX is the hard limit


def shorten(t: str) -> str:
    """The same sentence in fewer characters, one fixed substitution at a time, until it sits comfortably on
    one line of a button at 390 wide (measured by tests/e2e/render_check.cjs)."""
    for pat, rep in SHORTER:
        if len(t) <= REASON_SOFT:
            break
        t = pat.sub(rep, t)
    return t


def _final(name: str, text: str) -> str:
    return text if name.startswith("t.") else shorten(text)


def _render(D, name: str, lines: int) -> str | None:
    """The template's sentence when it holds and fits `lines` lines, tried as if a reason may take that many."""
    with _Lines(lines):
        facts = TEMPLATES[name].when(D)
        if facts:
            t = _final(name, facts["text"])
            if fits(t):
                return t
    return None


def reason_for(D, f: str) -> tuple:
    """(template id, sentence) for input f in this deal: every template in order at one line first (one line is
    preferred), then every template again at two lines (pass 4: a true sentence about the right man always beats a
    shorter one about the wrong man)."""
    names = _ordered(D, f)
    for lines in (1, REASON_LINES):
        for name in names:
            t = _render(D, name, lines)
            if t:
                return name, t
    raise NoReason(f"no reason template holds for {f} in {D.g.extra.get('tid')}")


REASON_LINES = 2          # words.REASON_LINES_MAX


def settle_labels(D) -> None:
    """One label per man through a question (pass 5, truth 4 and fan 13: 'The SS leaving' beside 'The shortstop
    leaving'). Every reason is drafted; a man named two ways is pinned to the shortest of them (it fit wherever a
    longer one did) and the reasons are drafted again, until no man has two names. A function of the Grade alone,
    so validate.py's check_template settles the same way before it re-renders a reason."""
    D.pins = {}
    for _ in range(6):
        D.used = {}
        for f in D.g.chips:
            try:
                reason_for(D, f)
            except NoReason:
                pass
        two = {k: v for k, v in D.used.items() if len(v) > 1}
        if not two:
            break
        for k, v in two.items():
            # the shortest, and one that does not carry his age when another will do (an age reason must not
            # read 'The 23-year-old starter leaving is 23')
            D.pins[k] = min(v, key=lambda x: ("-year-old" in x, len(x), x))
    D.used = None


def reasons(g, consts: dict) -> list:
    """The reasons offered for a question: [{"f", "text", "tpl", "dir"}], one per chip, in chip order.
    dir is +1 when the input pushed toward yes, -1 toward no, 0 when it did not move."""
    D = Deal(g, consts)
    settle_labels(D)
    out = []
    for f in g.chips:
        name, text = reason_for(D, f)
        d = g.deltas.get(f, 0.0)
        out.append({"f": f, "text": text, "tpl": name, "dir": 1 if d > 1e-9 else -1 if d < -1e-9 else 0})
    return out


def about_right_man(g, tpl_id: str, f: str) -> bool:
    """A trade reason is about the man the input is really about (a driver template, or an input no man moves:
    race, need, an input with no effect). Signings and Rule 5 picks have one man: always True."""
    if g.kind != "trade" or f not in TRADE_ORDER:
        return True
    if focus(g, f) is None:
        return True
    return tpl_id in TRADE_ORDER[f]


def check_template(g, consts: dict, tpl_id: str, text: str) -> str | None:
    """None when the template still holds for this grade and renders exactly `text`; else why not."""
    t = TEMPLATES.get(tpl_id)
    if t is None:
        return f"unknown template {tpl_id}"
    D = Deal(g, consts)
    settle_labels(D)
    # as reason_for tries it: at one line, and at two only when it does not hold or fit at one
    now = _render(D, tpl_id, 1) or _render(D, tpl_id, REASON_LINES)
    if not now:
        return f"template {tpl_id} is not true for this deal"
    if now != text:
        return f"template {tpl_id} now says {now!r}, the file says {text!r}"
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
# Every memo sentence comes from a MEMO TEMPLATE: a function of (Grade, consts) that returns the sentence, or
# None when its claim would not be true for this deal. The claim is tested on the numbers the sentence quotes
# (the ages it lists, the two projections it compares, the pay coming in and going out, the sign of the race
# effect), never on which input happens to be the key. The memo stores each sentence with its template id;
# validate.py re-runs the template on every question (check_memo) on its ordinary run.
PEAK_AGE = 28            # "players improve until about 28": the fitted peaks are 27.4 (RP), 27.7 (SP), 28.4 (H)

PHRASE = {"talent": ("the talent gap", False), "need": ("your roster's needs", True),
          "race": ("your place in the race", False), "control": ("the years of control", True),
          "money": ("the money", False), "age": ("the ages", True), "risk": ("the doubt over the numbers", False),
          "price": ("the price", False), "length": ("the length of the deal", False),
          "roster": ("the roster spot", False)}


def phrase(g, f: str) -> tuple:
    """(words, plural) for an input in 'Take away X' / 'Only X keep(s)'."""
    if f == "age" and len(g.gets) == 1 and not g.gives:
        return "his age", False
    if f == "risk" and g.kind == "rule5":
        return "the chance he does not stick", False
    return PHRASE[f]


def signed(x: float, nd: int = 1) -> str:
    """'+1.6' / '-0.4' / '0.0' (never '-0.0' or '+0.0')."""
    v = round(float(x), nd)
    if v == 0:
        return f"{0.0:.{nd}f}"
    return f"{v:+.{nd}f}"


def tenths(p) -> int | None:
    """A chance as the page prints it, in tenths (0.46 -> 5), or None outside 'about 1 in 10' to 'about 9 in 10'."""
    if p is None or p < 0.05 or p >= 0.95:
        return None
    return int(math.floor(float(p) * 10 + 0.5))


def one_in(p) -> str:
    """0.23 -> 'about 2 in 10': every chance in tenths, one scale for every man (pass 5, truth 6: 'about 1 in 2'
    covered 0.41 to 0.66)."""
    if p is None or p <= 0:
        return "none"
    if p < 0.01:
        return "fewer than 1 in 100"
    if p < 0.05:
        return "fewer than 1 in 20"
    if p >= 0.95:
        return "nearly all"           # not "about 10 in 10"
    return f"about {tenths(p)} in 10"


def odds_pct(p) -> str:
    """A club's playoff odds, said one way everywhere after the answer (the stance line, the race sentence, the
    memo points; pass 5, fan 13: 'under 3%' in one line and 'under 5%' in the next)."""
    p = float(p)
    if p < 0.01:
        return "under 1%"
    if p > 0.99:
        return "over 99%"
    return f"about {round(p * 100)}%"


def pulls_against(g, f: str) -> bool:
    """The input pushes against the verdict's own side (it is what holds a yes back, or a no back)."""
    d = g.deltas.get(f, 0.0)
    return (g.verdict <= 1 and d < 0) or (g.verdict >= 2 and d > 0)


MEMO: dict = {}


def mtpl(id_, note=""):
    def deco(fn):
        fn.note = note
        MEMO[id_] = fn
        return fn
    return deco


def _first(g, consts, ids):
    for i in ids:
        t = MEMO[i](g, consts)
        if t:
            return i, t
    return None, None


def check_memo(g, consts: dict, tpl_id: str, text: str) -> str | None:
    """None when memo template `tpl_id` still holds for this grade and renders exactly `text`."""
    fn = MEMO.get(tpl_id)
    if fn is None:
        return f"unknown memo template {tpl_id}"
    t = fn(g, consts)
    if not t:
        return f"memo template {tpl_id} is not true for this deal"
    if t != text:
        return f"memo template {tpl_id} now says {t!r}, the file says {text!r}"
    return None


# ---------------------------------------------------------------- facts the memo compares
def _per_season(av, whole: bool = False) -> float:
    """Projected WAR a season: over the first three seasons of control, or (a signing) over the whole deal,
    so it agrees with the memo's 'over the deal' line."""
    n = max(1, len(av.proj) if whole else min(3, len(av.proj)))
    return float(sum(av.proj[:n])) / n


def _ps(D, av) -> float:
    return _per_season(av, whole=D.kind == "fa")


def _mean(xs) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _pay(D, side: str) -> float:
    return float(sum(sum(x.cost[:len(x.proj)]) for x in D.mlb(side)))


def _ctrl_n(D, side: str) -> int:
    return sum(len(x.proj) for x in D.mlb(side) if not is_reserve(x))


def _who_in(D) -> str:
    return "He" if len(D.ins) == 1 else "Your main man"


def _sit_text(c) -> str | None:
    if c.in_season and c.sit is not None:
        s = c.sit
        gap = (f"{games(s.div_margin)} up" if s.div_place == 1 and s.div_margin > 0 else
               "tied for first" if s.div_place == 1 else f"{games(s.div_margin)} back")
        return f"You were {gap} with {s.games_left} to play"
    if c.last is not None:
        return f"Coming off {c.last['w']}-{c.last['l']}"
    return None


def race_effect(g) -> str | None:
    """How the race moved this deal, from the club's win value this season and the sign of the race input:
    'more+adds' (a win now counted extra and the deal adds wins now), 'more+costs', 'less+adds', 'less+costs'.
    The race input is net minus net with every win worth the same, so with this season's win value above 1 a
    positive input means the deal adds wins this season, and so on. None when the win value is ordinary."""
    d = g.deltas.get("race", 0.0)
    m = g.club.multiplier(0)
    if abs(d) < 1e-9 or abs(m - 1.0) < 0.05:
        return None
    more = m > 1.0
    adds = (d > 0) == more
    return f"{'more' if more else 'less'}+{'adds' if adds else 'costs'}"


def _face(av, consts) -> float | None:
    """His projection for the first season on his record at face value (no pull toward the average), and
    None when it cannot be compared with the grade's own figure."""
    if av.kind != "mlb" or not av.proj:
        return None
    from . import projection
    try:
        n = len(av.proj)
        mine = projection.project(av.state, n, consts)
        if abs(mine[0] - av.proj[0]) > 1e-6:
            return None
        return projection.project(av.state, n, consts, face_value=True)[0]
    except Exception:
        return None


def _risk_pick(g, consts):
    """The man whose record the 'records drift' sentence should be about: on the side the risk input points
    to, the big leaguer whose face-value figure and the grade's figure differ most in the right direction.
    Returns (av, side, face, proj) or None."""
    D = Deal(g, consts)
    d = g.deltas.get("risk", 0.0)
    best = None
    for side in ("in", "out"):
        for av in D.mlb(side):
            f = _face(av, consts)
            if f is None:
                continue
            gap = f - av.proj[0]           # > 0: the grade pulls him down from his record
            # risk < 0: what you get is pulled down, or what you give up is pulled up
            ok = (gap > 0 if side == "in" else gap < 0) if d < 0 else (gap < 0 if side == "in" else gap > 0)
            if ok and round(f, 1) != round(av.proj[0], 1) and (best is None or abs(gap) > abs(best[2] - best[3])):
                best = (av, side, f, av.proj[0])
    return best


def _risk_text(g, consts, lead_in: str = "His", short: bool = False) -> str | None:
    """'Allowing for his age, Smith's record says 2.0 WAR next season; the projection, which also shades every
    record toward average, says 1.6'. Three quantities keep three names everywhere (pass 3, 3c): 'his recent
    seasons' (weighted, no aging: the price), 'allowing for his age, his record says' (aging, no pull toward the
    average), 'the projection' (both). The short form (the reveal's summary) drops the 'which also shades ...'."""
    p = _risk_pick(g, consts)
    if not p:
        return None
    av, side, face, proj = p
    nm = mname(g, av)
    if g.kind == "trade" and side == "out":
        nm = mname(g, av)
    when = "next season" if not av.state.in_season else "the rest of this season"
    # the figure is a rate times the playing time the projection expects: name the playing time whenever the
    # figure is not plainly in his printed seasons
    allow = "Allowing for his age" if in_record_range(av, face) else "Allowing for his age and the playing time he can expect"
    if short:
        return f"{allow}, {_poss(nm)} record says {w1(face)} WAR {when}; the projection says {w1(proj)}"
    return (f"{allow}, {_poss(nm)} record says {w1(face)} WAR {when}; the projection, which also "
            f"shades every record toward average, says {w1(proj)}")


def _prospect_odds(D, side: str):
    mn = [a for a in D.minors(side) if a.rating is not None]
    if not mn:
        return None
    best = max(mn, key=lambda a: a.rating.war6)
    p = float(best.rating.p_reach)
    who = ("Your prospect" if len(mn) == 1 else "Your best prospect") if side == "in" else \
        ("The prospect you give up" if len(mn) == 1 else "The best prospect you give up")
    return f"{who} had odds of {one_in(p)} of reaching the majors, by his record"


def _minor_level(av) -> str | None:
    """'Double-A' for a minor leaguer whose card names a level (the age switch's yardstick), else None."""
    if av.kind != "minor" or av.prospect is None:
        return None
    lv = prospect_level(av.prospect) if av.prospect.era == "stats" else None
    return LEVEL_WORD.get(lv) if lv else None


def _age_lists(D):
    return D.ages("in"), D.ages("out")


# ---------------------------------------------------------------- summary: the fact behind the key
def crosses(g, k: str) -> bool:
    """Switching input k off carries the call across the line between yes and no (Grade.what_if)."""
    return k in g.hinges and (int(g.verdict) <= 1) != (int(g.what_if[k]) <= 1)


def tail_kind(g, k: str) -> str:
    """Which ending the key's sentence takes (pass 4, 3c): 'decides' (switching it off crosses yes and no),
    'strength' (it only moves the strength on the same side: Walk away to Lean no), 'against' (it pulls against the
    call), 'biggest' (switching it off changes nothing)."""
    if k in g.hinges:
        if pulls_against(g, k):
            return "against"
        return "decides" if crosses(g, k) else "strength"
    return "biggest"


def _tail(g, k: str, short: bool = False) -> str:
    t = tail_kind(g, k)
    if short and t == "strength":
        return f"that makes it a {VERDICTS[g.verdict]}, not a {VERDICTS[g.what_if[k]]}"
    if short and t == "against":
        return f"that keeps it from being a {VERDICTS[g.what_if[k]]}"
    if t == "against":
        # it pulls against the call: without it the call would be stronger, so say which call it keeps away
        # (a bare 'holds it back' read as the reason for a no; 15 December check)
        return f"that is what keeps this from being a {VERDICTS[g.what_if[k]]}"
    if t == "decides":
        return "that decides it"
    if t == "strength":
        return f"that is what makes this a {VERDICTS[g.verdict]}, not a {VERDICTS[g.what_if[k]]}"
    return "that is the biggest point against the call" if pulls_against(g, k) else "that is the biggest reason"


def argues_against(g, k: str) -> bool:
    """The key's sentence, read alone, argues against the call: its ending is 'keeps this from being' or 'the
    biggest point against the call'."""
    t = tail_kind(g, k)
    return t == "against" or (t == "biggest" and pulls_against(g, k))


def _with_tail(g, k, fact, alts=()):
    """The key's sentence with its ending. The fact is tried first, then each shorter wording in `alts`, each with
    the long ending and then the short one. Only when none fits may the ending be left off, and never when the
    key pulls against the call: a lone sentence would then argue for the other side (pass 4 check: 17 scored
    summaries); the next template in the chain is tried instead (the generic line always carries its ending)."""
    facts = [f for f in (fact, *alts) if f]
    if not facts:
        return None
    for f in facts:
        for short in (False, True):
            s = f"{f}; {_tail(g, k, short)}."
            if len(s) <= SUMMARY_MAX:
                return s
    if argues_against(g, k):
        return None
    return fact + "." if fact and len(fact) < SUMMARY_MAX else None


@mtpl("sum.age.trade", "trade: ages on both sides; 'younger' when the mean age coming in is lower and the age "
      "input pushed toward yes, 'older' when higher and toward no")
def _s_age_trade(g, consts):
    D = Deal(g, consts)
    ai, ao = _age_lists(D)
    d = g.deltas.get("age", 0.0)
    if D.kind != "trade" or not ai or not ao:
        return None
    mi, mo = _mean(ai), _mean(ao)
    if mi < mo and d > 0:
        return _with_tail(g, "age", f"You get younger, {_ages_text(ai)} for {_ages_text(ao)}")
    if mi > mo and d < 0:
        return _with_tail(g, "age", f"You get older, {_ages_text(ai)} for {_ages_text(ao)}")
    return None


@mtpl("sum.age.one", "one man coming (signing or pick): under about 28 and the age input pushed toward yes "
      "(still improving), or over it and toward no (declining)")
def _s_age_one(g, consts):
    D = Deal(g, consts)
    if D.kind == "trade" or len(D.ins) != 1:
        return None
    a = D.ins[0]
    age = a.prospect.age if (a.kind != "mlb" and a.prospect is not None) else a.state.age
    if age is None:
        return None
    age = int(age)
    d = g.deltas.get("age", 0.0)
    lvl = _minor_level(a)
    nm = mname(g, a)
    if lvl:          # a minor leaguer's age switch makes him the usual age for his level
        return _with_tail(g, "age", f"At {age}, {nm} is {'old' if d < 0 else 'young'} for {lvl}") if abs(d) > 1e-9 else None
    if age < PEAK_AGE and d > 0:
        return _with_tail(g, "age", f"At {age}, {nm} is still improving")
    if age > PEAK_AGE and d < 0:
        if D.kind == "fa" and int(g.extra["years"]) > 1:
            return _with_tail(g, "age", f"At {age}, {nm} is past his prime, and the deal runs to age {fa_end_age(g)}")
        return _with_tail(g, "age", f"At {age}, {nm} is past his prime")
    if D.kind == "rule5" and d < 0 and age + (len(a.proj) or 6) - 1 > PEAK_AGE:     # the pick is valued over six seasons
        return _with_tail(g, "age", f"{nm} is {age}: the years a pick takes to pay off run past the usual peak near {PEAK_AGE}")
    return None


@mtpl("sum.talent.best_in", "the main man coming in is a big leaguer projected for more WAR a season than any "
      "other big leaguer in the deal, and the talent input pushed toward yes")
def _s_talent_in(g, consts):
    D = Deal(g, consts)
    a = D.main_in
    if g.deltas.get("talent", 0.0) <= 0 or a is None or a.kind != "mlb":
        return None
    x = _ps(D, a)
    if any(_ps(D, o) >= x for o in D.mlb("in") + D.mlb("out") if o is not a):
        return None
    return _with_tail(g, "talent", f"The best player in the deal comes to you: {w1(x)} projected WAR a season")


@mtpl("sum.talent.best_out", "the main man going out is projected for more WAR a season than any other big "
      "leaguer in the deal, and the talent input pushed toward no")
def _s_talent_out(g, consts):
    D = Deal(g, consts)
    b = D.main_out
    if g.deltas.get("talent", 0.0) >= 0 or b is None or b.kind != "mlb":
        return None
    y = _ps(D, b)
    if any(_ps(D, o) >= y for o in D.mlb("in") + D.mlb("out") if o is not b):
        return None
    return _with_tail(g, "talent", f"You give up the best player in the deal: {w1(y)} projected WAR a season")


@mtpl("sum.talent.totals", "big leaguers both ways; the side with more projected WAR a season (as printed) is "
      "the side the talent input favours")
def _s_talent_tot(g, consts):
    D = Deal(g, consts)
    if D.kind != "trade" or not D.mlb("in") or not D.mlb("out"):
        return None
    ti = round(sum(_ps(D, a) for a in D.mlb("in")), 1)
    to = round(sum(_ps(D, a) for a in D.mlb("out")), 1)
    d = g.deltas.get("talent", 0.0)
    if (d > 0 and ti > to) or (d < 0 and ti < to):
        return _with_tail(g, "talent", f"By projection you get {w1(ti)} WAR a season and give up {w1(to)}")
    return None


@mtpl("sum.talent.prospect", "the talent input points to the side holding the best-rated prospect in the deal")
def _s_talent_pros(g, consts):
    D = Deal(g, consts)
    d = g.deltas.get("talent", 0.0)
    side = "in" if d > 0 else "out"
    r = _band_side(D, side)
    if not r or D.mlb("in") and D.mlb("out"):
        return None
    band = r["text"].split(": ")[-1].rstrip(".")
    return _with_tail(g, "talent", (f"You get the best-rated prospect in the deal ({band})" if side == "in" else
                                    f"You give up the best-rated prospect in the deal ({band})"))


@mtpl("sum.money", "pay in wins over the seasons each side is controlled: more coming in than going out and the "
      "money input pushed toward no, or less and toward yes")
def _s_money(g, consts):
    D = Deal(g, consts)
    a, b = _pay(D, "in"), _pay(D, "out")
    d = g.deltas.get("money", 0.0)
    if round(a, 1) == round(b, 1):
        return None
    if d < 0 and a > b:
        return _with_tail(g, "money", f"You take on more pay than you shed: {a:.1f} wins of pay coming in, {b:.1f} going out")
    if d > 0 and b > a:
        return _with_tail(g, "money", f"You shed more pay than you take on: {b:.1f} wins of pay going out, {a:.1f} coming in")
    return None


@mtpl("sum.control.both", "a trade with big leaguers both ways outside the reserve era: more seasons of control "
      "coming in and the control input pushed toward yes, or fewer and toward no")
def _s_ctrl_both(g, consts):
    D = Deal(g, consts)
    ni, no = _ctrl_n(D, "in"), _ctrl_n(D, "out")
    d = g.deltas.get("control", 0.0)
    if D.kind != "trade" or not ni or not no or ni == no:
        return None
    if (ni > no) == (d > 0):
        return _with_tail(g, "control", f"{_cap(number_word(ni)) if ni <= 10 else ni} season{'s' if ni != 1 else ''} of control coming in, {no} going out")
    return None


@mtpl("sum.control.prospects", "prospects go one way for a big leaguer with few seasons of control, and the "
      "control input points against the side getting the big leaguer")
def _s_ctrl_pros(g, consts):
    D = Deal(g, consts)
    d = g.deltas.get("control", 0.0)
    a, b = D.main_in, D.main_out
    if d < 0 and D.minors("out") and not D.minors("in") and a is not None and a.kind == "mlb" and not is_reserve(a):
        return _with_tail(g, "control", f"{_cap(number_word(len(a.proj)))} season{'s' if len(a.proj) != 1 else ''} of him, for prospects you would control for years")
    if d > 0 and D.minors("in") and not D.minors("out") and b is not None and b.kind == "mlb" and not is_reserve(b):
        return _with_tail(g, "control", f"Prospects you would control for years, for {plural(len(b.proj), 'season')} of your man")
    return None


@mtpl("sum.risk.rule5", "a Rule 5 pick")
def _s_risk_r5(g, consts):
    if g.kind != "rule5":
        return None
    return f"A pick costs almost nothing; the question is whether he sticks ({round(g.extra['stick'] * 100)}% of picks like him do)."


@mtpl("sum.risk.prospects", "the risk input points against the side getting prospects: his rated chance of "
      "reaching the majors")
def _s_risk_pros(g, consts):
    D = Deal(g, consts)
    d = g.deltas.get("risk", 0.0)
    if D.kind == "rule5":
        return None
    t = _prospect_odds(D, "in") if d < 0 else _prospect_odds(D, "out")
    return _with_tail(g, "risk", t) if t else None


@mtpl("sum.risk.record", "a big leaguer on the side the risk input points to whose record at face value and the "
      "projection differ (as printed, to the tenth) in that direction")
def _s_risk_rec(g, consts):
    if g.kind == "rule5":
        return None
    return _with_tail(g, "risk", _risk_text(g, consts, short=True))


@mtpl("sum.race", "the club's win value this season and the sign of the race input agree with the words "
      "(see race_effect)")
def _s_race(g, consts):
    e = race_effect(g)
    lead = _sit_text(g.club)
    if not e or not lead:
        return None
    when = "now" if g.club.in_season else "next season"
    more, adds = e.split("+")
    w = "counted for more than usual" if more == "more" else "counted for little"
    tail = f"this deal adds wins {when}" if adds == "adds" else f"this deal gives up wins {when}"
    return _with_tail(g, "race", f"{lead}: a win {when} {w}, and {tail}")


@mtpl("sum.need.weak", "need is the key or a hinge; the main man coming in starts at a spot flagged weak")
def _s_need_weak(g, consts):
    if "need" not in g.key and "need" not in g.hinges:
        return None
    D = Deal(g, consts)
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(g, a, "added")
    if not f or f.kind not in ("starts", "starts_ahead") or not f.pos:
        return None
    st = _slot_flag(D, f.pos)
    if not st or st.get("flag") != "weakness" or st.get("held"):
        return None
    return _with_tail(g, "need", f"He fills a weak spot at {POS_WORD[f.pos]}")


@mtpl("sum.need.ahead", "need is the key or a hinge; the main man coming in starts ahead of a man with a lower "
      "printed projection")
def _s_need_ahead(g, consts):
    if "need" not in g.key and "need" not in g.hinges:
        return None
    D = Deal(g, consts)
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(g, a, "added")
    if not f or f.kind != "starts_ahead":
        return None
    return _with_tail(g, "need", f"He would start at {POS_WORD[f.pos]}, ahead of {an(w1(f.other))}-WAR man")


@mtpl("sum.need.backup", "need is the key or a hinge; the main man coming in would back up a man projected higher, "
      "at a spot not flagged weak")
def _s_need_backup(g, consts):
    if "need" not in g.key and "need" not in g.hinges:
        return None
    D = Deal(g, consts)
    a = D.main_in
    if a is None or a.kind != "mlb":
        return None
    f = fit_line(g, a, "added")
    if not f or f.kind != "backup" or f.other is None or not f.other > (a.proj[0] if a.proj else 0):
        return None
    st = _slot_flag(D, f.pos)
    if st and st.get("flag") == "weakness":
        return None
    return _with_tail(g, "need", f"He would back up a better man at {POS_WORD[f.pos]} ({w1(f.other)} WAR projected)")


@mtpl("sum.need.out", "need is the key or a hinge; the main man going out leaves a printed next man up")
def _s_need_out(g, consts):
    if "need" not in g.key and "need" not in g.hinges:
        return None
    D = Deal(g, consts)
    b = D.main_out
    if b is None or b.kind != "mlb":
        return None
    f = fit_line(g, b, "removed")
    if not f or f.kind != "out_next" or f.other is None:
        return None
    return _with_tail(g, "need", f"A {w1(f.other)}-WAR man would step in behind him")


def price_face(g, consts):
    """(paid wins, his first-season WAR on his record at face value, no aging): the two numbers the price
    input compares (a one-year deal at this salary for a typical club)."""
    av = g.gets[0]
    from . import projection
    try:
        face = projection.project(av.state, 1, consts, neutral_age=True, face_value=True)[0]
    except Exception:
        return None
    return float(g.extra["paid_wins"]), float(face)


def price_words(paid: float, face: float, seasons: list | None = None) -> str:
    """The price sentence (pass 4, 3c: the shortest true wording, 22 words at most). `face` is his rate as it
    stands, no aging and no pull toward average, times the playing time the projection expects for one season
    (price_face): a per-season win figure, so it is said as the kind of player he plays like, never as an average
    of his seasons. `seasons` are the WAR figures printed on his card for past seasons he played. The short form
    ("on his record as it stands") is used only when the figure lies within them; otherwise the playing time is
    said, because then it is the playing time that moves the figure off his card (pass 4 check: day 81 "plays like
    a 3.8-win one" beside 4.5, 5.2 and 6.6 on the card)."""
    xs = [round(float(x) * 10) for x in (seasons or []) if x is not None]
    if xs and min(xs) <= round(face * 10) <= max(xs):
        return f"Paid like {an(w1(paid))}-win player; on his record as it stands, he plays like {an(w1(face))}-win one"
    return (f"Paid like {an(w1(paid))}-win player; on his record, in the playing time he can expect, he plays like "
            f"{an(w1(face))}-win one")


@mtpl("sum.price", "a signing: his record at face value is worth more than the pay and the price input pushed "
      "toward yes, or less and toward no")
def _s_price(g, consts):
    if g.kind != "fa":
        return None
    pf = price_face(g, consts)
    d = g.deltas.get("price", 0.0)
    if not pf:
        return None
    p, x = pf
    if round(x, 1) == round(p, 1) or (x > p) != (d > 0):
        return None
    return _with_tail(g, "price", price_words(p, x, last_wars(g.gets[0].state)))


@mtpl("sum.length", "a signing of two or more years: the sign of the length input says whether the years after "
      "the first add more than they cost")
def _s_length(g, consts):
    if g.kind != "fa":
        return None
    yrs = int(g.extra["years"])
    d = g.deltas.get("length", 0.0)
    if yrs < 2 or abs(d) < 1e-9:
        return None
    if d < 0:
        return _with_tail(g, "length", f"{_cap(number_word(yrs))} years, to age {fa_end_age(g)}: the years after the first cost more than they add")
    return _with_tail(g, "length", f"{_cap(number_word(yrs))} years, to age {fa_end_age(g)}: the years after the first add more than they cost")


@mtpl("sum.roster", "a Rule 5 pick")
def _s_roster(g, consts):
    if g.kind != "rule5":
        return None
    return "A pick costs almost nothing; the roster spot is all you risk."


GENERIC = {"talent": ("The talent changing hands", False), "need": ("Where the players fit on your roster", False),
           "race": ("Your place in the race", False), "control": ("The years of control", True),
           "money": ("The money", False), "age": ("The ages", True), "risk": ("How far to trust the records", False),
           "price": ("The price", False), "length": ("The length of the deal", False),
           "roster": ("The roster spot", False)}


@mtpl("sum.r5.race", "a Rule 5 pick whose key is the race: the club's playoff odds (the input is the key by "
      "construction, however small)")
def _s_r5_race(g, consts):
    if g.kind != "rule5" or g.key[0] != "race":
        return None
    return _with_tail(g, "race", f"Your place in the race ({_odds_words(g.club)} playoff odds) tips this pick, if only just")


@mtpl("sum.generic", "the key input named in plain words (no number, no direction); for a signing or a pick the "
      "man's name")
def _s_generic(g, consts):
    k = g.key[0]
    words, pl = GENERIC[k]
    if g.kind != "trade" and k == "risk":
        words = f"How far to trust {_poss(mname(g, g.gets[0]))} record"
    t = tail_kind(g, k)
    if t == "against":
        verb = f"{'keep' if pl else 'keeps'} this from being a {VERDICTS[g.what_if[k]]}"
    elif t == "decides":
        verb = "decide it" if pl else "decides it"
    elif t == "strength":
        verb = f"{'make' if pl else 'makes'} this a {VERDICTS[g.verdict]}, not a {VERDICTS[g.what_if[k]]}"
    else:
        verb = ("are" if pl else "is") + (" the biggest point against the call" if pulls_against(g, k) else " the biggest reason")
    return f"{words} {verb}."


SUMMARY_ORDER = {
    "age": ("sum.age.trade", "sum.age.one"),
    "talent": ("sum.talent.best_in", "sum.talent.best_out", "sum.talent.totals", "sum.talent.prospect"),
    "money": ("sum.money",),
    "control": ("sum.control.both", "sum.control.prospects"),
    "risk": ("sum.risk.rule5", "sum.risk.prospects", "sum.risk.record"),
    "race": ("sum.t.race", "sum.race", "sum.r5.race"),
    "need": ("sum.need.weak", "sum.need.ahead", "sum.need.backup", "sum.need.out"),
    "price": ("sum.price",),
    "length": ("sum.length",),
    "roster": ("sum.roster",),
}


def summary_line(g, consts: dict) -> tuple:
    """(template id, the ONE sentence a baseball person would say): the fact behind the key input, about the man
    (or men, or club) the key is really about. Trades read Grade.parts (story()); the generic line is the last
    resort and is counted by the day builder."""
    if g.kind == "trade":
        return _first(g, consts, (f"sum.t.{g.key[0]}", "sum.t.named", "sum.generic"))
    tid, t = _first(g, consts, SUMMARY_ORDER.get(g.key[0], ()) + ("sum.generic",))
    return tid, t


def summary(g, consts: dict) -> str:
    return summary_line(g, consts)[1]


# ---------------------------------------------------------------- the hinge
@mtpl("hinge.take", "the key is a hinge and pulls toward the verdict: the what-if verdict without it")
def _h_take(g, consts):
    k = g.key[0]
    if k not in g.hinges or pulls_against(g, k):
        return None
    return f"Take away {phrase(g, k)[0]} and this is a {VERDICTS[g.what_if[k]]}."


@mtpl("hinge.only", "the key is a hinge and pulls against the verdict: the what-if verdict without it")
def _h_only(g, consts):
    k = g.key[0]
    if k not in g.hinges or not pulls_against(g, k):
        return None
    words, pl = phrase(g, k)
    return f"Only {words} {'keep' if pl else 'keeps'} this from being a {VERDICTS[g.what_if[k]]}."


@mtpl("hinge.none", "no input flips the verdict. The summary just above already names the key and which way it "
      "cuts, so the line says only that (15 December: the old second sentence repeated it and ran the reveal over "
      "90 words)")
def _h_none(g, consts):
    if g.hinges:
        return None
    return "Nothing flips this one on its own."


HINGE_ORDER = ("hinge.if", "hinge.none")


def hinge_line(g, consts: dict) -> str:
    return _first(g, consts, HINGE_ORDER)[1]


def hinge_tpl(g, consts: dict) -> tuple:
    return _first(g, consts, HINGE_ORDER)


# ---------------------------------------------------------------- the case for and against
def _side_ok(g, f, sign_needed: int) -> bool:
    d = g.deltas.get(f, 0.0)
    return (d > 0) == (sign_needed > 0) and abs(d) > 1e-9


@mtpl("b.race", "the race sentence (see race_effect), with the club's playoff odds")
def _b_race(g, consts):
    e = race_effect(g)
    c = g.club
    if not e:
        return None
    p = c.odds_now
    when = "this season" if c.in_season else "the coming season"
    odds = odds_pct(p)
    more, adds = e.split("+")
    if p > 0.9 and more == "more" and adds == "adds":
        return f"You were all but in; what he adds counts in October (playoff odds {odds})."
    w = "counted for more than usual" if more == "more" else "counted for less than usual"
    tail = f"and this deal adds wins {when}" if adds == "adds" else f"and this deal gives up wins {when}"
    return f"Playoff odds {when} {odds}: a win {w}, {tail}."


@mtpl("b.talent.pair", "one big leaguer each way (or one main man each way): the side projected higher is the side "
      "the talent input favours")
def _b_talent_pair(g, consts):
    D = Deal(g, consts)
    a, b = D.main_in, D.main_out
    if a is None or b is None or a.kind != "mlb" or b.kind != "mlb":
        return None
    x, y = _ps(D, a), _ps(D, b)
    d = g.deltas.get("talent", 0.0)
    if round(x, 1) == round(y, 1) or (x > y) != (d > 0):
        return None
    if len(D.mlb("in")) > 1 or len(D.mlb("out")) > 1:
        tx = round(sum(_ps(D, o) for o in D.mlb("in")), 1)
        ty = round(sum(_ps(D, o) for o in D.mlb("out")), 1)
        if (tx > ty) != (d > 0) or tx == ty:
            return None
        return f"Projected WAR a season: {w1(tx)} for the big leaguers in, {w1(ty)} for those out."
    other = "the man you give up" if len(D.outs) == 1 else "your main man leaving"
    return f"{_who_in(D)} projects for {w1(x)} WAR a season; {other}, {w1(y)}."


@mtpl("b.talent.one", "big leaguers on one side only: their projection, on the side the talent input points to")
def _b_talent_one(g, consts):
    D = Deal(g, consts)
    d = g.deltas.get("talent", 0.0)
    if D.mlb("in") and D.mlb("out"):
        return None
    if D.kind == "fa":
        return None
    if d > 0 and D.mlb("in"):
        a = D.main_in
        return f"{_who_in(D)} projects for {w1(_ps(D, a))} WAR a season."
    if d < 0 and D.mlb("out"):
        return f"The man you give up projects for {w1(_ps(D, D.main_out))} WAR a season."
    return None


@mtpl("b.talent.prospect", "the talent input points to the side holding the best-rated prospect in the deal")
def _b_talent_pros(g, consts):
    D = Deal(g, consts)
    d = g.deltas.get("talent", 0.0)
    side = "in" if d > 0 else "out"
    r = _band_side(D, side)
    if not r:
        return None
    band = r["text"].split(": ")[-1].rstrip(".")
    return (f"You get the best-rated prospect in the deal: {band}." if side == "in" else
            f"You give up the best-rated prospect in the deal: {band}.")


@mtpl("b.control.reserve", "every big leaguer in the deal is under the reserve clause")
def _b_ctrl_res(g, consts):
    D = Deal(g, consts)
    if not D.reserve:
        return None
    return "No free agency yet: a club kept a player as long as it wanted him, so youth counts for more."


@mtpl("b.control", "seasons of control of the big leaguers each way: more coming in when the control input pushed "
      "toward yes, fewer when toward no")
def _b_ctrl(g, consts):
    D = Deal(g, consts)
    if D.reserve:
        return None
    a, b = _ctrl_n(D, "in"), _ctrl_n(D, "out")
    d = g.deltas.get("control", 0.0)
    if a == b or (a > b) != (d > 0):
        return None
    mi, mo = len(D.minors("in")), len(D.minors("out"))
    extra = (", plus the prospects you give up" if mo and not mi else ", plus the prospects you get" if mi and not mo
             else "")
    return f"Seasons of control, big leaguers: {a} in, {b} out{extra}."


@mtpl("b.money", "pay in wins at the going rate over the seasons controlled: less coming in than going out when "
      "the money input pushed toward yes, more when toward no")
def _b_money(g, consts):
    D = Deal(g, consts)
    a, b = _pay(D, "in"), _pay(D, "out")
    d = g.deltas.get("money", 0.0)
    if round(a, 1) == round(b, 1) or (b > a) != (d > 0):
        return None
    return f"Pay, in wins at the going rate: {a:.1f} in, {b:.1f} out."


@mtpl("b.age.trade", "ages each way: the younger side (by mean age) is the side the age input favours")
def _b_age_trade(g, consts):
    D = Deal(g, consts)
    if D.kind != "trade":
        return None
    ai, ao = _age_lists(D)
    d = g.deltas.get("age", 0.0)
    if not ai or not ao or _mean(ai) == _mean(ao) or (_mean(ai) < _mean(ao)) != (d > 0):
        return None
    return f"Ages {_ages_text(ai)} in, {_ages_text(ao)} out; players peak near {PEAK_AGE}."


@mtpl("b.age.one", "one man coming: under about 28 when the age input pushed toward yes, over it when toward no")
def _b_age_one(g, consts):
    D = Deal(g, consts)
    if D.kind == "trade" or len(D.ins) != 1:
        return None
    a = D.ins[0]
    age = a.prospect.age if (a.kind != "mlb" and a.prospect is not None) else a.state.age
    if age is None:
        return None
    age, d = int(age), g.deltas.get("age", 0.0)
    lvl = _minor_level(a)
    if lvl:
        if abs(d) < 1e-9:
            return None
        return (f"{mname(g, a)} is {age}, old for {lvl}: the projection expects less of older men at a level." if d < 0 else
                f"{mname(g, a)} is {age}, young for {lvl}: the projection expects more of younger men at a level.")
    nm = mname(g, a)
    if age < PEAK_AGE and d > 0:
        return f"{nm} is {age}: players improve until about {PEAK_AGE}."
    if age > PEAK_AGE and d < 0:
        return f"{nm} is {age}: players decline after about {PEAK_AGE}."
    return None


@mtpl("b.risk.rule5", "a Rule 5 pick: the share of picks like him that stay the season")
def _b_risk_r5(g, consts):
    if g.kind != "rule5":
        return None
    return f"About {round(g.extra['stick'] * 100)}% of picks like him stay the whole season."


@mtpl("b.risk.prospects", "the risk input points against the side getting prospects: the best one's rated odds")
def _b_risk_pros(g, consts):
    D = Deal(g, consts)
    if D.kind == "rule5":
        return None
    d = g.deltas.get("risk", 0.0)
    t = _prospect_odds(D, "in") if d < 0 else _prospect_odds(D, "out")
    return t + "." if t else None


@mtpl("b.risk.record", "as sum.risk.record")
def _b_risk_rec(g, consts):
    if g.kind == "rule5":
        return None
    t = _risk_text(g, consts)
    return t + "." if t else None


@mtpl("b.need", "the roster-fit sentence (need_sentence) when the fit story may be shown")
def _b_need(g, consts):
    return need_sentence(g, consts)


@mtpl("b.price", "a signing: his record at face value against the pay, on the side the price input points to")
def _b_price(g, consts):
    if g.kind != "fa":
        return None
    pf = price_face(g, consts)
    d = g.deltas.get("price", 0.0)
    if not pf:
        return None
    p, x = pf
    if round(x, 1) == round(p, 1) or (x > p) != (d > 0):
        return None
    return price_words(p, x, last_wars(g.gets[0].state)) + "."


@mtpl("b.length", "a signing: one year, or the sign of the length input for the years after the first")
def _b_length(g, consts):
    if g.kind != "fa":
        return None
    yrs = int(g.extra["years"])
    d = g.deltas.get("length", 0.0)
    if yrs < 2:
        return None
    if d < 0:
        return f"{_cap(number_word(yrs))} years, to age {fa_end_age(g)}: the later years cost more than they add."
    return f"{_cap(number_word(yrs))} years, to age {fa_end_age(g)}: the later years add more than they cost."


@mtpl("b.roster", "a Rule 5 pick: the roster rule")
def _b_roster(g, consts):
    if g.kind != "rule5":
        return None
    return "He has to spend the whole season on your big-league roster."


BULLET_ORDER = {
    "race": ("b.t.race", "b.race"), "talent": ("b.talent.pair", "b.talent.one", "b.talent.prospect"),
    "control": ("b.control.reserve", "b.control"), "money": ("b.money",), "age": ("b.age.trade", "b.age.one"),
    "risk": ("b.risk.rule5", "b.risk.prospects", "b.risk.record"), "need": ("b.need",), "price": ("b.price",),
    "length": ("b.length",), "roster": ("b.roster",),
}


def memo_fact(g, f: str, consts: dict) -> str:
    return _first(g, consts, BULLET_ORDER.get(f, ()))[1] or ""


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
        mine = a.proj[0] if a.proj else 0.0
        if f and f.kind in ("starts", "starts_ahead") and f.pos:
            st = _slot_flag(D, f.pos)
            if st and st.get("flag") == "weakness" and not st.get("held"):
                rank = f" ({ordinal(st['rank'])} of {st['of']})" if st.get("rank") else ""
                return f"{mname(g, a)} would start at {POS_WORD[f.pos]}, a weak spot for you{rank}; your hole {size}."
            if f.kind == "starts_ahead":
                return f"{mname(g, a)} would start ahead of {an(w1(f.other))}-WAR man; the roster fit {size}."
        if f and f.kind == "backup" and f.other is not None and f.other > mine:
            if mine >= 1.0:
                return f"{mname(g, a)} would back up {an(w1(f.other))}-WAR man; clubs find at-bats for good players, so it {size}."
            return f"{mname(g, a)} would back up {an(w1(f.other))}-WAR man; the roster fit {size}."
    b = D.main_out
    if b is not None and b.kind == "mlb":
        f = fit_line(g, b, "removed")
        if f and f.kind == "out_next" and f.other is not None:
            return f"{_cap(an(w1(f.other)))}-WAR man steps in behind {mname(g, b)}; the hole he leaves {size}."
    return None


def effect_tag(g, f: str) -> str:
    """What the input does to the call: 'without it: Lean no' when taking it away changes the call, else ''
    (the page then shows no tag: an untagged bullet leaves the call where it is)."""
    w = g.what_if.get(f, g.verdict)
    return f"without it: {VERDICTS[w]}" if w != g.verdict else ""


def bullet_ids(g, f: str) -> tuple:
    if g.kind == "trade" and f in STORY:
        return (f"b.t.{f}",)
    return BULLET_ORDER.get(f, ())


def bullets(g, consts: dict) -> tuple:
    """(for, against): up to two each, biggest first. Each {f, tpl, text, tag, sign}. The key input is NOT here:
    the summary just above says its fact, and the ledger shows its arithmetic (pass 3: words go to the ledger
    first). An input whose numbers cannot be said in a sentence that agrees with its side is left out rather
    than put on the wrong side."""
    ranked = sorted(g.deltas.items(), key=lambda kv: -abs(kv[1]))
    pro, con = [], []
    for f, d in ranked:
        if abs(d) < 0.05 or f == g.key[0]:
            continue
        if f == "need" and not fit_shown(g):
            continue
        tid, text = _first(g, consts, bullet_ids(g, f))
        if not text:
            continue
        item = {"f": f, "tpl": tid, "text": text, "tag": effect_tag(g, f), "sign": "pos" if d > 0 else "neg"}
        (pro if d > 0 else con).append(item)
    return pro[:2], con[:2]


# ================================================================== the memo's stories, man by man (sealed: real names)
SUFFIXES = ("Jr", "Sr", "II", "III", "IV")


@functools.lru_cache(maxsize=None)
def _official_last() -> tuple:
    """(Lahman id -> last name, MLB id -> last name): the official last-name columns (Lahman People.nameLast for
    every big leaguer; the Chadwick register's name_last for a minor leaguer, by his MLB id). Pass 5 (truth 2): a
    list of particles cut 'John Vander Wal' to 'Wal'; the record's own column is right for every man."""
    import pandas as pd
    ppl = sources._lahman("People")
    lah = {p: str(n) for p, n in zip(ppl.playerID, ppl.nameLast) if isinstance(p, str) and isinstance(n, str) and n}
    reg = {}
    try:
        from . import prospects
        r = prospects.register()
        r = r[r.mlbam.notna() & (r.name_last.astype(str) != "")]
        reg = {int(m): str(n) for m, n in zip(r.mlbam, r.name_last) if not pd.isna(m)}
    except Exception:
        reg = {}
    return lah, reg


def _clean_parts(name: str) -> list:
    return [p for p in (name or "").split() if p.rstrip(".").rstrip(",") not in SUFFIXES]


def official_last(av) -> str | None:
    """His last name from the official column (see _official_last), or None when the record has none for him or
    it is not the end of the name the reveal prints (then the printed name's last word is used)."""
    a = getattr(av, "asset", av)
    name = getattr(a, "name", None) or ""
    lah, reg = _official_last()
    last = None
    pid = getattr(a, "pid", None)
    if pid and pid in lah:
        last = lah[pid]
    else:
        ident = getattr(a, "identity", None)
        m = getattr(ident, "mlbam", None) if ident is not None else None
        if m is not None:
            try:
                last = reg.get(int(m))
            except (TypeError, ValueError):
                last = None
    if not last:
        return None
    import unicodedata
    plain = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()  # noqa: E731
    parts = _clean_parts(name)
    k = len(last.split())
    if len(parts) <= k:
        return None
    tail = " ".join(parts[-k:]).rstrip(",")
    # the printed spelling of the same words ('Nunez' where the register writes 'Nuñez')
    return tail if plain(tail) == plain(last) else None


def surname(av) -> str:
    """A man's surname for the sealed half. Pass an AssetValue or an Asset: his official last name ('John Vander Wal'
    -> 'Vander Wal', 'Paul Lo Duca' -> 'Lo Duca'); with no official column for him, or given a bare string, the
    last word of the printed name, suffixes dropped ('Ken Griffey Jr.' -> 'Griffey')."""
    if not isinstance(av, str):
        o = official_last(av)
        if o:
            return o
        name = getattr(getattr(av, "asset", av), "name", "") or ""
    else:
        name = av
    parts = _clean_parts(name)
    if not parts:
        return name or ""
    return parts[-1].rstrip(",")


def mname(g, av) -> str:
    """A man's name in the sealed half: his surname, or his full name when another man in the deal shares it."""
    if av.kind == "ptbnl" or not av.asset.name or av.asset.name == "PTBNL":
        return "the player to be named"
    s = surname(av)
    others = [o for o in list(g.gets) + list(g.gives) if o is not av and o.asset.name and o.kind != "ptbnl"]
    if any(surname(o) == s for o in others):
        return av.asset.name
    return s


def _poss(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def _pay_word(av, consts) -> str | None:
    """'paid near the minimum' / 'paid below his market' / 'paid like a 1.5-win player'."""
    return _pay_phrase(av, consts)


def _pattern(av) -> str | None:
    """His printed record: 'down' (last season clearly his worst of three), 'big' (clearly his best), 'thin'
    (two seasons or fewer, a cup of coffee, or a missed season), 'steady' (none of these)."""
    st = av.state
    w = _three(av)
    if not w:
        return "thin"
    if int(st.mlb_seasons) <= 2 or (st.past and is_coffee(st.past[0], st.kind)):
        return "thin"
    if w[0] <= min(w[1], w[2]) - 1.0:
        return "down"
    if w[0] >= max(w[1], w[2]) + 1.0:
        return "big"
    return "steady"


def _record_words(g, av) -> str:
    """'Straily's down year (-1.0 WAR after 1.5 and 0.4)' and the like, from his printed seasons."""
    nm = mname(g, av)
    kind = _pattern(av)
    w = _three(av)
    if kind in ("down", "big") and w:
        word = "down year" if kind == "down" else "big year"
        return f"{_poss(nm)} {word} ({w1(w[0])} WAR after {w1(w[1])} and {w1(w[2])})"
    if kind == "steady" and w:
        return f"{_poss(nm)} record ({w1(w[2])}, {w1(w[1])}, then {w1(w[0])} WAR)"
    n = int(av.state.mlb_seasons)
    if n <= 2:
        return f"{_poss(nm)} short record ({plural(n, 'big-league season')})" if n else f"{_poss(nm)} short record (his first season)"
    k = sum(1 for ln in av.state.past if ln.played)
    return f"{_poss(nm)} record ({number_word(k)} of the last three seasons played)"


def _band_words(av, consts) -> str:
    lvl = _minor_level(av)
    b = prospect_band(av, consts)
    return f"{b}, {lvl}" if lvl else b


def _story_talent(g, consts) -> str | None:
    F = focus(g, "talent")
    if not F or F["kind"] == "fit":
        return None
    basis = g.extra.get("talent_basis")
    L = float(g.extra.get("talent_level", grade.REGULAR_WAR))
    P = F["pieces"]
    if len(g.gets) == 1 and len(g.gives) == 1 and g.gets[0].kind == "mlb" and g.gives[0].kind == "mlb":
        # pass 4, 3c: a one-for-one of big leaguers is always a comparison, both projections given; never 'the
        # weakest player in the deal'. Said only when the better man is on the side the input favours.
        a, b = g.gets[0], g.gives[0]
        x, y = full_war(a), full_war(b)
        d = float(g.deltas.get("talent", 0.0))
        if round(x, 1) == round(y, 1) or (x > y) != (d > 0):
            return None
        if x > y:
            return (f"You get the better player: {mname(g, a)}, {w1(x)} WAR projected {when_word(a)}, "
                    f"against {w1(y)} for {mname(g, b)}")
        return (f"You give up the better player: {mname(g, b)}, {w1(y)} WAR projected {when_word(b)}, "
                f"against {w1(x)} for {mname(g, a)}")
    if F["kind"] == "two" and all(p.av.kind == "mlb" for p in P):
        a, b = (P[0], P[1]) if P[0].side == "in" else (P[1], P[0])
        x, y = full_war(a.av), full_war(b.av)
        up = a.c > 0
        if round(x, 1) != round(y, 1) and (x > y) == up:
            if up:
                return (f"You get the better player: {mname(g, a.av)}, {w1(x)} WAR projected {when_word(a.av)}, "
                        f"against {w1(y)} for {mname(g, b.av)}")
            return (f"You give up the better player: {mname(g, b.av)}, {w1(y)} WAR projected {when_word(b.av)}, "
                    f"against {w1(x)} for {mname(g, a.av)}")
    if F["kind"] == "side" and basis == "deal" and all(p.av.kind == "mlb" for p in P):
        better = (P[0].side == "in") == (P[0].c > 0)
        xs = [full_war(p.av) for p in P]
        if all((x > L) == better and round(x, 1) != round(L, 1) for x in xs):
            verb = "You get" if P[0].side == "in" else "You give up"
            return (f"{verb} {mname(g, P[0].av)} and {mname(g, P[1].av)}, projected for {w1(xs[0])} and {w1(xs[1])} "
                    f"WAR {when_word(P[0].av)}, {'above' if better else 'below'} the deal's average of {w1(L)}")
    p = P[0]
    av = p.av
    verb = "You get" if p.side == "in" else "You give up"
    better = (p.side == "in") == (p.c > 0)
    if av.kind == "minor" and av.prospect is not None:
        return (f"{verb} {mname(g, av)}, a {'better' if better else 'lesser'} prospect than most who are traded "
                f"({_band_words(av, consts)})")
    if av.kind != "mlb":
        return None
    x = full_war(av)
    yard, what = (L, "the deal's average of") if basis == "deal" else (grade.REGULAR_WAR, "an average regular's")
    if round(x, 1) == round(yard, 1) or (x > yard) != better:
        return None
    mlbs = [o for o in list(g.gets) + list(g.gives) if o.kind == "mlb"]
    if basis == "deal" and len(mlbs) >= 2:
        others = [full_war(o) for o in mlbs if o is not av]
        who = "big leaguer" if len(mlbs) < len(g.gets) + len(g.gives) else "player"
        if better and x > max(others) and round(x, 1) > round(max(others), 1):
            return f"{verb} the best {who} in the deal: {mname(g, av)}, {w1(x)} WAR projected {when_word(av)}"
        side_avs = g.gets if p.side == "in" else g.gives
        biggest = max(side_avs, key=lambda o: abs(worth_typical(o)) if o.kind == "mlb" else 0.0)
        if (not better and x < min(others) and round(x, 1) < round(min(others), 1) and round(x, 1) < LITTLE_WAR
                and biggest is not av):
            # the man carrying talent is the deal's weakest big leaguer: say what he is in plain words (pass 4);
            # only for a man projected under LITTLE_WAR who is not the biggest line of his side in the table
            # (pass 4 check: "little in Kotchman: 2.7 WAR", the costliest line of the table)
            return f"{verb} little in {mname(g, av)}: {w1(x)} WAR projected {when_word(av)}"
    return (f"{verb} {mname(g, av)}, projected for {w1(x)} WAR {when_word(av)}, "
            f"{'above' if better else 'below'} {what} {w1(yard)}")


LITTLE_WAR = 1.0      # "You get / give up little in X" only below this many WAR over a full season (as printed)


RISK_LEAD = {("out", False): "Do not sell low", ("in", False): "Do not pay for the past",
             ("in", True): "Buy low", ("out", True): "Sell high"}


def _story_risk(g, consts) -> str | None:
    if g.kind == "rule5":
        return None
    p = top_man(g, "risk")
    if p is None:
        return None
    av = p.av
    if av.kind == "minor" and av.rating is not None:
        pr = float(av.rating.p_reach)
        odds = one_in(pr)
        k = tenths(pr)
        # the words follow the odds AS PRINTED (pass 5, truth 6): never two wordings for one printed figure, and
        # never "no sure thing" of a man at 8 in 10 or better
        if k is None:
            doubt = "is a long shot" if pr < 0.5 else "is all but sure to arrive"
        elif k <= 4:
            doubt = "may never arrive"
        elif k == 5:
            doubt = "is a coin flip to arrive"
        elif k <= 7:
            doubt = "is no sure thing"
        else:
            doubt = "is a good bet, not a sure one"
        if (p.side == "in") == (p.c < 0):
            return f"{mname(g, av)} {doubt}: {odds} like him reach the majors, by his record"
        was = doubt.replace("is ", "was ", 1).replace("may never", "might never")
        return f"{mname(g, av)} {was}: {odds} like him reach the majors, by his record"
    if av.kind != "mlb":
        return None
    x, f = full_war(av), face_full_war(av, consts)
    if f is None or round(x, 1) == round(f, 1):
        return None
    above = x > f                                   # the projection thinks more of him than his record as it stands
    # piece sign: a man you get pulled down, or a man you give pulled up, pushes toward no
    if above != ((p.side == "in") == (p.c > 0)):
        return None
    nm = mname(g, av)
    kind = _pattern(av)
    w = _three(av)
    trio = f"{w1(w[0])} WAR after {w1(w[1])} and {w1(w[2])}" if w else ""
    # the plain record, oldest season first: a "down year" or "big year" label is kept for the two stories
    # where that pattern is the point (buy or sell low, a career year), never beside a projection it contradicts
    rec = (f"{_poss(nm)} record ({w1(w[2])}, {w1(w[1])}, then {w1(w[0])} WAR)" if w else _record_words(g, av))
    when = when_word(av)
    if above and kind == "down":
        lead = "Do not sell low" if p.side == "out" else "Buy low"
        return f"{lead}: {nm} had a down year ({trio}); the projection still sees {w1(x)} WAR {when}"
    if not above and kind == "big":
        lead = "Do not pay for a career year" if p.side == "in" else "Sell high"
        return f"{lead}: {nm} had {trio}; the projection sees only {w1(x)} WAR {when}"
    # otherwise both numbers, so the reader sees which way the projection leans: his record as it stands (aged
    # a year, no pull toward average) and the projection
    if w and in_record_range(av, f):
        return f"{_cap(rec)} points to {w1(f)} WAR {when} at his age; the projection says {w1(x)}"
    if thin_record(av) or (not w and int(av.state.mlb_seasons) <= 2):
        if w:
            rec = f"{_poss(nm)} record ({w1(w[2])}, {w1(w[1])}, then {w1(w[0])} WAR, in little playing time)"
        return (f"{_cap(rec)} is too thin to read on its own: the projection says {w1(x)} WAR {when}, "
                f"{'more' if above else 'less'} than the record as it stands")
    return (f"{_cap(rec)}, allowing for his age and the playing time he can expect, points to {w1(f)} WAR {when}; "
            f"the projection says {w1(x)}")


def _story_age(g, consts) -> str | None:
    F = focus(g, "age")
    if not F or F["kind"] == "fit":
        return None
    P = F["pieces"]
    if F["kind"] in ("two", "side"):
        ai = [(mname(g, a), card_age(a)) for a in g.gets if card_age(a) is not None]
        ao = [(mname(g, a), card_age(a)) for a in g.gives if card_age(a) is not None]
        if ai and ao:
            mi, mo = _mean([a for _, a in ai]), _mean([a for _, a in ao])
            d = g.deltas.get("age", 0.0)
            if mi != mo and (mi < mo) == (d > 0):
                lst = lambda xs: (join_and([f"{n} ({a})" for n, a in xs]) if len(xs) <= 3 else
                                  ", ".join(f"{n} ({a})" for n, a in xs[:3]) + " and more")
                return f"You get {'younger' if mi < mo else 'older'}: {lst(ai)} for {lst(ao)}"
    if F["kind"] == "side" and all(q.av.kind == "mlb" for q in P):
        side, lowers = P[0].side, (P[0].side == "in") == (P[0].c < 0)
        ages = [card_age(q.av) for q in P]
        ends = [a + len(q.av.proj) - 1 for a, q in zip(ages, P)]
        two = f"{mname(g, P[0].av)} ({ages[0]}) and {mname(g, P[1].av)} ({ages[1]})"
        if not lowers and all(a < PEAK_AGE for a in ages):
            return (f"{two} are still short of the usual peak near {PEAK_AGE}: their best years come to you" if side == "in"
                    else f"You give up {two}, both short of the usual peak near {PEAK_AGE}")
        if lowers and all(e > PEAK_AGE for e in ends):
            return (f"You would hold {two} past the usual peak near {PEAK_AGE}" if side == "in"
                    else f"You move {two} before the decline")
    p = P[0]
    av = p.av
    age = card_age(av)
    if age is None:
        return None
    nm = mname(g, av)
    if av.kind == "minor":
        lvl = _minor_level(av)
        if not lvl:
            return None
        old = (p.side == "in") == (p.c < 0)      # his real age lowers his value: old for his level
        return f"{nm} is {age}, {'old' if old else 'young'} for {lvl}; the projection expects {'less' if old else 'more'} of him"
    if av.kind != "mlb":
        return None
    n = len(av.proj)
    end = age + n - 1
    lowers = (p.side == "in") == (p.c < 0)      # aging lowers his value over the seasons in question
    # under the reserve clause the grade holds a man seven seasons: at 35 or more that runs into his forties, so say
    # "for as long as he plays" rather than an age he would likely never play at (pass 5, truth 5)
    long_old = is_reserve(av) and age >= 35 and n > 1
    if lowers and p.side == "in" and end > PEAK_AGE:
        if long_old:
            return f"{nm} is {age}, and you would hold him for as long as he plays, past the usual peak near {PEAK_AGE}"
        if n > 1:
            return f"{nm} is {age}, and you would hold him to {end}, past the usual peak near {PEAK_AGE}"
        return f"{nm} is {age}, past the usual peak near {PEAK_AGE}" if age > PEAK_AGE else None
    if lowers and p.side == "out" and end > PEAK_AGE:
        if long_old:
            return f"{nm} is {age}: you move him before the decline"
        if n > 1:
            return f"{nm} is {age}: you move him before the decline (his seasons with you would run to {end})"
        return f"{nm} is {age}: you move him past the usual peak near {PEAK_AGE}" if age > PEAK_AGE else None
    # a year short of the peak is at it, as a front office would say (15 December check: "Hulse is 27: you give
    # up the years before his peak near 28" read wrong)
    if not lowers and p.side == "in" and age == PEAK_AGE - 1:
        return f"{nm} is {age}, at the usual peak: his best years come to you"
    if not lowers and p.side == "out" and age == PEAK_AGE - 1:
        return f"{nm} is {age}, at the usual peak: you give up his best years"
    if not lowers and p.side == "in" and age < PEAK_AGE:
        return f"{nm} is {age}, still short of the usual peak near {PEAK_AGE}: his best years come to you"
    if not lowers and p.side == "out" and age < PEAK_AGE:
        return f"{nm} is {age}: you give up the years before his peak near {PEAK_AGE}"
    return None


def _story_control(g, consts) -> str | None:
    F = focus(g, "control")
    if not F or F["kind"] == "fit":
        return None
    P = F["pieces"]
    D = Deal(g, consts)
    if D.reserve:
        p = P[0]
        if p.av.kind != "mlb":
            return None
        nm = mname(g, p.av)
        if p.side == "in":
            return f"No free agency yet: {nm} is yours as long as you want him, so his years count"
        return f"No free agency yet: you give up every season {nm} has left"
    if F["kind"] == "two" and all(p.av.kind == "mlb" for p in P):
        a, b = P
        return (f"Control: {plural(control_seasons(a.av), 'season')} of {mname(g, a.av)}, "
                f"{plural(control_seasons(b.av), 'season')} of {mname(g, b.av)}")
    p = P[0]
    av = p.av
    if av.kind != "mlb":
        return None
    nm = mname(g, av)
    n = control_seasons(av)
    pay = _pay_word(av, consts) or "paid"
    adds = (p.side == "in") == (p.c > 0)        # his real seasons of control add to his value (against two)
    ins = av.state.in_season
    if n <= 1:
        when = "this season" if ins else "the coming season"
        if ins:          # a July rental: the rest of this season, not "one season" (15 December check)
            if p.side == "in":
                return f"{nm} is a free agent after this season: you get him for the rest of it only"
            return f"{nm} is a free agent after this season: you give up only the rest of it"
        if p.side == "in":
            return f"{nm} is a free agent after {when}: you get one season of him"
        return f"{nm} is a free agent after {when}: you give up only one season of him"
    span = f"this season and {plural(n - 1, 'more')}" if ins else plural(n, "season")
    if n >= 3:
        verb = {("in", True): "You get", ("out", True): "You give up", ("in", False): "You take on",
                ("out", False): "You shed"}[(p.side, adds)]
        return f"{verb} {span} of {nm}, {pay}"
    return f"{nm}: {span} of control, {pay}"


def _story_money(g, consts) -> str | None:
    F = focus(g, "money")
    if not F or F["kind"] == "fit":
        return None
    p = F["pieces"][0]
    av = p.av
    nm = mname(g, av)
    verb = "You take on" if p.side == "in" else "You shed"
    if av.kind == "minor":
        return f"{verb} {_poss(nm)} pay, near the minimum for years if he arrives"
    if av.kind != "mlb":
        return None
    n = len(av.proj)
    pay = sum(av.cost[:n]) / n
    x = sum(av.proj[:n]) / n
    # one season: no "a season for 1 season" (pass 5, truth 5)
    a_season = "" if n == 1 else " a season"
    span = ("for the rest of this season" if av.state.in_season else "for his one season") if n == 1 else \
        f"a season for {plural(n, 'season')}"
    if round(x, 1) > round(pay, 1):
        # a bargain (projected above his pay, as printed): say so, then that the pay still counts (pass 4 check:
        # "You take on Abbott's pay, about 2.1 wins a season ..., for 3.8 WAR a season projected; that decides it"
        # read as if the pay were too high)
        act = "taking it on" if p.side == "in" else "shedding it"
        return (f"{nm} earns his pay ({w1(x)} WAR{a_season} projected, for about {w1(pay)} wins), "
                f"but {act} still counts")
    return (f"{verb} {_poss(nm)} pay, about {w1(pay)} wins {span}, "
            f"for {w1(x)} WAR{a_season} projected")


def _odds_words(c) -> str:
    return odds_pct(c.odds_now)


def odds_band(p: float) -> str:
    """The one table of playoff-odds words, used by the race sentence and by 'Your club that day' (reveal.stance),
    so one memo never calls the same odds two things."""
    return "long shots" if p < 0.2 else "favourites" if p >= 0.5 else "in the hunt"


def _story_race(g, consts, short: bool = False) -> str | None:
    """short: the same sentence without the playoff odds in brackets (used only so the summary's ending fits)."""
    e = race_effect(g)
    c = g.club
    if not e:
        return None
    more, adds = e.split("+")
    when = "this season" if c.in_season else "next season"
    p = c.odds_now
    if p > 0.9 and more == "more" and adds == "adds":
        return f"You were all but in; what he adds counts in October (playoff odds {_odds_words(c)})"
    if c.in_season and c.sit is not None:
        lead = _sit_text(c) if short else f"{_sit_text(c)} (playoff odds {_odds_words(c)})"
    else:
        band = odds_band(p)
        # the band word must agree with 'more' or 'less than usual' (a long shot whose wins count for MORE read
        # as a contradiction): where it would not, give the odds alone
        if (band == "long shots" and more == "more") or (band == "in the hunt" and more == "less"):
            lead = f"Your playoff odds for {when} were {_odds_words(c)}"
        elif short:
            lead = f"You were {band} for {when}"
        else:
            lead = f"You were {band} for {when} (playoff odds {_odds_words(c)})"
    # The lead names one season's race (this one in season, the next in winter). When the deal's wins in that
    # season point the other way from the race input over the whole deal (pass 4 check, day 23: "2 games up ...
    # the wins this deal costs you hurt more" on a deal that adds a 2.9-WAR man for the stretch), say both.
    first = first_season_change(g)
    if first is not None and abs(first) >= 0.05 and (first > 0) != (adds == "adds"):
        if more == "more":
            if first > 0:
                return f"{lead}: the deal adds wins {when}, but the wins it gives up later count extra too, and weigh more"
            return f"{lead}: the deal costs wins {when}, but the wins it adds later count extra too, and weigh more"
        if first > 0:
            return f"{lead}: the deal adds wins {when} but gives up more later, and your wins count for less than usual"
        return f"{lead}: the deal costs wins {when} but adds more later, and your wins count for less than usual"
    if adds == "adds":
        tail = f"the wins this deal adds count for {'more' if more == 'more' else 'less'} than usual"
    else:
        tail = f"the wins this deal costs you hurt {'more' if more == 'more' else 'less'} than usual"
    return f"{lead}, so {tail}"


def first_season_change(g) -> float | None:
    """Projected WAR coming in less going out in the first season of the deal (this season in season, the
    next in winter), summed over every man with a projection; None when no one has one."""
    tot, seen = 0.0, False
    for side, sign in ((g.gets, 1.0), (g.gives, -1.0)):
        for a in side:
            pr = getattr(a, "proj", None)
            if pr:
                tot += sign * float(pr[0])
                seen = True
    return tot if seen else None


def _story_need(g, consts) -> str | None:
    t = need_sentence(g, consts)
    return t.rstrip(".") if t else None


STORY = {"talent": _story_talent, "risk": _story_risk, "age": _story_age, "control": _story_control,
         "money": _story_money, "race": _story_race, "need": _story_need}


def story(g, f: str, consts) -> str | None:
    fn = STORY.get(f)
    if not fn or (g.kind != "trade" and f not in ("race", "need")):
        return None
    return fn(g, consts)


# ---------------------------------------------------------------- trade summary and bullets, from the stories
STORY_NOTE = {
    "talent": "the man (or two) carrying the talent input (Grade.parts): his full-season projection against the "
              "deal's average (basis 'deal') or an average regular's 2.0 (basis 'regular'), on the side his piece "
              "says; 'best' only when he is strictly top of the deal's big leaguers, 'little in X' when strictly bottom, under LITTLE_WAR (1.0) and not his side's biggest line in the table; "
              "a one-for-one of big leaguers always as a comparison of the two projections; two men "
              "on different sides only when the better projection is on the side the input favours; a minor "
              "leaguer: better or lesser than the usual traded prospect, from his piece's sign",
    "risk": "the man carrying the most of the risk input: his projection against his record as it stands (both "
            "for a full first season), in the direction his piece says; 'down year' / 'big year' only when last "
            "season is at least 1.0 WAR below / above both before it; a minor leaguer: his rated chance to arrive",
    "age": "the man carrying 60%+ of the age input: his age, and the age his seasons run to, on the side of the "
           "usual peak (28) that his piece says; two or more men: every man's age, the side the input favours "
           "being the younger by mean age",
    "control": "the man carrying the most of the control input: his seasons of control as on his card and his pay; "
               "'get / give up' when his real seasons add to his value against two, 'take on / shed' when they cost",
    "money": "the man carrying the most of the money input: his pay in wins a season at the going rate over the "
             "seasons held, and his projection a season; when he is projected above his pay (as printed) the "
             "sentence says he earns his pay and that taking it on (or shedding it) still counts, and it is then "
             "never a memo point, only the key's sentence",
    "race": "the club's win value this season and the sign of the race input (race_effect), with its playoff odds; "
            "when the deal's projected WAR change in the first season (first_season_change) points the other way, "
            "both are said: the first season one way, the later seasons the other",
    "need": "the roster-fit sentence (need_sentence) when the fit story may be shown",
}


def _pay_point_misleads(g) -> bool:
    """A separate pay point would read wrong: the man carrying the money input is a minor leaguer ('You shed his
    pay, near the minimum' as the case for trading a prospect), or a big leaguer projected to be worth more
    than his pay (as printed) (his pay is then a bargain, whichever side he is on; his control sentence
    and the ledger carry it). 15 December check."""
    p = top_man(g, "money")
    if p is None:
        return False
    av = p.av
    if av.kind == "minor":
        return True
    if av.kind != "mlb" or not av.proj:
        return False
    n = len(av.proj)
    # pass 4 check: "You take on Lindblom's pay, about 0.1 wins a season ..., for 0.5 WAR a season projected"
    # filed under Against; any man projected above his pay as printed is a bargain
    return round(sum(av.proj[:n]) / n, 1) > round(sum(av.cost[:n]) / n, 1)   # as printed


def _register_trade_memo():
    for f in STORY:
        def summ(g, consts, f=f):
            if (g.kind != "trade" and f not in ("race", "need")) or g.key[0] != f:
                return None
            alts = (_story_race(g, consts, short=True),) if f == "race" else ()
            return _with_tail(g, f, story(g, f, consts), alts)

        def bull(g, consts, f=f):
            if g.kind != "trade" and f not in ("race", "need"):
                return None
            if f == "money" and _pay_point_misleads(g):
                return None
            t = story(g, f, consts)
            return t + "." if t else None
        mtpl(f"sum.t.{f}", "trade, key input " + f + ": " + STORY_NOTE[f])(summ)
        mtpl(f"b.t.{f}", "trade: " + STORY_NOTE[f])(bull)


_register_trade_memo()


@mtpl("sum.t.named", "trade, last resort: the key input in plain words and the man carrying most of it (Grade.parts)")
def _s_named(g, consts):
    if g.kind != "trade":
        return None
    k = g.key[0]
    p = top_man(g, k)
    if p is None:
        return None
    words = GENERIC[k][0]
    way = "coming to you" if p.side == "in" else "leaving"
    if k == "risk":      # pass 4 reading: "How far to trust the records, above all Dozier, coming to you" read badly
        return _with_tail(g, k, f"How far to trust the record of {mname(g, p.av)}, the man {way}")
    return _with_tail(g, k, f"{words}, above all {mname(g, p.av)}, {way}")


# ---------------------------------------------------------------- the hinge, as a what-if anyone can picture
SWITCH = {"risk": "Take every record as it stands", "age": "Freeze everyone's age",
          "control": "Give every man the same two seasons of control", "money": "Take pay out of it",
          "race": "Make a win worth the same to every club", "need": "Give yourself a typical club's roster",
          "price": "Pay him just what his record is worth",
          "length": "Make it a one-year deal", "roster": "Make the roster spot free"}


def switch_words(g, f: str) -> str:
    if f == "talent":
        # grade.talent_level: big leaguers all at one level (the deal's average, or an average regular when only
        # one side has any); every minor leaguer the usual traded one at his level (rating typical_traded)
        allm = list(g.gets) + list(g.gives)
        mlb = [a for a in allm if a.kind == "mlb"]
        minors = [a for a in allm if a.kind == "minor" and a.rating is not None]
        tail = ""
        if g.kind == "trade" and minors:
            tail = (" and every prospect the usual traded one" if len(minors) > 1 else
                    f" and {mname(g, minors[0])} the usual traded prospect")
        if g.kind == "trade" and not mlb:
            return ("Make every prospect the usual traded one" if len(minors) > 1 else
                    f"Make {mname(g, minors[0])} the usual traded prospect")
        if g.kind == "trade" and g.extra.get("talent_basis") == "regular":
            if len(mlb) == 1:
                return f"Make {mname(g, mlb[0])} an average regular{tail}"
            return f"Make every big leaguer here an average regular{tail}"
        if tail:
            return f"Make the big leaguers on both sides equally good{tail}"
        return "Make the players on both sides equally good"
    if f == "risk" and g.kind == "rule5":
        return "Make him certain to stick"
    if f == "age" and len(g.gets) == 1 and not g.gives:
        return "Freeze his age"
    return SWITCH[f]


@mtpl("hinge.if", "the key is a hinge (switching it off changes the call): the call with it switched off "
      "(Grade.what_if), named as that switch")
def _h_if(g, consts):
    k = g.key[0]
    if k not in g.hinges:
        return None
    sw = switch_words(g, k)
    return f"{sw}{',' if ' and ' in sw else ''} and this is a {VERDICTS[g.what_if[k]]}."


# ---------------------------------------------------------------- fairness, arithmetic, P7
@mtpl("fair.far", "in season, far out of the race (8+ games back of the division and of a wild card), race neither "
      "key nor hinge, and the race input under 0.3 wins")
def _f_far(g, consts):
    c = g.club
    keyish = set(g.key) | set(g.hinges)
    if "race" in keyish or g.kind == "rule5" or abs(g.deltas.get("race", 0.0)) >= 0.3:
        return None
    if not (c.in_season and c.sit is not None):
        return None
    s = c.sit
    if s.div_place != 1 and abs(s.div_margin) >= 8 and (s.wc_margin is None or abs(s.wc_margin) >= 8):
        return f"You were {games(s.div_margin)} back, but the race barely moves this one."
    return None


@mtpl("fair.record", "winter, 95+ wins or losses last season, race neither key nor hinge, race input under 0.3 wins")
def _f_rec(g, consts):
    c = g.club
    keyish = set(g.key) | set(g.hinges)
    if "race" in keyish or g.kind == "rule5" or abs(g.deltas.get("race", 0.0)) >= 0.3:
        return None
    if c.in_season or c.last is None:
        return None
    if c.last["w"] >= 95:
        return f"You won {c.last['w']} last season, but the race barely moves this one."
    if c.last["l"] >= 95:
        return f"You lost {c.last['l']} last season, but the race barely moves this one."
    return None


@mtpl("fair.need", "need neither key nor hinge: the roster-fit sentence")
def _f_need(g, consts):
    if "need" in g.key or "need" in g.hinges:
        return None
    return need_sentence(g, consts)


def fairness(g, consts: dict, shown: set) -> tuple:
    """P7: when the race or the roster did NOT decide it but looks as if it should, say so plainly (once, and
    never next to a bullet that already says it)."""
    for tid in ("fair.far", "fair.record", "fair.need"):
        if tid == "fair.need" and "need" in shown:
            continue
        if tid != "fair.need" and "race" in shown:
            continue
        t = MEMO[tid](g, consts)
        if t:
            return tid, t
    return None, None


def fairness_line(g, consts: dict) -> str | None:
    return fairness(g, consts, set())[1]


def fit_on_screen(g, consts) -> bool:
    """A roster-fit figure may be quoted only when the question showed a fit line or the strip touched."""
    if not fit_shown(g):
        return False
    D = Deal(g, consts)
    for av, way in ((D.main_in, "added"), (D.main_out, "removed")):
        if av is not None and av.kind == "mlb" and fit_line(g, av, way):
            return True
    return False


def math_lines(g, consts: dict | None = None) -> list:
    """One short line so the reader can see it add up (wins to your club)."""
    if g.kind == "trade":
        a = sum(x.value for x in g.gets)
        b = sum(x.value for x in g.gives)
        fit = ""
        if abs(g.fit) >= 0.05:          # always, so the line adds up (How it works says what roster fit is)
            fit = f", roster fit {signed(g.fit)}"
        return [f"Worth to your club after pay: {w1(a)} wins in, {w1(b)} out{fit}; net {signed(g.net)}."]
    if g.kind == "fa":
        av = g.gets[0]
        return [f"He projects {w1(sum(av.proj))} WAR over the deal and the pay buys {w1(sum(av.cost))}; "
                f"weighed for your race, net {signed(g.net)} wins."]
    return [f"What he might become, against the roster spot: {signed(g.net, 2)} wins."]


# ---------------------------------------------------------------- the ledger: the arithmetic man by man
def worth_typical(av) -> float:
    """What a man is worth to a TYPICAL club after his pay, in wins: the grade's own value with every win worth
    the same (the race switched off for him): sum over the seasons held of 0.92^k x (projected WAR - pay in wins).
    For a trade this is exactly his value minus his piece of the race input (Grade.parts["race"])."""
    return float(sum((grade.DISCOUNT ** k) * (av.proj[k] - av.cost[k]) for k in range(len(av.proj))))


def _r1(x: float) -> float:
    v = round(float(x), 1)
    return 0.0 if v == 0 else v


def ledger(g, consts: dict | None = None) -> dict | None:
    """The numbers of the reveal's ledger (pass 3, section 3b), from the Grade alone. One row per man:
    seasons held, projected WAR over them, pay in wins over them, and worth (to a typical club, signed: a man
    going out counts against you); a minor leaguer his scout's band and his chance of reaching the majors; a
    player to be named the usual one. Then the roster fit (when 0.05 or more either way), the place in the
    race, and the net. Every figure is rounded to one decimal for display and the race line takes the rounding,
    so the printed rows, fit and race add up exactly to the printed net. None for a Rule 5 pick (it keeps its
    one-line arithmetic)."""
    if g.kind not in ("trade", "fa"):
        return None
    rows = []
    sides = (("in", g.gets), ("out", g.gives)) if g.kind == "trade" else (("in", g.gets),)
    for side, avs in sides:
        for i, av in enumerate(avs):
            w = worth_typical(av) * (1 if side == "in" else -1)
            row = {"side": side, "i": i, "kind": av.kind, "worth": _r1(w)}
            if av.kind == "mlb":
                n = len(av.proj)
                row.update({"seasons": n, "in_season": bool(av.state.in_season), "war": _r1(sum(av.proj)),
                            "pay": _r1(sum(av.cost))})
            elif av.kind == "minor" and av.rating is not None and av.prospect is not None:
                row.update({"band": prospect_band(av, consts) if consts else None,
                            "reach": one_in(float(av.rating.p_reach))})
            else:
                row["usual"] = "player to be named" if av.kind == "ptbnl" else "minor leaguer"
            rows.append(row)
    fit = _r1(g.fit) if abs(float(g.fit)) >= 0.05 else None
    net = _r1(g.net)
    race = _r1(net - sum(r["worth"] for r in rows) - (fit or 0.0))
    return {"rows": rows, "fit": fit, "race": race, "net": net, "verdict": VERDICTS[g.verdict]}


def ledger_adds_up(L: dict) -> bool:
    """The printed rows, fit and race line add up to the printed net (to the tenth)."""
    tot = sum(r["worth"] for r in L["rows"]) + (L.get("fit") or 0.0) + L["race"]
    return abs(round(tot, 1) - L["net"]) < 1e-9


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
            f"{len(y.proj)} seasons of control at low pay add up.")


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


def after_note(g) -> str | None:
    """A few words when the strip after the move turns a spot weak that was not weak before."""
    before, after = strip_cells(g), strip_cells(g, after=True)
    if not before or not after:
        return None
    b = {c["pos"]: c["band"] for c in before}
    turned = [c["pos"] for c in after if c["band"] == "weak" and b.get(c["pos"]) != "weak"]
    if not turned:
        return None
    return f"After the move, {join_and([POS_WORD[p] for p in turned])} drops into the weak band (players shift spots)."


def memo(g, consts: dict) -> dict:
    """The front-office memo, built from the Grade alone (sealed: shown after the answer). Each sentence is
    stored with its template id in "tpl" so validate.py can re-check it."""
    pro, con = bullets(g, consts)
    st, s = summary_line(g, consts)
    ht, h = hinge_tpl(g, consts)
    out = {"verdict": VERDICTS[g.verdict], "summary": s, "hinge": h, "for": pro, "against": con,
           "tpl": {"summary": st, "hinge": ht}}
    if g.kind == "rule5":
        out["math"] = math_lines(g, consts)
    shown = {b["f"] for b in pro + con}
    ft, fair = fairness(g, consts, shown)
    if fair:
        out["fair"] = fair
        out["tpl"]["fair"] = ft
    ab = absurd_line(g)
    if ab:
        out["why_young"] = ab
    if is_twist(g):
        out["twist"] = TWIST_LABEL
    if fit_shown(g):
        cells = strip_cells(g, after=True)
        if cells:
            out["club_after"] = {"cells": cells, "line": strip_line(cells)}
            note = after_note(g)
            if note:
                out["club_after"]["note"] = note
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
