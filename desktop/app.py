"""임무형 드론 설계 검증기 (desktop).

Choose a mission, edit its conditions, compute every part combination's probability of meeting the
STL specification (statistical model checking), and inspect one combination's representative flights.
usage: python desktop/app.py
"""
import math, multiprocessing as mp, os, sys
import numpy as np
from concurrent.futures import ProcessPoolExecutor, as_completed

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget, QButtonGroup,
                               QRadioButton, QSlider)
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.patches

import core

E = core.E
matplotlib.rcParams.update({"font.family": ["Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans CJK KR", "NanumGothic", "DejaVu Sans"],
                            "axes.unicode_minus": False, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                            "axes.grid": True, "grid.color": "#e6e6e6", "axes.edgecolor": "#888888"})
LINE = {"중앙값": "#2a5db0", "하위 5%": "#d08a1c", "최악": "#c0392b"}
VERDICT_COLOR = {"충족": "#1d7a3e", "판정 보류": "#9a6a00", "미충족": "#b03030"}

STYLE = """
QWidget { font-size: 10pt; }
QMainWindow, QWidget#root { background: #ffffff; }
QGroupBox { border: 1px solid #d0d0d0; border-radius: 4px; margin-top: 10px; padding: 8px 6px 6px 6px; font-weight: bold; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; }
QPushButton { border: 1px solid #b8b8b8; border-radius: 3px; padding: 5px 14px; background: #f6f6f6; }
QPushButton:hover { background: #ececec; }
QPushButton#primary { background: #2a5db0; color: white; border-color: #2a5db0; }
QPushButton#primary:hover { background: #244f96; }
QPushButton:disabled { color: #999; background: #f0f0f0; border-color: #d6d6d6; }
QTableWidget { border: 1px solid #d0d0d0; gridline-color: #eeeeee; selection-background-color: #dbe6f7; selection-color: black; }
QHeaderView::section { background: #f4f4f4; border: none; border-bottom: 1px solid #d0d0d0; padding: 4px; }
QTabWidget::pane { border: 1px solid #d0d0d0; }
QTabBar::tab { padding: 5px 14px; border: 1px solid #d0d0d0; border-bottom: none; background: #f4f4f4; }
QTabBar::tab:selected { background: #ffffff; }
QProgressBar { border: 1px solid #c8c8c8; border-radius: 3px; height: 12px; text-align: center; font-size: 8pt; }
QProgressBar::chunk { background: #2a5db0; }
QLabel#muted { color: #666666; font-size: 9pt; }
QLabel#mono { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 9pt; }
"""


# ---------------------------------------------------------------- background work
class SMCJob(QThread):
    row = Signal(str, dict, float)
    progress = Signal(int, int)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, cfgs, mk, cat, M, N, workers):
        super().__init__(); self.args = (cfgs, mk, cat, M, N); self.workers = workers; self.stop = False; self.done = set()

    def _emit(self, res, n):
        cid, p, ms = res; self.done.add(cid)
        self.row.emit(cid, p, ms); self.progress.emit(len(self.done), n)

    def run(self):
        cfgs, mk, cat, M, N = self.args
        try:                                                   # worker processes (one per CPU core)
            if self.workers < 2: raise RuntimeError("single core")
            with ProcessPoolExecutor(max_workers=self.workers, mp_context=mp.get_context("spawn")) as ex:
                futs = [ex.submit(core.run_config, (c, mk, cat, M, N)) for c in cfgs]
                for f in as_completed(futs, timeout=600):
                    if self.stop:
                        for g in futs: g.cancel()
                        return
                    self._emit(f.result(), len(cfgs))
        except Exception:                                      # fall back to this thread if processes are not available
            try:
                for c in cfgs:
                    if self.stop: return
                    if c["id"] not in self.done: self._emit(core.run_config((c, mk, cat, M, N)), len(cfgs))
            except Exception as e:
                self.failed.emit(f"{type(e).__name__}: {e}"); return
        self.finished_ok.emit()


class FlightJob(QThread):
    done = Signal(object)
    progress = Signal(float)

    def __init__(self, cfg, mk, cat, M, N):
        super().__init__(); self.args = (cfg, mk, cat, M, N)

    def run(self):
        self.done.emit(core.flights(*self.args, progress=self.progress.emit))


class Plot(FigureCanvasQTAgg):
    def __init__(self, layout="constrained"):
        self.fig = Figure(figsize=(6, 3.4), dpi=100, facecolor="white", layout=layout)
        super().__init__(self.fig)


ALT = 50.0     # display altitude [m]; the design model moves in the plane, height is only drawn for readability


class Flight3D(QWidget):
    """3D replay of the representative flights: ground, base, target, tracks and moving vehicles with a time slider."""
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.canvas = Plot(layout=None); v.addWidget(self.canvas)
        h = QHBoxLayout(); h.setContentsMargins(6, 0, 6, 4)
        self.play = QPushButton("재생"); self.play.setFixedWidth(64); self.play.clicked.connect(self._toggle)
        self.slider = QSlider(Qt.Horizontal); self.slider.setRange(0, 1000); self.slider.valueChanged.connect(self._at)
        self.tl = QLabel(objectName="muted"); self.tl.setMinimumWidth(420)
        h.addWidget(self.play); h.addWidget(self.slider, 1); h.addWidget(self.tl); v.addLayout(h)
        self.timer = QTimer(self); self.timer.setInterval(40); self.timer.timeout.connect(self._tick)
        self.fl = None

    def clear(self):
        self.timer.stop(); self.play.setText("재생"); self.fl = None
        self.canvas.fig.clear(); self.canvas.draw_idle(); self.tl.setText("")

    @staticmethod
    def _z(d):
        t, x, y = d["t"], d["x"], d["y"]
        z = ALT * np.clip(t / 15.0, 0, 1)                              # take-off climb (drawn)
        far = np.hypot(x, y) > 60
        if far.any():
            last = np.where(far)[0][-1]
            if np.hypot(x[-1], y[-1]) <= 60 and last + 1 < len(t):     # landed at base: descend
                z = z * np.clip((t[last + 1] + 15.0 - t) / 15.0, 0, 1) ** (t > t[last + 1])
        z[d["soc"] <= 0] = 0.0                                         # battery empty: down in the field
        return z

    def show(self, fl, m, C, t_):
        self.clear(); self.fl, self.t_ = fl, t_
        for d in fl: d["z"] = self._z(d)
        ax = self.canvas.fig.add_axes([0.0, -0.04, 1.0, 1.08], projection="3d"); self.ax = ax
        ax.set_proj_type("persp", focal_length=0.6)
        th = np.linspace(0, 2 * np.pi, 120)
        tx, ty = m["target_m"]; r = C["radius_m"]
        span = max(abs(tx), abs(m.get("forward_unit_m", [0, 0])[0])) / 1000
        w = max(1.0, 0.22 * span)
        if "forward_unit_m" in m:
            R = m["link_range_m"] / 1000; fx, fy = (v / 1000 for v in m["forward_unit_m"])
            for cx, cy in [(0, 0), (fx, fy)]:                       # communication range on the ground, clipped to the view
                px, py = cx + R * np.cos(th), cy + R * np.sin(th)
                keep = (np.abs(py) <= w) & (px >= -0.6) & (px <= span + 0.6)
                ax.plot(np.where(keep, px, np.nan), np.where(keep, py, np.nan), 0, color="#9aa8bf", lw=0.9, ls="--")
            ax.text(R, 0, 3, "통신거리", fontsize=7, color="#7f8ba0")
            ax.scatter([fx], [fy], [0], marker="^", s=40, color="#444444"); ax.text(fx, fy, 6, "전방부대", fontsize=8)
        ax.plot(tx / 1000 + r / 1000 * np.cos(th), ty / 1000 + r / 1000 * np.sin(th), 0, color="#2a5db0", lw=1.2)
        ax.scatter([tx / 1000], [ty / 1000], [0], marker="+", s=60, color="#2a5db0"); ax.text(tx / 1000, ty / 1000, 8, "목표", fontsize=8, color="#2a5db0")
        ax.scatter([0], [0], [0], marker="s", s=40, color="#444444"); ax.text(0, 0, 8, "기지", fontsize=8)
        self.dots, self.stems = [], []
        for d in fl:
            ax.plot(d["x"] / 1000, d["y"] / 1000, d["z"], color=LINE[d["name"]], lw=1.0, alpha=0.45)
            dot, = ax.plot([0], [0], [0], "o", color=LINE[d["name"]], ms=7, label=f"{d['name']}: 여유도 {d['rob']:+.2f}, 바람 {d['wind']:.1f} m/s")
            stem, = ax.plot([0, 0], [0, 0], [0, 0], color=LINE[d["name"]], lw=0.8, ls=":")
            self.dots.append(dot); self.stems.append(stem)
        ax.set_xlim(-0.6, span + 0.6); ax.set_ylim(-w, w); ax.set_zlim(0, ALT * 1.6)
        ax.set_box_aspect((span + 1.2, 2 * w, 0.32 * (span + 1.2)), zoom=1.2)
        ax.set_xlabel("km", labelpad=-2); ax.set_ylabel("km", labelpad=-2); ax.set_zlabel("m", labelpad=-4)
        ax.tick_params(labelsize=7, pad=0); ax.view_init(elev=24, azim=-62)
        for pane in (ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane): pane.set_facecolor((0.97, 0.97, 0.97, 1)); pane.set_edgecolor("#dddddd")
        self.canvas.fig.legend(loc="upper left", fontsize=8, frameon=False, bbox_to_anchor=(0.01, 0.99))
        self.canvas.fig.text(0.99, 0.02, "드래그: 회전 · 고도는 표시용", ha="right", fontsize=7, color="#888888")
        self.slider.blockSignals(True); self.slider.setValue(0); self.slider.blockSignals(False)
        self._at(int(1000 * t_["Ta"] / t_["H"]))
        self.slider.blockSignals(True); self.slider.setValue(int(1000 * t_["Ta"] / t_["H"])); self.slider.blockSignals(False)

    def _at(self, v):
        if not self.fl: return
        t = self.t_["H"] * v / 1000; parts = [f"{t / 60:.1f}분"]
        for d, dot, stem in zip(self.fl, self.dots, self.stems):
            i = min(len(d["t"]) - 1, int(round(t)))
            x, y, z = d["x"][i] / 1000, d["y"][i] / 1000, d["z"][i]
            dot.set_data_3d([x], [y], [z]); stem.set_data_3d([x, x], [y, y], [0, z])
            parts.append(f"{d['name']} 잔량 {100 * d['soc'][i]:.0f}%")
        for k, nm in [("Ta", "도착 기한"), ("H", "복귀 기한")]:
            if abs(t - self.t_[k]) < self.t_["H"] / 200: parts.append(f"← {nm}")
        self.tl.setText("   ".join(parts)); self.canvas.draw_idle()

    def _toggle(self):
        if self.timer.isActive(): self.timer.stop(); self.play.setText("재생")
        elif self.fl:
            if self.slider.value() >= 1000: self.slider.setValue(0)
            self.timer.start(); self.play.setText("정지")

    def _tick(self):
        v = self.slider.value() + 3
        if v >= 1000: v = 1000; self.timer.stop(); self.play.setText("재생")
        self.slider.setValue(v)


# ---------------------------------------------------------------- main window
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("임무형 드론 설계 검증기")
        self.cat0, self.M0 = core.load()
        self.paper = core.paper_results()
        self.px4 = core.px4_cases()
        self.mk = list(self.M0["missions"])[0]
        self.vals = {}; self.rows = {}; self.job = None; self.fjob = None; self.eps = 0.05
        self.workers = max(1, (os.cpu_count() or 2) - 1)

        root = QWidget(objectName="root"); self.setCentralWidget(root)
        lay = QHBoxLayout(root); lay.setContentsMargins(10, 10, 10, 10)
        split = QSplitter(Qt.Horizontal); lay.addWidget(split)
        split.addWidget(self._left()); split.addWidget(self._right())
        split.setStretchFactor(1, 1); split.setSizes([330, 1000])
        self._load_mission()

    # ---------- left: mission, conditions, run
    def _left(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 6, 0)
        g = QGroupBox("임무"); gv = QVBoxLayout(g); self.mgroup = QButtonGroup(self)
        for i, (k, m) in enumerate(self.M0["missions"].items()):
            b = QRadioButton(m["name_ko"]); b.setChecked(k == self.mk); self.mgroup.addButton(b, i); gv.addWidget(b)
        self.msum = QLabel(objectName="muted"); self.msum.setWordWrap(True); gv.addWidget(self.msum)
        self.mgroup.idClicked.connect(self._pick_mission)
        v.addWidget(g)

        g = QGroupBox("조건"); self.form = QFormLayout(g); self.form.setLabelAlignment(Qt.AlignLeft); v.addWidget(g)

        g = QGroupBox("계산"); gv = QVBoxLayout(g)
        self.prec = QComboBox(); self.prec.addItems([p[0] for p in core.PRECISION]); gv.addWidget(self.prec)
        self.nlabel = QLabel(objectName="muted"); self.nlabel.setWordWrap(True); gv.addWidget(self.nlabel)
        self.prec.currentIndexChanged.connect(self._show_n)
        h = QHBoxLayout()
        self.runb = QPushButton("계산", objectName="primary"); self.runb.clicked.connect(self._run)
        self.stopb = QPushButton("중지"); self.stopb.clicked.connect(self._stop); self.stopb.setEnabled(False)
        self.resetb = QPushButton("기본값"); self.resetb.clicked.connect(self._load_mission)
        for b in (self.runb, self.stopb, self.resetb): h.addWidget(b)
        gv.addLayout(h)
        self.bar = QProgressBar(); self.bar.setValue(0); gv.addWidget(self.bar)
        self.stat = QLabel(objectName="muted"); self.stat.setWordWrap(True); gv.addWidget(self.stat)
        v.addWidget(g)

        g = QGroupBox("STL 명세 (시간: 분)"); gv = QVBoxLayout(g)
        self.spec = QLabel(objectName="mono"); self.spec.setWordWrap(True); self.spec.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gv.addWidget(self.spec); v.addWidget(g)
        v.addStretch(1)
        return w

    # ---------- right: ranking + details
    def _right(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(6, 0, 0, 0)
        sp = QSplitter(Qt.Vertical); v.addWidget(sp)

        top = QWidget(); tv = QVBoxLayout(top); tv.setContentsMargins(0, 0, 0, 0)
        tv.addWidget(QLabel("<b>부품 조합 순위</b>  (만족확률 높은 순, 같으면 가벼운 순)"))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["모터", "프롭", "배터리", "이륙중량 (kg)", "만족확률", "판정", "최저 잔량 (하위 5%)"])
        self.table.verticalHeader().setVisible(False); self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._select)
        tv.addWidget(self.table)
        self.excl = QLabel(objectName="muted"); self.excl.setWordWrap(True); tv.addWidget(self.excl)
        sp.addWidget(top)

        bot = QWidget(); bv = QVBoxLayout(bot); bv.setContentsMargins(0, 0, 0, 0)
        self.sel = QLabel("조합을 고르면 대표 비행(중앙값 · 하위 5% · 최악)을 보여줍니다."); bv.addWidget(self.sel)
        self.tabs = QTabWidget(); bv.addWidget(self.tabs)
        self.map, self.socp, self.v3d = Plot(), Plot(), Flight3D()
        self.tabs.addTab(self.v3d, "3D 비행"); self.tabs.addTab(self.map, "거리-시간"); self.tabs.addTab(self.socp, "배터리 잔량")
        self.ctab = QTableWidget(0, 3); self.ctab.setHorizontalHeaderLabels(["조건", "STL 식", "만족확률"])
        self.ctab.verticalHeader().setVisible(False); self.ctab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ctab.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabs.addTab(self.ctab, "조건별 확률")
        self.ptab = QTableWidget(0, 7)
        self.ptab.setHorizontalHeaderLabels(["조합", "바람 (m/s)", "이륙중량 (kg)", "여유도 (모델)", "여유도 (PX4)", "판정 일치", "에너지 차이"])
        self.ptab.verticalHeader().setVisible(False); self.ptab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ptab.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.ptab.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        pw = QWidget(); pv = QVBoxLayout(pw); pv.addWidget(self.ptab)
        pn = QLabel("PX4 SITL로 같은 조건을 비행한 결과입니다(기본 조건에서만 해당). 에너지 차이 = (PX4 − 모델) / 모델.", objectName="muted")
        pn.setWordWrap(True); pv.addWidget(pn)
        self.tabs.addTab(pw, "PX4 비교")
        sp.addWidget(bot); sp.setSizes([380, 420])
        return w

    # ---------- mission and conditions
    def _pick_mission(self, i):
        self.mk = list(self.M0["missions"])[i]; self._load_mission()

    def _load_mission(self):
        self._stop()
        m = self.M0["missions"][self.mk]
        self.msum.setText(m["summary_ko"])
        while self.form.rowCount(): self.form.removeRow(0)
        self.inputs = {}
        for key, lab, val, lo, hi, st in core.fields(self.M0, self.cat0, self.mk):
            s = QDoubleSpinBox(); s.setRange(lo, hi); s.setSingleStep(st); s.setDecimals(1 if st < 1 else 0); s.setValue(val)
            s.valueChanged.connect(self._changed); self.form.addRow(lab, s); self.inputs[key] = s
        self.defaults = {k: s.value() for k, s in self.inputs.items()}
        self._changed(); self._fill_px4()

    def _current(self):
        vals = {k: s.value() for k, s in self.inputs.items()}
        return (*core.apply_params(self.M0, self.cat0, self.mk, vals), vals == self.defaults)

    def _changed(self, *_):
        M, cat, default = self._current()
        S = E.spec(M["missions"][self.mk], M["common"])
        self.spec.setText(E.spec_text(S["spec"]).replace(" ∧ ", "\n∧ "))
        self._show_n()
        self.table.setRowCount(0); self.rows = {}; self._clear_detail()
        self.stat.setText("조건을 정한 뒤 [계산]을 누르세요." if not default else "기본 조건입니다. [계산]을 누르세요.")
        self.excl.setText("")

    def _show_n(self, *_):
        _, eps, delta = core.PRECISION[self.prec.currentIndex()]
        N = E.hoeffding_n(eps, delta)
        _, _, default = self._current() if hasattr(self, "inputs") else (None, None, False)
        extra = " 기본 조건이면 저장된 논문 결과를 바로 불러옵니다." if self.prec.currentIndex() == 2 and default and self.paper else ""
        self.nlabel.setText(f"조합마다 비행 {N:,}회. 오차 ±{eps}, 신뢰도 {100 * (1 - delta):.0f}% (Hoeffding).{extra}")

    # ---------- SMC
    def _run(self):
        self._stop()
        M, cat, default = self._current()
        _, self.eps, delta = core.PRECISION[self.prec.currentIndex()]
        self.N = E.hoeffding_n(self.eps, delta)
        self.Mcur, self.catcur = M, cat
        m, C = M["missions"][self.mk], M["common"]
        self.cfgs, excl = {}, {}
        for c in E.configs(cat):
            ok, why, info = E.screen(c, m, cat, C)
            if ok: self.cfgs[c["id"]] = dict(c, takeoff_g=info["takeoff_g"])
            else: excl[why] = excl.get(why, 0) + 1
        n_all = sum(excl.values()) + len(self.cfgs)
        self.excl.setText(f"전체 {n_all}개 조합 중 {len(self.cfgs)}개가 사전 검사를 통과했습니다. 제외: "
                          + ", ".join(f"{core.REASON.get(k, k)} {v}개" for k, v in excl.items()) + ".")
        self.table.setRowCount(0); self.rows = {}; self._clear_detail()
        if self.prec.currentIndex() == 2 and default and self.paper:          # stored paper run (same N and draws)
            for r in self.paper["missions"][self.mk]["configs"]:
                if "p" in r: self.rows[r["id"]] = (r["p"], r["min_soc_p05"])
            self._render(); self.bar.setValue(100); self.stat.setText(f"논문 결과(N = {self.paper['N']:,})를 불러왔습니다."); return
        self.bar.setValue(0); self.stat.setText(f"{len(self.cfgs)}개 조합 계산 중 (프로세스 {self.workers}개)…")
        self.runb.setEnabled(False); self.stopb.setEnabled(True)
        self.job = SMCJob(list(self.cfgs.values()), self.mk, cat, M, self.N, self.workers)
        self.job.row.connect(self._row); self.job.progress.connect(lambda i, n: self.bar.setValue(int(100 * i / n)))
        self.job.finished_ok.connect(self._done); self.job.failed.connect(self._failed); self.job.start()

    def _stop(self):
        if self.job and self.job.isRunning():
            self.job.stop = True; self.job.wait(); self.stat.setText("중지했습니다.")
        self.runb.setEnabled(True); self.stopb.setEnabled(False)

    def _row(self, cid, p, ms):
        self.rows[cid] = (p, ms); self._render()

    def _done(self):
        self.runb.setEnabled(True); self.stopb.setEnabled(False)
        ok = [cid for cid in self._order() if core.verdict(self.rows[cid][0]["spec"], self.eps) == "충족"]
        if ok:
            c = self.cfgs[ok[0]]; mo, pr, ba = core.label(c, self.catcur)
            self.stat.setText(f"완료. 충족 {len(ok)}개. 가장 가벼운 충족 조합: {mo} · {pr} · {ba} ({c['takeoff_g'] / 1000:.2f} kg).")
        else:
            self.stat.setText("완료. 충족하는 조합이 없습니다.")

    def _failed(self, msg):
        self.runb.setEnabled(True); self.stopb.setEnabled(False); self.stat.setText("계산 오류: " + msg)

    def _order(self):
        return sorted(self.rows, key=lambda c: (-self.rows[c][0]["spec"], self.cfgs[c]["takeoff_g"]))

    def _render(self):
        sel = self._selected_id()
        self.table.blockSignals(True); self.table.setRowCount(0)
        for cid in self._order():
            p, ms = self.rows[cid]; c = self.cfgs[cid]; v = core.verdict(p["spec"], self.eps)
            r = self.table.rowCount(); self.table.insertRow(r)
            cells = [*core.label(c, self.catcur), f"{c['takeoff_g'] / 1000:.2f}", f"{p['spec']:.3f}", v, f"{100 * ms:.0f}%"]
            for j, t in enumerate(cells):
                it = QTableWidgetItem(t); it.setData(Qt.UserRole, cid)
                if j >= 3: it.setTextAlignment(Qt.AlignCenter)
                if j == 5: it.setForeground(QColor(VERDICT_COLOR[v]))
                self.table.setItem(r, j, it)
            if cid == sel: self.table.selectRow(r)
        self.table.blockSignals(False)

    def _selected_id(self):
        it = self.table.selectedItems()
        return it[0].data(Qt.UserRole) if it else None

    # ---------- details of one combination
    def _clear_detail(self):
        for pl in (self.map, self.socp): pl.fig.clear(); pl.draw_idle()
        self.v3d.clear()
        self.ctab.setRowCount(0)
        self.sel.setText("조합을 고르면 대표 비행(중앙값 · 하위 5% · 최악)을 보여줍니다.")

    def _select(self):
        cid = self._selected_id()
        if not cid or cid not in self.rows: return
        c = self.cfgs[cid]; mo, pr, ba = core.label(c, self.catcur)
        self.sel.setText(f"<b>{mo} · {pr} · {ba}</b>  ({c['takeoff_g'] / 1000:.2f} kg)  대표 비행 계산 중…")
        S = E.spec(self.Mcur["missions"][self.mk], self.Mcur["common"]); p = self.rows[cid][0]
        self.ctab.setRowCount(0)
        for key, name in core.CLAUSES:
            r = self.ctab.rowCount(); self.ctab.insertRow(r)
            for j, t in enumerate([name, E.spec_text(S[key]), f"{p[key]:.3f}"]): self.ctab.setItem(r, j, QTableWidgetItem(t))
        if self.fjob and self.fjob.isRunning(): self.fjob.wait()
        N = min(self.N, 4612)                     # representative flights: at most the precise sample size
        self.fjob = FlightJob(c, self.mk, self.catcur, self.Mcur, N)
        self.fjob.done.connect(lambda fl, cid=cid, N=N: self._draw(cid, fl, N)); self.fjob.start()

    def _draw(self, cid, fl, N):
        if cid != self._selected_id(): return
        c = self.cfgs[cid]; mo, pr, ba = core.label(c, self.catcur)
        self.sel.setText(f"<b>{mo} · {pr} · {ba}</b>  ({c['takeoff_g'] / 1000:.2f} kg)  대표 비행: 같은 조건의 비행 {N:,}회 중 여유도 기준")
        m, C = self.Mcur["missions"][self.mk], self.Mcur["common"]; t_ = E.timing(m, C); r = C["radius_m"]

        self.v3d.show(fl, m, C, t_)

        # all missions fly along one axis, so distance from base over time shows the whole flight and its deadlines
        f = self.map.fig; f.clear(); ax = f.add_subplot()
        d_t = math.hypot(*m["target_m"]) / 1000
        if "forward_unit_m" in m:
            R, d_f = m["link_range_m"] / 1000, math.hypot(*m["forward_unit_m"]) / 1000
            lo, hi = max(0.0, d_f - R), min(R, d_f)
            if lo < hi: ax.axhspan(lo, hi, color="#2a5db0", alpha=0.07, lw=0)
            ax.text(0.1, (lo + hi) / 2, "양쪽 통신 가능 구간", va="center", fontsize=8, color="#2a5db0")
            ax.axvspan(t_["Ta"] / 60, (t_["Ta"] + t_["Th"]) / 60, color="#888888", alpha=0.08, lw=0)
        else:
            ax.axhspan(d_t - r / 1000, d_t + r / 1000, color="#2a5db0", alpha=0.10, lw=0)
            ax.text(0.1, d_t + 0.12, f"목표 (반경 {r:.0f} m)", fontsize=8, color="#2a5db0")
        for d in fl:
            ax.plot(d["t"] / 60, d["x"] / 1000, color=LINE[d["name"]], lw=1.6,
                    label=f"{d['name']}: 여유도 {d['rob']:+.2f}, 바람 {d['wind']:.1f} m/s")
        for x, nm in [(t_["Ta"], "도착 기한"), (t_["Ta"] + t_["Th"], "체공 종료"), (t_["H"], "복귀 기한")]:
            ax.axvline(x / 60, color="#999999", lw=0.8, ls=":"); ax.text(x / 60, d_t * 1.13, nm, ha="center", fontsize=8, color="#666666")
        ax.set_ylim(-0.2, d_t * 1.2); ax.set_xlabel("출발 후 시간 (분)"); ax.set_ylabel("기지로부터 거리 (km)")
        ax.legend(fontsize=8, frameon=False, loc="lower center")
        self.map.draw_idle()

        f = self.socp.fig; f.clear(); ax = f.add_subplot()
        for d in fl: ax.plot(d["t"] / 60, 100 * d["soc"], color=LINE[d["name"]], lw=1.6, label=d["name"])
        ax.axhline(100 * C["soc_reserve"], color="#c0392b", lw=0.9, ls="--")
        ax.text(0.2, 100 * C["soc_reserve"] + 1.5, f"예비 {100 * C['soc_reserve']:.0f}%", color="#c0392b", fontsize=8)
        for x, nm in [(t_["Ta"], "도착 기한"), (t_["Ta"] + t_["Th"], "체공 종료"), (t_["H"], "복귀 기한")]:
            ax.axvline(x / 60, color="#999999", lw=0.8, ls=":"); ax.text(x / 60, 101, nm, ha="center", fontsize=8, color="#666666")
        ax.set_ylim(0, 108); ax.set_xlabel("출발 후 시간 (분)"); ax.set_ylabel("배터리 잔량 (%)"); ax.legend(fontsize=8, frameon=False, loc="lower left")
        self.socp.draw_idle()

    # ---------- PX4 table (stored results)
    def _fill_px4(self):
        self.ptab.setRowCount(0)
        for r in self.px4.get(self.mk, []):
            c = dict(zip(("motor", "prop", "battery"), r["config"].split("+")))
            mo, pr, ba = core.label(c, self.cat0)
            agree = (r["rob_model"] > 0) == (r["rob_px4"] > 0)
            row = [f"{r['kind']}: {mo} · {pr} · {ba}", r["wind"], f"{r['takeoff_kg']:.2f}", f"{r['rob_model']:+.3f}",
                   f"{r['rob_px4']:+.3f}", "일치" if agree else "불일치", f"{100 * (r['energy_px4'] - r['energy_model']) / r['energy_model']:+.1f}%"]
            i = self.ptab.rowCount(); self.ptab.insertRow(i)
            for j, t in enumerate(row):
                it = QTableWidgetItem(t)
                if j: it.setTextAlignment(Qt.AlignCenter)
                self.ptab.setItem(i, j, it)

    def closeEvent(self, e):
        self._stop(); super().closeEvent(e)


def main():
    mp.freeze_support()
    app = QApplication(sys.argv)
    app.setStyle("Fusion"); app.setStyleSheet(STYLE)
    icon = os.path.join(core.ROOT, "desktop", "icon.png")
    if os.path.exists(icon): app.setWindowIcon(QIcon(icon))
    w = Main(); w.resize(1360, 860); w.show()
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":        # headless check used after a build: quick run, 4 min limit
        from PySide6.QtCore import QTimer
        out = sys.argv[2] if len(sys.argv) > 2 else "selftest.png"
        def finish(ok):
            with open(os.path.splitext(out)[0] + ".txt", "w", encoding="utf-8") as fh: fh.write(("OK " if ok else "FAIL ") + w.stat.text())
            w.grab().save(out); app.exit(0 if ok else 1)
        def wait():
            if w.runb.isEnabled():
                if w.rows: w.table.selectRow(0); QTimer.singleShot(6000, lambda: finish(True))
                else: finish(False)
            else: QTimer.singleShot(500, wait)
        QTimer.singleShot(200, lambda: (w.prec.setCurrentIndex(0), w._run(), QTimer.singleShot(500, wait)))
        QTimer.singleShot(240000, lambda: finish(False))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
