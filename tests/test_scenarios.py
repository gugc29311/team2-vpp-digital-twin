# -*- coding: utf-8 -*-
"""실험 프리셋(src/experiments/scenarios.py) 테스트."""
import subprocess
import sys

import pytest

from src.analysis.kpi import kpis
from src.experiments.scenarios import PRESETS, apply_preset
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.invariants import check


@pytest.mark.parametrize("name", list(PRESETS))
def test_every_preset_is_a_valid_config(name):
    cfg = apply_preset(SimConfig.from_parameters(), name)       # 없는 키·잘못된 값이면 여기서 오류
    assert cfg.ORDER_SOURCE == "random"


def test_unknown_preset_is_rejected():
    with pytest.raises(KeyError, match="Rush"):
        apply_preset(SimConfig.from_parameters(), "Rush")


def test_rush_order_keeps_normal_demand():
    base, rush = SimConfig.from_parameters(), apply_preset(SimConfig.from_parameters(), "Rush Order")
    assert rush.arrival_rate_per_week == base.replace(SCENARIO="Normal").arrival_rate_per_week
    assert rush.URGENT_PROBABILITY > base.URGENT_PROBABILITY


def _short_run(logic_cfg, urgent):
    cfg = apply_preset(logic_cfg, "Rush Order").replace(URGENT_PROBABILITY=urgent, SIMULATION_TIME=600,
                                                        ORDER_ARRIVAL_RATE_PER_WEEK=15, RANDOM_SEED=4)
    return VPPSimulation(cfg).run()


def test_urgent_share_changes_but_arrivals_do_not(logic_cfg):
    """긴급 비율만 바꾸면 도착 시각·면적·높이는 같다 (같은 시드 = 공정한 비교)."""
    low, high = _short_run(logic_cfg, 0.10), _short_run(logic_cfg, PRESETS["Rush Order"]["URGENT_PROBABILITY"])
    geo = lambda r: [(o.arrival_time, o.area_mm2, o.height_mm, o.quantity) for o in r.orders]
    assert geo(low) == geo(high)
    share = lambda r: sum(o.is_urgent for o in r.orders) / len(r.orders)
    assert share(high) > share(low)
    assert share(high) == pytest.approx(0.30, abs=0.1)
    assert check(high) == []
    assert kpis(high)["on_time_urgent"] <= 1.0


@pytest.mark.parametrize("argv", [["--preset", "Rush Order", "--mode", "csv"],
                                  ["--preset", "Rush Order", "--scenario", "Stress"],
                                  ["--preset", "Nope"]])
def test_main_rejects_bad_preset_usage(argv):
    r = subprocess.run([sys.executable, "main.py", *argv], capture_output=True)
    assert r.returncode == 2, r.stderr.decode(errors="replace")


def test_with_limits_preset_turns_on_suggested_limits():
    """'With Limits' = Normal + 추천 상한 4종. 사이드바 처음 값·build_config 가 같은 값을 쓰고, 기본값은 예비 판 1개 외에 '제한 없음'."""
    from dashboard import data
    assert data.scenario_limits("With Limits") == (1, 225, 40, 45)
    assert data.scenario_limits("Normal") == data.default_limits()
    cfg = data.build_config("With Limits", 1, 42, "FCFS", limits=data.scenario_limits("With Limits"))
    assert tuple(cfg.values[k] for k in data.LIMIT_KEYS) == (1, 225, 40, 45)
    assert cfg.arrival_rate_per_week == SimConfig.from_parameters().replace(SCENARIO="Normal").arrival_rate_per_week
    assert data.default_limits() == (1, None, None, None)         # parameters.py 기본값: 예비 판 1개, 나머지 제한 없음 [v0.7.0]


def test_with_limits_preset_runs_clean(logic_cfg):
    cfg = apply_preset(logic_cfg, "With Limits").replace(SIMULATION_TIME=336, ORDER_ARRIVAL_RATE_PER_WEEK=15, RANDOM_SEED=3)
    res = VPPSimulation(cfg).run()
    assert check(res) == []


def test_cross_help_preset_keeps_headcount_and_default():
    base = SimConfig.from_parameters()
    cfg = apply_preset(base, "Cross Help")
    assert cfg.WORKFORCE_MODE == "cross"
    for k in ("JOB_ASSIGNMENT_WORKER_COUNT", "POST_PROCESS_WORKER_COUNT", "QUALITY_INSPECTOR_COUNT"):
        assert cfg.values[k] == base.values[k]                  # 인원은 그대로
    assert base.WORKFORCE_MODE == "dedicated"                   # parameters.py 기본값 유지

def test_cross_help_preset_runs_clean_and_helps():
    # [v0.7.0] 병목이 프린터로 옮겨 기본 인원(후가공 3명)으로는 후가공이 한가해 4주에 지원이 거의 안 생김
    #   -> 지원 '동작'을 보려고 후가공을 1명으로 줄여 붐비게 함 (프리셋 자체 · 인원 유지 검사는 위 테스트)
    cfg = apply_preset(SimConfig.from_parameters(), "Cross Help").replace(
        WARMUP_TIME=0, SIMULATION_TIME=4 * 168, RANDOM_SEED=42, POST_PROCESS_WORKER_COUNT=1)
    res = VPPSimulation(cfg, keep_events=True).run()
    assert check(res) == []
    assert res.help_log                                         # 실제로 지원이 일어남
