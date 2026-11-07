"""Computation layer for the desktop program (no GUI code here).

Uses the reference engine (engine/engine.py) unchanged; only adds
  * rob0      : robustness at t = 0 only (same values as engine.robustness(...)[:, 0], faster)
  * run_config: SMC for one configuration (clause probabilities + 5th percentile of min SoC)
  * flights   : representative flights (median / 5th percentile / worst) of one configuration
"""
import copy, json, math, os, sys
import numpy as np

# ---------------------------------------------------------------- paths (source tree or PyInstaller bundle)
if getattr(sys, "frozen", False):
    ROOT = sys._MEIPASS
else:
    ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import engine as E  # noqa: E402
E.HERE = os.path.join(ROOT, "engine")
E.DATA = os.path.join(ROOT, "data")

STREAM = 20261104                        # common random numbers: [STREAM, mission index]
CLAUSES = [("reach", "도착"), ("hold", "체공"), ("return", "복귀"), ("reserve", "예비 전력"), ("spec", "전체 명세")]
REASON = {"thrust_to_weight": "추력 부족 (추력/중량 < 2)", "hover_outside_bench": "호버 추력이 시험 범위 밖"}
PRECISION = [  # label, eps, delta
    ("빠른 계산 (오차 ±0.05)", 0.05, 0.05),
    ("정밀 계산 (오차 ±0.02)", 0.02, 0.05),
    ("논문 기준 (오차 ±0.01, 신뢰 99%)", 0.01, 0.01),
]
THRESHOLD = 0.95


def load():
    return E.load_catalog(), E.load_missions()


def verdict(p, eps):
    if p - eps >= THRESHOLD: return "충족"
    if p >= THRESHOLD: return "판정 보류"
    return "미충족"


def label(cfg, cat):
    mo, kv = cfg["motor"].split("_")
    b = cat["batteries"][cfg["battery"]]
    ah = int(cfg["battery"].split("_")[2]) / 1000
    return f"{mo} {kv}", cfg["prop"].replace("P", "").replace("x", "×") + "″", f"{b['chem']} {ah:.1f} Ah"


# ---------------------------------------------------------------- faster robustness at t = 0
def rob0(tree, preds, dt):
    k = tree[0]
    if k == "pred": return preds[tree[1]][:, 0]
    if k == "and": return np.minimum.reduce([rob0(c, preds, dt) for c in tree[1]])
    lo, hi = int(math.ceil(tree[1] / dt - 1e-9)), int(math.floor(tree[2] / dt + 1e-9))
    child = E.robustness(tree[3], preds, dt)
    n = child.shape[-1]
    seg = child[:, min(lo, n - 1):min(hi, n - 1) + 1]          # past the end the signal holds its last value
    return seg.max(axis=1) if k == "F" else seg.min(axis=1)


def _signals(cfg, mission, cat, C, D, idx, dt=1.0):
    t_ = E.timing(mission, C)
    xs, ys, ss = [], [], []
    for i in idx:
        bp = E.simulate(cfg, mission, cat, C, D["capacity_factor"][i], D["wind_speed"][i], D["wind_dir"][i], D["power_factor"][i])
        tg, x, y, soc = E.sample(bp, dt, t_["H"])
        xs.append(x); ys.append(y); ss.append(soc)
    return tg, np.array(xs), np.array(ys), np.array(ss)


def draws(mission_key, M, N):
    C = M["common"]
    return E.draws(N, C, np.random.default_rng([STREAM, list(M["missions"]).index(mission_key)]))


def run_config(args):
    """(cfg, mission_key, cat, M, N) -> (id, {clause: p}, min SoC 5th percentile). Runs in a worker process."""
    cfg, mk, cat, M, N = args
    m, C = M["missions"][mk], M["common"]
    D = draws(mk, M, N)
    S = E.spec(m, C)
    sat = {k: 0 for k in S}; minsoc = []
    for b in range(0, N, 400):
        idx = range(b, min(N, b + 400))
        tg, x, y, soc = _signals(cfg, m, cat, C, D, idx)
        pr = E.predicates(m, C, x, y, soc)
        for k, tree in S.items():
            sat[k] += int((rob0(tree, pr, 1.0) > 0).sum())
        minsoc.append(soc.min(axis=1))
    return cfg["id"], {k: v / N for k, v in sat.items()}, float(np.percentile(np.concatenate(minsoc), 5))


def flights(cfg, mk, cat, M, N, progress=None):
    """Representative flights of one configuration on the same N draws: median, 5th percentile and worst robustness."""
    m, C = M["missions"][mk], M["common"]
    D = draws(mk, M, N)
    S = E.spec(m, C)
    rob = np.empty(N)
    for b in range(0, N, 400):
        idx = range(b, min(N, b + 400))
        tg, x, y, soc = _signals(cfg, m, cat, C, D, idx)
        rob[b:b + len(idx)] = rob0(S["spec"], E.predicates(m, C, x, y, soc), 1.0)
        if progress: progress(min(N, b + 400) / N)
    order = np.argsort(rob)
    picks = [("중앙값", order[N // 2]), ("하위 5%", order[int(0.05 * N)]), ("최악", order[0])]
    out = []
    for name, i in picks:
        tg, x, y, soc = _signals(cfg, m, cat, C, D, [i])
        out.append(dict(name=name, rob=float(rob[i]), t=tg, x=x[0], y=y[0], soc=soc[0],
                        wind=float(D["wind_speed"][i]), wind_dir=float(D["wind_dir"][i]), cap=float(D["capacity_factor"][i])))
    return out


# ---------------------------------------------------------------- stored results (paper run, PX4)
def _json(*parts):
    p = os.path.join(ROOT, *parts)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def paper_results():
    return _json("results", "results.json")


def px4_cases():
    return _json("desktop", "px4_cases.json") or {}


def apply_params(M0, cat0, mk, vals):
    """Copy of missions/catalog with the user's values (same fields as the paper's mission file)."""
    M, cat = copy.deepcopy(M0), copy.deepcopy(cat0)
    m, C = M["missions"][mk], M["common"]
    d = vals["dist"] * 1000
    if "forward_unit_m" in m:
        m["forward_unit_m"] = [d, 0]; m["target_m"] = [d / 2, 0]; m["link_range_m"] = vals["link"] * 1000
    else:
        m["target_m"] = [d, 0]
    m["hold_s"] = vals["hold"] * 60
    m["flight"] = {"cmd_speed_mps": vals["va"], "tilt_max_deg": vals["tilt"]}
    C["schedule_margin"] = vals["mg"] / 100
    C["uncertainty"]["wind_speed_mps"] = [0.0, vals["wup"]]
    C["soc_reserve"] = vals["res"] / 100
    C["uncertainty"]["capacity_factor"] = [vals["cap"] / 100, 1.0]
    C["uncertainty"]["power_factor"] = [1.0, 1 + vals["pf"] / 100]
    if "cargo" in vals: cat["other"]["cargo"] = vals["cargo"] * 1000
    return M, cat


def fields(M, cat, mk):
    """(key, label, value, min, max, step) of the editable mission conditions."""
    m, C = M["missions"][mk], M["common"]
    Fl = {**C, **m.get("flight", {})}
    hold = {"relay": "중계 시간 (분)", "transport": "투하 전 정지 (분)"}.get(mk, "감시 시간 (분)")
    f = [
        ("dist", "전방부대 거리 (km)" if "forward_unit_m" in m else "목표 거리 (km)",
         (m["forward_unit_m"][0] if "forward_unit_m" in m else m["target_m"][0]) / 1000, 0.5, 20, 0.5),
        ("hold", hold, m["hold_s"] / 60, 0.5, 120, 0.5),
        ("va", "지령 대지속도 (m/s)", Fl["cmd_speed_mps"], 2, 20, 0.5),
        ("tilt", "최대 기울기 (°)", Fl["tilt_max_deg"], 10, 70, 1),
        ("mg", "기한 여유 (%)", C["schedule_margin"] * 100, 0, 100, 1),
        ("wup", "풍속 상한 (m/s)", C["uncertainty"]["wind_speed_mps"][1], 0, 20, 0.5),
        ("res", "예비 잔량 (%)", C["soc_reserve"] * 100, 0, 50, 1),
        ("cap", "배터리 실용량 하한 (%)", C["uncertainty"]["capacity_factor"][0] * 100, 50, 100, 1),
        ("pf", "설치 손실 상한 (%)", (C["uncertainty"]["power_factor"][1] - 1) * 100, 0, 50, 1),
    ]
    if mk == "transport": f.append(("cargo", "화물 질량 (kg)", cat["other"]["cargo"] / 1000, 0.1, 5, 0.1))
    if mk == "relay": f.append(("link", "통신 거리 (km)", m["link_range_m"] / 1000, 0.5, 20, 0.1))
    return f
