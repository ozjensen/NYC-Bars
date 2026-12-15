"""Words as the page shows them: the counters behind the playability budgets (P1, P2).

A light module on purpose: pipeline/cards.py (the public half of a question) uses it to fold big deals until
the screen fits, and it must not reach the outcome side (tests/test_no_leak.py). pipeline/validate.py and
pipeline/reveal.py use the same counters, and tests/e2e/render_check.cjs measures the same things in a
browser; these counts run at or a word above the browser's.
"""
from __future__ import annotations

import re

# ------------------------------------------------------------------ the reading limits (pass 4: one rule, used by
# pipeline.days, pipeline.validate, pipeline.cards and the browser checks; tests/test_words.py proves the copies in
# tests/e2e/render_check.cjs and play_day.cjs agree with this one). `men` = players in the deal, a player to be
# named counted; a signing or a Rule 5 pick is one man.
LIMITS = {
    "prose": (120, 12, 168),      # question screen before any tap: 120 words up to two men, 12 more a man, at most 168
    "reveal": (95, 5, 115),       # reveal before any tap: 95 words up to two men, 5 more a man, at most 115
    "memo": 160,                  # memo prose behind "Read the memo", the per-man table NOT counted
    "table_men": 8,               # the per-man table holds at most 8 men (a bigger deal is left out)
    "reason_lines": {360: 3, 390: 2, 430: 2},   # a reason: at most two lines at 390 and 430 px, three at 360
}
PROSE_MAX, REVEAL_MAX, MEMO_MAX = LIMITS["prose"][0], LIMITS["reveal"][0], LIMITS["memo"]
TABLE_MEN_MAX = LIMITS["table_men"]
REASON_LINES_MAX = LIMITS["reason_lines"][390]


def _scaled(rule: tuple, men: int) -> int:
    base, step, cap = rule
    return min(cap, base + step * max(0, int(men) - 2))


def prose_max(men: int) -> int:
    """Words on the question screen before any tap, for a deal of `men` players."""
    return _scaled(LIMITS["prose"], men)


def reveal_max(men: int) -> int:
    """Words on the reveal before any tap, for a deal of `men` players."""
    return _scaled(LIMITS["reveal"], men)


def men_in(q: dict) -> int:
    """Players in the deal as the public question shows them (a player to be named counts; a signing or a Rule 5
    pick is one man)."""
    if (q or {}).get("kind") == "trade":
        return len(q.get("get", [])) + len(q.get("give", []))
    return 1
CALL_LINE_WORDS = 12          # the reveal's first line ("You: Lean yes", "Sharp: Do it", the points)
_TOKEN = re.compile(r"[A-Za-z0-9$%½.,'’-]+")


def words(s: str | None) -> int:
    """Words the way the render check counts them: runs of letters, digits and a few marks with at least one
    letter or digit in them."""
    return sum(1 for t in _TOKEN.findall(s or "") if re.search(r"[A-Za-z0-9]", t))


_words = words


# A reason button holds one line at 390 px in every look only if the text is narrow enough: characters alone do
# not say it ("Your new second baseman: 3.7 WAR in 4 seasons." wraps, many 48-character reasons do not). Widths
# are Helvetica's (thousandths of the font size); the limit was measured in a browser on 6,246 reason texts in
# all three looks (no text at or under it wrapped in any look).
_CW = {" ": 278, "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222, "j": 222,
       "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278, "u": 556,
       "v": 500, "w": 722, "x": 500, "y": 500, "z": 500, ".": 278, ",": 278, ":": 278, ";": 278, "-": 333, "'": 191,
       "’": 222, "%": 889, "(": 333, ")": 333, "½": 834, "$": 556, "+": 584,
       "I": 278, "J": 500, "M": 833, "W": 944, "F": 611, "L": 556, "T": 611, "Z": 611, "R": 722, "C": 722, "D": 722,
       "H": 722, "N": 722, "U": 722, "G": 778, "O": 778, "Q": 778}
LINE_WIDTH_MAX = 21300


def line_width(s: str) -> int:
    """Estimated width of a reason's text (see LINE_WIDTH_MAX); other capitals 667, digits and the rest 556."""
    return sum(_CW.get(c, 667 if c.isupper() else 556) for c in s or "")


def reason_lines(s: str | None) -> int:
    """Lines a reason takes on its button at 390 px: its words wrapped greedily at LINE_WIDTH_MAX (a browser
    breaks at spaces the same way; the widths run at or above the browser's, so this never says fewer lines than
    the page draws; tests/e2e/render_check.cjs measures the page itself)."""
    ws = (s or "").split()
    if not ws:
        return 0
    n, cur = 1, line_width(ws[0])
    for w in ws[1:]:
        add = _CW[" "] + line_width(w)
        if cur + add <= LINE_WIDTH_MAX:
            cur += add
        else:
            n, cur = n + 1, line_width(w)
    return n


KIND_LABEL = {"trade": "Trade", "fa": "Free agent", "rule5": "Rule 5 draft"}
CALL_BLOCK_WORDS = 10            # "Your call" and the four calls
MAX_OPEN_CARDS = 4               # site/js/view.js keepCounts: the rest of a big deal folds behind a tap


def keep_counts(n_get: int, n_give: int) -> tuple:
    """Mirror of view.js keepCounts: how many cards each side shows open."""
    if n_get + n_give <= MAX_OPEN_CARDS:
        return n_get, n_give
    give = min(n_give, max(1, MAX_OPEN_CARDS - min(n_get, 2)))
    return min(n_get, MAX_OPEN_CARDS - give), give


def card_words(c: dict) -> int:
    """Words a card shows (view.js playerCard), stat tables and a folded scouting record left out."""
    t = c.get("type")
    if t in ("ptbnl", "minor"):
        return _words(c.get("title") or "Player to be named") + _words(c.get("note") or "")
    head = _words(c.get("pos") or "") + (2 if c.get("age") is not None else 0) + (_words(c.get("role") or "") if t != "mlb" else 0)
    if t == "prospect":
        return head + _words(c.get("head", "")) + 1 + _words(c.get("scout") or "") + 2
    n = head + sum(_words(c.get(k) or "") for k in ("control", "pay", "fit"))
    if any(ln.get("prorated") for ln in c.get("lines", [])):
        n += _words("* shortened season, shown at a 162-game pace")
    n += 3 + 2                          # "Career X WAR", "N seasons"
    n += sum(_words(h) for h in c.get("honours", []))
    return n


def prose_words(q: dict, n_in_section: int = 5) -> int:
    """Words on the question screen before the reasons open, as the page shows them (tests/e2e/render_check.cjs
    measures the same thing in a browser): the header, the GET/GIVE row, the club panel, the ask, the open
    cards, the contract or the rule, the call buttons. Stat tables, the strip's cells, screen-reader text and
    anything folded behind a tap are not counted."""
    n = _words(q.get("section") or "Today's five") + 2 + _words(KIND_LABEL.get(q.get("kind"), "")) + _words(q.get("label") or "")
    sm = q.get("sum", {})
    n += 2 + sum(_words(x) for side in ("get", "give") for x in sm.get(side, []))
    club = q.get("club", {})
    n += 2 + _words(club.get("month", ""))
    if club.get("record"):          # the looks may set the W-L as two blocks ("50" "32"): count it as two
        n += _words(club.get("when", "")) + 2 + _words(club.get("detail", ""))
    else:
        n += _words(club.get("line", ""))
    n += _words(club.get("payroll") or "")
    st = club.get("strip") or {}
    n += _words(st.get("caption") or "") + _words(st.get("note") or "") + _words(club.get("note") or "")
    n += _words(q.get("ask", ""))
    if q.get("kind") == "trade":
        kg, kv = q.get("open") or keep_counts(len(q.get("get", [])), len(q.get("give", [])))
        n += _words("You get") + _words("You give up")
        for cards, keep in ((q.get("get", []), kg), (q.get("give", []), kv)):
            n += sum(card_words(c) for c in cards[:keep])
            if len(cards) > keep:
                n += 3
    else:
        n += (_words("The free agent") if q.get("kind") == "fa" else _words("The player")) + card_words(q.get("player", {}))
        if q.get("kind") == "fa":
            ct = q.get("contract", {})
            n += 2 + 1 + _words(f"{ct.get('years')} years") + 1 + _words(ct.get("ages", "")) + 1 + 1 + _words(ct.get("text", ""))
        else:
            n += 2 + _words(q.get("rule", ""))
    return n + CALL_BLOCK_WORDS


# The rendered reveal, counted the way tests/e2e/render_check.cjs counts it (site/js/view.js revealView).
REVEAL_FIXED = 1 + 3 + 2         # "Reason ✗", "Read the memo", "Next decision"
MEMO_HEADS = {"verdict": 2, "key": 3, "picked": 2, "side": 1, "math": 2, "stance": 4, "after": 5, "happened": 3}
LONGEST_TAG = 7                  # the longest outcome tag beside the headline ("Bad call that got away with it")


def _header_words(q: dict | None) -> int:
    """The question's header line on the reveal (app.js head): section, "n / N", kind, the day's label."""
    q = q or {}
    return _words(q.get("section") or "Today's five") + 2 + _words(KIND_LABEL.get(q.get("kind"), "Rule 5 draft")) + \
        _words(q.get("label") or "")


def _call_line_words(q: dict | None) -> int:
    """'You: Lean yes' 'Sharp: Do it' and the points ('1 / 20', or '1 / 20 · not counted' on Extra innings, the
    worst case when it is not yet known which section the question lands in)."""
    return 3 + 3 + (2 if (q or {}).get("scored") is True else 4)


def reveal_words(a: dict, q: dict | None = None) -> int:
    """Words on the reveal before any tap, worst case (the longest outcome tag, a wrong call)."""
    m = a.get("memo", {})
    n = REVEAL_FIXED + _header_words(q) + _call_line_words(q) + LONGEST_TAG
    n += _words(a.get("headline", "")) + _words(a.get("date_text", ""))
    n += _words(a.get("label") or "") + _words(m.get("summary", "")) + _words(m.get("hinge", ""))
    return n


def memo_words(a: dict, q: dict | None = None) -> int:
    """Words behind "Read the memo", worst case (a missed reason, so "You picked: ..." shows)."""
    m = a.get("memo", {})
    H = MEMO_HEADS
    n = H["verdict"] + _words(m.get("verdict", ""))
    if q is not None:
        texts = {r["f"]: r["text"] for r in q.get("reasons", [])}
        n += H["key"] + sum(_words(t) for f, t in texts.items() if f in a.get("key", []))
        miss = [_words(t) for f, t in texts.items() if f not in a.get("key", [])]
        n += (H["picked"] + max(miss)) if miss else 0
    for side in ("for", "against"):
        if m.get(side):
            n += H["side"] + sum(_words(b.get("text", "")) + _words(b.get("tag", "")) for b in m[side])
    for k in ("fair", "why_young"):
        if isinstance(m.get(k), str):
            n += _words(m[k])
    if m.get("math"):
        n += H["math"] + sum(_words(x) for x in m["math"])
    if a.get("stance"):
        n += H["stance"] + _words(a["stance"])
    ca = m.get("club_after")
    if ca:
        n += H["after"] + _words(ca.get("caption") or "") + _words(ca.get("note") or "")
    n += H["happened"] + _words(a.get("result_text", "")) + _words(a.get("club_after") or "")
    if a.get("ledger"):
        return n                  # the per-man table is a table, not prose (pass 4): ledger_words counts it apart
    men = a.get("get", []) + a.get("give", []) + ([a["player"]] if a.get("player") else [])
    for x in men:
        n += _words(x.get("name", "")) + _words(x.get("card", "")) + _words(x.get("text", "")) + _words(x.get("odds") or "")
    return n


def ledger_words(L: dict) -> int:
    """The ledger as view.js ledgerView draws it: the caption, each man's two lines, the foot rows."""
    n = _words(L.get("caption", ""))
    heads = L.get("heads") or {}
    for side in {r.get("side") for r in L.get("rows", [])}:
        n += _words(heads.get(side, ""))
    for r in L.get("rows", []):
        n += sum(_words(r.get(k, "")) for k in ("name", "label", "worth", "detail"))
    for r in L.get("foot", []):
        n += _words(r.get("label", "")) + _words(r.get("worth", ""))
    return n


# ------------------------------------------------------------------ two reasons that are the same fact
# Read from the public question's own text and cards, not from the templates that wrote it (the 15 December check
# asked for a guard that cannot be fooled by a template that is wrong in itself). Used by pipeline.days, which
# leaves such a question out, and by pipeline.validate, which fails a day file that carries one.
_SERVICE = re.compile(r"first big-league season|no big-league seasons|\bseasons? in the majors\b|"
                      r"\byears in the majors\b|\bWAR in \d+ seasons?\b|\bWAR over his \d+ seasons?\b", re.I)
_FIG = re.compile(r"(?<![\d.])-?\d+\.\d(?![\d]|-win)")     # a WAR figure ("a 0.9-win player" is pay, not a record)
_IN = re.compile(r"\b(?:your )?new\b|\byou get\b|\bcoming in\b", re.I)
_OUT = re.compile(r"\bleaving\b|\byou give\b|\bgoing out\b", re.I)


def _sides(t: str) -> set:
    s = set()
    if _IN.search(t):
        s.add("in")
    if _OUT.search(t):
        s.add("out")
    return s or {"one"}          # a signing's "He" / "His": his one man


def _card_figures(c: dict) -> list:
    out = [ln.get("war") for ln in (c.get("lines") or []) if ln.get("played") and ln.get("war") is not None]
    if c.get("career_war") is not None:
        out.append(c["career_war"])
    return [f"{float(x):.1f}" for x in out]


def same_fact_twins(q: dict) -> list:
    """[(i, j, why)]: pairs of reasons on a question that state the same fact: both give a length of service about
    men on the same side, or both quote one WAR figure that only one man's card prints (so it is the same man's
    same season)."""
    R = [r["text"] for r in q.get("reasons", [])]
    cards = (q.get("get", []) + q.get("give", [])) if q.get("kind") == "trade" else [q.get("player") or {}]
    figs = [_card_figures(c) for c in cards if c]
    out = []
    for i in range(len(R)):
        for j in range(i + 1, len(R)):
            if _SERVICE.search(R[i]) and _SERVICE.search(R[j]) and _sides(R[i]) & _sides(R[j]):
                out.append((i, j, "both state a length of service"))
                continue
            shared = {f.replace("-0.0", "0.0") for f in _FIG.findall(R[i])} & \
                     {f.replace("-0.0", "0.0") for f in _FIG.findall(R[j])}
            for f in sorted(shared):
                owners = sum(1 for fs in figs if f in fs)
                if owners == 1:
                    out.append((i, j, f"both quote {f} WAR from one man's card"))
                    break
    return out


# ------------------------------------------------------------------ a figure said to come from a man's record
# "X's record (a, b, then c WAR) points to F WAR ... at his age" and "Allowing for his age, X's record says F WAR"
# claim that a reader can see F in the seasons on his card. Checked here against the printed seasons, from the
# text alone (15 December check: "7.2, 9.8, then 7.9 ... come to about 6.5"). Where F is not within RECORD_SLACK
# of them, the sentence must say the playing time too, which these patterns do not match.
RECORD_SLACK = 0.5
BANNED_CLAIMS = ("weighted toward the last",)
_POINTS = re.compile(r"record \((-?\d+\.\d), (-?\d+\.\d), then (-?\d+\.\d) WAR\) points to (-?\d+\.\d) WAR")
_SAYS = re.compile(r"Allowing for his age, [^;]*? record says (-?\d+\.\d) WAR")
# "on his record as it stands, he plays like a 3.8-win one" (the price sentence, short form): the figure must lie
# within the past seasons printed on his card; otherwise the sentence must say the playing time ("on his record,
# in the playing time he can expect, ..."), which this pattern does not match (pass 4 check).
_STANDS = re.compile(r"on his record as it stands, he plays like an? (-?\d+\.\d)-win one")
_PAST = ("Last season", "2 seasons ago", "3 seasons ago")
# "You give up little in X: 2.7 WAR projected" said of a solid player (pass 4 check): "little" only under 1.0
_LITTLE = re.compile(r"\blittle in [^:;]+: (-?\d+\.\d) WAR")
LITTLE_WAR = 1.0


def _within(f: float, xs: list) -> bool:
    """f is less than RECORD_SLACK outside the range of xs (counted in printed tenths, so no rounding slips)."""
    t, lo, hi, sl = round(f * 10), round(min(xs) * 10), round(max(xs) * 10), round(RECORD_SLACK * 10)
    return lo - sl < t < hi + sl


def _answer_texts(a: dict) -> list:
    m = a.get("memo", {}) or {}
    out = [m.get("summary") or "", m.get("hinge") or ""]
    out += [b.get("text", "") for side in ("for", "against") for b in m.get(side, [])]
    return [t for t in out if t]


def record_claims(q: dict, a: dict) -> list:
    """Problems with the sentences that say a figure comes from a man's record: [why]."""
    bad = []
    cards = (q.get("get", []) + q.get("give", [])) if q.get("kind") == "trade" else [q.get("player") or {}]
    trios = [[float(ln["war"]) for ln in (c.get("lines") or [])[:3] if ln.get("played") and ln.get("war") is not None]
             for c in cards if c]
    trios = [t for t in trios if len(t) == 3]
    pasts = [[round(float(ln["war"]) * 10) for ln in (c.get("lines") or [])
              if ln.get("label") in _PAST and ln.get("played") and ln.get("war") is not None] for c in cards if c]
    for t in _answer_texts(a):
        low = t.lower()
        for b in BANNED_CLAIMS:
            if b in low:
                bad.append(f"claims an average it does not compute ({b!r}): {t!r}")
        for m in _POINTS.finditer(t):
            xs, f = [float(m.group(i)) for i in (1, 2, 3)], float(m.group(4))
            if not _within(f, xs):
                bad.append(f"says his record points to {f} WAR, outside his printed seasons {xs}: {t!r}")
        for m in _SAYS.finditer(t):
            f = float(m.group(1))
            if not any(_within(f, x) for x in trios):
                bad.append(f"says his record says {f} WAR, outside the seasons on his card: {t!r}")
        for m in _LITTLE.finditer(t):
            if float(m.group(1)) >= LITTLE_WAR:
                bad.append(f"calls a man projected for {m.group(1)} WAR little: {t!r}")
        for m in _STANDS.finditer(t):
            f = round(float(m.group(1)) * 10)
            if not any(xs and min(xs) <= f <= max(xs) for xs in pasts):
                bad.append(f"says he plays like a {m.group(1)}-win one on his record as it stands, outside the "
                           f"past seasons on his card: {t!r}")
    return bad


# ------------------------------------------------------------------ the ending of the key's sentence (pass 4, 3c)
# Read from the printed memo alone: "that decides it" may be said only when the what-if (the hinge line) lands on
# the other side of yes and no from the call; "that is what makes this a Walk away, not a Lean no" only when the
# what-if is the second call and on the same side.
CALLS = ("Do it", "Lean yes", "Lean no", "Walk away")
_CALL = "(Do it|Lean yes|Lean no|Walk away)"
_DECIDES = re.compile(r"\bdecides? it\b")
_MAKES = re.compile(r"\bmakes? (?:this|it) an? " + _CALL + r", not an? " + _CALL)
_HINGE = re.compile(r"this is an? " + _CALL + r"\.?$")


def ending_claims(a: dict) -> list:
    """Problems with what the summary's ending claims, against the call and the printed what-if: [why]."""
    m = a.get("memo", {}) or {}
    s, h, v = m.get("summary") or "", m.get("hinge") or "", m.get("verdict")
    if v not in CALLS:
        return []
    hm = _HINGE.search(h)
    w = hm.group(1) if hm else None
    yes = lambda c: CALLS.index(c) <= 1       # noqa: E731
    bad = []
    if _DECIDES.search(s) and (w is None or yes(w) == yes(v)):
        bad.append(f"says it decides the call, but the what-if ({w}) stays on the same side as {v}: {s!r}")
    mk = _MAKES.search(s)
    if mk and (mk.group(1) != v or w != mk.group(2) or yes(mk.group(2)) != yes(v)):
        bad.append(f"says what makes this a {mk.group(1)}, not a {mk.group(2)}, against the call {v} and what-if {w}: {s!r}")
    return bad
