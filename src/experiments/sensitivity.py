# -*- coding: utf-8 -*-
"""
민감도 분석 [v0.7.4]: 근거가 약한 추정값을 하나씩 바꿔도 모델의 결론이 그대로인지 본다.
parameters.py 는 고치지 않음 — 설정 덮어쓰기(replace)만 사용. 같은 시드(공통 난수)로 비교.

바꾸는 값 (기본값 대비 ±30%, 리코팅은 링크솔루션 공개 값 16.5초도)
  scan     SCAN_SPEED_MM_S            3,000 mm/s (g/h 에 맞춘 유효 속도)
  recoat   RECOAT_TIME_PER_LAYER      10 s  (+ 16.5 s = 커튼 코터 1.5 s + 대기 15 s, 링크솔루션 기술 글)
  vat      VAT_CHANGE_TIME            1 h
  setup    BUILD_SETUP_TIME           0.5 h
  fail     PRINT_FAILURE_RATE         3%
  uv       UV_CURING_TIME             Tri(15,45,120) min
  mtbf     프린터 MTBF                 250 가동h
  urgent   URGENT_PROBABILITY         10%
  post     후공정 · 검사 · 포장 작업시간  탈거 · 서포트 · 표면처리 · 검사 · 포장 부품당 시간 모두 (+ x2 · x3: 병목이 바뀌는 지점)
  inspfail INSPECTION_FAILURE_RATE    4%   (+ x2 = 8%)
  scan 'link catalog' = 링크 카탈로그 실사용 스캔 8 m/s + 리코팅 16.5 s (공개 g/h 대신 링크 자료를 믿는 경우)

모델에 없는 동작을 넣어 본 경우 (CHECKS, 하나씩만 · 동시 변화에는 안 넣음)
  dry      세척 뒤 건조 없음 · 2시간 (기본 30분 = Formlabs 권장 최소)  DRYING_TIME
  refill   레진 보충 정지를 판마다 셋업에 15분 더한 것 = 셋업 x1.5   BUILD_SETUP_TIME
  orient   부품을 눕혀 출력 = 높이 x0.7 · 바닥 세로 x1.3            PART_CATALOG
  fill     층마다 레이저로 굳히는 비율 0.05 · 0.1 · 0.2 (기본 0.32)  SCAN_FILL_RATIO
           [v0.7.5] 대형 부품은 두께 몇 mm 의 껍데기라 실제 비율이 더 낮을 수 있음 (범퍼 사례 역산 약 2%).
           출력시간에는 '비율 ÷ 스캔 속도'만 쓰이므로 비율을 낮추는 것 = 유효 스캔 속도를 올리는 것과 같음.
           레진 사용량(RESIN_FILL_RATIO)은 그대로 둠 — 결론 판정에 쓰지 않음

동시 변화 (--combo N): 위 10개 값을 한꺼번에, 각각 ±30% 안에서 무작위 배율(시드 고정)로 바꾼 조합 N개
  -> outputs/sensitivity_combo.csv (배율은 detail 열)

λ 다루기
  출력이 느려지면 같은 λ 로는 프린터가 넘쳐(ρ > 100%) 비교가 안 됨 -> 바꾼 값마다 λ 를 다시 맞춰
  프린터 부하율 80% (Normal 기준과 같은 바쁨)에서 비교한다 (calibrate.solve, 3회 x 30주).
  'λ 고정 ρ' 열은 λ 를 그대로 둘 때의 부하율 = 그 값이 틀리면 공장이 얼마나 더 바쁜가.

결론 4개 (모두 Normal 부하 80% 에서)
  C1 병목 = 프린터          : 프린터 ρ > 작업자 · 세척 · UV 가동률 최댓값
  C2 판 확정 대기 T = 0 최선 : 납기(T 0h) >= 납기(T 8h)
  C3 Recommended 가 기본보다 나음 : 긴급 납기 더 높고, 전체 납기 손해 1%p 이내
  C4 인원은 병목 아님        : 후공정 작업자 가동률 < 60%

실행 (프로젝트 최상위):
  python -m src.experiments.sensitivity                    # 10회 x 40주, 결과 outputs/sensitivity.csv
  python -m src.experiments.sensitivity --factors recoat scan --reps 5   # 일부만 -> outputs/sensitivity_part.csv
  python -m src.experiments.sensitivity --combo 30                       # 동시 변화 30조합
"""
import argparse
import copy
import csv
import os

import numpy as np

from src.experiments import calibrate
from src.experiments.recommended import run as run_configs
from src.experiments.scenarios import RECOMMENDED
from src.model.config import SimConfig

SCALE = 0.30
WORKER_KEYS = ("util_job_assignment_workers", "util_post_process_workers", "util_quality_inspectors",
               "util_washing_machines", "util_uv_curing_machines")


def _scaled(spec, k):
    """분포 튜플의 숫자만 k 배 (단위 유지). 숫자면 그대로 k 배."""
    if isinstance(spec, tuple):
        return (spec[0],) + tuple(x * k if not isinstance(x, str) else x for x in spec[1:])
    return spec * k


def _mtbf(cfg, k):
    eq = copy.deepcopy(cfg.EQUIPMENT_FAILURE)
    eq["printer"]["mtbf"] = eq["printer"]["mtbf"] * k
    return {"EQUIPMENT_FAILURE": eq}


def _simple(key):
    return lambda cfg, k: {key: _scaled(getattr(cfg, key), k)}


# 사람 손으로 하는 부품 단위 후공정 작업시간 (모두 임의 가정 ⚠️) — 한꺼번에 같은 배율
POST_KEYS = ("PART_REMOVAL_TIME", "PART_REMOVAL_TIME_PER_PART", "SUPPORT_REMOVAL_TIME",
             "SURFACE_TREATMENT_TIME", "INSPECTION_TIME", "PACKAGING_TIME")


def _post(cfg, k):
    return {key: _scaled(getattr(cfg, key), k) for key in POST_KEYS}


FACTORS = {
    "scan": _simple("SCAN_SPEED_MM_S"),
    "recoat": _simple("RECOAT_TIME_PER_LAYER"),
    "vat": _simple("VAT_CHANGE_TIME"),
    "setup": _simple("BUILD_SETUP_TIME"),
    "fail": _simple("PRINT_FAILURE_RATE"),
    "uv": _simple("UV_CURING_TIME"),
    "mtbf": _mtbf,
    "urgent": _simple("URGENT_PROBABILITY"),
    "post": _post,
    "inspfail": _simple("INSPECTION_FAILURE_RATE"),
}
EXTRA = {"recoat": [("16.5s", {"RECOAT_TIME_PER_LAYER": ("const", 16.5, "s")})],
         "scan": [("link catalog", {"SCAN_SPEED_MM_S": 8000.0, "RECOAT_TIME_PER_LAYER": ("const", 16.5, "s")})]}
COMBO_SEED = 20261216
EXTRA_SCALE = {"post": (2.0, 3.0), "inspfail": (2.0,)}     # ±30% 밖까지 (몇 배면 결론이 바뀌나)


def _orient(cfg, h=0.7, d=1.3):
    cat = copy.deepcopy(cfg.PART_CATALOG)
    for spec in cat.values():
        spec["height_mm"] = _scaled(spec["height_mm"], h)
        spec["depth_mm"] = _scaled(spec["depth_mm"], d)
    return {"PART_CATALOG": cat}


CHECKS = {"dry": [("none", lambda cfg: {"DRYING_TIME": None}),
                  ("2h", lambda cfg: {"DRYING_TIME": ("const", 2, "h")})],
          "refill": [("setup x1.5", lambda cfg: FACTORS["setup"](cfg, 1.5))],
          "orient": [("height x0.7 depth x1.3", _orient)],
          "maint": [("none", lambda cfg: {"MAINTENANCE_WORKER_COUNT": 0}),          # [v0.7.4] 수리 · PM 에 사람 없음
                    ("2", lambda cfg: {"MAINTENANCE_WORKER_COUNT": 2})],
          "fill": [(f"{r:g}", lambda cfg, r=r: {"SCAN_FILL_RATIO": r}) for r in (0.05, 0.1, 0.2)]}   # [v0.7.5]


def variants(factors=None):
    """[(이름, 덮어쓸 값)] — base + 값마다 -30% / +30% (+ 공개 자료 값)."""
    base = SimConfig.from_parameters()
    out = [("base", {})]
    for f in factors or list(FACTORS) + list(CHECKS):
        if f in CHECKS:
            out += [(f"{f} {tag}", fn(base)) for tag, fn in CHECKS[f]]
            continue
        for tag, k in (("-30%", 1 - SCALE), ("+30%", 1 + SCALE)):
            out.append((f"{f} {tag}", FACTORS[f](base, k)))
        out += [(f"{f} {tag}", over) for tag, over in EXTRA.get(f, [])]
        out += [(f"{f} x{k:g}", FACTORS[f](base, k)) for k in EXTRA_SCALE.get(f, ())]
    return out


def combos(n, seed=COMBO_SEED):
    """[(이름, 덮어쓸 값, 배율 설명)] — 10개 값을 모두 ±30% 안 무작위 배율로 동시에 (시드 고정, 재현 가능)."""
    base = SimConfig.from_parameters()
    rng = np.random.default_rng(seed)
    out = []
    for i in range(1, n + 1):
        ks = {f: float(rng.uniform(1 - SCALE, 1 + SCALE)) for f in FACTORS}
        over = {}
        for f, k in ks.items():
            over.update(FACTORS[f](base, k))
        out.append((f"combo {i:02d}", over, " ".join(f"{f}x{k:.2f}" for f, k in ks.items())))
    return out


def judge(base_row, t8_row, rec_row):
    """결론 4개 판정 (True = 유지)."""
    others = max(base_row.get(k, 0.0) for k in WORKER_KEYS)
    return {
        "C1_printer_bottleneck": base_row["printer_rho"] > others,
        "C2_T0_best": base_row["on_time_all"] >= t8_row["on_time_all"],
        "C3_recommended_better": (rec_row["on_time_urgent"] > base_row["on_time_urgent"]
                                  and rec_row["on_time_all"] >= base_row["on_time_all"] - 0.01),
        "C4_staff_not_bottleneck": base_row["util_post_process_workers"] < 0.60,
    }


def _weeks_cfg(cfg, weeks):
    return cfg.replace(SIMULATION_TIME=cfg.WARMUP_TIME + weeks * 168)


def run(reps=10, weeks=40, factors=None, jobs=2, cal_reps=3, cal_weeks=30, combo=0):
    base = SimConfig.from_parameters().replace(ORDER_SOURCE="random", SCENARIO="Normal")
    lam0 = base.arrival_rate_per_week
    rows = []
    vlist = [("base", {}, "")] + combos(combo) if combo else [(n, o, "") for n, o in variants(factors)]
    for name, over, detail in vlist:
        cfg = base.replace(**over)
        fixed = calibrate._means(_weeks_cfg(cfg, cal_weeks), lam0, cal_reps, jobs)["printer_rho"]
        lam, _ = calibrate.solve(_weeks_cfg(cfg, cal_weeks), 0.80, lam0 * 0.80 / max(fixed, 0.05),
                                 cal_reps, jobs, tol=0.01)
        common = {**over, "ORDER_ARRIVAL_RATE_PER_WEEK": lam}
        res = run_configs(reps, weeks, ("Normal",), jobs,
                          {"base": common, "T8h": {**common, "BATCH_MAX_WAIT_TIME": ("const", 8, "h")},
                           "Recommended": {**common, **RECOMMENDED}}, extra_keys=WORKER_KEYS)
        by = {r["config"]: r for r in res}
        row = {"variant": name, "lambda": lam, "rho_fixed_lambda": fixed,
               **{k: by["base"][k] for k in ("printer_rho", "on_time_all", "on_time_urgent",
                                              "util_post_process_workers")},
               "on_time_T8": by["T8h"]["on_time_all"], "rec_on_time_all": by["Recommended"]["on_time_all"],
               "rec_on_time_urgent": by["Recommended"]["on_time_urgent"],
               **judge(by["base"], by["T8h"], by["Recommended"])}
        if combo:
            row["detail"] = detail
        rows.append(row)
        print(f"  done: {name}  λ {lam:.2f}  (λ 고정 ρ {fixed:.1%})", flush=True)
    return rows


def print_table(rows):
    print(f"\n{'variant':<14}{'λ':>7}{'ρ@λfix':>8}{'on-time':>9}{'T8h':>8}{'urgent':>8}{'Rec urg':>9}"
          f"{'Rec all':>9}{'PP':>7}   C1 C2 C3 C4")
    for r in rows:
        ok = "  ".join("○" if r[c] else "✕" for c in ("C1_printer_bottleneck", "C2_T0_best",
                                                       "C3_recommended_better", "C4_staff_not_bottleneck"))
        print(f"{r['variant']:<14}{r['lambda']:>7.2f}{r['rho_fixed_lambda']:>8.1%}{r['on_time_all']:>9.1%}"
              f"{r['on_time_T8']:>8.1%}{r['on_time_urgent']:>8.1%}{r['rec_on_time_urgent']:>9.1%}"
              f"{r['rec_on_time_all']:>9.1%}{r['util_post_process_workers']:>7.1%}   {ok}")
    held = sum(all(r[c] for c in r if c.startswith("C")) for r in rows)
    print(f"\n결론 4개가 모두 유지된 경우: {held} / {len(rows)}")


def main():
    ap = argparse.ArgumentParser(description="Sensitivity of conclusions to estimated values")
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--weeks", type=int, default=40)
    ap.add_argument("--factors", nargs="+", choices=list(FACTORS) + list(CHECKS))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--combo", type=int, default=0, help="10개 값을 동시에 무작위로 바꾼 조합 수 (0 = 하나씩)")
    a = ap.parse_args()
    rows = run(a.reps, a.weeks, a.factors, a.jobs, combo=a.combo)
    print_table(rows)
    os.makedirs("outputs", exist_ok=True)
    name = "sensitivity_combo.csv" if a.combo else "sensitivity_part.csv" if a.factors else "sensitivity.csv"
    with open(os.path.join("outputs", name), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\n저장: outputs/{name}")


if __name__ == "__main__":
    main()
