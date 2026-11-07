"""Inline engine + data into a single self-contained page: app/index.html"""
import json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "engine"))
import engine as E

cat = E.catalog_json(E.load_catalog())
missions = json.load(open(os.path.join(ROOT, "engine", "missions.json")))
data = dict(catalog=cat, missions=missions, ref={}, refN=0)
rp = os.path.join(ROOT, "results", "results.json")
if os.path.exists(rp):
    R = json.load(open(rp))
    data["refN"] = R["N"]
    data["ref"] = {mk: {c["id"]: c["p"]["spec"] for c in M["configs"] if "p" in c} for mk, M in R["missions"].items()}
import glob
sd = os.path.join(ROOT, "sitl", "results")
A = []
for f in sorted(glob.glob(os.path.join(sd, "A_*.json"))):
    r = json.load(open(f)); _, mk, role, wind = os.path.basename(f)[:-5].split("_")
    A.append({k: v for k, v in r.items() if not k.startswith("trace")} | dict(role=role, wind=wind))
B = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(ROOT, "sitl", "results_calibration", "B_*.json")))]   # calibration experiment
data["sitl"] = dict(A=A)
if B:
    de = [100 * (r["energy_Wh_sitl"] - r["energy_Wh_model"]) / r["energy_Wh_model"] for r in B]
    data["sitl"]["B"] = dict(n=len(B), agree=sum((r["rob_model"]["spec"] > 0) == (r["rob_sitl"]["spec"] > 0) for r in B),
                             p_sitl=sum(r["rob_sitl"]["spec"] > 0 for r in B) / len(B), p_model=sum(r["rob_model"]["spec"] > 0 for r in B) / len(B),
                             de_mean=sum(de) / len(de), de_min=min(de), de_max=max(de))
src = open(os.path.join(ROOT, "app", "src.html")).read()
src = src.replace("/*__ENGINE__*/", open(os.path.join(ROOT, "engine", "engine.js")).read())
src = src.replace("/*__DATA__*/", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
open(os.path.join(ROOT, "app", "index.html"), "w").write(src)
print("app/index.html", len(src) // 1024, "KB", "| reference results:", bool(data["ref"]))
