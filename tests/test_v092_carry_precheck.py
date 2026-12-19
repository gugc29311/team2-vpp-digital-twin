# -*- coding: utf-8 -*-
"""v0.9.2: 작업자 운반의 복도 혼잡 · AMR 충전 사전 점검 (모두 기본 꺼짐)."""
import pytest

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.crosscheck import cross_checks
from src.validation.invariants import check

WEEK = 168


def _cfg(**kw):
    return SimConfig.from_parameters().replace(ORDER_SOURCE="random", SIMULATION_TIME=35 * WEEK, **kw)


def _ok(res):
    assert check(res) == []
    assert [r["항목"] for r in cross_checks(res) if r["판정"] not in ("OK", "참고")] == []


def test_defaults_off_and_validated():
    c = SimConfig.from_parameters()
    assert c.CORRIDOR_WORKER_CARRY is False and c.AMR_PRECHECK_BATTERY is False
    with pytest.raises(ValueError):
        c.replace(CORRIDOR_WORKER_CARRY=True)                       # 복도 혼잡이 꺼져 있으면 의미 없음
    with pytest.raises(ValueError):
        c.replace(AMR_PRECHECK_BATTERY=True)                        # 배터리가 꺼져 있으면 의미 없음
    with pytest.raises(ValueError):
        c.replace(CORRIDOR_LANE_CAPACITY=1, CORRIDOR_WORKER_CARRY="yes")


def test_worker_carry_uses_corridor_and_passes_checks():
    base = dict(TRANSPORT_MODE="worker", CORRIDOR_LANE_CAPACITY=1, CORRIDOR_SEGMENT_M=5.0,
                WALK_SPEED_M_S=0.3, CARRY_SPEED_M_S=0.3)
    off = VPPSimulation(_cfg(**base), keep_events=True).run()
    on_res = VPPSimulation(_cfg(CORRIDOR_WORKER_CARRY=True, **base), keep_events=True).run()
    _ok(off)
    _ok(on_res)
    n_off = sum(1 for x in off.corridor_jams)
    carry_jams = [x for x in on_res.corridor_jams if x[0] == "WORKER"]
    assert len(on_res.corridor_jams) >= n_off
    assert kpis(on_res)["corridor_jams_per_week"] >= kpis(off)["corridor_jams_per_week"]
    assert carry_jams


def test_precheck_charges_before_trip_and_passes_checks():
    kw = dict(AMR_BATTERY_ACTIVE_H=0.1, AMR_CHARGE_BELOW=0.0, AMR_FULL_CHARGE_H=0.5)
    after = VPPSimulation(_cfg(**kw), keep_events=True).run()
    pre = VPPSimulation(_cfg(AMR_PRECHECK_BATTERY=True, **kw), keep_events=True).run()
    _ok(after)
    _ok(pre)
    assert len(pre.amr_charges) > 0
    # 사전 점검은 배터리가 0 이 된 채로 일하지 않음: 충전 시작 시 남은 비율이 '운반 뒤 판단'보다 높다
    avg = lambda r: sum(x[3] for x in r.amr_charges) / len(r.amr_charges)
    assert avg(pre) >= avg(after)


def test_charger_room_reaches_3d_payload_and_run_screen():
    import os
    from streamlit.testing.v1 import AppTest
    from dashboard import data, mes_data
    from dashboard.mes_data import RUN_KEYS
    from src.analysis.kpi import measure_start
    from dashboard.replay3d import build_payload
    assert {"AMR_CHARGER", "AMR_PRECHECK_BATTERY", "CORRIDOR_WORKER_CARRY"} <= set(RUN_KEYS)
    res = mes_data.run_ext("Normal", 2, 42, "FCFS", (("AMR_CHARGER", "Wash Room"), ("AMR_BATTERY_ACTIVE_H", 0.1)))
    m = measure_start(res)
    states = data.replay_states(res, [m + 1.0, m + 2.0])
    assert states[0]["charger"] == "Wash Room"
    assert build_payload(states)["charger"] == "Wash Room"
    app = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dashboard", "mes_app.py")
    at = AppTest.from_file(os.path.abspath(app), default_timeout=120).run()
    assert not at.exception
