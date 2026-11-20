# -*- coding: utf-8 -*-
"""MES 콘솔 화면(dashboard/mes_app.py) 데이터 가공 검사 — 기존 로직(state_at)과 같은 숫자가 나오는지, 화면 글자가 영어인지."""
import ast
import json
from pathlib import Path

import pytest

from dashboard import data
from dashboard import mes_data as M
from dashboard.i18n import HANGUL
from src.logger.state import state_at

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def res():
    return M.run_ext("Normal", 1, 42, "FCFS")


def test_default_run_equals_original_dashboard_run(res):
    """덮어쓰기가 없으면 기존 대시보드(data.run)와 같은 결과."""
    base = data.run("Normal", 1, 42, "FCFS")
    assert len(base.orders) == len(res.orders) and len(base.batches) == len(res.batches)
    assert [o.completed_time for o in base.orders] == [o.completed_time for o in res.orders]


def test_console_flow_matches_state_at(res):
    """현황 패널의 공정 흐름 합계 = state_at 의 WIP, 지연 수 = state_at 의 late_orders."""
    times = data.replay_times_all(60, res.end_time)
    frames = M.console_frames(res, times)
    assert len(frames) == len(times)
    for i in range(0, len(times), 9):
        st = state_at(res, times[i])
        fr = frames[i]
        assert sum(sum(row) for row in fr["flow"]) == st["wip"], fr["label"]
        assert fr["kpi"][2] == st["wip"]
        assert fr["kpi"][3] == len(st["late_orders"])
        assert fr["kpi"][0] == st["completed"]


def test_feed_is_sorted_and_counted(res):
    feed = M.feed_events(res)
    assert [f[0] for f in feed] == sorted(f[0] for f in feed)
    frames = M.console_frames(res, [res.end_time])
    assert frames[-1]["feed"] == len(feed)


def test_plate_layout_has_no_overlap(res):
    side = M.plate_side_mm(res.cfg)
    for b in res.batches:
        layout, _ = M.plate_layout(M.batch_parts(b), side)
        placed = [r for r in layout if r["placed"]]
        assert len(placed) == len(layout), b.batch_id
        for r in placed:
            assert r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["s"] <= side + 1e-6 and r["y"] + r["s"] <= side + 1e-6
        for i, a in enumerate(placed):
            for c in placed[i + 1:]:
                assert not (a["x"] < c["x"] + c["s"] - 1e-6 and c["x"] < a["x"] + a["s"] - 1e-6
                            and a["y"] < c["y"] + c["s"] - 1e-6 and c["y"] < a["y"] + a["s"] - 1e-6)


def test_plate_capacity_and_build_time(res):
    cfg = res.cfg
    cap = M.plate_capacity(cfg, 30, 30, 40)
    assert cap["grid"] == 6 * 6                         # 200 mm 판, 30 mm + 간격 2 mm -> 한 줄 6개
    assert cap["by_rule"] == 32                         # ceil(0.7 x 40000 / 900)
    est, setup, layers, per_layer = M.build_time_estimate(cfg, 40)
    assert layers == 800 and abs(est - (0.5 + 800 * 8 / 3600)) < 1e-9


def test_tables(res):
    of = M.orders_frame(res)
    assert len(of) == len(res.orders)
    assert set(of["Status"]) <= {"Shipped on time", "Shipped late", "In progress", "Late (open)"}
    bf = M.batches_frame(res)
    assert len(bf) == len(res.batches) and bf["Parts"].sum() == sum(b.n_parts for b in res.batches)


def test_run_overrides():
    assert M.changed_overrides(M.defaults()) == ()
    vals = {**M.defaults(), "VPP_PRINTER_COUNT": 3, "WASHING_TIME": ("tri", 5.0, 10.0, 20.0, "min")}
    ov = M.changed_overrides(vals)
    cfg = M.build_config_ext("Normal", 1, 42, "FCFS", ov)
    assert cfg.VPP_PRINTER_COUNT == 3 and cfg.WASHING_TIME == ("tri", 5.0, 10.0, 20.0, "min")
    assert M.make_dist("tri", [12, 2, 5], "min") == ("tri", 2.0, 5.0, 12.0, "min")


def test_console_payload_is_english(res):
    times = data.replay_times_all(120, res.end_time)
    text = json.dumps([M.console_frames(res, times), M.feed_events(res)], ensure_ascii=False)
    text += M.orders_frame(res).to_csv() + M.batches_frame(res).to_csv()
    assert not HANGUL.search(text)


@pytest.mark.parametrize("name", ["mes_app.py", "mes_console.py", "mes_data.py"])
def test_mes_strings_are_english(name):
    """새 화면 파일의 문자열 상수(docstring 제외)에 한글 없음. 주석은 대상 아님."""
    tree = ast.parse((ROOT / "dashboard" / name).read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    bad = [n.value[:60] for n in ast.walk(tree)
           if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and HANGUL.search(n.value)]
    assert not bad, bad[:5]
