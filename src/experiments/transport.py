# -*- coding: utf-8 -*-
"""
운반 · 복도 · 주문 수량 민감도 실험 [v0.9.0].
"AMR 대수 · 속도 · 충전 · 복도 혼잡 · 주문당 부품 수를 바꿔도 지금 결론(납기 · 병목)이 그대로인가?"
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용. 모든 값은 ⚠️ 가정 (인터뷰 확인).

실행 (프로젝트 최상위):
  python -m src.experiments.transport                          # 30회 x 100주, Normal · High Demand (약 6분)
  python -m src.experiments.transport --reps 5 --weeks 20      # 빠른 확인용
  python -m src.experiments.transport --only base amr1         # 일부 설정만
결과: outputs/transport.csv (평균 + 95% CI 반폭) + 화면 표. 같은 시드(공통 난수)로 설정끼리 비교.

설정 이름
  base       기본값 (AMR 2대 · 충전 없음 · 혼잡 없음) = README 결과
  amr1       AMR 1대
  amr_slow   AMR 속도 0.5 m/s (기본 1.0)
  amr_slow3  AMR 속도 0.3 m/s
  charge     충전: 배터리 8h · 20% 이하에서 충전 · 완충 2h
  charge_hard AMR 1대 · 배터리 2h · 30% 이하 · 완충 6h (일부러 힘든 설정)
  jam1       복도 혼잡: 칸(2.5 m)당 한 방향 1명
  jam1_slow  복도 혼잡 1명 + AMR 4대 · 0.3 m/s (복도에 AMR 이 오래 머무는 설정)
  qty_1_4    주문당 부품 1~4개 (들어오는 부품 수는 그대로: λ 를 평균 수량으로 나눔)
  qty_1_4_busy  주문당 부품 1~4개, λ 는 그대로 (부품이 평균 2.5배 -> 과부하)
  qty_slack8 / 16 / 32  qty_1_4 + 추가 부품 1개당 납기 여유 근무시간 8 / 16 / 32 h [v0.9.1]
  worst      amr1 + amr_slow + charge_hard + jam1 한꺼번에
"""
import argparse
import csv
import os

from src.experiments.replications import run_replications, summarize
from src.experiments.scenarios import with_order_quantity
from src.model.config import SimConfig

SCENARIOS = ("Normal", "High Demand")

CONFIGS = {
    "base": {},
    "amr1": dict(AMR_COUNT=1),
    "amr_slow": dict(AMR_SPEED_M_S=0.5),
    "amr_slow3": dict(AMR_SPEED_M_S=0.3),
    "charge": dict(AMR_BATTERY_ACTIVE_H=8.0, AMR_CHARGE_BELOW=0.2, AMR_FULL_CHARGE_H=2.0),
    "charge_hard": dict(AMR_COUNT=1, AMR_BATTERY_ACTIVE_H=2.0, AMR_CHARGE_BELOW=0.3, AMR_FULL_CHARGE_H=6.0),
    "jam1": dict(CORRIDOR_LANE_CAPACITY=1),
    "jam1_slow": dict(CORRIDOR_LANE_CAPACITY=1, AMR_COUNT=4, AMR_SPEED_M_S=0.3),
    "qty_1_4": dict(QUANTITY=("uniform", 1, 4)),
    "qty_1_4_busy": dict(QUANTITY=("uniform", 1, 4), KEEP_PART_RATE=False),
    # [v0.9.1] 부품이 많은 주문은 납기 여유도 늘림 (추가 부품 1개당 근무시간 8 / 16 / 32 h)
    "qty_slack8": dict(QUANTITY=("uniform", 1, 4), DUE_DATE_SLACK_PER_EXTRA_PART_H=8.0),
    "qty_slack16": dict(QUANTITY=("uniform", 1, 4), DUE_DATE_SLACK_PER_EXTRA_PART_H=16.0),
    "qty_slack32": dict(QUANTITY=("uniform", 1, 4), DUE_DATE_SLACK_PER_EXTRA_PART_H=32.0),
    "worst": dict(AMR_COUNT=1, AMR_SPEED_M_S=0.5, AMR_BATTERY_ACTIVE_H=2.0, AMR_CHARGE_BELOW=0.3,
                  AMR_FULL_CHARGE_H=6.0, CORRIDOR_LANE_CAPACITY=1),
}

# (KPI 키, 표 이름, 비율 여부)
METRICS = [
    ("on_time_all", "On-time", True),
    ("on_time_urgent", "On-time urg.", True),
    ("lead_work_h_mean", "Lead (wh)", False),
    ("printer_rho", "Printer ρ", True),
    ("throughput_per_week", "Orders/wk", False),
    ("amr_wait_h_mean", "AMR wait (h)", False),
    ("amr_charge_h_per_week", "Charge h/wk", False),
    ("corridor_jam_h_per_week", "Jam h/wk", False),
]


def build_cfg(scenario, overrides, weeks=None):
    base = SimConfig.from_parameters()
    extra = {}
    if weeks is not None:
        extra["SIMULATION_TIME"] = base.WARMUP_TIME + weeks * 168
    over = dict(overrides)
    qty = over.pop("QUANTITY", None)
    keep = over.pop("KEEP_PART_RATE", True)
    cfg = base.replace(ORDER_SOURCE="random", SCENARIO=scenario, **extra, **over)
    return with_order_quantity(cfg, qty, keep_part_rate=keep) if qty else cfg


def run(reps=30, weeks=None, scenarios=SCENARIOS, jobs=None, configs=CONFIGS):
    rows = []
    keys = [m for m, _, _ in METRICS]
    for sc in scenarios:
        for name, over in configs.items():
            cfg = build_cfg(sc, over, weeks)
            reps_rows = run_replications(cfg, n=reps, jobs=jobs)               # 설정끼리 같은 시드(공통 난수)
            present = [m for m in keys if all(m in r for r in reps_rows)]      # 꺼 둔 기능의 KPI 는 키가 없음 -> 표에는 –
            s = summarize(reps_rows, present)
            row = {"scenario": sc, "config": name, "n": reps}
            for m in keys:
                ok = m in s and s[m]["mean"] == s[m]["mean"]
                row[m] = s[m]["mean"] if ok else float("nan")
                row[m + "_ci"] = (s[m]["ci_hi"] - s[m]["mean"]) if ok else float("nan")
            rows.append(row)
            print(f"  done: {sc} / {name}", flush=True)
    return rows


def print_table(rows):
    for sc in dict.fromkeys(r["scenario"] for r in rows):
        print(f"\n[{sc}]")
        print(f"{'config':<14}" + "".join(f"{lbl:>14}" for _, lbl, _ in METRICS))
        for r in rows:
            if r["scenario"] != sc:
                continue
            cells = []
            for m, _, pct in METRICS:
                v = r[m]
                cells.append("–" if v != v else (f"{v:.1%}" if pct else f"{v:.2f}"))
            print(f"{r['config']:<14}" + "".join(f"{c:>14}" for c in cells))


def main():
    ap = argparse.ArgumentParser(description="transport / corridor / quantity sensitivity")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--only", nargs="+", choices=list(CONFIGS), help="일부 설정만 (기본: 전부)")
    ap.add_argument("--jobs", type=int)
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    configs = {k: v for k, v in CONFIGS.items() if not a.only or k in a.only}
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs, configs)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "transport.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
