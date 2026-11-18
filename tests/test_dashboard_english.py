# -*- coding: utf-8 -*-
"""대시보드 화면 글자가 모두 영어인지 (교수 피드백). 코드 주석·docstring 의 한글은 대상 아님."""
import ast
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from dashboard import data
from dashboard.i18n import HANGUL
from dashboard.replay3d import _TEMPLATE, build_payload

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def res():
    return data.run("Normal", 1, 42, "FCFS")


def _cells(df):
    yield from (str(c) for c in df.columns)
    yield str(df.index.name or "")
    for col in df.columns:
        yield from (str(v) for v in df[col].tolist() if isinstance(v, str))


def test_tables_are_english(res):
    s = data.summarize(res)
    bad = []
    for key, v in s.items():
        if isinstance(v, pd.DataFrame):
            bad += [f"{key}: {c}" for c in _cells(v) if HANGUL.search(c)]
    bad += [f"bottleneck: {v}" for v in map(str, s["bottleneck"]) if HANGUL.search(v)]
    bad += [f"trace: {c}" for c in _cells(data.order_trace_table(res, res.orders[0].order_id)) if HANGUL.search(c)]
    assert not bad, bad[:10]


def test_replay_payload_is_english(res):
    states = data.replay_states(res, data.replay_times_all(120, res.end_time))
    tracks = data.replay_tracks(res, 26.0, 27.0)
    for p in (build_payload(states), build_payload(states[:5], tracks=tracks)):
        text = json.dumps(p, ensure_ascii=False)
        assert not HANGUL.search(text), HANGUL.search(text) and text[max(0, HANGUL.search(text).start() - 80):][:160]


def test_3d_page_text_is_english():
    """3D 화면 HTML 에서 JS 주석(//, /* */)을 뺀 나머지에 한글이 없어야 함."""
    code = re.sub(r"/\*.*?\*/", "", _TEMPLATE, flags=re.S)
    code = re.sub(r"(?m)(^|[^:])//.*$", r"\1", code)
    left = [ln.strip() for ln in code.split("\n") if HANGUL.search(ln)]
    assert not left, left[:5]


def test_app_strings_are_english():
    """app.py 의 문자열 상수(docstring 제외)에 한글이 없어야 함 = 화면 글자 전부 영어."""
    tree = ast.parse((ROOT / "dashboard" / "app.py").read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    bad = [n.value for n in ast.walk(tree)
           if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and HANGUL.search(n.value)]
    assert not bad, bad[:5]
