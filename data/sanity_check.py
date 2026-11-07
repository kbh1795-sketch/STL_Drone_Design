# Sanity check only: deterministic hover estimate by linear interpolation of bench data.
import csv, itertools, numpy as np
rd=lambda f: list(csv.DictReader(open(f)))
td=[r for r in rd("propulsion_test_data.csv") if r["status"]=="real"]
M={r["motor"]:r for r in rd("motors.csv")}; P={r["prop"]:r for r in rd("props.csv")}
B=rd("batteries.csv"); other=sum(float(r["mass_g"]) for r in rd("other_masses.csv") if r["item"]!="eoir_gimbal")
combos=sorted({(r["motor"],r["prop"]) for r in td}); n=0; ok=[]
for (m,p),b in itertools.product(combos,B):
    n+=1
    rows=sorted([r for r in td if r["motor"]==m and r["prop"]==p],key=lambda r:float(r["thrust_g"]))
    T=np.array([float(r["thrust_g"]) for r in rows]); W=np.array([float(r["power_W"]) for r in rows])
    tow=4*(float(M[m]["mass_g"])+float(P[p]["mass_g_each"]))+float(b["mass_g"])+other
    tw=4*T.max()/tow; th=tow/4
    if tw<2 or th<T.min(): continue   # need T/W>=2 and hover inside tested range
    Ph=4*np.interp(th,T,W); t=0.8*float(b["energy_Wh"])/Ph*60
    ok.append((round(t,1),m,p,b["battery"],round(tow),round(tw,2)))
print(f"{n} configs, {len(ok)} pass T/W>=2 with hover inside bench range")
for x in sorted(ok,reverse=True)[:6]: print(x)
