# -*- coding: utf-8 -*-
"""[v0.8.4] Compare 화면: 두 실행 비교 표 · 같은 시드 반복 실행(짝지은 95% CI) · 보고서 숫자 비교."""
import math

from dashboard import mes_data as M


def test_compare_table_verdicts():
    a = {"on_time_all": 0.60, "lead_work_h_mean": 40.0, "printer_rho": 0.80, "throughput_per_week": 8.0}
    b = {"on_time_all": 0.70, "lead_work_h_mean": 45.0, "printer_rho": 0.70, "throughput_per_week": 8.0}
    t = M.compare_table(a, b).set_index("key")
    assert t.loc["on_time_all", "Verdict"] == "better" and t.loc["on_time_all", "B − A"] == "+10.0 %p"
    assert t.loc["lead_work_h_mean", "Verdict"] == "worse"          # 리드타임은 작을수록 좋음
    assert t.loc["printer_rho", "Verdict"] == "changed"             # 좋고 나쁨이 없는 지표
    assert t.loc["throughput_per_week", "Verdict"] == "same"
    assert t.loc["wip_mean", "Verdict"] == "–"                      # 값이 없으면 판정 없음
    assert len(t) == len(M.COMPARE_KPIS)


def test_mean_ci_matches_t_distribution():
    m, h, n = M.mean_ci([1.0, 2.0, 3.0, 4.0, 5.0])
    assert (m, n) == (3.0, 5) and math.isclose(h, 2.776 * math.sqrt(2.5) / math.sqrt(5), rel_tol=1e-6)
    assert math.isnan(M.mean_ci([1.0])[1])


def test_paired_compare_clear_and_noise():
    a = [{"on_time_all": x, "lead_work_h_mean": 40.0 + x} for x in (0.60, 0.62, 0.64, 0.66, 0.68)]
    b = [{"on_time_all": r["on_time_all"] + 0.05, "lead_work_h_mean": r["lead_work_h_mean"] + d}
         for r, d in zip(a, (3.0, -3.0, 2.0, -2.0, 0.5))]
    t = M.paired_compare(a, b).set_index("key")
    assert t.loc["on_time_all", "Difference"] == "clear" and t.loc["on_time_all", "Verdict"] == "better"
    assert t.loc["lead_work_h_mean", "Difference"] == "within noise"


def test_replicate_same_seeds_give_same_orders():
    p = ("Normal", 1, 42, "FCFS", ())
    r1, r2 = M.replicate(p, 2, weeks=2), M.replicate(p, 2, weeks=2)
    assert r1 == r2 and r1[0] != r1[1]                            # 같은 시드 = 같은 결과, 시드마다 다름
    assert set(r1[0]) == {k for k, *_ in M.COMPARE_KPIS}


def test_report_compare_uses_saved_figures():
    figs = {"scenarios": {
        "A": {"kpis": {"on_time_urgent": {"mean": 0.36, "ci_lo": 0.33, "ci_hi": 0.39},
                       "on_time_all": {"mean": 0.67, "ci_lo": 0.64, "ci_hi": 0.70}}},
        "B": {"kpis": {"on_time_urgent": {"mean": 0.45, "ci_lo": 0.43, "ci_hi": 0.48},
                       "on_time_all": {"mean": 0.674, "ci_lo": 0.647, "ci_hi": 0.701}}}}}
    t = M.report_compare(figs, "A", "B").set_index("KPI")
    assert t.loc["On-time (urgent)", "CIs"] == "apart" and t.loc["On-time (urgent)", "Verdict"] == "better"
    assert t.loc["On-time rate", "CIs"] == "overlap" and t.loc["On-time rate", "Verdict"] == "–"


def test_compare_page_in_menu():
    src = open("dashboard/mes_app.py", encoding="utf-8").read()
    assert '"KPIs", "Compare", "Run"' in src and '"Compare": page_compare' in src
    for key in ("def page_compare", "Run and compare", "Run replications", "M.paired_compare", "M.report_compare",
                "_console_logged"):
        assert key in src, key
