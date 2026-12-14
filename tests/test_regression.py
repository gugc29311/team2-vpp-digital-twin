# -*- coding: utf-8 -*-
"""
회귀 테스트 (느림, 기본 실행에서 제외): 가정값(parameters.py)으로 돌린 결과가
가정값 로그의 최종 검증값 범위 안에 있는지 확인. 가정값을 바꾸면 여기 기대 범위도 함께 갱신할 것.

실행:  python -m pytest -m slow
기준:  가정값 로그 '최종 하류 인력 재검증' 30회 반복 결과 (단일 run 변동을 감안해 ±2~3%p 여유)
"""
import pytest

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

# KPI: (하한, 상한) — Normal, seed=42 단일 run
# 2026-12-14: 부품을 실제 SLA 크기(PART_CATALOG)로 바꾸고 λ 를 '병목(후가공 작업자) 가동률 80%' 기준으로 재설정.
#   seed 42: 프린터 ρ 0.452 · JA 0.024 · 후가공 0.783 · 검사 0.148 · 배치 4.13개 · 출력 8.76h · 리드타임 27.7 근무h
#   30회 반복 평균: 후가공 0.801 · 프린터 ρ 0.462 · 리드타임 28.4 근무h (docs/VPP_가정값_변경_2026-12-14.md)
#   예전 범위 (소형 부품, 프린터 ρ 80% 기준): printer_rho 0.77~0.83 · JA 0.55~0.61 · 후가공 0.44~0.49 · 검사 0.53~0.59
#   · 배치 28.0~29.0개 · 출력 3.65~3.75h · 리드타임 8.3~9.4 근무h · 재출력 0.03~0.05
EXPECTED_NORMAL = {
    "printer_rho": (0.42, 0.49),
    "util_job_assignment_workers": (0.015, 0.035),
    "util_post_process_workers": (0.76, 0.83),
    "util_quality_inspectors": (0.12, 0.17),
    "mean_batch_size": (3.8, 4.5),
    "mean_build_time_h": (8.3, 9.2),
    "lead_work_h_mean": (24.0, 32.0),
    "rework_share_printed": (0.03, 0.05),
}


@pytest.mark.slow
def test_normal_scenario_matches_validated_values():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="Normal", RANDOM_SEED=42)
    k = kpis(VPPSimulation(cfg, keep_events=False).run())
    bad = {key: (round(k[key], 4), rng) for key, rng in EXPECTED_NORMAL.items() if not rng[0] <= k[key] <= rng[1]}
    assert not bad, f"검증값 범위를 벗어남: {bad}"
