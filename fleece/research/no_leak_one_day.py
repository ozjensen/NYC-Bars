"""Reproduce the single no-future-data mismatch (T63112-OAK, 1999-07-23) and print exactly what on the card changed."""
import json, os, sys
root = sys.argv[1]
sys.path.insert(0, root); sys.path.insert(0, os.path.join(root, "tests"))
os.environ["FLEECED_LEAK_FULL"] = "1"
import pandas as pd
import test_no_leak as T
from pipeline import fit, pool, players
consts = fit.load()
day = pd.Timestamp("1999-07-23")
ds = [d for d in pool.load() if d.ok and d.date == day and d.grade.club.in_season]
print("decisions that day:", [d.id for d in ds])
world = T.World()
before = []
for d in ds:
    g = T._regrade(d, consts)
    before.append(json.loads(T._as_question(d, g, consts)))
keep, movers = set(), {}
book = players.book()
for d in ds:
    for a in d.source.assets:
        if a.pid and a.kind == "mlb":
            done, _clean = book.split_at_move(a.pid, d.date, a.from_team, a.to_team)
            keep.update((a.pid, int(s.stint)) for s in done)
            movers[a.pid] = a.from_team
world.wreck(day, 1999, True, keep, movers, None)
def walk(a, b, path=""):
    if type(a) != type(b):
        print("DIFF", path, "|", json.dumps(a)[:300], "=>", json.dumps(b)[:300]); return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                print("DIFF", path + "/" + k, "|", json.dumps(a.get(k))[:300], "=>", json.dumps(b.get(k))[:300])
            else:
                walk(a[k], b[k], path + "/" + k)
    elif isinstance(a, list):
        if len(a) != len(b):
            print("DIFF", path, "(length)", "|", json.dumps(a)[:500], "=>", json.dumps(b)[:500]); return
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]")
    elif a != b:
        print("DIFF", path, "|", json.dumps(a)[:300], "=>", json.dumps(b)[:300])
try:
    for d, q in zip(ds, before):
        g2 = T._regrade(d, consts, wrecked=True)
        q2 = json.loads(T._as_question(d, g2, consts))
        print("==", d.id, "same" if q == q2 else "CHANGED")
        walk(q, q2)
        for a in d.source.assets:
            print("   asset", a.kind, a.pid, a.from_team, "->", a.to_team, getattr(a, "name", ""))
finally:
    world.restore()
