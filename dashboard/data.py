# -*- coding: utf-8 -*-
"""
대시보드용 시뮬레이션 실행 · 표 가공 (UI 없음) [명세서 11절 Dashboard].

  build_config(scenario, weeks, seed, rule) -> SimConfig   (main.py --weeks / --preset 과 같은 규칙)
  run(scenario, weeks, seed, rule)          -> SimulationResult (keep_events=True)
  summarize(res)                            -> dict (KPI · 자원표 · 병목 · 일별표 · 상태시간표 · 상태 구간표)
  replay_times_all / replay_times_window / replay_states -> Factory Replay 용
  replay_tracks(res, t0, t1)                -> 실시간 Replay 용 이벤트 기반 궤적 (작업자 이동·설비 상태·순간이동)
  unit_frame / stage_frame / checks_frame   -> 개발자용 화면 표 (설비 대별 · 주문 단계 · 교차 검증) 시각별 방 단위 상태 [명세서 13절]
"""
from bisect import bisect_right

import pandas as pd

from src.analysis.kpi import (MACHINE_STATES, ORDER_STAGES, bottleneck, daily_table, kpis, machine_state_hours,
                              measure_start,
                              order_stage_table, unit_table, utilization, worker_utilization, zone)
from src.experiments.scenarios import PRESETS, apply_preset
from src.logger.state import format_time, order_trace, state_at
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.resources.resources import worker_skills, worker_speed
from src.validation.crosscheck import cross_checks
from dashboard.i18n import HANGUL, KIND_EN, ZONE_EN, en_checks, en_time, fmt_time
from src.validation.locations import DOOR, amr_tasks, move_endpoints, order_jumps, worker_jumps, worker_tasks

BASE_SCENARIOS = ("Normal", "High Demand", "Stress")
SCENARIO_OPTIONS = BASE_SCENARIOS + tuple(PRESETS)

RESOURCE_LABELS = {
    "vpp_printers": "Printer",
    "washing_machines": "Washer",
    "uv_curing_machines": "UV curer",
    "job_assignment_workers": "Job assignment (JA)",
    "post_process_workers": "Post-process worker",
    "quality_inspectors": "Quality inspector",
    "packers": "Packer",
    "printer_operators": "Printer operator",
    "maintenance_workers": "Maintenance technician",
    "amrs": "AMR (transport robot)",
}
# 자원 이름 -> kpis() 의 대기 KPI 접두어
_WAIT_PREFIX = {"vpp_printers": "printer", "washing_machines": "washing", "uv_curing_machines": "uv"}


# 큐·버퍼 상한 (사이드바) — 순서 고정: limits 튜플 = (예비 플랫폼, WIP 상한, 세척기 앞 선반, UV기 앞 선반), None = 없음
LIMIT_KEYS = ("SPARE_BUILD_PLATFORMS", "WIP_LIMIT", "WASH_BUFFER_PARTS", "UV_BUFFER_PARTS")


def default_limits():
    cfg = SimConfig.from_parameters()
    return tuple(cfg.values[k] for k in LIMIT_KEYS)


def scenario_limits(scenario):
    """시나리오(프리셋)를 골랐을 때 사이드바 상한 입력의 처음 값. 프리셋이 상한을 정하면 그 값, 아니면 parameters.py 값."""
    cfg = SimConfig.from_parameters()
    if scenario in PRESETS:
        cfg = apply_preset(cfg, scenario)
    return tuple(cfg.values[k] for k in LIMIT_KEYS)


# ---- 작업자 설정 (사이드바 Workers)
# (역할, 인원수 설정 이름, 화면 이름). 프린터 운영자(PRINTER_OPERATOR_COUNT)는 모델에서 쓰지 않아 제외
WORKER_ROLES = (("job_assignment_workers", "JOB_ASSIGNMENT_WORKER_COUNT", "Job assignment"),
                ("post_process_workers", "POST_PROCESS_WORKER_COUNT", "Post-processing"),
                ("quality_inspectors", "QUALITY_INSPECTOR_COUNT", "Inspection"),
                ("packers", "PACKER_COUNT", "Packing"),
                ("maintenance_workers", "MAINTENANCE_WORKER_COUNT", "Maintenance"))
# 사람 명단 표의 '할 수 있는 일' 체크 열 (역할, 열 이름)
SKILL_COLUMNS = (("job_assignment_workers", "Job assign"), ("post_process_workers", "Post-process"),
                 ("quality_inspectors", "Inspect"), ("packers", "Pack"))
WORKFORCE_MODES = ("dedicated", "cross", "pooled")
WORKER_ROOMS = ("Print Room", "Post-processing Room", "Wash Room", "UV Room", "Inspection Room", "Packing Room")


def workers_key(cfg):
    """
    설정 -> 대시보드 캐시용 작업자 설정 튜플
    (주 역할별 인원, 걷기 속도, 운반 속도, 역할별 시작 방, 사람별 덮어쓰기, 배치 방식).
    사람별 덮어쓰기 = ((ID, 시작 방 또는 None, 속도 배율, 추가 기술(역할) 튜플), ...)
    """
    counts = tuple(int(cfg.values[k]) for _, k, _ in WORKER_ROLES)
    homes = tuple(cfg.WORKER_HOME[r] for r, _, _ in WORKER_ROLES)
    ov = tuple(sorted((w, (o or {}).get("home"), float((o or {}).get("speed", 1.0)),
                       tuple((o or {}).get("skills", ())))
                      for w, o in cfg.WORKER_OVERRIDES.items()))
    return counts, float(cfg.WALK_SPEED_M_S), float(cfg.CARRY_SPEED_M_S), homes, ov, cfg.WORKFORCE_MODE


def default_workers():
    return workers_key(SimConfig.from_parameters())


def worker_overrides(workers):
    """workers_key 튜플 -> SimConfig.replace 에 넣을 값."""
    counts, walk, carry, homes, ov, mode = workers
    base = SimConfig.from_parameters()
    out = {k: int(n) for (_, k, _), n in zip(WORKER_ROLES, counts)}
    out.update(WALK_SPEED_M_S=float(walk), CARRY_SPEED_M_S=float(carry),
               WORKER_HOME={**base.WORKER_HOME, **{r: h for (r, _, _), h in zip(WORKER_ROLES, homes)}})
    over = {}
    for w, home, speed, skills in ov:
        o = {}
        if home:
            o["home"] = home
        if float(speed) != 1.0:
            o["speed"] = float(speed)
        if skills:
            o["skills"] = list(skills)
        if o:
            over[w] = o
    out["WORKER_OVERRIDES"] = over
    out["WORKFORCE_MODE"] = mode
    return out


def build_config(scenario, weeks, seed, rule, limits=None, workers=None, warmup_weeks=0):
    """
    시나리오(또는 프리셋) · 기간(주) · 시드 · 프린터 순서 규칙 (· 큐 상한 · 작업자 설정) -> SimConfig.
    workers = workers_key 형식 튜플 (None = parameters.py 값 그대로).
    warmup_weeks: 앞에 돌릴 워밍업 주 (KPI 에서 제외). 원래 대시보드(app.py)는 0 = 빈 공장에서 시작,
    MES 콘솔은 [v0.8.3] parameters.py 의 WARMUP_TIME (5주) — 이미 돌고 있는 공장을 보여 줌.
    """
    base = SimConfig.from_parameters()
    warm = int(warmup_weeks) * 168
    overrides = {"ORDER_SOURCE": "random", "RANDOM_SEED": int(seed), "DEFAULT_SCHEDULING_RULE": rule,
                 "WARMUP_TIME": warm, "SIMULATION_TIME": warm + int(weeks) * 168}
    if limits is not None:
        overrides.update(dict(zip(LIMIT_KEYS, limits)))
    if workers is not None:
        # [v0.8.3] 작업자 칸을 건드리지 않았으면(= parameters.py 값) 프리셋의 작업자 설정을 씀. 예전에는 기본값이 프리셋을 덮어써서
        #   원래 대시보드에서 Cross Help 가 그냥 Normal 로 돌았다
        if scenario in PRESETS and workers == default_workers():
            workers = workers_key(apply_preset(SimConfig.from_parameters(), scenario))
        overrides.update(worker_overrides(workers))
    if scenario in PRESETS:
        base = apply_preset(base, scenario)
    else:
        overrides["SCENARIO"] = scenario
    return base.replace(**overrides)


def run(scenario, weeks, seed, rule, limits=None, workers=None):
    return VPPSimulation(build_config(scenario, weeks, seed, rule, limits, workers),
                         verbose=False, keep_events=True).run()


def resource_table(res, k):
    """자원별 용량 · 가동률 · 병목 비교값(프린터는 부하율 ρ) · 평균 대기 · 평균 대기열."""
    rows = []
    for name, u in utilization(res).items():
        prefix = _WAIT_PREFIX.get(name, name)
        compare = k["printer_rho"] if name == "vpp_printers" else u["utilization"]
        rows.append({
            "resource": name,
            "Resource": RESOURCE_LABELS.get(name, name),
            "Capacity": u["capacity"],
            "Utilization": u["utilization"],
            "Bottleneck metric": compare,
            "Zone": ZONE_EN.get(zone(compare), zone(compare)),
            "Mean wait (h)": k.get(f"{prefix}_wait_h_mean", float("nan")),
            "Mean queue": k.get(f"{prefix}_queue_mean", float("nan")),
        })
    return pd.DataFrame(rows)


def worker_table(res):
    role_of = {w: role for role, ids in res.workers.items() for w in ids}
    cfg = res.cfg
    t0 = measure_start(res)
    jobs, hours = {}, {}
    for w, _, s, e in getattr(res, "help_log", []):                # 다른 역할 지원 (측정 구간만)
        if e > t0:
            jobs[w] = jobs.get(w, 0) + 1
            hours[w] = hours.get(w, 0.0) + res.calendar.work_hours(max(s, t0), e)
    return pd.DataFrame([{"Worker": w, "Role": RESOURCE_LABELS.get(role_of.get(w), role_of.get(w)),
                          "Other skills": (", ".join(RESOURCE_LABELS.get(r, r) for r in worker_skills(cfg, w)) or "-")
                          if cfg.WORKFORCE_MODE != "dedicated" else "-",
                          "Start room": res.worker_home.get(w, ""),
                          "Walk speed (m/s)": round(cfg.WALK_SPEED_M_S * worker_speed(cfg, w), 2),
                          "Jobs outside main skill": jobs.get(w, 0),
                          "Hours outside main skill": round(hours.get(w, 0.0), 1),
                          "Utilization": v}
                         for w, v in worker_utilization(res).items()])


def help_table(res):
    """
    일(역할)별로 '주 기술이 다른 사람'이 맡은 횟수 · 근무시간 [h] (측정 구간).
    Cross-trained = 지원, Pooled = 역할 소속 없이 배정된 결과. Dedicated 면 빈 표.
    """
    t0 = measure_start(res)
    rows = {}
    for w, role, s, e in getattr(res, "help_log", []):
        if e <= t0:
            continue
        r = rows.setdefault(role, {"Task (skill)": RESOURCE_LABELS.get(role, role), "Jobs": 0, "Hours": 0.0,
                                   "Done by": set()})
        r["Jobs"] += 1
        r["Hours"] += res.calendar.work_hours(max(s, t0), e)
        r["Done by"].add(w)
    return pd.DataFrame([{**r, "Hours": round(r["Hours"], 1), "Done by": ", ".join(sorted(r["Done by"]))}
                         for r in rows.values()], columns=["Task (skill)", "Jobs", "Hours", "Done by"])


def state_hours_table(res):
    """설비 x 상태 6종 누적 시간 [h] (행 = 설비)."""
    df = pd.DataFrame.from_dict(machine_state_hours(res), orient="index")[list(MACHINE_STATES)]
    df["Total"] = df.sum(axis=1)
    df.index.name = "Unit"
    return df


def phases_table(res):
    """machine_phases -> 간트 차트용 표 (길이 0 구간 제외)."""
    df = pd.DataFrame(res.machine_phases, columns=["unit", "state", "start", "end"])
    df = df[df["end"] > df["start"]].copy()
    df["duration"] = df["end"] - df["start"]
    df["start_label"] = df["start"].map(fmt_time)
    df["end_label"] = df["end"].map(fmt_time)
    return df


# ------------------------------------------------------------------ 2D Factory Replay [명세서 13절]
# 방 배치(좌표)는 모델에 없음 -> 화면용 임의 배치 ⚠️ 가정값 (실제 공장 배치는 인터뷰 확인 필요)
# 방 -> (x0, y0, x1, y1). 위쪽 = 프린터실(온라인 주문 접수·작업 배정 포함)·후공정, 가운데 = 복도(이동),
# 아래쪽 = 포장·검사·UV·세척. 주문은 온라인 접수라 주문 데스크는 두지 않음
ROOM_LAYOUT = {
    "Print Room": (0.0, 4.6, 5.9, 8.0),
    "Post-processing Room": (6.1, 4.6, 12.0, 8.0),
    "Corridor": (0.0, 3.5, 12.0, 4.3),
    "Packing Room": (0.0, 0.0, 2.85, 3.2),
    "Inspection Room": (3.05, 0.0, 5.9, 3.2),
    "UV Room": (6.1, 0.0, 8.95, 3.2),
    "Wash Room": (9.15, 0.0, 12.0, 3.2),
}
M_PER_UNIT = 2.5         # 화면 1칸 = 2.5 m (parameters.ROOM_DOOR_X_M 과 같은 배치)
ROOM_LABELS = {"Print Room": "Print room (job assignment · printing)", "Post-processing Room": "Post-processing room",
               "Corridor": "Corridor (moves)", "Packing Room": "Packing room", "Inspection Room": "Inspection room",
               "UV Room": "UV room", "Wash Room": "Wash room"}
# 설비 종류(이름 접두어) -> 공정 / 대기열 키
_UNIT_PROCESS = (("WASH", "Washing", "washing"), ("UV", "UV Curing", "uv"), ("P", "VPP Build", "printer"))


# 실물이 없는 단계 (전산 처리): 주문 접수·작업 배정, 배치 구성(출력 파일 묶기), 출력 대기(준비 포함).
# 부품은 출력 시작부터 실물 -> Replay 에서는 방이 아니라 '실물 없음' 으로 따로 셈
VIRTUAL_GROUPS = ("Received / job assignment", "Batch forming", "Waiting to print")
_PRE_PRINT_EVENTS = ("PRINTER_QUEUE_ENTER", "BUILD_PREPARATION_START", "BUILD_PREPARATION_END")


def virtual_group(o):
    """state_at 의 주문 위치 -> 실물 없음 그룹 이름 (실물이면 None)."""
    if o["process"] in ("Order Reception", "Job Assignment"):
        return VIRTUAL_GROUPS[0]
    if o["process"] == "Batch Formation":
        return VIRTUAL_GROUPS[1]
    if o["event"] in _PRE_PRINT_EVENTS:
        return VIRTUAL_GROUPS[2]
    return None


def _unit_process(name):
    for prefix, process, queue in _UNIT_PROCESS:
        if name.startswith(prefix):
            return process, queue
    return None, None


def replay_times_all(step_min, end_time, start=0.0):
    """구간 [start, 종료] 를 step_min 분 간격으로 (날짜 구분 없이 연속). t=0 = Day 1 09:00.
    start = 워밍업 끝 (MES 콘솔 v0.8.3, 워밍업 구간은 재생하지 않음)."""
    step = step_min / 60.0
    n = int((end_time - start) / step + 1e-9)
    return [round(start + i * step, 6) for i in range(n + 1)]


def replay_times_window(start_h, dur_h, step_min, end_time):
    """실시간 Replay 용: [start_h, start_h + dur_h] 구간 (종료 시각에서 자름) 을 step_min 분 간격으로."""
    step = step_min / 60.0
    stop = min(start_h + dur_h, end_time)
    n = int((stop - start_h) / step + 1e-9)
    return [round(start_h + i * step, 6) for i in range(max(n, 0) + 1)]


def unit_jobs(res):
    """설비별 작업 구간 {설비: [(시작, 끝, "B00001 (26개)")]} — 설비가 resource 인 *_START ~ *_END (예: VPP_BUILD).
    개수 = 그 작업에 묶인 주문 수. 3D Replay 이름표용 (끝나지 않은 작업은 끝 = inf)."""
    units = {u.name for u in res.units}
    opened, jobs = {}, {u: [] for u in units}
    for e in res.log.events:
        if e.entity_type == "MACHINE" or e.resource not in units:
            continue
        key = (e.resource, e.entity_id)
        if e.event.endswith("_START"):
            n = sum(1 for o in e.order_id.split(";") if o)
            opened[key] = (e.sim_time, f"{e.entity_id} ({n} orders)" if n else e.entity_id)
        elif e.event.endswith("_END") and key in opened:
            s, label = opened.pop(key)
            jobs[e.resource].append((s, e.sim_time, label))
    for (u, _), (s, label) in opened.items():
        jobs[u].append((s, float("inf"), label))
    for u in jobs:
        jobs[u].sort()
    return jobs


def _jobs_between(segs, t0, t1):
    """(t0, t1] 안에서 시작하고 끝난 작업 수."""
    return sum(1 for s, e, _ in segs if t0 < s and e <= t1) if t1 > t0 else 0


def _job_at(segs, t):
    k = bisect_right([g[0] for g in segs], t) - 1
    return segs[k][2] if k >= 0 and t < segs[k][1] else ""


def _room_of(loc):
    """'Wash Room:door' -> 'Wash Room' (ROOM_LAYOUT 에 없으면 Corridor)."""
    room = (loc or "Corridor").split(":")[0]
    return room if room in ROOM_LAYOUT else "Corridor"


def _mover_track(tasks, home, times):
    """
    [v0.8.3] 작업자 · AMR 의 시각별 위치 (모델의 작업 · 이동 기록 그대로).
    tasks = [(시작, 끝, 출발, 도착)] (시각 순) -> times 마다 (방, 이동 [시작, 끝, 출발 방, 도착 방] 또는 None).
    작업 중이 아니면 마지막 작업의 도착 위치 (예전에는 쉬는 사람을 늘 소속 방에 그림). 이동은 그 프레임 ~ 다음 프레임 사이에
    실제로 걸은 구간 (3D 가 그 구간에만 걷게 함 — 예전에는 프레임 간격 전체에 걸쳐 걸었다).
    """
    out, k, here = [], 0, home
    n = len(tasks)
    for i, t in enumerate(times):
        t_next = times[i + 1] if i + 1 < len(times) else t
        while k < n and tasks[k][0] <= t + 1e-9 and (tasks[k][1] is not None and tasks[k][1] <= t + 1e-9):
            here = tasks[k][3]
            k += 1
        room, mv = _room_of(here), None
        if k < n and tasks[k][0] <= t + 1e-9:                 # 지금 하는 작업
            s, e, a, b = tasks[k]
            # [v0.8.3] 이동 중이면 아직 도착 전 = 출발 방 (예전에는 도착 방에 먼저 그림). 걷기는 끝나는 프레임 간격에 그림
            room = _room_of(a)
            if a != b and e is not None and e <= t_next + 1e-9:
                mv = [t, e, _room_of(a), _room_of(b)]
        else:                                                  # 다음 프레임 전에 시작하는 이동
            j = k
            while j < n and tasks[j][0] <= t_next + 1e-9:
                s, e, a, b = tasks[j]
                if a != b and e is not None and _room_of(a) != _room_of(b):
                    mv = [s, e, _room_of(a), _room_of(b)]
                    break
                j += 1
        out.append((room, mv))
    return out


def replay_states(res, times):
    """시각별 2D 화면용 상태 (state_at 을 방 단위로 묶음). 이벤트 로그 필요 (run 은 keep_events=True).
    [v0.8.3] 작업자 위치 = 모델 기록(마지막 작업 · 이동 위치), AMR 위치 · 작업 추가 ('amrs')."""
    jobs = unit_jobs(res)
    done_t = sorted(o.completed_time for o in res.orders if o.completed_time is not None)
    n_before = bisect_right(done_t, measure_start(res))
    wt = worker_tasks(res)
    homes = {w: res.worker_home.get(w) or _home_room(res, role) for role, ids in res.workers.items() for w in ids}
    w_track = {w: _mover_track([(s, e, a, b) for w2, s, e, _, _, a, b, _ in wt if w2 == w], homes[w], times)
               for w in homes}
    at = amr_tasks(res) if res.cfg.TRANSPORT_MODE == "amr" else []
    amr_ids = sorted({r[0] for r in at}, key=lambda x: (len(x), x))
    if res.cfg.TRANSPORT_MODE == "amr":
        amr_ids = [f"AMR{i + 1}" for i in range(int(res.cfg.AMR_COUNT))]
    a_track = {a: _mover_track([(s, e, x, y) for a2, s, e, _, _, x, y, _, _ in at if a2 == a],
                               res.cfg.AMR_HOME + ":door", times) for a in amr_ids}
    a_jobs = {a: [(s, e, f"{task.replace('_', ' ').title()} {ent}") for a2, s, e, task, ent, *_ in at if a2 == a]
              for a in amr_ids}
    loc = res.cfg.LOCATIONS
    role_of = {w: role for role, ids in res.workers.items() for w in ids}
    charges = getattr(res, "amr_charges", None) or []      # [v0.9.1] (AMR, 충전 시작, 끝, 충전 전 배터리) — 3D 충전 표시
    out = []
    for t in times:
        st = state_at(res, t)
        rooms = {r: {"waiting": 0, "processing": 0, "by_process": {}, "ids": [], "shelf": 0} for r in ROOM_LAYOUT}
        virtual = dict.fromkeys(VIRTUAL_GROUPS, 0)
        for oid, o in st["orders"].items():
            if o["state"] == "Done":
                continue
            g = virtual_group(o)
            if g:
                virtual[g] += 1
                continue
            room = loc.get(o["process"], "Corridor")
            ends = move_endpoints(res.cfg, o["event"])
            if ends and o["event"].endswith("_END"):                 # 이동 도착 = 도착 위치에서 다음 작업 대기
                if ends[1].endswith(DOOR):                            # 문 앞 선반 (AMR 모드)
                    shelf_room = ends[1][:-len(DOOR)]
                    if shelf_room in rooms:
                        rooms[shelf_room]["shelf"] += 1
                        continue
                room = ends[1]
            r = rooms[room if room in rooms else "Corridor"]
            r["processing" if o["state"] == "Processing" else "waiting"] += 1
            key = f"{o['process']} ({o['state']})"
            r["by_process"][key] = r["by_process"].get(key, 0) + 1
            r["ids"].append(oid)
        workers = {}
        k_t = len(out)
        for w, task in st["workers"].items():
            room, mv = w_track[w][k_t] if w in w_track else (homes.get(w, "Corridor"), None)
            workers[w] = {"room": room, "task": task, "mv": mv}
        amrs = {}
        for a in amr_ids:
            room, mv = a_track[a][k_t]
            job = next((j for s, e, j in a_jobs[a] if s <= t + 1e-9 and (e is None or t < e)), None)
            lvl = next((l for a2, s, e, l in charges if a2 == a and s <= t + 1e-9 < e), None)
            if lvl is not None:
                job = f"Charging (battery {lvl:.0%} at start)"
            amrs[a] = {"room": room, "task": job, "mv": mv, "door": True, "charge": lvl}
        out.append({
            "t": t, "label": en_time(st["label"]), "wip": st["wip"],
            # [v0.8.3] 완료 = 측정 시작(워밍업 끝) 뒤 출하 (Status · KPIs 와 같음. 워밍업이 없으면 예전과 같음)
            "completed": bisect_right(done_t, t + 1e-9) - n_before,
            "late": len(st["late_orders"]), "resin_L": st["resin_L"],
            "machines": {u: {"state": s, "room": loc.get(_unit_process(u)[0], "Corridor")}
                         for u, s in st["machines"].items()},
            "workers": workers, "amrs": amrs, "queues": st["queues"], "rooms": rooms, "virtual": virtual,
            "charger": getattr(res.cfg, "AMR_CHARGER", "Print Room"),            # [v0.9.2] 충전소 방 (3D 충전 패드 위치)
            "jobs": {u: j for u, j in ((u, _job_at(g, t)) for u, g in jobs.items()) if j},   # 설비 -> 지금 작업
            # [v0.8.3] 앞 프레임 ~ 이 프레임 사이에 시작하고 끝난 작업 수 (세척 · UV 로드는 ~10분이라 30–60분 간격 프레임에
            #   상태로 안 잡힘 — 이름표에 'N done since last frame' 으로 보여 줌)
            "done": {u: n for u, n in ((u, _jobs_between(g, times[k_t - 1] if k_t else t, t)) for u, g in jobs.items()) if n},
        })
    return out


def _home_room(res, role):
    room = res.cfg.WORKER_HOME.get(role, "Corridor")              # 역할 기본 시작 위치 (config WORKER_HOME)
    return room if room in ROOM_LAYOUT else "Corridor"


def _split_loc(loc, rooms):
    """'Wash Room:door' -> (방 번호, 문 앞 여부)."""
    room = loc.split(":")[0]
    return (rooms.index(room) if room in rooms else rooms.index("Corridor")), int(loc.endswith(DOOR))


def replay_tracks(res, t0, t1):
    """
    실시간 Replay 용 이벤트 기반 궤적.
      workers : 작업자별 {room0, door0: 구간 시작 위치, slot·lane: 방 안 자리, segs: [[시작, 끝, 이동?, 출발 방, 출발 문?,
                도착 방, 도착 문?, 작업]]}. 이동(WALK·HANDOFF·RECEIVE·사람 운반)만 움직이고 작업 중·대기 중에는 제자리
      amrs    : AMR 별 {x0: 시작 문 위치(화면 x), segs: [[시작, 끝, 출발 x, 도착 x, 적재?, 적재·하역 h, 작업]]}
      jumps   : 이동 이벤트 없이 위치가 바뀐 경우 [[작업자 번호, 시각, 출발 방, 도착 방, 작업]] (distance 모드면 0건)
      machines: 설비별 상태 구간 [[시작, 끝, 상태 번호]] (machine_phases 그대로)
    방은 ROOM_LAYOUT 순번, 상태는 MACHINE_STATES 순번, 시각은 달력 h.
    """
    rooms = list(ROOM_LAYOUT)
    cfg = res.cfg
    order = [w for ids in res.workers.values() for w in ids]
    slot = {w: ids.index(w) for ids in res.workers.values() for w in ids}
    lane = {w: k for k, ids in enumerate(res.workers.values()) for w in ids}
    tasks = worker_tasks(res)
    home = getattr(res, "worker_home", None) or {}
    role_of = {w: role for role, ids in res.workers.items() for w in ids}
    loc0 = {w: home.get(w, _home_room(res, role_of[w])) for w in order}
    segs = {w: [] for w in order}
    for w, s, e, task, ent, a, b, n in tasks:
        if s < t0 and (e is not None and e <= t0):
            loc0[w] = b                                         # 구간 시작 전에 끝난 작업 -> 그 위치에 있음
            continue
        if s >= t1:
            continue
        label = f"{task} {ent}" + (f" ({n} parts)" if a != b and n else "")
        segs[w].append([round(s, 6), round(t1 if e is None else e, 6), int(a != b),
                        *_split_loc(a, rooms), *_split_loc(b, rooms), label])
    for w in order:                                             # 구간 시작에 진행 중인 작업이 있으면 그 출발 위치
        if segs[w] and segs[w][0][0] < t0:
            g = segs[w][0]
            loc0[w] = rooms[g[3]] + (DOOR if g[4] else "")
    jumps = [[order.index(j["worker"]), round(j["t"], 6), _split_loc(j["from"], rooms)[0], _split_loc(j["to"], rooms)[0],
              j["task"]] for j in worker_jumps(res, tasks) if t0 <= j["t"] <= t1]

    door_x = lambda loc: cfg.ROOM_DOOR_X_M[loc.split(":")[0]] / M_PER_UNIT
    amrs = {}
    if cfg.TRANSPORT_ENABLED and cfg.TRANSPORT_MODE == "amr":
        ids = [f"AMR{i + 1}" for i in range(cfg.AMR_COUNT)]
        x0 = {a: door_x(cfg.AMR_HOME) for a in ids}
        amrs = {a: [] for a in ids}
        for amr, s, e, task, ent, a, b, n, xfer in amr_tasks(res):
            if s < t0 and (e is not None and e <= t0):
                x0[amr] = door_x(b)
                continue
            if s >= t1 or amr not in amrs:
                continue
            label = f"{task} {ent}" + (f" ({n} parts)" if n else "")
            amrs[amr].append([round(s, 6), round(t1 if e is None else e, 6), round(door_x(a), 4), round(door_x(b), 4),
                              int(task != "AMR_MOVE"), round(xfer, 9), label])
        amrs = [{"id": a, "x0": round(x0[a], 4), "segs": amrs[a]} for a in ids]

    units = [u.name for u in res.units]
    mph = {u: [] for u in units}
    for name, state, s, e in res.machine_phases:
        if e > t0 and s < t1 and name in mph:
            mph[name].append([round(s, 6), round(e, 6), MACHINE_STATES.index(state)])
    room_geo = []
    for r in rooms:
        x = cfg.ROOM_DOOR_X_M.get(r)
        y0, y1 = ROOM_LAYOUT[r][1], ROOM_LAYOUT[r][3]
        room_geo.append({"doorX": None if x is None else round(x / M_PER_UNIT, 4),
                         "side": 1 if y0 >= ROOM_LAYOUT["Corridor"][3] else -1})
    return {
        "t0": t0, "t1": t1, "depth": cfg.ROOM_DEPTH_M / M_PER_UNIT, "roomGeo": room_geo,
        "workers": [{"id": w, "room0": _split_loc(loc0[w], rooms)[0], "door0": _split_loc(loc0[w], rooms)[1],
                     "slot": slot[w], "lane": lane[w], "segs": segs[w]} for w in order],
        "amrs": amrs or [],
        "jumps": jumps,
        "machines": [mph[u] for u in units],
    }


def amr_frame(res):
    """AMR 별 운반 횟수 · 빈 차 이동 · 운행 시간 (개발자용).
    [v0.8.3] 다른 KPI 처럼 측정 구간(워밍업 뒤)만: 측정 시작 뒤에 시작한 이동, 비율 분모 = 측정 구간 달력시간
    (예전에는 0 시부터 세어 장비 벽 바쁨 % 와 달랐다: 0.14% vs 0.2%)."""
    t0 = measure_start(res)
    rows = {}
    for amr, s, e, task, ent, a, b, n, xfer in amr_tasks(res):
        if e is None or s < t0:
            continue
        r = rows.setdefault(amr, {"AMR": amr, "Trips": 0, "Parts carried": 0, "Empty moves": 0, "Driving time (h)": 0.0})
        if task == "AMR_MOVE":
            r["Empty moves"] += 1
        else:
            r["Trips"] += 1
            r["Parts carried"] += n
        r["Driving time (h)"] += e - s
    for r in rows.values():
        r["Driving share (calendar)"] = r["Driving time (h)"] / (res.end_time - t0) if res.end_time > t0 else float("nan")
    return pd.DataFrame(sorted(rows.values(), key=lambda r: r["AMR"]))


# ------------------------------------------------------------------ 개발자용 표
UNIT_COLUMNS = {"unit": "Unit", "kind": "Type", "utilization": "Utilization (Running+Setup)", "jobs": "Jobs",
                "parts": "Parts", "parts_per_week": "Parts/week", "failures": "Failures",
                **{f"{s.lower()}_h": f"{s} (h)" for s in MACHINE_STATES}}


def unit_frame(res):
    df = pd.DataFrame(unit_table(res))
    if "kind" in df:
        df["kind"] = df["kind"].map(lambda v: KIND_EN.get(v, v))
    return df.rename(columns=UNIT_COLUMNS)


def stage_frame(res):
    return pd.DataFrame(order_stage_table(res))


def checks_frame(res):
    return en_checks(pd.DataFrame(cross_checks(res)))


def order_trace_table(res, order_id):
    df = pd.DataFrame(order_trace(res, order_id))
    if "time" in df:
        df["time"] = df["time"].map(en_time)
    return df


# ------------------------------------------------------------------ 그래프 급변 -> 로그 확인
# (일별 표 열, 화면 이름, 최소 변화량, 최소 변화율). 둘 다 넘으면 '급변'. Day 1 -> 2 는 빈 공장 시작 효과라 제외
SUDDEN_METRICS = (("throughput", "Throughput (orders/day)", 20, 0.30), ("wip_mean", "WIP (mean)", 15, 0.25),
                  ("printer_util", "Printer utilization", 0.10, 0.25), ("printer_queue_mean", "Printer queue (batches)", 0.5, 0.50),
                  ("washing_queue_mean", "Washer queue (loads)", 0.5, 0.50), ("uv_queue_mean", "UV queue (loads)", 0.5, 0.50))
_NO_CAUSE = "No obvious cause in the checks above - open the event log for that day"


def day_window(res, day):
    """일별 표의 day(1부터) -> (시작 h, 끝 h). daily_table 과 같은 구간."""
    t0 = measure_start(res)
    a = t0 + (int(day) - 1) * 24.0
    return a, min(a + 24.0, res.end_time)


def _day_facts(res, day):
    a, b = day_window(res, day)
    hours = {"Down": 0.0, "Maintenance": 0.0, "Blocked": 0.0}
    units = {k: set() for k in hours}
    for name, state, s, e in res.machine_phases:
        if state in hours and e > a and s < b:
            hours[state] += min(e, b) - max(s, a)
            units[state].add(name)
    return {"work_h": res.calendar.work_hours(a, b),
            "arrived": sum(a <= o.arrival_time < b for o in res.orders),
            "batches": sum(1 for x in res.batches if x.print_start is not None and a <= x.print_start < b),
            "hours": hours, "units": units}


def sudden_changes(res, daily):
    """
    일별 표에서 하루 사이에 확 바뀐 지점 -> 그날 로그에서 볼 단서 (그래프가 확 떨어지거나 올라오면 로그까지 확인).
    단서 = 근무시간 · 고장/정비/Blocked 시간 · 도착 주문 수 · 시작한 배치 수. 원인을 단정하지 않고 '확인할 곳'만 알려줌.
    """
    cols = ["Day", "Metric", "Compared with", "Previous", "This day", "Change", "Working hours (this day)", "Down / Maintenance (h)",
            "Blocked (h)", "Orders arrived (prev -> this)", "Batches started (prev -> this)", "Check first"]
    rows = []
    if daily is None or daily.empty:
        return pd.DataFrame(columns=cols)
    facts = {int(d): _day_facts(res, d) for d in daily["day"]}
    work_days = [d for d in facts if facts[d]["work_h"] >= 8]       # 주말·비근무일은 0 이 당연하므로 근무일끼리만 비교
    for col, label, floor, rel in SUDDEN_METRICS:
        if col not in daily:
            continue
        val = dict(zip(daily["day"].astype(int), pd.to_numeric(daily[col], errors="coerce")))
        for k in range(2, len(work_days)):                          # k = 1 은 Day 1 -> 2 (빈 공장 시작) -> 제외
            d0, d1 = work_days[k - 1], work_days[k]
            p, c = val[d0], val[d1]
            if pd.isna(p) or pd.isna(c) or abs(c - p) < floor or abs(c - p) < rel * max(abs(p), 1e-9):
                continue
            f, g = facts[d1], facts[d0]
            why = []
            dm = f["hours"]["Down"] + f["hours"]["Maintenance"]
            if dm >= 1:
                why.append(f"machine Down / Maintenance {dm:.1f} h ({', '.join(sorted(f['units']['Down'] | f['units']['Maintenance']))})")
            if f["hours"]["Blocked"] >= 1:
                why.append(f"printer Blocked {f['hours']['Blocked']:.1f} h")
            if f["arrived"] and g["arrived"] and abs(f["arrived"] - g["arrived"]) >= 0.25 * g["arrived"]:
                why.append(f"arrivals changed ({g['arrived']} -> {f['arrived']})")
            rows.append({"Day": d1, "Metric": label, "Compared with": f"Day {d0}" + (" (before weekend)" if d1 - d0 > 1 else ""),
                         "Previous": round(p, 3), "This day": round(c, 3),
                         "Change": f"{(c - p) / abs(p):+.0%}" if abs(p) > 1e-9 else "from 0",
                         "Working hours (this day)": round(f["work_h"], 1),
                         "Down / Maintenance (h)": round(dm, 1), "Blocked (h)": round(f["hours"]["Blocked"], 1),
                         "Orders arrived (prev -> this)": f"{g['arrived']} -> {f['arrived']}",
                         "Batches started (prev -> this)": f"{g['batches']} -> {f['batches']}",
                         "Check first": "; ".join(why) or _NO_CAUSE})
    return pd.DataFrame(rows, columns=cols).sort_values(["Day", "Metric"], ignore_index=True)


LOG_GROUPS = {"Machines (state changes, failures)": ("MACHINE",), "Batches": ("BATCH",), "Orders": ("ORDER",),
              "Workers": ("WORKER",), "Transport (AMR)": ("AMR",), "Loads (washer / UV)": ("LOAD",), "Parts": ("PART",)}


def log_window(res, day, groups=("MACHINE", "BATCH"), limit=400):
    """그 날(day)의 이벤트 로그 일부 (엔티티 종류로 거름). 한글이 든 detail 은 비움 (화면은 영어)."""
    a, b = day_window(res, day)
    rows = [{"Time": fmt_time(e.sim_time), "Event": e.event, "Entity": f"{e.entity_type} {e.entity_id}",
             "Resource": e.resource, "Process": e.process,
             "Detail": "" if HANGUL.search(str(e.detail)) else e.detail}
            for e in res.log.events if a <= e.sim_time < b and e.entity_type in groups]
    return pd.DataFrame(rows[:limit], columns=["Time", "Event", "Entity", "Resource", "Process", "Detail"]), len(rows)


def summarize(res):
    k = kpis(res)
    daily = pd.DataFrame(daily_table(res))
    return {
        "kpis": k,
        "resources": resource_table(res, k),
        "workers": worker_table(res),
        "help": help_table(res),
        "bottleneck": bottleneck(res),
        "daily": daily,
        "sudden": sudden_changes(res, daily),
        "state_hours": state_hours_table(res),
        "phases": phases_table(res),
        "units": [u.name for u in res.units],
        "unit_table": unit_frame(res),
        "amr_table": amr_frame(res),
        "transport_mode": res.cfg.TRANSPORT_MODE if res.cfg.TRANSPORT_ENABLED else "off",
        "stages": stage_frame(res),
        "checks": checks_frame(res),
        "order_jumps": order_jumps(res),
        "worker_jumps": pd.DataFrame(worker_jumps(res), columns=["worker", "t", "from", "to", "task", "entity"]),
        "end_time": res.end_time,
        "n_orders": len(res.orders),
        "n_batches": len(res.batches),
        "arrival_rate": res.cfg.arrival_rate_per_week,
        "printer_capacity_h": res.cfg.printer_capacity_h_per_week,
        "limits": {key: res.cfg.values[key] for key in LIMIT_KEYS},
    }
