"""What if roster need counted w times its measured size? An estimate on the qualifying trades and signings:
the need effect is multiplied, the call, the what-ifs and the key reason are recomputed with the grade's own rules."""
import sys
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from collections import Counter
from pipeline import pool, fit, grade
consts = fit.load(); P = pool.load()
for kind in ("trade", "fa"):
    ds = [d for d in P if d.ok and d.kind == kind]
    print(f"\n{kind}: {len(ds)} qualifying")
    import statistics
    nd = sorted(abs(d.grade.deltas["need"]) for d in ds)
    print("  size of the need effect as measured, in wins: median %.2f, 9 in 10 under %.2f, biggest %.2f" % (nd[len(nd)//2], nd[int(.9*len(nd))], nd[-1]))
    for w in (1, 1.43, 2, 3, 5, 8):
        first = Counter(); changed = 0; flipped = 0; hinge = 0; anykey = 0
        for d in ds:
            g = d.grade
            spread = g.extra.get("spread", g.scale) if kind == "trade" else g.scale
            need = g.deltas["need"]
            net = g.net + (w - 1) * need
            deltas = dict(g.deltas); deltas["need"] = w * need
            verdict = grade.verdict_from(net, spread, consts, kind)
            what_if = {f: grade.verdict_from(net - dl, spread, consts, kind) for f, dl in deltas.items()}
            keys = grade.key_factors(deltas, verdict, what_if)
            first[keys[0]] += 1
            anykey += "need" in keys
            changed += verdict != g.verdict
            flipped += (verdict < 2) != (g.verdict < 2)
            hinge += what_if["need"] != verdict
        print(f"  need x{w}: need is the first key in {first['need']}, an accepted key in {anykey}, changes the call when switched off in {hinge}; "
              f"sharp call differs from today's in {changed} (yes/no flips {flipped})")
