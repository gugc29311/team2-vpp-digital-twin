# -*- coding: utf-8 -*-
"""
λ 재보정 [v0.7.0]: 출력시간을 레이저 스캔 식으로 바꾼 뒤 시나리오 주문량을 다시 맞춘다.

기준 (2026-12-14 과 같음): 시나리오별 '병목 자원' 가동률 = Normal 80% · High Demand 92% · Stress 97%.
  병목 = 프린터 부하율 ρ · 작업자(JA · 후가공 · 검사) 가동률 중 가장 높은 것.
순서
  0) 무부하 리드타임: 주문 0.5건/주로 거의 기다림 없이 흘렸을 때 주문 리드타임(근무시간) 분포 -> 납기 여유 기준
  1) 프린터 유효 처리용량 측정 (전체 공정, 작업자 20배, 시드 42/7/123 평균) -> ρ 의 분모
  2) 시나리오마다 λ 를 비례 보정으로 반복: λ_new = λ x 목표 / 병목 가동률 (가동률은 λ 에 거의 비례)
     λ = 1건/주에서 시작해 Normal -> High Demand -> Stress 순으로 앞 결과에서 이어감
     반복마다 reps 회 독립 반복 평균으로 판단, 목표와 0.5%p 안이면 멈춤
  3) 결과 λ 에서 자원별 가동률 · 출력시간 · 배치 크기 · 리드타임 · 납기 준수율 출력

실행
  python -m src.experiments.calibrate                      # parameters.py 프린터 대수, 10회 반복
  python -m src.experiments.calibrate --printers 2 3 4     # 프린터 대수별로 비교 (병목이 어디로 가는지)
  python -m src.experiments.calibrate --reps 30            # 최종 값 확정용
"""
import argparse

import numpy as np

from src.model.simulation import VPPSimulation
from src.analysis.capacity import measure_printer_capacity
from src.experiments.replications import run_replications, summarize
from src.model.config import SimConfig

TARGETS = {"Normal": 0.80, "High Demand": 0.92, "Stress": 0.97}
RESOURCES = (("printer_rho", "printer ρ"), ("util_job_assignment_workers", "JA"),
             ("util_post_process_workers", "post-proc"), ("util_quality_inspectors", "inspect"))
REPORT = (("util_washing_machines", "wash", True), ("util_uv_curing_machines", "UV", True),
          ("mean_build_time_h", "build h", False), ("mean_batch_size", "parts/plate", False),
          ("vat_changes_per_week", "vat chg/wk", False), ("lead_work_h_mean", "lead work h", False),
          ("on_time_all", "on-time", True), ("on_time_urgent", "on-time urg", True))


def capacity(cfg):
    # 출력이 느려져 예전 포화 주문량(2000건/주)은 대기 배치만 쌓임 -> 200건/주로도 충분히 포화
    vals = [measure_printer_capacity(cfg, saturation_rate=200.0, seed=s, full_flow=True) for s in (42, 7, 123)]
    return sum(vals) / len(vals), vals


def no_load_lead(cfg, lam=0.5, seeds=(42, 7, 123)):
    """거의 빈 공장에서 주문 리드타임 [근무 h] (도착 -> 완료). 납기 여유를 이 값의 배수로 잡기 위한 기준."""
    lw, lc = [], []
    for s in seeds:
        res = VPPSimulation(cfg.replace(ORDER_ARRIVAL_RATE_PER_WEEK=lam, RANDOM_SEED=s), keep_events=False).run()
        for o in res.orders:
            if o.completed_time is not None and o.arrival_time >= cfg.WARMUP_TIME:
                lw.append(res.calendar.work_hours(o.arrival_time, o.completed_time))
                lc.append(o.completed_time - o.arrival_time)
    q = lambda x, p: float(np.percentile(x, p))
    return {"n": len(lw), "work": (float(np.mean(lw)), q(lw, 10), q(lw, 50), q(lw, 90), max(lw)),
            "cal": (float(np.mean(lc)), q(lc, 50), q(lc, 90))}


def _means(cfg, lam, reps, jobs):
    rows = run_replications(cfg.replace(ORDER_ARRIVAL_RATE_PER_WEEK=lam), n=reps, jobs=jobs)
    keys = [k for k, _ in RESOURCES] + [k for k, _, _ in REPORT]
    s = summarize(rows, [k for k in keys if k in rows[0]])
    return {k: v["mean"] for k, v in s.items()}


def bottleneck(m):
    cand = {lbl: m[k] for k, lbl in RESOURCES if k in m}
    name = max(cand, key=cand.get)
    return name, cand[name]


def solve(cfg, target, lam0, reps, jobs, tol=0.005, iters=8):
    lam, m = lam0, None
    for _ in range(iters):
        m = _means(cfg, lam, reps, jobs)
        _, u = bottleneck(m)
        if abs(u - target) <= tol:
            break
        lam = lam * target / max(u, 1e-6)
    return lam, m


def main():
    ap = argparse.ArgumentParser(description="λ recalibration (bottleneck utilization 80/92/97%)")
    ap.add_argument("--printers", type=int, nargs="+")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--weeks", type=int, help="측정 주 수 (기본 parameters.py = 100주)")
    ap.add_argument("--jobs", type=int)
    a = ap.parse_args()
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random")
    if a.weeks:
        base = base.replace(SIMULATION_TIME=base.WARMUP_TIME + a.weeks * 168)
    nl = no_load_lead(base)
    w, c = nl["work"], nl["cal"]
    print(f"no-load lead time ({nl['n']} orders): work h mean {w[0]:.1f} · p10 {w[1]:.1f} · p50 {w[2]:.1f} · "
          f"p90 {w[3]:.1f} · max {w[4]:.1f} | calendar h mean {c[0]:.1f} · p50 {c[1]:.1f} · p90 {c[2]:.1f}")
    print(f"current due slack (business h): normal {base.DUE_DATE_SLACK_NORMAL} · urgent {base.DUE_DATE_SLACK_URGENT}",
          flush=True)
    for n in a.printers or [base.VPP_PRINTER_COUNT]:
        cfg = base.replace(VPP_PRINTER_COUNT=n)
        cap, vals = capacity(cfg)
        cfg = cfg.replace(PRINTER_EFFECTIVE_CAPACITY_H_PER_WEEK=round(cap, 1), PRINTER_CAPACITY_MEASURED_PRINTERS=n)
        print(f"\n=== printers {n}: effective capacity (full flow) {cap:.1f} h/week "
              f"(seed 42/7/123 = {', '.join(f'{v:.1f}' for v in vals)}) ===", flush=True)
        lam = 1.0    # 일부러 낮게 시작: 과부하에서는 가동률이 100% 에 붙어 비례 보정이 느림
        print(f"{'scenario':<12}{'λ/week':>8}{'bottleneck':>12}" + "".join(f"{lbl:>11}" for _, lbl in RESOURCES)
              + "".join(f"{lbl:>13}" for _, lbl, _ in REPORT))
        for sc, target in TARGETS.items():
            lam, m = solve(cfg.replace(SCENARIO=sc), target, lam, a.reps, a.jobs)
            name, _ = bottleneck(m)
            cells = [f"{m.get(k, float('nan')):.1%}" for k, _ in RESOURCES]
            cells2 = [(f"{m.get(k, float('nan')):.1%}" if pct else f"{m.get(k, float('nan')):.2f}") for k, _, pct in REPORT]
            print(f"{sc:<12}{lam:>8.2f}{name:>12}" + "".join(f"{c:>11}" for c in cells)
                  + "".join(f"{c:>13}" for c in cells2), flush=True)


if __name__ == "__main__":
    main()
