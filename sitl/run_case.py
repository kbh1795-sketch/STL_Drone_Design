"""PX4 software-in-the-loop (SITL) validation of one mission run.

The real PX4 flight stack (commander, navigator, position/attitude control, EKF2) flies the mission
inside PX4's own SIH physics, which we extended with the same quadratic+linear drag law and a constant
wind (see sitl/sih_wind_drag.patch). The vehicle is parameterised from the configuration:
mass, inertia, per-rotor maximum thrust from the bench table, arm length from the frame size.

Energy is not taken from PX4's battery simulator (it drains by time, not by power). Instead we log
the four motor commands, convert each to rotor thrust (SIH thrust is linear in the command) and to
electrical power with the same manufacturer bench table the SMC model uses. The resulting
position + state-of-charge trace is scored with the same STL robustness code as the SMC model.

usage: python3 run_case.py <mission> <config_id> <wind_mps> <wind_dir_rad> <out.json> [speed_factor] [capacity_factor] [power_factor]

Capacity and installation-loss factors are not physical inputs of the flight; they are applied to the
logged energy exactly as in the SMC model (power factor on rotor power, capacity on battery energy).
"""
import json, math, os, struct, subprocess, sys, time, shutil
import numpy as np
from pymavlink import mavutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
import engine as E

PX4 = os.environ.get("PX4_BUILD", "/home/claude/px4/PX4-Autopilot/build/px4_sitl_default")
ALT = 50.0      # mission altitude AGL [m]; RTL at the same altitude so no extra climb on return

def vehicle_params(cfg, mission, cat, C):
    mb = E.mass_budget(cfg, mission, cat, C)
    tab = cat["bench"][(cfg["motor"], cfg["prop"])]
    tmax_N = tab[-1][0] / 1000 * E.G
    m = mb["takeoff_g"] / 1000
    r = mb["diag_mm"] / 2000                      # rotor distance from centre [m]
    m_rot = (cat["motors"][cfg["motor"]]["mass_g"] + cat["props"][cfg["prop"]]["mass_g"]) / 1000
    m_body = m - 4 * m_rot
    Ixx = 4 * m_rot * (r / math.sqrt(2)) ** 2 + m_body * (0.15 ** 2 + 0.10 ** 2) / 12
    Izz = 4 * m_rot * r ** 2 + m_body * (0.15 ** 2 + 0.15 ** 2) / 12
    Af, At = E.drag_areas(cfg, cat, C)
    return dict(m=m, tmax_N=tmax_N, Ixx=Ixx, Izz=Izz, L=r / math.sqrt(2), Af=Af, At=At, drop_kg=mb["drop_g"] / 1000,
                hover=m * E.G / (4 * tmax_N), aux_W=mb["aux_W"])

class Link:
    def __init__(self):
        self.m = mavutil.mavlink_connection("udpin:0.0.0.0:14550")
        self.m.wait_heartbeat(timeout=60)
        self.t, self.c = self.m.target_system, self.m.target_component

    def pset(self, name, val, is_int=False):
        if is_int:
            v = struct.unpack("f", struct.pack("i", int(val)))[0]; typ = mavutil.mavlink.MAV_PARAM_TYPE_INT32
        else:
            v = float(val); typ = mavutil.mavlink.MAV_PARAM_TYPE_REAL32
        for _ in range(5):
            self.m.mav.param_set_send(self.t, self.c, name.encode(), v, typ)
            ack = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
            while ack and ack.param_id != name:
                ack = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=2)
            if ack: return
        raise RuntimeError("param set failed: " + name)

    def cmd(self, cmd, *p):
        p = list(p) + [0] * (7 - len(p))
        self.m.mav.command_long_send(self.t, self.c, cmd, 0, *p)

    def interval(self, msg_id, hz):
        self.cmd(mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, msg_id, 1e6 / hz)

def upload_mission(L, lat0, lon0, north, east):
    dlat = north / 6378137.0 * 180 / math.pi
    dlon = east / (6378137.0 * math.cos(math.radians(lat0))) * 180 / math.pi
    M = mavutil.mavlink
    items = [
        (M.MAV_CMD_NAV_TAKEOFF, lat0, lon0, ALT),
        (M.MAV_CMD_NAV_WAYPOINT, lat0 + dlat, lon0 + dlon, ALT),
        (M.MAV_CMD_NAV_LOITER_UNLIM, lat0 + dlat, lon0 + dlon, ALT),
    ]
    L.m.mav.mission_count_send(L.t, L.c, len(items), 0)
    for _ in range(len(items)):
        req = L.m.recv_match(type=["MISSION_REQUEST_INT", "MISSION_REQUEST"], blocking=True, timeout=10)
        i = req.seq; c, la, lo, al = items[i]
        L.m.mav.mission_item_int_send(L.t, L.c, i, M.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, c, 0, 1,
                                      0, 0, 0, float("nan"), int(la * 1e7), int(lo * 1e7), al, 0)
    ack = L.m.recv_match(type="MISSION_ACK", blocking=True, timeout=10)
    if not ack or ack.type != 0: raise RuntimeError(f"mission upload failed: {ack}")

def main(mk, cid, wspd, wdir, out, speed=10, cap=1.0, pf=1.0):
    cat, M = E.load_catalog(), E.load_missions(); m = M["missions"][mk]; C = E.common_for(m, M["common"])
    cfg = next(c for c in E.configs(cat) if c["id"] == cid)
    vp = vehicle_params(cfg, m, cat, C)
    tm = E.timing(m, C)
    wN, wE = wspd * math.cos(wdir), wspd * math.sin(wdir)       # engine frame: x = north (target direction), y = east
    run = os.path.join("/tmp", f"px4run_{os.getpid()}"); shutil.rmtree(run, ignore_errors=True); os.makedirs(run)
    env = dict(os.environ, PX4_SYS_AUTOSTART="10040", PX4_SIM_SPEED_FACTOR=str(speed), HEADLESS="1")
    px4 = subprocess.Popen([os.path.join(PX4, "bin", "px4"), "-d", os.path.join(PX4, "etc")], cwd=run, env=env,
                           stdout=open(os.path.join(run, "px4.log"), "w"), stderr=subprocess.STDOUT)
    try:
        L = Link()
        I = lambda n, v: L.pset(n, v, True)
        F = lambda n, v: L.pset(n, v)
        F("SIH_MASS", vp["m"]); F("SIH_IXX", vp["Ixx"]); F("SIH_IYY", vp["Ixx"]); F("SIH_IZZ", vp["Izz"])
        F("SIH_T_MAX", vp["tmax_N"]); F("SIH_Q_MAX", 0.02 * vp["tmax_N"]); F("SIH_L_ROLL", vp["L"]); F("SIH_L_PITCH", vp["L"])
        F("SIH_KDV", 0.0); F("SIH_CDA", vp["Af"]); F("SIH_CDA_T", vp["At"]); F("SIH_DRAG_J", C["drag"]["j_mps"])
        F("SIH_WIND_N", 0.0); F("SIH_WIND_E", 0.0)                    # wind switched on after take-off
        F("MPC_XY_CRUISE", C["cmd_speed_mps"]); F("MPC_XY_VEL_MAX", C["cmd_speed_mps"]); F("MPC_TILTMAX_AIR", C["tilt_max_deg"])
        F("MPC_THR_HOVER", vp["hover"]); F("MIS_DIST_1WP", 0.0); F("MIS_TAKEOFF_ALT", ALT)
        F("RTL_RETURN_ALT", ALT); F("RTL_DESCEND_ALT", ALT); I("RTL_TYPE", 0); F("RTL_LAND_DELAY", 0.0)
        I("NAV_RCL_ACT", 0); I("COM_RCL_EXCEPT", 7); I("NAV_DLL_ACT", 0); I("COM_LOW_BAT_ACT", 0); I("SIM_BAT_ENABLE", 0)
        F("COM_DISARM_PRFLT", -1.0); I("COM_ARM_WO_GPS", 1)
        for mid, hz in ((32, 10), (36, 10), (30, 5), (245, 2), (33, 2)):
            L.interval(mid, hz)
        gp = None
        t_wall = time.time()
        while gp is None or abs(gp.lat) < 1:
            gp = L.m.recv_match(type="GLOBAL_POSITION_INT", blocking=True, timeout=5)
            if time.time() - t_wall > 120: raise RuntimeError("no position fix")
        time.sleep(3)
        upload_mission(L, gp.lat / 1e7, gp.lon / 1e7, m["target_m"][0], m["target_m"][1])
        # arm + start mission
        L.cmd(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        time.sleep(1)
        L.cmd(mavutil.mavlink.MAV_CMD_MISSION_START, 0, 0)
        rec, t0, t_arr, phase, t_rtl, wind_on, dropped = [], None, None, "out", None, False, False
        tilts = []                                                   # body tilt on the outbound leg (deg)
        t_climb = None
        last_servo, last_pos = None, None
        tx, ty = m["target_m"]; r = C["radius_m"]
        horizon = tm["H"] + 600
        while True:
            msg = L.m.recv_match(type=["LOCAL_POSITION_NED", "SERVO_OUTPUT_RAW", "EXTENDED_SYS_STATE", "STATUSTEXT", "ATTITUDE"], blocking=True, timeout=30)
            if msg is None: raise RuntimeError("telemetry lost")
            tp = msg.get_type()
            if tp == "STATUSTEXT":
                continue
            if tp == "ATTITUDE":
                if phase == "out" and t0 is not None: tilts.append(math.degrees(math.acos(max(-1.0, min(1.0, math.cos(msg.roll) * math.cos(msg.pitch))))))
                continue
            if tp == "SERVO_OUTPUT_RAW":
                last_servo = [(getattr(msg, f"servo{i}_raw") - 1000) / 1000.0 for i in range(1, 5)]
                continue
            if tp == "EXTENDED_SYS_STATE":
                if phase == "rtl" and msg.landed_state == 1 and t_rtl is not None:
                    phase = "landed"; break
                continue
            ts = msg.time_boot_ms / 1000.0
            if t0 is None:
                if -msg.z > 1.0: t0 = ts            # mission clock starts at lift-off
                else: continue
            t = ts - t0
            x, y, z = msg.x, msg.y, -msg.z
            if not wind_on and z > ALT - 5:
                F("SIH_WIND_N", wN); F("SIH_WIND_E", wE); wind_on = True; t_climb = t   # mission clock starts here (take-off climb done)
            if last_servo is not None:
                rec.append((t, x, y, z, *last_servo))
            d_t = math.hypot(x - tx, y - ty)
            if phase == "out" and d_t < r:
                t_arr = t; phase = "hold"
            if phase == "hold":
                t_end = (t_climb + tm["Ta"] + tm["Th"]) if m["hold_mode"] == "absolute" else (t_arr + tm["Th"])
                if t >= t_end:
                    if vp["drop_kg"] > 0 and not dropped:
                        F("SIH_MASS", vp["m"] - vp["drop_kg"]); dropped = True
                    L.cmd(mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH); t_rtl = t; phase = "rtl"
            if t > horizon: break
        return post(rec, cfg, m, cat, C, vp, dict(mission=mk, config=cid, wind_mps=wspd, wind_dir_rad=wdir,
                     t_arrive_s=None if t_arr is None else t_arr - t_climb, t_rtl_s=None if t_rtl is None else t_rtl - t_climb, t_climb_s=t_climb, phase_end=phase, speed_factor=speed, capacity_factor=cap, power_factor=pf,
                     tilt_out_p95_deg=float(np.percentile(tilts, 95)) if tilts else None, tilt_out_max_deg=max(tilts) if tilts else None), out)
    finally:
        px4.terminate()
        try: px4.wait(10)
        except Exception: px4.kill()
        keep = os.environ.get("KEEP_LOG")          # optional: keep the PX4 ulog + console log for figures
        if keep:
            os.makedirs(keep, exist_ok=True); tag = os.path.splitext(os.path.basename(out))[0]
            for root, _, files in os.walk(run):
                for fn in files:
                    if fn.endswith(".ulg"): shutil.copy(os.path.join(root, fn), os.path.join(keep, tag + ".ulg"))
            if os.path.exists(os.path.join(run, "px4.log")): shutil.copy(os.path.join(run, "px4.log"), os.path.join(keep, tag + "_console.log"))
        shutil.rmtree(run, ignore_errors=True)   # each run copies ~0.5 GB of PX4 rootfs/logs

def post(rec, cfg, m, cat, C, vp, meta, out):
    a = np.array(rec)
    t, x, y, z, u = a[:, 0], a[:, 1], a[:, 2], a[:, 3], np.clip(a[:, 4:8], 0, 1)
    tab = cat["bench"][(cfg["motor"], cfg["prop"])]
    thrust_g = u * vp["tmax_N"] / E.G * 1000.0
    P = meta["power_factor"] * np.interp(thrust_g, [r_[0] for r_ in tab], [r_[1] for r_ in tab]).sum(axis=1) + vp["aux_W"]
    P[u.sum(axis=1) < 0.05] = vp["aux_W"]                         # motors stopped (on ground)
    e = np.concatenate([[0.0], np.cumsum(0.5 * (P[1:] + P[:-1]) * np.diff(t))])
    Ebat = meta["capacity_factor"] * cat["batteries"][cfg["battery"]]["Wh"] * 3600.0
    soc = 1.0 - e / Ebat
    # score with the same STL code on a 1 s grid
    tm = E.timing(m, C); dt = 1.0
    tg = np.arange(int(math.ceil(tm["H"] / dt)) + 1) * dt
    tc = meta.get("t_climb_s") or 0.0      # STL time axis starts when the take-off climb is done; energy still counts the climb
    xs, ys, ss = (np.interp(tg, t - tc, v) for v in (x, y, soc))
    pr = E.predicates(m, C, xs[None], ys[None], ss[None])
    S = E.spec(m, C)
    rob_sitl = {k: float(E.robustness(v, pr, dt)[0, 0]) for k, v in S.items()}
    # model prediction for the identical draw; the model adds the flight-control overhead that PX4 produces natively
    bp = E.simulate(cfg, m, cat, C, meta["capacity_factor"], meta["wind_mps"], meta["wind_dir_rad"], meta["power_factor"] + C.get("flight_control_overhead", 0.0))
    _, mx, my, msoc = E.sample(bp, dt, tm["H"])
    prm = E.predicates(m, C, mx[None], my[None], msoc[None])
    rob_model = {k: float(E.robustness(v, prm, dt)[0, 0]) for k, v in S.items()}
    hz = np.where(z > ALT - 3)[0]
    res = dict(meta, takeoff_kg=vp["m"], energy_Wh_sitl=float(e[-1] / 3600), energy_Wh_model=float(bp[3][-1] / 3600),
               min_soc_sitl=float(soc.min()), min_soc_model=float(msoc.min()),
               t_end_sitl=float(t[-1] - (meta.get("t_climb_s") or 0.0)), t_end_model=float(bp[0][-1]),
               t_arrive_model=float(bp[0][1]), rob_sitl=rob_sitl, rob_model=rob_model,
               mean_power_cruise_W=float(P[hz].mean()) if len(hz) else None,
               trace=dict(t=t[::10].round(2).tolist(), x=x[::10].round(1).tolist(), y=y[::10].round(1).tolist(),
                          z=z[::10].round(1).tolist(), soc=soc[::10].round(4).tolist()),
               trace_model=dict(t=tg[::10].tolist(), x=mx[::10].round(1).tolist(), y=my[::10].round(1).tolist(), soc=msoc[::10].round(4).tolist()))
    json.dump(res, open(out, "w"))
    print(json.dumps({k: v for k, v in res.items() if not k.startswith("trace")}, indent=1))
    return res

if __name__ == "__main__":
    a = sys.argv
    main(a[1], a[2], float(a[3]), float(a[4]), a[5], int(a[6]) if len(a) > 6 else 10,
         float(a[7]) if len(a) > 7 else 1.0, float(a[8]) if len(a) > 8 else 1.0)
