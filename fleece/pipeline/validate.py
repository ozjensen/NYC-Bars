"""Check every day file before it can ship.

Run:  python -m pipeline.validate           the file checks (need nothing but site/)
      python -m pipeline.validate --deep    also re-derive every question from the data and compare

Exit code 0 = every day passed. Any failure prints the day, the question and the reason.

What is checked, in plain English
---------------------------------
Shape      every day has ten questions; each has a kind, a club situation, cards, three or four
           chips, and a sealed answer that opens with that day's key.
Blind      the part shown before the answer contains no player name, no club name or city, no
           four-digit year, and no source id. (Names and clubs are taken from the sealed answers
           of ALL days, so a name leaking into a different day's card is caught too.)
Answer     verdict is one of the four; one or two key factors, each among the chips on screen;
           two or three plain-English reasons; a result; every number is a real number.
No repeats no decision appears twice anywhere; no player appears twice in one day; day numbers
           run 1..N with no gaps; the ledger and index agree with the files.
Fair       a perfect player scores exactly 100 on every day; every day has at least two "yes"
           and two "no" answers.
Deep       (with --deep) each question is rebuilt from the graded pool and must match the file
           byte for byte; each decision must still qualify; every stat line on a card is compared
           with the season tables directly (a line labelled "last season" must be that season and
           no later one; "this season so far" can never exceed the full season).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

from . import scoring

ROOT = Path(__file__).resolve().parent.parent
DAYS = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"

KINDS = {"trade": {"price", "record", "age", "control", "risk"},
         "fa": {"price", "record", "age", "length", "risk"},
         "rule5": {"record", "roster", "age", "risk"}}
YEAR = re.compile(r"(?<![\d.])(1[89]\d\d|20\d\d)(?![\d.])")
SOURCE_ID = re.compile(r"\b[a-z]{2,7}[a-z0-9']\d{2,3}\b")      # Lahman (ryanno01) and Retrosheet (ryann001) player ids
# words that are both ordinary card vocabulary and somebody's surname or a club nickname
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
         # the month of the decision is on every card ("May" and "August" are also surnames)
         "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
         "november", "december"}
WORD = re.compile(r"[A-Za-z]+")


def _norm(s: str) -> list:
    """A string as a list of plain words: 'T.J. Mathews' -> ['T', 'J', 'Mathews']."""
    return WORD.findall(s)


class Problems(list):
    def add(self, day, q, msg):
        self.append(f"day {day}{'' if q is None else f' q{q}'}: {msg}")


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
    """Every string VALUE in a JSON object (keys are ours and never carry data)."""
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
    """(day, n) -> unsealed answer, or an Exception if it will not open."""
    out = {}
    for _f, day in days:
        for q in day.get("questions", []):
            try:
                out[(day.get("day"), q.get("n"))] = scoring.unseal(q["sealed"], scoring.seal_seed(day["day"], q["n"]))
            except Exception as exc:          # reported by check_shape
                out[(day.get("day"), q.get("n"))] = exc
    return out


def forbidden_words(answers: dict) -> tuple:
    """Every player name and club name that appears in any sealed answer."""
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
            words.add(parts[-1])                       # surname alone
    for full in clubs:
        words.add(full)
        parts = full.split()
        for i in range(1, len(parts)):
            words.add(" ".join(parts[i:]))             # "Red Sox", "Sox", "Athletics" ...
            words.add(" ".join(parts[:i]))             # "Boston", "New York", "Kansas City" ...
    keep = set()
    for w in words:
        toks = tuple(_norm(w))
        if not toks or (len(toks) == 1 and (len(toks[0]) < 3 or toks[0].lower() in VOCAB)):
            continue
        keep.add(toks)
    return keep, names, clubs


def _find_forbidden(s: str, words: set, longest: int):
    """The first forbidden name or club found in `s` as whole words (case-sensitive), or None."""
    toks = _norm(s)
    for size in range(1, min(longest, len(toks)) + 1):
        for i in range(len(toks) - size + 1):
            gram = tuple(toks[i:i + size])
            if gram in words:
                return " ".join(gram)
    return None


def check_shape(days: list, answers: dict, cfg: dict, P: Problems) -> None:
    per_day = cfg["questions_per_day"]
    for i, (f, day) in enumerate(days, start=1):
        n = day.get("day")
        if f.name != f"{n:04d}.json" or n != i:
            P.add(n, None, f"file {f.name} holds day {n}; days must run 1..N with no gaps")
        qs = day.get("questions", [])
        if len(qs) != per_day:
            P.add(n, None, f"{len(qs)} questions, expected {per_day}")
        if [q.get("n") for q in qs] != list(range(1, len(qs) + 1)):
            P.add(n, None, "questions are not numbered 1..10 in order")
        yes = no = 0
        points = []
        for q in qs:
            k, qn = q.get("kind"), q.get("n")
            if k not in KINDS:
                P.add(n, qn, f"unknown kind {k!r}")
                continue
            for field in ("club", "ask", "chips", "sealed"):
                if not q.get(field):
                    P.add(n, qn, f"missing {field}")
            club = q.get("club", {})
            if not club.get("line") or not isinstance(club.get("in_season"), bool):
                P.add(n, qn, "club situation incomplete")
            chips = q.get("chips", [])
            if not (3 <= len(chips) <= 4) or len(set(chips)) != len(chips) or not set(chips) <= KINDS[k]:
                P.add(n, qn, f"bad chips {chips}")
            if not set(chips) <= set(cfg["factors"]):
                P.add(n, qn, f"a chip has no label in config.json: {chips}")
            if k == "trade":
                if not q.get("get") or not q.get("give"):
                    P.add(n, qn, "a trade needs cards on both sides")
                cards_ = q.get("get", []) + q.get("give", [])
            else:
                cards_ = [q.get("player", {})]
                if k == "fa" and not (q.get("contract", {}).get("years", 0) >= 1 and q["contract"].get("paid_wins", 0) > 0
                                      and q["contract"].get("text")):
                    P.add(n, qn, "contract block incomplete")
                if k == "rule5" and not (q.get("rule") and q.get("player", {}).get("pedigree")):
                    P.add(n, qn, "Rule 5 question needs the rule and a pedigree line")
            for c in cards_:
                t = c.get("type")
                if t not in ("mlb", "minor", "ptbnl", "prospect"):
                    P.add(n, qn, f"unknown card type {t!r}")
                if t in ("minor", "ptbnl") and set(c) != {"type", "title", "note"}:
                    P.add(n, qn, "a minor-league card must be the generic card and nothing else")
                if t == "mlb":
                    if not (15 <= c.get("age", 0) <= 50) or not c.get("pos") or not c.get("lines"):
                        P.add(n, qn, "big-league card incomplete")
                    for ln in c.get("lines", []):
                        if ln.get("played") and (ln.get("war") is None or ln.get("pt") is None):
                            P.add(n, qn, f"stat line without numbers: {ln}")
                    if k == "trade" and not c.get("control"):
                        P.add(n, qn, "trade card without a control line")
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
            if not (1 <= len(key) <= 2) or not set(key) <= set(chips):
                P.add(n, qn, f"key factor {key} is not among the chips {chips}")
            if a.get("result") not in (-1, 0, 1):
                P.add(n, qn, f"bad result {a.get('result')!r}")
            why = a.get("why", [])
            if not (1 <= len(why) <= 3) or any(not w.get("text") for w in why):
                P.add(n, qn, "the explanation needs one to three reasons")
            if why and not any(w.get("key") for w in why):
                P.add(n, qn, "the key factor is not among the reasons shown")
            for field in ("verdict_line", "headline", "date_text", "me", "result_text"):
                if not a.get(field):
                    P.add(n, qn, f"answer missing {field}")
            if k == "trade" and (len(a.get("get", [])) != len(q.get("get", [])) or len(a.get("give", [])) != len(q.get("give", []))):
                P.add(n, qn, "the reveal names a different number of players than the cards show")
            yes += a["verdict"] <= 1
            no += a["verdict"] >= 2
            points.append(scoring.question_score(a["verdict"], key[0] if key else None, a, cfg))
        if len(points) == per_day:
            if scoring.day_score(points, cfg) != 100:
                P.add(n, None, f"a perfect player scores {scoring.day_score(points, cfg)}, not 100")
            if yes < 2 or no < 2:
                P.add(n, None, f"lopsided day: {yes} yes and {no} no answers")


def check_blind(days: list, answers: dict, P: Problems) -> dict:
    words, names, clubs = forbidden_words(answers)
    longest = max((len(w) for w in words), default=0)
    ids = {a["id"] for a in answers.values() if not isinstance(a, Exception) and a.get("id")}
    for _f, day in days:
        n = day.get("day")
        for q in day.get("questions", []):
            public = {k: v for k, v in q.items() if k != "sealed"}
            for s in _strings(public):
                m = YEAR.search(s)
                if m:
                    P.add(n, q.get("n"), f"a year ({m.group(0)}) shows before the answer: {s!r}")
                hit = _find_forbidden(s, words, longest)
                if hit:
                    P.add(n, q.get("n"), f"a name or club ({hit!r}) shows before the answer: {s!r}")
                m = SOURCE_ID.search(s)
                if m:
                    P.add(n, q.get("n"), f"a source id ({m.group(0)}) shows before the answer")
                if any(i in s for i in ids):
                    P.add(n, q.get("n"), "a decision id shows before the answer")
            for x in _numbers(public):
                if isinstance(x, int) and 1850 <= x <= 2100:
                    P.add(n, q.get("n"), f"a number that reads as a year ({x}) shows before the answer")
    return {"names_checked": len(names), "clubs_checked": len(clubs), "words_checked": len(words)}


def check_repeats(days: list, answers: dict, P: Problems, days_dir: Path, ledger_path: Path) -> None:
    seen: dict = {}
    for _f, day in days:
        n = day.get("day")
        players: dict = {}
        for q in day.get("questions", []):
            a = answers.get((n, q.get("n")))
            if isinstance(a, Exception) or a is None:
                continue
            base = a["id"].split("-")[0]              # the real-world move, whichever chair it was seen from
            if base in seen:
                P.add(n, q["n"], f"repeats the decision used on day {seen[base][0]} q{seen[base][1]}")
            seen[base] = (n, q["n"])
            who = [p["name"] for side in ("get", "give") for p in a.get(side, [])] + \
                  ([a["player"]["name"]] if "player" in a else [])
            for name in who:
                if name in players and name != "PTBNL":
                    P.add(n, q["n"], f"{name} already appears in q{players[name]} today")
                players[name] = q["n"]
    index = days_dir / "index.json"
    if not index.exists() or json.loads(index.read_text()).get("days") != len(days):
        P.add(0, None, "site/days/index.json does not match the number of day files")
    if ledger_path.exists():
        ledger = json.loads(ledger_path.read_text())
        for _f, day in days:
            n = day["day"]
            ids = [answers[(n, q["n"])]["id"] for q in day["questions"] if not isinstance(answers.get((n, q["n"])), Exception)]
            if ledger.get("days", {}).get(str(n)) != ids:
                P.add(n, None, "the ledger lists different questions from the file")
        if len(ledger.get("days", {})) != len(days):
            P.add(0, None, "the ledger and the day files disagree on how many days exist")
    else:
        P.add(0, None, "pipeline/ledger.json is missing")


# ------------------------------------------------------------------ deep checks (need the data)
def check_deep(days: list, answers: dict, P: Problems) -> dict:
    from . import cards, fit, metric, pool, reveal, seasons
    consts = fit.load()
    by_id = {d.id: d for d in pool.load()}
    ps = metric.player_seasons()
    season_row = {(r.pid, int(r.year)): r for r in ps.itertuples(index=False)}
    stat_lines = 0
    for _f, day in days:
        n = day["day"]
        for q in day["questions"]:
            a = answers.get((n, q["n"]))
            if isinstance(a, Exception) or a is None:
                continue
            d = by_id.get(a["id"])
            if d is None or d.grade is None:
                P.add(n, q["n"], f"{a['id']} is not in the graded pool")
                continue
            if not d.ok:
                P.add(n, q["n"], f"{a['id']} no longer qualifies: {d.why_not}")
            fresh = {"n": q["n"], **cards.question(d, consts)}
            public = {k: v for k, v in q.items() if k != "sealed"}
            if json.dumps(fresh, sort_keys=True) != json.dumps(public, sort_keys=True):
                P.add(n, q["n"], "the cards in the file differ from what the pipeline builds today")
            if json.dumps(reveal.answer(d, consts), sort_keys=True) != json.dumps(a, sort_keys=True):
                P.add(n, q["n"], "the sealed answer differs from what the pipeline builds today")
            # every stat line against the season tables, read directly (not through the card code)
            g = d.grade
            shown = (q.get("get", []) + q.get("give", [])) if d.kind == "trade" else [q["player"]]
            for card, av in zip(shown, g.gets + g.gives):
                if card.get("type") != "mlb":
                    continue
                st = av.state
                lines = list(card["lines"])
                if lines and lines[0].get("partial") or (lines and lines[0]["label"] == "This season so far"):
                    cur = lines.pop(0)
                    full = season_row.get((st.pid, st.season))
                    if cur.get("played"):
                        if full is None:
                            P.add(n, q["n"], "a this-season line for a season with no record")
                        else:
                            pt_full = float(full.pa) if card["pt_label"] == "PA" else float(full.ipouts) / 3.0
                            pt_card = float(cur["pt"]) if card["pt_label"] == "PA" else \
                                int(cur["pt"].split(".")[0]) + int(cur["pt"].split(".")[1]) / 3.0
                            if pt_card > pt_full + 0.01:
                                P.add(n, q["n"], "this-season playing time exceeds his whole season: future stats on the card")
                for k, ln in enumerate(lines, start=1):
                    stat_lines += 1
                    row = season_row.get((st.pid, st.season - k))
                    if not ln.get("played"):
                        if row is not None and (row.pa + row.ipouts) > 0:
                            P.add(n, q["n"], f"card says he did not play {k} season(s) back but the tables say he did")
                        continue
                    if row is None:
                        P.add(n, q["n"], f"card shows a season {k} back that is not in the tables")
                        continue
                    b = seasons.season_bounds().get(st.season - k)
                    sc = 162.0 / b[2] if (b and b[2] < cards.SHORT_SEASON_GAMES) else 1.0
                    if bool(ln.get("prorated")) != (sc != 1.0):
                        P.add(n, q["n"], "short-season star is wrong")
                    if abs(ln["war"] - round(float(row.war) * sc, 1)) > 0.051:
                        P.add(n, q["n"], f"WAR {k} season(s) back is {ln['war']} on the card, {row.war * sc:.2f} in the tables")
                    pt = float(row.pa) * sc if card["pt_label"] == "PA" else float(row.ipouts) * sc
                    pt_card = float(ln["pt"]) if card["pt_label"] == "PA" else \
                        int(ln["pt"].split(".")[0]) * 3 + int(ln["pt"].split(".")[1])
                    if abs(pt_card - pt) > 0.51:
                        P.add(n, q["n"], f"playing time {k} season(s) back does not match the tables")
    return {"stat_lines_checked": stat_lines}


def summary(days: list, answers: dict, cfg: dict) -> dict:
    """Numbers for the report: the mix, the answer spread, and what lazy strategies score."""
    import collections
    verdicts, keys, kinds, tags = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    lazy = {"always Do it": [], "always Lean yes": [], "always Lean no": [], "always Walk away": [],
            "always Lean yes + first chip": [], "coin flip": []}
    for _f, day in days:
        pts = {k: [] for k in lazy}
        for q in day["questions"]:
            a = answers[(day["day"], q["n"])]
            kinds[q["kind"]] += 1
            verdicts[(q["kind"], a["verdict"])] += 1
            for k in a["key"]:
                keys[(q["kind"], k)] += 1
            tags[a["result"]] += 1
            for call, name in enumerate(("always Do it", "always Lean yes", "always Lean no", "always Walk away")):
                pts[name].append(scoring.question_score(call, None, a, cfg))
            pts["always Lean yes + first chip"].append(scoring.question_score(1, q["chips"][0], a, cfg))
            # expected score of answering at random (call and chip both uniform)
            exp = sum(scoring.call_points(c, a["verdict"], cfg) for c in range(4)) / 4 + \
                cfg["factor_points"] * len(a["key"]) / len(q["chips"])
            pts["coin flip"].append(exp)
        for k in lazy:
            lazy[k].append(sum(pts[k]) / ((cfg["call_points"][0] + cfg["factor_points"]) * len(pts[k])) * 100)
    return {"days": len(days), "kinds": dict(kinds), "verdicts": {f"{k}:{cfg['calls'][v]}": c for (k, v), c in sorted(verdicts.items())},
            "keys": {f"{k}:{f}": c for (k, f), c in sorted(keys.items())},
            "results": {"worked": tags[1], "wash": tags[0], "burned": tags[-1]},
            "lazy_scores": {k: round(sum(v) / len(v), 1) for k, v in lazy.items()},
            "lazy_best_day": {k: round(max(v), 1) for k, v in lazy.items()}}


def run(days_dir: Path = DAYS, ledger_path: Path = LEDGER, deep: bool = False) -> tuple:
    cfg = scoring.load_config()
    days = load_days(days_dir)
    P = Problems()
    if not days:
        P.add(0, None, "no day files found")
        return P, {}
    answers = open_answers(days)
    check_shape(days, answers, cfg, P)
    info = check_blind(days, answers, P)
    check_repeats(days, answers, P, days_dir, ledger_path)
    if deep and not P:
        info.update(check_deep(days, answers, P))
    if not P:
        info.update(summary(days, answers, cfg))
    return P, info


def main() -> None:
    ap = argparse.ArgumentParser(description="Check every day file before it ships.")
    ap.add_argument("--deep", action="store_true", help="also rebuild every question from the data and compare")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = ap.parse_args()
    problems, info = run(deep=args.deep)
    if problems:
        for p in problems[:200]:
            print("FAIL", p)
        print(f"\n{len(problems)} problem(s). Nothing should ship until this is clean.")
        sys.exit(1)
    if args.json:
        print(json.dumps(info, indent=1))
    else:
        print(f"OK: {info.get('days')} days, {sum(info.get('kinds', {}).values())} questions, no problems found"
              f"{' (deep check included)' if args.deep else ''}.")
        for k, v in info.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
