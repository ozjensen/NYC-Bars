"""TOPIC "roster": the club depth chart (pipeline/roster.py) and the evidence behind it.

Run from the project root:
    python research/roster.py           rebuilds every number and rewrites research/roster.md (about 3 minutes)
    python research/roster.py --save    the same, and saves the fitted constants to pipeline/constants.json
                                        under "roster" and "_roster_report" (what python -m pipeline.roster_fit does)

Nothing here is imported by the pipeline. This file is on the FITTING side: it sets charts built
from what was known on a date beside what then happened. The charts themselves come from
pipeline/roster.py, which never sees a result dated on or after the chart's date
(tests/test_roster.py proves it by destroying the future and rebuilding).

Every number in roster.md is computed here. The only things written by hand are the wording
and one editorial list: which famous moves to show (player names and a year, taken from
pipeline/famous.py's list; every other fact about them is looked up).

Sections (each is a function returning lines of markdown):
  s_members     who is on a club: recall and ghosts by decade and time of year; causes of misses
  s_positions   roles and positions: the eligibility rule checked, the defensive spectrum, the DH
  s_weights     question 1: deployment weights (three views of the evidence, what was dropped)
  s_fade        question 2: how long a chart's edge lasts
  s_compare     question 3a: sum of projections vs depth chart vs league average, out of sample
  s_acquire     question 3b: the acquisition test, and the departure test
  s_in_season   question 4: what can and cannot be checked for a date inside a season
  s_examples    fifteen charts and ten trades
"""
from __future__ import annotations

import collections
import os
import pickle
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import fit as pfit, metric, moves, players, roster, roster_fit as rf, seasons, sources  # noqa: E402

OUT = Path(__file__).resolve().parent / "roster.md"
SEED = 1969                      # the one seed behind every random pick in the report
T = pd.Timestamp
VAL_YEARS = range(1970, 2020)    # seasons the membership check covers
NO_MID = (1981, 1994)            # no mid-season date in a season cut by a strike (as in the game)
PLAYED_PA, PLAYED_OUTS = 50, 60  # "played real time for the club": 50 plate appearances or 20 innings
EST = rf.EST                     # an "established" acquisition: projected wins that season, by role
UNIT_WORD = {"H": "hitters", "SP": "starters", "RP": "relievers"}

# Famous moves shown as examples: names and a year only (an editorial pick, from pipeline/famous.py).
# For a trade, `chart_for` is the name of the player whose NEW club's chart is shown.
FAMOUS_TRADES = [
    (1971, ["Nolan Ryan", "Jim Fregosi"]),
    (1971, ["Joe Morgan", "Lee May"]),
    (1977, ["Tom Seaver", "Pat Zachry"]),
    (1983, ["Keith Hernandez", "Neil Allen"]),
    (1990, ["Roberto Alomar", "Fred McGriff"]),
    (1997, ["Mark McGwire", "T. J. Mathews"]),
    (2014, ["Josh Donaldson", "Brett Lawrie"]),
]
FAMOUS_CHARTS = [
    ("trade", 1990, ["Jeff Bagwell", "Larry Andersen"], "Larry Andersen"),
    ("trade", 2016, ["Aroldis Chapman", "Gleyber Torres"], "Aroldis Chapman"),
    ("trade", 1972, ["Steve Carlton", "Rick Wise"], "Steve Carlton"),
    ("trade", 2007, ["Miguel Cabrera", "Dontrelle Willis"], "Miguel Cabrera"),
    ("trade", 1998, ["Randy Johnson", "Freddy Garcia"], "Randy Johnson"),
    ("trade", 1982, ["Ryne Sandberg", "Larry Bowa"], "Ryne Sandberg"),
    ("fa", 1992, ["Greg Maddux"], "Greg Maddux"),
    ("fa", 1992, ["Barry Bonds"], "Barry Bonds"),
    ("fa", 2000, ["Alex Rodriguez"], "Alex Rodriguez"),
    ("fa", 2001, ["Jason Giambi"], "Jason Giambi"),
]
N_RANDOM_CHARTS, N_RANDOM_TRADES = 5, 3


# =============================================================================== small tools
def table(header: list, rows: list) -> list:
    out = ["| " + " | ".join(str(h) for h in header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return out + [""]


def f(x, d: int = 2) -> str:
    return "n/a" if x is None or x != x else f"{x:.{d}f}"


def sg(x, d: int = 2) -> str:
    return "n/a" if x is None or x != x else f"{x:+.{d}f}"


def pct(x, d: int = 1) -> str:
    return "n/a" if x is None or x != x else f"{100 * x:.{d}f}%"


def pm(b, se, d: int = 2) -> str:
    return f"{b:+.{d}f} ± {se:.{d}f}"


def ordinal(n: int) -> str:
    n = int(n)
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def day(d: pd.Timestamp) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def cached(name: str, make):
    """Development aid only: with ROSTER_STUDY_CACHE set to a folder, slow tables are kept there
    between runs. The report is always published from a run without it."""
    folder = os.environ.get("ROSTER_STUDY_CACHE")
    if not folder:
        return make()
    path = Path(folder) / f"{name}.pkl"
    if path.exists():
        with open(path, "rb") as fh:
            return pickle.load(fh)
    out = make()
    with open(path, "wb") as fh:
        pickle.dump(out, fh)
    return out


_T0 = time.time()


def say(msg: str) -> None:
    print(f"  [{time.time() - _T0:5.0f}s] {msg}", flush=True)


def ols(X, y) -> tuple:
    return rf._ols(X, y)


coef_spread = rf.coef_spread


_NAMES: dict = {}


def club(code: str, year: int) -> str:
    """A club's name in a season, from the Lahman Teams table (falls back to the code)."""
    if not _NAMES:
        for r in sources.teams().itertuples(index=False):
            _NAMES[(int(r.year), r.team)] = r.name
    for y in (year, year - 1, year + 1, year - 2, year + 2):
        if (y, code) in _NAMES:
            return _NAMES[(y, code)]
    return code


def fr_name(fr: str, year: int) -> str:
    return club(roster.code_in(fr, year) or fr, year)


def who(pid: str) -> str:
    return roster._timelines()["name"].get(pid, pid)


# =============================================================================== 1. who is on a club
WHENS = (("winter", lambda S: T(year=S - 1, month=12, day=15)),
         ("spring", lambda S: T(year=S, month=3, day=20)),
         ("mid-season", lambda S: T(year=S, month=7, day=1)))


def _played() -> tuple:
    st = metric.player_stints()
    st = st[(st.year >= 1966) & (st.year <= rf.DATA_LAST)]
    played: dict = {}
    anyplay: dict = {}
    for pid, y, team, pa, ipo in zip(st.pid, st.year, st.team, st.pa, st.ipouts):
        fr = roster.franchise(team)
        d = played.setdefault((fr, int(y)), {})
        a = d.get(pid, (0.0, 0.0))
        d[pid] = (a[0] + pa, a[1] + ipo)
        anyplay.setdefault(pid, []).append((int(y), fr))
    return played, anyplay


def membership_check(gap: int, detail: bool) -> dict:
    """members() against what then happened, on three dates around every season, with MAX_GAP = gap.

    Recall. Take every man who went on to play real time for the club in season S (50 plate
    appearances or 20 innings) and who was already a big leaguer on the date. Leave out the men the
    club had not yet acquired on the date (the file shows them arriving later) and, for the mid-season
    date, the men who had already left. Of the rest, how many does members() name?
    Ghosts. Of the men members() names, how many did not play for the club in season S or S+1?"""
    old = roster.MAX_GAP
    roster.MAX_GAP = gap
    for fn in (roster._members, roster._chart, roster._league):
        fn.cache_clear()
    try:
        tl = roster._timelines()
        played, anyplay = _played()
        _, _, key = roster._resolve(None)
        rows, misses, ghosts = [], [], []
        for S in VAL_YEARS:
            start, end = roster._season_window(S)
            for when, mk in WHENS:
                if when == "mid-season" and S in NO_MID:
                    continue
                date = mk(S)
                D = roster._ymd(date)
                sp = seasons.locate(date)
                for lg in ("AL", "NL"):
                    for fr in roster.league_clubs(lg, S):
                        mem = {m.pid: m for m in roster._members(fr, D)}
                        pl = played.get((fr, S), {})
                        nxt = played.get((fr, S + 1), {})
                        hit = miss = 0
                        w_hit = w_miss = 0.0
                        for pid, (pa, ipo) in pl.items():
                            if not (pa >= PLAYED_PA or ipo >= PLAYED_OUTS):
                                continue
                            deb = tl["debut"].get(pid)
                            if deb is None or deb >= D:
                                continue
                            tr = tl["trans"].get(pid, ())
                            tin = [x for x in tr if x[4] and roster.franchise(x[4]) == fr and D <= x[0] <= end]
                            if tin and not [x for x in tr if x[3] and roster.franchise(x[3]) == fr and D <= x[0] < tin[0][0]]:
                                continue            # the club acquired him on or after the date
                            if when == "mid-season":
                                inv = [x for x in tr if start <= x[0] < D
                                       and ((x[3] and roster.franchise(x[3]) == fr) or (x[4] and roster.franchise(x[4]) == fr))]
                                if inv and inv[-1][3] and roster.franchise(inv[-1][3]) == fr \
                                        and not (inv[-1][4] and roster.franchise(inv[-1][4]) == fr):
                                    continue        # he had already left
                            wt = pa / 650 + ipo / 600
                            if pid in mem:
                                hit += 1
                                w_hit += wt
                                continue
                            miss += 1
                            w_miss += wt
                            if detail:
                                w = roster._where(pid, D, sp, tl)
                                done = [r for r in tl["stints"].get(pid, ()) if r[0] <= sp.last_season]
                                prior_here = bool(done) and roster.franchise(done[-1][2]) == fr
                                arr = [x for x in tr if x[4] and roster.franchise(x[4]) == fr and x[0] < D
                                       and (not done or x[0] >= roster._season_window(done[-1][0])[0])]
                                if w is not None and w[0] == fr:
                                    why = "dropped as stale: no big-league game for two full seasons and no move on record, then he came back"
                                elif not prior_here and not arr:
                                    why = "the transaction file has no record of how he got to the club"
                                elif w is not None and w[0] is None:
                                    why = "the file shows him released or made a free agent and never shows the club re-signing him"
                                elif w is None:
                                    died = roster._deaths().get(pid)
                                    why = ("he had died before the date (the chart is right to leave him off)"
                                           if died is not None and died < D else "other")
                                else:
                                    why = "the file's last word has him with another club (his return is not recorded)"
                                misses.append((why, fr, S, when, pid))
                        n_ghost, gw, tw = 0, 0.0, 0.0
                        for pid in mem:
                            p0 = roster._base(pid, sp.season, key).proj[0]
                            tw += p0
                            if pid in pl or pid in nxt:
                                continue
                            n_ghost += 1
                            gw += p0
                            if detail:
                                tr = [x for x in tl["trans"].get(pid, ()) if x[0] >= D]
                                dep = [x for x in tr if x[3] and roster.franchise(x[3]) == fr]
                                later = [(y, g) for (y, g) in anyplay.get(pid, []) if y >= S]
                                if dep and dep[0][0] > (S + 1) * 10000 + 1231:
                                    cat = "no game for two seasons, then moved on"
                                elif dep:
                                    cat = ("released or left as a free agent later (the move is dated after the chart)"
                                           if dep[0][2] in roster.OUT_TYPES else
                                           "traded, sold or lost on waivers later (the move is dated after the chart)")
                                elif not later:
                                    cat = "never played in the majors again (retired, hurt or sent down for good)"
                                elif all(g != fr for _, g in later):
                                    cat = "played elsewhere later; his departure is not in the file"
                                else:
                                    cat = "played for the club again, but more than a season later"
                                ghosts.append((S, when, fr, pid, cat, p0))
                        rows.append((S, when, fr, len(mem), hit, miss, w_hit, w_miss, n_ghost, gw, tw))
        df = pd.DataFrame(rows, columns="S when fr n hit miss w_hit w_miss ghosts gw tw".split())
        return {"rows": df, "misses": misses,
                "ghosts": pd.DataFrame(ghosts, columns="S when fr pid cat proj".split())}
    finally:
        roster.MAX_GAP = old
        for fn in (roster._members, roster._chart, roster._league):
            fn.cache_clear()


def _recall_table(df: pd.DataFrame, by: list) -> pd.DataFrame:
    g = df.groupby(by, sort=False).sum(numeric_only=True)
    size = df.groupby(by, sort=False).size()
    return pd.DataFrame({"club_dates": size, "members": g.n / size, "expected": g.hit + g.miss, "found": g.hit,
                         "recall": g.hit / (g.hit + g.miss), "recall_wt": g.w_hit / (g.w_hit + g.w_miss),
                         "ghost_n": g.ghosts / g.n, "ghost_value": g.gw / g.tw})


def s_members() -> tuple:
    say("membership check (three settings of the staleness rule) ...")
    res = {gap: cached(f"members_gap{gap}", lambda gap=gap: membership_check(gap, detail=(gap == roster.MAX_GAP)))
           for gap in (0, 1, 2)}
    main = res[roster.MAX_GAP]
    df = main["rows"].copy()
    df["decade"] = (df.S // 10 * 10).astype(str) + "s"
    L = ["## 1. Who is on a club: `members(team, date)`", ""]
    L += [
        "**The rule.** Start from the club each man last played for in a completed season. Walk his transactions "
        "forward to the date: a trade, purchase, waiver claim, draft pick or signing moves him; a release or a grant "
        "of free agency takes him off every club until somebody signs him. A transaction dated only to the month "
        "counts from the first of the next month, one dated only to the year from that Opening Day. A man who debuted "
        "earlier this season belongs to the club he debuted with. A man who has died is on no club. A man with no "
        f"big-league game for {roster.MAX_GAP + 1} full seasons and no move on record since is dropped as stale. "
        "Nothing dated on or after the chart's date is read.", "",
        "**The check.** Three dates around every season from "
        f"{VAL_YEARS[0]} to {VAL_YEARS[-1]}: 15 December before it (winter), 20 March (spring), 1 July (mid-season; "
        f"not in {' or '.join(str(y) for y in NO_MID)}). *Recall*: of the men who went on to play real time for the "
        f"club that season ({PLAYED_PA} plate appearances or {PLAYED_OUTS // 3} innings), were already big leaguers "
        "on the date, had not yet left, and were not acquired later, how many does `members()` name? *Ghosts*: of the "
        "men it names, how many did not play for the club in that season or the next? Ghosts are counted two ways: by "
        "head, and by their share of the club's projected wins (a ghost who projects for nothing does not bend a chart).", ""]
    t = _recall_table(df, ["when"])
    L += ["### 1a. All seasons, by time of year", ""]
    L += table(["time of year", "club-dates", "members per club", "men expected", "found", "recall",
                "recall, weighted by playing time", "ghosts (by head)", "ghosts (share of projected wins)"],
               [[k, int(r.club_dates), f(r.members, 1), int(r.expected), int(r.found), pct(r.recall), pct(r.recall_wt),
                 pct(r.ghost_n), pct(r.ghost_value)] for k, r in t.iterrows()])
    t2 = _recall_table(df, ["decade", "when"])
    L += ["### 1b. By decade and time of year", ""]
    L += table(["decade", "time of year", "men expected", "recall", "ghosts (by head)", "ghosts (share of projected wins)"],
               [[k[0], k[1], int(r.expected), pct(r.recall), pct(r.ghost_n), pct(r.ghost_value)] for k, r in t2.iterrows()])
    worst = t2.recall.min()
    L += [f"The worst cell of the table has recall {pct(worst)}. Recall does not depend on the decade or the time of year.", ""]

    # the staleness rule
    L += ["### 1c. The one judgement call: how long a man may be out of sight", "",
          "A man who has not played in the majors for a while is usually in the minors, hurt or retired, and the file "
          "does not say which. Keep him and the chart collects ghosts; drop him and it misses the men who come back.", ""]
    rows = []
    for gap in (0, 1, 2):
        g = res[gap]["rows"].sum(numeric_only=True)
        rows.append([f"{gap + 1} season{'s' if gap else ''}" + (" (used)" if gap == roster.MAX_GAP else ""),
                     pct(g.hit / (g.hit + g.miss), 2), int(g.miss), pct(g.ghosts / g.n), pct(g.gw / g.tw)])
    L += table(["dropped after this long without a game or a move", "recall", "men missed", "ghosts (by head)",
                "ghosts (share of projected wins)"], rows)

    # misses
    by_reason = collections.Counter(m[0] for m in main["misses"])
    total_miss = sum(by_reason.values())
    L += ["### 1d. Why men are missed", "",
          f"{total_miss} misses in {int(t.expected.sum())} expected men, over the three dates:", ""]
    ex_rows = []
    for why, n in by_reason.most_common():
        ex = [m for m in main["misses"] if m[0] == why]
        seen, shown = set(), []
        for _, fr, S, when, pid in ex:
            if pid in seen:
                continue
            seen.add(pid)
            shown.append(f"{who(pid)} ({fr_name(fr, S)}, {S})")
            if len(shown) == 3:
                break
        ex_rows.append([why, n, "; ".join(shown)])
    L += table(["cause", "misses", "examples"], ex_rows)

    # ghosts
    gh = main["ghosts"]
    spring = gh[gh.when == "spring"]
    members_spring = df[df.when == "spring"].n.sum()
    value_spring = df[df.when == "spring"].tw.sum()
    g = spring.groupby("cat").agg(n=("pid", "size"), proj=("proj", "sum")).sort_values("n", ascending=False)
    L += ["### 1e. Where ghosts come from (spring charts)", "",
          f"Of {int(members_spring)} members named on spring charts, {len(spring)} ({pct(len(spring) / members_spring)}) "
          f"did not play for the club that season or the next. They hold {pct(spring.proj.sum() / value_spring)} of the "
          "projected wins. By what the record later shows:", ""]
    L += table(["what became of him", "ghosts", "share of all members", "share of projected wins"],
               [[k, int(r.n), pct(r.n / members_spring), pct(r.proj / value_spring, 2)] for k, r in g.iterrows()])
    top = spring[spring.cat.str.startswith("never played")].sort_values("proj", ascending=False).head(5)
    names = "; ".join(f"{who(r.pid)} ({fr_name(r.fr, r.S)}, spring {r.S}, projected {f(r.proj, 1)})" for r in top.itertuples())
    L += ["Most ghosts are fringe men who were still the club's property and were cut or sent down for good; nothing "
          "dated before the chart says so. The ghosts that matter are the few good players who never played again. "
          f"The five largest on spring charts: {names}. A retirement or a career-ending injury is not in the "
          "transaction file as a dated event before the fact, so the chart cannot know it. **This is a limit, not a "
          "bug:** such a man stays on the chart until the staleness rule drops him.", ""]

    L += ["### 1f. What was found and fixed", "",
          "- **Free-agent compensation picks** (transaction type `Fc`, 1982-85) were not read as arrivals, so a man taken "
          "that way was missing from his new club and a ghost on his old one. Now read. A test covers the case.",
          "- **Voided deals** (`Tv`, `Pv`, `Wv`) were checked against the file's own description: the row records the "
          "player going back, so it is read as a move to the club named. A test covers a voided purchase.",
          "- **Month-only and year-only dates** are counted from the first day they are certainly in the past (the "
          "first of the next month; that Opening Day). A test covers a month-only date.",
          "- **Deaths** come from the Lahman People table by date. A test covers one.",
          "- The remaining misses (table 1d) are men the file itself loses track of. They cannot be fixed with data "
          "dated before the chart without guessing.", ""]
    summary = {"recall": {k: float(r.recall) for k, r in t.iterrows()},
               "ghost_n": {k: float(r.ghost_n) for k, r in t.iterrows()},
               "ghost_value": {k: float(r.ghost_value) for k, r in t.iterrows()},
               "worst_cell": float(worst), "misses": int(total_miss), "expected": int(t.expected.sum())}
    return L, summary


# =============================================================================== 2. roles and positions
def eligibility_trials(off: float) -> list:
    """The eligibility rule is stated, not fitted. Does its exact form matter? Redo every Opening Day
    chart under other rules and score each out of sample, as section 5 does."""
    shipped = (dict(roster.SPECTRUM), roster.ELIG_MIN_GAMES)
    up = {**shipped[0], "LF": ("RF", "1B", "CF"), "RF": ("LF", "1B", "CF"), "2B": ("3B", "SS"), "3B": ("1B", "2B")}
    trials = [("the rule as shipped", shipped[0], shipped[1]),
              ("also allow moves UP the spectrum (LF or RF to CF, 2B to SS, 3B to 2B)", up, shipped[1]),
              ("no moves to a new position at all (except to DH)", {k: () for k in shipped[0]}, shipped[1]),
              ("5 games are enough to be trusted at a position", shipped[0], 5),
              ("40 games are needed", shipped[0], 40)]
    rows = []
    try:
        for name, spec, games in trials:
            roster.SPECTRUM, roster.ELIG_MIN_GAMES = spec, games
            for fn in (roster._base, roster._chart, roster._league):
                fn.cache_clear()
            c = rf.compare(rf.frames(off=off), {"off_position": off}, horizons=(0, 1))

            def get(h, t):
                return float(c[(c.h == h) & (c.target == t)].r2_chart.iloc[0])
            rows.append([name, pct(get(0, "any position"), 2), pct(get(1, "any position"), 2), pct(get(0, "CF"), 2),
                         pct(get(0, "SS"), 2), pct(get(0, "club"), 2)])
    finally:
        roster.SPECTRUM, roster.ELIG_MIN_GAMES = shipped
        for fn in (roster._base, roster._chart, roster._league):
            fn.cache_clear()
    return rows


def s_positions(F: dict, P: pd.DataFrame) -> list:
    say("roles and positions ...")
    L = ["## 2. Roles and positions", "",
         "**Role.** Hitter, starter or reliever comes from the pipeline's own reading of the last completed seasons "
         "(`players.py`): a pitcher who started at least half his games is a starter.", "",
         f"**Positions a hitter may be given at full value.** His main position, and any position where he has at least "
         f"{roster.ELIG_MIN_GAMES} games and {pct(roster.ELIG_MIN_SHARE, 0)} of his games in the field over the last "
         f"{roster.ELIG_SEASONS} completed seasons. This is a stated rule, not a fitted one.", "",
         "**Positions at a discount.** One step down the defensive spectrum from a position he has played, and "
         "designated hitter for anybody. The steps allowed: "
         + "; ".join(f"{k} to {' or '.join(v)}" for k, v in roster.SPECTRUM.items() if v)
         + f". The discount is fitted in section 3 ({f(roster._resolve(None)[1]['off_position'])} of his projection).", "",
         "**The deal.** The nine (or eight) best are placed to maximise projected wins, each man at one position; then "
         "the best backups from who is left; then a third string.", ""]

    # --- did the first-string man play there?
    a = rf.actual()
    first = P[(P.group == "H") & (P.place == 1)][["S", "fr", "pid", "slot", "native"]]
    mine = a.rename(columns={"year": "S"}).merge(first, on=["S", "fr", "pid"])
    tot = mine.groupby(["S", "fr", "pid"]).pt.sum().rename("pt_club")
    at = mine[mine.bucket == mine.slot].groupby(["S", "fr", "pid"]).pt.sum().rename("pt_slot")
    top = mine.sort_values("pt", ascending=False).drop_duplicates(["S", "fr", "pid"]).set_index(["S", "fr", "pid"]).bucket.rename("top")
    d = first.set_index(["S", "fr", "pid"]).join([tot, at, top]).fillna({"pt_club": 0.0, "pt_slot": 0.0}).reset_index()
    d["kind"] = np.where(d.native, "a position he had played", np.where(d.slot == "DH", "designated hitter (had not been one)",
                                                                         "a position down the spectrum"))
    club_pt = a[a.bucket.isin(roster.FIELD + ("DH",))].groupby(["year", "fr", "bucket"]).pt.sum()
    d["club_slot"] = [club_pt.get((S, fr, s), np.nan) for S, fr, s in zip(d.S, d.fr, d.slot)]
    rows = []
    for k, g in list(d.groupby("kind", sort=False)) + [("all first-string men", d)]:
        here = g[g.pt_club > 0.05]
        rows.append([k, len(g), pct(len(here) / len(g)), pct((here.top == here.slot).mean()),
                     pct(here.pt_slot.sum() / here.pt_club.sum()), pct(g.pt_slot.sum() / g.club_slot.sum())])
    L += ["### 2a. Did the first-string man play where the chart put him?", "",
          f"Every club's chart on Opening Day morning, {rf.FIT_FIRST}-{rf.FIT_LAST} "
          f"({d.groupby(['S', 'fr']).ngroups} club-seasons), against that season's games by position.", ""]
    L += table(["the chart gave him", "men", "played for the club that season", "of those: it was his most-played position",
                "of those: share of his playing time spent there", "share of the club's playing time at the position that he took"],
               rows)
    L += ["The chart is a statement about who has the first claim on a position, not a forecast of who plays every day: "
          "the last column is what the weights in section 3 have to absorb.", ""]

    # --- new positions: how often, and which
    games = roster._games()
    men = F["men"][F["men"].kind == "H"]
    labels = [l for _, l in roster.POS_COLS]
    cat_games = collections.Counter()
    moves_new = collections.Counter()
    for S, pid, pos in zip(men.S, men.pid, men.pos):
        v = games.get((pid, int(S)))
        if v is None:
            continue
        elig, reach = roster._eligibility(pid, int(S), pos)
        for q, g in zip(labels, v):
            if q == "DH" or g <= 0:
                continue
            c = "had" if q in elig else ("reach" if q in reach else "neither")
            cat_games[(q, c)] += g
            if c != "had":
                moves_new[(pos, q)] += g
    rows = []
    for q in roster.FIELD:
        tot_q = sum(cat_games[(q, c)] for c in ("had", "reach", "neither"))
        rows.append([q, int(tot_q), pct(cat_games[(q, "had")] / tot_q), pct(cat_games[(q, "reach")] / tot_q),
                     pct(cat_games[(q, "neither")] / tot_q)])
    all_tot = sum(cat_games.values())
    rows.append(["all", int(all_tot)] + [pct(sum(v for (q, c), v in cat_games.items() if c == k) / all_tot)
                                         for k in ("had", "reach", "neither")])
    L += ["### 2b. How often does a man play a position the rule did not give him?", "",
          "Games in the field that season by the hitters on Opening Day charts, split by what the rule said about the "
          "man and the position beforehand.", ""]
    L += table(["position", "games", "by men who had played it (full value)", "by men one step up the spectrum (discount)",
                "by men the rule would not put there"], rows)
    new_tot = sum(moves_new.values())
    rows = []
    for (frm, to), g in moves_new.most_common(14):
        rows.append([f"{frm} to {to}", int(g), pct(g / new_tot), "yes" if to in roster.SPECTRUM.get(frm, ()) else "no"])
    L += ["The commonest moves to a new position (by the man's main position; a utility man can reach a position "
          "through any position he has played, so the last column is about the main position only):", ""]
    L += table(["main position to new position", "games", "share of all new-position games", "allowed by the spectrum from his main position"], rows)

    # --- does the exact rule matter?
    say("  eligibility rule: four other versions, scored out of sample ...")
    trials = cached("elig_trials", lambda: eligibility_trials(F["off"]))
    L += ["### 2c. Does the exact rule matter?", "",
          "The rule is stated, not fitted, so it was checked for sensitivity instead: every Opening Day chart redone "
          "under four other rules, each scored out of sample exactly as in section 5 (share of the spread between "
          "clubs that the chart explains).", ""]
    L += table(["rule", "any single position, this season", "any single position, next season", "centre field", "shortstop", "whole club"], trials)
    L += ["It does not. No version is better or worse by more than a fraction of a point, so the plain rule stays. In "
          "particular, letting corner outfielders play centre and second basemen play short (which table 2b shows "
          "clubs do) does not help the chart say what a club will get there.", ""]

    # --- the DH
    ap = sources.appearances()
    ap = ap[ap.year >= 1969]
    lg = [roster.league_of(t, int(y)) for t, y in zip(ap.team, ap.year)]
    dh = pd.DataFrame({"year": ap.year.values, "lg": lg, "team": ap.team.values, "g": ap.G_dh.fillna(0).values})
    dh = dh[dh.lg.notna()]
    per = dh.groupby(["year", "lg"]).g.sum() / dh.groupby(["year", "lg"]).team.nunique()
    years = [1972, 1973, 1985, 1996, 1997, 2010, 2019, 2020, 2021, 2022, 2023]
    L += ["### 2d. The designated hitter", "",
          "Games at designated hitter per club, from the appearance file, and whether the chart gives the league a DH slot.", ""]
    L += table(["season", "AL: DH games per club", "AL chart has a DH", "NL: DH games per club", "NL chart has a DH"],
               [[y, f(per.get((y, "AL"), 0.0), 0), "yes" if roster.has_dh("AL", y) else "no",
                 f(per.get((y, "NL"), 0.0), 0), "yes" if roster.has_dh("NL", y) else "no"] for y in years])
    L += ["The National League's few DH games from 1997 are interleague games in American League parks: no slot. "
          "**Judgement call:** the 2020 National League played with a DH, but the rule was announced after that "
          "winter's decisions were made and the game asks no in-season 2020 question, so the 2020 NL chart has no DH slot.", ""]
    return L


# =============================================================================== 3. deployment weights
def _slot_strings(F: dict, h: int) -> pd.DataFrame:
    """One row per season, club and position: the credited value of the first, second and third string
    there, and what the club got at the position in season S+h."""
    c = F["cells"][F["cells"].h == h]
    piv = c.pivot_table(index=["S", "fr", "slot"], columns="k", values="v", aggfunc="sum").fillna(0.0)
    for k in (1, 2, 3):
        if k not in piv.columns:
            piv[k] = 0.0
    piv = piv.rename(columns={1: "v1", 2: "v2", 3: "v3"}).reset_index()
    tg = rf._targets()
    piv["y"] = [tg.get((S + h, fr, s), np.nan) for S, fr, s in zip(piv.S, piv.fr, piv.slot)]
    return piv[piv.y.notna()]


def _club_strings(F: dict) -> pd.DataFrame:
    """One row per season and club (this season only): summed projections by string and by place in
    the queues, with what the club's lineup and pitching then produced."""
    c = F["cells"][F["cells"].h == 0]
    b = F["bench"][F["bench"].h == 0]
    a = F["arms"][F["arms"].h == 0]
    out = c.pivot_table(index=["S", "fr"], columns="k", values="v", aggfunc="sum").fillna(0.0)
    out = out.rename(columns={1: "L1", 2: "L2", 3: "L3"})
    out["L3B"] = out.get("L3", 0.0) + b.groupby(["S", "fr"]).proj.sum().reindex(out.index).fillna(0.0)
    out["n_fringe"] = (c[c.k == 3].groupby(["S", "fr"]).size().reindex(out.index).fillna(0)
                       + b.groupby(["S", "fr"]).size().reindex(out.index).fillna(0))
    for kind, n, lo, hi in (("SP", roster.ROTATION_SLOTS, "SP_top", "SP_rest"), ("RP", roster.BULLPEN_SLOTS, "RP_top", "RP_rest")):
        q = a[a.kind == kind]
        out[lo] = q[q.k <= n].groupby(["S", "fr"]).proj.sum().reindex(out.index).fillna(0.0)
        out[hi] = q[q.k > n].groupby(["S", "fr"]).proj.sum().reindex(out.index).fillna(0.0)
    out = out.reset_index()
    tg = rf._targets()
    for t in ("lineup", "rotation", "bullpen", "pitching"):
        out[f"y_{t}"] = [tg.get((S, fr, t), np.nan) for S, fr in zip(out.S, out.fr)]
    return out


def s_weights(fitted: dict, F: dict, P: pd.DataFrame) -> tuple:
    say("deployment weights ...")
    rc, rep = fitted["roster"], fitted["_roster_report"]
    L = ["## 3. Question 1: how much does each place on the chart count?", "",
         "The chart has to turn a list of men into a number for each position and unit. The question is how much of "
         "each man's projection to count, given where he stands. Three ways of asking the data were tried. They do not "
         "agree in every detail, and the differences decided the design.", "",
         f"Data: every club's chart on Opening Day morning, {rep['seasons'][0]}-{rep['seasons'][1]} "
         f"({rep['club_seasons']} club-seasons), built only from what was known that morning, set beside what the club "
         "then got. A club-season of a position player is split over the positions he played in proportion to games; a "
         "pitcher's between rotation and bullpen in proportion to estimated outs in each role. All figures are wins "
         "above replacement in 162-game seasons. A '±' is one standard error throughout; a 95% interval is given where "
         "it was computed by resampling whole seasons.", ""]

    # ---- view 1: by position
    T0 = _slot_strings(F, 0)
    X = np.column_stack([np.ones(len(T0)), T0.v1, T0.v2, T0.v3])
    b, se, r2 = ols(X, T0.y)
    L += ["### 3a. View one: position by position", "",
          "What a club got at a position, against the chart's first, second and third string there "
          f"({len(T0)} club-positions):", "",
          f"> wins at the position = {f(b[0])} + **{f(b[1])}** (± {f(se[1], 3)}) x first string + **{f(b[2])}** "
          f"(± {f(se[2], 3)}) x second string {sg(b[3])} (± {f(se[3], 3)}) x third string   (explains {pct(r2, 0)} of the spread)", "",
          "The first-string man is what matters at a position. The backup the chart puts there adds nothing that can be "
          "told from zero **at that position** (and a well-projected third string is, if anything, a sign of a "
          "position in dispute). So the earlier draft of this layer, which made each position worth "
          "'first string + 0.35 x second + 0.15 x third', was dropped: those weights were guesses, and this is the "
          "evidence against them. **A position is its first-string man.**", ""]
    view1 = {"first": (float(b[1]), float(se[1])), "second": (float(b[2]), float(se[2])), "third": (float(b[3]), float(se[3])), "r2": float(r2)}

    # ---- view 2: the whole club
    C = _club_strings(F)
    d = C[C.y_lineup.notna()]
    b2, se2, r22 = ols(np.column_stack([np.ones(len(d)), d.L1, d.L2, d.L3B]), d.y_lineup)
    b2c, se2c, _ = ols(np.column_stack([np.ones(len(d)), d.L1, d.L2, d.L3B, d.n_fringe]), d.y_lineup)
    b3, se3, r23 = ols(np.column_stack([np.ones(len(d)), d.SP_top, d.SP_rest, d.RP_top, d.RP_rest]), d.y_pitching)
    b4, se4, _ = ols(np.column_stack([np.ones(len(d)), d.SP_top, d.SP_rest, d.RP_top, d.RP_rest]), d.y_rotation)
    L += ["### 3b. View two: the whole club", "",
          "The backups do not vanish: they play all over the field. Add up each club's projections by string and set "
          f"them beside what its hitters produced in total ({len(d)} club-seasons):", "",
          f"> lineup wins = {f(b2[0])} + **{f(b2[1])}** (± {f(se2[1])}) x all first strings + **{f(b2[2])}** (± {f(se2[2])}) "
          f"x all second strings {sg(b2[3])} (± {f(se2[3])}) x third strings and the rest   (explains {pct(r22, 0)})", "",
          "Taken at face value, a win of second-string projection shows up for the club as fully as a win of "
          f"first-string projection, though it is {f(se2[2] / se2[1], 0)} times less certain. The negative figure for the fringe is not believable as it stands: clubs with "
          "many fringe men are clubs in turmoil. With the head-count of fringe men added to the equation its "
          f"coefficient is {pm(b2c[4], se2c[4])} wins a head and the fringe projection's becomes {pm(b2c[3], se2c[3])}. "
          "This view is too noisy and too tangled to set weights from.", "",
          "The same for pitching (the club's whole pitching staff as the target, because men the chart has as relievers "
          "start games and the other way round):", "",
          f"> pitching wins = {f(b3[0])} + **{f(b3[1])}** (± {f(se3[1])}) x the top {roster.ROTATION_SLOTS} starters "
          f"{sg(b3[2])} (± {f(se3[2])}) x spare starters + **{f(b3[3])}** (± {f(se3[3])}) x the top {roster.BULLPEN_SLOTS} "
          f"relievers {sg(b3[4])} (± {f(se3[4])}) x spare relievers   (explains {pct(r23, 0)})", "",
          f"With rotation wins alone as the target, the top-{roster.BULLPEN_SLOTS} relievers' projection still carries "
          f"{pm(b4[3], se4[3])}: some of the men the chart calls relievers end up starting.", ""]

    # ---- view 3: man by man
    L += ["### 3c. View three (the one used): man by man", "",
          "Follow each man instead of each position. For every man on every chart: his projection that morning, and "
          "the wins he then delivered **for that club** that season. The rate is wins delivered per win projected, "
          "added up over everyone at that place (a man who was cut or traded delivers little; that is the point).", ""]
    for group, title, word in (("H", "Hitters, by string", "string"), ("SP", "Starters, by place in the queue", "place"),
                               ("RP", "Relievers, by place in the queue", "place")):
        rows = []
        last = rep["delivery_by_place"][group][-1]["place"]
        for r in rep["delivery_by_place"][group]:
            if group == "H":
                name = {1: "first string", 2: "second string", 3: "third string", 4: "the rest"}[r["place"]]
            else:
                name = f"{ordinal(r['place'])}" if r["place"] < last else f"{ordinal(r['place'])} and beyond"
            rows.append([name, r["men"], f(r["projected_per_man"]), f(r["delivered_per_man"]), f(r["rate"]),
                         f"{f(r['lo'])} to {f(r['hi'])}"])
        L += [f"**{title}**", ""]
        L += table([word, "men", "projected wins per man", "delivered for the club per man", "rate", "95% interval for the rate"], rows)
    L += ["**The weights** are these rates relative to the regulars (the first string; the top "
          f"{roster.ROTATION_SLOTS} starters as a group; the top {roster.BULLPEN_SLOTS} relievers as a group), smoothed "
          "so that a weight can only fall as you go down the queue, and never above 1:", ""]
    L += table(["unit", "weights by place", "everyone further down"],
               [["lineup (first, second, third string)", ", ".join(f(x) for x in rc["lineup"]["w"]), f(rc["lineup"]["rest"])],
                ["rotation (1st to 10th starter)", ", ".join(f(x) for x in rc["rotation"]["a"]), f(rc["rotation"]["rest"])],
                ["bullpen (1st to 10th reliever)", ", ".join(f(x) for x in rc["bullpen"]["b"]), f(rc["bullpen"]["rest"])]])
    L += ["**How the three views fit together.** A position's value is its first-string man (view one). The second and "
          "third strings and the rest form the bench, a unit of its own inside the lineup, each man at his weight (view "
          "three). So when a newcomer pushes a regular to the bench, the club is credited with the newcomer in full and "
          f"keeps {pct(rc['lineup']['w'][1], 0)} of the regular's projection: the cost of the squeeze is "
          f"{pct(1 - rc['lineup']['w'][1], 0)} of the displaced man's projection, less whatever the man he in turn "
          "pushes down was worth.", "",
          f"**The views disagree on one thing, and it matters.** View two taken at face value ({f(b2[2])} ± {f(se2[2])} per "
          f"win of second-string projection) would mean a backup counts in full and crowding costs nothing. View three "
          f"says a second-string man delivers {f(rep['delivery_by_place']['H'][1]['rate'])} of his projection "
          f"({f(rep['delivery_by_place']['H'][1]['lo'])} to {f(rep['delivery_by_place']['H'][1]['hi'])}). The club-level "
          "figure is the less trustworthy of the two (clubs with good backups are deeper in ways the projections do not "
          "see, and one equation is being asked to separate three things that move together), but the honest position "
          "is that the weights alone do not settle whether crowding costs wins. Section 6 does: it looks at the event "
          "itself, a good player arriving where there already was one.", ""]

    # ---- stability
    rows = []
    for name, w in rep["weights_by_half"].items():
        rows.append([name.split(",")[0], ", ".join(f(x) for x in w["lineup"]["w"]) + f"; rest {f(w['lineup']['rest'])}",
                     ", ".join(f(x) for x in w["rotation"]["a"][:7]) + " ...", ", ".join(f(x) for x in w["bullpen"]["b"][:8]) + " ..."])
    L += ["### 3d. How steady are the weights?", "", "Fitted separately on each half of the seasons:", ""]
    L += table(["weights", "lineup", "rotation (first seven places)", "bullpen (first eight places)"], rows)
    L += ["The second- and third-string weights move by a few hundredths between halves; the weight for 'the rest' "
          "is poorly pinned down (its interval in the table above is wide) and matters little, because those men "
          "project for almost nothing. Section 5 uses weights fitted on one half to predict the other.", ""]

    # ---- off position
    L += ["### 3e. The discount for playing out of position", "",
          "For each candidate discount, every chart was dealt again with it. Then: what did first-string men who were "
          "dealt to a position they had **not** played deliver, per win projected, relative to first-string men at a "
          "position of their own? The right discount is the one that reproduces itself.", ""]
    L += table(["discount assumed", "men dealt off position", "delivered, relative to men at their own position",
                "... in the field", "... at designated hitter"],
               [[f(r["off"]), r["men_off_position"], f(r["delivered_relative"], 3), f(r["field_relative"], 3), f(r["dh_relative"], 3)]
                for r in rep["off_position_profile"]])
    L += [f"The answer barely depends on the assumption, and crosses it at **{f(rc['off_position'])}**. Men moved down "
          "the spectrum in the field keep more than men made into designated hitters; one figure is used for both "
          "because the samples are a few hundred men each.", ""]
    return L, view1


# =============================================================================== 4. the fade
def s_fade(fitted: dict, U5: pd.DataFrame) -> list:
    say("fade ...")
    rc, rep = fitted["roster"], fitted["_roster_report"]
    hs = (0, 1, 2, 3, 4)
    L = ["## 4. Question 2: how long does a chart's edge last?", "",
         "A chart drawn today says something about next season and the one after, but less: men leave, get hurt, lose "
         "their jobs. The measure: per win of chart value today, how many wins show up h seasons on. For the lineup, "
         "what the club got at each position against the chart's first-string value there (the deal is redone with "
         "each man's projection for that later season, and only the men on today's chart). For pitching, the club's "
         "pitching wins against the chart's rotation and bullpen values together.", ""]
    sl = rep["fade_slopes"]
    L += table(["unit", "this season", "next season", "two on", "three on", "four on"],
               [[u] + [f(x, 3) for x in sl[u]] for u in ("lineup", "rotation", "bullpen")])
    L += ["Relative to this season (this is the **fade**; the chart uses the first three columns):", ""]
    fa = rep["fade_through_five_seasons"]
    L += table(["unit", "this season", "next season", "two on", "three on", "four on"],
               [[u] + [f(x) for x in fa[u]] for u in ("lineup", "rotation", "bullpen")])
    # by half and bootstrap
    halves = {name: rf.fade_from(rf.fade_slopes(U5[U5.S % 2 == par], hs)) for name, par in rf.FOLDS}
    seasons_all = sorted(U5.S.unique())
    rng = np.random.default_rng(SEED)
    by_season = {S: U5[U5.S == S] for S in seasons_all}
    draws = {u: [] for u in ("lineup", "rotation", "bullpen")}
    for _ in range(200):
        pick = rng.integers(0, len(seasons_all), len(seasons_all))
        Ub = pd.concat([by_season[seasons_all[j]] for j in pick], ignore_index=True)
        fb = rf.fade_slopes(Ub, (0, 1, 2))
        for u in draws:
            draws[u].append([fb[u][1] / fb[u][0], fb[u][2] / fb[u][0]])
    rows = []
    for u in ("lineup", "rotation", "bullpen"):
        dd = np.array(draws[u])
        lo, hi = np.percentile(dd, 2.5, axis=0), np.percentile(dd, 97.5, axis=0)
        rows.append([u, f(fa[u][1]), f"{f(lo[0])} to {f(hi[0])}", f(fa[u][2]), f"{f(lo[1])} to {f(hi[1])}"]
                    + [f"{f(halves[name][u][1])}, {f(halves[name][u][2])}" for name, _ in rf.FOLDS])
    L += ["How well pinned down (95% intervals from resampling whole seasons, and the fade refitted on each half):", ""]
    L += table(["unit", "next season", "95% interval", "two on", "95% interval", "odd seasons only (next, two on)",
                "even seasons only (next, two on)"], rows)
    L += [f"A lineup's shape lasts: {pct(fa['lineup'][1], 0)} of today's edge at a position is still there next season "
          f"and {pct(fa['lineup'][2], 0)} the season after. A rotation's lasts a little less ({pct(fa['rotation'][1], 0)}, "
          f"{pct(fa['rotation'][2], 0)}). **A bullpen's does not last**: only {pct(fa['bullpen'][1], 0)} is left after a "
          "year, and its interval is wide. In `marginal()` the fade (times the squeeze of section 6) is the share of a "
          "later season's change that is taken from the chart; the rest is counted the old way (the player's own "
          "projection). Section 6e checks that use of it directly (does the cost of a squeeze still show a season later?).", ""]
    return L


# =============================================================================== 5. three predictors
def s_compare(cmp_: pd.DataFrame) -> tuple:
    say("three-way comparison ...")
    L = ["## 5. Question 3a: does the chart predict better than adding up projections?", "",
         "Three ways to say what a club will get at a position, or from a unit, set against what it got:", "",
         "- **league average**: every club gets the same number (the average of the training seasons);",
         "- **sum of projections** (the old way): add up the projections of the club's men. At a position: every hitter "
         "whose main position it is;",
         "- **depth chart**: the chart's value for the position or unit.", "",
         "Each of the last two is allowed one straight line (a level and a slope) fitted on the training seasons, so "
         "neither is punished for being on a different scale. **Out of sample throughout**: lines and chart weights "
         "fitted on odd seasons are tested on even seasons and the other way round, and the two halves are pooled "
         "(the off-position discount is the one figure not refitted by half; section 3e shows how little it matters). "
         "'Typical miss' is the root-mean-square error in wins. 'Spread explained' is the share of the league-average "
         "error that a predictor removes.", ""]
    name = {"any position": "**any single position**", "lineup": "lineup (all hitters)", "rotation": "rotation",
            "bullpen": "bullpen", "pitching": "all pitching", "club": "**whole club**"}

    def rows_for(h, targets):
        out = []
        for t in targets:
            r = cmp_[(cmp_.h == h) & (cmp_.target == t)]
            if r.empty:
                continue
            r = r.iloc[0]
            out.append([name.get(t, t), int(r.n), f(r.rmse_avg), f(r.rmse_old), f(r.rmse_chart), pct(r.r2_old), pct(r.r2_chart),
                        sg(100 * (r.r2_chart - r.r2_old), 1)])
        return out
    head = ["target", "test cases", "typical miss: league average", "sum of projections", "depth chart",
            "spread explained: sum of projections", "depth chart", "chart's gain (points)"]
    units = ["any position", "lineup", "rotation", "bullpen", "pitching", "club"]
    L += ["### 5a. This season", ""]
    L += table(head, rows_for(0, list(roster.FIELD) + ["DH"] + units))
    L += ["### 5b. Next season", ""]
    L += table(head, rows_for(1, units))
    L += ["### 5c. The season after next", ""]
    L += table(head, rows_for(2, units))

    def get(h, t, col):
        return float(cmp_[(cmp_.h == h) & (cmp_.target == t)][col].iloc[0])
    wins_pos = sum(1 for s in roster.FIELD + ("DH",) if get(0, s, "r2_chart") > get(0, s, "r2_old"))
    behind = [s for s in roster.FIELD + ("DH",) if get(0, s, "r2_chart") <= get(0, s, "r2_old")]
    behind_txt = ("" if not behind else " It is behind at " + ", ".join(
        f"{SLOT_WORD[s]} ({pct(get(0, s, 'r2_chart'))} against {pct(get(0, s, 'r2_old'))})" for s in behind)
        + (": who a club's DH will be is not something the deal can tell (table 2a), so a DH flag is weak too." if behind == ["DH"] else "."))
    L += [f"**Reading it.** At a single position the chart explains {pct(get(0, 'any position', 'r2_chart'))} of the "
          f"spread between clubs against {pct(get(0, 'any position', 'r2_old'))} for the sum of projections, and it is "
          f"ahead at {wins_pos} of {len(roster.FIELD) + 1} positions. That is the chart's real use: saying **where** a "
          f"club is strong or weak.{behind_txt} For the whole club the gain is small ({pct(get(0, 'club', 'r2_chart'))} against "
          f"{pct(get(0, 'club', 'r2_old'))}): how good a club is overall was already in the sum of its projections. "
          f"For the bullpen neither predictor does much better than the league average "
          f"({pct(get(0, 'bullpen', 'r2_chart'))} explained): **a bullpen 'strength' or 'weakness' flag is a weak "
          "statement and the later stage should word it softly or not show it.** Most of what happens at a position in "
          "one season is not predictable by anything here: the typical miss at a position is still "
          f"{f(get(0, 'any position', 'rmse_chart'))} wins.", ""]
    summary = {"pos_chart": get(0, "any position", "r2_chart"), "pos_old": get(0, "any position", "r2_old"),
               "club_chart": get(0, "club", "r2_chart"), "club_old": get(0, "club", "r2_old"),
               "pen_chart": get(0, "bullpen", "r2_chart"), "wins_pos": wins_pos,
               "pos_chart_1": get(1, "any position", "r2_chart"), "pos_old_1": get(1, "any position", "r2_old"),
               "pos_chart_2": get(2, "any position", "r2_chart"), "pos_old_2": get(2, "any position", "r2_old")}
    return L, summary


# =============================================================================== 6. the acquisition test
def acquisition_tables(fitted: dict, keep: dict) -> dict:
    """Every trade and signing of a big leaguer by a new club, with the chart's view that morning and
    what then happened (roster_fit.acquisitions). `oos`: the same, but the weights that set each
    chart's cost were fitted on the OTHER half of the seasons (the table the fit itself used)."""
    consts = dict(pfit.load())
    consts["roster"] = fitted["roster"]
    return {"full": rf.acquisitions(consts=consts), "oos": keep["acq_oos"], "dep": rf.departures(consts=consts)}


_established = rf.established
_pair = rf.with_pair


def _where_to(s: pd.Series) -> pd.Series:
    return (s.fillna("nobody")
            .str.replace(r"^(C|1B|2B|3B|SS|LF|CF|RF|DH)$", "another regular place", regex=True)
            .str.replace(r".* backup$", "the bench, as a backup", regex=True)
            .str.replace(r".* third string$", "the bench, third string", regex=True)
            .str.replace(r"^bench$", "the end of the bench", regex=True))


def s_acquire(fitted: dict, acq: dict) -> tuple:
    say("acquisition test ...")
    rc, rep = fitted["roster"], fitted["_roster_report"]
    place_rate = rf.place_rates(rep["delivery_by_place"])
    A, AO, Dp = acq["full"], acq["oos"], acq["dep"]
    off = A[~A.in_season & A.inc_pid.notna()]
    offO = AO[~AO.in_season & AO.inc_pid.notna()]
    H = _pair(_established(off, "H"), "H", place_rate)
    HO = _pair(_established(offO, "H"), "H", place_rate)
    n_all = len(A)
    L = ["## 6. Question 3b: the acquisition test", "",
         "The sharpest question for a trade game: **when a club brings in a good player at a position where it already "
         "has one, does it get less out of him than his projection says?** The old way says no (a win is a win); the "
         "chart says yes, by a stated amount.", "",
         f"**The cases.** Every trade and free-agent signing from {rf.FIT_FIRST} to {rf.FIT_LAST} that brought a big "
         f"leaguer to a new club and has an exact date: {n_all} acquisitions of a man projecting for at least "
         f"{rf.ACQ_MIN_PROJ} wins. For each, the club's chart was drawn that morning (with the men it gave up in the same "
         "deal already gone) with and without him. Known that morning: his projection, where the chart puts him, the "
         "**incumbent** (the first-string man at his position; for a starter the club's fifth starter, for a reliever "
         f"its {ordinal(roster.BULLPEN_SLOTS)} reliever), and the chart's **cost**: his projection minus what the chart "
         "says the club gains. Then what happened: what he and the incumbent did for the club that season.", "",
         f"Most of what follows is about **winter moves by established players** (projecting at least {f(EST['H'], 1)} "
         f"win for a hitter or starter, {f(EST['RP'], 1)} for a reliever): the season is whole, so before and after can "
         "be told apart. Section 7 covers moves made in season.", ""]

    # ---- 6a by incumbent strength
    bins = [-1e9, 0.5, 1.0, 1.5, 2.5, 1e9]
    labels = ["under 0.5", "0.5 to 1.0", "1.0 to 1.5", "1.5 to 2.5", "2.5 or more"]
    H["ib"] = pd.cut(H.inc_p0, bins, labels=labels, right=False)
    rows = []
    for k, g in H.groupby("ib", observed=True):
        rows.append([k, len(g), f(g.p0.mean()), f(g.here0.mean()), f(g.here0.sum() / g.p0.sum()), f(g.pt_here0.mean()),
                     f(g.inc_p0.mean()), f(g.inc_here0.mean()), f(g.inc_here0.sum() / g.inc_p0.sum()) if g.inc_p0.sum() > 0 else "n/a",
                     f(g.inc_any0.sum() / g.inc_p0.sum()) if g.inc_p0.sum() > 0 else "n/a",
                     pct((g.inc_pt_here0 > 0.1).mean(), 0)])
    L += ["### 6a. Established hitters acquired in winter, by how good the incumbent was", "",
          f"{len(H)} acquisitions. 'Rate' is wins delivered per win projected. Playing time is in full seasons "
          "(1.0 = 650 plate appearances).", ""]
    L += table(["incumbent's projection", "cases", "newcomer: projected", "delivered for the club", "rate", "playing time",
                "incumbent: projected", "delivered for the club", "rate for the club", "rate for any club",
                "incumbent still played for the club"], rows)
    ctl_any = float(H.other_any.sum() / H.other_proj.sum())
    L += [f"For comparison, the first-string men at the **other** positions on the same charts delivered "
          f"{f(H.attrs['ctl'])} of their projection for the club ({f(ctl_any)} for any club).", "",
          "Read across. Where the incumbent was weak (the top rows) the newcomer delivers about his projection, and the "
          "incumbent, who is often let go, falls well short of his own; that costs the club little, because he "
          "projected for little. Where the incumbent was good (the bottom rows) he nearly always stays and keeps most "
          "of his production, and the newcomer comes up shorter against his projection. Either way the two men "
          "together deliver less than their two projections added up, which is what the chart claims and the old way "
          "denies. The next two sections put numbers and error bars on it.", ""]

    # ---- 6b effect sizes
    r1 = coef_spread(H, ["p0", "inc_p0"], "here0", 1)
    r2 = coef_spread(H, ["p0", "inc_p0"], "pt_here0", 1)
    Hs = H[H.slot_before0.notna() & H.slot_actual.notna()].copy()
    Hs["inter"] = Hs.p0 * Hs.slot_before0
    r3a = coef_spread(Hs, ["slot_before0", "p0", "inter"], "slot_actual", 1)
    r3b = coef_spread(Hs, ["slot_before0", "p0", "inter"], "slot_actual", 2)
    r3c = coef_spread(Hs, ["slot_before0", "p0", "inter"], "slot_actual", 0)
    Hl = H[H.land.notna()]
    r4a = coef_spread(Hl, ["v1_after", "v1_before"], "land_actual", 0)
    r4b = coef_spread(Hl, ["v1_after", "v1_before"], "land_actual", 1)

    def row(label, r, unit="wins"):
        return [label, r[4], f"{sg(r[0], 3)} ± {f(r[1], 3)}", f"{sg(r[2], 3)} to {sg(r[3], 3)}"]
    L += ["### 6b. Effect sizes: does the incumbent's strength matter beyond the newcomer's own projection?", "",
          "Each line is one least-squares fit on the established hitters acquired in winter, with the newcomer's own "
          "projection always in the equation.", ""]
    L += table(["effect of one more projected win of INCUMBENT on ...", "cases", "estimate ± one standard error", "95% interval"],
               [row("the newcomer's wins for the club", r1),
                row("the newcomer's playing time for the club (full seasons)", r2)])
    L += ["Club production **at the newcomer's position** that season (all players there), on the chart's first-string "
          "value there before he came, his projection, and the two multiplied:", ""]
    L += table(["term", "cases", "estimate ± one standard error", "95% interval"],
               [row("per win of the man already there", r3c), row("per win of the newcomer's projection (when nobody was there)", r3a),
                row("change in the newcomer's effect per win of the man already there", r3b)])
    L += [f"For the {r4a[4]} who land as first string, production at the position he lands at, on the chart's "
          "first-string value there after the move (the newcomer) and before it (the man he replaced):", ""]
    L += table(["term", "cases", "estimate ± one standard error", "95% interval"],
               [row("per win of the new first-string man", r4a), row("per win of the man he replaced", r4b)])
    keep_pos = r4b[0] / r4a[0] if r4a[0] else float("nan")
    L += [f"**Reading it.** On the newcomer himself the incumbent's strength has a small effect in the direction the "
          f"chart expects: {sg(r1[0], 3)} wins and {sg(r2[0], 3)} of a season of playing time per win of incumbent "
          f"({'the interval for wins includes zero' if r1[2] <= 0 <= r1[3] else 'the interval for wins excludes zero'}; "
          f"{'that for playing time includes zero' if r2[2] <= 0 <= r2[3] else 'that for playing time excludes zero'}). "
          "The clear effect is at the position: the stronger the man already there, the less the newcomer adds to what the "
          f"club gets there ({sg(r3b[0], 3)} per win of incumbent per win of newcomer, "
          f"{'interval excludes zero' if not (r3b[2] <= 0 <= r3b[3]) else 'interval includes zero'}). And the replaced "
          f"man still counts for something at that position: {f(r4b[0])} per win of his projection against {f(r4a[0])} for "
          f"the new man, about {pct(keep_pos, 0)} as much. The old way would have him count in full somewhere; a chart "
          "that forgot him entirely would have him count for nothing.", ""]

    # ---- 6c the chart's cost, tested
    def lam(d, ycol, extra=()):
        return coef_spread(d, ["p0", "cost"] + list(extra), ycol, 1)
    kinds = {}
    rows = []
    for kind in ("H", "SP", "RP"):
        d_in = _pair(_established(off, kind), kind, place_rate)
        d_oo = _pair(_established(offO, kind), kind, place_rate)
        x_oo, g_oo, g_in = lam(d_oo, "here0"), lam(d_oo, "G"), lam(d_in, "G")
        g_ctl = lam(d_oo, "G", ["unit_before0"])
        kinds[kind] = {"n": len(d_oo), "p": float(d_oo.p0.mean()), "cost": float(d_oo.cost.mean()),
                       "cost_p75": float(d_oo.cost.quantile(0.75)), "cost_p90": float(d_oo.cost.quantile(0.9)),
                       "x": x_oo, "g": g_oo, "g_in": g_in, "g_ctl": g_ctl}
        rows.append([UNIT_WORD[kind], len(d_oo), f(d_oo.p0.mean()), f(d_oo.cost.mean()), f(d_oo.cost.quantile(0.9)),
                     f"{pm(x_oo[0], x_oo[1])} ({sg(x_oo[2])} to {sg(x_oo[3])})",
                     f"{pm(g_oo[0], g_oo[1])} ({sg(g_oo[2])} to {sg(g_oo[3])})",
                     f"{pm(g_ctl[0], g_ctl[1])}", f"{pm(g_in[0], g_in[1])}"])
    L += ["### 6c. Is the chart's cost real?", "",
          "The chart says an acquisition costs the club something when it squeezes a man who was going to play. If the "
          "chart is right, each win of cost it predicts should show up as a win the club did not get: a coefficient of "
          "**-1**. If the old way is right, the coefficient is **0**.", "",
          "Two outcomes. *The newcomer alone*: his wins for the club. *The pair*: his wins for the club plus the "
          "incumbent's shortfall, which is the incumbent's wins for the club minus what a man in his place normally "
          "delivers (for hitters, the rate of the first-string men at the other positions of the same charts; for "
          f"pitchers, the fitted rate of the {ordinal(roster.ROTATION_SLOTS)} starter and the "
          f"{ordinal(roster.BULLPEN_SLOTS)} reliever). The pair is the right outcome, because the cost falls mostly on "
          "the incumbent. **Out of sample:** the weights that set each cost were fitted on the other half of the seasons.", ""]
    L += table(["acquired", "cases", "average projection", "average cost the chart predicts", "cost at the 90th percentile",
                "coefficient on cost: newcomer alone (95% interval)", "coefficient on cost: the pair (95% interval)",
                "the pair, also holding the unit's strength fixed", "the pair, weights fitted on all seasons"], rows)
    kh, ks, kr = kinds["H"], kinds["SP"], kinds["RP"]

    def verdict(k):
        lo, hi = k["g"][2], k["g"][3]
        if hi < 0:
            return "the interval excludes zero and includes -1" if lo <= -1 <= hi else "the interval excludes zero"
        if lo > 0:
            return "the sign is the wrong way round"
        return "the interval includes zero"
    L += [f"**Hitters:** {pm(kh['g'][0], kh['g'][1])} for the pair ({verdict(kh)}). The cost the chart predicts is, on "
          f"this evidence, about the cost clubs paid. It is also small: {f(kh['cost'])} wins on an average projection of "
          f"{f(kh['p'])}, above {f(kh['cost_p75'])} for a quarter of these moves and above {f(kh['cost_p90'])} for a tenth.", "",
          f"**Starters:** {pm(ks['g'][0], ks['g'][1])} ({verdict(ks)}). The cost the chart puts on a crowded rotation "
          f"({f(ks['cost'])} wins on average) comes from small steps between the weights of neighbouring places in the "
          "queue, and the record does not bear it out: clubs with deeper rotations got more, not less, out of a new "
          "starter and the man he bumped. **No evidence that a crowded rotation costs wins; if anything the opposite.**", "",
          f"**Relievers:** {pm(kr['g'][0], kr['g'][1])} ({verdict(kr)}). The direction agrees with the chart but the "
          f"size is far from pinned down, and the cost itself is tiny ({f(kr['cost'])} wins on average). **Weak evidence.**", ""]

    sq, sqt = rc["squeeze"], rep["squeeze_test"]
    for kind, unit in rf.UNIT_OF.items():
        assert abs(sqt[unit]["pair_coefficient"] - kinds[kind]["g"][0]) < 5e-3, "the report and the fit disagree"
    L += ["**What is done with this (the `squeeze` constants).** The rule (written after seeing these results, so "
          "judge it on its merits, not as a prediction): " + rf.SQUEEZE_RULE + ". Result: "
          + ", ".join(f"{u} **{f(sq[u])}**" for u in ("lineup", "rotation", "bullpen"))
          + ". So in `marginal()` the blend takes a hitter's value through the depth chart and a pitcher's the old "
          "way, from his own projection. The chart still ranks rotations and bullpens and still names who drops out of "
          "the rotation; it just does not claim that a crowded rotation costs wins, because the record does not show it. "
          "`marginal().chart` keeps the unblended chart figure for anyone who wants it.", ""]

    # quartiles of cost
    HO["q"] = pd.qcut(HO.cost.rank(method="first"), 4, labels=["lowest quarter", "second", "third", "highest quarter"])
    rows = [[k, len(g), f(g.p0.mean()), f(g.chart0.mean()), f(g.cost.mean()), f(g.inc_p0.mean()), f(g.here0.mean()), f(g.G.mean())]
            for k, g in HO.groupby("q", observed=True)]
    L += ["The same for hitters without a regression, in four groups by the cost the chart predicted:", ""]
    L += table(["cost predicted", "cases", "newcomer projected", "chart says the club gains", "cost", "incumbent projected",
                "newcomer delivered for the club", "the pair delivered"], rows)

    # ---- 6d what happened to the displaced man
    Hf = H[(H.string == 1) & H.disp_pid.notna()].copy()
    Hf["to"] = _where_to(Hf.disp_to)
    Hf["db"] = pd.cut(Hf.disp_proj, [-1e9, 0.5, 1.0, 2.0, 1e9], labels=["under 0.5", "0.5 to 1.0", "1.0 to 2.0", "2.0 or more"], right=False)
    rows = []
    for (to, db), g in Hf.groupby(["to", "db"], observed=True):
        if len(g) < 20 or g.disp_proj.sum() <= 0:
            continue
        rows.append([to, db, len(g), f(g.disp_proj.mean()), f(g.disp_here.mean()), f(g.disp_here.sum() / g.disp_proj.sum()),
                     f(g.disp_any.sum() / g.disp_proj.sum()), f(g.disp_pt_here.mean())])
    L += ["### 6d. What became of the man who was pushed aside", "",
          "Hitters who lost a first-string place to an established newcomer in winter, by where the chart moved them and "
          "how good they were (groups of at least 20):", ""]
    L += table(["the chart moved him to", "his projection", "cases", "projected", "delivered for the club", "rate for the club",
                "rate for any club", "playing time for the club"], rows)
    bench = Hf[(Hf.to == "the bench, as a backup") & (Hf.disp_proj >= 1.0)]
    bench_rate = float(bench.disp_here.sum() / bench.disp_proj.sum()) if len(bench) and bench.disp_proj.sum() > 0 else float("nan")
    bench_any = float(bench.disp_any.sum() / bench.disp_proj.sum()) if len(bench) and bench.disp_proj.sum() > 0 else float("nan")
    L += [f"The case the weights are meant for: a real regular (projecting for a win or more) pushed to the bench. "
          f"{len(bench)} such men delivered {f(bench_rate)} of their projection for the club and {f(bench_any)} for any "
          f"club. The chart's second-string weight is {f(rc['lineup']['w'][1])}. (It was fitted on every second-string "
          "man on every Opening Day chart, not on these men.)", ""]

    # ---- 6e does it last
    rows = []
    last = {}
    for h in (0, 1, 2):
        d = HO.copy()
        d["ph"], d["ch"] = d[f"p{h}"], d[f"p{h}"] - d[f"chart{h}"]
        X = np.column_stack([np.ones(len(d)), d.ph, d.ch])
        res = []
        for ycol in (f"here{h}", f"any{h}"):
            y = d[ycol].values.astype(float)
            b, se, _ = ols(X, y)
            _, lo, hi = rf.boot_seasons(d.S.values, lambda ii, X=X, y=y: np.linalg.lstsq(X[ii], y[ii], rcond=None)[0][2])
            res.append((float(b[2]), float(se[2]), float(lo[0]), float(hi[0])))
        last[h] = res
        rows.append([["this season", "next season", "the season after"][h], len(d), f(d.ch.mean()),
                     f"{pm(res[0][0], res[0][1])} ({sg(res[0][2])} to {sg(res[0][3])})",
                     f"{pm(res[1][0], res[1][1])} ({sg(res[1][2])} to {sg(res[1][3])})",
                     sg(-rc["fade"]["lineup"][h])])
    L += ["### 6e. Does the cost last into later seasons?", "",
          "The chart is redrawn for each later season with each man's projection for that season. The coefficient is on "
          "the cost that later chart predicts; the outcome is the newcomer's own wins in that season, for the club and "
          "for any club (the pair cannot be followed as cleanly once a winter has passed). The last column is what "
          "`marginal()` assumes: all of the cost this season, and the faded share of it later.", ""]
    L += table(["season", "cases", "average cost predicted", "newcomer's wins for the club (95% interval)",
                "newcomer's wins for any club (95% interval)", "what the blend assumes (for the pair)"], rows)
    L += ["This season the newcomer's own line carries about half of the cost; the pair carries all of it (6c). A "
          "squeezed newcomer is still short of his projection for the club a season and two seasons later, by about "
          "what the faded cost says, though every one of these intervals is wide and the later two include zero. Much "
          "of the later shortfall is men acquired into a squeeze being moved on again: for any club, the effect is "
          "gone by the second season after.", ""]

    # ---- 6f departures
    d = Dp[Dp.p0 >= EST["H"]].copy()
    d["frm"] = _where_to(d.next_from).str.replace("the bench, as a backup", "the bench (he was the backup)") \
        .str.replace("the bench, third string", "the bench (third string)")
    rows = []
    for k, g in sorted(d.groupby("frm"), key=lambda kv: -len(kv[1])):
        rows.append([k, len(g), f(g.p0.mean()), f(g.next_p0.mean()), f(g.next_here.mean()),
                     f(g.next_here.sum() / g.next_p0.sum()) if g.next_p0.sum() > 0 else "n/a", f(g.next_pt.mean()),
                     f(g.v1_after.mean()), f(g.slot_actual.mean())])
    L += ["### 6f. The other side: when a regular is traded away, does the next man up deliver?", "",
          f"{len(d)} first-string hitters projecting for at least {f(EST['H'], 1)} win who were traded away in winter. The "
          "chart names the man who takes the place (the 'after' chart includes whoever arrived in the same trade).", ""]
    L += table(["the next man came from", "cases", "departing man projected", "next man projected", "next man delivered for the club",
                "rate", "next man's playing time", "chart's value at the position after", "club got at the position"], rows)
    dd = d[d.slot_actual.notna() & d.v1_after.notna() & d.v1_before.notna()]
    da = coef_spread(dd, ["v1_after", "v1_before"], "slot_actual", 0)
    db_ = coef_spread(dd, ["v1_after", "v1_before"], "slot_actual", 1)
    up = d[d.frm.str.startswith("the bench (he was the backup)")]
    up_rate = float(up.next_here.sum() / up.next_p0.sum()) if len(up) and up.next_p0.sum() > 0 else float("nan")
    L += [f"Production at the vacated position, on the chart's first-string value there after the trade and before it: "
          f"{pm(da[0], da[1])} per win of the next man ({sg(da[2])} to {sg(da[3])}) and {pm(db_[0], db_[1])} per win of the "
          f"man who left ({sg(db_[2])} to {sg(db_[3])}). Once a man is gone, his projection tells you nothing more about "
          "the position; the next man's does. A promoted backup delivers "
          f"{f(up_rate)} of his projection for the club ({len(up)} cases), a little under a regular's rate: the chart "
          "counts him in full, which flatters the club slightly.", ""]
    summary = {"H": kh, "SP": ks, "RP": kr, "bench_rate": bench_rate, "bench_n": int(len(bench)),
               "inc_on_newcomer": r1, "inc_on_pt": r2, "interaction": r3b, "replaced": r4b, "new_first": r4a,
               "later": last, "next_up_rate": up_rate, "n_all": n_all, "n_H": len(HO)}
    return L, summary


# =============================================================================== 7. in season
def s_in_season(fitted: dict, F: dict, U5: pd.DataFrame, cmp_: pd.DataFrame, acq: dict, mem: dict) -> tuple:
    say("in-season checks (July charts) ...")
    rc, rep = fitted["roster"], fitted["_roster_report"]
    place_rate = rf.place_rates(rep["delivery_by_place"])
    L = ["## 7. Question 4: what about a chart drawn in the middle of a season?", "",
         "The source tables are season totals for each club a man played for. They are not daily. So for a date inside "
         "a season the chart knows who is on the club that morning (trades, signings, releases and debuts are dated), "
         "and nothing about how anybody has played since Opening Day, unless he is the man being traded that day (his "
         "line with the club he is leaving ended that day, so it is dated). Three things can still be checked.", ""]
    L += ["### 7a. Membership in mid-season", "",
          f"From section 1: on 1 July, recall is {pct(mem['recall']['mid-season'])} and ghosts hold "
          f"{pct(mem['ghost_value']['mid-season'])} of projected wins, against {pct(mem['ghost_value']['spring'])} in "
          "spring. A mid-season chart has fewer ghosts, because the men cut in spring are gone from it.", ""]

    # July charts
    off = rc["off_position"]
    FJ = cached("frames_july", lambda: rf.frames(when="july", off=off))
    UJ = rf.unit_frame(FJ, rc, horizons=(0, 1, 2))
    sj = rf.fade_slopes(UJ, (0, 1, 2))
    so = rf.fade_slopes(U5[U5.h <= 2], (0, 1, 2))
    cj = cached("compare_july", lambda: rf.compare(FJ, {"off_position": off}))

    def r2(c, h, t):
        return float(c[(c.h == h) & (c.target == t)].r2_chart.iloc[0])
    rows = []
    for u in ("lineup", "rotation", "bullpen"):
        rows.append([u, f(so[u][1], 3), f(sj[u][1], 3), f(so[u][2], 3), f(sj[u][2], 3)])
    L += ["### 7b. Is a chart drawn on 1 July any better about next season?", "",
          "It knows three more months of moves and debuts than the Opening Day chart, and no results. Wins that showed "
          "up per win of chart value (the measure of section 4):", ""]
    L += table(["unit", "next season: Opening Day chart", "1 July chart", "two seasons on: Opening Day chart", "1 July chart"], rows)
    L += table(["spread between clubs explained, out of sample", "Opening Day chart", "1 July chart"],
               [["any single position, next season", pct(r2(cmp_, 1, "any position")), pct(r2(cj, 1, "any position"))],
                ["whole club, next season", pct(r2(cmp_, 1, "club")), pct(r2(cj, 1, "club"))],
                ["any single position, two seasons on", pct(r2(cmp_, 2, "any position")), pct(r2(cj, 2, "any position"))]])
    L += ["The July chart is about as good as the Opening Day chart and hardly better. So the same fade is used whatever "
          "the date. An idea that was tried and dropped: letting the fade for 'next season' slide toward 1.0 as the "
          "season runs out (on the argument that next season is nearer). These numbers do not support it.", ""]

    # in-season acquisitions
    A = acq["oos"]
    mid = A[A.in_season & (A.frac_left >= 0.15) & (A.frac_left <= 0.9) & A.inc_pid.notna()]
    rows = []
    res = {}
    for kind in ("H", "SP", "RP"):
        d = _pair(_established(mid, kind), kind, place_rate)
        x = coef_spread(d, ["p0", "cost"], "here0", 1)
        pt = coef_spread(d, ["p0", "inc_p0"], "pt_here0", 1)
        res[kind] = x
        rows.append([UNIT_WORD[kind], len(d), f(d.frac_left.mean()), f(d.p0.mean()), f(d.here0.mean()), f(d.cost.mean()),
                     f"{pm(x[0], x[1])} ({sg(x[2])} to {sg(x[3])})", f"{pm(pt[0], pt[1], 3)}"])
    L += ["### 7c. Players acquired during a season", "",
          "A man's wins for his new club after an in-season move are in the data (that stint is all after the move), "
          "so the newcomer's half of the acquisition test can be run. Moves with between 15% and 90% of the season "
          "left; 'established' is scaled to the share of the season left; projections are for the rest of the season.", ""]
    L += table(["acquired", "cases", "average share of season left", "projected, rest of season", "delivered for the new club",
                "average cost the chart predicts", "coefficient on cost: newcomer alone (95% interval)",
                "playing time per win of incumbent"], rows)
    L += [f"**Nothing can be seen here.** For hitters the coefficient is {pm(res['H'][0], res['H'][1])}: no sign that a "
          "newcomer squeezed in mid-season produces less himself, but the interval is so wide that it rules nothing in "
          "or out (it contains both 0 and -1, and the winter figure for the newcomer alone). The incumbent's half, where "
          "about half of the winter cost was found, cannot be measured in season at all (below). One reason to expect "
          "less of a squeeze in season: a club that trades for a man in July means to play him.", ""]

    L += ["### 7d. What cannot be measured for a date inside a season", "",
          "- **What the club got at a position after the date.** Games and WAR by position are season totals. The "
          "position-level tests of sections 3, 5 and 6 cannot be run from a mid-season date.",
          "- **What the incumbent did after the date.** His season with the club is one row, covering before and after. "
          "So the 'pair' test of section 6c, the one that found the cost in winter, has no in-season version.",
          "- **How anybody on the club has played so far this season.** A man hitting .340 on 1 July and a man hitting "
          ".190 look the same to the chart: both carry their projection from completed seasons. Only the man being "
          "moved is read up to the day.",
          "- **Who is hurt.** Nothing in the sources dates an injury. A star lost for the year in May is on the July "
          "chart at full strength. This applies in winter too.",
          "- **Call-ups and send-downs.** A man who has debuted is in the organisation for good as far as the chart "
          "knows; whether he is in the majors that week is not recorded.", "",
          "So an in-season chart is the winter method applied to the roster of the day. The evidence that it means "
          "what it says is the winter evidence plus 7a to 7c; the in-season squeeze itself is **assumed, not shown**.", ""]
    return L, {"H": res["H"], "july_pos_1": r2(cj, 1, "any position"), "open_pos_1": r2(cmp_, 1, "any position")}


# =============================================================================== 8. examples
SLOT_WORD = {"C": "catcher", "1B": "first base", "2B": "second base", "3B": "third base", "SS": "shortstop",
             "LF": "left field", "CF": "centre field", "RF": "right field", "DH": "designated hitter",
             "SP1": "no. 1 starter", "SP2": "no. 2 starter", "SP3": "no. 3 starter", "SP4": "no. 4 starter",
             "SP5": "no. 5 starter", "RP": "bullpen", "lineup": "the lineup as a whole", "bench": "the bench",
             "rotation": "the rotation as a whole", "bullpen": "the bullpen", "club": "the club overall"}


def _find_pids(name: str) -> list:
    p = sources.people()
    hits = p[p.name.str.lower() == name.lower()]
    if hits.empty:
        def squash(x):
            return x.lower().replace(".", "").replace(" ", "").replace("'", "")
        hits = p[p.name.map(squash) == squash(name)]
    return list(hits.pid)


def _find_trade(names: list, year: int):
    import itertools
    cands = [_find_pids(n) for n in names]
    if any(not c for c in cands):
        return None
    for combo in itertools.product(*cands):
        found = moves.trade_by_players(list(combo), year)
        if found:
            return found[0]
    return None


def _find_signing(name: str, year: int):
    """(date, club) of the free-agent signing of this player in the winter after season `year`."""
    t = sources.transactions()
    best = None
    for pid in _find_pids(name):
        d = t[(t.pid == pid) & (t.type == "F") & (t.to_team != "") & (t.month > 0) & (t.day > 0)]
        for r in d.itertuples(index=False):
            date = T(year=int(r.year), month=int(r.month), day=int(r.day))
            if T(year=year, month=10, day=1) <= date <= T(year=year + 1, month=4, day=1):
                if best is None or date < best[0]:
                    best = (date, r.to_team, pid)
    return best


def _flag_words(keys: list) -> str:
    return ", ".join(SLOT_WORD[k] for k in keys) if keys else "none"


def _when_words(c) -> str:
    if c.in_season:
        return f"in season, {pct(c.frac_left, 0)} of the {c.season} schedule left (projections are for the rest of it)"
    return f"before the {c.season} season"


def chart_block(team: str, date: pd.Timestamp, title: str) -> list:
    c = roster.chart(team, date)
    L = [f"**{title}**", "",
         f"{club(c.team, c.season)}, morning of {day(date)}: {c.league}, {_when_words(c)}. "
         f"{len(c.entries)} big leaguers in the organisation.", ""]
    rows = []
    for s in c.slot_names():
        st = c.slots[s]
        rank = f"{ordinal(st.rank)} of {st.of}" if st.rank else "n/a"
        flag = {"strength": "**strength**", "weakness": "**weakness**"}.get(st.flag, "")
        if s == "RP":
            men = c.men("RP")
            top = ", ".join(f"{e.name} {f(v, 1)}" for e, v in men[:3])
            rows.append(["bullpen", f"{top} ... ({len(men)} relievers)" if men else "nobody", f(st.value, 1), "", rank, flag])
            continue
        men = c.men(s)
        if not men:
            rows.append([s, "nobody", f(0.0, 1), "", rank, flag])
            continue
        e, v = men[0]
        note = "" if (e.kind != "H" or s in e.elig) else (" (at the discount: not a DH before)" if s == "DH"
                                                            else " (at the discount: not his position)")
        back = ""
        if s in c.card.strings and len(men) > 1:
            back = f"{men[1][0].name} {f(men[1][1], 1)}"
        rows.append([s, f"{e.name}, {e.age}{note}", f(st.value, 1), back, rank, flag])
    L += table(["slot", "first string", "projected wins", "backup", "league rank", ""], rows)
    u = c.units
    L += ["Units: " + "; ".join(f"{k} {f(u[k].value, 1)} ({ordinal(u[k].rank)} of {u[k].of})" for k in roster.UNITS if u[k].rank) + ".",
          "", f"Strengths: {_flag_words(c.strengths)}. Weaknesses: {_flag_words(c.weaknesses)}.", ""]
    return L


def _man_words(d: dict) -> str:
    return f"{d['name']} ({d['pos']}, {d['age']})"


def _added_words(d: dict) -> str:
    out = f"{_man_words(d)}, projected {f(d['proj'][0], 1)} / {f(d['proj'][1], 1)} / {f(d['proj'][2], 1)}: lands at **{d['slot']}**"
    if d["displaces"]:
        x = d["displaces"]
        if d["displaced_to"] == "leaves in the same move":
            out += f", in place of {x['name']} ({f(x['proj'], 1)}), who leaves in the same move"
        elif d["pos"] in ("SP", "RP"):
            out += f", which pushes {x['name']} ({f(x['proj'], 1)}) down to {d['displaced_to']}"
        else:
            to = "the end of the bench" if d["displaced_to"] == "bench" else d["displaced_to"]
            out += f", ahead of {x['name']} ({f(x['proj'], 1)}), who goes to {to}"
    elif d["string"] is not None:
        out += ", an empty place"
    return out + "."


def _removed_words(d: dict) -> str:
    held = "was at **the end of the bench**" if d["slot"] == "bench" else f"held **{d['slot']}**"
    out = f"{_man_words(d)}, projected {f(d['proj'][0], 1)} / {f(d['proj'][1], 1)} / {f(d['proj'][2], 1)}: {held}"
    if d["next_up"]:
        x = d["next_up"]
        if d["next_up_from"] == "arrives in the same move":
            out += f"; his place goes to {x['name']} ({f(x['proj'], 1)}), who arrives in the same move"
        else:
            frm = "the end of the bench" if d["next_up_from"] == "bench" else d["next_up_from"]
            out += f"; next man up {x['name']} ({f(x['proj'], 1)}), from {frm}"
    return out + "."


def _rank_moves(m) -> str:
    out = []
    names = list(m.before.slots) + [u for u in roster.UNITS if u != "bullpen"]
    for k in names:
        b = {**m.before.slots, **m.before.units}[k]
        a = {**m.after.slots, **m.after.units}[k]
        if b.rank is None or a.rank is None or (b.rank == a.rank and b.flag == a.flag):
            continue
        if abs(b.rank - a.rank) < 2 and b.flag == a.flag:
            continue
        tag = f" ({a.flag})" if a.flag and a.flag != b.flag else (" (no longer a " + b.flag + ")" if b.flag and not a.flag else "")
        out.append(f"{SLOT_WORD[k]} {ordinal(b.rank)} to {ordinal(a.rank)} of {a.of}{tag}")
    return "; ".join(out) if out else "no rank moves by two places or more"


def side_block(side: str, date: pd.Timestamp, add: list, rem: list, extra: str = "") -> tuple:
    m = roster.marginal(side, date, add=add, remove=rem)
    c = roster.chart(side, date)
    L = [f"*{club(m.team, m.seasons[0])}* (that morning: strengths {_flag_words(c.solid_strengths)}; "
         f"weaknesses {_flag_words(c.solid_weaknesses)})", ""]
    for d in m.added:
        L.append(f"- Gets {_added_words(d)}")
    for d in m.removed:
        L.append(f"- Gives {_removed_words(d)}")
    if extra:
        L.append(f"- {extra}")
    L.append(f"- League ranks, before to after: {_rank_moves(m)}.")
    L.append("")
    rows = []
    for h in range(roster.HORIZONS):
        rows.append([m.seasons[h] if not (h == 0 and m.before.in_season) else f"{m.seasons[h]} (rest of)",
                     sg(m.old[h]), sg(m.chart[h]), sg(m.blend[h]), sg(m.blend[h] - m.old[h])])
    rows.append(["three seasons", sg(m.total_old), sg(m.total_chart), sg(m.total_blend), sg(m.total_blend - m.total_old)])
    L += table(["season", "old way (own projections)", "through the depth chart", "blend (the number to use)", "roster fit (blend minus old)"], rows)
    return L, m


def _pieces(assets: list) -> list:
    return [roster.Piece(pid=a.pid, from_team=a.from_team, to_team=a.to_team) for a in assets if a.kind == "mlb" and a.pid]


def _others(assets: list) -> str:
    minors = [a.name for a in assets if a.kind == "minor"]
    named = sum(1 for a in assets if a.kind == "ptbnl")
    bits = []
    if minors:
        bits.append(f"{len(minors)} minor leaguer{'s' if len(minors) > 1 else ''} ({', '.join(minors)})")
    if named:
        bits.append(f"{named} player{'s' if named > 1 else ''} to be named")
    return ", ".join(bits)


def trade_block(tr, title: str) -> list:
    L = [f"**{title}**", ""]
    for side in tr.teams:
        gets, gives = tr.gets(side), tr.gives(side)
        extra = []
        if _others(gets):
            extra.append(f"also gets {_others(gets)}")
        if _others(gives):
            extra.append(f"also gives {_others(gives)}")
        note = ("Not valued by this layer (no big-league record on the day): " + "; ".join(extra)) if extra else ""
        block, _ = side_block(side, tr.date, _pieces(gets), _pieces(gives), note)
        L += block
    return L


def _random_charts(rng: random.Random, n: int) -> list:
    out = []
    while len(out) < n:
        S = rng.randint(rf.FIT_FIRST, rf.FIT_LAST)
        lg = rng.choice(["AL", "NL"])
        fr = rng.choice(sorted(roster.league_clubs(lg, S)))
        when, mk = rng.choice(WHENS)
        if when == "mid-season" and S in NO_MID:
            continue
        out.append((roster.code_in(fr, S), mk(S)))
    return out


def _random_trades(rng: random.Random, n: int, skip: set) -> list:
    """Two-club trades with exact dates, in random order; the first n in which each club gets at least
    one big leaguer projected for a win or more next season (so there is something to place)."""
    consts = roster._resolve(None)[0]
    pool = [tr for tr in moves.trades() if len(tr.teams) == 2 and not (tr.flags & {"bad_date", "multi_team", "void"})
            and rf.FIT_FIRST <= seasons.locate(tr.date).season <= rf.FIT_LAST and tr.tid not in skip
            and not (seasons.locate(tr.date).in_season and tr.date.year in NO_MID + (2020,))]
    rng.shuffle(pool)
    out = []
    for tr in pool:
        ok = True
        for side in tr.teams:
            best = 0.0
            for p in _pieces(tr.gets(side)):
                got = roster._piece_entry(p, tr.date, consts, "added", None, side)
                if got is not None:
                    best = max(best, got[0].proj[1])
            ok = ok and best >= 1.0
        if ok:
            out.append(tr)
            if len(out) == n:
                break
    return out


def s_examples() -> list:
    say("examples ...")
    rng = random.Random(SEED)
    L = ["## 9. Fifteen charts", "",
         "Ten are clubs on the morning of a famous move (the list of moves is an editorial pick of names and a year; "
         f"the club, the date and everything in the chart are looked up). Five are random picks (seed {SEED}): a season, "
         "a club and a time of year. 'Projected wins' is the pipeline's projection for that season from completed "
         "seasons only, in wins above replacement; a position's value is its first-string man. League rank is among the "
         f"clubs of the same league on the same morning; the top and bottom quarter are flagged.", ""]
    n = 0
    for kind, year, names, shown in FAMOUS_CHARTS:
        if kind == "trade":
            tr = _find_trade(names, year)
            if tr is None:
                L += [f"*{' / '.join(names)} ({year}): no such trade found in the transaction file.*", ""]
                continue
            pid = next((a.pid for a in tr.assets if a.pid in _find_pids(shown)), None)
            asset = next(a for a in tr.assets if a.pid == pid)
            n += 1
            L += chart_block(asset.to_team, tr.date, f"Chart {n}. The club that traded for {shown}")
            block, _ = side_block(asset.to_team, tr.date, _pieces(tr.gets(asset.to_team)), _pieces(tr.gives(asset.to_team)))
            L += ["What the whole trade does to this club:", ""] + block
        else:
            sig = _find_signing(shown, year)
            if sig is None:
                L += [f"*{shown} ({year}): no dated free-agent signing found in the transaction file.*", ""]
                continue
            date, team, pid = sig
            n += 1
            L += chart_block(team, date, f"Chart {n}. The club that signed {shown}")
            block, _ = side_block(team, date, [roster.Piece(pid=pid, to_team=team)], [])
            L += ["What signing him does to this club (three seasons shown; the length of the contract is not this "
                  "layer's business):", ""] + block
    for team, date in _random_charts(rng, N_RANDOM_CHARTS):
        n += 1
        L += chart_block(team, date, f"Chart {n}. Random pick")
    L += ["## 10. Ten trades, the old way and the new way", "",
          f"Seven famous trades and three random ones (seed {SEED}; two-club trades in which each club gets at least one "
          "big leaguer projected for a win or more the next season). For each club: where each man it gets would play "
          "and whom he pushes aside, who steps in for each man it gives up, and the change in the club's projected wins "
          "for three seasons, three ways. **Old way**: the players' own projections added up, the same for any club. "
          "**Through the depth chart**: the club rebuilt with and without the move. **Blend**: the fitted mix (hitters "
          "through the chart, fading over the later seasons; pitchers the old way; section 6). These are projected wins "
          "only. Salary, years of control, the standings and minor leaguers belong to the grade, not to this layer, so "
          "none of these numbers is a verdict on a trade.", ""]
    k = 0
    seen = set()
    for year, names in FAMOUS_TRADES:
        tr = _find_trade(names, year)
        if tr is None:
            L += [f"*{' / '.join(names)} ({year}): no such trade found in the transaction file.*", ""]
            continue
        k += 1
        seen.add(tr.tid)
        L += trade_block(tr, f"Trade {k}. {day(tr.date)}: the {' / '.join(names)} trade")
    for tr in _random_trades(rng, N_RANDOM_TRADES, seen):
        k += 1
        L += trade_block(tr, f"Trade {k}. {day(tr.date)}: random pick ({club(tr.teams[0], tr.date.year)} and {club(tr.teams[1], tr.date.year)})")
    return L


# =============================================================================== the top and the tail
def s_top(fitted: dict, mem: dict, view1: dict, cmp_s: dict, acq_s: dict, mid_s: dict, saved: str) -> list:
    rc = fitted["roster"]
    kh, ks, kr = acq_s["H"], acq_s["SP"], acq_s["RP"]
    L = ["# The club depth chart: what it is and the evidence behind it", "",
         "Working code: `pipeline/roster.py` (the chart; decision side, never sees a result), `pipeline/roster_fit.py` "
         "(fits its constants; fitting side), `research/roster.py` (this study). Run `python research/roster.py` from "
         "the project root to rebuild every number here from the raw data; it rewrites this file. Nothing below is "
         "typed in by hand except the wording and the list of which famous moves to show.", "",
         f"Constants: {saved}", "",
         "## The short version", "",
         "**What was built.** For any club on any date from 1969: who was in the organisation that morning, who has "
         "first claim on each position, how each position and unit ranks in the league that day, and what adding or "
         "removing players is worth to that club in particular, next to the old club-blind figure. Sections 9 and 10 "
         "show fifteen charts and ten trades.", "",
         "**The chart never sees its own future.** It reads completed seasons, and moves and debuts dated before the "
         "day. `tests/test_roster.py` proves it the hard way: it destroys everything dated on or after a sample of "
         "winter, spring and mid-season dates, rebuilds every club's chart and the value of that day's real trades, "
         "and requires identical answers (and it checks that a planted leak is caught).", "",
         "**What the evidence says, plainly.**", "",
         f"1. *Who is on the club* is solid. Of the men who went on to play real time for a club, the chart names "
         f"{pct(mem['recall']['winter'])} in winter, {pct(mem['recall']['spring'])} in spring and "
         f"{pct(mem['recall']['mid-season'])} in mid-season, the same in every decade (worst cell {pct(mem['worst_cell'])}). "
         f"Its weak side is ghosts: {pct(mem['ghost_n']['winter'], 0)} of the names on a winter chart "
         f"({pct(mem['ghost_n']['mid-season'], 0)} in mid-season) did not play for the club that season or the next, but "
         f"they hold only {pct(mem['ghost_value']['winter'], 0)} (winter) to "
         f"{pct(mem['ghost_value']['mid-season'], 0)} (mid-season) of its projected wins.",
         f"2. *Where a club is strong or weak* is the chart's real gain. Out of sample it explains "
         f"{pct(cmp_s['pos_chart'], 0)} of the spread between clubs at a position against {pct(cmp_s['pos_old'], 0)} for "
         f"adding up projections. For a club's total it adds almost nothing ({pct(cmp_s['club_chart'], 0)} against "
         f"{pct(cmp_s['club_old'], 0)}), and for bullpens nothing predicts much ({pct(cmp_s['pen_chart'], 0)}).",
         f"3. *Roster fit is real for hitters, and small.* When a club brings in an established hitter where it already "
         f"has one, the cost the chart predicts shows up: {pm(kh['g'][0], kh['g'][1])} wins per win of predicted cost "
         f"(95% interval {sg(kh['g'][2])} to {sg(kh['g'][3])}; -1 would be exact, 0 would mean no such thing as fit), on "
         f"{kh['n']} winter acquisitions, out of sample. But the cost averages {f(kh['cost'])} wins on a "
         f"{f(kh['p'])}-win player. About half of it shows in the newcomer's own line and the rest in the line of the "
         f"man he pushes aside; a real regular pushed to the bench still gives his club about "
         f"{pct(acq_s['bench_rate'], 0)} of his projection ({acq_s['bench_n']} cases).",
         f"4. *For starting pitchers the evidence is against a cost of crowding* ({pm(ks['g'][0], ks['g'][1])}, the "
         f"wrong sign), *and for relievers it is too weak to use* ({pm(kr['g'][0], kr['g'][1])}, interval "
         f"{sg(kr['g'][2])} to {sg(kr['g'][3])}). So the blended figure counts pitchers the old way.",
         "5. *In mid-season the roster is known but the squeeze cannot be tested*, because the data are season totals: "
         "what the incumbent did after a July date cannot be separated from what he did before it. The winter result is "
         "carried over as an assumption, and said to be one.", "",
         "**The fitted constants** (`pipeline/constants.json`, key `roster`):", ""]
    L += table(["constant", "value", "what it is"],
               [["lineup weights", f"{', '.join(f(x) for x in rc['lineup']['w'])}; rest {f(rc['lineup']['rest'])}",
                 "share of his projection counted for a first-, second-, third-string hitter and anyone further down"],
                ["rotation weights", f"{', '.join(f(x) for x in rc['rotation']['a'])}; rest {f(rc['rotation']['rest'])}",
                 "the same for starters, by place in the queue"],
                ["bullpen weights", f"{', '.join(f(x) for x in rc['bullpen']['b'])}; rest {f(rc['bullpen']['rest'])}",
                 "the same for relievers"],
                ["off position", f(rc["off_position"]), "share of his projection a hitter keeps at a position he has not played, or at DH"],
                ["fade", "; ".join(f"{u} {', '.join(f(x) for x in rc['fade'][u])}" for u in ("lineup", "rotation", "bullpen")),
                 "how much of a chart's edge is still there this season, next, and the one after"],
                ["squeeze", "; ".join(f"{u} {f(rc['squeeze'][u])}" for u in ("lineup", "rotation", "bullpen")),
                 "whether the cost of crowding a unit counts in the blend (1 where the record shows it, 0 where it does not)"]])
    return L


def s_limits(fitted: dict, mem: dict, acq_s: dict) -> list:
    rc = fitted["roster"]
    return ["## 8. Limits and judgement calls", "",
            "**Judgement calls (stated rules, not fitted).**", "",
            f"- *Staleness*: a man is dropped after {roster.MAX_GAP + 1} full seasons without a big-league game or a move "
            "(table 1c shows the trade-off on either side).",
            f"- *Eligibility*: {roster.ELIG_MIN_GAMES} games and {pct(roster.ELIG_MIN_SHARE, 0)} of games in the field over "
            f"{roster.ELIG_SEASONS} completed seasons; the defensive spectrum as listed in section 2. Corner outfielders "
            "are not moved to centre and second basemen not to short, though table 2b shows clubs sometimes do it; "
            "table 2c shows the chart is no better for allowing it.",
            f"- *Strength and weakness*: the top and bottom quarter of the league that morning ({pct(roster.FLAG_SHARE, 0)}).",
            "- *Soft flags*: bullpen, bench and designated hitter flags are marked as weak evidence "
            "(`roster.SOFT_FLAGS`; `DepthChart.solid_strengths` and `.solid_weaknesses` leave them out). Section 5 is why.",
            "- *The 2020 National League has no DH slot* (section 2d).",
            "- *The squeeze rule* (section 6c) was written after seeing the results. It is a plain rule, but it was not "
            "a prediction.",
            "- *A man who debuted earlier this season* has no completed season, so whether he is a starter, a reliever "
            "or a shortstop is read from the appearance row of the club he debuted with. That row is a season total. "
            "It is used for his role only, never for his projection. This is the one place a roster member's "
            "season-in-progress is touched, and the time-machine test allows exactly that and nothing else.", "",
            "**Limits (things the data cannot give).**", "",
            "- *No injuries, no retirements before the fact, no minor-league options.* A man lost for the year, or about "
            f"to retire, is on the chart at full strength. Ghosts hold {pct(mem['ghost_value']['spring'], 0)} of a spring "
            "chart's projected wins.",
            "- *Nothing about the season in progress* for anybody but the man being moved (section 7d).",
            "- *Men who have not debuted are not on the chart.* A prospect about to take a job is invisible until his "
            "first game. `marginal()` accepts such a man with a projection supplied from the prospect rating, so a "
            "trade can still place him; the club's own prospects are missing from every chart.",
            "- *Role comes from the last two seasons taken together* (`players.py`), so a reliever who became a starter "
            "last season can still be read as a reliever, and the other way round.",
            "- *The deal is an optimiser, not a manager.* It can move three men to fit one newcomer. Real clubs are "
            "stickier. The first-string man took about half of his club's playing time at the position (table 2a).",
            f"- *A promoted backup is counted in full* as the new first string; in the record he delivered "
            f"{f(acq_s['next_up_rate'])} of his projection.",
            "- *The acquisition test is observational.* Clubs choose whom to acquire. A club that knows its incumbent is "
            "hurt will look strong on the chart and trade for a replacement anyway; that pushes the measured cost "
            "toward the chart's side. The control group (the other first-string men on the same charts) guards against "
            "club-wide effects only.",
            "- *Projected wins only.* Salary, years of control, the standings and the discount for later seasons are "
            "the grade's business. This layer hands it three seasons of numbers, three ways.", ""]


def s_api() -> list:
    import inspect
    sig = {n: str(inspect.signature(getattr(roster, n))).replace("'", "")
           for n in ("members", "where", "chart", "league", "marginal", "share_at", "fade_at")}
    piece = ", ".join(f"{k}={v.default!r}" for k, v in inspect.signature(roster.Piece).parameters.items())
    return ["## 11. Using the layer (for the stage that wires it into the grade and the cards)", "",
            "```",
            f"roster.members{sig['members']}",
            "    the organisation's big leaguers that morning: Member(pid, name, how, since, last_played)",
            f"roster.where{sig['where']}",
            f"roster.chart{sig['chart']}",
            "    .slots[slot] / .units[unit] -> Standing(value, rank, of, flag)    flag: 'strength', 'weakness' or ''",
            "    .strengths, .weaknesses, .solid_strengths, .solid_weaknesses      lists of slot and unit names",
            "    .men(slot, h=0) -> [(Entry, credited projection)]  first string first;  .card / .cards[h]",
            f"roster.league{sig['league']}",
            "    every club of the league that morning: {club code: DepthChart}",
            f"roster.marginal{sig['marginal']}",
            "    add / remove: Lahman ids, moves.Asset objects, roster.Piece objects or dicts of Piece fields",
            "    .old[h]    the players' own projections added up (h = 0, 1, 2: this season, next, the one after)",
            "    .chart[h]  the change through the depth chart        .blend[h]  the fitted mix: the number to use",
            "    .fit[h]    blend - old: what this club's roster adds or takes away",
            "    .by_unit[h], .old_by_unit[h], .share[h], .fade[h]     the same split by lineup / rotation / bullpen",
            "    .added[i]   {name, pos, age, proj, slot, regular, displaces, displaced_to}",
            "    .removed[i] {name, pos, age, proj, slot, regular, next_up, next_up_from}",
            "    .skipped    players it could not place (no big-league record and no projection given)",
            "    .before, .after   the club without and with the move, each ranked against the rest of the league",
            f"roster.Piece({piece})",
            "```", "",
            "A minor leaguer or any man with a value from elsewhere: `Piece(pid=None, name=..., proj=[w0, w1, w2], kind='H', "
            "pos='SS')`. A what-if about a man who did not really move that day: `Piece(pid=..., moving=False)`. "
            "Years of control: `Piece(..., control=n)` zeroes his seasons from the n-th on.", ""]


def build(save: bool = False) -> str:
    say("fitting the constants (the fit runs the out-of-sample acquisition table too) ...")

    def make_fit():
        keep: dict = {}
        out = rf.fit(verbose=False, keep=keep)
        return out, keep
    fitted, keep = cached("fit", make_fit)
    rc = fitted["roster"]
    on_file = pfit.load().get("roster")
    if save:
        rf.save(fitted)
        roster.cache_clear()
        saved = "saved by this run to `pipeline/constants.json` (keys `roster` and `_roster_report`; no other key touched)."
    elif on_file == rc:
        saved = ("the constants in `pipeline/constants.json` (key `roster`) are exactly the ones fitted and printed in "
                 "this report (checked by this run).")
    else:
        saved = ("**WARNING: the constants in `pipeline/constants.json` differ from the ones fitted in this run.** Run "
                 "`python -m pipeline.roster_fit` (or this script with `--save`) and rebuild.")
    F, P, cmp_ = keep["F"], keep["P"], keep["compare"]
    U5 = keep["U"]
    L3, view1 = s_weights(fitted, F, P)
    L4 = s_fade(fitted, U5)
    L5, cmp_s = s_compare(cmp_)
    say("acquisitions with all-season weights, and departures ...")
    acq = cached("acq", lambda: acquisition_tables(fitted, keep))
    L6, acq_s = s_acquire(fitted, acq)
    L1, mem = s_members()
    L7, mid_s = s_in_season(fitted, F, U5, cmp_, acq, mem)
    L2 = s_positions(F, P)
    L8 = s_limits(fitted, mem, acq_s)
    L9 = s_examples()
    L0 = s_top(fitted, mem, view1, cmp_s, acq_s, mid_s, saved)
    return "\n".join(L0 + L1 + L2 + L3 + L4 + L5 + L6 + L7 + L8 + L9 + s_api()) + "\n"


if __name__ == "__main__":
    text = build(save="--save" in sys.argv[1:])
    OUT.write_text(text, encoding="utf-8")
    say(f"wrote {OUT} ({len(text.splitlines())} lines)")
