# -*- coding: utf-8 -*-
"""
[v0.7.0] 레진 4종(카탈로그) · 레진 통 교체 · 같은 레진 프린터 우선 · 셋업 담당 작업자 · 기본값 검사.
손계산은 고정 설정(logic_cfg: 24시간 시계, 고정 처리시간, 출력 5h, JA 1명 1h, 준비 2h) 기준.
"""
import pytest

from src.analysis.kpi import kpis
from src.entities.order import Order
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.invariants import check


def _order(oid, t, material):
    return Order(order_id=oid, product_id="P", arrival_time=t, quantity=1, material=material, due_date=t + 1000,
                 priority="NORMAL", area_mm2=900, height_mm=40)


ONE_PER_PLATE = dict(BUILD_PLATE_MAX_PARTS=1)


# ---------------------------------------------------------------- 레진
def test_orders_take_resin_from_catalog():
    base = SimConfig.from_parameters()
    cfg = base.replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=4 * 168, RANDOM_SEED=5)
    res = VPPSimulation(cfg, keep_events=False).run()
    assert res.orders
    for o in res.orders:
        assert o.material == cfg.PART_CATALOG[o.product_id]["resin"]
    assert len({o.material for o in res.orders}) > 1
    for b in res.batches:
        assert len({p.material for p in b.parts}) == 1          # 같은 레진끼리만 한 판


def test_material_from_catalog_off_restores_single_resin():
    base = SimConfig.from_parameters()
    cfg = base.replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=2 * 168, RANDOM_SEED=5,
                       MATERIAL_FROM_CATALOG=False)
    res = VPPSimulation(cfg, keep_events=False).run()
    assert {o.material for o in res.orders} == set(cfg.ORDER_MATERIALS)


def test_resin_does_not_change_order_random_stream():
    """레진을 카탈로그에서 가져와도 주문 도착·크기 난수 순서는 같음 (공통 난수)."""
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=168,
                                               RANDOM_SEED=9)
    a = VPPSimulation(base, keep_events=False).run().orders
    b = VPPSimulation(base.replace(MATERIAL_FROM_CATALOG=False), keep_events=False).run().orders
    assert [(o.arrival_time, o.area_mm2, o.height_mm, o.due_date) for o in a[:20]] == \
           [(o.arrival_time, o.area_mm2, o.height_mm, o.due_date) for o in b[:20]]


# ---------------------------------------------------------------- 통 교체
def test_vat_change_adds_time_only_when_resin_differs(logic_cfg):
    cfg = logic_cfg.replace(VPP_PRINTER_COUNT=1, VAT_CHANGE_TIME=("const", 1, "h"), **ONE_PER_PLATE)
    orders = [_order("O1", 0, "A"), _order("O2", 0.1, "B"), _order("O3", 0.2, "B"), _order("O4", 0.3, "A")]
    res = VPPSimulation(cfg, orders=orders).run()
    bs = sorted(res.batches, key=lambda b: b.print_start)
    assert [b.material for b in bs] == ["A", "B", "B", "A"]
    assert [b.vat_change for b in bs] == [False, True, False, True]        # 첫 장착은 교체 없음
    assert [b.build_time for b in bs] == pytest.approx([5, 6, 5, 6])
    assert check(res) == []


def test_no_vat_time_when_setting_is_none(logic_cfg):
    cfg = logic_cfg.replace(VPP_PRINTER_COUNT=1, VAT_CHANGE_TIME=None, **ONE_PER_PLATE)
    res = VPPSimulation(cfg, orders=[_order("O1", 0, "A"), _order("O2", 0.1, "B")]).run()
    assert all(not b.vat_change and b.build_time == pytest.approx(5) for b in res.batches)


def test_free_printer_with_same_resin_is_preferred(logic_cfg):
    """B -> P1, A -> P2 로 출력한 뒤 둘 다 비었을 때 A 가 오면 교체 없이 P2 (풀 맨 앞은 P1)."""
    cfg = logic_cfg.replace(VPP_PRINTER_COUNT=2, VAT_CHANGE_TIME=("const", 1, "h"), **ONE_PER_PLATE)
    orders = [_order("O1", 0, "B"), _order("O2", 0.5, "A"), _order("O3", 100, "A")]
    res = VPPSimulation(cfg, orders=orders).run()
    by_order = {b.parts[0].order.order_id: b for b in res.batches}
    assert by_order["O1"].printer == "P1" and by_order["O2"].printer == "P2"
    assert by_order["O3"].printer == "P2" and not by_order["O3"].vat_change


# ---------------------------------------------------------------- 셋업 담당
HEIGHT = dict(VPP_BUILD_TIME_MODE="height", BUILD_SETUP_TIME=("const", 0.5, "h"), LAYER_THICKNESS_MM=0.05,
              TIME_PER_LAYER=("const", 8, "s"))


@pytest.mark.parametrize("role,prefix,extra", [("job_assignment_workers", "JA", {}),
                                               ("printer_operators", "PO", {"PRINTER_OPERATOR_COUNT": 1})])
def test_setup_worker_starts_the_build(logic_cfg, role, prefix, extra):
    cfg = logic_cfg.replace(BUILD_SETUP_WORKER=role, **HEIGHT, **extra)
    res = VPPSimulation(cfg).run()
    ev = res.log.events
    starts = {e.entity_id: e for e in ev if e.event == "BUILD_SETUP_START"}
    ends = {e.entity_id: e for e in ev if e.event == "BUILD_SETUP_END"}
    builds = {e.entity_id: e for e in ev if e.event == "VPP_BUILD_START"}
    assert builds and set(starts) == set(builds)
    for bid, e in builds.items():
        assert starts[bid].resource.startswith(prefix)
        assert starts[bid].sim_time == pytest.approx(e.sim_time)             # 사람이 셋업을 시작하는 순간 출력 시작
        assert ends[bid].sim_time == pytest.approx(e.sim_time + 0.5)          # 24시간 시계: 셋업 0.5h 점유
    assert check(res) == []


def test_without_setup_worker_nobody_is_used(logic_cfg):
    res = VPPSimulation(logic_cfg.replace(**HEIGHT)).run()
    assert not [e for e in res.log.events if e.event.startswith("BUILD_SETUP")]


@pytest.mark.parametrize("bad", [dict(BUILD_SETUP_WORKER="chef"),
                                 dict(BUILD_SETUP_WORKER="printer_operators", PRINTER_OPERATOR_COUNT=0)])
def test_bad_setup_worker_rejected(logic_cfg, bad):
    with pytest.raises(ValueError):
        logic_cfg.replace(**bad)


# ---------------------------------------------------------------- 기본값
def test_v070_defaults():
    cfg = SimConfig.from_parameters()
    assert cfg.MATERIAL_FROM_CATALOG and cfg.SPARE_BUILD_PLATFORMS == 1
    assert cfg.BUILD_SETUP_WORKER == "job_assignment_workers" and cfg.PRINT_FAILURE_RATE > 0
    assert cfg.VAT_CHANGE_TIME is not None and cfg.VPP_BUILD_TIME_MODE == "scan"
    assert {s["resin"] for s in cfg.PART_CATALOG.values()} == {"Clear", "ABS-like", "White", "Tough"}


def test_default_run_is_clean_and_reports_vat_changes():
    base = SimConfig.from_parameters()
    cfg = base.replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=6 * 168, RANDOM_SEED=42)
    res = VPPSimulation(cfg).run()
    assert check(res) == []
    k = kpis(res)
    assert k["vat_changes_per_week"] >= 0
    assert any(e.event == "BUILD_SETUP_START" for e in res.log.events)
