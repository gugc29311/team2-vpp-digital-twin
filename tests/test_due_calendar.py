# -*- coding: utf-8 -*-
"""
[v0.7.2] 납기는 고객 영업일 달력(DUE_DATE_CALENDAR, 월–금 09–18)으로 셈.
  - 기본 근무시간에서는 예전(공장 근무 달력)과 납기가 똑같음
  - 공장 근무시간을 늘려도(평일 09–21) 납기 여유는 영업일 기준 그대로 (예전 방식이면 달력상 짧아짐)
"""
import pytest

from src.model.config import SimConfig
from src.model.simulation import VPPSimulation
from src.utils.calendar import WorkCalendar

WEEKS4 = dict(ORDER_SOURCE="random", WARMUP_TIME=0, SIMULATION_TIME=4 * 168, RANDOM_SEED=11)
LONG_DAY = [(9.0, 12.0), (13.0, 18.0 + 3.0)]


def _orders(**kw):
    return VPPSimulation(SimConfig.from_parameters().replace(**WEEKS4, **kw), keep_events=False).run().orders


def _business():
    cal = WorkCalendar(5, [(9.0, 12.0), (13.0, 18.0)])
    return cal


def test_default_hours_give_same_due_dates_as_before():
    new = _orders()
    old = _orders(DUE_DATE_CALENDAR=None)
    assert [o.due_date for o in new] == pytest.approx([o.due_date for o in old])


def test_longer_factory_day_keeps_business_day_due_dates():
    lo, hi = SimConfig.from_parameters().DUE_DATE_SLACK_NORMAL[1], SimConfig.from_parameters().DUE_DATE_SLACK_NORMAL[3]
    biz = _business()
    for o in _orders(WORK_WINDOWS=LONG_DAY):
        if not o.is_urgent:
            assert lo - 1e-6 <= biz.work_hours(o.arrival_time, o.due_date) <= hi + 1e-6
    # 예전 방식(공장 달력)이면 하루 11h 로 세어 영업일 기준 여유가 줄어듦
    short = [biz.work_hours(o.arrival_time, o.due_date) for o in _orders(WORK_WINDOWS=LONG_DAY, DUE_DATE_CALENDAR=None)
             if not o.is_urgent]
    assert min(short) < lo


def test_bad_due_calendar_rejected():
    with pytest.raises(ValueError):
        SimConfig.from_parameters().replace(DUE_DATE_CALENDAR={"days": 0, "windows": [(9.0, 18.0)]})
