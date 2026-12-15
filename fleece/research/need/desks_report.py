"""Read the full what-if-desks run and count, at several weights on roster need, how many free agents have a desk
where the club's roster (or its place in the race) decides the call."""
import sys, pickle
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from collections import defaultdict, Counter
from pipeline import fit, grade
consts = fit.load()
rows = pickle.load(open('/tmp/claude-0/s/458394714326/scratchpad/lead/need/desks_all.pkl', 'rb'))
by = defaultdict(list)
for r in rows: by[r["id"]].append(r)
print("free agents:", len(by), "| desks graded:", sum(1 for r in rows if not r["real"]), "| real clubs:", sum(1 for r in rows if r["real"]))
def regrade(r, w):
    need = r["deltas"]["need"]
    net = r["net"] + (w - 1) * need
    deltas = dict(r["deltas"]); deltas["need"] = w * need
    v = grade.verdict_from(net, r["scale"], consts, "fa")
    wi = {f: grade.verdict_from(net - dl, r["scale"], consts, "fa") for f, dl in deltas.items()}
    keys = grade.key_factors(deltas, v, wi)
    return v, wi, keys
for w in (1, 1.43, 2, 3):
    R = [(r, *regrade(r, w)) for r in rows]
    real = [x for x in R if x[0]["real"]]; other = [x for x in R if not x[0]["real"]]
    def n_sign(pred, pool=other):
        return len({x[0]["id"] for x in pool if pred(x)})
    yes = lambda v: v < 2
    print(f"\n=== roster need counted x{w} ===")
    print("  REAL clubs: need first key %d, accepted key %d, changes the call %d, flips yes/no %d of %d" % (
        sum(1 for r, v, wi, k in real if k[0] == "need"), sum(1 for r, v, wi, k in real if "need" in k),
        sum(1 for r, v, wi, k in real if wi["need"] != v), sum(1 for r, v, wi, k in real if yes(wi["need"]) != yes(v)), len(real)))
    print("  OTHER desks (%d): need first key %d, accepted key %d, changes the call %d, flips yes/no %d" % (
        len(other), sum(1 for r, v, wi, k in other if k[0] == "need"), sum(1 for r, v, wi, k in other if "need" in k),
        sum(1 for r, v, wi, k in other if wi["need"] != v), sum(1 for r, v, wi, k in other if yes(wi["need"]) != yes(v))))
    print("  free agents with SOME other desk where: need is the first key %d | an accepted key %d | changes the call %d | flips yes/no %d   (same, story may be told: first key %d, flips %d)" % (
        n_sign(lambda x: x[3][0] == "need"), n_sign(lambda x: "need" in x[3]), n_sign(lambda x: x[2]["need"] != x[1]),
        n_sign(lambda x: yes(x[2]["need"]) != yes(x[1])),
        n_sign(lambda x: x[3][0] == "need" and x[0]["story"]), n_sign(lambda x: yes(x[2]["need"]) != yes(x[1]) and x[0]["story"])))
    if w == 1:
        print("  free agents with SOME other desk where the race: is the first key %d | changes the call %d | flips yes/no %d" % (
            n_sign(lambda x: x[3][0] == "race"), n_sign(lambda x: x[2]["race"] != x[1]), n_sign(lambda x: yes(x[2]["race"]) != yes(x[1]))))
        print("  REAL clubs: race first key %d, changes the call %d, flips yes/no %d" % (
            sum(1 for r, v, wi, k in real if k[0] == "race"), sum(1 for r, v, wi, k in real if wi["race"] != v), sum(1 for r, v, wi, k in real if yes(wi["race"]) != yes(v))))
        rv = {x[0]["id"]: x[1] for x in real}
        print("  other desks whose sharp call differs from the real club's: %d (%.0f%%), across yes/no: %d (%.0f%%)" % (
            sum(1 for x in other if x[1] != rv[x[0]["id"]]), 100 * sum(1 for x in other if x[1] != rv[x[0]["id"]]) / len(other),
            sum(1 for x in other if yes(x[1]) != yes(rv[x[0]["id"]])), 100 * sum(1 for x in other if yes(x[1]) != yes(rv[x[0]["id"]])) / len(other)))
        split = []
        for i, v in by.items():
            o = [x for x in other if x[0]["id"] == i] if False else None
        per = defaultdict(list)
        for x in other: per[x[0]["id"]].append(yes(x[1]))
        print("  free agents on whom the desks disagree (20%% to 80%% say yes): %d of %d" % (sum(1 for v in per.values() if .2 <= sum(v) / len(v) <= .8), len(per)))
        nd = sorted(x[0]["deltas"]["need"] for x in other)
        q = lambda p: nd[int(p * (len(nd) - 1))]
        print("  size of the need effect at other desks, wins: 1 in 20 below %.2f, 1 in 10 below %.2f, median %.2f, 1 in 10 above %.2f, lowest %.2f, highest %.2f" % (q(.05), q(.1), q(.5), q(.9), nd[0], nd[-1]))
        slots = Counter(x[0]["slot"] for x in other if x[2]["need"] != x[1])
        print("  where the newcomer lands on desks where need changes the call:", slots.most_common(6))
        pos = Counter(x[0]["pos"] for x in other if x[2]["need"] != x[1])
        print("  his position on those desks:", pos.most_common(12))
