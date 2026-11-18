# -*- coding: utf-8 -*-
"""
큐·버퍼 상한 민감도 분석 [교수 피드백: 큐에 limit — 값은 찾아서 정할 것].

상한 하나씩(나머지는 None) 값을 바꿔 가며 시나리오 x 시드로 반복 실행하고, 처리량·리드타임·납기·WIP·Blocked 를 비교.
"상한을 얼마까지 조여도 처리량·리드타임이 안 나빠지는가" 를 보고 값을 고르는 근거로 쓴다.

  SPARE_BUILD_PLATFORMS : 예비 빌드 플랫폼 수 (0 = 예비 없음)
  WIP_LIMIT             : 공장 투입 주문 수 상한 (CONWIP)
  WASH_BUFFER_PARTS     : 세척기 앞 선반 [부품]
  UV_BUFFER_PARTS       : UV기 앞 선반 [부품]

실행 (프로젝트 최상위):  python -m src.experiments.queue_limits [--weeks 4] [--seeds 42 7 123] [--jobs 4]
결과: outputs/queue_limits.csv (설정·시나리오별 평균) + 화면 표
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

# 조사할 값 (None = 상한 없음 = 기준). 현재 모델의 관측 최대값 근처에서 조여 감
GRID = {
    "SPARE_BUILD_PLATFORMS": [None, 2, 1, 0],
    "WIP_LIMIT": [None, 300, 250, 225, 200, 175],
    "WASH_BUFFER_PARTS": [None, 60, 40, 30, 20],
    "UV_BUFFER_PARTS": [None, 60, 45, 30, 20],
}
SCENARIOS = ("Normal", "Stress")
METRICS = [("throughput_per_week", "throughput/wk"), ("lead_calendar_h_mean", "lead time (cal h)"),
           ("on_time_all", "on-time"), ("wip_mean", "WIP (arrival→done)"), ("wip_floor_max", "floor WIP max"),
           ("printer_blocked_h_per_week", "printer blocked h/wk"), ("wash_buffer_full_per_week", "wash shelf full/wk"),
           ("uv_buffer_full_per_week", "UV shelf full/wk")]


def _one(args):
    scenario, weeks, seed, param, value = args
    cfg = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO=scenario, RANDOM_SEED=seed,
                                              WARMUP_TIME=0, SIMULATION_TIME=weeks * 168, **{param: value})
    k = kpis(VPPSimulation(cfg, keep_events=False).run())
    return scenario, param, value, seed, {m: k[m] for m, _ in METRICS}


def run(weeks=4, seeds=(42, 7, 123), jobs=None, grid=GRID, scenarios=SCENARIOS):
    """[{scenario, param, value, metric 평균 ...}] — 각 칸은 시드 평균."""
    tasks = [(sc, weeks, s, p, v) for sc in scenarios for p, vals in grid.items() for v in vals for s in seeds]
    jobs = jobs or max(1, (os.cpu_count() or 2) - 1)
    if jobs > 1:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            out = list(ex.map(_one, tasks))
    else:
        out = [_one(t) for t in tasks]
    groups = {}
    for sc, p, v, _, m in out:
        groups.setdefault((sc, p, v), []).append(m)
    rows = []
    for (sc, p, v), ms in groups.items():
        rows.append({"scenario": sc, "param": p, "value": "none" if v is None else v, "n": len(ms),
                     **{m: float(np.nanmean([x[m] for x in ms])) for m, _ in METRICS}})
    return rows


def main():
    ap = argparse.ArgumentParser(description="queue / buffer limit sensitivity")
    ap.add_argument("--weeks", type=int, default=4)
    ap.add_argument("--seeds", type=int, nargs="+", default=[42, 7, 123])
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.weeks, a.seeds, a.jobs)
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
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
