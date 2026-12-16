# -*- coding: utf-8 -*-
"""
회귀 테스트 (느림, 기본 실행에서 제외): 가정값(parameters.py)으로 돌린 결과가
재보정 때 확인한 값 범위 안에 있는지 확인. 가정값을 바꾸면 여기 기대 범위도 함께 갱신할 것.

실행:  python -m pytest -m slow
기준:  v0.7.4 재보정 · 10회 반복 결과 (단일 run 변동을 감안해 ±2–3%p 여유)
"""
import pytest

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

# KPI: (하한, 상한) — Normal, seed=42 단일 run
# [v0.7.0] 출력시간 scan 식 · 레진 4종 · 판 확정(프린터가 빌 때) · λ 8.24 (프린터 ρ 80% 기준)로 재설정.
#   seed 42: 프린터 ρ 0.797 · JA 0.058 · 후가공 0.247 · 검사 0.047 · 판당 1.87개 · 출력 45.9h · 리드타임 44.3 근무h
#            · 재출력 0.061 · 납기 64.6% · 긴급 27.5%
#   10회 반복 평균 (python -m src.experiments.calibrate): ρ 0.797 · 후가공 0.247 · 판당 1.90 · 출력 46.9h · 리드타임 46.0 근무h
#   λ 가 작아(주 약 8건) 단일 run 변동이 커서 리드타임·판당 개수는 범위를 넓게 둠
#   v0.6.0 범위: printer_rho 0.42~0.49 · JA 0.015~0.035 · 후가공 0.76~0.83 · 검사 0.12~0.17 · 배치 3.8~4.5
#   · 출력 8.3~9.2h · 리드타임 24~32 근무h · 재출력 0.03~0.05
#   [v0.7.3] T 8h -> 0h, λ 8.12. 10회 반복 평균 (calibrate): ρ 0.797 · JA 0.066 · 후가공 0.242 · 검사 0.046 · 판당 1.51
#            · 출력 37.9h · 리드타임 37.1 근무h. v0.7.0 범위: JA 0.045–0.07 · 판당 1.6–2.2 · 출력 42–51h · 리드타임 36–56
#   [v0.7.4] 셋업은 근무 구간 안에서만 · 건조 30분, λ 8.25. 10회 반복 평균 (calibrate): ρ 0.795 · JA 0.064 · 후가공 0.245
#            · 검사 0.047 · 판당 1.60 · 출력 40.2h · 리드타임 41.2 근무h. v0.7.3 범위: 판당 1.3–1.75 · 출력 33–43h · 리드타임 28–48
EXPECTED_NORMAL = {
    "printer_rho": (0.75, 0.85),
    "util_job_assignment_workers": (0.05, 0.085),
    "util_post_process_workers": (0.21, 0.28),
    "util_quality_inspectors": (0.035, 0.06),
    "mean_batch_size": (1.4, 1.9),
    "mean_build_time_h": (35.0, 47.0),
    "lead_work_h_mean": (32.0, 56.0),
    "rework_share_printed": (0.045, 0.08),
}


@pytest.mark.slow
def test_normal_scenario_matches_validated_values():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="Normal", RANDOM_SEED=42)
    k = kpis(VPPSimulation(cfg, keep_events=False).run())
    bad = {key: (round(k[key], 4), rng) for key, rng in EXPECTED_NORMAL.items() if not rng[0] <= k[key] <= rng[1]}
    assert not bad, f"검증값 범위를 벗어남: {bad}"
