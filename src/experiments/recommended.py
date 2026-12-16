# -*- coding: utf-8 -*-
"""
Recommended 프리셋 효과 실험 [v0.7.3]: 추천안을 이루는 설정을 하나씩 켜 보고, 모두 켠 결과와 비교한다.
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용. 같은 시드(공통 난수)로 조합끼리 비교.

  base                 : parameters.py 그대로 (FCFS, 긴급을 일반 판에 섞음, 판 바로 확정 T=0, 예비 판 1 · 다른 상한 없음)
  +limits              : With Limits 상한만 — 비교용 (WIP 상한 접수 줄이 FIFO 라 Stress 에서 긴급이 묶임)
  Recommended          : 프린터 순서 규칙 URGENT_FIRST (src/experiments/scenarios.py 의 Recommended 프리셋과 같음)
  Rec+urgent_plates_4h : Recommended + 긴급끼리 판(4 근무h 안에 확정) — 비교용
  Rec+urgent_plates_0h : Recommended + 긴급끼리 판(바로 확정) — 비교용 (긴급 납기 최대, 일반 납기 손해)
  Rec+saturday         : Recommended + 토요일 근무 — 비교용 (공장 운영 결정이라 추천안에 넣지 않음)

실행 (프로젝트 최상위):
  python -m src.experiments.recommended              # 30회 x 100주, Normal · Stress (결과 outputs/recommended.csv)
  python -m src.experiments.recommended --reps 5 --weeks 20   # 빠른 확인용
  python -m src.experiments.recommended --configs Rec+saturday   # 일부 조합만 (결과 recommended_part.csv)
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

from src.analysis.kpi import kpis
from src.experiments.replications import replication_seeds, summarize
from src.experiments.scenarios import LIMITS, RECOMMENDED, URGENT_PLATES
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

SCENARIOS = ("Normal", "Stress")
CONFIGS = {"base": {}, "+limits": dict(LIMITS), "Recommended": dict(RECOMMENDED),
           **{f"Rec+urgent_plates_{t}": {**RECOMMENDED, **over} for t, over in URGENT_PLATES.items()},
           "Rec+saturday": {**RECOMMENDED, "WORK_DAYS": 6},
           # 퇴근 직전 셋업을 잔업으로 마치고 밤새 출력하는 경우 (v0.7.3 까지의 규칙, 인터뷰 Q11 답에 따라)
           "Rec+overtime_setup": {**RECOMMENDED, "SETUP_WITHIN_SHIFT": False}}
METRICS = [("on_time_all", "on-time", True), ("on_time_urgent", "urgent", True), ("on_time_normal", "normal", True),
           ("lead_calendar_h_mean", "lead cal h", False), ("throughput_per_week", "thru/wk", False),
           ("printer_rho", "printer ρ", True), ("mean_batch_size", "parts/plate", False),
           ("wip_mean", "WIP", False), ("printer_blocked_h_per_week", "blocked h/wk", False)]


def _one(args):
    values, seed = args
    return kpis(VPPSimulation(SimConfig(dict(values)).replace(RANDOM_SEED=seed), keep_events=False).run())


def build_cfg(scenario, overrides, weeks=None):
    base = SimConfig.from_parameters()
    extra = {"SIMULATION_TIME": base.WARMUP_TIME + weeks * 168} if weeks else {}
    return base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **overrides)


def run(reps=30, weeks=None, scenarios=SCENARIOS, jobs=2, configs=CONFIGS, extra_keys=()):
    """extra_keys = METRICS 외에 평균을 낼 KPI (sensitivity.py 가 작업자 가동률에 씀)."""
    rows, keys = [], [m for m, _, _ in METRICS] + list(extra_keys)
    for sc in scenarios:
        for name, over in configs.items():
            cfg = build_cfg(sc, over, weeks)
            args = [(cfg.values, s) for s in replication_seeds(reps, cfg.REPLICATION_ROOT_SEED)]   # 공통 난수
            if jobs and jobs > 1:
                with ProcessPoolExecutor(max_workers=min(jobs, reps)) as ex:
                    res = list(ex.map(_one, args))
            else:
                res = [_one(a) for a in args]
            if reps >= 2:
                s = summarize(res, keys)
                mean = {m: s[m]["mean"] if m in s else float("nan") for m in keys}
                ci = {m: (s[m]["ci_hi"] - s[m]["mean"]) if m in s else float("nan") for m in keys}
            else:                                   # summarize 는 2회 이상만 계산
                mean = {m: float(res[0].get(m, float("nan"))) for m in keys}
                ci = {m: float("nan") for m in keys}
            row = {"scenario": sc, "config": name, "n": reps}
            for m in keys:
                row[m], row[m + "_ci"] = mean[m], ci[m]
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
    ap = argparse.ArgumentParser(description="Recommended preset: effect of each part")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--configs", nargs="+", choices=list(CONFIGS), help="일부 조합만 실행 (기본: 전부)")
    ap.add_argument("--jobs", type=int, default=2, help="동시 실행 수 (메모리가 모자라면 1)")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    configs = {k: CONFIGS[k] for k in a.configs} if a.configs else CONFIGS
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs, configs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "recommended_part.csv" if a.configs else "recommended.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
