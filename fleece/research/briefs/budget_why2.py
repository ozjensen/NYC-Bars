import sys; sys.path.insert(0,'/home/user/NYC-Bars/fleece')
from collections import Counter
from pipeline import pool, fit, days, words
consts=fit.load(); P=pool.load()
fam=days._famous_keys()
for kind in ("trade","fa"):
    c=Counter(); memo=[]; prose=[]; rev=[]; n=0; nmen=Counter()
    ds=[d for d in P if d.ok and d.kind==kind]
    for pos,d in enumerate(ds):
        it=days.Item(d,consts,fam,pos)
        if not it.right or it.twin or it.claim: continue
        n+=1
        why=[]
        if it.words>days.PROSE_MAX-2: why.append('prose'); prose.append(it.words)
        if not (it.extra_ok or it.ok): why.append('reveal'); rev.append(it.reveal_words)
        if it.memo_words>days.MEMO_MAX: why.append('memo'); memo.append(it.memo_words)
        c[tuple(why)]+=1
        if why:
            g=d.grade; nmen[len(g.gets)+len(g.gives)]+=1
    print(kind, n, dict(c))
    print("  men in the left-out deals:", sorted(nmen.items()))
    for nm,v in (("prose",prose),("reveal",rev),("memo",memo)):
        if v:
            v.sort(); print("  ",nm,"n",len(v),"over by: median",v[len(v)//2]-{"prose":118,"reveal":90,"memo":160}[nm],"max",v[-1]-{"prose":118,"reveal":90,"memo":160}[nm], "within 10:",sum(1 for x in v if x-{"prose":118,"reveal":90,"memo":160}[nm]<=10),"within 25:",sum(1 for x in v if x-{"prose":118,"reveal":90,"memo":160}[nm]<=25))
