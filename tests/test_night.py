# -*- coding: utf-8 -*-
"""[v0.7.2] 야간·주말 프린터 시간 측정 (src/experiments/night.py): 상태별 시간 합 = 일주일 168h, 근무시간 몫 = 40h."""
import pytest

from src.experiments import night


def test_printer_hours_cover_the_week():
    rows = night.run(reps=1, weeks=3, scenarios=("Normal",), jobs=1, configs={"base": {}})
    r = rows[0]
    work = sum(r[f"p_{s}_work"] for s in night.MACHINE_STATES)
    off = sum(r[f"p_{s}_off"] for s in night.MACHINE_STATES)
    assert work + off == pytest.approx(168.0, abs=0.5)
    assert work == pytest.approx(40.0, abs=0.5)
    assert r["p_Running_off"] > r["p_Running_work"]          # 출력 대부분이 밤 · 주말 (무인운전)


def test_configs_are_valid():
    for over in night.CONFIGS.values():
        night.build_cfg("Normal", over, weeks=1)
