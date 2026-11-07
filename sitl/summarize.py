"""Build docs/RESULTS.md (SMC + PX4 SITL tables) and sitl/results/summary.json from result files."""
import glob, json, os, math
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
R = json.load(open(os.path.join(ROOT, "results", "results.json")))
KO = {"recon": "정찰", "transport": "수송", "relay": "통신중계"}
WK = {"calm": "무풍", "head8": "역풍 8", "tail8": "순풍 8", "cross8": "측풍 8", "head5": "역풍 5", "tail5": "순풍 5"}
RK = {"pass": "통과", "marginal": "경계", "lightest": "보류"}
short = lambda cid: cid.replace("_", " ").replace("+", " · ")
L = ["# 결과", "", f"## 1. SMC (Python, ε = {R['eps']}, δ = {R['delta']}, N = {R['N']:,}, 공통 난수)", ""]
L += ["| 임무 | 사전 검사 통과 | 충족 (P(φ) − ε ≥ 0.95) | 가장 가벼운 충족 조합 | P(φ) | 이륙중량 |", "|---|---|---|---|---|---|"]
for mk, M in R["missions"].items():
    ev = [c for c in M["configs"] if "p" in c]; good = sorted([c for c in ev if c["p"]["spec"] - R["eps"] >= 0.95], key=lambda c: c["takeoff_g"])
    g = good[0]
    L.append(f"| {KO[mk]} | {len(ev)} / 182 | {len(good)} | {short(g['id'])} | {g['p']['spec']:.4f} | {g['takeoff_g']/1000:.2f} kg |")
L += ["", "각 임무의 상위 5개 조합은 다음과 같습니다(P(φ) 내림차순, 같으면 가벼운 순).", ""]
for mk, M in R["missions"].items():
    L += [f"**{KO[mk]}**", "", "| 조합 | P(φ) | 도착 | 체공 | 복귀 | 예비 | 이륙중량 | T/W | 최저 SoC 하위 5% |", "|---|---|---|---|---|---|---|---|---|"]
    for c in [c for c in M["configs"] if "p" in c][:5]:
        p = c["p"]
        L.append(f"| {short(c['id'])} | {p['spec']:.4f} | {p['reach']:.4f} | {p['hold']:.4f} | {p['return']:.4f} | {p['reserve']:.4f} | {c['takeoff_g']/1000:.2f} kg | {c['tw']:.2f} | {100*c['min_soc_p05']:.1f}% |")
    L.append("")
A = []
for f in sorted(glob.glob(os.path.join(HERE, "results", "A_*.json"))):
    r = json.load(open(f)); _, mk, role, wind = os.path.basename(f)[:-5].split("_"); r.update(role=role, wind=wind); A.append(r)
B = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(HERE, "results_calibration", "B_*.json")))]   # calibration experiment
summ = dict(A=[{k: v for k, v in r.items() if not k.startswith("trace")} for r in A])
if A:
    L += ["## 2. PX4 SITL 결정적 대조", "",
          "실험 조건: PX4 v1.15.4 SIH. 항력·바람 패치를 적용했고, 배터리는 공칭값, 설치 손실은 0입니다. 모델 쪽에는 PX4로 보정한 비행제어 몫 5%가 들어 있습니다(PX4 비행에는 이 몫이 원래 들어 있음). 바람 단위는 m/s이며, 풍향은 바깥 구간(기지 → 목표) 기준입니다.", "",
          "| 임무 | 조합 | 바람 | 도착 (분) 모델 / SITL | 비행 종료 (분) 모델 / SITL | 에너지 (Wh) 모델 / SITL | 차이 | φ 여유도 모델 / SITL | 판정 |",
          "|---|---|---|---|---|---|---|---|---|"]
    des, agree = [], 0
    for r in A:
        de = 100 * (r["energy_Wh_sitl"] - r["energy_Wh_model"]) / r["energy_Wh_model"]; des.append(de)
        ag = (r["rob_model"]["spec"] > 0) == (r["rob_sitl"]["spec"] > 0); agree += ag
        ta = "–" if r["t_arrive_s"] is None else f"{r['t_arrive_s']/60:.1f}"
        L.append(f"| {KO[r['mission']]} | {RK[r['role']]}: {short(r['config'])} | {WK[r['wind']]} | {r['t_arrive_model']/60:.1f} / {ta} | {r['t_end_model']/60:.1f} / {r['t_end_sitl']/60:.1f} | {r['energy_Wh_model']:.1f} / {r['energy_Wh_sitl']:.1f} | {de:+.1f}% | {r['rob_model']['spec']:+.3f} / {r['rob_sitl']['spec']:+.3f} | {'일치' if ag else '불일치'} |")
    L += ["", f"- **판정 일치:** {agree} / {len(A)}",
          f"- **에너지 차이 (SITL − 모델):** 평균 {sum(des)/len(des):+.1f}%, 범위 {min(des):+.1f}% ~ {max(des):+.1f}%", ""]
    summ["A_stats"] = dict(n=len(A), agree=agree, de_mean=sum(des) / len(des), de_min=min(des), de_max=max(des))
if B:
    RC = json.load(open(os.path.join(ROOT, "results", "results_calibration_flight.json")))
    pB = {c['id']: c['p']['spec'] for c in RC['missions']['recon']['configs'] if 'p' in c}[B[0]['config']]
    agree = sum((r["rob_model"]["spec"] > 0) == (r["rob_sitl"]["spec"] > 0) for r in B)
    de = [100 * (r["energy_Wh_sitl"] - r["energy_Wh_model"]) / r["energy_Wh_model"] for r in B]
    ps = sum(r["rob_sitl"]["spec"] > 0 for r in B) / len(B); pm = sum(r["rob_model"]["spec"] > 0 for r in B) / len(B)
    L += ["## 3. 보정 실험: PX4 몬테카를로 대조", "",
          "논문의 임무가 아니라 모델 보정용 비행입니다. 비행 프로필은 `engine/calibration_flight.json`(5 km 왕복, 20분 체공, 지령 12 m/s, 기울기 45°)입니다. 체공이 길어 자세제어로 생기는 전력 몫이 잘 드러납니다.", "",
          f"경계 조합 {short(B[0]['config'])}을 썼습니다(모델 P(φ) = {pB:.3f}). SMC와 같은 난수열의 처음 {len(B)}회를 PX4로 비행했고, 회차마다 풍속·풍향·실용량·설치 손실이 SMC와 같습니다. 비행제어 몫 5%는 다른 경계 조합(MN5008 KV400 · P15x5 · Li-ion 6S3P)의 30회 비행(`sitl/results_uncalibrated/`)에서 정했으므로, 이 30회는 그 보정에 대한 독립 검증입니다.", "",
          f"- **회차별 전체 명세 판정 일치:** {agree} / {len(B)}",
          f"- **만족 비율:** SITL {ps:.3f}, 모델 {pm:.3f}",
          f"- **에너지 차이 (SITL − 모델):** 평균 {sum(de)/len(de):+.1f}%, 범위 {min(de):+.1f}% ~ {max(de):+.1f}%", ""]
    dis = [r for r in B if (r["rob_model"]["spec"] > 0) != (r["rob_sitl"]["spec"] > 0)]
    if dis:
        L.append(f"판정이 엇갈린 회차는 다음과 같습니다. 모두 '모델 만족 → SITL 위반' 방향이고, 모델 여유도가 {max(r['rob_model']['spec'] for r in dis):.2f} 이하인 회차입니다. 회차마다 SITL 여유도가 평균 {sum(r['rob_model']['spec']-r['rob_sitl']['spec'] for r in B)/len(B):.2f} 낮습니다(평균 에너지 차이 {sum(r['energy_Wh_sitl']/r['energy_Wh_model']-1 for r in B)/len(B)*100:+.1f}%가 SoC 예비 절에서 나타난 몫).")
        for r in dis:
            L.append(f"- 풍속 {r['wind_mps']:.1f} m/s, 풍향 {math.degrees(r['wind_dir_rad']):.0f}°, 여유도 모델 {r['rob_model']['spec']:+.3f} / SITL {r['rob_sitl']['spec']:+.3f}")
        L.append("")
    summ["B"] = dict(n=len(B), agree=agree, p_sitl=ps, p_model=pm, de_mean=sum(de) / len(de), de_min=min(de), de_max=max(de))
# ---- section 4: recon, where the time clauses change the selection
MM = R["missions"]["recon"]; eps = R["eps"]
ev = sorted([c for c in MM["configs"] if "p" in c], key=lambda c: c["takeoff_g"])
ok = [c for c in ev if c["p"]["spec"] - eps >= 0.95]; okr = [c for c in ev if c["p"]["reserve"] - eps >= 0.95]
tb = [c for c in ev if c["p"]["reserve"] - c["p"]["spec"] > 0.01]
L += ["## 4. 정찰: 시간 조건이 선택을 바꾸는 경우", "",
      "정찰은 지령 대지속도 20 m/s(PX4 `MPC_XY_CRUISE` 상한), 최대 기울기 35°(ArduCopter `ANGLE_MAX` 기본 30°와 PX4 `MPC_TILTMAX_AIR` 기본 45° 사이), 감시 5분입니다(`engine/missions.json`의 `flight`). 수송·통신중계는 12 m/s, 45°입니다.", "",
      f"- **사전 검사 통과:** {len(ev)}개. 배터리 예비 조건만 보면 {len(okr)}개 모두 충족입니다.",
      f"- **STL 전체 명세로 보면:** {len(ok)}개만 충족입니다. 시간 조건 때문에 {len(okr)-len(ok)}개가 충족에서 탈락했고, 만족확률이 0.01 넘게 떨어진 조합은 {len(tb)}개입니다.",
      f"- **배터리만 볼 때 최경량:** {short(okr[0]['id'])} ({okr[0]['takeoff_g']/1000:.2f} kg), 실제 P(φ) = {okr[0]['p']['spec']:.3f}",
      f"- **STL로 볼 때 최경량:** {short(ok[0]['id'])} ({ok[0]['takeoff_g']/1000:.2f} kg), P(φ) = {ok[0]['p']['spec']:.4f}", "",
      "| 조합 | 이륙중량 | 도착 | 체공 | 복귀 | 예비 | 전체 φ |", "|---|---|---|---|---|---|---|"]
for c in ev[:12]:
    p = c["p"]; L.append(f"| {short(c['id'])} | {c['takeoff_g']/1000:.2f} kg | {p['reach']:.3f} | {p['hold']:.3f} | {p['return']:.3f} | {p['reserve']:.3f} | {p['spec']:.3f} |")
L.append("")
RS = [r for r in A if r["mission"] == "recon"]
if RS:
    L += ["**PX4 SITL 대조 (도착 절 포함)**", "", "| 조합 | 바람 | 도착 (분) 모델 / SITL | 도착 절 여유도 모델 / SITL | φ 여유도 모델 / SITL | 판정 |", "|---|---|---|---|---|---|"]
    ag = 0
    for r in RS:
        a_ = (r["rob_model"]["spec"] > 0) == (r["rob_sitl"]["spec"] > 0); ag += a_
        ta = "–" if r["t_arrive_s"] is None else f"{r['t_arrive_s']/60:.2f}"
        L.append(f"| {RK[r['role']]}: {short(r['config'])} | {WK[r['wind']]} | {r['t_arrive_model']/60:.2f} / {ta} | {r['rob_model']['reach']:+.3f} / {r['rob_sitl']['reach']:+.3f} | {r['rob_model']['spec']:+.3f} / {r['rob_sitl']['spec']:+.3f} | {'일치' if a_ else '불일치'} |")
    L += ["", f"- **판정 일치:** {ag} / {len(RS)}", ""]
open(os.path.join(ROOT, "docs", "RESULTS.md"), "w").write("\n".join(L) + "\n")
json.dump(summ, open(os.path.join(HERE, "results", "summary.json"), "w"), ensure_ascii=False, indent=1)
print("\n".join(L))
