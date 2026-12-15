"""What if the same free agent, at the same contract, were offered to every OTHER club that winter?
Reads the pool and regrades each qualifying signing at each other club's desk. Nothing is written to the repo."""
import sys, time, pickle, random
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from collections import Counter, defaultdict
from pipeline import pool, fit, grade, seasons
consts = fit.load(); P = pool.load()
N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
clubs = defaultdict(set)
for d in P:
    if d.kind in ("fa", "trade"):
        clubs[seasons.locate(d.date).season].add(d.team)
fa = [d for d in P if d.kind == "fa" and d.ok]
random.Random(7).shuffle(fa)
fa = fa[:N]
rows = []; t0 = time.time(); errs = 0
for i, d in enumerate(fa):
    season = seasons.locate(d.date).season
    g0 = d.grade
    for team in sorted(clubs[season]):
        if team == d.team:
            continue
        deal = dict(d.source); deal["team"] = team
        try:
            g = grade.grade_fa(deal, consts)
        except Exception as e:
            errs += 1; continue
        rows.append({"id": d.id, "team": team, "real_team": d.team, "real_verdict": g0.verdict, "verdict": g.verdict,
                     "key": list(g.key), "hinges": list(g.hinges), "need": g.deltas["need"], "race": g.deltas["race"],
                     "net": g.net, "real_net": g0.net, "real_need": g0.deltas["need"], "real_key": list(g0.key),
                     "odds": float(g.club.odds_now), "ok_story": bool((g.need or {}).get("ok", False))})
    if i % 20 == 0:
        print(i, len(rows), f"{time.time()-t0:.0f}s", flush=True)
pickle.dump(rows, open('/tmp/claude-0/s/458394714326/scratchpad/lead/need/desks_rows.pkl', 'wb'))
n = len(rows); print("signings", len(fa), "desks graded", n, "errors", errs, f"{time.time()-t0:.0f}s")
import statistics as st
print("REAL clubs: first key", Counter(d.grade.key[0] for d in fa).most_common())
print("REAL clubs: need is a hinge in", sum(1 for d in fa if "need" in d.grade.hinges), "of", len(fa),
      "| race is a hinge in", sum(1 for d in fa if "race" in d.grade.hinges))
print("OTHER desks: first key", Counter(r["key"][0] for r in rows).most_common())
print("OTHER desks: need is a hinge in", sum(1 for r in rows if "need" in r["hinges"]), "of", n, "| race a hinge in", sum(1 for r in rows if "race" in r["hinges"]))
print("OTHER desks: sharp call differs from the real club's in", sum(1 for r in rows if r["verdict"] != r["real_verdict"]), "of", n,
      "| crosses yes/no in", sum(1 for r in rows if (r["verdict"] < 2) != (r["real_verdict"] < 2)))
q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]
nd = [r["need"] for r in rows]; rn = [d.grade.deltas["need"] for d in fa]
print("need effect in wins, real clubs: p10 %.2f median %.2f p90 %.2f | other desks: p10 %.2f median %.2f p90 %.2f min %.2f" % (
    q(rn, .1), q(rn, .5), q(rn, .9), q(nd, .1), q(nd, .5), q(nd, .9), min(nd)))
print("verdicts, real:", sorted(Counter(d.grade.verdict for d in fa).items()), "| other desks:", sorted(Counter(r["verdict"] for r in rows).items()))
# per signing: how many desks say yes / no
per = defaultdict(list)
for r in rows: per[r["id"]].append(r["verdict"] < 2)
split = [sum(v) / len(v) for v in per.values()]
print("signings where the desks disagree (between 20% and 80% say yes):", sum(1 for s in split if .2 <= s <= .8), "of", len(split))
