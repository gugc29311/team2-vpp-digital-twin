# -*- coding: utf-8 -*-
"""
보고서 숫자 (30회 × 100주, 평균 ± 95% CI) 를 시나리오 · 프리셋마다 미리 계산해 MES 콘솔이 읽는 파일로 저장 [v0.8.3].

MES 콘솔은 몇 주짜리 실행 1회를 보여 주므로, 같은 화면(KPIs → Report figures)에 보고서와 같은 반복실험 결과를 나란히 둔다.
계산은 replications.run_replications (main.py --reps 30 과 같은 시드 · 같은 KPI). 설정은 parameters.py + 시나리오 · 프리셋 그대로
(MES Run 화면에서 바꾼 값은 반영하지 않음 — 화면에도 그렇게 표시).

  - Normal · High Demand · 프리셋 4개: 워밍업 5주 + 100주 (parameters.py)
  - Stress: 워밍업 5주 + 300주. 100주로는 정상상태(약 160주)에 못 미쳐 덜 붐비게 나온다 (README 한계, stability 실험)

사용 (프로젝트 최상위 폴더에서, 1–3분):
  python -m src.experiments.report_figures            # -> dashboard/assets/report_figures.json
  python -m src.experiments.report_figures --jobs 2   # 메모리가 부족하면
"""
import argparse
import datetime as _dt
import json
import os

from src.experiments.replications import run_replications, summarize
from src.experiments.scenarios import PRESETS, apply_preset
from src.model.config import SimConfig

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_PATH = os.path.join(ROOT, "dashboard", "assets", "report_figures.json")
BASE_SCENARIOS = ("Normal", "High Demand", "Stress")
LONG_RUN_WEEKS = {"Stress": 300}             # 정상상태가 늦게 오는 시나리오 (stability 실험)
KPI_KEYS = ("on_time_all", "on_time_urgent", "on_time_normal", "lead_work_h_mean", "throughput_per_week",
            "printer_rho", "wip_mean", "util_post_process_workers", "completion_ratio")
VERSION = "v0.8.3"


def scenario_config(name):
    """시나리오 · 프리셋 이름 -> 반복실험 설정 (random 모드, 측정 주는 LONG_RUN_WEEKS 또는 parameters.py)."""
    base = SimConfig.from_parameters()
    if name in PRESETS:
        cfg = apply_preset(base, name)
    else:
        cfg = base.replace(SCENARIO=name)
    cfg = cfg.replace(ORDER_SOURCE="random")
    weeks = LONG_RUN_WEEKS.get(name)
    if weeks:
        cfg = cfg.replace(SIMULATION_TIME=cfg.WARMUP_TIME + weeks * 168)
    return cfg


def compute(names=None, n=None, jobs=None):
    names = names or (BASE_SCENARIOS + tuple(PRESETS))
    out = {}
    for name in names:
        cfg = scenario_config(name)
        rows = run_replications(cfg, n=n, jobs=jobs)
        table = summarize(rows, [k for k in KPI_KEYS if k in rows[0]])
        out[name] = {
            "reps": len(rows),
            "warmup_weeks": round(cfg.WARMUP_TIME / 168),
            "weeks": round((cfg.SIMULATION_TIME - cfg.WARMUP_TIME) / 168),
            "rule": cfg.DEFAULT_SCHEDULING_RULE,
            "kpis": {k: {"mean": v["mean"], "ci_lo": v["ci_lo"], "ci_hi": v["ci_hi"]} for k, v in table.items()},
        }
        print(f"{name:12s} on-time {out[name]['kpis']['on_time_all']['mean']:.1%} "
              f"· ρ {out[name]['kpis']['printer_rho']['mean']:.1%} ({len(rows)} × {out[name]['weeks']} wk)")
    return out


def load(path=OUT_PATH):
    """저장된 보고서 숫자. 없으면 None."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--reps", type=int, default=None, help="반복 횟수 (기본 parameters.py REPLICATIONS = 30)")
    ap.add_argument("--jobs", type=int, default=None, help="병렬 프로세스 수")
    ap.add_argument("--only", nargs="*", help="이 시나리오 · 프리셋만 다시 계산 (나머지는 파일 값 유지)")
    args = ap.parse_args()
    old = load() or {}
    figs = compute(args.only, args.reps, args.jobs)
    data = {"version": VERSION, "generated": _dt.date.today().isoformat(),
            "scenarios": {**old.get("scenarios", {}), **figs}}
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"-> {os.path.relpath(OUT_PATH, ROOT)}")


if __name__ == "__main__":
    main()
