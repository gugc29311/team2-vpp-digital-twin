# -*- coding: utf-8 -*-
"""[v0.7.3] Recommended 프리셋 · 비교 조합 효과 실험 · With Limits 추천 규칙."""
from src.experiments import queue_limits, recommended
from src.experiments.scenarios import LIMITS, PRESETS, RECOMMENDED, apply_preset, preset_rule
from src.model.config import SimConfig


def test_recommended_is_urgent_first_on_normal():
    cfg = apply_preset(SimConfig.from_parameters(), "Recommended")
    assert RECOMMENDED == {"DEFAULT_SCHEDULING_RULE": "URGENT_FIRST"}
    assert cfg.DEFAULT_SCHEDULING_RULE == "URGENT_FIRST"
    assert cfg.URGENT_BATCH_MAX_WAIT_TIME is None                  # 긴급끼리 판은 비교용만 (일반 납기 손해)
    assert cfg.arrival_rate_per_week == SimConfig.from_parameters().replace(SCENARIO="Normal").arrival_rate_per_week
    assert LIMITS == {k: PRESETS["With Limits"][k] for k in LIMITS}
    for k in LIMITS:                                               # 상한은 비교용만 (접수 줄 FIFO -> Stress 긴급 손해)
        assert k not in PRESETS["Recommended"]
    assert "WORK_DAYS" not in PRESETS["Recommended"]               # 토요일 근무는 비교용만


def test_defaults_stay_as_today():
    base = SimConfig.from_parameters()
    assert base.DEFAULT_SCHEDULING_RULE == "FCFS" and base.URGENT_BATCH_MAX_WAIT_TIME is None


def test_preset_rule_for_screen():
    assert preset_rule("Recommended") == "URGENT_FIRST"
    assert preset_rule("Normal") == preset_rule("With Limits") == SimConfig.from_parameters().DEFAULT_SCHEDULING_RULE


def test_recommended_experiment_runs():
    rows = recommended.run(reps=2, weeks=3, scenarios=("Normal",), jobs=1,
                           configs={k: recommended.CONFIGS[k] for k in ("base", "Recommended")})
    assert [r["config"] for r in rows] == ["base", "Recommended"]
    for r in rows:
        for m, _, _ in recommended.METRICS:
            assert m in r
        assert 0 <= r["on_time_all"] <= 1
    assert set(recommended.CONFIGS) == {"base", "+limits", "Recommended", "Rec+urgent_plates_4h",
                                        "Rec+urgent_plates_0h", "Rec+saturday", "Rec+overtime_setup"}
    for name, over in recommended.CONFIGS.items():                 # 비교용 조합은 모두 Recommended 위에서
        if name.startswith("Rec"):
            assert over["DEFAULT_SCHEDULING_RULE"] == "URGENT_FIRST"


def test_batch_wait_configs_and_default_t():
    from src.experiments import batch_wait
    assert set(batch_wait.CONFIGS) == {"T0h", "T2h", "T4h", "T8h", "T16h"}
    assert SimConfig.from_parameters().BATCH_MAX_WAIT_TIME == ("const", 0, "h")    # [v0.7.3] 프린터가 비면 바로


def test_suggest_picks_tightest_value_within_tolerance():
    def row(sc, v, lead, on):
        return {"scenario": sc, "param": "WIP_LIMIT", "value": v, "lead_calendar_h_mean": lead, "on_time_all": on}
    rows = [row(sc, "none", 100, 0.60) for sc in ("Normal", "Stress")] + \
           [row("Normal", 30, 101, 0.60), row("Stress", 30, 101.5, 0.595),      # 둘 다 허용 범위 안
            row("Normal", 20, 101, 0.60), row("Stress", 20, 110, 0.50),        # Stress 에서 나빠짐
            row("Normal", 10, 100, 0.60), row("Stress", 10, 100, 0.60)]       # 우연히 통과해도 20 에서 멈춤
    got = queue_limits.suggest(rows, grid={"WIP_LIMIT": [None, 30, 20, 10]})
    assert got == {"WIP_LIMIT": 30}
