# -*- coding: utf-8 -*-
"""
[v0.7.0] scan 출력시간 (레이저 SLA: 셋업 + 층수 x 리코팅 + 부품 면적에 비례하는 스캔).
  손계산 일치 · 면적/높이 비례 · 시뮬레이션 결과가 식과 같음 · 잘못된 설정 거부 · 기본값 출력 속도(g/h) 공개 범위.
"""
import math

import pytest

from src.model.config import SimConfig
from src.model.order_source import estimate_build_time, scan_hours
from src.model.simulation import VPPSimulation

SCAN = dict(VPP_BUILD_TIME_MODE="scan", BUILD_SETUP_TIME=("const", 0.5, "h"), LAYER_THICKNESS_MM=0.1,
            RECOAT_TIME_PER_LAYER=("const", 10, "s"), SCAN_SPEED_MM_S=1000, HATCH_SPACING_MM=0.1,
            SCAN_FILL_RATIO=0.5)


def test_hand_calculation(logic_cfg):
    cfg = logic_cfg.replace(**SCAN)
    # 높이 40 mm -> 400층. 리코팅 400 x 10 s = 4000 s. 스캔 1000 x 0.5 x 400 / (0.1 x 1000) = 2000 s
    assert estimate_build_time(40, cfg, 1000) == pytest.approx(0.5 + 6000 / 3600)
    assert estimate_build_time(40, cfg) is None                    # scan 모드는 면적 필요


def test_scan_grows_with_area_and_height(logic_cfg):
    cfg = logic_cfg.replace(**SCAN)
    one = scan_hours([(1000, 40)], cfg)
    assert scan_hours([(1000, 40)] * 3, cfg) == pytest.approx(3 * one)    # 부품 수 비례
    assert scan_hours([(1000, 20)], cfg) == pytest.approx(one / 2)        # 낮은 부품은 자기 높이까지만
    assert scan_hours([(1000, 40)], cfg.replace(SCAN_FILL_RATIO=None)) == pytest.approx(
        one * (sum(cfg.RESIN_FILL_RATIO[1:4]) / 3) / 0.5)                 # None = 레진 충전률 평균


def test_simulation_uses_the_formula(logic_cfg):
    cfg = logic_cfg.replace(**SCAN)
    res = VPPSimulation(cfg, keep_events=False).run()
    printed = [b for b in res.batches if b.build_time]
    assert printed
    for b in printed:
        layers = math.ceil(round(b.max_height / 0.1, 9))
        expect = 0.5 + layers * 10 / 3600 + scan_hours([(p.area_mm2, p.height_mm) for p in b.parts], cfg)
        assert b.build_time == pytest.approx(expect, rel=1e-9)
        assert b.setup_time == pytest.approx(0.5)


@pytest.mark.parametrize("bad", [dict(VPP_BUILD_TIME_MODE="laser"), dict(SCAN_SPEED_MM_S=0),
                                 dict(HATCH_SPACING_MM=-1), dict(SCAN_FILL_RATIO=1.5)])
def test_bad_settings_are_rejected(logic_cfg, bad):
    with pytest.raises(ValueError):
        logic_cfg.replace(**{**SCAN, **bad})


@pytest.mark.slow
def test_default_build_rate_in_public_range():
    """기본값(parameters.py)으로 판 출력 속도가 공개 600 mm급 SLA 범위 75~180 g/h 안 (레진 밀도 1.15 g/cm³ 가정)."""
    base = SimConfig.from_parameters()
    cfg = base.replace(ORDER_SOURCE="random", SCENARIO="Normal", RANDOM_SEED=42,
                       SIMULATION_TIME=base.WARMUP_TIME + 20 * 168)
    res = VPPSimulation(cfg, keep_events=False).run()
    bs = [b for b in res.batches if b.build_time and b.print_end is not None]
    assert len(bs) >= 10
    grams = sum(p.resin_mm3 or 0.0 for b in bs for p in b.parts) / 1000 * 1.15
    g_per_h = grams / sum(b.build_time for b in bs)
    assert 75 <= g_per_h <= 180, g_per_h
