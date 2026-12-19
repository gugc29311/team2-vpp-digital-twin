# -*- coding: utf-8 -*-
"""
실험 프리셋: parameters.py 를 고치지 않고 '설정 변경 묶음'으로 정의하는 시나리오.

  SCENARIO(Normal / High Demand / Stress) 는 도착률 λ 만 바꾸고,
  프리셋은 그 위에 다른 값(긴급 비율 등)을 함께 바꾼다.

  Rush Order : λ 는 Normal 그대로, 긴급 주문 비율 10% -> 30% ⚠️ 30% 는 가정값 (인터뷰 확인 필요)
               긴급 여부 추출은 비율과 무관하게 난수를 1개씩 쓰므로 도착 패턴·면적·높이는 Normal 과 같다
               -> 같은 시드면 '긴급 비율만 다른' 공정한 비교.

  With Limits: Normal 그대로 + 큐·버퍼 상한을 민감도 분석 추천값으로 켬 (src/experiments/queue_limits.py, 지금 물량 기준).
               예비 플랫폼 1 · WIP 20건 · 세척기 선반 8부품 · UV기 선반 8부품 ⚠️ 모두 가정값 (인터뷰 확인 필요)
               지금 물량에서 선반 8부품(판 약 4장)은 거의 차지 않고, WIP 20 은 Stress 에서만 걸림 (queue_limits.py, 10회 x 40주).
               기본값(parameters.py)은 예비 판 1개 외에 '제한 없음' -> 검증된 기준 결과는 바뀌지 않음.
  Recommended: Normal 그대로 + 운영 추천안 = 프린터 순서 규칙 긴급 우선(URGENT_FIRST)만.
               판을 바로 확정(T=0)하는 지금 기본에서 전체 납기는 평균적으로 그대로(기본 +0.2%p, 추정값에 따라 −4%p–+5%p)이고 긴급 납기만 오름 (src/experiments/recommended.py).
               긴급끼리 판(URGENT_BATCH_MAX_WAIT_TIME)은 넣지 않음: 긴급 납기는 더 오르지만 일반 주문 납기가 약 5%p 떨어짐 -> 비교용.
               With Limits 상한도 넣지 않음: WIP 상한의 접수 대기 줄이 도착 순서(FIFO)라 Stress 에서 긴급 주문이
               일반 주문 뒤에 묶이고 전체 납기도 떨어짐.
               토요일 근무 · 근무시간 변경은 공장 운영 결정이라 넣지 않고 비교용으로만 봄 (src/experiments/night.py).
  Cross Help : Normal 그대로 + 배치 방식 cross. 작업배정 3명(JA1–3) · 검사원(QI1)이 자기 일이 없을 때 후공정을 도움.
               비교용: 지금 병목은 프린터라 후공정이 한가해서 결과가 기본과 거의 같음 (src/experiments/staffing.py).
               ⚠️ '작업배정·검사원도 서포트 제거·표면처리를 같은 속도로 할 수 있다' 는 가정값
               기본값(parameters.py)은 그대로 dedicated.

사용
  python main.py --preset "With Limits"                # 상한을 켠 Normal
  python main.py --preset "Recommended"                # 운영 추천안
  python main.py --preset "Cross Help"                 # 작업배정·검사원이 후공정 지원 (cross)
  python main.py --preset "Rush Order"                 # 1회
  python main.py --preset "Rush Order" --reps 30       # 30회 반복

  from src.experiments.scenarios import apply_preset
  cfg = apply_preset(SimConfig.from_parameters(), "Rush Order")
"""

_CROSS_HELPERS = ("JA1", "JA2", "JA3", "QI1")

# With Limits 상한 (queue_limits.py 추천값) ⚠️ 가정값
LIMITS = dict(SPARE_BUILD_PLATFORMS=1, WIP_LIMIT=20, WASH_BUFFER_PARTS=8, UV_BUFFER_PARTS=8)
# Recommended 운영 추천안 (recommended.py 가 비교용 설정과 함께 효과를 봄)
RECOMMENDED = dict(DEFAULT_SCHEDULING_RULE="URGENT_FIRST")
# 비교용: 긴급끼리 판 (긴급만 모은 판을 이 시간 안에 확정)
URGENT_PLATES = {"4h": dict(URGENT_BATCH_MAX_WAIT_TIME=("const", 4, "h")),
                 "0h": dict(URGENT_BATCH_MAX_WAIT_TIME=("const", 0, "h"))}

PRESETS = {
    "Rush Order": dict(SCENARIO="Normal", URGENT_PROBABILITY=0.30),
    "With Limits": dict(SCENARIO="Normal", **LIMITS),
    "Recommended": dict(SCENARIO="Normal", **RECOMMENDED),
    "Cross Help": dict(SCENARIO="Normal", WORKFORCE_MODE="cross",
                       WORKER_OVERRIDES={w: {"skills": ["post_process_workers"]} for w in _CROSS_HELPERS}),
}


def with_order_quantity(cfg, quantity, keep_part_rate=True):
    """
    주문 1건에 부품 여러 개 [v0.9.0]: ORDER_QUANTITY 를 quantity (분포 튜플, 예: ("uniform", 1, 4)) 로 바꾼 복사본.
    keep_part_rate=True 이면 도착률 λ 를 (예전 평균 부품 수 / 새 평균 부품 수) 배로 줄여 '들어오는 부품 수'(= 프린터 부하)를 그대로 둔다.
    False 면 λ 는 그대로라 주문당 부품이 늘어난 만큼 공장이 더 바빠진다. 평균 부품 수 = max(1, round(분포 값)) 의 평균.
    ⚠️ 주문당 부품 수 분포는 근거 없는 가정 (인터뷰: 한 주문이 보통 몇 개인가).
    """
    from src.model.order_source import mean_order_quantity
    new = cfg.replace(ORDER_QUANTITY=quantity)
    if keep_part_rate:
        lam = cfg.arrival_rate_per_week * mean_order_quantity(cfg.ORDER_QUANTITY) / mean_order_quantity(quantity)
        new = new.replace(ORDER_ARRIVAL_RATE_PER_WEEK=lam)
    return new


def apply_preset(cfg, name):
    """프리셋 적용한 SimConfig 복사본 (random 모드). 없는 이름은 KeyError."""
    if name not in PRESETS:
        raise KeyError(f"프리셋 '{name}' 없음 — {sorted(PRESETS)} 중 하나")
    return cfg.replace(ORDER_SOURCE="random", **PRESETS[name])


def preset_rule(name):
    """프리셋이 정한 프린터 순서 규칙 (없으면 parameters.py 기본값). 화면의 규칙 선택 처음 값."""
    from src.model.config import SimConfig
    return PRESETS.get(name, {}).get("DEFAULT_SCHEDULING_RULE", SimConfig.from_parameters().DEFAULT_SCHEDULING_RULE)
