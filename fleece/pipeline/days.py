"""Build the daily sets: one JSON file per day in site/days/.

Run:  python -m pipeline.days                    build every day the question pool supports
      python -m pipeline.days --lock N           mark days 1..N as published (their questions never change again)
      python -m pipeline.days --include-fringe   also deal the trades with no established player in them

Rules (the owner's):
  * ten questions a day; the mix of trades, signings and Rule 5 picks changes from day to day;
  * NO QUESTION EVER REPEATS. pipeline/ledger.json records which decision went into which day.
    Days at or below "locked_through" keep exactly the questions they were published with; later
    days are dealt from whatever is left, so new data only ever adds days at the end;
  * the public half of each question carries no name, club or year; the answer is sealed
    (lightly obfuscated) and only opened by the game after the player has answered.

The build is deterministic: the same pool and ledger always give byte-identical files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from . import cards, fit, market, pool, reveal, scoring, sources

ROOT = sources.ROOT
OUT = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"
SEED = "fleeced-v1"
VERSION = 1
PER_DAY = 10
# (trades, signings, Rule 5 picks). Rule 5 picks can only ever grade "Do it" or "Lean yes"
# (see CLAUDE.md), so they show up about three days a week instead of daily.
MIX_PLAIN = [(5, 5, 0), (6, 4, 0)]
MIX_RULE5 = [(5, 4, 1), (4, 5, 1)]
RULE5_DAYS_PER_WEEK = 3
MIN_YES, MIN_NO = 2, 2          # every day has at least two of each, so no day is "say yes to everything"


def _rng(*parts) -> np.random.Generator:
    h = hashlib.sha256("/".join(str(p) for p in (SEED,) + parts).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def _pids(d) -> set:
    g = d.grade
    return {v.asset.pid for v in g.gets + g.gives if v.asset.pid}


def _spread(items: list, label: str) -> list:
    """Order one kind's questions so big and small decisions are spread evenly through the calendar:
    shuffle inside each size third, then deal the thirds in turn."""
    if not items:
        return []
    ranked = sorted(items, key=lambda d: (-d.interest, d.id))
    n = len(ranked)
    thirds = [ranked[: n // 3], ranked[n // 3: 2 * n // 3], ranked[2 * n // 3:]]
    for i, t in enumerate(thirds):
        order = _rng(label, "third", i).permutation(len(t))
        thirds[i] = [t[j] for j in order]
    out, taken = [], [0, 0, 0]
    for i in range(n):
        k = max(range(3), key=lambda k: ((i + 1) * len(thirds[k]) / n - taken[k], -k))
        if taken[k] >= len(thirds[k]):
            k = max((k2 for k2 in range(3) if taken[k2] < len(thirds[k2])), key=lambda k2: len(thirds[k2]) - taken[k2])
        out.append(thirds[k][taken[k]])
        taken[k] += 1
    return out


def _rule5_days(n_days: int) -> set:
    """Which day numbers carry a Rule 5 pick: three in every seven, never the same weekdays twice running."""
    days = set()
    for week in range(n_days // 7 + 2):
        picks = _rng("rule5-week", week).choice(7, size=RULE5_DAYS_PER_WEEK, replace=False)
        days.update(week * 7 + int(p) + 1 for p in picks)
    return days


def _choose_mix(day: int, left: dict, r5_day: bool):
    options = [m for m in (MIX_RULE5 if r5_day else MIX_PLAIN)
               if m[0] <= left["trade"] and m[1] <= left["fa"] and m[2] <= left["rule5"]]
    if not options and r5_day:        # out of Rule 5 picks: fall back to a plain day
        options = [m for m in MIX_PLAIN if m[0] <= left["trade"] and m[1] <= left["fa"]]
    if not options:
        return None
    if len(options) == 1:
        return options[0]
    # keep trades and signings running out together; one day in four, go the other way for variety
    ratio = left["fa"] / max(left["trade"], 1)
    mid = sum(m[1] / m[0] for m in options) / len(options)
    heavy = max(options, key=lambda m: m[1] / m[0])
    light = min(options, key=lambda m: m[1] / m[0])
    pick = heavy if ratio >= mid else light
    if _rng("mix-flip", day).random() < 0.25:
        pick = light if pick is heavy else heavy
    return pick


def _order_in_day(day: int, picks: list) -> list:
    """Shuffle the day's questions so kinds are mixed: never more than three trades or two signings in a row."""
    best = None
    for attempt in range(400):
        order = [picks[i] for i in _rng("order", day, attempt).permutation(len(picks))]
        run, worst = 1, {"trade": 1, "fa": 1, "rule5": 1}
        for a, b in zip(order, order[1:]):
            run = run + 1 if a.kind == b.kind else 1
            worst[b.kind] = max(worst[b.kind], run)
        if order[0].kind == "trade" and worst["trade"] <= 3 and worst["fa"] <= 2:
            return order
        if best is None:
            best = order
    return best


def deal(qualifiers: list, locked: dict) -> dict:
    """Assign decisions to days. `locked` = {day number: [decision ids]} that must stay as they are.
    Returns {day number: [Decision, ...]} in playing order."""
    by_id = {d.id: d for d in qualifiers}
    used = {i for ids in locked.values() for i in ids}
    queues = {k: _spread([d for d in qualifiers if d.kind == k and d.id not in used], k)
              for k in ("trade", "fa", "rule5")}
    days: dict = {}
    for day, ids in sorted(locked.items()):
        days[day] = [by_id[i] for i in ids]        # KeyError here = a published question vanished: stop loudly
    day = max(locked) if locked else 0
    r5_days = _rule5_days(4000)
    while True:
        day += 1
        left = {k: len(q) for k, q in queues.items()}
        mix = _choose_mix(day, left, day in r5_days)
        if mix is None:
            break
        want = {"trade": mix[0], "fa": mix[1], "rule5": mix[2]}
        picks, seen = [], set()

        def take(kind: str, need_yes: bool | None = None) -> bool:
            q = queues[kind]
            for i, d in enumerate(q[:60]):       # look a little way down the queue if the next one clashes
                if _pids(d) & seen:
                    continue
                if need_yes is not None and (d.grade.verdict <= 1) != need_yes:
                    continue
                picks.append(q.pop(i))
                seen.update(_pids(d))
                return True
            return False

        ok = True
        for kind in ("rule5", "fa", "trade"):
            for _ in range(want[kind]):
                yes = sum(1 for p in picks if p.grade.verdict <= 1)
                no = len(picks) - yes
                slots_left = PER_DAY - len(picks)
                need = None
                if kind != "rule5":
                    if MIN_NO - no >= slots_left:
                        need = False
                    elif MIN_YES - yes >= slots_left:
                        need = True
                if not take(kind, need) and not take(kind, None):
                    ok = False
        if not ok or len(picks) != PER_DAY:
            for p in picks:                      # could not fill a clean day: put them back and stop
                queues[p.kind].append(p)
            break
        days[day] = _order_in_day(day, picks)
    return days


def render_day(day: int, decisions: list, consts: dict) -> dict:
    questions = []
    for n, d in enumerate(decisions, start=1):
        q = cards.question(d, consts)
        ans = reveal.answer(d, consts)
        reveal.check_sane(ans)
        q = {"n": n, **q, "sealed": scoring.seal(ans, scoring.seal_seed(day, n))}
        questions.append(q)
    return {"v": VERSION, "day": day, "questions": questions}


def load_ledger() -> dict:
    if LEDGER.exists():
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    return {"seed": SEED, "locked_through": 0, "days": {}}


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build(out_dir: Path = OUT, ledger_path: Path = LEDGER, quiet: bool = False, include_fringe: bool = False) -> dict:
    consts = fit.load()
    everything = pool.load()
    ledger = load_ledger() if ledger_path == LEDGER else {"seed": SEED, "locked_through": 0, "days": {}}
    locked_n = int(ledger.get("locked_through", 0))
    locked = {int(k): v for k, v in ledger.get("days", {}).items() if int(k) <= locked_n}
    locked_ids = {i for ids in locked.values() for i in ids}
    # a published question stays even if a later model change would no longer pick it
    qualifiers = [d for d in everything if d.grade is not None and (
        d.ok or d.id in locked_ids or (include_fringe and d.why_not == [pool.FRINGE]))]
    days = deal(qualifiers, locked)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("[0-9][0-9][0-9][0-9].json"):
        old.unlink()
    for day, decisions in sorted(days.items()):
        _write(out_dir / f"{day:04d}.json", render_day(day, decisions, consts))
    today = market.today_season(consts)      # the yardstick for "today's money", named in How it works
    _write(out_dir / "index.json", {"v": VERSION, "days": len(days),
                                    "money": {"season": today, "per_win": round(market.price_per_win(today, consts))}})
    new_ledger = {"seed": SEED, "locked_through": locked_n,
                  "days": {str(day): [d.id for d in decisions] for day, decisions in sorted(days.items())}}
    ledger_path.write_text(json.dumps(new_ledger, indent=0) + "\n", encoding="utf-8")
    counts = {k: sum(1 for ds in days.values() for d in ds if d.kind == k) for k in ("trade", "fa", "rule5")}
    left = {k: sum(1 for d in qualifiers if d.kind == k) - counts[k] for k in counts}
    if not quiet:
        print(f"{len(days)} days written to {out_dir} ({locked_n} locked)")
        print("questions used:", counts, "| left over:", left)
    return {"days": len(days), "used": counts, "left": left}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lock", type=int, default=None,
                    help="mark days 1..N as published: their questions will never change")
    ap.add_argument("--include-fringe", action="store_true",
                    help="also use trades with no established player in them (more days, duller questions)")
    args = ap.parse_args()
    if args.lock is not None:
        ledger = load_ledger()
        have = len(ledger.get("days", {}))
        if args.lock > have:
            raise SystemExit(f"only {have} days have been built")
        if args.lock < int(ledger.get("locked_through", 0)):
            raise SystemExit("published days cannot be unlocked")
        ledger["locked_through"] = args.lock
        LEDGER.write_text(json.dumps(ledger, indent=0) + "\n", encoding="utf-8")
        print(f"days 1..{args.lock} are now locked")
        return
    build(include_fringe=args.include_fringe)


if __name__ == "__main__":
    main()
