"""Paper figures from the result files (no new computation except the deterministic max-airspeed curve).
usage: python3 figures/make_figures.py   -> figures/fig_*.png (200 dpi)
"""
import glob, json, math, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "engine"))
import engine as E

plt.rcParams.update({"font.family": "Noto Sans CJK KR", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#52514e", "axes.labelcolor": "#0b0b0b", "xtick.color": "#52514e", "ytick.color": "#52514e",
                     "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "savefig.dpi": 200, "savefig.bbox": "tight", "legend.frameon": False})
BLUE, ORANGE, AQUA, YELLOW, GRAY, INK, MUTED = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#a3a29c", "#0b0b0b", "#52514e"
KO = {"recon": "정찰", "transport": "수송", "relay": "통신중계"}

R = json.load(open(os.path.join(ROOT, "results", "results.json"))); EPS = R["eps"]
M = E.load_missions(); C = M["common"]; CAT = E.load_catalog()
A = []
for f in sorted(glob.glob(os.path.join(ROOT, "sitl", "results", "A_*.json"))):
    r = json.load(open(f)); _, mk, role, wind = os.path.basename(f)[:-5].split("_"); r.update(role=role, wind=wind); A.append(r)
B = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(ROOT, "sitl", "results_calibration", "B_*.json")))]
getA = lambda mk, role, wind: next(r for r in A if r["mission"] == mk and r["role"] == role and r["wind"] == wind)
label = lambda cid: cid.replace("LiIon_6S2P_8400_P42A", "Li-ion 6S2P").replace("LiIon_6S3P_12600_P42A", "Li-ion 6S3P").replace("LiPo_6S_", "LiPo ").replace("000", " Ah").replace("_", " ").replace("+", " · ")
def save(fig, name):
    fig.savefig(os.path.join(HERE, name)); plt.close(fig); print(name)

# ---------- Fig 1: method pipeline
def fig_pipeline():
    fig, ax = plt.subplots(figsize=(11, 2.7)); ax.set_xlim(0, 101.5); ax.set_ylim(0, 26); ax.axis("off")
    steps = [("임무 정의", "거리 · 체공 · 탑재체\n시간창 종류"), ("STL 명세", "도착 · 체공 · 복귀 기한\n배터리 예비 20%"),
             ("사전 검사", "추력/중량 ≥ 2\n시험표 외삽 금지"), ("SMC", "N = 26,492회\n공통 난수"),
             ("판정", "$\\hat{p}$ − ε ≥ 0.95\n→ 충족"), ("구성 선택", "충족 조합 중\n최경량")]
    w, gap = 14.0, 2.9
    for i, (h, s) in enumerate(steps):
        x = 1 + i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, 8), w, 14, boxstyle="round,pad=0.2,rounding_size=1.2", fc="#eef4fc" if i in (1, 3) else "white", ec=BLUE if i in (1, 3) else MUTED, lw=1.2))
        ax.text(x + w / 2, 18.3, h, ha="center", va="center", fontsize=11, fontweight="bold", color=INK)
        ax.text(x + w / 2, 12.3, s, ha="center", va="center", fontsize=8, color=MUTED, linespacing=1.4)
        if i < len(steps) - 1: ax.annotate("", (x + w + gap - 0.3, 15), (x + w + 0.3, 15), arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.2))
    ax.text(1 + 3 * (w + gap) + w / 2, 3.5, "불확실성: 배터리 실용량 · 풍속 · 풍향 · 전력 손실", ha="center", fontsize=8.5, color=BLUE)
    ax.annotate("", (1 + 3 * (w + gap) + w / 2, 7.6), (1 + 3 * (w + gap) + w / 2, 5.2), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1))
    ax.text(50, 25, "PX4 SITL 검증: 선택된 구성을 실제 비행제어 소프트웨어로 비행해 판정 비교", ha="center", fontsize=8.5, color=ORANGE)
    save(fig, "fig01_pipeline.png")

# ---------- Fig 2: mission geometry
def fig_geometry():
    fig, axs = plt.subplots(1, 3, figsize=(11, 2.8))
    for ax, mk in zip(axs, ["recon", "transport", "relay"]):
        m = M["missions"][mk]; ax.set_aspect("equal"); ax.grid(False); ax.set_yticks([]); ax.spines["left"].set_visible(False)
        ax.set_xlabel("거리 (km)"); ax.set_title(KO[mk], fontsize=11, loc="left", fontweight="bold")
        ax.plot(0, 0, "s", color=INK, ms=8); ax.text(0, -0.9, "기지", ha="center", fontsize=8.5)
        tx = m["target_m"][0] / 1000
        if mk == "relay":
            fx = m["forward_unit_m"][0] / 1000; Rk = m["link_range_m"] / 1000
            for cx, nm in [(0, ""), (fx, "")]:
                ax.add_patch(Circle((cx, 0), Rk, fc="none", ec=GRAY, ls="--", lw=0.9))
            ax.plot(fx, 0, "^", color=INK, ms=8); ax.text(fx, -0.9, "전방부대", ha="center", fontsize=8.5)
            ax.plot(tx, 0, "o", color=ORANGE, ms=8); ax.annotate("중계 지점 (20분, 고정 시간창)", (tx, 0.15), (tx, 4.3), ha="center", fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
            ax.text(fx / 2, -4.2, f"통신거리 {Rk:.1f} km", ha="center", fontsize=8, color=MUTED)
            ax.set_xlim(-4, fx + 4); ax.set_ylim(-4.6, 5); ax.set_xticks([0, 3, 6])
        else:
            ax.plot(tx, 0, "o", color=ORANGE, ms=8)
            txt = "감시 목표\n(5분)" if mk == "recon" else "투하 지점\n(60초 정지 후 투하)"
            ax.text(tx, 0.6, txt, ha="center", fontsize=8, va="bottom"); ax.set_xlim(-1.5, 6.5); ax.set_ylim(-2, 2.6)
            fl = m.get("flight", {}); v = fl.get("cmd_speed_mps", C["cmd_speed_mps"]); th = fl.get("tilt_max_deg", C["tilt_max_deg"])
            ax.text(tx / 2, -1.6, f"지령 {v:.0f} m/s · 최대 기울기 {th:.0f}°", ha="center", fontsize=8, color=MUTED)
        ax.annotate("", (tx - 0.25, 0), (0.25, 0), arrowprops=dict(arrowstyle="<->", color=BLUE, lw=1.2))
    save(fig, "fig02_missions.png")

# ---------- Fig 3: STL time windows
def fig_stl_windows():
    fig, ax = plt.subplots(figsize=(9, 2.8)); ax.grid(axis="y", visible=False)
    rows = []
    for i, mk in enumerate(["recon", "transport", "relay"]):
        t = E.timing(M["missions"][mk], C); Ta, Th, Tr, H = (t[k] / 60 for k in ("Ta", "Th", "Tr", "H")); y = 2 - i
        if mk == "relay":
            bars = [(0, Ta, "#d9e7f8", "이동"), (Ta, Th, BLUE, "G 통신 유지 (고정)"), (Ta + Th, Tr, YELLOW, "F 복귀")]
        else:
            bars = [(0, Ta, ORANGE, "F 도착 기한"), (Ta, Th, BLUE, "G 체공"), (Ta + Th, Tr, YELLOW, "F 복귀 기한")]
        for x0, w, c, nm in bars:
            ax.barh(y, w, left=x0, height=0.42, color=c, edgecolor="white", lw=2)
            if w > 2.5: ax.text(x0 + w / 2, y, nm, ha="center", va="center", fontsize=8, color="white" if c in (BLUE, ORANGE) else INK)
        ax.plot([0, H], [y - 0.32] * 2, color=AQUA, lw=2); ax.text(H + 0.3, y - 0.32, f"G 배터리 ≥ 20%  (H = {H:.1f}분)", fontsize=7.5, va="center", color=AQUA)
        rows.append(KO[mk])
    ax.set_yticks([2, 1, 0], rows); ax.set_xlabel("임무 시간 (분)"); ax.set_xlim(0, 40)
    ax.set_title("임무별 STL 시간 구조: 정찰·수송은 도착 시점부터(상대), 통신중계는 계획 시각에 고정(절대)", fontsize=9.5, loc="left")
    save(fig, "fig03_stl_windows.png")

# ---------- Fig 4: recon P vs mass (battery-only vs full STL)
def fig_recon_scatter():
    cs = sorted([c for c in R["missions"]["recon"]["configs"] if "p" in c], key=lambda c: c["takeoff_g"])
    x = np.array([c["takeoff_g"] / 1000 for c in cs]); ps = np.array([c["p"]["spec"] for c in cs]); pr = np.array([c["p"]["reserve"] for c in cs])
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ax.axhspan(0.95 + EPS, 1.005, color="#e5f4e4", zorder=0); ax.text(5.45, 0.958, "충족 ($\\hat{p}$ − ε ≥ 0.95)", ha="right", fontsize=8, color="#2e6b2e")
    ax.scatter(x, pr, s=34, marker="s", facecolor="white", edgecolor=GRAY, lw=1.2, label="배터리 예비 조건만", zorder=3)
    ok = ps - EPS >= 0.95
    ax.scatter(x[ok], ps[ok], s=40, color=BLUE, edgecolor="white", lw=1, label="STL 전체 명세 (충족)", zorder=4)
    ax.scatter(x[~ok], ps[~ok], s=40, color=ORANGE, edgecolor="white", lw=1, label="STL 전체 명세 (미충족)", zorder=4)
    i0 = 0; i1 = int(np.argmax(ok))
    ax.annotate(f"배터리 기준 최경량\n{x[i0]:.2f} kg, P(φ) = {ps[i0]:.3f}", (x[i0], ps[i0]), (2.85, 0.70), fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
    ax.annotate(f"STL 기준 최경량\n{x[i1]:.2f} kg, P(φ) = {ps[i1]:.3f}", (x[i1], ps[i1]), (3.55, 0.84), fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
    ax.set_xlabel("이륙중량 (kg)"); ax.set_ylabel("만족확률"); ax.set_ylim(0.65, 1.005); ax.legend(loc="lower right", fontsize=8.5)
    ax.set_title("정찰: 배터리만 보면 39개 모두 충족, 시간 조건까지 보면 28개만 충족", fontsize=10, loc="left")
    save(fig, "fig04_recon_p_vs_mass.png")

# ---------- Fig 5: three missions small multiples
def fig_three_missions():
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.4), sharey=True)
    for ax, mk in zip(axs, ["recon", "transport", "relay"]):
        cs = sorted([c for c in R["missions"][mk]["configs"] if "p" in c], key=lambda c: c["takeoff_g"])
        x = np.array([c["takeoff_g"] / 1000 for c in cs]); p = np.array([c["p"]["spec"] for c in cs]); ok = p - EPS >= 0.95
        ax.axhline(0.95 + EPS, color=GRAY, lw=0.8, ls="--")
        ax.scatter(x[~ok], p[~ok], s=24, color=ORANGE, edgecolor="white", lw=0.8)
        ax.scatter(x[ok], p[ok], s=24, color=BLUE, edgecolor="white", lw=0.8)
        b = int(np.argmax(ok)); ax.scatter([x[b]], [p[b]], s=110, facecolor="none", edgecolor=INK, lw=1.4, zorder=5)
        ax.annotate(f"추천 {x[b]:.2f} kg", (x[b], p[b]), (x[b] + 0.25, p[b] - 0.12), fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
        ax.set_title(f"{KO[mk]} (후보 {len(cs)}개, 충족 {ok.sum()}개)", fontsize=10, loc="left"); ax.set_xlabel("이륙중량 (kg)")
    axs[0].set_ylabel("만족확률 P(φ)"); axs[0].set_ylim(-0.03, 1.03)
    save(fig, "fig05_three_missions.png")

# ---------- Fig 6: per-clause probabilities, recon lightest configs
def fig_clauses():
    cs = sorted([c for c in R["missions"]["recon"]["configs"] if "p" in c], key=lambda c: c["takeoff_g"])[:11]
    keys = [("reach", "도착", ORANGE), ("hold", "체공", AQUA), ("return", "복귀", YELLOW), ("reserve", "배터리 예비", GRAY)]
    fig, ax = plt.subplots(figsize=(10, 3.8)); w = 0.19; xs = np.arange(len(cs))
    for k, (key, nm, col) in enumerate(keys):
        ax.bar(xs + (k - 1.5) * w, [c["p"][key] for c in cs], w - 0.02, color=col, label=nm)
    ax.plot(xs, [c["p"]["spec"] for c in cs], "o-", color=BLUE, lw=2, ms=6, label="전체 φ", zorder=5)
    ax.axhline(0.96, color=MUTED, lw=0.8, ls="--")
    ax.set_xticks(xs, [f"{c['takeoff_g']/1000:.2f} kg\n{label(c['id']).split(' · ')[-1]}" for c in cs], fontsize=7.5)
    ax.text(len(cs) - 0.5, 0.963, "충족 기준 0.96", fontsize=7.5, color=MUTED, ha="right", va="bottom")
    ax.set_ylim(0.6, 1.02); ax.set_ylabel("만족확률"); ax.legend(ncol=5, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16))
    ax.set_title("정찰: 가벼운 조합은 배터리(회색)는 충분하지만 도착·복귀 기한에서 확률이 떨어진다", fontsize=10, loc="left")
    save(fig, "fig06_recon_clauses.png")

# ---------- Fig 7: single airframe vs tailored
def fig_single_vs_tailored():
    ok = {mk: {c["id"]: c for c in R["missions"][mk]["configs"] if "p" in c and c["p"]["spec"] - EPS >= 0.95} for mk in R["missions"]}
    common = set.intersection(*[set(v) for v in ok.values()]); u = min(common, key=lambda i: sum(ok[mk][i]["takeoff_g"] for mk in ok))
    mks = ["recon", "transport", "relay"]; tail = [min(ok[mk].values(), key=lambda c: c["takeoff_g"])["takeoff_g"] / 1000 for mk in mks]
    single = [ok[mk][u]["takeoff_g"] / 1000 for mk in mks]
    fig, ax = plt.subplots(figsize=(6.5, 3.6)); xs = np.arange(3)
    ax.bar(xs - 0.18, tail, 0.34, color=BLUE, label="임무별 맞춤 구성"); ax.bar(xs + 0.18, single, 0.34, color=GRAY, label=f"단일 기체 ({label(u)})")
    for i in range(3):
        ax.text(xs[i] + 0.18, single[i] + 0.05, f"+{single[i]-tail[i]:.2f} kg\n(+{100*(single[i]/tail[i]-1):.0f}%)", ha="center", fontsize=8)
        ax.text(xs[i] - 0.18, tail[i] + 0.05, f"{tail[i]:.2f}", ha="center", fontsize=8)
    ax.set_xticks(xs, [KO[m] for m in mks]); ax.set_ylabel("이륙중량 (kg)"); ax.set_ylim(0, 5.6); ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
    ax.set_title("세 임무를 하나의 기체로 감당할 때의 초과 중량", fontsize=10, loc="left")
    save(fig, "fig07_single_vs_tailored.png")

# ---------- Fig 8: mechanism, max airspeed vs mass (tilt 35 deg)
def fig_max_airspeed():
    m = M["missions"]["recon"]; Cm = E.common_for(m, C)
    cs = [c for c in R["missions"]["recon"]["configs"] if "p" in c]; xs, vs, ps = [], [], []
    for c in cs:
        cfg = dict(motor=c["motor"], prop=c["prop"], battery=c["battery"]); Af, At = E.drag_areas(cfg, CAT, Cm)
        W = c["takeoff_g"] / 1000 * E.G; Tmax = 4 * CAT["bench"][(c["motor"], c["prop"])][-1][0] / 1000 * E.G
        xs.append(c["takeoff_g"] / 1000); vs.append(E.max_airspeed(W, Tmax, Af, At, Cm)); ps.append(c["p"]["spec"])
    xs, vs, ps = map(np.array, (xs, vs, ps)); ok = ps - EPS >= 0.95
    fig, ax = plt.subplots(figsize=(7, 3.8))
    for v, nm in [(25, "지령 20 + 역풍 5 m/s"), (28, "지령 20 + 역풍 8 m/s")]:
        ax.axhline(v, color=MUTED, lw=0.9, ls="--"); ax.text(5.45, v + 0.25, f"필요 대기속도 {v} m/s ({nm})", ha="right", fontsize=8, color=MUTED)
    ax.scatter(xs[~ok], vs[~ok], s=30, color=ORANGE, edgecolor="white", label="STL 미충족"); ax.scatter(xs[ok], vs[ok], s=30, color=BLUE, edgecolor="white", label="STL 충족")
    ax.set_xlabel("이륙중량 (kg)"); ax.set_ylabel("최고 대기속도 (m/s)"); ax.legend(fontsize=8, loc="lower right")
    ax.set_title("최대 기울기 35°에서 무거운 기체일수록 맞바람을 뚫는 속도가 높다", fontsize=10, loc="left")
    save(fig, "fig08_max_airspeed.png")

# ---------- Fig 9: PX4 recon, distance to target vs time (head 5 m/s)
def fig_px4_recon():
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True)
    tm = E.timing(M["missions"]["recon"], C); Ta = tm["Ta"] / 60
    for ax, wind, title in [(axs[0], "head5", "역풍 5 m/s"), (axs[1], "tail5", "순풍 5 m/s (복귀 시 역풍)")]:
        for role, col, nm in [("pass", BLUE, "3.33 kg (STL 추천)"), ("marginal", ORANGE, "2.71 kg (배터리 기준)")]:
            r = getA("recon", role, wind); tc = r["t_climb_s"]
            t = np.array(r["trace"]["t"]) - tc; d = np.hypot(np.array(r["trace"]["x"]), np.array(r["trace"]["y"])) / 1000
            tmo = np.array(r["trace_model"]["t"]); dmo = np.hypot(np.array(r["trace_model"]["x"]), np.array(r["trace_model"]["y"])) / 1000
            ax.plot(t / 60, d, color=col, lw=2, label=f"{nm} · PX4"); ax.plot(tmo / 60, dmo, color=col, lw=1.2, ls="--", label=f"{nm} · 모델")
        ax.axvline(Ta, color=MUTED, lw=0.9); ax.text(Ta + 0.1, 0.3, "도착 기한\n4.58분", fontsize=8, color=MUTED)
        H = tm["H"] / 60; ax.axvline(H, color=MUTED, lw=0.9); ax.text(H + 0.1, 0.3, "복귀\n기한", fontsize=8, color=MUTED)
        ax.set_xlim(0, 16); ax.set_xlabel("임무 시간 (분)"); ax.set_title(title, fontsize=10, loc="left")
    axs[0].set_ylabel("기지로부터 거리 (km)"); h, l = axs[0].get_legend_handles_labels(); fig.legend(h, l, fontsize=8, loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.08))
    save(fig, "fig09_px4_recon_tracks.png")

# ---------- Fig 10: PX4 SoC vs time (transport representative + recon)
def fig_px4_soc():
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.4), sharey=True)
    for ax, (mk, role, wind, title) in zip(axs, [("transport", "pass", "head8", "수송 추천 조합 · 역풍 8 m/s"), ("relay", "pass", "head8", "통신중계 추천 조합 · 역풍 8 m/s")]):
        r = getA(mk, role, wind); tc = r["t_climb_s"]
        ax.plot((np.array(r["trace"]["t"]) - tc) / 60, 100 * np.array(r["trace"]["soc"]), color=BLUE, lw=2, label="PX4 SITL")
        ax.plot(np.array(r["trace_model"]["t"]) / 60, 100 * np.array(r["trace_model"]["soc"]), color=ORANGE, lw=1.4, ls="--", label="설계모형")
        ax.axhline(20, color=MUTED, lw=0.9, ls=":"); ax.text(0.2, 21.5, "예비 20%", fontsize=8, color=MUTED)
        ax.set_title(title, fontsize=10, loc="left"); ax.set_xlabel("임무 시간 (분)")
    axs[0].set_ylabel("배터리 잔량 (%)"); axs[0].set_ylim(0, 102); axs[0].legend(fontsize=8)
    save(fig, "fig10_px4_soc.png")

# ---------- Fig 11: energy parity
def fig_energy_parity():
    fig, ax = plt.subplots(figsize=(5, 4.6))
    groups = [("수송·통신중계 (결정적)", [r for r in A if r["mission"] != "recon"], BLUE, "o"), ("정찰 (결정적)", [r for r in A if r["mission"] == "recon"], ORANGE, "o"), ("보정 실험 (몬테카를로)", B, AQUA, "^")]
    lo, hi = 60, 250
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=0.9); ax.fill_between([lo, hi], [lo * 1.0, hi * 1.0], [lo * 1.05, hi * 1.05], color="#eeeeea", zorder=0)
    ax.text(hi * 0.97, hi * 1.0, "y = x", fontsize=8, color=MUTED, ha="right", va="top"); ax.text(hi * 0.83, hi * 0.9 * 1.05 + 4, "+5%", fontsize=8, color=MUTED)
    for nm, rs, col, mk in groups:
        ax.scatter([r["energy_Wh_model"] for r in rs], [r["energy_Wh_sitl"] for r in rs], s=26, color=col, marker=mk, edgecolor="white", lw=0.8, label=f"{nm}, {len(rs)}회")
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.set_aspect("equal"); ax.set_xlabel("설계모형 사용 에너지 (Wh)"); ax.set_ylabel("PX4 SITL 사용 에너지 (Wh)")
    ax.legend(fontsize=7.5, loc="upper left"); ax.set_title("에너지: PX4가 0.7–8.5% 더 쓴다", fontsize=10, loc="left")
    save(fig, "fig11_energy_parity.png")

# ---------- Fig 12: calibration MC robustness agreement
def fig_mc_rob():
    fig, ax = plt.subplots(figsize=(5, 4.6))
    xm = np.array([r["rob_model"]["spec"] for r in B]); xs = np.array([r["rob_sitl"]["spec"] for r in B]); ag = (xm > 0) == (xs > 0)
    ax.axhline(0, color=MUTED, lw=0.8); ax.axvline(0, color=MUTED, lw=0.8); lo, hi = min(xm.min(), xs.min()) - 0.05, max(xm.max(), xs.max()) + 0.05
    ax.plot([lo, hi], [lo, hi], color=GRAY, lw=0.8, ls="--")
    ax.fill_between([0, hi], [lo, lo], [0, 0], color="#fbebeb", zorder=0); ax.text(hi - 0.01, lo + 0.02, "모델 만족 · PX4 위반", ha="right", fontsize=8, color="#a33")
    ax.scatter(xm[ag], xs[ag], s=30, color=BLUE, edgecolor="white", label=f"판정 일치 {ag.sum()}회"); ax.scatter(xm[~ag], xs[~ag], s=40, color=ORANGE, edgecolor="white", label=f"불일치 {(~ag).sum()}회")
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.set_aspect("equal"); ax.set_xlabel("설계모형 여유도 ρ(φ)"); ax.set_ylabel("PX4 SITL 여유도 ρ(φ)")
    ax.legend(fontsize=8, loc="upper left"); ax.set_title("보정 실험 30회: 불일치는 여유도 0 근처에서만", fontsize=10, loc="left")
    save(fig, "fig12_mc_robustness.png")

# ---------- Fig 13: per-run arrival time model vs PX4 (recon 12 runs)
def fig_arrival():
    rs = [r for r in A if r["mission"] == "recon"]; order = ["calm", "cross8", "head5", "tail5", "head8", "tail8"]
    WK = {"calm": "무풍", "cross8": "측풍 8", "head5": "역풍 5", "tail5": "순풍 5", "head8": "역풍 8", "tail8": "순풍 8"}
    fig, ax = plt.subplots(figsize=(8, 3.4)); xs = np.arange(len(order))
    for k, (role, col, nm) in enumerate([("pass", BLUE, "3.33 kg"), ("marginal", ORANGE, "2.71 kg")]):
        sel = {r["wind"]: r for r in rs if r["role"] == role}; off = (k - 0.5) * 0.3
        ax.bar(xs + off, [sel[w]["t_arrive_s"] / 60 for w in order], 0.28, color=col, label=f"{nm} · PX4")
        ax.scatter(xs + off, [sel[w]["t_arrive_model"] / 60 for w in order], marker="_", s=180, color=INK, lw=2, zorder=5, label="설계모형" if k == 0 else None)
    ax.axhline(E.timing(M["missions"]["recon"], C)["Ta"] / 60, color="#c33", lw=1, ls="--"); ax.text(5.6, 4.62, "도착 기한 4.58분", fontsize=8, color="#c33", ha="right")
    ax.set_xticks(xs, [WK[w] for w in order]); ax.set_ylabel("목표 도착 시각 (분)"); ax.set_ylim(3.5, 6.5); ax.legend(fontsize=8, loc="upper left", ncol=3)
    ax.set_title("정찰 목표 도착 시각: 설계모형(가로선)과 PX4(막대)", fontsize=10, loc="left")
    save(fig, "fig13_px4_arrival.png")

if __name__ == "__main__":
    for f in [fig_pipeline, fig_geometry, fig_stl_windows, fig_recon_scatter, fig_three_missions, fig_clauses, fig_single_vs_tailored,
              fig_max_airspeed, fig_px4_recon, fig_px4_soc, fig_energy_parity, fig_mc_rob, fig_arrival]:
        f()
