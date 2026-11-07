"""Timed-automaton view of the mission phases (explanatory figure, not used for verification).
Standard notation: locations = circles (name + invariant), initial arrow, accepting location = double circle,
edges labelled  guard / reset.
usage: python3 figures/make_automaton.py -> figures/fig14_timed_automaton.png"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch
HERE = os.path.dirname(os.path.abspath(__file__))
plt.rcParams.update({"font.family": "Noto Sans CJK KR", "savefig.dpi": 220, "savefig.bbox": "tight", "mathtext.fontset": "dejavusans"})
INK, MUTED, RED = "#0b0b0b", "#52514e", "#c33"
R = 4.2  # location radius

def loc(ax, x, y, name, inv="", accept=False, col=INK):
    ax.add_patch(Circle((x, y), R, fc="white", ec=col, lw=1.6))
    if accept: ax.add_patch(Circle((x, y), R - 0.8, fc="none", ec=col, lw=1.2))
    ax.text(x, y + 0.6, name[0], ha="center", va="center", fontsize=11, color=col)          # symbol, e.g. l0
    ax.text(x, y - 1.6, name[1], ha="center", va="center", fontsize=8.5, color=col)         # Korean phase name
    if inv: ax.text(x, y + R + 0.7, inv, ha="center", va="bottom", fontsize=9, color=MUTED, bbox=dict(fc="#f3f2ee", ec="none", pad=1.5))

def edge(ax, p, q, label, col=INK, rad=0.0, lx=0, ly=1.0, ls="-", ha="center"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=13, color=col, lw=1.2, ls=ls,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))
    ax.text((p[0] + q[0]) / 2 + lx, (p[1] + q[1]) / 2 + ly, label, ha=ha, va="bottom", fontsize=9, color=col)

def chain(ax, title, locs, edges, fails, note, y=10):
    ax.set_xlim(-8, 112); ax.set_ylim(-16, 26); ax.set_aspect("equal"); ax.axis("off")
    ax.text(-8, 24.5, title, fontsize=10.5, fontweight="bold")
    xs = [8 + i * 24 for i in range(len(locs))]
    for x, (nm, inv, acc) in zip(xs, locs): loc(ax, x, y, nm, inv, acc)
    ax.add_patch(FancyArrowPatch((xs[0] - R - 6, y), (xs[0] - R, y), arrowstyle="-|>", mutation_scale=13, color=INK, lw=1.2))
    ax.text(xs[0] - R - 6, y + 0.8, edges[0], fontsize=9, va="bottom")
    for i, lab in enumerate(edges[1:]):
        edge(ax, (xs[i] + R, y), (xs[i + 1] - R, y), lab)
    # violation sink
    sx, sy = xs[len(xs) // 2] - 12, -9
    ax.add_patch(Circle((sx, sy), R - 0.6, fc="#fbebeb", ec=RED, lw=1.6)); ax.text(sx, sy, "$\\ell_\\bot$\n위반", ha="center", va="center", fontsize=9, color=RED)
    for i, lab in fails:
        x = xs[i]; ex, ey = sx + (x - sx) * 0.12, sy + R - 0.6
        ax.add_patch(FancyArrowPatch((x, y - R), (ex, ey), arrowstyle="-|>", mutation_scale=11, color=RED, lw=1, ls="--", shrinkA=0, shrinkB=0))
        mx, my = (x + ex) / 2, (y - R + ey) / 2
        left = x < sx or abs(x - sx) < 15
        ax.text(mx + (-1.2 if left else 1.2), my, lab, fontsize=8.3, color=RED, ha="right" if left else "left", va="center")
    ax.text(111, -9, note, fontsize=8.3, color=RED, ha="right", va="center")

fig, axs = plt.subplots(2, 1, figsize=(12, 8.2))
chain(axs[0], "(a) 정찰 (수송도 같은 구조: 기한 7.6분, 정지 1분)",
      [(("$\\ell_0$", "이동"), "$c \\leq 4.6$", False), (("$\\ell_1$", "체공"), "$c \\leq 5$", False),
       (("$\\ell_2$", "복귀"), "$c \\leq 4.6$", False), (("$\\ell_3$", "완료"), "", True)],
      ["c := 0", "at_target\nc := 0", "$c = 5$\nc := 0", "at_home"],
      [(0, "$c > 4.6$"), (1, "$\\neg$at_target"), (2, "$c > 4.6$")], "모든 위치에서\n$\\neg$soc_ok → $\\ell_\\bot$")
chain(axs[1], "(b) 통신중계 (시계 t는 출발부터 재설정 없음 → 절대 시간)",
      [(("$\\ell_0$", "이동"), "$t \\leq 4.6$", False), (("$\\ell_1$", "대기"), "$t \\leq 4.6$", False),
       (("$\\ell_2$", "중계"), "$t \\leq 24.6$", False), (("$\\ell_3$", "복귀"), "$t \\leq 29.2$", False), (("$\\ell_4$", "완료"), "", True)],
      ["t := 0", "at_relay", "$t = 4.6$", "$t = 24.6$", "at_home"],
      [(0, "$t > 4.6$"), (2, "$\\neg$(link_base\n$\\wedge$ link_fwd)"), (3, "$t > 29.2$")], "모든 위치에서\n$\\neg$soc_ok → $\\ell_\\bot$")
fig.text(0.02, 0.0, "원: 위치(location)와 불변식(invariant). 이중 원: 수락 위치. 화살표 위: 전이 조건(guard)과 시계 재설정(reset). 시간 단위: 분.\n"
         "이 그림은 STL 명세(3.1.1절)를 읽기 쉽게 옮긴 설명용 표현이며, 검증은 STL 여유도와 SMC로 수행한다.", fontsize=8.5, color=MUTED, va="top")
fig.savefig(os.path.join(HERE, "fig14_timed_automaton.png")); print("fig14_timed_automaton.png")
