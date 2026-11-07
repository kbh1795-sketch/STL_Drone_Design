"""Run the PX4 SITL validation set.

Part A (deterministic matrix): for each mission, two configurations chosen from the SMC results
  - "pass":     lightest configuration whose lower confidence bound P(spec) - eps is >= 0.95
  - "marginal": configuration whose P(spec) is closest to 0.5 (none when all configurations pass)
  flown in 4 wind cases (calm, 8 m/s headwind / tailwind on the outbound leg, 8 m/s crosswind),
  plus 5 m/s head/tail wind for recon (the wind at which the time clauses separate its two configurations),
  nominal battery and no installation loss.
Part B (calibration experiment, not a paper mission): the 20-minute hover flight profile in
  engine/calibration_flight.json, its "marginal" configuration flown on the first N draws of the
  common-random-number stream; used to measure the flight-control overhead (5%) and validate it.
  Output goes to sitl/results_calibration/.

usage: python3 run_matrix.py A|B [N] [speed]
"""
import json, os, sys, math, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
import engine as E
OUT = os.path.join(HERE, "results"); os.makedirs(OUT, exist_ok=True)
R = json.load(open(os.path.join(HERE, "..", "results", "results.json")))

def pick(mk):
    ev = [c for c in R["missions"][mk]["configs"] if "p" in c]
    good = sorted([c for c in ev if c["p"]["spec"] - R["eps"] >= 0.95], key=lambda c: c["takeoff_g"])   # lower confidence bound >= 0.95
    marg = sorted([c for c in ev if c["p"]["spec"] < 0.95], key=lambda c: (abs(c["p"]["spec"] - 0.5), c["takeoff_g"]))
    return {"pass": good[0]["id"] if good else None, "marginal": marg[0]["id"] if marg else None}   # no marginal if every config passes

WINDS = {"calm": (0.0, 0.0), "head8": (8.0, math.pi), "tail8": (8.0, 0.0), "cross8": (8.0, math.pi / 2)}
WINDS_EXTRA = {"recon": {"head5": (5.0, math.pi), "tail5": (5.0, 0.0)}}

def run(mk, cid, w, wd, out, speed, cap=1.0, pf=1.0):
    if os.path.exists(out): return
    cmd = [sys.executable, os.path.join(HERE, "run_case.py"), mk, cid, str(w), str(wd), out, str(speed), str(cap), str(pf)]
    for attempt in range(2):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if os.path.exists(out): print("done", os.path.basename(out), flush=True); return
        print("retry", os.path.basename(out), r.stdout[-300:], r.stderr[-300:], flush=True)

if __name__ == "__main__":
    part = sys.argv[1]; speed = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    if part == "A":
        for mk in R["missions"]:
            for role, cid in pick(mk).items():
                if cid is None: continue
                for wn, (w, wd) in {**WINDS, **WINDS_EXTRA.get(mk, {})}.items():
                    run(mk, cid, w, wd, os.path.join(OUT, f"A_{mk}_{role}_{wn}.json"), speed)
    else:
        os.environ["MISSION_FILE"] = "calibration_flight.json"          # inherited by run_case.py
        R = json.load(open(os.path.join(HERE, "..", "results", "results_calibration_flight.json")))
        OUT = os.path.join(HERE, "results_calibration"); os.makedirs(OUT, exist_ok=True)
        N = int(sys.argv[2]); mk = "recon"; cid = pick(mk)["marginal"]
        M = E.load_missions(); C = M["common"]
        D = E.draws(R["N"], C, np.random.default_rng([20261104, list(M["missions"]).index(mk)]))
        for i in range(N):
            run(mk, cid, D["wind_speed"][i], D["wind_dir"][i], os.path.join(OUT, f"B_{mk}_{i:03d}.json"), speed,
                D["capacity_factor"][i], D["power_factor"][i] - C.get("flight_control_overhead", 0.0))   # PX4 flies with installation loss only
