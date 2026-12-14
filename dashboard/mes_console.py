# -*- coding: utf-8 -*-
"""
MES 콘솔 화면용 HTML 조각 (dashboard/mes_app.py 에서 components.html / st.markdown 으로 띄움).

  console_html(...)   현황 화면: 왼쪽 공정 흐름·KPI·설비, 가운데 기존 3D Replay(replay3d.py 출력 그대로 + 어두운 색만 덮어씀),
                      오른쪽 납기 위험·이벤트 피드. 3D 재생 위치(playhead)를 읽어 양옆 패널이 같은 시각으로 바뀜
  topbar_html(...)    맨 위 띠 (브랜드 · 실행 조건 · 종료 시각)
  plate_svg(...)      빌드 플레이트 배치 그림
  route_html(...)     주문 1건의 공정 진행 단계
  MES_CSS             Streamlit 화면 전체에 입히는 링크솔루션 홈페이지 색 스타일 (밝은 바탕 · 청록 · 보라 포인트)

기존 replay3d.py 는 고치지 않음 — 만들어 준 HTML 문자열에 <style>/<script> 를 덧붙이기만 한다. 화면 글자는 영어.
"""
import html
import json

from dashboard.replay3d import _U, equipment_payload, load_layout, replay3d_html, site_payload

# 장비 상태 색 — 링크솔루션 홈페이지 색(청록 #3AACAC 계열, 보라 #7161AC)에 맞춤. 고장·PM·Blocked 는 의미색(빨강·주황·노랑)
MES_STATE_COLORS = {"Running": "#3AACAC", "Setup": "#5BCCC7", "Idle": "#C7C7C7", "Waiting": "#9F9F9F",
                    "Blocked": "#E0B12E", "Down": "#D64545", "Maintenance": "#E89B3C"}
FEED_COLORS = {"urgent": "#7161AC", "done": "#2E9E6B", "late": "#D64545", "plan": "#137A79", "print": "#137A79",
               "alarm": "#C98A12"}

MES_CSS = """
<style>
  :root { --mes-bg:#F7F7F7; --mes-panel:#FFFFFF; --mes-line:#EAEAEA; --mes-ink:#1E1E1E; --mes-muted:#7A7A7A;
          --mes-accent:#7161AC; --mes-brand:#3AACAC; --mes-brand-dark:#137A79; }
  .stApp { background: var(--mes-bg); }
  header[data-testid="stHeader"] { background: transparent; height: 0; }
  .block-container { padding-top: 0.6rem; padding-bottom: 1rem; max-width: 100%; }
  [data-testid="stSidebar"] { display: none; }
  .mes-top { display:flex; align-items:center; gap:18px; background:#FFFFFF; border:1px solid var(--mes-line);
             border-radius:14px; padding:10px 18px; margin-bottom:8px; color:var(--mes-ink); position:relative;
             box-shadow:0 2px 10px rgba(30,30,30,.05); overflow:hidden; }
  .mes-top::after { content:''; position:absolute; left:0; right:0; bottom:0; height:3px;
                    background:linear-gradient(90deg,#5BCCC7,#3AACAC 45%,#7161AC); }
  .mes-top .brand { font-weight:800; letter-spacing:.14em; font-size:14px; white-space:nowrap; color:#1E1E1E; }
  .mes-top .brand i { display:inline-block; width:8px; height:8px; border-radius:50%; background:#3AACAC;
                      margin-right:8px; background:linear-gradient(135deg,#5BCCC7,#7161AC); }
  .mes-top .sub { color:var(--mes-muted); font-size:12px; letter-spacing:0; font-weight:500; margin-left:6px; }
  .mes-top .chips { display:flex; gap:6px; flex-wrap:wrap; flex:1; }
  .mes-chip { font-size:12px; padding:3px 9px; border-radius:999px; border:1px solid var(--mes-line);
              color:var(--mes-muted); background:#F7F7F7; white-space:nowrap; }
  .mes-chip b { color:var(--mes-ink); font-weight:600; }
  .mes-chip.warn { border-color:#CFC8E6; color:#7161AC; }
  .mes-top .clock { text-align:right; line-height:1.1; }
  .mes-top .clock .d { font-size:12px; color:var(--mes-muted); }
  .mes-top .clock .t { font-size:22px; font-weight:700; font-variant-numeric:tabular-nums; }
  .mes-top .sim { font-size:11px; font-weight:700; color:#fff; border-radius:999px; padding:3px 10px;
                  background:linear-gradient(90deg,#3AACAC,#7161AC); }
  div[data-testid="stSegmentedControl"] button, div[data-testid="stButtonGroup"] button { min-width: 84px;
      border-radius:999px !important; }
  div[data-testid="stButtonGroup"] button[kind$="Active"], div[data-testid="stButtonGroup"] button[aria-checked="true"] {
      background:#3AACAC !important; border-color:#3AACAC !important; color:#fff !important; }
  .stButton button[kind="primary"] { background:#3AACAC; border-color:#3AACAC; border-radius:999px; }
  .stButton button[kind="primary"]:hover { background:#137A79; border-color:#137A79; }
  h4 { color:#1E1E1E; }
  .mes-card { background:var(--mes-panel); border:1px solid var(--mes-line); border-radius:12px; padding:12px 14px;
              color:var(--mes-ink); height:100%; }
  .mes-card h4 { margin:0 0 6px 0; font-size:13px; color:var(--mes-muted); font-weight:600; letter-spacing:.04em; }
  .mes-card .big { font-size:26px; font-weight:700; font-variant-numeric:tabular-nums; }
  .mes-card .small { font-size:12px; color:var(--mes-muted); }
  .mes-badge { display:inline-block; font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px; color:#fff; }
  .mes-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:8px; margin:4px 0 10px; }
  .mes-kpi { background:var(--mes-panel); border:1px solid var(--mes-line); border-radius:12px; padding:10px 12px;
             border-top:3px solid #5BCCC7; }
  .mes-kpi .l { font-size:12px; color:var(--mes-muted); }
  .mes-kpi .v { font-size:22px; font-weight:700; color:var(--mes-ink); font-variant-numeric:tabular-nums; }
  .mes-kpi .n { font-size:11px; color:var(--mes-muted); }
  .mes-kpi.good .v { color:#2E9E6B; } .mes-kpi.bad .v { color:#D64545; } .mes-kpi.warn .v { color:#C98A12; }
  .mes-route { display:flex; flex-wrap:wrap; gap:4px; margin:6px 0 10px; }
  .mes-route span { font-size:12px; padding:4px 9px; border-radius:6px; background:#F7F7F7; border:1px solid var(--mes-line);
                    color:var(--mes-muted); }
  .mes-route span.done { background:#E6F4EC; border-color:#BFE3CF; color:#2E9E6B; }
  .mes-route span.now { background:#EFECF7; border-color:#7161AC; color:#7161AC; font-weight:700; }
  .mes-note { font-size:12px; color:var(--mes-muted); }
</style>
"""


def _esc(x):
    return html.escape(str(x), quote=True)


def topbar_html(run_text, end_label, warn=None):
    """맨 위 띠. end_label = 'Day 8 09:00 (Mon)'."""
    parts = end_label.split()
    day = " ".join(parts[:2]) + (f" {parts[3]}" if len(parts) > 3 else "")
    clock = parts[2] if len(parts) > 2 else end_label
    chips = "".join(f'<span class="mes-chip">{c}</span>' for c in run_text)
    if warn:
        chips += f'<span class="mes-chip warn">{_esc(warn)}</span>'
    return (f'<div class="mes-top"><div class="brand"><i></i>LINCSOLUTION<span class="sub">VPP Digital Twin · MES</span>'
            f'</div><div class="chips">{chips}</div><span class="sim">SIM</span>'
            f'<div class="clock"><div class="d">Run ends · {_esc(day)}</div><div class="t">{_esc(clock)}</div></div></div>')


def kpi_tiles(items):
    """[(이름, 값 문자열, 설명, 'good'|'bad'|'warn'|'')] -> 타일 줄 HTML."""
    out = []
    for label, value, note, tone in items:
        out.append(f'<div class="mes-kpi {tone}"><div class="l">{_esc(label)}</div><div class="v">{_esc(value)}</div>'
                   f'<div class="n">{_esc(note)}</div></div>')
    return f'<div class="mes-kpis">{"".join(out)}</div>'


def route_html(route, done_upto, current):
    """공정 단계 칩 (완료 = 초록, 지금 = 주황)."""
    out = []
    for i, p in enumerate(route):
        cls = "now" if p == current else ("done" if i <= done_upto else "")
        out.append(f'<span class="{cls}">{_esc(p)}</span>')
    return f'<div class="mes-route">{"".join(out)}</div>'


def plate_svg(layout, side, size=440, title=""):
    """플레이트 배치 그림. layout = mes_data.plate_layout 결과 (직사각형 w × d). 긴급 = 보라, 재출력 = 회청, 일반 = 청록.
    레코드에 name(부품 종류)·label(짧은 글씨)이 있으면 툴팁·글씨로 표시."""
    k = (size - 40) / side
    ox, oy = 30, 10
    rects = []
    for r in layout:
        if not r["placed"]:
            continue
        color = "#8A97AB" if r["rework"] else ("#7161AC" if r["urgent"] else "#5BCCC7")
        w, d = r.get("w", r["s"]), r.get("d", r["s"])
        name = r.get("name") or ""
        tip = f'{r["id"]}{" · " + name if name else ""} · {w:.0f} × {d:.0f} mm (area {w * d:,.0f} mm²)' + \
              (f' · height {r["h"]:.0f} mm' if r["h"] else "") + (" · urgent" if r["urgent"] else "") + \
              (" · reprint" if r["rework"] else "")
        rects.append(f'<rect x="{ox + r["x"] * k:.1f}" y="{oy + r["y"] * k:.1f}" width="{w * k:.1f}" '
                     f'height="{d * k:.1f}" rx="2" fill="{color}" fill-opacity="0.85" stroke="#FFFFFF" '
                     f'stroke-width="1"><title>{_esc(tip)}</title></rect>')
        if w * k > 46 and d * k > 16 and r.get("label"):
            rects.append(f'<text x="{ox + (r["x"] + w / 2) * k:.1f}" y="{oy + (r["y"] + d / 2) * k + 4:.1f}" '
                         f'font-size="11" text-anchor="middle" fill="#1E1E1E" pointer-events="none">'
                         f'{_esc(r["label"])}</text>')
    w = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" '
            f'style="max-width:{size}px;display:block;margin:auto" role="img" aria-label="{_esc(title)}">'
            f'<rect x="{ox}" y="{oy}" width="{w:.1f}" height="{w:.1f}" fill="#FFFFFF" stroke="#7A7A7A" stroke-width="1.5"/>'
            + "".join(rects) +
            f'<text x="{ox + w / 2:.1f}" y="{oy + w + 22:.1f}" fill="#7A7A7A" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text>'
            f'<text x="{ox - 12:.1f}" y="{oy + w / 2:.1f}" fill="#7A7A7A" font-size="12" text-anchor="middle" '
            f'transform="rotate(-90 {ox - 12:.1f} {oy + w / 2:.1f})">{side:.0f} mm</text></svg>')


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
                         f'rx="2" fill="#5BCCC7" fill-opacity="0.85"/>')
            c += 1
    s = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" '
            f'style="max-width:{size}px;display:block;margin:auto">'
            f'<rect x="{ox}" y="{oy}" width="{s:.1f}" height="{s:.1f}" fill="#FFFFFF" stroke="#7A7A7A" stroke-width="1.5"/>'
            + "".join(cells) +
            f'<text x="{ox + s / 2:.1f}" y="{oy + s + 22:.1f}" fill="#7A7A7A" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text></svg>')


# 3D Replay HTML 에 덧붙이는 링크솔루션 색 (replay3d.py 의 CSS 변수만 덮어씀). 시각·WIP 칸은 콘솔이 보여 주므로 숨김
_3D_BRAND = """<style>
  :root { --bg:#F7F7F7; --panel:rgba(255,255,255,.92); --ink:#1E1E1E; --muted:#7A7A7A; --line:#C7C7C7; --accent:#3AACAC; }
  #wrap { background:linear-gradient(#FFFFFF,#EAEAEA 60%); border-radius:0; }
  button { background:#FFFFFF; color:#1E1E1E; border-color:#C7C7C7; }
  button:hover { border-color:#9F9F9F; }
  #ticks span::before { border-left-color:#C7C7C7; }
  #hud { display:none; }   /* clock and WIP are shown by the console */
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


def console_html(frames, feed, states3d, stage_names, units, height=820, plan=None):
    """현황 콘솔 전체 HTML. frames = mes_data.console_frames, states3d = data.replay_states (같은 시각 목록)."""
    h3d = height - 2
    page3d = replay3d_html(states3d, frame_ms=400, height=h3d).replace("</head>", _3D_BRAND, 1)
    payload = {"frames": frames, "feed": feed, "stages": [s for s in stage_names], "units": units,
               "colors": MES_STATE_COLORS, "feedColors": FEED_COLORS, "plan": plan}
    js_payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    js_3d = json.dumps(page3d, ensure_ascii=False).replace("</", "<\\/")
    return (_CONSOLE.replace("__H__", str(int(height))).replace("__H3D__", str(int(h3d)))
            .replace("__PAYLOAD__", js_payload).replace("__PAGE3D__", js_3d))


_CONSOLE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
  * { box-sizing:border-box; }
  html,body { margin:0; background:#F7F7F7; color:#1E1E1E;
              font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif; }
  #grid { display:grid; grid-template-columns:290px 1fr 320px; gap:8px; height:__H__px; }
  .col { display:flex; flex-direction:column; gap:8px; min-height:0; }
  .pnl { background:#FFFFFF; border:1px solid #EAEAEA; border-radius:12px; padding:10px 12px; box-shadow:0 1px 4px rgba(30,30,30,.04); }
  .pnl h3 { margin:0 0 8px; font-size:11px; letter-spacing:.12em; color:#7A7A7A; font-weight:600;
            display:flex; justify-content:space-between; text-transform:uppercase; }
  .pnl h3 b { color:#137A79; letter-spacing:0; }
  .flow-row { display:grid; grid-template-columns:96px repeat(3, 34px) 1fr; align-items:center; gap:4px; padding:5px 0;
              border-top:1px solid #F0F0F0; font-variant-numeric:tabular-nums; }
  .flow-row:first-of-type { border-top:none; }
  .flow-row .nm { font-size:12px; color:#333333; }
  .flow-row .nm small { display:block; color:#9F9F9F; font-size:10px; }
  .flow-row .n { font-size:17px; font-weight:700; text-align:center; }
  .flow-row .n.z { color:#C7C7C7; }
  .flow-hd { display:grid; grid-template-columns:96px repeat(3, 34px) 1fr; gap:4px; font-size:10px; color:#9F9F9F; text-align:center; }
  .bar { height:5px; background:#EAEAEA; border-radius:3px; overflow:hidden; display:flex; }
  .bar i { display:block; height:100%; }
  .kpi { display:flex; justify-content:space-between; align-items:baseline; padding:6px 0; border-top:1px solid #F0F0F0; }
  .kpi:first-of-type { border-top:none; }
  .kpi .l { font-size:12px; color:#333333; } .kpi .l small { display:block; font-size:10px; color:#9F9F9F; }
  .kpi .v { font-size:20px; font-weight:700; font-variant-numeric:tabular-nums; }
  .kpi .v small { font-size:11px; color:#7A7A7A; font-weight:500; margin-left:2px; }
  .eq { display:flex; flex-wrap:wrap; gap:6px; }
  .eq span { font-size:11px; padding:4px 8px; border-radius:6px; border:1px solid #EAEAEA; background:#F7F7F7; }
  .eq span i { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; vertical-align:0; }
  #center { position:relative; border:1px solid #EAEAEA; border-radius:10px; overflow:hidden; background:#FFFFFF; }
  #center iframe { border:0; width:100%; height:__H3D__px; display:block; }
  #clock { position:absolute; left:50%; transform:translateX(-50%); top:10px; z-index:3; display:flex; gap:8px; align-items:center;
           background:rgba(255,255,255,.95); border:1px solid #C7C7C7; border-radius:999px; padding:5px 8px 5px 16px; }
  #clock .d { font-size:12px; color:#7A7A7A; } #clock .t { font-size:20px; font-weight:800; font-variant-numeric:tabular-nums; }
  #clock button { font:inherit; font-size:12px; background:#F7F7F7; color:#1E1E1E; border:1px solid #C7C7C7; border-radius:999px;
                  padding:3px 10px; cursor:pointer; }
  #clock button:hover { border-color:#3AACAC; color:#137A79; }
  #own { display:none; position:absolute; left:12px; right:12px; bottom:12px; z-index:3; }
  #mode { position:absolute; left:10px; top:10px; z-index:4; display:flex; gap:4px; background:rgba(255,255,255,.95);
          border:1px solid #EAEAEA; border-radius:999px; padding:3px; }
  #mode button { font:inherit; font-size:12px; border:0; background:transparent; color:#565656; border-radius:999px;
                 padding:4px 12px; cursor:pointer; }
  #mode button.on { background:#3AACAC; color:#fff; }
  #plan { position:absolute; inset:0; display:none; background:#FFFFFF; }
  #plan svg { width:100%; height:calc(100% - 70px); margin-top:20px; }
  #planLegend { position:absolute; left:12px; bottom:40px; display:flex; flex-wrap:wrap; gap:12px; font-size:11px; color:#565656;
                background:rgba(255,255,255,.95); border:1px solid #EAEAEA; border-radius:999px; padding:4px 12px; }
  #planLegend i { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:5px; vertical-align:-1px; }
  .eq span.need { border-color:#7161AC; background:#EFECF7; }
  .eq span b { color:#7161AC; font-size:10px; margin-left:6px; }
  #own input { width:100%; accent-color:#3AACAC; }
  .watch { overflow:auto; }
  .w-row { display:grid; grid-template-columns:1fr auto; gap:2px 8px; padding:7px 0; border-top:1px solid #F0F0F0; }
  .w-row:first-child { border-top:none; }
  .w-row .id { font-weight:700; font-size:13px; }
  .w-row .id em { font-style:normal; font-size:10px; color:#7161AC; border:1px solid #CFC8E6; border-radius:4px; padding:0 4px; margin-left:6px; }
  .w-row .st { font-size:11px; color:#9F9F9F; }
  .w-row .tag { font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px; align-self:center; text-align:center; }
  .tag.late { background:#FBEAEA; color:#D64545; border:1px solid #F2C4C4; }
  .tag.soon { background:#FBF3E0; color:#C98A12; border:1px solid #EED9A8; }
  .tag.ok { background:#E6F4EC; color:#2E9E6B; border:1px solid #BFE3CF; }
  .feed { flex:1; overflow:auto; min-height:0; }
  .f-row { display:grid; grid-template-columns:86px 1fr; gap:6px; font-size:12px; padding:4px 0; border-top:1px solid #F0F0F0; }
  .f-row:first-child { border-top:none; }
  .f-row .tm { color:#9F9F9F; font-variant-numeric:tabular-nums; }
  .empty { font-size:12px; color:#9F9F9F; padding:6px 0; }
</style></head>
<body>
<div id="grid">
  <div class="col">
    <div class="pnl"><h3>Process flow <b id="jobs"></b></h3>
      <div class="flow-hd"><span></span><span>work</span><span>wait</span><span>move</span><span></span></div>
      <div id="flow"></div></div>
    <div class="pnl" style="flex:1;overflow:auto"><h3>KPI <b>up to this time</b></h3><div id="kpi"></div></div>
    <div class="pnl"><h3>Equipment</h3><div class="eq" id="eq"></div></div>
  </div>
  <div id="center">
    <div id="clock"><span class="d" id="cd"></span><span class="t" id="ct"></span>
      <button id="bPrev" title="Previous day">◀ day</button><button id="bPlay">▶ Play</button>
      <button id="bNext" title="Next day">day ▶</button></div>
    <div id="mode"><button id="m3d" class="on">3D</button><button id="m2d">2D plan</button></div>
    <iframe id="f3d" title="3D factory replay"></iframe>
    <div id="plan"></div>
    <div id="own"><input id="ownSlider" type="range" min="0" value="0" step="1"></div>
  </div>
  <div class="col">
    <div class="pnl watch" style="max-height:52%"><h3>Due-date watch <b id="wn"></b></h3><div id="watch"></div></div>
    <div class="pnl feed"><h3>Events <b id="fn"></b></h3><div id="feed"></div></div>
  </div>
</div>
<script>
const P = __PAYLOAD__;
const F = P.frames, N = F.length;
const ifr = document.getElementById('f3d');
ifr.srcdoc = __PAGE3D__;
let cur = -1, sync = true;
const $ = id => document.getElementById(id);
const fmtH = h => { const a = Math.abs(h); return a >= 48 ? (a / 24).toFixed(1) + ' d' : a.toFixed(1) + ' h'; };
const pct = v => v == null ? '–' : (100 * v).toFixed(1);

function draw(i) {
  if (i === cur || i < 0 || i >= N) return;
  cur = i;
  const fr = F[i];
  const p = fr.label.split(' ');          // "Day 3 14:30 (Wed)"
  $('cd').textContent = `${p[0]} ${p[1]} ${p[3] || ''}`; $('ct').textContent = p[2];
  // process flow
  const tot = fr.flow.reduce((s, r) => s + r[0] + r[1] + r[2], 0);
  $('jobs').textContent = tot + ' orders';
  const mx = Math.max(1, ...fr.flow.map(r => r[0] + r[1] + r[2]));
  $('flow').innerHTML = fr.flow.map((r, k) => {
    const [num, ...rest] = P.stages[k].split(' ');
    const cell = v => `<span class="n ${v ? '' : 'z'}">${v}</span>`;
    const w = v => (100 * v / mx).toFixed(1) + '%';
    return `<div class="flow-row"><span class="nm"><small>${num}</small>${rest.join(' ')}</span>${cell(r[0])}${cell(r[1])}${cell(r[2])}` +
      `<span class="bar"><i style="width:${w(r[0])};background:#3AACAC"></i><i style="width:${w(r[1])};background:#E89B3C"></i>` +
      `<i style="width:${w(r[2])};background:#8A97AB"></i></span></div>`;
  }).join('');
  // KPI
  const k = fr.kpi, ot = k[1];
  const otCol = ot == null ? '#1E1E1E' : ot >= 0.95 ? '#2E9E6B' : ot >= 0.85 ? '#C98A12' : '#D64545';
  const rows = [
    ['On-time rate', 'shipped by due date · target 95%', `<span style="color:${otCol}">${pct(ot)}</span><small>%</small>`],
    ['Orders in progress', `late (open) ${k[3]}`, `<span style="color:${k[3] ? '#D64545' : '#1E1E1E'}">${k[2]}</span>`],
    ['Shipped', 'since start', `${k[0]}`],
    ['Shipped last 24 h', 'calendar hours', `${k[5]}`],
    ['Mean lead time', 'received → shipped', k[4] == null ? '–' : `${k[4].toFixed(1)}<small>h</small>`],
  ];
  $('kpi').innerHTML = rows.map(([l, s, v]) => `<div class="kpi"><span class="l">${l}<small>${s}</small></span><span class="v">${v}</span></div>`).join('');
  // equipment
  $('eq').innerHTML = P.units.map((u, j) => {
    const need = fr.op && fr.op[j] && fr.op[j].length;
    const tip = need ? fr.op[j].join(' | ') : fr.mach[j];
    return `<span class="${need ? 'need' : ''}" title="${tip}"><i style="background:${P.colors[fr.mach[j]] || '#C7C7C7'}"></i>${u} · ${fr.mach[j]}${need ? '<b>⚠ operator</b>' : ''}</span>`;
  }).join('');
  if (mode === '2d') drawPlan(fr);
  // due-date watch
  $('wn').textContent = fr.watch.length ? 'nearest due' : '';
  $('watch').innerHTML = fr.watch.length ? fr.watch.map(([id, urg, left, stage]) => {
    const cls = left < 0 ? 'late' : left < 8 ? 'soon' : 'ok';
    const txt = left < 0 ? 'LATE ' + fmtH(left) : 'due in ' + fmtH(left);
    return `<div class="w-row"><span class="id">${id}${urg ? '<em>URGENT</em>' : ''}</span><span class="tag ${cls}">${txt}</span>` +
           `<span class="st">${stage}</span></div>`;
  }).join('') : '<div class="empty">No open orders</div>';
  // events
  const a = Math.max(0, fr.feed - 14), list = P.feed.slice(a, fr.feed).reverse();
  $('fn').textContent = fr.feed + ' so far';
  $('feed').innerHTML = list.length ? list.map(([t, kind, txt]) => {
    const d = Math.floor((t + 9) / 24) + 1, hm = (t + 9) % 24, hh = Math.floor(hm), mm = Math.round((hm - hh) * 60);
    const clock = `D${d} ${String(mm === 60 ? hh + 1 : hh).padStart(2, '0')}:${String(mm === 60 ? 0 : mm).padStart(2, '0')}`;
    return `<div class="f-row"><span class="tm">${clock}</span><span style="color:${P.feedColors[kind] || '#1E1E1E'}">${txt}</span></div>`;
  }).join('') : '<div class="empty">No events yet</div>';
  if (!sync || mode === '2d') $('ownSlider').value = i;
}

function w3() { return ifr.contentWindow; }
function call(code) { try { return w3().eval(code); } catch (e) { return undefined; } }
function dayStarts() { return F.map((f, i) => [i, f.label.split(' ')[1]]).filter((x, j, arr) => j === 0 || x[1] !== arr[j - 1][1]).map(x => x[0]); }
const DAYS = dayStarts();
function jump(dir) {
  const i = Math.max(cur, 0);
  let target = dir > 0 ? DAYS.find(d => d > i) : [...DAYS].reverse().find(d => d < i);
  if (target === undefined) target = dir > 0 ? N - 1 : 0;
  if (mode === '2d') goto(target); else if (sync) call(`playhead = ${target}; lastTs = null;`); else draw(target);
}
$('bPrev').onclick = () => jump(-1);
$('bNext').onclick = () => jump(1);
$('bPlay').onclick = () => { if (mode === '2d') toggleOwn(); else if (sync) call('setPlaying(!playing)'); };
$('ownSlider').max = Math.max(0, N - 1);
$('ownSlider').oninput = e => { stopOwn(); if (mode === '2d') goto(+e.target.value); else draw(+e.target.value); };

let mode = '3d', ownTimer = null;
const PL = P.plan;
function planSvg() {
  if (!PL) return '<div class="empty" style="padding:20px">No layout.json — 2D plan unavailable</div>';
  const [x0, z0, x1, z1] = PL.bounds, pad = 0.6, W = x1 - x0 + 2 * pad, H = z1 - z0 + 2 * pad + 0.6;
  const X = x => x - x0 + pad, Y = z => z1 - z + pad;
  const rect = (b, fill, stroke, extra = '') => `<rect x="${X(b[0])}" y="${Y(b[3])}" width="${b[2] - b[0]}" height="${b[3] - b[1]}" fill="${fill}" stroke="${stroke}" stroke-width="0.04" ${extra}/>`;
  let s = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg" font-family="Pretendard, system-ui, sans-serif">`;
  PL.platforms.forEach(p => { s += rect(p.box, p.outside ? '#FAFAFA' : '#F2FAFA', p.outside ? '#D9D9D9' : '#BFE3E1', p.outside ? 'stroke-dasharray="0.15 0.1"' : '');
    s += `<text x="${X(p.box[0]) + 0.15}" y="${Y(p.box[3]) + 0.45}" font-size="0.34" fill="${p.outside ? '#9F9F9F' : '#137A79'}" font-weight="700">${p.name}</text>`; });
  PL.walkways.forEach(w => { s += rect(w, '#EFEFEF', 'none'); });
  PL.rooms.forEach((r, k) => { if (r.key === 'Corridor') return;
    s += rect(r.box, 'rgba(58,172,172,0.06)', '#3AACAC', `id="room${k}" rx="0.08"`);
    s += `<text x="${X(r.box[0]) + 0.15}" y="${Y(r.box[1]) - 0.2}" font-size="0.26" fill="#565656">${r.label}</text>`;
    });
  PL.items.forEach((it, k) => { if (it.decor) return;
    const sim = it.unit >= 0;
    s += `<rect id="it${k}" x="${X(it.x - it.w / 2)}" y="${Y(it.z + it.d / 2)}" width="${it.w}" height="${it.d}" rx="0.06" fill="${sim ? '#C7C7C7' : '#F3F3F3'}" stroke="${sim ? '#565656' : '#DDDDDD'}" stroke-width="0.03"/>`;
    if (sim) s += `<text x="${X(it.x)}" y="${Y(it.z) + 0.12}" font-size="0.3" text-anchor="middle" fill="#1E1E1E" font-weight="700">${it.name}</text>`; });
  PL.rooms.forEach((r, k) => { if (r.key !== 'Corridor') s += `<g id="rc${k}" style="paint-order:stroke" stroke="#fff" stroke-width="0.09"></g>`; });
  const sw = (c, t, b) => `<span><i style="background:${c};${b || ''}"></i>${t}</span>`;
  const legend = '<div id="planLegend">' + sw(P.colors.Running, 'running') + sw(P.colors.Setup, 'setup') +
    sw(P.colors.Idle, 'idle') + sw(P.colors.Down, 'down') + sw(P.colors.Maintenance, 'PM') +
    sw('#fff', 'operator needed', 'border:2px solid #7161AC') + sw('#7161AC', 'worker busy', 'border-radius:50%') +
    sw('#fff', 'worker idle', 'border:1.5px solid #7161AC;border-radius:50%') + '</div>';
  return s + '</svg>' + legend;
}
function drawPlan(fr) {
  if (!PL) return;
  PL.items.forEach((it, k) => { if (it.decor || it.unit < 0) return;
    const el = document.getElementById('it' + k); if (!el) return;
    const st = fr.mach[it.unit], need = fr.op && fr.op[it.unit] && fr.op[it.unit].length;
    el.setAttribute('fill', P.colors[st] || '#C7C7C7');
    el.setAttribute('stroke', need ? '#7161AC' : '#565656'); el.setAttribute('stroke-width', need ? '0.12' : '0.03'); });
  PL.rooms.forEach((r, k) => { const g = document.getElementById('rc' + k); if (!g || !fr.rooms) return;
    const v = fr.rooms[r.key] || [0, 0, 0, 0], small = (r.box[3] - r.box[1]) < 2.5;
    const bx = small ? X0(r.box[2]) - 0.12 : X0(r.box[0]) + 0.15, by = small ? Y0(r.box[3]) + 0.42 : Y0(r.box[1]) - 0.62;
    let h = small
      ? `<text x="${bx}" y="${by}" font-size="0.26" text-anchor="end" fill="#1E1E1E"><tspan font-weight="700">${v[0]}</tspan> work · <tspan font-weight="700" fill="#C98A12">${v[1]}</tspan> wait</text>`
      : `<text x="${bx}" y="${by}" font-size="0.3" fill="#1E1E1E"><tspan font-weight="700">${v[0]}</tspan> in work · <tspan font-weight="700" fill="#C98A12">${v[1]}</tspan> waiting</text>`;
    for (let i = 0; i < v[2] + v[3]; i++) {
      const busy = i < v[2];
      h += `<circle cx="${small ? bx - 0.2 - i * 0.42 : bx + 0.2 + i * 0.42}" cy="${small ? by + 0.42 : by - 0.52}" r="0.15" fill="${busy ? '#7161AC' : '#FFFFFF'}" stroke="#7161AC" stroke-width="0.05"/>`;
    }
    g.innerHTML = h; });
}
function X0(x) { return x - PL.bounds[0] + 0.6; }
function Y0(z) { return PL.bounds[3] - z + 0.6; }
function setMode(m) {
  mode = m;
  $('m3d').classList.toggle('on', m === '3d'); $('m2d').classList.toggle('on', m === '2d');
  ifr.style.visibility = m === '3d' ? 'visible' : 'hidden';
  $('plan').style.display = m === '2d' ? 'block' : 'none';
  if (m === '2d') {
    if (!$('plan').innerHTML) $('plan').innerHTML = planSvg();
    call('setPlaying(false)');
    $('own').style.display = 'block'; $('ownSlider').value = Math.max(cur, 0);
    const i = cur; cur = -1; draw(Math.max(i, 0));
  } else {
    stopOwn(); if (sync) $('own').style.display = 'none';
    call(`playhead = ${Math.max(cur, 0)}; lastTs = null;`);
  }
  $('bPlay').style.display = (m === '2d' || sync) ? '' : 'none';
}
function stopOwn() { if (ownTimer) { clearInterval(ownTimer); ownTimer = null; } if (mode === '2d') $('bPlay').textContent = '▶ Play'; }
function toggleOwn() {
  if (ownTimer) { stopOwn(); return; }
  $('bPlay').textContent = '⏸ Pause';
  ownTimer = setInterval(() => { if (cur >= N - 1) { stopOwn(); return; } goto(cur + 1); }, 400);
}
function goto(i) { draw(i); $('ownSlider').value = i; call(`playhead = ${i}; lastTs = null;`); }
$('m3d').onclick = () => setMode('3d');
$('m2d').onclick = () => setMode('2d');

function poll() {
  if (mode === '2d') return;
  const ph = call('playhead');
  if (typeof ph === 'number') {
    draw(Math.min(N - 1, Math.max(0, Math.floor(ph + 1e-6))));
    $('bPlay').textContent = call('playing') ? '⏸ Pause' : '▶ Play';
  }
}
ifr.addEventListener('load', () => {
  if (typeof call('playhead') !== 'number') {        // 3D not readable: fall back to the console's own slider
    sync = false; $('own').style.display = 'block'; $('bPlay').style.display = 'none';
  }
});
draw(0);
setInterval(poll, 150);
</script>
</body></html>
"""
