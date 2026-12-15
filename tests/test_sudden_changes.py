# -*- coding: utf-8 -*-
"""그래프 급변 -> 로그 확인: dashboard.data.sudden_changes / log_window."""
import pandas as pd
import pytest

from dashboard import data
from dashboard.i18n import HANGUL


@pytest.fixture(scope="module")
def res():
    return data.run("Normal", 3, 42, "FCFS")


@pytest.fixture(scope="module")
def summary(res):
    return data.summarize(res)


def test_flags_only_working_days_after_the_empty_start(res, summary):
    sd = summary["sudden"]
    assert not sd.empty
    assert sd["Day"].min() >= 3                                    # Day 1 -> 2 (빈 공장 시작) 는 제외
    for d in sd["Day"].unique():
        assert res.calendar.work_hours(*data.day_window(res, d)) >= 8   # 주말·비근무일은 제외 (0 이 당연)


def test_every_row_is_a_real_jump(summary):
    floors = {label: (floor, rel) for _, label, floor, rel in data.SUDDEN_METRICS}
    for r in summary["sudden"].to_dict("records"):
        floor, rel = floors[r["Metric"]]
        d = abs(r["This day"] - r["Previous"])
        assert d >= floor - 1e-9 and (r["Previous"] == 0 or d >= rel * abs(r["Previous"]) - 1e-9)


def test_down_time_is_named_as_a_clue(summary):
    # 급변일에 고장·정비가 겹치는지는 시드마다 다름 [v0.7.3: T = 0 으로 seed 42 에서는 안 겹침]
    #   -> seed 42 부터 겹치는 시드를 찾아, 그런 날은 모두 '고장·정비'를 단서로 적는지 확인
    for seed in (42, 7, 123, 1, 2, 3, 4, 5):
        sd = summary["sudden"] if seed == 42 else data.summarize(data.run("Normal", 3, seed, "FCFS"))["sudden"]
        down = sd[sd["Down / Maintenance (h)"] >= 1]
        if not down.empty:
            break
    assert not down.empty, "시드 8개 중 고장·정비가 있는 급변일이 하나는 있어야 함"
    assert down["Check first"].str.contains("Down / Maintenance").all()


def test_text_is_english(summary):
    sd = summary["sudden"]
    assert not any(HANGUL.search(str(v)) for col in sd for v in sd[col])


def test_log_window_stays_inside_the_day(res):
    # [v0.7.0] 출력 1회가 수십 시간이라 설비 상태가 하루 종일 안 바뀌는 날도 있음 -> 설비 이벤트가 있는 첫 날로 확인
    day = next(d for d in range(2, 22) if not data.log_window(res, d, ("MACHINE",))[0].empty)
    a, b = data.day_window(res, day)
    df, n = data.log_window(res, day, ("MACHINE", "BATCH"))
    assert n >= len(df) > 0
    assert set(df.columns) == {"Time", "Event", "Entity", "Resource", "Process", "Detail"}
    only_machine, _ = data.log_window(res, day, ("MACHINE",))
    assert set(only_machine["Entity"].str.split().str[0]) == {"MACHINE"}
    assert not any(HANGUL.search(str(v)) for col in df for v in df[col])
    assert (a, b) == (24.0 * (day - 1) + data.measure_start(res), a + 24.0)


def test_empty_daily_gives_empty_table(res):
    assert data.sudden_changes(res, pd.DataFrame()).empty
