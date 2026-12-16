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
