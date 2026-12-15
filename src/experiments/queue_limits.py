# -*- coding: utf-8 -*-
"""
큐·버퍼 상한 민감도 분석 (With Limits 추천값 근거) [v0.7.3: 지금 물량 기준으로 다시 정함].

상한 하나씩 값을 바꿔 가며(나머지는 parameters.py 값: 예비 판 1 · 다른 상한 없음) 같은 시드로 반복 실행하고,
처리량 · 리드타임 · 납기 · WIP · Blocked 를 비교한다. "어디까지 조여도 리드타임 · 납기가 거의 안 나빠지는가" 를 보고 값을 고른다.

  SPARE_BUILD_PLATFORMS : 예비 빌드 플랫폼 수 (0 = 예비 없음, none = 무한)
  WIP_LIMIT             : 공장 투입 주문 수 상한 (CONWIP)
  WASH_BUFFER_PARTS     : 세척기 앞 선반 [부품]
  UV_BUFFER_PARTS       : UV기 앞 선반 [부품]

추천 규칙 (suggest): 느슨한 값부터 조여 가며, Normal · Stress 둘 다에서 'none' 대비 리드타임 +2% 이내 · 납기 준수 -1%p
  이내를 지키는 마지막 값 (한 번 벗어나면 거기서 멈춤 — 더 작은 값이 우연히 통과해도 고르지 않음).
  예비 판은 none(무한)이 현실에 없으므로 parameters.py 값 1 을 그대로 쓰고 표로만 비교한다.

실행 (프로젝트 최상위):
  python -m src.experiments.queue_limits                  # 10회 x 40주, Normal · Stress (결과 outputs/queue_limits.csv)
  python -m src.experiments.queue_limits --reps 3 --weeks 10   # 빠른 확인용
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from src.analysis.kpi import kpis
from src.experiments.replications import replication_seeds
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

# 조사할 값 (None = 상한 없음). 지금 물량(주 약 8–10건, 공장 안 주문 약 10건, 판당 약 2부품)에서 조여 감
GRID = {
    "SPARE_BUILD_PLATFORMS": [None, 2, 1, 0],
    "WIP_LIMIT": [None, 40, 30, 20, 15, 10],
    "WASH_BUFFER_PARTS": [None, 12, 8, 4, 2],
    "UV_BUFFER_PARTS": [None, 12, 8, 4, 2],
}
SCENARIOS = ("Normal", "Stress")
METRICS = [("throughput_per_week", "throughput/wk"), ("lead_calendar_h_mean", "lead time (cal h)"),
           ("on_time_all", "on-time"), ("wip_mean", "WIP (arrival→done)"), ("wip_floor_max", "floor WIP max"),
           ("printer_blocked_h_per_week", "printer blocked h/wk"), ("wash_buffer_full_per_week", "wash shelf full/wk"),
           ("uv_buffer_full_per_week", "UV shelf full/wk")]
LEAD_TOL, ON_TIME_TOL = 0.02, 0.01


def _one(args):
    values, seed = args
    k = kpis(VPPSimulation(SimConfig(dict(values)).replace(RANDOM_SEED=seed), keep_events=False).run())
    return {m: k.get(m, float("nan")) for m, _ in METRICS}


def build_cfg(scenario, param, value, weeks=None):
    base = SimConfig.from_parameters()
    extra = {"SIMULATION_TIME": base.WARMUP_TIME + weeks * 168} if weeks else {}
    return base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **{param: value})


def run(reps=10, weeks=40, jobs=2, grid=GRID, scenarios=SCENARIOS):
    """[{scenario, param, value, n, metric 평균 ...}] — 각 칸은 같은 시드(공통 난수) reps 회 평균."""
    rows = []
    for sc in scenarios:
        for p, vals in grid.items():
            for v in vals:
                cfg = build_cfg(sc, p, v, weeks)
                args = [(cfg.values, s) for s in replication_seeds(reps, cfg.REPLICATION_ROOT_SEED)]
                if jobs and jobs > 1:
                    with ProcessPoolExecutor(max_workers=min(jobs, reps)) as ex:
                        out = list(ex.map(_one, args))
                else:
                    out = [_one(a) for a in args]
                rows.append({"scenario": sc, "param": p, "value": "none" if v is None else v, "n": reps,
                             **{m: float(np.nanmean([x[m] for x in out])) for m, _ in METRICS}})
            print(f"  done: {sc} / {p}", flush=True)
    return rows


def suggest(rows, grid=GRID, scenarios=SCENARIOS):
    """상한별 추천값: 느슨한 값부터 조여 가며 모든 시나리오에서 none 대비 리드타임 +LEAD_TOL · 납기 -ON_TIME_TOL 안에
    드는 마지막 값 (처음 벗어나는 값에서 멈춤). 하나도 없으면 None."""
    out = {}
    for p, vals in grid.items():
        best = None
        for v in sorted((x for x in vals if x is not None), reverse=True):
            good = True
            for sc in scenarios:
                cell = {r["value"]: r for r in rows if r["scenario"] == sc and r["param"] == p}
                base, r = cell.get("none"), cell.get(v)
                if base is None or r is None:
                    good = False
                    break
                if r["lead_calendar_h_mean"] > base["lead_calendar_h_mean"] * (1 + LEAD_TOL) or \
                        r["on_time_all"] < base["on_time_all"] - ON_TIME_TOL:
                    good = False
                    break
            if not good:
                break
            best = v
        out[p] = best
    return out


def main():
    ap = argparse.ArgumentParser(description="queue / buffer limit sensitivity")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--weeks", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=2, help="동시 실행 수 (메모리가 모자라면 1)")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.jobs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "queue_limits.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for sc in SCENARIOS:
        for p in GRID:
            print(f"\n[{sc}] {p}")
            print(f"{'value':>6} " + " ".join(f"{lbl:>20}" for _, lbl in METRICS))
            for r in rows:
                if r["scenario"] == sc and r["param"] == p:
                    print(f"{str(r['value']):>6} " + " ".join(f"{r[m]:>20.3f}" for m, _ in METRICS))
    print("\nsuggested (lead +2% / on-time -1%p 안에서 가장 빡빡한 값):")
    for p, v in suggest(rows).items():
        if p == "SPARE_BUILD_PLATFORMS":     # 예비 판 수는 공장에 있는 판 수(parameters.py) -> 표로만 비교
            print(f"  {p:<24} (parameters.py 값 {SimConfig.from_parameters().SPARE_BUILD_PLATFORMS} 유지, 표 참고)")
        else:
            print(f"  {p:<24} {v}")
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
