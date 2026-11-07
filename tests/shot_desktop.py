"""Headless screenshots of the desktop program. usage: QT_QPA_PLATFORM=offscreen python tests/shot_desktop.py OUTDIR"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop"))
import multiprocessing as mp
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication
import app as A

def main():
    OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
    qa = QApplication(sys.argv); qa.setStyle("Fusion"); qa.setStyleSheet(A.STYLE)
    w = A.Main(); w.resize(1360, 860); w.show()
    steps = []
    def at(ms, f): steps.append((ms, f))
    def shot(name): w.grab().save(os.path.join(OUT, name)); print(name, flush=True)
    def pick(text):
        for r in range(w.table.rowCount()):
            if text in " ".join(w.table.item(r, j).text() for j in range(3)): w.table.selectRow(r); w.table.scrollToItem(w.table.item(r, 0), w.table.ScrollHint.PositionAtCenter); return
    # 1) recon, stored paper results, recommended combination
    at(300, lambda: (w.prec.setCurrentIndex(2), w._run()))
    at(800, lambda: pick("16×5.4″ LiPo 12.0 Ah"))
    at(9000, lambda: shot("d01_recon_recommended.png"))
    at(9100, lambda: (w.tabs.setCurrentIndex(2)))
    at(9600, lambda: shot("d02_recon_recommended_soc.png"))
    # 2) battery-lightest combination misses the arrival deadline
    at(9700, lambda: (w.tabs.setCurrentIndex(0), pick("Li-ion 8.4 Ah")))
    at(19000, lambda: shot("d03_recon_light.png"))
    at(19100, lambda: w.tabs.setCurrentIndex(1))
    at(19500, lambda: shot("d04_recon_light_distance.png"))
    at(19600, lambda: w.tabs.setCurrentIndex(4))
    at(20000, lambda: shot("d05_recon_px4.png"))
    # 3) relay, live quick computation in worker processes
    at(20100, lambda: (w.mgroup.button(2).click(), w.tabs.setCurrentIndex(0), w.prec.setCurrentIndex(0), w._run()))
    def wait_relay():
        if w.runb.isEnabled(): pick("Li-ion 12.6 Ah"); QTimer.singleShot(9000, lambda: (shot("d06_relay_quick.png"), qa.quit()))
        else: QTimer.singleShot(1000, wait_relay)
    at(21000, wait_relay)
    for ms, f in steps: QTimer.singleShot(ms, f)
    qa.exec()

if __name__ == "__main__":
    mp.freeze_support(); main()
