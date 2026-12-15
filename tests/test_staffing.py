# -*- coding: utf-8 -*-
import pytest

from src.experiments.staffing import CONFIGS, build_cfg
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.invariants import check


@pytest.mark.parametrize("name", list(CONFIGS))
def test_staffing_config_runs_without_invariant_violations(name):
    cfg = build_cfg("Normal", CONFIGS[name]).replace(WARMUP_TIME=0, SIMULATION_TIME=4 * 168, RANDOM_SEED=42)
    res = VPPSimulation(cfg, keep_events=True).run()
    assert check(res) == []


def test_base_config_equals_parameters():
    base = SimConfig.from_parameters()
    cfg = build_cfg("Normal", CONFIGS["A_base_3-3-1"])
    for key in ("JOB_ASSIGNMENT_WORKER_COUNT", "POST_PROCESS_WORKER_COUNT",
                "QUALITY_INSPECTOR_COUNT", "WORKFORCE_MODE", "WORKER_OVERRIDES"):
        assert cfg.values[key] == base.values[key]
