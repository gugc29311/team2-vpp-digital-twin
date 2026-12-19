# -*- coding: utf-8 -*-
"""
MES 콘솔 화면(dashboard/mes_app.py)용 데이터 가공 (UI 없음). 기존 dashboard/data.py · src/ 는 고치지 않고 읽기만 한다.

  RUN_SECTIONS / build_config_ext / run_ext   실행 화면: 공정 단계(01~06)별 설정 -> SimConfig.replace 덮어쓰기
  console_frames(res, times)                  현황 화면: 3D Replay 와 같은 시각마다 공정 흐름·KPI·납기 위험·이벤트
  orders_frame / batches_frame / plate_layout / plate_capacity   주문 · 일정 · 플레이트 배치 화면 표
  views_payload(res)                          현황 화면 창(주문 장부 · 일정 · 장비 월, v0.8.0)과 판 · 부품(plates_payload, v0.8.1) 데이터
  compare_table · paired_compare · replicate · report_compare   Compare 화면 (v0.8.4): 두 실행 비교 · 같은 시드 반복 실행 · 보고서 숫자
  export_tables · to_excel · to_csv_zip       결과 내보내기 (v0.8.5): 한 실행의 표 묶음 -> .xlsx · CSV .zip

화면 글자는 모두 영어 (기존 대시보드와 통일).
"""
import math
from bisect import bisect_right
from collections import Counter

import pandas as pd

from dashboard import data
from dashboard.i18n import fmt_time
from src.analysis.event_schema import transport_route
from src.analysis.kpi import measure_start
from src.utils.packing import pack
from src.experiments.scenarios import LIMITS
from src.model.config import SimConfig
from src.model.order_source import scan_hours
from src.model.simulation import VPPSimulation

# ------------------------------------------------------------------ 공정 단계 (01~06)
# (키, 화면 이름, 공정 목록) — 공정 이름은 event_schema.PROCESSES
STAGES = (
    ("plan", "01 Order & plan", ("Order Reception", "Job Assignment", "Batch Formation")),
    ("print", "02 Printing", ("VPP Build",)),
    ("wash", "03 Wash & UV", ("Part Removal", "Washing", "UV Curing")),
    ("finish", "04 Finishing", ("Support Removal", "Surface Treatment")),
    ("inspect", "05 Inspection", ("Inspection",)),
    ("pack", "06 Packing & ship", ("Packaging",)),
)
STAGE_OF = {p: i for i, (_, _, procs) in enumerate(STAGES) for p in procs}

# ------------------------------------------------------------------ 실행 화면 설정 항목
# kind: int / float / bool / select / tri (최소·최빈·최대) / uniform (최소·최대) / const (값 1개) / opt_int (None = 제한 없음)
#       opt_float (None = 시나리오 값). 분포 튜플의 단위("h"/"min"/"s")는 원래 값에서 그대로 유지.
RUN_SECTIONS = (
    ("01 Orders", "Order arrivals, part mix and due dates", (
        dict(key="ORDER_ARRIVAL_RATE_PER_WEEK", label="Arrival rate λ (orders/week)", kind="opt_float", min=1.0,
             help="Leave unticked to use the scenario's rate"),
        dict(key="ORDER_QUANTITY", label="Parts per order (fixed)", kind="const", min=1.0,
             help="Each order splits into this many parts. Arrival rate λ is orders per week, so more parts per order "
                  "at the same λ = a busier factory (scenarios.with_order_quantity lowers λ to keep the part rate)"),
        dict(key="URGENT_PROBABILITY", label="Urgent order share", kind="float", min=0.0, max=1.0, step=0.01),
        dict(key="PART_CATALOG", label="Part mix (share of orders by part type)", kind="shares",
             help="Part sizes per type are fixed in config/parameters.py (PART_CATALOG); here you change the mix"),
        dict(key="DUE_DATE_SLACK_NORMAL", label="Due-date slack, normal (business h, Mon–Fri 9–18)", kind="tri", min=0.0),
        dict(key="DUE_DATE_SLACK_URGENT", label="Due-date slack, urgent (business h, Mon–Fri 9–18)", kind="tri", min=0.0),
    )),
    ("02 Production planning", "Job assignment and build-plate (batch) forming", (
        dict(key="JOB_ASSIGNMENT_WORKER_COUNT", label="Job assignment workers", kind="int", min=1, max=20),
        dict(key="JOB_ASSIGNMENT_TIME", label="Job assignment time per order", kind="tri", min=0.0),
        dict(key="BUILD_PLATE_AREA_MM2", label="Build plate area (mm²)", kind="int", min=1000, step=1000),
        dict(key="BATCH_FILL_RATIO", label="Close batch at plate fill ratio (S)", kind="float", min=0.05, max=1.0, step=0.05),
        dict(key="BATCH_MAX_WAIT_TIME", label="Close batch after max wait (T, working h)", kind="const", min=0.0),
        dict(key="PLATE_PART_GAP_MM", label="Check parts physically fit — gap between parts (mm)", kind="opt_float",
             min=0.0, start=5.0, help="Unticked = area-only rule (old model)"),
        dict(key="WIP_LIMIT", label="WIP limit (orders on the floor)", kind="opt_int", min=1, start=LIMITS["WIP_LIMIT"]),
    )),
    ("03 Printing", "VPP printers and build time = setup + layers × recoat + laser scan of the parts", (
        dict(key="VPP_PRINTER_COUNT", label="VPP printers", kind="int", min=1, max=20,
             help="Printer load ρ = busy hours ÷ measured capacity, scaled to the printer count"),
        dict(key="BUILD_SETUP_TIME", label="Build setup time", kind="const", min=0.0),
        dict(key="LAYER_THICKNESS_MM", label="Layer thickness (mm)", kind="float", min=0.01, max=1.0, step=0.01),
        dict(key="RECOAT_TIME_PER_LAYER", label="Recoat time per layer", kind="const", min=0.0),
        dict(key="SCAN_SPEED_MM_S", label="Laser scan speed (mm/s)", kind="int", min=100, max=20000, step=100,
             help="Fill-scan speed. Slower = longer build (scan time grows with the part area on the plate)"),
        dict(key="PRINTER_UNATTENDED", label="Unattended printing at night / weekends", kind="bool"),
        dict(key="SPARE_BUILD_PLATFORMS", label="Spare build platforms", kind="opt_int", min=0, start=1),
    )),
    ("04 Post-processing", "Part removal, washing, UV curing, support removal, surface treatment", (
        dict(key="POST_PROCESS_WORKER_COUNT", label="Post-process workers", kind="int", min=1, max=20),
        dict(key="WASHING_MACHINE_COUNT", label="Washers", kind="int", min=1, max=10),
        dict(key="WASHING_LOAD_CAPACITY", label="Washer load (parts)", kind="int", min=1, max=200),
        dict(key="WASHING_TIME", label="Washing time per load", kind="tri", min=0.0),
        dict(key="UV_CURING_MACHINE_COUNT", label="UV curers", kind="int", min=1, max=10),
        dict(key="UV_CURING_LOAD_CAPACITY", label="UV load (parts)", kind="int", min=1, max=200),
        dict(key="UV_CURING_TIME", label="UV curing time per load", kind="tri", min=0.0),
        dict(key="SUPPORT_REMOVAL_TIME", label="Support removal time per part", kind="tri", min=0.0),
        dict(key="SURFACE_TREATMENT_TIME", label="Surface treatment time per part", kind="tri", min=0.0),
        dict(key="WASH_BUFFER_PARTS", label="Washer shelf (parts)", kind="opt_int", min=1, start=LIMITS["WASH_BUFFER_PARTS"]),
        dict(key="UV_BUFFER_PARTS", label="UV shelf (parts)", kind="opt_int", min=1, start=LIMITS["UV_BUFFER_PARTS"]),
    )),
    ("05 Inspection", "100% inspection, defects are scrapped and reprinted", (
        dict(key="QUALITY_INSPECTOR_COUNT", label="Quality inspectors", kind="int", min=1, max=20),
        dict(key="INSPECTION_TIME", label="Inspection time per part", kind="tri", min=0.0),
        dict(key="INSPECTION_FAILURE_RATE", label="Inspection failure rate", kind="float", min=0.0, max=0.99, step=0.01),
        dict(key="REWORK_ENABLED", label="Reprint failed parts", kind="bool"),
    )),
    ("06 Packing & shipping", "Packing of good parts (inspectors pack when there is no packer)", (
        dict(key="PACKER_COUNT", label="Packers (0 = inspectors pack)", kind="int", min=0, max=20),
        dict(key="PACKAGING_TIME", label="Packaging time per part", kind="tri", min=0.0),
    )),
    ("C Workforce & transport", "How work is assigned and how parts move between rooms", (
        dict(key="WORKFORCE_MODE", label="Work assignment", kind="select", options=data.WORKFORCE_MODES),
        dict(key="TRANSPORT_MODE", label="Transport", kind="select", options=("amr", "worker")),
        dict(key="AMR_COUNT", label="AMRs", kind="int", min=1, max=10),
        dict(key="AMR_BATTERY_ACTIVE_H", label="AMR battery (active hours per full charge)", kind="opt_float", min=0.1,
             start=8.0, step=0.5, help="Unticked = no battery model (AMRs never charge). Assumed values, to confirm"),
        dict(key="AMR_CHARGE_BELOW", label="AMR goes to charge below (battery share)", kind="float", min=0.0, max=0.9,
             step=0.05, help="Only used when the battery model is on"),
        dict(key="AMR_FULL_CHARGE_H", label="AMR full charge time (h, empty → full)", kind="float", min=0.1, max=48.0,
             step=0.5, help="Only used when the battery model is on. Partial charges take proportionally less"),
        dict(key="AMR_CHARGER", label="AMR charger location (room door)", kind="select",
             options=tuple(SimConfig.from_parameters().ROOM_DOOR_X_M),
             help="Only used when the battery model is on. The 3D view draws the charging pad in front of this door"),
        dict(key="AMR_PRECHECK_BATTERY", label="AMR charges before a trip it cannot finish", kind="bool",
             help="Needs the battery model. Off = AMR decides only after finishing a trip"),
        dict(key="CORRIDOR_LANE_CAPACITY", label="Corridor: movers per 2.5 m cell per direction", kind="opt_int", min=1,
             start=1, help="Unticked = no corridor congestion. Workers walking empty-handed and AMRs share the cells; "
                           "a mover cannot overtake the one ahead"),
        dict(key="CORRIDOR_WORKER_CARRY", label="Corridor cells also apply to workers carrying parts", kind="bool",
             help="Needs corridor congestion on. Only matters when transport is by worker"),
        dict(key="WALK_SPEED_M_S", label="Walking speed (m/s)", kind="float", min=0.1, max=3.0, step=0.1),
    )),
    ("C Failures", "Breakdowns and preventive maintenance", (
        dict(key="BREAKDOWN_ENABLED", label="Breakdowns and PM on", kind="bool"),
        dict(key="MAINTENANCE_WORKER_COUNT", label="Maintenance technicians (0 = repairs need no person)", kind="int",
             min=0, max=10),
    )),
)
RUN_KEYS = tuple(p["key"] for _, _, items in RUN_SECTIONS for p in items)


def defaults(scenario=None):
    """
    실행 화면 각 항목의 기본값. scenario 생략 = config/parameters.py,
    [v0.8.3] 프리셋(Rush Order · With Limits · Recommended · Cross Help)이면 그 프리셋을 얹은 값 — 예전에는 프리셋을 골라도
    parameters.py 값(예: 긴급 비율 0.10)을 보여 주고 실제로는 0.30 으로 돌았다.
    """
    v = (SimConfig.from_parameters() if scenario is None else data.build_config(scenario, 1, 0, "FCFS")).values
    return {k: v[k] for k in RUN_KEYS}


def dist_unit(value):
    """('tri', 2, 5, 12, 'min') -> 'min'. 단위가 없으면 ''."""
    return value[-1] if isinstance(value, tuple) and value and isinstance(value[-1], str) and len(value) > 2 else ""


def dist_numbers(value):
    """분포 튜플의 숫자 부분. ('tri', 2, 5, 12, 'min') -> [2, 5, 12]."""
    return [x for x in value[1:] if not isinstance(x, str)]


def make_dist(kind, numbers, unit):
    """편집한 숫자 -> 분포 튜플 (원래 단위 유지). tri 는 최소 <= 최빈 <= 최대로 정렬."""
    nums = [float(x) for x in numbers]
    if kind == "tri":
        nums = sorted(nums)
    elif kind == "uniform":
        nums = sorted(nums)
    name = {"tri": "tri", "uniform": "uniform", "const": "const"}[kind]
    if kind == "const" and len(nums) != 1:
        raise ValueError("const needs one value")
    return (name, *nums, unit) if unit else (name, *nums)


def changed_overrides(values, scenario=None):
    """화면 입력 {키: 값} -> 그 시나리오 · 프리셋의 기본값과 다른 것만 (키 순서 고정 튜플 — 캐시 키로 사용).
    [v0.8.3] 프리셋 값과 비교하므로 프리셋 위에서 parameters.py 값으로 되돌리는 것도 덮어쓰기로 남는다."""
    base = defaults(scenario)
    return tuple((k, values[k]) for k in RUN_KEYS if k in values and values[k] != base[k])


# [v0.8.3] MES 콘솔은 워밍업 뒤의 공장을 보여 준다 (보고서 · main.py 와 같은 parameters.py WARMUP_TIME).
#   예전(워밍업 0)에는 빈 공장에서 시작해 1주 실행의 납기 100% · 부하율 34% 처럼 보고서(67% · 80%)와 다른 숫자가 나왔다.
WARMUP_WEEKS = int(round(SimConfig.from_parameters().WARMUP_TIME / 168))


def build_config_ext(scenario, weeks, seed, rule, overrides=()):
    """기존 data.build_config (시나리오·기간·시드·규칙, 워밍업 WARMUP_WEEKS) 위에 실행 화면의 덮어쓰기를 얹음."""
    cfg = data.build_config(scenario, weeks, seed, rule, warmup_weeks=WARMUP_WEEKS)
    return cfg.replace(**dict(overrides)) if overrides else cfg


def run_ext(scenario, weeks, seed, rule, overrides=()):
    return VPPSimulation(build_config_ext(scenario, weeks, seed, rule, overrides),
                         verbose=False, keep_events=True).run()


def open_windows(cal, s, e, open_end=False):
    """[s, e] 를 근무 구간 조각 [(a, b), ...] 으로 (근무시간 밖은 뺌). open_end 면 마지막 조각의 끝 = None (진행 중)."""
    out, cur = [], s
    while cur < e - 1e-9:
        if cal.is_open(cur):
            nxt = min(e, cur + cal.left_in_window(cur))
            out.append([cur, nxt])
        else:
            nxt = min(e, cur + cal.until_open(cur))
        if nxt <= cur:
            break
        cur = nxt
    if open_end and out and out[-1][1] >= e - 1e-9:
        out[-1][1] = None
    return out or [[s, None if open_end else e]]


def _cum_share(segs, times, t0, measure):
    """segs = [(시작, 끝)] (시각 순) -> times 마다 [t0, t] 점유 합 (measure(a, b) 로 잰 시간). 겹치지 않는 구간 가정."""
    segs = sorted((max(a, t0), b) for a, b in segs if b > t0)
    out, done, k = [], 0.0, 0
    for t in times:
        while k < len(segs) and segs[k][1] <= t:
            done += measure(*segs[k])
            k += 1
        part = measure(segs[k][0], t) if k < len(segs) and segs[k][0] < t else 0.0
        out.append(done + part)
    return out


def busy_series(res, times, people=None):
    """
    [v0.8.3] 프레임마다 설비 · 사람 바쁨 비율 (측정 시작 ~ t). KPIs · Equipment 표와 같은 정의:
      설비 = (Running + Setup) / 가용시간 (무인운전 프린터 = 달력시간, 그 외 = 근무시간)  [kpi.unit_table]
      작업자 = 개인 점유 근무시간 / 근무시간  [kpi.worker_utilization]
      AMR = 운반 구간 / 달력시간 (Equipment 화면 AMR 표 'Driving share (calendar)')
    예전 장비 벽은 설비 · 사람 모두 0 시부터 달력시간으로 나눠 표와 달랐다 (세척기 0.5% vs 2.1%).
    """
    cfg, cal, t0 = res.cfg, res.calendar, measure_start(res)
    cal_h = lambda a, b: max(0.0, b - a)
    work_h = lambda a, b: cal.work_hours(a, b) if b > a else 0.0
    out = {}
    for u in res.units:
        segs = [(a, b) for n, st, a, b in res.machine_phases if n == u.name and st in ("Running", "Setup")]
        by_cal = u.kind == "printer" and (not cfg.USE_WORK_CALENDAR or cfg.PRINTER_UNATTENDED)
        m = cal_h if by_cal else work_h
        busy = _cum_share(segs, times, t0, m)
        out[u.name] = [round(b / m(t0, t), 4) if m(t0, t) > 0 else None for b, t in zip(busy, times)]
    avail_w = [work_h(t0, t) for t in times]
    for w in {w for ids in res.workers.values() for w in ids}:
        segs = [(a, b) for w2, _, a, b, _ in res.log.person_busy if w2 == w]
        busy = _cum_share(segs, times, t0, work_h)
        out[w] = [round(b / av, 4) if av > 0 else None for b, av in zip(busy, avail_w)]
    for r, segs in (people or {}).items():
        if r in out:
            continue
        busy = _cum_share([(a, res.end_time if b is None else b) for a, b, _ in segs], times, t0, cal_h)
        out[r] = [round(b / (t - t0), 4) if t > t0 else None for b, t in zip(busy, times)]
    return out


def pauses_off_hours(cfg, unit_name):
    """근무시간 밖에 멈추는 설비인지 (simulation._pauses_off_hours 와 같은 규칙): 세척 · UV, 무인운전이 아닌 프린터."""
    printer = data._unit_process(unit_name)[0] == "VPP Build"
    return bool(cfg.USE_WORK_CALENDAR) and (not printer or not cfg.PRINTER_UNATTENDED)


# ------------------------------------------------------------------ 현황 화면 (3D Replay 와 같은 시각)
FEED_LIMIT = 14          # 프레임마다 보여 줄 최근 이벤트 수
WATCH_LIMIT = 8          # 납기 위험 목록 길이
QUEUE_ALERT = 10         # 단계 대기 주문이 이 수 이상이면 알람 (현황 화면 알람 패널 · 공정 흐름 주황) [v0.8.0]

# [v0.8.3] 화면 기준값 — 색 · 경고에만 쓰는 화면용 값. 모델 입력도 보고서 값도 아님 (회사 목표가 나오면 여기만 바꿈)
ON_TIME_GOOD = 0.95          # 납기 준수율 초록 기준 (= 화면 목표)
ON_TIME_WARN = 0.85          # 이 밑이면 빨강
UNLOAD_WAIT_WARN_H = 40.0    # 꺼내기 대기 합 h/주 경고
DUE_SOON_WORK_H = 8.0        # 납기까지 남은 '근무시간' 이 이보다 적으면 'soon' (납기는 근무시간 기준)

_STATE_COL = {"Processing": 0, "Waiting": 1, "Failed": 1, "Moving": 2}


def _feed_text(e, orders):
    """이벤트 -> (분류, 영어 문장) — 현황 화면 이벤트 피드에 띄울 것만. 나머지는 None."""
    ev, ent = e.event, e.entity_id
    if ev == "ORDER_RECEIVED":
        o = orders.get(ent)
        if o is not None and o.is_urgent:
            return "urgent", f"Urgent order {ent} received (due {fmt_time(o.due_date)})"
        return None
    if ev == "ORDER_COMPLETED":
        o = orders.get(ent)
        late = o is not None and o.completed_time is not None and o.completed_time > o.due_date + 1e-9
        return ("late", f"Order {ent} shipped LATE") if late else ("done", f"Order {ent} shipped")
    if ev == "BATCH_CLOSED":
        n = sum(1 for x in e.order_id.split(";") if x)
        return "plan", f"Plate {ent} closed ({n} orders)"
    if ev == "VPP_BUILD_START":
        return "print", f"{e.resource} started printing {ent}"
    if ev == "VPP_BUILD_END":
        return "print", f"{e.resource} finished {ent}"
    if ev == "AMR_CHARGE_START":                        # [v0.9.1] 클릭하면 충전 시작 시각으로 이동
        try:
            lvl = f" (battery {float((e.detail or '').split('battery=')[1].split()[0]):.0%})"
        except (IndexError, ValueError):
            lvl = ""
        return "pm", f"{e.resource} charging started{lvl}"
    if ev == "INSPECTION_FAILED":
        return "fail", f"Part {ent} failed inspection → reprint"
    if e.entity_type == "MACHINE":
        if ev == "DOWN_START":
            return "down", f"{ent} breakdown"
        if ev == "DOWN_END":
            return "done", f"{ent} repaired"
        if ev == "MAINTENANCE_START":
            return "pm", f"{ent} preventive maintenance"
        if ev == "CLEANING_START":
            return "pm", f"{ent} washing-liquid change"
    return None


def feed_events(res):
    """이벤트 피드 전체 [(t, 분류, 문장)] — 시각 순."""
    orders = {o.order_id: o for o in res.orders}
    out = []
    for e in res.log.events:
        item = _feed_text(e, orders)
        if item:
            out.append((round(e.sim_time, 4), *item))
    return out


def console_frames(res, times, states=None):
    """
    times (3D Replay 프레임 시각과 같게) 마다 현황 화면 데이터.
      flow  : 단계별 [처리 중, 대기, 이동 중] 주문 수 (state_at 과 같은 규칙: 주문의 마지막 이벤트 기준.
              이동은 도착 공정의 단계로 셈)
      kpi   : [완료, 납기 준수율, 미완료 주문(공장 안 전체), 그중 납기 지남, 평균 리드타임(근무 h), 최근 24h 출하,
               긴급 납기 준수율(없으면 None), 납기 지난 긴급] (뒤 2개 v0.8.0)
              [v0.8.3] 납기 준수율 · 리드타임은 kpi.py 와 같은 정의: 측정 시작(워밍업 끝) 이후 접수한 주문만,
              t 까지 끝난 주문 + 끝나지 않았는데 납기가 지난 주문(= 지연)을 분모로, 리드타임은 근무시간.
              미완료 · 납기 지남 · 납기 위험 목록은 공장 안 주문 전체 (워밍업 중 접수분 포함)
      mach  : 설비별 상태 (장비 상태 6종 + Blocked)
      watch : 납기 위험 주문 [주문, 긴급, 납기까지 남은 h(음수 = 지남), 단계 이름]
      feed  : feed_events 목록에서 t 이전 마지막 번호 (+1)
      op    : 설비별 '작업자 필요' 이유 목록 (프린터만, printer_operator_status) [2026-12-14]
      rooms : 방별 작업자 [바쁨, 한가] 수 (2D 평면도용, 3D 와 같은 state_at 규칙) — states 를 주면 채움
    """
    orders = {o.order_id: o for o in res.orders}
    by_arrival = sorted(res.orders, key=lambda o: o.arrival_time)
    arrivals = [o.arrival_time for o in by_arrival]
    done = sorted(((o.completed_time, o) for o in res.orders if o.completed_time is not None), key=lambda x: x[0])
    done_t = [t for t, _ in done]
    t_meas = measure_start(res)                     # [v0.8.3] KPI 측정 시작 (kpi.py 와 같음)
    measured = [o for o in by_arrival if o.arrival_time >= t_meas]
    meas_arr = [o.arrival_time for o in measured]
    lead_wh = {o.order_id: res.calendar.work_hours(o.arrival_time, o.completed_time)
               for o in measured if o.completed_time is not None}
    feed_t = [f[0] for f in feed_events(res)]
    units = [u.name for u in res.units]
    machines = dict.fromkeys(units, "Idle")
    where = {}                          # 주문 -> (단계 번호, 열 번호)  열: 0 처리 / 1 대기 / 2 이동
    events = res.log.events
    k, n_ev = 0, len(events)
    eps = 1e-9
    frames = []
    cal = res.calendar
    unload = unload_start_times(res)
    busy = busy_series(res, times, views_people(res))         # [v0.8.3] 장비 벽 바쁨 % (표와 같은 정의)
    for t in times:
        while k < n_ev and events[k].sim_time <= t + eps:
            e = events[k]
            k += 1
            if e.entity_type == "MACHINE":
                machines[e.entity_id] = e.state
                continue
            for oid in filter(None, e.order_id.split(";")):
                if e.state in ("Done", "Scrapped"):
                    where.pop(oid, None)
                    continue
                if e.process == "Transport":
                    route = transport_route(e.event)
                    if route is None:                       # 작업자 빈손 이동 등 — 주문 위치 그대로
                        continue
                    # [v0.8.3] 운반 중(Moving)만 이동, 운반이 끝나 도착 선반에 놓인 것(Waiting)은 대기 (3D 와 같은 규칙)
                    where[oid] = (STAGE_OF[route[1]], 2 if e.state == "Moving" else 1)
                elif e.process in STAGE_OF:
                    where[oid] = (STAGE_OF[e.process], _STATE_COL.get(e.state, 1))
        flow = [[0, 0, 0] for _ in STAGES]
        for oid, (si, col) in where.items():
            o = orders.get(oid)
            if o is not None and o.completed_time is not None and o.completed_time <= t + eps:
                continue
            flow[si][col] += 1
        # KPI (t 까지)
        nd = bisect_right(done_t, t + eps)
        na = bisect_right(arrivals, t + eps)
        open_orders = [o for o in by_arrival[:na] if o.completed_time is None or o.completed_time > t + eps]
        late_open = sum(o.due_date < t - eps for o in open_orders)
        last24 = nd - bisect_right(done_t, t - 24 + eps)
        late_open_u = sum(o.is_urgent and o.due_date < t - eps for o in open_orders)
        # 납기 준수율 · 리드타임: 측정 구간 주문만, kpi.on_time 과 같은 정의 [v0.8.3]
        nm = bisect_right(meas_arr, t + eps)
        fin = [o for o in measured[:nm] if o.completed_time is not None and o.completed_time <= t + eps]
        late_m = [o for o in measured[:nm] if (o.completed_time is None or o.completed_time > t + eps)
                  and o.due_date < t - eps]

        def rate(fin_, late_):
            n = len(fin_) + len(late_)
            return sum(o.completed_time <= o.due_date + eps for o in fin_) / n if n else None
        lead = sum(lead_wh[o.order_id] for o in fin) / len(fin) if fin else None
        kpi = [nd, rate(fin, late_m), len(open_orders), late_open,
               round(lead, 2) if lead is not None else None, last24,
               rate([o for o in fin if o.is_urgent], [o for o in late_m if o.is_urgent]), late_open_u]
        watch = sorted(open_orders, key=lambda o: o.due_date)[:WATCH_LIMIT]
        watch_rows = [[o.order_id, 1 if o.is_urgent else 0, round(o.due_date - t, 2),
                       STAGES[where[o.order_id][0]][1][3:] if o.order_id in where else "Received",
                       round(cal.work_hours(t, o.due_date) if o.due_date > t else -cal.work_hours(o.due_date, t), 2)]
                      for o in watch]                   # [v0.8.3] 끝 = 남은 근무시간 (납기 지남이면 음수)
        mach = []
        for u in units:
            st = machines[u]
            if st in ("Running", "Setup") and pauses_off_hours(res.cfg, u) and not cal.is_open(t):
                st = "Waiting"                  # state_at 과 같은 규칙: 근무시간 밖 세척·UV (· 무인운전이 아닌 프린터) 는 멈춤
            mach.append(st)
        ops = printer_operator_status(res, t, unload, states=dict(zip(units, mach)))
        fr = {"t": round(t, 6), "label": fmt_time(t), "flow": flow, "kpi": kpi, "mach": mach,
              "watch": watch_rows, "feed": bisect_right(feed_t, t + eps), "op": [ops.get(u, []) for u in units],
              "busy": {r: v[len(frames)] for r, v in busy.items()}}
        if states is not None:
            st = states[len(frames)]
            occ = {}
            for w in st["workers"].values():
                c = occ.setdefault(w["room"], [0, 0])
                c[0 if w.get("task") else 1] += 1
            fr["rooms"] = {r: [v["processing"], v["waiting"], *occ.get(r, [0, 0])] for r, v in st["rooms"].items()}
        frames.append(fr)
    return frames


# ------------------------------------------------------------------ 주문 화면
def _order_batches(res):
    """주문 -> 들어간 배치·프린터 목록 (재출력 포함, 순서대로)."""
    out = {}
    for b in res.batches:
        for p in b.parts:
            ent = out.setdefault(p.order.order_id, [])
            if b.batch_id not in [x[0] for x in ent]:
                ent.append((b.batch_id, b.printer or "-"))
    return out


def order_status(o, t_end):
    if o.completed_time is not None:
        return "Shipped on time" if o.completed_time <= o.due_date + 1e-9 else "Shipped late"
    return "Late (open)" if o.due_date < t_end else "In progress"


def orders_frame(res):
    """주문 표. _measured = 측정 구간(워밍업 뒤) 접수 — KPI 와 같은 주문 [v0.8.3]."""
    ob = _order_batches(res)
    t_meas = measure_start(res)
    rows = []
    for o in res.orders:
        bs = ob.get(o.order_id, [])
        rows.append({
            "Order": o.order_id, "Priority": o.priority.title(), "Status": order_status(o, res.end_time),
            "Stage now": o.current_process or "-", "Arrived": fmt_time(o.arrival_time), "Due": fmt_time(o.due_date),
            "Shipped": fmt_time(o.completed_time) if o.completed_time is not None else "",
            # [v0.8.3] 리드타임은 보고서 기준 근무시간, 달력 시간은 보조
            "Lead time (working h)": (round(res.calendar.work_hours(o.arrival_time, o.completed_time), 2)
                                      if o.completed_time is not None else None),
            "Lead time (calendar h)": round(o.completed_time - o.arrival_time, 2) if o.completed_time is not None else None,
            "Slack at finish (h)": round(o.due_date - o.completed_time, 2) if o.completed_time is not None else None,
            "Qty": o.quantity, "Reprints": o.reworks,
            "Part type": part_name(res.cfg, o.product_id),
            "Size (mm)": (f"{o.width_mm:.0f} × {o.depth_mm:.0f} × {o.height_mm:.0f}"
                          if getattr(o, "width_mm", None) else
                          (f"{math.sqrt(o.area_mm2):.0f} × {math.sqrt(o.area_mm2):.0f} × {o.height_mm:.0f}"
                           if o.area_mm2 and o.height_mm else "")),
            "Area (mm²)": round(o.area_mm2, 0) if o.area_mm2 else None,
            "Plates": " ".join(b for b, _ in bs), "Printer": " ".join(dict.fromkeys(p for _, p in bs)),
            "_arrival": o.arrival_time, "_due": o.due_date, "_measured": o.arrival_time >= t_meas,
        })
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 일정 화면
def batches_frame(res):
    plate = res.cfg.BUILD_PLATE_AREA_MM2
    rows = []
    for b in res.batches:
        orders = list(dict.fromkeys(p.order.order_id for p in b.parts))
        rows.append({
            "Plate": b.batch_id, "Printer": b.printer or "-", "Parts": b.n_parts, "Orders": len(orders),
            "Urgent parts": sum(p.order.is_urgent for p in b.parts),
            "Reprints": sum(p.gen > 0 for p in b.parts),
            "Fill": (b.total_area / plate) if plate else None,
            "Max height (mm)": round(b.max_height, 1) if b.max_height else None,
            "Part types": ", ".join(f"{n}× {k}" for k, n in
                                    sorted(Counter(p.order.product_id for p in b.parts).items(), key=lambda x: -x[1])),
            "Closed by": {"AREA": "Fill ratio", "TIME": "Max wait", "OVERFLOW": "Next part didn't fit",
                          "PARTS": "Part count"}.get(b.trigger, "Open"),
            "Opened": fmt_time(b.created_time), "Closed": fmt_time(b.closed_time) if b.closed_time is not None else "",
            "Print start": fmt_time(b.print_start) if b.print_start is not None else "",
            "Print end": fmt_time(b.print_end) if b.print_end is not None else "",
            "Build time (h)": round(b.build_time, 2) if b.build_time else None,
            "Earliest due": fmt_time(b.earliest_due) if b.parts else "",
            "_start": b.print_start, "_end": b.print_end, "_closed": b.closed_time,
        })
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 플레이트 배치 화면
def plate_side_mm(cfg):
    """정사각 빌드 플레이트 한 변 [mm] (모델은 면적만 씀 — 화면용으로 정사각 가정)."""
    return math.sqrt(cfg.BUILD_PLATE_AREA_MM2) if cfg.BUILD_PLATE_AREA_MM2 else None


def _footprint(item):
    """(가로, 세로) [mm]: 카탈로그 부품은 실제 가로·세로, 예전 부품은 면적이 같은 정사각형."""
    pid, area, height, urgent, rework = item[:5]
    if len(item) > 6 and item[5] and item[6]:
        return float(item[5]), float(item[6])
    s = math.sqrt(area) if area else 10.0
    return s, s


def plate_layout(parts, side, gap=None, fallback=(2.0, 1.0, 0.5)):
    """
    부품을 한 변 side 인 정사각 플레이트에 배치한 그림 좌표.
    모델과 같은 배치 계산(src/utils/packing.py: Skyline, 큰 것부터, 90° 회전 허용)을 써서
    PLATE_PART_GAP_MM 이 켜진 실행이면 모델이 확인한 배치와 같은 그림이 나온다 (모든 부품이 판 안).
    카탈로그 부품 = 실제 바닥 가로×세로 직사각형, 예전 부품 = 면적이 같은 정사각형.
    gap 이 None (예전 모델: 면적만 확인)이면 2 / 1 / 0.5 mm 간격으로 차례로 시도.
    parts: [(부품 ID, 면적 mm², 높이 mm, 긴급, 재출력[, 가로, 세로])]
      -> ([{id, x, y, w, d, s, h, urgent, rework, placed}], 쓴 간격)
    """
    dims = [_footprint(it) for it in parts]
    out, used = [], gap
    for g in ((gap,) if gap is not None else fallback):
        used = g
        placed = pack(dims, side, g)
        out = []
        for it, (pw, pd), pl in zip(parts, dims, placed):
            rec = {"id": it[0], "s": math.sqrt(pw * pd), "w": pw, "d": pd, "h": it[2], "urgent": it[3],
                   "rework": it[4], "placed": pl is not None, "x": None, "y": None}
            if pl is not None:
                rec["x"], rec["y"], rec["w"], rec["d"] = pl
            out.append(rec)
        if all(r["placed"] for r in out):
            break
    return out, used


def batch_parts(b):
    return [(p.part_id, p.area_mm2, p.height_mm, p.order.is_urgent, p.gen > 0,
             getattr(p.order, "width_mm", None), getattr(p.order, "depth_mm", None)) for p in b.parts]


def dist_mean_hours(value):
    """분포 정의 -> 평균 [h] (const/tri/uniform/exp). 단위 없는 값은 None."""
    unit = dist_unit(value)
    if not unit:
        return None
    nums = dist_numbers(value)
    kind = value[0]
    mean = {"const": lambda v: v[0], "tri": lambda v: sum(v) / 3, "uniform": lambda v: sum(v) / 2,
            "exp": lambda v: v[0]}[kind](nums)
    return mean * {"h": 1.0, "min": 1 / 60, "s": 1 / 3600}[unit]


def build_time_estimate(cfg, max_height_mm, parts=()):
    """
    출력시간 [h] (분포는 평균값) -> (총, 셋업, 층수, 층당 평균 [h]).
      height 모드: 셋업 + ceil(최대 높이 / 레이어 두께) x 레이어당 시간
      scan 모드  : 셋업 + 층수 x 리코팅 + 레이저 스캔 (parts = [(바닥 면적 mm², 높이 mm)]) [v0.7.0]
    """
    setup = dist_mean_hours(cfg.BUILD_SETUP_TIME) or 0.0
    layers = math.ceil(max_height_mm / cfg.LAYER_THICKNESS_MM - 1e-9) if max_height_mm else 0
    if cfg.VPP_BUILD_TIME_MODE == "scan":
        scan = scan_hours(list(parts), cfg)
        per_layer = (dist_mean_hours(cfg.RECOAT_TIME_PER_LAYER) or 0.0) + (scan / layers if layers else 0.0)
    else:
        per_layer = dist_mean_hours(cfg.TIME_PER_LAYER) or 0.0
    return setup + layers * per_layer, setup, layers, per_layer


def plate_capacity(cfg, width_mm, depth_mm, height_mm, gap=None):
    """
    같은 부품만 올릴 때 플레이트 1장 기준 (VPP 모델 규칙으로):
      grid     : 격자로 실제 놓을 수 있는 개수 (간격 gap, 회전 중 더 많은 쪽)
      by_rule  : 모델 배치 규칙 (면적 합이 플레이트 x 채움률 S 에 도달하면 확정) 으로 묶이는 개수
      build_h  : 한 장 출력시간 [h] (셋업 + 층수 × 리코팅 + 레이저 스캔. [v0.8.3] 스캔은 부품 면적에 비례하므로 개수에 따라 늘어남)
    """
    side = plate_side_mm(cfg)
    if not side:
        return None
    gap = gap if gap is not None else (cfg.PLATE_PART_GAP_MM if cfg.PLATE_PART_GAP_MM is not None else 2.0)

    def fit(w, d):
        return max(0, int((side - gap) // (w + gap))) * max(0, int((side - gap) // (d + gap)))

    grid = max(fit(width_mm, depth_mm), fit(depth_mm, width_mm))
    area = width_mm * depth_mm
    fill = cfg.BATCH_FILL_RATIO
    by_rule = math.ceil(fill * cfg.BUILD_PLATE_AREA_MM2 / area - 1e-9) if fill else grid
    n = min(grid, by_rule) if grid else 0
    build_h, setup, layers, per_layer = build_time_estimate(cfg, height_mm, [(area, height_mm)] * max(n, 1))
    return {"side": side, "grid": grid, "by_rule": by_rule, "per_plate": n, "build_h": build_h, "setup_h": setup,
            "layers": layers, "per_layer_s": per_layer * 3600, "per_part_h": build_h / n if n else None,
            "fill_at_n": n * area / cfg.BUILD_PLATE_AREA_MM2 if n else 0.0, "gap": gap}


# ------------------------------------------------------------------ 부품 카탈로그 (2026-12-14)
def part_name(cfg, product_id):
    cat = cfg.PART_CATALOG or {}
    return cat[product_id]["name"] if product_id in cat else ("Small part (old assumption)"
                                                              if product_id == "RANDOM" else product_id)


def _typical(dist):
    """분포의 대표값: tri = 최빈값, uniform = 가운데, const = 값."""
    nums = dist_numbers(dist)
    return {"tri": lambda v: v[1], "uniform": lambda v: sum(v) / 2, "const": lambda v: v[0]}.get(
        dist[0], lambda v: sum(v) / len(v))(nums)


def _grid(W, D, w, d, gap):
    one = lambda a, b: max(0, int((W - gap) // (a + gap))) * max(0, int((D - gap) // (b + gap)))
    return max(one(w, d), one(d, w))


def catalog_fit_table(cfg, printer_types):
    """
    부품 종류별 '대표 크기 1개'가 기종별 플레이트 1장에 몇 개 올라가는지.
      printer_types = [(이름, 가로, 세로, 높이, 추정 여부)] — layout.json equipment_types 의 build_mm
      'too big' = 높이 또는 바닥이 조형 범위를 넘음. 출력시간 = 셋업 + 층수 × 층당 시간 (모든 기종 같은 층당 시간 가정)
    """
    gap = cfg.PLATE_PART_GAP_MM if cfg.PLATE_PART_GAP_MM is not None else 2.0
    rows = []
    for key, spec in (cfg.PART_CATALOG or {}).items():
        w, d, h = (_typical(spec[k]) for k in ("width_mm", "depth_mm", "height_mm"))
        row = {"Part type": spec["name"], "Share": spec["share"], "Typical size (mm)": f"{w:.0f} × {d:.0f} × {h:.0f}",
               "Resin": spec.get("resin", "")}
        for name, W, D, H, est in printer_types:
            n = _grid(W, D, w, d, gap) if h <= H else 0
            row[name] = n if n else "too big"
        n0 = row[printer_types[0][0]]                              # 첫 기종(SL-600) 한 판에 들어가는 개수
        build_h = build_time_estimate(cfg, h, [(w * d, h)] * (n0 if isinstance(n0, int) else 1))[0]
        row["Build time (h)"] = round(build_h, 1)
        row["Hours per part (SL-600, full plate)"] = round(build_h / row[printer_types[0][0]], 2) \
            if isinstance(row[printer_types[0][0]], int) else None
        rows.append(row)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 장비 화면
STATE_ORDER = ("Running", "Setup", "Waiting", "Idle", "Blocked", "Down", "Maintenance")


def equipment_now(res, t):
    """t 시각의 설비 상태와 지금 작업 (장비 카드용)."""
    machines = dict.fromkeys((u.name for u in res.units), "Idle")
    for name, state, s, e in res.machine_phases:
        if s <= t < e or (e == res.end_time and t >= e and s <= t):
            machines[name] = state
    jobs = data.unit_jobs(res)
    return {u: (machines[u], data._job_at(jobs.get(u, []), t)) for u in machines}


# ------------------------------------------------------------------ 작업자 필요 (영상 '대기 · 작업자 필요') [2026-12-14]
_UNLOAD_START = ("HANDOFF_1_PRINT_TO_REMOVAL_START", "TRANSPORT_1_PRINT_TO_REMOVAL_START",
                 "RECEIVE_1_PRINT_TO_REMOVAL_START", "PART_REMOVAL_START")


def unload_start_times(res):
    """배치 -> 출력이 끝난 판을 사람이 꺼내기 시작한 시각 (① 이동/탈거의 첫 이벤트)."""
    out = {}
    for e in res.log.events:
        if e.event in _UNLOAD_START and e.entity_type == "BATCH":
            out.setdefault(e.entity_id, e.sim_time)
    return out


def printer_operator_status(res, t, unload=None, states=None):
    """
    프린터별 '작업자 필요' 상태 at t -> {프린터: [이유 문장, ...]} (필요 없으면 빈 목록).
      - 출력이 끝난 판이 꺼내지지 않고 기다림 (출력 끝 ~ 사람이 꺼내기 시작)
      - 프린터가 비었는데 대기 중인 판이 있음: 근무시간 밖이라 다음 판을 못 올림 (투입은 근무시간에만)
      - Blocked: 빈 빌드 플랫폼이 없어 출력물을 단 채 멈춤
    states = {프린터: 상태} (없으면 machine_phases 에서 찾음)
    """
    unload = unload if unload is not None else unload_start_times(res)
    printers = [u.name for u in res.units if data._unit_process(u.name)[0] == "VPP Build"]
    if states is None:
        states = {p: "Idle" for p in printers}
        for name, st, s, e in res.machine_phases:
            if name in states and s <= t < e:
                states[name] = st
    queued = [b for b in res.batches if b.closed_time is not None and b.closed_time <= t
              and (b.print_start is None or b.print_start > t)]
    is_open = res.cal.is_open(t) if hasattr(res, "cal") else res.calendar.is_open(t)
    out = {}
    for p in printers:
        why = []
        st = states.get(p, "Idle")
        # [v0.8.3] 프린터가 이미 다음 판을 셋업 · 출력 중이면 끝난 판은 프린터 밖(빈 플랫폼으로 바꿈)이라 프린터 경고로 띄우지 않음
        #   (예전에는 '작업자 필요' 가 Setup 상태를 가렸다). 꺼내기 대기 시간 통계(operator_wait_stats)는 그대로
        if st not in ("Setup", "Running"):
            for b in res.batches:
                if b.printer == p and b.print_end is not None and b.print_end <= t < unload.get(b.batch_id, float("inf")):
                    why.append(f"{b.batch_id} finished {t - b.print_end:.1f} h ago — waiting to be unloaded")
        if st == "Blocked":
            why.append("holding a finished build — no empty platform")
        elif st in ("Idle", "Waiting") and queued and not is_open:
            why.append(f"{len(queued)} plate(s) queued — loading only in working hours")
        out[p] = why
    return out


def operator_wait_stats(res):
    """
    주당 [h]: (1) 판이 다 출력됐는데 꺼내지 못하고 기다린 시간 합, (2) 프린터가 일감이 있는데 사람이 없어 놀린 시간 합
    (프린터가 Idle/Waiting 이고 대기 중인 판이 있는 구간 — 비어 있는 프린터 수와 대기 판 수 중 작은 값만큼).
    """
    t0 = data.measure_start(res) if hasattr(data, "measure_start") else 0.0
    t1 = res.end_time
    weeks = max((t1 - t0) / 168.0, 1e-9)
    unload = unload_start_times(res)
    wait_unload = sum(max(0.0, min(unload.get(b.batch_id, t1), t1) - max(b.print_end, t0))
                      for b in res.batches if b.print_end is not None)
    printers = {u.name for u in res.units if data._unit_process(u.name)[0] == "VPP Build"}
    pts = set()
    idle = []
    for name, st, s, e in res.machine_phases:
        if name in printers and st in ("Idle", "Waiting") and e > s:
            idle.append((s, e))
            pts.update((s, e))
    qev = []
    for b in res.batches:
        if b.closed_time is not None:
            qev.append((b.closed_time, b.print_start if b.print_start is not None else t1))
            pts.update(qev[-1])
    pts = sorted(p for p in pts if t0 <= p <= t1) + [t0, t1]
    pts = sorted(set(pts))
    lost = 0.0
    for a, b in zip(pts, pts[1:]):
        m = (a + b) / 2
        n_idle = sum(s <= m < e for s, e in idle)
        n_q = sum(s <= m < e for s, e in qev)
        lost += min(n_idle, n_q) * (b - a)
    return {"unload_wait_h_per_week": wait_unload / weeks, "idle_with_work_h_per_week": lost / weeks}


# ------------------------------------------------------------------ 주문 상세: 단계별 작업·대기·이동 시간 [2026-12-14]
def order_stage_breakdown(res, oid):
    """
    주문 1건이 단계(STAGES)마다 보낸 시간 [달력 h] — 작업 / 대기 / 이동.
    주문의 연속된 이벤트 사이 시간을 앞 이벤트의 공정·상태에 붙임 (state_at 과 같은 규칙: 이동은 도착 단계).
    """
    evs = [e for e in res.log.events if e.entity_type != "MACHINE" and oid in e.order_id.split(";")]
    evs.sort(key=lambda e: e.sim_time)
    acc = [[0.0, 0.0, 0.0] for _ in STAGES]
    cur = None
    for e, nxt in zip(evs, evs[1:] + [None]):
        if e.state in ("Done", "Scrapped") and e.process == "Packaging":
            cur = None
        elif e.process == "Transport":
            route = transport_route(e.event)
            if route is not None:                    # [v0.8.3] 운반 중만 이동, 도착 선반에서 기다리면 대기
                cur = (STAGE_OF[route[1]], 2 if e.state == "Moving" else 1)
        elif e.process in STAGE_OF:
            cur = (STAGE_OF[e.process], _STATE_COL.get(e.state, 1))
        if cur is not None and nxt is not None:
            acc[cur[0]][cur[1]] += max(0.0, nxt.sim_time - e.sim_time)
    return pd.DataFrame([{"Stage": name, "Work (h)": a[0], "Wait (h)": a[1], "Move (h)": a[2]}
                         for (_, name, _), a in zip(STAGES, acc)])


# ------------------------------------------------------------------ 콘솔 창(주문 장부 · 일정 · 장비 월 [v0.8.0], 빌드 플레이트 [v0.8.1])용 데이터
_STEP_SKIP = ("LOADING", "UNLOADING")
STEP_NAMES = {"JOB_ASSIGNMENT": "Job assignment", "BUILD_SETUP": "Print setup", "VPP_BUILD": "Printing",
              "PART_REMOVAL": "Part removal", "WASHING": "Washing", "DRYING": "Drying", "UV_CURING": "UV curing",
              "SUPPORT_REMOVAL": "Support removal", "SURFACE_TREATMENT": "Surface treatment",
              "INSPECTION": "Inspection", "PACKAGING": "Packing"}


def _r(x):
    return None if x is None or x == float("inf") else round(float(x), 3)


def _step_key(e):
    """작업 단계 이벤트면 (접두어, START/END) — 이동 · 싣기/내리기 · 대기열 이벤트는 None."""
    ev = e.event
    if e.process == "Transport" or ev.startswith(_STEP_SKIP):
        return None
    if ev.endswith("_START"):
        return ev[:-6], 0
    if ev.endswith("_END"):
        return ev[:-4], 1
    return None


def views_people(res):
    """작업자 · AMR 작업 구간 {자원: [[시작, 끝(None = 진행 중), 내용], ...]} (일정 간트 · 장비 벽)."""
    unit_set = {u.name for u in res.units}
    # 작업자 · AMR: 자원 이름이 붙은 START ~ END (대기열 이름은 '_' 가 들어 있어 제외)
    opened, people = {}, {}
    for e in res.log.events:
        r = e.resource
        if e.entity_type == "MACHINE" or not r or r in unit_set or "_" in r:
            continue
        if e.event.endswith("_START"):
            opened[(r, e.entity_id, e.event[:-6])] = e.sim_time
        elif e.event.endswith("_END"):
            s = opened.pop((r, e.entity_id, e.event[:-4]), None)
            if s is not None and e.sim_time > s:
                what = e.event[:-4].replace("_", " ").title()
                people.setdefault(r, []).append([_r(s), _r(e.sim_time), f"{what} · {e.entity_id}"])
    for (r, ent, pre), s in opened.items():
        people.setdefault(r, []).append([_r(s), None, f"{pre.replace('_', ' ').title()} · {ent}"])
    # [v0.8.3] 사람 작업은 근무시간에만 진행: START ~ END 를 근무 구간으로 나눔 (밤 · 주말에 작업 막대 · 'Busy' 가 나오지 않게)
    if res.cfg.USE_WORK_CALENDAR:
        cal, t_end = res.calendar, res.end_time
        for r, segs in people.items():
            if r.startswith("AMR"):                # [v0.8.3] AMR 은 달력시간으로 움직임 (근무 구간으로 자르지 않음)
                continue
            people[r] = [[_r(a), None if (b is None and e is None) else _r(b), lbl]
                         for s, e, lbl in segs
                         for a, b in open_windows(cal, s, t_end if e is None else e, open_end=e is None)]
    for v in people.values():
        v.sort(key=lambda x: x[0])
    return people


def views_payload(res):
    """
    현황 콘솔의 창 3개(주문 장부 · 일정 간트 · 장비 월)가 재생 시각에 맞춰 그릴 데이터.
      phases = {설비: [[상태, 시작, 끝], ...]} (machine_phases), jobs = {설비·작업자: [[시작, 끝, 내용], ...]},
      orders = [[주문, 긴급, 부품, 수량, 접수, 납기, 완료, 재출력, 판, [[단계, 공정 묶음, 자원, 시작, 끝], ...], 판 확정,
                 [종류, 가로, 세로, 높이, 면적]], ...]
      plates · catalog · plateSide · layerMm · supportMm = plates_payload (v0.8.1)
    시각은 h (시뮬레이션 시작 = 0). 끝나지 않은 구간의 끝 = None.
    """
    units = [u.name for u in res.units]
    unit_set = set(units)
    phases = {u: [] for u in units}
    for name, state, s, e in res.machine_phases:
        if e > s:
            phases[name].append([state, _r(s), _r(e)])
    jobs = {u: [[_r(s), _r(e), lbl] for s, e, lbl in segs] for u, segs in data.unit_jobs(res).items()}
    loads = load_parts(res)
    people = views_people(res)
    # 주문별 단계
    by_order = {}
    for e in res.log.events:
        if e.entity_type == "MACHINE" or not e.order_id:
            continue
        k = _step_key(e)
        if k is None:
            continue
        for oid in e.order_id.split(";"):
            if oid:
                by_order.setdefault(oid, []).append((e.sim_time, k, e.process, e.resource))
    ob = _order_batches(res)
    closed = {}
    for bt in res.batches:
        if bt.closed_time is not None:
            for prt in bt.parts:
                oid = prt.order.order_id
                closed[oid] = min(closed.get(oid, bt.closed_time), bt.closed_time)
    orders = []
    for o in sorted(res.orders, key=lambda o: o.arrival_time):
        steps = {}
        for t, (pre, end), proc, rsc in sorted(by_order.get(o.order_id, []), key=lambda x: x[0]):
            st = steps.setdefault(pre, [STEP_NAMES.get(pre, pre.replace("_", " ").title()),
                                        STAGE_OF.get(proc, -1), set(), None, None])
            if rsc and "_" not in rsc:
                st[2].add(rsc)
            if end == 0:
                st[3] = t if st[3] is None else min(st[3], t)
            else:
                st[4] = t if st[4] is None else max(st[4], t)
        rows = sorted(([n, g, " ".join(sorted(rs)), _r(s), _r(e)] for n, g, rs, s, e in steps.values() if s is not None),
                      key=lambda x: x[3])
        orders.append([o.order_id, int(o.priority.lower() == "urgent"), part_name(res.cfg, o.product_id), o.quantity,
                       _r(o.arrival_time), _r(o.due_date), _r(o.completed_time), o.reworks,
                       " ".join(b for b, _ in ob.get(o.order_id, [])), rows, _r(closed.get(o.order_id))])
    kinds = {u.name: getattr(u, "kind", "") for u in res.units}
    geo = {o.order_id: [o.product_id, _r(getattr(o, "width_mm", None)), _r(getattr(o, "depth_mm", None)),
                        _r(getattr(o, "height_mm", None)), _r(getattr(o, "area_mm2", None))] for o in res.orders}
    for row in orders:
        row.append(geo.get(row[0]))
    return {"end": _r(res.end_time), "start": _r(measure_start(res)), "units": units, "kinds": kinds, "phases": phases, "jobs": jobs, "loads": loads,
            "people": people, "orders": orders, **plates_payload(res)}


SUPPORT_MM = 6.0      # 화면용 서포트 높이 [mm] (부품은 판 위 서포트에 올라감 — 출력시간 계산에는 안 씀)


def part_dims(p):
    """부품 1개의 (가로, 세로, 높이) [mm]. 재출력으로 면적이 바뀐 부품은 주문 가로·세로 비율 유지, 예전 부품은 정사각."""
    w, d = getattr(p.order, "width_mm", None), getattr(p.order, "depth_mm", None)
    if w and d:
        k = math.sqrt(p.area_mm2 / (w * d)) if p.area_mm2 else 1.0
        return w * k, d * k, p.height_mm
    s = math.sqrt(p.area_mm2) if p.area_mm2 else 10.0
    return s, s, p.height_mm


def layer_start(res, b):
    """[v0.8.3] 판의 층 출력이 시작되는 시각 = 셋업(· 통 교체) 이 끝나는 때 (simulation 의 run_at 과 같은 계산). 없으면 None."""
    if b.print_start is None:
        return None
    cfg, setup = res.cfg, float(getattr(b, "setup_time", 0.0) or 0.0)
    attended = cfg.USE_WORK_CALENDAR and not cfg.PRINTER_UNATTENDED
    return res.calendar.add_work_hours(b.print_start, setup) if attended else b.print_start + setup


def load_parts(res):
    """[v0.8.3] 세척 · UV 로드 -> 그 로드에 든 부품 ID (모델의 처리 시작 이벤트 'parts=...').
    모델은 판을 로드(세척 ≤ WASH_LOAD_CAP, UV ≤ UV_LOAD_CAP)로 나누고 출력 불량 부품은 빼므로, 설비 3D 에는 이 부품만 그린다."""
    out = {}
    for e in res.log.events:
        if e.entity_type == "LOAD" and e.event.endswith("_START") and (e.detail or "").startswith("parts="):
            out.setdefault(e.entity_id, e.detail[6:].split(","))
    return out


def plate_running(res):
    """[v0.8.3] 판 -> 프린터가 그 판을 Running 한 구간 [[시작, 끝], ...] (machine_phases). 층은 이 구간에만 쌓임."""
    out = {}
    for b in res.batches:
        if b.print_start is None or not b.printer:
            continue
        end = res.end_time if b.print_end is None else b.print_end
        segs = [[_r(max(s, b.print_start)), _r(min(e, end))] for n, st, s, e in res.machine_phases
                if n == b.printer and st == "Running" and e > b.print_start and s < end]
        out[b.batch_id] = segs
    return out


def plates_payload(res):
    """
    빌드 플레이트(배치)별 부품 배치 · 층 수 [v0.8.1] — 콘솔의 Plates 창 · 주문 상세 부품 미리보기 · 3D 프린터 안 출력 모습.
      plates = [[판, 레진, 프린터, 확정, 출력 시작, 출력 끝, 층 수, 최고 높이 mm, 긴급,
                 [[주문, 종류, x, y, 가로, 세로, 높이, 회전, 재출력], ...], 층 출력 시작], ...]  (x, y = 판 왼쪽 아래 기준 mm)
      배치는 모델과 같은 계산(plate_layout · src/utils/packing.py)이라 모델이 확인한 배치와 같다.
      [v0.8.3] 층 수 = 모델과 같은 ceil(최고 높이 / LAYER_THICKNESS_MM) (화면용 서포트 SUPPORT_MM 은 그림에만, 층 수에 넣지 않음).
      층 출력 시작 = 셋업(· 통 교체)이 끝나는 시각 (모델의 Setup -> Running 경계). 그 뒤 ~ 출력 끝 사이 층은 시간에 비례해 그림.
      catalog = {종류: [이름, 레진]}, plateSide = 판 한 변 mm, layerMm = 층 두께, supportMm = 서포트 높이.
    """
    cfg = res.cfg
    side = plate_side_mm(cfg) or 600.0
    layer = float(getattr(cfg, "LAYER_THICKNESS_MM", None) or 0.1)
    running = plate_running(res)
    plates = []
    for b in res.batches:
        if not b.parts or b.closed_time is None:
            continue
        dims = [part_dims(p) for p in b.parts]
        items = [(p.part_id, w * d, h, p.order.is_urgent, p.gen > 0, w, d) for p, (w, d, h) in zip(b.parts, dims)]
        lay, _ = plate_layout(items, side, getattr(cfg, "PLATE_PART_GAP_MM", None))
        parts = []
        for p, (w, d, h), r in zip(b.parts, dims, lay):
            rot = int(r["placed"] and abs(r["w"] - w) > 1e-6)
            parts.append([p.order.order_id, p.order.product_id, _r(r["x"]), _r(r["y"]), _r(r["w"]), _r(r["d"]), _r(h),
                          rot, int(p.gen > 0), p.part_id])
        top = max(h for _, _, h in dims)
        n_layers = math.ceil(round(b.max_height / layer, 9)) if getattr(b, "max_height", None) else \
            math.ceil(round(top / layer, 9))
        plates.append([b.batch_id, b.material, getattr(b, "printer", None), _r(b.closed_time), _r(b.print_start),
                       _r(b.print_end), int(n_layers), _r(top),
                       int(bool(getattr(b, "urgent", False)) or any(p.order.is_urgent for p in b.parts)), parts,
                       _r(layer_start(res, b)), running.get(b.batch_id) or None])
    cat = {k: [v.get("name", k), v.get("resin", "")] for k, v in (cfg.PART_CATALOG or {}).items()}
    return {"plates": plates, "catalog": cat, "plateSide": _r(side), "layerMm": layer, "supportMm": SUPPORT_MM}


# ------------------------------------------------------------------ [v0.8.4] Compare 화면: 두 실행 비교 · 반복 실행
# (키, 화면 이름, 표시 종류, 좋은 방향: +1 클수록 좋음 · -1 작을수록 좋음 · 0 좋고 나쁨 없음)
COMPARE_KPIS = (
    ("on_time_all", "On-time rate", "pct", 1),
    ("on_time_normal", "On-time (normal)", "pct", 1),
    ("on_time_urgent", "On-time (urgent)", "pct", 1),
    ("lead_work_h_mean", "Mean lead time (working h)", "h", -1),
    ("lead_work_h_p95", "Lead time p95 (working h)", "h", -1),
    ("throughput_per_week", "Shipped / week", "n", 1),
    ("wip_mean", "WIP (time-avg)", "n", -1),
    ("printer_rho", "Printer load ρ", "pct", 0),
    ("printer_wait_h_mean", "Printer queue wait (h)", "h", -1),
    ("post_process_workers_wait_h_mean", "Post-process wait (h)", "h", -1),
    ("mean_batch_size", "Parts per plate", "n", 0),
    ("rework_share_printed", "Reprint share", "pct", -1),
)
_SAME = {"pct": 0.0005, "h": 0.05, "n": 0.005}
# t 분포 97.5% 분위수 (자유도 -> 값). 반복 30회 이하만 쓰므로 표로 둔다 (scipy 없음)
_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
         11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
         20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045}


def t975(df):
    return _T975.get(int(df), 1.96) if df >= 1 else float("nan")


def _ok(v):
    return v is not None and v == v


def fmt_kpi(kind, v):
    if not _ok(v):
        return "–"
    return f"{v:.1%}" if kind == "pct" else (f"{v:.1f} h" if kind == "h" else f"{v:.2f}")


def fmt_delta(kind, d):
    if not _ok(d):
        return "–"
    return f"{d * 100:+.1f} %p" if kind == "pct" else (f"{d:+.1f} h" if kind == "h" else f"{d:+.2f}")


def verdict(kind, better, d):
    """B - A 차이 d 의 판정: 'better' / 'worse' / 'same' / 'changed' (좋고 나쁨이 없는 지표)."""
    if not _ok(d):
        return "–"
    if abs(d) < _SAME[kind]:
        return "same"
    if better == 0:
        return "changed"
    return "better" if d * better > 0 else "worse"


def compare_table(ka, kb):
    """두 실행의 KPI 딕셔너리 -> 비교 표 (A · B · 차이 B - A · 판정)."""
    rows = []
    for key, label, kind, better in COMPARE_KPIS:
        a, b = ka.get(key), kb.get(key)
        d = (b - a) if _ok(a) and _ok(b) else float("nan")
        rows.append({"KPI": label, "A": fmt_kpi(kind, a), "B": fmt_kpi(kind, b), "B − A": fmt_delta(kind, d),
                     "Verdict": verdict(kind, better, d), "key": key, "a": a, "b": b, "d": d})
    return pd.DataFrame(rows)


def mean_ci(xs):
    """평균과 95% 신뢰구간 반폭 (t 분포). 값이 1개면 반폭 nan."""
    xs = [x for x in xs if _ok(x)]
    n = len(xs)
    if not n:
        return float("nan"), float("nan"), 0
    m = sum(xs) / n
    if n < 2:
        return m, float("nan"), n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return m, t975(n - 1) * sd / math.sqrt(n), n


def paired_compare(runs_a, runs_b):
    """같은 시드로 돌린 A · B 반복 실행(KPI 딕셔너리 목록) -> 지표마다 평균 · 차이의 95% CI (짝지은 비교).
    차이 CI 가 0 을 포함하지 않으면 'clear', 포함하면 'within noise' (차이가 거의 0 이면 'same')."""
    rows = []
    for key, label, kind, better in COMPARE_KPIS:
        pairs = [(a.get(key), b.get(key)) for a, b in zip(runs_a, runs_b) if _ok(a.get(key)) and _ok(b.get(key))]
        ma, ha, _ = mean_ci([p[0] for p in pairs])
        mb, hb, _ = mean_ci([p[1] for p in pairs])
        md, hd, n = mean_ci([p[1] - p[0] for p in pairs])
        if not n:
            sig = "–"
        elif _ok(hd) and (md - hd > 0 or md + hd < 0):
            sig = "clear"
        elif abs(md) < _SAME[kind]:
            sig = "same"
        else:
            sig = "within noise"
        v = verdict(kind, better, md) if sig == "clear" else ("same" if sig == "same" else "–")
        ci = f"{fmt_delta(kind, md - hd)} … {fmt_delta(kind, md + hd)}" if _ok(hd) else "–"
        rows.append({"KPI": label, "A mean": fmt_kpi(kind, ma), "B mean": fmt_kpi(kind, mb), "B − A": fmt_delta(kind, md),
                     "95% CI of B − A": ci, "Difference": sig, "Verdict": v, "key": key, "d": md, "half": hd, "n": n})
    return pd.DataFrame(rows)


def replicate(params, n, weeks=None):
    """같은 설정을 시드 seed, seed+1, … 로 n 번 실행 -> KPI 딕셔너리 목록 (Compare 화면 반복 실행).
    A · B 를 같은 시드로 돌리면 (공통 난수) 차이가 설정 때문인지 우연인지 가를 수 있다."""
    from src.analysis.kpi import kpis
    scenario, wk, seed, rule, ov = params
    weeks = int(weeks or wk)
    keys = [k for k, *_ in COMPARE_KPIS]
    out = []
    for i in range(int(n)):
        k = kpis(run_ext(scenario, weeks, int(seed) + i, rule, ov))
        out.append({key: k.get(key) for key in keys})
    return out


def report_compare(figs, a, b):
    """보고서 숫자 파일(report_figures.json)의 두 시나리오 · 프리셋 -> 비교 표 (30회 평균 · 95% CI, CI 겹침 여부)."""
    sa, sb = figs["scenarios"][a], figs["scenarios"][b]
    rows = []
    for key, label, kind, better in COMPARE_KPIS:
        fa, fb = sa["kpis"].get(key), sb["kpis"].get(key)
        if not fa or not fb:
            continue
        d = fb["mean"] - fa["mean"]
        apart = fa["ci_hi"] < fb["ci_lo"] or fb["ci_hi"] < fa["ci_lo"]
        rows.append({"KPI": label, a: f"{fmt_kpi(kind, fa['mean'])} ({fmt_kpi(kind, fa['ci_lo'])}–{fmt_kpi(kind, fa['ci_hi'])})",
                     b: f"{fmt_kpi(kind, fb['mean'])} ({fmt_kpi(kind, fb['ci_lo'])}–{fmt_kpi(kind, fb['ci_hi'])})",
                     "B − A": fmt_delta(kind, d), "CIs": "apart" if apart else "overlap",
                     "Verdict": verdict(kind, better, d) if apart else ("same" if abs(d) < _SAME[kind] else "–")})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ [v0.8.5] 결과 내보내기 (Excel · CSV)
EXPORT_NOTE = "VPP digital twin (Team 2). All process values are assumptions, not yet confirmed by the company interview."


def _public(df):
    """화면 내부 열(_ 로 시작)을 뺀 표."""
    return df[[c for c in df.columns if not str(c).startswith("_")]].copy() if df is not None else pd.DataFrame()


def kpi_frame(k):
    """kpis() 딕셔너리 -> (KPI, 값) 표. 비교 화면 지표는 화면 이름, 나머지는 키 그대로."""
    names = {key: label for key, label, *_ in COMPARE_KPIS}
    rows = [{"KPI": names.get(key, key), "Key": key, "Value": v} for key, v in k.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return pd.DataFrame(rows)


def events_frame(res):
    """이벤트 로그 -> 표 (시각은 시뮬레이션 시간 h 와 화면 시각 둘 다)."""
    ev = res.log.events
    df = pd.DataFrame(ev, columns=list(res.log.COLUMNS))
    if not df.empty:
        t0 = measure_start(res)
        df.insert(1, "time", [fmt_time(t) for t in df["sim_time"]])
        df.insert(2, "after_warmup", df["sim_time"] >= t0 - 1e-9)
    return df


def phases_frame(res):
    """설비 상태 구간 (machine_phases) -> 표."""
    return pd.DataFrame([{"Machine": u, "State": s, "Start": fmt_time(a), "End": fmt_time(b), "Hours": round(b - a, 3),
                          "start_h": round(a, 4), "end_h": round(b, 4)} for u, s, a, b in res.machine_phases])


def export_tables(res, summary, settings, run_log=None, report=None):
    """한 실행의 결과를 내보낼 표 묶음 {시트 이름: DataFrame}. settings = [(이름, 값)] (실행 조건 · 바꾼 설정)."""
    t = {"Run": pd.DataFrame([{"Item": "Note", "Value": EXPORT_NOTE}] +
                             [{"Item": str(n), "Value": str(v)} for n, v in settings])}
    t["KPIs"] = kpi_frame(summary["kpis"])
    if report is not None and len(report):
        t["Report figures"] = report
    od = orders_frame(res)
    t["Orders"] = _public(od).assign(**{"Counted in KPIs": od["_measured"].values}) if len(od) else _public(od)
    t["Plates"] = _public(batches_frame(res))
    t["Resources"] = _public(summary["resources"])
    t["Order stages (h)"] = _public(summary["stages"])
    t["Daily"] = _public(summary["daily"])
    t["Machine states"] = phases_frame(res)
    t["Events"] = events_frame(res)
    if run_log is not None and len(run_log):
        t["Run log"] = run_log
    return t


def to_excel(tables):
    """{시트: DataFrame} -> .xlsx 바이트 (openpyxl). 머리줄 굵게 · 고정, 열 너비 맞춤. openpyxl 이 없으면 None."""
    import io
    try:
        import openpyxl  # noqa: F401
        from openpyxl.styles import Font
    except ImportError:
        return None
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in tables.items():
            sheet = str(name)[:31]
            df.to_excel(xw, sheet_name=sheet, index=False)
            ws = xw.sheets[sheet]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font = Font(bold=True)
            for i, col in enumerate(df.columns, start=1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200).tolist()])
                ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(60, max(8, width + 2))
    return buf.getvalue()


def to_csv_zip(tables):
    """{시트: DataFrame} -> CSV 파일 묶음 .zip 바이트 (UTF-8 BOM, 엑셀에서 바로 열림)."""
    import io
    import re
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (name, df) in enumerate(tables.items(), start=1):
            fn = f"{i:02d}_{re.sub(r'[^A-Za-z0-9]+', '_', str(name)).strip('_').lower()}.csv"
            z.writestr(fn, df.to_csv(index=False).encode("utf-8-sig"))
    return buf.getvalue()
