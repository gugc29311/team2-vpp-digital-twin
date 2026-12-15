# -*- coding: utf-8 -*-
"""
인원 구성 비교 실험.
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용.
실행 (프로젝트 최상위):
  python -m src.experiments.staffing                       # 30회 x 100주, Normal·Stress
  python -m src.experiments.staffing --reps 5 --weeks 20   # 빠른 확인용
결과: outputs/staffing.csv (평균 + 95% CI 반폭) + 화면 표
"""
import argparse
import csv
import os

from src.experiments.replications import run_replications, summarize
from src.model.config import SimConfig

ROLES = ("job_assignment_workers", "post_process_workers", "quality_inspectors")
PREFIX = {"job_assignment_workers": "JA", "post_process_workers": "PP", "quality_inspectors": "QI"}


def _staff(ja, pp, qi):
    return {"JOB_ASSIGNMENT_WORKER_COUNT": ja, "POST_PROCESS_WORKER_COUNT": pp, "QUALITY_INSPECTOR_COUNT": qi}


def _all_skills(ja, pp, qi):
    """pooled 용: 모든 사람이 세 가지 일을 다 할 수 있음."""
    out = {}
    for role, n in zip(ROLES, (ja, pp, qi)):
        for i in range(n):
            out[f"{PREFIX[role]}{i + 1}"] = {"skills": [r for r in ROLES if r != role]}
    return out


CONFIGS = {
    "A_base_3-3-1": _staff(3, 3, 1),
    "B_2-4-1": _staff(2, 4, 1),
    "C_1-5-1": _staff(1, 5, 1),
    "D_cross_3-3-1": {**_staff(3, 3, 1), "WORKFORCE_MODE": "cross",
                      "WORKER_OVERRIDES": {w: {"skills": ["post_process_workers"]}
                                           for w in ("JA1", "JA2", "JA3", "QI1")}},
    "E_pooled_3-3-1": {**_staff(3, 3, 1), "WORKFORCE_MODE": "pooled", "WORKER_OVERRIDES": _all_skills(3, 3, 1)},
    "F_3-4-1_(8ppl)": _staff(3, 4, 1),
}
SCENARIOS = ("Normal", "Stress")
METRICS = [  # (KPI 키, 화면 이름, 퍼센트 표시)
    ("util_post_process_workers", "PP util", True),
    ("util_job_assignment_workers", "JA util", True),
    ("util_quality_inspectors", "QI util", True),
    ("printer_rho", "printer rho", True),
    ("on_time_all", "on-time all", True),
    ("on_time_urgent", "on-time urgent", True),
    ("lead_work_h_mean", "lead work h", False),
    ("lead_calendar_h_mean", "lead cal h", False),
    ("throughput_per_week", "thru/wk", False),
    ("wip_mean", "WIP", False),
]


def build_cfg(scenario, overrides, weeks=None):
    base = SimConfig.from_parameters()
    extra = {}
    if weeks is not None:
        extra["SIMULATION_TIME"] = base.WARMUP_TIME + weeks * 168
    return base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **overrides)


def run(reps=30, weeks=None, scenarios=SCENARIOS, jobs=None, configs=CONFIGS):
    rows = []
    keys = [m for m, _, _ in METRICS]
    for sc in scenarios:
        for name, over in configs.items():
            cfg = build_cfg(sc, over, weeks)
            s = summarize(run_replications(cfg, n=reps, jobs=jobs), keys)  # 공통 난수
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
        print(f"{'config':<18}" + "".join(f"{lbl:>15}" for _, lbl, _ in METRICS))
        for r in rows:
            if r["scenario"] != sc:
                continue
            cells = [f"{r[m]:.1%}" if pct else f"{r[m]:.1f}" for m, _, pct in METRICS]
            print(f"{r['config']:<18}" + "".join(f"{c:>15}" for c in cells))


def main():
    ap = argparse.ArgumentParser(description="staffing comparison")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "staffing.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
