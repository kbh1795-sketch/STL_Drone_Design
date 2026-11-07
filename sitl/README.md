# PX4 SITL 검증

모델(SMC)이 실제 비행 소프트웨어의 거동을 잘 대표하는지 PX4로 확인하는 실험입니다.

## 무엇을 하나

PX4 v1.15.4의 SIH 시뮬레이터로 세 임무를 실제 비행시켜 봅니다. SIH는 PX4에 내장된 물리 모델이며, 자세·위치 제어기, EKF2, 임무 비행 로직은 실기체와 똑같이 동작합니다.

**기체 설정 (조합에서 그대로 옮김)**
- 질량
- 관성모멘트: 모터+프롭을 점질량, 동체를 상자로 근사
- 로터 최대 추력: 제조사 시험표의 최대값
- 팔 길이: 프레임 대각길이에서 계산

**물리 패치 (`sih_wind_drag.patch`)**
- 항력식 $F = \tfrac12\rho\,A(\theta)\,(|v_{air}| + j)\,v_{air}$, $A(\theta) = A_f\cos\theta + A_t\sin\theta$ 추가 (SMC 모델과 같은 식, θ는 기체 기울기)
- 일정한 바람 추가
- 새 매개변수: `SIH_CDA`(A_f), `SIH_CDA_T`(A_t), `SIH_DRAG_J`, `SIH_WIND_N`, `SIH_WIND_E`

**임무 시계:** STL 시간 축은 이륙 상승을 마친 순간부터 셉니다(모델과 같은 기준). 에너지는 상승 구간도 포함합니다.

**PX4 설정**
- MPC_XY_CRUISE = MPC_XY_VEL_MAX = 12 m/s
- MPC_TILTMAX_AIR = 45°
- 임무 고도 50 m, RTL도 같은 고도로 복귀

**비행 순서**
1. 이륙
2. 목표로 이동
3. 목표에서 체공
   - 정찰·수송: 도착 시점부터 정해진 시간
   - 통신중계: 계획된 서비스 종료 시각까지
4. RTL로 복귀
5. 착륙

수송 임무에서는 투하 순간 `SIH_MASS`에서 화물 질량을 뺍니다.

**에너지 계산**

PX4 배터리 시뮬레이터는 쓰지 않았습니다. 시간 기준으로 줄어들어서 실제 소비전력을 반영하지 못하기 때문입니다. 대신 다음 순서로 계산합니다.
1. 모터 명령 4개를 기록합니다.
2. 각 명령을 로터 추력으로 바꿉니다(SIH 추력은 명령에 선형).
3. 추력을 같은 제조사 시험표로 전력에 환산하고 적분합니다.

이렇게 얻은 위치와 SoC 궤적을 SMC와 같은 STL 코드로 채점합니다.

## 실행

```bash
# PX4 준비 (한 번)
git clone --branch v1.15.4 --recurse-submodules https://github.com/PX4/PX4-Autopilot.git
cd PX4-Autopilot && git apply ../mission/sitl/sih_wind_drag.patch
make px4_sitl_default
pip install pymavlink

# 실험
export PX4_BUILD=$PWD/build/px4_sitl_default
cd ../mission/sitl
python3 run_case.py recon MN5008_KV400+P16x5.4+LiPo_6S_12000 8 3.1416 out.json 10   # 1회: 임무, 조합, 풍속, 풍향, 출력, 배속
python3 run_matrix.py A 0 10      # 결정적 대조: 정찰 2조합 × 바람 6, 수송 1조합 × 4, 통신중계 2조합 × 4 (24회)
python3 run_matrix.py B 30 10     # 보정 실험: 20분 체공 비행 프로필(engine/calibration_flight.json), 경계 조합, 처음 30회 -> results_calibration/
./run_all.sh                      # 논문에 쓴 PX4 비행 전체 (보정 실험 30 + 결정적 대조 24, 약 4시간)
```

**풍향 규약:** 엔진 좌표의 x축은 북쪽(목표 방향)입니다.
- π: 갈 때 역풍
- 0: 갈 때 순풍
- π/2: 측풍

## Gazebo로 넓히려면

사용자 컴퓨터에 PX4가 설치되어 있으면 같은 실험을 Gazebo(`gz_x500`)로도 할 수 있습니다.

1. **기체 모델 수정:** x500 모델 SDF에서 다음 값을 조합에 맞게 바꿉니다.
   - `mass`, `inertia`
   - 각 로터의 `motorConstant`: 최대 추력 ÷ 최대 각속도²로 정합니다. 최대 각속도는 시험표의 RPM으로 구합니다.
   - `maxRotVelocity`
2. **바람:** Gazebo `WindEffects` 플러그인으로 넣습니다.
3. **실행:** `run_case.py`의 PX4 실행부만 `make px4_sitl gz_x500`으로 바꾸면 나머지(임무, 기록, 채점)는 그대로 씁니다.

단, Gazebo 멀티콥터 플러그인의 항력 모델은 위의 항력식과 다릅니다. 따라서 Gazebo 결과는 "다른 항력 모델에서도 판정이 유지되는가"를 보는 강건성 점검으로 해석하는 것이 맞습니다.
