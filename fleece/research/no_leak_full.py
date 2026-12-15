"""The full no-future-data test, cut into pieces that each fit a two-hour limit and can be picked up again.

tests/test_no_leak.py regrades a sample of decision days in a world whose future has been destroyed. This
runs the same check (the test's own helpers) on EVERY decision day in the question pool. Measured on
15 December 2026: 1,076 decision days at about 12 seconds each, so about 3.6 hours on one core; three
pieces side by side finish in about 75 minutes.

Usage (from the project folder, one command per piece, side by side):
    python research/no_leak_full.py . <log folder> <piece k> <pieces n> [seconds to run]
Each line of a log is one decision day: how many decisions were regraded and any whose grade or card
changed. Days already in any log in the folder are skipped, so a stopped run is simply started again.
A clean run has "failures": [] on every line and as many lines as there are decision days."""
import glob, json, os, sys, time
root, logdir, k, n = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
limit = float(sys.argv[5]) if len(sys.argv) > 5 else 1e12
sys.path.insert(0, root)
sys.path.insert(0, os.path.join(root, "tests"))
os.environ["FLEECED_LEAK_FULL"] = "1"
import test_no_leak as T
from pipeline import fit, pool, seasons

t0 = time.time()
off, ins = {}, {}
for d in pool.load():
    if not d.ok:
        continue
    sp = seasons.locate(d.date)
    if d.grade.club.in_season:
        ins.setdefault(d.date, []).append(d)
    else:
        off.setdefault((sp.season, d.date), []).append(d)
groups = [("off", season, day) for (season, day) in sorted(off)] + [("ins", day.year, day) for day in sorted(ins)]
done = set()
for path in glob.glob(os.path.join(logdir, "*.jsonl")):
    for line in open(path):
        r = json.loads(line)
        done.add((r["kind"], r["season"], r["day"]))
mine = [g for i, g in enumerate(groups) if i % n == k and (g[0], g[1], str(g[2].date())) not in done]
print(f"piece {k} of {n}: {len(groups)} decision days in all, {len(mine)} left for this piece", flush=True)
consts = fit.load()
world = T.World()
print(f"ready after {time.time() - t0:.0f}s", flush=True)
out = open(os.path.join(logdir, f"piece_{k}_of_{n}.jsonl"), "a")
for kind, season, day in mine:
    if time.time() - t0 > limit:
        break
    t1 = time.time()
    if kind == "off":
        decisions = off[(season, day)]
        fails = T._run_group(world, decisions, day, season, False, consts, T._move_pids(decisions))
    else:
        decisions = ins[day]
        fails = T._run_group(world, decisions, day, day.year, True, consts)
    out.write(json.dumps({"kind": kind, "season": int(season), "day": str(day.date()), "decisions": len(decisions),
                          "failures": fails, "seconds": round(time.time() - t1, 1)}) + "\n")
    out.flush()
print(f"stopped after {time.time() - t0:.0f}s", flush=True)
