# -*- coding: utf-8 -*-
"""
[v0.7.1] 긴급 우선: 빈 프린터가 생겼을 때 기다리던 판 중 무엇을 먼저 확정하는지 + 비교 실험 스크립트.
손계산은 고정 설정(logic_cfg: 24시간 시계, JA 1명 1h) + 준비 0h · 출력 20h · T 1h · 프린터 1대 · 판 확정은 '프린터가 빌 때'.
  A(0h, 일반) 혼자 출력 중 -> B(3h, 일반, 레진 X) · C(4h, 긴급, 레진 Y) 는 서로 다른 판, 둘 다 T 가 지나 기다림
  -> A 가 끝나 프린터가 비면 FCFS 는 B, URGENT_FIRST · EDD 는 C 를 먼저 확정
"""
import pytest

from src.entities.order import Order
from src.experiments import urgent
from src.model.simulation import VPPSimulation
from src.validation.invariants import check


def _order(oid, t, material, priority="NORMAL", due=1000):
    return Order(order_id=oid, product_id="P", arrival_time=t, quantity=1, material=material, due_date=t + due,
                 priority=priority, area_mm2=900, height_mm=40)


def _orders():
    """실행마다 새 주문 객체 (시뮬레이션이 주문 객체에 완료 시각·부품을 기록하므로 재사용하면 안 됨)."""
    return [_order("A", 0, "W"), _order("B", 3, "X"), _order("C", 4, "Y", "URGENT", due=100)]
SLOW = dict(VPP_PRINTER_COUNT=1, BATCH_MAX_WAIT_TIME=("const", 1, "h"), BUILD_PREPARATION_TIME=("const", 0, "h"),
            VPP_BUILD_TIME=("const", 20, "h"), BATCH_CLOSE_WHEN_PRINTER_FREE=True)


def _print_order(logic_cfg, rule):
    res = VPPSimulation(logic_cfg.replace(DEFAULT_SCHEDULING_RULE=rule, **SLOW), orders=_orders()).run()
    assert check(res) == []
    return [b.parts[0].order.order_id for b in sorted(res.batches, key=lambda b: b.print_start)]


@pytest.mark.parametrize("rule, expected", [("FCFS", ["A", "B", "C"]),
                                            ("URGENT_FIRST", ["A", "C", "B"]),
                                            ("EDD", ["A", "C", "B"])])
def test_waiting_plates_follow_printer_rule(logic_cfg, rule, expected):
    assert _print_order(logic_cfg, rule) == expected


def test_urgent_experiment_runs_and_reports_stages():
    rows = urgent.run(reps=2, weeks=3, scenarios=("Normal",), jobs=1,
                      configs={k: urgent.CONFIGS[k] for k in ("FCFS_mixed", "URGENT_FIRST_separate")})
    assert [r["config"] for r in rows] == ["FCFS_mixed", "URGENT_FIRST_separate"]
    for r in rows:
        for m, _, _ in urgent.METRICS:
            assert m in r
        assert 0 <= r["on_time_all"] <= 1
