"""Words as the page shows them: the counters behind the playability budgets (P1, P2).

A light module on purpose: pipeline/cards.py (the public half of a question) uses it to fold big deals until
the screen fits, and it must not reach the outcome side (tests/test_no_leak.py). pipeline/validate.py and
pipeline/reveal.py use the same counters, and tests/e2e/render_check.cjs measures the same things in a
browser; these counts run at or a word above the browser's.
"""
from __future__ import annotations

import re

PROSE_MAX, REVEAL_MAX, MEMO_MAX = 120, 90, 160
CALL_LINE_WORDS = 12          # the reveal's first line ("You: Lean yes", "Sharp: Do it", the points)
_TOKEN = re.compile(r"[A-Za-z0-9$%½.,'’-]+")


def words(s: str | None) -> int:
    """Words the way the render check counts them: runs of letters, digits and a few marks with at least one
    letter or digit in them."""
    return sum(1 for t in _TOKEN.findall(s or "") if re.search(r"[A-Za-z0-9]", t))


_words = words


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
REVEAL_FIXED = 4 + 1 + 3 + 2     # the question's header line, "Reason ✗", "Read the memo", "Next decision"
MEMO_HEADS = {"verdict": 2, "key": 3, "picked": 2, "side": 1, "math": 2, "stance": 4, "after": 5, "happened": 3}
LONGEST_TAG = 6                  # the longest outcome tag beside the headline ("Good call, bad beat" and the like)


def reveal_words(a: dict, q: dict | None = None) -> int:
    """Words on the reveal before any tap, worst case (the longest outcome tag, a wrong call)."""
    m = a.get("memo", {})
    n = REVEAL_FIXED + CALL_LINE_WORDS + LONGEST_TAG + _words(a.get("headline", "")) + _words(a.get("date_text", ""))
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
    men = a.get("get", []) + a.get("give", []) + ([a["player"]] if a.get("player") else [])
    for x in men:
        n += _words(x.get("name", "")) + _words(x.get("card", "")) + _words(x.get("text", "")) + _words(x.get("odds") or "")
    return n
