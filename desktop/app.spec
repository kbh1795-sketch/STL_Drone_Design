# PyInstaller recipe: one executable file (Windows: dist/MissionDroneVerifier.exe)
# build:  pyinstaller desktop/app.spec   (run from the repository root)
import os
ROOT = os.path.abspath(".")
a = Analysis(
    [os.path.join(ROOT, "desktop", "app.py")],
    pathex=[os.path.join(ROOT, "desktop"), os.path.join(ROOT, "engine")],
    datas=[
        (os.path.join(ROOT, "engine", "missions.json"), "engine"),
        (os.path.join(ROOT, "data"), "data"),
        (os.path.join(ROOT, "results", "results.json"), "results"),
        (os.path.join(ROOT, "desktop", "px4_cases.json"), "desktop"),
        (os.path.join(ROOT, "desktop", "icon.png"), "desktop"),
    ],
    hiddenimports=["engine", "core"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore", "PySide6.QtQuick",
              "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "IPython", "pandas", "scipy", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name="MissionDroneVerifier", console=False, upx=False,
          icon=os.path.join(ROOT, "desktop", "icon.ico"))
