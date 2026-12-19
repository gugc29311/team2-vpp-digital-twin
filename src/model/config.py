# -*- coding: utf-8 -*-
"""
SimConfig: config/parameters.py 의 기본값을 담는 설정 객체.

왜 필요한가
  `from config.parameters import X` 는 import 순간 값이 고정되어,
  시나리오(Normal/High Demand)·반복실행·인원 비교처럼 값을 바꿔가며 돌릴 수 없다.
  모델은 항상 SimConfig 객체만 읽고, 실험 코드는 replace() 로 값을 바꾼다.

사용 예
  cfg = SimConfig.from_parameters()
  cfg2 = cfg.replace(SCENARIO="High Demand", POST_PROCESS_WORKER_COUNT=4, RANDOM_SEED=7)
"""
import copy
from dataclasses import dataclass, field

import config.parameters as P
from src.analysis.event_schema import PROCESSES
from src.resources.resources import ROLE_COUNT_KEY as _COUNT_KEY, WORKER_PREFIX, role_of
from src.scheduler.dispatch import RULES
from src.utils.random_utils import parse as parse_dist

_VALID_RULES = set(RULES)

# parameters.py 에 없는 새 설정의 기본값 (기존 동작 유지). parameters.py 에 같은 이름이 있으면 그 값이 우선.
#   URGENT_BATCH_MAX_WAIT_TIME : None = 긴급·일반 부품을 같은 배치에 섞음 (기존)
#                                분포   = 긴급 부품은 긴급 전용 배치로 모으고 이 대기 한도(T 조건)를 적용
#   SPARE_BUILD_PLATFORMS · WIP_LIMIT · WASH_BUFFER_PARTS · UV_BUFFER_PARTS : None = 큐·버퍼 상한 없음 (기존)
#   WORKER_HOME · WORKER_OVERRIDES : 작업자 시작 위치·사람별 속도 (기본 = 기존 고정 배치, 덮어쓰기 없음)
#   PART_CATALOG           : None = 예전처럼 ORDER_AREA_MM2 · ORDER_HEIGHT_MM 에서 크기 추출 [2026-12-14]
#   PART_TIME_SIZE_SCALING : None = 부품당 작업시간이 크기와 무관 (예전) [2026-12-14]
#   PLATE_PART_GAP_MM      : None = 배치는 면적 합만 확인 (예전). 숫자 = 실제 2D 로 놓이는지도 확인 [2026-12-14]
DEFAULTS = {"URGENT_BATCH_MAX_WAIT_TIME": None, "SPARE_BUILD_PLATFORMS": None, "WIP_LIMIT": None,
            "WASH_BUFFER_PARTS": None, "UV_BUFFER_PARTS": None,
            "WORKER_HOME": {"job_assignment_workers": "Print Room", "post_process_workers": "Post-processing Room",
                            "quality_inspectors": "Inspection Room", "packers": "Packing Room",
                            "printer_operators": "Print Room", "maintenance_workers": "Print Room"},
            "WORKER_OVERRIDES": {}, "WORKFORCE_MODE": "dedicated",
            "PART_CATALOG": None, "PART_TIME_SIZE_SCALING": None, "PLATE_PART_GAP_MM": None,
            # [v0.7.0] 없으면 예전 동작: 레진은 ORDER_MATERIALS, 셋업에 사람 없음, 통 교체 시간 없음
            "MATERIAL_FROM_CATALOG": False, "BUILD_SETUP_WORKER": None, "SETUP_WITHIN_SHIFT": False, "VAT_CHANGE_TIME": None,
            "BATCH_CLOSE_WHEN_PRINTER_FREE": False, "DUE_DATE_CALENDAR": None,
            "DRYING_TIME": None,                                   # [v0.7.4] None = 세척 뒤 바로 UV
            "PRINTER_CAPACITY_MEASURED_PRINTERS": None,            # [v0.7.4] None = 유효용량을 대수와 상관없이 그대로 씀
            "MAINTENANCE_WORKER_COUNT": 0,                         # [v0.7.4] 0 = 수리 · PM 에 사람 없음 (예전)
            "CLEANING_LIQUID_VOLUME_L": None,
            # [v0.9.0] 없으면 예전 동작: AMR 배터리 무한 (충전 없음)
            "AMR_BATTERY_ACTIVE_H": None, "AMR_CHARGE_BELOW": 0.2, "AMR_FULL_CHARGE_H": 2.0, "AMR_CHARGER": "Print Room",
            # [v0.9.0] 없으면 예전 동작: 복도 혼잡 없음
            "CORRIDOR_LANE_CAPACITY": None, "CORRIDOR_SEGMENT_M": 2.5,
            "CORRIDOR_WORKER_CARRY": False,                        # [v0.9.2] True = 사람이 직접 나르는 운반(worker 모드)도 복도 칸을 씀
            "AMR_PRECHECK_BATTERY": False,                         # [v0.9.2] True = 운반 맡기 전에 배터리가 모자라면 먼저 충전
            "DUE_DATE_SLACK_PER_EXTRA_PART_H": None}                                          # [v0.9.1] None = 납기 여유가 수량과 무관 (예전)                      # [v0.7.4] None = 세척액 사용량(L) 계산 안 함
_DIST_KINDS = {"const", "tri", "uniform", "exp"}
_STAFF_KEYS = {"JOB_ASSIGNMENT_WORKER_COUNT", "POST_PROCESS_WORKER_COUNT", "QUALITY_INSPECTOR_COUNT"}
_EQUIP_KEYS = {"mtbf", "repair", "pm_every", "pm", "pm_offsets"}


def _check_dists(name, val):
    """값 안의 분포 튜플(중첩 dict 포함)을 모두 형식 검사."""
    if isinstance(val, tuple) and val and val[0] in _DIST_KINDS:
        try:
            parse_dist(val)
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from None
    elif isinstance(val, dict):
        for k, v in val.items():
            _check_dists(f"{name}.{k}", v)


@dataclass(frozen=True)
class SimConfig:
    values: dict = field(default_factory=dict)

    @classmethod
    def from_parameters(cls):
        """parameters.py 의 대문자 변수 전체를 읽어 설정 객체 생성."""
        vals = copy.deepcopy(DEFAULTS)
        vals.update({k: copy.deepcopy(getattr(P, k)) for k in dir(P) if k.isupper()})
        cfg = cls(vals)
        cfg.validate()
        return cfg

    def replace(self, **overrides):
        """일부 값을 바꾼 새 설정 객체 (원본 불변). 없는 이름을 넣으면 오타로 보고 오류."""
        unknown = set(overrides) - set(self.values)
        if unknown:
            raise KeyError(f"알 수 없는 파라미터: {sorted(unknown)}")
        vals = dict(self.values)
        vals.update(overrides)
        cfg = SimConfig(vals)
        cfg.validate()
        return cfg

    def __getattr__(self, name):
        try:
            return self.values[name]
        except KeyError:
            raise AttributeError(name) from None

    # ------------------------------------------------------------ 파생값
    @property
    def arrival_rate_per_week(self):
        """λ [건/주]: ORDER_ARRIVAL_RATE_PER_WEEK 가 있으면 그 값, 없으면 SCENARIO 값."""
        if self.ORDER_ARRIVAL_RATE_PER_WEEK is not None:
            return float(self.ORDER_ARRIVAL_RATE_PER_WEEK)
        return float(self.SCENARIO_ARRIVAL_RATES[self.SCENARIO])

    @property
    def printer_capacity_h_per_week(self):
        """
        [v0.7.4] 부하율 ρ 의 분모 [h/주]. 유효용량(PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK)을 잰 대수
        (PRINTER_CAPACITY_MEASURED_PRINTERS)와 지금 대수가 다르면 대수에 비례해 맞춤 (2대 274.7 -> 3대 412.1).
        근무 달력(토요일 근무 등)을 바꾼 경우는 맞추지 않음 -> 그때 ρ 는 평일 달력 기준 (python -m src.analysis.capacity 로 다시 잼).
        """
        cap, n0 = self.PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK, self.PRINTER_CAPACITY_MEASURED_PRINTERS
        if cap is None or not n0:
            return cap
        return cap * int(self.VPP_PRINTER_COUNT) / n0

    # ------------------------------------------------------------ 검증
    def validate(self):
        """실행 전 설정 일관성 검사 (잘못된 조합은 조용히 넘어가지 않고 바로 알림)."""
        v = self.values
        for k, val in v.items():
            _check_dists(k, val)
        if int(v["VPP_PRINTER_COUNT"]) < 0:                # 프린터 0대 허용 (Level 5 극한 조건: 생산량 0)
            raise ValueError(f"VPP_PRINTER_COUNT 는 0 이상이어야 함 (현재 {v['VPP_PRINTER_COUNT']})")
        pooled = v["WORKFORCE_MODE"] == "pooled"                 # Pooled: 주 역할 0명이어도 그 일을 할 사람만 있으면 됨
        for k in ("WASHING_MACHINE_COUNT", "UV_CURING_MACHINE_COUNT",
                  "JOB_ASSIGNMENT_WORKER_COUNT", "POST_PROCESS_WORKER_COUNT", "QUALITY_INSPECTOR_COUNT",
                  "WASHING_LOAD_CAPACITY", "UV_CURING_LOAD_CAPACITY"):
            low = 0 if pooled and k in _STAFF_KEYS else 1
            if int(v[k]) < low:
                raise ValueError(f"{k} 는 {low} 이상이어야 함 (현재 {v[k]})")
        for k in ("PACKER_COUNT", "PRINTER_OPERATOR_COUNT", "MAINTENANCE_WORKER_COUNT"):
            if int(v[k]) < 0:
                raise ValueError(f"{k} 는 0 이상")
        # 큐·버퍼 상한: None = 제한 없음. 예비 플랫폼은 0 허용, 나머지는 1 이상 (0 이면 아무것도 못 지나감)
        for k, low in (("SPARE_BUILD_PLATFORMS", 0), ("WIP_LIMIT", 1), ("WASH_BUFFER_PARTS", 1), ("UV_BUFFER_PARTS", 1)):
            if v[k] is not None and (int(v[k]) != v[k] or v[k] < low):
                raise ValueError(f"{k} 는 None 또는 {low} 이상의 정수 (현재 {v[k]!r})")
        if v["ORDER_SOURCE"] not in ("csv", "random"):
            raise ValueError("ORDER_SOURCE 는 'csv' 또는 'random'")
        # random 모드는 주문마다 면적·높이·납기 여유·수량을 항상 추출 -> 분포가 반드시 있어야 함
        # (재출력 형상을 새로 추출하는 경우도 면적·높이 분포 사용)
        need = []
        if v["ORDER_SOURCE"] == "random":
            need += ([] if v.get("PART_CATALOG") else ["ORDER_AREA_MM2", "ORDER_HEIGHT_MM"]) + [
                     "ORDER_QUANTITY", "DUE_DATE_SLACK_NORMAL", "DUE_DATE_SLACK_URGENT"]
        if v["REWORK_ENABLED"] and not v["REWORK_SAME_GEOMETRY"] and not v.get("PART_CATALOG"):
            need += ["ORDER_AREA_MM2", "ORDER_HEIGHT_MM"]
        for k in dict.fromkeys(need):
            if not (isinstance(v[k], tuple) and v[k] and v[k][0] in _DIST_KINDS):
                raise ValueError(f"{k}: 분포 정의 필요 (현재 {v[k]!r}) — random 모드/재출력 새 추출에서 사용")
        self._check_catalog(v)
        if v["ORDER_ARRIVAL_RATE_PER_WEEK"] is None and v["SCENARIO"] not in v["SCENARIO_ARRIVAL_RATES"]:
            raise ValueError(f"SCENARIO '{v['SCENARIO']}' 가 SCENARIO_ARRIVAL_RATES 에 없음")
        missing = [p for p in PROCESSES if p not in v["LOCATIONS"]]
        if missing:
            raise ValueError(f"LOCATIONS 에 공정 위치가 없음: {missing}")
        if v["DEFAULT_SCHEDULING_RULE"] not in _VALID_RULES:
            raise ValueError(f"DEFAULT_SCHEDULING_RULE 는 {sorted(_VALID_RULES)} 중 하나")
        if v["VPP_BUILD_TIME_MODE"] not in ("fixed", "height", "scan"):
            raise ValueError("VPP_BUILD_TIME_MODE 는 'fixed', 'height', 'scan' 중 하나")
        if v["VPP_BUILD_TIME_MODE"] == "scan":                     # [v0.7.0] 레이저 스캔 출력시간
            for k in ("LAYER_THICKNESS_MM", "SCAN_SPEED_MM_S", "HATCH_SPACING_MM"):
                if not float(v[k]) > 0:
                    raise ValueError(f"{k} 는 양수 (scan 모드)")
            r = v["SCAN_FILL_RATIO"]
            if r is not None and not 0 < float(r) <= 1:
                raise ValueError("SCAN_FILL_RATIO 는 None 또는 0 초과 1 이하")
        if v["BUILD_PLATE_MAX_PARTS"] is None and v["BUILD_PLATE_AREA_MM2"] is None \
                and v["BATCH_MAX_WAIT_TIME"] is None:
            raise ValueError("배치 확정 조건이 하나도 없음 (부품 수·면적·대기시간 중 하나는 필요)")
        if v["BATCH_FILL_RATIO"] is not None and v["BUILD_PLATE_AREA_MM2"] is None:
            raise ValueError("BATCH_FILL_RATIO 를 쓰려면 BUILD_PLATE_AREA_MM2 가 필요")
        for k in ("PRINT_FAILURE_RATE", "INSPECTION_FAILURE_RATE"):
            if not 0.0 <= v[k] < 1.0:
                raise ValueError(f"{k} 는 0 이상 1 미만")
        if v["BREAKDOWN_ENABLED"]:
            for eq in ("printer", "washing", "uv_curing"):
                p = v["EQUIPMENT_FAILURE"].get(eq)
                if p is None or set(p) != _EQUIP_KEYS:
                    raise ValueError(f"EQUIPMENT_FAILURE['{eq}'] 는 {sorted(_EQUIP_KEYS)} 키가 모두 필요")
                if p["mtbf"] <= 0 or p["pm_every"] <= 0:
                    raise ValueError(f"EQUIPMENT_FAILURE['{eq}']: mtbf, pm_every 는 양수")
        if v["CLEANING_LIQUID_CHANGE_EVERY_LOADS"] is not None and v["CLEANING_LIQUID_CHANGE_EVERY_LOADS"] < 1:
            raise ValueError("CLEANING_LIQUID_CHANGE_EVERY_LOADS 는 1 이상 또는 None")
        if v["TRANSPORT_MODE"] not in ("amr", "worker"):
            raise ValueError("TRANSPORT_MODE 는 'amr' 또는 'worker'")
        if v["MOVE_TIME_MODE"] not in ("distance", "fixed"):
            raise ValueError("MOVE_TIME_MODE 는 'distance' 또는 'fixed'")
        if v["TRANSPORT_MODE"] == "amr" and v["MOVE_TIME_MODE"] != "distance":
            raise ValueError("TRANSPORT_MODE='amr' 는 MOVE_TIME_MODE='distance' 와 함께 써야 함 (AMR 주행시간 = 거리 ÷ 속도)")
        if v["MOVE_TIME_MODE"] == "distance":
            rooms = {r for r in v["LOCATIONS"].values() if r not in ("Virtual", "Corridor")}
            miss = sorted(rooms - set(v["ROOM_DOOR_X_M"]))
            if miss:
                raise ValueError(f"ROOM_DOOR_X_M 에 방 문 위치가 없음: {miss}")
            for k in ("WALK_SPEED_M_S", "CARRY_SPEED_M_S", "AMR_SPEED_M_S"):
                if not v[k] > 0:
                    raise ValueError(f"{k} 는 양수")
            if v["ROOM_DEPTH_M"] < 0:
                raise ValueError("ROOM_DEPTH_M 는 0 이상")
        self._check_workers(v)
        if not isinstance(v["BATCH_CLOSE_WHEN_PRINTER_FREE"], bool):   # [v0.7.0]
            raise ValueError("BATCH_CLOSE_WHEN_PRINTER_FREE 는 True/False")
        r = v["BUILD_SETUP_WORKER"]                                 # [v0.7.0]
        if r is not None and r not in WORKER_PREFIX:
            raise ValueError(f"BUILD_SETUP_WORKER 는 None 또는 {sorted(WORKER_PREFIX)} 중 하나 (현재 {r!r})")
        if r is not None and v["WORKFORCE_MODE"] != "pooled" and int(v[_COUNT_KEY[r]]) < 1:
            raise ValueError(f"BUILD_SETUP_WORKER='{r}' 인데 {_COUNT_KEY[r]} 가 0")
        if v["MATERIAL_FROM_CATALOG"] and v.get("PART_CATALOG"):
            miss = [k for k, s in v["PART_CATALOG"].items() if not s.get("resin")]
            if miss:
                raise ValueError(f"MATERIAL_FROM_CATALOG: PART_CATALOG 에 resin 이 없는 종류 {miss}")
        if v["TRANSPORT_MODE"] == "amr":
            if int(v["AMR_COUNT"]) < 1:
                raise ValueError("AMR_COUNT 는 1 이상 (AMR 모드)")
            if v["AMR_HOME"] not in v["ROOM_DOOR_X_M"]:
                raise ValueError("AMR_HOME 은 ROOM_DOOR_X_M 의 방 이름")
            if v["AMR_BATTERY_ACTIVE_H"] is not None:                  # [v0.9.0] AMR 충전
                if not v["AMR_BATTERY_ACTIVE_H"] > 0:
                    raise ValueError("AMR_BATTERY_ACTIVE_H 는 None 또는 양수 [h]")
                if not 0 <= v["AMR_CHARGE_BELOW"] < 1:
                    raise ValueError("AMR_CHARGE_BELOW 는 0 이상 1 미만 (남은 배터리 비율)")
                if not v["AMR_FULL_CHARGE_H"] > 0:
                    raise ValueError("AMR_FULL_CHARGE_H 는 양수 [h]")
                if v["AMR_CHARGER"] not in v["ROOM_DOOR_X_M"]:
                    raise ValueError("AMR_CHARGER 는 ROOM_DOOR_X_M 의 방 이름")
        extra = v["DUE_DATE_SLACK_PER_EXTRA_PART_H"]                   # [v0.9.1] 주문 부품 수에 따라 납기 늘리기
        if extra is not None and (isinstance(extra, bool) or not isinstance(extra, (int, float)) or extra < 0):
            raise ValueError("DUE_DATE_SLACK_PER_EXTRA_PART_H 는 None 또는 0 이상의 숫자 (근무시간)")
        if v["CORRIDOR_LANE_CAPACITY"] is not None:                    # [v0.9.0] 복도 혼잡
            n = v["CORRIDOR_LANE_CAPACITY"]
            if isinstance(n, bool) or not isinstance(n, int) or n < 1:
                raise ValueError("CORRIDOR_LANE_CAPACITY 는 None 또는 1 이상의 정수")
            if not v["CORRIDOR_SEGMENT_M"] > 0:
                raise ValueError("CORRIDOR_SEGMENT_M 는 양수 [m]")
            if v["MOVE_TIME_MODE"] != "distance":
                raise ValueError("CORRIDOR_LANE_CAPACITY 는 MOVE_TIME_MODE='distance' 와 함께 써야 함 (칸마다 거리 ÷ 속도)")
        for k in ("CORRIDOR_WORKER_CARRY", "AMR_PRECHECK_BATTERY"):     # [v0.9.2]
            if not isinstance(v[k], bool):
                raise ValueError(f"{k} 는 True/False")
        if v["CORRIDOR_WORKER_CARRY"] and v["CORRIDOR_LANE_CAPACITY"] is None:
            raise ValueError("CORRIDOR_WORKER_CARRY 는 CORRIDOR_LANE_CAPACITY 를 켠 경우에만 쓸 수 있음")
        if v["AMR_PRECHECK_BATTERY"] and v["AMR_BATTERY_ACTIVE_H"] is None:
            raise ValueError("AMR_PRECHECK_BATTERY 는 AMR_BATTERY_ACTIVE_H 를 켠 경우에만 쓸 수 있음")
        if v["USE_WORK_CALENDAR"]:
            for s, e in v["WORK_WINDOWS"]:
                if not 0 <= s < e <= 24:
                    raise ValueError(f"WORK_WINDOWS 구간 오류: {(s, e)}")
        dc = v["DUE_DATE_CALENDAR"]                                    # [v0.7.2]
        if dc is not None:
            if not isinstance(dc, dict) or not 1 <= int(dc.get("days", 0)) <= 7 or not dc.get("windows"):
                raise ValueError("DUE_DATE_CALENDAR 는 None 또는 {'days': 1~7, 'windows': [(시작, 끝), ...]}")
            for s, e in dc["windows"]:
                if not 0 <= s < e <= 24:
                    raise ValueError(f"DUE_DATE_CALENDAR 구간 오류: {(s, e)}")

    @staticmethod
    def _check_workers(v):
        """작업자 시작 위치·사람별 덮어쓰기·배치 방식 검사."""
        if v["WORKFORCE_MODE"] not in ("dedicated", "cross", "pooled"):
            raise ValueError("WORKFORCE_MODE 는 'dedicated', 'cross', 'pooled' 중 하나")
        if v["WORKFORCE_MODE"] == "pooled":
            # 꼭 필요한 일(작업 배정·후공정·검사)마다 할 줄 아는 사람이 1명 이상
            people = [f"{WORKER_PREFIX[r]}{i + 1}" for r, k in _COUNT_KEY.items() for i in range(int(v[k]))]
            for need in ("job_assignment_workers", "post_process_workers", "quality_inspectors"):
                if not any(role_of(w) == need or need in (v["WORKER_OVERRIDES"].get(w) or {}).get("skills", ())
                           for w in people):
                    raise ValueError(f"Pooled: '{need}' 일을 할 수 있는 사람이 없음")
        rooms = set(v["ROOM_DOOR_X_M"])
        home = v["WORKER_HOME"]
        miss = sorted(set(WORKER_PREFIX) - set(home))
        if miss:
            raise ValueError(f"WORKER_HOME 에 역할이 빠짐: {miss}")
        for role, room in home.items():
            if role not in WORKER_PREFIX:
                raise ValueError(f"WORKER_HOME: 없는 역할 '{role}' (가능: {sorted(WORKER_PREFIX)})")
            if room not in rooms:
                raise ValueError(f"WORKER_HOME['{role}']: '{room}' 는 ROOM_DOOR_X_M 의 방 이름이 아님")
        # 인원수보다 큰 번호(예: 2명인데 PP3)는 오류 대신 무시 -> 인원을 줄여 비교하는 실험도 그대로 돌아감
        for wid, o in v["WORKER_OVERRIDES"].items():
            if role_of(wid) is None:
                raise ValueError(f"WORKER_OVERRIDES: '{wid}' 는 작업자 ID 형식이 아님 (예: PP2, QI1)")
            if not isinstance(o, dict) or set(o) - {"home", "speed", "skills"}:
                raise ValueError(f"WORKER_OVERRIDES['{wid}']: {{'home': 방, 'speed': 배율, 'skills': [역할]}} 형식만 가능")
            for r in o.get("skills", ()):
                if r not in WORKER_PREFIX:
                    raise ValueError(f"WORKER_OVERRIDES['{wid}']['skills']: 없는 역할 '{r}' (가능: {sorted(WORKER_PREFIX)})")
            if o.get("home") is not None and o["home"] not in rooms:
                raise ValueError(f"WORKER_OVERRIDES['{wid}']['home']: '{o['home']}' 는 ROOM_DOOR_X_M 의 방 이름이 아님")
            if "speed" in o and not (isinstance(o["speed"], (int, float)) and o["speed"] > 0):
                raise ValueError(f"WORKER_OVERRIDES['{wid}']['speed']: 양수여야 함 (현재 {o['speed']})")

    @staticmethod
    def _check_catalog(v):
        """PART_CATALOG · PART_TIME_SIZE_SCALING 형식 검사 [2026-12-14]."""
        cat = v.get("PART_CATALOG")
        if cat is not None:
            if not isinstance(cat, dict) or not cat:
                raise ValueError("PART_CATALOG 는 None 또는 {부품 종류: {...}} dict")
            if sum(float(s.get("share", 0)) for s in cat.values()) <= 0:
                raise ValueError("PART_CATALOG: share 합이 0보다 커야 함")
            plate = v["BUILD_PLATE_AREA_MM2"]
            for k, s in cat.items():
                for need in ("name", "share", "width_mm", "depth_mm", "height_mm"):
                    if need not in s:
                        raise ValueError(f"PART_CATALOG.{k}: '{need}' 없음")
                if float(s["share"]) < 0:
                    raise ValueError(f"PART_CATALOG.{k}: share 는 0 이상")
                for d in ("width_mm", "depth_mm", "height_mm"):
                    if not (isinstance(s[d], tuple) and s[d] and s[d][0] in _DIST_KINDS):
                        raise ValueError(f"PART_CATALOG.{k}.{d}: 분포 정의 필요 (현재 {s[d]!r})")
                    _check_dists(f"PART_CATALOG.{k}.{d}", s[d])
                hi = lambda d: max(x for x in s[d][1:] if not isinstance(x, str))
                if plate is not None and hi("width_mm") * hi("depth_mm") > plate:
                    raise ValueError(f"PART_CATALOG.{k}: 가장 큰 부품 바닥 면적이 플레이트 면적 {plate} 보다 큼")
        g = v.get("PLATE_PART_GAP_MM")
        if g is not None and float(g) < 0:
            raise ValueError("PLATE_PART_GAP_MM 는 None 또는 0 이상 [mm]")
        sc = v.get("PART_TIME_SIZE_SCALING")
        if sc is not None:
            if not isinstance(sc, dict) or float(sc.get("ref_area_mm2", 0)) <= 0:
                raise ValueError("PART_TIME_SIZE_SCALING: ref_area_mm2 (양수) 필요")
            for key, ex in sc.get("exponent", {}).items():
                if key not in v:
                    raise ValueError(f"PART_TIME_SIZE_SCALING.exponent: 알 수 없는 설정 {key}")
                if float(ex) < 0:
                    raise ValueError(f"PART_TIME_SIZE_SCALING.exponent.{key}: 0 이상")
