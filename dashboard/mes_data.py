# -*- coding: utf-8 -*-
"""
MES 콘솔 화면(dashboard/mes_app.py)용 데이터 가공 (UI 없음). 기존 dashboard/data.py · src/ 는 고치지 않고 읽기만 한다.

  RUN_SECTIONS / build_config_ext / run_ext   실행 화면: 공정 단계(01~06)별 설정 -> SimConfig.replace 덮어쓰기
  console_frames(res, times)                  현황 화면: 3D Replay 와 같은 시각마다 공정 흐름·KPI·납기 위험·이벤트
  orders_frame / batches_frame / plate_layout / plate_capacity   주문 · 일정 · 플레이트 배치 화면 표

팀1(PBF) 시연 화면 구성을 참고해 VPP 공정에 맞게 바꿈. 화면 글자는 모두 영어 (교수 피드백, 기존 대시보드와 통일).
"""
import math
from bisect import bisect_right

import pandas as pd

from dashboard import data
from dashboard.i18n import fmt_time
from src.analysis.event_schema import transport_route
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

# ------------------------------------------------------------------ 공정 단계 (팀1 화면의 01~06 구성)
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
    ("01 Orders", "Order arrivals, part size and due dates", (
        dict(key="ORDER_ARRIVAL_RATE_PER_WEEK", label="Arrival rate λ (orders/week)", kind="opt_float", min=1.0,
             help="Leave unticked to use the scenario's rate"),
        dict(key="URGENT_PROBABILITY", label="Urgent order share", kind="float", min=0.0, max=1.0, step=0.01),
        dict(key="ORDER_AREA_MM2", label="Part footprint area (mm²)", kind="uniform", min=1.0),
        dict(key="ORDER_HEIGHT_MM", label="Part height (mm)", kind="tri", min=1.0),
        dict(key="DUE_DATE_SLACK_NORMAL", label="Due-date slack, normal (working h)", kind="tri", min=0.0),
        dict(key="DUE_DATE_SLACK_URGENT", label="Due-date slack, urgent (working h)", kind="tri", min=0.0),
    )),
    ("02 Production planning", "Job assignment and build-plate (batch) forming", (
        dict(key="JOB_ASSIGNMENT_WORKER_COUNT", label="Job assignment workers", kind="int", min=1, max=20),
        dict(key="JOB_ASSIGNMENT_TIME", label="Job assignment time per order", kind="tri", min=0.0),
        dict(key="BUILD_PLATE_AREA_MM2", label="Build plate area (mm²)", kind="int", min=1000, step=1000),
        dict(key="BATCH_FILL_RATIO", label="Close batch at plate fill ratio (S)", kind="float", min=0.05, max=1.0, step=0.05),
        dict(key="BATCH_MAX_WAIT_TIME", label="Close batch after max wait (T, working h)", kind="const", min=0.0),
        dict(key="WIP_LIMIT", label="WIP limit (orders on the floor)", kind="opt_int", min=1, start=225),
    )),
    ("03 Printing", "VPP printers and build time = setup + layers × time per layer", (
        dict(key="VPP_PRINTER_COUNT", label="VPP printers", kind="int", min=1, max=20,
             help="Printer load ρ uses the measured capacity for the default printer count; with a different count "
                  "look at utilization instead (re-measure with python -m src.analysis.capacity)"),
        dict(key="BUILD_SETUP_TIME", label="Build setup time", kind="const", min=0.0),
        dict(key="LAYER_THICKNESS_MM", label="Layer thickness (mm)", kind="float", min=0.01, max=1.0, step=0.01),
        dict(key="TIME_PER_LAYER", label="Time per layer", kind="const", min=0.1),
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
        dict(key="WASH_BUFFER_PARTS", label="Washer shelf (parts)", kind="opt_int", min=1, start=40),
        dict(key="UV_BUFFER_PARTS", label="UV shelf (parts)", kind="opt_int", min=1, start=45),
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
        dict(key="WALK_SPEED_M_S", label="Walking speed (m/s)", kind="float", min=0.1, max=3.0, step=0.1),
    )),
    ("C Failures", "Breakdowns and preventive maintenance", (
        dict(key="BREAKDOWN_ENABLED", label="Breakdowns and PM on", kind="bool"),
    )),
)
RUN_KEYS = tuple(p["key"] for _, _, items in RUN_SECTIONS for p in items)


def defaults():
    """실행 화면 각 항목의 기본값 (config/parameters.py)."""
    v = SimConfig.from_parameters().values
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


def changed_overrides(values):
    """화면 입력 {키: 값} -> 기본값과 다른 것만 (키 순서 고정 튜플 — 캐시 키로 사용)."""
    base = defaults()
    return tuple((k, values[k]) for k in RUN_KEYS if k in values and values[k] != base[k])


def build_config_ext(scenario, weeks, seed, rule, overrides=()):
    """기존 data.build_config (시나리오·기간·시드·규칙) 위에 실행 화면의 덮어쓰기를 얹음."""
    cfg = data.build_config(scenario, weeks, seed, rule)
    return cfg.replace(**dict(overrides)) if overrides else cfg


def run_ext(scenario, weeks, seed, rule, overrides=()):
    return VPPSimulation(build_config_ext(scenario, weeks, seed, rule, overrides),
                         verbose=False, keep_events=True).run()


# ------------------------------------------------------------------ 현황 화면 (3D Replay 와 같은 시각)
FEED_LIMIT = 14          # 프레임마다 보여 줄 최근 이벤트 수
WATCH_LIMIT = 8          # 납기 위험 목록 길이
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
    if ev == "INSPECTION_FAILED":
        return "late", f"Part {ent} failed inspection → reprint"
    if e.entity_type == "MACHINE":
        if ev == "DOWN_START":
            return "alarm", f"{ent} breakdown"
        if ev == "DOWN_END":
            return "done", f"{ent} repaired"
        if ev == "MAINTENANCE_START":
            return "alarm", f"{ent} preventive maintenance"
        if ev == "CLEANING_START":
            return "alarm", f"{ent} washing-liquid change"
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


def console_frames(res, times):
    """
    times (3D Replay 프레임 시각과 같게) 마다 현황 화면 데이터.
      flow  : 단계별 [처리 중, 대기, 이동 중] 주문 수 (state_at 과 같은 규칙: 주문의 마지막 이벤트 기준.
              이동은 도착 공정의 단계로 셈)
      kpi   : [완료, 납기 준수율(완료분), 진행 중, 지연 중(미완료·납기 지남), 평균 리드타임(달력 h, 완료분), 최근 24h 출하]
      mach  : 설비별 상태 (장비 상태 6종 + Blocked)
      watch : 납기 위험 주문 [주문, 긴급, 납기까지 남은 h(음수 = 지남), 단계 이름]
      feed  : feed_events 목록에서 t 이전 마지막 번호 (+1)
    """
    orders = {o.order_id: o for o in res.orders}
    by_arrival = sorted(res.orders, key=lambda o: o.arrival_time)
    arrivals = [o.arrival_time for o in by_arrival]
    done = sorted((o.completed_time, o) for o in res.orders if o.completed_time is not None)
    done_t = [t for t, _ in done]
    feed_t = [f[0] for f in feed_events(res)]
    units = [u.name for u in res.units]
    machines = dict.fromkeys(units, "Idle")
    where = {}                          # 주문 -> (단계 번호, 열 번호)  열: 0 처리 / 1 대기 / 2 이동
    events = res.log.events
    k, n_ev = 0, len(events)
    eps = 1e-9
    frames = []
    cal = res.calendar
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
                    where[oid] = (STAGE_OF[route[1]], 2)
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
        fin = [o for _, o in done[:nd]]
        on_time = sum(o.completed_time <= o.due_date + eps for o in fin)
        lead = sum(o.completed_time - o.arrival_time for o in fin) / nd if nd else None
        na = bisect_right(arrivals, t + eps)
        open_orders = [o for o in by_arrival[:na] if o.completed_time is None or o.completed_time > t + eps]
        late_open = sum(o.due_date < t - eps for o in open_orders)
        last24 = nd - bisect_right(done_t, t - 24 + eps)
        kpi = [nd, (on_time / nd) if nd else None, len(open_orders), late_open,
               round(lead, 2) if lead is not None else None, last24]
        watch = sorted(open_orders, key=lambda o: o.due_date)[:WATCH_LIMIT]
        watch_rows = [[o.order_id, 1 if o.is_urgent else 0, round(o.due_date - t, 2),
                       STAGES[where[o.order_id][0]][1][3:] if o.order_id in where else "Received"]
                      for o in watch]
        mach = []
        for u in units:
            st = machines[u]
            if st in ("Running", "Setup") and data._unit_process(u)[0] != "VPP Build" and res.cfg.USE_WORK_CALENDAR \
                    and not cal.is_open(t):
                st = "Waiting"                  # state_at 과 같은 규칙: 근무시간 밖 세척·UV 는 멈춤
            mach.append(st)
        frames.append({"t": round(t, 6), "label": fmt_time(t), "flow": flow, "kpi": kpi, "mach": mach,
                       "watch": watch_rows, "feed": bisect_right(feed_t, t + eps)})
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
    ob = _order_batches(res)
    rows = []
    for o in res.orders:
        bs = ob.get(o.order_id, [])
        rows.append({
            "Order": o.order_id, "Priority": o.priority.title(), "Status": order_status(o, res.end_time),
            "Stage now": o.current_process or "-", "Arrived": fmt_time(o.arrival_time), "Due": fmt_time(o.due_date),
            "Shipped": fmt_time(o.completed_time) if o.completed_time is not None else "",
            "Lead time (h)": round(o.completed_time - o.arrival_time, 2) if o.completed_time is not None else None,
            "Slack at finish (h)": round(o.due_date - o.completed_time, 2) if o.completed_time is not None else None,
            "Qty": o.quantity, "Reprints": o.reworks,
            "Area (mm²)": round(o.area_mm2, 0) if o.area_mm2 else None,
            "Height (mm)": round(o.height_mm, 1) if o.height_mm else None,
            "Plates": " ".join(b for b, _ in bs), "Printer": " ".join(dict.fromkeys(p for _, p in bs)),
            "_arrival": o.arrival_time, "_due": o.due_date,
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


def _skyline(items, side, gap):
    """Skyline 배치 (아래-왼쪽 우선). items 는 큰 것부터. 반환 [{..., placed}]."""
    sky = [[0.0, side, 0.0]]          # 구간 [x, 폭, 높이]. 칸 = 앞쪽 간격 + 부품 (끝 여백은 다음 칸·가장자리)
    out = []
    for pid, area, height, urgent, rework in items:
        s = math.sqrt(area) if area else 10.0
        w = s + gap
        best = None
        for i in range(len(sky)):
            x = sky[i][0]
            if x + w > side + 1e-9:
                break
            y, cover, j = 0.0, 0.0, i
            while cover < w - 1e-9 and j < len(sky):
                y = max(y, sky[j][2])
                cover += sky[j][1]
                j += 1
            if cover < w - 1e-9 or y + w > side + 1e-9:
                continue
            if best is None or (y, x) < best:
                best = (y, x)
        rec = {"id": pid, "s": s, "h": height, "urgent": urgent, "rework": rework, "placed": best is not None,
               "x": None, "y": None}
        out.append(rec)
        if best is None:
            continue
        y, x = best
        rec["x"], rec["y"] = x + gap, y + gap
        new = []
        for sx, sw, sy in sky:
            ex = sx + sw
            if ex <= x + 1e-9 or sx >= x + w - 1e-9:
                new.append([sx, sw, sy])
                continue
            if sx < x:
                new.append([sx, x - sx, sy])
            if ex > x + w:
                new.append([x + w, ex - x - w, sy])
        new.append([x, w, y + w])
        new.sort()
        sky = []
        for seg in new:
            if sky and abs(sky[-1][2] - seg[2]) < 1e-9:
                sky[-1][1] += seg[1]
            else:
                sky.append(seg)
    return out


def plate_layout(parts, side, gaps=(2.0, 1.0, 0.5)):
    """
    부품(면적만 있음)을 한 변 side 인 정사각 플레이트에 배치한 그림 좌표 (화면용 근사).
    부품 바닥 = 면적이 같은 정사각형으로 보고, 큰 것부터 Skyline(아래-왼쪽 우선)으로 놓는다.
    간격 2 mm 로 다 못 놓으면 1 mm, 0.5 mm 로 다시 시도. 모델은 '면적 합 <= 플레이트 x 채움률' 로만 배치를 정하므로
    실제 위치는 모델 밖 — 그래도 안 들어가는 부품은 placed=False.
    parts: [(부품 ID, 면적 mm², 높이 mm, 긴급, 재출력)] -> ([{id, x, y, s, h, urgent, rework, placed}], 쓴 간격)
    """
    items = sorted(parts, key=lambda p: -(p[1] or 0))
    out, gap = [], gaps[0]
    for gap in gaps:
        out = _skyline(items, side, gap)
        if all(r["placed"] for r in out):
            break
    return out, gap


def batch_parts(b):
    return [(p.part_id, p.area_mm2, p.height_mm, p.order.is_urgent, p.gen > 0) for p in b.parts]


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


def build_time_estimate(cfg, max_height_mm):
    """height 모드 출력시간 [h] = 셋업 + ceil(최대 높이 / 레이어 두께) x 레이어당 시간 (분포는 평균값)."""
    setup = dist_mean_hours(cfg.BUILD_SETUP_TIME) or 0.0
    per_layer = dist_mean_hours(cfg.TIME_PER_LAYER) or 0.0
    layers = math.ceil(max_height_mm / cfg.LAYER_THICKNESS_MM - 1e-9) if max_height_mm else 0
    return setup + layers * per_layer, setup, layers, per_layer


def plate_capacity(cfg, width_mm, depth_mm, height_mm, gap=2.0):
    """
    같은 부품만 올릴 때 플레이트 1장 기준 (팀1 '판 배치' 계산과 같은 질문을 VPP 모델 규칙으로):
      grid     : 격자로 실제 놓을 수 있는 개수 (간격 gap, 회전 중 더 많은 쪽)
      by_rule  : 모델 배치 규칙 (면적 합이 플레이트 x 채움률 S 에 도달하면 확정) 으로 묶이는 개수
      build_h  : 한 장 출력시간 [h] (높이로 결정 — 개수와 무관)
    """
    side = plate_side_mm(cfg)
    if not side:
        return None

    def fit(w, d):
        return max(0, int((side - gap) // (w + gap))) * max(0, int((side - gap) // (d + gap)))

    grid = max(fit(width_mm, depth_mm), fit(depth_mm, width_mm))
    area = width_mm * depth_mm
    fill = cfg.BATCH_FILL_RATIO
    by_rule = math.ceil(fill * cfg.BUILD_PLATE_AREA_MM2 / area - 1e-9) if fill else grid
    build_h, setup, layers, per_layer = build_time_estimate(cfg, height_mm)
    n = min(grid, by_rule) if grid else 0
    return {"side": side, "grid": grid, "by_rule": by_rule, "per_plate": n, "build_h": build_h, "setup_h": setup,
            "layers": layers, "per_layer_s": per_layer * 3600, "per_part_h": build_h / n if n else None,
            "fill_at_n": n * area / cfg.BUILD_PLATE_AREA_MM2 if n else 0.0}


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
