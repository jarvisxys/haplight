"""D08 pilot evaluation (pilot_metric.md): applies the fixed rules to the five conditions."""
import pandas as pd, sys
R = sys.argv[1]
base = pd.read_csv(f"{R}/eta0/episodes.csv")
key = ["scenario","seed","driver"]
b = base[key+["tp","unserved_end","att","att_ins","deadlock"]].rename(columns=lambda c: c if c in key else c+"_0")
print("eta0: deadlocks", int(base.deadlock.sum()), "unserved_end>0", int((base.unserved_end>0).sum()), "n", len(base))
print("eta0 median g by scen/driver:"); base["g"]=(base.att_ins-base.att)/base.att
print(base.groupby(["scenario","driver"]).g.median().round(4).to_string())
rows=[]
for c in ["syn_eta0.6","syn_eta1.0","yolo_eta0.6","yolo_eta1.0"]:
    d = pd.read_csv(f"{R}/{c}/episodes.csv").merge(b, on=key)
    d["g"] = (d.att_ins-d.att)/d.att
    d["stranded"] = ((d.unserved_end>0)&(d.unserved_end_0==0)) | (d.tp < 0.95*d.tp_0)
    for (s,dr),x in d.groupby(["scenario","driver"]):
        rows.append(dict(cond=c,scen=s,driver=dr,n=len(x),stranded=int(x.stranded.sum()),dead=int(x.deadlock.sum()),
            g_med=x.g.median(),g_max=x.g.max(),unserved=x.unserved_end.mean(),tp_rel=(x.tp/x.tp_0).median(),
            att_rel=(x.att/x.att_0).median(),attins_rel=(x.att_ins/x.att_ins_0).median()))
t=pd.DataFrame(rows)
pd.set_option("display.width",200)
print(t.round(4).to_string(index=False))
A = (t.stranded.sum()==0) and (t.dead.sum()==0) and (t.g_med<=0.02).all()
print("OUTCOME", "A" if A else "B", "| stranded", t.stranded.sum(), "deadlocks", t.dead.sum(), "cells g>0.02", int((t.g_med>0.02).sum()))
