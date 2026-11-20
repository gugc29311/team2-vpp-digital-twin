# -*- coding: utf-8 -*-
"""
MES 콘솔 화면용 HTML 조각 (dashboard/mes_app.py 에서 components.html / st.markdown 으로 띄움).

  console_html(...)   현황 화면: 왼쪽 공정 흐름·KPI·설비, 가운데 기존 3D Replay(replay3d.py 출력 그대로 + 어두운 색만 덮어씀),
                      오른쪽 납기 위험·이벤트 피드. 3D 재생 위치(playhead)를 읽어 양옆 패널이 같은 시각으로 바뀜
  topbar_html(...)    맨 위 띠 (브랜드 · 실행 조건 · 종료 시각)
  plate_svg(...)      빌드 플레이트 배치 그림
  route_html(...)     주문 1건의 공정 진행 단계
  MES_CSS             Streamlit 화면 전체에 입히는 어두운 MES 스타일

기존 replay3d.py 는 고치지 않음 — 만들어 준 HTML 문자열에 <style>/<script> 를 덧붙이기만 한다. 화면 글자는 영어.
"""
import html
import json

from dashboard.replay3d import replay3d_html

# 어두운 배경에서 잘 보이는 장비 상태 색 (기존 STATE_COLORS 는 밝은 화면용)
MES_STATE_COLORS = {"Running": "#3b82f6", "Setup": "#60a5fa", "Idle": "#475569", "Waiting": "#64748b",
                    "Blocked": "#facc15", "Down": "#ef4444", "Maintenance": "#f59e0b"}
FEED_COLORS = {"urgent": "#fb923c", "done": "#4ade80", "late": "#f87171", "plan": "#93c5fd", "print": "#c4b5fd",
               "alarm": "#fbbf24"}

MES_CSS = """
<style>
  :root { --mes-bg:#0b1120; --mes-panel:#111a2e; --mes-line:#1f2a44; --mes-ink:#e2e8f0; --mes-muted:#8b9ab5;
          --mes-accent:#f97316; --mes-blue:#3b82f6; }
  .stApp { background: var(--mes-bg); }
  header[data-testid="stHeader"] { background: transparent; height: 0; }
  .block-container { padding-top: 0.6rem; padding-bottom: 1rem; max-width: 100%; }
  [data-testid="stSidebar"] { display: none; }
  .mes-top { display:flex; align-items:center; gap:18px; background:#0f172a; border:1px solid var(--mes-line);
             border-radius:10px; padding:8px 16px; margin-bottom:6px; color:var(--mes-ink); }
  .mes-top .brand { font-weight:800; letter-spacing:.12em; font-size:14px; white-space:nowrap; }
  .mes-top .brand i { display:inline-block; width:8px; height:8px; border-radius:50%; background:#38bdf8;
                      margin-right:8px; box-shadow:0 0 8px #38bdf8; }
  .mes-top .sub { color:var(--mes-muted); font-size:12px; letter-spacing:0; font-weight:500; margin-left:6px; }
  .mes-top .chips { display:flex; gap:6px; flex-wrap:wrap; flex:1; }
  .mes-chip { font-size:12px; padding:3px 9px; border-radius:999px; border:1px solid var(--mes-line);
              color:var(--mes-muted); background:#0b1324; white-space:nowrap; }
  .mes-chip b { color:var(--mes-ink); font-weight:600; }
  .mes-chip.warn { border-color:#7c2d12; color:#fdba74; }
  .mes-top .clock { text-align:right; line-height:1.1; }
  .mes-top .clock .d { font-size:12px; color:var(--mes-muted); }
  .mes-top .clock .t { font-size:22px; font-weight:700; font-variant-numeric:tabular-nums; }
  .mes-top .sim { font-size:11px; font-weight:700; color:#fdba74; border:1px solid #9a3412; border-radius:5px;
                  padding:2px 6px; }
  div[data-testid="stSegmentedControl"] button, div[data-testid="stButtonGroup"] button { min-width: 84px; }
  .mes-card { background:var(--mes-panel); border:1px solid var(--mes-line); border-radius:10px; padding:12px 14px;
              color:var(--mes-ink); height:100%; }
  .mes-card h4 { margin:0 0 6px 0; font-size:13px; color:var(--mes-muted); font-weight:600; letter-spacing:.04em; }
  .mes-card .big { font-size:26px; font-weight:700; font-variant-numeric:tabular-nums; }
  .mes-card .small { font-size:12px; color:var(--mes-muted); }
  .mes-badge { display:inline-block; font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px; color:#0b1120; }
  .mes-kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:8px; margin:4px 0 10px; }
  .mes-kpi { background:var(--mes-panel); border:1px solid var(--mes-line); border-radius:10px; padding:10px 12px; }
  .mes-kpi .l { font-size:12px; color:var(--mes-muted); }
  .mes-kpi .v { font-size:22px; font-weight:700; color:var(--mes-ink); font-variant-numeric:tabular-nums; }
  .mes-kpi .n { font-size:11px; color:var(--mes-muted); }
  .mes-kpi.good .v { color:#4ade80; } .mes-kpi.bad .v { color:#f87171; } .mes-kpi.warn .v { color:#fbbf24; }
  .mes-route { display:flex; flex-wrap:wrap; gap:4px; margin:6px 0 10px; }
  .mes-route span { font-size:12px; padding:4px 9px; border-radius:6px; background:#0b1324; border:1px solid var(--mes-line);
                    color:var(--mes-muted); }
  .mes-route span.done { background:#123524; border-color:#166534; color:#86efac; }
  .mes-route span.now { background:#3b1d0a; border-color:#c2410c; color:#fdba74; font-weight:700; }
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
    """플레이트 배치 그림. layout = mes_data.plate_layout 결과. 긴급 = 주황, 재출력 = 보라, 일반 = 파랑."""
    k = (size - 40) / side
    ox, oy = 30, 10
    rects = []
    for r in layout:
        if not r["placed"]:
            continue
        color = "#a78bfa" if r["rework"] else ("#fb923c" if r["urgent"] else "#60a5fa")
        tip = f'{r["id"]} · {r["s"]:.1f} × {r["s"]:.1f} mm (area {r["s"] ** 2:.0f} mm²)' + \
              (f' · height {r["h"]:.1f} mm' if r["h"] else "") + (" · urgent" if r["urgent"] else "") + \
              (" · reprint" if r["rework"] else "")
        rects.append(f'<rect x="{ox + r["x"] * k:.1f}" y="{oy + r["y"] * k:.1f}" width="{r["s"] * k:.1f}" '
                     f'height="{r["s"] * k:.1f}" rx="2" fill="{color}" fill-opacity="0.85" stroke="#0b1120" '
                     f'stroke-width="1"><title>{_esc(tip)}</title></rect>')
    w = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" '
            f'style="max-width:{size}px;display:block;margin:auto" role="img" aria-label="{_esc(title)}">'
            f'<rect x="{ox}" y="{oy}" width="{w:.1f}" height="{w:.1f}" fill="#0f172a" stroke="#94a3b8" stroke-width="1.5"/>'
            + "".join(rects) +
            f'<text x="{ox + w / 2:.1f}" y="{oy + w + 22:.1f}" fill="#8b9ab5" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text>'
            f'<text x="{ox - 12:.1f}" y="{oy + w / 2:.1f}" fill="#8b9ab5" font-size="12" text-anchor="middle" '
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
                         f'rx="2" fill="#60a5fa" fill-opacity="0.85"/>')
            c += 1
    s = side * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="100%" '
            f'style="max-width:{size}px;display:block;margin:auto">'
            f'<rect x="{ox}" y="{oy}" width="{s:.1f}" height="{s:.1f}" fill="#0f172a" stroke="#94a3b8" stroke-width="1.5"/>'
            + "".join(cells) +
            f'<text x="{ox + s / 2:.1f}" y="{oy + s + 22:.1f}" fill="#8b9ab5" font-size="12" text-anchor="middle">'
            f'{side:.0f} mm</text></svg>')


# 3D Replay HTML 에 덧붙이는 어두운 색 (replay3d.py 의 CSS 변수만 덮어씀) + 콘솔이 재생 위치를 읽을 수 있게 하는 값
_3D_DARK = """<style>
  :root { --bg:#0b1120; --panel:rgba(15,23,42,.90); --ink:#e2e8f0; --muted:#94a3b8; --line:#334155; --accent:#f97316; }
  #wrap { background:linear-gradient(#0f172a,#1e293b 60%); border-radius:0; }
  button { background:#0f172a; color:#e2e8f0; border-color:#334155; }
  button:hover { border-color:#64748b; }
  #ticks span::before { border-left-color:#475569; }
  #hud { display:none; }   /* clock and WIP are shown by the console */
</style></head>"""


def console_html(frames, feed, states3d, stage_names, units, height=820):
    """현황 콘솔 전체 HTML. frames = mes_data.console_frames, states3d = data.replay_states (같은 시각 목록)."""
    h3d = height - 2
    page3d = replay3d_html(states3d, frame_ms=400, height=h3d).replace("</head>", _3D_DARK, 1)
    payload = {"frames": frames, "feed": feed, "stages": [s for s in stage_names], "units": units,
               "colors": MES_STATE_COLORS, "feedColors": FEED_COLORS}
    js_payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    js_3d = json.dumps(page3d, ensure_ascii=False).replace("</", "<\\/")
    return (_CONSOLE.replace("__H__", str(int(height))).replace("__H3D__", str(int(h3d)))
            .replace("__PAYLOAD__", js_payload).replace("__PAGE3D__", js_3d))


_CONSOLE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
  * { box-sizing:border-box; }
  html,body { margin:0; background:#0b1120; color:#e2e8f0;
              font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif; }
  #grid { display:grid; grid-template-columns:290px 1fr 320px; gap:8px; height:__H__px; }
  .col { display:flex; flex-direction:column; gap:8px; min-height:0; }
  .pnl { background:#111a2e; border:1px solid #1f2a44; border-radius:10px; padding:10px 12px; }
  .pnl h3 { margin:0 0 8px; font-size:11px; letter-spacing:.12em; color:#8b9ab5; font-weight:600;
            display:flex; justify-content:space-between; text-transform:uppercase; }
  .pnl h3 b { color:#93c5fd; letter-spacing:0; }
  .flow-row { display:grid; grid-template-columns:96px repeat(3, 34px) 1fr; align-items:center; gap:4px; padding:5px 0;
              border-top:1px solid #1a2440; font-variant-numeric:tabular-nums; }
  .flow-row:first-of-type { border-top:none; }
  .flow-row .nm { font-size:12px; color:#cbd5e1; }
  .flow-row .nm small { display:block; color:#64748b; font-size:10px; }
  .flow-row .n { font-size:17px; font-weight:700; text-align:center; }
  .flow-row .n.z { color:#334155; }
  .flow-hd { display:grid; grid-template-columns:96px repeat(3, 34px) 1fr; gap:4px; font-size:10px; color:#64748b; text-align:center; }
  .bar { height:5px; background:#1e293b; border-radius:3px; overflow:hidden; display:flex; }
  .bar i { display:block; height:100%; }
  .kpi { display:flex; justify-content:space-between; align-items:baseline; padding:6px 0; border-top:1px solid #1a2440; }
  .kpi:first-of-type { border-top:none; }
  .kpi .l { font-size:12px; color:#cbd5e1; } .kpi .l small { display:block; font-size:10px; color:#64748b; }
  .kpi .v { font-size:20px; font-weight:700; font-variant-numeric:tabular-nums; }
  .kpi .v small { font-size:11px; color:#8b9ab5; font-weight:500; margin-left:2px; }
  .eq { display:flex; flex-wrap:wrap; gap:6px; }
  .eq span { font-size:11px; padding:4px 8px; border-radius:6px; border:1px solid #1f2a44; background:#0b1324; }
  .eq span i { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; vertical-align:0; }
  #center { position:relative; border:1px solid #1f2a44; border-radius:10px; overflow:hidden; background:#0f172a; }
  #center iframe { border:0; width:100%; height:__H3D__px; display:block; }
  #clock { position:absolute; left:50%; transform:translateX(-50%); top:10px; z-index:3; display:flex; gap:8px; align-items:center;
           background:rgba(15,23,42,.92); border:1px solid #334155; border-radius:999px; padding:5px 8px 5px 16px; }
  #clock .d { font-size:12px; color:#94a3b8; } #clock .t { font-size:20px; font-weight:800; font-variant-numeric:tabular-nums; }
  #clock button { font:inherit; font-size:12px; background:#0b1120; color:#e2e8f0; border:1px solid #334155; border-radius:999px;
                  padding:3px 10px; cursor:pointer; }
  #clock button:hover { border-color:#f97316; }
  #own { display:none; position:absolute; left:12px; right:12px; bottom:12px; z-index:3; }
  #own input { width:100%; accent-color:#f97316; }
  .watch { overflow:auto; }
  .w-row { display:grid; grid-template-columns:1fr auto; gap:2px 8px; padding:7px 0; border-top:1px solid #1a2440; }
  .w-row:first-child { border-top:none; }
  .w-row .id { font-weight:700; font-size:13px; }
  .w-row .id em { font-style:normal; font-size:10px; color:#fb923c; border:1px solid #9a3412; border-radius:4px; padding:0 4px; margin-left:6px; }
  .w-row .st { font-size:11px; color:#64748b; }
  .w-row .tag { font-size:11px; font-weight:700; padding:2px 8px; border-radius:999px; align-self:center; text-align:center; }
  .tag.late { background:#450a0a; color:#fca5a5; border:1px solid #7f1d1d; }
  .tag.soon { background:#422006; color:#fcd34d; border:1px solid #78350f; }
  .tag.ok { background:#0c2a1c; color:#86efac; border:1px solid #14532d; }
  .feed { flex:1; overflow:auto; min-height:0; }
  .f-row { display:grid; grid-template-columns:86px 1fr; gap:6px; font-size:12px; padding:4px 0; border-top:1px solid #1a2440; }
  .f-row:first-child { border-top:none; }
  .f-row .tm { color:#64748b; font-variant-numeric:tabular-nums; }
  .empty { font-size:12px; color:#64748b; padding:6px 0; }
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
    <iframe id="f3d" title="3D factory replay"></iframe>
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
      `<span class="bar"><i style="width:${w(r[0])};background:#3b82f6"></i><i style="width:${w(r[1])};background:#f59e0b"></i>` +
      `<i style="width:${w(r[2])};background:#a78bfa"></i></span></div>`;
  }).join('');
  // KPI
  const k = fr.kpi, ot = k[1];
  const otCol = ot == null ? '#e2e8f0' : ot >= 0.95 ? '#4ade80' : ot >= 0.85 ? '#fbbf24' : '#f87171';
  const rows = [
    ['On-time rate', 'shipped by due date · target 95%', `<span style="color:${otCol}">${pct(ot)}</span><small>%</small>`],
    ['Orders in progress', `late (open) ${k[3]}`, `<span style="color:${k[3] ? '#f87171' : '#e2e8f0'}">${k[2]}</span>`],
    ['Shipped', 'since start', `${k[0]}`],
    ['Shipped last 24 h', 'calendar hours', `${k[5]}`],
    ['Mean lead time', 'received → shipped', k[4] == null ? '–' : `${k[4].toFixed(1)}<small>h</small>`],
  ];
  $('kpi').innerHTML = rows.map(([l, s, v]) => `<div class="kpi"><span class="l">${l}<small>${s}</small></span><span class="v">${v}</span></div>`).join('');
  // equipment
  $('eq').innerHTML = P.units.map((u, j) => `<span title="${fr.mach[j]}"><i style="background:${P.colors[fr.mach[j]] || '#475569'}"></i>${u} · ${fr.mach[j]}</span>`).join('');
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
    return `<div class="f-row"><span class="tm">${clock}</span><span style="color:${P.feedColors[kind] || '#e2e8f0'}">${txt}</span></div>`;
  }).join('') : '<div class="empty">No events yet</div>';
  if (!sync) $('ownSlider').value = i;
}

function w3() { return ifr.contentWindow; }
function call(code) { try { return w3().eval(code); } catch (e) { return undefined; } }
function dayStarts() { return F.map((f, i) => [i, f.label.split(' ')[1]]).filter((x, j, arr) => j === 0 || x[1] !== arr[j - 1][1]).map(x => x[0]); }
const DAYS = dayStarts();
function jump(dir) {
  const i = Math.max(cur, 0);
  let target = dir > 0 ? DAYS.find(d => d > i) : [...DAYS].reverse().find(d => d < i);
  if (target === undefined) target = dir > 0 ? N - 1 : 0;
  if (sync) call(`playhead = ${target}; lastTs = null;`); else draw(target);
}
$('bPrev').onclick = () => jump(-1);
$('bNext').onclick = () => jump(1);
$('bPlay').onclick = () => { if (sync) call('setPlaying(!playing)'); };
$('ownSlider').max = Math.max(0, N - 1);
$('ownSlider').oninput = e => draw(+e.target.value);

function poll() {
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
