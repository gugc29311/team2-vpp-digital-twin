# -*- coding: utf-8 -*-
"""
VPP Digital Twin - 시뮬레이션 기본 파라미터 (기본값 모음)

규칙
  1. 여기에는 '공장·공정 설정값'만 둔다. 주문별 정보(order_id, due_date 등)는 data/*.csv 에 둔다.
  2. 시간은 '분포 정의' 튜플로 적고, 마지막 원소에 단위를 쓴다.
       ("const", 값, 단위) | ("tri", 최소, 최빈, 최대, 단위) | ("uniform", 최소, 최대, 단위) | ("exp", 평균, 단위)
     단위: "h" | "min" | "s"  (내부 시간 단위는 항상 hour). 단위 없는 튜플은 시간이 아닌 값(면적 등).
  3. 실험(시나리오·반복)에서는 이 파일을 고치지 말고
     SimConfig.from_parameters().replace(...) 로 값을 바꿔서 실행한다.

값의 출처
  - 값마다의 출처 종류(명세서 · 공개 자료 · 추정 · 역산 · 실험 · 임의)와 근거는 outputs/VPP_가정값_근거표.md 에 정리.
  - ⚠️ 표시는 인터뷰로 확인해야 하는 값.
  - 추정값을 ±30% 바꿔도 결론이 그대로인지: python -m src.experiments.sensitivity

시간 기준 (중요)
  - USE_WORK_CALENDAR = True: 시계는 달력시간 (t=0 = 월요일 09:00).
    사람 작업·세척·UV·정비는 '근무시간'만 소비하고, 프린터 출력만 밤·주말에도 진행(무인운전).
  - '근무시간 h' 라고 적힌 값은 근무시간 기준 (예: 8h = 1근무일).
"""

# =========================================================
# Simulation
# =========================================================
TIME_UNIT = "hour"
WEEK_H = 168                         # 달력 1주
WARMUP_TIME = 5 * WEEK_H             # [h] 5주 워밍업 (KPI 에서 제외)
SIMULATION_TIME = WARMUP_TIME + 100 * WEEK_H   # [h] 워밍업 + 100주 측정
RANDOM_SEED = 42
REPLICATIONS = 30                    # 독립 반복 횟수 (명세서 Level 8)
REPLICATION_ROOT_SEED = 20260927     # 반복별 시드 생성용 루트

# =========================================================
# Order generation  [1번 · 공통7]
# =========================================================
ORDER_SOURCE = "csv"                 # "csv" = data 파일 재생 (공정 통과 확인용) | "random" = 확률적 생성 (실험용)
ORDER_CSV_PATH = "data/sample_orders.csv"

# 시나리오별 주문 도착률 λ [건/주, 주 40 근무시간 기준]
#   [2026-12-14 재캘리브레이션] 부품을 실제 SLA 크기(PART_CATALOG)로 바꾸자 병목이 프린터 -> 후가공 작업자로 이동
#   (같은 주문량에서 후가공 작업자 87% · 프린터 52%). 그래서 기준을 '프린터 부하율' -> '병목 자원 부하율'로 바꿈:
#   Normal / High Demand / Stress = 병목(후가공 작업자 3명) 가동률 80% / 92% / 97%.
#   30회 반복(100주, 시드 = REPLICATION_ROOT_SEED) 평균: 80.1% / 92.0% / 96.9% (프린터 ρ 46.2% / 51.9% / 54.6%)
#   예전 값 (소형 부품, 프린터 ρ 80/92/97% 기준): {"Normal": 629.7, "High Demand": 723.4, "Stress": 764.5}
SCENARIO = "Normal"
#   [v0.7.0 재캘리브레이션] 출력시간을 레이저 스캔 식으로 바꾸자(약 10배 느려짐) 병목이 다시 프린터로 이동.
#   기준 = 병목(프린터 ρ) 80% / 92% / 97%. python -m src.experiments.calibrate (10회 반복, 100주):
#   ρ 79.7% / 91.6% / 96.8% · 후가공 작업자 24.7% / 28.8% / 30.5% · 판당 1.9 / 2.5 / 3.1 개
#   (v0.6.0 값: {"Normal": 27.1, "High Demand": 31.2, "Stress": 33.1} — 후가공 작업자 80/92/97% 기준)
#   [v0.7.3 재보정] 판 확정 대기 T 8h -> 0h (판당 부품이 줄어 출력 횟수가 늘어남). 같은 기준(프린터 ρ 80/92/97%):
#   ρ 79.7% / 91.6% / 97.2% · 후가공 작업자 24.2% / 28.5% / 30.7% · 판당 1.5 / 2.1 / 3.0 개 · 납기 73.0% / 50.7% / 28.5%
#   (v0.7.0 값: {"Normal": 8.24, "High Demand": 9.72, "Stress": 10.42} — T 8h)
#   [v0.7.4 재보정] 셋업은 근무 구간 안에 끝날 때만 시작 (SETUP_WITHIN_SHIFT) + 세척 뒤 건조 30분 (DRYING_TIME).
#   같은 기준(프린터 ρ 80/92/97%, --jobs 1): ρ 79.5% / 91.6% / 97.0% · 후가공 작업자 24.5% / 28.9% / 31.0%
#   · 판당 1.6 / 2.4 / 3.4 개 · 납기 68.3% / 40.2% / 16.9%
#   (v0.7.3 값: {"Normal": 8.12, "High Demand": 9.63, "Stress": 10.48} — 퇴근 직전 셋업도 시작, 건조 없음)
#   [v0.7.4 정비 인력 1명 추가 후 재확인] λ 8.32 / 9.90 / 10.95, ρ 80.1% / 91.9% / 96.7%, 용량 274.7 그대로
#   -> 차이가 0.1건/주 미만(재보정 반복 오차 안)이라 위 값 유지
SCENARIO_ARRIVAL_RATES = {"Normal": 8.25, "High Demand": 9.81, "Stress": 10.88}
ORDER_ARRIVAL_RATE_PER_WEEK = None   # None = SCENARIO 값 사용. 숫자를 넣으면 그 값으로 덮어씀
# 도착간격 = Exp(평균 = 주당 근무시간 / λ) — 근무시간에만 도착 (random 모드)

ORDER_QUANTITY = ("const", 1)                      # 주문 1건 = 부품 1개 ⚠️
DUE_DATE_SLACK_PER_EXTRA_PART_H = None            # [v0.9.1] None = 납기 여유가 부품 수와 무관. 숫자 = 추가 부품 1개당 근무시간만큼 납기를 늘림 ⚠️ (인터뷰: 큰 주문의 납기)
# 예전 소형 부품 가정 (PART_CATALOG = None 일 때만 사용). 2026-12-14 부터 기본은 아래 PART_CATALOG
ORDER_AREA_MM2 = ("uniform", 400, 1600)            # 부품 바닥 면적 (20×20–40×40 mm)
ORDER_HEIGHT_MM = ("tri", 20, 40, 80)              # 부품 높이

# 부품 카탈로그 [2026-12-14 변경: 소형 부품 가정 -> 링크솔루션 SLA 주문 유형]  ⚠️ 크기·비율은 추정, 인터뷰 확인
#   주문마다 종류를 share 비율로 고르고, 그 종류의 바닥 가로·세로(uniform)·높이(tri)를 뽑음. 면적 = 가로 × 세로.
#   크기 상한 = 시뮬레이션 프린터 LINK SL-600 조형 크기 600 × 600 × 400 mm (layout.json, 공식 사양).
#   resin = 주문 레진 (MATERIAL_FROM_CATALOG = True 일 때, 아래 [v0.7.0] 참고).
#   근거·출처: docs/VPP_가정값_변경_2026-12-14.md
PART_CATALOG = {
    "lamp_lens":     {"name": "Automotive lamp lens / housing", "share": 0.15, "resin": "Clear",
                      "width_mm": ("uniform", 200, 450), "depth_mm": ("uniform", 150, 300),
                      "height_mm": ("tri", 100, 180, 300)},
    "interior_trim": {"name": "Interior trim / dashboard section", "share": 0.15, "resin": "ABS-like",
                      "width_mm": ("uniform", 250, 580), "depth_mm": ("uniform", 150, 400),
                      "height_mm": ("tri", 60, 120, 250)},
    "exterior_trim": {"name": "Exterior trim (mirror cap, grille / bumper segment)", "share": 0.15,
                      "resin": "ABS-like",
                      "width_mm": ("uniform", 200, 450), "depth_mm": ("uniform", 100, 250),
                      "height_mm": ("tri", 80, 130, 250)},
    "housing_proto": {"name": "Robot / drone / device housing prototype", "share": 0.20, "resin": "ABS-like",
                      "width_mm": ("uniform", 100, 300), "depth_mm": ("uniform", 80, 250),
                      "height_mm": ("tri", 40, 90, 200)},
    "design_mockup": {"name": "Product design mock-up", "share": 0.15, "resin": "White",
                      "width_mm": ("uniform", 120, 350), "depth_mm": ("uniform", 80, 250),
                      "height_mm": ("tri", 40, 100, 250)},
    "small_part":    {"name": "Small functional part / jig / bracket", "share": 0.20, "resin": "Tough",
                      "width_mm": ("uniform", 30, 120), "depth_mm": ("uniform", 20, 100),
                      "height_mm": ("tri", 15, 40, 100)},
}
ORDER_MATERIALS = {"Resin_A": 1.0}                 # 단일 레진 (PART_CATALOG 가 없거나 MATERIAL_FROM_CATALOG=False 일 때)
# [v0.7.0] 레진 호환성 [명세서 8절 Resin compatibility]: 주문 레진 = 부품 종류의 resin (카탈로그 4종 Clear·ABS-like·White·Tough,
#   링크솔루션 SLA 페이지 Clear-1·ABS-Like·White-6·Tough-1). 같은 레진끼리만 한 판(BATCH_SAME_MATERIAL_ONLY).
#   False = 예전처럼 ORDER_MATERIALS 에서 추출 (v0.6.0: 1종 -> 모든 레진이 한 판에 섞였음)
MATERIAL_FROM_CATALOG = True
URGENT_PROBABILITY = 0.10                          # 긴급 10% ⚠️
# [2026-12-14 변경: 2배] 링크솔루션 SLA 페이지 제작기간 4~10일 -> 일반 Tri(4,6,10) 근무일. 긴급도 같은 비율(×2)
#   (예전: 일반 ("tri", 16, 24, 40, "h") = Tri(2,3,5) 근무일, 긴급 ("tri", 4, 8, 16, "h") = Tri(0.5,1,2) 근무일)
DUE_DATE_SLACK_NORMAL = ("tri", 32, 48, 80, "h")   # 근무시간 = Tri(4,6,10) 근무일
# [v0.7.0 변경] 긴급 Tri(1,2,4) -> Tri(2,3,5) 근무일: 출력이 느려진 뒤 '빈 공장' 리드타임이 근무 19h(중앙)·38h(90%)라
#   예전 긴급 여유(최빈 16h)로는 기다림이 전혀 없어도 절반 가까이 못 지킴. 긴급 = 빈 공장에서 걸리는 시간 정도로 잡음.
#   일반 Tri(4,6,10) 근무일은 빈 공장 90% 값(약 4.7 근무일)보다 커서 유지 (python -m src.experiments.calibrate, 2026-12-16)
#   [v0.7.3] T = 0 뒤 빈 공장 리드타임 근무 10.7h(중앙) · 28.1h(90%) -> 긴급 Tri(2,3,5) 는 90% 값보다 커서 그대로 둠
DUE_DATE_SLACK_URGENT = ("tri", 16, 24, 40, "h")   # 근무시간 = Tri(2,3,5) 근무일 ⚠️
# [v0.7.2] 납기 여유를 세는 달력 = 고객 영업일 (월–금 09–18, 하루 8h). 공장 근무시간(WORK_DAYS · WORK_WINDOWS)을
#   바꿔도 고객이 받는 납기 날짜는 그대로 -> 토요일 근무 · 근무 연장 비교가 공정해짐. 기본 근무시간에서는 예전과 결과 같음.
#   None = 예전처럼 공장 근무 달력으로 셈
DUE_DATE_CALENDAR = {"days": 5, "windows": [(9.0, 12.0), (13.0, 18.0)]}

# =========================================================
# Equipment
# =========================================================
# [v0.7.4] 회사소개서 기준 SLA 장비 44대 (SL-1500 10 · SL-2300 6 · 800 mm급 SLA 28). 모델은 그중 레진 출력 셀 1개를
#   [v0.8.3] 3D 배치(layout.json)의 큰 기종은 공개 사진이 있는 SL-1600 모양으로 그림 — 소개서의 SL-1500 과 같은 장비인지 인터뷰 확인.
#   모델 계산에는 쓰지 않음 (시뮬레이션 프린터 = SL-600 가정)
#   프린터 2대로 줄인 가정 (판 크기는 공식 사양이 있는 SL-600 600 x 600 mm). 대수 · 기종은 인터뷰로 확인 ⚠️
VPP_PRINTER_COUNT = 2                # ⚠️ 인터뷰 최우선
WASHING_MACHINE_COUNT = 1
UV_CURING_MACHINE_COUNT = 1

# =========================================================
# Build plate / batch formation
#   배치 확정: 면적 채움률(S) 또는 최장 대기(T) 중 먼저. 같은 재료끼리, 도착 순서대로 채움.
# =========================================================
BUILD_PLATE_MAX_PARTS = None         # 부품 수 상한 없음 (면적 기준)
# [2026-12-14 변경] 200 x 200 mm(40,000) -> 600 x 600 mm: 시뮬레이션 프린터 P1·P2 = LINK SL-600 (공식 조형 600×600×400)
BUILD_PLATE_AREA_MM2 = 360_000       # 600 x 600 mm
BATCH_FILL_RATIO = 0.70              # S = 252,000 mm² (비율은 그대로)
# [2026-12-14 추가] 다음 부품이 판 위에 '실제로' 놓이는지 확인 (부품 사이·가장자리 간격 mm). 못 놓으면 배치 확정(OVERFLOW).
#   큰 부품은 면적 합만으로는 판에 다 올라간다는 보장이 없어서 (예: 560×380 + 450×300). None = 면적만 확인(예전)
#   5 mm = 서포트·탈거 공구가 들어갈 최소 간격 가정 ⚠️ 인터뷰 확인
PLATE_PART_GAP_MM = 5
# [v0.7.3] T 8h -> 0h: 프린터가 비면 그때까지 모인 판을 바로 올림 (채움률 S 에 닿으면 프린터와 상관없이 확정은 그대로).
#   8h 는 출력이 4–9h 이던 때 정한 값. T 비교 (python -m src.experiments.batch_wait, 30회 x 100주):
#   T = 0 이 가장 좋음 — T 8h -> 0h 이면 납기 Normal 59.6 -> 67.2%, Stress 13.1 -> 16.0%, 판당 2.0 -> 1.6개 (v0.7.4 재측정)
#   기다리는 동안 프린터가 놀고, 판에 더 모아도 출력시간이 그만큼 길어져 얻는 것이 없음
#   ⚠️ 인터뷰: 프린터가 비었을 때 판이 덜 차도 바로 올리나? 얼마나 기다리나?
BATCH_MAX_WAIT_TIME = ("const", 0, "h")   # T = 근무시간 (0 = 프린터가 비는 즉시)
BATCH_SAME_MATERIAL_ONLY = True
# [v0.7.0] T 가 지나도 빈 프린터가 없으면 판을 열어 두고 같은 레진 부품을 계속 받음 -> 프린터가 비면 그때 확정.
#   출력 1회가 수십 시간이라 T 에 바로 닫으면 판에 1~2개만 실려 프린터 시간이 빈 판 출력에 쓰임 (v0.7.0 재보정에서 확인).
#   채움률 S 에 닿으면 프린터와 상관없이 바로 확정 (예전과 같음). 긴급 전용 배치(URGENT_BATCH_MAX_WAIT_TIME)는 T 그대로.
#   False = 예전 규칙 (T 가 지나면 바로 확정)
BATCH_CLOSE_WHEN_PRINTER_FREE = True

# =========================================================
# Washing / UV curing  [6 · 7번]
# =========================================================
# [v0.7.0 확인] 판 1장 = 평균 1.5~3부품(v0.7.3 Normal~Stress, 최대 10개 안팎)이라 로드 용량 10·15 는 사실상 '판 1장 = 로드 1개'로 동작함
WASHING_LOAD_CAPACITY = 10           # 부품/로드 ⚠️ (세척조 크기 인터뷰)
UV_CURING_LOAD_CAPACITY = 15         # 부품/로드 ⚠️ (UV 챔버 크기 인터뷰)

# =========================================================
# Queue / buffer limits   None = 제한 없음 (기존 동작)
#   SPARE_BUILD_PLATFORMS : 예비(여분) 빌드 플랫폼 수. 프린터마다 플랫폼 1개가 달려 있고, 출력이 끝난 플랫폼은
#                           탈거(Part Removal)가 끝나야 다시 빈 플랫폼이 됨. 빈 플랫폼이 없으면 프린터는 출력물을 단 채
#                           Blocked (다음 출력 불가). 0 = 예비 없음 ⚠️ 인터뷰 확인 (예비 플랫폼 몇 개?)
#   WIP_LIMIT             : 공장에 투입된 주문 수 상한 (CONWIP). 투입 = 작업 배정 시작, 완료(포장·폐기)되면 자리 반납.
#                           자리가 없으면 새 주문은 접수 단계(전산)에서 대기 — 거절하지 않음 ⚠️
#   WASH_BUFFER_PARTS     : 세척기 앞 대기 선반 용량 [부품]. 배치는 이 자리를 확보해야 플랫폼에서 탈거 시작
#                           (자리 없음 -> 플랫폼이 안 비워짐 -> 예비 플랫폼이 없으면 프린터 Blocked) ⚠️
#   UV_BUFFER_PARTS       : UV기 앞 대기 선반 용량 [부품]. 배치는 이 자리를 확보해야 세척 시작 ⚠️
#   (선반 용량이 배치 부품 수보다 작으면 배치는 용량만큼만 확보 — 교착 방지. 로드가 설비에 들어가면 자리 반납)
# =========================================================
# [v0.7.0] 빌드 플랫폼은 유한 [명세서 8절 Build Plate]: 프린터마다 1장 + 예비 1장 ⚠️ (None = 무한, v0.6.0 까지)
#   투입은 근무시간에만 하므로 밤에 판을 바꾸지는 않음. 효과 = 아침에 아직 못 꺼낸 판이 있어도 예비 판으로 바로 다음 출력
SPARE_BUILD_PLATFORMS = 1
WIP_LIMIT = None
WASH_BUFFER_PARTS = None
UV_BUFFER_PARTS = None

# =========================================================
# Processing time   (단위) 주문당 / 배치당 / 로드당 / 부품당
# =========================================================
JOB_ASSIGNMENT_TIME = ("tri", 2, 5, 12, "min")      # 주문당 ⚠️
BUILD_PREPARATION_TIME = ("const", 0, "h")          # 배치당 [별도 정의 없음 — 준비는 출력 셋업 0.5h 에 포함]

# [v0.7.0] 출력시간 방식
#   "scan"   = 셋업 + 층수 x 리코팅 + 레이저 스캔(부품 면적 비례). SL-600 은 레이저 SLA 라 층마다 레이저가 부품 단면을
#              선으로 그어 굳힘 -> 판에 부품이 많을수록 층당 시간이 늘어남
#   "height" = 셋업 + ceil(최대높이/레이어) x 레이어당 고정 시간 (v0.6.0 까지. 판 1장 약 1,460 g/h 로
#              공개 600 mm급 SLA 75~180 g/h 보다 8~20배 빨랐음 — 2026-12-16 확인)
#   "fixed"  = VPP_BUILD_TIME (로직 테스트용)
VPP_BUILD_TIME_MODE = "scan"
VPP_BUILD_TIME = ("const", 3.7, "h")                # fixed 모드일 때만 사용 (참고: 예전 소형 부품 평균 3.70h, 지금 scan 모드 판 평균 약 40h)
BUILD_SETUP_TIME = ("const", 0.5, "h")              # 준비·캘리브레이션·드레인
LAYER_THICKNESS_MM = 0.1                            # [v0.7.0] 0.05 -> 0.1 (대형 부품 일반값, 600 mm급 SLA 0.05~0.25) ⚠
TIME_PER_LAYER = ("const", 8, "s")                  # height 모드에서만 사용 (경화 3초 + 리코팅 5초)
# scan 모드 [v0.7.0]  ⚠ 모두 가정 — 판 1장 출력 속도가 약 130 g/h 가 되도록 맞춤 (공개 600 mm급 SLA 75~180 g/h)
RECOAT_TIME_PER_LAYER = ("const", 10, "s")          # 층마다 플랫폼 하강 + 레진 고르기 ⚠ (링크솔루션 공개: 커튼 코터 1.5 s + 대기 15 s ≈ 16.5 s/층 -> 민감도에서 확인)
SCAN_SPEED_MM_S = 3000                              # 유효 스캔 속도 ⚠ = g/h 에 맞춘 값 (가속 · 점프 · 윤곽선 포함). 카탈로그는 최대 12 m/s, 실사용 8 m/s
HATCH_SPACING_MM = 0.1                              # 레이저 선 간격 (빔 지름 0.1 mm 급) ⚠
SCAN_FILL_RATIO = None                              # 바닥 면적 중 층마다 실제로 굳히는 비율. None = RESIN_FILL_RATIO 평균 (0.32)
# ⚠ 출력시간에는 SCAN_FILL_RATIO ÷ SCAN_SPEED_MM_S 만 쓰임 → 0.32 는 유효 스캔 속도 3 m/s 와 한 묶음으로 g/h 에 맞춘 값.
#   대형 껍데기 부품은 실제 비율이 더 낮을 수 있음(범퍼 사례 역산 약 2%) → 0.05 · 0.1 · 0.2 결과는 sensitivity 'fill' (v0.7.5)

PART_REMOVAL_TIME = ("tri", 1, 2, 4, "min")         # 배치당 (플레이트 탈착) ⚠️
PART_REMOVAL_TIME_PER_PART = ("tri", 10, 20, 40, "s")   # 부품당 ⚠️
WASHING_TIME = ("tri", 5, 10, 15, "min")            # 로드당 ⚠️
# [v0.7.4] 세척 뒤 UV 전 건조 (사람 · 설비 없이 선반에서 기다림). None = 바로 UV.
#   Formlabs 후처리 안내: IPA 세척 뒤 "최소 30분" 건조 (formlabs.com/support/SLA-basic-finishing) -> 공개 최소값 사용
DRYING_TIME = ("const", 30, "min")                  # 공개 자료. 실제 건조 방식(바람 · 시간) ⚠️ 인터뷰 Q12
# [v0.7.0] 10~25분 -> 15~120분: 산업용 SLA 후경화는 재료에 따라 15~120분 (3D Systems PostCure 1050 브로슈어).
#   레진별 값은 근거가 없어 범위 하나로 둠 ⚠️
UV_CURING_TIME = ("tri", 15, 45, 120, "min")        # 로드당 ⚠️
LOAD_HANDLING_TIME = ("tri", 1, 2, 3, "min")        # 로드당 적재+인출 (반씩), 설비 점유에 포함
SUPPORT_REMOVAL_TIME = ("tri", 30, 60, 150, "s")    # 부품당 ⚠️
SURFACE_TREATMENT_TIME = ("tri", 60, 120, 300, "s") # 부품당, 모든 부품에 적용 ⚠️
INSPECTION_TIME = ("tri", 20, 40, 90, "s")          # 부품당 전수검사 ⚠️
PACKAGING_TIME = ("tri", 30, 60, 120, "s")          # 부품당 (합격품만) ⚠️

# 부품당 작업시간의 크기 배율 [2026-12-14 추가]  ⚠️ 지수는 가정
#   실제 시간 = 위 분포에서 뽑은 값 × (부품 바닥 면적 / ref_area_mm2) ^ 지수
#   ref_area_mm2 = 1,000 mm² = 예전 평균 부품 -> 예전 크기 부품은 예전 시간 그대로 (위 분포 값은 안 바꿈)
#   지수 1   : 서포트 제거·표면처리 — 손으로 떼고 다듬는 면적이 넓어지는 만큼 (면적 비례)
#   지수 0.5 : 검사·포장·부품 탈거 — 재는 곳·포장 둘레·떼어 내는 길이만큼 (길이 비례)
#   None 이면 배율 1 (예전 모델). 세척·UV 로드당 시간은 레진·장비가 정하므로 배율 없음
PART_TIME_SIZE_SCALING = {
    "ref_area_mm2": 1000,
    "exponent": {"SUPPORT_REMOVAL_TIME": 1.0, "SURFACE_TREATMENT_TIME": 1.0,
                 "INSPECTION_TIME": 0.5, "PACKAGING_TIME": 0.5, "PART_REMOVAL_TIME_PER_PART": 0.5},
}

# =========================================================
# Human resources  [최종 하류 인력 재검증]
#   JOB_ASSIGNMENT_WORKER : Job Assignment (주문·재출력 주문), Build Preparation
#   POST_PROCESS_WORKER   : Part Removal, 세척·UV 적재/인출, Support Removal, Surface Treatment, 이동 ①~④
#   QUALITY_INSPECTOR     : Inspection + Packaging 겸직 (PACKER_COUNT = 0), 이동 ⑤
#   PRINTER_OPERATOR      : 작업 정의 없음 -> 0 (모델에서 사용 안 함) ⚠️ 인터뷰 확인
# =========================================================
JOB_ASSIGNMENT_WORKER_COUNT = 3
POST_PROCESS_WORKER_COUNT = 3
QUALITY_INSPECTOR_COUNT = 1
PACKER_COUNT = 0
PRINTER_OPERATOR_COUNT = 0
# [v0.7.4] 정비 인력(Maintenance Personnel, 명세서 8절): 설비 고장 수리 · PM 을 이 사람이 와서 함 (ID MT1 …)
#   설비는 사람을 기다리는 동안에도 Down / Maintenance. 수리 · PM 은 근무시간에만 (사람이 하므로)
#   0 = 사람 없이 시간만 흐름 (v0.7.3 까지). 1명 = 소규모 공장에 전담 정비 인력 1명 가정 ⚠️ 인터뷰 확인
#   안전관리자(Safety Manager)는 공정 작업이 없어 모델에 넣지 않음
MAINTENANCE_WORKER_COUNT = 1
# [v0.7.0] 출력 셋업(레진 확인·판 장착·캘리브레이션, BUILD_SETUP_TIME + 레진 통 교체)을 맡는 역할 [명세서 8절 작업자 필요 여부]
#   프린터는 이 사람이 와서 셋업을 시작해야 출력 시작. None = 사람 없이 셋업 (v0.6.0 까지)
#   작업배정(JA) 담당: 역할 정의(Job Assignment, Build Preparation)와 같고 가동률이 낮음(약 2%) ⚠️
BUILD_SETUP_WORKER = "job_assignment_workers"
# [v0.7.4] 셋업은 지금 근무 구간(점심 전 · 퇴근 전) 안에 끝날 때만 시작하고, 아니면 다음 구간 시작에 함.
#   False = 퇴근 직전에 시작한 셋업도 사람 없이 끝나고 밤새 출력 (v0.7.3 까지, 판의 약 14%)
#   ⚠️ 인터뷰: 퇴근 직전에 판이 오면 잔업으로 셋업을 마치고 밤새 돌리나, 다음 날 아침에 하나?
SETUP_WITHIN_SHIFT = True

# 작업자 유연화
#   인원수 = 위 *_COUNT, 걷기·운반 기본 속도 = 아래 WALK_SPEED_M_S · CARRY_SPEED_M_S
#   WORKER_HOME      : 역할 -> 시작 위치(방). 일이 없을 때 이 방에서 출발 (방 이름 = ROOM_DOOR_X_M 의 키)
#   WORKER_OVERRIDES : 사람별 덮어쓰기 {작업자 ID: {"home": 방, "speed": 속도 배율, "skills": [지원 역할]}}
#                      speed  = 기본 속도에 곱하는 값 (1.0 = 기본, 0.8 = 20% 느림 · 신입, 1.2 = 20% 빠름)
#                      skills = 다기능 작업자: 자기 역할 외에 '지원'할 수 있는 역할. 그 역할에 일이 밀려 있고
#                               자기 역할 대기열이 비어 있을 때만 가서 맡음 (자기 일 우선, 맡은 일은 끝까지)
#                      예) {"PP2": {"speed": 0.8}, "PP3": {"home": "Wash Room"},
#                           "QI1": {"skills": ["post_process_workers"]}}
#   기본값 = 기존 모델과 같음 (결과·이벤트 로그 동일). 대시보드 사이드바 Workers 에서 바꿀 수 있음
WORKER_HOME = {
    "job_assignment_workers": "Print Room",
    "post_process_workers": "Post-processing Room",
    "quality_inspectors": "Inspection Room",
    "packers": "Packing Room",
    "printer_operators": "Print Room",
    "maintenance_workers": "Print Room",
}
WORKER_OVERRIDES = {}
# 작업자 배치 방식
#   "dedicated" : 주 역할만 함 (skills 무시) — 기존 모델
#   "cross"     : 주 역할 우선, 자기 역할 대기열이 비어 한가할 때 skills 역할 지원
#   "pooled"    : 역할 소속 없음. 일이 생기면 그 일을 할 줄 아는 사람(주 역할 + skills) 중
#                 비어 있고 가장 가까운 사람이 맡음 (모든 일이 한 줄로 먼저 온 순서). 주 역할 0명도 가능
WORKFORCE_MODE = "dedicated"

# =========================================================
# Working calendar
# =========================================================
USE_WORK_CALENDAR = True
# [v0.8.3 확인] False 로 하면 '1주 = 연속 40h' 시계가 됨 (λ 도 40h 당). 사람뿐 아니라 프린터도 그 40h 만 돌아
#   밤·주말 무인 출력이 빠지므로 같은 공장이 아님: Normal 30회 × 100주에서 처리량 주 3.1건 < 도착 8.25건 -> 납기 0%.
#   (λ 를 8.25×40/168 로 낮춰도 납기 52%, Normal 67% 와 비교 불가). 결과 비교는 True 로만. MES Run 화면에는 이 칸이 없음
# [v0.7.2] 프린터 1대가 밤·주말에 '판은 있는데 올릴 사람이 없어' 노는 시간 주 약 28h (대부분 주말, v0.7.4 재측정).
#   토요일도 근무하면 20h 로 줄고 납기 Normal 67% -> 82%, Stress 16% -> 40% (python -m src.experiments.night)
#   셋업은 근무 구간 안에 끝날 때만 시작 (SETUP_WITHIN_SHIFT)
#   ⚠️ 인터뷰: 주말 근무·주말 판 교체 여부
WORK_DAYS = 5                        # 월~금
WORK_WINDOWS = [(9.0, 12.0), (13.0, 18.0)]   # 점심 12~13 제외, 하루 8h
PRINTER_UNATTENDED = True            # 투입은 근무시간에만, 출력은 밤·주말에도 계속 ⚠️ 인터뷰 최우선

# =========================================================
# Transportation   받는 쪽 작업자가 소모, 설비는 점유하지 않음
#   ① 출력→탈거(배치) ② 탈거→세척(세척 로드) ③ 세척→UV(UV 로드) ④ UV→서포트(UV 로드) ⑤ 표면처리→검사(배치)
#   ⑥ 검사→포장(배치의 합격품, 포장 담당 / 없으면 검사원) — 검사실·포장실이 다른 방이라 이동 추가
#   AMR 모드에서 문 앞 선반까지 들고 나오는 사람(보내는 쪽): ①~⑤ 후공정 작업자, ⑥ 검사원
#   불량 부품은 폐기 후 같은 파일로 새로 출력하므로 프린터실로 옮기는 이동은 없음
# =========================================================
TRANSPORT_ENABLED = True
# 운반 주체: "amr" = 보내는 사람이 문 앞 선반에 놓음 -> AMR 이 복도로 운반해 도착 방 문 앞 선반에 자동 하역
#                    -> 받는 사람이 선반에서 꺼내 방 안으로  (회사 AMR 보유 확인, 운용 방식은 ⚠️ 인터뷰 확인)
#           "worker" = 받는 쪽 작업자가 출발 방 작업 위치 -> 도착 방 작업 위치까지 직접 들고 감 (비교 시나리오)
TRANSPORT_MODE = "amr"
# 이동시간: "distance" = 거리 ÷ 속도 (아래 가정 배치도). 작업자의 빈손 이동(다음 작업 장소로 걷기)도 모두 포함
#           "fixed"    = 운반 1회 = DEFAULT_TRANSPORT_TIME, 빈손 이동 없음 (기존 방식, 로직 테스트용 · worker 모드 전용)
MOVE_TIME_MODE = "distance"
DEFAULT_TRANSPORT_TIME = ("tri", 1, 2, 4, "min")    # fixed 모드에서만 사용 ⚠️

# 가정 배치도 ⚠️ (실제 배치는 인터뷰 확인): 일자형 복도 양쪽에 방, 방마다 복도 쪽 문 1개.
#   문 위치 = 복도 왼쪽 끝에서 문까지 거리 [m]. 대시보드 Replay 그림과 같은 배치 (화면 1칸 = 2.5 m)
#   방 안 작업 위치 <-> 문(복도 가운데) 거리 = ROOM_DEPTH_M
#   두 방 사이 이동 거리 = 출발 깊이 + |문 위치 차이| + 도착 깊이 (같은 방이면 0, 문 <-> 작업 위치면 깊이만)
ROOM_DOOR_X_M = {
    "Print Room": 7.4, "Post-processing Room": 22.6,                 # 복도 위쪽
    "Packing Room": 3.6, "Inspection Room": 11.2, "UV Room": 18.8, "Wash Room": 26.4,   # 복도 아래쪽
}
ROOM_DEPTH_M = 2.5
WALK_SPEED_M_S = 1.0                 # 빈손 걷기 ⚠️
CARRY_SPEED_M_S = 0.8                # 짐 들고 걷기 ⚠️
SHELF_HANDLING_TIME = ("const", 10, "s")   # 사람이 문 앞 선반에 놓기 / 꺼내기 1회 ⚠️

# AMR (TRANSPORT_MODE = "amr")  ⚠️ 전부 가정값 — 대수·속도·하역 방식 인터뷰 확인
AMR_COUNT = 2
AMR_SPEED_M_S = 1.0                  # 복도 주행 속도
AMR_TRANSFER_TIME = ("const", 15, "s")     # 선반에서 자동 적재 / 선반에 자동 하역 1회
AMR_HOME = "Print Room"              # 시작 위치 (그 방 문 앞)
# [v0.9.0] AMR 충전 ⚠️ 전부 가정값 (인터뷰: 배터리 용량 · 충전소 위치 · 충전 시간)
#   None = 배터리를 모델링하지 않음 (예전 동작, 충전 없음). 숫자 = 완충으로 움직일 수 있는 시간 [h] (빈 차 이동 + 적재 + 주행 + 하역).
#   운반을 끝냈을 때 남은 배터리가 AMR_CHARGE_BELOW 비율 이하면 AMR 은 충전소(AMR_CHARGER 방 문 앞)로 가서 완충한다.
#   충전하는 동안 그 AMR 은 호출에 응하지 못한다. 충전 시간 = (빈 만큼 / 용량) x AMR_FULL_CHARGE_H.
AMR_BATTERY_ACTIVE_H = None
AMR_CHARGE_BELOW = 0.2
AMR_FULL_CHARGE_H = 2.0
AMR_CHARGER = "Print Room"           # 충전소 방 (ROOM_DOOR_X_M 의 방 이름) — 3D 충전 패드도 이 방 문 앞에 그려짐
# [v0.9.2] True = 운반을 맡기 전에, 이 운반(빈 차 이동 + 적재 + 주행 + 하역)을 마칠 배터리가 모자라면 먼저 충전 (기본: 운반을 끝낸 뒤에만 판단)
AMR_PRECHECK_BATTERY = False

# [v0.9.0] 복도 혼잡 (사람 + AMR) ⚠️ 전부 가정값 (인터뷰: 복도 폭 · AMR 이 사람 앞에서 서는지 · 추월 가능 여부)
#   None = 혼잡 없음 (예전 동작: 복도를 지날 때 기다리는 일이 없음).
#   숫자 = 복도를 CORRIDOR_SEGMENT_M 길이의 칸으로 나누고, 한 방향의 한 칸에 동시에 있을 수 있는 수 (사람 + AMR 합).
#   칸이 차 있으면 다음 칸으로 못 들어가고 기다린다 (앞 사람 · AMR 을 못 추월). 반대 방향은 서로 막지 않음 (두 줄 통행).
#   적용: AMR 의 빈 차 이동 · 운반 · 충전 이동, 사람의 빈손 걷기 (AMR 모드). 문 앞에 서 있는 것은 칸을 막지 않음.
#   기본은 TRANSPORT_MODE = "worker" 에서 사람이 짐 들고 복도를 지나는 이동에는 적용 안 함 (CORRIDOR_WORKER_CARRY 로 켬).
CORRIDOR_LANE_CAPACITY = None
CORRIDOR_SEGMENT_M = 2.5
# [v0.9.2] True = 사람이 직접 나르는 운반 (TRANSPORT_MODE = "worker") 도 복도 칸을 씀. CORRIDOR_LANE_CAPACITY 가 켜져 있어야 함.
CORRIDOR_WORKER_CARRY = False

# 공정(명세서 8.1절) -> 방 이름. 이벤트 로그 location 열과 이동 거리(ROOM_DOOR_X_M)에 쓰임
# ⚠️ 가정값 — 실제 공장 배치는 인터뷰 확인 필요
# 주문은 온라인으로 접수 -> 별도 주문 데스크 없음. 작업 배정은 프린터실 PC 에서 처리
# "Virtual" = 실물이 없는 정보 처리 단계 (접수, 배치 구성 = 출력 파일 묶기). 부품은 출력 시작부터 실물로 존재
LOCATIONS = {
    "Order Reception": "Virtual",
    "Job Assignment": "Print Room",
    "Batch Formation": "Virtual",
    "VPP Build": "Print Room",
    "Part Removal": "Post-processing Room",
    "Washing": "Wash Room",
    "UV Curing": "UV Room",
    "Support Removal": "Post-processing Room",
    "Surface Treatment": "Post-processing Room",
    "Inspection": "Inspection Room",
    "Packaging": "Packing Room",
    "Transport": "Corridor",
}

# =========================================================
# Scheduling  [공통2 · 공통7]
# =========================================================
DEFAULT_SCHEDULING_RULE = "FCFS"

# =========================================================
# Failure / rework
# =========================================================
# [v0.7.0] 0 -> 3% ⚠️ 인터뷰: 제조사 의뢰 시험(225회)에서 Form 4 1.3%, 비교 프린터 13.8%·25.3% (Formlabs 백서).
#   대형 산업용 SLA 실제 값은 링크솔루션 확인 필요 -> 민감도 분석 대상
PRINT_FAILURE_RATE = 0.03
# [v0.7.0] 레진 통 교체: 프린터에 걸린 레진과 다른 레진 배치를 출력할 때 셋업에 더해짐 ⚠️ (교체 가능 여부·시간 인터뷰)
#   None = 교체 시간 없음. 빈 프린터가 여럿이면 같은 레진이 걸린 프린터를 먼저 씀 (Machine Assignment)
VAT_CHANGE_TIME = ("const", 1, "h")
INSPECTION_FAILURE_RATE = 0.04       # ⚠️ 인터뷰 최우선
REWORK_ENABLED = True                # 불량 -> 폐기 후 재출력 (Job Assignment 부터)
REWORK_SAME_GEOMETRY = True          # True = 같은 부품(면적·높이) 재출력 / False = 분포에서 새로 추출(기존 검증 방식)

# =========================================================
# Breakdown / PM    비선점: 진행 중 작업은 끝까지, 다음 투입 직전에 점검
#   mtbf     : 고장 간 '가동시간' Exp 평균 [h]
#   repair   : 수리시간 분포
#   pm_every : PM 주기 [달력 h]
#   pm       : PM 소요 분포
#   pm_offsets: 대별 첫 PM 기준점 어긋남 [h] (프린터 2대 PM 동시 방지)
# =========================================================
BREAKDOWN_ENABLED = True
MAINTENANCE_IN_WORK_HOURS_ONLY = True     # 수리·PM 은 근무시간에만 진행 ⚠️ 인터뷰 확인 (정비 인력이 있으면 항상 근무시간)
EQUIPMENT_FAILURE = {
    "printer": {"mtbf": 250.0, "repair": ("tri", 2, 4, 8, "h"),
                "pm_every": 4 * WEEK_H, "pm": ("tri", 1, 2, 3, "h"), "pm_offsets": [0.0, 2 * WEEK_H]},
    "washing": {"mtbf": 400.0, "repair": ("tri", 1, 2, 4, "h"),
                "pm_every": 8 * WEEK_H, "pm": ("tri", 0.5, 1, 1.5, "h"), "pm_offsets": [0.0]},
    "uv_curing": {"mtbf": 400.0, "repair": ("tri", 1, 2, 4, "h"),
                  "pm_every": 8 * WEEK_H, "pm": ("tri", 0.5, 1, 1.5, "h"), "pm_offsets": [0.0]},
}
# 프린터 유효 처리용량 [h/주]: 포화 시 주당 최대 출력시간 (1번 정의 B 의 분모)
#   None 이면 부하율(ρ) KPI 생략. 설정 변경 후 재측정: python -m src.analysis.capacity
#   [2026-12-14 재측정] 106.4 -> 128.6 (python -m src.analysis.capacity, 시드 42/7/123 = 129.13/128.51/128.23).
#   큰 부품은 출력 1회가 길어(평균 약 9h) 밤 무인운전 시간을 더 많이 씀 -> 주당 쓸 수 있는 출력시간이 늘어남
#   [v0.7.0 재측정] 128.6 -> 271.1 (전체 공정·작업자 20배로 측정, 시드 42/7/123 = 269.4/267.8/276.0).
#   출력 1회가 수십 시간이라 밤·주말 무인운전을 거의 다 씀. 통 교체·예비 판 부족으로 막히는 시간 포함
#   [v0.7.3 재측정] T 8h -> 0h: 271.1 -> 271.8 (시드 42/7/123 = 270.0/272.0/273.5)
#   [v0.7.4 재측정] 셋업 근무 구간 안에서만 + 건조 30분: 271.8 -> 274.7 (시드 42/7/123 = 276.0/272.0/276.2).
#   정비 인력 1명을 넣고 다시 재도 274.7 (용량 측정은 작업자 · 정비 인력 20배라 사람 대기가 없음)
PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK = 274.7
# [v0.7.4] 위 용량을 잰 프린터 대수. VPP_PRINTER_COUNT 를 바꾸면 ρ 분모를 대수에 비례해 맞춤 (SimConfig.printer_capacity_h_per_week).
#   근무 달력을 바꾸면(토요일 근무 등) 맞추지 않으므로 ρ 는 평일 기준 — 비교 실험의 ρ 가 100% 를 넘을 수 있음
PRINTER_CAPACITY_MEASURED_PRINTERS = 2

# =========================================================
# Consumables    재고 제약 없음 (소모량 추적만)
# =========================================================
RESIN_TRACKING = True
RESIN_FILL_RATIO = ("tri", 0.20, 0.30, 0.45)         # 부품 부피 = 면적 x 높이 x 충전률 ⚠️
RESIN_SUPPORT_RATIO = 0.15                           # 서포트 추가 소모 ⚠️
CLEANING_LIQUID_CHANGE_EVERY_LOADS = 50              # 세척 로드 N회마다 교체 (None = 교체 없음) ⚠️
CLEANING_LIQUID_CHANGE_TIME = ("tri", 10, 15, 25, "min")   # 교체 동안 세척기 사용 불가 ⚠️
# [v0.7.4] 세척액(IPA) 1회 교체량 [L] -> KPI washing_liquid_L_per_week = 교체 횟수/주 x 이 값
#   Formlabs Form Wash L 탱크 42 L (Form Wash V2 15 L · V1 8.6 L, Formlabs 'Replacing IPA' 지원 문서) ⚠️ 실제 세척기 확인
CLEANING_LIQUID_VOLUME_L = 42
