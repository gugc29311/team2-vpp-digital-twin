# -*- coding: utf-8 -*-
"""
VPP 공정 시뮬레이션 (SimPy).

흐름
  주문 도착 -> Job Assignment(JA 담당) -> 부품 단위로 배치 형성(면적 S / 대기 T, 같은 재료)
  -> [배치] (Build Preparation) -> 프린터 대기열(src/scheduler/dispatch.py 규칙) -> 프린터 풀에서 사용 가능한 프린터 확보
     (고장·PM 도래 시 그 프린터는 정비로 보내고 다른 프린터 대기) -> VPP Build (무인운전: 밤에도 진행)
  -> ① 이동 + Part Removal(후공정 담당, 한 번의 점유)
  -> 세척: 로드 분할, 로드마다 ② 이동 -> 세척기 확보(정비 점검) -> 적재 -> 세척 -> 인출 (-> 세척액 교체)
  -> UV:   로드 분할, 로드마다 ③ 이동 -> UV 확보(정비 점검) -> 적재 -> 경화 -> 인출
  -> ④ 이동(UV 로드 수만큼) -> Support Removal(부품별) -> Surface Treatment(부품별)
  -> ⑤ 이동(검사원) -> Inspection(부품별, 불합격: 재출력 또는 폐기)
  -> ⑥ 이동(배치의 합격품, 검사실 -> 포장실) -> Packaging(검사원 겸직 / 포장 담당)

근무 캘린더 사용 시: 사람 작업·세척·UV·정비는 근무시간만 소비, 프린터 투입(적재)은 근무시간에만,
출력 자체는 PRINTER_UNATTENDED 이면 달력시간으로 연속 진행.

이동 (MOVE_TIME_MODE = "distance", 가정 배치도 ROOM_DOOR_X_M)
  - 작업자는 늘 어느 방의 작업 위치 또는 문 앞(복도)에 있다. 다른 곳의 작업을 시작하기 전에 빈손으로 걸어감 (WALK).
    작업은 그 장소에서 가장 가까운 빈 작업자에게 배정 (같으면 번호가 작은 사람)
  - 운반 TRANSPORT_MODE = "amr": 보내는 사람이 작업 위치 -> 문 앞 선반 (HANDOFF) -> AMR 이 빈 차로 출발 문까지 온 뒤
    (AMR_MOVE) 자동 적재 -> 복도 주행 -> 도착 문 앞 선반에 자동 하역 (TRANSPORT) -> 받는 사람이 선반 -> 작업 위치 (RECEIVE)
  - TRANSPORT_MODE = "worker": 받는 쪽 작업자가 출발 작업 위치 -> 도착 작업 위치까지 들고 감 (TRANSPORT)
  - 시간 = 거리 ÷ 속도 (+ 선반 놓기·꺼내기, AMR 적재·하역). 사람 이동은 근무시간만 소비, AMR 은 달력시간
MOVE_TIME_MODE = "fixed" 는 기존 방식 (운반 1회 = DEFAULT_TRANSPORT_TIME, 빈손 이동 없음 — 로직 테스트용).

큐·버퍼 상한 (parameters.py, None = 제한 없음 = 기존 동작과 완전히 같음)
  - SPARE_BUILD_PLATFORMS: 출력이 끝난 플랫폼은 탈거가 끝나야 빈 플랫폼으로 돌아옴. 프린터는 빈 플랫폼을 달아야 반납
    (없으면 Blocked). 빈 플랫폼 수 = 예비 수에서 시작하는 공용 풀 (플랫폼끼리는 바꿔 달 수 있음)
  - WIP_LIMIT: 주문은 투입 자리(공용 토큰)를 받아야 작업 배정 시작, 완료되면 반납 (CONWIP)
  - WASH_BUFFER_PARTS / UV_BUFFER_PARTS: 배치는 세척기 앞 선반 자리를 확보해야 탈거, UV기 앞 선반 자리를 확보해야
    세척 시작. 자리는 로드가 설비에 들어갈 때(WASHING_START / UV_CURING_START) 반납

실행 (프로젝트 최상위 폴더):  python main.py   |   python -m src.model.simulation
"""
import math
from dataclasses import dataclass, field

import simpy

from src.analysis.event_log import EventLog
from src.analysis.event_schema import (TRANSPORT_ROUTES, VIRTUAL_LOCATION, order_ids, process_of, route_parts,
                                       state_of)
from src.entities.batch import Batch
from src.entities.order import make_parts
from src.model.config import SimConfig
from src.utils.random_utils import mean
from src.model.order_source import (check_orders_for_config, estimate_build_time, load_orders, random_order, scan_hours,
                                     sample_part_geometry, size_factor)
from src.resources.resources import FactoryResources, worker_home, worker_speed
from src.scheduler import dispatch
from src.utils.calendar import make_calendar, make_due_calendar
from src.utils.packing import fits as plate_fits
from src.utils.random_utils import make_streams, sample

DOOR = ":door"          # 위치 표기 "방:door" = 그 방 문 앞 (복도)


@dataclass
class SimulationResult:
    cfg: SimConfig
    orders: list
    batches: list
    log: EventLog
    end_time: float
    calendar: object
    capacities: dict
    units: list            # 설비 객체 (고장·PM·세척액 교체 기록)
    resin_log: list        # (출력 시작 시각, 레진 mm³, 재출력 여부)
    printed_parts: list    # (출력 시작 시각, 재출력 여부)
    load_queue: list = field(default_factory=list)   # [설비, 대기 진입, 시작(None=대기 중)] 세척·UV 로드
    workers: dict = field(default_factory=dict)      # 역할 -> 작업자 개인 ID 목록 (JA1.., PP1.., QI1..)
    machine_phases: list = field(default_factory=list)  # (설비, 상태 6종, 시작, 끝) — [0, 종료] 를 빈틈없이 덮음
    worker_queue: list = field(default_factory=list)    # [역할, 요청, 작업 시작(None=대기 중)] 인력 대기
    unit_jobs: list = field(default_factory=list)       # (설비, 시작, 끝, 부품 수) 설비 대별 처리 기록
    amr_trips: list = field(default_factory=list)       # (AMR, 배정, 운반 시작, 끝, 출발 방, 도착 방, 부품 수)
    amr_queue: list = field(default_factory=list)       # [AMR 요청, 배정(None=대기 중)]
    worker_home: dict = field(default_factory=dict)     # 작업자 -> 시작 위치 (Replay 용)
    buffer_wait: list = field(default_factory=list)     # [버퍼 "wash"/"uv", 자리 대기 시작, 확보(None=대기 중)]
    help_log: list = field(default_factory=list)        # (지원자, 지원한 역할, 시작, 끝) 다기능 작업자 지원 구간
    amr_charges: list = field(default_factory=list)     # [v0.9.0] (AMR, 충전 시작, 끝, 충전 전 배터리 비율)
    corridor_jams: list = field(default_factory=list)   # [v0.9.0] (AMR/WORKER, 이동 주체, 이동 시작, 복도에서 기다린 달력 h, 그중 근무시간 h)


class VPPSimulation:
    def __init__(self, cfg: SimConfig, orders=None, verbose=False, keep_events=True, printer_only=False):
        """
        verbose      : 공정 추적을 화면에 출력
        keep_events  : 이벤트 로그 보관 (반복실험에서는 False 로 메모리 절약 — KPI 는 그대로 계산됨)
        printer_only : 프린터까지만 시뮬레이션 (포화 처리용량 측정용, 후공정 생략)
        """
        self.cfg = cfg
        self.env = simpy.Environment()
        self.rng = make_streams(cfg.RANDOM_SEED)
        self.cal = make_calendar(cfg)
        self.due_cal = make_due_calendar(cfg, self.cal)      # [v0.7.2] 납기는 고객 영업일 달력으로 셈
        self.res = FactoryResources(self.env, cfg, self.rng["failure"])
        self.log = EventLog(verbose, keep_events)
        self.printer_only = printer_only
        self.orders = list(orders) if orders is not None else None
        self.batches = []
        self.open_batches = {}            # 재료(또는 "ALL") -> 형성 중 배치
        self._batch_seq = 0
        self._expired = []                # [v0.7.0] T 가 지났지만 빈 프린터가 없어 열어 둔 배치 (지난 순서)
        self._pending_builds = 0          # [v0.7.0] 확정됐지만 아직 프린터 자리를 못 받은 배치 수 (준비·대기 중)
        self._request_seq = 0             # FCFS 우선순위 = 프린터 요청 순번
        self._n_done = 0
        self.resin_log = []
        self.printed_parts = []
        self.load_queue = []              # 세척·UV 로드 대기 구간 (keep_events 와 무관하게 기록 -> 대기 KPI)
        self.machine_phases = []          # 설비 상태 구간 (keep_events 와 무관하게 기록 -> 상태별 시간 KPI)
        self.worker_queue = []            # 인력 대기 구간 (요청 -> 첫 작업 시작, 근무시간 대기 포함) -> 인력 대기 KPI
        self.unit_jobs = []               # 설비 대별 처리 (출력 배치·세척/UV 로드) -> 장비 대별 처리량 KPI
        self.all_done = self.env.event()
        self._ps_cache = {}               # (대상 종류, 이벤트, 공정) -> (공정, 상태) — 주문 Current State 갱신용
        # 이동: 작업자·AMR 의 현재 위치 ("방" = 작업 위치, "방:door" = 그 방 문 앞 복도)
        self.walking = cfg.MOVE_TIME_MODE == "distance"
        # 시작 위치 = 사람별 설정 (WORKER_OVERRIDES) > 역할 기본값 (WORKER_HOME)
        self.worker_loc = {w: worker_home(cfg, w) for ids in self.res.workers.values() for w in ids}
        self.worker_home = dict(self.worker_loc)
        # 다기능 작업자 지원: 대기 중인 지원 요청 [역할, 이벤트, 작업 장소] (요청 순서) · 지원 기록
        self.help_wait = []
        self.help_log = []
        self.amr_loc = {a: cfg.AMR_HOME + DOOR for a in self.res.amr_ids}
        self.amr_trips = []
        self.amr_queue = []
        # [v0.9.0] AMR 충전: 남은 배터리 [h of 활동시간] (None = 배터리 모델링 안 함) · 충전 기록 (AMR, 시작, 끝, 충전 전 배터리 비율)
        self.amr_battery = ({a: float(cfg.AMR_BATTERY_ACTIVE_H) for a in self.res.amr_ids}
                            if cfg.AMR_BATTERY_ACTIVE_H is not None else None)
        self.amr_charges = []
        # [v0.9.0] 복도 혼잡: 칸 (방향, 번호) -> 용량 CORRIDOR_LANE_CAPACITY 자원 (처음 쓸 때 만듦) · 기다린 기록
        self.corridor = {} if cfg.CORRIDOR_LANE_CAPACITY is not None else None
        self.corridor_jams = []
        # 큐·버퍼 상한 (None = 없음). 프린터 용량 측정(printer_only)에서는 후공정이 없으므로 쓰지 않음
        on = not printer_only
        S = cfg.SPARE_BUILD_PLATFORMS
        self.platforms = (simpy.Container(self.env, capacity=max(1, cfg.VPP_PRINTER_COUNT + S), init=S)
                          if on and S is not None else None)              # 빈 빌드 플랫폼 (예비 수에서 시작)
        self.wip_tokens = (simpy.Container(self.env, capacity=cfg.WIP_LIMIT, init=cfg.WIP_LIMIT)
                           if on and cfg.WIP_LIMIT is not None else None)  # 공장 투입 자리 (CONWIP)
        self.buffers = {name: simpy.Container(self.env, capacity=cap, init=cap)
                        for name, cap in (("wash", cfg.WASH_BUFFER_PARTS), ("uv", cfg.UV_BUFFER_PARTS))
                        if on and cap is not None}                         # 세척기·UV기 앞 선반 빈 자리 [부품]
        self._held = {}                   # (버퍼, 배치 ID) -> 그 배치가 잡고 있는 선반 자리 수
        self.buffer_wait = []

    # =====================================================
    # 실행
    # =====================================================
    def run(self) -> SimulationResult:
        cfg, env = self.cfg, self.env
        if cfg.ORDER_SOURCE == "csv":
            if self.orders is None:
                self.orders = load_orders(cfg.ORDER_CSV_PATH)
            check_orders_for_config(self.orders, cfg)
            if not self.orders:
                self.all_done.succeed()
            env.process(self._csv_source())
            until = simpy.AnyOf(env, [self.all_done, env.timeout(cfg.SIMULATION_TIME)])
        else:
            self.orders = []
            env.process(self._random_source())
            until = cfg.SIMULATION_TIME
        env.run(until=until)
        for u in self.res.all_units:                  # 진행 중인 상태 구간을 종료 시각에서 닫음
            self._settle_setup(u, env.now)            # [v0.8.3] 출력 중에 끝나면 Setup -> Running 경계부터 넣음
            self._close_phase(u, env.now)
        caps = {name: self.res.capacity_of(name) for name, _ in FactoryResources.TRACKED}
        return SimulationResult(cfg, self.orders, self.batches, self.log, env.now, self.cal, caps,
                                self.res.all_units, self.resin_log, self.printed_parts, self.load_queue,
                                self.res.workers, self.machine_phases, self.worker_queue, self.unit_jobs,
                                self.amr_trips, self.amr_queue, self.worker_home, self.buffer_wait, self.help_log,
                                self.amr_charges, self.corridor_jams)

    # =====================================================
    # 공통 도구
    # =====================================================
    def _t(self, spec, stream="process"):
        """분포에서 시간(hour) 추출."""
        return sample(spec, self.rng[stream])

    def _pt(self, key, p):
        """
        부품당 작업시간 = 분포에서 뽑은 값 x 부품 크기 배율 (PART_TIME_SIZE_SCALING) [2026-12-14].
        난수는 _t 와 똑같이 1개만 씀 (배율은 곱하기만). 설정이 None 이면 배율 1 -> 예전과 같음.
        """
        return self._t(getattr(self.cfg, key)) * size_factor(self.cfg, key, p.area_mm2)

    def _log(self, t, entity_type, entity_id, event, resource="", detail="", ref=None, process=None):
        """
        이벤트 1줄 [명세서 10절 형식]. ref = 관련 주문·부품·배치·부품 목록 (order_id 열),
        process 생략 시 이벤트 이름으로 결정. 로그를 보관·출력하지 않으면(반복 실험) 계산 자체를 건너뜀.
        """
        if ref is not None and entity_type != "MACHINE":
            key = (entity_type, event, process)
            ps = self._ps_cache.get(key)
            if ps is None:
                ps = self._ps_cache[key] = (process or process_of(event), state_of(entity_type, event))
            self._update_order_state(ref, *ps)
            process = ps[0]
        if not self.log.active:
            return
        process = process or process_of(event)
        self.log.add(t, entity_type, entity_id, event, resource, detail, order_id=order_ids(ref),
                     process=process, location=self.cfg.LOCATIONS[process], state=state_of(entity_type, event))

    @staticmethod
    def _update_order_state(ref, process, state):
        """
        주문의 Current State 갱신 [명세서 4절]: 그 주문이 가장 최근에 움직인 공정·상태
        (state_at 의 주문 위치와 같은 규칙 — 부품이 여러 개면 가장 최근에 움직인 부품·배치 기준).
        로그 보관 여부와 무관하게 갱신 (반복 실험에서도 주문 객체의 상태는 맞게 유지).
        """
        if hasattr(ref, "parts"):                                  # Batch
            ref = ref.parts
        if isinstance(ref, (list, tuple)):
            for p in ref:
                o = p.order
                o.current_process, o.current_state = process, state
        else:
            o = ref.order if hasattr(ref, "order") else ref
            o.current_process, o.current_state = process, state

    # ---- 장비 상태 6종 [명세서 11절]: Idle / Setup / Running / Waiting / Down / Maintenance
    def _phase(self, unit, state, detail="", event=None, log=True, t=None):
        """
        설비 상태 전환 (t 생략 = 지금). 이전 상태 구간을 닫아 machine_phases 에 기록하고,
        log 면 이벤트 로그에 전환 이벤트 (기본 이름 <STATE>_START). 기록만 할 뿐 동작·난수에 영향 없음.
        """
        t = self.env.now if t is None else t
        self._settle_setup(unit, t)
        if state == unit.state:
            return
        self._close_phase(unit, t)
        unit.state, unit.state_since = state, t
        unit.run_at = None
        if log:
            self._log(t, "MACHINE", unit.name, event or f"{state.upper()}_START", unit.name, detail,
                      process=self._UNIT_PROCESS[unit.kind])

    def _settle_setup(self, unit, t):
        """
        [v0.8.3] 프린터 Setup -> Running 경계(run_at)가 t 보다 앞이면 그 경계를 먼저 구간 기록에 넣음.
        예전에는 경계를 출력이 끝난 뒤에야 기록해서, 출력 중에 실행이 끝나면 남은 출력 시간 전체가 Setup 으로 남았다.
        기록만 바꾸고 동작 · 난수 · 이벤트 순서는 그대로.
        """
        run_at = getattr(unit, "run_at", None)
        if unit.state == "Setup" and run_at is not None and run_at < t - 1e-12:
            self._close_phase(unit, run_at)
            unit.state, unit.state_since, unit.run_at = "Running", run_at, None

    def _pauses_off_hours(self, unit):
        """근무시간 외에 멈추는 처리인지 (세척·UV, 무인운전이 아닌 프린터)."""
        c = self.cfg
        return c.USE_WORK_CALENDAR and (unit.kind != "printer" or not c.PRINTER_UNATTENDED)

    def _close_phase(self, unit, t):
        """
        현재 상태 구간 [state_since, t] 기록. 근무시간 외에 멈추는 설비의 Running·Setup(세척·UV 적재·인출,
        무인운전이 아닌 프린터)은 멈춘 부분을 Waiting 으로 나눔.
        """
        s, state = unit.state_since, unit.state
        if t <= s + 1e-12:
            return
        if state not in ("Running", "Setup") or not self._pauses_off_hours(unit):
            self.machine_phases.append((unit.name, state, s, t))
            return
        cal, cur = self.cal, s
        while cur < t - 1e-12:
            if cal.is_open(cur):
                nxt, st = min(t, cur + cal.left_in_window(cur)), state
            else:
                nxt, st = min(t, cur + cal.until_open(cur)), "Waiting"
            if nxt <= cur:                                      # 부동소수 경계 보호
                nxt = t
            self.machine_phases.append((unit.name, st, cur, nxt))
            cur = nxt
        unit.state_since = t

    def _log_later(self, delay, unit, event, detail):
        """delay 뒤 설비 이벤트 1줄 (프린터 셋업 -> 출력 경계). 로그를 켰을 때만 사용 — 자원·난수를 건드리지 않음."""
        yield self.env.timeout(delay)
        self._log(self.env.now, "MACHINE", unit.name, event, unit.name, detail, process=self._UNIT_PROCESS[unit.kind])

    def _work(self, res_name, tasks, entity_type, entity_id, ref=None, process=None, on_start=None,
              fit_window=False):
        """
        작업자 1명을 잡고 tasks=[(작업명, 근무시간 h), ...] 를 순서대로 수행 (한 번의 점유).
        대기열(역할 단위, FIFO) -> 빈 사람 배정(개인 ID) -> 작업. 이벤트 resource 열 = 개인 ID.
        점유 구간은 역할 단위(가동률, busy)와 개인 단위(person_busy) 둘 다 기록.
        ref / process: 이벤트 로그 order_id · process 열 (_log 참고).
        on_start: 첫 작업이 실제로 시작되는 순간 호출 (설비 상태 Setup 전환용 — 기록만).
        fit_window: True 면 첫 작업은 지금 근무 구간(점심 전 · 퇴근 전) 안에 끝날 때만 시작하고,
                    아니면 다음 근무 구간 시작까지 기다림 [v0.7.4 출력 셋업: 퇴근 직전에 시작해 사람 없이 끝나지 않게]
        """
        t_req = self.env.now
        wait_rec = [res_name, t_req, None]
        self.worker_queue.append(wait_rec)
        dest0 = self._task_locs(tasks[0][0], process)[0] if tasks else None
        who, slot_role, slot = yield from self._acquire(res_name, dest0)
        t_got = self.env.now
        try:
            for i, (task, hours) in enumerate(tasks):
                carry = callable(hours)                           # 사람 속도에 따라 달라지는 이동 (운반)
                if carry:
                    hours = hours(who)
                a, b = self._task_locs(task, process)
                walked = yield from self._walk_to(who, slot_role, a, t_req if wait_rec[2] is None else None)
                if walked is not None and wait_rec[2] is None:
                    wait_rec[2] = walked                          # 대기 = 요청 -> 이 작업자가 움직이기 시작
                yield from self.cal.wait_open(self.env)          # 근무시간이 될 때까지 대기한 뒤 기록
                if fit_window and i == 0:
                    yield from self._wait_fit(hours)
                start = self.env.now
                wait = 0.0
                if wait_rec[2] is None:
                    wait_rec[2] = start
                    wait = start - t_req                         # 자원 대기 + 근무시간 대기
                self._log(start, entity_type, entity_id, f"{task}_START", who,
                          f"wait={wait:.2f}h" if wait > 1e-9 else "", ref, process)
                if i == 0 and on_start is not None:
                    on_start()
                rp = route_parts(task)
                if (carry and self.corridor is not None and self.cfg.CORRIDOR_WORKER_CARRY and rp
                        and rp[0] not in ("HANDOFF_", "RECEIVE_") and a != b):
                    # [v0.9.2] 사람이 직접 나르는 운반도 복도 칸마다 자리를 얻어야 지나감 (걷기와 같은 방식)
                    jam, jam_work = yield from self._travel(a, b, self._speed(who, self.cfg.CARRY_SPEED_M_S),
                                                            lambda h: self.cal.delay(self.env, h))
                    self._note_jam("WORKER", who, start, jam, jam_work)
                    hours += jam_work
                else:
                    yield from self.cal.delay(self.env, hours)
                self._log(self.env.now, entity_type, entity_id, f"{task}_END", who, "", ref, process)
                # 점유는 그 사람 역할 자리로 기록 (지원자는 자기 역할 자리를 비우고 왔으므로 자기 역할 가동률에 포함)
                self.log.add_busy(slot_role, start, self.env.now, hours)
                self.log.add_person_busy(who, slot_role, start, self.env.now, hours)
                if self.walking and b is not None:
                    self.worker_loc[who] = b
        finally:
            self._release(who, slot_role, slot, res_name, t_got)

    def _wait_fit(self, hours):
        """[v0.7.4] hours 가 지금 근무 구간 안에 다 들어갈 때까지 다음 구간 시작으로 넘김 (구간보다 긴 일은 그냥 시작)."""
        cal = self.cal
        if not hasattr(cal, "left_in_window") or hours > max(e - s for s, e in cal.windows) + 1e-9:
            return
        while True:
            left = cal.left_in_window(self.env.now)
            if left >= hours - 1e-9:
                return
            # 구간 끝까지 넘김. 근무 시작 1e-9h 직전처럼 wait_open 이 '열림'으로 보고 돌아오는 경계에서도
            # 시간이 꼭 흐르게 최소 EPS 만큼은 진행 (안 그러면 timeout(0) 무한 반복)
            yield self.env.timeout(max(left, cal.EPS))
            yield from cal.wait_open(self.env)

    # ---- 작업자 확보 · 반납 (다기능 작업자 지원 포함)
    def _acquire(self, res_name, dest):
        """
        역할 res_name 의 작업자 1명 확보 -> (작업자, 자리 역할, 자리 요청).
          - 기본: 역할 대기열(FIFO)에서 자리를 받고, 빈 사람 중 dest 에 가장 가까운 사람
          - 다기능 작업자: 자리가 없어 기다려야 할 때, 이 역할을 지원할 수 있는 다른 역할 사람이
            한가하면(자기 역할 대기열 비어 있음) 그 사람이 대신 맡음. 둘 중 먼저 되는 쪽 (비선점: 일을 끝까지 함)
          지원자가 설정되지 않은 역할은 기존 방식과 완전히 같음.
          - Pooled: 모든 일이 한 줄(먼저 온 순서)로 기다리고, 그 일을 할 줄 아는 빈 사람 중 가장 가까운 사람이 맡음.
            자리는 그 사람의 주 역할 자리로 기록 (역할별 가동률 = 주 역할이 같은 사람들의 가동률)
        """
        if self.res.pooled:                                          # Pooled: 역할 대기열 없이 할 줄 아는 사람 누구나
            ask = self.env.event()
            self.help_wait.append([res_name, ask, dest])
            self._offer_help()
            yield ask
            return ask.value
        resource = getattr(self.res, res_name)
        req = resource.request()
        if not req.triggered and self.res.helpers.get(res_name):
            ask = self.env.event()
            self.help_wait.append([res_name, ask, dest])
            self._offer_help()
            yield req | ask
            if req.triggered:                                         # 자기 역할 자리를 받음 -> 지원 요청 취소
                self._cancel_help(ask)
            else:                                                     # 지원자가 먼저 -> 역할 대기열에서 빠짐
                req.cancel()
                return ask.value
        else:
            yield req
        return self.res.take_worker(res_name, self._nearest(dest)), res_name, req

    def _release(self, who, slot_role, slot, res_name=None, t_got=None):
        """작업자 반납 (자리 역할의 빈 사람 + 자리). 지원이었으면 기록하고, 다른 지원 요청에 기회를 줌."""
        self.res.release_worker(slot_role, who)
        getattr(self.res, slot_role).release(slot)
        if res_name is not None and slot_role != res_name:
            self.help_log.append((who, res_name, t_got, self.env.now))
        if self.help_wait:
            self._offer_help()

    def _offer_help(self):
        """
        대기 중인 요청(먼저 온 순서)마다 지금 한가한 사람 중 작업 장소에 가장 가까운 사람을 붙임.
        cross = 다른 역할 지원자 / pooled = 그 일을 할 줄 아는 모든 사람 (같은 거리면 명단 순서).
        """
        for rec in list(self.help_wait):
            role, ask, dest = rec
            free = [w for w in self.res.helpers[role] if self.res.can_help(w)]
            if not free:
                continue
            near = self._nearest(dest)
            order = self.res.helpers[role]
            w = min(free, key=lambda h: ((near(h) if near else 0.0), order.index(h)))
            slot_role, slot = self.res.take_helper(w)
            self.help_wait.remove(rec)
            ask.succeed((w, slot_role, slot))

    def _cancel_help(self, ask):
        """지원 요청 취소. 이미 지원자가 붙었으면 (같은 순간 자기 역할 자리도 남) 지원자를 돌려보냄."""
        for rec in self.help_wait:
            if rec[1] is ask:
                self.help_wait.remove(rec)
                return
        if ask.triggered:
            self._release(*ask.value)

    # ---- 위치 · 거리 · 이동
    # AMR 모드에서 출발 방 작업 위치 -> 문 앞 선반까지 들고 나오는 사람 (보내는 쪽). 받는 쪽은 기존 규칙 그대로
    _SENDER = {"1_PRINT_TO_REMOVAL": "post_process_workers", "2_TO_WASHING": "post_process_workers",
               "3_TO_UV": "post_process_workers", "4_TO_SUPPORT": "post_process_workers",
               "5_TO_INSPECTION": "post_process_workers", "6_TO_PACKING": "quality_inspectors"}

    def _room(self, process):
        return self.cfg.LOCATIONS[process]

    def _dist(self, a, b):
        """위치 a -> b 이동 거리 [m]: 출발 깊이 + |문 위치 차이| + 도착 깊이 (문 앞이면 깊이 0)."""
        if a == b:
            return 0.0
        ra, rb = a.split(":")[0], b.split(":")[0]
        depth = self.cfg.ROOM_DEPTH_M
        if ra == rb:
            return depth                                     # 같은 방의 작업 위치 <-> 문
        X = self.cfg.ROOM_DOOR_X_M
        return (0.0 if a.endswith(DOOR) else depth) + abs(X[ra] - X[rb]) + (0.0 if b.endswith(DOOR) else depth)

    @staticmethod
    def _hours(meters, speed):
        return meters / speed / 3600.0

    def _speed(self, who, base):
        """작업자 who 의 이동 속도 [m/s] = 기본 속도 × 사람별 배율 (WORKER_OVERRIDES 의 speed, 기본 1.0)."""
        return base * worker_speed(self.cfg, who)

    def _carry_time(self, meters, extra=0.0):
        """짐 들고 meters 이동 + extra [h]. 누가 맡을지 정해진 뒤 그 사람 속도로 계산 (_work 가 호출)."""
        return lambda who: self._hours(meters, self._speed(who, self.cfg.CARRY_SPEED_M_S)) + extra

    def _task_locs(self, task, process=None):
        """작업 (시작 위치, 끝 위치). 실물 없는 단계(Virtual)는 (None, None)."""
        rp = route_parts(task)
        if rp:
            prefix, seg = rp
            o, d = (self._room(p) for p in TRANSPORT_ROUTES[seg])
            if prefix == "HANDOFF_":
                return o, o + DOOR
            if prefix == "RECEIVE_":
                return d + DOOR, d
            return o, d                                      # 사람이 직접 운반 (worker 모드)
        room = self._room(process or process_of(task))
        return (None, None) if room in (VIRTUAL_LOCATION, "Corridor") else (room, room)

    def _nearest(self, dest):
        """작업자 배정 기준: dest 까지 가까운 사람 (이동 모델이 꺼져 있으면 None = 번호 순)."""
        if not self.walking or dest is None:
            return None
        return lambda w: self._dist(self.worker_loc[w], dest)

    def _corridor_legs(self, a, b):
        """
        위치 a -> b 이동을 (앞 방 깊이 m, 복도 칸 목록 [(방향, 칸 번호, 길이 m)] (가는 순서), 뒤 방 깊이 m) 로 나눔.
        합 = _dist(a, b). 칸 k = 복도 [k·L, (k+1)·L) m. 같은 방이면 복도를 지나지 않음.
        """
        if a == b:
            return 0.0, [], 0.0
        ra, rb = a.split(":")[0], b.split(":")[0]
        depth = self.cfg.ROOM_DEPTH_M
        if ra == rb:
            return depth, [], 0.0
        X, L = self.cfg.ROOM_DOOR_X_M, float(self.cfg.CORRIDOR_SEGMENT_M)
        xa, xb = X[ra], X[rb]
        lo, hi = min(xa, xb), max(xa, xb)
        legs = []
        for k in range(int(math.floor(lo / L)), int(math.ceil(hi / L))):
            ov = min(hi, (k + 1) * L) - max(lo, k * L)
            if ov > 1e-12:
                legs.append((1 if xb > xa else -1, k, ov))
        if xb < xa:
            legs.reverse()
        return (0.0 if a.endswith(DOOR) else depth), legs, (0.0 if b.endswith(DOOR) else depth)

    def _lane(self, direction, k):
        key = (direction, k)
        r = self.corridor.get(key)
        if r is None:
            r = self.corridor[key] = simpy.Resource(self.env, capacity=int(self.cfg.CORRIDOR_LANE_CAPACITY))
        return r

    def _travel(self, a, b, speed, delay):
        """
        복도 혼잡을 반영한 이동 a -> b (CORRIDOR_LANE_CAPACITY 가 있을 때만 호출). 다음 칸을 먼저 잡은 뒤 지금 칸을 놓음.
        delay(hours) = 시간 보내는 방법 (AMR = 달력시간, 사람 = 근무시간). 반환: (기다린 달력 h, 그중 근무시간 h).
        """
        env, c = self.env, self.cfg
        pre, legs, post = self._corridor_legs(a, b)
        if pre > 0:
            yield from delay(self._hours(pre, speed))
        held, jam, jam_work = None, 0.0, 0.0
        try:
            for d, k, length in legs:
                lane = self._lane(d, k)
                t_req = env.now
                req = lane.request()
                yield req
                if env.now - t_req > 1e-12:
                    jam += env.now - t_req
                    jam_work += self.cal.work_hours(t_req, env.now)
                if held is not None:
                    held[0].release(held[1])
                held = (lane, req)
                yield from delay(self._hours(length, speed))
        finally:
            if held is not None:
                held[0].release(held[1])
        if post > 0:
            yield from delay(self._hours(post, speed))
        return jam, jam_work

    def _clock_delay(self, hours):
        """AMR: 달력시간 그대로."""
        if hours > 0:
            yield self.env.timeout(hours)

    def _note_jam(self, kind, who, start, jam, jam_work):
        if jam > 1e-12:
            self.corridor_jams.append((kind, who, round(start, 6), jam, jam_work))   # 이벤트 로그와 같은 6자리 (교차검증이 시각으로 찾음)

    def _walk_to(self, who, res_name, dest, t_req=None):
        """작업자 who 가 dest 에 없으면 빈손으로 걸어감 (WALK, 근무시간 소비). 반환: 걷기 시작 시각 (안 걸으면 None)."""
        here = self.worker_loc.get(who)
        if not self.walking or dest is None or here == dest:
            return None
        yield from self.cal.wait_open(self.env)
        start = self.env.now
        hours = self._hours(self._dist(here, dest), self._speed(who, self.cfg.WALK_SPEED_M_S))
        wait = start - t_req if t_req is not None else 0.0
        self._log(start, "WORKER", who, "WALK_START", who, f"{here}->{dest}" + (f" wait={wait:.2f}h" if wait > 1e-9 else ""))
        if self.corridor is None:
            yield from self.cal.delay(self.env, hours)
        else:                                                    # [v0.9.0] 복도 칸마다 자리를 얻어야 지나감
            jam, jam_work = yield from self._travel(here, dest, self._speed(who, self.cfg.WALK_SPEED_M_S),
                                                    lambda h: self.cal.delay(self.env, h))
            self._note_jam("WORKER", who, start, jam, jam_work)
            hours += jam_work                                    # 복도에서 기다리는 동안도 그 사람은 묶여 있음 (바쁜 시간 · 근무시간 기록에 포함)
        self._log(self.env.now, "WORKER", who, "WALK_END", who, "")
        self.log.add_busy(res_name, start, self.env.now, hours)
        self.log.add_person_busy(who, res_name, start, self.env.now, hours)
        self.worker_loc[who] = dest
        return start

    def _transport(self, res_name, entity_type, entity_id, segment, ref=None, then=()):
        """
        운반 구간 segment (TRANSPORT_ROUTES). res_name = 받는 쪽 역할, then = 받은 사람이 이어서 할 작업.
        TRANSPORT_ENABLED 가 False 면 then 만 수행.
        """
        c = self.cfg
        then = list(then)
        if not c.TRANSPORT_ENABLED:
            if then:
                yield from self._work(res_name, then, entity_type, entity_id, ref)
            return
        task = f"TRANSPORT_{segment}"
        if c.TRANSPORT_MODE == "worker":
            if c.MOVE_TIME_MODE == "fixed":
                hours = self._t(c.DEFAULT_TRANSPORT_TIME, "transport")
            else:
                hours = self._carry_time(self._dist(*self._task_locs(task)))
            yield from self._work(res_name, [(task, hours)] + then, entity_type, entity_id, ref)
            return
        # 작업 위치 <-> 문 앞 선반 (방 깊이) 을 짐 들고 이동 + 선반 놓기/꺼내기. 이동 부분은 맡은 사람 속도로 계산
        yield from self._work(self._SENDER[segment],
                              [(f"HANDOFF_{segment}",
                                self._carry_time(c.ROOM_DEPTH_M, self._t(c.SHELF_HANDLING_TIME, "transport")))],
                              entity_type, entity_id, ref)
        yield from self._amr_carry(segment, entity_type, entity_id, ref)
        yield from self._work(res_name, [(f"RECEIVE_{segment}",
                                          self._carry_time(c.ROOM_DEPTH_M, self._t(c.SHELF_HANDLING_TIME, "transport")))]
                              + then, entity_type, entity_id, ref)

    def _amr_carry(self, segment, entity_type, entity_id, ref):
        """
        AMR 운반: 가장 가까운 빈 AMR 이 출발 문까지 빈 차로 이동(AMR_MOVE) -> 선반에서 자동 적재 -> 복도 주행
        -> 도착 문 앞 선반에 자동 하역 (TRANSPORT, resource = AMR ID). AMR 은 근무시간과 무관하게 움직임.
        """
        c, env = self.cfg, self.env
        o, d = (self._room(p) for p in TRANSPORT_ROUTES[segment])
        src, dst = o + DOOR, d + DOOR
        rec = [env.now, None]
        self.amr_queue.append(rec)
        req = self.res.amrs.request()
        yield req
        free = self.res.amr_free
        amr = min(free, key=lambda a: (self._dist(self.amr_loc[a], src), self.res.amr_ids.index(a)))
        free.remove(amr)
        recharge = False
        try:
            if self.amr_battery is not None and c.AMR_PRECHECK_BATTERY:
                # [v0.9.2] 이 운반(빈 차 이동 + 적재 + 주행 + 하역)을 마칠 배터리가 모자라면 맡기 전에 먼저 충전
                need = ((self._dist(self.amr_loc[amr], src) + self._dist(src, dst)) / c.AMR_SPEED_M_S / 3600.0
                        + 2 * mean(c.AMR_TRANSFER_TIME))
                if self.amr_battery[amr] < need - 1e-12:
                    yield from self._amr_charge_now(amr)
            start = rec[1] = env.now
            if self.amr_loc[amr] != src:
                self._log(start, "AMR", amr, "AMR_MOVE_START", amr, f"{self.amr_loc[amr]}->{src}")
                if self.corridor is None:
                    yield env.timeout(self._hours(self._dist(self.amr_loc[amr], src), c.AMR_SPEED_M_S))
                else:
                    jam, jw = yield from self._travel(self.amr_loc[amr], src, c.AMR_SPEED_M_S, self._clock_delay)
                    self._note_jam("AMR", amr, start, jam, jw)
                self._log(env.now, "AMR", amr, "AMR_MOVE_END", amr, "")
                self.amr_loc[amr] = src
            t0 = env.now
            xfer = self._t(c.AMR_TRANSFER_TIME, "transport")
            self._log(t0, entity_type, entity_id, f"TRANSPORT_{segment}_START", amr, f"transfer={xfer:.9f}h", ref)
            if self.corridor is None:
                yield env.timeout(xfer + self._hours(self._dist(src, dst), c.AMR_SPEED_M_S) + xfer)
            else:
                yield env.timeout(xfer)
                jam, jw = yield from self._travel(src, dst, c.AMR_SPEED_M_S, self._clock_delay)
                self._note_jam("AMR", amr, t0, jam, jw)
                yield env.timeout(xfer)
            self._log(env.now, entity_type, entity_id, f"TRANSPORT_{segment}_END", amr, "", ref)
            self.amr_loc[amr] = dst
            n = len(ref) if isinstance(ref, (list, tuple)) else 1
            self.amr_trips.append((amr, start, t0, env.now, o, d, n))
            self.log.add_busy("amrs", start, env.now, self.cal.work_hours(start, env.now))
            recharge = self._amr_use_battery(amr, env.now - start)
        finally:
            if recharge:                                   # 충전이 끝날 때까지 이 AMR 은 풀에 돌아가지 않음 (자리 req 도 계속 잡음)
                env.process(self._amr_recharge(amr, req))
            else:
                free.append(amr)
                self.res.amrs.release(req)

    def _amr_use_battery(self, amr, active_h):
        """AMR 이 active_h 시간 움직인 만큼 배터리를 쓰고, 충전하러 가야 하면 True. 배터리를 모델링하지 않으면 항상 False."""
        if self.amr_battery is None:
            return False
        cap = float(self.cfg.AMR_BATTERY_ACTIVE_H)
        self.amr_battery[amr] = max(0.0, self.amr_battery[amr] - active_h)
        return self.amr_battery[amr] <= self.cfg.AMR_CHARGE_BELOW * cap + 1e-12

    def _amr_recharge(self, amr, req):
        """운반을 마친 뒤 충전: 충전소로 가서 충전한 다음 AMR 을 풀에 돌려줌."""
        try:
            yield from self._amr_charge_now(amr)
        finally:
            self.res.amr_free.append(amr)
            self.res.amrs.release(req)

    def _amr_charge_now(self, amr):
        """충전소(AMR_CHARGER 문 앞)로 빈 차 이동 -> 빈 만큼 비례해서 완충."""
        c, env = self.cfg, self.env
        cap = float(c.AMR_BATTERY_ACTIVE_H)
        dst = c.AMR_CHARGER + DOOR
        if self.amr_loc[amr] != dst:
            s = env.now
            self._log(s, "AMR", amr, "AMR_MOVE_START", amr, f"{self.amr_loc[amr]}->{dst}")
            hours = self._hours(self._dist(self.amr_loc[amr], dst), c.AMR_SPEED_M_S)
            if self.corridor is None:
                yield env.timeout(hours)
            else:
                jam, jw = yield from self._travel(self.amr_loc[amr], dst, c.AMR_SPEED_M_S, self._clock_delay)
                self._note_jam("AMR", amr, s, jam, jw)
            self._log(env.now, "AMR", amr, "AMR_MOVE_END", amr, "")
            self.amr_loc[amr] = dst
            self.log.add_busy("amrs", s, env.now, self.cal.work_hours(s, env.now))
            self.amr_battery[amr] = max(0.0, self.amr_battery[amr] - hours)
        level = self.amr_battery[amr] / cap
        t0 = env.now
        self._log(t0, "AMR", amr, "AMR_CHARGE_START", amr, f"battery={level:.4f}")
        yield env.timeout((1.0 - level) * float(c.AMR_FULL_CHARGE_H))
        self._log(env.now, "AMR", amr, "AMR_CHARGE_END", amr, "")
        self.amr_battery[amr] = cap
        self.amr_charges.append((amr, t0, env.now, level))

    def _get_unit(self, pool_name, for_id="", prefer=None):
        """
        설비 풀에서 지금 쓸 수 있는 설비 객체를 꺼낸다.
          - 캘린더 사용 시 적재는 근무시간에만 (밤에 반납된 설비라도 근무 시작까지 대기)
          - 꺼낸 설비가 고장·PM 도래면 그 설비는 정비 프로세스로 보내고 다른 설비를 다시 기다림 (비선점)
          - prefer(설비) 가 True 인 설비가 지금 비어 있으면 그 설비를 먼저 꺼냄 [v0.7.0 같은 레진 프린터 우선, 통 교체 시간이 있을 때만]
        꺼낸 설비는 Waiting (작업에 배정됐지만 근무시간·작업자 대기) — for_id = 배정된 배치·로드 (이벤트 상세).
        """
        pool = self.res.pools[pool_name]
        while True:
            if prefer is not None and len(pool.items) > 1:          # Store.get 은 맨 앞 설비를 바로 꺼냄
                i = next((k for k, u in enumerate(pool.items) if prefer(u)), None)
                if i:
                    pool.items.insert(0, pool.items.pop(i))
            unit = yield pool.get()
            self._phase(unit, "Waiting", for_id)
            if self.cfg.USE_WORK_CALENDAR:
                yield from self.cal.wait_open(self.env)
            if self.cfg.BREAKDOWN_ENABLED and unit.due(self.env.now):
                self.env.process(self._service_and_return(unit, pool))
                continue
            return unit

    _UNIT_PROCESS = {"printer": "VPP Build", "washing": "Washing", "uv_curing": "UV Curing"}

    def _service_and_return(self, unit, pool):
        """고장 수리 = Down (DOWN_START/END), PM = Maintenance (MAINTENANCE_START/END) — EquipmentUnit.log 의 fail/pm."""
        proc = self._UNIT_PROCESS[unit.kind]
        names = {"fail": ("Down", "DOWN"), "pm": ("Maintenance", "MAINTENANCE")}

        def on_event(kind, edge):
            state, name = names[kind]
            if edge == "start":
                self._phase(unit, state, event=f"{name}_START")
            else:
                self._log(self.env.now, "MACHINE", unit.name, f"{name}_END", unit.name, process=proc)

        do = None
        if self.res.can_do("maintenance_workers"):
            # [v0.7.4] 정비 인력이 와서 수리 · PM (사람을 기다리는 동안도 설비는 Down / Maintenance, 근무시간에만)
            task = {"fail": "EQUIPMENT_REPAIR", "pm": "EQUIPMENT_PM"}

            def do(kind, hours):
                yield from self._work("maintenance_workers", [(task[kind], hours)], "WORKER", unit.name, None, proc)
        yield from unit.service(self.env, self.cal, self.cfg.MAINTENANCE_IN_WORK_HOURS_ONLY, on_event, do)
        self._phase(unit, "Idle", log=False)                    # *_END 이벤트가 이미 Idle 을 뜻함
        yield pool.put(unit)

    def _clean_and_return(self, unit, pool):
        """세척액 교체 = Maintenance (CLEANING_START/END)."""
        self._phase(unit, "Maintenance", event="CLEANING_START")
        yield from unit.clean(self.env, self.cal, self._t(self.cfg.CLEANING_LIQUID_CHANGE_TIME))
        self._log(self.env.now, "MACHINE", unit.name, "CLEANING_END", unit.name, process="Washing")
        self._phase(unit, "Idle", log=False)
        yield pool.put(unit)

    # =====================================================
    # 주문 입력
    # =====================================================
    def _csv_source(self):
        for o in sorted(self.orders, key=lambda x: x.arrival_time):
            if o.arrival_time > self.env.now:
                yield self.env.timeout(o.arrival_time - self.env.now)
            self.env.process(self._order_flow(o))

    def _random_source(self):
        """도착간격 Exp(평균 = 주당 근무시간 / λ), 근무시간 기준으로 소비 (근무시간에만 도착)."""
        mean_iat = self.cal.hours_per_week / self.cfg.arrival_rate_per_week
        rng, idx = self.rng["orders"], 0
        while True:
            yield from self.cal.delay(self.env, rng.exponential(mean_iat))
            idx += 1
            o = random_order(idx, self.env.now, self.cfg, rng, self.due_cal)
            self.orders.append(o)
            self.env.process(self._order_flow(o))

    def _order_flow(self, o):
        o.received_time = self.env.now
        o.estimated_build_time = estimate_build_time(o.height_mm, self.cfg, o.area_mm2)   # 명세서 4절
        self._log(self.env.now, "ORDER", o.order_id, "ORDER_RECEIVED", "",
                  f"qty={o.quantity} material={o.material} due={o.due_date:.4f} priority={o.priority}", o)
        if self.wip_tokens is not None:                     # WIP 상한: 투입 자리를 받아야 작업 배정 시작
            if self.wip_tokens.level < 1:
                t_q = self.env.now
                self._log(t_q, "ORDER", o.order_id, "ORDER_RELEASE_QUEUE_ENTER", "", f"wip_limit={self.cfg.WIP_LIMIT}", o)
                yield self.wip_tokens.get(1)
                self._log(self.env.now, "ORDER", o.order_id, "ORDER_RELEASED", "", f"wait={self.env.now - t_q:.2f}h", o)
            else:
                yield self.wip_tokens.get(1)
        o.released_time = self.env.now
        if not self.printer_only:     # 프린터 용량 측정 시에는 JA 를 건너뜀 (JA 가 병목이 되어 용량을 과소 측정하지 않도록)
            yield from self._work("job_assignment_workers",
                                  [("JOB_ASSIGNMENT", self._t(self.cfg.JOB_ASSIGNMENT_TIME))], "ORDER", o.order_id, o)
        for p in make_parts(o):
            self._add_to_batch(p)

    # =====================================================
    # 배치 형성 (도착 순서대로 채움)
    # =====================================================
    def _is_urgent_part(self, part):
        """긴급 전용 배치로 보낼 부품인지 (URGENT_BATCH_MAX_WAIT_TIME 이 있을 때만)."""
        return self.cfg.URGENT_BATCH_MAX_WAIT_TIME is not None and part.order.is_urgent

    def _batch_key(self, part):
        key = part.material if self.cfg.BATCH_SAME_MATERIAL_ONLY else "ALL"
        return (key, "URGENT") if self._is_urgent_part(part) else key

    def _overflows(self, b, part):
        c = self.cfg
        if c.BUILD_PLATE_MAX_PARTS is not None and b.n_parts >= c.BUILD_PLATE_MAX_PARTS:
            return True
        if c.BUILD_PLATE_AREA_MM2 is not None and b.total_area + part.area_mm2 > c.BUILD_PLATE_AREA_MM2:
            return True
        if c.PLATE_PART_GAP_MM is not None and c.BUILD_PLATE_AREA_MM2 is not None:   # [2026-12-14] 실제로 놓이는지
            dims = [self._footprint(p) for p in b.parts + [part]]
            if all(dims) and not plate_fits(dims, math.sqrt(c.BUILD_PLATE_AREA_MM2), c.PLATE_PART_GAP_MM):
                return True
        return False

    @staticmethod
    def _footprint(p):
        """부품 바닥 (가로, 세로) — 카탈로그 주문만 있음 (없으면 None -> 면적 조건만 적용)."""
        w, d = getattr(p.order, "width_mm", None), getattr(p.order, "depth_mm", None)
        return (w, d) if w and d else None

    def _full_trigger(self, b):
        c = self.cfg
        if c.BUILD_PLATE_MAX_PARTS is not None and b.n_parts >= c.BUILD_PLATE_MAX_PARTS:
            return "PARTS"
        if c.BATCH_FILL_RATIO is not None and b.total_area >= c.BATCH_FILL_RATIO * c.BUILD_PLATE_AREA_MM2:
            return "AREA"
        return None

    def _add_to_batch(self, part):
        key = self._batch_key(part)
        b = self.open_batches.get(key)
        if b is not None and b.n_parts and self._overflows(b, part):
            self._close_batch(b, "OVERFLOW")
            b = None
        if b is None:
            self._batch_seq += 1
            urgent = self._is_urgent_part(part)
            b = Batch(f"B{self._batch_seq:05d}", part.material if self.cfg.BATCH_SAME_MATERIAL_ONLY else "MIXED",
                      self.env.now, urgent=urgent)
            self.open_batches[key] = b
            self.batches.append(b)
            self._log(self.env.now, "BATCH", b.batch_id, "BATCH_OPENED", "",
                      f"material={b.material}" + (" urgent" if urgent else ""), [part])
            wait = self.cfg.URGENT_BATCH_MAX_WAIT_TIME if urgent else self.cfg.BATCH_MAX_WAIT_TIME
            if wait is not None:
                self.env.process(self._batch_timer(b, wait))
        b.parts.append(part)
        part.batch, part.batched_time = b, self.env.now
        self._log(self.env.now, "PART", part.part_id, "ADDED_TO_BATCH", "", b.batch_id, part)
        trig = self._full_trigger(b)
        if trig:
            self._close_batch(b, trig)

    def _batch_timer(self, b, wait_spec):
        yield from self.cal.delay(self.env, self._t(wait_spec))
        if b.closed:
            return
        if self.cfg.BATCH_CLOSE_WHEN_PRINTER_FREE and not b.urgent:     # [v0.7.0] 빈 프린터가 생길 때까지 계속 채움
            self._expired.append(b)
            self._release_expired()
        else:
            self._close_batch(b, "TIME")

    def _printer_free(self):
        """지금 확정하면 바로 받을 프린터 자리가 있는지 (쓰는 자리 + 이미 확정돼 자리를 기다리는 배치 < 대수)."""
        r = self.res.vpp_printers
        return len(r.users) + self._pending_builds < r.capacity

    def _release_expired(self):
        """
        T 가 지난 배치를 빈 프린터 수만큼 확정. 고르는 순서는 프린터 순서 규칙을 따름 [v0.7.1]
          URGENT_FIRST: 긴급 부품이 든 판 먼저 / EDD: 가장 이른 납기가 빠른 판 먼저 / FCFS · SPT: T 가 먼저 지난 판 먼저
          (SPT 의 출력시간은 확정 뒤에 정해지므로 여기서는 FCFS 와 같음)
        """
        rule = self.cfg.DEFAULT_SCHEDULING_RULE
        while self._expired and self._printer_free():
            i = min(range(len(self._expired)), key=lambda k: self._expired_key(rule, k))
            b = self._expired.pop(i)
            if not b.closed:
                self._close_batch(b, "TIME")

    def _expired_key(self, rule, k):
        b = self._expired[k]
        if rule == "URGENT_FIRST":
            return (not b.has_urgent, k)
        if rule == "EDD":
            return (b.earliest_due, k)
        return (k,)

    def _close_batch(self, b, trigger):
        b.closed_time, b.trigger = self.env.now, trigger
        self._pending_builds += 1
        if b in self._expired:                   # T 가 지나 기다리다가 채움률·넘침으로 먼저 확정된 경우
            self._expired.remove(b)
        for k, v in list(self.open_batches.items()):
            if v is b:
                del self.open_batches[k]
        self._log(self.env.now, "BATCH", b.batch_id, "BATCH_CLOSED", "",
                  f"trigger={trigger} parts={b.n_parts} area={b.total_area:.0f}", b)
        self.env.process(self._batch_flow(b))

    # =====================================================
    # 배치 공정
    # =====================================================
    def _build_time(self, b):
        """
        (총 출력시간, 셋업 시간). 난수는 모드와 무관하게 셋업 1개 -> 층당 1개 (순서 불변, CRN 유지).
          height: 셋업 + 층수 x 층당 시간
          scan  : 셋업 + 층수 x 리코팅 + 레이저 스캔(부품 면적 x 충전률 x 그 부품 층수 합) [v0.7.0]
        """
        c = self.cfg
        if c.VPP_BUILD_TIME_MODE == "fixed":
            return self._t(c.VPP_BUILD_TIME), 0.0
        layers = math.ceil(round(b.max_height / c.LAYER_THICKNESS_MM, 9))
        setup = self._t(c.BUILD_SETUP_TIME)
        if c.VPP_BUILD_TIME_MODE == "scan":
            recoat = self._t(c.RECOAT_TIME_PER_LAYER)
            scan = scan_hours([(p.area_mm2, p.height_mm) for p in b.parts], c)
            return setup + layers * recoat + scan, setup
        return setup + layers * self._t(c.TIME_PER_LAYER), setup

    def _priority(self, b):
        return dispatch.priority(self.cfg.DEFAULT_SCHEDULING_RULE, b, self._request_seq)

    def _batch_flow(self, b):
        c, env = self.cfg, self.env
        prep = self._t(c.BUILD_PREPARATION_TIME)
        if prep > 0 and not self.printer_only:
            yield from self._work("job_assignment_workers", [("BUILD_PREPARATION", prep)], "BATCH", b.batch_id, b)

        # ---- VPP Build
        b.build_time, b.setup_time = self._build_time(b)
        self._request_seq += 1
        t_req = env.now
        self._log(env.now, "BATCH", b.batch_id, "PRINTER_QUEUE_ENTER", "vpp_printers", "", b)
        # 프린터 자리(req)는 보통 출력이 끝나면 바로 반납. 예비 플랫폼 상한이 있으면 빈 플랫폼을 달 때까지
        # _release_printer 가 들고 있다가 반납 (그동안 프린터 Blocked)
        req = self.res.vpp_printers.request(priority=self._priority(b))
        yield req
        self._pending_builds -= 1
        # 같은 레진 프린터 우선은 통 교체 시간이 있을 때만 (교체 비용이 없으면 예전처럼 풀 순서대로)
        same_resin = (lambda u: u.resin == b.material) if c.VAT_CHANGE_TIME is not None else None
        unit = yield from self._get_unit("vpp_printers", b.batch_id, prefer=same_resin)
        # [v0.7.0] 레진 통 교체: 걸린 레진과 다르면 셋업에 교체 시간 추가 (처음 장착은 교체 없음)
        if c.VAT_CHANGE_TIME is not None and unit.resin is not None and unit.resin != b.material \
                and not self.printer_only:
            extra = self._t(c.VAT_CHANGE_TIME)
            b.build_time += extra
            b.setup_time += extra
            b.vat_change = True
        unit.resin = b.material
        # [v0.7.0] 셋업 담당자: 그 사람이 와서 셋업을 시작하는 순간 출력 시작 (그동안 프린터 Waiting).
        #   사람은 셋업 시간(근무시간) 동안 점유. 프린터 쪽 출력시간·이벤트 순서는 예전과 같음
        #   [v0.7.4] SETUP_WITHIN_SHIFT: 근무 구간 안에 끝나는 셋업만 시작 (퇴근 · 점심 직전이면 다음 구간에)
        role = c.BUILD_SETUP_WORKER
        if role is not None and b.setup_time > 0 and not self.printer_only and self.res.can_do(role):
            started = env.event()
            # ref=None: 셋업은 사람·설비 일 -> 주문 상태(출력 중)를 덮어쓰지 않음
            env.process(self._work(role, [("BUILD_SETUP", b.setup_time)], "BATCH", b.batch_id, None, "VPP Build",
                                   on_start=started.succeed, fit_window=c.SETUP_WITHIN_SHIFT))
            yield started
        b.print_start, b.printer = env.now, unit.name
        self._log(env.now, "BATCH", b.batch_id, "VPP_BUILD_START", unit.name,
                  f"build={b.build_time:.2f}h wait={env.now - t_req:.2f}h" + (" vat_change" if b.vat_change else ""), b)
        # 장비 상태: 셋업(Setup) -> 층 출력(Running). 출력 대기는 기존대로 한 번 (총 시간·이벤트 순서 불변),
        # Setup -> Running 경계는 구간 기록에 넣고, 이벤트 로그에는 기록 전용 프로세스가 남김.
        attended = c.USE_WORK_CALENDAR and not c.PRINTER_UNATTENDED
        run_at = self.cal.add_work_hours(env.now, b.setup_time) if attended else env.now + b.setup_time
        if b.setup_time > 0:
            self._phase(unit, "Setup", b.batch_id)
            unit.run_at = run_at                          # [v0.8.3] 경계 시각 (_settle_setup)
            if self.log.active:
                env.process(self._log_later(run_at - env.now, unit, "RUNNING_START", b.batch_id))
        else:
            self._phase(unit, "Running", b.batch_id)
        self._record_print(b)
        if attended:
            yield from self.cal.delay(env, b.build_time)
        else:
            yield env.timeout(b.build_time)
        b.print_end = env.now
        unit.cum_op += b.build_time
        self._phase(unit, "Running", log=False, t=run_at)
        hold = self.platforms is not None
        if not hold:
            self._phase(unit, "Idle", b.batch_id)
            self.res.printer_pool.put(unit)
        self._log(env.now, "BATCH", b.batch_id, "VPP_BUILD_END", unit.name, "", b)
        self.log.add_busy("vpp_printers", b.print_start, b.print_end, b.build_time)
        self.unit_jobs.append((unit.name, b.print_start, b.print_end, b.n_parts))
        if hold:
            env.process(self._release_printer(unit, req, b))
        else:
            self.res.vpp_printers.release(req)
            self._release_expired()
        if self.printer_only:
            return

        good = []
        for p in b.parts:
            if c.PRINT_FAILURE_RATE > 0 and self.rng["quality"].random() < c.PRINT_FAILURE_RATE:
                self._reject(p, "PRINT_FAILED")
            else:
                good.append(p)
        if not good:
            if self.platforms is not None:                      # 전부 실패: 비울 부품이 없어 플랫폼 바로 빈 플랫폼으로
                self.platforms.put(1)
            return

        # ---- 세척기 앞 선반 자리 확보 (상한이 있을 때) -> ① 이동 + Part Removal (한 번의 점유) -> 플랫폼 비워짐
        yield from self._reserve("wash", b, len(good))
        removal = self._t(c.PART_REMOVAL_TIME) + sum(self._pt("PART_REMOVAL_TIME_PER_PART", p) for p in good)
        yield from self._transport("post_process_workers", "BATCH", b.batch_id, "1_PRINT_TO_REMOVAL", good,
                                   then=[("PART_REMOVAL", removal)])
        if self.platforms is not None:
            self.platforms.put(1)

        # ---- 세척 / UV (로드 단위). UV기 앞 선반 자리를 확보해야 세척 시작 (상한이 있을 때)
        yield from self._reserve("uv", b, len(good))
        yield from self._machine_stage(b, good, "washing_machines", c.WASHING_LOAD_CAPACITY,
                                       c.WASHING_TIME, "WASHING", "W", "2_TO_WASHING")
        # [v0.7.4] 세척 뒤 건조 (IPA 증발, 세척실 선반에서 사람 · 설비 없이 달력 시간). None = 바로 UV
        #   이벤트 로그에 DRYING_START / END (공정 = Washing) -> 주문 추적 · 시각 조회에서 건조 중으로 보임
        if c.DRYING_TIME is not None:
            dry = self._t(c.DRYING_TIME)
            self._log(self.env.now, "BATCH", b.batch_id, "DRYING_START", "", f"{dry:.2f}h", good)
            yield self.env.timeout(dry)
            self._log(self.env.now, "BATCH", b.batch_id, "DRYING_END", "", "", good)
        yield from self._machine_stage(b, good, "uv_curing_machines", c.UV_CURING_LOAD_CAPACITY,
                                       c.UV_CURING_TIME, "UV_CURING", "U", "3_TO_UV")

        # ---- ④ 이동 + Support Removal + Surface Treatment
        cap = c.UV_CURING_LOAD_CAPACITY
        for k in range(math.ceil(len(good) / cap)):
            yield from self._transport("post_process_workers", "LOAD", f"{b.batch_id}-U{k + 1}", "4_TO_SUPPORT",
                                       good[k * cap:(k + 1) * cap])
        # 주문의 Required Process 에 없는 후공정은 건너뜀 [명세서 4절] (기본값 = 전체 -> 기존과 동일)
        for p in good:
            if p.order.needs("Support Removal"):
                yield from self._work("post_process_workers",
                                      [("SUPPORT_REMOVAL", self._pt("SUPPORT_REMOVAL_TIME", p))], "PART", p.part_id, p)
        for p in good:
            if p.order.needs("Surface Treatment"):
                yield from self._work("post_process_workers",
                                      [("SURFACE_TREATMENT", self._pt("SURFACE_TREATMENT_TIME", p))], "PART", p.part_id, p)

        # ---- ⑤ 이동 + Inspection -> ⑥ 이동(합격품, 검사실 -> 포장실) + Packaging
        yield from self._transport("quality_inspectors", "BATCH", b.batch_id, "5_TO_INSPECTION", good)
        passed = []
        for p in good:
            ok = yield from self._inspect(p)
            if ok:
                passed.append(p)
        if not passed:
            return
        # 포장 담당이 있으면(주 역할 포장원, 또는 Pooled 에서 포장 기술 보유자) 포장 담당, 없으면 검사원 겸직
        has_packer = self.res.can_do("packers")
        packer = "packers" if has_packer else "quality_inspectors"   # 받는 쪽(포장 담당)이 이동
        yield from self._transport(packer, "BATCH", b.batch_id, "6_TO_PACKING", passed)
        for p in passed:
            if not has_packer:
                yield from self._pack(p, packer)                 # 검사원 겸직: 차례로 포장
            else:
                self.env.process(self._pack(p, packer))          # 포장 담당: 부품별 병렬 요청

    # ---- 큐·버퍼 상한 (parameters.py 의 SPARE_BUILD_PLATFORMS · WASH/UV_BUFFER_PARTS)
    def _release_printer(self, unit, req, b):
        """출력이 끝난 프린터: 빈 빌드 플랫폼을 달아야 다음 출력 가능. 빈 플랫폼이 없으면 그때까지 Blocked."""
        if self.platforms.level < 1:
            self._phase(unit, "Blocked", b.batch_id)
        yield self.platforms.get(1)
        self._phase(unit, "Idle", b.batch_id)
        self.res.printer_pool.put(unit)
        self.res.vpp_printers.release(req)
        self._release_expired()

    def _reserve(self, name, b, n):
        """배치 b 가 버퍼(wash/uv) 선반 자리 n 개를 확보 (용량보다 많으면 용량만큼 — 교착 방지). 상한 없으면 바로 통과."""
        buf = self.buffers.get(name)
        if buf is None:
            return
        k = min(n, buf.capacity)
        if buf.level < k:
            rec = [name, self.env.now, None]
            self.buffer_wait.append(rec)
            self._log(self.env.now, "BATCH", b.batch_id, f"{name.upper()}_BUFFER_FULL", "",
                      f"need={k} free={buf.level:g}", b)
            yield buf.get(k)
            rec[2] = self.env.now
        else:
            yield buf.get(k)
        self._held[(name, b.batch_id)] = k

    def _unreserve(self, name, b, n):
        """로드가 설비에 들어가면 그만큼 선반 자리 반납 (배치가 잡은 자리 안에서)."""
        buf, key = self.buffers.get(name), (name, b.batch_id)
        give = min(n, self._held.get(key, 0))
        if buf is not None and give:
            buf.put(give)
            self._held[key] -= give

    def _record_print(self, b):
        """출력 시작 시점 기록: 출력 부품(재출력 비중), 레진 소모."""
        c = self.cfg
        for p in b.parts:
            self.printed_parts.append((self.env.now, p.gen > 0))
            if c.RESIN_TRACKING and p.area_mm2 is not None and p.height_mm is not None:
                pure = p.area_mm2 * p.height_mm * sample(c.RESIN_FILL_RATIO, self.rng["resin"])
                p.resin_mm3 = pure * (1 + c.RESIN_SUPPORT_RATIO)
                self.resin_log.append((self.env.now, p.resin_mm3, p.gen > 0))

    def _machine_stage(self, b, parts, machine, load_cap, time_spec, task, tag, segment):
        loads = [parts[i:i + load_cap] for i in range(0, len(parts), load_cap)]
        procs = [self.env.process(self._machine_load(b, k, load, machine, time_spec, task, tag, segment))
                 for k, load in enumerate(loads)]
        yield self.env.all_of(procs)

    def _machine_load(self, b, k, load, machine, time_spec, task, tag, segment):
        """
        로드 1개: ②/③ 이동(작업자만) -> 설비 대기열 -> 설비 확보(정비 점검) -> 적재(작업자)
        -> 처리(근무시간) -> 인출(작업자) -> 설비 반납 (세척기는 N로드마다 세척액 교체 후 반납).
        설비 점유(가동률) = 적재~인출 [7번 정의].
        """
        c = self.cfg
        load_id = f"{b.batch_id}-{tag}{k + 1}"
        yield from self._transport("post_process_workers", "LOAD", load_id, segment, load)
        handling = self._t(c.LOAD_HANDLING_TIME)
        proc = self._t(time_spec)
        pool = self.res.pools[machine]
        process = process_of(task)                                    # Washing / UV Curing (적재·인출도 이 공정)
        self._log(self.env.now, "LOAD", load_id, f"{task}_QUEUE_ENTER", machine, "", load)
        wait_rec = [machine, self.env.now, None]
        self.load_queue.append(wait_rec)
        with getattr(self.res, machine).request() as req:
            yield req
            unit = yield from self._get_unit(machine, load_id)            # 설비 상태 Waiting
            start = self.env.now
            wait_rec[2] = start
            self._log(start, "LOAD", load_id, f"{task}_START", unit.name,
                      "parts=" + ",".join(p.part_id for p in load) if self.log.active else "", load)
            self._unreserve("wash" if machine == "washing_machines" else "uv", b, len(load))   # 선반 -> 설비 안
            setup = lambda: self._phase(unit, "Setup", load_id)          # 적재·인출 작업이 실제로 시작될 때
            if handling > 0:
                yield from self._work("post_process_workers", [("LOADING", handling / 2)], "LOAD", load_id,
                                      load, process, on_start=setup)
            self._phase(unit, "Running", load_id)                        # 근무시간 외 멈춤은 구간 기록에서 Waiting
            yield from self.cal.delay(self.env, proc)
            unit.cum_op += proc
            if handling > 0:
                self._phase(unit, "Waiting", load_id)                    # 인출 작업자·근무시간 대기
                yield from self._work("post_process_workers", [("UNLOADING", handling / 2)], "LOAD", load_id,
                                      load, process, on_start=setup)
            self._log(self.env.now, "LOAD", load_id, f"{task}_END", unit.name, "", load)
            self.log.add_busy(machine, start, self.env.now, self.cal.work_hours(start, self.env.now))
            unit.loads += 1
            self.unit_jobs.append((unit.name, start, self.env.now, len(load)))
            n = c.CLEANING_LIQUID_CHANGE_EVERY_LOADS
            if machine == "washing_machines" and n and unit.loads % n == 0:
                self.env.process(self._clean_and_return(unit, pool))
            else:
                self._phase(unit, "Idle", load_id)
                pool.put(unit)

    def _inspect(self, p):
        c, env = self.cfg, self.env
        t_req = env.now
        wait_rec = ["quality_inspectors", t_req, None]
        self.worker_queue.append(wait_rec)
        room = self._room("Inspection")
        who, slot_role, slot = yield from self._acquire("quality_inspectors", room)
        t_got = env.now
        try:
            walked = yield from self._walk_to(who, slot_role, room, t_req)
            wait_rec[2] = walked
            yield from self.cal.wait_open(env)               # 근무시간이 될 때까지 대기한 뒤 기록
            start = env.now
            wait = 0.0
            if wait_rec[2] is None:
                wait_rec[2], wait = start, start - t_req
            self._log(start, "PART", p.part_id, "INSPECTION_START", who,
                      f"wait={wait:.2f}h" if wait > 1e-9 else "", p)
            d = self._pt("INSPECTION_TIME", p)
            yield from self.cal.delay(env, d)
            defect = c.INSPECTION_FAILURE_RATE > 0 and self.rng["quality"].random() < c.INSPECTION_FAILURE_RATE
            self._log(env.now, "PART", p.part_id, "INSPECTION_END", who, "FAIL" if defect else "PASS", p)
            self.log.add_busy(slot_role, start, env.now, d)
            self.log.add_person_busy(who, slot_role, start, env.now, d)
        finally:
            self._release(who, slot_role, slot, "quality_inspectors", t_got)
        if defect:
            self._reject(p, "INSPECTION_FAILED")
        return not defect

    def _pack(self, p, role="packers"):
        yield from self._work(role, [("PACKAGING", self._pt("PACKAGING_TIME", p))], "PART", p.part_id, p)
        self._part_done(p)

    # =====================================================
    # 부품·주문 종료
    # =====================================================
    def _reject(self, p, reason):
        """
        실패/불량 부품: REWORK_ENABLED 면 재출력(Job Assignment 부터), 아니면 폐기.
        재출력 형상: REWORK_SAME_GEOMETRY True = 같은 부품, False = 분포에서 새로 추출(기존 검증 방식).
        """
        process = process_of(reason)                                  # VPP Build (출력 실패) / Inspection (검사 불량)
        self._log(self.env.now, "PART", p.part_id, reason, "", "", p)
        if self.cfg.REWORK_ENABLED:
            p.order.reworks += 1
            if self.cfg.REWORK_SAME_GEOMETRY:
                area, height = p.area_mm2, p.height_mm
            elif self.cfg.PART_CATALOG and p.order.product_id in self.cfg.PART_CATALOG:   # 같은 종류에서 새로 추출
                w, d, height = sample_part_geometry(self.cfg, p.order.product_id, self.rng["rework"])
                area = w * d
            else:
                area = sample(self.cfg.ORDER_AREA_MM2, self.rng["rework"])
                height = sample(self.cfg.ORDER_HEIGHT_MM, self.rng["rework"])
            self.env.process(self._rework(p.reprint(area, height)))
        else:
            p.order.parts_scrapped += 1
            self._log(self.env.now, "PART", p.part_id, "SCRAPPED", "", "", p, process)
            self._check_order(p.order, process)

    def _rework(self, q):
        yield from self._work("job_assignment_workers",
                              [("JOB_ASSIGNMENT_REWORK", self._t(self.cfg.JOB_ASSIGNMENT_TIME))], "PART", q.part_id, q)
        self._add_to_batch(q)

    def _part_done(self, p):
        p.order.parts_good += 1
        self._log(self.env.now, "PART", p.part_id, "PART_COMPLETED", "", "", p)
        self._check_order(p.order, "Packaging")

    def _check_order(self, o, process):
        """process = 주문을 끝낸 마지막 공정 (포장 완료 또는 폐기가 일어난 공정)."""
        if o.is_done and o.completed_time is None:
            o.completed_time = self.env.now
            self._log(self.env.now, "ORDER", o.order_id, "ORDER_COMPLETED", "", o.status, o, process)
            if self.wip_tokens is not None:                     # WIP 상한: 투입 자리 반납
                self.wip_tokens.put(1)
            self._n_done += 1
            if self.cfg.ORDER_SOURCE == "csv" and self._n_done == len(self.orders) \
                    and not self.all_done.triggered:
                self.all_done.succeed()


def run_simulation(cfg=None, orders=None, verbose=True):
    """팀원 1 초안과 같은 이름의 진입점: 설정 -> 실행 -> 결과."""
    cfg = cfg or SimConfig.from_parameters()
    return VPPSimulation(cfg, orders=orders, verbose=verbose).run()


if __name__ == "__main__":
    from src.analysis.kpi import print_summary
    print_summary(run_simulation())
