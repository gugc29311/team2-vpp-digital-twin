# -*- coding: utf-8 -*-
"""[v0.9.0] AMR 충전 · 복도 혼잡 · 주문 1건 = 부품 여러 개. 새 설정은 모두 기본 꺼짐(예전 동작) 이어야 한다."""
import math

import pytest

from src.analysis.kpi import kpis
from src.experiments.scenarios import with_order_quantity
from src.model.config import SimConfig
from src.model.order_source import mean_order_quantity
from src.model.simulation import VPPSimulation
from src.validation.crosscheck import cross_checks
from src.validation.invariants import check

WEEK = 168


def _cfg(**kw):
    """AMR 모드 기본 설정 위에 random 실행 (워밍업 5주 + 측정 30주. 더 짧으면 Little 법칙 검사가 흔들림)."""
    return SimConfig.from_parameters().replace(ORDER_SOURCE="random", SIMULATION_TIME=35 * WEEK, **kw)


def _ok(res):
    assert check(res) == []
    assert [r["항목"] for r in cross_checks(res) if r["판정"] not in ("OK", "참고")] == []


# ------------------------------------------------------------------ 기본값 = 꺼짐
def test_new_features_are_off_by_default():
    c = SimConfig.from_parameters()
    assert c.AMR_BATTERY_ACTIVE_H is None and c.CORRIDOR_LANE_CAPACITY is None
    res = VPPSimulation(_cfg(), keep_events=True).run()
    assert not any(e.event.startswith("AMR_CHARGE") for e in res.log.events)
    assert res.amr_charges == [] and res.corridor_jams == []
    k = kpis(res)
    assert "amr_charges_per_week" not in k and "corridor_jams_per_week" not in k


def test_config_validation():
    base = SimConfig.from_parameters()
    for bad in (dict(AMR_BATTERY_ACTIVE_H=0), dict(AMR_BATTERY_ACTIVE_H=1, AMR_CHARGE_BELOW=1.0),
                dict(AMR_BATTERY_ACTIVE_H=1, AMR_FULL_CHARGE_H=0), dict(AMR_BATTERY_ACTIVE_H=1, AMR_CHARGER="Nowhere"),
                dict(CORRIDOR_LANE_CAPACITY=0), dict(CORRIDOR_LANE_CAPACITY=1.5), dict(CORRIDOR_LANE_CAPACITY=1, CORRIDOR_SEGMENT_M=0),
                dict(CORRIDOR_LANE_CAPACITY=1, MOVE_TIME_MODE="fixed", TRANSPORT_MODE="worker")):
        with pytest.raises(ValueError):
            base.replace(**bad)


# ------------------------------------------------------------------ AMR 충전
def test_amr_charging_rules():
    cfg = _cfg(AMR_BATTERY_ACTIVE_H=1.0, AMR_CHARGE_BELOW=0.3, AMR_FULL_CHARGE_H=2.0, AMR_COUNT=1)
    res = VPPSimulation(cfg, keep_events=True).run()
    _ok(res)
    assert len(res.amr_charges) > 0
    for amr, s, e, level in res.amr_charges:
        assert level <= 0.3 + 1e-9                                           # 기준 이하일 때만 충전
        assert math.isclose(e - s, (1 - level) * 2.0, abs_tol=1e-9)           # 충전 시간 = 빈 만큼 비례
    # 충전 중에는 운반하지 않음 (AMR 1대): 충전 구간 안에 운반 시작이 없다
    starts = [t0 for _, _, t0, *_ in res.amr_trips]
    for _, s, e, _ in res.amr_charges:
        assert not any(s + 1e-9 < t < e - 1e-9 for t in starts)
    # 충전 시작 이벤트는 충전 전 배터리를 기록하고 충전 기록과 1:1
    starts = [x for x in res.log.events if x.event == "AMR_CHARGE_START"]
    assert len(starts) == len(res.amr_charges) and all(x.detail.startswith("battery=") for x in starts)
    k = kpis(res)
    assert k["amr_charges_per_week"] > 0 and k["amr_charge_h_per_week"] > 0


def test_charging_makes_amr_scarcer_and_waits_longer():
    base = kpis(VPPSimulation(_cfg(AMR_COUNT=1), keep_events=False).run())
    slow = kpis(VPPSimulation(_cfg(AMR_COUNT=1, AMR_BATTERY_ACTIVE_H=1.0, AMR_CHARGE_BELOW=0.3, AMR_FULL_CHARGE_H=8.0),
                              keep_events=False).run())
    assert slow["amr_wait_h_mean"] > base["amr_wait_h_mean"]


# ------------------------------------------------------------------ 복도 혼잡
def _movers(cap, movers, seg=10.0):
    """movers = [(출발, 도착)] 을 같은 시각에 출발시켜 각자 도착 시각 [h] 를 돌려줌 (AMR 속도 1 m/s)."""
    cfg = _cfg(CORRIDOR_LANE_CAPACITY=cap, CORRIDOR_SEGMENT_M=seg)
    sim = VPPSimulation(cfg, keep_events=False)
    done = {}

    def go(i, a, b):
        jam, _ = yield from sim._travel(a, b, 1.0, sim._clock_delay)
        done[i] = (sim.env.now, jam)

    for i, (a, b) in enumerate(movers):
        sim.env.process(go(i, a, b))
    sim.env.run(until=1.0)
    return done


def test_corridor_same_direction_queues_behind():
    A, B = "Print Room:door", "Wash Room:door"                             # 문 위치 7.4 m -> 26.4 m (19 m)
    two = _movers(2, [(A, B), (A, B)])
    one = _movers(1, [(A, B), (A, B)])
    t = 19.0 / 3600
    assert math.isclose(two[0][0], t) and math.isclose(two[1][0], t) and two[1][1] == 0   # 용량 2: 서로 안 막음
    assert math.isclose(one[0][0], t) and one[0][1] == 0
    # 용량 1: 두 번째는 앞 이동체가 칸 하나(10 m = 10 s)를 지나는 시간만큼 한 칸 뒤에서 따라감.
    # (칸 [0,10) 에는 2.6 m 만 걸치지만, 다음 칸 [10,20) 은 앞 이동체가 10 s 동안 쓰므로 그만큼 기다림)
    assert math.isclose(one[1][0] - one[0][0], 10.0 / 3600, rel_tol=1e-6)
    assert math.isclose(one[1][1], 10.0 / 3600, rel_tol=1e-6)                 # 기다린 총 시간 = 뒤처진 시간


def test_corridor_opposite_directions_do_not_block():
    A, B = "Print Room:door", "Wash Room:door"
    r = _movers(1, [(A, B), (B, A)])
    assert math.isclose(r[0][0], 19.0 / 3600) and math.isclose(r[1][0], 19.0 / 3600)
    assert r[0][1] == 0 and r[1][1] == 0


def test_corridor_total_time_equals_distance_when_alone():
    cfg = _cfg(CORRIDOR_LANE_CAPACITY=1, CORRIDOR_SEGMENT_M=2.5)
    sim = VPPSimulation(cfg, keep_events=False)
    for a, b in (("Print Room", "Wash Room"), ("Packing Room:door", "UV Room"), ("Wash Room:door", "Packing Room:door")):
        pre, legs, post = sim._corridor_legs(a, b)
        assert math.isclose(pre + sum(x[2] for x in legs) + post, sim._dist(a, b), abs_tol=1e-9)


def test_corridor_run_passes_checks_and_records_jams():
    cfg = _cfg(CORRIDOR_LANE_CAPACITY=1, CORRIDOR_SEGMENT_M=5.0, AMR_COUNT=6, AMR_SPEED_M_S=0.3,
               AMR_BATTERY_ACTIVE_H=2.0, AMR_CHARGE_BELOW=0.3)
    res = VPPSimulation(cfg, keep_events=True).run()
    _ok(res)
    k = kpis(res)
    assert k["corridor_jams_per_week"] > 0 and k["corridor_jam_h_per_week"] > 0


# ------------------------------------------------------------------ 주문 1건 = 부품 여러 개
def test_mean_order_quantity():
    assert mean_order_quantity(("const", 1)) == 1.0
    assert abs(mean_order_quantity(("uniform", 1, 4)) - 2.5) < 0.03


def test_with_order_quantity_keeps_part_rate():
    base = SimConfig.from_parameters()
    multi = with_order_quantity(base, ("uniform", 1, 4))
    assert multi.ORDER_QUANTITY == ("uniform", 1, 4)
    assert math.isclose(multi.arrival_rate_per_week * mean_order_quantity(("uniform", 1, 4)), base.arrival_rate_per_week, rel_tol=1e-9)
    same = with_order_quantity(base, ("uniform", 1, 4), keep_part_rate=False)
    assert same.arrival_rate_per_week == base.arrival_rate_per_week


def test_multi_part_orders_flow_through():
    cfg = with_order_quantity(_cfg(), ("uniform", 1, 4))
    res = VPPSimulation(cfg, keep_events=True).run()
    _ok(res)
    assert any(o.quantity > 1 for o in res.orders)
    done = [o for o in res.orders if o.is_done]
    assert done and all(o.parts_good + o.parts_scrapped == o.quantity for o in done)
    assert all(o.parts_good + o.parts_scrapped <= o.quantity for o in res.orders)


# ------------------------------------------------------------------ MES 콘솔 (Run 화면 설정 · KPI 표)
def test_mes_run_screen_exposes_new_settings():
    from dashboard import mes_data as M
    keys = {p["key"]: p for _, _, items in M.RUN_SECTIONS for p in items}
    for k in ("ORDER_QUANTITY", "AMR_BATTERY_ACTIVE_H", "AMR_CHARGE_BELOW", "AMR_FULL_CHARGE_H", "CORRIDOR_LANE_CAPACITY"):
        assert k in keys and k in M.RUN_KEYS
    assert M.changed_overrides(M.defaults()) == ()                       # 기본값 그대로면 덮어쓰기 없음 (꺼짐)
    vals = {**M.defaults(), "ORDER_QUANTITY": ("const", 2.0), "AMR_BATTERY_ACTIVE_H": 2.0, "CORRIDOR_LANE_CAPACITY": 1}
    cfg = M.build_config_ext("Normal", 1, 42, "FCFS", M.changed_overrides(vals))
    assert cfg.ORDER_QUANTITY == ("const", 2.0) and cfg.AMR_BATTERY_ACTIVE_H == 2.0 and cfg.CORRIDOR_LANE_CAPACITY == 1
    for p in keys.values():                                              # 화면 항목이 요구하는 최소값이 설정 검사와 맞음
        if p["key"] in ("AMR_CHARGE_BELOW", "AMR_FULL_CHARGE_H"):
            assert SimConfig.from_parameters().replace(AMR_BATTERY_ACTIVE_H=1.0, **{p["key"]: p.get("min", 0.0) or 0.1}) is not None


def test_mes_export_carries_new_kpis_only_when_on():
    from dashboard import mes_data as M
    off = {r["Key"] for r in M.kpi_frame(kpis(VPPSimulation(_cfg(), keep_events=False).run())).to_dict("records")}
    on = {r["Key"] for r in M.kpi_frame(kpis(VPPSimulation(
        _cfg(AMR_BATTERY_ACTIVE_H=1.0, AMR_CHARGE_BELOW=0.3, CORRIDOR_LANE_CAPACITY=1), keep_events=False).run())).to_dict("records")}
    new = {"amr_charges_per_week", "amr_charge_h_per_week", "corridor_jams_per_week", "corridor_jam_h_per_week", "corridor_jam_h_mean"}
    assert not (new & off) and new <= on


# ------------------------------------------------------------------ 민감도 실험 스크립트
def test_transport_experiment_runs_and_base_matches_defaults():
    from src.experiments import transport as T
    assert T.build_cfg("Normal", T.CONFIGS["base"]).values == SimConfig.from_parameters().replace(
        ORDER_SOURCE="random", SCENARIO="Normal").values                                   # base = 기본값
    q = T.build_cfg("Normal", T.CONFIGS["qty_1_4"])
    assert q.ORDER_QUANTITY == ("uniform", 1, 4) and q.ORDER_ARRIVAL_RATE_PER_WEEK < SimConfig.from_parameters().arrival_rate_per_week
    busy = T.build_cfg("Normal", T.CONFIGS["qty_1_4_busy"])
    assert busy.arrival_rate_per_week == SimConfig.from_parameters().arrival_rate_per_week
    rows = T.run(reps=2, weeks=6, scenarios=("Normal",), jobs=1, configs={k: T.CONFIGS[k] for k in ("base", "charge_hard", "jam1")})
    by = {r["config"]: r for r in rows}
    assert by["base"]["amr_charge_h_per_week"] != by["base"]["amr_charge_h_per_week"]     # 꺼진 기능 KPI = NaN (표에 –)
    assert by["charge_hard"]["amr_charge_h_per_week"] > 0 and 0 <= by["base"]["on_time_all"] <= 1


# ---------------------------------------------------------------- [v0.9.1] 부품 수에 따른 납기 여유
def test_due_slack_per_extra_part_default_off_and_validated():
    base = SimConfig.from_parameters()
    assert base.DUE_DATE_SLACK_PER_EXTRA_PART_H is None
    assert base.replace(DUE_DATE_SLACK_PER_EXTRA_PART_H=8.0).DUE_DATE_SLACK_PER_EXTRA_PART_H == 8.0
    for bad in (-1.0, "8", True):
        with pytest.raises(ValueError):
            base.replace(DUE_DATE_SLACK_PER_EXTRA_PART_H=bad)


def test_due_slack_per_extra_part_shifts_due_dates_only():
    """같은 시드: 주문 도착 · 부품 수 · 우선순위는 그대로, 납기만 (부품 수 - 1) x 값 근무시간 만큼 뒤로."""
    from src.model.simulation import VPPSimulation
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", ORDER_QUANTITY=("uniform", 1, 4),
                                               SIMULATION_TIME=SimConfig.from_parameters().WARMUP_TIME + 3 * 168)
    a = VPPSimulation(base).run()
    b = VPPSimulation(base.replace(DUE_DATE_SLACK_PER_EXTRA_PART_H=8.0)).run()
    oa = {o.order_id: o for o in a.orders}
    n_multi = 0
    for o in b.orders:
        x = oa[o.order_id]
        assert (o.arrival_time, o.quantity, o.priority) == (x.arrival_time, x.quantity, x.priority)
        if o.quantity == 1:
            assert o.due_date == pytest.approx(x.due_date)
        else:
            n_multi += 1
            assert o.due_date > x.due_date
    assert n_multi > 0


def test_mes_run_screen_charging_demo_button():
    """[v0.9.1] Run 화면의 '⚡ Charging demo' 버튼 = 배터리 0.1 h 로 실행 -> Status 로 이동."""
    from streamlit.testing.v1 import AppTest
    import os
    app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard", "mes_app.py")
    at = AppTest.from_file(app, default_timeout=240)
    at.session_state["mes_nav"] = "Run"
    at.run()
    [b for b in at.button if "Charging demo" in b.label][0].click().run()
    assert not at.exception
    assert dict(at.session_state["mes_params"][4])["AMR_BATTERY_ACTIVE_H"] == 0.1
