"""Full SMC run for all missions x all configurations (paper numbers).

Statistical guarantee: with N = ceil(ln(2/delta) / (2 eps^2)) independent replications,
P(|p_hat - p| > eps) <= delta  (Hoeffding / Okamoto bound, distribution-free).
All configurations of a mission share the same random draws (common random numbers),
so differences between configurations are not caused by different weather/battery luck.
"""
import json, os, sys, time
from multiprocessing import Pool
import numpy as np
import engine as E

EPS, DELTA, DT = 0.01, 0.01, 1.0
STREAM = 20261104          # fixed replication stream -> exactly reproducible
OUT = os.path.join(os.path.dirname(__file__), "..", "results")

_G = {}
def _init(mk):
    cat, M = E.load_catalog(), E.load_missions(); C = M["common"]; m = M["missions"][mk]
    N = E.hoeffding_n(EPS, DELTA)
    D = E.draws(N, C, np.random.default_rng([STREAM, list(M["missions"]).index(mk)]))
    _G.update(cat=cat, C=C, m=m, D=D, N=N, S=E.spec(m, C))

def _one(cfg):
    cat, C, m, D, N, S = (_G[k] for k in ("cat", "C", "m", "D", "N", "S"))
    sat = {k: 0 for k in S}; minsoc = []
    for b in range(0, N, 500):
        idx = list(range(b, min(N, b + 500)))
        rob, _, ms = E.evaluate(cfg, m, cat, C, D, DT, idx=idx)
        for k in S: sat[k] += int((rob[k] > 0).sum())
        minsoc.append(ms)
    ms = np.concatenate(minsoc)
    return cfg["id"], {k: sat[k] / N for k in S}, float(np.percentile(ms, 5)), float(np.percentile(ms, 50))

def main():
    cat, M = E.load_catalog(), E.load_missions()
    C = M["common"]
    N = E.hoeffding_n(EPS, DELTA)
    os.makedirs(OUT, exist_ok=True)
    if "MISSION_FILE" not in os.environ: json.dump(E.catalog_json(cat), open(os.path.join(OUT, "catalog.json"), "w"))
    res = dict(eps=EPS, delta=DELTA, N=N, dt=DT, missions={})
    for mk, m in M["missions"].items():
        t0 = time.time()
        S = E.spec(m, C)
        out = dict(timing=E.timing(m, C), spec={k: E.spec_text(v) for k, v in S.items()}, configs=[])
        rows = []
        for cfg in E.configs(cat):
            ok, why, info = E.screen(cfg, m, cat, C)
            rows.append(dict(cfg, screen_ok=ok, screen_reason=why, **{k: round(v, 3) for k, v in info.items()}))
        todo = [dict(motor=r["motor"], prop=r["prop"], battery=r["battery"], id=r["id"]) for r in rows if r["screen_ok"]]
        with Pool(os.cpu_count(), initializer=_init, initargs=(mk,)) as pool:
            got = {i: (p, a, b) for i, p, a, b in pool.imap_unordered(_one, todo)}
        for r in rows:
            if r["id"] in got:
                r["p"], r["min_soc_p05"], r["min_soc_p50"] = got[r["id"]]
            out["configs"].append(r)
        out["configs"].sort(key=lambda r: (-(r.get("p", {}).get("spec", -1)), r["takeoff_g"]))
        res["missions"][mk] = out
        print(mk, f"{time.time()-t0:.0f}s", [(r["id"], round(r["p"]["spec"], 4)) for r in out["configs"][:3]], flush=True)
    name = "results.json" if os.environ.get("MISSION_FILE", "missions.json") == "missions.json" else "results_" + os.path.splitext(os.environ["MISSION_FILE"])[0] + ".json"
    json.dump(res, open(os.path.join(OUT, name), "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
