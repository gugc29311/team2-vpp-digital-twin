# -*- coding: utf-8 -*-
"""
판 확정 대기 T(BATCH_MAX_WAIT_TIME) 비교 [v0.7.3]. parameters.py 는 고치지 않음 — 같은 시드로 T 만 바꿈.

  T = 첫 부품이 판에 올라간 뒤 판을 닫을 수 있게 되는 근무시간. T 가 지나도 빈 프린터가 없으면 계속 채움
  (BATCH_CLOSE_WHEN_PRINTER_FREE). 8h 는 출력이 4–9h 이던 때 정한 값이라, 출력이 평균 46h 인 지금도 맞는지 확인.
  T 가 짧으면 프린터가 비었을 때 판을 바로 올림(대기 짧음, 판당 부품 적음), 길면 판을 더 채움(출력 횟수 적음).

실행 (프로젝트 최상위):
  python -m src.experiments.batch_wait               # 30회 x 100주, Normal · Stress (결과 outputs/batch_wait.csv)
  python -m src.experiments.batch_wait --reps 5 --weeks 20
"""
import argparse
import csv
import os

from src.experiments.recommended import print_table, run

T_VALUES = (0, 2, 4, 8, 16)
CONFIGS = {f"T{t}h": {"BATCH_MAX_WAIT_TIME": ("const", t, "h")} for t in T_VALUES}


def main():
    ap = argparse.ArgumentParser(description="batch max wait T comparison")
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--scenarios", nargs="+", default=["Normal", "Stress"])
    ap.add_argument("--jobs", type=int, default=2, help="동시 실행 수 (메모리가 모자라면 1)")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs, CONFIGS)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "batch_wait.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print_table(rows)
    print(f"\nsaved {path}")


if __name__ == "__main__":
    main()
