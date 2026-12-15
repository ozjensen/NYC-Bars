import sys; sys.path.insert(0,'/home/user/NYC-Bars/fleece')
from collections import Counter
from pipeline import pool, fit, days, explain
consts=fit.load(); P=pool.load()
ds={d.id:d for d in P if d.ok and d.kind=="trade"}
c=Counter(); shown=0
for did,d in ds.items():
    g=d.grade; D=explain.Deal(g,consts)
    for f in g.chips:
        name,text=explain.reason_for(D,f)
        if explain.about_right_man(g,name,f): continue
        # which right-man templates hold, and do they fit?
        cand=[]
        for n in explain._ordered(D,f):
            if n in explain.TRADE_ORDER.get(f,()):
                facts=explain.TEMPLATES[n].when(D)
                if facts:
                    t=explain._final(n,facts["text"]); cand.append((n,t,explain.fits(t)))
        if not cand: c["no right-man template holds"]+=1
        elif not any(x[2] for x in cand): c["holds but too wide for one line"]+=1
        else: c["other"]+=1
        if shown<12:
            shown+=1; print(did,f,"| used:",name,"|",text,"| right-man candidates:",cand[:2])
print(dict(c))

# again with the width rule switched off
explain.fits = lambda t: True
c2=Counter(); shown=0
for did,d in ds.items():
    g=d.grade; D=explain.Deal(g,consts)
    for f in g.chips:
        name,text=explain.reason_for(D,f)
        ok=explain.about_right_man(g,name,f)
        c2["right man" if ok else "still wrong man"]+=1
        if not ok and shown<10:
            shown+=1; F=explain.focus(g,f); p=F["pieces"][0]
            print("STILL", did, f, F["kind"], p.av.kind, "| used:", name, "|", text)
print("with no width limit:", dict(c2))
