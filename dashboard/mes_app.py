# -*- coding: utf-8 -*-
"""
VPP Digital Twin — MES 콘솔 화면 (기존 dashboard/app.py 와 별도로 실행하는 새 화면).

메뉴
  Status    : 3D 공장(three.js) / 2D 평면도 + 같은 시각의 성과 · 공정 흐름(처리/대기/이동) · 알람(조치 필요) · 납기 임박 · 이벤트,
              아래 설비 상태 줄 + 재생 · 타임라인(알람 시작 표시). 3D 위 창 4개: 주문 장부(주문별 공정 진행 · 부품 3D),
              일정 간트(설비 · 사람), 장비 월(설비 · 작업자 카드) (v0.8.0), 빌드 플레이트(판 3D · 층 슬라이더 · 층 단면, v0.8.1).
              3D 공장의 프린터 · 세척기 · UV 경화기 창 안에 지금 판 부품 (v0.8.1). 3D 엔진 · 프레임 간격은 아래 Display options
  Orders    : 주문 목록 (부품 종류·크기·상태·납기 필터) + 주문 1건 공정 진행 · 단계별 작업/대기/이동 시간 · 이벤트
  Schedule  : 프린터별 플레이트(배치) 간트 + 고장/PM 구간, 플레이트 표
  Equipment : 설비 카드(선택 시각 상태·지금 작업·작업자 필요) · 판 꺼내기 대기 · 상태별 시간 · 작업자 · AMR
  [v0.8.3] 실행 = 워밍업(parameters.py WARMUP_TIME) 뒤 1–4주, 모든 숫자는 kpi.py 정의. KPIs 에 보고서 숫자(30회 평균 ± CI) 비교
  KPIs      : 핵심 KPI · 단계별 시간 · 일별 추이 · 자원 가동률/병목 · [v0.8.5] 결과 내보내기(Excel · CSV)
  Compare   : [v0.8.4] What-if(시나리오 · 프리셋을 같은 기간 · 시드로 바로 실행) · 실행 기록의 두 실행 나란히(설정 차이 · KPI 차이 ·
              판정 · 단계별 시간 · 자원) · 같은 시드 반복 실행(차이의 95% CI) · 보고서 숫자 두 시나리오 비교
  Run       : 공정 단계(01 주문 ~ 06 포장·출하, 인력·운반, 고장)별 설정을 바꿔 다시 실행 + 실행 기록(이전 실행 대비 변화)
  Plates    : 플레이트별 부품 배치 그림(실제 가로×세로) · 출력시간 계산 · 부품 종류 × 기종별 판 1장 적재 수 · 계산기
2026-12-14: 부품 카탈로그(실제 SLA 주문 크기) 반영, 영상 참고 기능 4개(실행 기록 · 작업자 필요 · 단계별 대기 · 2D 평면도)

화면 색 (v0.8.0, Going Gray): 정상은 회색 농도, 이상만 색(고장 빨강 · Blocked/작업자 필요 주황 · 점검 파랑),
청록 #137A79 는 선택 · 버튼만. 색 정의는 dashboard/mes_console.py 맨 위. 글꼴 Inter (assets/fonts, OFL).

실행 (프로젝트 최상위 폴더에서):
  python -m streamlit run dashboard/mes_app.py --theme.base light --theme.primaryColor "#137A79"
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from dashboard import data
from dashboard import mes_data as M
from dashboard.i18n import STAGE_EN, fmt_time
from dashboard.mes_console import (CHART, MES_CSS, PRESENT_CSS, MES_STATE_COLORS, MES_STATE_INK, console_html, grid_svg, kpi_tiles,
                                   plan_payload, plate_legend_html, plate_svg, route_html, topbar_html)
from dashboard.replay3d import load_layout
from src.analysis.kpi import ORDER_STAGES
from src.entities.order import POST_PROCESSES
from src.model.config import SimConfig
from src.experiments.scenarios import preset_rule
from src.scheduler.dispatch import RULES
from src import __version__

PAGES = ("Status", "Orders", "Schedule", "Equipment", "KPIs", "Compare", "Run", "Plates")
ASSUMPTION_NOTE = "Results are based on assumed values (not yet confirmed by the company interview)"
DEFAULT_RULE = SimConfig.from_parameters().DEFAULT_SCHEDULING_RULE
DEFAULT_PARAMS = ("Normal", 2, 42, DEFAULT_RULE, ())    # [v0.8.3] 워밍업 뒤 2주
PLOT_LAYOUT = dict(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                   font=dict(color="#1F2328", size=14, family="InterMES, Pretendard, system-ui, sans-serif"), colorway=[CHART["main"], CHART["wait"], CHART["second"]])


# ------------------------------------------------------------------ 계산 (캐시)
@st.cache_resource(show_spinner="Running simulation...", max_entries=6)
def get_res(params):
    """params = (시나리오, 주, 시드, 프린터 규칙, 덮어쓰기 튜플). 같은 설정이면 다시 돌리지 않음."""
    return M.run_ext(*params)


@st.cache_data(show_spinner="Computing KPIs...", max_entries=6)
def get_summary(params):
    return data.summarize(get_res(params))


@st.cache_data(show_spinner="Building the factory console...", max_entries=12)
def get_console(params, step_min, _cache_rev="0.9.1-charge-feed"):   # [v0.9.1] 값을 올리면 예전 캐시(충전 표시 없는 프레임)를 버림
    res = get_res(params)
    times = data.replay_times_all(step_min, res.end_time, start=M.measure_start(res))   # [v0.8.3] 워밍업 뒤부터
    states = data.replay_states(res, times)
    return states, M.console_frames(res, times, states), M.feed_events(res)


@st.cache_data(show_spinner=False)
def get_report_figures():
    """[v0.8.3] 보고서 숫자 (30회 × 100주 평균 ± 95% CI, python -m src.experiments.report_figures 로 만든 파일)."""
    from src.experiments.report_figures import load
    return load()


REPORT_ROWS = (("on_time_all", "On-time rate", "pct"), ("on_time_urgent", "On-time (urgent)", "pct"),
               ("lead_work_h_mean", "Mean lead time (working h)", "h"), ("throughput_per_week", "Shipped / week", "n"),
               ("printer_rho", "Printer load ρ", "pct"), ("wip_mean", "WIP (time-avg)", "n"),
               ("util_post_process_workers", "Post-process workers busy", "pct"))


def report_section(k):
    """[v0.8.3] 이 실행(몇 주 · 1회) 과 보고서 숫자(30회 · 100주) 를 나란히. 시나리오 · 프리셋 기본 설정일 때만 같은 조건."""
    figs = get_report_figures()
    scenario, weeks, _, rule, ov = params
    st.markdown("#### This run vs the report figures")
    sc = (figs or {}).get("scenarios", {}).get(scenario)
    if not sc:
        note("No report figures saved for this scenario. Make them with "
             "<code>python -m src.experiments.report_figures</code> (1–3 min).")
        return
    fmt = {"pct": lambda v: pct(v), "h": lambda v: num(v, " h", 1), "n": lambda v: num(v, "", 1)}
    rows = []
    for key, label, kind in REPORT_ROWS:
        f = sc["kpis"].get(key)
        if not f:
            continue
        v = k.get(key)
        inside = (v is not None and v == v and f["ci_lo"] <= v <= f["ci_hi"])
        rows.append({"KPI": label, f"This run ({weeks} wk, 1 run)": fmt[kind](v),
                     f"Report mean ({sc['reps']} × {sc['weeks']} wk)": fmt[kind](f["mean"]),
                     "95% CI of the mean": f"{fmt[kind](f['ci_lo'])} – {fmt[kind](f['ci_hi'])}",
                     "This run inside CI": "yes" if inside else "no"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    same = not ov and rule == sc.get("rule", rule)
    note(("Same settings as the report. " if same else
          "⚠ This run changed settings (Run page), so the report figures above are for the plain "
          f"<b>{scenario}</b> settings and are not directly comparable. ")
         + f"A run of a few weeks is one sample and often falls outside the 95% CI of the 30-run mean — "
           f"use the report figures for conclusions. "
         + (f"{scenario} is reported over {sc['weeks']} weeks because it takes about 160 weeks to settle. "
            if sc["weeks"] > 100 else "")
         + f"Both use a {sc['warmup_weeks']}-week warm-up. Saved {figs.get('generated', '')} "
           f"({figs.get('version', '')}).")


@st.cache_data(show_spinner=False, max_entries=6)
def get_views(params):
    return M.views_payload(get_res(params))


@st.cache_data(show_spinner=False, max_entries=6)
def get_unload(params):
    return M.unload_start_times(get_res(params))


@st.cache_data(show_spinner=False, max_entries=6)
def get_operator_stats(params):
    return M.operator_wait_stats(get_res(params))


@st.cache_data(show_spinner=False, max_entries=6)
def get_orders(params):
    return M.orders_frame(get_res(params))


@st.cache_data(show_spinner=False, max_entries=6)
def get_batches(params):
    return M.batches_frame(get_res(params))


# ------------------------------------------------------------------ 작은 도우미
def pct(x, digits=1):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{digits}f}%"


def num(x, unit="", digits=1):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:,.{digits}f}{unit}"


def tone_rho(r):
    """[v0.8.3] 프린터 부하율 색 = Zone 열과 같은 기준 (kpi.zone: < 50% Safe · 50–70% Caution · ≥ 70% Critical)."""
    if r is None or (isinstance(r, float) and math.isnan(r)):
        return ""
    return "bad" if r >= 0.70 else ("warn" if r >= 0.50 else "")


def lead_text(k):
    """[v0.8.3] 리드타임은 보고서와 같은 근무시간(h). 근무일(8 h) 은 보조."""
    h = k.get("lead_work_h_mean")
    if h is None or h != h:
        return "–", ""
    day = 8.0 if res.cfg.USE_WORK_CALENDAR else 24.0          # 달력을 끄면 하루 = 24 h
    return f"{h:.1f} h", f"working hours · ≈ {h / day:.1f} working days"


def tone_rate(x, good=None, warn=None):
    """[v0.8.3] 화면 기준값 (mes_data.ON_TIME_GOOD / ON_TIME_WARN) — 모델 · 보고서 값 아님."""
    good = M.ON_TIME_GOOD if good is None else good
    warn = M.ON_TIME_WARN if warn is None else warn
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    return "good" if x >= good else ("warn" if x >= warn else "bad")


def note(text):
    st.markdown(f'<div class="mes-note">{text}</div>', unsafe_allow_html=True)


def time_ticks(t_end, t_start=0.0):
    """x축 눈금: 하루 00:00 (기간이 길면 간격을 넓힘). t=0 = Day 1 09:00. t_start = 워밍업 끝 [v0.8.3]."""
    step = 24 if (t_end - t_start) / 24 <= 15 else 48
    vals, t = [t_start], 15.0
    while t <= t_start:
        t += 24
    while t <= t_end + 1e-9:
        if (t + 9) % step == 0:
            vals.append(t)
        t += 24
    return vals, [fmt_time(v).replace(" 00:00", "") for v in vals]


def close_rule_text(cfg):
    """판 확정 규칙 설명 (Plates 화면). T = 0 이면 '프린터가 비면 바로'."""
    t = cfg.BATCH_MAX_WAIT_TIME
    if t is None:
        return "no time limit"
    if cfg.BATCH_CLOSE_WHEN_PRINTER_FREE and not any(M.dist_numbers(t)):
        return "or as soon as a printer is free"
    return (f"or wait ≥ {fmt_value(t).split(' (')[0]}"
            + (" and a printer is free" if cfg.BATCH_CLOSE_WHEN_PRINTER_FREE else ""))


def fmt_value(v):
    if v is None:
        return "none"
    if isinstance(v, dict) and v and all(isinstance(x, dict) and "share" in x for x in v.values()):
        tot = sum(x["share"] for x in v.values()) or 1
        return "mix " + " · ".join(f"{k} {x['share'] / tot:.0%}" for k, x in v.items())
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, tuple):
        nums = M.dist_numbers(v)
        unit = M.dist_unit(v)
        body = {"tri": "min / mode / max", "uniform": "min / max", "const": "value"}.get(v[0], v[0])
        return f"{' / '.join(f'{n:g}' for n in nums)} {unit}".strip() + f" ({body})"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def run_text(params, res):
    scenario, weeks, seed, rule, ov = params
    # 맨 위 줄 항목 [(이름, 값), ...]
    warm = int(round(M.measure_start(res) / 168))
    items = [("Scenario", scenario),
             ("Period", f"{weeks} week{'s' if weeks != 1 else ''}" + (f" after {warm}-wk warm-up" if warm else "")),
             ("Seed", seed), ("Dispatch", rule), ("Arrivals", f"λ {res.cfg.arrival_rate_per_week:.2f}/wk"),
             ("Orders", len(res.orders)), ("Plates", len(res.batches))]
    bn, bv = get_summary(params)["bottleneck"]
    if bn:
        items.append(("Bottleneck", f"{data.RESOURCE_LABELS.get(bn, bn)} {bv:.0%}"))
    if ov:
        items.append(("Changed", f"{len(ov)} setting{'s' if len(ov) > 1 else ''}"))
    return items


# ------------------------------------------------------------------ 화면 틀
st.set_page_config(page_title="VPP Twin · MES", page_icon="◉", layout="wide", initial_sidebar_state="collapsed")
st.markdown(MES_CSS, unsafe_allow_html=True)

theme = getattr(getattr(st, "context", None), "theme", None)
if getattr(theme, "type", None) == "dark":
    st.info("Tip: this console is designed for the light theme — start it with "
            "`python -m streamlit run dashboard/mes_app.py --theme.base light` (or ⋮ → Settings → Theme → Light).")

params = st.session_state.get("mes_params", DEFAULT_PARAMS)
res = get_res(params)

if "_goto" in st.session_state:                          # Run 화면에서 실행 후 Status 로 이동
    st.session_state["mes_nav"] = st.session_state.pop("_goto")
if "mes_nav" not in st.session_state:
    q = st.query_params.get("page", "Status")
    st.session_state["mes_nav"] = q if q in PAGES else "Status"

st.markdown(topbar_html(run_text(params, res), fmt_time(res.end_time), warn=ASSUMPTION_NOTE), unsafe_allow_html=True)
nav_col, present_col = st.columns([7, 1.2], vertical_alignment="center")
with nav_col:
    page = st.segmented_control("Menu", PAGES, key="mes_nav", label_visibility="collapsed")
with present_col:
    present = st.toggle("Presentation", key="mes_present",
                        help="Bigger numbers; hides help text, export buttons and option panels (for screenshots / slides)")
if present:
    st.markdown(PRESENT_CSS, unsafe_allow_html=True)
if page is None:                                         # 같은 메뉴를 다시 눌러 선택이 풀린 경우
    page = st.session_state.get("_last_page", "Status")
st.session_state["_last_page"] = page
st.query_params["page"] = page


# ------------------------------------------------------------------ 실행 기록 (영상 '실행 기록': 이전 실행 대비 변화)
_LABELS = {p["key"]: p["label"] for _, _, items in M.RUN_SECTIONS for p in items}


def _param_diff(a, b):
    """두 실행 조건의 차이 문장 목록 (b 기준, a = 이전)."""
    out = []
    for i, name in enumerate(("Scenario", "Weeks", "Seed", "Dispatch")):
        if a[i] != b[i]:
            out.append(f"{name} {a[i]} → {b[i]}")
    da, db = dict(a[4]), dict(b[4])
    base_a, base_b = M.defaults(a[0]), M.defaults(b[0])        # [v0.8.3] 각 실행의 시나리오 · 프리셋 값 기준
    for k in dict.fromkeys(list(da) + list(db)):
        va, vb = da.get(k, base_a.get(k)), db.get(k, base_b.get(k))
        if va == vb:
            continue
        if k == "PART_CATALOG" and isinstance(va, dict) and isinstance(vb, dict):     # 바뀐 종류 비율만
            ta, tb = sum(x["share"] for x in va.values()) or 1, sum(x["share"] for x in vb.values()) or 1
            ch = [f"{t} {va[t]['share'] / ta:.0%} → {vb[t]['share'] / tb:.0%}" for t in vb
                  if t in va and round(va[t]["share"] / ta, 3) != round(vb[t]["share"] / tb, 3)]
            out.append("Part mix: " + ", ".join(ch))
        else:
            out.append(f"{_LABELS.get(k, k)}: {fmt_value(va)} → {fmt_value(vb)}")
    return out


def record_run(params):
    """지금 실행을 실행 기록에 추가 (같은 조건이 바로 앞에 있으면 건너뜀)."""
    log = st.session_state.setdefault("run_log", [])
    if log and log[-1]["params"] == params:
        return
    s = get_summary(params)
    k = s["kpis"]
    bn, bv = s["bottleneck"]
    log.append({"params": params, "on_time": k["on_time_all"], "urgent": k["on_time_urgent"],
                "lead": k["lead_work_h_mean"], "thr": k["throughput_per_week"], "rho": k["printer_rho"],
                "bn": (data.RESOURCE_LABELS.get(bn, bn) if bn else "–"), "bv": bv})


def run_log_frame():
    log = st.session_state.get("run_log", [])
    rows = []
    for i, r in enumerate(log):
        prev = log[i - 1] if i else None
        sc, wk, sd, rule, ov = r["params"]
        rows.append({
            "#": i + 1, "Run": f"{sc} · {wk} wk · seed {sd} · {rule}",
            "Changed vs previous": "first run" if prev is None else ("; ".join(_param_diff(prev["params"], r["params"]))
                                                                    or "same settings"),
            "On-time": r["on_time"],
            "Δ on-time (%p)": None if prev is None else round((r["on_time"] - prev["on_time"]) * 100, 1),
            "Urgent on-time": r["urgent"], "Lead time (working h)": round(r["lead"], 1),
            "Shipped / week": round(r["thr"], 1), "Bottleneck": f"{r['bn']} {r['bv']:.0%}" if r["bv"] == r["bv"] else r["bn"],
            "Printer ρ": r["rho"],
        })
    return pd.DataFrame(rows[::-1])


# ------------------------------------------------------------------ 내보내기 [v0.8.5]
def export_settings(p, r):
    """내보내기 'Run' 시트: 맨 위 실행 조건 + 이 실행이 실제로 쓴 설정값 (시나리오 · 프리셋 값 + 바꾼 값)."""
    scenario, weeks, seed, rule, ov = p
    rows = [(n, v) for n, v in run_text(p, r)]
    rows += [("Warm-up (weeks)", M.WARMUP_WEEKS), ("Simulation ends", fmt_time(r.end_time)),
             ("Version", f"v{__version__}")]
    used, base = {**M.defaults(scenario), **dict(ov)}, M.defaults(scenario)
    for title, _, items in M.RUN_SECTIONS:
        for q in items:
            v = used.get(q["key"])
            mark = "  (changed)" if v != base.get(q["key"]) else ""
            if v is None:                                   # 꺼진 선택 항목 = 시나리오 · 모델 기본 동작
                txt = (f"scenario rate ({r.cfg.arrival_rate_per_week:g}/wk)" if q["key"] == "ORDER_ARRIVAL_RATE_PER_WEEK"
                       else "off")
            else:
                txt = fmt_value(v)
            rows.append((f"{title} · {q['label']}", txt + mark))
    return rows


def export_report(p, k):
    """내보내기 'Report figures' 시트: 이 실행과 보고서 숫자(30회 평균 · 95% CI) 숫자 그대로."""
    sc = ((get_report_figures() or {}).get("scenarios") or {}).get(p[0])
    if not sc:
        return None
    rows = [{"KPI": label, "Key": key, "This run": k.get(key), "Report mean": sc["kpis"][key]["mean"],
             "CI low": sc["kpis"][key]["ci_lo"], "CI high": sc["kpis"][key]["ci_hi"],
             "Report runs × weeks": f"{sc['reps']} × {sc['weeks']}"}
            for key, label, _ in REPORT_ROWS if key in sc["kpis"]]
    return pd.DataFrame(rows)


@st.cache_data(show_spinner="Preparing the export...", max_entries=6)
def get_export(p, log_df, kind):
    r = get_res(p)
    s = get_summary(p)
    t = M.export_tables(r, s, export_settings(p, r), run_log=log_df, report=export_report(p, s["kpis"]))
    return M.to_excel(t) if kind == "xlsx" else M.to_csv_zip(t)


def export_buttons(p, key):
    """Excel 통합 문서 · CSV 묶음 다운로드 버튼 (같은 내용)."""
    scenario, weeks, seed, rule, ov = p
    stem = f"vpp_{''.join(ch for ch in scenario if ch.isalnum()).lower()}_{weeks}wk_seed{seed}_{rule.lower()}" + ("_custom" if ov else "")
    log_df = run_log_frame()
    c = st.columns([1, 1, 3])
    xl = get_export(p, log_df, "xlsx")
    if xl is None:
        c[0].button("Excel (.xlsx)", disabled=True, width="stretch", key=f"{key}_xl_off",
                    help="Install openpyxl (pip install -r requirements.txt) for Excel export")
    else:
        c[0].download_button("⬇ Excel (.xlsx)", xl, file_name=stem + ".xlsx", width="stretch", key=f"{key}_xl",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c[1].download_button("⬇ CSV (.zip)", get_export(p, log_df, "zip"), file_name=stem + "_csv.zip", width="stretch",
                         key=f"{key}_zip", mime="application/zip")
    with c[2]:
        note("Sheets: Run (conditions and every setting used), KPIs (all), Report figures, Orders, Plates, Resources, "
             "Order stages, Daily, Machine states, Events (the full event log), Run log. Times are shown as on screen "
             "and in simulation hours; rows before the warm-up end are marked.")


# ------------------------------------------------------------------ Status
def page_status():
    engine = st.session_state.get("st_engine") or "WebGL"
    step = st.session_state.get("st_step", 30 if params[1] == 1 else 60)
    states3d, frames, feed = get_console(params, step)
    if not frames:
        st.info("No simulated period to show.")
        return
    sm = get_summary(params)
    kk = sm["kpis"]
    # 위 타일 = 실행 전체(끝난 시점) 값, 아래 Performance 카드 = 재생 시각까지의 값 → 타일에 'whole run' 표시
    whole = f"whole {params[1]}-wk run"
    lt_val, lt_sub = lead_text(kk)
    st.markdown(kpi_tiles([
        ("On-time rate", pct(kk["on_time_all"]), f"{whole} · urgent {pct(kk['on_time_urgent'])}",
         tone_rate(kk["on_time_all"])),
        ("Throughput", num(kk["throughput_per_week"], "", 1), f"{whole} · orders shipped / week", ""),
        ("Mean lead time", lt_val, f"{whole} · {lt_sub}", ""),
        ("Printer load ρ", pct(kk["printer_rho"]), f"{whole} · ≥ 70% critical zone", tone_rho(kk["printer_rho"])),
    ], hero=True), unsafe_allow_html=True)
    stage_names = [name for _, name, _ in M.STAGES]
    units = [u.name for u in res.units]
    components.html(console_html(frames, feed, states3d, stage_names, units, height=820,
                                 plan=plan_payload(units, list(data.ROOM_LAYOUT)),
                                 engine="classic" if engine == "Classic" else "gl", views=get_views(params)), height=830)
    with st.expander("Display options · how to read this screen"):
        o1, o2, _ = st.columns([1, 1, 2])
        with o1:
            st.segmented_control("3D engine", ["WebGL", "Classic"], default="WebGL", key="st_engine",
                                 help="WebGL = three.js view. Classic = the original canvas drawing, if WebGL "
                                      "does not work in this browser")
        with o2:
            st.select_slider("Replay frame step", options=[15, 30, 60, 120], value=step,
                             format_func=lambda m: f"{m} min", key="st_step",
                             help="Time between replay frames. Shorter is smoother but slower to prepare")
        st.markdown(
            f"- **Start**: the model first runs a {M.WARMUP_WEEKS}-week warm-up (not replayed) so the factory is already busy "
            "when the replay starts, as in the report. Day numbers count from the very start, so the replay begins on "
            f"Day {int(M.measure_start(res) // 24) + 1}.\n"
            "- **Top tiles**: the whole run after the warm-up (the same numbers as the KPIs page). They do not move "
            "with the replay; the Performance panel below does.\n"
            "- **Performance**: orders received after the warm-up, up to the replay time — the same rules as the KPIs page: "
            "an open order past its due date counts as late, lead time is in working hours. **Open orders** = every "
            "unshipped order in the factory.\n"
            "- **Process flow**: orders at each stage right now, split into **work** (being processed), **wait** "
            "(queued, or paused out of hours) and **move** (on the way to that stage).\n"
            "- **Needs attention**: machine down or urgent order past due (red), printer needs an operator or a stage "
            f"has {M.QUEUE_ALERT}+ orders waiting (orange), maintenance (blue). Click a row to jump to when it started; "
            "marks on the timeline show the same moments.\n"
            f"- **Due soon / Events**: open orders with the nearest due date, and the event log. 'Soon' = less than "
            f"{M.DUE_SOON_WORK_H:g} working hours left (due dates count working hours, so a Friday-evening order due "
            "Monday morning has 0–1 working hours left).\n"
            f"- **Screen thresholds** (colours only — not model inputs, not report values): on-time green ≥ "
            f"{M.ON_TIME_GOOD:.0%}, red &lt; {M.ON_TIME_WARN:.0%}; queue alarm at {M.QUEUE_ALERT}+ orders; unload wait "
            f"warning above {M.UNLOAD_WAIT_WARN_H:g} h/week; printer load zones 50% / 70% (Hopp &amp; Spearman).\n"
            "- **Short jobs**: a wash or UV load takes about 10 minutes, shorter than one replay step. A machine card or "
            "3D label then shows 'N job(s) done since last frame'.\n"
            "- **Bottom bar**: state of every machine, play / pause, day jump, speed and the timeline.\n"
            "- **3D / Plan**: grey = normal, colour only for what needs action. Drag = move, right-drag (or Shift+drag) = rotate / tilt, "
            "wheel = zoom to the cursor, hover = details, double-click a machine = fly close. Only machines with a roof name plate are simulated: all other machines are shown switched off (WebGL engine; the Classic engine shows them translucent). If the run has more printers than SL-600 bays, the extra ones are drawn in spare SL-1600 / SL-2300 bays with the same SL-600 model specs. AMRs (in AMR transport mode, WebGL engine) are drawn as small carts in the corridor: the model only knows which door an AMR is at and when it moves (not its path inside the corridor), so the cart waits at that door and moves door to door. The big screen in the 3D design room shows the live cell status. Room buttons at the "
            "bottom fly to a room, **Tour** visits the rooms in process order, **Labels / Walls / Flow** switch name "
            "tags, room walls and the order route on or off. Plan: wheel = zoom, drag = move, double-click = fit.\n"
            "- **Orders / Schedule / Equipment** (buttons over the 3D view) open a window that follows the replay "
            "clock: the order ledger with each order's process progress (time in work and waiting at every step), "
            "a Gantt chart of every machine and person (click a bar for details), and a card for every machine and "
            "person with the current job, progress, end time and next job. Esc or × closes it.\n"
            "- **Plates**: every closed build plate with its parts laid out as in the model. Pick a plate to see it in 3D "
            "built up to the current layer, move the layer slider (or follow the replay) and see the layer slice the laser "
            "draws. Part shapes are simple shapes per part type, sized to the order. In 3D, printers show the plate "
            "sinking into the resin while it prints.")


# ------------------------------------------------------------------ Orders
def page_orders():
    df_all = get_orders(params)
    k = get_summary(params)["kpis"]
    # [v0.8.3] 위 칸 · 기본 표 = 측정 구간(워밍업 뒤) 접수 주문 = 납기 준수율과 같은 주문
    warm_n = int((~df_all["_measured"]).sum())
    df = df_all[df_all["_measured"]]
    counts = df["Status"].value_counts()
    st.markdown(kpi_tiles([
        ("Orders received", f"{len(df):,}", f"in {params[1]} week(s) after warm-up", ""),
        ("Shipped on time", f"{counts.get('Shipped on time', 0):,}", "", "good"),
        ("Shipped late", f"{counts.get('Shipped late', 0):,}", "", "bad" if counts.get("Shipped late", 0) else ""),
        ("In progress", f"{counts.get('In progress', 0):,}",
         # [v0.8.3] Status 화면 'Open orders' 는 공장 안 전체 (워밍업 중 접수 포함) — 같은 끝 시각 숫자를 함께 보여 줌
         f"at end of run · {int((df_all['Status'].isin(['In progress', 'Late (open)'])).sum()):,} open incl. warm-up orders", ""),
        ("Late (open)", f"{counts.get('Late (open)', 0):,}", "past due, not shipped", "bad" if counts.get("Late (open)", 0) else ""),
        ("On-time rate", pct(k["on_time_all"]), "open orders past due count as late", tone_rate(k["on_time_all"])),
    ]), unsafe_allow_html=True)

    if warm_n and st.toggle(f"Also list the {warm_n:,} orders received during the warm-up", value=False,
                            help="They were already in the factory when the shown period starts. KPIs leave them out, "
                                 "like the report."):
        df = df_all
    c = st.columns([2, 2, 1, 2])
    status = c[0].multiselect("Status", list(df["Status"].unique()), default=[], placeholder="All statuses")
    ptypes = c[1].multiselect("Part type", sorted(df["Part type"].unique()), default=[], placeholder="All part types")
    prio = c[2].selectbox("Priority", ["All", "Urgent", "Normal"])
    text = c[3].text_input("Search order / plate / printer", placeholder="e.g. R000123 or B00004 or P2")
    view = df
    if status:
        view = view[view["Status"].isin(status)]
    if ptypes:
        view = view[view["Part type"].isin(ptypes)]
    if prio != "All":
        view = view[view["Priority"] == prio]
    if text:
        t = text.strip().lower()
        view = view[view["Order"].str.lower().str.contains(t) | view["Plates"].str.lower().str.contains(t)
                    | view["Printer"].str.lower().str.contains(t)]
    view = view.sort_values("_due")
    shown = [c for c in view.columns if not c.startswith("_")]
    st.caption(f"{len(view):,} of {len(df):,} orders · sorted by due date · click a row to trace it")
    ev = st.dataframe(view[shown], hide_index=True, width="stretch", height=380, on_select="rerun",
                      selection_mode="single-row", key="ord_tbl",
                      column_config={"Lead time (working h)": st.column_config.NumberColumn(format="%.1f"),
                                     "Lead time (calendar h)": st.column_config.NumberColumn(format="%.1f"),
                                     "Slack at finish (h)": st.column_config.NumberColumn(format="%.1f")})
    rows = getattr(getattr(ev, "selection", None), "rows", []) if ev is not None else []
    if rows:
        oid = view.iloc[rows[0]]["Order"]
    else:
        oid = st.selectbox("Trace order", view["Order"].tolist()[:500] or df["Order"].tolist()[:1])
    if not oid:
        return
    o = next(x for x in res.orders if x.order_id == oid)
    route = ("Order Reception", "Job Assignment", "Batch Formation", "VPP Build") + tuple(
        p for p in POST_PROCESSES if o.needs(p))
    done = o.completed_time is not None
    cur = None if done else (o.current_process or "Order Reception")
    upto = len(route) - 1 if done else (route.index(cur) - 1 if cur in route else -1)
    size = (f"{o.width_mm:.0f} × {o.depth_mm:.0f} × {o.height_mm:.0f} mm" if getattr(o, "width_mm", None)
            else f"footprint {o.area_mm2:.0f} mm² · height {o.height_mm:.1f} mm")
    st.markdown(f"#### {oid} · {M.part_name(res.cfg, o.product_id)} · {o.priority.title()} · "
                f"{M.order_status(o, res.end_time)}")
    st.markdown(route_html(route, upto, cur), unsafe_allow_html=True)
    note(f"Arrived {fmt_time(o.arrival_time)} · due {fmt_time(o.due_date)}"
         + (f" · shipped {fmt_time(o.completed_time)} (lead time {res.calendar.work_hours(o.arrival_time, o.completed_time):.1f} "
            f"working h · {o.completed_time - o.arrival_time:.1f} calendar h)" if done else "")
         + f" · {size} · reprints {o.reworks}")
    br = M.order_stage_breakdown(res, oid)
    left, right = st.columns([3, 2])
    with left:
        st.markdown("##### Where did this order spend its time?")
        fig = go.Figure()
        for col, color, label in (("Work (h)", CHART["work"], "Work"), ("Wait (h)", CHART["wait"], "Wait"),
                                  ("Move (h)", CHART["move"], "Move")):
            fig.add_trace(go.Bar(y=br["Stage"], x=br[col], name=label, orientation="h", marker=dict(color=color),
                                 hovertemplate="%{y} · " + label + ": %{x:.1f} h<extra></extra>"))
        fig.update_layout(**PLOT_LAYOUT, barmode="stack", height=250, margin=dict(l=10, r=10, t=10, b=10),
                          legend=dict(orientation="h", y=1.08, x=0, yanchor="bottom"))
        fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(br["Stage"].tolist())))
        fig.update_xaxes(title="calendar hours", gridcolor="rgba(0,0,0,0.07)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with right:
        tot = br[["Work (h)", "Wait (h)", "Move (h)"]].sum()
        worst = br.loc[br["Wait (h)"].idxmax()]
        st.markdown(kpi_tiles([
            ("Working", num(tot["Work (h)"], " h"), "being processed or printed", ""),
            ("Waiting", num(tot["Wait (h)"], " h"), f"{tot['Wait (h)'] / max(tot.sum(), 1e-9):.0%} of the time",
             "warn" if tot["Wait (h)"] > tot["Work (h)"] else ""),
            ("Longest wait", worst["Stage"][3:] if worst["Wait (h)"] > 0 else "–",
             num(worst["Wait (h)"], " h") if worst["Wait (h)"] > 0 else "", ""),
        ]), unsafe_allow_html=True)
        note("Calendar hours between this order's events, split by stage. Waiting includes nights and weekends "
             "(people work 09–18 on weekdays; printers also run unattended).")
    tr = data.order_trace_table(res, oid)
    st.dataframe(tr.drop(columns=["t"], errors="ignore"), hide_index=True, width="stretch", height=300)


# ------------------------------------------------------------------ Schedule
def page_schedule():
    bf = get_batches(params)
    k = get_summary(params)["kpis"]
    # [v0.8.3] KPIs 와 같은 기준: 워밍업 뒤 확정(closed)한 판 (kpi.mean_batch_size 와 같은 판 집합)
    t0 = M.measure_start(res)
    bk = bf[bf["_closed"].notna() & (bf["_closed"] >= t0)]
    n_fin = int((bk["_end"].notna()).sum())
    st.markdown(kpi_tiles([
        ("Plates closed", f"{len(bk):,}", f"after warm-up · {n_fin:,} finished printing", ""),
        ("Mean parts / plate", num(k.get("mean_batch_size"), "", 1), "closed plates", ""),
        ("Mean plate fill", pct(bk["Fill"].mean() if len(bk) else None),
         "closed plates" + (f" · close at {res.cfg.BATCH_FILL_RATIO:.0%}" if res.cfg.BATCH_FILL_RATIO else ""), ""),
        ("Mean build time", num(k.get("mean_build_time_h"), " h", 2), "setup + recoat + laser scan", ""),
        ("Printer load ρ", pct(k.get("printer_rho")), "vs effective capacity", tone_rho(k.get("printer_rho"))),
        ("Mean printer wait", num(k.get("printer_wait_h_mean"), " h", 2), "plate closed → print start", ""),
    ]), unsafe_allow_html=True)
    show_post = st.toggle("Also show washer and UV curer runs", value=False)
    printers = [u.name for u in res.units if u.name.startswith("P")]
    others = [u.name for u in res.units if not u.name.startswith("P")] if show_post else []
    rows = printers + others
    fig = go.Figure()
    pb = bf[bf["_start"].notna()]
    for urgent, color, name in ((False, "#8A929C", "Plate (normal)"), (True, CHART["urgent"], "Plate with urgent parts")):
        sub = pb[(pb["Urgent parts"] > 0) == urgent]
        if sub.empty:
            continue
        end = sub["_end"].fillna(res.end_time)
        fig.add_trace(go.Bar(
            y=sub["Printer"], x=end - sub["_start"], base=sub["_start"], orientation="h", name=name,
            marker=dict(color=color, line=dict(color="#FFFFFF", width=1)), text=sub["Plate"], textposition="inside",
            insidetextanchor="middle", textfont=dict(size=10, color="#FFFFFF"),
            customdata=sub[["Plate", "Parts", "Fill", "Max height (mm)", "Print start", "Print end", "Urgent parts"]].values,
            hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]} parts · fill %{customdata[2]:.0%}<br>"
                          "max height %{customdata[3]} mm · urgent parts %{customdata[6]}<br>"
                          "%{customdata[4]} → %{customdata[5]}<extra></extra>"))
    phases = pd.DataFrame(res.machine_phases, columns=["unit", "state", "start", "end"])
    phases = phases[(phases["end"] > phases["start"]) & phases["unit"].isin(rows)]
    show_states = ["Down", "Maintenance", "Blocked"] + (["Running"] if show_post else [])
    for stt in show_states:
        sub = phases[(phases["state"] == stt) & ((phases["unit"].isin(others)) | (stt != "Running"))]
        if sub.empty:
            continue
        fig.add_trace(go.Bar(
            y=sub["unit"], x=sub["end"] - sub["start"], base=sub["start"], orientation="h",
            name=stt if stt != "Running" else "Washer / UV running",
            marker=dict(color=MES_STATE_COLORS[stt] if stt != "Running" else CHART["wait"]), opacity=0.9,
            customdata=[[stt, fmt_time(a), fmt_time(b)] for a, b in zip(sub["start"], sub["end"])],
            hovertemplate="%{y} · %{customdata[0]}<br>%{customdata[1]} → %{customdata[2]}<extra></extra>"))
    tv, tl = time_ticks(res.end_time, M.measure_start(res))
    fig.update_layout(**PLOT_LAYOUT, barmode="overlay", height=140 + 60 * len(rows), margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"), bargap=0.25)
    fig.update_xaxes(range=[M.measure_start(res), res.end_time], tickvals=tv, ticktext=tl, gridcolor="rgba(0,0,0,0.07)",
                     rangeslider=dict(visible=True, thickness=0.06))
    fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(rows)), title=None)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    note("Each bar = one build plate on a printer (setup + printing). Drag the range bar under the chart to zoom. "
         "Red = breakdown, blue = preventive maintenance, orange = Blocked (finished build waiting for an empty platform).")
    shown = [c for c in bf.columns if not c.startswith("_")]
    st.dataframe(bf[shown], hide_index=True, width="stretch", height=320,
                 column_config={"Fill": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})


# ------------------------------------------------------------------ Equipment
def page_equipment():
    s = get_summary(params)
    step = 0.5
    t_w = M.measure_start(res)                              # [v0.8.3] 워밍업 뒤부터
    times = [round(t_w + i * step, 4) for i in range(int((res.end_time - t_w) / step) + 1)]
    t = st.select_slider("Look at time", options=times, value=times[-1], format_func=fmt_time, key="eq_t")
    now = M.equipment_now(res, t)
    need = M.printer_operator_status(res, t, get_unload(params), states={u: v[0] for u, v in now.items()})
    ow = get_operator_stats(params)
    st.markdown(kpi_tiles([
        ("Printers needing an operator now", f"{sum(1 for v in need.values() if v)} of {len(need)}", fmt_time(t), ""),
        ("Finished plates waiting to be unloaded", num(ow["unload_wait_h_per_week"], " h/wk"),
         "print end → a worker starts unloading (sum over plates)", "warn" if ow["unload_wait_h_per_week"] > M.UNLOAD_WAIT_WARN_H else ""),
        ("Printer idle while plates wait", num(ow["idle_with_work_h_per_week"], " h/wk"),
         "work was there but nobody could load it (out of hours)", ""),
    ]), unsafe_allow_html=True)
    ut = s["unit_table"].set_index("Unit")
    cols = st.columns(len(now))
    for col, (u, (stt, job)) in zip(cols, now.items()):
        r = ut.loc[u] if u in ut.index else None
        color, ink = MES_STATE_COLORS.get(stt, "#E3E6EA"), MES_STATE_INK.get(stt, "#1F2328")
        util = pct(r["Utilization (Running+Setup)"]) if r is not None else "–"
        why = need.get(u, [])
        flag = (f'<div class="mes-flag"><b>⚠ Operator needed</b><br>{"<br>".join(why)}</div>') if why else ""
        col.markdown(
            f'<div class="mes-card{" alert" if why else ""}"><h4>{u} · {r["Type"] if r is not None else ""}</h4>'
            f'<span class="mes-badge" style="background:{color};color:{ink}">{stt}</span>{flag}'
            f'<div class="small" style="margin:6px 0 8px;min-height:18px">{job or "no job"}</div>'
            f'<div class="big">{util}</div><div class="small">utilization (running + setup)</div>'
            f'<div class="small" style="margin-top:6px">jobs {int(r["Jobs"]) if r is not None else "–"} · parts/week '
            f'{num(r["Parts/week"], "", 0) if r is not None else "–"} · failures {int(r["Failures"]) if r is not None else "–"}</div></div>',
            unsafe_allow_html=True)
    st.markdown("#### Time in each state")
    sh = s["state_hours"]
    fig = go.Figure()
    for stt in M.STATE_ORDER:
        if stt in sh.columns and sh[stt].sum() > 0:
            fig.add_trace(go.Bar(y=sh.index, x=sh[stt], name=stt, orientation="h",
                                 marker=dict(color=MES_STATE_COLORS[stt]),
                                 hovertemplate="%{y} · " + stt + ": %{x:.1f} h<extra></extra>"))
    fig.update_layout(**PLOT_LAYOUT, barmode="stack", height=90 + 45 * len(sh), margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h", y=1.05, x=0, yanchor="bottom"))
    fig.update_xaxes(title="hours (calendar)", gridcolor="rgba(0,0,0,0.07)")
    fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(list(sh.index))))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    note(("Printers run unattended at night and on weekends; washer and UV curer only in working hours "
          if res.cfg.PRINTER_UNATTENDED or not res.cfg.USE_WORK_CALENDAR else
          "Unattended printing is off in this run: printers, washer and UV curer all run in working hours only ")
         + "(Waiting = paused out of hours). Hours are counted after the warm-up.")
    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown("#### Workers")
        st.dataframe(s["workers"], hide_index=True, width="stretch",
                     column_config={"Utilization": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})
    with c2:
        st.markdown("#### Transport robots (AMR)")
        if s["amr_table"].empty:
            st.caption("Transport mode: " + s["transport_mode"])
        else:
            st.dataframe(s["amr_table"], hide_index=True, width="stretch",
                         column_config={"Driving share (calendar)": st.column_config.ProgressColumn(
                             format="percent", min_value=0, max_value=1),
                             "Driving time (h)": st.column_config.NumberColumn(format="%.1f")})
        k = s["kpis"]                                                    # [v0.9.0] 켠 경우만 키가 있음
        if "amr_charges_per_week" in k:
            note(f"AMR charging: {num(k['amr_charges_per_week'], '', 1)} charges / week, "
                 f"{num(k['amr_charge_h_per_week'], ' h', 1)} per week on the charger. "
                 f"Mean AMR call wait {num(k.get('amr_wait_h_mean', float('nan')) * 60, ' min', 2)}")
        if "corridor_jams_per_week" in k:
            note(f"Corridor: {num(k['corridor_jams_per_week'], '', 2)} waits / week, "
                 f"{num(k['corridor_jam_h_per_week'] * 60, ' min', 1)} per week in total, "
                 f"mean {num(k['corridor_jam_h_mean'] * 60, ' min', 2)} per wait")


# ------------------------------------------------------------------ KPIs
def page_kpis():
    s = get_summary(params)
    k = s["kpis"]
    st.markdown(kpi_tiles([
        ("Throughput", num(k["throughput_per_week"], "", 1), "orders shipped / week", ""),
        ("On-time rate", pct(k["on_time_all"]), f"all orders · screen goal {M.ON_TIME_GOOD:.0%}", tone_rate(k["on_time_all"])),
        ("On-time (normal)", pct(k["on_time_normal"]), "", tone_rate(k["on_time_normal"])),
        ("On-time (urgent)", pct(k["on_time_urgent"]), "", tone_rate(k["on_time_urgent"])),
        ("Mean lead time", *lead_text(k), ""),
        ("WIP (time-avg)", num(k["wip_mean"], "", 0), f"max {num(k.get('wip_max'), '', 0)}", ""),
        ("Printer load ρ", pct(k["printer_rho"]), "≥ 70% critical zone", tone_rho(k["printer_rho"])),
        ("Reprint share", pct(k["rework_share_printed"]), "of printed parts", ""),
    ]), unsafe_allow_html=True)
    report_section(k)
    bn_name, bn_val = s["bottleneck"]
    if bn_name:
        st.markdown(f'<div class="mes-chip warn" style="display:inline-block;margin-bottom:8px">Bottleneck: '
                    f'<b>{data.RESOURCE_LABELS.get(bn_name, bn_name)}</b> · {bn_val:.1%}</div>', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Where do orders spend their time?")
        stg = s["stages"]
        if not stg.empty:
            labels = [STAGE_EN[key] for key, _ in ORDER_STAGES]
            means = [float(stg[key].mean()) for key, _ in ORDER_STAGES]
            fig = go.Figure(go.Bar(y=labels, x=means, orientation="h", marker=dict(color=CHART["main"]),
                                   text=[f"{m:.1f} h" for m in means], textposition="outside", cliponaxis=False,
                                   hovertemplate="%{y}: %{x:.2f} h<extra></extra>"))
            fig.update_layout(**PLOT_LAYOUT, height=280, margin=dict(l=10, r=50, t=10, b=10), showlegend=False)
            fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(labels)))
            fig.update_xaxes(title="mean calendar hours", gridcolor="rgba(0,0,0,0.07)")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c2:
        st.markdown("#### Orders shipped and WIP per day")
        d = s["daily"]
        if not d.empty:
            d = d.assign(day=d["day"] + int(M.measure_start(res) // 24))   # [v0.8.3] 재생 화면과 같은 날짜 (워밍업 뒤 = Day 36 …)
            fig = go.Figure()
            fig.add_trace(go.Bar(x=d["day"], y=d["throughput"], name="Shipped", marker=dict(color=CHART["wait"])))
            fig.add_trace(go.Scatter(x=d["day"], y=d["wip_mean"], name="WIP (mean)", mode="lines+markers",
                                     line=dict(color=CHART["second"], width=2), yaxis="y2"))
            fig.update_layout(**PLOT_LAYOUT, height=280, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                              legend=dict(orientation="h", y=1.05, x=0, yanchor="bottom"),
                              yaxis2=dict(overlaying="y", side="right", showgrid=False, rangemode="tozero"))
            fig.update_xaxes(title="Day", dtick=1)
            fig.update_yaxes(gridcolor="rgba(0,0,0,0.07)", rangemode="tozero")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    c3, c4 = st.columns(2)
    rt = s["resources"]
    with c3:
        st.markdown("#### Load by resource")
        if not rt.empty and "Bottleneck metric" in rt.columns:
            r = rt.sort_values("Bottleneck metric")
            vals = [float(v) for v in r["Bottleneck metric"]]
            names = [data.RESOURCE_LABELS.get(x, x) for x in r["resource"]]
            cols = ["#C62828" if v >= 0.70 else ("#F2A900" if v >= 0.50 else CHART["main"]) for v in vals]
            fig = go.Figure(go.Bar(y=names, x=vals, orientation="h", marker=dict(color=cols),
                                   text=[f"{v:.0%}" for v in vals], textposition="outside", cliponaxis=False,
                                   hovertemplate="%{y}: %{x:.1%}<extra></extra>"))
            for xv in (0.5, 0.7):
                fig.add_vline(x=xv, line=dict(color=CHART["line"], width=1, dash="dot"))
            fig.update_layout(**PLOT_LAYOUT, height=max(240, 30 * len(names) + 60), margin=dict(l=10, r=40, t=10, b=10),
                              showlegend=False)
            fig.update_xaxes(tickformat=".0%", range=[0, max(1.0, max(vals) + 0.1)], gridcolor="rgba(0,0,0,0.07)")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c4:
        st.markdown("#### On-time rate vs screen goal")
        names = ["All orders", "Normal", "Urgent"]
        vals = [k["on_time_all"], k["on_time_normal"], k["on_time_urgent"]]
        if all(v is not None and v == v for v in vals):
            cols = ["#C62828" if v < M.ON_TIME_WARN else ("#F2A900" if v < M.ON_TIME_GOOD else CHART["main"]) for v in vals]
            fig = go.Figure(go.Bar(x=names, y=vals, marker=dict(color=cols), text=[f"{v:.0%}" for v in vals],
                                   textposition="outside", cliponaxis=False,
                                   hovertemplate="%{x}: %{y:.1%}<extra></extra>"))
            fig.add_hline(y=M.ON_TIME_GOOD, line=dict(color=CHART["line"], width=1, dash="dot"),
                          annotation_text=f"goal {M.ON_TIME_GOOD:.0%}", annotation_position="top left")
            fig.update_layout(**PLOT_LAYOUT, height=max(240, 30 * len(rt) + 60), margin=dict(l=10, r=10, t=20, b=10),
                              showlegend=False)
            fig.update_yaxes(tickformat=".0%", range=[0, 1.1], gridcolor="rgba(0,0,0,0.07)")
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.markdown("#### Resources")
    st.dataframe(rt, hide_index=True, width="stretch", column_order=[c for c in rt.columns if c != "resource"],
                 column_config={"Utilization": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                                "Bottleneck metric": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
                                "Mean wait (h)": st.column_config.NumberColumn(format="%.2f"),
                                "Mean queue": st.column_config.NumberColumn(format="%.2f")})
    note("Zones: &lt;50% Safe · 50–70% Caution · ≥70% Critical (Hopp &amp; Spearman). Printer = load ρ vs effective capacity; "
         "others = utilization in working hours. The printer row has two numbers on purpose: <b>Utilization</b> = busy "
         "share of all calendar hours (24/7); <b>Bottleneck metric</b> = load ρ = busy hours / measured effective capacity "
         f"({res.cfg.printer_capacity_h_per_week:.1f} h/week in this run), the value the report uses for the bottleneck. "
         "Full validation tables are in the original dashboard (Developer view).")
    st.markdown("#### Export results")
    export_buttons(params, "kpi_export")


# ------------------------------------------------------------------ Compare [v0.8.4]
# 실행 기록의 두 실행을 나란히 (설정 차이 · KPI 차이 · 그래프), 같은 시드 반복 실행으로 차이가 우연인지 확인,
# 보고서 숫자(30회 × 100주) 두 시나리오 비교. 화면 글자는 영어.
@st.cache_data(show_spinner="Running replications...", max_entries=8)
def get_replicates(p, n, weeks):
    return M.replicate(p, n, weeks)


def _run_label(i, r):
    sc, wk, sd, rule, ov = r["params"]
    return f"#{i + 1} · {sc} · {wk} wk · seed {sd} · {rule}" + (f" · {len(ov)} changed" if ov else "")


_VERDICT_INK = {"better": "#137A79", "worse": "#C62828", "clear": "#1F2328"}


def _styled(df, cols):
    """판정 열만 글자색 (좋아짐 청록 · 나빠짐 빨강), 나머지는 회색 톤 그대로."""
    def ink(v):
        c = _VERDICT_INK.get(v)
        return f"color:{c};font-weight:600" if c else "color:#6B737D"
    sub = df[cols]
    styl = [c for c in ("Verdict", "Difference", "CIs") if c in cols]
    return sub.style.map(ink, subset=styl) if styl else sub


def _cmp_swap():
    a, b = st.session_state.get("cmp_a_sel"), st.session_state.get("cmp_b_sel")
    st.session_state["cmp_a_sel"], st.session_state["cmp_b_sel"] = b, a


def _cmp_bars(title, labels, va, vb, fmt, axis, tick=None):
    fig = go.Figure()
    fig.add_trace(go.Bar(y=labels, x=va, orientation="h", name="A", marker=dict(color=CHART["wait"]),
                         hovertemplate="A · %{y}: %{x" + fmt + "}<extra></extra>"))
    fig.add_trace(go.Bar(y=labels, x=vb, orientation="h", name="B", marker=dict(color=CHART["main"]),
                         hovertemplate="B · %{y}: %{x" + fmt + "}<extra></extra>"))
    fig.update_layout(**PLOT_LAYOUT, height=60 + 44 * len(labels), barmode="group", margin=dict(l=10, r=20, t=10, b=10),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom"))
    fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(labels)))
    fig.update_xaxes(title=axis, gridcolor="rgba(0,0,0,0.07)", tickformat=tick)
    st.markdown(f"#### {title}")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def page_compare():
    log = st.session_state.get("run_log", [])
    out = {}                                               # [v0.8.5] 내보낼 비교 표
    st.markdown("#### What-if: run a scenario next to the current run")
    sc_opts, rules = list(data.SCENARIO_OPTIONS), list(RULES)
    c = st.columns([2, 2, 1.3])
    qs = c[0].selectbox("Scenario or preset", sc_opts, index=sc_opts.index("Recommended") if "Recommended" in sc_opts else 0,
                        key="cmp_q_sc")
    qr = c[1].selectbox("Printer dispatch rule", rules, index=rules.index(preset_rule(qs)),
                        key=f"cmp_q_rule_{''.join(ch for ch in qs if ch.isalnum())}")
    c[2].markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    if c[2].button("▶ Run and compare", type="primary", width="stretch"):
        new = (qs, params[1], params[2], qr, ())
        cur_i = next((i for i in range(len(log) - 1, -1, -1) if log[i]["params"] == params), len(log) - 1)
        if new != log[-1]["params"]:
            record_run(new)
        log = st.session_state["run_log"]
        st.session_state["cmp_a_sel"], st.session_state["cmp_b_sel"] = cur_i, len(log) - 1
        st.rerun()
    note(f"Runs the chosen scenario with the same period and seed as the current run ({params[1]} wk after the warm-up, "
         f"seed {params[2]}) and adds it to the run log without changing the console. For other setting changes use the "
         "<b>Run</b> page — every run there lands in the same log and can be picked below.")

    st.markdown("#### Compare two runs")
    if len(log) < 2:
        note("Only one run so far. Use <b>Run and compare</b> above or the Run page to add a second run.")
    else:
        labels = [_run_label(i, r) for i, r in enumerate(log)]
        n = len(log)
        for key, dflt in (("cmp_a_sel", 0), ("cmp_b_sel", n - 1)):
            if st.session_state.get(key) is None or st.session_state[key] >= n:
                st.session_state[key] = dflt
        c = st.columns([5, 5, 1])
        ia = c[0].selectbox("A (baseline)", range(n), format_func=lambda i: labels[i], key="cmp_a_sel")
        ib = c[1].selectbox("B (compared)", range(n), format_func=lambda i: labels[i], key="cmp_b_sel")
        c[2].markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        c[2].button("⇄", on_click=_cmp_swap, help="Swap A and B", width="stretch")
        pa, pb = log[ia]["params"], log[ib]["params"]
        diff = _param_diff(pa, pb)
        note("<b>B vs A settings:</b> " + ("; ".join(diff) if diff else "same settings (pick two different runs)"))
        if pa[1:3] != pb[1:3]:
            note("⚠ A and B use a different period or seed, so the difference also includes random variation. "
                 "Compare runs with the same seed, or use <b>Replications</b> below.")
        sa, sb = get_summary(pa), get_summary(pb)
        tab = M.compare_table(sa["kpis"], sb["kpis"])
        out["Settings"] = pd.DataFrame([{"Item": "A", "Value": labels[ia]}, {"Item": "B", "Value": labels[ib]}] +
                                       [{"Item": "B vs A", "Value": d} for d in diff])
        out["Two runs"] = tab.drop(columns=["key"]).rename(columns={"a": "A value", "b": "B value", "d": "B − A value"})
        head = {r["key"]: r for _, r in tab.iterrows()}
        tone = lambda r: "bad" if r["Verdict"] == "worse" else ""          # 좋아진 값은 색 없이 (Going Gray)
        st.markdown(kpi_tiles([
            ("On-time rate", head["on_time_all"]["B − A"], f"{head['on_time_all']['A']} → {head['on_time_all']['B']}", tone(head["on_time_all"])),
            ("On-time (urgent)", head["on_time_urgent"]["B − A"], f"{head['on_time_urgent']['A']} → {head['on_time_urgent']['B']}", tone(head["on_time_urgent"])),
            ("Mean lead time", head["lead_work_h_mean"]["B − A"], f"{head['lead_work_h_mean']['A']} → {head['lead_work_h_mean']['B']}", tone(head["lead_work_h_mean"])),
            ("Printer load ρ", head["printer_rho"]["B − A"], f"{head['printer_rho']['A']} → {head['printer_rho']['B']}", ""),
        ]), unsafe_allow_html=True)
        st.dataframe(_styled(tab, ["KPI", "A", "B", "B − A", "Verdict"]), hide_index=True, width="stretch",
                     height=36 * (len(tab) + 1) + 3)
        note("B − A: percentage points (%p) for rates, working hours for times. Verdict = better / worse for this one pair "
             "of runs; printer load and parts per plate have no good direction (<i>changed</i>). A run of a few weeks is one "
             "sample — check with <b>Replications</b> before drawing a conclusion.")
        c1, c2 = st.columns(2)
        with c1:
            names = [STAGE_EN[key] for key, _ in ORDER_STAGES]
            m = lambda s: [float(s["stages"][key].mean()) if not s["stages"].empty else 0.0 for key, _ in ORDER_STAGES]
            _cmp_bars("Where orders spend their time", names, m(sa), m(sb), ":.1f", "mean calendar hours")
        with c2:
            ra, rb = sa["resources"].set_index("resource"), sb["resources"].set_index("resource")
            keys = [r for r in ra.index if r in rb.index]
            _cmp_bars("Resources (bottleneck metric)", [ra.loc[r, "Resource"] for r in keys],
                      [float(ra.loc[r, "Bottleneck metric"]) for r in keys], [float(rb.loc[r, "Bottleneck metric"]) for r in keys],
                      ":.1%", "printer = load ρ · others = utilization in working hours", tick=".0%")

        st.markdown("#### Replications: is the difference real?")
        c = st.columns([2, 2, 1.3])
        reps = c[0].slider("Runs per side", 5, 30, 10, key="cmp_reps",
                           help="Each side runs this many times with seeds seed, seed+1, … (the same seeds for A and B)")
        wk_opts = [0, 20, 50, 100]
        wk = c[1].selectbox("Weeks per run (after the warm-up)", wk_opts, index=1, key="cmp_weeks",
                            format_func=lambda w: f"same as the runs ({pa[1]} / {pb[1]} wk)" if w == 0 else f"{w} weeks")
        c[2].markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if c[2].button("▶ Run replications", width="stretch"):
            st.session_state["cmp_rep"] = (pa, pb, int(reps), int(wk))
        job = st.session_state.get("cmp_rep")
        if job and job[:2] == (pa, pb):
            ja, jb, jn, jw = job
            seed = ja[2]                                   # 같은 시드 (공통 난수) — A 의 시드부터
            runs_a = get_replicates((ja[0], ja[1], seed, ja[3], ja[4]), jn, jw or None)
            runs_b = get_replicates((jb[0], jb[1], seed, jb[3], jb[4]), jn, jw or None)
            pc = M.paired_compare(runs_a, runs_b)
            out["Replications"] = pc.drop(columns=["key"]).rename(columns={"d": "B − A value", "half": "CI half-width"}) \
                .assign(Setup=f"{jn} runs per side, seeds {seed}–{seed + jn - 1}, " + (f"{jw} weeks" if jw else "runs' own period"))
            st.dataframe(_styled(pc, ["KPI", "A mean", "B mean", "B − A", "95% CI of B − A", "Difference", "Verdict"]),
                         hide_index=True, width="stretch", height=36 * (len(pc) + 1) + 3)
            note(f"{jn} runs per side, {'the runs’ own period' if not jw else f'{jw} weeks'} after a {M.WARMUP_WEEKS}-week warm-up, "
                 f"seeds {seed}–{seed + jn - 1} for both A and B (so each pair gets the same incoming orders). <b>clear</b> = the 95% confidence interval of B − A does not include 0, so the setting "
                 "changed the result; <b>within noise</b> = this many runs cannot tell the two apart. The report uses 30 runs × "
                 "100 weeks.")
        else:
            note("Press <b>Run replications</b> to repeat A and B with several seeds (about 1 s per 10 runs of 20 weeks).")

    st.markdown("#### Report figures: two scenarios (30 runs × 100 weeks)")
    figs = get_report_figures()
    names = list((figs or {}).get("scenarios", {}))
    if len(names) < 2:
        note("No report figures saved. Make them with <code>python -m src.experiments.report_figures</code> (1–3 min).")
        _compare_download(out)
        return
    c = st.columns(2)
    fa = c[0].selectbox("A", names, index=0, key="cmp_rep_a")
    fb = c[1].selectbox("B", names, index=names.index("Recommended") if "Recommended" in names else 1, key="cmp_rep_b")
    rc = M.report_compare(figs, fa, fb)
    out["Report figures"] = rc
    st.dataframe(_styled(rc, list(rc.columns)), hide_index=True, width="stretch", height=36 * (len(rc) + 1) + 3)
    note("Mean of 30 runs with the 95% confidence interval in brackets (Stress: 300 weeks). <b>apart</b> = the two intervals "
         "do not overlap, a clear difference; <b>overlap</b> = no clear difference at this precision. Settings are the plain "
         f"scenario / preset (no Run page changes). Saved {figs.get('generated', '')} ({figs.get('version', '')}).")
    _compare_download(out)


def _compare_download(out):
    """[v0.8.5] 이 화면의 비교 표(설정 · 두 실행 · 반복 실행 · 보고서 숫자)를 Excel · CSV 로."""
    if not out:
        return
    st.markdown("#### Export this comparison")
    tables = {"Note": pd.DataFrame([{"Note": M.EXPORT_NOTE}]), **out}
    c = st.columns([1, 1, 3])
    xl = M.to_excel(tables)
    if xl is not None:
        c[0].download_button("⬇ Excel (.xlsx)", xl, file_name="vpp_compare.xlsx", width="stretch", key="cmp_xl",
                             mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c[1].download_button("⬇ CSV (.zip)", M.to_csv_zip(tables), file_name="vpp_compare_csv.zip", width="stretch",
                         key="cmp_zip", mime="application/zip")
    with c[2]:
        note("Sheets: " + ", ".join(tables) + ". Replications are included after you run them.")


# ------------------------------------------------------------------ Run
def _widget(p, cur, default, tag="", lam=None):
    # [v0.8.3] 키에 시나리오 이름을 붙여, 시나리오를 바꾸면 칸이 그 프리셋 값으로 새로 채워지게 (프린터 규칙 칸과 같은 방식)
    key, label, kind = f"run_{p['key']}{tag}", p["label"], p["kind"]
    hlp = (p.get("help", "") + "\n\n" if p.get("help") else "") + f"Default: {fmt_value(default)}"
    if kind == "int":
        return int(st.number_input(label, min_value=p.get("min"), max_value=p.get("max"), value=int(cur),
                                   step=int(p.get("step", 1)), key=key, help=hlp))
    if kind == "float":
        return float(st.number_input(label, min_value=float(p.get("min", 0.0)),
                                     max_value=float(p["max"]) if "max" in p else None, value=float(cur),
                                     step=float(p.get("step", 0.1)), format="%.2f", key=key, help=hlp))
    if kind == "bool":
        return bool(st.toggle(label, value=bool(cur), key=key, help=hlp))
    if kind == "select":
        opts = list(p["options"])
        return st.selectbox(label, opts, index=opts.index(cur) if cur in opts else 0, key=key, help=hlp)
    if kind == "shares":                                       # 부품 종류 비율 (크기는 parameters.py 그대로)
        st.markdown(f"<div style='font-size:14px;margin-bottom:2px'>{label}</div>", unsafe_allow_html=True)
        if cur is None:                                         # 카탈로그 꺼짐 = 예전 소형 부품 가정
            on = st.toggle("Use the SLA part catalog (off = old small-part assumption)", value=False,
                           key=key + "_on", help=hlp)
            return default if on and default else None
        new = {}
        for k2, spec in cur.items():
            pct_v = st.number_input(spec["name"], min_value=0.0, max_value=100.0, value=round(spec["share"] * 100, 1),
                                    step=5.0, format="%g", key=f"{key}_{k2}",
                                    help=(f"{fmt_value(spec['width_mm'])} wide · {fmt_value(spec['depth_mm'])} deep · "
                                          f"{fmt_value(spec['height_mm'])} tall · resin {spec.get('resin', '')}"))
            new[k2] = {**spec, "share": round(pct_v / 100, 6)}
        if sum(x["share"] for x in new.values()) <= 0:
            st.warning("At least one part type needs a share above 0 — using the defaults.")
            return default
        return new
    if kind in ("opt_int", "opt_float"):
        if kind == "opt_float" and p["key"] == "ORDER_ARRIVAL_RATE_PER_WEEK" and lam:
            hlp += f"\n\nOff = the scenario's own rate ({lam:g}/week)."
        on = st.checkbox(label, value=cur is not None, key=key + "_on", help=hlp)
        # [v0.8.3] 꺼진 λ 칸은 고른 시나리오의 λ (예전에는 지금 실행의 λ: Stress 를 골라도 8.25 로 보였음)
        start = cur if cur is not None else (p.get("start") or default or
                                             ((lam or res.cfg.arrival_rate_per_week) if kind == "opt_float" else 1))
        if kind == "opt_int":
            v = st.number_input(f"{label} value", min_value=int(p.get("min", 0)), value=int(start), step=1,
                                key=key + "_v", disabled=not on, label_visibility="collapsed")
            return int(v) if on else None
        v = st.number_input(f"{label} value", min_value=float(p.get("min", 0.0)), value=float(start),
                            step=float(p.get("step", 10.0 if float(start) >= 20 else 1.0)),
                            key=key + "_v", disabled=not on, label_visibility="collapsed")
        return float(v) if on else None
    # 분포 (tri / uniform / const) — 단위 유지
    nums, unit = M.dist_numbers(cur), M.dist_unit(cur)
    names = {"tri": ("min", "mode", "max"), "uniform": ("min", "max"), "const": ("value",)}[kind]
    if cur[0] != kind or len(nums) != len(names):           # 기본값 분포 종류가 다르면 편집하지 않고 그대로
        st.text_input(label, value=fmt_value(cur), disabled=True, key=key + "_ro", help=hlp)
        return cur
    st.markdown(f"<div class='mes-group'>{label}</div>", unsafe_allow_html=True)
    cs = st.columns(len(names))
    vals = [cs[i].number_input(f"{n} ({unit})" if unit else n, min_value=float(p.get("min", 0.0)), value=float(nums[i]), step=0.1 if nums[i] < 10 else 1.0,
                               key=f"{key}_{i}", help=hlp if i == 0 else None, format="%g")
            for i, n in enumerate(names)]
    return M.make_dist(kind, vals, unit)


def page_run():
    scenario, weeks, seed, rule, ov = params
    st.markdown("#### Simulation run")
    c = st.columns(4)
    sc_opts = list(data.SCENARIO_OPTIONS)
    new_scenario = c[0].selectbox("Scenario", sc_opts, index=sc_opts.index(scenario), key="run_scenario",
                                  help="Rush Order / With Limits / Recommended / Cross Help = presets on top of Normal "
                                       "(assumed values). Recommended = Normal + urgent-first dispatch")
    new_weeks = c[1].slider("Period (weeks)", 1, 4, int(weeks), key="run_weeks",
                            help=f"Weeks shown after a {M.WARMUP_WEEKS}-week warm-up (the warm-up is simulated but not "
                                 "shown or counted, as in the report). A few weeks is one sample: the report uses "
                                 "100 weeks × 30 runs, see KPIs → Report figures")
    new_seed = c[2].number_input("Random seed", min_value=0, value=int(seed), step=1, key="run_seed")
    # [v0.8.3] 아래 칸은 고른 시나리오 · 프리셋의 실제 값 (예전에는 프리셋을 골라도 parameters.py 값을 보여 줌).
    #   시나리오를 바꾸면 칸을 그 프리셋 값으로 다시 채움
    defaults = M.defaults(new_scenario)
    current = {**defaults, **dict(ov)} if new_scenario == scenario else dict(defaults)
    sc_tag = "_" + "".join(ch for ch in new_scenario if ch.isalnum())
    sc_lam = data.build_config(new_scenario, 1, 0, "FCFS").arrival_rate_per_week   # 고른 시나리오의 실제 λ
    rules = list(RULES)
    start_rule = rule if new_scenario == scenario else preset_rule(new_scenario)   # 시나리오를 바꾸면 그 프리셋의 규칙
    new_rule = c[3].selectbox("Printer dispatch rule", rules, index=rules.index(start_rule),
                              key=f"run_rule_{''.join(ch for ch in new_scenario if ch.isalnum())}")
    note("Settings are grouped by process step like the factory route. The boxes show the values this scenario "
         f"really runs with (<b>{new_scenario}</b> = config/parameters.py" + (" + the preset" if new_scenario in data.PRESETS else "")
         + "); changed values are compared with those. The parameter file itself is never edited.")
    values = {}
    for i, (title, desc, items) in enumerate(M.RUN_SECTIONS):
        n_changed = sum(1 for p in items if current[p["key"]] != defaults[p["key"]])
        badge = f"  ·  {n_changed} changed" if n_changed else ""
        with st.expander(f"**{title}**  —  {desc}{badge}", expanded=(i == 0)):
            cols = st.columns(3)
            for j, p in enumerate(items):
                with cols[j % 3]:
                    values[p["key"]] = _widget(p, current[p["key"]], defaults[p["key"]], sc_tag, lam=sc_lam)
    overrides = M.changed_overrides(values, new_scenario)
    new_params = (new_scenario, int(new_weeks), int(new_seed), new_rule, overrides)
    pending = new_params != params
    b1, b2, b_demo, b3 = st.columns([1, 1, 1.3, 2.7])
    go_run = b1.button("▶ Run simulation", type="primary", width="stretch")
    if b_demo.button("⚡ Charging demo", width="stretch",
                     help="Runs with AMR battery = 0.1 h so that AMRs charge several times (the default AMRs barely work, "
                          "so they never need charging). Then open Status → Events and click an 'AMR charging started' row."):
        demo = dict(overrides)
        demo["AMR_BATTERY_ACTIVE_H"] = 0.1
        for key in list(st.session_state):
            if key.startswith("run_"):
                del st.session_state[key]
        st.session_state["mes_params"] = (new_scenario, int(new_weeks), int(new_seed), new_rule, tuple(demo.items()))
        st.session_state["_goto"] = "Status"
        st.rerun()
    if b2.button("Reset to defaults", width="stretch"):
        for key in list(st.session_state):
            if key.startswith("run_"):
                del st.session_state[key]
        st.session_state["mes_params"] = (new_scenario, int(new_weeks), int(new_seed), new_rule, ())
        st.rerun()
    with b3:
        if overrides:
            note("Changed: " + " · ".join(f"<b>{next(p['label'] for _, _, it in M.RUN_SECTIONS for p in it if p['key'] == k)}</b>"
                                          f" = {fmt_value(v)}" for k, v in overrides))
        if pending:
            note("⚠ Settings differ from the current run — press <b>Run simulation</b> to apply them.")
    st.markdown("#### Run log")
    note("Every run in this session, newest first: what changed from the run before and how the results moved. "
         "Δ on-time is in percentage points (%p). Reloading the page clears the log.")
    st.dataframe(run_log_frame(), hide_index=True, width="stretch",
                 column_config={"On-time": st.column_config.NumberColumn(format="percent"),
                                "Urgent on-time": st.column_config.NumberColumn(format="percent"),
                                "Printer ρ": st.column_config.NumberColumn(format="percent"),
                                "Δ on-time (%p)": st.column_config.NumberColumn(format="%+.1f")})
    if go_run:
        try:
            M.build_config_ext(*new_params)
        except (ValueError, KeyError) as e:
            st.error("These settings were rejected by the model's validation. Check the values and try again.")
            with st.expander("Details (model message)"):
                st.code(str(e))
            return
        st.session_state["mes_params"] = new_params
        st.session_state["_goto"] = "Status"
        st.rerun()


# ------------------------------------------------------------------ Plates
def page_plates():
    cfg = res.cfg
    side = M.plate_side_mm(cfg)
    batches = [b for b in res.batches if b.parts]
    if not side or not batches:
        st.info("No build plates in this run.")
        return
    plate = cfg.BUILD_PLATE_AREA_MM2
    # [v0.8.3] 위 칸 · 채움 그래프 = Schedule · KPIs 와 같은 판 (워밍업 뒤 확정한 판, kpi.mean_batch_size 와 같은 집합).
    #   판 목록 · 배치 그림은 모든 판 (3D 프린터 안에 보이는 워밍업 판도 찾을 수 있게, 'warm-up' 표시)
    t0 = M.measure_start(res)                  # [v0.8.3] kpi 측정 시작 (csv 모드 = 0)
    measured = [b for b in batches if b.closed_time is not None and b.closed_time >= t0]
    n_warm = sum(1 for b in batches if b.closed_time is not None and b.closed_time < t0)
    incl = bool(n_warm) and st.toggle(f"Include the {n_warm:,} plates closed during the warm-up in the numbers", value=False,
                                      key="pl_warm", help="Off = the same plates as the Schedule and KPIs pages (closed after "
                                                          "the warm-up, like the report). The plate list below always has every plate.")
    shown = [b for b in batches if b.closed_time is not None] if incl else measured
    st.markdown(kpi_tiles([
        ("Build plate", f"{side:.0f} × {side:.0f} mm", f"{plate:,.0f} mm² (model setting)", ""),
        ("Close rule", f"fill ≥ {cfg.BATCH_FILL_RATIO:.0%}" if cfg.BATCH_FILL_RATIO else "–",
         close_rule_text(cfg), ""),
        ("Plates closed", f"{len(shown):,}", "incl. warm-up" if incl else "after warm-up (as Schedule · KPIs)", ""),
        ("Mean parts / plate", num(sum(b.n_parts for b in shown) / len(shown) if shown else None, "", 1), "", ""),
        ("Mean fill", pct(sum(b.total_area for b in shown) / plate / len(shown) if shown else None), "footprint area / plate", ""),
    ]), unsafe_allow_html=True)

    def _tag(b):
        if b.closed_time is None:
            return " · open"
        return " · warm-up" if b.closed_time < t0 else ""
    labels = {b.batch_id: f"{b.batch_id} · {b.printer or 'not printed'} · {b.n_parts} parts · fill {b.total_area / plate:.0%}"
              + (" · urgent" if b.has_urgent else "") + _tag(b) for b in batches}
    left, right = st.columns([1, 1])
    with left:
        bid = st.selectbox("Plate", list(labels), format_func=labels.get, key="pl_sel")
        b = next(x for x in batches if x.batch_id == bid)
        layout, gap = M.plate_layout(M.batch_parts(b), side, cfg.PLATE_PART_GAP_MM)
        short = {"lamp_lens": "lamp", "interior_trim": "interior", "exterior_trim": "exterior",
                 "housing_proto": "housing", "design_mockup": "mock-up", "small_part": "small"}
        porder = {p.part_id: p.order for p in b.parts}
        for r in layout:
            o = porder.get(r["id"])
            if o is not None:
                r["name"] = M.part_name(cfg, o.product_id)
                r["label"] = short.get(o.product_id, "")
        components.html(f"<div style='background:#FFFFFF'>{plate_svg(layout, side, size=460, title=bid)}</div>"
                        + plate_legend_html(), height=500)
        unplaced = sum(not r["placed"] for r in layout)
        if cfg.PLATE_PART_GAP_MM is not None:
            note(f"Each part is drawn at its real footprint (width × depth), {gap:g} mm apart, rotated 90° if it helps. "
                 "This is the arrangement the model itself checked when it added the part to the plate — the plate "
                 "closes when the next part no longer fits. It is a 2D footprint check, not a slicer result "
                 "(supports and print orientation are not modelled)."
                 + (f" <b>{unplaced} part(s) could not be drawn.</b>" if unplaced else ""))
        else:
            note(f"Area-only rule is on (fit check off), so this drawing is an illustration with a {gap:g} mm gap."
                 + (f" <b>{unplaced} part(s) do not fit physically.</b>" if unplaced else ""))
    with right:
        est, setup, layers, per_layer = M.build_time_estimate(cfg, b.max_height or 0,
                                                              [(p.area_mm2, p.height_mm) for p in b.parts])
        st.markdown(f"#### {bid}")
        st.markdown(kpi_tiles([
            ("Parts", f"{b.n_parts}", f"{len(set(p.order.order_id for p in b.parts))} orders", ""),
            ("Fill", pct(b.total_area / plate), f"{b.total_area:,.0f} mm²", ""),
            ("Max height", num(b.max_height, " mm", 1), "sets the build time", ""),
            ("Build time", num(b.build_time, " h", 2), "actual in this run", ""),
        ]), unsafe_allow_html=True)
        if cfg.VPP_BUILD_TIME_MODE == "height":
            note(f"Build time = setup {setup:.2f} h + ⌈{b.max_height:.1f} mm ÷ {cfg.LAYER_THICKNESS_MM:g} mm⌉ = {layers:,} layers "
                 f"× {per_layer * 3600:g} s = <b>{est:.2f} h</b> (VPP cures a whole layer at once, so the number of parts "
                 "does not change it — only the tallest part does).")
        elif cfg.VPP_BUILD_TIME_MODE == "scan":
            note(f"Build time = setup {setup:.2f} h + {layers:,} layers × (recoat + laser scan) "
                 f"≈ {per_layer * 3600:.0f} s per layer = <b>{est:.1f} h</b>. The laser draws each part's cross-section, "
                 "so more parts on the plate means a longer build; the tallest part sets the number of layers.")
        note(f"Printer {b.printer or '–'} · opened {fmt_time(b.created_time)} · closed "
             f"{fmt_time(b.closed_time) if b.closed_time is not None else '–'} "
             f"({ {'AREA': 'fill ratio reached', 'TIME': 'max wait reached', 'OVERFLOW': 'next part did not fit'}.get(b.trigger, 'open') })"
             + (f" · printed {fmt_time(b.print_start)} → {fmt_time(b.print_end)}" if b.print_start is not None else ""))
        parts = pd.DataFrame([{"Part": p.part_id, "Order": p.order.order_id,
                               "Part type": M.part_name(cfg, p.order.product_id), "Priority": p.order.priority.title(),
                               "Size (mm)": (f"{p.order.width_mm:.0f} × {p.order.depth_mm:.0f} × {p.height_mm:.0f}"
                                             if getattr(p.order, "width_mm", None) else
                                             f"{math.sqrt(p.area_mm2 or 0):.0f} sq × {p.height_mm or 0:.0f}"),
                               "Footprint (mm²)": round(p.area_mm2 or 0), "Reprint": p.gen > 0,
                               "Due": fmt_time(p.order.due_date)} for p in b.parts])
        st.dataframe(parts, hide_index=True, width="stretch", height=260)

    st.markdown("#### Fill of every plate" + (" (incl. warm-up)" if incl else " (closed after warm-up)"))
    if not shown:
        st.info("No plates closed after the warm-up.")
    else:
        fills = pd.DataFrame([{"Plate": x.batch_id, "Fill": x.total_area / plate, "Urgent": x.has_urgent,
                               "Parts": x.n_parts} for x in shown])
        fig = go.Figure(go.Bar(x=fills["Plate"], y=fills["Fill"],
                               marker=dict(color=[CHART["urgent"] if u else CHART["normal"] for u in fills["Urgent"]]),
                               customdata=fills[["Parts"]].values,
                               hovertemplate="%{x} · fill %{y:.0%} · %{customdata[0]} parts<extra></extra>"))
        if cfg.BATCH_FILL_RATIO:
            fig.add_hline(y=cfg.BATCH_FILL_RATIO, line=dict(color=CHART["line"], dash="dot"),
                          annotation_text=f"close at {cfg.BATCH_FILL_RATIO:.0%}", annotation_position="top left")
        fig.update_layout(**PLOT_LAYOUT, height=240, margin=dict(l=10, r=10, t=10, b=10), showlegend=False)
        fig.update_yaxes(tickformat=".0%", range=[0, 1.05], gridcolor="rgba(0,0,0,0.07)")
        fig.update_xaxes(showticklabels=len(fills) <= 40)
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        note("Dark = plate with urgent parts. Plates below the line were closed by the max-wait rule (T) or "
             "because the next part did not fit on the plate.")

    if cfg.PART_CATALOG:
        st.markdown("#### Part types × printer model — how many fit on one plate?")
        L = load_layout() or {}
        ptypes = []
        for key in ("sl600", "sl1600", "sl2300"):
            t = (L.get("equipment_types") or {}).get(key)
            if t and t.get("build_mm"):
                bm = t["build_mm"]
                ptypes.append((t.get("short", key) + (" (est.)" if t.get("estimated") else ""), bm["W"], bm["D"],
                               bm["H"], bool(t.get("estimated"))))
        if ptypes:
            ft = M.catalog_fit_table(cfg, ptypes)
            st.dataframe(ft, hide_index=True, width="stretch",
                         column_config={"Share": st.column_config.NumberColumn(format="percent")})
            note(f"One typical part of each type (mid-range width and depth, most likely height), packed in a grid with a "
                 f"{cfg.PLATE_PART_GAP_MM if cfg.PLATE_PART_GAP_MM is not None else 2:g} mm gap. 'too big' = taller or wider "
                 "than the build volume. Build sizes from layout.json: SL-600 official; SL-1600 / SL-2300 estimated. "
                 f"Only the SL-600 is simulated ({cfg.VPP_PRINTER_COUNT} printer(s) in this run); the other models are "
                 "shown for comparison.")

    st.markdown("#### Plate calculator — how many of one part fit on a plate?")
    c = st.columns([1, 1, 1, 2])
    w = c[0].number_input("Part width (mm)", min_value=1.0, max_value=float(side), value=200.0, step=10.0, key="pc_w")
    d = c[1].number_input("Part depth (mm)", min_value=1.0, max_value=float(side), value=150.0, step=10.0, key="pc_d")
    h = c[2].number_input("Part height (mm)", min_value=0.1, value=100.0, step=10.0, key="pc_h")
    cap = M.plate_capacity(cfg, w, d, h)
    with c[3]:
        st.markdown(kpi_tiles([
            ("Fit on plate (grid)", f"{cap['grid']}", f"{cap['gap']:g} mm gap, best rotation", ""),
            ("Model closes plate at", f"{cap['by_rule']}", f"parts (fill ≥ {cfg.BATCH_FILL_RATIO:.0%})" if cfg.BATCH_FILL_RATIO else "", ""),
            ("Build time / plate", num(cap["build_h"], " h", 2), f"{cap['layers']:,} layers", ""),
            ("Time per part", num(cap["per_part_h"] * 60 if cap["per_part_h"] else None, " min", 1),
             f"at {cap['per_plate']} parts / plate", ""),
        ]), unsafe_allow_html=True)
    gap = cap["gap"]
    ww, dd = (w, d) if (int((side - gap) // (w + gap)) * int((side - gap) // (d + gap))) >= \
                       (int((side - gap) // (d + gap)) * int((side - gap) // (w + gap))) else (d, w)
    nc, nr = max(0, int((side - gap) // (ww + gap))), max(0, int((side - gap) // (dd + gap)))
    components.html(f"<div style='background:#FFFFFF'>{grid_svg(side, ww, dd, nc, nr, cap['per_plate'], size=320, gap=gap)}</div>",
                    height=340)
    note("Drawn: the number of parts the model would put on one plate (the smaller of grid fit and the close rule). "
         + ("Printing time = setup + layers (set by the tallest part) × recoat + laser scan of every part's area, so more parts "
            "make the plate take longer; only the setup and recoat time is shared, which lowers the time per part a little."
            if res.cfg.VPP_BUILD_TIME_MODE == "scan" else
            "Printing time depends only on the tallest part, so filling the plate lowers the time per part."))


# ------------------------------------------------------------------ 메뉴 연결
if st.session_state.get("_console_logged") != params:   # 실행 기록 (콘솔 실행 조건이 바뀌었을 때만 한 줄 추가)
    record_run(params)                                   # [v0.8.4] Compare 의 What-if 실행이 끼어도 콘솔 실행을 다시 넣지 않음
    st.session_state["_console_logged"] = params
{"Status": page_status, "Orders": page_orders, "Schedule": page_schedule, "Equipment": page_equipment,
 "KPIs": page_kpis, "Compare": page_compare, "Run": page_run, "Plates": page_plates}[page]()
