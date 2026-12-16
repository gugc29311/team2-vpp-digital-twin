# -*- coding: utf-8 -*-
"""
v0.8.3 화면 = 모델: MES 콘솔 화면의 숫자 · 상태가 모델(kpi.py · machine_phases · 이벤트) 과 같은지.
점검 목록 A1–A15 (워밍업, 납기 정의, 리드타임 단위, 끝날 때 출력 중인 판, 바쁨 % 분모, 밤 작업자, 무인 출력,
선반 대기, 프리셋 값, 층 수) 를 하나씩 확인한다.
"""
import json

import pytest

from dashboard import data
from dashboard import mes_data as M
from src.analysis import kpi
from src.logger.state import state_at


@pytest.fixture(scope="module")
def res():
    return M.run_ext("Normal", 2, 42, "FCFS")


@pytest.fixture(scope="module")
def frames(res):
    times = data.replay_times_all(60, res.end_time, start=res.cfg.WARMUP_TIME)
    return times, M.console_frames(res, times)


def test_mes_run_has_warmup(res, frames):
    """A1: MES 실행은 parameters.py 워밍업 뒤를 보여 주고, KPI 는 워밍업 뒤만 센다."""
    times, _ = frames
    assert M.WARMUP_WEEKS == round(res.cfg.WARMUP_TIME / 168) > 0
    assert res.end_time == pytest.approx(res.cfg.WARMUP_TIME + 2 * 168)
    assert times[0] == res.cfg.WARMUP_TIME and kpi.measure_start(res) == res.cfg.WARMUP_TIME
    assert any(o.arrival_time < res.cfg.WARMUP_TIME and (o.completed_time is None or o.completed_time > times[0])
               for o in res.orders)                  # 재생 시작 때 이미 공장 안에 주문이 있음 (빈 공장이 아님)


def test_console_kpis_equal_kpi_page(res, frames):
    """A2 · A3: Status 의 납기 준수율 · 긴급 · 리드타임(근무 h) 마지막 값 = KPIs 화면(kpi.py)."""
    _, fr = frames
    k, last = kpi.kpis(res), fr[-1]["kpi"]
    assert last[1] == pytest.approx(k["on_time_all"])
    assert (last[6] is None and k["on_time_urgent"] != k["on_time_urgent"]) or last[6] == pytest.approx(k["on_time_urgent"])
    assert last[4] == pytest.approx(k["lead_work_h_mean"], abs=0.01)


def test_running_build_at_end_is_running_and_counted():
    """A4 · A5: 실행이 끝날 때 출력 중인 판 = Setup 이 아니라 Running 으로 기록, 프린터 부하율에도 들어감."""
    res = M.run_ext("Normal", 4, 42, "FCFS")
    open_b = [b for b in res.batches if b.print_start is not None and b.print_end is None]
    assert open_b, "이 시드에서는 끝날 때 출력 중인 판이 있어야 함"
    for b in open_b:
        run_at = b.print_start + b.setup_time
        if run_at < res.end_time:
            last = [p for p in res.machine_phases if p[0] == b.printer][-1]
            assert last[1] == "Running" and last[2] == pytest.approx(run_at) and last[3] == res.end_time
    t0, t1 = kpi.measure_start(res), res.end_time
    closed = sum(max(0.0, min(e, t1) - max(s, t0)) for r, s, e, _ in res.log.busy if r == "vpp_printers")
    opened = sum(t1 - max(b.print_start, t0) for b in open_b)
    k = kpi.kpis(res)
    assert k["printer_rho"] == pytest.approx((closed + opened) / kpi._weeks(res) / res.cfg.printer_capacity_h_per_week)


def test_busy_share_equals_tables(res, frames):
    """A6: 장비 벽 바쁨 % (마지막 프레임) = 설비 표(unit_table) · 작업자 표(worker_utilization)."""
    _, fr = frames
    busy = fr[-1]["busy"]
    for row in kpi.unit_table(res):
        assert busy[row["unit"]] == pytest.approx(row["utilization"], abs=1e-3)
    for w, u in kpi.worker_utilization(res).items():
        assert busy[w] == pytest.approx(u, abs=1e-3)


def test_workers_not_busy_off_hours(res):
    """A7: 밤 · 주말에는 작업자 작업 없음 (3D · 평면도), 간트의 사람 막대도 근무시간 안에서만."""
    cal = res.calendar
    night = [t for t in (res.cfg.WARMUP_TIME + h + 0.5 for h in range(0, 336, 3)) if not cal.is_open(t)]
    assert night
    for t in night[:20]:
        assert all(task is None for task in state_at(res, t)["workers"].values())
    for r, segs in M.views_people(res).items():
        for a, b, _ in segs:
            mid = (a + (res.end_time if b is None else b)) / 2
            assert cal.is_open(a) and (b is None or cal.work_hours(a, b) == pytest.approx(b - a, abs=1e-3)), (r, a, b, mid)


def test_unattended_off_printers_wait_at_night():
    """A10: 무인 출력을 끄면 Status 의 프린터도 밤에는 Waiting (3D 의 state_at 과 같음)."""
    res = M.run_ext("Normal", 1, 7, "FCFS", (("PRINTER_UNATTENDED", False),))
    times = data.replay_times_all(60, res.end_time, start=res.cfg.WARMUP_TIME)
    fr = M.console_frames(res, times)
    units = [u.name for u in res.units]
    for t, f in zip(times, fr):
        st = state_at(res, t)["machines"]
        assert f["mach"] == [st[u] for u in units], t


def test_shelf_wait_is_wait_not_move(res, frames):
    """A11: 운반이 끝나 도착 선반에서 기다리는 주문은 '이동' 이 아니라 '대기'."""
    times, fr = frames
    for t, f in zip(times[::12], fr[::12]):
        moving = 0
        last = {}
        for e in res.log.events:
            if e.sim_time > t + 1e-9:
                break
            for oid in filter(None, e.order_id.split(";")):
                last[oid] = e
        for oid, e in last.items():
            o = next(x for x in res.orders if x.order_id == oid)
            if o.completed_time is not None and o.completed_time <= t + 1e-9:
                continue
            if e.process == "Transport" and e.state == "Moving" and M.transport_route(e.event):
                moving += 1
        assert sum(r[2] for r in f["flow"]) == moving


def test_run_page_shows_preset_values():
    """A8: Run 화면 기본값 = 프리셋 값, 프리셋 위에서 parameters.py 값으로 되돌리기도 적용됨."""
    assert M.defaults("Rush Order")["URGENT_PROBABILITY"] == pytest.approx(0.30)
    assert M.defaults("With Limits")["WIP_LIMIT"] == 20
    assert M.defaults("Cross Help")["WORKFORCE_MODE"] == "cross"
    assert M.defaults("Normal") == M.defaults()
    ov = M.changed_overrides({**M.defaults("Rush Order"), "URGENT_PROBABILITY": 0.10}, "Rush Order")
    assert ov == (("URGENT_PROBABILITY", 0.10),)
    assert M.build_config_ext("Rush Order", 1, 42, "FCFS", ov).URGENT_PROBABILITY == pytest.approx(0.10)
    assert M.changed_overrides(M.defaults("With Limits"), "With Limits") == ()


def test_cross_help_applies_in_original_dashboard():
    """A9: 원래 대시보드(작업자 칸 기본값) 에서도 Cross Help 프리셋이 적용됨."""
    cfg = data.build_config("Cross Help", 1, 42, "FCFS", None, data.default_workers())
    assert cfg.WORKFORCE_MODE == "cross" and cfg.WORKER_OVERRIDES
    assert data.build_config("Normal", 1, 42, "FCFS", None, data.default_workers()).WORKFORCE_MODE == "dedicated"


def test_layer_count_and_start_follow_model(res):
    """A14 · A15: 판 층 수 = 모델 층 수, 층은 셋업이 끝난 뒤부터."""
    import math
    v = M.views_payload(res)
    by_id = {b.batch_id: b for b in res.batches}
    for p in v["plates"]:
        b = by_id[p[0]]
        assert p[6] == math.ceil(round(b.max_height / res.cfg.LAYER_THICKNESS_MM, 9))
        if b.print_start is not None:
            assert p[10] == pytest.approx(b.print_start + b.setup_time, abs=1e-3)


def test_report_figures_file():
    """KPIs → Report figures: 시나리오 · 프리셋마다 30회 평균 · CI 가 저장돼 있고 Normal 은 README 결과(67% · 80%) 근처."""
    from src.experiments.report_figures import OUT_PATH
    with open(OUT_PATH, encoding="utf-8") as f:
        figs = json.load(f)["scenarios"]
    assert set(data.SCENARIO_OPTIONS) <= set(figs)
    n = figs["Normal"]
    assert n["reps"] == 30 and n["weeks"] == 100 and figs["Stress"]["weeks"] == 300
    k = n["kpis"]
    assert 0.60 < k["on_time_all"]["mean"] < 0.75 and 0.75 < k["printer_rho"]["mean"] < 0.85
    assert all(v["ci_lo"] <= v["mean"] <= v["ci_hi"] for s in figs.values() for v in s["kpis"].values())


# ---------------------------------------------------------------- B · C: 표시 · 문구 (v0.8.3 에 함께)
@pytest.fixture(scope="module")
def states(res):
    times = data.replay_times_all(30, res.end_time, start=res.cfg.WARMUP_TIME)
    return times, data.replay_states(res, times)


def test_workers_stay_where_model_left_them(res, states):
    """B8: 쉬는 작업자 위치 = 마지막 작업 · 이동의 도착 방 (모델 기록), 소속 방 고정이 아님."""
    from src.validation.locations import worker_tasks
    times, st = states
    wt = worker_tasks(res)
    checked = 0
    for k, t in enumerate(times):
        for w, info in st[k]["workers"].items():
            if info["task"]:
                continue
            past = [r for r in wt if r[0] == w and r[2] is not None and r[2] <= t + 1e-9]
            if past:
                assert info["room"] == data._room_of(past[-1][6]), (w, t)
                checked += 1
    assert checked > 0


def test_amrs_in_3d_payload(res, states):
    """B5: AMR 모드면 3D 에 AMR 이 대수만큼 있고, 운반 중인 프레임이 있다."""
    from dashboard import replay3d
    _, st = states
    pl = replay3d.build_payload(st)
    assert pl["amrs"] == [f"AMR{i + 1}" for i in range(int(res.cfg.AMR_COUNT))]
    assert all(len(f["a"]) == len(pl["amrs"]) for f in pl["frames"])


def test_short_jobs_between_frames_are_reported(res, states):
    """B1: 프레임 사이에 시작 · 끝난 세척 작업은 'done since last frame' 으로 센다 (상태 스냅샷에 안 잡히는 ~10분 로드)."""
    times, st = states
    jobs = data.unit_jobs(res)
    hidden = sum(1 for s, e, _ in jobs["WASH1"] if s > times[0] and not any(s <= t < e for t in times))
    shown = sum(x["done"].get("WASH1", 0) for x in st[1:])
    assert hidden > 0 and shown == hidden


def test_wash_uv_draw_only_their_load(res):
    """B2: 세척 · UV 로드의 부품 = 모델 이벤트의 parts= 목록, 판의 부품 ID 안에 있음."""
    loads = M.load_parts(res)
    plates = {p[0]: {q[9] for q in p[9]} for p in M.plates_payload(res)["plates"]}
    assert loads
    cap = {"W": res.cfg.WASHING_LOAD_CAPACITY, "U": res.cfg.UV_CURING_LOAD_CAPACITY}
    for lid, parts in loads.items():
        plate, kind = lid.split("-")[0], lid.split("-")[1][0]
        assert set(parts) <= plates[plate]
        assert len(parts) <= cap[kind]


def test_operator_flag_not_over_setup(res):
    """B4: 다음 판을 셋업 · 출력 중인 프린터에는 '작업자 필요' 를 띄우지 않음."""
    unload = M.unload_start_times(res)
    for n, st, s, e in res.machine_phases:
        if n.startswith("P") and st in ("Setup", "Running") and e - s > 0.02:
            t = (s + e) / 2
            assert M.printer_operator_status(res, t, unload, states={n: st})[n] == []


def test_plate_running_segments(res):
    """층 진행: 판의 Running 구간 합 = 출력 끝 - 층 출력 시작 (무인 출력 기본값에서는 한 구간)."""
    run = M.plate_running(res)
    for b in res.batches:
        if b.print_end is None or b.print_start is None:
            continue
        tot = sum(e - s for s, e in run[b.batch_id])
        assert tot == pytest.approx(b.print_end - M.layer_start(res, b), abs=0.01)


def test_amr_table_matches_wall(res):
    """AMR 표 'Driving share' (워밍업 뒤) = 장비 벽 바쁨 %."""
    tab = data.amr_frame(res).set_index("AMR")["Driving share (calendar)"]
    wall = M.busy_series(res, [res.end_time], M.views_people(res))
    for a, v in tab.items():
        assert wall[a][-1] == pytest.approx(v, abs=6e-4)


def test_due_soon_uses_working_hours(res, frames):
    """C14: 납기 임박 목록의 마지막 값 = 남은 근무시간."""
    times, fr = frames
    for t, f in zip(times, fr):
        for row in f["watch"]:
            due = next(o.due_date for o in res.orders if o.order_id == row[0])
            want = res.calendar.work_hours(t, due) if due > t else -res.calendar.work_hours(due, t)
            assert row[4] == pytest.approx(want, abs=0.01)


def test_screen_thresholds_are_named_constants():
    """C13: 화면 기준값은 mes_data 상수 한 곳에 (mes_app 에 숫자로 고정하지 않음)."""
    from pathlib import Path
    src = Path(M.__file__).with_name("mes_app.py").read_text(encoding="utf-8")
    assert "target 95%" not in src and "> 40 else" not in src and "good=0.95" not in src
    assert M.ON_TIME_GOOD == 0.95 and M.DUE_SOON_WORK_H == 8.0


def test_extra_printers_use_spare_bays():
    """B7: 프린터 6대여도 모든 프린터가 layout 의 장비 자리에 연결됨 (기본 상자로 겹치지 않음)."""
    from dashboard.replay3d import equipment_payload, load_layout
    units = [f"P{i + 1}" for i in range(6)] + ["WASH1", "UV1"]
    eq = equipment_payload(load_layout(), units)
    linked = {it["simUnit"] for it in eq["items"] if it["unit"] >= 0}
    assert set(units) <= linked


def test_plates_page_numbers_match_schedule_and_kpis(res):
    """Plates 위 칸 기본 = Schedule · KPIs 와 같은 판 (워밍업 뒤 확정): 판 수 · 평균 부품 수가 kpi 와 같음."""
    from pathlib import Path
    k = kpi.kpis(res)
    t0 = kpi.measure_start(res)
    plates = [b for b in res.batches if b.parts and b.closed_time is not None and b.closed_time >= t0]
    bf = M.batches_frame(res)
    sched = bf[bf["_closed"].notna() & (bf["_closed"] >= res.cfg.WARMUP_TIME)]
    assert len(plates) == len(sched) > 0
    assert sum(b.n_parts for b in plates) / len(plates) == pytest.approx(k["mean_batch_size"])
    src = Path(M.__file__).with_name("mes_app.py").read_text(encoding="utf-8")
    assert '"formed in this run"' not in src and "b.closed_time >= t0" in src


def test_3d_completed_counts_after_warmup(res, states):
    """3D 위 'completed' = 워밍업 뒤 출하 수 (Status · KPIs 와 같은 범위)."""
    times, st = states
    t0 = kpi.measure_start(res)
    for t, s in zip(times[::50], st[::50]):
        want = sum(1 for o in res.orders if o.completed_time is not None and t0 < o.completed_time <= t + 1e-9)
        assert s["completed"] == want


def test_moving_worker_not_drawn_at_destination(res, states):
    """이동이 끝나기 전 프레임에는 출발 방에 그림 (도착 방에 먼저 가 있지 않음)."""
    from src.validation.locations import worker_tasks
    times, st = states
    for w, s, e, task, ent, a, b, _ in worker_tasks(res):
        if e is None or a == b or data._room_of(a) == data._room_of(b):
            continue
        for k, t in enumerate(times):
            if s <= t < e:
                assert st[k]["workers"][w]["room"] == data._room_of(a)


def test_amr_bars_not_cut_by_working_hours(res):
    """AMR 은 달력시간으로 움직이므로 간트 막대 = 모델 이동 구간 그대로."""
    ppl = M.views_people(res)
    for amr, s, e, *_ in data.amr_tasks(res):
        if e is not None:
            assert any(abs(a - round(s, 4)) < 1e-3 and b is not None and abs(b - round(e, 4)) < 1e-3
                       for a, b, _ in ppl[amr])


def test_console_runs_with_csv_orders():
    """csv 주문(워밍업 없음)에서도 콘솔 데이터가 만들어짐 (측정 시작 = 0)."""
    from dashboard import replay3d
    from src.model.simulation import VPPSimulation
    cfg = M.build_config_ext("Normal", 1, 11, "FCFS").replace(ORDER_SOURCE="csv")
    r = VPPSimulation(cfg, verbose=False, keep_events=True).run()
    times = data.replay_times_all(60, r.end_time, start=kpi.measure_start(r))
    assert times and replay3d.build_payload(data.replay_states(r, times))["frames"]


def test_run_page_arrival_box_shows_chosen_scenario_rate():
    """Run 화면에서 Stress 를 고르면 꺼진 λ 칸에 Stress λ(10.88) 가 보임 (예전: 지금 실행의 8.25)."""
    import os
    from streamlit.testing.v1 import AppTest
    app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard", "mes_app.py")
    at = AppTest.from_file(app, default_timeout=300)
    at.query_params["page"] = "Run"
    at.run()
    at.selectbox(key="run_scenario").select("Stress").run()
    box = next(n for n in at.number_input if n.key == "run_ORDER_ARRIVAL_RATE_PER_WEEK_Stress_v")
    assert box.value == pytest.approx(10.88)
    assert not at.exception

