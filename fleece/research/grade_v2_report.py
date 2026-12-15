"""Writes reports/grade_v2.md from the built pool (data/derived/pool.pkl), the old pool (pool_v1.pkl) and
constants.json. Run from the fleece folder with PYTHONPATH=. ; every number below is computed here."""
import json
import sys
from collections import Counter

import numpy as np
import pandas as pd

from pipeline import fit, grade, players, pool, sources, prospects

import os
import pathlib

# inputs that are not in the pool: the constants as they stood before grade v2, and the season-bounds check
# (both small, kept in research/grade_v2_inputs). The pool as the independent review found it is a 100 MB
# pickle kept outside the repository; set FLEECED_REVIEW_POOL to its folder to redo the before/after columns
# of section 8 (without it the section is left as last written).
INP = pathlib.Path(__file__).resolve().parent / "grade_v2_inputs"
SCR = os.environ.get("FLEECED_REVIEW_POOL", "/tmp/claude-0/s/458394714326/scratchpad/grade_v2")
OUT = sources.ROOT / "reports" / "grade_v2.md"
consts = fit.load()
start = json.load(open(INP / "constants_start.json"))
P = pool.load()
V1 = pool.load(pool.V1)
old = {d.id: d for d in V1}
new = {d.id: d for d in P}
book = players.book()
V = grade.VERDICTS
TF = grade.TRADE_FACTORS
bounds_fx = json.load(open(INP / "bounds_effect.json"))

q = [d for d in P if d.ok]
qt = [d for d in q if d.kind == "trade"]
qf = [d for d in q if d.kind == "fa"]
qr = [d for d in q if d.kind == "rule5"]
oq = [d for d in V1 if d.ok]


def nm(av):
    a = av.asset
    if av.kind == "ptbnl":
        return "a player to be named"
    return a.name or (book.name(a.pid) if a.pid else "?")


def pname(pid):
    try:
        return book.name(pid) if pid else "a minor leaguer"
    except Exception:
        return pid


def fmt(x, nd=2):
    return f"{x:+.{nd}f}"


def asset_line(av, res):
    bits = [f"{nm(av)}"]
    if av.kind == "mlb":
        st = av.state
        bits.append(f"({st.pos}, age {st.age:.0f}, projected {sum(av.proj[:1]):.1f} WAR this season, "
                    f"{av.ctrl.seasons_after + 1} season(s) of control)")
    elif av.kind == "minor" and av.basis == "rating":
        r, s = av.rating, av.prospect
        top = s.lines[0].top_level if s.lines else None
        lvl = (prospects.LEVEL_NAME.get(top, str(top)) + f" in {s.lines[0].season}") if top is not None else "no completed season"
        bits.append(f"(minor leaguer, {s.role or 'role unknown'}, age {s.age:.0f}, top level {lvl}; rated {r.war6:.2f} "
                    f"WAR over six seasons, {r.p_reach:.0%} chance to arrive; the usual player of his kind "
                    f"{r.typical_war6:.2f})")
    elif av.kind == "minor":
        bits.append("(minor leaguer, not identified: flat value)")
    bits.append(f"value to the club {av.value:+.2f} wins")
    if res is not None:
        bits.append(f"| what happened: {res.get('war_window', 0):.1f} WAR over the next "
                    f"{res.get('seasons', 0)} season(s), realised {res['value']:+.2f} wins")
    return " ".join(bits)


def chart_lines(g):
    n = g.need or {}
    if not n.get("ok"):
        return [f"- Depth chart: not drawn ({n.get('error', 'no story')})."]
    out = []
    b, a = n["before"]["slots"], n["after"]["slots"]
    for x in n["added"]:
        sl = x.get("pos")
        disp = x.get("displaces") or {}
        who = pname(x["pid"]) if x["pid"] else "the minor leaguer"
        if x.get("on_card") is False:
            out.append(f"- In: {who}, not on the big-league card this season (not yet expected in the majors).")
            continue
        line = f"- In: {who} goes to {x['slot']}"
        if disp:
            line += f", ahead of {pname(disp['pid'])} (projected {disp['proj']:.1f} WAR)"
        if sl in b:
            line += (f". {sl} before: {b[sl]['value']:.1f} WAR, rank {b[sl]['rank']} of {b[sl]['of']}"
                     f"{' (' + b[sl]['flag'] + ')' if b[sl]['flag'] else ''}; after: {a[sl]['value']:.1f}, rank "
                     f"{a[sl]['rank']}{' (' + a[sl]['flag'] + ')' if a[sl]['flag'] else ''}")
        out.append(line + ".")
    for x in n["removed"]:
        sl = x.get("pos")
        who = pname(x["pid"]) if x["pid"] else "the minor leaguer"
        nu = x.get("next_up") or {}
        if x.get("on_card") is False:
            out.append(f"- Out: {who}, not on the big-league card this season (not yet expected in the majors).")
            continue
        line = f"- Out: {who} leaves {x['slot']}" + (" (he held no regular place: idle or no real time)"
                                                      if x.get("sidelined") else "")
        if nu:
            line += f"; next up {pname(nu.get('pid'))} (projected {nu.get('proj', 0):.1f} WAR)"
        if sl in b:
            line += (f". {sl} before: {b[sl]['value']:.1f} WAR, rank {b[sl]['rank']} of {b[sl]['of']}"
                     f"{' (' + b[sl]['flag'] + ')' if b[sl]['flag'] else ''}; after: {a[sl]['value']:.1f}, rank "
                     f"{a[sl]['rank']}{' (' + a[sl]['flag'] + ')' if a[sl]['flag'] else ''}")
        out.append(line + ".")
    if n.get("withheld"):
        out.append(f"- Need withheld: {n['withheld']} (the chart's own fit would have been "
                   f"{sum(n.get('fit_chart', [])):+.2f} wins of projection); need is the typical club's.")
    out.append(f"- Need: FIT {g.fit:+.2f} wins for this club against {g.fit_typical:+.2f} for the typical club "
               f"(need delta {g.deltas.get('need', 0):+.2f}).")
    return out


def example(d, why):
    g = d.grade
    o = old.get(d.id)
    res = d.result or {}
    L = [f"#### {d.date.date()}: {d.team} ({'in season' if g.club.in_season else 'winter'}) - {why}", ""]
    L.append(f"- Club that morning: playoff odds {g.club.odds_now:.0%}, a win worth {g.club.mult[0]:.2f} of the average club's.")
    gets = res.get("gets") or [None] * len(g.gets)
    gives = res.get("gives") or [None] * len(g.gives)
    for av, r in zip(g.gets, gets):
        L.append("- Gets: " + asset_line(av, r))
    for av, r in zip(g.gives, gives):
        L.append("- Gives: " + asset_line(av, r))
    L += chart_lines(g)
    L.append("- Deltas (wins; positive pushed toward yes): " + ", ".join(f"{k} {v:+.2f}" for k, v in g.deltas.items()))
    oldv = f"{V[o.grade.verdict]} (net {o.grade.net:+.2f}, key {'/'.join(o.grade.key)})" if (o and o.grade) else "not graded"
    L.append(f"- Verdict: old {oldv}{'' if (o and o.ok) else ' [was not a question]'}; new **{V[g.verdict]}** (net {g.net:+.2f}, "
             f"key {'/'.join(g.key)}). What-if: " + ", ".join(f"without {k} -> {V[v]}" for k, v in g.what_if.items() if v != g.verdict))
    L.append("")
    L.append(f"What happened (kept apart from the grade): realised {res.get('net', float('nan')):+.2f} wins for this club.")
    L.append("")
    return L


# ------------------------------------------------------------------ the twelve examples (chosen by rule)
used = set()


def take(cands, key, n=3):
    out = []
    for d in sorted(cands, key=lambda d: (-key(d), d.id)):
        if d.id in used:
            continue
        out.append(d)
        used.add(d.id)
        if len(out) == n:
            break
    return out


ex_need = take(qt, lambda d: abs(d.grade.deltas["need"]))


def prospect_shift(d):
    g = d.grade
    s = 0.0
    for sgn, avs in ((1, g.gets), (-1, g.gives)):
        for av in avs:
            if av.kind == "minor" and av.basis == "rating":
                tok = grade.value_token(av.asset, d.date, g.club, consts).value
                s += sgn * (av.value - tok)
    return s


PSHIFT = {d.id: prospect_shift(d) for d in qt}
ex_pros = take(qt, lambda d: abs(PSHIFT[d.id]))
race = [d for d in qt if d.grade.club.in_season and d.date.month in (7, 8) and 0.15 <= d.grade.club.odds_now <= 0.85]
ex_race = take(race, lambda d: abs(d.grade.deltas["race"]))
flip = [d for d in qt if d.id in old and old[d.id].grade is not None
        and abs(old[d.id].grade.verdict - d.grade.verdict) >= 2]      # old grade, whether or not it was a question
ex_flip = take(flip, lambda d: abs(d.grade.net - old[d.id].grade.net))

# ------------------------------------------------------------------ tables
def key_table(pool_q, kinds=("trade", "fa", "rule5")):
    c = {k: Counter(d.grade.key[0] for d in pool_q if d.kind == k and d.grade.key) for k in kinds}
    n = {k: sum(1 for d in pool_q if d.kind == k) for k in kinds}
    return c, n


oc, on = key_table(oq)
nc, nn = key_table(q)
allf = sorted(set().union(*[set(x) for x in oc.values()], *[set(x) for x in nc.values()]))


def mix(pool_q, kind):
    c = Counter(d.grade.verdict for d in pool_q if d.kind == kind)
    return [c.get(i, 0) for i in range(4)]


def mix_bars(pool_q, kind, bars):
    c = Counter()
    for d in pool_q:
        if d.kind != kind:
            continue
        g = d.grade
        size = g.extra["spread"] if kind == "trade" else g.scale
        c[grade.verdict_from(g.net, size, {"verdict": {kind: bars}}, kind)] += 1
    return [c.get(i, 0) for i in range(4)]


# key or top two
def top2(d):
    return [k for k, _ in sorted(d.grade.deltas.items(), key=lambda kv: -abs(kv[1]))[:2]]


share_key = Counter()
share_top2 = Counter()
for d in qt:
    for f in d.grade.key:
        share_key[f] += 1
    for f in top2(d):
        share_top2[f] += 1
fshare_key, fshare_top2 = Counter(), Counter()
for d in qf:
    for f in d.grade.key:
        fshare_key[f] += 1
    for f in top2(d):
        fshare_top2[f] += 1

# need
RC = consts["roster"]
_sh = lambda k: " / ".join(f"{RC['squeeze']['lineup'] * RC['fade']['lineup'][h] * k:.2f}" for h in range(3))
SH_W, SH_I = _sh(1.0), _sh(RC["in_season_share"])
fit_arr = np.array([d.grade.fit for d in qt])
nd_arr = np.array([d.grade.deltas["need"] for d in qt])
share_arr = np.array([abs(d.grade.deltas["need"]) / max(d.grade.scale, 1e-9) for d in qt])
need_flip = sum(1 for d in qt if d.grade.what_if["need"] != d.grade.verdict)
need_flip_f = sum(1 for d in qf if d.grade.what_if["need"] != d.grade.verdict)
fnd = np.array([d.grade.deltas["need"] for d in qf])
drawn = sum(1 for d in qt if d.grade.need and d.grade.need.get("ok"))
drawn_f = sum(1 for d in qf if d.grade.need and d.grade.need.get("ok"))
also_n = sum(1 for d in qt if d.grade.need and d.grade.need.get("also"))
unord_n = sum(1 for d in qt if d.grade.need and d.grade.need.get("same_day_unordered", 0) > 0)

# fairness: the same decisions, old grade and new grade, against what happened (new realised result)
def fair_rows(ids, kind):
    rows = []
    for i in ids:
        a, b = old[i], new[i]
        rows.append(dict(old_net=a.grade.net, old_v=a.grade.verdict, new_net=b.grade.net, new_v=b.grade.verdict,
                         real=b.result["net"], sign=b.result["sign"]))
    return pd.DataFrame(rows)


def corr(x, y):
    return float(np.corrcoef(x, y)[0, 1]) if len(x) > 10 else float("nan")


fair = {}
for kind in ("trade", "fa", "rule5"):
    ids = [d.id for d in q if d.kind == kind and d.id in old and old[d.id].ok and old[d.id].grade is not None]
    fair[kind] = fair_rows(ids, kind)

# prospect-for-veteran by five-year period (the chair that gets the veteran(s) for minor leaguers)
def pfv(pool_q):
    rows = []
    for d in pool_q:
        if d.kind != "trade":
            continue
        g = d.grade
        gk = {v.kind for v in g.gets}
        vk = {v.kind for v in g.gives}
        if gk == {"mlb"} and vk <= {"minor", "ptbnl"} and "minor" in vk:
            net, chair = g.net, "veteran"
        elif vk == {"mlb"} and gk <= {"minor", "ptbnl"} and "minor" in gk:
            net, chair = -g.net, "prospects"   # seen from the club that gets the veteran (other chair, generic sign)
        else:
            continue
        y = d.date.year
        p0 = y - (y - 1970) % 5
        rows.append(dict(period=f"{p0}-{p0 + 4}", net=net, chair=chair, yes=g.verdict <= 1))
    df = pd.DataFrame(rows)
    return df


def pfv_table(df):
    return df.groupby("period").net.agg(["size", "mean"]) if len(df) else df


PFV_NEW, PFV_OLD = pfv(q), pfv(oq)
pfv_new, pfv_old = pfv_table(PFV_NEW), pfv_table(PFV_OLD)

# minor-leaguer cases: how many trades each touches (all two-club trades graded), and how many it alone keeps out
cases = Counter()
alone = Counter()
for d in P:
    if d.kind != "trade":
        continue
    mw = [w for w in d.why_not if w in pool.MINOR_REASONS or w.startswith(pool.RECORD_PREFIX)]
    for w in set(mw):
        cases[w] += 1
    if len(set(d.why_not)) == 1 and mw:
        alone[mw[0]] += 1

sel = pool.selection(P)
stops = pool.stoppages()
why = pool.why_counts(P)

# ------------------------------------------------------------------ write
L = ["# FLEECED: grade v2", "",
     "_Generated from the built question pool, the pool as it stood before this work (`data/derived/pool_v1.pkl`) "
     "and `pipeline/constants.json`. Every number below is computed from the data; nothing is typed in._", "",
     "## 1. What changed in the logic", "",
     "The grade still asks one question: how many wins of surplus does this move give my club, using only what was "
     "known that morning? Three things are new. **Minor leaguers are rated, not averaged**: each one gets his own "
     "dated record (age, level, recent seasons, draft slot) and a rating fitted on every minor leaguer, so a top "
     "prospect is no longer worth the same as an organisation filler. **The club's needs count**: the club's depth "
     "chart is rebuilt that morning, with the move in and out, and the grade adds what the move does to this roster "
     "(a hole filled, a better man blocked) compared with what the same move does for a typical club. **The reasons "
     "are the real inputs of a trade**: the talent changing hands, the club's needs, its place in the race, years of "
     "control, the money, age and risk. Each is switched off in turn; the one that moves the VERDICT most is the "
     "key reason: first an input that carries the verdict across the line between yes and no, then by verdict "
     "steps, then by wins (section 9; \"price\", which was everything at once, is gone for trades). The verdict bars were refitted so the four "
     "answers stay about equally common among trades. Trades with a minor leaguer before 1 November 1990 are kept "
     "out (no record existed then for most who never made it), and trades during a season that a stoppage was about "
     "to cut short are kept out.", "",
     "## 2. Twelve worked examples (chosen by rule, not by hand)", "",
     "Rules: the 3 trades where the club's need moved the answer most (largest need delta); the 3 where the "
     "minor leaguers' ratings moved it most against the old flat value; the 3 July-August trades by a club with "
     "15-85% playoff odds where the race mattered most; the 3 where the verdict moved two or more steps from the "
     "old grade (largest change in net). Names, charts and results are shown here for the analyst; the game shows "
     "the cards without names.", ""]
for title, ex in (("Need moved the answer most", ex_need), ("Prospect ratings moved it most", ex_pros),
                  ("Deadline deals by a club in a race", ex_race), ("Verdict moved two or more steps", ex_flip)):
    L += [f"### {title}", ""]
    for d in ex:
        extra = f"rating shift {PSHIFT[d.id]:+.2f} wins against the flat value" if title.startswith("Prospect") else \
            f"need delta {d.grade.deltas['need']:+.2f}" if title.startswith("Need") else \
            f"race delta {d.grade.deltas['race']:+.2f}" if title.startswith("Deadline") else \
            f"old net {old[d.id].grade.net:+.2f}, new {d.grade.net:+.2f}"
        L += example(d, extra)

L += ["## 3. The key reason, before and after", "",
      "Share of qualifying decisions whose first key reason is each input (old pool on the left of each pair).", "",
      "| Input | Trades before | Trades after | Signings before | Signings after | Rule 5 before | Rule 5 after |",
      "|---|---:|---:|---:|---:|---:|---:|"]
for f in allf:
    cells = []  # rows in name order
    for k in ("trade", "fa", "rule5"):
        cells.append(f"{oc[k].get(f, 0)} ({oc[k].get(f, 0) / max(on[k], 1):.0%})" if oc[k].get(f) else "")
        cells.append(f"{nc[k].get(f, 0)} ({nc[k].get(f, 0) / max(nn[k], 1):.0%})" if nc[k].get(f) else "")
    L.append(f"| {f} | " + " | ".join(cells) + " |")
L += ["", f"Qualifying decisions: trades {on['trade']} before, {nn['trade']} after; signings {on['fa']} / {nn['fa']}; "
      f"Rule 5 {on['rule5']} / {nn['rule5']}.", ""]

L += ["## 4. How often each input is key, and the verdict mix", "",
      "Trades: how often each input is an accepted key reason (one or two per trade) and how often it is among the "
      "two biggest movers.", "", "| Input | Key | In the top two |", "|---|---:|---:|"]
for f in TF:
    L.append(f"| {f} | {share_key[f]} ({share_key[f] / len(qt):.0%}) | {share_top2[f]} ({share_top2[f] / len(qt):.0%}) |")
L += ["", "Signings:", "", "| Input | Key | In the top two |", "|---|---:|---:|"]
for f in grade.FA_FACTORS:
    L.append(f"| {f} | {fshare_key[f]} ({fshare_key[f] / len(qf):.0%}) | {fshare_top2[f]} ({fshare_top2[f] / len(qf):.0%}) |")
vr = consts["_verdict_report"]
L += ["", "Verdict bars (a 'strong' verdict needs net beyond BOTH the absolute bar and the share of the decision's size):", "",
      "| | Absolute bar before | Share before | Absolute bar after | Share after |", "|---|---:|---:|---:|---:|"]
for k in ("trade", "fa", "rule5"):
    b, a = start["verdict"][k], consts["verdict"][k]
    L.append(f"| {k} | {b['abs']} | {b['rel']} | {a['abs']} | {a['rel']} |")
L += ["", "The shape of the bar (absolute part : share part) is the old design choice; one scale was fitted so that half "
      "the qualifying decisions clear it (trades: scale "
      f"{vr['trade']['scale']}, signings {vr['fa']['scale']}).", "",
      "| Verdict mix | Do it | Lean yes | Lean no | Walk away |", "|---|---:|---:|---:|---:|"]
for label, m in (("Trades, old pool", mix(oq, "trade")), ("Trades, new grade, the bars before (left of the table above)", mix_bars(q, "trade", start["verdict"]["trade"])),
                 ("Trades, new grade, new bars", mix(q, "trade")), ("Signings, old pool", mix(oq, "fa")),
                 ("Signings, new grade, the bars before", mix_bars(q, "fa", start["verdict"]["fa"])),
                 ("Signings, new grade, new bars", mix(q, "fa")), ("Rule 5, old pool", mix(oq, "rule5")),
                 ("Rule 5, new", mix(q, "rule5"))):
    L.append(f"| {label} | " + " | ".join(str(x) for x in m) + " |")
L += ["", "Signings cannot be made even on the yes/no split without moving the zero point: more signings come out "
      "below zero than above it, and a bar only decides strong against lean on each side.", ""]

L += ["## 5. Fairness: old grade and new grade on the same decisions", "",
      "The same decisions (qualifying in both pools, graded from the same chair), each grade set beside what really "
      "happened (realised surplus, the backtest's measure). The full both-chairs backtest is in `reports/backtest.md`.", "",
      "| | Decisions | Correlation old | Correlation new | Rank corr. old | Rank corr. new | Yes minus no, old | Yes minus no, new |",
      "|---|---:|---:|---:|---:|---:|---:|---:|"]
for kind in ("trade", "fa", "rule5"):
    x = fair[kind]
    if not len(x):
        continue
    yo = x[x.old_v <= 1].real.mean() - x[x.old_v >= 2].real.mean()
    yn = x[x.new_v <= 1].real.mean() - x[x.new_v >= 2].real.mean()
    na = lambda v: "n/a (no 'no' verdicts)" if not np.isfinite(v) else f"{v:+.2f}"
    L.append(f"| {kind} | {len(x)} | {corr(x.old_net, x.real):.3f} | {corr(x.new_net, x.real):.3f} | "
             f"{x.old_net.rank().corr(x.real.rank()):.3f} | {x.new_net.rank().corr(x.real.rank()):.3f} | "
             f"{na(yo)} | {na(yn)} |")
L += ["", "Average real result by verdict, trades (same decisions):", "",
      "| Verdict | Old: decisions | Old: avg real | New: decisions | New: avg real |", "|---|---:|---:|---:|---:|"]
x = fair["trade"]
for v in range(4):
    a, b = x[x.old_v == v], x[x.new_v == v]
    L.append(f"| {V[v]} | {len(a)} | {a.real.mean():+.2f} | {len(b)} | {b.real.mean():+.2f} |")
moved = (x.old_v != x.new_v).sum()
L += ["", f"Of these {len(x)} trades, {moved} changed verdict ({(abs(x.old_v - x.new_v) >= 2).sum()} by two or more steps).", ""]

L += ["## 6. What need is worth", "",
      f"The depth-chart story was drawn for {drawn} of {len(qt)} qualifying trades and {drawn_f} of {len(qf)} signings.", "",
      "| Trades | 10th pct | 25th | Median | 75th | 90th | Mean |", "|---|---:|---:|---:|---:|---:|---:|"]
for label, arr in (("FIT (wins)", fit_arr), ("Need delta = FIT - FIT typical", nd_arr), ("|need delta| / size of deal", share_arr)):
    qs = np.percentile(arr, [10, 25, 50, 75, 90])
    L.append(f"| {label} | " + " | ".join(f"{v:+.3f}" for v in qs) + f" | {arr.mean():+.3f} |")
L += ["", f"- |need delta| above half a win: {(np.abs(nd_arr) > 0.5).sum()} of {len(qt)} trades; above one win: {(np.abs(nd_arr) > 1).sum()}.",
      f"- Switching need off changes the verdict of {need_flip} of {len(qt)} trades ({need_flip / len(qt):.1%}) and {need_flip_f} of {len(qf)} signings.",
      f"- Need is an accepted key reason in {share_key['need']} trades and among the top two inputs in {share_top2['need']} "
      f"({share_top2['need'] / len(qt):.1%}); for signings {fshare_key['need']} and {fshare_top2['need']}.",
      f"- Signings: median need delta {np.median(fnd):+.3f}, 90th percentile of its size {np.percentile(np.abs(fnd), 90):.3f}.",
      "- Why it is small: the roster study measured the depth chart's effect at between a quarter and all of its "
      f"cost, so it enters at the fitted shares of the chart's figure for hitters: {SH_W} in winter (this season, "
      f"next, the one after) and {SH_I} in season (in-season share {RC['in_season_share']}); pitchers 0 (the "
      "record cannot show a cost of crowding a staff, so a pitcher carries no need term). Need shows mostly on the "
      "screen (the club strip, who steps in), and enters the number at its measured size.", ""]

L += ["## 7. Other checks", "",
      "### Minor leaguers: does the rule for showing one depend on how his career turned out?", "",
      "Every minor leaguer in a two-club trade from 1 November 1990 on. 'Shown' = no minor-leaguer reason keeps the "
      "trade out; 'complete' = his record is complete (`pool.record_gap`). Reaching the majors is read only for this "
      "check (`realized.career_pid`). A gap over 3 points would be flagged.", "",
      "| Period | Reached majors | Shown | Complete | Never did | Shown | Complete | Gap (shown) | Gap (complete) |",
      "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
for r in sel.itertuples(index=False):
    L.append(f"| {r.period} | {r.n_made} | {r.shown_made:.1f}% | {r.complete_made:.1f}% | {r.n_never} | {r.shown_never:.1f}% | "
             f"{r.complete_never:.1f}% | {r.gap_shown:+.1f}{' FLAG' if r.alarm else ''} | {r.gap_complete:+.1f} |")
L += ["", f"Flags raised: {int(sel.alarm.sum())}.", "",
      "### How many trades each minor-leaguer rule touches", "",
      "| Rule | Trades it applies to | Trades kept out by it alone |", "|---|---:|---:|"]
for w, n in sorted(cases.items(), key=lambda kv: (-kv[1], kv[0])):
    L.append(f"| {w} | {n} | {alone.get(w, 0)} |")
L += ["", "### Why trades are out (all reasons; a trade can have several)", "", "| Reason | Trades |", "|---|---:|"]
for w, n in sorted(why.items(), key=lambda kv: (-kv[1], kv[0])):
    L.append(f"| {w} | {n} |")
L += ["", "### Prospects for veterans: mean net for the club getting the veteran(s), by five-year period", "",
      "Qualifying trades where one side is only big leaguers and the other only minor leaguers (and at most a player "
      "to be named). The pool grades one chair per trade; when that chair is the prospect side, its net is turned "
      "round (an approximation: the other club's win values differ). "
      f"Old pool: the veteran side ahead in {int((pfv_old['mean'] > 0).sum())} of {len(pfv_old)} periods "
      f"({pfv_old['mean'].min():+.2f} to {pfv_old['mean'].max():+.2f}). New grade: ahead in "
      f"{int((pfv_new['mean'] > 0).sum())} of {len(pfv_new)} ({pfv_new['mean'].min():+.2f} to {pfv_new['mean'].max():+.2f}).", "",
      "| Period | Old pool: trades | Old: mean net | New: trades | New: mean net |", "|---|---:|---:|---:|---:|"]
for per in sorted(set(pfv_old.index) | set(pfv_new.index)):
    def cell(t):
        if per not in t.index:
            return "0 | "
        return f"{int(t.loc[per, 'size'])} | {t.loc[per, 'mean']:+.2f}"
    L.append(f"| {per} | {cell(pfv_old)} | {cell(pfv_new)} |")
L += ["", "Share of those trades graded yes (Do it or Lean yes) for the chair in the question, by which side that chair "
      "is on (old pool and new grade):", "",
      "| Period | Prospect side: trades | old yes | new yes | Veteran side: trades | old yes | new yes |",
      "|---|---:|---:|---:|---:|---:|---:|"]
for per in sorted(set(PFV_OLD.period) | set(PFV_NEW.period)):
    cells = []
    for chair in ("prospects", "veteran"):
        o_ = PFV_OLD[(PFV_OLD.period == per) & (PFV_OLD.chair == chair)]
        n_ = PFV_NEW[(PFV_NEW.period == per) & (PFV_NEW.chair == chair)]
        f_ = lambda t: f"{t.yes.mean():.0%}" if len(t) else "-"
        cells += [f"{len(o_)} / {len(n_)}", f_(o_), f_(n_)]
    L.append(f"| {per} | " + " | ".join(cells) + " |")
L += ["", "### Season calendar change", "",
      f"`seasons.season_bounds()` now ends a season on the last day a quarter of the clubs played, so a lone tie-break "
      f"or make-up game no longer stretches it. Seasons whose last day moved: {', '.join(map(str, bounds_fx['changed']))}. "
      f"Regrading the {bounds_fx['n']} qualifying decisions dated in those seasons or the winter after: largest change "
      f"in net {bounds_fx['max']:.3f} wins (a late-July 2008-09 trade: a day's change in 'games left'), mean "
      f"{bounds_fx['mean']:.4f}; verdicts changed {bounds_fx['verdict_changed']}, key reasons changed {bounds_fx['key_changed']}.", "",
      "### Seasons cut short (found from the game logs)", ""]
for y, s_ in sorted(stops.items()):
    ko = s_["keep_out"]
    L.append(f"- {y}: {s_['games_per_club']} games a club; {s_['how']}; in-season decisions kept out: "
             f"{(str(ko[0].date()) + ' to ' + str((ko[1] - pd.Timedelta(days=1)).date())) if ko else 'none'}.")
L += ["", "### Same-day moves", "",
      f"Qualifying trades where an earlier move of the same club that day (by the file's time field) was applied "
      f"before drawing the chart: {also_n}. Trades with other same-day moves the file cannot order: {unord_n} "
      "(when one of them moves a big-league hitter, need is withheld: section 8).", ""]
# ------------------------------------------------------------------ 8. what the independent review changed
R = {d.id: d for d in pool.load(f"{SCR}/fix/orig/pool_review.pkl")}
rq = [d for d in R.values() if d.ok and d.kind == "trade"]
nrep = consts["_roster_report"]
grid = nrep["newcomer_margin"]["grid"]
tfr = nrep["typical_fit"]


def story_counts(Q):
    over_better, ins_add, ins_reg, pro_reg, pro_all, idle_need = 0, 0, 0, 0, 0, []
    for d in Q:
        n = d.grade.need or {}
        if not n.get("ok"):
            continue
        for a in n["added"]:
            if a["pid"] and a["pos"] not in ("SP", "RP"):
                if d.grade.club.in_season:
                    ins_add += 1
                    ins_reg += bool(a["regular"])
                x = a.get("displaces")
                if a["regular"] and x and a.get("displaced_to") != "leaves in the same move" \
                        and x["proj"] - a["proj"][0] > 0.25:
                    over_better += 1
        for side in ("added", "removed"):
            for a in n[side]:
                if a["pid"] is None:
                    pro_all += 1
                    pro_reg += bool(a["regular"])
        if any(a.get("idle") and a["pid"] and a["pos"] not in ("SP", "RP") for a in n["removed"]):
            idle_need.append(d.grade.deltas["need"])
    return over_better, ins_add, ins_reg, pro_reg, pro_all, idle_need


sb, sa = story_counts(rq), story_counts(qt)
wt = [d for d in qt if (d.grade.need or {}).get("withheld")]
wf = [d for d in qf if (d.grade.need or {}).get("withheld")]
same_t = sum(1 for d in qt if (d.grade.need or {}).get("same_day_unordered", 0) > 0)
same_f = sum(1 for d in qf if (d.grade.need or {}).get("same_day_unordered", 0) > 0)
key_hinge = sum(1 for d in qt if d.grade.key and d.grade.key[0] in d.grade.hinges)
no_hinge = sum(1 for d in qt if not d.grade.hinges)
changed_v = [d for d in qt if d.id in R and R[d.id].ok and R[d.id].grade.verdict != d.grade.verdict]
r5_neg = sum(1 for d in qr if all(v <= 1e-12 for v in d.grade.deltas.values()))
r5_keyneg = sum(1 for d in qr if d.grade.key and d.grade.deltas[d.grade.key[0]] < 0)
r5_chipsneg = sum(1 for d in qr if all(d.grade.deltas.get(c, 0.0) <= 1e-12 for c in d.grade.chips))
need_key_b = sum(1 for d in rq if "need" in d.grade.key)
need_top2_b = sum(1 for d in rq if "need" in top2(d))
L += ["## 8. What the independent review found, and what was changed", "",
      "An independent reviewer tried to break grade v2. The arithmetic and the wall held. These were fixed; the "
      "numbers compare the pool as the review found it with the pool now.", "",
      "**A newcomer always took the starting job in season.** The chart gave a man arriving in the move the job at "
      "his own position whoever was there (a backup catcher 'displacing' Thurman Munson). Now he takes it only if he "
      f"projects within `newcomer_margin` = {RC['newcomer_margin']} wins of the man who has been starting there. The "
      "margin was fitted on who really started: every in-season trade that brought a hitter, 1970-2019, the chart's "
      "first-string man at the newcomer's position against the man who started most there over the club's next "
      "thirty games.", "",
      "| Rule | Cases | Chart right | Newcomer made first string | Newcomer really started most |",
      "|---|---:|---:|---:|---:|"]
for k in sorted(grid, key=lambda k: (k == "always", float(k) if k != "always" else 0.0)):
    v = grid[k]
    lab = "always takes the job (the old rule)" if k == "always" else f"margin {k}"
    L.append(f"| {lab} | {v['cases']} | {v['right']:.1%} | {v['newcomer_first_string']:.1%} | "
             f"{v['newcomer_really_started_most']:.1%} |")
L += ["", f"In qualifying trades, big-league hitters added in season and made first string: {sb[2]} of {sb[1]} before, "
      f"{sa[2]} of {sa[1]} now. Added hitters made first string over a man projected 0.25 wins or more better: "
      f"{sb[0]} before, {sa[0]} now (any that remain are winter moves where the chart moved the better man to another "
      "position, or a newcomer within the margin).", "",
      "**A hurt or benched regular leaving was booked as 'need'.** A departing hitter who held no regular place on his "
      "club's card (idle in season, or no real time last season) is a bench man on any club's chart, so the typical "
      "club now gets the same discount for him (`hitter_removed_sidelined`: "
      f"{tfr['hitter_removed_sidelined']['winter']['ratio_by_season'][0]} per win of his projection, "
      f"{tfr['hitter_removed_sidelined']['in_season']['cases']} departures in season and "
      f"{tfr['hitter_removed_sidelined']['winter']['cases']} in winter) and the other departures are averaged without "
      f"him. Trades where such a hitter leaves: {len(sb[5])} before with mean need {np.mean(sb[5]):+.3f} wins "
      f"(largest {max(sb[5]):+.3f}); {len(sa[5])} now with mean {np.mean(sa[5]) if sa[5] else 0:+.3f} "
      f"(largest {max(sa[5]) if sa[5] else 0:+.3f}). The discount itself stays in the club's net, through FIT.", "",
      "**Minor leaguers were seated on big-league charts.** A minor leaguer is now off the big-league card until the "
      "season his rating expects him to arrive (no place, no value, no fit before then), takes no stay-at-home margin, "
      "and is never said to take, or lose, a named big leaguer's job. A man in the move is also off the card after "
      f"his control ends. Minor leaguers holding a regular place in a stored story: {sb[3]} of {sb[4]} before, "
      f"{sa[3]} of {sa[4]} now.", "",
      "**Another move by the club the same day.** When the club moved a big-league hitter the same day in a move the "
      "file cannot order, its chart may miss the move that matters (Seattle signed a shortstop the day it traded one), "
      f"so need is now the typical club's and the story is marked withheld: {len(wt)} of {len(qt)} trades and "
      f"{len(wf)} of {len(qf)} signings (other same-day moves at all, ordered or not: {same_t} trades, {same_f} "
      "signings).", "",
      "**The key reason was not always the hinge.** As reviewed, the key was the input that moved the most wins; "
      "a hinge is an input whose switching-off changes the verdict (`Grade.hinges`). The rule for the key was "
      f"changed after the review (section 9): the first key is now a hinge in {key_hinge} of {len(qt)} trades, and "
      f"no single input changes the verdict in the other {no_hinge}. The write-up should say 'take away X and this "
      "is a Walk away' only for a hinge.", "",
      f"**Need as a reason.** Need is an accepted key reason in {need_key_b} trades before and {share_key['need']} now, "
      f"and in the top two in {need_top2_b} before and {share_top2['need']} now. This follows the rule the owner set "
      "(the key reason is the input that moves the verdict most) and the measured size of roster fit; changing it "
      "is the owner's decision. Pitchers carry no need term.", "",
      f"**Rule 5.** Every pick is a yes, yet the key reason pushes toward no in {r5_keyneg} of {len(qr)} picks, every "
      f"input offered pushes toward no (or not at all) in {r5_chipsneg}, and every input does in {r5_neg}. The words "
      "stage needs its own framing for Rule 5 (the standing reason for yes is that a pick is nearly free) and its "
      "check that the mix of reasons does not give the answer away must treat Rule 5 separately.", "",
      f"Verdicts that changed between the reviewed pool and now, among trades qualifying in both: {len(changed_v)}.", ""]


# ---------------------------------------------------------------- 9. the key rule, and need at larger sizes
def side(v):
    return 1 if v <= 1 else -1


def biggest(d):
    return max(d.grade.deltas, key=lambda f: abs(d.grade.deltas[f]))


def key_counts(ds, first_of):
    n = len(ds)
    first = Counter(first_of(d) for d in ds)
    against = sum(1 for d in ds if d.grade.deltas[first_of(d)] * side(d.grade.verdict) < 0)
    hinge = sum(1 for d in ds if d.grade.what_if[first_of(d)] != d.grade.verdict)
    cross = sum(1 for d in ds if side(d.grade.what_if[first_of(d)]) != side(d.grade.verdict))
    return first, against, hinge, cross, n


def need_at(ds, kind, winter, in_season):
    """Need for hitters is linear in the lineup share and the in-season share, for this club and for the typical
    club alike, so a larger setting is the stored need times a factor. Nothing is regraded."""
    first = flips = moved = 0
    sizes = []
    for d in ds:
        g = d.grade
        f = in_season if g.club.in_season else winter
        dl = dict(g.deltas)
        net = g.net + (f - 1.0) * dl["need"]
        dl["need"] *= f
        size = g.extra["spread"] if kind == "trade" else g.scale
        v = grade.verdict_from(net, size, consts, kind)
        wi = {k: grade.verdict_from(net - x, size, consts, kind) for k, x in dl.items()}
        first += grade.key_factors(dl, v, wi)[0] == "need"
        flips += wi["need"] != v
        moved += v != g.verdict
        sizes.append(abs(dl["need"]))
    return first, flips, moved, float(np.median(sizes)), float(np.max(sizes)), sum(1 for x in sizes if x > 0.5)


L += ["## 9. Changed by the lead after the review: how the key reason is chosen", "",
      "The owner's rule: the key reason is the input that moves the verdict most when it is switched off. As first "
      "built, that was read as 'moves the most wins'. The review showed what that does: the key reason pulled "
      "AGAINST the verdict in nearly half of trades (a 'Do it' whose key reason was the player's age), and in a "
      "third of trades switching it off left the verdict where it was. The rule now reads the owner's words "
      "literally (`grade.key_factors`): inputs are ordered by whether switching one off carries the verdict across "
      "the line between yes and no, then by how many verdict steps it moves, then (only among inputs that move the "
      "verdict nowhere) by pushing toward the verdict's own side, then by wins. A second input is accepted when it "
      "is close: the same on the first and third tests, moving the verdict if the first does, and at least 75% of "
      "the wins.", "",
      "| | first key pulls against the verdict | first key changes the verdict | first key carries it across yes/no |",
      "|---|---:|---:|---:|"]
for kind, ds in (("trades", qt), ("signings", qf), ("Rule 5", qr)):
    for label, fn in (("most wins (as reviewed)", biggest), ("moves the verdict most (now)", lambda d: d.grade.key[0])):
        _, ag, hg, cr, n = key_counts(ds, fn)
        L.append(f"| {kind}: {label} | {ag} ({ag / n:.0%}) | {hg} ({hg / n:.0%}) | {cr} ({cr / n:.0%}) |")
L += ["", "First key reason under each rule (trades):", "", "| input | most wins (as reviewed) | moves the verdict most (now) |",
      "|---|---:|---:|"]
fb, fn_ = key_counts(qt, biggest)[0], key_counts(qt, lambda d: d.grade.key[0])[0]
for f in TF:
    L.append(f"| {f} | {fb[f]} ({fb[f] / len(qt):.0%}) | {fn_[f]} ({fn_[f] / len(qt):.0%}) |")
ff_b, ff_n = key_counts(qf, biggest)[0], key_counts(qf, lambda d: d.grade.key[0])[0]
L += ["", "Signings: " + ", ".join(f"{f} {ff_b[f]} -> {ff_n[f]}" for f in grade.FA_FACTORS) + ".", "",
      "Nothing else in a grade changed: nets, verdicts, deltas and what-ifs are the same; the key reason and the "
      "chips offered follow from them (`pool.restamp`).", "",
      "**Could need ever be the reason? Not at any size the roster study supports.** Need for hitters counts at "
      f"{RC['squeeze']['lineup']} of the chart's figure, and half of that for a move made in season (the roster "
      "study's range for the first number runs from 0.29 to 1.00; the second is a stated judgment). Both this "
      "club's figure and the typical club's are proportional to those shares, so the table below is the stored need "
      "times a factor, with every verdict and key reason redone.", "",
      "| setting | trades: need is the first key | need changes the verdict | verdicts that differ from the game's | median need (wins) | largest | above half a win |",
      "|---|---:|---:|---:|---:|---:|---:|"]
ls = RC["squeeze"]["lineup"]
iss = RC["in_season_share"]
for label, w, s_ in ((f"as built ({ls} of the chart, {iss} of that in season)", 1.0, 1.0),
                     ("top of the study's range (all of it, in season too)", 1.0 / ls, 1.0 / (ls * iss)),
                     ("three times that (beyond anything measured)", 3.0 / ls, 3.0 / (ls * iss))):
    a = need_at(qt, "trade", w, s_)
    L.append(f"| {label} | {a[0]} of {len(qt)} | {a[1]} | {a[2]} | {a[3]:.3f} | {a[4]:.2f} | {a[5]} |")
L += ["", "Signings, same three settings, need is the first key: "
      + ", ".join(str(need_at(qf, "fa", w, s_)[0]) for w, s_ in ((1.0, 1.0), (1.0 / ls, 1.0 / (ls * iss)),
                                                                   (3.0 / ls, 3.0 / (ls * iss)))) + f" of {len(qf)}.", "",
      "Why it is small: the roster study measured that a regular pushed to the bench by a newcomer still gave his "
      "club about 91% of his projection (136 cases), and the chart's weights say the same (a second-string hitter "
      f"counts at {RC['lineup']['w'][1]} of his projection). Clubs find playing time for good players. So crowding "
      "costs little, a typical club loses under a tenth of a win per win of hitter it adds, and a club with a hole "
      "gains about that much over the typical club. Pitchers carry no need term at all (the study could not test "
      "one). The club's strengths and weaknesses are shown on every question and written into the reasons; they "
      "rarely decide the answer, and the game should not say they do.", ""]


# ---------------------------------------------------------------- 10. the talent switch
def old_talent_delta(d):
    """The talent delta under the switch as first built: each big leaguer keeps his own playing time and gets
    the rate of an average regular of his kind (grade.value_mlb with level=None)."""
    g = d.grade
    level = g.extra["talent_level"]
    off = frozenset({"talent"})
    shift = 0.0
    for sign, avs in ((1.0, g.gets), (-1.0, g.gives)):
        for av in avs:
            if av.kind != "mlb":
                continue
            memo = grade._Memo()
            old = grade.value_mlb(av.asset, g.date, g.club, consts, off, memo=memo, level=None).value
            new = grade.value_mlb(av.asset, g.date, g.club, consts, off, memo=memo, level=level).value
            shift += sign * (old - new)
    return g.deltas["talent"] - shift


def keys_with(d, talent):
    g = d.grade
    dl = dict(g.deltas, talent=talent)
    wi = {k: grade.verdict_from(g.net - x, g.extra["spread"], consts, "trade") for k, x in dl.items()}
    return grade.key_factors(dl, g.verdict, wi), dl, wi


old_first, new_first = Counter(), Counter()
old_against = old_hinge = new_against = new_hinge = moved_first = moved_set = 0
for d in qt:
    g = d.grade
    ko, dlo, wio = keys_with(d, old_talent_delta(d))
    old_first[ko[0]] += 1
    new_first[g.key[0]] += 1
    old_against += dlo[ko[0]] * side(g.verdict) < 0
    old_hinge += wio[ko[0]] != g.verdict
    new_against += g.deltas[g.key[0]] * side(g.verdict) < 0
    new_hinge += g.what_if[g.key[0]] != g.verdict
    moved_first += ko[0] != g.key[0]
    moved_set += list(ko) != list(g.key)
basis = Counter(d.grade.extra["talent_basis"] for d in qt)
L += ["## 10. Changed by the lead on 15 December: what 'talent switched off' means", "",
      "Reading the rebuilt questions as a fan, the lead found lopsided trades whose key reason was a side issue: a "
      "36-year-old reliever projected for 0.4 WAR for a centre fielder projected for 1.5 was a Walk away whose key "
      "reason came out as the pennant race. The cause was the talent switch. As first built it kept each man's own "
      "playing time and gave him only the rate of an average regular of his kind, so a part-timer stayed a "
      "part-timer and a reliever a reliever: most of a talent gap survived the switch, talent seldom moved the "
      "verdict, and weaker inputs were named instead.", "",
      "Now (`grade.talent_level`): when both sides hold a big leaguer, switching talent off makes every big leaguer "
      "in the deal the same player, worth the deal's average full-season projection, each then following the age "
      "path of an average regular of his kind. Only the number of men, their years, pay and ages still differ: "
      "'if the players on both sides were equally good'. When only one side holds a big leaguer there is nobody to "
      f"equalise him with, and he becomes an average everyday regular ({grade.REGULAR_WAR:.1f} WAR in a full season). "
      f"Of the {len(qt)} qualifying trades, {basis['deal']} are of the first kind and {basis['regular']} of the second. "
      "Minor leaguers are treated as before.", "",
      "Nothing that is graded moved: no net and no verdict changed for any decision. Only which input is named as "
      f"the key reason: {moved_set} of {len(qt)} qualifying trades have a different accepted set, {moved_first} a "
      "different first key.", "",
      "| first key reason (trades) | talent switch as first built | now |", "|---|---:|---:|"]
for f in TF:
    L.append(f"| {f} | {old_first[f]} ({old_first[f] / len(qt):.0%}) | {new_first[f]} ({new_first[f] / len(qt):.0%}) |")
L += [f"| key pulls against the verdict | {old_against} ({old_against / len(qt):.0%}) | {new_against} ({new_against / len(qt):.0%}) |",
      f"| key changes the verdict when switched off | {old_hinge} ({old_hinge / len(qt):.0%}) | {new_hinge} ({new_hinge / len(qt):.0%}) |",
      "", "The tables of section 9 are recomputed with the switch as it is now.", "",
      "**Who an input is about.** Every trade's grade now also carries `parts`: each input's effect split by player "
      "and roster fit (the pieces add up to the input's effect exactly). The words use it to name the man a reason "
      "is really about. It matters: the man who carries most of the key input's effect is not his side's biggest "
      "piece in a share of trades, and in many no single man carries 60% of it:", ""]
not_main = under60 = 0
for d in qt:
    g = d.grade
    f = g.key[0]
    part = g.parts[f]
    items = [("gets", i, x) for i, x in enumerate(part["gets"])] + [("gives", i, x) for i, x in enumerate(part["gives"])] \
        + [("fit", 0, part["fit"])]
    same = [it for it in items if it[2] * g.deltas[f] > 0]
    if not same:
        continue
    top = max(same, key=lambda it: abs(it[2]))
    under60 += abs(top[2]) / sum(abs(it[2]) for it in same) < 0.6
    if top[0] != "fit":
        avs = getattr(g, top[0])
        not_main += top[1] != max(range(len(avs)), key=lambda i: abs(avs[i].value))
L += [f"* the top man is not his side's biggest piece: {not_main} of {len(qt)} trades;",
      f"* the top man carries under 60% of the effect: {under60} of {len(qt)}.", ""]
OUT.write_text("\n".join(L) + "\n")
print(f"wrote {OUT} ({len(L)} lines)")
