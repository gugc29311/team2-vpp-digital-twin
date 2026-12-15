# -*- coding: utf-8 -*-
"""
큐·버퍼 상한 검사.
  - 상한을 안 걸면 대상 수가 상한을 넘고 (= 테스트가 실제로 무언가를 막고 있음), 걸면 넘지 않음
    대상: 사용 중인 빌드 플랫폼 · 공장 투입 주문(WIP) · 세척기/UV기 앞 선반 위 부품
  - 상한을 걸어도 교착 없이 계속 생산되고 불변식 위반 0
가정값(parameters.py) 1주 실행 (주문 수백 건 — 충분히 붐빔), 재출력은 꺼서 주문 1건 = 부품 1개로 셈.
"""
import pytest

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation import invariants
from conftest import LEGACY_SMALL_PARTS

BASE = dict(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=168, RANDOM_SEED=42, INSPECTION_FAILURE_RATE=0.0,
            **LEGACY_SMALL_PARTS)   # 상한 기준값(선반 40개 등)이 소형 부품 물량 기준 [2026-12-14]
_cache = {}


def run(**kw):
    # kw 가 BASE(LEGACY_SMALL_PARTS 포함)와 같은 키를 덮어쓸 수 있게 dict 로 합침 [v0.7.0]
    key = tuple(sorted(kw.items()))
    if key not in _cache:
        _cache[key] = VPPSimulation(SimConfig.from_parameters().replace(**{**BASE, **kw})).run()
    return _cache[key]


def _peak(intervals):
    """동시에 열린 구간 수 최대 (끝과 시작이 같은 시각이면 끝을 먼저). 이벤트 로그 시각이 반올림돼 있어 6자리로 맞춤."""
    ev = sorted([(round(s, 6), 1) for s, e in intervals] + [(round(e, 6), -1) for s, e in intervals])
    cur = peak = 0
    for _, d in ev:
        cur += d
        peak = max(peak, cur)
    return peak


def _first(res, event):
    """주문(= 부품) 별 그 이벤트가 처음 일어난 시각 (배치·로드 이벤트는 order_id 에 주문 목록)."""
    out = {}
    for e in res.log.events:
        if e.event == event:
            for o in filter(None, e.order_id.split(";")):
                out.setdefault(o, e.sim_time)
    return out


def platforms_in_use(res):
    """사용 중인 플랫폼 = 출력 시작 ~ 탈거 끝 (부품이 없으면 출력 끝)."""
    rem = {e.entity_id: e.sim_time for e in res.log.events if e.event == "PART_REMOVAL_END"}
    return _peak([(b.print_start, rem.get(b.batch_id, b.print_end)) for b in res.batches if b.print_start is not None])


def shelf(res, start_event, end_event):
    a, b = _first(res, start_event), _first(res, end_event)
    return _peak([(a[o], b[o]) for o in b if o in a])


def wash_shelf(res):      # 세척기 앞 선반 위 부품 = 탈거 시작 ~ 세척기에 들어감
    return shelf(res, "PART_REMOVAL_START", "WASHING_START")


def uv_shelf(res):        # UV기 앞 선반 위 부품 = 세척 로드 끝 ~ UV기에 들어감
    return shelf(res, "WASHING_END", "UV_CURING_START")


def _healthy(res):
    """교착 없음 (상한 없는 실행의 절반 이상 완료) + 불변식 위반 0."""
    done = sum(o.completed_time is not None for o in res.orders)
    free = sum(o.completed_time is not None for o in run().orders)
    return done > 0.5 * free and not invariants.check(res)


@pytest.mark.parametrize("spare", [0, 1])
def test_spare_platforms_cap_platforms_in_use(spare):
    n = run().cfg.VPP_PRINTER_COUNT
    assert platforms_in_use(run()) > n            # 상한 없음: 플랫폼을 떼기 전에 다음 출력 시작
    res = run(SPARE_BUILD_PLATFORMS=spare)
    assert platforms_in_use(res) <= n + spare
    assert _healthy(res)
    blocked = [p for p in res.machine_phases if p[1] == "Blocked"]
    assert blocked and all(u.startswith("P") for u, *_ in blocked)
    assert kpis(res)["printer_blocked_h_per_week"] > 0
    assert "BLOCKED_START" in {e.event for e in res.log.events}


def test_wip_limit_caps_orders_on_the_floor():
    assert kpis(run())["wip_floor_max"] > 100
    res = run(WIP_LIMIT=100)
    k = kpis(res)
    assert k["wip_floor_max"] <= 100 and k["backlog_max"] > 0 and k["release_wait_h_mean"] > 0
    assert _healthy(res)
    rel = sorted((o for o in res.orders if o.released_time is not None), key=lambda o: o.received_time)
    assert [o.released_time for o in rel] == sorted(o.released_time for o in rel)   # 접수 순서대로 투입 (FIFO)
    assert {"ORDER_RELEASE_QUEUE_ENTER", "ORDER_RELEASED"} <= {e.event for e in res.log.events}


def test_wash_shelf_cap():
    cap = 40                                          # 가장 큰 배치(약 34부품)보다 큼 -> 배치가 통째로 들어감
    assert wash_shelf(run()) > cap
    res = run(WASH_BUFFER_PARTS=cap)
    assert wash_shelf(res) <= cap
    assert _healthy(res)
    assert "WASH_BUFFER_FULL" in {e.event for e in res.log.events}


def test_uv_shelf_cap():
    slow = dict(UV_CURING_TIME=("const", 40, "min"))  # UV 를 느리게 해서 UV기 앞이 붐비게
    cap = 40
    assert uv_shelf(run(**slow)) > cap
    res = run(UV_BUFFER_PARTS=cap, **slow)
    assert uv_shelf(res) <= cap
    assert not invariants.check(res)
    assert "UV_BUFFER_FULL" in {e.event for e in res.log.events}


def test_all_limits_together_keep_producing():
    assert _healthy(run(SPARE_BUILD_PLATFORMS=0, WIP_LIMIT=150, WASH_BUFFER_PARTS=40, UV_BUFFER_PARTS=40))


def test_all_limits_finish_every_order(run_logic):
    """주문 10건 csv 로직 설정: 모든 상한을 빡빡하게 걸어도 전부 완료 (교착 없음)."""
    res = run_logic(SPARE_BUILD_PLATFORMS=0, WIP_LIMIT=2, WASH_BUFFER_PARTS=2, UV_BUFFER_PARTS=2)
    assert all(o.completed_time is not None for o in res.orders)
    assert not invariants.check(res)


def test_no_limits_means_no_new_events():
    kinds = {e.event for e in run().log.events}
    assert not kinds & {"ORDER_RELEASE_QUEUE_ENTER", "ORDER_RELEASED", "WASH_BUFFER_FULL", "UV_BUFFER_FULL",
                        "BLOCKED_START"}


@pytest.mark.parametrize("key,bad", [("WIP_LIMIT", 0), ("SPARE_BUILD_PLATFORMS", -1), ("WASH_BUFFER_PARTS", 0),
                                     ("UV_BUFFER_PARTS", 2.5)])
def test_invalid_limits_rejected(key, bad):
    with pytest.raises(ValueError):
        SimConfig.from_parameters().replace(**{key: bad})
