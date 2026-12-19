# -*- coding: utf-8 -*-
"""
MES 콘솔 화면용 HTML 조각 (dashboard/mes_app.py 에서 components.html / st.markdown 으로 띄움).

  console_html(...)   현황 화면: 왼쪽 KPI · 공정 흐름, 가운데 3D / 2D 평면도, 오른쪽 알람(조치 필요) · 납기 임박 · 이벤트,
                      아래 설비 상태 줄 + 재생 버튼 + 타임라인(알람 시작 시각 표시). 모든 패널이 같은 재생 시각을 따름.
                      views(mes_data.views_payload)를 주면 3D 위 Orders · Schedule · Equipment · Plates 창이 생김
                      [v0.8.1] Plates 창 = 판 목록 + 판 3D · 층 슬라이더 · 층 단면, 주문 상세 = 부품 3D,
                      3D 공장 프린터 출력실에 지금 판 보내기(pushBuilds). 3D 그리기는 3D 페이지의 makePartViewer 를 씀
  topbar_html(...)    맨 위 띠 (브랜드 · 실행 조건 칸(이름 / 값) · 가정값 표시 · 종료 시각)
  plate_svg(...)      빌드 플레이트 배치 그림
  route_html(...)     주문 1건의 공정 진행 단계
  MES_CSS             Streamlit 화면 전체 스타일

색 규칙 (v0.8.0, Going Gray): 정상 상태는 회색 농도로만 (가동 = 진회색, 대기 = 연회색), 색은 조치가 필요한 이상에만
(고장 빨강, Blocked · 작업자 필요 · 대기 많음 주황, 점검 파랑). 청록은 선택된 메뉴 · 버튼에만 쓴다. 화면 글자는 영어.
기존 replay3d.py 는 palette 인자로 색만 바꿔 쓴다 (app.py 는 기존 색 그대로).
"""
import base64
import functools
import html
import json
from pathlib import Path

from dashboard.mes_data import DUE_SOON_WORK_H, ON_TIME_GOOD, ON_TIME_WARN, QUEUE_ALERT
from dashboard import replay3d_gl
from dashboard.replay3d import DEFAULT_SPEEDS, _U, equipment_payload, load_layout, replay3d_html, site_payload

FONT_PATH = Path(__file__).with_name("assets") / "fonts" / "Inter-latin-wght.woff2"   # [v0.8.0] 화면 글꼴 (OFL)

# ------------------------------------------------------------------ 색 (Going Gray)
INK, INK2, MUTED, LINE, BG, SOFT = "#1F2328", "#3D434B", "#5F6670", "#DDE1E5", "#EEF0F2", "#F7F8F9"
BRAND, BRAND_DARK = "#137A79", "#0E5E5D"                      # 선택 · 버튼만
RUN, SETUP, WAIT, IDLE = "#5A6270", "#8A929C", "#B9BFC6", "#E3E6EA"
DOWN, ALERT, ALERT_INK, PM = "#C62828", "#F2A900", "#8A5200", "#3B6FD8"
DOWN_BG, ALERT_BG, PM_BG = "#FBE9E9", "#FFF3D6", "#E8EEFB"

# 장비 상태 색 (칩 · 간트 · 2D 평면도). 글자색은 MES_STATE_INK
MES_STATE_COLORS = {"Running": RUN, "Setup": SETUP, "Idle": IDLE, "Waiting": WAIT,
                    "Blocked": ALERT, "Down": DOWN, "Maintenance": PM}
MES_STATE_INK = {"Running": "#FFFFFF", "Setup": "#FFFFFF", "Idle": INK2, "Waiting": INK,
                 "Blocked": INK, "Down": "#FFFFFF", "Maintenance": "#FFFFFF"}
# 이벤트 피드 점 색 (mes_data._feed_text 분류)
FEED_COLORS = {"urgent": INK, "done": WAIT, "late": DOWN, "fail": ALERT, "plan": WAIT, "print": RUN,
               "down": DOWN, "pm": PM}
# 그래프 공통 색
CHART = {"work": RUN, "wait": WAIT, "move": "#D5D9DE", "main": RUN, "second": INK, "urgent": INK, "normal": WAIT,
         "rework": ALERT, "line": MUTED}

# 3D Replay (replay3d.py palette) — LED · 다른 설비 상자 · 바닥 · 작업자 셔츠 · 주문 상자
PALETTE_3D = {
    "led": {"Running": RUN, "Setup": SETUP, "Idle": "#DCE0E4", "Waiting": "#DCE0E4", "Down": DOWN,
            "Maintenance": PM, "Blocked": ALERT},
    "ledGlow": {"Down": "rgba(198,40,40,.95)", "Maintenance": "rgba(59,111,216,.85)", "Blocked": "rgba(242,169,0,.9)"},
    "states": MES_STATE_COLORS,
    "floor": "#E4E7EB", "floorLine": "rgba(90,98,112,.45)",
    # [v0.9.1] soft per-room floor tints (zone label colours stay grey; machine state colours unchanged)
    "roomTint": {"Print Room": "#D3E6EA", "Wash Room": "#D9E4F4", "UV Room": "#E4DAF1", "Post-processing Room": "#F2E7CF",
                 "Inspection Room": "#DAEAD5", "Packing Room": "#F3DED4"},
    "workerBusy": RUN, "orderWork": INK2, "orderWait": WAIT,
}

MES_CSS = """
<style>
  __FONT__
  :root { --mes-bg:#F3F4F6; --mes-panel:#FFFFFF; --mes-line:#E5E7EB; --mes-ink:#1F2328; --mes-muted:#6B7280;
          --mes-brand:#137A79; --mes-brand-dark:#0E5E5D; --mes-down:#C62828; --mes-alert:#F2A900; --mes-alert-ink:#8A5200;
          --mes-shadow:0 1px 2px rgba(16,24,40,.05); }
  .stApp { background: var(--mes-bg); }
  .stApp, .stApp p, .stApp button, .stApp input, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5,
  .stApp [data-testid="stMarkdownContainer"] { font-family:'InterMES',"Pretendard","Malgun Gothic",system-ui,sans-serif;
      -webkit-font-smoothing:antialiased; }
  header[data-testid="stHeader"] { background: transparent; height: 0; }
  .block-container { padding-top: 0.8rem; padding-bottom: 1.5rem; max-width: 100%; }
  [data-testid="stSidebar"], [data-testid="stAppDeployButton"] { display: none; }
  .stApp h4 { font-size:18px; font-weight:600; letter-spacing:-.01em; color:var(--mes-ink); }
  .stApp h5 { font-size:16px; font-weight:600; color:var(--mes-ink); }
  .mes-top { display:flex; align-items:center; gap:20px; padding:6px 4px 10px; color:var(--mes-ink); }
  .mes-top .brand { font-weight:700; letter-spacing:.12em; font-size:15px; white-space:nowrap; }
  .mes-top .brand i { display:inline-block; width:10px; height:10px; border-radius:3px; background:var(--mes-brand);
                      margin-right:10px; vertical-align:-1px; }
  .mes-top .brand span { color:var(--mes-muted); font-size:13px; letter-spacing:0; font-weight:500; margin-left:10px; }
  .mes-top .run { flex:1; display:flex; align-items:center; min-width:0; overflow:hidden; }
  .mes-top .kv { display:flex; flex-direction:column; line-height:1.3; padding:0 16px; border-left:1px solid #E1E4E8; white-space:nowrap; }
  .mes-top .kv:first-child { border-left:0; padding-left:4px; }
  .mes-top .kv span { font-size:11px; color:var(--mes-muted); letter-spacing:.02em; }
  .mes-top .kv b { font-size:15px; font-weight:600; color:var(--mes-ink); letter-spacing:.005em; }
  .mes-top .tag { font-size:12px; color:var(--mes-muted); background:#E5E7EB; border-radius:10px; padding:2px 9px; cursor:help; white-space:nowrap; }
  .mes-top .clock { text-align:right; line-height:1.15; white-space:nowrap; }
  .mes-top .clock .d { font-size:12px; color:var(--mes-muted); }
  .mes-top .clock .t { font-size:17px; font-weight:600; font-variant-numeric:tabular-nums; }
  /* menu = text tabs */
  .st-key-mes_nav div[data-testid="stButtonGroup"] { gap:0; border-bottom:1px solid var(--mes-line); margin-bottom:4px; }
  .st-key-mes_nav div[data-testid="stButtonGroup"] button { min-width:0; border:0 !important; border-radius:0 !important; background:transparent !important;
      color:var(--mes-muted) !important; padding:6px 16px 10px !important; box-shadow:none !important; border-bottom:2px solid transparent !important;
      margin-bottom:-1px; }
  .st-key-mes_nav div[data-testid="stButtonGroup"] button:hover { color:var(--mes-ink) !important; }
  .st-key-mes_nav div[data-testid="stButtonGroup"] button[kind$="Active"], .st-key-mes_nav div[data-testid="stButtonGroup"] button[aria-checked="true"] {
      color:var(--mes-ink) !important; border-bottom-color:var(--mes-ink) !important; font-weight:600; }
  .st-key-mes_nav div[data-testid="stButtonGroup"] button p { font-size:16px; }
  .stButton button[kind="primary"], .stFormSubmitButton button[kind="primaryFormSubmit"] {
      background:var(--mes-brand); border-color:var(--mes-brand); border-radius:8px; }
  .stButton button[kind="primary"]:hover { background:var(--mes-brand-dark); border-color:var(--mes-brand-dark); }
  [data-testid="stExpander"] details { border:0; background:var(--mes-panel); border-radius:12px; box-shadow:var(--mes-shadow); }
  [data-testid="stDataFrame"] { border-radius:12px; overflow:hidden; box-shadow:var(--mes-shadow); }
  .mes-card { background:var(--mes-panel); border-radius:12px; padding:16px 18px; color:var(--mes-ink); height:100%;
              box-shadow:var(--mes-shadow); }
  .mes-card h4 { margin:0 0 8px 0; font-size:15px; color:var(--mes-ink); font-weight:600; }
  .mes-card .big { font-size:29px; font-weight:600; letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
  .mes-card .small { font-size:13px; color:var(--mes-muted); }
  .mes-flag { margin-top:8px; padding:8px 10px; border-radius:8px; background:#FFF6DF; color:#7A4A00; font-size:13px; }
  .mes-badge { display:inline-block; font-size:12px; font-weight:600; padding:2px 8px; border-radius:10px; }
  .mes-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin:6px 0 14px; }
  .mes-kpi { background:var(--mes-panel); border-radius:12px; padding:14px 16px; box-shadow:var(--mes-shadow); }
  .mes-kpi .v { font-size:27px; font-weight:600; letter-spacing:-.02em; color:var(--mes-ink); font-variant-numeric:tabular-nums; }
  .mes-kpi .l { font-size:13px; color:var(--mes-muted); margin-top:2px; }
  .mes-kpi .n { font-size:12px; color:#9CA3AF; margin-top:2px; }
  .mes-kpi.bad .v, .mes-kpi.bad .n { color:var(--mes-down); } .mes-kpi.warn .v { color:var(--mes-alert-ink); }
  .mes-route { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 12px; }
  .mes-route span { font-size:13px; padding:4px 10px; border-radius:10px; background:#E5E7EB; color:var(--mes-muted); }
  .mes-route span.done { background:#5A6270; color:#FFFFFF; }
  .mes-route span.now { background:#FFFFFF; box-shadow:inset 0 0 0 2px var(--mes-brand); color:var(--mes-ink); font-weight:600; }
  .mes-note { font-size:13px; color:var(--mes-muted); }
  [data-testid="stPlotlyChart"] { background:var(--mes-panel); border-radius:12px; padding:10px 12px 4px;
      box-shadow:var(--mes-shadow); }
  .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="input"], .stApp [data-baseweb="input"] > div,
  .stApp [data-testid="stNumberInputContainer"], .stApp textarea { background:var(--mes-panel) !important;
      border-color:var(--mes-line) !important; border-radius:8px !important; }
  .stApp [data-testid="stWidgetLabel"] p { font-size:15px; color:var(--mes-muted); line-height:1.45; }
  .stApp [data-testid="stWidgetLabel"] { margin-bottom:4px; }
  .mes-group { font-size:15px; font-weight:500; color:var(--mes-ink); line-height:1.45; margin:10px 0 6px; }
  .mes-card.alert { box-shadow:inset 0 0 0 1.5px var(--mes-alert), var(--mes-shadow); }
  /* [v0.9.1] polish: card hover, tile accents, tabular numbers */
  .mes-kpi, .mes-card { transition:box-shadow .15s ease, transform .15s ease; }
  .mes-kpi:hover, .mes-card:hover { box-shadow:0 4px 14px rgba(16,24,40,.10); transform:translateY(-1px); }
  .mes-kpi { border-left:3px solid transparent; }
  .mes-kpi.bad { border-left-color:var(--mes-down); } .mes-kpi.warn { border-left-color:var(--mes-alert); }
  .mes-kpi .v, .mes-card .big { font-variant-numeric:tabular-nums; }
  .mes-kpis.hero { grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); margin:4px 0 10px; }
  .mes-kpis.hero .mes-kpi .v { font-size:32px; }
  .mes-section { font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--mes-muted);
                 margin:14px 0 6px; }
  .mes-chip { display:inline-block; font-size:13px; padding:3px 11px; border-radius:12px; background:#E5E7EB; color:var(--mes-ink); }
  .mes-chip.warn { background:#FFF3D6; color:var(--mes-alert-ink); }
  .mes-chip.bad { background:#FBE9E9; color:var(--mes-down); }
</style>

"""


def _esc(x):
    return html.escape(str(x), quote=True)


def topbar_html(run_items, end_label, warn=None):
    """맨 위 줄: 브랜드 · 실행 조건(이름 위 · 값 아래, 칸마다 나눔) · 가정값 표시 · 종료 시각.
    run_items = [(이름, 값), ...], end_label = 'Day 8 09:00 (Mon)'."""
    parts = end_label.split()
    day = " ".join(parts[:2]) + (f" · {parts[3].strip('()')}" if len(parts) > 3 else "")
    clock = parts[2] if len(parts) > 2 else end_label
    run = "".join(f'<div class="kv"><span>{_esc(k)}</span><b>{_esc(v)}</b></div>' for k, v in run_items)
    tag = f'<span class="tag" title="{_esc(warn)}">Assumed values</span>' if warn else ""
    return (f'<div class="mes-top"><div class="brand"><i></i>LINCSOLUTION<span>VPP Digital Twin</span></div>'
            f'<div class="run">{run}</div>{tag}'
            f'<div class="clock"><div class="d">Simulation ends · {_esc(day)}</div><div class="t">{_esc(clock)}</div></div></div>')


PRESENT_CSS = """
<style>
  /* [v0.9.1] presentation mode: bigger type, no help text / export / expanders */
  .mes-note, [data-testid="stExpander"], .st-key-kpi_export, .stDownloadButton { display:none !important; }
  .stApp h4 { font-size:24px; }
  .mes-kpi .v { font-size:40px !important; } .mes-kpi .l { font-size:16px; } .mes-kpi .n { font-size:14px; }
  .mes-top .kv b { font-size:17px; } .mes-top .brand { font-size:17px; }
  .block-container { padding-left:2.5rem; padding-right:2.5rem; }
</style>
"""


def kpi_tiles(items, hero=False):
    """[(이름, 값 문자열, 설명, 'bad'|'warn'|'')] -> 타일 줄 HTML. 좋은 값은 색 없이 (Going Gray)."""
    out = []
    for label, value, note, tone in items:
        tone = tone if tone in ("bad", "warn") else ""
        out.append(f'<div class="mes-kpi {tone}"><div class="v">{_esc(value)}</div><div class="l">{_esc(label)}</div>'
                   f'<div class="n">{_esc(note)}</div></div>')
    return f'<div class="mes-kpis{" hero" if hero else ""}">{"".join(out)}</div>'


def route_html(route, done_upto, current):
    """공정 단계 칩 (완료 = 진회색, 지금 = 청록 테두리)."""
    out = []
    for i, p in enumerate(route):
        cls = "now" if p == current else ("done" if i <= done_upto else "")
        out.append(f'<span class="{cls}">{_esc(p)}</span>')
    return f'<div class="mes-route">{"".join(out)}</div>'


def plate_svg(layout, side, size=440, title=""):
    """플레이트 배치 그림. layout = mes_data.plate_layout 결과 (직사각형 w × d). 긴급 = 진회색, 재출력 = 주황, 일반 = 연회색.
    레코드에 name(부품 종류)·label(짧은 글씨)이 있으면 툴팁·글씨로 표시."""
    k = (size - 40) / side
    ox, oy = 30, 10
    rects = []
    for r in layout:
        if not r["placed"]:
            continue
        color = CHART["rework"] if r["rework"] else (CHART["urgent"] if r["urgent"] else CHART["normal"])
        ink = "#FFFFFF" if (r["urgent"] and not r["rework"]) else INK
        w, d = r.get("w", r["s"]), r.get("d", r["s"])
        name = r.get("name") or ""
        tip = f'{r["id"]}{" · " + name if name else ""} · {w:.0f} × {d:.0f} mm (area {w * d:,.0f} mm²)' + \
              (f' · height {r["h"]:.0f} mm' if r["h"] else "") + (" · urgent" if r["urgent"] else "") + \
              (" · reprint" if r["rework"] else "")
        rects.append(f'<rect x="{ox + r["x"] * k:.1f}" y="{oy + r["y"] * k:.1f}" width="{w * k:.1f}" '
                     f'height="{d * k:.1f}" rx="2" fill="{color}" stroke="#FFFFFF" '
                     f'stroke-width="1"><title>{_esc(tip)}</title></rect>')
        if w * k > 46 and d * k > 16 and r.get("label"):
            rects.append(f'<text x="{ox + (r["x"] + w / 2) * k:.1f}" y="{oy + (r["y"] + d / 2) * k + 4:.1f}" '
                         f'font-size="11" text-anchor="middle" fill="{ink}" pointer-events="none">'
                         f'{_esc(r["label"])}</text>')
    w = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" font-family="InterMES, Pretendard, system-ui, sans-serif" '
            f'style="max-width:{size}px;display:block;margin:auto" role="img" aria-label="{_esc(title)}">'
            f'<rect x="{ox}" y="{oy}" width="{w:.1f}" height="{w:.1f}" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1.5"/>'
            + "".join(rects) +
            f'<text x="{ox + w / 2:.1f}" y="{oy + w + 22:.1f}" fill="{MUTED}" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text>'
            f'<text x="{ox - 12:.1f}" y="{oy + w / 2:.1f}" fill="{MUTED}" font-size="12" text-anchor="middle" '
            f'transform="rotate(-90 {ox - 12:.1f} {oy + w / 2:.1f})">{side:.0f} mm</text></svg>')


def plate_legend_html():
    """plate_svg 아래 범례 (Plates 화면)."""
    sw = lambda c, t: f"<span style='color:{c}'>■</span> {t}"
    return (f"<div style='font:12px system-ui;color:{MUTED};text-align:center;margin-top:4px'>"
            f"{sw(CHART['normal'], 'normal')} &nbsp; {sw(CHART['urgent'], 'urgent')} &nbsp; "
            f"{sw(CHART['rework'], 'reprint')} &nbsp;· hover a part for details</div>")


def grid_svg(side, w, d, n_cols, n_rows, n_show, size=320, gap=2.0):
    """같은 부품을 격자로 놓은 그림 (플레이트 계산기)."""
    k = (size - 40) / side
    ox, oy = 30, 10
    cells = []
    c = 0
    for j in range(n_rows):
        for i in range(n_cols):
            if c >= n_show:
                break
            x, y = gap + i * (w + gap), gap + j * (d + gap)
            cells.append(f'<rect x="{ox + x * k:.1f}" y="{oy + y * k:.1f}" width="{w * k:.1f}" height="{d * k:.1f}" '
                         f'rx="2" fill="{CHART["normal"]}"/>')
            c += 1
    s = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" font-family="InterMES, Pretendard, system-ui, sans-serif" '
            f'style="max-width:{size}px;display:block;margin:auto">'
            f'<rect x="{ox}" y="{oy}" width="{s:.1f}" height="{s:.1f}" fill="#FFFFFF" stroke="{MUTED}" stroke-width="1.5"/>'
            + "".join(cells) +
            f'<text x="{ox + s / 2:.1f}" y="{oy + s + 22:.1f}" fill="{MUTED}" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text></svg>')


# 3D Replay HTML 에 덧붙이는 스타일: 콘솔이 재생 · 시각 · 범례를 아래 줄에서 보여 주므로 3D 안의 것은 숨김
_3D_BRAND = """<style>
  __FONT__
  :root { --bg:#FFFFFF; --panel:rgba(255,255,255,.94); --ink:#1F2328; --muted:#6B7280; --line:#E5E7EB; --accent:#137A79; }
  html, body, button { font-family:'InterMES',"Pretendard","Malgun Gothic",system-ui,sans-serif !important; -webkit-font-smoothing:antialiased; }
  #wrap { background:linear-gradient(#FFFFFF,#EEF0F2 70%); border-radius:0; }
  #hud, #bar, #legend, #note { display:none !important; }
  #view, #zones, #tools { padding:2px; gap:0; border:0; border-radius:8px; background:rgba(243,244,246,.92); box-shadow:none; }
  #view { top:12px; right:12px; } #zones { left:12px; bottom:12px; } #tools { right:12px; bottom:12px; }
  #view button, #zones button, #tools button { border:0; background:transparent; color:#6B7280; font-size:14px; padding:5px 10px; border-radius:6px; }
  #view button:hover, #zones button:hover, #tools button:hover { color:#1F2328; }
  #view button.on, #zones button.on, #tools button.on { background:#FFFFFF; color:#1F2328; box-shadow:0 1px 2px rgba(16,24,40,.08); }
  #vSla { display:none !important; }
  #tip { background:#1F2328; border-radius:8px; font-size:14px; }
</style></head>"""


def plan_payload(units, rooms):
    """2D 평면도용 정적 배치 (layout.json — 3D 와 같은 좌표). 없으면 None. [2026-12-14]"""
    layout = load_layout()
    site = site_payload(layout, rooms)
    eq = equipment_payload(layout, units)
    if not site or not eq:
        return None
    items = []
    for it in eq["items"]:
        t = eq["types"][it["type"]]
        w, d = t["W"] / 1000 * _U, t["D"] / 1000 * _U
        if abs(abs(it["rot"]) - 1.5708) < 0.1:
            w, d = d, w
        items.append({"x": it["x"], "z": it["z"], "w": round(w, 3), "d": round(d, 3), "unit": it["unit"],
                      "name": it["simUnit"] or "", "short": t["short"], "decor": t["decor"]})
    boxes = [p["box"] for p in site["platforms"]] + [g["box"] for g in site["geo"]]
    return {"platforms": site["platforms"], "walkways": site["walkways"],
            "rooms": [{"key": r, "label": g.get("label") or r, "box": g["box"]} for r, g in zip(rooms, site["geo"])],
            "items": items,
            "bounds": [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                       max(b[3] for b in boxes)]}


STRIP_H = 116         # 아래 재생 줄 (설비 상태 + 타임라인) 높이 (px)


@functools.lru_cache(maxsize=1)
def font_face_css():
    """Inter (OFL, 라틴 글자, 가변 굵기) — HTML 안에 넣어 PC 에 글꼴이 없어도 같은 모양. 파일이 없으면 빈 문자열."""
    try:
        b64 = base64.b64encode(FONT_PATH.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return ("@font-face { font-family:'InterMES'; font-style:normal; font-weight:100 900; font-display:block; "
            f"src:url(data:font/woff2;base64,{b64}) format('woff2'); }}")


MES_CSS = MES_CSS.replace("__FONT__", font_face_css())


def console_html(frames, feed, states3d, stage_names, units, height=820, plan=None, engine="gl", views=None):
    """현황 콘솔 전체 HTML. frames = mes_data.console_frames, states3d = data.replay_states (같은 시각 목록).
    engine = "gl" (Three.js, replay3d_gl.py) 또는 "classic" (Canvas, replay3d.py). three.js 파일이 없으면 classic.
    views = mes_data.views_payload (주문 장부 · 일정 · 장비 창). 없으면 창 버튼을 숨김."""
    h3d = height - STRIP_H - 12
    if engine == "gl" and replay3d_gl.available():
        page3d = replay3d_gl.replay3d_gl_html(states3d, frame_ms=400, height=h3d, palette=PALETTE_3D)
    else:
        page3d = replay3d_html(states3d, frame_ms=400, height=h3d, palette=PALETTE_3D)
    page3d = page3d.replace("</head>", _3D_BRAND.replace("__FONT__", font_face_css()), 1)
    payload = {"frames": frames, "feed": feed, "stages": [s for s in stage_names], "units": units,
               "colors": MES_STATE_COLORS, "inks": MES_STATE_INK, "feedColors": FEED_COLORS, "dueSoonH": DUE_SOON_WORK_H, "onTimeGood": ON_TIME_GOOD, "onTimeWarn": ON_TIME_WARN, "plan": plan, "views": views,
               "queueAlert": QUEUE_ALERT, "speeds": [list(v) for v in DEFAULT_SPEEDS],
               "pal": {"run": RUN, "wait": WAIT, "move": CHART["move"], "down": DOWN, "alert": ALERT,
                       "alertInk": ALERT_INK, "pm": PM, "ink": INK, "muted": MUTED}}
    js_payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    js_3d = json.dumps(page3d, ensure_ascii=False).replace("</", "<\\/")
    return (_CONSOLE.replace("__FONT__", font_face_css()).replace("__H__", str(int(height)))
            .replace("__H3D__", str(int(h3d))).replace("__STRIP__", str(STRIP_H))
            .replace("__PAYLOAD__", js_payload).replace("__PAGE3D__", js_3d))


_CONSOLE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
  __FONT__
  * { box-sizing:border-box; }
  html,body { margin:0; background:#F3F4F6; color:#1F2328; -webkit-font-smoothing:antialiased;
              font-family:'InterMES',"Pretendard","Malgun Gothic",system-ui,sans-serif; font-size:15px;
              font-feature-settings:"cv11","ss01"; }
  .num { font-variant-numeric:tabular-nums; }
  button { font:inherit; color:inherit; }
  #app { display:flex; flex-direction:column; gap:12px; height:__H__px; }
  #grid { display:grid; grid-template-columns:316px minmax(0,1fr) 356px; gap:12px; flex:1; min-height:0; }
  .col { display:flex; flex-direction:column; gap:12px; min-height:0; }
  .card { background:#FFFFFF; border-radius:12px; padding:16px 18px; min-height:0; box-shadow:0 1px 2px rgba(16,24,40,.05); }
  .hd { display:flex; justify-content:space-between; align-items:baseline; margin-bottom:12px; }
  .hd h3 { margin:0; font-size:15px; font-weight:600; letter-spacing:-.005em; }
  .hd span { font-size:14px; color:#6B7280; }
  .scroll { overflow:auto; scrollbar-width:thin; }
  /* KPI */
  .tiles { display:grid; grid-template-columns:1fr 1fr; gap:18px 16px; }
  .tile .v { font-size:30px; font-weight:600; letter-spacing:-.02em; line-height:1.1; }
  .tile .v small { font-size:15px; font-weight:500; color:#6B7280; margin-left:2px; letter-spacing:0; }
  .tile .l { font-size:14px; color:#6B7280; margin-top:4px; }
  .bad { color:#C62828 !important; } .warn { color:#8A5200 !important; }
  /* process flow */
  .fl { margin:0 0 12px; }
  .fl .t { display:flex; justify-content:space-between; font-size:15px; margin-bottom:6px; }
  .fl .t b { font-weight:600; } .fl .t span { color:#6B7280; font-size:14px; }
  .bar { height:6px; background:#F1F2F4; border-radius:3px; overflow:hidden; display:flex; gap:1px; }
  .bar i { display:block; height:100%; }
  .key { display:flex; gap:12px; font-size:13px; color:#6B7280; margin-top:4px; }
  .key i { display:inline-block; width:8px; height:8px; border-radius:2px; margin-right:5px; vertical-align:0; }
  /* center */
  #center { position:relative; border-radius:12px; overflow:hidden; background:#FFFFFF; box-shadow:0 1px 2px rgba(16,24,40,.05); }
  #center iframe { border:0; width:100%; height:__H3D__px; display:block; }
  #mode { position:absolute; left:12px; top:12px; z-index:4; display:flex; background:rgba(243,244,246,.92); border-radius:8px; padding:2px; }
  #mode button { font-size:14px; border:0; background:transparent; color:#6B7280; border-radius:6px; padding:5px 12px; cursor:pointer; }
  #mode button.on { background:#FFFFFF; color:#1F2328; font-weight:600; box-shadow:0 1px 2px rgba(16,24,40,.08); }
  #plan { position:absolute; inset:0; display:none; background:#FFFFFF; overflow:hidden; }
  #plan svg { overflow:hidden; }
  #plan svg { width:100%; height:calc(100% - 56px); margin-top:44px; }
  #planLegend { position:absolute; left:14px; bottom:12px; display:flex; flex-wrap:wrap; gap:12px; font-size:13px; color:#6B7280; }
  #planLegend i { display:inline-block; width:8px; height:8px; border-radius:2px; margin-right:5px; }
  /* attention */
  .cnt { font-size:13px; font-weight:600; border-radius:10px; padding:1px 8px; color:#fff; }
  .al { text-align:left; width:100%; background:transparent; border:0; border-radius:8px; padding:9px 10px; margin:0 -10px;
        width:calc(100% + 20px); display:grid; grid-template-columns:8px 1fr auto; gap:12px; align-items:start; cursor:pointer; }
  .al:hover { background:#F7F8F9; }
  .al .dot { width:8px; height:8px; border-radius:50%; margin-top:5px; }
  .al .t { display:block; font-size:15px; font-weight:500; }
  .al .d { display:block; font-size:14px; color:#6B7280; margin-top:1px; }
  .al .s { font-size:14px; color:#6B7280; text-align:right; white-space:nowrap; }
  .clear { display:flex; gap:10px; align-items:center; color:#6B7280; font-size:15px; padding:4px 0; }
  .clear svg { flex:none; }
  /* tabs */
  .tabs { display:flex; gap:18px; margin-bottom:10px; }
  .tabs button { border:0; background:none; padding:0 0 6px; font-size:15px; color:#6B7280; cursor:pointer; border-bottom:2px solid transparent; }
  .tabs button.on { color:#1F2328; font-weight:600; border-bottom-color:#1F2328; }
  .tabs .sp { margin-left:auto; font-size:14px; color:#6B7280; }
  .w-row { display:grid; grid-template-columns:1fr auto; gap:1px 8px; padding:7px 0; }
  .w-row .id { font-weight:500; font-size:15px; }
  .w-row .id em { font-style:normal; font-size:12px; font-weight:600; letter-spacing:.04em; color:#1F2328; background:#E5E7EB;
                  border-radius:4px; padding:1px 5px; margin-left:6px; }
  .w-row .st { font-size:14px; color:#6B7280; }
  .tag { font-size:14px; font-weight:500; align-self:center; text-align:right; color:#6B7280; }
  .tag.late { color:#C62828; } .tag.soon { color:#8A5200; }
  .f-row { display:grid; grid-template-columns:64px 1fr; gap:10px; font-size:15px; padding:6px 0; }
  .f-row .tm { color:#6B7280; font-size:14px; padding-top:1px; }
  .f-row i { display:inline-block; width:6px; height:6px; border-radius:50%; margin-right:7px; vertical-align:2px; }
  .empty { font-size:15px; color:#6B7280; padding:4px 0; }
  /* bottom bar */
  #strip { height:__STRIP__px; background:#FFFFFF; border-radius:12px; padding:12px 18px; box-shadow:0 1px 2px rgba(16,24,40,.05);
           display:flex; flex-direction:column; gap:10px; }
  #eq { display:flex; flex-wrap:wrap; gap:4px 16px; align-items:center; font-size:14px; min-height:20px; }
  #eq .m { display:inline-flex; align-items:center; gap:6px; color:#3D434B; cursor:default; }
  #eq .m i { width:8px; height:8px; border-radius:50%; }
  #eq .m.hot { font-weight:600; color:#1F2328; }
  #eq .lg { margin-left:auto; color:#9CA3AF; display:flex; gap:12px; }
  #eq .lg i { display:inline-block; width:7px; height:7px; border-radius:50%; margin-right:5px; vertical-align:1px; }
  #ctl { display:flex; align-items:center; gap:10px; }
  .ib { width:36px; height:36px; border:0; border-radius:8px; background:transparent; color:#3D434B; cursor:pointer;
        display:inline-flex; align-items:center; justify-content:center; }
  .ib:hover { background:#F3F4F6; }
  #bPlay { width:42px; height:42px; border-radius:50%; background:#137A79; color:#fff; }
  #bPlay:hover { background:#0E5E5D; }
  #bSpeed { width:auto; padding:0 10px; font-size:14px; font-weight:600; }
  #clk { min-width:108px; line-height:1.15; margin:0 6px; }
  #clk .d { font-size:13px; color:#6B7280; } #clk .t { font-size:20px; font-weight:600; letter-spacing:-.01em; }
  #tl { position:relative; flex:1; min-width:200px; height:30px; }
  #tlTrack { position:absolute; left:0; right:0; top:8px; height:4px; background:#E5E7EB; border-radius:2px; }
  #tlFill { position:absolute; left:0; top:0; bottom:0; background:#5A6270; border-radius:2px; }
  #tlMarks i { position:absolute; top:5px; width:2px; height:10px; margin-left:-1px; border-radius:1px; pointer-events:none; }
  #tlDays span { position:absolute; top:18px; font-size:12px; color:#9CA3AF; transform:translateX(-50%); white-space:nowrap; }
  #slider { position:absolute; left:0; right:0; top:0; width:100%; height:22px; margin:0; opacity:0; cursor:pointer; }
  /* windows over the console (orders · schedule · equipment) */
  #grid { position:relative; }
  #open { position:absolute; left:120px; top:12px; z-index:4; display:flex; background:rgba(243,244,246,.92); border-radius:8px; padding:2px; }
  #open button { font-size:14px; border:0; background:transparent; color:#6B7280; border-radius:6px; padding:5px 12px; cursor:pointer; }
  #open button:hover { color:#1F2328; background:#FFFFFF; }
  #win { position:absolute; inset:0; z-index:10; display:none; background:#FFFFFF; border-radius:12px;
         box-shadow:0 12px 32px rgba(16,24,40,.16), 0 0 0 1px rgba(16,24,40,.04); flex-direction:column; overflow:hidden; }
  #win.on { display:flex; }
  #wHead { display:flex; align-items:center; gap:16px; padding:14px 18px 12px; border-bottom:1px solid #EEF0F2; }
  #wHead h2 { margin:0; font-size:18px; font-weight:600; letter-spacing:-.01em; }
  #wHead .sub { font-size:14px; color:#6B7280; }
  #wHead .sp { flex:1; }
  #wTabs { display:flex; gap:2px; background:#F3F4F6; border-radius:8px; padding:2px; }
  #wTabs button { border:0; background:transparent; font-size:14px; color:#6B7280; padding:4px 11px; border-radius:6px; cursor:pointer; }
  #wTabs button.on { background:#FFFFFF; color:#1F2328; font-weight:600; box-shadow:0 1px 2px rgba(16,24,40,.08); }
  #wSearch { border:1px solid #E5E7EB; border-radius:8px; padding:5px 10px; font:inherit; font-size:14px; width:200px; outline:none; }
  #wSearch:focus { border-color:#137A79; }
  #wClose { width:30px; height:30px; border:0; border-radius:8px; background:transparent; cursor:pointer; color:#6B7280; font-size:21px; line-height:1; }
  #wClose:hover { background:#F3F4F6; color:#1F2328; }
  #wBody { flex:1; min-height:0; display:flex; }
  #wMain { flex:1; min-width:0; overflow:auto; padding:12px 18px 18px; scrollbar-width:thin; }
  #wSide { width:380px; border-left:1px solid #EEF0F2; overflow:auto; padding:14px 18px; display:none; scrollbar-width:thin; }
  #wSide.on { display:block; }
  .sec { font-size:13px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:#9CA3AF; margin:14px 0 8px; }
  .sec:first-child { margin-top:2px; }
  .sec span { text-transform:none; letter-spacing:0; font-weight:400; margin-left:8px; }
  .grps { display:flex; flex-wrap:wrap; gap:4px 28px; align-items:flex-start; }
  .cards { display:flex; flex-wrap:wrap; gap:10px; }
  .ec { width:252px; }
  .ec { border-radius:10px; background:#F7F8F9; padding:11px 12px 10px; position:relative; overflow:hidden; cursor:pointer; }
  .ec:hover { background:#F1F2F4; }
  .ec.hot::before { content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--hc); }
  .ec .n { display:flex; justify-content:space-between; align-items:baseline; font-weight:600; font-size:15px; }
  .ec .n span { font-weight:400; font-size:13px; color:#9CA3AF; }
  .ec .s { font-size:14px; margin-top:3px; display:flex; align-items:center; gap:6px; }
  .ec .s i { width:7px; height:7px; border-radius:50%; display:inline-block; }
  .ec .j { font-size:14px; color:#3D434B; margin-top:2px; min-height:16px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .ec .pb { height:4px; border-radius:2px; background:#E5E7EB; margin-top:8px; overflow:hidden; }
  .ec .pb i { display:block; height:100%; background:#5A6270; }
  .ec .f { font-size:13px; color:#6B7280; margin-top:5px; display:flex; justify-content:space-between; gap:6px; }
  table.ot { width:100%; border-collapse:collapse; font-size:14px; }
  .ot th { position:sticky; top:-12px; background:#FFFFFF; text-align:left; font-weight:500; color:#9CA3AF; padding:6px 8px; border-bottom:1px solid #EEF0F2; white-space:nowrap; }
  .ot td { padding:7px 8px; border-bottom:1px solid #F3F4F6; white-space:nowrap; }
  .ot tr.r { cursor:pointer; } .ot tr.r:hover td { background:#F7F8F9; } .ot tr.sel td { background:#EEF6F6; }
  .ot td.num, .ot th.num { text-align:right; }
  .pill { display:inline-block; font-size:13px; font-weight:500; border-radius:10px; padding:1px 8px; background:#F1F2F4; color:#3D434B; }
  .pill.late { background:#FDECEC; color:#C62828; } .pill.done { background:#F1F2F4; color:#6B7280; } .pill.ok { background:#EAF4F4; color:#0E5E5D; }
  .pill.u { background:#1F2328; color:#FFFFFF; font-size:12px; letter-spacing:.04em; padding:1px 6px; }
  .dh h3 { margin:0; font-size:19px; font-weight:600; display:flex; gap:8px; align-items:center; }
  .dh .m { font-size:14px; color:#6B7280; margin-top:4px; line-height:1.5; }
  .sum { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin:12px 0 4px; }
  .sum div { background:#F7F8F9; border-radius:8px; padding:8px 10px; } .sum b { display:block; font-size:19px; font-weight:600; }
  .sum span { font-size:13px; color:#6B7280; }
  .tlx { position:relative; margin-left:6px; padding-left:16px; border-left:2px solid #EEF0F2; }
  .tst { position:relative; padding:5px 0 7px; }
  .tst::before { content:""; position:absolute; left:-22px; top:9px; width:10px; height:10px; border-radius:50%; background:#FFFFFF; border:2px solid #9CA3AF; }
  .tst.done::before { background:#5A6270; border-color:#5A6270; } .tst.now::before { background:#137A79; border-color:#137A79; box-shadow:0 0 0 4px rgba(19,122,121,.15); }
  .tst.wait::before { width:6px; height:6px; left:-20px; top:10px; border:0; background:#C9CED4; }
  .tst.future { opacity:.45; }
  .tst .a { display:flex; justify-content:space-between; gap:8px; font-size:15px; } .tst .a b { font-weight:500; }
  .tst .b { font-size:13px; color:#6B7280; margin-top:1px; }
  .tst.wait .a { font-size:14px; color:#6B7280; } .tst.wait .a.long { color:#8A5200; font-weight:500; }
  .stg { font-size:13px; font-weight:600; color:#9CA3AF; letter-spacing:.04em; margin:10px 0 2px -16px; }
  #gant { position:relative; }
  #gant svg { display:block; width:100%; }
  .gk { display:flex; flex-wrap:wrap; gap:12px; font-size:13px; color:#6B7280; margin:2px 0 8px; }
  .gk i { display:inline-block; width:9px; height:9px; border-radius:2px; margin-right:5px; vertical-align:-1px; }
  .gk label { margin-left:auto; display:flex; gap:6px; align-items:center; cursor:pointer; color:#3D434B; }
  #plan svg { cursor:grab; } #plan svg.drag { cursor:grabbing; }
  #planHint { position:absolute; right:14px; bottom:12px; font-size:13px; color:#9CA3AF; background:rgba(255,255,255,.92); padding:3px 8px; border-radius:6px; }
  #planLegend { background:rgba(255,255,255,.92); padding:3px 8px; border-radius:6px; }
  #knob { position:absolute; top:4px; width:12px; height:12px; margin-left:-6px; background:#FFFFFF; border:2px solid #1F2328;
          border-radius:50%; pointer-events:none; }
  #wSide.wide { width:540px; }
  canvas.pv3 { display:block; width:100%; border-radius:10px; background:linear-gradient(#FFFFFF,#ECEEF1); cursor:grab; touch-action:none; }
  canvas.pv3:active { cursor:grabbing; }
  #pvSlice { display:block; width:100%; height:240px; }
  .pvbar { display:flex; align-items:center; gap:10px; margin:10px 0 2px; font-size:14px; color:#3D434B; }
  .pvbar input[type=range] { flex:1; accent-color:#137A79; }
  .pvbar label { display:flex; align-items:center; gap:5px; color:#6B7280; white-space:nowrap; cursor:pointer; }
  #pvTxt { min-width:190px; text-align:right; color:#3D434B; }
  .pcap { display:flex; flex-wrap:wrap; align-items:baseline; gap:4px 10px; font-size:14px; margin:8px 0 6px; color:#6B7280; line-height:1.45; }
  .pcap b { color:#1F2328; font-weight:600; }
  .pnote { font-size:13px; color:#9CA3AF; line-height:1.45; margin:8px 0 4px; }
  .prow { display:flex; align-items:center; gap:8px; padding:8px 8px; border-radius:8px; font-size:14px; cursor:pointer; }
  .prow:hover { background:#F7F8F9; } .prow.sel { background:#EEF6F6; }
  .prow b { font-weight:600; } .prow .k { flex:1; color:#3D434B; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .prow .dim { color:#6B7280; }
  button.lnk { border:0; background:transparent; color:#137A79; font-weight:600; font-size:14px; cursor:pointer; padding:2px 4px; border-radius:6px; }
  button.lnk:hover { background:#EAF4F4; }
</style></head>
<body>
<div id="app">
<div id="grid">
  <div class="col">
    <div class="card"><div class="hd"><h3>Performance</h3><span>after warm-up · up to now</span></div><div class="tiles" id="kpi"></div></div>
    <div class="card scroll" style="flex:1"><div class="hd"><h3>Process flow</h3><span id="jobs"></span></div>
      <div id="flow"></div><div class="key" id="flowKey"></div></div>
  </div>
  <div id="center">
    <div id="mode"><button id="m3d" class="on">3D</button><button id="m2d">Plan</button></div>
    <div id="open"><button data-w="orders">Orders</button><button data-w="schedule">Schedule</button><button data-w="equipment">Equipment</button><button data-w="plates">Plates</button></div>
    <iframe id="f3d" title="3D factory replay"></iframe>
    <div id="plan"></div>
  </div>
  <div id="win"><div id="wHead"><h2 id="wTitle"></h2><span class="sub" id="wSub"></span><span class="sp"></span>
      <input id="wSearch" placeholder="Search order, part or plate" autocomplete="off"><div id="wTabs"></div>
      <button id="wClose" title="Close (Esc)" aria-label="Close">×</button></div>
    <div id="wBody"><div id="wMain"></div><div id="wSide"></div></div></div>
  <div class="col">
    <div class="card scroll" style="flex:1"><div class="hd"><h3>Needs attention</h3><span id="an"></span></div><div id="alarms"></div></div>
    <div class="card scroll" style="flex:1">
      <div class="tabs"><button id="tDue" class="on">Due soon</button><button id="tEv">Events</button><span class="sp" id="tabNote"></span></div>
      <div id="watch"></div><div id="feed" style="display:none"></div></div>
  </div>
</div>
<div id="strip">
  <div id="eq"></div>
  <div id="ctl">
    <button class="ib" id="bPrev" title="Previous day" aria-label="Previous day"><svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg></button>
    <button class="ib" id="bPlay" title="Play" aria-label="Play"></button>
    <button class="ib" id="bNext" title="Next day" aria-label="Next day"><svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5 10.5 8 6 12.5"/></svg></button>
    <button class="ib" id="bSpeed" title="Playback speed"></button>
    <div id="clk"><div class="d" id="cd"></div><div class="t num" id="ct"></div></div>
    <div id="tl"><div id="tlTrack"><div id="tlFill"></div></div><div id="tlMarks"></div><div id="tlDays"></div>
      <div id="knob"></div><input id="slider" type="range" min="0" value="0" step="1" aria-label="Replay time"></div>
  </div>
</div>
</div>
<script>
const P = __PAYLOAD__;
const F = P.frames, N = F.length, C = P.pal;
const ifr = document.getElementById('f3d');
ifr.srcdoc = __PAGE3D__;
let cur = -1, sync = true, mode = '3d', ownTimer = null, speedIx = 0, speed = P.speeds[0][0], tab = 'due';
const $ = id => document.getElementById(id);
const fmtH = h => { const a = Math.abs(h); return a >= 48 ? (a / 24).toFixed(1) + ' d' : a.toFixed(1) + ' h'; };
const pct = v => v == null ? '–' : (100 * v).toFixed(1);
const short = lbl => { const p = lbl.split(' '); return `D${p[1]} ${p[2]}`; };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const stageName = k => P.stages[k].split(' ').slice(1).join(' ');
const ICON_PLAY = '<svg width="16" height="16" viewBox="0 0 14 14"><path d="M4 2.5v9l7.5-4.5z" fill="currentColor"/></svg>';
const ICON_PAUSE = '<svg width="16" height="16" viewBox="0 0 14 14"><rect x="3" y="2.5" width="2.6" height="9" rx=".8" fill="currentColor"/><rect x="8.4" y="2.5" width="2.6" height="9" rx=".8" fill="currentColor"/></svg>';

// ---------------------------------------------------------------- alarms (precomputed per frame: what, and since when)
const SEV = { down: 0, blk: 1, pm: 2 };
const SEV_COL = { down: C.down, blk: C.alert, pm: C.pm };
const ALM = [], MARKS = [];
(() => {
  let open = {};
  F.forEach((fr, i) => {
    const now = {};
    P.units.forEach((u, j) => {
      const st = fr.mach[j], op = fr.op && fr.op[j] && fr.op[j].length ? fr.op[j] : null;
      if (st === 'Down') now['down:' + u] = ['down', `${u} is down`, 'Breakdown, waiting for or under repair'];
      else if (st === 'Maintenance') now['pm:' + u] = ['pm', `${u} in maintenance`, 'Preventive maintenance or cleaning'];
      if (op) now['op:' + u] = ['blk', `${u} needs an operator`, op[0]];
      else if (st === 'Blocked') now['op:' + u] = ['blk', `${u} is blocked`, 'Finished build waiting for an empty platform'];
    });
    const k = fr.kpi, lu = k[7] || 0, ln = (k[3] || 0) - lu;
    if (lu) now.lateU = ['down', `${lu} urgent order${lu > 1 ? 's' : ''} past due`, 'Open urgent orders beyond their due date'];
    if (ln > 0) now.late = ['blk', `${ln} order${ln > 1 ? 's' : ''} past due`, 'Open orders beyond their due date'];
    fr.flow.forEach((r, s) => { if (r[1] >= P.queueAlert)
      now['q:' + s] = ['blk', `${r[1]} waiting at ${stageName(s)}`, `Queue alert at ${P.queueAlert} orders`]; });
    const next = {}, list = [];
    for (const key in now) {
      const start = key in open ? open[key] : i;
      next[key] = start;
      if (start === i && i > 0 && !key.startsWith('op:') && key !== 'late') MARKS.push([i, now[key][0]]);
      list.push({ key, sev: now[key][0], title: now[key][1], detail: now[key][2], start });
    }
    list.sort((a, b) => SEV[a.sev] - SEV[b.sev] || a.start - b.start);
    open = next; ALM.push(list);
  });
})();

// ---------------------------------------------------------------- draw
function draw(i) {
  if (i === cur || i < 0 || i >= N) return;
  cur = i;
  const fr = F[i];
  const p = fr.label.split(' ');          // "Day 3 14:30 (Wed)"
  $('cd').textContent = `Day ${p[1]} · ${(p[3] || '').replace(/[()]/g, '')}`; $('ct').textContent = p[2];
  const k = fr.kpi;
  const tone = v => v == null ? '' : v >= P.onTimeGood ? '' : v >= P.onTimeWarn ? 'warn' : 'bad';   // [v0.8.3] mes_data constants
  const tile = (l, v, cls) => `<div class="tile"><div class="v num ${cls || ''}">${v}</div><div class="l">${l}</div></div>`;
  $('kpi').innerHTML =
    tile('On-time rate', `${pct(k[1])}<small>%</small>`, tone(k[1])) +
    tile('Urgent on-time', `${pct(k[6])}<small>%</small>`, tone(k[6])) +
    tile(k[3] ? `Open orders<br><span class="bad">${k[3]} past due</span>` : 'Open orders', `${k[2]}`) +
    tile('Mean lead time<br>working hours', k[4] == null ? '–' : `${k[4].toFixed(1)}<small>h</small>`);
  const tot = fr.flow.reduce((s, r) => s + r[0] + r[1] + r[2], 0);
  $('jobs').textContent = tot + ' orders';
  const mx = Math.max(1, ...fr.flow.map(r => r[0] + r[1] + r[2]));
  $('flow').innerHTML = fr.flow.map((r, s) => {
    const hot = r[1] >= P.queueAlert, n = r[0] + r[1] + r[2];
    const w = v => (100 * v / mx).toFixed(1) + '%';
    const det = n ? `${r[0]} work · <span class="${hot ? 'warn' : ''}">${r[1]} wait</span>` + (r[2] ? ` · ${r[2]} move` : '') : '–';
    return `<div class="fl"><div class="t"><b>${stageName(s)}</b><span class="num">${det}</span></div><div class="bar">` +
      `<i style="width:${w(r[0])};background:${C.run}"></i><i style="width:${w(r[1])};background:${hot ? C.alert : C.wait}"></i>` +
      `<i style="width:${w(r[2])};background:${C.move}"></i></div></div>`;
  }).join('');
  $('eq').innerHTML = P.units.map((u, j) => {
    const st = fr.mach[j], op = fr.op && fr.op[j] && fr.op[j].length ? fr.op[j] : null;
    const col = op ? C.alert : (P.colors[st] || '#E5E7EB'), hot = op || st === 'Down' || st === 'Blocked' || st === 'Maintenance';
    const tip = `${u} · ${st}` + (op ? ' · needs an operator: ' + op.join(' | ') : '');
    return `<span class="m ${hot ? 'hot' : ''}" title="${esc(tip)}"><i style="background:${col};${st === 'Idle' ? 'box-shadow:inset 0 0 0 1px #C9CED4' : ''}"></i>${u}</span>`;
  }).join('') + LEGEND;
  if (mode === '2d') drawPlan(fr);
  const al = ALM[i], nRed = al.filter(a => a.sev === 'down').length;
  $('an').innerHTML = al.length ? `<span class="cnt" style="background:${nRed ? C.down : C.alert};color:${nRed ? '#fff' : C.ink}">${al.length}</span>` : '';
  $('alarms').innerHTML = al.length ? al.map(a => {
    const dur = fr.t - F[a.start].t;
    return `<button class="al" data-f="${a.start}" title="Jump to when it started"><span class="dot" style="background:${SEV_COL[a.sev]}"></span>` +
      `<span><span class="t">${esc(a.title)}</span><span class="d">${esc(a.detail)}</span></span>` +
      `<span class="s num">${dur > 0 ? fmtH(dur) : 'now'}</span></button>`;
  }).join('') : '<div class="clear"><svg width="18" height="18" viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="8" stroke="#C9CED4" stroke-width="1.4"/><path d="m5.5 9.2 2.3 2.3 4.7-4.9" stroke="#5A6270" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>All clear. Nothing needs action.</div>';
  $('watch').innerHTML = fr.watch.length ? fr.watch.map(([id, urg, left, stage, wleft]) => {
    // [v0.8.3] 'soon' by working hours left (due dates count working hours): Friday evening + 60 h = 0 working h
    const wl = wleft == null ? left : wleft;
    const cls = left < 0 ? 'late' : wl < P.dueSoonH ? 'soon' : 'ok';
    const txt = left < 0 ? fmtH(left) + ' late' : 'in ' + fmtH(left) + (wleft != null && Math.abs(wleft - left) > 0.05 ? ` · ${fmtH(wleft)} working` : '');
    return `<div class="w-row"><span class="id num">${id}${urg ? '<em>URGENT</em>' : ''}</span><span class="tag num ${cls}">${txt}</span>` +
           `<span class="st">${stage}</span></div>`;
  }).join('') : '<div class="empty">No open orders</div>';
  const a = Math.max(0, fr.feed - 14), list = P.feed.slice(a, fr.feed).reverse();
  $('feed').innerHTML = list.length ? list.map(([t, kind, txt]) => {
    const d = Math.floor((t + 9) / 24) + 1, hm = (t + 9) % 24, hh = Math.floor(hm), mm = Math.round((hm - hh) * 60);
    const clock = `D${d} ${String(mm === 60 ? hh + 1 : hh).padStart(2, '0')}:${String(mm === 60 ? 0 : mm).padStart(2, '0')}`;
    return `<div class="f-row"><span class="tm num">${clock}</span><span><i style="background:${P.feedColors[kind] || C.wait}"></i>${esc(txt)}</span></div>`;
  }).join('') : '<div class="empty">No events yet</div>';
  $('tabNote').textContent = tab === 'due' ? (fr.watch.length ? 'nearest first' : '') : fr.feed + ' so far';
  const x = N > 1 ? 100 * i / (N - 1) : 0;
  $('tlFill').style.width = x + '%'; $('knob').style.left = x + '%'; $('slider').value = i;
  if (typeof renderWin === 'function' && WIN) renderWin();
  if (typeof pushBuilds === 'function') pushBuilds(fr.t);
}
$('alarms').addEventListener('click', e => { const b = e.target.closest('.al'); if (b) goto(+b.dataset.f); });
function setTab(t) { tab = t; $('tDue').classList.toggle('on', t === 'due'); $('tEv').classList.toggle('on', t === 'ev');
  $('watch').style.display = t === 'due' ? '' : 'none'; $('feed').style.display = t === 'ev' ? '' : 'none'; const i = cur; cur = -1; draw(i); }
$('tDue').onclick = () => setTab('due'); $('tEv').onclick = () => setTab('ev');

const sw = (c, t, extra) => `<span><i style="background:${c};${extra || ''}"></i>${t}</span>`;
const LEGEND = '<span class="lg">' + sw(P.colors.Running, 'running') + sw(C.down, 'down') + sw(C.alert, 'needs operator') +
  sw(C.pm, 'maintenance') + '</span>';
$('flowKey').innerHTML = `<span><i style="background:${C.run}"></i>work</span><span><i style="background:${C.wait}"></i>wait</span>` +
  `<span><i style="background:${C.move}"></i>move</span>`;

(() => {
  const days = $('tlDays'), marks = $('tlMarks');
  let prev = null;
  F.forEach((f, i) => { const d = f.label.split(' ')[1];
    if (d !== prev) { prev = d; const s = document.createElement('span'); s.textContent = 'D' + d;
      s.style.left = (N > 1 ? 100 * i / (N - 1) : 0) + '%'; days.appendChild(s); } });
  marks.innerHTML = MARKS.map(([i, sev]) => `<i style="left:${N > 1 ? 100 * i / (N - 1) : 0}%;background:${SEV_COL[sev]}"></i>`).join('');
})();

// ---------------------------------------------------------------- playback (follow the 3D replay; own timer in 2D or if 3D is not readable)
function w3() { return ifr.contentWindow; }
function call(code) { try { return w3().eval(code); } catch (e) { return undefined; } }
const follow3d = () => mode === '3d' && sync;
const DAYS = F.map((f, i) => [i, f.label.split(' ')[1]]).filter((x, j, arr) => j === 0 || x[1] !== arr[j - 1][1]).map(x => x[0]);
function goto(i) {
  i = Math.max(0, Math.min(N - 1, i));
  draw(i);
  if (mode === '3d') call(`playhead = ${i}; lastTs = null;`);
}
function jump(dir) {
  const i = Math.max(cur, 0);
  let target = dir > 0 ? DAYS.find(d => d > i) : [...DAYS].reverse().find(d => d < i);
  if (target === undefined) target = dir > 0 ? N - 1 : 0;
  goto(target);
}
function stopOwn() { if (ownTimer) { clearInterval(ownTimer); ownTimer = null; } setPlayLabel(false); }
function startOwn() {
  stopOwn(); setPlayLabel(true);
  ownTimer = setInterval(() => { if (cur >= N - 1) { stopOwn(); return; } goto(cur + 1); }, 400 / speed);
}
function setPlayLabel(on) { $('bPlay').innerHTML = on ? ICON_PAUSE : ICON_PLAY; $('bPlay').title = on ? 'Pause' : 'Play'; }
setPlayLabel(false);
$('bPrev').onclick = () => jump(-1);
$('bNext').onclick = () => jump(1);
$('bPlay').onclick = () => { if (follow3d()) call('setPlaying(!playing)'); else if (ownTimer) stopOwn(); else startOwn(); };
$('slider').max = Math.max(0, N - 1);
$('slider').oninput = e => { if (!follow3d()) stopOwn(); goto(+e.target.value); };
function setSpeed(ix) { speedIx = ix; speed = P.speeds[ix][0]; $('bSpeed').textContent = speed + '×'; call(`speed = ${speed}`); if (ownTimer) startOwn(); }
$('bSpeed').onclick = () => setSpeed((speedIx + 1) % P.speeds.length);
$('bSpeed').textContent = speed + '×';

// ---------------------------------------------------------------- 2D plan
const PL = P.plan;
function X0(x) { return x - PL.bounds[0] + 0.6; }
function Y0(z) { return PL.bounds[3] - z + 0.6; }
function planSvg() {
  if (!PL) return '<div class="empty" style="padding:60px 20px">No layout.json: plan unavailable</div>';
  const [x0, z0, x1, z1] = PL.bounds, pad = 0.6, W = x1 - x0 + 2 * pad, H = z1 - z0 + 2 * pad + 0.6;
  const X = X0, Y = Y0;
  const rect = (b, fill, stroke, extra = '') => `<rect x="${X(b[0])}" y="${Y(b[3])}" width="${b[2] - b[0]}" height="${b[3] - b[1]}" fill="${fill}" stroke="${stroke}" stroke-width="0.03" ${extra}/>`;
  let s = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg" font-family="InterMES, Pretendard, system-ui, sans-serif">`;
  PL.platforms.forEach(p => { s += rect(p.box, p.outside ? '#FAFAFB' : '#F7F8F9', 'none', 'rx="0.1"');
    s += `<text x="${X(p.box[0]) + 0.18}" y="${Y(p.box[3]) + 0.45}" font-size="0.3" fill="#9CA3AF" font-weight="600" letter-spacing="0.03">${p.name.toUpperCase()}</text>`; });
  PL.walkways.forEach(w => { s += rect(w, '#F1F2F4', 'none'); });
  PL.rooms.forEach((r, k) => { if (r.key === 'Corridor') return;
    s += rect(r.box, '#FFFFFF', '#D5D9DE', `id="room${k}" rx="0.08"`);
    s += `<text x="${X(r.box[0]) + 0.15}" y="${Y(r.box[1]) - 0.2}" font-size="0.24" fill="#6B7280">${r.label}</text>`; });
  PL.items.forEach((it, k) => { if (it.decor) return;
    const sim = it.unit >= 0;
    s += `<rect id="it${k}" x="${X(it.x - it.w / 2)}" y="${Y(it.z + it.d / 2)}" width="${it.w}" height="${it.d}" rx="0.06" fill="${sim ? '#E5E7EB' : '#F3F4F6'}" stroke="${sim ? 'none' : '#E5E7EB'}" stroke-width="0.03"/>`;
    if (sim) s += `<text id="tx${k}" x="${X(it.x)}" y="${Y(it.z) + 0.11}" font-size="0.28" text-anchor="middle" fill="#1F2328" font-weight="600">${it.name}</text>`; });
  PL.rooms.forEach((r, k) => { if (r.key !== 'Corridor') s += `<g id="rc${k}"></g>`; });
  const legend = '<div id="planLegend">' + sw(P.colors.Running, 'running') + sw(P.colors.Idle, 'idle', 'box-shadow:inset 0 0 0 1px #C9CED4') +
    sw(C.down, 'down') + sw(C.alert, 'needs operator') + sw(C.pm, 'maintenance') + sw(C.run, 'worker busy', 'border-radius:50%') + '</div>';
  return s + '</svg>' + legend + '<div id="planHint">wheel = zoom · drag = move · double-click = fit</div>';
}
function drawPlan(fr) {
  if (!PL) return;
  PL.items.forEach((it, k) => { if (it.decor || it.unit < 0) return;
    const el = document.getElementById('it' + k); if (!el) return;
    const st = fr.mach[it.unit], need = fr.op && fr.op[it.unit] && fr.op[it.unit].length;
    el.setAttribute('fill', need ? C.alert : (P.colors[st] || '#E5E7EB'));
    const tx = document.getElementById('tx' + k); if (tx) tx.setAttribute('fill', need ? C.ink : (P.inks[st] || C.ink)); });
  PL.rooms.forEach((r, k) => { const g = document.getElementById('rc' + k); if (!g || !fr.rooms) return;
    const v = fr.rooms[r.key] || [0, 0, 0, 0], small = (r.box[3] - r.box[1]) < 2.5;
    const bx = small ? X0(r.box[2]) - 0.12 : X0(r.box[0]) + 0.15, by = small ? Y0(r.box[3]) + 0.4 : Y0(r.box[1]) - 0.6;
    const wc = v[1] >= P.queueAlert ? C.alertInk : '#1F2328';
    let h = `<text x="${bx}" y="${by}" font-size="${small ? 0.24 : 0.27}" ${small ? 'text-anchor="end"' : ''} fill="#6B7280"><tspan font-weight="600" fill="#1F2328">${v[0]}</tspan> work · <tspan font-weight="600" fill="${wc}">${v[1]}</tspan> wait</text>`;
    for (let q = 0; q < v[2] + v[3]; q++) {
      const busy = q < v[2];
      h += `<circle cx="${small ? bx - 0.2 - q * 0.4 : bx + 0.18 + q * 0.4}" cy="${small ? by + 0.4 : by - 0.5}" r="0.13" fill="${busy ? C.run : '#FFFFFF'}" stroke="${C.run}" stroke-width="0.045"/>`;
    }
    g.innerHTML = h; });
}
function setMode(m) {
  mode = m;
  $('m3d').classList.toggle('on', m === '3d'); $('m2d').classList.toggle('on', m === '2d');
  ifr.style.visibility = m === '3d' ? 'visible' : 'hidden';
  $('plan').style.display = m === '2d' ? 'block' : 'none';
  stopOwn();
  if (m === '2d') {
    if (!$('plan').innerHTML) $('plan').innerHTML = planSvg();
    call('setPlaying(false)');
    const i = cur; cur = -1; draw(Math.max(i, 0));
  } else {
    call(`playhead = ${Math.max(cur, 0)}; lastTs = null;`);
    buildsKey = ''; pushBuilds(F[Math.max(cur, 0)].t);
  }
}
$('m3d').onclick = () => setMode('3d');
$('m2d').onclick = () => setMode('2d');

function poll() {
  if (!follow3d()) return;
  const ph = call('playhead');
  if (typeof ph === 'number') {
    draw(Math.min(N - 1, Math.max(0, Math.floor(ph + 1e-6))));
    setPlayLabel(!!call('playing'));
  }
}
ifr.addEventListener('load', () => {
  if (typeof call('playhead') !== 'number') sync = false;       // 3D not readable: use the console's own timer
  else call(`speed = ${speed}`);
  buildsKey = ''; setTimeout(() => pushBuilds(F[Math.max(cur, 0)].t), 300);
});
// ---------------------------------------------------------------- windows: orders · schedule · equipment · plates (follow the replay clock)
const VW = P.views;
let WIN = null, wTab = null, selOrder = null, selSeg = null, gRange = 'all', gFuture = true, wDirty = true;
const tClock = t => { if (t == null) return '–'; const d = Math.floor((t + 9) / 24) + 1, hm = (t + 9) % 24;
  let hh = Math.floor(hm), mm = Math.round((hm - hh) * 60); if (mm === 60) { hh += 1; mm = 0; }
  return `D${d} ${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`; };
const dur = h => h == null ? '–' : h < 1 ? Math.round(h * 60) + ' min' : h < 48 ? h.toFixed(1) + ' h' : (h / 24).toFixed(1) + ' d';
const segAt = (segs, t) => { for (const g of segs || []) { if (g[0] <= t && (g[1] == null || t < g[1])) return g; if (g[0] > t) break; } return null; };
const nextAfter = (segs, t) => (segs || []).find(g => g[0] > t) || null;
const STATE_HOT = { Down: C.down, Blocked: C.alert, Maintenance: C.pm };
if (!VW) $('open').style.display = 'none';
function openWin(w) {
  WIN = w; wDirty = true; selSeg = null;
  dropViewer(); $('wSide').innerHTML = ''; $('wSide').classList.toggle('wide', w === 'plates');
  $('win').classList.add('on');
  $('wTitle').textContent = { orders: 'Order ledger', schedule: 'Schedule', equipment: 'Equipment wall', plates: 'Build plates' }[w];
  const tabs = { orders: [['all', 'All'], ['open', 'In progress'], ['late', 'Late'], ['done', 'Shipped']],
                 schedule: [['all', 'All'], ['printer', 'Printers'], ['post', 'Wash & UV'], ['people', 'People']],
                 equipment: [], plates: [['all', 'All'], ['now', 'On printers'], ['wait', 'Waiting'], ['done', 'Printed']] }[w];
  wTab = tabs.length ? tabs[0][0] : null;
  $('wTabs').innerHTML = tabs.map(([k, t]) => `<button data-k="${k}" class="${k === wTab ? 'on' : ''}">${t}</button>`).join('');
  $('wTabs').style.display = tabs.length ? '' : 'none';
  $('wSearch').style.display = w === 'orders' || w === 'plates' ? '' : 'none';
  renderWin();
}
function closeWin() { WIN = null; dropViewer(); $('win').classList.remove('on'); }
$('open').onclick = e => { const b = e.target.closest('button'); if (b) openWin(b.dataset.w); };
$('wClose').onclick = closeWin;
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeWin(); });
$('wTabs').onclick = e => { const b = e.target.closest('button'); if (!b) return; wTab = b.dataset.k;
  $('wTabs').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); wDirty = true; renderWin(); };
$('wSearch').oninput = () => { wDirty = true; renderWin(); };
function renderWin() {
  if (!WIN || cur < 0) return;
  const t = F[cur].t;
  if (WIN === 'orders') ordersView(t); else if (WIN === 'schedule') scheduleView(t); else if (WIN === 'plates') platesView(t); else equipmentView(t);
}

// ---- equipment wall
const KIND_NAME = { printer: 'SLA printer', washing: 'Washer', uv: 'UV curer', uv_curing: 'UV curer' };
const PEOPLE_GROUPS = [['JA', 'Job assignment'], ['PO', 'Printer operators'], ['PP', 'Post-processing'], ['QI', 'Inspection & packing'],
  ['PK', 'Packing'], ['MT', 'Maintenance'], ['AMR', 'Transport robots']];   // [v0.8.3] PO · PK added, others under 'Other staff'
// [v0.8.3] jobs that started and ended between the previous frame and now (wash / UV loads ~10 min fall between 30-60 min frames)
function doneSince(u, t) {
  const t0 = cur > 0 ? F[cur - 1].t : t;
  return t > t0 ? (VW.jobs[u] || []).filter(g => g[0] > t0 && g[1] != null && g[1] <= t).length : 0;
}
// [v0.8.3] busy % per frame from Python (mes_data.busy_series: same definition as the KPIs / Equipment tables, after the warm-up)
function busyShare(name) { const v = (F[cur].busy || {})[name]; return v == null ? null : v; }
const busyTxt = name => { const v = busyShare(name); return v == null ? 'busy –' : `busy ${(100 * v).toFixed(0)}%`; };
function equipmentView(t) {
  const fr = F[cur];
  $('wSub').textContent = `at ${tClock(t)} · click a card for its schedule`;
  $('wSide').classList.remove('on');
  const unitCard = (u, j) => {
    const st = fr.mach[j], op = fr.op && fr.op[j] && fr.op[j].length ? fr.op[j] : null;
    const hc = op ? C.alert : STATE_HOT[st], job = segAt(VW.jobs[u], t), nx = nextAfter(VW.jobs[u], t);
    const prog = job && job[1] != null ? Math.min(1, (t - job[0]) / Math.max(1e-6, job[1] - job[0])) : null;
    const col = op ? C.alert : (P.colors[st] || '#E5E7EB');
    const bp = (PR_PLATES[u] || []).find(q => q[4] <= t && (q[5] == null || t < q[5]));
    const lay = bp ? `layer ${Math.round(plateState(bp, t)[1] * bp[6]).toLocaleString()} / ${bp[6].toLocaleString()} · ` : '';
    return `<div class="ec ${hc ? 'hot' : ''}" style="--hc:${hc || 'transparent'}" data-u="${u}">` +
      `<div class="n">${u}<span>${KIND_NAME[VW.kinds[u]] || VW.kinds[u] || ''}</span></div>` +
      `<div class="s"><i style="background:${col};${st === 'Idle' ? 'box-shadow:inset 0 0 0 1px #C9CED4' : ''}"></i>${op ? 'Needs an operator' : st}</div>` +
      `<div class="j" title="${esc(op ? op.join(' | ') : (job ? job[2] : ''))}">${op ? esc(op[0]) : job ? esc(job[2]) : doneSince(u, t) ? `<span style="color:#6B7280">${doneSince(u, t)} job(s) done since last frame</span>` : '<span style="color:#9CA3AF">no job</span>'}</div>` +
      `<div class="pb"><i style="width:${prog == null ? 0 : (100 * prog).toFixed(0)}%"></i></div>` +
      `<div class="f num"><span>${lay}${job ? (prog == null ? 'running' : `${lay ? '' : (100 * prog).toFixed(0) + '% · '}ends ${tClock(job[1])}`) : nx ? `next ${tClock(nx[0])}` : 'nothing scheduled'}</span>` +
      `<span>${busyTxt(u)}</span></div></div>`;
  };
  const personCard = p => {
    const job = segAt(VW.people[p], t), nx = nextAfter(VW.people[p], t);
    const prog = job && job[1] != null ? Math.min(1, (t - job[0]) / Math.max(1e-6, job[1] - job[0])) : null;
    return `<div class="ec" data-p="${p}"><div class="n">${p}<span>${p.startsWith('AMR') ? 'AMR' : 'worker'}</span></div>` +
      `<div class="s"><i style="background:${job ? C.run : '#E5E7EB'};${job ? '' : 'box-shadow:inset 0 0 0 1px #C9CED4'}"></i>${job ? 'Busy' : 'Free'}</div>` +
      `<div class="j">${job ? esc(job[2]) : '<span style="color:#9CA3AF">no task</span>'}</div>` +
      `<div class="pb"><i style="width:${prog == null ? 0 : (100 * prog).toFixed(0)}%"></i></div>` +
      `<div class="f num"><span>${job ? `ends ${tClock(job[1])}` : nx ? `next ${tClock(nx[0])}` : '–'}</span>` +
      `<span>${busyTxt(p)}</span></div></div>`;
  };
  const pr = P.units.map((u, j) => [u, j]).filter(([u]) => VW.kinds[u] === 'printer');
  const ot = P.units.map((u, j) => [u, j]).filter(([u]) => VW.kinds[u] !== 'printer');
  const grp = (name, n, html) => `<div><div class="sec">${name}<span>${n}</span></div><div class="cards">${html}</div></div>`;
  let h = grp('Printers', pr.length, pr.map(([u, j]) => unitCard(u, j)).join(''));
  if (ot.length) h += grp('Wash &amp; UV', ot.length, ot.map(([u, j]) => unitCard(u, j)).join(''));
  const ppl = Object.keys(VW.people).sort();
  const seen = new Set();
  for (const [pre, name] of PEOPLE_GROUPS) {
    const g = ppl.filter(p => p.startsWith(pre) && !seen.has(p));
    g.forEach(p => seen.add(p));
    if (g.length) h += grp(name, g.length, g.map(personCard).join(''));
  }
  const rest = ppl.filter(p => !seen.has(p));
  if (rest.length) h += grp('Other staff', rest.length, rest.map(personCard).join(''));
  $('wMain').innerHTML = `<div class="grps">${h}</div>`;
}
$('wMain').addEventListener('click', e => {
  const c = e.target.closest('.ec'); if (c && WIN === 'equipment') {
    const row = c.dataset.u || c.dataset.p;
    openWin('schedule'); selSeg = { row, focus: true }; renderWin(); return; }
  const r = e.target.closest('tr.r'); if (r && WIN === 'orders') { selOrder = r.dataset.o; renderWin(); return; }
  if (r && WIN === 'plates') { if (selPlate !== r.dataset.p) { selFocus = null; pvFollow = true; } selPlate = r.dataset.p; renderWin(); return; }
  const g = e.target.closest('[data-g]'); if (g && WIN === 'schedule') { const [row, k] = g.dataset.g.split('|'); selSeg = { row, k: +k }; renderWin(); }
});

// ---- order ledger
function orderStatus(o, t) {
  if (o[6] != null && o[6] <= t) return o[6] <= o[5] + 1e-9 ? ['On time', 'ok'] : ['Shipped late', 'late'];
  return o[5] < t ? ['Late', 'late'] : ['In progress', ''];
}
function ordersView(t) {
  const q = $('wSearch').value.trim().toLowerCase();
  const rows = VW.orders.filter(o => o[4] <= t).filter(o => {
    const [, cls] = orderStatus(o, t), done = o[6] != null && o[6] <= t;
    if (wTab === 'open' && done) return false; if (wTab === 'done' && !done) return false;
    if (wTab === 'late' && cls !== 'late') return false;
    return !q || (o[0] + ' ' + o[2] + ' ' + o[8]).toLowerCase().includes(q); }).reverse();
  const arrived = VW.orders.filter(o => o[4] <= t).length;
  $('wSub').textContent = `${rows.length} of ${arrived} orders received by ${tClock(t)} · newest first · click a row`;
  const stageNow = o => nowLabel(o, t);
  $('wMain').innerHTML = `<table class="ot"><thead><tr><th>Order</th><th></th><th>Part</th><th class="num">Qty</th><th>Received</th>` +
    `<th>Due</th><th>Shipped</th><th class="num">Lead</th><th>Now</th><th>Status</th></tr></thead><tbody>` +
    rows.map(o => { const [st, cls] = orderStatus(o, t), done = o[6] != null && o[6] <= t;
      return `<tr class="r ${o[0] === selOrder ? 'sel' : ''}" data-o="${o[0]}"><td class="num"><b style="font-weight:500">${o[0]}</b></td>` +
        `<td>${o[1] ? '<span class="pill u">URGENT</span>' : ''}</td><td>${esc(o[2])}</td><td class="num">${o[3]}</td>` +
        `<td class="num">${tClock(o[4])}</td><td class="num">${tClock(o[5])}</td><td class="num">${done ? tClock(o[6]) : ''}</td>` +
        `<td class="num">${done ? dur(o[6] - o[4]) : ''}</td><td style="color:#6B7280">${esc(stageNow(o))}</td>` +
        `<td><span class="pill ${cls}">${st}</span></td></tr>`; }).join('') + '</tbody></table>' +
    (rows.length ? '' : '<div class="empty" style="padding:20px 8px">No orders match</div>');
  const o = VW.orders.find(x => x[0] === selOrder && x[4] <= t);
  $('wSide').classList.toggle('on', !!o);
  if (o) { const [top, pv, body] = slots(), [a, b] = orderDetail(o, t).split('<!--pv-->');
    top.innerHTML = a; body.innerHTML = b; orderPartPv(o, t, pv); }
}
function waitingFor(o, nxt, t) {
  if (!nxt) { const last = o[9].filter(s => s[3] <= t).pop();
    if (!last || last[0] === 'Job assignment') nxt = ['Printing']; else return 'Waiting'; }
  if (nxt[0] === 'Printing') return o[10] == null || o[10] > t ? 'Waiting for the plate to fill' : 'Waiting for a printer';
  return `Waiting for ${nxt[0].toLowerCase()}`;
}
function nowLabel(o, t) {
  if (o[6] != null && o[6] <= t) return 'Shipped';
  const act = o[9].find(s => s[3] <= t && (s[4] == null || s[4] > t));
  if (act) return act[0];
  return waitingFor(o, o[9].find(s => s[3] > t), t);
}
function orderDetail(o, t) {
  const [st, cls] = orderStatus(o, t), done = o[6] != null && o[6] <= t, end = done ? o[6] : t;
  const steps = o[9];
  let work = 0, items = [], prevEnd = o[4], stage = -2;
  const waitRow = (a, b, label) => { const h = Math.min(b, t) - a; if (h > 0.05)
    items.push(`<div class="tst wait"><div class="a ${h >= 8 ? 'long' : ''}"><span>${label}</span><span class="num">${dur(h)}</span></div></div>`); };
  for (const s of steps) {
    if (s[3] > t) break;
    if (s[1] !== stage && s[1] >= 0) { stage = s[1]; items.push(`<div class="stg">${esc(P.stages[stage] || '')}</div>`); }
    if (s[0] === 'Printing' && o[10] != null && o[10] > prevEnd) { waitRow(prevEnd, o[10], 'Waiting for the plate to fill'); waitRow(o[10], s[3], 'Waiting for a printer'); }
    else waitRow(prevEnd, s[3], 'Waiting');
    const running = s[4] == null || s[4] > t, e = running ? t : s[4];
    work += e - s[3];
    items.push(`<div class="tst ${running ? 'now' : 'done'}"><div class="a"><b>${esc(s[0])}</b><span class="num">${dur(e - s[3])}${running ? ' so far' : ''}</span></div>` +
      `<div class="b num">${tClock(s[3])}${s[2] ? ' · ' + esc(s[2]) : ''}${running ? ' · in progress' : ''}</div></div>`);
    prevEnd = Math.max(prevEnd, e);
  }
  if (!done) { const nxt = steps.find(s => s[3] > t);
    const lastDone = steps.filter(x => x[3] <= t).pop(), toPrint = nxt ? nxt[0] === 'Printing' : (!lastDone || lastDone[0] === 'Job assignment');
    if (toPrint && o[10] != null && o[10] <= t && o[10] > prevEnd) {
      waitRow(prevEnd, o[10], 'Waiting for the plate to fill'); waitRow(o[10], t, 'Waiting for a printer'); }
    else waitRow(prevEnd, t, waitingFor(o, nxt, t));
    if (nxt) items.push(`<div class="tst future"><div class="a"><b>${esc(nxt[0])}</b><span>next</span></div></div>`); }
  else items.push(`<div class="tst done"><div class="a"><b>Shipped</b><span class="num">${tClock(o[6])}</span></div></div>`);
  const lead = end - o[4], left = o[5] - t;
  return `<div class="dh"><h3>${o[0]} <span class="pill ${cls}">${st}</span>${o[1] ? '<span class="pill u">URGENT</span>' : ''}</h3>` +
    `<div class="m">${esc(o[2])} · qty ${o[3]}${o[7] ? ` · ${o[7]} reprint${o[7] > 1 ? 's' : ''}` : ''}<br>` +
    `Received ${tClock(o[4])} · due ${tClock(o[5])}${o[8] ? ` · plate ${esc(o[8])}` : ''}</div></div>` +
    `<div class="sum"><div><b class="num">${dur(lead)}</b><span>${done ? 'lead time' : 'so far'}</span></div>` +
    `<div><b class="num">${dur(work)}</b><span>in work</span></div>` +
    `<div><b class="num ${!done && left < 0 ? 'bad' : ''}">${done ? dur(Math.max(0, lead - work)) : left < 0 ? dur(-left) + ' late' : dur(left)}</b>` +
    `<span>${done ? 'waiting / moving' : left < 0 ? 'past due' : 'to due date'}</span></div></div>` +
    `<!--pv--><div class="sec">Process progress</div><div class="tlx">${items.join('')}</div>`;
}

// ---- build plates: part shapes, plate layout, layer slice (3D viewer lives in the 3D page: makePartViewer) [v0.8.1]
const PLATES = VW ? (VW.plates || []) : [];
const PLATE = Object.fromEntries(PLATES.map(p => [p[0], p]));
const SUPMM = (VW && VW.supportMm) || 6, LAYER = (VW && VW.layerMm) || 0.1, SIDE = (VW && VW.plateSide) || 600;
const CAT = (VW && VW.catalog) || {};
const kindName = k => (CAT[k] || [k || 'Part'])[0];
const SHAPE_NOTE = '<div class="pnote">Shapes are illustrative, drawn from the part type. Size, layout on the plate and layer count come from the model.</div>';
const PR_PLATES = {};
PLATES.forEach(p => { if (p[2] && p[4] != null) (PR_PLATES[p[2]] = PR_PLATES[p[2]] || []).push(p); });
Object.values(PR_PLATES).forEach(a => a.sort((x, y) => x[4] - y[4]));
let selPlate = null, selFocus = null, pvFollow = true, pvLayer = 0, PV = null, buildsKey = '';
// [v0.8.3] layers grow only while the printer is Running (p[11] = its Running intervals for this plate): 0 during setup /
// vat change, paused out of hours when unattended printing is off. Fraction = Running time so far / total Running time
function plateState(p, t) {
  if (p[4] == null || p[4] > t) return ['wait', 0];
  if (p[5] != null && p[5] <= t) return ['done', 1];
  const segs = p[11] || [[p[10] == null ? p[4] : p[10], p[5] ?? VW.end]];
  let tot = 0, got = 0;
  for (const [a, b] of segs) { const e = b ?? VW.end; tot += Math.max(0, e - a); got += Math.max(0, Math.min(t, e) - a); }
  return ['print', tot > 0 ? Math.min(1, got / tot) : 0];
}
const plateH = p => p[7] + SUPMM;
const plateParts = p => p[9].map(q => q.slice(0, 8));
function phaseAt(u, t) { for (const g of (VW.phases[u] || [])) { if (g[1] <= t && (g[2] == null || t < g[2])) return g[0]; if (g[1] > t) break; } return 'Idle'; }
// what each printer holds now: printing (platform in the vat) or a finished plate waiting to be taken out
function buildsAt(t) {
  const out = {};
  for (const u in PR_PLATES) {
    const list = PR_PLATES[u];
    let p = list.find(q => q[4] <= t && (q[5] == null || t < q[5]));
    if (p) { out[u] = { id: p[0], resin: p[1], side: SIDE, sup: SUPMM, parts: plateParts(p), built: plateState(p, t)[1] * plateH(p), done: false }; continue; }
    // [v0.8.3] a finished plate stays on the printer only while Blocked (no empty platform). Otherwise the model swaps the
    // platform at once and the plate waits off the printer, so a Waiting / Idle printer holds nothing
    const last = list.filter(q => q[5] != null && q[5] <= t).pop(), ph = phaseAt(u, t);
    if (last && ph === 'Blocked') out[u] = { id: last[0], resin: last[1], side: SIDE, sup: SUPMM, parts: plateParts(last), built: null, done: true };
  }
  for (const u of P.units) {                     // washer / UV curer: only the parts of the load running now
    if (VW.kinds[u] === 'printer') continue;
    const job = segAt(VW.jobs[u], t), lid = job ? String(job[2]).split(' ')[0] : null, p = lid ? PLATE[lid.split('-')[0]] : null;
    if (!p) continue;
    const inLoad = new Set((VW.loads || {})[lid] || []);  // [v0.8.3] the model splits a plate into loads (≤10 wash / ≤15 UV), failed prints left out
    const parts = inLoad.size ? p[9].filter(q => inLoad.has(q[9])).map(q => q.slice(0, 8)) : plateParts(p);
    out[u] = { id: lid + '@' + u, resin: p[1], side: SIDE, sup: SUPMM, parts, built: null, done: true };
  }
  return out;
}
function pushBuilds(t) {
  if (!PLATES.length || mode !== '3d') return;
  const b = buildsAt(t), key = JSON.stringify(Object.entries(b).map(([u, v]) => [u, v.id, v.done, v.built == null ? -1 : Math.round(v.built * 2)]));
  if (key === buildsKey) return;
  if (call(`typeof setBuilds === 'function' ? (setBuilds(${JSON.stringify(b)}), 1) : 0`) === 1) buildsKey = key;
}
function dropViewer() { if (PV) { try { PV.v.dispose(); } catch (e) { } PV.cv.remove(); PV = null; } }
function viewerFor(host, key, spec, h, onPick) {
  if (PV && PV.key === key && PV.cv.isConnected) return PV.v;
  dropViewer();
  let make = null; try { make = w3().makePartViewer; } catch (e) { }
  if (!make) return null;
  const cv = document.createElement('canvas'); cv.className = 'pv3'; cv.style.height = h + 'px'; host.appendChild(cv);
  try { const v = make(cv, { onPick }); v.show(spec); PV = { key, v, cv }; return v; }
  catch (e) { cv.remove(); return null; }
}
function slots() {
  if (!$('sTop')) { dropViewer(); $('wSide').innerHTML = '<div id="sTop"></div><div id="sPv"></div><div id="sBody"></div>'; }
  return [$('sTop'), $('sPv'), $('sBody')];
}
// layer contour (from the 3D shapes) drawn as a 2D slice of the whole plate
function drawSlice(cv, p, segs, z, focus) {
  const dpr = Math.min(2, window.devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const x = cv.getContext('2d'); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, W, H);
  const m = 10, sc = Math.min(W - 2 * m, H - 2 * m) / SIDE, ox = (W - SIDE * sc) / 2, oy = (H - SIDE * sc) / 2;
  const X = v => ox + v * sc, Y = v => oy + (SIDE - v) * sc;
  x.fillStyle = '#F7F8F9'; x.fillRect(ox, oy, SIDE * sc, SIDE * sc);
  x.strokeStyle = '#E8EAED'; x.lineWidth = 1;
  for (let g = 50; g < SIDE; g += 50) { x.beginPath(); x.moveTo(X(g), oy); x.lineTo(X(g), oy + SIDE * sc); x.moveTo(ox, Y(g)); x.lineTo(ox + SIDE * sc, Y(g)); x.stroke(); }
  x.strokeStyle = '#C9CED4'; x.strokeRect(ox, oy, SIDE * sc, SIDE * sc);
  for (const q of p[9]) { if (q[2] == null) continue;
    const f = q[0] === focus; x.setLineDash(f ? [] : [4, 3]); x.strokeStyle = f ? '#137A79' : '#B9BFC6'; x.lineWidth = f ? 1.5 : 1;
    x.strokeRect(X(q[2]), Y(q[3] + q[5]), q[4] * sc, q[5] * sc);
    if (q[3] + q[5] > z - SUPMM && z < SUPMM) { x.fillStyle = 'rgba(22,181,166,.22)'; x.fillRect(X(q[2]), Y(q[3] + q[5]), q[4] * sc, q[5] * sc); } }
  x.setLineDash([]);
  x.lineCap = 'round';
  for (const s of segs) { x.strokeStyle = s[4] ? '#0E5E5D' : '#16B5A6'; x.lineWidth = s[4] ? 2.2 : 1.6;
    x.beginPath(); x.moveTo(X(s[0]), Y(s[1])); x.lineTo(X(s[2]), Y(s[3])); x.stroke(); }
}
function plateStatus(p, t) {
  const [st, f] = plateState(p, t);
  return st === 'wait' ? ['Waiting for a printer', ''] : st === 'print' ? [`Printing ${(100 * f).toFixed(0)}%`, 'ok'] : ['Printed', 'done'];
}
function platesView(t) {
  const q = $('wSearch').value.trim().toLowerCase();
  const seen = PLATES.filter(p => p[3] <= t);
  const rows = seen.filter(p => { const st = plateState(p, t)[0];
    if (wTab === 'now' && st !== 'print') return false; if (wTab === 'wait' && st !== 'wait') return false; if (wTab === 'done' && st !== 'done') return false;
    return !q || (p[0] + ' ' + p[1] + ' ' + (p[2] || '') + ' ' + p[9].map(x => x[0] + ' ' + kindName(x[1])).join(' ')).toLowerCase().includes(q); }).reverse();
  if (!selPlate || !PLATE[selPlate] || PLATE[selPlate][3] > t)
    selPlate = (rows.find(p => plateState(p, t)[0] === 'print') || rows[0] || seen[seen.length - 1] || [null])[0];
  $('wSub').textContent = `${rows.length} of ${seen.length} plates closed by ${tClock(t)} · click a row · plate ${SIDE.toFixed(0)} × ${SIDE.toFixed(0)} mm`;
  $('wMain').innerHTML = `<table class="ot"><thead><tr><th>Plate</th><th>Resin</th><th>Printer</th><th class="num">Parts</th><th class="num">Fill</th>` +
    `<th class="num">Height</th><th class="num">Layers</th><th>Start</th><th>End</th><th>Status</th></tr></thead><tbody>` +
    rows.map(p => { const [st, cls] = plateStatus(p, t), fill = p[9].reduce((a, x) => a + x[4] * x[5], 0) / (SIDE * SIDE);
      return `<tr class="r ${p[0] === selPlate ? 'sel' : ''}" data-p="${p[0]}"><td><b style="font-weight:500">${p[0]}</b>${p[8] ? ' <span class="pill u">URGENT</span>' : ''}</td>` +
        `<td>${esc(p[1])}</td><td>${p[2] || ''}</td><td class="num">${p[9].length}</td><td class="num">${(100 * fill).toFixed(0)}%</td>` +
        `<td class="num">${p[7].toFixed(0)} mm</td><td class="num">${p[6].toLocaleString()}</td><td class="num">${p[4] == null || p[4] > t ? '' : tClock(p[4])}</td>` +
        `<td class="num">${p[5] == null || p[4] > t ? '' : tClock(p[5])}</td><td><span class="pill ${cls}">${st}</span></td></tr>`; }).join('') + '</tbody></table>' +
    (rows.length ? '' : '<div class="empty" style="padding:20px 8px">No plates match</div>');
  const p = PLATE[selPlate];
  $('wSide').classList.toggle('on', !!p);
  if (!p) return;
  const [top, pv, body] = slots();
  const [st, f] = plateState(p, t), [stl, cls] = plateStatus(p, t), N = p[6];
  const fill = p[9].reduce((a, x) => a + x[4] * x[5], 0) / (SIDE * SIDE);
  top.innerHTML = `<div class="dh"><h3>${p[0]} <span class="pill ${cls}">${stl}</span>${p[8] ? '<span class="pill u">URGENT</span>' : ''}</h3>` +
    `<div class="m">${esc(p[1])} resin · ${p[2] ? 'printer ' + p[2] : 'no printer yet'} · ${p[9].length} part${p[9].length > 1 ? 's' : ''} · fill ${(100 * fill).toFixed(0)}%<br>` +
    `${N.toLocaleString()} layers of ${LAYER} mm (${SUPMM} mm supports + ${p[7].toFixed(0)} mm part) · ` +
    (p[4] == null || p[4] > t ? `closed ${tClock(p[3])}` : `${tClock(p[4])} → ${tClock(p[5])}`) + '</div></div>';
  const key = 'plate:' + p[0] + ':' + (selFocus || '');
  if (!PV || PV.key !== key || !PV.cv.isConnected) {
    pv.innerHTML = '<div class="sec">Plate in 3D<span>drag = rotate · right-drag = move · wheel = zoom · click a part</span></div><div id="pvHost"></div>' +
      `<div class="pvbar"><input type="range" id="pvLayer" min="0" max="${N}" step="1"><span id="pvTxt" class="num"></span>` +
      `<label><input type="checkbox" id="pvFollow" ${pvFollow ? 'checked' : ''}> follow replay</label></div>` +
      '<div class="sec">Layer slice<span>what the laser draws on this layer</span></div><canvas id="pvSlice"></canvas>' + SHAPE_NOTE;
    const v = viewerFor($('pvHost'), key, { side: SIDE, sup: SUPMM, resin: p[1], parts: plateParts(p), focus: selFocus }, 270,
      oid => { selFocus = oid === selFocus ? null : oid; renderWin(); });
    if (!v) $('pvHost').innerHTML = '<div class="empty" style="padding:8px 0">3D preview needs the WebGL 3D engine. The slice below shows the plate layout.</div>';
    $('pvLayer').oninput = e => { pvFollow = false; $('pvFollow').checked = false; pvLayer = +e.target.value; updatePlatePv(p, t); };
    $('pvFollow').onchange = e => { pvFollow = e.target.checked; renderWin(); };
  }
  updatePlatePv(p, t);
  body.innerHTML = `<div class="sec">Parts on this plate</div>` + p[9].map(x => {
    const o = VW.orders.find(r => r[0] === x[0]), w = x[7] ? x[5] : x[4], d = x[7] ? x[4] : x[5];
    return `<div class="prow ${x[0] === selFocus ? 'sel' : ''}" data-focus="${x[0]}"><b class="num">${x[0]}</b>${o && o[1] ? '<span class="pill u">URGENT</span>' : ''}` +
      `${x[8] ? '<span class="pill">reprint</span>' : ''}<span class="k">${esc(kindName(x[1]))}</span>` +
      `<span class="num dim">${w.toFixed(0)} × ${d.toFixed(0)} × ${x[6].toFixed(0)} mm</span>` +
      `<button class="lnk" data-order="${x[0]}">Order ›</button></div>`; }).join('');
}
function updatePlatePv(p, t) {
  const [st, f] = plateState(p, t), N = p[6];
  if (pvFollow) pvLayer = st === 'print' ? Math.round(f * N) : N;
  const z = pvLayer * LAYER, full = pvLayer >= N;
  if (PV && PV.key.startsWith('plate:' + p[0] + ':') && PV.v.level !== (full ? null : z)) PV.v.setLevel(full ? null : z);
  const sl = $('pvLayer'); if (sl && document.activeElement !== sl) sl.value = pvLayer;
  const zz = Math.max(0, Math.min(N, Math.max(1, pvLayer))) * LAYER - LAYER / 2;
  $('pvTxt').textContent = `Layer ${pvLayer.toLocaleString()} / ${N.toLocaleString()} · ${z.toFixed(1)} mm` +
    (z < SUPMM && pvLayer ? ' · supports' : !full ? '' : st === 'wait' && pvFollow ? ' · not started' : ' · finished');
  const cv = $('pvSlice'); if (!cv) return;
  const key = p[0] + ':' + pvLayer + ':' + (selFocus || '') + ':' + (PV ? 1 : 0);
  if (cv.dataset.k === key) return; cv.dataset.k = key;
  const segs = PV && PV.key.startsWith('plate:' + p[0] + ':') ? PV.v.slice(Math.min(zz, N * LAYER - 0.01)) : [];
  drawSlice(cv, p, segs, zz, selFocus);
}
// part preview in the order detail (one part, same shape as on the plate)
function orderPart(o, t) {
  const ids = (o[8] || '').split(' ').filter(Boolean).filter(b => PLATE[b] && PLATE[b][3] <= t);
  const p = ids.length ? PLATE[ids[ids.length - 1]] : null, q = p ? p[9].find(x => x[0] === o[0]) : null;
  if (q) return { p, part: [q[0], q[1], 0, 0, q[7] ? q[5] : q[4], q[7] ? q[4] : q[5], q[6], 0] };
  const g = o[11]; if (!g) return null;
  const w = g[1] || Math.sqrt(g[4] || 100), d = g[2] || Math.sqrt(g[4] || 100);
  return { p: null, part: [o[0], g[0], 0, 0, w, d, g[3] || 20, 0] };
}
function orderPartPv(o, t, host) {
  const op = orderPart(o, t);
  if (!op) { host.innerHTML = ''; dropViewer(); return; }
  const { p, part } = op, key = 'part:' + o[0] + ':' + part[1] + ':' + part[4].toFixed(1);
  if (!PV || PV.key !== key || !PV.cv.isConnected) {
    host.innerHTML = `<div class="sec">Part<span>drag = rotate · wheel = zoom</span></div><div id="pvHost"></div>` +
      `<div class="pcap"><b>${esc(kindName(part[1]))}</b><span class="num">${part[4].toFixed(0)} × ${part[5].toFixed(0)} × ${part[6].toFixed(0)} mm` +
      ` · ${Math.ceil((part[6] + SUPMM) / LAYER).toLocaleString()} layers</span><span id="pcNow"></span>` +
      (p ? `<button class="lnk" data-plate="${p[0]}">Plate ${p[0]} ›</button>` : '') + '</div>' + SHAPE_NOTE;
    const v = viewerFor($('pvHost'), key, { side: Math.max(part[4], part[5]) * 1.4, sup: SUPMM, resin: (CAT[part[1]] || [])[1] || (p && p[1]), parts: [part], single: true }, 210);
    if (!v) $('pvHost').innerHTML = '<div class="empty" style="padding:4px 0">3D preview needs the WebGL 3D engine.</div>';
  }
  let lv = null, now = '';
  if (p) { const [st, f] = plateState(p, t);
    if (st === 'wait') { lv = 0; now = ' · not printed yet'; }
    else if (st === 'print') { lv = f * plateH(p); now = ` · printing, layer ${Math.round(f * p[6]).toLocaleString()} of ${p[6].toLocaleString()}`; } }
  else now = ' · not on a plate yet';
  if (PV && PV.key === key && PV.v.level !== lv) PV.v.setLevel(lv);
  const el = $('pcNow'); if (el) el.textContent = now;
}
$('wSide').addEventListener('click', e => {
  const a = e.target.closest('[data-plate]'); if (a) { selPlate = a.dataset.plate; selFocus = WIN === 'orders' ? selOrder : selFocus; pvFollow = true; openWin('plates'); return; }
  const o = e.target.closest('[data-order]'); if (o) { selOrder = o.dataset.order; openWin('orders'); return; }
  const f = e.target.closest('[data-focus]'); if (f && WIN === 'plates') { selFocus = f.dataset.focus === selFocus ? null : f.dataset.focus; renderWin(); }
});

// ---- schedule (gantt)
const G_STATE = ['Running', 'Setup', 'Waiting', 'Blocked', 'Down', 'Maintenance'];
function scheduleView(t) {
  const end = VW.end, rows = [];
  const units = P.units.filter(u => wTab === 'all' || (wTab === 'printer' && VW.kinds[u] === 'printer') || (wTab === 'post' && VW.kinds[u] !== 'printer'));
  if (wTab !== 'people') units.forEach(u => rows.push({ id: u, unit: true }));
  if (wTab === 'all' || wTab === 'people') Object.keys(VW.people).sort().forEach(p => rows.push({ id: p, unit: false }));
  const T0 = VW.start || 0;                 // [v0.8.3] end of the warm-up (not replayed)
  let t0 = T0, t1 = end;
  if (gRange === 'now') { t0 = Math.max(T0, t - 36); t1 = Math.min(end, t0 + 96); t0 = Math.max(T0, t1 - 96); }
  const W = Math.max(600, $('wMain').clientWidth - 36), LBL = 72, RH = 26, H = rows.length * RH + 28;
  const x = v => LBL + (W - LBL) * (v - t0) / Math.max(1e-6, t1 - t0);
  const lim = gFuture ? t1 : Math.min(t, t1);
  let s = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" font-family="InterMES, system-ui, sans-serif">`;
  // day grid
  for (let d = 0; d * 24 - 9 <= t1; d++) { const tt = d * 24 - 9 + 24; if (tt < t0 || tt > t1) continue;
    s += `<line x1="${x(tt)}" x2="${x(tt)}" y1="0" y2="${rows.length * RH}" stroke="#EEF0F2"/>` +
         `<text x="${x(tt) + 3}" y="${rows.length * RH + 14}" font-size="12" fill="#9CA3AF">D${d + 2}</text>`; }
  rows.forEach((r, k) => {
    const y = k * RH;
    s += `<text x="0" y="${y + 15}" font-size="13" fill="${selSeg && selSeg.row === r.id ? '#137A79' : '#3D434B'}" font-weight="${selSeg && selSeg.row === r.id ? 600 : 500}">${r.id}</text>`;
    s += `<rect x="${LBL}" y="${y + 4}" width="${W - LBL}" height="${RH - 8}" fill="#F7F8F9" rx="2"/>`;
    const segs = r.unit ? VW.phases[r.id] : VW.people[r.id];
    (segs || []).forEach((g, gi) => {
      const a = r.unit ? g[1] : g[0], b0 = r.unit ? g[2] : g[1], b = Math.min(b0 == null ? end : b0, lim);
      if (b <= t0 || a >= t1 || b <= a) return;
      const st = r.unit ? g[0] : 'Running'; if (r.unit && st === 'Idle') return;
      const col = r.unit ? (P.colors[st] || '#E5E7EB') : C.run, sel = selSeg && selSeg.row === r.id && selSeg.k === gi;
      const xa = x(Math.max(a, t0)), xb = x(Math.min(b, t1));
      s += `<rect data-g="${r.id}|${gi}" x="${xa}" y="${y + 4}" width="${Math.max(1, xb - xa)}" height="${RH - 8}" fill="${col}" rx="1.5"` +
           `${sel ? ' stroke="#137A79" stroke-width="2"' : ''} style="cursor:pointer"><title>${r.id} · ${r.unit ? st : esc(g[2])} · ${tClock(a)} → ${b0 == null ? 'open' : tClock(b0)}</title></rect>`;
    });
  });
  if (t >= t0 && t <= t1) s += `<line x1="${x(t)}" x2="${x(t)}" y1="0" y2="${rows.length * RH}" stroke="#137A79" stroke-width="1.5"/>` +
    `<text x="${x(t) + 4}" y="${rows.length * RH + 24}" font-size="12" fill="#137A79" font-weight="600">${tClock(t)}</text>`;
  s += '</svg>';
  const key = G_STATE.map(k => `<span><i style="background:${P.colors[k]}"></i>${k.toLowerCase()}</span>`).join('') +
    `<span><i style="background:${C.run}"></i>person busy</span>` +
    `<label><input type="checkbox" id="gNow" ${gRange === 'now' ? 'checked' : ''}> 4 days around now</label>` +
    `<label><input type="checkbox" id="gFut" ${gFuture ? 'checked' : ''}> include what comes later</label>`;
  $('wSub').textContent = `${rows.length} rows · ${tClock(t0)} → ${tClock(t1)} · click a bar`;
  $('wMain').innerHTML = `<div class="gk">${key}</div><div id="gant">${s}</div>`;
  $('gNow').onchange = e => { gRange = e.target.checked ? 'now' : 'all'; renderWin(); };
  $('gFut').onchange = e => { gFuture = e.target.checked; renderWin(); };
  // detail
  let side = '';
  if (selSeg) {
    const r = rows.find(q => q.id === selSeg.row);
    if (r) {
      const segs = r.unit ? VW.phases[r.id] : VW.people[r.id];
      const g = selSeg.k != null ? segs[selSeg.k] : null;
      side = `<div class="dh"><h3>${r.id}</h3><div class="m">${r.unit ? (KIND_NAME[VW.kinds[r.id]] || '') : 'worker'} · ${busyTxt(r.id)} up to ${tClock(t)}</div></div>`;
      if (g) {
        const a = r.unit ? g[1] : g[0], b = r.unit ? g[2] : g[1];
        const job = r.unit ? segAt(VW.jobs[r.id], a + 1e-6) : g;
        side += `<div class="sec">Selected</div><div class="tlx"><div class="tst done"><div class="a"><b>${r.unit ? g[0] : esc(g[2])}</b>` +
          `<span class="num">${dur((b == null ? VW.end : b) - a)}</span></div><div class="b num">${tClock(a)} → ${b == null ? 'open' : tClock(b)}</div></div>` +
          (r.unit && job ? `<div class="tst done"><div class="a"><b>Job</b><span>${esc(job[2])}</span></div><div class="b num">${tClock(job[0])} → ${tClock(job[1])}</div></div>` : '') + '</div>';
      }
      const list = r.unit ? (VW.jobs[r.id] || []) : segs;
      const near = list.filter(j => j[1] == null || j[1] >= t).slice(0, 6);
      side += `<div class="sec">Now and next</div><div class="tlx">` + (near.length ? near.map(j =>
        `<div class="tst ${j[0] <= t ? 'now' : 'future'}"><div class="a"><b>${esc(j[2])}</b><span class="num">${dur((j[1] ?? VW.end) - j[0])}</span></div>` +
        `<div class="b num">${tClock(j[0])} → ${j[1] == null ? 'open' : tClock(j[1])}</div></div>`).join('') : '<div class="empty">Nothing scheduled</div>') + '</div>';
    }
  }
  $('wSide').classList.toggle('on', !!side); $('wSide').innerHTML = side;
}

// ---- plan: wheel = zoom, drag = move, double-click = fit
(() => {
  let vb = null, base = null, drag = null;
  const svgEl = () => $('plan').querySelector('svg');
  const apply = () => { const s = svgEl(); if (s && vb) s.setAttribute('viewBox', vb.join(' ')); };
  const init = () => { const s = svgEl(); if (!s) return false; if (!base) { base = s.getAttribute('viewBox').split(' ').map(Number); vb = base.slice(); } return true; };
  $('plan').addEventListener('wheel', e => { if (!init()) return; e.preventDefault();
    const s = svgEl(), r = s.getBoundingClientRect(), k = Math.exp(e.deltaY * 0.0015);
    const fx = (e.clientX - r.left) / r.width, fy = (e.clientY - r.top) / r.height;
    const nw = Math.min(base[2] * 1.5, Math.max(base[2] * 0.12, vb[2] * k)), nh = nw * vb[3] / vb[2];
    vb = [vb[0] + (vb[2] - nw) * fx, vb[1] + (vb[3] - nh) * fy, nw, nh]; apply(); }, { passive: false });
  $('plan').addEventListener('pointerdown', e => { if (!init()) return; drag = [e.clientX, e.clientY]; svgEl().classList.add('drag'); $('plan').setPointerCapture(e.pointerId); });
  $('plan').addEventListener('pointermove', e => { if (!drag) return; const s = svgEl(), r = s.getBoundingClientRect();
    const sc = Math.max(vb[2] / r.width, vb[3] / r.height);
    vb[0] -= (e.clientX - drag[0]) * sc; vb[1] -= (e.clientY - drag[1]) * sc; drag = [e.clientX, e.clientY]; apply(); });
  $('plan').addEventListener('pointerup', () => { drag = null; const s = svgEl(); if (s) s.classList.remove('drag'); });
  $('plan').addEventListener('dblclick', () => { if (init()) { vb = base.slice(); apply(); } });
})();

draw(0);
setInterval(poll, 150);
</script>
</body></html>
"""
