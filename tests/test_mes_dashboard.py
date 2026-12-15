# -*- coding: utf-8 -*-
"""MES 콘솔 화면(dashboard/mes_app.py) 데이터 가공 검사 — 기존 로직(state_at)과 같은 숫자가 나오는지, 화면 글자가 영어인지."""
import ast
import math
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
    """화면 그림 = 모델이 확인한 배치 (같은 packing, 같은 간격) -> 모든 부품이 겹침 없이 판 안 (실제 가로 × 세로)."""
    side = M.plate_side_mm(res.cfg)
    for b in res.batches:
        layout, gap = M.plate_layout(M.batch_parts(b), side, res.cfg.PLATE_PART_GAP_MM)
        assert gap == res.cfg.PLATE_PART_GAP_MM
        placed = [r for r in layout if r["placed"]]
        assert len(placed) == len(layout), b.batch_id
        for r in placed:
            assert r["x"] >= 0 and r["y"] >= 0 and r["x"] + r["w"] <= side + 1e-6 and r["y"] + r["d"] <= side + 1e-6
            assert r["w"] * r["d"] == pytest.approx(next(p.area_mm2 for p in b.parts if p.part_id == r["id"]))
        for i, a in enumerate(placed):
            for c in placed[i + 1:]:
                assert not (a["x"] < c["x"] + c["w"] - 1e-6 and c["x"] < a["x"] + a["w"] - 1e-6
                            and a["y"] < c["y"] + c["d"] - 1e-6 and c["y"] < a["y"] + a["d"] - 1e-6)


def test_plate_capacity_and_build_time(res):
    cfg = res.cfg
    cap = M.plate_capacity(cfg, 30, 30, 40)
    assert cap["gap"] == cfg.PLATE_PART_GAP_MM == 5
    assert cap["grid"] == 17 * 17                       # 600 mm 판, 30 mm + 간격 5 mm -> 한 줄 (600-5)//35 = 17개
    assert cap["by_rule"] == 280                        # ceil(0.7 x 360000 / 900)
    hcfg = cfg.replace(VPP_BUILD_TIME_MODE="height", LAYER_THICKNESS_MM=0.05)
    est, setup, layers, per_layer = M.build_time_estimate(hcfg, 40)
    assert layers == 800 and abs(est - (0.5 + 800 * 8 / 3600)) < 1e-9
    if cfg.VPP_BUILD_TIME_MODE == "scan":                 # [v0.7.0] scan: 같은 판에 부품이 많을수록 길어짐
        one = M.build_time_estimate(cfg, 40, [(900, 40)])[0]
        full, _, layers2, _ = M.build_time_estimate(cfg, 40, [(900, 40)] * 280)
        assert layers2 == math.ceil(40 / cfg.LAYER_THICKNESS_MM - 1e-9) and full > one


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


def test_operator_flags_and_unload_wait(res):
    """'작업자 필요' = 출력이 끝난 판이 꺼내지기 전 (출력 끝 ~ 꺼내기 시작) — 이벤트로 다시 계산한 구간과 같음."""
    unload = M.unload_start_times(res)
    done = [b for b in res.batches if b.print_end is not None and b.batch_id in unload and unload[b.batch_id] > b.print_end]
    assert done
    b = done[0]
    t = (b.print_end + unload[b.batch_id]) / 2
    flags = M.printer_operator_status(res, t, unload)
    assert any(b.batch_id in w for w in flags[b.printer])
    flags_after = M.printer_operator_status(res, unload[b.batch_id] + 1e-6, unload)
    assert not any(b.batch_id in w for w in flags_after[b.printer])
    st = M.operator_wait_stats(res)
    assert st["unload_wait_h_per_week"] > 0 and st["idle_with_work_h_per_week"] >= 0


def test_order_stage_breakdown_adds_up_to_lead_time(res):
    for o in [x for x in res.orders if x.completed_time is not None][:20]:
        br = M.order_stage_breakdown(res, o.order_id)
        total = br[["Work (h)", "Wait (h)", "Move (h)"]].values.sum()
        assert total == pytest.approx(o.completed_time - o.arrival_time, abs=1e-6), o.order_id
        assert br.loc[br["Stage"] == "02 Printing", "Work (h)"].iloc[0] > 0


def test_console_frames_carry_operator_flags_and_rooms(res):
    times = data.replay_times_all(120, res.end_time)
    states = data.replay_states(res, times)
    frames = M.console_frames(res, times, states)
    units = [u.name for u in res.units]
    for fr, stt in zip(frames, states):
        assert len(fr["op"]) == len(units)
        assert sum(v[0] + v[1] for v in fr["rooms"].values()) == sum(r["processing"] + r["waiting"]
                                                                       for r in stt["rooms"].values())
        assert sum(v[2] + v[3] for v in fr["rooms"].values()) == len(stt["workers"])


def test_catalog_fit_table_marks_too_big():
    cfg = M.SimConfig.from_parameters()
    ft = M.catalog_fit_table(cfg, [("Tiny", 100, 100, 50, False), ("SL-600", 600, 600, 400, False)])
    assert len(ft) == len(cfg.PART_CATALOG)
    assert "too big" in set(ft["Tiny"])                   # 큰 부품은 작은 판에 안 들어감
    assert all(isinstance(v, int) and v >= 1 for v in ft["SL-600"])

