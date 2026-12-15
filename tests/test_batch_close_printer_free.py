# -*- coding: utf-8 -*-
"""
[v0.7.0] 판 확정 규칙: T 가 지나도 빈 프린터가 없으면 판을 열어 두고 계속 채움 (BATCH_CLOSE_WHEN_PRINTER_FREE).
손계산은 고정 설정(logic_cfg: 24시간 시계, JA 1명 1h) + 준비 0h · 출력 20h · T 1h · 프린터 1대.
  A(0h 도착) -> 배치 1 혼자 확정, 출력 중 (약 20h)
  B(3h) -> 배치 2 열림, T 지남 -> 프린터가 A 출력 중이라 열어 둠 -> C(5h) 가 같은 판에 들어감
  -> A 출력이 끝나 프린터가 비는 순간 배치 2 (B, C) 확정.   규칙 OFF 면 B · C 가 각각 혼자 출력 (판 3장)
"""
import pytest

from src.entities.order import Order
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.invariants import check


def _order(oid, t):
    return Order(order_id=oid, product_id="P", arrival_time=t, quantity=1, material="Resin_A", due_date=t + 1000,
                 priority="NORMAL", area_mm2=900, height_mm=40)


ORDERS = [("A", 0), ("B", 3), ("C", 5)]
SLOW = dict(VPP_PRINTER_COUNT=1, BATCH_MAX_WAIT_TIME=("const", 1, "h"), BUILD_PREPARATION_TIME=("const", 0, "h"),
            VPP_BUILD_TIME=("const", 20, "h"))


def _run(cfg):
    res = VPPSimulation(cfg, orders=[_order(o, t) for o, t in ORDERS]).run()
    return res, sorted(res.batches, key=lambda b: b.created_time)


def test_expired_batch_waits_for_free_printer(logic_cfg):
    res, bs = _run(logic_cfg.replace(BATCH_CLOSE_WHEN_PRINTER_FREE=True, **SLOW))
    assert [b.n_parts for b in bs] == [1, 2]
    assert [p.order.order_id for p in bs[1].parts] == ["B", "C"]
    assert bs[1].trigger == "TIME"
    assert bs[1].closed_time == pytest.approx(bs[0].print_end)        # 프린터가 비는 순간 확정
    assert check(res) == []


def test_rule_off_closes_at_max_wait(logic_cfg):
    res, bs = _run(logic_cfg.replace(BATCH_CLOSE_WHEN_PRINTER_FREE=False, **SLOW))
    assert [b.n_parts for b in bs] == [1, 1, 1]
    assert all(b.closed_time - b.created_time == pytest.approx(1.0) for b in bs)
    assert check(res) == []


def test_free_printer_closes_at_max_wait(logic_cfg):
    """빈 프린터가 있으면 예전처럼 T 에 바로 확정."""
    res, bs = _run(logic_cfg.replace(BATCH_CLOSE_WHEN_PRINTER_FREE=True, **{**SLOW, "VPP_PRINTER_COUNT": 3}))
    assert [b.n_parts for b in bs] == [1, 1, 1]
    assert all(b.closed_time - b.created_time == pytest.approx(1.0) for b in bs)
    assert check(res) == []


def test_default_is_on_and_validated():
    cfg = SimConfig.from_parameters()
    assert cfg.BATCH_CLOSE_WHEN_PRINTER_FREE is True
    with pytest.raises(ValueError):
        cfg.replace(BATCH_CLOSE_WHEN_PRINTER_FREE="yes")
