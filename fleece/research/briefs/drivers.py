"""Who drives the key reason? For each qualifying trade: the man (or the roster fit) carrying the biggest share
of the first key input's effect, and whether he is the 'main man' (biggest |value|) of his side."""
import sys, collections
sys.path.insert(0, '/home/user/NYC-Bars/fleece')
from pipeline import pool as P
pl = [d for d in P.load() if d.kind == 'trade' and d.ok]
C = collections.Counter(); share = []; byf = collections.defaultdict(collections.Counter)
for d in pl:
    g = d.grade; f = g.key[0]; part = g.parts[f]; dl = g.deltas[f]
    items = [('gets', i, x) for i, x in enumerate(part['gets'])] + [('gives', i, x) for i, x in enumerate(part['gives'])] + [('fit', 0, part['fit'])]
    same = [it for it in items if it[2] * dl > 0]
    if not same: C['none']+=1; continue
    top = max(same, key=lambda it: abs(it[2]))
    sh = abs(top[2]) / sum(abs(it[2]) for it in same); share.append(sh)
    if top[0] == 'fit': who = 'fit'
    else:
        side = getattr(g, top[0]); main = max(range(len(side)), key=lambda i: abs(side[i].value))
        who = ('main man' if top[1] == main else 'another man') + (' (only one on his side)' if len(side) == 1 else '')
    C[who] += 1; byf[f][who] += 1
import numpy as np
print(dict(C)); print('share of the effect carried by the top man: median %.2f, under 60%%: %d of %d' % (np.median(share), sum(s < 0.6 for s in share), len(share)))
for f, c in byf.items(): print(' ', f, dict(c))
