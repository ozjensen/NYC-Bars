"""Check every day file before it can ship.

Run:  python -m pipeline.validate           the file checks (need nothing but site/)
      python -m pipeline.validate --deep    also re-derive every question and every sentence from the data

Exit code 0 = every day passed. Any failure prints the day, the question and the reason.

What is checked, in plain English
---------------------------------
Shape      ten questions a day; the first `scored_per_day` are "Today's five" (trades and signings only) and
           the rest "Extra innings" (at most one Rule 5 pick). Each question has a club panel with the strip,
           cards, three or four reasons under "What decides it?", and a sealed answer with a memo.
           Slot 1 has at most two cards; the last scored slot is "The closer"; at most four cards in a scored
           question and six in an extra. A perfect player scores exactly 100.
Day rules  Today's five: a yes and a no (never all one way), at least two kinds of move, at most two with the
           same key, at most two keyed on talent or price, at most one twist. All ten: at least three keys,
           none more than four times. Never the same mix three days running; the yes/no split varies.
Blind      nothing shown before the answer carries a player name, a club name or city, a league name, a
           ballpark, a four-digit year, a source id, or the club's stance (buyer or seller).
Words      every number in a reason is on the question screen; no banned word ("delta", "factor", ...) and no
           verdict word anywhere a player reads; a reason on at most two lines at 390 px (words.reason_lines),
           hinge and summary at most 140 characters; the reading limits of pipeline/words.py LIMITS, scaled to
           the size of the deal (question prose 120 words up to two men, 12 more a man, at most 168; reveal 95,
           5 more a man, at most 115; memo prose 160, the per-man table not counted; at most 8 men in the table).
           "decides it" only where switching the key off carries the call across yes and no.
No repeats no decision appears twice anywhere; no player twice in one day; days run 1..N; ledger and index agree.
Lazy       lazy pairings (pipeline/lazy.py) on the scored questions: a call rule that sees only the question
           screen (the call locks when tapped) with a reason rule that sees everything; none may average above
           55 of 100, the held-out reason model on any of its four splits included. For information only: the
           card model, and the players that would read the reasons first if the call could be changed.
Deep       (with --deep) each question is rebuilt from the graded pool and must match the file; each reason
           is re-derived through its template's truth function; the memo's hinge, need and deep-run wording
           are checked against the grade; every big-league stat line against the season tables; the P7
           absurd-pair check (a young big leaguer with a poor record valued like a proven regular must carry
           the memo's explanation).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from . import lazy, scoring
from .words import (CALL_LINE_WORDS, LINE_WIDTH_MAX, MEMO_MAX, PROSE_MAX, REASON_LINES_MAX, REVEAL_MAX,  # noqa: F401
                    TABLE_MEN_MAX, card_words, keep_counts, line_width, memo_words, men_in, prose_max, prose_words,
                    reason_lines, reveal_max, reveal_words, words)

ROOT = Path(__file__).resolve().parent.parent
DAYS = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"

INPUTS = {"trade": {"talent", "need", "race", "control", "money", "age", "risk"},
          "fa": {"price", "length", "risk", "age", "race", "need", "talent"},
          "rule5": {"risk", "age", "race", "roster"}}
HEADING = "What decides it?"
STRIP_CAPTION = "Against the league"
STRIP_POS = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH", "SP", "RP")
BANDS = {"strong", "fine", "weak"}
SCORED_LABEL, EXTRA_LABEL, CLOSER, TWIST = "Today's five", "Extra innings", "The closer", "The twist"
REASON_MAX, HINGE_MAX, SUMMARY_MAX = 48, 140, 140   # REASON_MAX: explain.REASON_MAX
MAX_CARDS_SCORED, MAX_CARDS_EXTRA, MAX_CARDS_FIRST = 4, 8, 2
BANNED = ("neutralis", "neutraliz", "delta", "factor", "token", "multiplier", "surplus", "in a vacuum",
          "face value", "regression")
VERDICT_WORDS = ("cheap", "overpa", "worth it", "too old", "steal", "bargain", "rip-off", "fleece")
STANCE = re.compile(r"\b(buyer|seller|contender|rebuilding|on the fence)\b", re.I)
LEAGUE = re.compile(r"\b(American League|National League|AL|NL|A\.L\.|N\.L\.|AL East|AL West|AL Central|NL East|"
                    r"NL West|NL Central)\b")
BALLPARK = re.compile(r"\b[A-Z][a-z]+ (Stadium|Park|Field|Dome|Coliseum|Grounds|Ballpark)\b")
YEAR = re.compile(r"(?<![\d.])(1[89]\d\d|20\d\d)(?![\d.])")
SOURCE_ID = re.compile(r"\b[a-z]{2,7}[a-z0-9']\d{2,3}\b")
NUM = re.compile(r"\d+(?:\.\d+)?")
VOCAB = {"minor", "major", "season", "seasons", "starter", "hitter", "reliever", "pitcher", "club", "player",
         "average", "prospect", "control", "contract", "salary", "free", "agent", "draft", "pick", "rule",
         "record", "price", "risk", "age", "length", "roster", "last", "this", "paid", "like", "win", "wins",
         "years", "year", "payroll", "rank", "division", "games", "left", "back", "wild", "card", "first",
         "round", "trade", "table", "make", "sign", "him", "you", "your", "the", "and", "for", "all", "star",
         "gold", "glove", "silver", "slugger", "young", "rookie", "war", "ops", "era", "named", "later",
         "unknown", "treat", "every", "game", "same", "league", "leaguer", "big", "small", "fee", "must",
         "stay", "offered", "old", "can", "claim", "but", "unprotected", "will", "after", "more", "one",
         "ends", "end", "date", "near", "minimum", "now", "raises", "come", "with", "arbitration", "under",
         "open", "market", "rate", "well", "not", "assume", "about", "what", "worth", "yet", "weigh",
         "against", "reserve", "clause", "going", "each", "that", "new", "half", "out", "holding", "clear",
         "tied", "won", "world", "series", "pennant", "made", "postseason", "month", "in", "of", "is", "it",
         "he", "his", "do", "to", "be", "or", "on", "so", "far", "ago", "no", "at", "an", "a", "up",
         "strong", "fine", "weak", "fit", "deal", "real", "fringe", "blue", "chip", "depth", "high", "school",
         "college", "short", "long", "field", "base", "centre", "right", "catcher", "rotation", "bullpen",
         "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
         "november", "december"}
WORD = re.compile(r"[A-Za-z]+")


def _norm(s: str) -> list:
    return WORD.findall(s)


_words = words


class Problems(list):
    def add(self, day, q, msg, check="shape"):
        self.append(f"[{check}] day {day}{'' if q is None else f' q{q}'}: {msg}")

    def checks(self) -> set:
        return {p[1:p.index("]")] for p in self}


def _finite(x, path, bad):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        bad.append(path)
    elif isinstance(x, dict):
        for k, v in x.items():
            _finite(v, f"{path}.{k}", bad)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _finite(v, f"{path}[{i}]", bad)


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _numbers(x):
    if isinstance(x, bool):
        return
    if isinstance(x, (int, float)):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _numbers(v)
    elif isinstance(x, list):
        for v in x:
            yield from _numbers(v)


def load_days(days_dir: Path = DAYS) -> list:
    files = sorted(days_dir.glob("[0-9][0-9][0-9][0-9].json"))
    return [(f, json.loads(f.read_text(encoding="utf-8"))) for f in files]


def open_answers(days: list) -> dict:
    out = {}
    for _f, day in days:
        for q in day.get("questions", []):
            try:
                out[(day.get("day"), q.get("n"))] = scoring.unseal(q["sealed"], scoring.seal_seed(day["day"], q["n"]))
            except Exception as exc:
                out[(day.get("day"), q.get("n"))] = exc
    return out


def public(q: dict) -> dict:
    return {k: v for k, v in q.items() if k != "sealed"}


def cards_of(q: dict) -> list:
    return (q.get("get", []) + q.get("give", [])) if q.get("kind") == "trade" else [q.get("player", {})]


# ------------------------------------------------------------------ shape and day rules
def check_shape(days: list, answers: dict, cfg: dict, P: Problems) -> None:
    per_day = cfg["questions_per_day"]
    n_scored = int(cfg.get("scored_per_day", per_day))
    prev_mix, prev_split = [], []
    splits = Counter()
    for i, (f, day) in enumerate(days, start=1):
        n = day.get("day")
        if f.name != f"{n:04d}.json" or n != i:
            P.add(n, None, f"file {f.name} holds day {n}; days must run 1..N with no gaps")
        qs = day.get("questions", [])
        if len(qs) != per_day:
            P.add(n, None, f"{len(qs)} questions, expected {per_day}")
        if [q.get("n") for q in qs] != list(range(1, len(qs) + 1)):
            P.add(n, None, "questions are not numbered 1..N in order")
        if day.get("scored") != n_scored:
            P.add(n, None, f"day says {day.get('scored')} scored, config says {n_scored}")
        scored, extras = qs[:n_scored], qs[n_scored:]
        for q in qs:
            want = q in scored
            if q.get("scored") is not want or q.get("section") != (SCORED_LABEL if want else EXTRA_LABEL):
                P.add(n, q.get("n"), "scored flag or section label is wrong")
        points, yes, kinds, keys_s, keys_all, twists, r5 = [], 0, set(), Counter(), Counter(), 0, 0
        for q in qs:
            k, qn = q.get("kind"), q.get("n")
            if k not in INPUTS:
                P.add(n, qn, f"unknown kind {k!r}")
                continue
            for field in ("club", "ask", "reasons", "sealed", "heading"):
                if not q.get(field):
                    P.add(n, qn, f"missing {field}")
            if q.get("heading") != HEADING:
                P.add(n, qn, f"heading must be {HEADING!r}")
            club = q.get("club", {})
            if not club.get("line") or not isinstance(club.get("in_season"), bool):
                P.add(n, qn, "club situation incomplete")
            if k != "rule5" or club.get("strip"):        # a Rule 5 pick has no depth-chart reading
                _check_strip(n, qn, club.get("strip"), P)
            R = q.get("reasons", [])
            fs = [r.get("f") for r in R]
            if not (3 <= len(R) <= 4) or len(set(fs)) != len(fs) or not set(fs) <= INPUTS[k]:
                P.add(n, qn, f"bad reasons {fs}")
            if any(set(r) != {"f", "text"} or not r.get("text") for r in R):
                P.add(n, qn, "a reason must be exactly {f, text}")
            cs = cards_of(q)
            if k == "trade" and (not q.get("get") or not q.get("give")):
                P.add(n, qn, "a trade needs cards on both sides")
            if k == "fa" and not (q.get("contract", {}).get("years", 0) >= 1 and q["contract"].get("text")):
                P.add(n, qn, "contract block incomplete")
            if k == "rule5" and not q.get("rule"):
                P.add(n, qn, "a Rule 5 question needs the rule")
            limit = MAX_CARDS_SCORED if q.get("scored") else MAX_CARDS_EXTRA
            if len(cs) > limit:
                P.add(n, qn, f"{len(cs)} cards (at most {limit})")
            for c in cs:
                _check_card(n, qn, k, c, P, reserve=bool(club.get("note")))
            bad = []
            _finite(q, "q", bad)
            if bad:
                P.add(n, qn, f"not-a-number at {bad}")
            a = answers.get((n, qn))
            if isinstance(a, Exception) or a is None:
                P.add(n, qn, f"sealed answer will not open: {a!r}")
                continue
            bad = []
            _finite(a, "answer", bad)
            if bad:
                P.add(n, qn, f"not-a-number in the answer at {bad}")
            if a.get("kind") != k:
                P.add(n, qn, "answer is for a different kind of question")
            if a.get("verdict") not in (0, 1, 2, 3):
                P.add(n, qn, f"bad verdict {a.get('verdict')!r}")
                continue
            key = a.get("key", [])
            if not (1 <= len(key) <= 2) or not set(key) <= set(fs):
                P.add(n, qn, f"key {key} is not among the reasons {fs}")
            if [r.get("f") for r in a.get("reasons", [])] != fs:
                P.add(n, qn, "the sealed reason list does not match the screen")
            memo = a.get("memo", {})
            for field in ("verdict", "summary", "hinge", "for", "against"):   # math may be folded away (reveal.fit_memo)
                if field not in memo:
                    P.add(n, qn, f"memo missing {field}")
            if memo.get("verdict") != cfg["calls"][a["verdict"]]:
                P.add(n, qn, "memo verdict is not the answer's verdict")
            for side in ("for", "against"):
                if len(memo.get(side, [])) > 2 or any(not b.get("text") or "tag" not in b for b in memo.get(side, [])):
                    P.add(n, qn, f"memo {side}: at most two bullets, each with its effect tag")
            for field in ("headline", "date_text", "me", "result_text"):
                if not a.get(field):
                    P.add(n, qn, f"answer missing {field}")
            if k == "trade" and (len(a.get("get", [])) != len(q.get("get", [])) or
                                 len(a.get("give", [])) != len(q.get("give", []))):
                P.add(n, qn, "the reveal names a different number of players than the cards show")
            if a.get("label") == TWIST:
                twists += q.get("scored", False)
            keys_all[key[0] if key else None] += 1
            if q.get("scored"):
                if k == "rule5":
                    P.add(n, qn, "a Rule 5 pick is never scored")
                yes += a["verdict"] <= 1
                kinds.add(k)
                keys_s[key[0] if key else None] += 1
                points.append(scoring.question_score(a["verdict"], key[0] if key else None, a, cfg))
            r5 += k == "rule5"
        if len(points) == n_scored and n_scored:
            if scoring.day_score(points, cfg) != 100:
                P.add(n, None, f"a perfect player scores {scoring.day_score(points, cfg)}, not 100", "day")
            if yes in (0, n_scored):
                P.add(n, None, f"Today's five are all one way ({yes} yes)", "day")
            if len(kinds) < 2:
                P.add(n, None, "Today's five need at least two kinds of move", "day")
            lim = 2 * n_scored / 5
            if keys_s and max(keys_s.values()) > lim:
                P.add(n, None, f"one key decides {max(keys_s.values())} of Today's five", "day")
            if keys_s["talent"] + keys_s["price"] > lim:
                P.add(n, None, "talent or price is the key in more than two of Today's five", "day")
            if twists > 1:
                P.add(n, None, "more than one twist in Today's five", "day")
            splits[yes] += 1
            if len(prev_split) >= 2 and prev_split[-1] == prev_split[-2] == yes:
                P.add(n, None, f"the same yes/no split ({yes}) three days running", "day")
            prev_split.append(yes)
        if len(qs) >= 6 and len(keys_all) < 3:
            P.add(n, None, f"only {len(keys_all)} different keys across the day", "day")
        if keys_all and max(keys_all.values()) > 4:
            P.add(n, None, f"one input is the key {max(keys_all.values())} times today", "day")
        if r5 > 1:
            P.add(n, None, f"{r5} Rule 5 picks (at most one)", "day")
        if scored:
            if len(cards_of(scored[0])) > MAX_CARDS_FIRST:
                P.add(n, 1, "slot 1 must be a short read (at most two cards)", "day")
            if len(scored) > 1 and scored[-1].get("label") != CLOSER:
                P.add(n, scored[-1].get("n"), f"the last scored slot must be labelled {CLOSER!r}", "day")
        mix = tuple(sorted(Counter(q.get("kind") for q in qs).items()))
        if len(prev_mix) >= 2 and prev_mix[-1] == prev_mix[-2] == mix:
            P.add(n, None, f"the same mix {mix} three days running", "day")
        prev_mix.append(mix)
    if len(days) >= 5 and n_scored == 5 and len(splits) < 2:
        P.add(0, None, f"the yes/no split never varies: {dict(splits)}", "day")


def _check_strip(n, qn, strip, P: Problems) -> None:
    if not strip:
        P.add(n, qn, "club panel has no strip")
        return
    cells = strip.get("cells", [])
    pos = [c.get("pos") for c in cells]
    if [p for p in STRIP_POS if p in pos] != pos or not {"C", "SS", "SP", "RP"} <= set(pos):
        P.add(n, qn, f"strip cells out of order or missing: {pos}")
    for c in cells:
        if c.get("band") not in BANDS or not isinstance(c.get("touched"), bool) or "rank" in c:
            P.add(n, qn, f"strip cell must be a band and a touched flag, never a rank: {c}")
    if strip.get("caption") != STRIP_CAPTION:
        P.add(n, qn, "strip caption is wrong")
    if not isinstance(strip.get("line"), str):
        P.add(n, qn, "strip has no text line")


PROSPECT_KEYS = {"type", "role", "pos", "age", "bats", "throws", "head", "scout", "pedigree", "standing", "lines",
                 "pt_label", "idx_label", "idx_note", "note"}


def _check_card(n, qn, kind, c, P: Problems, reserve: bool = False) -> None:
    t = c.get("type")
    if t not in ("mlb", "prospect", "ptbnl"):
        P.add(n, qn, f"unknown card type {t!r}")
        return
    if t == "mlb":
        if not (15 <= c.get("age", 0) <= 50) or not c.get("pos") or "lines" not in c:
            P.add(n, qn, "big-league card incomplete")
        for ln in c.get("lines", []):
            if ln.get("played") and (ln.get("war") is None or ln.get("pt") is None):
                P.add(n, qn, f"stat line without numbers: {ln}")
        if kind == "trade" and not c.get("control") and not reserve:
            P.add(n, qn, "trade card without a control tag")
    if t == "prospect":
        if not set(c) <= PROSPECT_KEYS or not c.get("head") or not c.get("scout"):
            P.add(n, qn, f"prospect card must be the one shape: {sorted(set(c) - PROSPECT_KEYS)}")
        for ln in c.get("lines", []):
            if "missing" in ln and ln["missing"] not in ("not on record", "not yet a pro"):
                P.add(n, qn, f"a missing season must say 'not on record': {ln}")


# ------------------------------------------------------------------ blindness
def forbidden_words(answers: dict) -> tuple:
    names, clubs = set(), set()
    for a in answers.values():
        if isinstance(a, Exception):
            continue
        for side in ("get", "give"):
            for p in a.get(side, []):
                names.add(p["name"])
        if "player" in a:
            names.add(a["player"]["name"])
        for k in ("me", "them"):
            if a.get(k):
                clubs.add(a[k])
    words = set()
    for full in names:
        words.add(full)
        parts = full.replace(".", " ").split()
        if len(parts) >= 2:
            words.add(parts[-1])
    for full in clubs:
        words.add(full)
        parts = full.split()
        for i in range(1, len(parts)):
            words.add(" ".join(parts[i:]))
            words.add(" ".join(parts[:i]))
    keep = set()
    for w in words:
        toks = tuple(_norm(w))
        if not toks or (len(toks) == 1 and (len(toks[0]) < 3 or toks[0].lower() in VOCAB)):
            continue
        keep.add(toks)
    return keep, names, clubs


def _find_forbidden(s: str, words: set, longest: int):
    toks = _norm(s)
    for size in range(1, min(longest, len(toks)) + 1):
        for i in range(len(toks) - size + 1):
            gram = tuple(toks[i:i + size])
            if gram in words:
                return " ".join(gram)
    return None


def check_blind(days: list, answers: dict, P: Problems) -> dict:
    words, names, clubs = forbidden_words(answers)
    longest = max((len(w) for w in words), default=0)
    ids = {a["id"] for a in answers.values() if not isinstance(a, Exception) and a.get("id")}
    for _f, day in days:
        n = day.get("day")
        for q in day.get("questions", []):
            pub = public(q)
            for s in _strings(pub):
                for rx, what in ((YEAR, "a year"), (SOURCE_ID, "a source id"), (LEAGUE, "a league name"),
                                 (BALLPARK, "a ballpark"), (STANCE, "the club's stance")):
                    m = rx.search(s)
                    if m:
                        P.add(n, q.get("n"), f"{what} ({m.group(0)}) shows before the answer: {s!r}", "blind")
                hit = _find_forbidden(s, words, longest)
                if hit:
                    P.add(n, q.get("n"), f"a name or club ({hit!r}) shows before the answer: {s!r}", "blind")
                if any(i in s for i in ids):
                    P.add(n, q.get("n"), "a decision id shows before the answer", "blind")
            for x in _numbers(pub):
                if isinstance(x, int) and 1850 <= x <= 2100:
                    P.add(n, q.get("n"), f"a number that reads as a year ({x}) shows before the answer", "blind")
    return {"names_checked": len(names), "clubs_checked": len(clubs)}


# ------------------------------------------------------------------ words: truth on screen, banned words, lengths
def screen_numbers(q: dict, skip_reasons: bool = True) -> set:
    pub = public(q)
    if skip_reasons:
        pub = {k: v for k, v in pub.items() if k != "reasons"}
    out = set()
    for s in _strings(pub):
        out.update(_canon(x) for x in NUM.findall(s))
    for x in _numbers(pub):
        out.add(_canon(str(x)))
    return out


def _canon(x: str) -> str:
    try:
        v = abs(float(x))
    except ValueError:
        return x
    return str(int(v)) if v == int(v) else f"{v:g}"


def _banned(s: str):
    low = s.lower()
    for w in BANNED + VERDICT_WORDS:
        if w in low:
            return w
    return None


def check_words(days: list, answers: dict, P: Problems) -> dict:
    worst = {"prose": 0, "reveal": 0, "memo": 0}
    for _f, day in days:
        n = day.get("day")
        for q in day.get("questions", []):
            qn = q.get("n")
            seen = screen_numbers(q)
            for r in q.get("reasons", []):
                t = r.get("text", "")
                if reason_lines(t) > REASON_LINES_MAX:
                    P.add(n, qn, f"reason on {reason_lines(t)} lines at 390 px (at most {REASON_LINES_MAX}): {t!r}", "length")
                for x in NUM.findall(t):
                    if _canon(x) not in seen:
                        P.add(n, qn, f"the reason's number {x} is not on the question screen: {t!r}", "truth")
            for s in _strings(public(q)):
                w = _banned(s)
                if w:
                    P.add(n, qn, f"banned word {w!r} before the answer: {s!r}", "banned")
            a = answers.get((n, qn))
            if not isinstance(a, dict):
                continue
            m = a.get("memo", {})
            for s in _strings(m):
                w = _banned(s)
                if w:
                    P.add(n, qn, f"banned word {w!r} in the memo: {s!r}", "banned")
            if len(m.get("summary", "")) > SUMMARY_MAX:
                P.add(n, qn, f"summary over {SUMMARY_MAX} characters", "length")
            if len(m.get("hinge", "")) > HINGE_MAX:
                P.add(n, qn, f"hinge over {HINGE_MAX} characters: {m.get('hinge')!r}", "length")
            pw, rw, mw = prose_words(q), reveal_words(a, q), memo_words(a, q)
            men = men_in(q)
            pmax, rmax = prose_max(men), reveal_max(men)
            worst = {"prose": max(worst["prose"], pw - pmax), "reveal": max(worst["reveal"], rw - rmax),
                     "memo": max(worst["memo"], mw - MEMO_MAX)}
            if pw > pmax:
                P.add(n, qn, f"{pw} words of question prose (at most {pmax} for {men} men)", "budget")
            if rw > rmax:
                P.add(n, qn, f"{rw} words on the reveal before any tap (at most {rmax} for {men} men)", "budget")
            if mw > MEMO_MAX:
                P.add(n, qn, f"{mw} words of memo prose (at most {MEMO_MAX}, the table not counted)", "budget")
            if a.get("ledger") and len(a["ledger"].get("rows", [])) > TABLE_MEN_MAX:
                P.add(n, qn, f"{len(a['ledger']['rows'])} men in the table (at most {TABLE_MEN_MAX})", "budget")
            if not q.get("sum", {}).get("get") or not q.get("sum", {}).get("give"):
                P.add(n, qn, "the GET/GIVE row is missing", "budget")
    return {"words_under_limit_closest": worst}


# ------------------------------------------------------------------ repeats
def check_repeats(days: list, answers: dict, P: Problems, days_dir: Path, ledger_path: Path) -> None:
    seen: dict = {}
    for _f, day in days:
        n = day.get("day")
        players: dict = {}
        for q in day.get("questions", []):
            a = answers.get((n, q.get("n")))
            if not isinstance(a, dict):
                continue
            base = a["id"].split("-")[0]
            if base in seen:
                P.add(n, q["n"], f"repeats the decision used on day {seen[base][0]} q{seen[base][1]}", "repeat")
            seen[base] = (n, q["n"])
            who = [p["name"] for side in ("get", "give") for p in a.get(side, [])] + \
                  ([a["player"]["name"]] if "player" in a else [])
            for name in who:
                if name in players and name != "PTBNL":
                    P.add(n, q["n"], f"{name} already appears in q{players[name]} today", "repeat")
                players[name] = q["n"]
    index = days_dir / "index.json"
    if not index.exists() or json.loads(index.read_text()).get("days") != len(days):
        P.add(0, None, "site/days/index.json does not match the number of day files", "repeat")
    if ledger_path.exists():
        ledger = json.loads(ledger_path.read_text())
        for _f, day in days:
            n = day["day"]
            ids = [answers[(n, q["n"])]["id"] for q in day["questions"] if isinstance(answers.get((n, q["n"])), dict)]
            if ledger.get("days", {}).get(str(n)) != ids:
                P.add(n, None, "the ledger lists different questions from the file", "repeat")
        if len(ledger.get("days", {})) != len(days):
            P.add(0, None, "the ledger and the day files disagree on how many days exist", "repeat")
    else:
        P.add(0, None, "pipeline/ledger.json is missing", "repeat")


# ------------------------------------------------------------------ checks that do not reuse the templates
def check_text(days: list, answers: dict, P: Problems) -> dict:
    """Read from the printed text and cards alone (the 15 December check: the truth check re-runs the template
    that wrote a sentence, so it cannot see a template that is wrong in itself): no two reasons on a question
    are one fact (words.same_fact_twins), and no sentence says a figure comes from a man's record when it is
    not within reach of the seasons printed on his card (words.record_claims)."""
    from .words import ending_claims, record_claims, same_fact_twins
    n_q = 0
    for _f, day in days:
        n = day["day"]
        for q in day["questions"]:
            a = answers.get((n, q["n"]))
            if not isinstance(a, dict):
                continue
            n_q += 1
            for i, j, why in same_fact_twins(q):
                P.add(n, q["n"], f"reasons {i + 1} and {j + 1} are the same fact ({why})", "same fact")
            for why in record_claims(q, a):
                P.add(n, q["n"], why, "record claim")
            for why in ending_claims(a):
                P.add(n, q["n"], why, "ending")
    return {"text_checked": n_q}


# ------------------------------------------------------------------ lazy players
def scored_views(days: list, answers: dict, kinds=("trade", "fa")) -> list:
    out = []
    for _f, day in days:
        for q in day.get("questions", []):
            a = answers.get((day["day"], q["n"]))
            if isinstance(a, dict) and q.get("scored") and q.get("kind") in kinds:
                out.append(lazy.view_of(q, a))
    return out


def check_lazy(days: list, answers: dict, P: Problems) -> dict:
    """Pass 4: every pairing of a card-only call rule with a reason rule (lazy.py) on the scored sets, none above
    lazy.LIMIT; the held-out reason model on each of its four splits too. For information only, no limit: the
    card model (how much of the sharp call the question screen gives away), and the players that read the reasons
    to choose the call (possible only with lock_call false)."""
    views = scored_views(days, answers)
    tb = lazy.table(views)
    if not tb:
        return {}
    for k, v in tb.items():
        if v > lazy.LIMIT:
            P.add(0, None, f"lazy pairing '{k}' averages {v} of 100 on the scored sets (limit {lazy.LIMIT})", "lazy")
    by_day = {}
    for _f, day in days:
        for q in day.get("questions", []):
            a = answers.get((day["day"], q["n"]))
            if isinstance(a, dict) and q.get("scored") and q.get("kind") in ("trade", "fa"):
                by_day.setdefault(day["day"], []).append(lazy.view_of(q, a))
    held = lazy.heldout_pairs(by_day)
    # a split is held to the limit once its test half is big enough to mean something (a five-day sandbox tests a
    # model fitted on ten questions); the shipped days are far above it
    sizes = {name: len(te) for name, _tr, te in lazy._splits(by_day)}
    for k, res in held.items():
        for split, v in res.items():
            if split != "worst" and sizes.get(split, 0) >= lazy.HELDOUT_MIN_TEST and v > lazy.LIMIT:
                P.add(0, None, f"lazy pairing '{k}' ({split}) scores {v} of 100 on days it never saw (limit {lazy.LIMIT})", "lazy")
    scores = {**tb, **{k: res["worst"] for k, res in held.items() if "worst" in res}}
    r5 = [lazy.view_of(q, answers[(d["day"], q["n"])]) for _f, d in days for q in d["questions"]
          if q.get("kind") == "rule5" and isinstance(answers.get((d["day"], q["n"])), dict)]
    return {"lazy_scores": scores, "lazy_heldout": held,
            "lazy_top": dict(sorted(scores.items(), key=lambda kv: -kv[1])[:8]),
            "for_information_card_model": lazy.card_model_heldout(by_day),
            "for_information_only_if_the_call_could_be_changed": lazy.readers_table(views, by_day),
            "lazy_rule5_unscored": dict(sorted(lazy.table(r5).items(), key=lambda kv: -kv[1])[:3])}


# ------------------------------------------------------------------ truth (needs the graded pool, not the raw data)
def check_truth(days: list, answers: dict, P: Problems) -> dict:
    """Every sentence a player reads, re-derived from its question's Grade: each reason through its template's
    truth function, and each memo sentence (summary, hinge, fairness line, every bullet) through its memo
    template, which states the condition under which it is true and is re-evaluated here on the numbers it
    quotes. Each bullet's side and tag must agree with the grade. Runs in the ordinary check whenever the
    graded pool is on disk (python -m pipeline.pool); without it the check is reported as skipped."""
    try:
        from . import explain, fit, pool
        consts = fit.load()
        by_id = {d.id: d for d in pool.load()}
    except Exception as exc:                      # no data on this machine: say so, do not pass silently
        return {"truth_check": f"skipped: the graded pool could not be loaded ({type(exc).__name__})"}
    n_reasons = n_memo = n_ledger = 0
    for _f, day in days:
        n = day["day"]
        for q in day["questions"]:
            a = answers.get((n, q["n"]))
            if not isinstance(a, dict):
                continue
            d = by_id.get(a.get("id"))
            if d is None or d.grade is None:
                P.add(n, q["n"], f"{a.get('id')} is not in the graded pool", "truth")
                continue
            g = d.grade
            tpls = {r["f"]: r["tpl"] for r in a.get("reasons", [])}
            for r in q.get("reasons", []):
                n_reasons += 1
                why = explain.check_template(g, consts, tpls.get(r["f"], "?"), r["text"])
                if why:
                    P.add(n, q["n"], f"reason {r['f']}: {why}", "truth")
            m = a.get("memo", {})
            t = m.get("tpl", {})
            for part in ("summary", "hinge", "fair"):
                if m.get(part) is None:
                    continue
                n_memo += 1
                if part not in t:
                    P.add(n, q["n"], f"memo {part} has no template id", "truth")
                    continue
                why = explain.check_memo(g, consts, t[part], m[part])
                if why:
                    P.add(n, q["n"], f"memo {part}: {why}", "truth")
            for side, want in (("for", 1), ("against", -1)):
                for b in m.get(side, []):
                    n_memo += 1
                    why = explain.check_memo(g, consts, b.get("tpl", "?"), b.get("text", ""))
                    if why:
                        P.add(n, q["n"], f"memo bullet {b.get('f')}: {why}", "truth")
                    dlt = g.deltas.get(b.get("f"), 0.0)
                    if (dlt > 0) != (want > 0) or abs(dlt) < 1e-9:
                        P.add(n, q["n"], f"memo bullet {b.get('f')} sits under {side!r} but the input pulls the other way", "truth")
                    if b.get("tag", "") != explain.effect_tag(g, b.get("f")):
                        P.add(n, q["n"], f"memo bullet {b.get('f')}: tag {b.get('tag')!r} is not what removing it does", "truth")
            if m.get("why_young") and m["why_young"] != explain.absurd_line(g):
                P.add(n, q["n"], "the P7 explanation does not match the grade", "truth")
            for x in m.get("math", []):
                n_memo += 1
                if x not in explain.math_lines(g, consts):
                    P.add(n, q["n"], f"arithmetic line not from the grade: {x!r}", "truth")
            # every trade reason is about the man (or men) its input is really about (Grade.parts)
            for r in a.get("reasons", []):
                if not explain.about_right_man(g, r.get("tpl", "?"), r.get("f")):
                    P.add(n, q["n"], f"reason {r.get('f')} is not about the man its input turns on ({r.get('tpl')})", "truth")
            n_ledger += check_ledger(g, consts, a, lambda msg: P.add(n, q["n"], msg, "truth"))
    return {"truth_checked": {"reasons": n_reasons, "memo_sentences": n_memo, "ledger_numbers": n_ledger}}


def check_ledger(g, consts: dict, a: dict, bad) -> int:
    """The reveal's ledger against the Grade: every worth, the roster fit, the race line and the net re-derived
    (explain.ledger), each printed as the page prints it; each big leaguer's seasons, projected WAR and pay
    quoted as the grade has them; his position and age as on the day; and the printed lines adding up to the
    printed net. Returns how many numbers were checked."""
    import re as _re
    from . import explain, reveal
    L = explain.ledger(g, consts)
    S = a.get("ledger")
    if L is None:
        if S:
            bad("a ledger is shown for a decision that has none")
        return 0
    if not S:
        bad("a trade or signing without its ledger")
        return 0
    k = 0
    if len(S.get("rows", [])) != len(L["rows"]):
        bad("the ledger does not list every man in the deal")
        return 0
    avs = {"in": g.gets, "out": g.gives}
    later = any(reveal.later_gap(w) and not gt.get("reserve") for w, gt in zip(L["rows"], S["rows"]))
    if later != (reveal.LATER_NOTE in (S.get("note") or "")):
        bad("the note that later seasons count less is " + ("missing" if later else "shown where no row needs it"))
    for want, got in zip(L["rows"], S["rows"]):
        k += 1
        if got.get("side") != want["side"] or abs(got.get("w", 99) - want["worth"]) > 1e-9 or \
                got.get("worth") != reveal.signed(want["worth"]):
            bad(f"ledger worth for {got.get('name')!r} is not the grade's ({got.get('worth')} against {want['worth']})")
        av = avs[want["side"]][want["i"]]
        det = got.get("detail", "")
        if want["kind"] == "mlb":
            k += 3
            if got.get("label") != f"{av.state.pos}, {int(av.state.age)}":
                bad(f"ledger label for {got.get('name')!r} is not his position and age on the day")
            reserve = (f"{reveal.RESERVE_ROW};" in det and explain.is_reserve(av)
                       and explain.w1(want["pay"]) == explain.w1(0.0))
            pay_ok = f"pay {explain.w1(want['pay'])} wins;" in det or reserve
            if reserve and reveal.RESERVE_NOTE not in (S.get("note") or ""):
                bad(f"ledger line for {got.get('name')!r} says pay is not counted, but the table does not say why")
            if f": {explain.w1(want['war'])} WAR, " not in det or not pay_ok:
                bad(f"ledger line for {got.get('name')!r} does not quote the grade's WAR and pay")
            nums = _re.match(r"(Next season|This season|(\d+) seasons|(\d+)-year deal):", det)
            if not nums:
                bad(f"ledger line for {got.get('name')!r} does not say how many seasons")
            else:
                n_said = 1 if nums.group(1) in ("Next season", "This season") else int(nums.group(2) or nums.group(3))
                if n_said != want["seasons"]:
                    bad(f"ledger line for {got.get('name')!r} says {n_said} seasons, the grade holds him {want['seasons']}")
        elif want.get("reach"):
            k += 1
            if not (det.lower().startswith(f"{want['reach']} reach the majors;") and got.get("band") == want["band"]):
                bad(f"ledger line for {got.get('name')!r} does not quote his rating and chance of arriving")
        elif "the usual" not in det:
            bad(f"ledger line for {got.get('name')!r} should say he counts as the usual one")
    foot = {r.get("k"): r for r in S.get("foot", [])}
    for key, val in (("fit", L["fit"]), ("race", L["race"]), ("net", L["net"])):
        if val is None:
            if key in foot:
                bad(f"ledger shows a {key} line the grade does not have")
            continue
        k += 1
        r = foot.get(key)
        if r is None or abs(r.get("w", 99) - val) > 1e-9 or r.get("worth") != reveal.signed(val):
            bad(f"ledger {key} line is not the grade's ({None if r is None else r.get('worth')} against {val})")
    if foot.get("net", {}).get("label") != f"Net: {L['verdict']}":
        bad("ledger net line does not carry the sharp call")
    tot = sum(r.get("w", 0.0) for r in S["rows"]) + sum(r.get("w", 0.0) for kk, r in foot.items() if kk in ("fit", "race"))
    if abs(round(tot, 1) - foot.get("net", {}).get("w", 99)) > 1e-9:
        bad("the ledger's lines do not add up to its net")
    return k


# ------------------------------------------------------------------ render (needs node and playwright)
def check_render(P: Problems, days_dir: Path = DAYS) -> dict:
    """Runs tests/e2e/render_check.cjs: every question and reveal drawn by the game's own view.js at 360, 390
    and 430 wide in all three looks, measured against the P1/P2 budgets and checked for anything wider than
    the window or cut off. Only for the shipped site/ folder."""
    import subprocess
    script = ROOT / "tests" / "e2e" / "render_check.cjs"
    try:
        r = subprocess.run(["node", str(script)], cwd=ROOT, capture_output=True, text=True, timeout=1800)
    except Exception as exc:
        P.add(0, None, f"the render check could not run: {exc}", "render")
        return {}
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("==", "   question", "   with", "   reasons", "   reason text"))]
    if r.returncode != 0:
        for ln in r.stdout.splitlines():
            if "FAIL" in ln or "ERROR" in ln:
                P.add(0, None, ln.strip(), "render")
        if not any("FAIL" in ln for ln in r.stdout.splitlines()):
            P.add(0, None, f"the render check failed: {(r.stderr or r.stdout)[-400:]}", "render")
    return {"render": lines}


# ------------------------------------------------------------------ deep checks (need the data)
DEEP_RUN_WORDS = "You were all but in; what he adds counts in October"


def check_deep(days: list, answers: dict, P: Problems) -> dict:
    from . import cards, explain, fit, metric, pool, reveal, seasons
    consts = fit.load()
    by_id = {d.id: d for d in pool.load()}
    ps = metric.player_seasons()
    season_row = {(r.pid, int(r.year)): r for r in ps.itertuples(index=False)}
    stat_lines = sentences = absurd = 0
    for _f, day in days:
        n = day["day"]
        for q in day["questions"]:
            a = answers.get((n, q["n"]))
            if not isinstance(a, dict):
                continue
            d = by_id.get(a["id"])
            if d is None or d.grade is None:
                P.add(n, q["n"], f"{a['id']} is not in the graded pool", "deep")
                continue
            if not d.ok:
                P.add(n, q["n"], f"{a['id']} no longer qualifies: {d.why_not}", "deep")
            g = d.grade
            fresh = cards.question(d, consts)
            pub = {k: v for k, v in public(q).items() if k not in ("n", "scored", "section", "label")}
            if json.dumps(fresh, sort_keys=True) != json.dumps(pub, sort_keys=True):
                P.add(n, q["n"], "the cards in the file differ from what the pipeline builds today", "deep")
            ans = reveal.answer(d, consts)
            if explain.is_twist(g):
                ans["label"] = TWIST
            if json.dumps(ans, sort_keys=True) != json.dumps(a, sort_keys=True):
                P.add(n, q["n"], "the sealed answer differs from what the pipeline builds today", "deep")
            # TRUTH: every reason through its template's truth function
            tpls = {r["f"]: r["tpl"] for r in a.get("reasons", [])}
            for r in q.get("reasons", []):
                sentences += 1
                why = explain.check_template(g, consts, tpls.get(r["f"], "?"), r["text"])
                if why:
                    P.add(n, q["n"], f"reason {r['f']}: {why}", "truth")
            # TRUTH: the memo's own rules
            m = a.get("memo", {})
            hinge = m.get("hinge", "")
            sentences += 1
            if hinge.startswith("Take away") and g.key[0] not in g.hinges:
                P.add(n, q["n"], "'Take away X' is written for an input that does not flip the verdict", "truth")
            if g.hinges and hinge.startswith("Nothing flips"):
                P.add(n, q["n"], "the memo says nothing flips this one, but an input does", "truth")
            if not g.hinges and not hinge.startswith("Nothing flips this one on its own."):
                P.add(n, q["n"], "no input flips this one: the hinge must say so", "truth")
            if hinge.startswith("Only") and not explain.pulls_against(g, g.key[0]):
                P.add(n, q["n"], "'Only X keeps this from ...' but the key does not pull against the verdict", "truth")
            if g.kind != "rule5" and re.search(r"\b(need|needs|hole|weak spot|weakest spot|weakest position|depth chart)\b",
                                               m.get("summary", ""), re.I) and \
                    "need" not in g.key and "need" not in g.hinges:
                P.add(n, q["n"], "the summary leans on roster need, which neither decides nor flips this one", "truth")
            for s in _strings(m):
                if "October" in s and "all but in" in s and DEEP_RUN_WORDS not in s:
                    P.add(n, q["n"], "deep-run wording must say what he adds counts in October", "truth")
            for s in _strings(m):
                sentences += 1
            if g.kind == "trade" and explain.absurd_pair(g):
                absurd += 1
                if not m.get("why_young"):
                    P.add(n, q["n"], "P7: a young big leaguer valued like a proven regular, with no explanation", "absurd")
            shown = cards_of(q)
            for card, av in zip(shown, g.gets + g.gives):
                if card.get("type") != "mlb":
                    continue
                st = av.state
                lines = list(card["lines"])
                if lines and lines[0]["label"] == "This season so far":
                    cur = lines.pop(0)
                    full = season_row.get((st.pid, st.season))
                    if cur.get("played") and full is not None:
                        pt_full = float(full.pa) if card["pt_label"] == "PA" else float(full.ipouts) / 3.0
                        pt_card = float(cur["pt"]) if card["pt_label"] == "PA" else \
                            int(cur["pt"].split(".")[0]) + int(cur["pt"].split(".")[1]) / 3.0
                        if pt_card > pt_full + 0.01:
                            P.add(n, q["n"], "this-season playing time exceeds his whole season", "deep")
                for k, ln in enumerate(lines, start=1):
                    stat_lines += 1
                    row = season_row.get((st.pid, st.season - k))
                    if not ln.get("played"):
                        if row is not None and (row.pa + row.ipouts) > 0:
                            P.add(n, q["n"], f"card says he did not play {k} season(s) back but the tables say he did", "deep")
                        continue
                    if row is None:
                        P.add(n, q["n"], f"card shows a season {k} back that is not in the tables", "deep")
                        continue
                    b = seasons.season_bounds().get(st.season - k)
                    sc = 162.0 / b[2] if (b and b[2] < cards.SHORT_SEASON_GAMES) else 1.0
                    if abs(ln["war"] - round(float(row.war) * sc, 1)) > 0.051:
                        P.add(n, q["n"], f"WAR {k} season(s) back is {ln['war']} on the card, {row.war * sc:.2f} in the tables", "deep")
    return {"stat_lines_checked": stat_lines, "sentences_checked": sentences, "absurd_pairs": absurd}


# ------------------------------------------------------------------ report
def summary(days: list, answers: dict, cfg: dict) -> dict:
    kinds, verdicts, keys, keys_scored = Counter(), Counter(), Counter(), Counter()
    worst_day, race_days, need_days, splits = Counter(), 0, 0, Counter()
    for _f, day in days:
        dk = Counter()
        has_race = has_need = False
        yes = 0
        for q in day["questions"]:
            a = answers[(day["day"], q["n"])]
            kinds[q["kind"]] += 1
            verdicts[(q["kind"], cfg["calls"][a["verdict"]])] += 1
            keys[a["key"][0]] += 1
            dk[a["key"][0]] += 1
            if q.get("scored"):
                keys_scored[(q["kind"], a["key"][0])] += 1
                yes += a["verdict"] <= 1
                has_race |= "race" in a["key"] or "race" in a.get("memo", {}).get("hinge", "").lower()
                has_need |= "roster" in a.get("memo", {}).get("hinge", "").lower() and a["memo"]["hinge"].startswith("Take")
        for k, v in dk.items():
            worst_day[k] = max(worst_day[k], v)
        race_days += has_race
        need_days += has_need
        splits[yes] += 1
    # deal shape on the scored trades (15 December review: "scored trades lean one way by shape")
    shape = Counter()
    for _f, day in days:
        for q in day["questions"]:
            if q.get("scored") and q["kind"] == "trade":
                mi = sum(1 for c in q["get"] if c.get("type") == "prospect")
                mo = sum(1 for c in q["give"] if c.get("type") == "prospect")
                sh = "prospects in" if mi > mo else "prospects out" if mo > mi else "even"
                shape[(sh, "yes" if answers[(day["day"], q["n"])]["verdict"] <= 1 else "no")] += 1
    shape_yes = {sh: f"{shape[(sh, 'yes')]} yes / {shape[(sh, 'no')]} no"
                 for sh in ("prospects in", "prospects out", "even")}
    return {"shape_scored_trades": shape_yes, "days": len(days), "kinds": dict(kinds),
            "verdicts": {f"{k}:{v}": c for (k, v), c in sorted(verdicts.items())},
            "key_overall": dict(keys.most_common()), "key_most_in_one_day": dict(worst_day),
            "key_scored": {f"{k}:{f}": c for (k, f), c in sorted(keys_scored.items())},
            "days_with_race_key_or_hinge": race_days, "yes_splits": dict(sorted(splits.items()))}


def run(days_dir: Path = DAYS, ledger_path: Path = LEDGER, deep: bool = False, truth: bool = True,
        render: bool = False) -> tuple:
    cfg = scoring.load_config()
    days = load_days(days_dir)
    P = Problems()
    if not days:
        P.add(0, None, "no day files found")
        return P, {}
    answers = open_answers(days)
    check_shape(days, answers, cfg, P)
    info = check_blind(days, answers, P)
    info.update(check_words(days, answers, P))
    check_repeats(days, answers, P, days_dir, ledger_path)
    if not any(isinstance(a, Exception) for a in answers.values()):
        info.update(check_text(days, answers, P))
        info.update(check_lazy(days, answers, P))
        if truth or deep:
            info.update(check_truth(days, answers, P))
        if render:
            info.update(check_render(P, days_dir))
        if deep:
            info.update(check_deep(days, answers, P))
        try:
            info.update(summary(days, answers, cfg))
        except Exception as exc:          # a malformed file is already reported above
            info["summary_error"] = repr(exc)
    return P, info


def main() -> None:
    ap = argparse.ArgumentParser(description="Check every day file before it ships.")
    ap.add_argument("--deep", action="store_true", help="also rebuild every question and sentence from the data")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    ap.add_argument("--fast", action="store_true", help="skip the sentence-truth check (it loads the graded pool)")
    ap.add_argument("--render", action="store_true",
                    help="also draw every screen in a browser and measure it (tests/e2e/render_check.cjs)")
    args = ap.parse_args()
    problems, info = run(deep=args.deep, truth=not args.fast, render=args.render or args.deep)
    if problems:
        for p in problems[:200]:
            print("FAIL", p)
        print(f"\n{len(problems)} problem(s) in checks {sorted(problems.checks())}. Nothing should ship until this is clean.")
    if args.json:
        print(json.dumps(info, indent=1))
    else:
        if not problems:
            print(f"OK: {info.get('days')} days, {sum(info.get('kinds', {}).values())} questions, no problems found"
                  f"{' (deep check included)' if args.deep else ''}.")
        for k, v in info.items():
            print(f"  {k}: {v}")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
