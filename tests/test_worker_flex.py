# -*- coding: utf-8 -*-
"""
작업자 유연화.
  - 기본값(WORKER_HOME 기본 · WORKER_OVERRIDES 없음) = 기존 모델과 이벤트 로그까지 같음
  - 사람별 시작 위치 · 속도 배율이 실제 이동시간·위치에 반영됨 (교차 검증 · 순간이동 0건)
  - 잘못된 설정은 실행 전에 오류
"""
import pytest

from dashboard import data
from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.validation.crosscheck import cross_checks
from src.validation.locations import worker_jumps, worker_tasks
from conftest import LEGACY_SMALL_PARTS

# 1주 · 기본 가정값 (거리 기반 이동 · AMR 운반) — 사람 이동이 실제로 많이 일어나는 설정
BASE = dict(ORDER_SOURCE="random", RANDOM_SEED=42, WARMUP_TIME=0, SIMULATION_TIME=168,
            **LEGACY_SMALL_PARTS)   # 지원 횟수 기준(100회 초과 등)이 소형 부품 물량 기준 [2026-12-14]


def _run(**over):
    cfg = SimConfig.from_parameters().replace(**{**BASE, **over})
    return VPPSimulation(cfg, verbose=False, keep_events=True).run()


def _events(res):
    return [(round(e.sim_time, 9), e.entity_id, e.event, e.resource) for e in res.log.events]


@pytest.fixture(scope="module")
def base_res():
    return _run()


def test_defaults_reproduce_old_model(base_res):
    """명시적으로 기본값을 넣어도 (대시보드 경로 포함) 결과·이벤트 로그가 그대로.
    BASE 는 LEGACY_SMALL_PARTS(정비 인력 0명)라 parameters.py 기본(1명)이 아닌 BASE 설정의 작업자 튜플로 왕복."""
    d = data.workers_key(base_res.cfg)
    again = _run(**data.worker_overrides(d))
    assert _events(again) == _events(base_res)
    assert base_res.worker_home["PP1"] == "Post-processing Room" and base_res.worker_home["QI1"] == "Inspection Room"


def test_headcount_from_dashboard_tuple():
    counts, walk, carry, homes, ov, mode = data.default_workers()
    res = data.run("Normal", 1, 42, "FCFS", None, ((2, 4, 2, 1), walk, carry, homes, ov, mode))
    assert res.workers["post_process_workers"] == ["PP1", "PP2", "PP3", "PP4"]
    assert res.workers["quality_inspectors"] == ["QI1", "QI2"] and res.workers["packers"] == ["PK1"]
    assert len(res.workers["job_assignment_workers"]) == 2


def test_start_room_per_person():
    res = _run(WORKER_OVERRIDES={"PP3": {"home": "Wash Room"}})
    assert res.worker_home["PP3"] == "Wash Room" and res.worker_home["PP1"] == "Post-processing Room"
    first = next(t for t in worker_tasks(res) if t[0] == "PP3")
    assert first[5].split(":")[0] == "Wash Room"                       # 첫 이동은 세척실에서 출발
    assert worker_jumps(res) == []                                      # 순간이동 0건


def test_role_start_room():
    home = {**SimConfig.from_parameters().WORKER_HOME, "quality_inspectors": "Packing Room"}
    res = _run(WORKER_HOME=home)
    assert res.worker_home["QI1"] == "Packing Room" and worker_jumps(res) == []


def test_speed_factor_changes_move_times(base_res):
    slow = _run(WORKER_OVERRIDES={"PP1": {"speed": 0.5}})
    walk = {"base": [], "slow": []}
    for key, res in (("base", base_res), ("slow", slow)):
        for w, s, e, task, *_ in worker_tasks(res):
            if w == "PP1" and task == "WALK" and e is not None:
                walk[key].append(res.calendar.work_hours(s, e))
    assert walk["slow"] and walk["base"]
    # 같은 거리면 2배 걸림 -> 평균 이동시간이 확실히 늘어남
    assert sum(walk["slow"]) / len(walk["slow"]) > 1.5 * sum(walk["base"]) / len(walk["base"])
    rows = cross_checks(slow)
    move = next(r for r in rows if r["항목"] == "작업자 이동시간 = 거리 ÷ 속도")
    assert move["판정"] == "OK" and "PP1 ×0.5" in move["설정"]


def test_everyone_slower_means_longer_lead_time(base_res):
    slow = _run(WALK_SPEED_M_S=0.3, CARRY_SPEED_M_S=0.3)
    assert kpis(slow)["lead_calendar_h_mean"] > kpis(base_res)["lead_calendar_h_mean"]


@pytest.mark.parametrize("over, msg", [
    (dict(WORKER_OVERRIDES={"PP1": {"home": "Kitchen"}}), "ROOM_DOOR_X_M"),
    (dict(WORKER_OVERRIDES={"PP1": {"speed": 0}}), "양수"),
    (dict(WORKER_OVERRIDES={"Kim": {"speed": 1.2}}), "작업자 ID"),
    (dict(WORKER_OVERRIDES={"PP1": {"skill": "x"}}), "형식"),
    (dict(WORKER_HOME={"post_process_workers": "Wash Room"}), "빠짐"),
])
def test_bad_settings_raise(over, msg):
    with pytest.raises(ValueError, match=msg):
        SimConfig.from_parameters().replace(**over)


def test_override_for_missing_person_is_ignored():
    """인원을 줄여 비교할 때 (PP3 설정이 남아 있어도) 오류 없이 실행."""
    res = _run(POST_PROCESS_WORKER_COUNT=2, WORKER_OVERRIDES={"PP3": {"speed": 0.8}})
    assert res.workers["post_process_workers"] == ["PP1", "PP2"]


# ---------------- 다기능 작업자 (다른 역할 지원)
HELP = dict(POST_PROCESS_WORKER_COUNT=2, WORKFORCE_MODE="cross",
            WORKER_OVERRIDES={"QI1": {"skills": ["post_process_workers"]}, "JA1": {"skills": ["post_process_workers"]}})
PP_TASKS = ("PART_REMOVAL", "SUPPORT_REMOVAL", "SURFACE_TREATMENT", "LOADING", "UNLOADING", "HANDOFF_", "RECEIVE_")


@pytest.fixture(scope="module")
def help_res():
    return _run(**HELP)


def test_no_skills_means_no_help(base_res):
    assert base_res.help_log == []


def test_helpers_do_post_process_work(help_res):
    assert help_res.help_log, "지원이 한 번도 없음"
    assert {w for w, *_ in help_res.help_log} <= {"QI1", "JA1"}
    assert {r for _, r, *_ in help_res.help_log} == {"post_process_workers"}
    helped = {e.event.rsplit("_", 1)[0] for e in help_res.log.events
              if e.resource in ("QI1", "JA1") and e.event.endswith("_START")}
    assert any(t.startswith(PP_TASKS) for t in helped)                 # 후공정 작업을 실제로 함


def test_help_keeps_invariants_and_crosschecks(help_res):
    from src.validation.invariants import check
    assert check(help_res) == []                                        # 동시 점유 ≤ 용량, 사람 겹침 없음 등
    bad = [r for r in cross_checks(help_res) if r["판정"] not in ("OK", "참고")]
    assert not bad, bad
    assert worker_jumps(help_res) == []


def test_helper_only_when_own_queue_empty(help_res):
    """지원을 시작한 순간, 지원자 자기 역할에 기다리는 일이 없어야 함 (자기 일 우선)."""
    for w, _, s, _ in help_res.help_log:
        own = "quality_inspectors" if w.startswith("QI") else "job_assignment_workers"
        waiting = [q for q in help_res.worker_queue if q[0] == own and q[1] < s - 1e-9
                   and (q[2] is None or q[2] > s + 1e-9)]
        # 자리를 이미 받은 요청(같은 역할 다른 사람)이 아니라 진짜 대기 중인 요청이 있으면 안 됨
        assert len(waiting) <= len(help_res.workers[own]) - 1, (w, s, waiting[:2])


def test_help_shortens_lead_time_when_short_staffed():
    alone = kpis(_run(POST_PROCESS_WORKER_COUNT=2, SIMULATION_TIME=672))
    helped = kpis(_run(**HELP, SIMULATION_TIME=672))
    assert helped["lead_calendar_h_mean"] < alone["lead_calendar_h_mean"]


def test_help_to_role_without_staff_is_ignored():
    res = _run(PACKER_COUNT=0, WORKFORCE_MODE="cross", WORKER_OVERRIDES={"PP1": {"skills": ["packers"]}})
    assert res.help_log == []


def test_bad_skill_raises():
    with pytest.raises(ValueError, match="없는 역할"):
        SimConfig.from_parameters().replace(WORKER_OVERRIDES={"QI1": {"skills": ["cooks"]}})


def test_dashboard_tuple_carries_skills(help_res):
    cfg = SimConfig.from_parameters().replace(**HELP)
    key = data.workers_key(cfg)
    assert ("QI1", None, 1.0, ("post_process_workers",)) in key[4]
    assert data.worker_overrides(key)["WORKER_OVERRIDES"]["QI1"] == {"skills": ["post_process_workers"]}
    s = data.summarize(help_res)
    from dashboard.i18n import HANGUL
    for df in (s["workers"], s["help"]):
        cells = [str(c) for c in df.columns] + [str(v) for col in df.columns for v in df[col] if isinstance(v, str)]
        assert not [c for c in cells if HANGUL.search(c)]
    assert s["help"]["Jobs"].sum() > 0
    assert s["workers"].set_index("Worker").loc["QI1", "Other skills"] == "Post-process worker"


def test_dedicated_mode_ignores_skills():
    res = _run(POST_PROCESS_WORKER_COUNT=2, WORKER_OVERRIDES=HELP["WORKER_OVERRIDES"])     # 기본 = dedicated
    assert res.help_log == []


# ---------------- Pooled: 역할 소속 없이, 할 줄 아는 사람 누구나
ALL_SKILLS = ["job_assignment_workers", "post_process_workers", "quality_inspectors"]


def _everyone(ja, pp, qi):
    ids = [f"JA{i + 1}" for i in range(ja)] + [f"PP{i + 1}" for i in range(pp)] + [f"QI{i + 1}" for i in range(qi)]
    return {w: {"skills": ALL_SKILLS} for w in ids}


@pytest.fixture(scope="module")
def pool_res():
    return _run(WORKFORCE_MODE="pooled", WORKER_OVERRIDES=_everyone(3, 3, 1))


def test_pooled_spreads_work_across_main_skills(pool_res):
    from src.resources.resources import role_of
    by_task = {}
    for e in pool_res.log.events:
        if role_of(e.resource) and e.event.endswith("_START"):
            by_task.setdefault(e.event.rsplit("_", 1)[0], set()).add(role_of(e.resource))
    # 후공정 일을 주 기술이 다른 사람(JA·QI)도 실제로 맡음 -> 역할에 묶이지 않음
    assert {"job_assignment_workers", "quality_inspectors"} & by_task["SUPPORT_REMOVAL"]
    assert len(pool_res.help_log) > 100


def test_pooled_keeps_invariants_and_crosschecks(pool_res):
    from src.validation.invariants import check
    assert check(pool_res) == []
    bad = [r for r in cross_checks(pool_res) if r["판정"] not in ("OK", "참고")]
    assert not bad, bad
    assert worker_jumps(pool_res) == []


def test_pooled_only_skilled_people_do_a_task():
    """검사 기술은 QI1 만 -> 검사는 QI1 만 함 (기술 제한은 그대로 지켜짐)."""
    over = {w: {"skills": ["job_assignment_workers", "post_process_workers"]} for w in ("JA1", "JA2", "JA3", "PP1",
                                                                                     "PP2", "PP3")}
    res = _run(WORKFORCE_MODE="pooled", WORKER_OVERRIDES=over)
    inspectors = {e.resource for e in res.log.events if e.event == "INSPECTION_START"}
    assert inspectors == {"QI1"}


def test_pooled_allows_zero_main_staff_if_someone_can_do_it():
    over = {f"PP{i}": {"skills": ["job_assignment_workers"]} for i in range(1, 5)}
    res = _run(WORKFORCE_MODE="pooled", JOB_ASSIGNMENT_WORKER_COUNT=0, POST_PROCESS_WORKER_COUNT=4,
               WORKER_OVERRIDES=over)
    assert "job_assignment_workers" not in res.workers
    assert any(e.event == "JOB_ASSIGNMENT_START" and e.resource.startswith("PP") for e in res.log.events)
    assert kpis(res)["throughput_per_week"] > 0


def test_pooled_needs_someone_for_each_task():
    with pytest.raises(ValueError, match="할 수 있는 사람이 없음"):
        SimConfig.from_parameters().replace(WORKFORCE_MODE="pooled", JOB_ASSIGNMENT_WORKER_COUNT=0)
    with pytest.raises(ValueError, match="1 이상"):
        SimConfig.from_parameters().replace(WORKFORCE_MODE="cross", JOB_ASSIGNMENT_WORKER_COUNT=0)
    with pytest.raises(ValueError, match="WORKFORCE_MODE"):
        SimConfig.from_parameters().replace(WORKFORCE_MODE="flexible")


def test_pooled_packing_skill_creates_packing_without_packers():
    res = _run(WORKFORCE_MODE="pooled", WORKER_OVERRIDES={"PP1": {"skills": ["packers"]}})
    packers = {e.resource for e in res.log.events if e.event == "PACKAGING_START"}
    assert packers == {"PP1"}


def test_pooled_dashboard_roundtrip(pool_res):
    key = data.workers_key(pool_res.cfg)
    assert key[5] == "pooled"
    cfg = SimConfig.from_parameters().replace(**data.worker_overrides(key))
    assert cfg.WORKFORCE_MODE == "pooled" and cfg.WORKER_OVERRIDES == pool_res.cfg.WORKER_OVERRIDES
    s = data.summarize(pool_res)
    assert s["help"]["Jobs"].sum() > 0
