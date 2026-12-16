# -*- coding: utf-8 -*-
"""[v0.8.0] Three.js 3D (dashboard/replay3d_gl.py) — 파일 · 재생 변수 · 콘솔 연결 · 화면 글자 영어."""
import base64
import re

import pytest

from dashboard import data
from dashboard import mes_data as M
from dashboard import replay3d_gl as G
from dashboard.i18n import HANGUL
from dashboard.mes_console import PALETTE_3D, console_html


@pytest.fixture(scope="module")
def res():
    return M.run_ext("Normal", 1, 42, "FCFS")


def test_three_js_file_is_bundled():
    assert G.available()
    head = G.THREE_PATH.read_bytes()[:400].decode("ascii", "ignore")
    assert "Three.js Authors" in head and "MIT" in head


def test_gl_page_carries_three_and_payload(res):
    states = data.replay_states(res, data.replay_times_all(240, res.end_time))
    page = G.replay3d_gl_html(states, height=600, palette=PALETTE_3D)
    b64 = re.search(r"atob\('([A-Za-z0-9+/=]+)'\)", page).group(1)
    assert base64.b64decode(b64) == G.THREE_PATH.read_bytes()
    # the MES console drives these globals (same names as the Canvas replay)
    for name in ("var playhead", "playing = false", "speed = 1", "lastTs = null", "function setPlaying"):
        assert name in page
    assert "__PAYLOAD__" not in page and "__THREE__" not in page and "</script>" in page


def test_console_engine_switch(res):
    times = data.replay_times_all(240, res.end_time)
    states = data.replay_states(res, times)
    frames = M.console_frames(res, times, states)
    units = [u.name for u in res.units]
    names = [n for _, n, _ in M.STAGES]
    gl = console_html(frames, M.feed_events(res), states, names, units, engine="gl")
    classic = console_html(frames, M.feed_events(res), states, names, units, engine="classic")
    assert "GL_READY" in gl and "GL_READY" not in classic


def test_gl_page_text_is_english():
    """JS 주석을 뺀 3D 화면 HTML 에 한글이 없어야 함."""
    code = re.sub(r"/\*.*?\*/", "", G._TEMPLATE, flags=re.S)
    code = re.sub(r"(?m)(^|[^:])//.*$", r"\1", code)
    left = [ln.strip() for ln in code.split("\n") if HANGUL.search(ln)]
    assert not left, left[:5]


def test_sla_models_follow_photos():
    """[v0.8.2] SL-600 · 1600 · 2300 은 전용 모형, SL-600 에 출력실 창(판이 보임) · 상태 표시등 · 조작 칸 · 모니터 팔."""
    from dashboard import replay3d_gl
    page = replay3d_gl._TEMPLATE
    for key in ("sl600: makeSL600", "sl1600: makeSL1600", "sl2300: makeSL2300", "function makeSL600(g, t)",
                "g.userData.chambers = [{", "g.userData.leds.push(bar)", "operator station", "service door"):
        assert key in page, key
    assert "makeSLA(" not in page


def test_factory_equipment_models_solid():
    """[v0.8.2] 공장 장비 전부 실물 모형 (반투명 없음), 모델 밖 장비는 꺼진 상태, 화면에 CAD · MES · 실시간 셀 현황."""
    import json
    from dashboard import replay3d_gl
    page = replay3d_gl._TEMPLATE
    types = json.load(open("dashboard/layout.json", encoding="utf-8"))["equipment_types"]
    for k in types:
        assert f" {k}: " in page, k
    for key in ("const MAKE_EXTRA = {", "...MAKE_EXTRA", "off = !decor && e.unit < 0;", "make(g, t, e);",
                "function drawWall(fa)", "drawWall(fa);", "texCAD()", "texMES()", "texRack()", "function chair(",
                "Not in model: other process line, layout only"):
        assert key in page, key
    assert "GHOST" not in page
