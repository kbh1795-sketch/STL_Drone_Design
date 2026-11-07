# STL Drone Design — 임무 기반 드론 부품 구성 설계·검증

[한국어](#한국어) · [English](#english)

---

## 한국어

임무 요구를 **STL(Signal Temporal Logic)** 로 명세하고, 부품 조합(모터 · 프롭 · 배터리)마다 그 명세를 만족할 확률을 **통계적 모델 검사(SMC)** 로 계산해, 임무를 충족하는 가장 가벼운 조합을 고르는 프로젝트입니다. 설계모형의 판정은 실제 비행제어 소프트웨어 **PX4 SITL** 비행으로 타당성을 확인했습니다.

### 무엇을 하나

1. **임무 명세**: 임무를 두 가지 STL 패턴 중 하나로 표현합니다.
   - 상대 시간 패턴(도착 → 체공 → 복귀): 정찰, 수송
   - 절대 시간 패턴(정해진 시각의 서비스 시간창): 통신중계
2. **사전 검사**: 추력/중량 < 2이거나, 호버 추력이 제조사 시험 범위 밖인 조합을 제외합니다.
3. **SMC**: 배터리 실용량, 바람(풍속·풍향), 전력 손실을 무작위로 뽑아 조합마다 같은 조건으로 N회 비행을 모의하고, 만족확률 p̂를 구합니다. 판정은 신뢰 하한 p̂ − ε ≥ 0.95일 때 "충족"입니다.
4. **선택**: 충족 조합 중 이륙중량이 가장 가벼운 조합을 추천합니다.

### 주요 결과 (182개 조합, N = 26,492, 오차 ±0.01, 신뢰도 99%)

| 임무 | 내용 | 추천 조합 | 만족확률 | 이륙중량 |
|---|---|---|---|---|
| 정찰 | 5 km 전방, 지령 20 m/s, 5분 감시 후 복귀 | MN5008 KV400 · 16×5.4″ · LiPo 12 Ah | 0.964 | 3.33 kg |
| 수송 | 1 kg 화물을 5 km 지점에 투하 후 복귀 | MN5008 KV400 · 15×5″ · LiPo 8 Ah | 1.000 | 3.78 kg |
| 통신중계 | 기지–전방부대(6 km) 중간에서 20분 중계 | MN5008 KV340 · 17×5.8″ · Li-ion 6S3P | 1.000 | 3.41 kg |

- 정찰에서 배터리만 보고 고른 가장 가벼운 조합(2.71 kg)의 만족확률은 0.694입니다. 맞바람 속에서 도착 기한을 놓치기 때문이며, STL의 시간 조건을 넣어야 걸러집니다.
- 세 임무를 모두 충족하는 공통 기체(LiPo 16 Ah)는 임무별 추천 조합보다 13–22% 무겁습니다.
- PX4 SITL 54회 비행에서 설계모형과 PX4의 판정이 50회(93%) 일치했습니다.

### 프로그램 (Windows 실행 파일)

임무를 고르고 조건을 바꾸면 조합 순위를 계산하고, 대표 비행(중앙값 · 하위 5% · 최악)을 3D로 재생합니다.

![프로그램 화면](desktop/screenshots/d03_recon_light.png)

- **받기**: [Releases](../../releases) 또는 **Actions → build-exe → Artifacts**에서 `MissionDroneVerifier.exe`를 받습니다. 설치 없이 실행합니다.
- 서명하지 않은 프로그램이라 처음 실행할 때 Windows SmartScreen 경고가 나오면 "추가 정보 → 실행"을 누릅니다.
- **소스에서 실행**:
  ```bash
  pip install -r desktop/requirements.txt
  python desktop/app.py
  ```
- **직접 빌드**: `pyinstaller --noconfirm desktop/app.spec` (저장소 최상위에서). 자세한 내용은 [desktop/README.md](desktop/README.md)를 보세요.

### 폴더 구성

```
├── data/        부품 카탈로그 CSV (실제 제품, 출처 표시)
├── engine/      설계모형과 SMC
│   ├── missions.json   임무·공통 설정
│   ├── engine.py       참조 엔진 (논문 수치)
│   └── run_smc.py      전체 SMC 실행 → results/results.json
├── desktop/     데스크톱 프로그램 (PySide6 + matplotlib)
├── results/     SMC 결과
├── sitl/        PX4 SITL 타당성 확인 (실행 스크립트, SIH 패치, 결과)
├── figures/     논문 그림과 생성 스크립트
├── tests/       교차검증, 화면 캡처
├── app/         이전 웹 버전
└── docs/        명세(SPEC), 결과(RESULTS), 모든 수치 선택의 근거(DECISIONS)
```

### 논문 수치 재현

```bash
pip install numpy matplotlib
cd engine && python run_smc.py          # 세 임무 × 182개 조합, N = 26,492
python sitl/summarize.py                # PX4 대조 요약 (sitl/results 사용)
python figures/make_figures.py          # 논문 그림
```

PX4 SITL을 다시 돌리려면 PX4 v1.15.4와 `sitl/sih_wind_drag.patch`가 필요합니다([sitl/README.md](sitl/README.md)). PX4 비행 로그 원본(.ulg, 개당 약 240 MB)은 저장소에 넣지 않았습니다.

### 라이선스

MIT License

---

## English

This project specifies mission requirements in **Signal Temporal Logic (STL)**, computes for every part combination (motor · propeller · battery) the probability of meeting that specification with **statistical model checking (SMC)**, and recommends the lightest combination that meets the mission. The design model's verdicts were validated against flights in the **PX4 SITL** flight-control software.

### What it does

1. **Mission specification**: each mission is written in one of two STL patterns.
   - Relative-time pattern (reach → hold → return): reconnaissance, transport
   - Absolute-time pattern (service window at fixed times): communications relay
2. **Pre-screening**: combinations with thrust-to-weight < 2, or whose hover thrust lies outside the manufacturer's test range, are excluded.
3. **SMC**: battery usable capacity, wind (speed and direction) and power losses are drawn at random; every combination flies the same N simulated flights, giving a satisfaction probability p̂. A combination "meets" the mission when the lower confidence bound p̂ − ε ≥ 0.95.
4. **Selection**: among the combinations that meet the mission, the one with the lowest take-off mass is recommended.

### Main results (182 combinations, N = 26,492, error ±0.01, confidence 99%)

| Mission | Description | Recommended combination | Probability | Take-off mass |
|---|---|---|---|---|
| Reconnaissance | 5 km ahead at 20 m/s commanded, 5 min surveillance, return | MN5008 KV400 · 16×5.4″ · LiPo 12 Ah | 0.964 | 3.33 kg |
| Transport | Drop 1 kg cargo at 5 km, return | MN5008 KV400 · 15×5″ · LiPo 8 Ah | 1.000 | 3.78 kg |
| Communications relay | 20 min relay midway between base and a unit 6 km away | MN5008 KV340 · 17×5.8″ · Li-ion 6S3P | 1.000 | 3.41 kg |

- For reconnaissance, the lightest combination chosen on battery alone (2.71 kg) has a satisfaction probability of only 0.694: it misses the arrival deadline in headwinds, which only the STL time constraints catch.
- A common airframe meeting all three missions (LiPo 16 Ah) is 13–22% heavier than the mission-specific recommendations.
- In 54 PX4 SITL flights, the design model and PX4 agreed in 50 cases (93%).

### Program (Windows executable)

Choose a mission and edit its conditions; the program ranks all combinations and replays representative flights (median · 5th percentile · worst) in 3D.

- **Download**: get `MissionDroneVerifier.exe` from [Releases](../../releases) or **Actions → build-exe → Artifacts**. No installation needed.
- The program is unsigned; if Windows SmartScreen warns on first launch, choose "More info → Run anyway".
- **Run from source**:
  ```bash
  pip install -r desktop/requirements.txt
  python desktop/app.py
  ```
- **Build it yourself**: `pyinstaller --noconfirm desktop/app.spec` (from the repository root). See [desktop/README.md](desktop/README.md).

### Repository layout

```
├── data/        Part catalog CSVs (real products, with sources)
├── engine/      Design model and SMC
│   ├── missions.json   Mission and common settings
│   ├── engine.py       Reference engine (paper numbers)
│   └── run_smc.py      Full SMC run → results/results.json
├── desktop/     Desktop program (PySide6 + matplotlib)
├── results/     SMC results
├── sitl/        PX4 SITL validation (scripts, SIH patch, results)
├── figures/     Paper figures and the scripts that make them
├── tests/       Cross-checks and screenshots
├── app/         Earlier web version
└── docs/        Specification (SPEC), results (RESULTS), rationale for every modelling choice (DECISIONS)
```

### Reproducing the paper's numbers

```bash
pip install numpy matplotlib
cd engine && python run_smc.py          # three missions × 182 combinations, N = 26,492
python sitl/summarize.py                # PX4 comparison summary (uses sitl/results)
python figures/make_figures.py          # paper figures
```

Re-running PX4 SITL requires PX4 v1.15.4 with `sitl/sih_wind_drag.patch` ([sitl/README.md](sitl/README.md)). The raw PX4 flight logs (.ulg, about 240 MB each) are not included.

### License

MIT License
