"""Every qualifying signing, at its real contract, offered to every other club that winter. Saves every input's
effect so the call and key reason can be recomputed at different weights on roster need. Writes nothing to the repo."""
import sys, time, pickle
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from collections import defaultdict
from pipeline import pool, fit, grade, seasons
consts = fit.load(); P = pool.load()
clubs = defaultdict(set)
for d in P:
    if d.kind in ("fa", "trade"):
        clubs[seasons.locate(d.date).season].add(d.team)
fa = [d for d in P if d.kind == "fa" and d.ok]
rows = []; t0 = time.time(); errs = 0
for i, d in enumerate(fa):
    season = seasons.locate(d.date).season
    g0 = d.grade
    st = g0.gets[0].state
    base = {"id": d.id, "real_team": d.team, "season": season, "pos": st.pos, "kind_p": st.kind, "age": st.age,
            "proj1": float(g0.gets[0].proj[0]) if len(g0.gets[0].proj) else 0.0, "years": len(g0.gets[0].proj)}
    rows.append(dict(base, team=d.team, real=True, net=g0.net, scale=g0.scale, verdict=g0.verdict, deltas=dict(g0.deltas),
                     key=list(g0.key), hinges=list(g0.hinges), story=bool((g0.need or {}).get("ok", False)),
                     slot=str(((g0.need or {}).get("added") or [{}])[0].get("slot", "")) if (g0.need or {}).get("added") else ""))
    for team in sorted(clubs[season]):
        if team == d.team:
            continue
        deal = dict(d.source); deal["team"] = team
        try:
            g = grade.grade_fa(deal, consts)
        except Exception:
            errs += 1; continue
        n = g.need or {}
        rows.append(dict(base, team=team, real=False, net=g.net, scale=g.scale, verdict=g.verdict, deltas=dict(g.deltas),
                         key=list(g.key), hinges=list(g.hinges), story=bool(n.get("ok", False)),
                         slot=str((n.get("added") or [{}])[0].get("slot", "")) if n.get("added") else ""))
    if i % 50 == 0:
        print(i, len(rows), f"{time.time()-t0:.0f}s", flush=True)
        pickle.dump(rows, open('/tmp/claude-0/s/458394714326/scratchpad/lead/need/desks_all.pkl', 'wb'))
pickle.dump(rows, open('/tmp/claude-0/s/458394714326/scratchpad/lead/need/desks_all.pkl', 'wb'))
print("signings", len(fa), "rows", len(rows), "errors", errs, f"{time.time()-t0:.0f}s", flush=True)
