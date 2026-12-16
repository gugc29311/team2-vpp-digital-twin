# -*- coding: utf-8 -*-
"""
워밍업 · 안정성 확인 [v0.7.4]: 결과 숫자를 믿을 수 있는 실행 조건인지 본다.

  1) 워밍업 (Welch 방법): 워밍업 없이 빈 공장에서 시작해 주별 평균 WIP · 리드타임을 반복 평균하고,
     5주 이동평균이 처음으로 뒤쪽 절반 평균의 95% 에 닿는 주 = 필요한 워밍업 (needed).
     지금 설정 WARMUP_TIME = 5주와 비교하고, 그 차이가 측정 평균을 얼마나 바꾸는지(bias)도 냄.
  2) 안정성: 측정 구간 앞 절반 vs 뒤 절반 평균 WIP (100주면 1–50주 vs 51–100주).
     차이가 10% 넘게 계속 늘면 '공장이 넘쳐 WIP 가 계속 쌓임' (그 시나리오의 평균값은 실행 길이에 따라 바뀜).
  반복 수(30회)의 신뢰구간 반폭은 python main.py --mode random --reps 30 결과표에서 확인.

실행 (프로젝트 최상위):
  python -m src.experiments.stability                       # Normal · Stress, 10회 x 105주
  python -m src.experiments.stability --scenarios Normal --reps 5
  python -m src.experiments.stability --scenarios "High Demand" Stress --reps 30 --weeks 300   # 길게: 결국 멈추나?
"""
import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from src.analysis.kpi import _level_series, _step_stats
from src.experiments.replications import replication_seeds
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

WEEK = 168.0
SCENARIOS = ("Normal", "Stress")


def _weekly(args):
    """반복 1회: 0주부터 주별 [평균 WIP, 그 주에 끝난 주문의 평균 달력 리드타임 h]."""
    values, seed, weeks = args
    cfg = SimConfig(dict(values)).replace(RANDOM_SEED=seed)
    res = VPPSimulation(cfg, keep_events=False).run()
    wip = _level_series([(o.arrival_time, o.completed_time) for o in res.orders])
    out = []
    for w in range(weeks):
        a, b = w * WEEK, (w + 1) * WEEK
        done = [o.completed_time - o.arrival_time for o in res.orders
                if o.completed_time is not None and a <= o.completed_time < b]
        out.append((_step_stats(wip, a, b)[0], float(np.mean(done)) if done else float("nan")))
    return out


def warmup_week(series, tail_from, band=0.05, window=5):
    """
    빈 공장에서 시작한 이동평균이 처음으로 뒤쪽 평균의 (1 - band) 이상에 닿는 주 (0부터). 못 닿으면 None.
    워밍업은 '빈 공장 -> 평소 수준' 으로 차오르는 구간이라 처음 닿는 시점만 봄. 그 뒤의 오르내림은 정상상태의 흔들림이고,
    계속 느는지는 앞 · 뒤 절반 비교(growth)로 따로 판정 [v0.7.4: 예전 '±band 안에 끝까지 머묾' 기준은 흔들림 때문에 늘 None]
    """
    s = np.asarray(series, dtype=float)
    ref = np.nanmean(s[tail_from:])
    ma = np.array([np.nanmean(s[max(0, i - window + 1):i + 1]) for i in range(len(s))])
    hit = np.nonzero(ma >= (1 - band) * ref)[0]
    return int(hit[0]) if len(hit) else None


def warmup_bias(series, set_weeks, needed):
    """워밍업을 set_weeks 로 둘 때 측정 평균이 needed 로 둘 때보다 얼마나 다른가 (상대값). needed 가 None 이면 nan."""
    if needed is None:
        return float("nan")
    s = np.asarray(series, dtype=float)
    a, b = np.nanmean(s[set_weeks:]), np.nanmean(s[max(needed, set_weeks):])
    return float(round((a - b) / b, 6)) if b else float("nan")


def run(reps=10, weeks=100, scenarios=SCENARIOS, jobs=2):
    rows = []
    for sc in scenarios:
        base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO=sc)
        total = weeks + int(round(base.WARMUP_TIME / WEEK))
        cfg = base.replace(WARMUP_TIME=0.0, SIMULATION_TIME=total * WEEK)
        args = [(cfg.values, s, total) for s in replication_seeds(reps, cfg.REPLICATION_ROOT_SEED)]
        if jobs and jobs > 1:
            with ProcessPoolExecutor(max_workers=min(jobs, reps)) as ex:
                res = list(ex.map(_weekly, args))
        else:
            res = [_weekly(a) for a in args]
        arr = np.array(res)                       # reps x weeks x 2
        wip, lead = np.nanmean(arr[:, :, 0], axis=0), np.nanmean(arr[:, :, 1], axis=0)
        warm = int(round(base.WARMUP_TIME / WEEK))
        meas = wip[warm:]
        half = len(meas) // 2
        first, second = float(np.mean(meas[:half])), float(np.mean(meas[half:]))
        tail = warm + half
        need_wip = warmup_week(wip, tail)
        rows.append({"scenario": sc, "reps": reps, "warmup_set_weeks": warm,
                     "warmup_needed_wip": need_wip, "warmup_needed_lead": warmup_week(lead, tail),
                     "warmup_bias_wip": warmup_bias(wip, warm, need_wip),
                     "wip_first_half": first, "wip_second_half": second,
                     "wip_growth": (second - first) / first if first else float("nan"),
                     "weekly_wip": [round(x, 2) for x in wip]})
        print(f"  done: {sc}", flush=True)
    return rows


def print_table(rows):
    print(f"\n{'scenario':<10}{'warm-up set':>12}{'needed(WIP)':>13}{'needed(lead)':>14}"
          f"{'bias':>8}{'WIP 1st half':>14}{'WIP 2nd half':>14}{'growth':>9}")
    for r in rows:
        need = lambda v: "–" if v is None else f"{v} wk"
        print(f"{r['scenario']:<10}{r['warmup_set_weeks']:>9} wk{need(r['warmup_needed_wip']):>13}"
              f"{need(r['warmup_needed_lead']):>14}{r['warmup_bias_wip']:>8.1%}{r['wip_first_half']:>14.1f}{r['wip_second_half']:>14.1f}"
              f"{r['wip_growth']:>9.1%}")
    print("\n판정: needed <= set 이면 워밍업 충분. needed > set 이어도 bias(설정 워밍업으로 잰 평균 WIP 의 차이)가 1% 안이면 영향 없음.\n"
          "      growth 가 +10% 를 넘으면 WIP 가 계속 쌓이는 중 (평균값이 실행 길이에 따라 바뀜).")


def main():
    ap = argparse.ArgumentParser(description="Warm-up length and steady state check")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--weeks", type=int, default=100)
    ap.add_argument("--scenarios", nargs="+", default=list(SCENARIOS))
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.scenarios, a.jobs)
    print_table(rows)
    os.makedirs("outputs", exist_ok=True)
    with open(os.path.join("outputs", "stability.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "week", "wip_mean"])
        for r in rows:
            for i, v in enumerate(r["weekly_wip"]):
                w.writerow([r["scenario"], i, v])
    print("\n저장: outputs/stability.csv (주별 평균 WIP)")


if __name__ == "__main__":
    main()
