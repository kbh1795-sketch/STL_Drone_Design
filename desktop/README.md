# 임무형 드론 설계 검증기 (데스크톱 프로그램)

임무를 고르고 조건을 바꾸면, 부품 조합마다 STL 명세를 만족할 확률을 계산해 순위를 보여줍니다.
조합을 고르면 대표 비행(중앙값 · 하위 5% · 최악)의 거리-시간, 배터리 잔량, 조건별 만족확률, PX4 비교 결과를 볼 수 있습니다.

## 실행 파일 받기 (Windows)

- GitHub 저장소의 **Actions → build-exe → 최근 실행 → Artifacts**에서 `MissionDroneVerifier-windows`를 받습니다.
- 태그(`v1.0` 등)를 올리면 **Releases**에도 `MissionDroneVerifier.exe`가 붙습니다.
- 설치 없이 실행합니다. 처음 실행할 때 Windows SmartScreen 경고가 나오면 "추가 정보 → 실행"을 누릅니다(서명하지 않은 프로그램이기 때문).

## 소스에서 실행

```bash
pip install -r desktop/requirements.txt
python desktop/app.py
```

## 직접 빌드

```bash
pyinstaller --noconfirm desktop/app.spec      # 저장소 최상위에서 실행 → dist/MissionDroneVerifier(.exe)
```

PyInstaller는 실행하는 운영체제용 파일만 만듭니다. Windows용 .exe는 Windows에서(또는 GitHub Actions에서) 빌드합니다.

## 계산 정밀도

| 선택 | 조합당 비행 수 | 오차 | 신뢰도 |
|---|---|---|---|
| 빠른 계산 | 738 | ±0.05 | 95% |
| 정밀 계산 | 4,612 | ±0.02 | 95% |
| 논문 기준 | 26,492 | ±0.01 | 99% |

판정은 신뢰 하한(만족확률 − 오차)이 0.95 이상이면 "충족", 추정값만 0.95 이상이면 "판정 보류"입니다.
논문 기준을 기본 조건으로 고르면 저장된 논문 결과(results/results.json)를 바로 불러옵니다.
계산은 CPU 코어 수만큼 프로세스를 나눠 돌립니다.

## 파일

| 파일 | 역할 |
|---|---|
| app.py | 화면 (PySide6 + matplotlib) |
| core.py | 계산: engine/engine.py를 그대로 쓰고, t = 0 여유도만 계산하는 빠른 경로를 더함 (값은 동일) |
| app.spec | PyInstaller 빌드 설정 |
| make_px4_cases.py | sitl/results의 PX4 비교 비행을 px4_cases.json으로 정리 |
| make_icon.py | 아이콘(icon.png, icon.ico) 생성 |
