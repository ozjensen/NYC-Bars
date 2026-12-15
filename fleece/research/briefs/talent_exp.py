"""Experiment: other ways to switch 'talent' off in a trade, and what each does to the key reason.
V1 = as built (average regular of his kind, own playing time).
V2 = every big leaguer in the deal is the same player: the deal's average full-season projection, each on his own age path.
V3 = every big leaguer is a league-average regular (2.2 WAR a full season whatever his kind), own age path.
V4 = V2 when both sides hold a big leaguer, else V3."""
import sys, json, pickle, collections
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
import numpy as np
from pipeline import pool as P, grade as G, fit, context
consts = fit.load_constants() if hasattr(fit, 'load_constants') else json.load(open('/home/user/NYC-Bars/fleece/pipeline/constants.json'))
pl = [d for d in P.load() if d.kind == 'trade' and d.ok]
print(len(pl), 'qualifying trades')
VN = ['Do it', 'Lean yes', 'Lean no', 'Walk away']
DISC = G.DISCOUNT

def neutral_value(av, L, consts):
    st, ctrl = av.state, av.ctrl
    n = len(av.proj)
    ordp = G.ordinary_projection(st, n, consts)
    frac = st.frac_played if st.in_season else 0.0
    full0 = ordp[0] / (1.0 - frac) if frac < 1 and ordp[0] > 1e-9 else None
    if full0 is None or full0 < 1e-6:
        proj = list(av.proj)
    else:
        proj = [L * x / full0 for x in ordp]
    cost = G._costs(st, ctrl, proj, consts)
    return sum((DISC ** k) * (proj[k] * av.mult[k] - cost[k]) for k in range(n))

def full_first(av):
    st = av.state
    frac = st.frac_played if st.in_season else 0.0
    return av.proj[0] / (1.0 - frac) if frac < 0.95 else av.proj[0]

def talent_net(d, variant):
    g = d.grade
    tr = d.source
    club = g.club if not isinstance(g.club, dict) else None
    mlb = [a for a in g.gets + g.gives if a.kind == 'mlb']
    both = any(a.kind == 'mlb' for a in g.gets) and any(a.kind == 'mlb' for a in g.gives)
    if variant == 'V2' or (variant == 'V4' and both):
        L = float(np.mean([full_first(a) for a in mlb])) if mlb else 0.0
    else:
        L = 2.2
    tot = 0.0
    memo = G._Memo()
    for sign, side in ((1, g.gets), (-1, g.gives)):
        for a in side:
            if a.kind == 'mlb':
                v = neutral_value(a, L, consts)
            elif a.kind == 'minor':
                v = G.value_asset(a.asset, g.date, CL[d.id], consts, frozenset({'talent'}), memo).value
            else:
                v = a.value
            tot += sign * v
    return tot + g.fit

CL = {}
def stats(variant):
    first = collections.Counter(); against = 0; hinge = 0; cross = 0; out = {}
    for d in pl:
        g = d.grade
        deltas = dict(g.deltas)
        if variant != 'V1':
            if d.id not in CL: CL[d.id] = context.club(g.team, g.date, consts)
            deltas['talent'] = float(g.net - talent_net(d, variant))
        spread = g.extra['spread']
        what_if = {f: G.verdict_from(g.net - dv, spread, consts, 'trade') for f, dv in deltas.items()}
        keys = G.key_factors(deltas, g.verdict, what_if)
        k = keys[0]; first[k] += 1
        sup = deltas[k] > 0 if g.verdict <= 1 else deltas[k] < 0
        against += (not sup); hinge += (what_if[k] != g.verdict); cross += ((what_if[k] <= 1) != (g.verdict <= 1))
        out[d.id] = (keys, deltas, what_if)
    n = len(pl)
    print(f"{variant}: first key {dict(first.most_common())} | against verdict {against} ({against/n:.0%}) | key is a hinge {hinge} ({hinge/n:.0%}) | crosses yes/no {cross}")
    return out
res = {v: stats(v) for v in ('V1', 'V2', 'V3', 'V4')}
pickle.dump(res, open('/tmp/claude-0/s/458394714326/scratchpad/lead/talent_exp.pkl', 'wb'))
for i in sys.argv[1:]:
    for v in ('V1', 'V2', 'V3', 'V4'):
        keys, deltas, wi = res[v][i]
        g = [d for d in pl if d.id == i][0].grade
        print(i, v, 'verdict', VN[g.verdict], 'key', keys, 'talent delta %+.2f -> %s' % (deltas['talent'], VN[wi['talent']]))
