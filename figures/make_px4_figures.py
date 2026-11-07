"""PX4 SITL figures straight from the PX4 flight logs (ulog) and console output.
Logs come from sitl/run_case.py with KEEP_LOG=figures/px4_logs (representative cases).
usage: python3 figures/make_px4_figures.py -> figures/px4_*.png
"""
import os, re, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyulog import ULog

HERE = os.path.dirname(os.path.abspath(__file__)); LOG = os.path.join(HERE, "px4_logs")
plt.rcParams.update({"font.family": "Noto Sans CJK KR", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#52514e", "xtick.color": "#52514e", "ytick.color": "#52514e", "axes.grid": True,
                     "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.axisbelow": True, "savefig.dpi": 200, "savefig.bbox": "tight", "legend.frameon": False})
BLUE, ORANGE, AQUA, YELLOW, GRAY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#a3a29c", "#0b0b0b", "#52514e"
NAV = {"takeoff": ("이륙·상승", GRAY), "out": ("목표로 이동", BLUE), "hold": ("체공", AQUA), "back": ("복귀 (RTL)", YELLOW), "land": ("착륙", ORANGE)}
TOPICS = ["vehicle_local_position", "vehicle_attitude", "actuator_motors", "vehicle_status", "trajectory_setpoint"]

def load(tag):
    u = ULog(os.path.join(LOG, tag + ".ulg"), message_name_filter_list=TOPICS)
    d = {x.name: x.data for x in u.data_list}; t0 = u.start_timestamp
    lp = d["vehicle_local_position"]; t = (lp["timestamp"] - t0) / 1e6
    out = dict(t=t, x=lp["x"], y=lp["y"], z=-lp["z"], v=np.hypot(lp["vx"], lp["vy"]))
    at = d["vehicle_attitude"]; q = [at[f"q[{i}]"] for i in range(4)]
    out["ta"] = (at["timestamp"] - t0) / 1e6
    out["tilt"] = np.degrees(np.arccos(np.clip(1 - 2 * (q[1] ** 2 + q[2] ** 2), -1, 1)))
    am = d["actuator_motors"]; out["tm"] = (am["timestamp"] - t0) / 1e6; out["mot"] = np.array([am[f"control[{i}]"] for i in range(4)])
    vs = d["vehicle_status"]; out["ts"] = (vs["timestamp"] - t0) / 1e6; out["nav"] = vs["nav_state"]; out["arm"] = vs["arming_state"]
    out["cruise"] = dict(u.initial_parameters, **{k: v for _, k, v in u.changed_parameters}).get("MPC_XY_CRUISE")
    # start the clock at take-off (first time above 1 m)
    tk = t[np.argmax(out["z"] > 1.0)]
    for k in ("t", "ta", "tm", "ts"): out[k] = out[k] - tk
    return out

TARGET_KM = 5.0   # all three logged cases fly to a point 5 km north
def phases(r):
    """(start, end, label) spans derived from the PX4 position log: take-off, outbound, hold, return, landing"""
    t, z = r["t"], r["z"]; d = np.hypot(r["x"] - TARGET_KM * 1000, r["y"]); h = np.hypot(r["x"], r["y"])
    i_up = np.argmax(z > 45); i_arr = np.argmax(d < 50); after = np.where((d > 50) & (np.arange(len(t)) > i_arr))[0]
    i_dep = after[0] if len(after) else len(t) - 1
    back = np.where((h < 50) & (np.arange(len(t)) > i_dep))[0]; i_home = back[0] if len(back) else len(t) - 1
    land = np.where((z < 0.5) & (np.arange(len(t)) > i_home))[0]; i_end = land[0] if len(land) else len(t) - 1
    return [(0.0, t[i_up], "takeoff"), (t[i_up], t[i_arr], "out"), (t[i_arr], t[i_dep], "hold"), (t[i_dep], t[i_home], "back"), (t[i_home], t[i_end], "land")]

def shade(ax, r, alpha=0.10):
    for a, b, n in phases(r):
        if n in NAV: ax.axvspan(a / 60, b / 60, color=NAV[n][1], alpha=alpha, lw=0)

def save(fig, name):
    fig.savefig(os.path.join(HERE, name)); plt.close(fig); print(name)

def fig_console(tag="recon_pass_head5"):
    raw = open(os.path.join(LOG, tag + "_console.log"), encoding="utf-8", errors="ignore").read()
    raw = re.sub(r"\x1b\[[0-9;]*m", "", raw).splitlines()
    keep = raw[:9] + [l for l in raw if re.search(r"SIH simulator|Simulation (loop|with)|logger\] Opened|Ready for takeoff|Armed by|Executing Mission|Climb to|Takeoff detected|Returning to launch|RTL:|Landing detected|Disarmed", l)]
    keep = [l.rstrip("\t ") for l in keep][:30]
    fig = plt.figure(figsize=(9, 0.19 * len(keep) + 0.5)); fig.patch.set_facecolor("#1a1a19")
    ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off"); ax.set_facecolor("#1a1a19")
    for i, l in enumerate(keep):
        col = "#9fe3b8" if "Ready" in l or "Mission" in l else ("#f0c674" if "RTL" in l or "Returning" in l else "#e8e6df")
        ax.text(0.02, 1 - (i + 1) / (len(keep) + 1.5), l, family="DejaVu Sans Mono", fontsize=8.2, color=col, va="center", transform=ax.transAxes)
    save(fig, "px4_01_console.png")

def fig_speed_tilt(rp, rm):
    fig, axs = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True)
    for r, col, nm in [(rp, BLUE, "3.33 kg (STL 추천)"), (rm, ORANGE, "2.71 kg (배터리 기준)")]:
        axs[0].plot(r["t"] / 60, r["v"], color=col, lw=1.4, label=nm)
        k = max(1, len(r["ta"]) // 4000); axs[1].plot(r["ta"][::k] / 60, r["tilt"][::k], color=col, lw=0.9, label=nm)
    axs[0].axhline(rp["cruise"], color=MUTED, lw=0.9, ls="--"); axs[0].text(15.8, rp["cruise"] + 0.5, f"지령 대지속도 MPC_XY_CRUISE = {rp['cruise']:.0f} m/s", ha="right", fontsize=8, color=MUTED)
    axs[1].axhline(35, color="#c33", lw=0.9, ls="--"); axs[1].text(15.8, 36, "기울기 한계 MPC_TILTMAX_AIR = 35°", ha="right", fontsize=8, color="#c33")
    axs[0].set_ylabel("대지속도 (m/s)"); axs[1].set_ylabel("기체 기울기 (°)"); axs[1].set_xlabel("이륙 후 시간 (분)"); axs[1].set_xlim(0, 16)
    axs[0].set_ylim(0, 24); axs[1].set_ylim(0, 42); axs[0].legend(fontsize=8.5, loc="lower center", ncol=2)
    axs[0].set_title("PX4 비행 기록(역풍 5 m/s): 두 기체 모두 35°까지 기울지만 2.71 kg 기체는 약 17 m/s에 그친다", fontsize=10, loc="left")
    save(fig, "px4_02_speed_tilt.png")

def fig_3d(r, name, title):
    fig = plt.figure(figsize=(8, 5)); ax = fig.add_subplot(projection="3d")
    for a, b, n in phases(r):
        if n not in NAV: continue
        s = (r["t"] >= a) & (r["t"] <= b)
        ax.plot(r["x"][s] / 1000, r["y"][s] / 1000, r["z"][s], color=NAV[n][1], lw=2.2, label=NAV[n][0])
    ax.plot(r["x"] / 1000, r["y"] / 1000, 0 * r["z"], color=GRAY, lw=0.6, alpha=0.5)
    ax.set_xlabel("북쪽 (km)"); ax.set_ylabel("동쪽 (km)"); ax.set_zlabel("고도 (m)"); ax.set_ylim(-1, 1); ax.set_zlim(0, 60); ax.view_init(18, -72)
    h, l = ax.get_legend_handles_labels(); u = dict(zip(l, h)); ax.legend(u.values(), u.keys(), fontsize=8, loc="upper left")
    ax.set_title(title, fontsize=10, loc="left")
    save(fig, name)

def fig_motors(r):
    fig, axs = plt.subplots(2, 1, figsize=(9, 4.8), sharex=True, gridspec_kw=dict(height_ratios=[2, 1]))
    k = max(1, r["mot"].shape[1] // 6000)
    for i, c in enumerate([BLUE, ORANGE, AQUA, YELLOW]):
        axs[0].plot(r["tm"][::k] / 60, r["mot"][i][::k], color=c, lw=0.7, label=f"모터 {i+1}")
    axs[1].plot(r["t"] / 60, r["z"], color=INK, lw=1.2)
    for ax in axs: shade(ax, r)
    sp = phases(r); hold = [s for s in sp if s[2] == "hold"]
    if hold:
        td = hold[0][1] / 60; axs[0].axvline(td, color="#c33", lw=0.9, ls="--"); axs[0].text(td + 0.1, 0.72, "화물 투하\n(60초 정지 후)", fontsize=8, color="#c33", va="top")
    axs[0].set_ylabel("모터 명령 (0–1)"); axs[0].set_ylim(0, 1); axs[1].set_ylabel("고도 (m)"); axs[1].set_xlabel("이륙 후 시간 (분)")
    axs[0].legend(ncol=4, fontsize=8, loc="upper right")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c, alpha=0.25) for _, c in NAV.values()]
    axs[1].legend(handles, [n for n, _ in NAV.values()], ncol=5, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.45))
    axs[0].set_title("PX4 비행 기록: 수송(역풍 8 m/s), 투하 뒤 모터 명령이 낮아진다", fontsize=10, loc="left")
    save(fig, "px4_04_transport_motors.png")

def fig_phases(rs):
    fig, ax = plt.subplots(figsize=(9, 2.4)); ax.grid(axis="y", visible=False)
    for i, (r, nm) in enumerate(rs):
        for a, b, n in phases(r):
            if n in NAV: ax.barh(i, (b - a) / 60, left=a / 60, color=NAV[n][1], height=0.5, edgecolor="white", lw=1.5)
    ax.set_yticks(range(len(rs)), [nm for _, nm in rs]); ax.invert_yaxis(); ax.set_xlabel("이륙 후 시간 (분)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in NAV.values()]
    ax.legend(handles, [n for n, _ in NAV.values()], ncol=5, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.3))
    ax.set_title("PX4 비행 단계 (위치 기록으로 구분)", fontsize=10, loc="left")
    save(fig, "px4_05_nav_phases.png")

if __name__ == "__main__":
    fig_console()
    rp, rm, rt = load("recon_pass_head5"), load("recon_marginal_head5"), load("transport_pass_head8")
    fig_speed_tilt(rp, rm)
    fig_3d(rp, "px4_03_recon_3d.png", "PX4 비행 궤적: 정찰 3.33 kg, 역풍 5 m/s")
    fig_motors(rt)
    fig_phases([(rp, "정찰 3.33 kg"), (rm, "정찰 2.71 kg"), (rt, "수송 3.78 kg")])
