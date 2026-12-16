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
    """덮어쓰기가 없으면 기존 대시보드 설정(data.build_config) + 워밍업 WARMUP_WEEKS 와 같은 결과 [v0.8.3 워밍업]."""
    from src.model.simulation import VPPSimulation
    base = VPPSimulation(data.build_config("Normal", 1, 42, "FCFS", warmup_weeks=M.WARMUP_WEEKS), keep_events=True).run()
    assert res.cfg.WARMUP_TIME == M.WARMUP_WEEKS * 168 > 0 and res.end_time == res.cfg.WARMUP_TIME + 168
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



def test_console_kpi_urgent_counts(res):
    """[v0.8.0] kpi[6] 긴급 납기 준수율, kpi[7] 지연 중 긴급 — 주문 목록에서 직접 센 값과 같음.
    [v0.8.3] 납기 준수율은 kpi.py 정의: 측정 구간(워밍업 뒤) 접수분, 끝나지 않았는데 납기가 지난 주문 = 지연."""
    times = data.replay_times_all(120, res.end_time, start=res.cfg.WARMUP_TIME)
    t0 = res.cfg.WARMUP_TIME
    for t, fr in zip(times, M.console_frames(res, times)):
        k = fr["kpi"]
        assert len(k) == 8
        arr = [o for o in res.orders if o.is_urgent and t0 <= o.arrival_time <= t + 1e-9]
        fin = [o for o in arr if o.completed_time is not None and o.completed_time <= t + 1e-9]
        late = [o for o in arr if o not in fin and o.due_date < t - 1e-9]
        n = len(fin) + len(late)
        exp = (sum(o.completed_time <= o.due_date + 1e-9 for o in fin) / n) if n else None
        assert k[6] == exp
        late_u = sum(o.is_urgent and o.arrival_time <= t + 1e-9 and o.due_date < t - 1e-9
                     and (o.completed_time is None or o.completed_time > t + 1e-9) for o in res.orders)
        assert k[7] == late_u <= k[3]


def test_feed_kinds_have_colors(res):
    """[v0.8.0] 이벤트 피드 분류마다 점 색이 있음 (고장 = down, 점검 = pm)."""
    from dashboard.mes_console import FEED_COLORS
    kinds = {k for _, k, _ in M.feed_events(res)}
    assert kinds <= set(FEED_COLORS)


def test_replay3d_palette_is_optional(res):
    """[v0.8.0] palette 를 안 주면 3D 색은 기존 그대로 (app.py), 주면 상태 색이 MES 색으로 바뀜."""
    from dashboard.mes_console import MES_STATE_COLORS, PALETTE_3D
    from dashboard.replay import STATE_COLORS
    from dashboard.replay3d import build_payload
    states = data.replay_states(res, data.replay_times_all(240, res.end_time)[:3])
    base = build_payload(states)
    assert base["palette"] is None and {s["key"]: s["color"] for s in base["states"]} == STATE_COLORS
    gray = build_payload(states, palette=PALETTE_3D)
    assert {s["key"]: s["color"] for s in gray["states"]} == MES_STATE_COLORS


def test_font_is_bundled():
    """화면 글꼴(Inter, OFL)이 저장소에 있고 콘솔 · Streamlit CSS 에 들어감 (인터넷 없이 같은 글꼴)."""
    from dashboard import mes_console as C
    assert C.FONT_PATH.exists() and C.FONT_PATH.with_name("Inter-OFL.txt").exists()
    assert "@font-face" in C.font_face_css() and "InterMES" in C.MES_CSS and "__FONT__" not in C.MES_CSS


def test_views_payload_matches_run():
    """콘솔 창(주문 장부 · 일정 · 장비 월) 데이터: 주문 수 · 설비 상태 구간 · 주문 단계가 실행 결과와 맞음."""
    from dashboard import mes_data as M
    res = M.run_ext("Normal", 2, 42, "FCFS")
    v = M.views_payload(res)
    assert [o[0] for o in v["orders"]] == [o.order_id for o in sorted(res.orders, key=lambda o: o.arrival_time)]
    assert set(v["phases"]) == {u.name for u in res.units}
    assert sum(len(x) for x in v["phases"].values()) == sum(1 for p in res.machine_phases if p[3] > p[2])
    for o in v["orders"]:
        starts = [s[3] for s in o[9]]
        assert starts == sorted(starts) and all(s >= o[4] - 1e-6 for s in starts)
        if o[6] is not None:                        # 출하된 주문은 포장까지 기록이 있음
            assert o[9] and o[9][-1][0] == "Packing" and o[9][-1][4] <= o[6] + 1e-6
    assert any(v["people"].values())


def test_console_windows_and_3d_tools():
    """콘솔에 주문 · 일정 · 장비 창, 3D 에 구역 · 둘러보기 · 이름표 · 벽 · 흐름선 버튼."""
    from dashboard import data, mes_data as M
    from dashboard.mes_console import console_html
    res = M.run_ext("Normal", 1, 42, "FCFS")
    times = data.replay_times_all(120, res.end_time)
    states = data.replay_states(res, times)
    frames = M.console_frames(res, times, states)
    units = [u.name for u in res.units]
    page = console_html(frames, M.feed_events(res), states, [n for _, n, _ in M.STAGES], units, views=M.views_payload(res))
    for key in ('data-w="orders"', 'data-w="schedule"', 'data-w="equipment"', "id=\\\"vTour\\\"", "id=\\\"tWalls\\\"",
                "id=\\\"tFlow\\\"", "id=\\\"zones\\\""):
        assert key in page, key


def test_plates_payload_matches_batches():
    """[v0.8.1] Plates 창 데이터: 확정된 판마다 1개, 부품은 판 안에 겹침 없이.
    [v0.8.3] 층 수 = 모델과 같은 최고 높이 / 층 두께 (화면용 서포트는 넣지 않음), 층 출력 시작 = 셋업 끝."""
    import math
    from dashboard import mes_data as M
    res = M.run_ext("Stress", 3, 42, "FCFS")
    v = M.views_payload(res)
    closed = [b for b in res.batches if b.parts and b.closed_time is not None]
    assert [p[0] for p in v["plates"]] == [b.batch_id for b in closed]
    side, layer, sup = v["plateSide"], v["layerMm"], v["supportMm"]
    assert side == math.sqrt(res.cfg.BUILD_PLATE_AREA_MM2) and layer == res.cfg.LAYER_THICKNESS_MM
    for p, b in zip(v["plates"], closed):
        assert p[1] == b.material and p[2] == getattr(b, "printer", None) and len(p[9]) == len(b.parts)
        assert p[7] == max(q[6] for q in p[9]) and p[6] == math.ceil(round(b.max_height / layer, 9))
        if b.print_start is not None:
            assert b.print_start <= p[10] <= b.print_start + b.setup_time + 1e-3 or not res.cfg.PRINTER_UNATTENDED
        boxes = [(q[2], q[3], q[2] + q[4], q[3] + q[5]) for q in p[9]]
        for x0, y0, x1, y1 in boxes:                       # 모델이 확인한 배치라 모두 판 안
            assert x0 is not None and 0 <= x0 and 0 <= y0 and x1 <= side + 1e-6 and y1 <= side + 1e-6
        for i, a in enumerate(boxes):
            for c in boxes[i + 1:]:
                assert a[2] <= c[0] + 1e-6 or c[2] <= a[0] + 1e-6 or a[3] <= c[1] + 1e-6 or c[3] <= a[1] + 1e-6
        for q in p[9]:                                     # 가로 x 세로 = 부품 면적 (회전해도 같음)
            part = next(x for x in b.parts if x.order.order_id == q[0])
            assert abs(q[4] * q[5] - part.area_mm2) < 0.01 * part.area_mm2 and q[1] in v["catalog"]
    for o in v["orders"]:
        assert o[11][0] in v["catalog"] and o[11][1] and o[11][3]


def test_console_plates_window_and_part_shapes():
    """[v0.8.1] Plates 창 · 부품 미리보기 · 프린터 안 출력 판: 콘솔과 3D 페이지에 들어 있고 카탈로그 6종 모양이 모두 있음."""
    from config import parameters as prm
    from dashboard import data, mes_data as M
    from dashboard.mes_console import console_html
    res = M.run_ext("Normal", 1, 42, "FCFS")
    times = data.replay_times_all(120, res.end_time)
    states = data.replay_states(res, times)
    page = console_html(M.console_frames(res, times, states), M.feed_events(res), states, [n for _, n, _ in M.STAGES],
                        [u.name for u in res.units], views=M.views_payload(res))
    for key in ('data-w="plates"', "function platesView", "function drawSlice", "function orderPartPv", "pushBuilds(",
                "makePartViewer", "window.setBuilds", "chambers", "userData.post", "Shapes are illustrative"):
        assert key in page, key
    for kind in prm.PART_CATALOG:
        assert f"  {kind}(w, d, h)" in page, kind
