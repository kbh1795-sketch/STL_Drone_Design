"""Re-score the model side of recorded PX4 SITL runs after a model change (the flights themselves are unchanged).
The model prediction is recomputed for each run's draw, adding the flight-control overhead from missions.json."""
import glob, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "engine"))
import engine as E
cat, M = E.load_catalog(), E.load_missions(); C = M["common"]; ov = C.get("flight_control_overhead", 0.0)
for f in sorted(glob.glob(os.path.join(HERE, "results", "*.json"))):
    if os.path.basename(f) == "summary.json": continue
    r = json.load(open(f)); m = M["missions"][r["mission"]]
    cfg = dict(zip(("motor", "prop", "battery"), r["config"].split("+")), id=r["config"])
    tm = E.timing(m, C); dt = 1.0; S = E.spec(m, C)
    bp = E.simulate(cfg, m, cat, C, r["capacity_factor"], r["wind_mps"], r["wind_dir_rad"], r["power_factor"] + ov)
    tg, mx, my, ms = E.sample(bp, dt, tm["H"])
    pr = E.predicates(m, C, mx[None], my[None], ms[None])
    r.update(rob_model={k: float(E.robustness(v, pr, dt)[0, 0]) for k, v in S.items()},
             energy_Wh_model=float(bp[3][-1] / 3600), min_soc_model=float(ms.min()), t_end_model=float(bp[0][-1]),
             t_arrive_model=float(bp[0][1]), model_overhead=ov,
             trace_model=dict(t=tg[::10].tolist(), x=mx[::10].round(1).tolist(), y=my[::10].round(1).tolist(), soc=ms[::10].round(4).tolist()))
    json.dump(r, open(f, "w"))
print("rescored with overhead", ov)
