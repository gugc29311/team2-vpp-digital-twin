# -*- coding: utf-8 -*-
"""
테스트 공통 설정.

LOGIC_CFG: parameters.py 와 무관한 '로직 검증용 고정 설정' (팀원 1 초안의 임시값 기반, 고정 시간).
  -> 가정값(parameters.py)을 바꿔도 로직 테스트는 깨지지 않고, 손계산으로 결과를 확인할 수 있다.
"""
import pytest

from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

LOGIC_OVERRIDES = dict(
    ORDER_SOURCE="csv", ORDER_CSV_PATH="data/sample_orders.csv", WARMUP_TIME=0, SIMULATION_TIME=10_000,
    USE_WORK_CALENDAR=False, BREAKDOWN_ENABLED=False, INSPECTION_FAILURE_RATE=0.0, PRINT_FAILURE_RATE=0.0,
    REWORK_ENABLED=False, CLEANING_LIQUID_CHANGE_EVERY_LOADS=None, MAINTENANCE_WORKER_COUNT=0,
    BUILD_PLATE_MAX_PARTS=4, BUILD_PLATE_AREA_MM2=None, BATCH_FILL_RATIO=None,
    BATCH_MAX_WAIT_TIME=("const", 24, "h"),
    WASHING_LOAD_CAPACITY=2, UV_CURING_LOAD_CAPACITY=2,
    JOB_ASSIGNMENT_TIME=("const", 1, "h"), BUILD_PREPARATION_TIME=("const", 2, "h"),
    VPP_BUILD_TIME_MODE="fixed", VPP_BUILD_TIME=("const", 5, "h"),
    PART_REMOVAL_TIME=("const", 1, "h"), PART_REMOVAL_TIME_PER_PART=("const", 0, "h"),
    WASHING_TIME=("const", 2, "h"), UV_CURING_TIME=("const", 3, "h"), LOAD_HANDLING_TIME=("const", 0, "h"),
    SUPPORT_REMOVAL_TIME=("const", 2, "h"), SURFACE_TREATMENT_TIME=("const", 2, "h"),
    INSPECTION_TIME=("const", 1, "h"), PACKAGING_TIME=("const", 1, "h"),
    JOB_ASSIGNMENT_WORKER_COUNT=1, POST_PROCESS_WORKER_COUNT=2, QUALITY_INSPECTOR_COUNT=1, PACKER_COUNT=0,
    TRANSPORT_ENABLED=True, DEFAULT_TRANSPORT_TIME=("const", 0.5, "h"),
    TRANSPORT_MODE="worker", MOVE_TIME_MODE="fixed",           # 기존 방식: 사람 운반 0.5h 고정, 빈손 이동 없음
    DEFAULT_SCHEDULING_RULE="FCFS",
    # 2026-12-14 에 생긴 설정: 로직 테스트는 예전처럼 크기 배율 없이 고정 시간·CSV 크기로 손계산
    PART_CATALOG=None, PART_TIME_SIZE_SCALING=None,
    # [v0.7.0] 생긴·바뀐 설정: 손계산은 예전 조건 (판 무한, 셋업에 사람 없음, 통 교체 없음)
    SPARE_BUILD_PLATFORMS=None, BUILD_SETUP_WORKER=None, VAT_CHANGE_TIME=None, BATCH_CLOSE_WHEN_PRINTER_FREE=False,
    DRYING_TIME=None,                                          # [v0.7.4] 세척 뒤 바로 UV (손계산)
)


# 2026-12-14 이전 '소형 부품' 가정값 묶음. 큐 상한·인력 유연화·경계 조건처럼 '부품이 많이 흐르는 바쁜 공장'에서
# 동작을 확인하는 테스트는 기준값(선반 40개 초과, WIP 100 초과 등)이 이 설정에 맞춰져 있어 이 묶음으로 고정해 돌림.
# (실제 SLA 크기 설정 자체는 tests/test_part_catalog.py 에서 검사)
LEGACY_SMALL_PARTS = dict(
    PART_CATALOG=None, PART_TIME_SIZE_SCALING=None, BUILD_PLATE_AREA_MM2=40_000,
    SCENARIO_ARRIVAL_RATES={"Normal": 629.7, "High Demand": 723.4, "Stress": 764.5},
    DUE_DATE_SLACK_NORMAL=("tri", 16, 24, 40, "h"), DUE_DATE_SLACK_URGENT=("tri", 4, 8, 16, "h"),
    PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK=106.4,
    VPP_BUILD_TIME_MODE="height", LAYER_THICKNESS_MM=0.05,   # [v0.7.0] 예전 출력시간 방식 고정
    SPARE_BUILD_PLATFORMS=None, BUILD_SETUP_WORKER=None, VAT_CHANGE_TIME=None, PRINT_FAILURE_RATE=0.0,
    BATCH_CLOSE_WHEN_PRINTER_FREE=False, BATCH_MAX_WAIT_TIME=("const", 8, "h"),   # [v0.7.3] 예전 T 고정
    UV_CURING_TIME=("tri", 10, 15, 25, "min"), DRYING_TIME=None,
    MAINTENANCE_WORKER_COUNT=0,                                # [v0.7.4] 수리 · PM 에 사람 없음 (예전)
)


@pytest.fixture
def logic_cfg():
    return SimConfig.from_parameters().replace(**LOGIC_OVERRIDES)


@pytest.fixture
def run_logic(logic_cfg):
    def _run(**overrides):
        return VPPSimulation(logic_cfg.replace(**overrides)).run()
    return _run
