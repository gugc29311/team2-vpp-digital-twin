# -*- coding: utf-8 -*-
"""
VPP Digital Twin 대시보드 초안 [명세서 11절 Dashboard · 13절 Factory Replay].

화면 2종 (사이드바에서 선택)
  고객용 (요약)  : 처리량·납기 준수율·리드타임·주문 단계별 시간 + 3D 공장 Replay
  개발자용 (검증): 자원·설비 대별·작업자 상세, 주문 대기시간 분해, 시간 추이, 장비 상태, 2D/3D Replay(실시간 포함),
                  검증 탭(설정값 <-> 관측값 교차 검증, 위치 연속성, 불변식)
화면 글자는 모두 영어. src 가 주는 한글은 dashboard/i18n.py 에서 번역.
개발자용 그래프 아래에는 '무엇을 · 어떻게 계산 · 어떻게 읽는지' 설명(tip)을 붙인다.

실행 (프로젝트 최상위 폴더에서):
  python -m streamlit run dashboard/app.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import datetime as dt
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from dashboard import data
from dashboard.i18n import STAGE_EN, fmt_time
from dashboard.replay import STATE_COLORS, STATE_LABELS, replay_figure
from dashboard.replay3d import REALTIME_SPEEDS, replay3d_html
from src.analysis.kpi import ORDER_STAGES
from src.analysis.kpi import MACHINE_STATES
from src.logger.state import START_HOUR
from src.resources.resources import worker_ids
from src.experiments.scenarios import LIMITS, preset_rule
from src.scheduler.dispatch import RULES

ASSUMPTION_NOTE = "Results are based on assumed values (not yet confirmed by the company interview)"

QUEUE_SERIES = (("printer_queue_mean", "Printer", "#1e40af"), ("washing_queue_mean", "Washer", "#0d9488"),
                ("uv_queue_mean", "UV curer", "#a16207"))
STAGE_LABELS = [STAGE_EN[key] for key, _ in ORDER_STAGES]


@st.cache_resource(show_spinner="Running simulation...", max_entries=8)
def get_result(scenario, weeks, seed, rule, limits=None, workers=None):
    """같은 설정이면 다시 돌리지 않고 캐시된 SimulationResult 를 쓴다 (Replay·주문 추적용 이벤트 로그 포함)."""
    return data.run(scenario, weeks, seed, rule, limits, workers)


@st.cache_data(show_spinner="Computing KPIs...")
def load(scenario, weeks, seed, rule, limits=None, workers=None):
    return data.summarize(get_result(scenario, weeks, seed, rule, limits, workers))


@st.cache_data(show_spinner="Building replay frames...", max_entries=32)
def load_replay(params, step_min):
    res = get_result(*params)
    return data.replay_states(res, data.replay_times_all(step_min, res.end_time))


@st.cache_data(show_spinner="Building real-time replay frames...", max_entries=16)
def load_replay_window(params, start_h, dur_h):
    res = get_result(*params)
    states = data.replay_states(res, data.replay_times_window(start_h, dur_h, 1, res.end_time))
    return states, data.replay_tracks(res, start_h, min(start_h + dur_h, res.end_time))


def pct(x):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.1%}"


def num(x, unit="", digits=1):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{digits}f}{unit}"


def tip(text):
    """그래프·표 아래 설명 (무엇을 보여주는지 · 계산 방법 · 읽는 법)."""
    st.caption("💡 " + text)


def time_ticks(t_end):
    """x축 눈금: 하루 00:00 (기간이 길면 간격을 넓힘), 라벨은 fmt_time."""
    days = t_end / 24
    step = 12 if days <= 8 else (24 if days <= 15 else 48)
    vals, t = [0.0], 24 - 9.0                         # t=0 = Day 1 09:00 -> 첫 자정 = t 15
    while t <= t_end + 1e-9:
        if (t + 9) % step == 0:
            vals.append(t)
        t += 12
    return vals, [fmt_time(v) for v in vals]


def line_chart(df, cols, title, yfmt=None, height=260):
    fig = go.Figure()
    for col, name, color in cols:
        fig.add_trace(go.Scatter(x=df["day"], y=df[col], name=name, mode="lines+markers",
                                 line=dict(width=2, color=color), marker=dict(size=8)))
    fig.update_layout(title=title, height=height, margin=dict(l=10, r=10, t=40, b=10),
                      hovermode="x unified", showlegend=len(cols) > 1,
                      legend=dict(orientation="h", y=1.02, x=1, xanchor="right", yanchor="bottom"))
    fig.update_xaxes(title="Day", dtick=1, showgrid=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.2)", rangemode="tozero", tickformat=yfmt)
    return fig


def gantt(phases, units, t_end):
    fig = go.Figure()
    for state in MACHINE_STATES:
        d = phases[phases["state"] == state]
        if d.empty:
            continue
        fig.add_trace(go.Bar(
            y=d["unit"], x=d["duration"], base=d["start"], orientation="h",
            name=f"{state} ({STATE_LABELS[state]})", marker=dict(color=STATE_COLORS[state], line=dict(width=0)),
            customdata=d[["start_label", "end_label", "duration"]].to_numpy(),
            hovertemplate=f"<b>%{{y}}</b> · {state} ({STATE_LABELS[state]})<br>"
                          "%{customdata[0]} → %{customdata[1]}<br>%{customdata[2]:.2f}h<extra></extra>",
        ))
    vals, labels = time_ticks(t_end)
    fig.update_layout(barmode="overlay", height=120 + 60 * len(units), bargap=0.35,
                      margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom", traceorder="normal"))
    fig.update_xaxes(tickvals=vals, ticktext=labels, tickangle=-45, range=[0, t_end],
                     gridcolor="rgba(128,128,128,0.2)")
    fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(units)))
    return fig


def stage_chart(stages):
    """주문 단계별 평균 시간 (달력 h) — 단일 계열 가로 막대, 값 직접 표시."""
    means = [float(stages[key].mean()) for key, _ in ORDER_STAGES]
    fig = go.Figure(go.Bar(
        y=STAGE_LABELS, x=means, orientation="h", marker=dict(color="#1e40af", line=dict(width=0)),
        text=[f"{m:.1f}h" for m in means], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x:.2f}h<extra></extra>",
    ))
    fig.update_layout(height=260, margin=dict(l=10, r=40, t=10, b=10), showlegend=False)
    fig.update_xaxes(title="Mean time (calendar h)", gridcolor="rgba(128,128,128,0.2)", rangemode="tozero")
    fig.update_yaxes(categoryorder="array", categoryarray=list(reversed(STAGE_LABELS)))
    return fig


def wip_explainer(k):
    """WIP 계산 방법 (왜 평균인지, 프로그램 내부 값인지 출력 결과인지)."""
    with st.expander("How is WIP calculated?"):
        st.markdown(
            "- **What:** WIP = number of orders inside the system (arrived but not yet packed).\n"
            "- **Source:** computed **inside the program** from each order's arrival and completion time "
            "(`src/analysis/kpi.py`), not from the exported CSV files. The CSV files are produced from the same records.\n"
            "- **Why an average:** WIP changes at every arrival and completion, so one snapshot depends on when you look. "
            "We report the **time-weighted average** (each WIP level is weighted by how long it lasted) "
            "and also the **maximum**.\n"
            f"- **This run:** time-weighted mean **{num(k['wip_mean'], '', 1)}**, max **{num(k.get('wip_max'), '', 0)}**.\n"
            f"- **Cross-check (Little's law, WIP = λ·W):** {num(k.get('wip_little'), '', 1)}. "
            "The two agree within ~10% on runs of 4 weeks or longer; short runs start with an empty factory "
            "and end with unfinished orders, so they differ more (see the Validation tab).\n"
            f"- **With a WIP limit:** WIP above = backlog (received, waiting for a free slot, mean "
            f"{num(k.get('backlog_mean'), '', 1)}) + orders on the floor (released → done, mean "
            f"{num(k.get('wip_floor_mean'), '', 1)}, max {num(k.get('wip_floor_max'), '', 0)}). "
            "Without a limit the backlog is 0.")


def replay3d_section(params, p_weeks, end_time, realtime_allowed):
    """3D 공장 Replay. 개발자용은 실시간(이벤트 기반) 모드 선택 가능."""
    tip("Layout approximated from the LINCSOLUTION factory picture (positions in dashboard/layout.json). "
        "Machine looks are approximations of public photos; SL-1600 / SL-2300 sizes are estimates. "
        "SLA machine state = LED colour; grey see-through = machine not in the model. "
        "Orders with no physical part yet (received, job assignment, batch forming, waiting to print) "
        "are counted top-left as 'Not physical yet'.")
    modes = ["Whole period (fast)", "Real time (1 s = 1 s, move check)"] if realtime_allowed else ["Whole period (fast)"]
    mode3d = st.radio("Replay mode", modes, horizontal=True, key="mode3d",
                      help="Real time: plays the chosen window at real speed. Workers move exactly at their event times; "
                           "AMRs and door shelves are shown. A location change without a move event is flagged as ⚡ teleport"
                      ) if len(modes) > 1 else modes[0]
    tracks = None
    if mode3d.startswith("Whole"):
        step3d = st.select_slider("Time step", options=[15, 30, 60, 120], value=30 if p_weeks == 1 else 60,
                                  format_func=lambda m: f"{m} min", key="step3d",
                                  help="Shorter steps are smoother but need more frames (use 60 min or more for long runs)")
        states3d = load_replay(params, step3d)
        html_kw = {"frame_ms": 400}
    else:
        n_days = int((end_time + START_HOUR) // 24) + 1
        c1, c2, c3 = st.columns(3)
        day3d = c1.number_input("Start day", min_value=1, max_value=n_days, value=min(2, n_days), key="day3d")
        clock3d = c2.time_input("Start time", value=dt.time(10, 0), step=dt.timedelta(minutes=10), key="clock3d")
        dur3d = c3.select_slider("Window length", options=[0.5, 1, 2, 4, 8], value=1, key="dur3d",
                                 format_func=lambda h: f"{int(h * 60)} min" if h < 1 else f"{h:g} h",
                                 help="Longer windows take longer to prepare")
        start_h = (day3d - 1) * 24 + clock3d.hour + clock3d.minute / 60 - START_HOUR
        if not 0 <= start_h < end_time:
            st.warning(f"Start time is outside the simulated period ({fmt_time(0)} – {fmt_time(end_time)}).")
            return
        states3d, tracks = load_replay_window(params, round(start_h, 6), dur3d)
        html_kw = {"frame_ms": 60_000, "speeds": REALTIME_SPEEDS, "tracks": tracks}
        tip(f"From {fmt_time(start_h)}, {len(states3d) - 1} min. Worker positions and machine states follow event times "
            "exactly (order counts per room are sampled every minute). Workers walk empty-handed to a new task and carry "
            "an orange box when transporting. AMRs drive only in the corridor between door shelves (stopping to load / unload). "
            f"Teleports in this window: {len(tracks['jumps'])} (0 is correct).")
    if not states3d:
        st.info("No simulated period to replay.")
        return
    components.html(replay3d_html(states3d, height=760, **html_kw), height=775)
    tip("▶ Play, speed buttons or slider (D1, D2 … = start of that day). Drag = rotate, wheel = zoom, "
        "right-drag (or Shift+drag) = pan, hover a machine / worker / room for details. "
        "Order boxes: navy = in work, orange = waiting.")


MODE_LABELS = {"dedicated": "Dedicated — everyone does only their main skill",
               "cross": "Cross-trained — main skill first, help other skills when idle",
               "pooled": "Pooled — no fixed roles: the next task goes to the nearest free worker who has the skill"}
DEFAULT_ROOM = "(main skill room)"


def default_roster():
    """parameters.py 기본값 -> 사이드바 사람 명단 (한 줄 = 한 사람)."""
    d_counts, _, _, d_homes, d_ov, _ = DEFAULT_WORKERS
    over = {w: (h, sp, sk) for w, h, sp, sk in d_ov}
    rows = []
    for (role, _, label), n in zip(data.WORKER_ROLES, d_counts):
        for w in worker_ids(role, n):
            h, sp, sk = over.get(w, (None, 1.0, ()))
            row = {"Main skill": label}
            row.update({col: (r == role or r in sk) for r, col in data.SKILL_COLUMNS})
            row.update({"Speed ×": float(sp), "Start room": h or DEFAULT_ROOM})
            rows.append(row)
    return rows


def worker_inputs():
    """
    사이드바 Workers.
      - 배치 방식: Dedicated / Cross-trained / Pooled
      - 사람 명단 표: 한 줄 = 한 사람 (줄 추가·삭제 = 인원 변경), 주 기술 · 할 수 있는 일 · 속도 배율 · 시작 방
    반환 = data.workers_key 형식 튜플 (캐시 키). 입력이 잘못되면 None (Run 비활성).
    """
    d_counts, d_walk, d_carry, d_homes, d_ov, d_mode = DEFAULT_WORKERS
    modes = list(MODE_LABELS)
    mode = st.radio("How work is assigned", modes, index=modes.index(d_mode), key="wk_mode",
                    format_func=lambda m: MODE_LABELS[m].split(" — ")[0],
                    help="\n\n".join(MODE_LABELS.values()))
    st.caption(MODE_LABELS[mode])
    walk = st.number_input("Walking speed (m/s)", min_value=0.3, max_value=2.0, value=float(d_walk), step=0.1,
                           format="%.2f", key="wk_walk", help="Empty-handed walking speed of a standard worker")
    carry = st.number_input("Carrying speed (m/s)", min_value=0.3, max_value=2.0, value=float(d_carry), step=0.1,
                            format="%.2f", key="wk_carry", help="Walking speed while carrying parts")
    st.caption("Team list — one row per person. Add / delete rows to change the headcount. Tick every task a person "
               "can do (the main skill is always included). Speed × 1.0 = standard, 0.8 = 20 % slower.")
    labels = [label for _, _, label in data.WORKER_ROLES]
    cols = {"Main skill": st.column_config.SelectboxColumn(options=labels, required=True, default=labels[1],
                                                           help="Gives the worker ID (JA / PP / QI / PK) and, "
                                                                "in Dedicated / Cross-trained mode, the own role")}
    cols.update({col: st.column_config.CheckboxColumn(default=False) for _, col in data.SKILL_COLUMNS})
    cols["Speed ×"] = st.column_config.NumberColumn(min_value=0.3, max_value=2.0, step=0.05, format="%.2f", default=1.0)
    cols["Start room"] = st.column_config.SelectboxColumn(options=[DEFAULT_ROOM] + list(data.WORKER_ROOMS),
                                                          default=DEFAULT_ROOM)
    roster = st.data_editor(pd.DataFrame(default_roster()), key="wk_roster", num_rows="dynamic", hide_index=True,
                            width="stretch", column_config=cols)

    role_by_label = {label: role for role, _, label in data.WORKER_ROLES}
    home_of = {role: h for (role, _, _), h in zip(data.WORKER_ROLES, d_homes)}
    people = {role: [] for role, _, _ in data.WORKER_ROLES}            # 주 기술별 사람 (명단 순서)
    for r in roster.to_dict("records"):
        main = role_by_label.get(r.get("Main skill"))
        if main is None:
            continue                                                    # 비어 있는 새 줄
        skills = tuple(role for role, col in data.SKILL_COLUMNS if r.get(col) is True and role != main)
        sp = r.get("Speed ×")
        sp = 1.0 if sp is None or (isinstance(sp, float) and math.isnan(sp)) else float(sp)
        room = r.get("Start room")
        room = room if room in data.WORKER_ROOMS and room != home_of[main] else None
        people[main].append((room, sp, skills))
    counts, ov = [], []
    for role, _, _ in data.WORKER_ROLES:
        counts.append(len(people[role]))
        for w, (room, sp, skills) in zip(worker_ids(role, len(people[role])), people[role]):
            if mode == "dedicated":
                skills = ()                                             # Dedicated: 다른 기술은 쓰지 않음
            if room or sp != 1.0 or skills:
                ov.append((w, room, sp, skills))
    workers = (tuple(counts), float(walk), float(carry), tuple(d_homes), tuple(sorted(ov)), mode)

    # 입력 검사: 꼭 필요한 일(작업 배정·후공정·검사)마다 맡을 사람이 있어야 함
    can = {role: n > 0 for (role, _, _), n in zip(data.WORKER_ROLES, counts)}
    if mode == "pooled":
        for _, _, _, skills in ov:
            for s_ in skills:
                can[s_] = True
    missing = [label for role, _, label in data.WORKER_ROLES[:3] if not can[role]]
    total = sum(counts)
    ids = ", ".join(f"{p}×{n}" for p, n in zip(("JA", "PP", "QI", "PK", "MT"), counts) if n)
    st.caption(f"Team: **{total} people** ({ids or 'none'})"
               + (" · packing is done by inspectors (no one can pack)" if not (can["packers"]) else ""))
    if missing:
        need = ("someone who can do" if mode == "pooled" else "at least one person whose main skill is")
        st.error(f"Add {need}: {', '.join(missing)}.")
        return None
    extra = any(r.get(col) is True and role_by_label.get(r.get("Main skill")) not in (None, role)
                for r in roster.to_dict("records") for role, col in data.SKILL_COLUMNS)
    if mode == "dedicated" and extra:
        st.caption("Extra skills are ignored in Dedicated mode — choose Cross-trained or Pooled to use them.")
    return workers


def workers_text(w):
    """캡션용 작업자 설정 요약 (예: 'Pooled · 7 people (JA 3 · PP 3 · QI 1) · walk 1 / carry 0.8 m/s · PP2 ×0.8')."""
    counts, walk, carry, _, ov, mode = w
    short = ("JA", "PP", "QI", "PK", "MT")
    role_short = {role: p for (role, _, _), p in zip(data.WORKER_ROLES, short)}
    text = (f"{MODE_LABELS[mode].split(' — ')[0]} · {sum(counts)} people ("
            + " · ".join(f"{p} {n}" for p, n in zip(short, counts) if n) + f") · walk {walk:g} / carry {carry:g} m/s")
    custom = [wid + (f" ×{sp:g}" if sp != 1.0 else "") + (f" @{h}" if h else "")
              + "".join(f" +{role_short.get(r, r)}" for r in sk) for wid, h, sp, sk in ov]
    return text + (" · " + ", ".join(custom) if custom else "")


# ------------------------------------------------------------------ 화면
st.set_page_config(page_title="VPP Digital Twin Dashboard", layout="wide")
st.warning(f"⚠️ {ASSUMPTION_NOTE}")
st.title("VPP Digital Twin Dashboard")

DEFAULT_LIMITS = data.default_limits()
DEFAULT_WORKERS = data.default_workers()
# (설정 키, 화면 이름, 최소값, 처음 켰을 때 값, 설명) — 처음 값 = With Limits 값 (src/experiments/scenarios.py LIMITS)
LIMIT_INPUTS = (
    ("SPARE_BUILD_PLATFORMS", "Spare build platforms", 0, LIMITS["SPARE_BUILD_PLATFORMS"],
     "Empty platforms besides the one on each printer. A finished platform is free again only after part removal; "
     "with no empty platform the printer stays Blocked."),
    ("WIP_LIMIT", "WIP limit (orders on the floor)", 1, LIMITS["WIP_LIMIT"],
     "CONWIP: an order needs a free slot to start job assignment; it waits at reception (not rejected) otherwise."),
    ("WASH_BUFFER_PARTS", "Washer shelf (parts)", 1, LIMITS["WASH_BUFFER_PARTS"],
     "Parts may leave the build platform only if the shelf in front of the washer has room."),
    ("UV_BUFFER_PARTS", "UV shelf (parts)", 1, LIMITS["UV_BUFFER_PARTS"],
     "A batch starts washing only if the shelf in front of the UV curer has room."),
)
rules = list(RULES)
with st.sidebar:
    view = st.radio("View", ["Customer (summary)", "Developer (validation)"], key="view",
                    help="Customer = headline KPIs; Developer = per-machine / per-worker details and logic checks")
    DEV = view.startswith("Developer")
    st.header("Run settings")
    scenario = st.selectbox("Scenario", data.SCENARIO_OPTIONS,
                            help="Presets: Rush Order = Normal arrival rate + 30% urgent orders (assumed); "
                                 "With Limits = Normal + suggested queue / buffer limits (assumed); "
                                 "Recommended = Normal + urgent-first dispatch; "
                                 "Cross Help = Normal + job-assignment / QC staff help post-processing (assumed, for comparison)")
    weeks = st.slider("Period (weeks)", 1, 4, 1, help="Runs N weeks with no warm-up (KPIs include the empty start)")
    seed = st.number_input("Random seed", min_value=0, value=42, step=1,
                           help="Same seed = identical result. Change it to see how much results vary.")
    rule = st.selectbox("Printer dispatch rule", rules, index=rules.index(preset_rule(scenario)),
                        key=f"rule_{''.join(ch for ch in scenario if ch.isalnum())}",   # key per scenario -> preset rule on change
                        help="Recommended starts with URGENT_FIRST; other scenarios start with config/parameters.py")
    with st.expander("Queue / buffer limits"):
        st.caption("Unticked = no limit (unlimited queue). Defaults come from config/parameters.py; "
                   "the 'With Limits' scenario starts with the suggested values ticked.")
        sc_limits, sc_tag = data.scenario_limits(scenario), "".join(ch for ch in scenario if ch.isalnum())
        limits = []
        for key, label, low, start, hint in LIMIT_INPUTS:
            d = sc_limits[data.LIMIT_KEYS.index(key)]
            on = st.checkbox(label, value=d is not None, key=f"lim_on_{key}_{sc_tag}", help=hint)   # key per scenario -> defaults reset on change
            v = st.number_input(f"{label} value", min_value=low, value=int(d if d is not None else start), step=1,
                                key=f"lim_v_{key}_{sc_tag}", label_visibility="collapsed", disabled=not on)
            limits.append(int(v) if on else None)
        limits = tuple(limits)
    with st.expander("Workers (team · skills · speed · start room)", expanded=False):
        workers = worker_inputs()
    if st.button("Run", type="primary", width="stretch", disabled=workers is None,
                 help="Fix the Workers settings first" if workers is None else None):
        st.session_state["params"] = (scenario, int(weeks), int(seed), rule, limits, workers)

params = st.session_state.get("params")
if params is not None and len(params) == 4:                  # 예전 세션 (상한 도입 전)
    params = (*params, DEFAULT_LIMITS)
if params is not None and len(params) == 5:                  # 예전 세션 (작업자 설정 도입 전)
    params = (*params, DEFAULT_WORKERS)
if params is not None and len(params[5]) != len(DEFAULT_WORKERS):  # 예전 세션 (배치 방식 도입 전)
    params = (*params[:5], DEFAULT_WORKERS)
if params is None:
    st.info("Choose settings in the left sidebar and press [Run].")
    st.stop()

s = load(*params)
k = s["kpis"]
p_scenario, p_weeks, p_seed, p_rule, p_limits, p_workers = params
lim_text = ", ".join(f"{lbl} {v}" for (key, lbl, *_), v in zip(LIMIT_INPUTS, p_limits) if v is not None) or "none"
st.caption(f"Scenario **{p_scenario}** · period **{p_weeks} wk** · seed **{p_seed}** · dispatch rule **{p_rule}** · "
           f"arrival rate λ {s['arrival_rate']:.1f} orders/wk · {s['n_orders']} orders · {s['n_batches']} batches · "
           f"end {fmt_time(s['end_time'])} · queue limits: {lim_text} · workers: {workers_text(p_workers)}")
if params != (scenario, int(weeks), int(seed), rule, limits, workers):
    st.caption("Sidebar settings changed — press [Run] to apply them.")

# ------------------------------------------------------------------ 고객용 (요약)
if not DEV:
    tab_sum, tab_3d = st.tabs(["Summary", "3D Factory Replay"])
    with tab_sum:
        c = st.columns(4)
        c[0].metric("Throughput per week", num(k["throughput_per_week"], " orders"), help="Orders completed per week")
        c[1].metric("On-time rate", pct(k["on_time_all"]),
                    help="Share of orders finished by the due date (open orders past their due date count as late)")
        c[2].metric("Mean lead time", num(k["lead_work_h_mean"] / 8 if k["lead_work_h_mean"] == k["lead_work_h_mean"]
                                          else float("nan"), " working days", 1),
                    help="Order received → packed, in 8-hour working days")
        c[3].metric("Orders in progress (WIP, time-avg)", num(k["wip_mean"], "", 0),
                    help="Time-weighted average number of orders inside the factory (see 'How is WIP calculated?')")
        c = st.columns(4)
        c[0].metric("On-time rate (normal)", pct(k["on_time_normal"]))
        c[1].metric("On-time rate (urgent)", pct(k["on_time_urgent"]))
        c[2].metric("Wait before production", num(k["stage_pre_print_h_mean"], " h"),
                    help="Received → print start (job assignment + build-plate filling + printer queue), calendar time")
        c[3].metric("Production start → delivery", num(k["stage_after_start_h_mean"], " h"),
                    help="Print start → packed (printing + post-processing + inspection / packing, incl. nights and weekends)")
        wip_explainer(k)
        if not s["stages"].empty:
            st.subheader("Where do orders spend their time? (mean per stage)")
            st.plotly_chart(stage_chart(s["stages"]), width="stretch", config={"displayModeBar": False})
            tip("Average calendar hours per stage for completed orders. Post-processing (wash, UV, finishing) runs only in "
                "working hours, so parts that finish printing in the evening wait until the next morning.")
        if not s["daily"].empty:
            st.plotly_chart(line_chart(s["daily"], [("throughput", "Throughput", "#1e40af")], "Orders completed per day"),
                            width="stretch")
            tip("Orders packed on each calendar day. Saturdays and Sundays are low: the model works Mon–Fri, "
                "and only printing runs unattended.")
    with tab_3d:
        replay3d_section(params, p_weeks, s["end_time"], realtime_allowed=False)
    st.stop()

# ------------------------------------------------------------------ 개발자용 (검증)
(tab_kpi, tab_units, tab_stage, tab_trend, tab_machine, tab_replay, tab_replay3d, tab_check) = st.tabs(
    ["KPI details", "Machines & workers", "Order wait breakdown", "Trends", "Machine state timeline", "2D Factory Replay",
     "3D Factory Replay", "Validation"])

# ------------------------------------------------------------------ 1. KPI 요약
with tab_kpi:
    c = st.columns(4)
    c[0].metric("Throughput", num(k["throughput_per_week"], " orders/wk"))
    c[1].metric("Printer load ρ", pct(k["printer_rho"]),
                help="Weekly printing hours / effective printer capacity (definition B)")
    c[1].caption(f"vs effective capacity {s['printer_capacity_h']:.1f} h/wk")
    c[2].metric("WIP (time-avg)", num(k["wip_mean"]), help=f"Max WIP {num(k.get('wip_max'), '', 0)}")
    c[3].metric("Reprint share", pct(k["rework_share_printed"]), help="Share of printed parts that are reprints")

    c = st.columns(4)
    c[0].metric("Lead time (working h)", num(k["lead_work_h_mean"], " h", 2), help="Arrival → completion, working-hour average")
    c[1].metric("Lead time (calendar h)", num(k["lead_calendar_h_mean"], " h", 2), help="Arrival → completion, calendar-hour average")
    c[2].metric("On-time rate (normal)", pct(k["on_time_normal"]))
    c[3].metric("On-time rate (urgent)", pct(k["on_time_urgent"]))
    wip_explainer(k)

    st.subheader("Utilization and mean wait per resource")
    bn_name, bn_val = s["bottleneck"]
    if bn_name:
        bn_label = data.RESOURCE_LABELS.get(bn_name, bn_name)
        basis = "load ρ" if bn_name == "vpp_printers" else "utilization"
        st.error(f"🔺 Bottleneck: **{bn_label}** — {basis} {bn_val:.1%}")

    res_df = s["resources"]

    def _highlight(row):
        on = row["resource"] == bn_name
        return ["background-color: rgba(220,38,38,0.15); font-weight: bold" if on else ""] * len(row)

    st.dataframe(
        res_df.style.apply(_highlight, axis=1).format(
            {"Utilization": "{:.1%}", "Bottleneck metric": "{:.1%}", "Mean wait (h)": "{:.2f}", "Mean queue": "{:.2f}"},
            na_rep="-"),
        hide_index=True, width="stretch", column_order=[c for c in res_df.columns if c != "resource"])
    tip("Bottleneck metric: load ρ for printers (vs effective capacity), utilization for everything else. "
        "Zones: <50% Safe · 50–70% Caution · ≥70% Critical (Hopp & Spearman). "
        "Printer utilization uses calendar time (unattended printing); other resources use working hours. "
        "Mean queue = time-weighted average number of batches / loads / requests waiting.")
    st.caption("Per-unit and per-worker values are in the 'Machines & workers' tab.")

    st.subheader("Queue / buffer limits")
    if all(v is None for v in p_limits):
        st.caption("No limits set — every queue is unlimited. Set them under 'Queue / buffer limits' in the sidebar.")
    c = st.columns(5)
    c[0].metric("Backlog (mean)", num(k.get("backlog_mean"), "", 1),
                help="Orders received but waiting for a WIP slot (only with a WIP limit)")
    c[1].metric("Orders on floor (max)", num(k.get("wip_floor_max"), "", 0),
                help=f"Released → completed. WIP limit: {p_limits[1] if p_limits[1] is not None else 'none'}")
    c[2].metric("Printer Blocked", num(k.get("printer_blocked_h_per_week"), " h/wk", 1),
                help="Hours per week (all printers) a finished printer waited for an empty build platform")
    c[3].metric("Washer shelf full", num(k.get("wash_buffer_full_per_week"), " /wk", 1),
                help=f"Batches that had to wait for washer-shelf room (mean wait {num(k.get('wash_buffer_wait_h_mean'), ' h', 2)})")
    c[4].metric("UV shelf full", num(k.get("uv_buffer_full_per_week"), " /wk", 1),
                help=f"Batches that had to wait for UV-shelf room (mean wait {num(k.get('uv_buffer_wait_h_mean'), ' h', 2)})")
    tip("A limit is doing its job when these numbers are above 0 while throughput and lead time stay close to the "
        "unlimited run. Printer Blocked is mostly overnight: a print that ends at night keeps its platform until "
        "part removal next morning, and printers are only loaded in working hours anyway.")
    sens = os.path.join(ROOT, "outputs", "queue_limits.csv")
    if os.path.exists(sens):
        with st.expander("How were the suggested limit values chosen? (sensitivity study)"):
            import pandas as pd
            df = pd.read_csv(sens)
            st.dataframe(df, hide_index=True, width="stretch")
            tip("Each row = one limit value (others as in config/parameters.py), mean of 10 runs × 40 weeks with the "
                "same seeds. Suggested = the tightest value that keeps lead time within +2% and on-time rate within "
                "-1 %p of 'none' in both Normal and Stress. Re-run with `python -m src.experiments.queue_limits`.")

# ------------------------------------------------------------------ 2. 시간 추이
with tab_trend:
    daily = s["daily"]
    if daily.empty:
        st.info("No daily data.")
    else:
        a, b = st.columns(2)
        a.plotly_chart(line_chart(daily, [("throughput", "Throughput", "#1e40af")], "Daily throughput (orders completed)"),
                       width="stretch")
        with a:
            tip("Orders packed per calendar day. Day 1 starts with an empty factory, so it is lower. "
                "A sudden drop usually means a machine failure or a weekend — check the Machine state timeline.")
        b.plotly_chart(line_chart(daily, [("wip_mean", "WIP", "#1e40af")], "Daily mean WIP (orders in the system)"),
                       width="stretch")
        with b:
            tip("Time-weighted average WIP within each day. Rising WIP with flat throughput means work is piling up "
                "somewhere — compare with the queue chart below.")
        a, b = st.columns(2)
        a.plotly_chart(line_chart(daily, QUEUE_SERIES, "Daily mean queue length (batches / loads)"),
                       width="stretch")
        with a:
            tip("Average number of printer batches and washer / UV loads waiting each day (time-weighted). "
                "The line that grows is where the bottleneck is.")
        b.plotly_chart(line_chart(daily, [("printer_util", "Printer utilization", "#1e40af")],
                                  "Daily printer utilization (calendar time)", yfmt=".0%"),
                       width="stretch")
        with b:
            tip("Printing hours ÷ (printers × 24 h) per day. Dips usually come from failures, maintenance "
                "or empty build plates waiting for orders.")
        with st.expander("Daily table"):
            st.dataframe(daily, hide_index=True, width="stretch")
        sudden = s["sudden"]
        with st.expander(f"Sudden changes -> check the event log ({len(sudden)} found)", expanded=len(sudden) > 0):
            if sudden.empty:
                st.caption("No day-to-day jump above the thresholds (run 3+ weeks to see more days).")
            else:
                st.dataframe(sudden, hide_index=True, width="stretch")
            tip("A change between working days is flagged when it is both large in absolute terms and above 25-50% (Day 1 -> 2 is "
                "skipped: the factory starts empty; weekends are skipped, Monday is compared with Friday). 'Check first' lists clues from the log: working hours, Down / Maintenance / Blocked "
                "hours, arrivals and batches started. It does not prove the cause - confirm in the event log below.")
            res_log = get_result(*params)
            day = st.selectbox("Day to inspect", daily["day"].tolist(),
                               index=(int(sudden["Day"].iloc[0]) - 1) if not sudden.empty else 0, key="log_day")
            groups = st.multiselect("Event types", list(data.LOG_GROUPS), default=["Machines (state changes, failures)", "Batches"],
                                    key="log_groups")
            log_df, n_log = data.log_window(res_log, day, tuple(g for k in groups for g in data.LOG_GROUPS[k]))
            st.caption(f"Day {day}: {n_log} events" + (f" (first {len(log_df)} shown)" if n_log > len(log_df) else ""))
            st.dataframe(log_df, hide_index=True, width="stretch")
            tip("Raw event log for that day (the same rows as outputs/event_log.csv). Look for Down / Maintenance starts, "
                "empty printers waiting for batches, or a burst of arrivals around the time the graph jumps.")

# ------------------------------------------------------------------ 3. 장비 상태 타임라인
with tab_machine:
    st.plotly_chart(gantt(s["phases"], s["units"], s["end_time"]), width="stretch")
    tip("One row per machine; colour = state over time (from the event log). Waiting also covers washer / UV jobs "
        "paused outside working hours. Drag to zoom, double-click to reset.")
    st.subheader("Hours in each state per unit")
    st.dataframe(s["state_hours"].rename(columns={k: f"{k} ({v})" for k, v in STATE_LABELS.items()}).style.format("{:.1f}"),
                 width="stretch")
    tip("Sum of the bars above. Each row adds up to the run length.")

# ------------------------------------------------------------------ 4. 2D 공장 Replay [명세서 13절]
with tab_replay:
    tip("Room positions here are a simple schematic — the model only knows process → room names. "
        "The 3D tab uses the factory picture layout.")
    # 날짜를 따로 고르지 않고 시뮬레이션 전체 기간(Day 1 09:00 ~ 종료)을 한 번에 연속 재생
    b, c = st.columns([2, 1])
    step_min = b.select_slider("Time step", options=[15, 30, 60, 120], value=30 if p_weeks == 1 else 60,
                               format_func=lambda m: f"{m} min",
                               help="Shorter steps are smoother but need more frames (use 60 min or more for long runs)")
    speed = c.select_slider("Playback speed", options=["Slow", "Normal", "Fast", "Very fast"], value="Normal")
    n_frames = int(s["end_time"] * 60 / step_min) + 1
    st.caption(f"Whole period {fmt_time(0)} – {fmt_time(s['end_time'])} · {n_frames} frames")
    if n_frames > 1000:
        st.warning("Many frames — the view may be slow. Try a longer time step.")
    states = load_replay(params, step_min)
    if not states:
        st.info("No simulated period to replay.")
    else:
        frame_ms = {"Slow": 800, "Normal": 400, "Fast": 150, "Very fast": 60}[speed]
        st.plotly_chart(replay_figure(states, frame_ms), width="stretch", config={"displayModeBar": False})
        tip("▶ Play or use the slider (D1, D2 … = start of that day). Hover a room for order counts per process and "
            "order IDs; hover a machine or worker for its state and task. "
            "Working hours 09:00–12:00 · 13:00–18:00 (washer / UV wait outside these hours).")

    with st.expander("Order trace (all events of one order)"):
        oid = st.text_input("Order ID", placeholder="e.g. R000021").strip()
        if oid:
            try:
                st.dataframe(data.order_trace_table(get_result(*params), oid), hide_index=True, width="stretch")
            except ValueError as e:
                st.warning(str(e))
        tip("Every event-log row for this order, in time order — use it to check a sudden change in a graph.")

with tab_replay3d:
    replay3d_section(params, p_weeks, s["end_time"], realtime_allowed=True)

# ------------------------------------------------------------------ 설비·작업자 상세 (대별)
with tab_units:
    st.subheader("Per-unit utilization, output and state hours")
    ut = s["unit_table"]
    st.dataframe(ut.style.format({"Utilization (Running+Setup)": "{:.1%}", "Parts/week": "{:.1f}",
                                  **{f"{x} (h)": "{:.1f}" for x in MACHINE_STATES}}),
                 hide_index=True, width="stretch")
    tip("Utilization = (Running + Setup) ÷ available time (calendar time for unattended printers, working hours for "
        "washer / UV). The resource table in 'KPI details' counts the whole load → unload span for washer / UV "
        "(incl. waiting for a worker to unload), so it is higher. Very different output between identical units "
        "points to the assignment logic.")
    if not s["amr_table"].empty:
        st.subheader("AMRs (transport robots)")
        st.dataframe(s["amr_table"].style.format({"Driving time (h)": "{:.2f}", "Driving share (calendar)": "{:.1%}"}),
                     hide_index=True, width="stretch")
        tip(f"Mean AMR call wait {num(k.get('amr_wait_h_mean', float('nan')) * 60, ' min', 2)}. "
            "Driving = empty moves + loading, driving and unloading. People only carry parts between "
            "their workstation and the door shelf.")
    st.subheader("Utilization per worker")
    st.dataframe(s["workers"].style.format({"Utilization": "{:.1%}", "Hours outside main skill": "{:.1f}"}),
                 hide_index=True, width="stretch")
    tip("Busy working hours ÷ working hours in the period, per person (src/analysis/kpi.py worker_utilization). "
        "'Outside main skill' = tasks this person did with one of the other skills ticked in the team list "
        "(Cross-trained: only when idle; Pooled: whenever the person was the nearest free skilled worker). "
        "Role utilization in the resource table groups people by main skill.")
    if not s["help"].empty:
        st.subheader("Tasks done by workers from another main skill")
        st.dataframe(s["help"], hide_index=True, width="stretch")
        tip("How flexible staffing was used: per task type, how many jobs went to people whose main skill is "
            "different. Once a worker starts a job they finish it (no pre-emption).")

# ------------------------------------------------------------------ 주문 대기시간 분해
with tab_stage:
    sd = s["stages"]
    if sd.empty:
        st.info("No completed orders.")
    else:
        c = st.columns(3)
        c[0].metric("Wait before production (mean)", num(sd["pre_print"].mean(), " h", 2), help="Received → print start")
        c[1].metric("Production start → delivery (mean)", num(sd["after_start"].mean(), " h", 2), help="Print start → packed")
        c[2].metric("Lead time (mean)", num(sd["lead"].mean(), " h", 2), help="Sum of the two = calendar lead time")
        st.plotly_chart(stage_chart(sd), width="stretch", config={"displayModeBar": False})
        tip("Calendar hours per stage, averaged over completed orders. The longest bar is where orders wait most.")
        summary = sd[[key for key, _ in ORDER_STAGES] + ["pre_print", "after_start", "lead"]].describe(
            percentiles=[0.5, 0.95]).T[["mean", "50%", "95%", "max"]]
        summary.index = STAGE_LABELS + ["Wait before production", "Production start → delivery", "Lead time"]
        st.dataframe(summary.rename(columns={"mean": "Mean", "50%": "Median", "95%": "95th pct", "max": "Max"})
                     .style.format("{:.2f}"), width="stretch")
        tip("Calendar hours. For multi-part orders the latest first-print part is used; reprint time is counted in "
            "'Post-processing → packed'.")
        with st.expander("Per-order table"):
            st.dataframe(sd, hide_index=True, width="stretch")

# ------------------------------------------------------------------ 검증
with tab_check:
    ck = s["checks"]
    n_bad = int((ck["Verdict"] == "Check").sum())
    if n_bad:
        st.error(f"{n_bad} item(s) to check — review the logic or the sample size (period).")
    else:
        st.success("All observed values are within the allowed range of the settings.")
    st.subheader("Settings ↔ observed values cross-check")

    def _verdict(row):
        color = {"OK": "", "Info": "color: #475569", "Check": "background-color: rgba(220,38,38,0.15)"}[row["Verdict"]]
        return [color] * len(row)

    st.dataframe(ck.style.apply(_verdict, axis=1), hide_index=True, width="stretch")
    tip("Rates and counts pass within ±3σ; mean task times within ±3σ/√n. Short runs can miss by chance — re-check "
        "with 4 weeks. Change the defect rate, failures or staffing and this table shows whether the change reached the result.")

    st.subheader("Location continuity (teleports)")
    c = st.columns(2)
    c[0].metric("Part teleports", f"{len(s['order_jumps'])}",
                help="Times a physical part appeared somewhere else without a move — must be 0")
    wj = s["worker_jumps"]
    c[1].metric("Worker teleports", f"{len(wj)}",
                help="Times a worker started a task elsewhere without walking — must be 0 with the distance move model")
    if s["order_jumps"]:
        st.dataframe(s["order_jumps"], width="stretch")
    if not wj.empty:
        st.caption("With MOVE_TIME_MODE='fixed' (old mode) empty-handed walks are not modelled, so counts appear here. "
                   "Most frequent routes:")
        top = wj.groupby(["worker", "from", "to"]).size().reset_index(name="count").sort_values("count", ascending=False)
        st.dataframe(top.head(15), hide_index=True, width="stretch")
