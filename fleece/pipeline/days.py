"""Build the daily sets: one JSON file per day in site/days/.

Run:  python -m pipeline.days                    build every day the question pool supports
      python -m pipeline.days --lock N           mark days 1..N as published (their questions never change again)

A day is ten questions. The first `scored_per_day` (site/config.json; 5 by default) are "Today's five" and
count toward the score; the rest are "Extra innings" and do not. With scored_per_day = 10 every question
counts and there are no extras (and no Rule 5 picks, which never count).

Rules (the owner's, the grade hand-off's and the playtest's):
  * NO QUESTION EVER REPEATS. pipeline/ledger.json records which decision went into which day. Days at or
    below "locked_through" keep exactly the questions they were published with.
  * Today's five: trades and signings only, at least one of each; a yes and a no every day, the split
    varying and never 5-0; at most two with the same key; at most two keyed on talent or price; at least one
    where the race decides it or flips it, when the pool allows; a roster-need hinge about one day in five;
    at most one "twist" (a deal whose plain buyer/seller reading is three steps wrong).
  * Slot 1 is the shortest read (at most two cards); the last scored slot is "The closer" (a famous move,
    else the move with the most career WAR in it). At most four cards in a scored question, eight in extras
    (the per-man table's limit, words.TABLE_MEN_MAX).
  * Across all ten: at least three different keys, no input the key more than four times; at most one
    Rule 5 pick, only in Extra innings; never the same mix of kinds three days running; deadline deals
    spread out and dealt from both chairs (buyer and seller).
  * The scored sets are chosen so that no lazy pairing (pipeline/lazy.py: a call rule that sees only the
    question screen, the call being locked when tapped, with a reason rule) averages above 55 of 100; and so
    that, over any ten days, the club getting the prospects and the club getting the veteran are each a yes
    about half the time.
  * Reading limits scale with the size of the deal (pipeline/words.py LIMITS, the one rule).
  * The public half of each question carries no name, club or year; the answer is sealed.

The build is deterministic: the same pool and ledger always give byte-identical files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, deque
from pathlib import Path

import numpy as np

from . import cards, explain, fit, lazy, market, pool, reveal, scoring, sources

ROOT = sources.ROOT
OUT = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"
CONFIG = ROOT / "site" / "config.json"
SEED = "fleeced-v2"
VERSION = 2
PER_DAY = 10
RULE5_DAYS_PER_WEEK = 4
MAX_CARDS_SCORED, MAX_CARDS_EXTRA, MAX_CARDS_FIRST = 4, 8, 2
# the reading limits: one rule for every screen, in pipeline/words.py (LIMITS, prose_max, reveal_max)
from .words import MEMO_MAX, PROSE_MAX, REVEAL_MAX, TABLE_MEN_MAX, men_in, prose_max, reveal_max  # noqa: E402,F401
WINDOW = 140                 # how far down each kind's queue a day may reach
TRIES_SCORED, TRIES_EXTRA = 700, 400
LAZY_TARGET = 50.0           # aim under the validator's 55 with room to spare
W_LAZY = 200
SWAPS = 400                  # hill-climbing swaps after the random search
STOP: dict = {}             # why the last build stopped dealing (for the report)
SCORED_LABEL, EXTRA_LABEL = "Today's five", "Extra innings"
CLOSER, TWIST = "The closer", "The twist"


def _rng(*parts) -> np.random.Generator:
    h = hashlib.sha256("/".join(str(p) for p in (SEED,) + parts).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def scored_per_day() -> int:
    with open(CONFIG, encoding="utf-8") as fh:
        return int(json.load(fh).get("scored_per_day", PER_DAY))


def _pids(d) -> set:
    """Who is in the move, for the one-player-per-day rule: ids, and names too (two different players with
    one name on the same day would read as the same man; validate.check_repeats checks names)."""
    g = d.grade
    return {v.asset.pid for v in g.gets + g.gives if v.asset.pid} | \
        {("name", v.asset.name) for v in g.gets + g.gives if v.asset.name and v.asset.name != "PTBNL"}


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
    days = set()
    for week in range(n_days // 7 + 2):
        picks = _rng("rule5-week", week).choice(7, size=RULE5_DAYS_PER_WEEK, replace=False)
        days.update(week * 7 + int(p) + 1 for p in picks)
    return days


# ------------------------------------------------------------------ famous moves (for "The closer")
def _famous_keys() -> set:
    """{("trade", tid)} and {(kind, pid, year)} for the famous-moves list (names and a year, nothing else)."""
    from . import famous
    keys = set()
    for kind, year, names in famous.FAMOUS:
        try:
            if kind == "trade":
                t, _why = famous.find_trade(names, year)
                if t is not None:
                    keys.add(("trade", int(t.tid)))
            else:
                pid = famous.find_pid(names[0], year)
                if pid:
                    keys.add((kind, pid, year))
        except Exception:       # a famous move that cannot be found is simply not famous here
            continue
    return keys


def _is_famous(d, keys: set) -> bool:
    g = d.grade
    if d.kind == "trade":
        return ("trade", int(g.extra.get("tid", -1))) in keys
    pid = g.gets[0].asset.pid if g.gets else None
    yr = g.date.year
    return any((d.kind, pid, y) in keys for y in (yr - 1, yr, yr + 1))


# ------------------------------------------------------------------ what the builder knows about a question
class Item:
    __slots__ = ("d", "q", "ans", "kind", "yes", "key0", "race", "needh", "twist", "cards", "pids", "shape",
                 "deadline", "buyer", "famous", "career", "view", "lazy", "pos", "words", "ok",
                 "reveal_words", "memo_words", "right", "khinge", "extra_ok", "twin", "claim", "men", "prose_max",
                 "reveal_max", "seen")

    def __init__(self, d, consts, fam_keys, pos):
        g = d.grade
        self.d, self.kind, self.pos = d, d.kind, pos
        self.q = cards.question(d, consts)
        self.ans = reveal.answer(d, consts)
        reveal.check_sane(self.ans)
        self.yes = int(g.verdict) <= 1
        self.key0 = g.key[0]
        self.race = "race" in g.key or "race" in g.hinges
        self.needh = "need" in g.hinges
        self.twist = explain.is_twist(g)
        self.cards = len(g.gets) + len(g.gives) if d.kind == "trade" else 1
        self.pids = _pids(d)
        mi = sum(1 for a in g.gets if a.kind == "minor")
        mo = sum(1 for a in g.gives if a.kind == "minor")
        self.shape = "prospects" if mi > mo else "veteran" if mo > mi else None
        st = g.club
        self.deadline = bool(d.kind == "trade" and getattr(st, "in_season", False) and g.date.month in (7, 8))
        ml_in = sum(1 for a in g.gets if a.kind == "mlb")
        ml_out = sum(1 for a in g.gives if a.kind == "mlb")
        self.buyer = ml_in > ml_out or (ml_in == ml_out and mi < mo)
        self.famous = _is_famous(d, fam_keys)
        a = self.ans
        self.career = sum(x.get("career", 0.0) for x in a.get("get", []) + a.get("give", [])) \
            if "get" in a else a.get("player", {}).get("career", 0.0)
        self.view = lazy.view_of(self.q, self.ans)
        self.lazy = {}                       # filled by prepare(), once the reason rules are fitted on the pool
        from .words import memo_words, prose_words, reveal_words
        self.men = men_in(self.q)
        self.prose_max, self.reveal_max = prose_max(self.men), reveal_max(self.men)
        self.words = prose_words(self.q)
        # the reveal counted as it would stand in Extra innings (points line '1 / 20 · not counted') and, two
        # words shorter, in Today's five ('1 / 20'), where the day may add a two-word label ("The closer")
        self.reveal_words = reveal_words(self.ans, self.q) + (2 if self.twist and not self.ans.get("label") else 0)
        self.extra_ok = self.reveal_words <= self.reveal_max
        self.memo_words = memo_words(self.ans, self.q)
        # pass 4, 3c: the key sentence is about a man whose card shows a record (a soft preference for scoring)
        self.seen = explain.key_man_has_record(g)
        # pass 3: every trade reason must be about the man its input turns on (explain.about_right_man); a question
        # where one cannot be is left out (counted in LEFT_OUT). The key being a hinge is preferred for scoring.
        self.right = all(explain.about_right_man(g, r["tpl"], r["f"]) for r in self.ans["reasons"])
        # read from the text alone (words.py), as the validator reads it: two reasons that are one fact, and a
        # figure said to come from a man's record that is not in his printed seasons
        from .words import record_claims, same_fact_twins
        self.twin = bool(same_fact_twins(self.q))
        self.claim = bool(record_claims(self.q, self.ans))
        self.khinge = g.key[0] in g.hinges
        # may be scored; two words spare for a label the day may add ("The closer")
        self.ok = d.kind != "rule5" and self.cards <= MAX_CARDS_SCORED and self.words <= self.prose_max - 2 \
            and self.reveal_words - 2 + 2 <= self.reveal_max


# ------------------------------------------------------------------ the dealer
class State:
    def __init__(self, n_scored: int):
        self.n_scored = n_scored
        self.lazy_tot: Counter = Counter()
        self.count = 0
        self.recent_shape = deque(maxlen=10)    # per day: [(shape, yes)] of scored trades
        self.recent_chair = deque(maxlen=10)    # per day: [buyer] of deadline deals
        self.splits = deque(maxlen=2)
        self.mixes = deque(maxlen=2)
        self.day = 0

    def penalty(self, S: list) -> float:
        n = self.count + len(S)
        pen = 0.0
        add: Counter = Counter()
        for it in S:
            add.update(it.lazy)
        for k, v in add.items():
            avg = 10 * (self.lazy_tot[k] + v) / n
            if avg > LAZY_TARGET:
                pen += W_LAZY * (avg - LAZY_TARGET)
        # chairs: over the last ten days, each shape a yes about half the time
        for shape in ("prospects", "veteran"):
            past = [y for day in self.recent_shape for s, y in day if s == shape]
            now = [it.yes for it in S if it.shape == shape]
            tot = past + now
            if tot:
                pen += 6 * abs(sum(tot) - len(tot) / 2)
        # deadline deals from both chairs
        ch = [b for day in self.recent_chair for b in day] + [it.buyer for it in S if it.deadline]
        if ch:
            pen += 3 * abs(sum(ch) - len(ch) / 2)
        pen += 2 * max(0, sum(it.deadline for it in S) - 1) ** 2
        return pen

    def commit(self, S: list) -> None:
        for it in S:
            self.lazy_tot.update(it.lazy)
        self.count += len(S)
        self.recent_shape.append([(it.shape, it.yes) for it in S if it.shape])
        self.recent_chair.append([it.buyer for it in S if it.deadline])


def _scored_ok(S: list, n: int, avail_race: bool, want_need: bool, prev_splits) -> bool:
    k = n / 5
    yes = sum(it.yes for it in S)
    if yes == 0 or yes == len(S):
        return False
    if len(prev_splits) == 2 and prev_splits[0] == prev_splits[1] == yes:
        return False
    kinds = {it.kind for it in S}
    if len(kinds) < 2 or "rule5" in kinds:
        return False
    keys = Counter(it.key0 for it in S)
    if max(keys.values()) > 2 * k:
        return False
    if keys["talent"] + keys["price"] > 2 * k:
        return False
    if sum(it.twist for it in S) > 1:
        return False
    if sum(it.deadline for it in S) > 2:          # the day's limit for all ten (_all_ok): extras could never mend it
        return False
    if any(it.cards > MAX_CARDS_SCORED or it.words > it.prose_max for it in S):
        return False
    if not any(it.cards <= MAX_CARDS_FIRST for it in S):
        return False
    if avail_race and not any(it.race for it in S):
        return False
    nh = sum(it.needh for it in S)
    if want_need and nh == 0:
        return False
    if nh > 1:
        return False
    seen = set()
    for it in S:
        if it.pids & seen:
            return False
        seen |= it.pids
    return True


def _all_ok(S: list, E: list) -> bool:
    allq = S + E
    keys = Counter(it.key0 for it in allq)
    if len(allq) >= 6 and len(keys) < 3:
        return False
    if max(keys.values()) > 4:
        return False
    if sum(it.kind == "rule5" for it in allq) > 1:
        return False
    if sum(it.deadline for it in allq) > 2:
        return False
    if any(it.cards > MAX_CARDS_EXTRA for it in E):
        return False
    seen = set()
    for it in allq:
        if it.pids & seen:
            return False
        seen |= it.pids
    return True


def _fits_scored(n: int):
    k = n / 5

    def fits(base: list, part: list, it) -> bool:
        if not it.ok or it in part:
            return False
        keys = Counter(x.key0 for x in part)
        if keys[it.key0] + 1 > 2 * k:
            return False
        if it.key0 in ("talent", "price") and keys["talent"] + keys["price"] + 1 > 2 * k:
            return False
        if it.twist and any(x.twist for x in part):
            return False
        if it.needh and any(x.needh for x in part):
            return False
        return not any(it.pids & x.pids for x in part)
    return fits


def _fits_extra(base: list, part: list, it) -> bool:
    if it.cards > MAX_CARDS_EXTRA or it in part or it in base or not it.extra_ok:
        return False
    allq = base + part
    if sum(x.key0 == it.key0 for x in allq) + 1 > 4:
        return False
    if it.deadline and sum(x.deadline for x in allq) + 1 > 2:
        return False
    return not any(it.pids & x.pids for x in allq)


def _construct(rng, counts: dict, win: dict, base: list, fits) -> list | None:
    """A random set with `counts` of each kind, adding one candidate at a time when it fits."""
    part: list = []
    for kind, m in counts.items():
        if m <= 0:
            continue
        src = win[kind]
        if len(src) < m:
            return None
        got = 0
        for i in rng.permutation(len(src)):
            it = src[int(i)]
            if fits(base, part, it):
                part.append(it)
                got += 1
                if got == m:
                    break
        if got < m:
            return None
    return part


def _swap_in(rng, S: list, cands: list, n: int, avail_race: bool, want_need: bool, st) -> list | None:
    """Put one of `cands` into S in place of a question of the same kind, keeping every rule."""
    fits = _fits_scored(n)
    for i in rng.permutation(len(cands))[:40]:
        c = cands[int(i)]
        if c in S:
            continue
        for j in rng.permutation(len(S)):
            j = int(j)
            if S[j].kind != c.kind or (S[j].needh and want_need) or (S[j].race and avail_race and not c.race):
                continue
            rest = S[:j] + S[j + 1:]
            if fits([], rest, c):
                return rest[:j] + [c] + rest[j:]
    return None


def _mix(S, E) -> tuple:
    c = Counter(it.kind for it in S + E)
    return (c["trade"], c["fa"], c["rule5"])


def _sample(rng, cands: list, m: int, must=None) -> list:
    if len(cands) < m:
        return []
    idx = list(rng.choice(len(cands), size=m, replace=False))
    S = [cands[i] for i in idx]
    if must:
        for it in must:
            if it not in S:
                S[int(rng.integers(m))] = it
    return S


NOT_HINGE = 0.05            # how strongly the scoreable choice drops a question whose key does not flip the call
NO_RECORD = 0.05            # ... and one whose key sentence is about a man whose card shows no record (pass 4, 3c)
SCOREABLE_SHARE = 0.50      # with five scored a day, the share of the scoreable questions kept for Today's five
REFIT_EVERY = 20            # drops between refits of the reason rules in that choice
LAZY_AIM = 5.0              # per-question aim (points of 10) for every lazy pairing in that choice


def choose_scoreable(items: dict, share: float = SCOREABLE_SHARE) -> set:
    """Which questions may ever be scored, chosen once over the whole pool: drop, one at a time, the question
    that most feeds whichever lazy pairing is over its aim, until `share` of the candidates is left. The rest
    still appear, as Extra innings. (Deciding this day by day cannot reach the limits: the shortcuts are a
    property of the whole pool, not of one day.) Pass 4: the call is locked when tapped, so the pairings are
    card-only call rules with reason rules (lazy.py); the side model and the read gap are gone."""
    cand = [it for k in ("trade", "fa") for it in items[k] if it.ok and it.view["reasons"]]
    if not cand:
        return set()
    keep = np.ones(len(cand), bool)
    target = int(round(len(cand) * share))
    # soft preferences, after the hard rules: a key that flips the call, a key about a man with a visible record
    soft = np.array([(0.0 if it.khinge else NOT_HINGE) + (0.0 if it.seen else NO_RECORD) for it in cand])
    while keep.sum() > target:
        # the reason rules learn from what is kept: refit them on it now and then, so the choice chases the
        # shortcuts the kept set itself would teach
        score_lazy(cand, [cand[i] for i in np.flatnonzero(keep)])
        names = sorted(cand[0].lazy)
        M = np.array([[it.lazy[n] for n in names] for it in cand], dtype=float)
        lim = np.full(len(names), LAZY_AIM)
        for _ in range(min(REFIT_EVERY, int(keep.sum()) - target)):
            exc = np.maximum(0.0, M[keep].mean(0) - lim)
            score = (M - lim) @ (exc + 1e-3) + soft
            score[~keep] = -np.inf
            keep[int(np.argmax(score))] = False
    score_lazy([it for q in items.values() for it in q], [cand[i] for i in np.flatnonzero(keep)])
    return {cand[i].d.id for i in np.flatnonzero(keep)}


def deal(items: dict, locked: dict, n_scored: int) -> dict:
    """items: {kind: [Item in calendar order]}. locked: {day: [ids]}.
    Returns {day: (scored [Item], extras [Item])}."""
    by_id = {it.d.id: it for q in items.values() for it in q}
    used = {i for ids in locked.values() for i in ids}
    if n_scored < PER_DAY:
        allowed = choose_scoreable(items)
        for q in items.values():
            for it in q:
                it.ok = it.d.id in allowed
    queues = {k: [it for it in q if it.d.id not in used] for k, q in items.items()}
    st = State(n_scored)
    days: dict = {}
    for day, ids in sorted(locked.items()):
        its = [by_id[i] for i in ids]
        days[day] = (its[:n_scored], its[n_scored:])
        st.commit([it for it in its[:n_scored]])
    day = max(locked) if locked else 0
    r5_days = _rule5_days(4000)
    n_extra = PER_DAY - n_scored
    need_every = 5                     # a roster-need hinge about one day in five, while they last
    while True:
        day += 1
        rng = _rng("day", day)
        win = {k: [it for it in q if it.ok][:WINDOW] for k, q in queues.items()}
        pool_sc = win["trade"] + win["fa"]
        avail_race = any(it.race for it in pool_sc)
        needs = [it for it in pool_sc if it.needh and it.words <= it.prose_max and it.cards <= MAX_CARDS_SCORED]
        want_need = bool(needs) and day % need_every == 0
        # deal scored trades and signings in proportion to what can still be scored, so neither runs out first
        left_t = sum(1 for it in queues["trade"] if it.ok)
        left_f = sum(1 for it in queues["fa"] if it.ok)
        best, best_pen = None, None
        for wide, relax in ((False, False), (True, False), (True, True)):
            if wide:                     # nothing fitted near the front of the queues: look at all of them
                win = {k: [it for it in q if it.ok] for k, q in queues.items()}
                pool_sc = win["trade"] + win["fa"]
            if relax:                    # the race or need questions left cannot be fitted: the pool no longer allows one
                avail_race = False
                want_need = False
            for t in range(TRIES_SCORED):
                share = left_t / max(left_t + left_f, 1)
                nt = int(np.clip(round(n_scored * share + rng.normal(0, 0.9)), 1, n_scored - 1))
                S = _construct(rng, {"trade": nt, "fa": n_scored - nt}, win, [], _fits_scored(n_scored))
                if S is None:
                    continue
                if avail_race and not any(it.race for it in S):
                    S = _swap_in(rng, S, [it for it in pool_sc if it.race], n_scored, avail_race, want_need, st)
                if S is not None and want_need and not any(it.needh for it in S):
                    S = _swap_in(rng, S, [it for it in needs if it in pool_sc], n_scored, avail_race, want_need, st)
                if S is None or not _scored_ok(S, n_scored, avail_race, want_need, st.splits):
                    continue
                pen = st.penalty(S) + 0.01 * sum(it.pos for it in S) / len(S)
                if best is None or pen < best_pen:
                    best, best_pen = S, pen
            if best is not None:
                break
        if best is None:
            STOP.update(day=day, why="scored", race=avail_race, need=want_need, splits=list(st.splits))
            break
        # improve the best set one swap at a time
        for t in range(SWAPS):
            i = int(rng.integers(len(best)))
            src = win[best[i].kind]
            cand = src[int(rng.integers(len(src)))]
            if cand in best:
                continue
            S2 = best[:i] + [cand] + best[i + 1:]
            if not _scored_ok(S2, n_scored, avail_race, want_need, st.splits):
                continue
            pen = st.penalty(S2) + 0.01 * sum(it.pos for it in S2) / len(S2)
            if pen < best_pen:
                best, best_pen = S2, pen
        S = best
        E = []
        if n_extra:
            r5 = day in r5_days and queues["rule5"]
            bestE, bestE_pen = None, None
            for wide in (False, True):
                src = queues if wide else {k: q[:WINDOW] for k, q in queues.items()}
                restt = [it for it in src["trade"] if it not in S]
                restf = [it for it in src["fa"] if it not in S]
                r5win = {"rule5": src["rule5"][:20] if not wide else src["rule5"]}
                for t in range(TRIES_EXTRA):
                    m = n_extra - (1 if r5 else 0)
                    share = len(restt) / max(len(restt) + len(restf), 1)
                    nt = int(np.clip(round(m * share + rng.normal(0, 1.0)), 0, m))
                    E = _construct(rng, {"trade": nt, "fa": m - nt}, {"trade": restt, "fa": restf}, S, _fits_extra)
                    if E is None:
                        continue
                    if r5:
                        R = _construct(rng, {"rule5": 1}, r5win, S + E, _fits_extra)
                        if R is None:
                            continue
                        E = E + R
                    if not _all_ok(S, E):
                        continue
                    mix = _mix(S, E)
                    if len(st.mixes) == 2 and st.mixes[0] == st.mixes[1] == mix:
                        continue
                    # extras soak up the questions shortcuts do well on, so the scored sets keep the hard ones
                    friendly = sum(max(it.lazy.values()) for it in E if it.kind != "rule5")
                    # and they use up what could never be scored first (too many cards or words)
                    keep = sum(1 for it in E if it.ok)
                    pen = 0.01 * sum(it.pos for it in E) / len(E) - 0.5 * friendly + 8 * keep
                    if bestE is None or pen < bestE_pen:
                        bestE, bestE_pen = E, pen
                if bestE is not None:
                    break
            if bestE is None:
                STOP.update(day=day, why="extras", mixes=list(st.mixes))
                break
            E = bestE
        else:
            keys = Counter(it.key0 for it in S)
            if len(keys) < 3 or max(keys.values()) > 4:
                pass        # with ten scored the per-five limits (scaled) already hold the spread
        for it in S + E:
            queues[it.kind].remove(it)
        st.commit(S)
        st.splits.append(sum(it.yes for it in S))
        st.mixes.append(_mix(S, E))
        days[day] = (_order_scored(day, S), _order_extra(day, E))
    return days


def _order_scored(day: int, S: list) -> list:
    """Slot 1: the shortest read. Last: The closer. The rest in a fixed shuffle."""
    first = min(S, key=lambda it: (it.cards, len(json.dumps(it.q)), it.d.id))
    rest = [it for it in S if it is not first]
    closer = max(rest, key=lambda it: (it.famous, it.career, it.d.id))
    mid = [it for it in rest if it is not closer]
    order = _rng("order", day).permutation(len(mid))
    return [first] + [mid[i] for i in order] + [closer]


def _order_extra(day: int, E: list) -> list:
    if not E:
        return []
    order = _rng("order-extra", day).permutation(len(E))
    return [E[i] for i in order]


def render_day(day: int, S: list, E: list) -> dict:
    questions = []
    for n, it in enumerate(S + E, start=1):
        scored = n <= len(S)
        q = dict(it.q)
        ans = dict(it.ans)
        q = {"n": n, "scored": scored, "section": SCORED_LABEL if scored else EXTRA_LABEL, **q}
        if scored and n == len(S) and len(S) > 1:
            q["label"] = CLOSER
        if it.twist:
            ans["label"] = TWIST          # said after the answer: before it, the label would give the call away
        q["sealed"] = scoring.seal(ans, scoring.seal_seed(day, n))
        questions.append(q)
    return {"v": VERSION, "day": day, "scored": len(S), "questions": questions}


def load_ledger() -> dict:
    if LEDGER.exists():
        with open(LEDGER, encoding="utf-8") as fh:
            led = json.load(fh)
        if led.get("seed") == SEED:
            return led
    return {"seed": SEED, "locked_through": 0, "days": {}}


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


LEFT_OUT: dict = {}         # kind -> {why: how many qualifying questions were left out of the days}
LEFT_OUT_IDS: dict = {}     # kind -> {why: [ids]} for the causes the hand-off asks to list


def _why_out(it) -> str | None:
    """Why a built question cannot be dealt at all (None: it can)."""
    if not it.right:
        return "wrong man"
    if it.twin:
        return "same fact twice"
    if it.claim:
        return "record figure not in his seasons"
    if it.men > TABLE_MEN_MAX:
        return "more men than the table holds"
    if it.words > it.prose_max - 2:
        return "too many words: question"
    if not (it.extra_ok or it.ok):
        return "too many words: reveal"
    if it.memo_words > MEMO_MAX:
        return "too many words: memo"
    return None


MODEL_HALF = lazy.MODEL_REASON + ", fitted on the other half of the queue"


def score_lazy(its: list, fit_on: list) -> None:
    """Each question's points under every lazy pairing, the key order and the reason models fitted on `fit_on`."""
    views = [it.view for it in fit_on]
    order = lazy.KeyOrder().fit(views)
    cache: dict = {}
    models = {cn: lazy.fit_reason_model(views, cf, cache) for cn, cf in lazy.CALL_RULES.items()} if views else {}
    # the validator also holds the reason model out by halves of the calendar (fit on the first half of the days,
    # scored on the second, and back), and the days are dealt from the front of each kind's queue: so the same
    # model is fitted here on the early half of the queue and scored on the late half, and back, as one more
    # pairing to keep down (pass 4 fix: that split alone went over 55 when it was not watched)
    n_kind = Counter(it.kind for it in its)
    late = lambda it: it.pos >= n_kind[it.kind] / 2
    halves = {}
    if views:
        for h in (False, True):
            hv = [it.view for it in fit_on if late(it) == h]
            if hv:
                hc: dict = {}
                halves[h] = {cn: lazy.fit_reason_model(hv, cf, hc) for cn, cf in lazy.CALL_RULES.items()}
    for it in its:
        it.lazy = lazy.players(it.view, order) if it.view["reasons"] else {}
        if it.lazy:
            picked: dict = {}
            other = halves.get(not late(it), {})
            for cn, m in models.items():
                c = lazy.CALL_RULES[cn](it.view)
                yes = c <= lazy.LEAN_YES
                if (id(m), yes) not in picked:
                    picked[(id(m), yes)] = m.pick(it.view, c)
                it.lazy[lazy.pair_name(cn, lazy.MODEL_REASON)] = lazy.points(it.view, c, picked[(id(m), yes)])
                mo = other.get(cn)
                if mo is not None:
                    if (id(mo), yes) not in picked:
                        picked[(id(mo), yes)] = mo.pick(it.view, c)
                    it.lazy[lazy.pair_name(cn, MODEL_HALF)] = lazy.points(it.view, c, picked[(id(mo), yes)])


def prepare(consts: dict, qualifiers: list) -> dict:
    fam = _famous_keys()
    items = {}
    for k in ("trade", "fa", "rule5"):
        ordered = _spread([d for d in qualifiers if d.kind == k], k)
        built, none = [], []
        for pos, d in enumerate(ordered):
            try:
                built.append(Item(d, consts, fam, pos))
            except explain.NoReason:
                # pass 4: no true sentence about the right man fits two lines (the old side-based wording is retired)
                none.append(d.id)
        why = Counter(_why_out(it) for it in built)
        LEFT_OUT[k] = {"no right-man sentence in two lines": len(none),
                       **{w: why[w] for w in ("wrong man", "same fact twice", "record figure not in his seasons",
                                              "more men than the table holds", "too many words: question",
                                              "too many words: reveal", "too many words: memo")}}
        LEFT_OUT_IDS[k] = {"no right-man sentence in two lines": none,
                           "same fact twice": [it.d.id for it in built if _why_out(it) == "same fact twice"]}
        items[k] = [it for it in built if _why_out(it) is None]
    # the lazy pairings (pipeline/lazy.py), fitted here on every question that may be scored so the dealer can keep
    # their points down; the validator measures them on the scored sets (the reason model held out by day)
    cand = [it for k in ("trade", "fa") for it in items[k] if it.ok]
    score_lazy([it for q in items.values() for it in q], cand)
    return items


def about_numbers(days: dict, consts: dict) -> dict:
    """The figures quoted in How it works ("Why a hole rarely decides it"), read from the fitted constants and
    from the day files themselves, so the paragraph can never drift from the data."""
    rc = consts["roster"]
    scored = [it for S, _E in days.values() for it in S]
    added = rc["typical_fit"]["hitter_added"]["winter"][0]
    return {"second_string": round(100 * float(rc["lineup"]["w"][1])),
            "crowd_cost": round(abs(float(added)), 2),
            "in_season_share": round(100 * float(rc["in_season_share"])),
            "need_key": sum(1 for it in scored if "need" in it.d.grade.key),
            "need_hinge": sum(1 for it in scored if "need" in it.d.grade.hinges),
            "scored": len(scored)}


def build(out_dir: Path = OUT, ledger_path: Path = LEDGER, quiet: bool = False, n_scored: int | None = None) -> dict:
    consts = fit.load()
    everything = pool.load()
    n_scored = scored_per_day() if n_scored is None else n_scored
    ledger = load_ledger() if ledger_path == LEDGER else {"seed": SEED, "locked_through": 0, "days": {}}
    locked_n = int(ledger.get("locked_through", 0))
    locked = {int(k): v for k, v in ledger.get("days", {}).items() if int(k) <= locked_n}
    locked_ids = {i for ids in locked.values() for i in ids}
    qualifiers = [d for d in everything if d.grade is not None and (d.ok or d.id in locked_ids)]
    items = prepare(consts, qualifiers)
    days = deal(items, locked, n_scored)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("[0-9][0-9][0-9][0-9].json"):
        old.unlink()
    for day, (S, E) in sorted(days.items()):
        _write(out_dir / f"{day:04d}.json", render_day(day, S, E))
    today = market.today_season(consts)      # the yardstick for "today's money", named in How it works
    _write(out_dir / "index.json", {"v": VERSION, "days": len(days), "scored_per_day": n_scored,
                                    "money": {"season": today, "per_win": round(market.price_per_win(today, consts))},
                                    "about": about_numbers(days, consts)})
    new_ledger = {"seed": SEED, "locked_through": locked_n,
                  "days": {str(day): [it.d.id for it in S + E] for day, (S, E) in sorted(days.items())}}
    ledger_path.write_text(json.dumps(new_ledger, indent=0) + "\n", encoding="utf-8")
    counts = Counter(it.kind for S, E in days.values() for it in S + E)
    left = {k: len(items[k]) - counts[k] for k in ("trade", "fa", "rule5")}
    scored_views = [it.view for S, _E in days.values() for it in S]
    if not quiet:
        print(f"{len(days)} days written to {out_dir} ({locked_n} locked), {n_scored} scored a day")
        print("questions used:", dict(counts), "| left over:", left)
        print("left out before dealing:", LEFT_OUT, "| memo parts dropped to fit:", dict(reveal.DROPS))
        print("no right-man sentence:", {k: v["no right-man sentence in two lines"] for k, v in LEFT_OUT_IDS.items()})
        tb = lazy.table(scored_views)
        for k, v in sorted(tb.items(), key=lambda kv: -kv[1])[:12]:
            print(f"  {k:80s} {v:5.1f}")
        by_day = {day: [it.view for it in S] for day, (S, _E) in days.items()}
        held = lazy.heldout_pairs(by_day)
        for k, v in sorted(held.items(), key=lambda kv: -kv[1].get("worst", 0))[:5]:
            print(f"  {k:80s} {v}")
    return {"days": len(days), "used": dict(counts), "left": left, "left_out": LEFT_OUT, "left_out_ids": LEFT_OUT_IDS}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lock", type=int, default=None,
                    help="mark days 1..N as published: their questions will never change")
    ap.add_argument("--scored", type=int, default=None, help="override scored_per_day (5 or 10)")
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
    build(n_scored=args.scored)


if __name__ == "__main__":
    main()
