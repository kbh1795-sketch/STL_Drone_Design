"""Collect the PX4 SITL comparison flights (sitl/results/A_*.json) into a small table for the program.
usage: python desktop/make_px4_cases.py  ->  desktop/px4_cases.json"""
import glob, json, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WIND = {"calm": "무풍", "cross8": "옆바람 8", "head5": "맞바람 5", "head8": "맞바람 8", "tail5": "뒷바람 5", "tail8": "뒷바람 8"}
out = {}
for p in sorted(glob.glob(os.path.join(ROOT, "sitl", "results", "A_*.json"))):
    _, mk, kind, wind = os.path.basename(p)[:-5].split("_")
    r = json.load(open(p))
    out.setdefault(mk, []).append(dict(
        kind="추천" if kind == "pass" else "경계", config=r["config"], wind=WIND.get(wind, wind), takeoff_kg=r["takeoff_kg"],
        rob_model=r["rob_model"]["spec"], rob_px4=r["rob_sitl"]["spec"],
        energy_model=r["energy_Wh_model"], energy_px4=r["energy_Wh_sitl"]))
json.dump(out, open(os.path.join(ROOT, "desktop", "px4_cases.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: len(v) for k, v in out.items()})
