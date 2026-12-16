# -*- coding: utf-8 -*-
"""[v0.7.4] 최종 검토 실험 스크립트: 민감도 · 워밍업 · 타당성."""
import math

import pytest

from src.experiments import sensitivity, stability, validity
from src.model.config import SimConfig


def test_sensitivity_variants_scale_one_value_each():
    base = SimConfig.from_parameters()
    vs = dict(sensitivity.variants())
    extra = sum(len(v) for v in sensitivity.EXTRA.values()) + sum(len(v) for v in sensitivity.EXTRA_SCALE.values())
    checks = sum(len(v) for v in sensitivity.CHECKS.values())
    assert len(vs) == 1 + 2 * len(sensitivity.FACTORS) + extra + checks   # + 공개 값 · 배수 · 모델에 없는 동작
    assert vs["dry none"] == {"DRYING_TIME": None}
    assert vs["maint none"] == {"MAINTENANCE_WORKER_COUNT": 0}
    assert [vs[f"fill {r}"] for r in ("0.05", "0.1", "0.2")] == [{"SCAN_FILL_RATIO": r} for r in (0.05, 0.1, 0.2)]
    assert vs["refill setup x1.5"]["BUILD_SETUP_TIME"][1] == base.BUILD_SETUP_TIME[1] * 1.5
    cat = vs["orient height x0.7 depth x1.3"]["PART_CATALOG"]
    k = next(iter(cat))
    assert cat[k]["height_mm"][1:4] == tuple(x * 0.7 for x in base.PART_CATALOG[k]["height_mm"][1:4])
    assert base.PART_CATALOG[k]["height_mm"] != cat[k]["height_mm"]      # 원본 카탈로그는 그대로
    assert vs["base"] == {}
    assert vs["recoat 16.5s"] == {"RECOAT_TIME_PER_LAYER": ("const", 16.5, "s")}
    assert vs["scan -30%"]["SCAN_SPEED_MM_S"] == base.SCAN_SPEED_MM_S * 0.7
    assert vs["uv +30%"]["UV_CURING_TIME"][1:4] == tuple(x * 1.3 for x in base.UV_CURING_TIME[1:4])
    assert vs["uv +30%"]["UV_CURING_TIME"][-1] == base.UV_CURING_TIME[-1]              # 단위 유지
    assert math.isclose(vs["mtbf -30%"]["EQUIPMENT_FAILURE"]["printer"]["mtbf"],
                        base.EQUIPMENT_FAILURE["printer"]["mtbf"] * 0.7)
    assert SimConfig.from_parameters().EQUIPMENT_FAILURE["printer"]["mtbf"] == base.EQUIPMENT_FAILURE["printer"]["mtbf"]
    assert vs["inspfail x2"]["INSPECTION_FAILURE_RATE"] == base.INSPECTION_FAILURE_RATE * 2
    post3 = vs["post x3"]
    assert set(post3) == set(sensitivity.POST_KEYS)                     # 후공정 작업시간은 한꺼번에
    assert post3["SURFACE_TREATMENT_TIME"][1:4] == tuple(x * 3 for x in base.SURFACE_TREATMENT_TIME[1:4])
    assert vs["scan link catalog"] == {"SCAN_SPEED_MM_S": 8000.0, "RECOAT_TIME_PER_LAYER": ("const", 16.5, "s")}
    for name, over in vs.items():                                       # 값 하나만 바꿈 (후공정 묶음 · 링크 카탈로그 제외)
        assert len(over) <= 1 or name.startswith("post") or name == "scan link catalog", name
        base.replace(**over)                                            # 설정 검사 통과


def test_drying_time_adds_to_lead_time():
    """[v0.7.4] DRYING_TIME 을 길게 하면 같은 시드에서 리드타임이 늘어남 (기본 30분, None = 바로 UV)."""
    from src.analysis.kpi import kpis
    from src.model.simulation import VPPSimulation
    base = SimConfig.from_parameters()
    assert base.DRYING_TIME == ("const", 30, "min")
    lead = {}
    for dry in (None, ("const", 2, "h")):
        c = base.replace(ORDER_SOURCE="random", RANDOM_SEED=42, DRYING_TIME=dry,
                         SIMULATION_TIME=base.WARMUP_TIME + 4 * 168)
        lead[dry] = kpis(VPPSimulation(c, keep_events=False).run())["lead_calendar_h_mean"]
    assert lead[("const", 2, "h")] > lead[None]


def test_sensitivity_judge():
    base = {"printer_rho": 0.8, "on_time_all": 0.75, "on_time_urgent": 0.43, "util_post_process_workers": 0.24,
            **{k: 0.2 for k in sensitivity.WORKER_KEYS if k != "util_post_process_workers"}}
    ok = sensitivity.judge(base, {"on_time_all": 0.66}, {"on_time_all": 0.745, "on_time_urgent": 0.52})
    assert all(ok.values())
    bad = sensitivity.judge({**base, "util_post_process_workers": 0.9}, {"on_time_all": 0.80},
                            {"on_time_all": 0.70, "on_time_urgent": 0.52})
    assert not any(bad.values())


def test_warmup_week_detects_settling():
    s = [0, 2, 4, 6, 8] + [10] * 40
    assert stability.warmup_week(s, tail_from=20, window=1) == 5
    assert stability.warmup_week([10] * 30, tail_from=10) == 0
    noisy = [0, 3, 6, 9] + [8, 12] * 30                                 # 차오른 뒤 ±20% 흔들림이 있어도 판정됨
    assert stability.warmup_week(noisy, tail_from=30, window=2) == 5
    assert stability.warmup_week([0, 1, 2], tail_from=2, window=3) is None   # 끝까지 못 닿음
    assert stability.warmup_bias([0, 5] + [10] * 8, set_weeks=0, needed=2) == -0.15  # 앞 2주를 넣으면 평균 15% 낮음


def test_sensitivity_combos_change_all_values_within_30pct():
    base = SimConfig.from_parameters()
    cs = sensitivity.combos(3)
    assert [n for n, _, _ in cs] == ["combo 01", "combo 02", "combo 03"]
    assert cs == sensitivity.combos(3)                                  # 시드 고정 -> 재현
    for name, over, detail in cs:
        assert len(detail.split()) == len(sensitivity.FACTORS)
        assert 0.7 * base.SCAN_SPEED_MM_S <= over["SCAN_SPEED_MM_S"] <= 1.3 * base.SCAN_SPEED_MM_S
        assert set(sensitivity.POST_KEYS) <= set(over) and "EQUIPMENT_FAILURE" in over
        base.replace(**over)


def test_validity_runs_and_checks_hold():
    r = validity.run(seeds=(42,), weeks=4)
    assert r["plates"] > 0
    assert (r["gph"] > 0).all() and (r["s_per_layer"] > 0).all()
    # 부하율 검산 값이 계산되는지만 확인. 4주는 측정 구간 앞뒤에 걸친 판 때문에 관측 ρ 와 차이가 커서
    # 실제 비교는 python -m src.experiments.validity (시드 3개 x 40주) 결과로 봄
    assert 0 < r["rho_calc"] < 1.5 and 0 < r["rho"] < 1.5


# ---------------------------------------------------------------- 셋업은 근무 구간 안에서만 [v0.7.4]
def _setups(cfg):
    from src.model.simulation import VPPSimulation
    res = VPPSimulation(cfg).run()
    ev = res.log.events
    st = {e.entity_id: e.sim_time for e in ev if e.event == "BUILD_SETUP_START"}
    en = {e.entity_id: e.sim_time for e in ev if e.event == "BUILD_SETUP_END"}
    bs = {e.entity_id: e.sim_time for e in ev if e.event == "VPP_BUILD_START"}
    return res, [(st[k], en[k], bs.get(k)) for k in st if k in en]


def test_setup_never_crosses_break_or_end_of_shift():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=6 * 168,
                                              RANDOM_SEED=42)
    assert cfg.SETUP_WITHIN_SHIFT is True
    res, setups = _setups(cfg)
    assert len(setups) > 10
    for s, e, b in setups:
        assert res.calendar.work_hours(s, e) == pytest.approx(e - s)     # 셋업 도중 퇴근 · 점심 없음
        assert b == pytest.approx(s)                                      # 셋업을 시작하는 순간 출력 시작


def test_old_rule_lets_setups_run_past_end_of_shift():
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=6 * 168,
                                              RANDOM_SEED=42, SETUP_WITHIN_SHIFT=False)
    res, setups = _setups(cfg)
    assert any(res.calendar.work_hours(s, e) < e - s - 1e-6 for s, e, _ in setups)


def test_wait_fit_moves_on_at_window_edge():
    """근무 시작 1e-9h 직전(달력은 닫힘, wait_open 은 열림으로 봄)에서도 셋업 대기가 시간을 흘려 끝나야 함."""
    import simpy
    from src.model.simulation import VPPSimulation
    from src.utils.calendar import WorkCalendar

    class Dummy:
        pass

    d = Dummy()
    d.cal = WorkCalendar(5, [(9, 12), (13, 18)])
    d.env = simpy.Environment(initial_time=4.0 - 1e-9)      # 월요일 12:59:59.999…
    p = d.env.process(VPPSimulation._wait_fit(d, 2.0))
    for _ in range(1000):
        if p.triggered:
            break
        d.env.step()
    assert p.triggered, "셋업 대기가 같은 시각에서 계속 돎"
    assert abs(d.env.now - 4.0) < 1e-6 and d.cal.left_in_window(d.env.now) >= 2.0


def test_printer_rho_capacity_scales_with_printer_count():
    """[v0.7.4] ρ 분모는 용량을 잰 대수(2대) 기준 -> 대수를 바꾸면 비례해서 맞춤. 미설정이면 그대로, 0대면 0."""
    from src.model.config import SimConfig
    base = SimConfig.from_parameters()
    cap = base.PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK
    assert base.PRINTER_CAPACITY_MEASURED_PRINTERS == base.VPP_PRINTER_COUNT == 2
    assert base.printer_capacity_h_per_week == cap
    assert abs(base.replace(VPP_PRINTER_COUNT=3).printer_capacity_h_per_week - cap * 1.5) < 1e-9
    assert base.replace(VPP_PRINTER_COUNT=0).printer_capacity_h_per_week == 0
    assert base.replace(VPP_PRINTER_COUNT=4, PRINTER_CAPACITY_MEASURED_PRINTERS=None).printer_capacity_h_per_week == cap


def test_printer_rho_drops_when_printers_added():
    """[v0.7.4] 같은 주문량에서 프린터를 2대 -> 4대로 늘리면 ρ 가 약 절반 (예전에는 분모가 2대 기준이라 그대로였음)."""
    from src.model.config import SimConfig
    from src.model.simulation import VPPSimulation
    from src.analysis.kpi import kpis
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", RANDOM_SEED=42,
                                              SIMULATION_TIME=5 * 168 + 10 * 168)
    r2 = kpis(VPPSimulation(base, keep_events=False).run())["printer_rho"]
    r4 = kpis(VPPSimulation(base.replace(VPP_PRINTER_COUNT=4), keep_events=False).run())["printer_rho"]
    assert 0.35 < r4 / r2 < 0.65


def test_drying_is_logged_between_washing_and_uv():
    """[v0.7.4] 건조는 이벤트 로그에 DRYING_START / END (공정 Washing)로 남고, 세척 끝 -> 건조 -> UV 순서 · 30분.
    명세서 10절(주요 이벤트 기록) · 14절 Level 2(주문 추적), Level 3(순서 자동 검사)."""
    from src.model.simulation import VPPSimulation
    from src.validation.invariants import check
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", RANDOM_SEED=42, SIMULATION_TIME=4 * 168)
    res = VPPSimulation(cfg, keep_events=True).run()
    ev = {}
    for e in res.log.events:
        if e.entity_type in ("BATCH", "LOAD"):
            ev.setdefault((e.entity_id.split("-")[0], e.event), e.sim_time)
    dried = [b for (b, name) in ev if name == "DRYING_END"]
    assert dried
    for b in dried:
        assert ev[(b, "DRYING_END")] - ev[(b, "DRYING_START")] == pytest.approx(0.5)
        assert ev[(b, "DRYING_START")] >= ev[(b, "WASHING_END")] - 1e-9
        if (b, "UV_CURING_START") in ev:
            assert ev[(b, "UV_CURING_START")] >= ev[(b, "DRYING_END")] - 1e-9
    assert all(e.process == "Washing" for e in res.log.events if e.event.startswith("DRYING"))
    assert check(res) == []


_BREAKY = {k: {"mtbf": 20.0, "repair": ("const", 2, "h"), "pm_every": 100.0, "pm": ("const", 1, "h"),
               "pm_offsets": [0.0, 50.0]} for k in ("printer", "washing", "uv_curing")}


def _maint_run(n):
    from src.model.simulation import VPPSimulation
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", RANDOM_SEED=42, WARMUP_TIME=0,
                                              SIMULATION_TIME=4 * 168, EQUIPMENT_FAILURE=_BREAKY, MAINTENANCE_WORKER_COUNT=n)
    return VPPSimulation(cfg, keep_events=True).run()


def test_maintenance_worker_does_repairs_and_pm():
    """[v0.7.4] 정비 인력(MT1)이 고장 수리 · PM 을 함 (명세서 8절 Maintenance Personnel).
    설비는 사람을 기다리는 동안에도 Down / Maintenance, 작업은 근무시간에만, 불변식 위반 없음."""
    from src.validation.invariants import check
    res = _maint_run(1)
    assert res.workers["maintenance_workers"] == ["MT1"]
    cal = res.calendar
    work = [e for e in res.log.events if e.event in ("EQUIPMENT_REPAIR_START", "EQUIPMENT_PM_START")]
    assert {e.event for e in work} == {"EQUIPMENT_REPAIR_START", "EQUIPMENT_PM_START"}
    assert {e.resource for e in work} == {"MT1"}
    assert all(cal.is_open(e.sim_time) for e in work)
    down = {}
    for e in res.log.events:
        if e.entity_type == "MACHINE" and e.event in ("DOWN_START", "MAINTENANCE_START"):
            down[e.entity_id] = e.sim_time
        elif e.event in ("EQUIPMENT_REPAIR_START", "EQUIPMENT_PM_START"):
            assert e.sim_time >= down[e.entity_id] - 1e-9            # 설비가 먼저 멈추고 사람이 옴
    from src.analysis.kpi import kpis
    assert kpis(res)["util_maintenance_workers"] > 0
    assert check(res) == []


def test_no_maintenance_worker_keeps_old_behaviour():
    """MAINTENANCE_WORKER_COUNT = 0: 수리 · PM 은 예전처럼 사람 없이 시간만 (이벤트 없음, 고장은 그대로)."""
    res = _maint_run(0)
    assert "maintenance_workers" not in res.workers
    assert not [e for e in res.log.events if e.event.startswith("EQUIPMENT_")]
    assert [e for e in res.log.events if e.event == "DOWN_START"]


def test_maintenance_worker_count_validation():
    with pytest.raises(ValueError, match="MAINTENANCE_WORKER_COUNT"):
        SimConfig.from_parameters().replace(MAINTENANCE_WORKER_COUNT=-1)


def test_cleaning_liquid_litres_per_week():
    """[v0.7.4] 세척액 사용량 [L/주] = 교체 횟수/주 x 1회 교체량 (Form Wash L 탱크 42 L). None 이면 KPI 없음."""
    from src.analysis.kpi import kpis
    from src.model.simulation import VPPSimulation
    base = SimConfig.from_parameters()
    assert base.CLEANING_LIQUID_VOLUME_L == 42
    c = base.replace(ORDER_SOURCE="random", RANDOM_SEED=42, SIMULATION_TIME=base.WARMUP_TIME + 4 * 168,
                     CLEANING_LIQUID_CHANGE_EVERY_LOADS=2)
    k = kpis(VPPSimulation(c, keep_events=False).run())
    assert k["washing_liquid_changes_per_week"] > 0
    assert k["washing_liquid_L_per_week"] == pytest.approx(k["washing_liquid_changes_per_week"] * 42)
    k0 = kpis(VPPSimulation(c.replace(CLEANING_LIQUID_VOLUME_L=None), keep_events=False).run())
    assert "washing_liquid_L_per_week" not in k0
