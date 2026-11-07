"""Cross-check: JS engine must reproduce Python robustness on identical random draws."""
import json, subprocess, sys, os
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "engine"))
import engine as E
cat, M = E.load_catalog(), E.load_missions(); C = M["common"]
DT, N = 2.0, 300
case = dict(catalog=E.catalog_json(cat), missions=M, dt=DT, cases=[])
for mk, m in M["missions"].items():
    D = E.draws(N, C, np.random.default_rng(7))
    cfgs = list(E.configs(cat))
    screens = {c["id"]: E.screen(c, m, cat, C)[0] for c in cfgs}
    ok = [c for c in cfgs if screens[c["id"]]]
    for cfg in ok[:2] + ok[-2:]:
        rob, _, ms = E.evaluate(cfg, m, cat, C, D, DT)
        case["cases"].append(dict(mission=mk, cfg=cfg, draws={k: v.tolist() for k, v in D.items()},
                                  rob={k: v.tolist() for k, v in rob.items()}, minsoc=ms.tolist()))
    case.setdefault("screens", {})[mk] = screens
json.dump(case, open("/tmp/cc.json", "w"))
r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "crosscheck.js"), "/tmp/cc.json"], capture_output=True, text=True)
print(r.stdout, r.stderr)
sys.exit(r.returncode)
