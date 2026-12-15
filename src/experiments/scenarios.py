# -*- coding: utf-8 -*-
"""
실험 프리셋: parameters.py 를 고치지 않고 '설정 변경 묶음'으로 정의하는 시나리오.

  SCENARIO(Normal / High Demand / Stress) 는 도착률 λ 만 바꾸고,
  프리셋은 그 위에 다른 값(긴급 비율 등)을 함께 바꾼다.

  Rush Order : λ 는 Normal 그대로, 긴급 주문 비율 10% -> 30% ⚠️ 30% 는 가정값 (인터뷰 확인 필요)
               긴급 여부 추출은 비율과 무관하게 난수를 1개씩 쓰므로 도착 패턴·면적·높이는 Normal 과 같다
               -> 같은 시드면 '긴급 비율만 다른' 공정한 비교.

  With Limits: Normal 그대로 + 큐·버퍼 상한을 민감도 분석 추천값으로 켬 (src/experiments/queue_limits.py, 교수 피드백 1).
               예비 플랫폼 1 · WIP 225 · 세척기 선반 40부품 · UV기 선반 45부품 ⚠️ 모두 가정값 (인터뷰 확인 필요)
               기본값(parameters.py)은 그대로 '제한 없음' -> 검증된 기준 결과는 바뀌지 않음.
               ⚠️ 추천값은 2026-12-14 이전 소형 부품 물량(주 630건, WIP 약 130건) 기준. 지금 물량(주 27건, WIP 약 19건)에서는
               상한에 거의 닿지 않음 -> 다음 버전(v0.7.0)에서 queue_limits.py 조사 범위를 바꿔 다시 정할 예정.
  Cross Help : Normal 그대로 + 배치 방식 cross. 작업배정 3명(JA1~3)·검사원(QI1)이 자기 일이 없을 때 후공정을 도움.
               역할별 인원(3·3·1)은 그대로 (팀 결정 '후공정 3명 유지'). 근거: src/experiments/staffing.py (D 구성)
               ⚠️ '작업배정·검사원도 서포트 제거·표면처리를 같은 속도로 할 수 있다' 는 가정값
               기본값(parameters.py)은 그대로 dedicated -> λ 기준(후공정 80/92/97%)·회귀 테스트 유지.

사용
  python main.py --preset "With Limits"                # 상한을 켠 Normal
  python main.py --preset "Cross Help"                 # 작업배정·검사원이 후공정 지원 (cross)
  python main.py --preset "Rush Order"                 # 1회
  python main.py --preset "Rush Order" --reps 30       # 30회 반복

  from src.experiments.scenarios import apply_preset
  cfg = apply_preset(SimConfig.from_parameters(), "Rush Order")
"""

_CROSS_HELPERS = ("JA1", "JA2", "JA3", "QI1")

PRESETS = {
    "Rush Order": dict(SCENARIO="Normal", URGENT_PROBABILITY=0.30),
    # With Limits: 예전 물량 기준 추천값 (위 docstring ⚠️ 참고)
    "With Limits": dict(SCENARIO="Normal", SPARE_BUILD_PLATFORMS=1, WIP_LIMIT=225, WASH_BUFFER_PARTS=40,
                        UV_BUFFER_PARTS=45),
    "Cross Help": dict(SCENARIO="Normal", WORKFORCE_MODE="cross",
                       WORKER_OVERRIDES={w: {"skills": ["post_process_workers"]} for w in _CROSS_HELPERS}),
}


def apply_preset(cfg, name):
    """프리셋 적용한 SimConfig 복사본 (random 모드). 없는 이름은 KeyError."""
    if name not in PRESETS:
        raise KeyError(f"프리셋 '{name}' 없음 — {sorted(PRESETS)} 중 하나")
    return cfg.replace(ORDER_SOURCE="random", **PRESETS[name])
