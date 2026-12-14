# -*- coding: utf-8 -*-
"""
부품 카탈로그(PART_CATALOG) · 크기 배율(PART_TIME_SIZE_SCALING) 검사 [2026-12-14].

  - random 주문은 카탈로그 종류 비율대로, 종류별 크기 범위 안에서 뽑히고 면적 = 가로 × 세로
  - 모든 카탈로그 부품이 SL-600 플레이트(600 × 600, 높이 400) 안에 들어감
  - 크기 배율: 설정 None / 기준 면적 -> 1, 지수대로 커짐
  - 크기 배율을 켠 실행에서도 교차검증(작업시간 평균)과 불변식이 통과
  - 잘못된 카탈로그 설정은 실행 전에 거부
"""
import math
from collections import Counter

import pytest

from src.model.config import SimConfig
from src.model.order_source import size_factor
from src.model.simulation import VPPSimulation
from src.validation.crosscheck import cross_checks
from src.validation.invariants import check

SL600 = (600, 600, 400)     # layout.json sl600 build_mm (공식 사양)


def _hi(dist):
    return max(x for x in dist[1:] if not isinstance(x, str))


def _lo(dist):
    return min(x for x in dist[1:] if not isinstance(x, str))


@pytest.fixture(scope="module")
def res():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=168 * 30,
                                              RANDOM_SEED=7)
    return VPPSimulation(cfg).run()


def test_catalog_fits_the_sl600_plate():
    cfg = SimConfig.from_parameters()
    side = math.sqrt(cfg.BUILD_PLATE_AREA_MM2)
    assert (side, side) == SL600[:2]
    for key, spec in cfg.PART_CATALOG.items():
        assert _hi(spec["width_mm"]) <= SL600[0] and _hi(spec["depth_mm"]) <= SL600[1], key
        assert _hi(spec["height_mm"]) <= SL600[2], key
        assert spec["share"] > 0, key


def test_random_orders_follow_the_catalog(res):
    cat = res.cfg.PART_CATALOG
    counts = Counter(o.product_id for o in res.orders)
    assert set(counts) <= set(cat)
    n = len(res.orders)
    total = sum(s["share"] for s in cat.values())
    for key, spec in cat.items():
        p = spec["share"] / total
        assert abs(counts[key] / n - p) <= 4 * math.sqrt(p * (1 - p) / n) + 1e-9, key   # 비율 ±4σ
    for o in res.orders:
        spec = cat[o.product_id]
        assert _lo(spec["width_mm"]) <= o.width_mm <= _hi(spec["width_mm"])
        assert _lo(spec["depth_mm"]) <= o.depth_mm <= _hi(spec["depth_mm"])
        assert _lo(spec["height_mm"]) <= o.height_mm <= _hi(spec["height_mm"])
        assert o.area_mm2 == pytest.approx(o.width_mm * o.depth_mm)


def test_size_factor():
    cfg = SimConfig.from_parameters()
    ref = cfg.PART_TIME_SIZE_SCALING["ref_area_mm2"]
    assert size_factor(cfg, "SUPPORT_REMOVAL_TIME", ref) == pytest.approx(1.0)
    assert size_factor(cfg, "SUPPORT_REMOVAL_TIME", 4 * ref) == pytest.approx(4.0)     # 지수 1: 면적 비례
    assert size_factor(cfg, "INSPECTION_TIME", 4 * ref) == pytest.approx(2.0)          # 지수 0.5: 길이 비례
    assert size_factor(cfg, "WASHING_TIME", 4 * ref) == 1.0                            # 배율 대상 아님
    assert size_factor(cfg, "SUPPORT_REMOVAL_TIME", None) == 1.0
    assert size_factor(cfg.replace(PART_TIME_SIZE_SCALING=None), "SUPPORT_REMOVAL_TIME", 4 * ref) == 1.0


def test_scaled_run_passes_crosschecks_and_invariants(res):
    assert check(res) == []
    bad = [r for r in cross_checks(res) if r["판정"] not in ("OK", "참고")]
    assert not bad, bad


def test_support_removal_time_grows_with_part_size(res):
    """큰 부품일수록 서포트 제거가 오래 걸림 (면적 비례) — 이벤트 로그의 실제 작업시간으로 확인."""
    area = {p.part_id: p.area_mm2 for b in res.batches for p in b.parts}
    start, dur = {}, []
    for e in res.log.events:
        if e.event == "SUPPORT_REMOVAL_START":
            start[e.entity_id] = e.sim_time
        elif e.event == "SUPPORT_REMOVAL_END" and e.entity_id in start:
            dur.append((area[e.entity_id], res.calendar.work_hours(start.pop(e.entity_id), e.sim_time)))
    dur.sort()
    small = [d for _, d in dur[: len(dur) // 4]]
    big = [d for _, d in dur[-len(dur) // 4:]]
    assert sum(big) / len(big) > 5 * sum(small) / len(small)


def test_legacy_mode_has_no_catalog_products():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", PART_CATALOG=None, WARMUP_TIME=0,
                                              SIMULATION_TIME=40, RANDOM_SEED=1)
    r = VPPSimulation(cfg, keep_events=False).run()
    assert r.orders and {o.product_id for o in r.orders} == {"RANDOM"}
    assert all(o.width_mm is None for o in r.orders)


@pytest.mark.parametrize("bad", [
    {"PART_CATALOG": {}},
    {"PART_CATALOG": {"x": {"name": "x", "share": 1, "width_mm": ("uniform", 100, 700), "depth_mm": ("uniform", 100, 700),
                            "height_mm": ("tri", 10, 20, 30)}}},                           # 플레이트보다 큼
    {"PART_CATALOG": {"x": {"name": "x", "share": 1, "width_mm": 100, "depth_mm": ("uniform", 1, 2),
                            "height_mm": ("tri", 10, 20, 30)}}},                           # 분포 아님
    {"PART_TIME_SIZE_SCALING": {"ref_area_mm2": 0, "exponent": {}}},
    {"PART_TIME_SIZE_SCALING": {"ref_area_mm2": 1000, "exponent": {"NOT_A_SETTING": 1}}},
])
def test_bad_catalog_settings_are_rejected(bad):
    with pytest.raises(ValueError):
        SimConfig.from_parameters().replace(**bad)


# ---------------------------------------------------------------- 판 위 2D 배치 (PLATE_PART_GAP_MM)
def test_packing_example_from_the_change_note():
    from src.utils.packing import fits, pack
    assert 560 * 380 + 450 * 300 < 600 * 600                  # 면적 합으로는 들어가 보이지만
    assert not fits([(560, 380), (450, 300)], 600, 5)          # 실제로는 같이 못 놓음
    assert fits([(580, 400), (300, 150)], 600, 5)
    placed = pack([(300, 200), (200, 300), (100, 100)], 600, 5)
    for x, y, w, d in placed:
        assert x >= 5 and y >= 5 and x + w <= 595 + 1e-9 and y + d <= 595 + 1e-9


def test_every_plate_physically_fits(res):
    from src.utils.packing import pack
    side, gap = math.sqrt(res.cfg.BUILD_PLATE_AREA_MM2), res.cfg.PLATE_PART_GAP_MM
    for b in res.batches:
        placed = pack([(p.order.width_mm, p.order.depth_mm) for p in b.parts], side, gap)
        assert all(placed), b.batch_id
        boxes = [q for q in placed]
        for i, a in enumerate(boxes):                         # 겹침 없음
            for c in boxes[i + 1:]:
                assert not (a[0] < c[0] + c[2] and c[0] < a[0] + a[2] and a[1] < c[1] + c[3] and c[1] < a[1] + a[3])


def test_fit_check_off_restores_area_only_rule():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=168 * 6,
                                              RANDOM_SEED=3, PLATE_PART_GAP_MM=None)
    r = VPPSimulation(cfg, keep_events=False).run()
    assert all(b.total_area <= cfg.BUILD_PLATE_AREA_MM2 for b in r.batches)
