# -*- coding: utf-8 -*-
"""
긴급 주문 처리 규칙 비교 실험 [v0.7.1].
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용. 같은 시드(공통 난수)로 조합끼리 비교.

  프린터 순서 규칙 DEFAULT_SCHEDULING_RULE : FCFS / URGENT_FIRST / EDD
      (빈 프린터가 생겼을 때 '기다리던 판 중 어느 것을 확정할지'도 같은 규칙을 따름)
  긴급 판 URGENT_BATCH_MAX_WAIT_TIME : mixed (일반 판에 섞음, 기본) / separate (긴급끼리만, 4 근무h 안에 확정)

결과: 납기 준수(전체 · 긴급 · 일반) · 리드타임 · 프린터 부하율 · 판당 부품 수 + 긴급 주문이 단계별로 보낸 시간(달력 h)
  stage_*: ja = 도착 -> 판에 올라감, batch = 판 확정까지, queue = 출력 시작까지(준비 + 프린터 대기), print = 출력,
           post = 출력 끝 -> 완료(탈거 · 세척 · UV · 후가공 · 검사 · 포장, 작업자 대기 포함)

실행 (프로젝트 최상위):
  python -m src.experiments.urgent --jobs 2              # 30회 x 100주, Normal · Stress (결과 outputs/urgent.csv)
  python -m src.experiments.urgent --reps 5 --weeks 20   # 빠른 확인용
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from src.analysis.kpi import kpis, order_stage_table
from src.experiments.replications import replication_seeds, summarize
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

SCENARIOS = ("Normal", "Stress")
URGENT_T = ("const", 4, "h")
CONFIGS = {f"{rule}_{mode}": {"DEFAULT_SCHEDULING_RULE": rule,
                              "URGENT_BATCH_MAX_WAIT_TIME": URGENT_T if mode == "separate" else None}
           for mode in ("mixed", "separate") for rule in ("FCFS", "URGENT_FIRST", "EDD")}
STAGES = ("ja", "batch", "queue", "print", "post")
METRICS = [("on_time_all", "on-time", True), ("on_time_urgent", "urgent", True), ("on_time_normal", "normal", True),
           ("lead_work_h_mean", "lead work h", False), ("printer_rho", "printer ρ", True),
           ("mean_batch_size", "parts/plate", False)] + \
          [(f"urgent_stage_{s}", f"urg {s} h", False) for s in STAGES]


def _one(args):
    values, seed = args
    res = VPPSimulation(SimConfig(dict(values)).replace(RANDOM_SEED=seed), keep_events=False).run()
    out = kpis(res)
    rows = [r for r in order_stage_table(res) if r["priority"] == "URGENT"]
    for s in STAGES:
        out[f"urgent_stage_{s}"] = float(np.mean([r[s] for r in rows])) if rows else float("nan")
    return out


def build_cfg(scenario, overrides, weeks=None):
    base = SimConfig.from_parameters()
    extra = {"SIMULATION_TIME": base.WARMUP_TIME + weeks * 168} if weeks else {}
    return base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **overrides)


def run(reps=30, weeks=None, scenarios=SCENARIOS, jobs=2, configs=CONFIGS):
    rows, keys = [], [m for m, _, _ in METRICS]
    for sc in scenarios:
        for name, over in configs.items():
            cfg = build_cfg(sc, over, weeks)
            args = [(cfg.values, s) for s in replication_seeds(reps, cfg.REPLICATION_ROOT_SEED)]   # 공통 난수
            if jobs and jobs > 1:
                with ProcessPoolExecutor(max_workers=min(jobs, reps)) as ex:
                    res = list(ex.map(_one, args))
            else:
                res = [_one(a) for a in args]
            s = summarize(res, keys)
            row = {"scenario": sc, "config": name, "n": reps}
            for m in keys:
                row[m] = s[m]["mean"] if m in s else float("nan")
                row[m + "_ci"] = (s[m]["ci_hi"] - s[m]["mean"]) if m in s else float("nan")
            rows.append(row)
            print(f"  done: {sc} / {name}", flush=True)
    return rows


def print_table(rows):
    for sc in dict.fromkeys(r["scenario"] for r in rows):
        print(f"\n[{sc}]")
        print(f"{'config':<22}" + "".join(f"{lbl:>13}" for _, lbl, _ in METRICS))
        for r in rows:
            if r["scenario"] == sc:
                cells = [f"{r[m]:.1%}" if pct else f"{r[m]:.1f}" for m, _, pct in METRICS]
                print(f"{r['config']:<22}" + "".join(f"{c:>13}" for c in cells))


def main():
    ap = argparse.ArgumentParser(description="urgent order rules comparison")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--jobs", type=int, default=2, help="동시 실행 수 (메모리가 모자라면 1)")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "urgent.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
