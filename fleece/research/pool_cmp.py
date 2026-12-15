"""Compare two pools of graded decisions: which decisions qualify, each verdict, net, key reasons, and every
card position. Usage: python pool_cmp.py <project root> <old pool.pkl> <new pool.pkl>"""
import pickle, sys
sys.path.insert(0, sys.argv[1])
from pipeline import pool  # noqa: F401  (classes for unpickling)
a = pickle.load(open(sys.argv[2], "rb")); b = pickle.load(open(sys.argv[3], "rb"))
A = {d.id: d for d in a}; B = {d.id: d for d in b}
print("decisions:", len(A), "->", len(B), "| ids only in one:", len(set(A) ^ set(B)))
ok_a = {i for i, d in A.items() if d.ok}; ok_b = {i for i, d in B.items() if d.ok}
print("qualifying:", len(ok_a), "->", len(ok_b), "| lost:", sorted(ok_a - ok_b)[:10], "| gained:", sorted(ok_b - ok_a)[:10])
def pos_list(g):
    out = []
    for side in ("gets", "gives"):
        for av in getattr(g, side, None) or []:
            st = getattr(av, "state", None)
            out.append((side, getattr(av.asset, "pid", None), getattr(st, "kind", None), getattr(st, "pos", None)))
    return out
nv = nn = nk = npos = nflag = 0; shown = 0
for i in sorted(set(A) & set(B)):
    x, y = A[i], B[i]
    if (x.grade is None) != (y.grade is None):
        print("grade appears/disappears", i); continue
    if list(x.why_not) != list(y.why_not):
        nflag += 1
    if x.grade is None:
        continue
    g, h = x.grade, y.grade
    dv = g.verdict != h.verdict; dn = abs(g.net - h.net) > 1e-9; dk = list(g.key) != list(h.key)
    dp = pos_list(g) != pos_list(h)
    nv += dv; nn += dn; nk += dk; npos += dp
    if (dv or dn or dk or dp) and shown < 40:
        shown += 1
        print(f"  {i} ok {x.ok}->{y.ok} verdict {g.verdict}->{h.verdict} net {g.net:.3f}->{h.net:.3f} key {g.key}->{h.key}")
        for p, q in zip(pos_list(g), pos_list(h)):
            if p != q: print("      card:", p, "->", q)
print(f"of {len(set(A) & set(B))} decisions: verdict changed {nv}, net changed {nn}, key changed {nk}, a card position or role changed {npos}, flags changed {nflag}")
