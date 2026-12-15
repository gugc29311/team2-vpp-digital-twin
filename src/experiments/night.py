# -*- coding: utf-8 -*-
"""
야간·주말 프린터 손실 측정 + 근무시간 정책 비교 [v0.7.2].
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용. 같은 시드(공통 난수)로 비교.

프린터 1대가 일주일(168h)을 어떻게 쓰는지 상태별로 나눔: Running · Setup · Idle(할 판 없음) · Waiting(판은 있는데
근무시간 · 사람을 기다림) · Blocked(빈 판 없음) · Down · Maintenance. 각 상태를 근무시간 / 근무시간 밖으로 다시 나눔.
  -> '밤·주말에 판이 있는데 못 올려서 노는 시간'(Waiting · Blocked, 근무시간 밖)이 야간 정책으로 줄일 수 있는 손실

근무시간 비교 (비교용, 사람 수는 같고 일하는 시간이 늘어남)
  base     : 월–금 09–18 (점심 12–13), 주 40h
  saturday : 토요일도 같은 시간 근무, 주 48h — 주말에 끝난 판을 토요일에 내리고 새 판을 올림
  long_day : 월–금 09–21, 주 55h — 저녁에 판을 하나 더 올림
  ※ 모든 사람이 같은 시간표를 씀. 출근만 당기는 조기 교대(07–16)는 시계 전체가 2h 밀릴 뿐이라 모델에서는 결과가 같음
  ※ 납기는 고객 영업일(DUE_DATE_CALENDAR, 월–금 09–18)로 세므로 공장 근무시간을 바꿔도 고객 납기 날짜는 같음

실행 (프로젝트 최상위):
  python -m src.experiments.night --jobs 2              # 30회 x 100주, Normal · Stress (결과 outputs/night.csv)
  python -m src.experiments.night --reps 5 --weeks 20   # 빠른 확인용
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

from src.analysis.event_schema import MACHINE_STATES
from src.analysis.kpi import kpis, measure_start
from src.experiments.replications import replication_seeds
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

SCENARIOS = ("Normal", "Stress")
CONFIGS = {
    "base": {},
    "saturday": {"WORK_DAYS": 6},
    "long_day": {"WORK_WINDOWS": [(9.0, 12.0), (13.0, 21.0)]},
}
KPIS = [("on_time_all", "on-time", True), ("on_time_urgent", "urgent", True), ("lead_work_h_mean", "lead work h", False),
        ("printer_rho", "printer ρ", True), ("throughput_per_week", "done/wk", False)]
PRINTER_STATES = [(f"p_{s}_{w}", f"{s[:5]} {w}") for s in MACHINE_STATES for w in ("work", "off")]


def printer_hours(res):
    """프린터 1대당 주당 상태별 시간 [h/주], 근무시간 / 근무시간 밖으로 나눔."""
    t0, t1, cal = measure_start(res), res.end_time, res.calendar
    names = [u.name for u in res.units if u.name.startswith("P")]
    weeks = (t1 - t0) / 168.0
    out = {f"p_{s}_{w}": 0.0 for s in MACHINE_STATES for w in ("work", "off")}
    for name, state, s, e in res.machine_phases:
        if name not in names or e <= t0 or s >= t1:
            continue
        a, b = max(s, t0), min(e, t1)
        work = cal.work_hours(a, b) if res.cfg.USE_WORK_CALENDAR else (b - a)
        out[f"p_{state}_work"] += work
        out[f"p_{state}_off"] += (b - a) - work
    n = max(1, len(names)) * weeks
    return {k: v / n for k, v in out.items()}


def _one(args):
    values, seed = args
    res = VPPSimulation(SimConfig(dict(values)).replace(RANDOM_SEED=seed), keep_events=False).run()
    out = kpis(res)
    out.update(printer_hours(res))
    return out


def build_cfg(scenario, overrides, weeks=None):
    base = SimConfig.from_parameters()
    extra = {"SIMULATION_TIME": base.WARMUP_TIME + weeks * 168} if weeks else {}
    return base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **overrides)


def run(reps=30, weeks=None, scenarios=SCENARIOS, jobs=2, configs=CONFIGS):
    rows, keys = [], [k for k, _, _ in KPIS] + [k for k, _ in PRINTER_STATES]
    for sc in scenarios:
        for name, over in configs.items():
            cfg = build_cfg(sc, over, weeks)
            args = [(cfg.values, s) for s in replication_seeds(reps, cfg.REPLICATION_ROOT_SEED)]
            if jobs and jobs > 1:
                with ProcessPoolExecutor(max_workers=min(jobs, reps)) as ex:
                    res = list(ex.map(_one, args))
            else:
                res = [_one(a) for a in args]
            row = {"scenario": sc, "config": name, "n": reps}
            for m in keys:                                     # 평균 (summarize 는 2회 미만이면 값을 안 줘서 직접 계산)
                vals = [r[m] for r in res if r[m] == r[m]]      # NaN 제외
                row[m] = sum(vals) / len(vals) if vals else 0.0
            rows.append(row)
            print(f"  done: {sc} / {name}", flush=True)
    return rows


def print_table(rows):
    for sc in dict.fromkeys(r["scenario"] for r in rows):
        print(f"\n[{sc}] KPI")
        print(f"{'config':<14}" + "".join(f"{lbl:>13}" for _, lbl, _ in KPIS))
        for r in (r for r in rows if r["scenario"] == sc):
            print(f"{r['config']:<14}" + "".join(f"{r[k]:>13.1%}" if pct else f"{r[k]:>13.1f}" for k, _, pct in KPIS))
        print(f"[{sc}] printer hours per printer per week (work = 근무시간, off = 밤 · 주말 · 점심)")
        print(f"{'config':<14}" + "".join(f"{lbl:>14}" for _, lbl in PRINTER_STATES))
        for r in (r for r in rows if r["scenario"] == sc):
            print(f"{r['config']:<14}" + "".join(f"{r[k]:>14.1f}" for k, _ in PRINTER_STATES))


def main():
    ap = argparse.ArgumentParser(description="night / weekend printer loss and shift comparison")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--jobs", type=int, default=2, help="동시 실행 수 (메모리가 모자라면 1)")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "night.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
