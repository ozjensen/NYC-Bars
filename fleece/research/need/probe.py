"""Why is roster need small even at a club that is full at the position? Print the most extreme what-if desks."""
import sys, pickle
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from pipeline import pool, fit, grade
consts = fit.load(); P = {d.id: d for d in pool.load()}
rows = pickle.load(open('/tmp/claude-0/s/458394714326/scratchpad/lead/need/desks_rows.pkl', 'rb'))
rows.sort(key=lambda r: r["need"])
for r in rows[:6] + rows[-3:]:
    d = P[r["id"]]; deal = dict(d.source); deal["team"] = r["team"]
    g = grade.grade_fa(deal, consts)
    av = g.gets[0]; st = av.state
    print(f"\n{r['id']} {st.name} ({st.pos}, {st.age}) signed {d.date.date()} with {r['real_team']}; desk {r['team']}: need {r['need']:+.2f}, race {r['race']:+.2f}, net {g.net:+.2f} verdict {g.verdict} (real club net {r['real_net']:+.2f} verdict {r['real_verdict']})")
    print("   projection by season:", [round(float(x), 2) for x in av.proj], "| fit", round(float(g.fit), 2), "typical", round(float(g.fit_typical), 2))
    n = g.need or {}
    print("   need story:", {k: (v if not isinstance(v, (list, dict)) else str(v)[:260]) for k, v in n.items()})
