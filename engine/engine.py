"""Reference engine: mission-driven drone configuration + STL specification + SMC.

Model is deliberately minimal. Every modelling choice is justified in docs/DECISIONS.md.
The JS engine in app/ implements the same equations; tests/crosscheck.py verifies that
both give identical robustness values on shared random draws.
"""
import csv, json, math, os, itertools
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
G = 9.80665

# ---------------------------------------------------------------- catalog
def _rows(name):
    with open(os.path.join(DATA, name)) as f:
        return list(csv.DictReader(f))

def load_catalog():
    motors = {r["motor"]: {"mass_g": float(r["mass_g"]), "max_A": float(r["max_current_A_180s"])} for r in _rows("motors.csv")}
    props = {r["prop"]: {"diam_in": float(r["diameter_in"]), "mass_g": float(r["mass_g_each"])} for r in _rows("props.csv")}
    bats = {r["battery"]: {"chem": r["chemistry"], "Wh": float(r["energy_Wh"]), "mass_g": float(r["mass_g"]),
                           "dims_mm": [float(v) for v in r["dims_mm"].split("x")], "status": r["status"]} for r in _rows("batteries.csv")}
    other = {r["item"]: float(r["mass_g"]) for r in _rows("other_masses.csv")}
    other_power = {r["item"]: float(r["power_W"]) for r in _rows("other_masses.csv")}
    bench = {}
    for r in _rows("propulsion_test_data.csv"):
        if r["status"] != "real":
            continue
        bench.setdefault((r["motor"], r["prop"]), []).append((float(r["thrust_g"]), float(r["power_W"]), float(r["current_A"])))
    for k in bench:
        bench[k].sort()
    return dict(motors=motors, props=props, batteries=bats, other=other, other_power=other_power, bench=bench)

def load_missions():
    # MISSION_FILE (env) selects another mission file, e.g. calibration_flight.json (PX4 calibration experiment); default is missions.json
    with open(os.path.join(HERE, os.environ.get("MISSION_FILE") or "missions.json")) as f:
        return json.load(f)

def catalog_json(cat):
    """Bundle for the JS app (same numbers, no re-derivation)."""
    return dict(motors=cat["motors"], props=cat["props"], batteries=cat["batteries"], other=cat["other"], other_power=cat["other_power"],
                bench={f"{m}|{p}": [[t, w, a] for t, w, a in v] for (m, p), v in cat["bench"].items()})

# ---------------------------------------------------------------- configuration
def frame_mass_g(prop_diam_in, C, cat):
    """Quad X frame: adjacent rotor spacing >= 1.1 D  ->  diagonal >= 1.1*sqrt(2)*D = 1.556 D.
    Never smaller than the reference 650 mm frame; mass scales with diagonal (arms dominate)."""
    d_mm = prop_diam_in * 25.4
    diag = max(C["frame_ref_diag_mm"], math.ceil(C["prop_clearance_factor"] * d_mm / 10.0) * 10)
    return diag, cat["other"]["frame"] * diag / C["frame_ref_diag_mm"]

def configs(cat):
    for (m, p), b in itertools.product(sorted(cat["bench"]), sorted(cat["batteries"])):
        yield dict(motor=m, prop=p, battery=b, id=f"{m}+{p}+{b}")

def mass_budget(cfg, mission, cat, C):
    mo, pr, ba = cat["motors"][cfg["motor"]], cat["props"][cfg["prop"]], cat["batteries"][cfg["battery"]]
    diag, frame = frame_mass_g(pr["diam_in"], C, cat)
    fixed = sum(cat["other"][k] for k in C["fixed_masses"])
    payload = sum(cat["other"][k] for k in mission["payload"])
    drop = sum(cat["other"][k] for k in mission["drop_at_target"])
    takeoff = 4 * (mo["mass_g"] + pr["mass_g"]) + ba["mass_g"] + frame + fixed + payload
    aux = sum(cat["other_power"][k] for k in C["fixed_masses"] + mission["payload"])
    return dict(takeoff_g=takeoff, after_drop_g=takeoff - drop, frame_g=frame, diag_mm=diag, payload_g=payload, drop_g=drop, aux_W=aux)

def screen(cfg, mission, cat, C):
    """Deterministic pre-filter. Returns (ok, reason, info)."""
    mb = mass_budget(cfg, mission, cat, C)
    tab = cat["bench"][(cfg["motor"], cfg["prop"])]
    tmin, tmax = tab[0][0], tab[-1][0]
    tw = 4 * tmax / mb["takeoff_g"]
    info = dict(mb, tw=tw, bench_tmin_g=tmin, bench_tmax_g=tmax)
    if tw < C["min_thrust_to_weight"]:
        return False, "thrust_to_weight", info
    for m in (mb["takeoff_g"], mb["after_drop_g"]):
        if not (tmin <= m / 4 <= tmax):
            return False, "hover_outside_bench", info
    return True, "", info

def motor_power_W(cfg, cat, thrust_g):
    tab = cat["bench"][(cfg["motor"], cfg["prop"])]
    return float(np.interp(thrust_g, [r[0] for r in tab], [r[1] for r in tab]))

# ---------------------------------------------------------------- mission timing + spec
def common_for(mission, C):
    """Mission-level flight settings (e.g. recon flies faster with a tighter tilt limit) override the common ones."""
    ov = mission.get("flight", {})
    return {**C, **ov} if ov else C

def timing(mission, C):
    C = common_for(mission, C)
    # the autopilot holds a commanded ground speed (PX4 mission mode); deadlines = straight-line
    # time at that speed plus a fixed schedule margin (acceleration, turns, small slow-downs)
    v, k = C["cmd_speed_mps"], C["schedule_margin"]
    d = math.hypot(*mission["target_m"])
    Ta = (1 + k) * d / v
    Tr = (1 + k) * d / v
    Th = mission["hold_s"]
    return dict(Ta=Ta, Tr=Tr, Th=Th, H=Ta + Th + Tr)

def spec(mission, C):
    """STL formulas as trees. Returns dict: name -> tree, with 'spec' the full requirement."""
    t = timing(mission, C)
    Ta, Tr, Th, H = t["Ta"], t["Tr"], t["Th"], t["H"]
    P = lambda n: ("pred", n)
    if mission["spec_pattern"] == "reach-hold-return":
        hold = ("G", 0, Th, P("at_target"))
        seq = ("F", 0, Ta, ("and", [hold, ("F", Th, Th + Tr, P("at_home"))]))
        clauses = {
            "reach": ("F", 0, Ta, P("at_target")),
            "hold": ("F", 0, Ta, hold),
            "return": seq,
            "reserve": ("G", 0, H, P("soc_ok")),
        }
        clauses["spec"] = ("and", [seq, clauses["reserve"]])
    else:  # service-window
        link = ("and", [P("link_base"), P("link_fwd")])
        clauses = {
            "reach": ("F", 0, Ta, link),
            "hold": ("G", Ta, Ta + Th, link),
            "return": ("F", Ta + Th, Ta + Th + Tr, P("at_home")),
            "reserve": ("G", 0, H, P("soc_ok")),
        }
        clauses["spec"] = ("and", [clauses["hold"], clauses["return"], clauses["reserve"]])
    return clauses

def spec_text(tree, fmt=lambda x: f"{x/60:.1f}"):
    k = tree[0]
    if k == "pred": return tree[1]
    if k == "and": return " ∧ ".join("(" + spec_text(c, fmt) + ")" if c[0] == "and" else spec_text(c, fmt) for c in tree[1])
    return f"{k}[{fmt(tree[1])},{fmt(tree[2])}] " + ("(" + spec_text(tree[3], fmt) + ")" if tree[3][0] == "and" else spec_text(tree[3], fmt))

# ---------------------------------------------------------------- uncertainty (common random numbers)
def draws(n, C, rng):
    U = C["uncertainty"]
    u = lambda key: rng.uniform(U[key][0], U[key][1], n)
    return dict(capacity_factor=u("capacity_factor"), wind_speed=u("wind_speed_mps"),
                wind_dir=u("wind_dir_rad"), power_factor=u("power_factor") + C.get("flight_control_overhead", 0.0))   # 1 + installation loss + flight-control overhead (PX4-calibrated)

# ---------------------------------------------------------------- trajectory (piecewise linear, exact)
def drag_areas(cfg, cat, C):
    """Fitted effective drag areas of a Holybro X500 (Eq. 12-13 of arXiv:2504.07802), scaled by (diagonal ratio)^2."""
    Dg = C["drag"]
    diag, _ = frame_mass_g(cat["props"][cfg["prop"]]["diam_in"], C, cat)
    s2 = (diag / Dg["ref_diag_mm"]) ** 2
    return Dg["A_f_ref"] * s2, Dg["A_t_ref"] * s2

def drag_N(v, th, Af, At, C):
    """F = 1/2 rho A(theta) (v^2 + j v),  A(theta) = Af cos|theta| + At sin|theta|."""
    Dg = C["drag"]
    return 0.5 * C["rho"] * (Af * math.cos(th) + At * math.sin(th)) * (v * v + Dg["j_mps"] * v)

def tilt_for(v, W, Af, At, C):
    """Tilt that balances drag at airspeed v: tan(theta) = F(v, theta)/W (fixed-point, 30 iterations)."""
    th = math.atan(drag_N(v, 0.0, Af, At, C) / W)
    for _ in range(30):
        th = math.atan(drag_N(v, th, Af, At, C) / W)
    return th

def max_airspeed(W, Tmax, Af, At, C):
    """Largest airspeed the vehicle can hold: tilt limited by PX4 MPC_TILTMAX_AIR and by thrust (T = W/cos(theta) <= Tmax)."""
    thm = min(math.radians(C["tilt_max_deg"]), math.acos(min(1.0, W / Tmax)))
    A = Af * math.cos(thm) + At * math.sin(thm)
    K = 2.0 * W * math.tan(thm) / (C["rho"] * A)
    j = C["drag"]["j_mps"]
    return (-j + math.sqrt(j * j + 4.0 * K)) / 2.0

def leg(a, b, wx, wy, vcmd, vamax):
    """Ground speed and airspeed on a straight leg while the autopilot tries to hold ground speed vcmd."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L == 0: return 0.0, 0.0, 0.0
    ux, uy = dx / L, dy / L
    ax, ay = vcmd * ux - wx, vcmd * uy - wy          # required air-relative velocity
    va = math.hypot(ax, ay)
    if va <= vamax: return L, vcmd, va
    wpar = wx * ux + wy * uy                           # saturated: fly at max airspeed, crab into the wind
    wperp2 = wx * wx + wy * wy - wpar * wpar
    if wperp2 >= vamax * vamax: return L, 0.0, vamax
    vg = wpar + math.sqrt(vamax * vamax - wperp2)
    return L, (vg if vg >= 1.0 else 0.0), vamax

def simulate(cfg, mission, cat, C, cap, wspd, wdir, pfac):
    """Breakpoints (t, x, y, energy_J). After energy runs out the vehicle is frozen (lost)."""
    C = common_for(mission, C)
    t_ = timing(mission, C)
    vcmd = C["cmd_speed_mps"]
    mb = mass_budget(cfg, mission, cat, C)
    ba = cat["batteries"][cfg["battery"]]
    E = cap * ba["Wh"] * 3600.0
    wx, wy = wspd * math.cos(wdir), wspd * math.sin(wdir)
    Af, At = drag_areas(cfg, cat, C)
    Tmax_N = 4 * cat["bench"][(cfg["motor"], cfg["prop"])][-1][0] / 1000.0 * G
    def P_of(m_g, va):                                 # electrical power at airspeed va
        W = m_g / 1000.0 * G
        th = tilt_for(va, W, Af, At, C)
        T_g = (W / math.cos(th)) / G * 1000.0          # total thrust [gf]
        return pfac * 4 * motor_power_W(cfg, cat, T_g / 4) + mb["aux_W"]
    vmax_of = lambda m_g: max_airspeed(m_g / 1000.0 * G, Tmax_N, Af, At, C)
    home, tgt = (0.0, 0.0), tuple(mission["target_m"])
    m = mb["takeoff_g"]
    if mission["hold_mode"] == "absolute":
        ops = [("goto", tgt), ("hold_until", t_["Ta"] + t_["Th"]), ("drop", mb["drop_g"]), ("goto", home)]
    else:
        ops = [("goto", tgt), ("hold", t_["Th"]), ("drop", mb["drop_g"]), ("goto", home)]
    T, X, Y, En = [0.0], [0.0], [0.0], [0.0]
    pos, t, e, dead = home, 0.0, 0.0, False

    def advance(dur, p_end, power):
        nonlocal pos, t, e, dead
        if dur <= 0: return
        if e + power * dur >= E:          # battery exhausted inside this segment
            f = (E - e) / (power * dur)
            T.append(t + f * dur); X.append(pos[0] + f * (p_end[0] - pos[0])); Y.append(pos[1] + f * (p_end[1] - pos[1])); En.append(E)
            dead = True; return
        t += dur; e += power * dur; pos = p_end
        T.append(t); X.append(pos[0]); Y.append(pos[1]); En.append(e)

    for op, arg in ops:
        if dead: break
        vamax = vmax_of(m)
        if op == "goto":
            L, vg, va = leg(pos, arg, wx, wy, vcmd, vamax)
            if vg == 0.0:                  # cannot make headway: hovers until empty
                advance(1e9, pos, P_of(m, min(wspd, vamax))); break
            advance(L / vg, arg, P_of(m, va))
        elif op in ("hold", "hold_until"):
            dur = arg if op == "hold" else arg - t
            if wspd > vamax:               # cannot hold station: blown away, counted as lost
                advance(1e9, pos, P_of(m, vamax)); break
            advance(dur, pos, P_of(m, wspd))
        elif op == "drop":
            m -= arg
    return np.array(T), np.array(X), np.array(Y), np.array(En), E, dead

def sample(bp, dt, H):
    T, X, Y, En, E, dead = bp
    K = int(math.ceil(H / dt))
    tg = np.arange(K + 1) * dt
    # after the last breakpoint the state holds (landed at home, or lost in the field)
    x = np.interp(tg, T, X); y = np.interp(tg, T, Y); e = np.interp(tg, T, En)
    soc = 1.0 - e / E
    if dead:
        soc[tg >= T[-1]] = 0.0
    return tg, x, y, soc

# ---------------------------------------------------------------- predicates + STL robustness
def predicates(mission, C, x, y, soc):
    r = C["radius_m"]
    tx, ty = mission["target_m"]
    out = dict(
        at_target=(r - np.hypot(x - tx, y - ty)) / r,
        at_home=(r - np.hypot(x, y)) / r,
        soc_ok=(soc - C["soc_reserve"]) / C["soc_reserve"],
    )
    if "forward_unit_m" in mission:
        R = mission["link_range_m"]; fx, fy = mission["forward_unit_m"]
        out["link_base"] = (R - np.hypot(x, y)) / R
        out["link_fwd"] = (R - np.hypot(x - fx, y - fy)) / R
    return out

def _window(x, lo, hi, fn):
    """out[..., i] = fn(x[..., i+lo : i+hi+1]); indices past the end hold the last value."""
    n = x.shape[-1]
    w = hi - lo + 1
    pad = np.concatenate([x, np.repeat(x[..., -1:], hi + 1, axis=-1)], axis=-1)
    s = pad[..., lo:lo + n + w - 1]
    # doubling (sparse-table) window reduction, exact
    cur, span = s, 1
    while span * 2 <= w:
        cur = fn(cur[..., :-span], cur[..., span:]); span *= 2
    return fn(cur[..., :n], cur[..., w - span:w - span + n])

def robustness(tree, preds, dt):
    k = tree[0]
    if k == "pred": return preds[tree[1]]
    if k == "and": return np.minimum.reduce([robustness(c, preds, dt) for c in tree[1]])
    lo, hi = int(math.ceil(tree[1] / dt - 1e-9)), int(math.floor(tree[2] / dt + 1e-9))
    child = robustness(tree[3], preds, dt)
    return _window(child, lo, hi, np.maximum if k == "F" else np.minimum)

# ---------------------------------------------------------------- SMC
def hoeffding_n(eps, delta):
    return int(math.ceil(math.log(2 / delta) / (2 * eps * eps)))

def evaluate(cfg, mission, cat, C, D, dt, idx=None, keep_traj=0):
    t_ = timing(mission, C)
    S = spec(mission, C)
    n = len(D["wind_speed"]) if idx is None else len(idx)
    ids = range(n) if idx is None else idx
    rows = {k: [] for k in ("x", "y", "soc")}
    for i in ids:
        bp = simulate(cfg, mission, cat, C, D["capacity_factor"][i], D["wind_speed"][i], D["wind_dir"][i], D["power_factor"][i])
        tg, x, y, soc = sample(bp, dt, t_["H"])
        rows["x"].append(x); rows["y"].append(y); rows["soc"].append(soc)
    x, y, soc = (np.array(rows[k]) for k in ("x", "y", "soc"))
    pr = predicates(mission, C, x, y, soc)
    rob = {name: robustness(tree, pr, dt)[:, 0] for name, tree in S.items()}
    return rob, (tg, x[:keep_traj], y[:keep_traj], soc[:keep_traj]), soc.min(axis=1)
