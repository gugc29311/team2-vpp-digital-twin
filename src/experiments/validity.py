# -*- coding: utf-8 -*-
"""
타당성 점검 [v0.7.4]: 모델 출력이 공개 자료 · 단순 계산과 맞는지 한 번에 확인한다.

  1) 출력 속도 g/h   : 판마다 (레진 g) / (출력시간 - 셋업) -> 공개 600 mm급 SLA 75–180 g/h 와 비교 [v0.8.3: parameters · 테스트 · 근거표와 같은 범위로]
                       레진 밀도 1.1 g/cm³ 가정 (일반 SLA 레진 1.05–1.2)
  2) 층당 시간       : 판마다 (출력시간 - 셋업) / 층수 -> 링크솔루션 범퍼 사례 51 h / 4,701층 = 약 39 s/층과 비교
                       (사례는 SL-1600/2300 대형기라 같은 규모인지만 봄)
  3) 부하율 계산 검산 : 주당 주문 / (1 - 재출력 비중) / 판당 부품 x 판 평균 출력시간 / 유효용량 = ρ 인지
  4) 리틀의 법칙     : WIP = 도착률 x 리드타임 (kpi 의 wip_mean vs wip_little)

실행 (프로젝트 최상위):
  python -m src.experiments.validity                # Normal, 시드 3개 x 40주
"""
import argparse

import numpy as np

from src.analysis.kpi import kpis
from src.model.config import SimConfig
from src.model.simulation import VPPSimulation

RESIN_G_PER_CM3 = 1.1
PUBLIC_G_PER_H = (75, 180)          # 600 mm급 SLA 사양서 범위 (근거표 3절 · parameters.py · test_scan_build_time). 220 = 링크 카탈로그 속도로 계산한 값
BUMPER_S_PER_LAYER = 51 * 3600 / 4701


def plates(res):
    """측정 구간에 출력이 끝난 판: [(층수, 순출력 h, 레진 g)]."""
    cfg, t0 = res.cfg, res.cfg.WARMUP_TIME
    out = []
    for b in res.batches:
        if b.print_end is None or b.print_start is None or b.print_start < t0 or not b.max_height:
            continue
        layers = int(np.ceil(round(b.max_height / cfg.LAYER_THICKNESS_MM, 9)))
        net = (b.build_time or 0.0) - (b.setup_time or 0.0)
        resin = sum(p.resin_mm3 or 0.0 for p in b.parts) / 1000.0 * RESIN_G_PER_CM3
        if net > 0:
            out.append((layers, net, resin))
    return out


def run(seeds=(42, 7, 123), weeks=40, scenario="Normal"):
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO=scenario)
    cfg = base.replace(SIMULATION_TIME=base.WARMUP_TIME + weeks * 168)
    ps, ks = [], []
    for s in seeds:
        res = VPPSimulation(cfg.replace(RANDOM_SEED=s), keep_events=False).run()
        ps += plates(res)
        ks.append(kpis(res))
    k = {key: float(np.mean([x[key] for x in ks])) for key in ks[0] if isinstance(ks[0][key], (int, float))}
    layers, net, grams = (np.array(c, dtype=float) for c in zip(*ps))
    gph, spl = grams / net, net * 3600 / layers
    cap = cfg.printer_capacity_h_per_week
    plates_wk = k["orders_per_week"] / (1 - k["rework_share_printed"]) / k["mean_batch_size"]   # 재출력 비중 = 출력 부품 중 재출력
    return {"plates": len(ps), "gph": gph, "s_per_layer": spl, "layers": layers, "net_h": net,
            "plates_per_week_calc": plates_wk, "plates_per_week": k["batches_per_week"],
            "rho_calc": plates_wk * k["mean_build_time_h"] / cap if cap else float("nan"),
            "rho": k["printer_rho"], "wip": k["wip_mean"], "wip_little": k["wip_little"]}


def report(r):
    q = lambda a: f"평균 {np.mean(a):.0f} · 중앙 {np.median(a):.0f} · 90% {np.percentile(a, 90):.0f}"
    lo, hi = PUBLIC_G_PER_H
    gph_mean = float(np.sum(r["gph"] * r["net_h"]) / np.sum(r["net_h"]))      # 출력시간 가중 평균
    print(f"\n판 {r['plates']}장 (측정 구간)")
    print(f"1) 출력 속도 g/h      : 시간 가중 {gph_mean:.0f} g/h ({q(r['gph'])})  -> 공개 {lo}–{hi} g/h "
          f"{'안' if lo <= gph_mean <= hi else '밖'}")
    print(f"2) 층당 시간 s/층     : {q(r['s_per_layer'])}  -> 범퍼 사례 {BUMPER_S_PER_LAYER:.0f} s/층")
    print(f"   층수               : {q(r['layers'])}, 순출력 h {q(r['net_h'])}")
    print(f"3) 부하율 검산        : 판/주 계산 {r['plates_per_week_calc']:.2f} vs 관측 {r['plates_per_week']:.2f}, "
          f"ρ 계산 {r['rho_calc']:.1%} vs 관측 {r['rho']:.1%}")
    print(f"4) 리틀의 법칙        : WIP {r['wip']:.2f} vs λ x W {r['wip_little']:.2f}")


def main():
    ap = argparse.ArgumentParser(description="Validity checks against public data and simple formulas")
    ap.add_argument("--weeks", type=int, default=40)
    ap.add_argument("--scenario", default="Normal")
    a = ap.parse_args()
    report(run(weeks=a.weeks, scenario=a.scenario))


if __name__ == "__main__":
    main()
