# -*- coding: utf-8 -*-
"""
3D Factory Replay — Three.js(WebGL) 판 [v0.8.0]. 기존 replay3d.py(Canvas 2D 직접 그리기)는 대체용으로 그대로 둔다.

  데이터는 replay3d.build_payload 와 같다 (같은 시각 목록 · 같은 layout.json 배치 · 같은 palette).
  ① 바닥 · 구역 판 · 통로 · 방 바닥 · 조명(반구광 + 그림자 있는 태양광)
  ② 설비: layout.json 장비 종류마다 모형. [v0.8.2] LINK SL-600 · SL-1600 · SL-2300 은 dashboard/assets/photos 공개 사진 비율과
     공식(SL-600) · 추정(1600 · 2300) 치수로 다시 만듦 (makeSL600 · makeSL1600 · makeSL2300). 세척기 · UV 경화기는 기본 모형.
     나머지 장비(FDM · MBJ · CNC · 로봇 셀 · 측정기 · 부스 · 서버 랙 · 책상 · 지게차 · 트럭 등)는 MAKE_EXTRA: 장비 종류의 일반적인 형태,
     크기는 layout.json. 화면 텍스처: 3D 디자인실 큰 화면 = 셀 현황(drawWall, 재생 시각), 모니터 = CAD · MES 화면.
     상태 표시: SL 프린터는 실제 장비의 세로 · 가로 표시등 자리, 세척기 · UV 는 앞면 LED 띠와 위 신호등 — 정상은 회색, 이상만 색 (palette).
     모델 미포함 장비는 전부 같은 모형에 표시등만 꺼진 상태 (반투명 없음)
  ③ 작업자(사람 모양, 작업 중 = 진회색 상의) · 주문 상자(방 안, 작업 중 / 대기) — 프레임 사이 보간, 방 이동은 문 · 복도 경유
  ④ 카메라: 드래그 = 이동, 오른쪽 드래그(Shift + 드래그) = 회전 · 기울기, 휠 = 커서 쪽 확대/축소, 두 번 클릭 = 가까이, Home / Top / Rotate.
     마우스를 올리면 설비 · 방 · 작업자 정보 (툴팁). 아래 방 버튼(그 방으로 이동) · Tour(공정 순서대로 둘러보기),
     Labels · Walls(방 벽 1 m) · Flow(주문이 지나는 방 순서 점선) 켜기 / 끄기. 시뮬레이션 설비 지붕에 이름판
  ⑤ [v0.8.1] 부품 모양 6종(SHAPES, 부품 종류 · 주문 크기로 그림) · 프린터 출력실(MES 콘솔이 setBuilds 로 판 · 쌓인 높이를 보냄,
     플랫폼이 레진 속으로 내려가며 쌓임) · 세척기 · UV 경화기 문 창 안 받침대에 처리 중인 판 · makePartViewer(콘솔 Plates 창 · 주문 상세의 부품 3D, 층 높이로 자르기 · 층 단면 계산)

  three.module.min.js (r170, MIT) 는 dashboard/assets 에 두고 HTML 안에 넣어 보낸다 (인터넷 연결 없이 동작).
  재생 상태는 기존 화면과 같은 전역 변수(playhead · playing · speed · lastTs · setPlaying)라서 MES 콘솔이 그대로 따라간다.
  프레임 모드만 지원 (실시간 tracks 모드는 replay3d.py).
"""
import base64
import functools
import json
from pathlib import Path

from dashboard.replay3d import DEFAULT_SPEEDS, build_payload

THREE_PATH = Path(__file__).with_name("assets") / "three.module.min.js"


def available():
    """three.module.min.js 가 있으면 True (없으면 MES 콘솔은 기존 Canvas 3D 를 씀)."""
    return THREE_PATH.exists()


@functools.lru_cache(maxsize=1)
def _three_b64():
    return base64.b64encode(THREE_PATH.read_bytes()).decode("ascii")


def replay3d_gl_html(states, frame_ms=400, height=760, speeds=DEFAULT_SPEEDS, layout="default", palette=None):
    """Three.js 3D Replay HTML (streamlit.components.v1.html 로 띄움)."""
    payload = json.dumps(build_payload(states, frame_ms, speeds, None, layout, palette), ensure_ascii=False,
                         separators=(",", ":")).replace("</", "<\\/")
    return (_TEMPLATE.replace("__HEIGHT__", str(int(height))).replace("__PAYLOAD__", payload)
            .replace("__THREE__", _three_b64()))


_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
  :root { --bg:#EEF0F2; --panel:rgba(255,255,255,.94); --ink:#1F2328; --muted:#5F6670; --line:#DDE1E5; --accent:#137A79; }
  * { box-sizing:border-box; }
  html,body { margin:0; height:100%; background:var(--bg); color:var(--ink);
              font-family:"Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif; }
  #wrap { position:relative; width:100%; height:__HEIGHT__px; overflow:hidden; background:linear-gradient(#FFFFFF,#E9ECEF 60%); }
  #gl { position:absolute; inset:0; width:100%; height:100%; display:block; cursor:grab; }
  #gl.drag { cursor:grabbing; }
  #labels { position:absolute; inset:0; pointer-events:none; overflow:hidden; }
  .lb { position:absolute; left:0; top:0; white-space:nowrap; font-size:13px; line-height:1.25; will-change:transform; }
  .lb.m { background:rgba(255,255,255,.95); border-radius:6px; padding:3px 7px; color:#1F2328; box-shadow:0 1px 3px rgba(16,24,40,.12); }
  .lb.m b { font-weight:600; } .lb.m i { font-style:normal; font-weight:600; font-size:12px; border-radius:4px; padding:1px 5px; margin-left:6px; }
  .lb.m span { color:#6B7280; }
  .lb.r { color:#3D434B; font-size:13px; font-weight:600; text-shadow:0 0 4px #fff, 0 0 2px #fff; text-align:center; }
  .lb.r small { display:block; font-size:12px; font-weight:400; color:#6B7280; }
  .lb.r.hot small { color:#8A5200; font-weight:600; }
  .lb.p { color:#6B7280; font-size:12px; font-weight:500; text-shadow:0 0 3px #fff, 0 0 3px #fff; }
  .lb.z { color:#7B8490; text-shadow:0 0 3px #fff, 0 0 3px #fff; font-size:14px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; }
  .lb.n { font-size:12px; font-weight:600; color:#3D434B; background:rgba(255,255,255,.9); border-radius:3px; padding:0 4px; }
  .panel { position:absolute; background:var(--panel); border:1px solid var(--line); border-radius:8px; }
  #hud { top:10px; left:10px; padding:8px 12px; font-size:15px; } #hud .t { font-size:18px; font-weight:700; }
  #view { top:10px; right:10px; padding:5px; display:flex; gap:5px; }
  #zones { left:10px; bottom:10px; padding:3px; display:flex; gap:2px; }
  #tools { right:10px; bottom:10px; padding:3px; display:flex; gap:2px; }
  #note { right:10px; bottom:10px; padding:4px 10px; font-size:13px; color:var(--muted); max-width:60%; display:none; }
  #legend { left:10px; bottom:64px; padding:6px 10px; font-size:14px; display:flex; flex-wrap:wrap; gap:4px 12px; max-width:calc(100% - 20px); }
  #legend i { display:inline-block; width:11px; height:11px; border-radius:2px; vertical-align:-1px; margin-right:4px; }
  #bar { left:10px; right:10px; bottom:10px; padding:8px 12px; display:flex; align-items:center; gap:10px; }
  #bar input { flex:1; accent-color:#5A6270; }
  #now { min-width:150px; text-align:right; font-size:14px; color:var(--muted); font-variant-numeric:tabular-nums; }
  button { font:inherit; font-size:14px; padding:4px 10px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; color:var(--ink); }
  button:hover { border-color:#8A929C; } button.on { background:#1F2328; border-color:#1F2328; color:#fff; }
  #tip { position:absolute; pointer-events:none; display:none; padding:6px 9px; font-size:14px; line-height:1.45; background:#1F2328;
         color:#F7F8F9; border-radius:6px; max-width:320px; z-index:5; }
  #err { position:absolute; inset:0; display:none; align-items:center; justify-content:center; text-align:center; padding:40px;
         font-size:16px; color:#3D434B; }
</style></head>
<body>
<div id="wrap">
  <canvas id="gl"></canvas>
  <div id="labels"></div>
  <div id="hud" class="panel"><div class="t" id="hudT"></div><div id="hudK"></div></div>
  <div id="view" class="panel">
    <button id="vHome" title="Back to the start view">Home</button>
    <button id="vTop" title="Look straight down">Top</button>
    <button id="vSla" title="Zoom to the SLA machines">SLA zone</button>
    <button id="vSpin" title="Rotate slowly">Rotate</button>
    <button id="vTour" title="Visit every room in process order">Tour</button>
  </div>
  <div id="zones" class="panel"></div>
  <div id="tools" class="panel">
    <button id="tLabels" class="on" title="Show or hide name tags">Labels</button>
    <button id="tWalls" class="on" title="Show or hide room walls">Walls</button>
    <button id="tFlow" title="Show the order route through the rooms">Flow</button>
  </div>
  <div id="note" class="panel"></div>
  <div id="legend" class="panel"></div>
  <div id="bar" class="panel"><button id="play">▶ Play</button><input id="slider" type="range" min="0" value="0" step="1"><div id="now"></div></div>
  <div id="tip"></div>
  <div id="err"></div>
</div>
<script>
// playback state shared with the MES console (same names as the Canvas replay)
var playhead = 0, playing = false, speed = 1, lastTs = null, NFRAMES = 1;
function setPlaying(p) {
  playing = p; lastTs = null;
  if (p && playhead >= NFRAMES - 1) playhead = 0;
  var b = document.getElementById('play'); if (b) b.textContent = p ? '❚❚ Pause' : '▶ Play';
}
</script>
<script type="module">
const D = __PAYLOAD__;
const errBox = document.getElementById('err');
function fail(msg) { errBox.style.display = 'flex'; errBox.textContent = msg; }
let THREE;
try {
  const bytes = Uint8Array.from(atob('__THREE__'), c => c.charCodeAt(0));
  THREE = await import(URL.createObjectURL(new Blob([bytes], { type: 'text/javascript' })));
} catch (e) { fail('3D engine (three.js) could not be loaded: ' + e); }
if (THREE) main();

function main() {
const N = D.frames.length;
NFRAMES = N; speed = D.speeds[0][0];
const PAL = D.palette || {};
const LED = Object.assign({ Running: '#5A6270', Setup: '#8A929C', Idle: '#DCE0E4', Waiting: '#DCE0E4', Down: '#C62828',
                            Maintenance: '#3B6FD8', Blocked: '#F2A900' }, PAL.led || {});
const ALARM = { Down: 1, Blocked: 1, Maintenance: 1 };
const WORKER_BUSY = PAL.workerBusy || '#5A6270', ORDER_WORK = PAL.orderWork || '#3D434B', ORDER_WAIT = PAL.orderWait || '#B9BFC6';
const SITE = D.site, GEO = SITE ? SITE.geo : null, E = D.equip;
const MM = 1 / 2500;                                   // 1 scene unit = 2.5 m
const wrap = document.getElementById('wrap'), cv = document.getElementById('gl'), tip = document.getElementById('tip');
const labelsEl = document.getElementById('labels');

// ---------------------------------------------------------------- renderer · scene · lights
let renderer;
try { renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, alpha: true }); }
catch (e) { fail('WebGL is not available in this browser. Choose 3D engine "Classic" above the console.'); return; }
renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.15;
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.03, 400);
// layout coordinates (x right, z = plan y) are drawn mirrored like the Canvas replay: everything lives in `world` (z scaled -1)
const world = new THREE.Group(); world.scale.z = -1; scene.add(world);

const EXT = (() => {
  if (!SITE) { const bs = D.rooms.map(r => r.box); return { x0: Math.min(...bs.map(b => b[0])) - 0.6, z0: Math.min(...bs.map(b => b[1])) - 0.6,
                                                          x1: Math.max(...bs.map(b => b[2])) + 0.6, z1: Math.max(...bs.map(b => b[3])) + 0.6 }; }
  const bs = SITE.platforms.map(p => p.box).concat(SITE.walkways);
  return { x0: Math.min(...bs.map(b => b[0])), z0: Math.min(...bs.map(b => b[1])), x1: Math.max(...bs.map(b => b[2])), z1: Math.max(...bs.map(b => b[3])) };
})();
const CX = (EXT.x0 + EXT.x1) / 2, CZ = (EXT.z0 + EXT.z1) / 2, SPAN = Math.max(EXT.x1 - EXT.x0, EXT.z1 - EXT.z0);
scene.add(new THREE.HemisphereLight(0xffffff, 0xb9bfc6, 1.25));
const sun = new THREE.DirectionalLight(0xffffff, 1.9);
sun.position.set(CX - SPAN * 0.35, SPAN * 0.9, -(CZ - SPAN * 0.55)); sun.target.position.set(CX, 0, -CZ);
sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.02;
const sc = sun.shadow.camera; sc.left = -SPAN * 0.75; sc.right = SPAN * 0.75; sc.top = SPAN * 0.75; sc.bottom = -SPAN * 0.75; sc.near = 1; sc.far = SPAN * 3;
scene.add(sun, sun.target);
scene.add(new THREE.AmbientLight(0xffffff, 0.25));

// ---------------------------------------------------------------- helpers
const BOX = new THREE.BoxGeometry(1, 1, 1);
const CYL = new THREE.CylinderGeometry(0.5, 0.5, 1, 24);
const SPH = new THREE.SphereGeometry(0.5, 20, 14);
const MATS = new Map();
function mat(color, o) {
  o = o || {};
  const key = color + '|' + JSON.stringify(o);
  if (!MATS.has(key)) MATS.set(key, new THREE.MeshStandardMaterial({ color, roughness: o.r ?? 0.75, metalness: o.m ?? 0.05,
    transparent: o.a != null, opacity: o.a ?? 1, depthWrite: o.a == null || o.a > 0.6 }));
  return MATS.get(key);
}
function own(color, o) { const m = mat(color, o).clone(); return m; }     // material that changes per frame
function mesh(geo, m, shadow = true) { const x = new THREE.Mesh(geo, m); x.castShadow = shadow; x.receiveShadow = true; return x; }
// box from corner (u0, v0, w0) to (u1, v1, w1) in the parent's units
function b(g, u0, v0, w0, u1, v1, w1, m, shadow) {
  const x = mesh(BOX, m, shadow); x.scale.set(Math.abs(u1 - u0), Math.abs(v1 - v0), Math.abs(w1 - w0));
  x.position.set((u0 + u1) / 2, (v0 + v1) / 2, (w0 + w1) / 2); g.add(x); return x;
}
function cyl(g, u, v0, w, r, h, m, axis) {
  const x = mesh(CYL, m); x.scale.set(2 * r, h, 2 * r);
  if (axis === 'w') { x.rotation.x = Math.PI / 2; x.position.set(u, v0, w); } else x.position.set(u, v0 + h / 2, w);
  g.add(x); return x;
}
const C = { white: '#F2F3F5', white2: '#E4E7EA', panel: '#CDD2D7', dark: '#2B2F35', glass: '#1E2329', steel: '#9AA1AA',
            wood: '#B8A58A', card: '#C9B79A', skin: '#E9C6A5', pants: '#3D434B', idle: '#F2F3F5', table: '#D9DCE0' };

// ---------------------------------------------------------------- ⑤ part shapes · plate viewer [v0.8.1]
// Simple shapes per catalog part type, sized to the order (w = width along x, d = depth along z, h = height, mm).
// The shapes are drawn from the part type only (no CAD files): dome lens, curved trim panel, mirror cap, open housing,
// rounded mock-up, L bracket. Base at y = 0, centred on x = z = 0.
const RESIN_COL = { 'Clear': ['#9EC3D8', 0.62], 'ABS-like': ['#CBC2AF', 1], 'White': ['#EEEEE8', 1], 'Tough': ['#7E8E9F', 1] };
const resinOf = r => RESIN_COL[r] || ['#B9BFC6', 1];
function rrect(w, d, r) {
  const s = new THREE.Shape(), x = -w / 2, y = -d / 2; r = Math.max(0.01, Math.min(r, w / 2 - 0.01, d / 2 - 0.01));
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r); s.lineTo(x + w, y + d - r);
  s.quadraticCurveTo(x + w, y + d, x + w - r, y + d); s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y); return s;
}
function rpath(w, d, r) { const p = rrect(w, d, r); const h = new THREE.Path(); h.curves = p.curves; return h; }
function upExtrude(shape, depth, bevel) {      // shape in (x, z) -> extruded up along y from 0 to depth
  const o = Object.assign({ depth, bevelEnabled: false, curveSegments: 10 }, bevel || {});
  const g = new THREE.ExtrudeGeometry(shape, o); g.rotateX(-Math.PI / 2);
  if (bevel) g.translate(0, o.bevelThickness, 0);
  return g;
}
function sideExtrude(shape, len) {             // shape in (z, y) -> extruded along x, centred
  const g = new THREE.ExtrudeGeometry(shape, { depth: len, bevelEnabled: false, curveSegments: 12 });
  g.rotateY(Math.PI / 2); g.translate(-len / 2, 0, 0); return g;
}
const SHAPES = {
  lamp_lens(w, d, h) {                          // dome lens on a flange
    const t = Math.max(3, Math.min(6, h * 0.03));
    const dome = new THREE.SphereGeometry(0.5, 48, 20, 0, Math.PI * 2, 0, Math.PI / 2); dome.scale(w * 0.9, (h - t) * 2, d * 0.9); dome.translate(0, t, 0);
    const ring = new THREE.Shape(); ring.absellipse(0, 0, w / 2, d / 2, 0, Math.PI * 2);
    const hole = new THREE.Path(); hole.absellipse(0, 0, w * 0.43, d * 0.43, 0, Math.PI * 2, true); ring.holes.push(hole);
    return [dome, upExtrude(ring, t)];
  },
  interior_trim(w, d, h) {                      // curved dashboard panel with front and back flanges
    const t = Math.max(3, Math.min(8, d * 0.03)), top = s => h * (0.35 + 0.65 * Math.sin(Math.PI * (0.12 + 0.76 * s)));
    const sh = new THREE.Shape(), n = 24;
    sh.moveTo(-d / 2, 0);
    for (let k = 0; k <= n; k++) { const s = k / n; sh.lineTo(-d / 2 + d * s, top(s)); }
    sh.lineTo(d / 2, 0); sh.lineTo(d / 2 - t, 0);
    for (let k = n; k >= 0; k--) { const s = k / n; sh.lineTo(Math.min(d / 2 - t, Math.max(-d / 2 + t, -d / 2 + d * s)), top(s) - t); }
    sh.lineTo(-d / 2 + t, 0); sh.closePath();
    const panel = sideExtrude(sh, w);
    const vent = new THREE.BoxGeometry(w * 0.22, t, d * 0.18); vent.translate(-w * 0.22, h - t * 0.4, 0);   // raised vent frame
    return [panel, vent];
  },
  exterior_trim(w, d, h) {                      // mirror cap: quarter ellipsoid shell, open at the back
    const cap = new THREE.SphereGeometry(0.5, 44, 18, 0, Math.PI, 0, Math.PI / 2); cap.scale(w, h * 2, d * 2); cap.translate(0, 0, -d / 2);
    const lip = new THREE.BoxGeometry(w, Math.max(3, h * 0.04), Math.max(3, d * 0.04)); lip.translate(0, Math.max(3, h * 0.04) / 2, -d / 2 + Math.max(3, d * 0.04) / 2);
    return [cap, lip];
  },
  housing_proto(w, d, h) {                      // open-top device housing: thin walls, floor, screw bosses
    const t = Math.max(2.5, Math.min(w, d) * 0.03), r = Math.min(w, d) * 0.12;
    const wall = rrect(w, d, r); wall.holes.push(rpath(w - 2 * t, d - 2 * t, Math.max(1, r - t)));
    const out = [upExtrude(wall, h), upExtrude(rrect(w - t, d - t, r), t)];
    const br = Math.max(3, Math.min(w, d) * 0.045);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
      const c = new THREE.CylinderGeometry(br, br, h * 0.7, 16); c.translate(sx * (w / 2 - t - br * 1.6), h * 0.35, sz * (d / 2 - t - br * 1.6)); out.push(c); }
    return out;
  },
  design_mockup(w, d, h) {                      // rounded product body with a top button
    const bt = Math.max(2, h * 0.07), bs = Math.max(2, Math.min(w, d) * 0.07), r = Math.min(w, d) * 0.28;
    const body = upExtrude(rrect(w - 2 * bs, d - 2 * bs, Math.max(1, r - bs)), Math.max(1, h - 2 * bt - 2),
                           { bevelEnabled: true, bevelThickness: bt, bevelSize: bs, bevelSegments: 4, curveSegments: 14 });
    const br = Math.min(w, d) * 0.14, btn = new THREE.CylinderGeometry(br, br, 2, 32); btn.translate(w * 0.18, h - 1, 0);
    return [body, btn];
  },
  small_part(w, d, h) {                         // L bracket: base with two holes, upright with one hole, two gussets
    const tb = Math.max(3, Math.min(8, h * 0.14, d * 0.2)), hr = Math.max(2, Math.min(w, d) * 0.09);
    const base = new THREE.Shape(); base.moveTo(-w / 2, -d / 2); base.lineTo(w / 2, -d / 2); base.lineTo(w / 2, d / 2); base.lineTo(-w / 2, d / 2); base.closePath();
    for (const sx of [-1, 1]) { const c = new THREE.Path(); c.absarc(sx * w * 0.28, d * 0.12, Math.min(hr, w * 0.12), 0, Math.PI * 2, true); base.holes.push(c); }
    const up = new THREE.Shape(); up.moveTo(-w / 2, 0); up.lineTo(w / 2, 0); up.lineTo(w / 2, h); up.lineTo(-w / 2, h); up.closePath();
    const uh = new THREE.Path(); uh.absarc(0, h * 0.62, Math.min(hr * 1.2, w * 0.2, h * 0.2), 0, Math.PI * 2, true); up.holes.push(uh);
    const upright = new THREE.ExtrudeGeometry(up, { depth: tb, bevelEnabled: false, curveSegments: 16 }); upright.translate(0, 0, -d / 2);
    const out = [upExtrude(base, tb), upright];
    const gs = new THREE.Shape(); gs.moveTo(-d / 2 + tb, tb); gs.lineTo(-d / 2 + tb + (d - tb) * 0.55, tb); gs.lineTo(-d / 2 + tb, tb + (h - tb) * 0.6); gs.closePath();
    for (const sx of [-1, 1]) { const g = new THREE.ExtrudeGeometry(gs, { depth: tb, bevelEnabled: false }); g.rotateY(Math.PI / 2); g.scale(1, 1, -1);
      g.translate(sx * (w / 2 - tb) - (sx < 0 ? 0 : tb) , 0, 0); out.push(g); }
    return out;
  },
  block(w, d, h) { const g = new THREE.BoxGeometry(w, h, d); g.translate(0, h / 2, 0); return [g]; },
};
// one placed part: [order, kind, x, y, w, d, h, rot] (x, y = plate lower-left corner; w, d = placed size). Returns a group in plate mm
// with the plate centred on the origin and plate y along -z (so a top view reads like the plate drawing).
function partGroup(p, side, sup, mats) {
  const [, kind, x, y, pw, pd, h, rot] = p, w = rot ? pd : pw, d = rot ? pw : pd;
  const g = new THREE.Group();
  for (const geo of (SHAPES[kind] || SHAPES.block)(w, d, h)) {
    const m = new THREE.Mesh(geo, mats.solid); m.position.y = sup; m.userData.solid = true; g.add(m);
    if (mats.ghost) { const q = new THREE.Mesh(geo, mats.ghost); q.position.y = sup; g.add(q); }
    if (mats.band) { const q = new THREE.Mesh(geo, mats.band); q.position.y = sup; q.renderOrder = 3; g.add(q); }
  }
  if (sup > 0) {                                  // support pins on a grid under the footprint
    const step = Math.max(12, Math.sqrt(w * d / 120)), nx = Math.max(2, Math.floor(w / step)), nz = Math.max(2, Math.floor(d / step));
    const pin = new THREE.InstancedMesh(SUP_GEO, mats.sup, nx * nz), M = new THREE.Matrix4(); let k = 0;
    for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) {
      M.makeScale(1.6, sup, 1.6).setPosition(-w / 2 + (i + 0.5) * w / nx, sup / 2, -d / 2 + (j + 0.5) * d / nz); pin.setMatrixAt(k++, M); }
    g.add(pin);
  }
  if (rot) g.rotation.y = Math.PI / 2;
  g.position.set(x + pw / 2 - side / 2, 0, -(y + pd / 2 - side / 2));
  g.userData.oid = p[0];
  return g;
}
const SUP_GEO = new THREE.CylinderGeometry(0.5, 0.5, 1, 6);
function resinMats(resin, planes) {
  const [col, op] = resinOf(resin);
  const solid = new THREE.MeshStandardMaterial({ color: col, roughness: resin === 'Clear' ? 0.15 : 0.55, metalness: 0.02,
    transparent: op < 1, opacity: op, side: THREE.DoubleSide, clippingPlanes: planes ? [planes.cut] : null });
  const sup = new THREE.MeshStandardMaterial({ color: col, roughness: 0.7, transparent: op < 1, opacity: op, clippingPlanes: planes ? [planes.cut] : null });
  return { solid, sup };
}

// Plate viewer used by the MES console windows (drawn on a canvas that lives in the console page).
// Left drag = rotate, right drag (or Shift + drag) = move, wheel = zoom, double-click = fit, click a part = select.
function makePartViewer(canvas, opt) {
  opt = opt || {};
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  r.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); r.localClippingEnabled = true;
  r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1.1; r.outputColorSpace = THREE.SRGBColorSpace;
  const sc = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, 1, 1, 20000);
  sc.add(new THREE.HemisphereLight(0xffffff, 0xaeb4bb, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(-0.6, 1.2, 0.8); sc.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.5); fill.position.set(0.7, 0.4, -0.6); sc.add(fill);
  const planes = { cut: new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e6), above: new THREE.Plane(new THREE.Vector3(0, 1, 0), -1e6),
                   low: new THREE.Plane(new THREE.Vector3(0, 1, 0), 1e6) };
  const root = new THREE.Group(); sc.add(root);
  let spec = null, level = null, parts = [], side = 600, orb = { az: -0.7, el: 0.62, dist: 1200, tx: 0, ty: 40, tz: 0 }, dirty = true, raf = 0;
  const bandMat = new THREE.MeshBasicMaterial({ color: '#16B5A6', side: THREE.DoubleSide, clippingPlanes: [planes.cut, planes.low] });
  const focusLine = new THREE.LineBasicMaterial({ color: '#137A79' });
  function clear() { root.traverse(o => { if (o.geometry && o.geometry !== SUP_GEO && o.geometry !== PLATE_GEO) o.geometry.dispose(); }); root.clear(); parts = []; }
  const PLATE_GEO = new THREE.BoxGeometry(1, 1, 1);
  function show(s) {
    spec = s; clear(); side = s.side || 600;
    const plate = new THREE.Mesh(PLATE_GEO, new THREE.MeshStandardMaterial({ color: '#D3D8DE', roughness: 0.45, metalness: 0.25 }));
    if (!s.single) { plate.scale.set(side, 8, side); plate.position.y = -4; root.add(plate);
      const grid = new THREE.GridHelper(side, 12, 0xB9BFC6, 0xC4C9CF); grid.position.y = 0.3; root.add(grid); }
    const byResin = {};
    for (const p of s.parts) {
      const res = p[9] || s.resin;
      if (!byResin[res]) { const m = resinMats(res, planes);
        m.ghost = new THREE.MeshStandardMaterial({ color: resinOf(res)[0], transparent: true, opacity: 0.22, depthWrite: false, clippingPlanes: [planes.above] });
        m.band = bandMat; byResin[res] = m; }
      const g = partGroup(s.single ? [p[0], p[1], (side - p[4]) / 2, (side - p[5]) / 2, p[4], p[5], p[6], p[7]] : p, side, s.sup ?? 6, byResin[res]);
      if (s.focus && p[0] === s.focus && !s.single) {
        const w = p[4], d = p[5], h = p[6] + (s.sup ?? 6), e = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w + 8, h + 4, d + 8)), focusLine);
        e.position.set(p[2] + w / 2 - side / 2, h / 2, -(p[3] + d / 2 - side / 2)); root.add(e);
      }
      root.add(g); parts.push(g);
    }
    if (s.single) { const pad = new THREE.Mesh(PLATE_GEO, new THREE.MeshStandardMaterial({ color: '#D5D9DE', roughness: 0.6 }));
      const p = s.parts[0]; pad.scale.set(p[4] * 1.3 + 20, 4, p[5] * 1.3 + 20); pad.position.y = -2; root.add(pad); }
    fit(); setLevel(level);
  }
  function fit() {
    const box = new THREE.Box3().setFromObject(root), c = box.getCenter(new THREE.Vector3()), sz = box.getSize(new THREE.Vector3());
    const R = Math.max(40, sz.length() / 2);
    orb = { az: spec && spec.single ? -0.65 : -0.55, el: spec && spec.single ? 0.5 : 0.78, dist: R / Math.sin(cam.fov * Math.PI / 360) * (spec && spec.single ? 0.62 : 0.68), tx: c.x, ty: c.y * 0.6, tz: c.z };
    dirty = true; kick();
  }
  function setLevel(z) {           // z = built height above the plate [mm]; null = everything built
    level = z;
    const c = z == null ? 1e6 : z;
    planes.cut.constant = c; planes.above.constant = -c; planes.low.constant = -(c - Math.max(1.2, (spec && spec.single ? 1.5 : 2.5)));
    bandMat.visible = z != null; dirty = true; kick();
  }
  // contour of every part at height z (plate mm, x right, y up from the plate's lower-left corner): [[x1, y1, x2, y2, focus]]
  const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3();
  function slice(z) {
    const out = [];
    root.updateMatrixWorld(true);
    for (const g of parts) {
      const foc = spec && spec.focus === g.userData.oid ? 1 : 0;
      g.traverse(o => {
        if (!o.userData.solid) return;
        const pos = o.geometry.attributes.position, idx = o.geometry.index, n = idx ? idx.count : pos.count, M = o.matrixWorld;
        const P = [_a, _b, _c];
        for (let t = 0; t < n; t += 3) {
          for (let k = 0; k < 3; k++) P[k].fromBufferAttribute(pos, idx ? idx.getX(t + k) : t + k).applyMatrix4(M);
          const pts = [];
          for (let k = 0; k < 3; k++) { const p = P[k], q = P[(k + 1) % 3], dp = p.y - z, dq = q.y - z;
            if ((dp < 0) !== (dq < 0)) { const f = dp / (dp - dq); pts.push([p.x + (q.x - p.x) * f, p.z + (q.z - p.z) * f]); } }
          if (pts.length === 2) out.push([pts[0][0] + side / 2, -pts[0][1] + side / 2, pts[1][0] + side / 2, -pts[1][1] + side / 2, foc]);
        }
      });
    }
    return out;
  }
  function size() {
    const W = canvas.clientWidth || 300, H = canvas.clientHeight || 200;
    if (canvas.width !== Math.round(W * r.getPixelRatio()) || canvas.height !== Math.round(H * r.getPixelRatio())) { r.setSize(W, H, false); dirty = true; }
    cam.aspect = W / Math.max(1, H); cam.updateProjectionMatrix();
  }
  function render() {
    raf = 0; if (!dirty) return; dirty = false; size();
    const ce = Math.cos(orb.el), se = Math.sin(orb.el);
    cam.position.set(orb.tx + orb.dist * ce * Math.sin(orb.az), orb.ty + orb.dist * se, orb.tz + orb.dist * ce * Math.cos(orb.az));
    cam.near = Math.max(1, orb.dist / 200); cam.far = orb.dist * 20; cam.updateProjectionMatrix(); cam.lookAt(orb.tx, orb.ty, orb.tz);
    r.render(sc, cam);
  }
  function kick() { if (!raf) raf = requestAnimationFrame(render); }
  let drag = null, moved = 0;
  const onDown = e => { drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey }; moved = 0; canvas.setPointerCapture(e.pointerId); };
  const onMove = e => { if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; moved += Math.abs(dx) + Math.abs(dy);
    if (drag.pan) { const k = 2 * orb.dist * Math.tan(cam.fov * Math.PI / 360) / Math.max(1, canvas.clientHeight), ca = Math.cos(orb.az), sa = Math.sin(orb.az);
      orb.tx -= (dx * ca - dy * sa * Math.sin(orb.el)) * k; orb.tz -= (-dx * sa - dy * ca * Math.sin(orb.el)) * k; orb.ty += dy * Math.cos(orb.el) * k; }
    else { orb.az -= dx * 0.008; orb.el = Math.max(-0.2, Math.min(1.56, orb.el + dy * 0.006)); }
    dirty = true; kick(); };
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  const onUp = e => { if (drag && moved < 4 && opt.onPick) { const rc = canvas.getBoundingClientRect();
      ndc.set((e.clientX - rc.left) / rc.width * 2 - 1, -(e.clientY - rc.top) / rc.height * 2 + 1); ray.setFromCamera(ndc, cam);
      const hit = ray.intersectObjects(parts, true).find(h => !h.object.isInstancedMesh && h.object.material.opacity > 0.3 && h.point.y <= planes.cut.constant + 0.01);
      if (hit) { let o = hit.object; while (o && !o.userData.oid) o = o.parent; if (o) opt.onPick(o.userData.oid); } }
    drag = null; };
  const onWheel = e => { e.preventDefault(); orb.dist = Math.max(40, Math.min(8000, orb.dist * Math.exp(e.deltaY * 0.0012))); dirty = true; kick(); };
  const onCtx = e => e.preventDefault(), onDbl = () => fit();
  canvas.addEventListener('pointerdown', onDown); canvas.addEventListener('pointermove', onMove); canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('wheel', onWheel, { passive: false }); canvas.addEventListener('contextmenu', onCtx); canvas.addEventListener('dblclick', onDbl);
  function dispose() {
    clear(); canvas.removeEventListener('pointerdown', onDown); canvas.removeEventListener('pointermove', onMove); canvas.removeEventListener('pointerup', onUp);
    canvas.removeEventListener('wheel', onWheel); canvas.removeEventListener('contextmenu', onCtx); canvas.removeEventListener('dblclick', onDbl);
    r.dispose(); try { r.forceContextLoss(); } catch (e) { }
  }
  return { show, setLevel, slice, fit, dispose, redraw: () => { dirty = true; kick(); }, get level() { return level; } };
}
window.makePartViewer = makePartViewer;

// ---------------------------------------------------------------- ① floor · platforms · rooms
function slab(box, top, side, h, y) {
  const [x0, z0, x1, z1] = box, g = new THREE.Group();
  b(g, x0, y - h, z0, x1, y, z1, mat(top), false).receiveShadow = true;
  world.add(g);
}
const ground = mesh(new THREE.PlaneGeometry(1, 1), mat('#E6E9ED'), false);
ground.rotation.x = -Math.PI / 2; ground.scale.set(SPAN * 4, SPAN * 4, 1); ground.position.set(CX, -0.16, CZ); world.add(ground);
const pickRooms = [];
const LABELS = [];
function label(cls, html, x, y, z, dy) {
  const el = document.createElement('div'); el.className = 'lb ' + cls; el.innerHTML = html; labelsEl.appendChild(el);
  const L = { el, p: new THREE.Vector3(x, y, z), dy: dy || 0, show: true, prio: { m: 4, n: 3, r: 2, p: 1, z: 0 }[cls] || 0 };
  LABELS.push(L); return L;
}
if (SITE) {
  for (const p of SITE.platforms) {
    slab(p.box, p.outside ? '#F1F3F5' : '#FAFAFB', null, 0.13, 0);
    label('z', p.name, (p.box[0] + p.box[2]) / 2, 0.02, p.box[1] + 0.35);
  }
  for (const w of SITE.walkways) slab(w, '#DDE1E6', null, 0.06, 0.004);
}
D.rooms.forEach((r, i) => {
  const [x0, z0, x1, z1] = r.box;
  if (r.corridor) return;
  const f = mesh(BOX, mat((PAL.roomTint || {})[r.key] || PAL.floor || '#E4E7EB'), false);
  f.scale.set(x1 - x0, 0.012, z1 - z0); f.position.set((x0 + x1) / 2, 0.008, (z0 + z1) / 2); f.receiveShadow = true;
  f.userData.tip = () => (cur.fa.r[i] || [])[3] || r.label; f.userData.prio = 0;
  world.add(f); pickRooms.push(f);
  // room edge: thin dark lines on the floor
  const e = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(x1 - x0, 0.001, z1 - z0)),
                                   new THREE.LineBasicMaterial({ color: 0x8A929C }));
  e.position.set((x0 + x1) / 2, 0.016, (z0 + z1) / 2); world.add(e);
  if (!SITE) {   // classic room layout: low walls
    const t = 0.05, wm = mat('#FFFFFF', { a: 0.55 });
    b(world, x0, 0, z0 - t / 2, x1, 0.14, z0 + t / 2, wm); b(world, x0, 0, z1 - t / 2, x1, 0.4, z1 + t / 2, wm);
    b(world, x0 - t / 2, 0, z0, x0 + t / 2, 0.4, z1, wm); b(world, x1 - t / 2, 0, z0, x1 + t / 2, 0.4, z1, wm);
  }
});
// room walls (toggle): thin translucent walls, 1 m, so the machines stay visible from above
const CORRIDOR_Z0 = (() => { const c = D.rooms.find(r => r.corridor); return c ? (c.box[1] + c.box[3]) / 2 : 3.9; })();
const WALLS = new THREE.Group(); world.add(WALLS);
if (SITE) D.rooms.forEach(r => {
  if (r.corridor) return;
  const [x0, z0, x1, z1] = r.box, t = 0.05, h = 1.0, wm = mat('#FFFFFF', { a: 0.72, r: 0.6 });
  const dz = GEO && GEO[D.rooms.indexOf(r)] && GEO[D.rooms.indexOf(r)].doorX;
  const door = dz != null ? dz : (x0 + x1) / 2, side = Math.abs(z0 - CORRIDOR_Z0) < Math.abs(z1 - CORRIDOR_Z0) ? 0 : 1;
  const wall = (ax, az, bx, bz) => { const m = b(WALLS, ax, 0, az, bx, h, bz, wm, false); };
  // wall facing the corridor gets a 1.2 m door gap
  const zc = side === 0 ? z0 : z1, zo = side === 0 ? z1 : z0;
  wall(x0, zo - t / 2, x1, zo + t / 2);
  wall(x0, zc - t / 2, Math.max(x0, door - 0.6), zc + t / 2); wall(Math.min(x1, door + 0.6), zc - t / 2, x1, zc + t / 2);
  wall(x0 - t / 2, z0, x0 + t / 2, z1); wall(x1 - t / 2, z0, x1 + t / 2, z1);
});
const ROOM_LB = D.rooms.map((r, i) => {
  if (r.corridor) return null;
  const [x0, z0, x1, z1] = r.box;
  return label('r', '', (x0 + x1) / 2, 0.95, z1 - 0.1);
});

// ---------------------------------------------------------------- ② equipment models (local units = mm, front = -w)
function stateParts(g) { g.userData.leds = []; g.userData.lamps = []; g.userData.glow = []; return g; }
function ledStrip(g, u0, u1, v0, v1, w) { const m = own(LED.Idle, {}); m.emissive = new THREE.Color(LED.Idle); m.emissiveIntensity = 0.15;
  b(g, u0, v0, w - 10, u1, v1, w, m, false); g.userData.leds.push(m); }
function stackLight(g, u, w, H) {           // signal tower on top: pole + lamp
  cyl(g, u, H, w, 14, 220, mat(C.steel, { m: 0.6, r: 0.4 }));
  const m = own('#C9CED4', { r: 0.3 }); m.emissive = new THREE.Color('#000000');
  cyl(g, u, H + 220, w, 55, 170, m); cyl(g, u, H + 390, w, 40, 25, mat(C.dark)); g.userData.lamps.push(m);
}
function cabinetBase(g, W, Dp, H, body) {
  b(g, -W / 2 + 30, 0, -Dp / 2 + 30, W / 2 - 30, 90, Dp / 2 - 30, mat(C.dark));
  b(g, -W / 2, 90, -Dp / 2, W / 2, H - 140, Dp / 2, mat(body || C.white, { r: 0.55 }));
  b(g, -W / 2 + 25, H - 140, -Dp / 2 + 25, W / 2 - 25, H, Dp / 2 - 25, mat(C.white2, { r: 0.5 }));
}
function window_(g, u0, u1, v0, v1, w) {
  const m = own(C.glass, { r: 0.15, m: 0.3 }); m.emissive = new THREE.Color('#C9D1D9'); m.emissiveIntensity = 0;
  b(g, u0, v0, w - 8, u1, v1, w, m, false); g.userData.glow.push(m);
}
// LINK SL-600 (official outer size 1,250 × 1,335 × 2,000 mm). Proportions from the public product photos in
// dashboard/assets/photos: rounded white top band, black front panel with a tinted build-chamber window, control column
// (two buttons, emergency stop) left of a vertical light bar, white lower panel, black plinth on casters, side service
// door, operator monitor and keyboard tray on a swing arm at the left side. The light bar shows the machine state.
function hollowBody(g, W, Dp, v0, v1, fw, op, CD, m) {         // white body with a chamber opening op = [u0, u1, y0, y1]
  const [a, c, y0, y1] = op;
  b(g, -W / 2, v0, fw + CD, W / 2, v1, Dp / 2, m);
  b(g, -W / 2, v0, fw, W / 2, y0, fw + CD, m); b(g, -W / 2, y1, fw, W / 2, v1, fw + CD, m);
  b(g, -W / 2, y0, fw, a, y1, fw + CD, m); b(g, c, y0, fw, W / 2, y1, fw + CD, m);
}
function roundBand(g, W, Dp, y0, y1, r, m) {                     // top band with rounded front and back edges
  const s = new THREE.Shape(), d = Dp / 2;
  s.moveTo(-d, y0); s.lineTo(d, y0); s.lineTo(d, y1 - r); s.quadraticCurveTo(d, y1, d - r, y1);
  s.lineTo(-d + r, y1); s.quadraticCurveTo(-d, y1, -d, y1 - r); s.closePath();
  const x = mesh(sideExtrude(s, W), m); g.add(x); return x;
}
function casters(g, W, Dp, h) {
  const dk = mat(C.dark, { r: 0.5 }), st = mat(C.steel, { m: 0.6, r: 0.35 });
  for (const su of [-1, 1]) for (const sw of [-1, 1]) {
    const u = su * (W / 2 - 90), w = sw * (Dp / 2 - 90);
    cyl(g, u, h * 0.3, w, 22, h * 0.7, st); cyl(g, u + su * 60, 0, w, 34, h * 0.25, st);           // leveling foot
    const wh = mesh(CYL, dk); wh.scale.set(h * 0.56, 40, h * 0.56); wh.rotation.z = Math.PI / 2; wh.position.set(u - su * 40, h * 0.28, w); g.add(wh);  // caster wheel
  }
}
function makeSL600(g, t) {
  const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
  const white = mat('#F4F5F6', { r: 0.45 }), black = mat('#1E2125', { r: 0.4, m: 0.1 }), side = mat('#E3E6E9', { r: 0.5 });
  const vb = 0.065 * H, v1 = 0.10 * H, vk = 0.455 * H, vh = 0.86 * H;
  const op = [-0.193 * W, 0.422 * W, 0.53 * H, 0.83 * H], CD = Math.min(760, Dp * 0.55);
  casters(g, W, Dp, vb);
  b(g, -W / 2 + 15, vb, fw + 15, W / 2 - 15, v1, Dp / 2 - 15, black);                                // plinth
  hollowBody(g, W, Dp, v1, vh, fw, op, CD, white);
  roundBand(g, W, Dp, vh, H, 150, white);
  // black front panel around the window + tinted glass
  const fz0 = fw - 4, fz1 = fw;
  b(g, -W / 2, vk, fz0, W / 2, op[2], fz1, black, false); b(g, -W / 2, op[3], fz0, W / 2, vh, fz1, black, false);
  b(g, -W / 2, op[2], fz0, op[0], op[3], fz1, black, false); b(g, op[1], op[2], fz0, W / 2, op[3], fz1, black, false);
  b(g, op[0], op[2], fw - 6, op[1], op[3], fw - 2, mat('#2A3036', { a: 0.42, r: 0.05, m: 0.2 }), false);
  const lit = own('#3A4149', { r: 0.7 }); lit.emissive = new THREE.Color('#D8E2EC'); lit.emissiveIntensity = 0;
  b(g, op[0], op[2], fw + CD - 8, op[1], op[3], fw + CD, lit, false); g.userData.glow.push(lit);
  // vertical light bar = machine state (brand cyan on the real machine, state colour here)
  const bar = own(LED.Idle, {}); bar.emissive = new THREE.Color(LED.Idle); bar.emissiveIntensity = 0.15;
  b(g, -0.3 * W, v1, fw - 8, -0.272 * W, vh, fw, bar, false); g.userData.leds.push(bar);
  // control column: two buttons and the emergency stop
  for (const du of [-0.43, -0.37]) cyl(g, du * W, 0.70 * H, fw - 8, 16, 12, mat('#E8EAED'), 'w');
  b(g, -0.425 * W, 0.6 * H, fw - 10, -0.375 * W, 0.6 * H + 62, fw, mat('#E3B400', { r: 0.4 }), false);
  cyl(g, -0.4 * W, 0.6 * H + 31, fw - 18, 17, 10, mat('#C62828', { r: 0.4 }), 'w');
  b(g, 0.26 * W, 0.885 * H, fw - 2, 0.46 * W, 0.905 * H, fw + 2, mat('#7C858F'), false);              // badge strip
  // right side: service door with hinges and handle
  const sx = W / 2;
  b(g, sx, 0.3 * H, -0.28 * Dp, sx + 5, 0.75 * H, 0.33 * Dp, side, false);
  for (const v of [0.36, 0.52, 0.68]) b(g, sx + 5, v * H, -0.29 * Dp - 20, sx + 16, v * H + 60, -0.29 * Dp + 10, mat(C.steel, { m: 0.6 }), false);
  b(g, sx + 5, 0.5 * H, 0.27 * Dp, sx + 18, 0.56 * H, 0.29 * Dp, mat(C.dark), false);
  // top: four recessed lift handles
  for (const [u, w] of [[-0.25, -0.15], [0.25, -0.15], [-0.05, -0.33], [0.05, 0.3]]) b(g, u * W - 55, H - 4, w * Dp - 12, u * W + 55, H + 1, w * Dp + 12, mat('#5F6670'), false);
  // operator station on a swing arm (left side)
  const ax = -W / 2, st = mat('#D5D9DE', { r: 0.4, m: 0.2 });
  b(g, ax - 30, 0.42 * H, fw + 120, ax, 0.5 * H, fw + 220, st);
  b(g, ax - 330, 0.455 * H, fw + 140, ax - 30, 0.475 * H, fw + 200, st);
  b(g, ax - 640, 0.48 * H, fw + 30, ax - 140, 0.495 * H, fw + 330, mat('#F2F3F5', { r: 0.5 }));         // keyboard tray
  b(g, ax - 560, 0.495 * H, fw + 70, ax - 230, 0.5 * H, fw + 200, mat(C.dark), false);                   // keyboard
  b(g, ax - 430, 0.5 * H, fw + 250, ax - 380, 0.66 * H, fw + 290, st);                                   // monitor post
  b(g, ax - 660, 0.66 * H, fw + 220, ax - 145, 0.815 * H, fw + 260, mat('#15181B', { r: 0.3 }));         // monitor
  b(g, ax - 645, 0.668 * H, fw + 216, ax - 160, 0.807 * H, fw + 220, mat('#26303A', { r: 0.15 }), false);
  g.userData.chambers = [{ cu: (op[0] + op[1]) / 2, cw: fw + CD / 2, v0: op[2], v1: op[3], ww: op[1] - op[0], CD }];
}
// LINK SL-1600 (size estimated from photos): long cabinet, four front sections, tinted window band with a light strip
// under it, small operator screen in the third section, grey side module with cabinet doors.
function makeSL1600(g, t) {
  const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
  const white = mat('#F4F5F6', { r: 0.45 }), seam = mat('#C9CED4'), grey = mat('#A9AFB6', { r: 0.5 });
  const vb = 0.055 * H, vw0 = 0.47 * H, vw1 = 0.80 * H;
  b(g, -W / 2 + 10, 0, fw + 10, W / 2 - 10, vb, Dp / 2 - 10, mat('#1E2125'));
  b(g, -W / 2, vb, fw, W / 2, 0.9 * H, Dp / 2, white);
  roundBand(g, W, Dp, 0.9 * H, H, 120, white);
  b(g, -W / 2, vw0, fw - 4, W / 2, vw1, fw, mat('#2B3036', { r: 0.2, m: 0.2 }), false);
  for (let k = 1; k < 4; k++) b(g, -W / 2 + k * W / 4 - 3, vb, fw - 6, -W / 2 + k * W / 4 + 3, H, fw, seam, false);
  const bar = own(LED.Idle, {}); bar.emissive = new THREE.Color(LED.Idle); bar.emissiveIntensity = 0.15;
  b(g, -W / 2, vw0 - 30, fw - 8, W / 2, vw0 - 12, fw, bar, false); g.userData.leds.push(bar);
  b(g, 0.07 * W, 0.63 * H, fw - 8, 0.13 * W, 0.74 * H, fw - 4, mat('#4E6E86', { r: 0.2 }), false);       // screen
  for (let k = 0; k < 4; k++) cyl(g, 0.075 * W + k * 40, 0.6 * H, fw - 8, 9, 8, mat('#E8EAED'), 'w');
  b(g, W / 2, vb, -Dp / 2, W / 2 + 6, 0.9 * H, Dp / 2, grey, false);                                       // side module
  for (const [v0, v1] of [[0.08, 0.42], [0.46, 0.86]]) for (const w of [-0.42, 0.02]) {
    b(g, W / 2 + 6, v0 * H, w * Dp, W / 2 + 12, v1 * H, (w + 0.4) * Dp, mat('#B8BEC5', { r: 0.5 }), false);
    b(g, W / 2 + 12, (v0 + v1) / 2 * H, (w + 0.36) * Dp, W / 2 + 22, (v0 + v1) / 2 * H + 70, (w + 0.38) * Dp, mat(C.dark), false); }
}
// LINK SL-2300 (size estimated from photos): centre build module with a two-step hood and tinted window band,
// left and right service towers with vertical handle slots, black plinth.
function makeSL2300(g, t) {
  const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
  const white = mat('#F4F5F6', { r: 0.45 }), dark = mat('#1E2125'), seam = mat('#C9CED4');
  const vb = 0.06 * H, ct = 0.27 * W;
  b(g, -W / 2 - 40, 0, fw - 40, W / 2 + 40, vb * 0.5, Dp / 2 + 40, dark);
  for (const s of [-1, 1]) {
    const u0 = s < 0 ? -W / 2 : ct, u1 = s < 0 ? -ct : W / 2;
    b(g, u0, vb * 0.5, fw + 10, u1, vb, Dp / 2 - 10, dark);
    b(g, u0, vb, fw, u1, 0.72 * H, Dp / 2, white);
    b(g, u0, 0.72 * H, fw, u1, 0.77 * H, Dp / 2, white);
    b(g, u0, 0.475 * H, fw - 4, u1, 0.482 * H, fw, seam, false);
    const uc = (u0 + u1) / 2; b(g, uc - 22, 0.55 * H, fw - 10, uc + 22, 0.68 * H, fw, dark, false);           // handle slot
  }
  b(g, -ct, vb * 0.5, fw + 10, ct, vb, Dp / 2 - 10, dark);
  b(g, -ct, vb, fw, ct, 0.72 * H, Dp / 2, white);
  b(g, -ct, 0.37 * H, fw - 4, ct, 0.61 * H, fw, mat('#2B3036', { r: 0.2, m: 0.2 }), false);
  b(g, -3, vb, fw - 6, 3, 0.72 * H, fw, seam, false);
  b(g, -ct - 0.02 * W, 0.72 * H, fw - 30, ct + 0.02 * W, 0.86 * H, Dp / 2 - 60, white);                     // hood
  b(g, -ct - 0.02 * W, 0.72 * H, fw - 32, ct + 0.02 * W, 0.735 * H, fw - 26, mat('#9AA1AA'), false);
  b(g, -ct + 0.04 * W, 0.86 * H, fw + 60, ct - 0.04 * W, H, Dp / 2 - 120, white);
  const bar = own(LED.Idle, {}); bar.emissive = new THREE.Color(LED.Idle); bar.emissiveIntensity = 0.15;
  b(g, -ct, 0.355 * H, fw - 8, ct, 0.365 * H, fw, bar, false); g.userData.leds.push(bar);
}
// close-up details shared by the cabinets: door seams, handles, vent slats, kick plate, top service hatch, badge
function detailFront(g, W, H, fw) {
  const seam = mat('#B4BAC2'), steel = mat(C.steel, { m: 0.6, r: 0.35 }), dark = mat(C.dark, { r: 0.5 });
  b(g, -W / 2 + 6, 92, fw - 3, W / 2 - 6, 130, fw, dark, false);                                     // kick plate
  for (const u of [-W * 0.42, W * 0.27]) b(g, u - 3, 140, fw - 2, u + 3, H * 0.3, fw, seam, false);  // door seams
  b(g, -W * 0.42, H * 0.3 - 3, fw - 2, W * 0.47, H * 0.3 + 3, fw, seam, false);
  for (let k = 0; k < 7; k++) { const v = 170 + k * 34; b(g, -W * 0.38, v, fw - 5, -W * 0.06, v + 14, fw, dark, false); }   // vent
  b(g, W * 0.12, H * 0.17, fw - 30, W * 0.15, H * 0.26, fw - 2, steel, false);                       // door handle
  b(g, W * 0.33, H * 0.42, fw - 4, W * 0.45, H * 0.45, fw, mat('#E8EAED'), false);                  // badge plate
  b(g, -W * 0.3, H - 1, -W * 0.25, W * 0.3, H + 6, W * 0.25, mat('#D5D9DE', { r: 0.5 }), false);    // top service hatch
  for (const s of [-1, 1]) b(g, s * W * 0.2 - 40, H + 6, -12, s * W * 0.2 + 40, H + 26, 12, steel, false);
}
function makeCabinet(g, t, kind) {
  const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
  const R = Math.min(W * 0.26, H * 0.28), vc = H * 0.55, FT = 24, CD = Math.min(Dp * 0.55, 900), w0 = fw + FT, w1 = w0 + CD;
  b(g, -W / 2 + 30, 0, -Dp / 2 + 30, W / 2 - 30, 90, Dp / 2 - 30, mat(C.dark));
  b(g, -W / 2 + 25, H - 140, -Dp / 2 + 25, W / 2 - 25, H, Dp / 2 - 25, mat(C.white2, { r: 0.5 }));
  const body = mat(C.white, { r: 0.55 });
  // front panel with a round door window, hollow chamber behind it (the plate being washed / cured is visible)
  const fp = new THREE.Shape(); fp.moveTo(-W / 2, 90); fp.lineTo(W / 2, 90); fp.lineTo(W / 2, H - 140); fp.lineTo(-W / 2, H - 140); fp.closePath();
  const hole = new THREE.Path(); hole.absarc(0, vc, R, 0, Math.PI * 2, true); fp.holes.push(hole);
  const front = mesh(new THREE.ExtrudeGeometry(fp, { depth: FT, bevelEnabled: false, curveSegments: 48 }), body); front.position.z = fw; g.add(front);
  b(g, -W / 2, 90, w1, W / 2, H - 140, Dp / 2, body);
  b(g, -W / 2, 90, w0, -R, H - 140, w1, body); b(g, R, 90, w0, W / 2, H - 140, w1, body);
  b(g, -R, 90, w0, R, vc - R, w1, body); b(g, -R, vc + R, w0, R, H - 140, w1, body);
  const m = own(kind === 'uv' ? '#3A3550' : '#3A4652', { r: 0.6 }); m.emissive = new THREE.Color(kind === 'uv' ? '#7B6CE0' : '#6FA8D6'); m.emissiveIntensity = 0;
  b(g, -R, vc - R, w1 - 8, R, vc + R, w1, m, false); g.userData.glow.push(m);                      // back wall (lit while running)
  cyl(g, 0, vc, fw - 3, R, 6, mat(kind === 'uv' ? '#D9D4F0' : '#DCE6EE', { a: 0.16, r: 0.05 }), 'w');   // glass
  const ring = mesh(new THREE.TorusGeometry(R + 18, 22, 12, 64), mat(C.steel, { m: 0.6, r: 0.3 })); ring.position.set(0, vc, fw - 6); g.add(ring);
  b(g, -W * 0.3, H * 0.2, fw - 8, W * 0.3, H * 0.25, fw, mat(C.steel, { m: 0.5 }), false);          // handle bar
  b(g, W * 0.3, H * 0.62, fw - 10, W * 0.44, H * 0.74, fw, mat(C.dark, { r: 0.3 }), false);          // control panel
  b(g, W * 0.315, H * 0.635, fw - 12, W * 0.425, H * 0.725, fw - 10, mat('#3E6E8C', { r: 0.2 }), false);
  ledStrip(g, -W * 0.42, W * 0.42, H - 200, H - 175, fw);
  stackLight(g, W / 2 - 110, -Dp / 2 + 110, H);
  g.userData.post = kind;
  g.userData.chambers = [{ cu: 0, cw: (w0 + w1) / 2, v0: vc - R, v1: vc + R, ww: 2 * R, CD }];
}
function legs4(g, W, Dp, H, m) { for (const su of [-1, 1]) for (const sw of [-1, 1]) b(g, su * W / 2 - 30 * su - 20, 0, sw * Dp / 2 - 30 * sw - 20, su * W / 2 - 30 * su + 20, H, sw * Dp / 2 - 30 * sw + 20, m); }
function table(g, W, Dp, H) { b(g, -W / 2, H - 40, -Dp / 2, W / 2, H, Dp / 2, mat(C.table)); legs4(g, W, Dp, H - 40, mat(C.steel, { m: 0.5 })); }
// [v0.8.2] the other factory equipment as solid models (proportions of common products of each kind, sizes from
// layout.json). Not simulated machines are switched off. Screens show a CAD view (3D design room), an MES page
// (MES room) and the live cell status (video wall, follows the replay).
const K = { wh: mat('#F4F5F6', { r: 0.45 }), lg: mat('#E3E6E9', { r: 0.5 }), mg: mat('#B9BFC6', { r: 0.5 }), dg: mat('#5A6068', { r: 0.45 }),
            bk: mat('#1E2125', { r: 0.4, m: 0.1 }), st: mat(C.steel, { m: 0.6, r: 0.35 }), win: mat('#2A3036', { r: 0.15, m: 0.3 }),
            gl: mat('#DCE6EE', { a: 0.2, r: 0.05 }), pc: mat('#E8EEF2', { a: 0.16, r: 0.05 }), rb: mat('#2B2F35', { r: 0.8 }),
            red: mat('#B23A3A', { r: 0.4 }), wood: mat('#C2A57E', { r: 0.8 }), box: mat('#CDB590', { r: 0.85 }),
            arm: mat('#EDEEF0', { r: 0.35 }), seat: mat('#3A3F46', { r: 0.7 }) };
function cylU(g, u, v, w, r, len, m) { const x = mesh(CYL, m); x.scale.set(2 * r, len, 2 * r); x.rotation.z = Math.PI / 2; x.position.set(u, v, w); g.add(x); return x; }
function wheelW(g, u, v, w, r, wd) { const x = cyl(g, u, v, w, r, wd, K.rb, 'w'); cyl(g, u, v, w, r * 0.55, wd + 6, K.st, 'w'); return x; }
function rot(g, x, y, z, ry, rx, rz) { const q = new THREE.Group(); q.position.set(x, y, z); q.rotation.set(rx || 0, ry || 0, rz || 0); g.add(q); return q; }
// screens: unlit plane facing the front (-w); world.scale.z = -1, so the texture is flipped back with scale.x
const TEX = {};
function canvasTex(w, h, draw) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; t.userData = { c }; return t; }
function screen(g, cu, cv, w, sw, sh, tex) {
  const m = mesh(new THREE.PlaneGeometry(sw, sh), new THREE.MeshBasicMaterial({ map: tex, toneMapped: false }), false);
  m.rotation.y = Math.PI; m.scale.x = -1; m.position.set(cu, cv, w); g.add(m); return m;
}
const FONT = 'InterMES, Arial, sans-serif';
function texCAD() { return TEX.cad || (TEX.cad = canvasTex(512, 320, (x, W, H) => {
  x.fillStyle = '#2B3038'; x.fillRect(0, 0, W, H); x.fillStyle = '#3A4049'; x.fillRect(0, 0, W, 22); x.fillRect(0, 22, 70, H);
  x.fillStyle = '#353B44'; x.fillRect(W - 110, 22, 110, H);
  for (let k = 0; k < 9; k++) { x.fillStyle = '#5A6270'; x.fillRect(12, 34 + k * 30, 46, 18); }
  for (let k = 0; k < 11; k++) { x.fillStyle = k === 3 ? '#137A79' : '#59606B'; x.fillRect(W - 100, 32 + k * 22, 70 - (k % 3) * 14, 9); }
  x.strokeStyle = '#3F4651'; x.lineWidth = 1;
  for (let k = 0; k < 14; k++) { x.beginPath(); x.moveTo(70 + k * 24, H); x.lineTo(150 + k * 14, 150); x.stroke(); }
  for (let k = 0; k < 6; k++) { x.beginPath(); x.moveTo(70, 160 + k * 28); x.lineTo(W - 110, 160 + k * 28); x.stroke(); }
  const gr = x.createLinearGradient(150, 70, 330, 230); gr.addColorStop(0, '#E9ECEF'); gr.addColorStop(1, '#8E98A4');
  x.fillStyle = gr; x.beginPath(); x.ellipse(240, 160, 115, 62, -0.15, 0, Math.PI * 2); x.fill();
  x.strokeStyle = '#7FB8C9'; x.lineWidth = 2; x.beginPath(); x.ellipse(240, 160, 115, 62, -0.15, 0, Math.PI * 2); x.stroke();
  x.beginPath(); x.ellipse(240, 152, 70, 34, -0.15, 0, Math.PI * 2); x.stroke();
  x.fillStyle = '#AEB4BB'; x.font = `600 12px ${FONT}`; x.fillText('lamp_lens_v3.stl', 80, 15);
})); }
function texMES() { return TEX.mes || (TEX.mes = canvasTex(512, 320, (x, W, H) => {
  x.fillStyle = '#F4F5F7'; x.fillRect(0, 0, W, H); x.fillStyle = '#23272D'; x.fillRect(0, 0, W, 30);
  x.fillStyle = '#FFFFFF'; x.font = `700 15px ${FONT}`; x.fillText('MES · Orders', 12, 20);
  for (let k = 0; k < 4; k++) { x.fillStyle = '#FFFFFF'; x.fillRect(12 + k * 124, 42, 114, 58); x.fillStyle = '#8A929C'; x.fillRect(22 + k * 124, 54, 50, 7);
    x.fillStyle = '#2B2F35'; x.fillRect(22 + k * 124, 70, 64 - k * 9, 18); }
  x.fillStyle = '#FFFFFF'; x.fillRect(12, 110, 300, 198); x.fillRect(322, 110, 178, 198);
  for (let k = 0; k < 9; k++) { x.fillStyle = k % 2 ? '#F4F5F7' : '#FFFFFF'; x.fillRect(16, 118 + k * 20, 292, 18);
    x.fillStyle = '#5F6670'; x.fillRect(22, 124 + k * 20, 60, 6); x.fillRect(110, 124 + k * 20, 90, 6);
    x.fillStyle = k === 2 ? '#C62828' : k === 5 ? '#F2A900' : '#AEB4BB'; x.fillRect(230, 123 + k * 20, 40, 8); }
  for (let k = 0; k < 7; k++) { const h = 30 + ((k * 37) % 110); x.fillStyle = k === 4 ? '#137A79' : '#5A6270'; x.fillRect(334 + k * 23, 296 - h, 14, h); }
})); }
function texRack() { return TEX.rack || (TEX.rack = canvasTex(128, 512, (x, W, H) => {
  x.fillStyle = '#14171A'; x.fillRect(0, 0, W, H); let y = 8;
  const units = [2, 1, 1, 2, 1, 1, 4, 2, 1, 1, 2, 2, 1, 4, 2, 1, 1, 2];
  for (const u of units) { const h = u * 11.5 - 2; if (y + h > H - 8) break;
    x.fillStyle = u === 4 ? '#2E333A' : '#3A4048'; x.fillRect(8, y, W - 16, h);
    x.fillStyle = '#23272D'; for (let k = 0; k < 8; k++) x.fillRect(14 + k * 9, y + 3, 5, h - 6);
    x.fillStyle = '#7FD08A'; x.fillRect(W - 26, y + 3, 4, 3); x.fillStyle = (y * 7) % 3 ? '#6FA8D6' : '#7FD08A'; x.fillRect(W - 19, y + 3, 4, 3);
    y += h + 2; }
})); }
const WALL = { tex: null };
function drawWall(fa) {
  const t = WALL.tex; if (!t) return;
  const c = t.userData.c, x = c.getContext('2d'), W = c.width, H = c.height;
  x.fillStyle = '#F4F5F7'; x.fillRect(0, 0, W, H); x.fillStyle = '#23272D'; x.fillRect(0, 0, W, 64);
  x.fillStyle = '#FFFFFF'; x.font = `700 30px ${FONT}`; x.fillText('Resin print cell · live', 24, 43);
  x.textAlign = 'right'; x.font = `600 26px ${FONT}`; x.fillText(fa.l, W - 24, 42); x.textAlign = 'left';
  [['WIP', fa.k[0]], ['Completed', fa.k[1]], ['Late (open)', fa.k[2]]].forEach(([n, v], k) => {
    x.fillStyle = '#FFFFFF'; x.fillRect(24 + k * 330, 84, 310, 120);
    x.fillStyle = '#6B737D'; x.font = `600 24px ${FONT}`; x.fillText(n, 44 + k * 330, 122);
    x.fillStyle = k === 2 && v > 0 ? '#C62828' : '#23272D'; x.font = `700 56px ${FONT}`; x.fillText(String(v), 44 + k * 330, 186); });
  x.fillStyle = '#FFFFFF'; x.fillRect(24, 224, 470, 330); x.fillRect(518, 224, 482, 330);
  x.fillStyle = '#6B737D'; x.font = `600 22px ${FONT}`; x.fillText('Machines', 44, 258); x.fillText('Queue by room', 538, 258);
  // [v0.8.3] every simulated unit (was the first 6 only): 1 column up to 6, then 2 or 3 columns with smaller rows
  const nS = SIM.length, cols = nS <= 6 ? 1 : nS <= 14 ? 2 : 3, rowsN = Math.ceil(nS / cols), rh = Math.min(42, 252 / Math.max(1, rowsN)), cw = 450 / cols;
  SIM.forEach((s, k) => { const st = D.states[fa.m[s.unit]], col = LED[st.key] || LED.Idle, cx = 44 + Math.floor(k / rowsN) * cw, y = 300 + (k % rowsN) * rh;
    const fs = Math.max(12, Math.round(rh * 0.57));
    x.fillStyle = '#23272D'; x.font = `700 ${fs}px ${FONT}`; x.fillText(s.name, cx, y);
    const bw = cols === 1 ? 150 : cw - 90; x.fillStyle = col; x.fillRect(cx + (cols === 1 ? 156 : 70), y - rh * 0.52, bw, rh * 0.72);
    x.fillStyle = ink(col); x.font = `600 ${Math.max(11, fs - 4)}px ${FONT}`; x.fillText(st.key, cx + (cols === 1 ? 168 : 76), y); });
  D.rooms.filter(r => !r.corridor).slice(0, 7).forEach((r, k) => { const [wait, proc] = fa.r[D.rooms.indexOf(r)] || [0, 0], y = 296 + k * 36;
    x.fillStyle = '#4A515B'; x.font = `600 19px ${FONT}`; x.fillText(r.label.split(' (')[0].slice(0, 14), 538, y);
    x.fillStyle = '#5A6270'; x.fillRect(720, y - 16, Math.min(260, proc * 26), 18);
    x.fillStyle = wait >= 10 ? '#F2A900' : '#C9CED4'; x.fillRect(720 + Math.min(260, proc * 26), y - 16, Math.min(260, wait * 14), 18); });
  t.needsUpdate = true;
}
function chair(g, u, w, face) {               // office chair, seat front toward face (radians around v)
  const q = rot(g, u, 0, w, face);
  for (let k = 0; k < 5; k++) { const a = k * Math.PI * 2 / 5, s = rot(q, 0, 40, 0, a); b(s, -14, -14, 0, 14, 14, 280, K.bk, false); cyl(q, Math.sin(a) * 270, 0, Math.cos(a) * 270, 22, 30, K.bk); }
  cyl(q, 0, 40, 0, 26, 380, K.st); b(q, -240, 420, -230, 240, 490, 230, K.seat); b(q, -230, 500, 190, 230, 1050, 250, K.seat);
  for (const s of [-1, 1]) { b(q, s * 250 - 15, 490, -60, s * 250 + 15, 680, -30, K.bk, false); b(q, s * 250 - 30, 680, -200, s * 250 + 30, 700, 80, K.bk, false); }
  return q;
}
function monitor(g, u, v, w, tex, ang) {         // 24-inch monitor on a stand, screen facing -w
  const q = rot(g, u, v, w, ang || 0);
  b(q, -110, 0, -90, 110, 12, 90, K.bk); b(q, -25, 12, 20, 25, 330, 50, K.bk);
  b(q, -280, 140, -20, 280, 470, 20, K.bk); screen(q, 0, 305, -21, 535, 305, tex); return q;
}
function makeDesk(g, t, e) {
  const W = t.W, Dp = t.D, H = 740, fw = -Dp / 2, cad = String(e && e.id || '').startsWith('DS');
  table(g, W, Dp, H); b(g, -W / 2 + 60, H - 340, Dp / 2 - 60, W / 2 - 60, H - 40, Dp / 2 - 40, mat(C.table), false);   // modesty panel
  monitor(g, -290, H, Dp / 2 - 200, cad ? texCAD() : texMES(), 0.12); monitor(g, 290, H, Dp / 2 - 200, cad ? texCAD() : texMES(), -0.12);
  b(g, -230, H, fw + 140, 230, H + 22, fw + 290, K.dg, false); b(g, 300, H, fw + 170, 360, H + 25, fw + 270, K.dg, false);   // keyboard, mouse
  b(g, W / 2 - 300, 0, Dp / 2 - 520, W / 2 - 100, 460, Dp / 2 - 80, K.bk);                                                // PC tower
  if (cad) { b(g, -W / 2 + 120, H, fw + 120, -W / 2 + 380, H + 14, fw + 300, K.lg, false); }                                // sketch pad
  chair(g, 0, fw - 380, Math.PI);
}
const MAKE_EXTRA = {
  fdm: (g, t) => {                               // enclosed FDM printer on a material cabinet
    const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2, vb = H * 0.42, CD = Dp * 0.72;
    b(g, -W / 2 + 20, 0, fw + 20, W / 2 - 20, 60, Dp / 2 - 20, K.bk);
    b(g, -W / 2, 60, fw, W / 2, vb, Dp / 2, K.lg);
    for (const v of [60 + (vb - 60) / 2, vb]) b(g, -W / 2 + 20, v - 6, fw - 2, W / 2 - 20, v - 2, fw, K.mg, false);
    for (const v of [60 + (vb - 60) * 0.3, 60 + (vb - 60) * 0.8]) b(g, -90, v, fw - 22, 90, v + 16, fw, K.st, false);
    hollowBody(g, W, Dp, vb, H - 90, fw, [-W * 0.4, W * 0.4, vb + 60, H - 160], CD, K.wh);
    b(g, -W / 2, H - 90, fw + 10, W / 2, H, Dp / 2, K.lg);
    b(g, -W * 0.4, vb + 60, fw + CD - 8, W * 0.4, H - 160, fw + CD, K.dg, false);              // inside back wall
    b(g, -W * 0.3, vb + 150, fw + 70, W * 0.3, vb + 165, fw + CD - 40, K.bk);                     // build plate
    b(g, -W * 0.39, H - 250, fw + 120, W * 0.39, H - 235, fw + 135, K.st, false); b(g, -W * 0.39, H - 250, fw + CD - 80, W * 0.39, H - 235, fw + CD - 65, K.st, false);
    b(g, -W * 0.1, H - 260, fw + 120, -W * 0.1 + 15, H - 245, fw + CD - 65, K.st, false);
    b(g, -W * 0.1 - 40, H - 300, fw + 260, -W * 0.1 + 55, H - 220, fw + 350, K.bk, false);       // print head
    b(g, -W * 0.42, vb + 40, fw - 8, W * 0.42, H - 140, fw - 2, K.gl, false);                     // glass door
    b(g, W * 0.36, vb + 260, fw - 20, W * 0.39, vb + 420, fw - 8, K.st, false);
    b(g, -W * 0.38, H - 82, fw - 4, -W * 0.18, H - 20, fw + 10, K.bk, false);                    // touch screen
    ledStrip(g, W * 0.05, W * 0.4, H - 60, H - 48, fw + 10);
  },
  mbj: (g, t) => {                               // industrial metal printer (binder jet / powder bed): glovebox door, control column, filter unit
    const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2, vt = H - 260;
    b(g, -W / 2 + 30, 0, fw + 30, W / 2 - 30, 100, Dp / 2 - 30, K.bk);
    b(g, -W / 2, 100, fw, W / 2, vt, Dp / 2, K.lg);
    b(g, -W / 2 + 40, 160, fw - 18, W * 0.18, vt - 60, fw, K.wh);                                 // door
    b(g, -W * 0.34, vt - 620, fw - 24, W * 0.04, vt - 220, fw - 18, K.win, false);               // window
    for (const u of [-W * 0.26, -W * 0.04]) { const r = mesh(new THREE.TorusGeometry(85, 18, 10, 32), K.bk); r.position.set(u, vt - 820, fw - 22); g.add(r);
      cyl(g, u, vt - 820, fw - 20, 80, 6, K.dg, 'w'); }                                           // glove ports
    b(g, W * 0.12, 500, fw - 40, W * 0.15, vt - 500, fw - 18, K.st, false);                       // door handle
    b(g, W * 0.22, 160, fw - 6, W / 2 - 40, vt - 60, fw, K.mg, false);                           // control column
    b(g, W * 0.25, vt - 640, fw - 30, W / 2 - 70, vt - 330, fw - 6, K.bk, false);
    b(g, W * 0.265, vt - 620, fw - 34, W / 2 - 85, vt - 350, fw - 30, mat('#3E6E8C', { r: 0.2 }), false);
    cyl(g, W * 0.36, vt - 780, fw - 20, 32, 30, K.red, 'w');
    b(g, -W / 2 + 80, vt, -Dp * 0.05, W * 0.15, H, Dp / 2 - 60, K.wh);                          // filter / gas unit on top
    cyl(g, W * 0.3, vt, Dp * 0.2, 110, 200, K.st);
    ledStrip(g, -W / 2 + 60, W * 0.18, vt - 45, vt - 30, fw - 18);
    stackLight(g, W / 2 - 120, -Dp / 2 + 120, vt);
  },
  cnc: (g, t) => {                               // vertical machining centre: sliding doors, pendant, chip bin
    const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
    b(g, -W / 2 + 40, 0, fw + 40, W / 2 - 40, 120, Dp / 2 - 40, K.bk);
    b(g, -W / 2, 120, fw, W / 2, H * 0.36, Dp / 2, K.mg);
    b(g, -W / 2, H * 0.36, fw + 60, W / 2, H - 80, Dp / 2, K.wh);
    b(g, -W / 2 + 20, H - 80, fw + 80, W / 2 - 20, H, Dp / 2 - 20, K.lg);
    b(g, -W / 2, H * 0.36, fw, W / 2, H * 0.36 + 60, fw + 60, K.mg);
    for (const [u0, u1] of [[-W * 0.44, -W * 0.13], [-W * 0.15, W * 0.16]]) {
      b(g, u0, H * 0.36 + 60, fw + 20, u1, H * 0.88, fw + 50, K.wh);
      b(g, u0 + 60, H * 0.45, fw + 14, u1 - 60, H * 0.82, fw + 20, K.win, false);
      b(g, u1 - 50, H * 0.55, fw - 10, u1 - 30, H * 0.72, fw + 20, K.st, false); }
    b(g, -W / 2, H * 0.88, fw + 20, W / 2, H * 0.88 + 50, fw + 60, K.bk, false);
    const p = rot(g, W * 0.34, H * 0.42, fw - 80, 0.25);                                       // control pendant
    b(p, -210, 0, -40, 210, 640, 60, K.bk); b(p, -180, 330, -46, 180, 600, -40, mat('#3E6E8C', { r: 0.2 }), false);
    for (let k = 0; k < 4; k++) b(p, -170, 60 + k * 60, -46, 170, 100 + k * 60, -40, K.dg, false);
    b(g, W * 0.3, 0, Dp * 0.15, W / 2, 500, Dp / 2, K.dg);                                     // chip bin
    ledStrip(g, -W * 0.44, W * 0.16, H * 0.9, H * 0.9 + 25, fw + 20);
    stackLight(g, W / 2 - 120, Dp / 2 - 150, H);
  },
  robot_cell: (g, t) => {                        // robot post-processing cell: guard frame with clear panels, 6-axis arm, fixture table
    const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2, fr = mat('#4A4F56', { r: 0.4, m: 0.3 });
    b(g, -W / 2, 0, fw, W / 2, 60, Dp / 2, K.mg);
    for (const su of [-1, 1]) for (const sw of [-1, 1]) b(g, su * W / 2 - 25, 60, sw * Dp / 2 - 25, su * W / 2 + 25, H, sw * Dp / 2 + 25, fr);
    for (const v of [H - 40, 900]) { b(g, -W / 2, v, fw - 20, W / 2, v + 40, fw + 20, fr, false); b(g, -W / 2, v, Dp / 2 - 20, W / 2, v + 40, Dp / 2 + 20, fr, false);
      b(g, -W / 2 - 20, v, fw, -W / 2 + 20, v + 40, Dp / 2, fr, false); b(g, W / 2 - 20, v, fw, W / 2 + 20, v + 40, Dp / 2, fr, false); }
    b(g, -W / 2 + 25, 200, fw - 4, W / 2 - 25, H - 40, fw + 4, K.pc, false); b(g, -W / 2 + 25, 200, Dp / 2 - 4, W / 2 - 25, H - 40, Dp / 2 + 4, K.pc, false);
    b(g, -W / 2 - 4, 200, fw + 25, -W / 2 + 4, H - 40, Dp / 2 - 25, K.pc, false); b(g, W / 2 - 4, 200, fw + 25, W / 2 + 4, H - 40, Dp / 2 - 25, K.pc, false);
    b(g, -W * 0.3, 60, fw + 120, W * 0.3, 780, fw + 480, K.st); b(g, -W * 0.28, 780, fw + 140, W * 0.28, 800, fw + 460, K.dg, false);   // fixture table
    b(g, -120, 800, fw + 240, 80, 900, fw + 360, mat('#CBC2AF'), false);                                                                // part on fixture
    const base = rot(g, 0, 60, Dp * 0.18, 0); cyl(base, 0, 0, 0, 200, 140, K.bk); cyl(base, 0, 140, 0, 160, 220, K.arm);
    const sh = rot(base, 0, 420, 0, 0, -0.55); const j1 = mesh(SPH, K.bk); j1.scale.setScalar(200); sh.add(j1);
    b(sh, -75, 0, -75, 75, 620, 75, K.arm);
    const el = rot(sh, 0, 620, 0, 0, -1.65); const j2 = mesh(SPH, K.bk); j2.scale.setScalar(160); el.add(j2);
    b(el, -60, 0, -60, 60, 520, 60, K.arm); cyl(el, 0, 520, 0, 45, 90, K.bk); cyl(el, 0, 610, 0, 22, 110, K.st);
    b(g, W / 2 - 330, 60, Dp / 2 - 260, W / 2 - 60, 900, Dp / 2 - 60, K.lg);                     // controller
    ledStrip(g, -W * 0.3, W * 0.3, H - 30, H - 10, fw - 20);
  },
  cmm: (g, t) => {                               // bridge CMM: granite table on a stand, moving bridge, Z ram with probe
    const W = t.W, Dp = t.D, H = t.H, gr = mat('#3B3F45', { r: 0.35 });
    legs4(g, W - 100, Dp - 100, 620, K.dg); b(g, -W / 2 + 40, 300, -Dp / 2 + 40, W / 2 - 40, 340, Dp / 2 - 40, K.dg, false);
    b(g, -W / 2, 620, -Dp / 2, W / 2, 820, Dp / 2, gr);
    const by = 0.05 * Dp;
    for (const s of [-1, 1]) b(g, s * (W / 2 - 90) - 55, 820, by - 120, s * (W / 2 - 90) + 55, H - 160, by + 120, K.arm);
    b(g, -W / 2 + 20, H - 160, by - 140, W / 2 - 20, H, by + 140, K.arm);
    b(g, -110, H - 240, by - 160, 110, H + 40, by + 160, K.lg);                                  // carriage
    b(g, -45, 1050, by - 45, 45, H - 120, by + 45, K.st);                                         // Z ram
    cyl(g, 0, 990, by, 14, 60, K.bk); const tip = mesh(SPH, K.red, false); tip.scale.setScalar(26); tip.position.set(0, 985, by); g.add(tip);
    b(g, -200, 820, -Dp * 0.25, 160, 900, Dp * 0.05, mat('#CBC2AF'), false);                     // part
    b(g, W / 2 - 280, 820, -Dp / 2 + 40, W / 2 - 60, 870, -Dp / 2 + 200, K.bk, false);            // joystick box
    ledStrip(g, -W * 0.3, W * 0.3, H - 120, H - 100, by - 142);
  },
  booth: (g, t) => {                             // support removal: downdraft bench with hood, lamp, extraction duct and hand tools
    g = rot(g, 0, 0, 0, -Math.PI / 2);           // open side toward +u, where the post-processing workers stand
    const W = t.D, Dp = t.W, H = t.H, fw = -Dp / 2;
    b(g, -W / 2, 0, fw + 20, W / 2, 820, Dp / 2, K.lg);
    b(g, -2, 60, fw + 16, 2, 800, fw + 20, K.mg, false);
    for (const s of [-1, 1]) b(g, s * 60 - 8, 640, fw + 8, s * 60 + 8, 720, fw + 20, K.st, false);
    b(g, -W / 2, 820, fw, W / 2, 860, Dp / 2, K.dg);                                              // perforated top
    for (let k = 0; k < 7; k++) b(g, -W / 2 + 60, 861, fw + 60 + k * 90, W / 2 - 60, 864, fw + 80 + k * 90, K.bk, false);
    b(g, -W / 2, 860, Dp / 2 - 40, W / 2, H, Dp / 2, K.wh);
    for (const s of [-1, 1]) b(g, s * W / 2 - 20, 860, fw + 120, s * W / 2 + 20, H, Dp / 2, K.wh);
    b(g, -W / 2 - 20, H - 220, fw + 60, W / 2 + 20, H, Dp / 2, K.wh);
    const lm = own('#FFFFFF', { r: 0.3 }); lm.emissive = new THREE.Color('#FFFFFF'); lm.emissiveIntensity = 0.5; b(g, -W * 0.4, H - 230, fw + 120, W * 0.4, H - 220, fw + 220, lm, false);
    cyl(g, 0, H, Dp * 0.1, 110, 260, K.st);
    b(g, -W * 0.3, 864, fw + 150, -W * 0.05, 900, fw + 330, K.lg, false); b(g, -W * 0.24, 900, fw + 190, -W * 0.12, 960, fw + 280, mat('#CBC2AF'), false);
    b(g, W * 0.1, 864, fw + 160, W * 0.3, 880, fw + 190, K.red, false); b(g, W * 0.12, 864, fw + 230, W * 0.32, 878, fw + 250, K.bk, false);
  },
  inspect_station: (g, t) => {                   // inspection bench: magnifier lamp on an arm, microscope monitor, gauges
    const W = t.W, Dp = t.D, top = 900;
    table(g, W, Dp, top); b(g, -W / 2 + 60, 120, -Dp / 2 + 60, W / 2 - 60, 150, Dp / 2 - 60, mat(C.table), false);
    b(g, -W * 0.45, top, -Dp / 2 + 40, W * 0.45, top + 4, Dp / 2 - 40, mat('#5A7A6A', { r: 0.9 }), false);     // mat
    cyl(g, W * 0.38, top, Dp / 2 - 90, 20, 520, K.st);
    const a1 = rot(g, W * 0.38, top + 520, Dp / 2 - 90, -2.3, 0, 0); b(a1, -12, -12, 0, 12, 12, 360, K.st, false);
    const ring = mesh(new THREE.TorusGeometry(120, 26, 10, 40), K.arm); ring.rotation.x = Math.PI / 2; ring.position.set(W * 0.38 - 260, top + 470, Dp / 2 - 340); g.add(ring);
    const lm = own('#FFFFFF', { a: 0.5, r: 0.1 }); lm.emissive = new THREE.Color('#E9F2F7'); lm.emissiveIntensity = 0.4;
    const disc = mesh(CYL, lm, false); disc.scale.set(220, 8, 220); disc.position.copy(ring.position); g.add(disc);
    monitor(g, -W * 0.25, top, Dp / 2 - 120, texCAD(), 0.2);
    b(g, -60, top, -Dp * 0.15, 80, top + 50, 0, mat('#CBC2AF'), false); b(g, 120, top, -Dp * 0.2, 260, top + 18, -Dp * 0.12, K.st, false);
  },
  workbench: (g, t) => { const W = t.W, Dp = t.D, H = t.H;
    table(g, W, Dp, H); b(g, -W / 2 + 40, 150, -Dp / 2 + 40, W / 2 - 40, 175, Dp / 2 - 40, mat(C.table), false);
    b(g, W / 2 - 480, 175, -Dp / 2 + 40, W / 2 - 60, H - 40, Dp / 2 - 40, K.mg); for (let k = 0; k < 3; k++) b(g, W / 2 - 470, 230 + k * 200, -Dp / 2 + 36, W / 2 - 70, 236 + k * 200, -Dp / 2 + 40, K.dg, false);
    b(g, -W / 2, H, Dp / 2 - 40, W / 2, H + 700, Dp / 2 - 20, K.lg); for (let k = 0; k < 5; k++) b(g, -W * 0.4 + k * W * 0.18, H + 300, Dp / 2 - 60, -W * 0.4 + k * W * 0.18 + 40, H + 520, Dp / 2 - 40, k % 2 ? K.red : K.dg, false);
    b(g, -W * 0.3, H, -Dp * 0.2, -W * 0.05, H + 160, Dp * 0.15, K.box, false); },
  packing_table: (g, t) => { const W = t.W, Dp = t.D, H = t.H;
    table(g, W, Dp, H); b(g, -W / 2 + 40, 150, -Dp / 2 + 40, W / 2 - 40, 175, Dp / 2 - 40, mat(C.table), false);
    for (let k = 0; k < 3; k++) b(g, -W / 2 + 80 + k * 260, 175, -Dp * 0.3, -W / 2 + 320 + k * 260, 175 + 30 * (3 - k), Dp * 0.3, K.box, false);     // flat boxes
    b(g, -W * 0.3, H, -150, -W * 0.05, H + 220, 150, K.box); b(g, -W * 0.3, H + 100, -152, -W * 0.05, H + 140, 152, mat('#B49B74'), false);
    const tp = mesh(new THREE.TorusGeometry(55, 20, 8, 24), K.mg); tp.position.set(W * 0.1, H + 75, 0); g.add(tp);
    for (const s of [-1, 1]) b(g, W / 2 - 40, H, s * (Dp / 2 - 60) - 15, W / 2 - 10, H + 420, s * (Dp / 2 - 60) + 15, K.st, false);
    cylU(g, W / 2 - 25, H + 380, 0, 70, 30, K.st); const roll = mesh(CYL, mat('#E9DFCC', { r: 0.9 })); roll.scale.set(140, Dp - 140, 140); roll.rotation.x = Math.PI / 2; roll.position.set(W / 2 - 25, H + 380, 0); g.add(roll); },
  pallet: (g, t) => { const W = t.W, Dp = t.D, H = t.H;
    for (let k = 0; k < 7; k++) { const w = -Dp / 2 + k * (Dp - 100) / 6; b(g, -W / 2, 120, w, W / 2, 145, w + 100, K.wood); }
    for (const su of [-1, 0, 1]) for (const sw of [-1, 0, 1]) b(g, su * (W / 2 - 60) - 50, 0, sw * (Dp / 2 - 60) - 50, su * (W / 2 - 60) + 50, 120, sw * (Dp / 2 - 60) + 50, K.wood, false);
    const bw = (W - 100) / 2, bd = (Dp - 100) / 2, bh = (H - 160) / 3;
    for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) for (let k = 0; k < 3; k++) {
      const u0 = -W / 2 + 50 + i * bw, w0 = -Dp / 2 + 50 + j * bd, v0 = 145 + k * bh;
      b(g, u0 + 6, v0, w0 + 6, u0 + bw - 6, v0 + bh - 6, w0 + bd - 6, K.box, false); b(g, u0 + bw / 2 - 30, v0 + bh - 7, w0 + 6, u0 + bw / 2 + 30, v0 + bh - 4, w0 + bd - 6, mat('#B49B74'), false); }
    b(g, -W / 2 + 40, 140, -Dp / 2 + 40, W / 2 - 40, H, Dp / 2 - 40, mat('#F2F5F7', { a: 0.22, r: 0.1 }), false); },
  forklift: (g, t) => { const W = t.W, Dp = t.D, H = t.H, body = mat('#5F6670', { r: 0.5 });   // counterbalance forklift, forks toward -w
    b(g, -W / 2, 200, -Dp * 0.3, W / 2, 850, Dp * 0.25, body); b(g, -W / 2, 200, Dp * 0.2, W / 2, 1100, Dp / 2, mat('#3A3F46', { r: 0.5 }));     // body, counterweight
    for (const [w, r] of [[-Dp * 0.27, 300], [Dp * 0.33, 250]]) for (const s of [-1, 1]) wheelW(rot(g, s * (W / 2 - 110), 0, 0, Math.PI / 2), w, r, 0, r, 220);
    b(g, -260, 850, Dp * 0.05, 260, 950, Dp * 0.22, K.seat); b(g, -260, 950, Dp * 0.18, 260, 1350, Dp * 0.24, K.seat);
    const sw = mesh(new THREE.TorusGeometry(160, 18, 8, 24), K.bk); sw.rotation.x = -1.1; sw.position.set(0, 1250, -Dp * 0.2); g.add(sw);
    for (const su of [-1, 1]) for (const w of [-Dp * 0.26, Dp * 0.25]) b(g, su * (W / 2 - 60) - 25, 850, w - 25, su * (W / 2 - 60) + 25, H, w + 25, K.bk, false);
    b(g, -W / 2 + 30, H - 40, -Dp * 0.28, W / 2 - 30, H, Dp * 0.28, K.bk, false);
    for (let k = 0; k < 4; k++) b(g, -W / 2 + 40, H - 45, -Dp * 0.2 + k * Dp * 0.12, W / 2 - 40, H - 10, -Dp * 0.2 + k * Dp * 0.12 + 40, K.st, false);
    for (const s of [-1, 1]) b(g, s * W * 0.3 - 50, 120, -Dp * 0.36, s * W * 0.3 + 50, 2300, -Dp * 0.3, K.bk);                // mast
    b(g, -W * 0.35, 1150, -Dp * 0.37, W * 0.35, 1220, -Dp * 0.35, K.bk); b(g, -W * 0.35, 2200, -Dp * 0.37, W * 0.35, 2260, -Dp * 0.35, K.bk);
    b(g, -W * 0.36, 100, -Dp * 0.41, W * 0.36, 700, -Dp * 0.37, K.dg);                                                        // carriage
    for (const s of [-1, 1]) b(g, s * 250 - 50, 60, -Dp / 2 - 600, s * 250 + 50, 110, -Dp * 0.41, K.st); },
  truck: (g, t) => { const W = t.W, Dp = t.D, H = t.H;               // box truck, cab toward +u
    b(g, -W / 2 + 200, 500, -Dp / 2 + 300, W / 2 - 200, 650, Dp / 2 - 300, K.bk);
    b(g, -W / 2, 650, -Dp / 2, W * 0.24, H, Dp / 2, K.wh); b(g, -W / 2 - 10, 700, -Dp / 2 + 20, -W / 2, H - 40, Dp / 2 - 20, K.lg, false);
    b(g, -W / 2 - 14, 700, -6, -W / 2 - 10, H - 40, 6, K.mg, false);
    b(g, -W / 2, 640, -Dp / 2 - 10, W * 0.24, 700, Dp / 2 + 10, K.mg, false);
    b(g, W * 0.26, 600, -Dp / 2 + 40, W / 2 - 60, H * 0.82, Dp / 2 - 40, K.wh);                                            // cab
    b(g, W / 2 - 60, 600, -Dp / 2 + 40, W / 2, H * 0.5, Dp / 2 - 40, K.wh);
    b(g, W / 2 - 40, H * 0.5, -Dp / 2 + 80, W / 2 - 20, H * 0.78, Dp / 2 - 80, K.win, false);                               // windshield
    for (const s of [-1, 1]) b(g, W * 0.36, H * 0.52, s * (Dp / 2 - 40) - 6, W / 2 - 120, H * 0.76, s * (Dp / 2 - 40) + 6, K.win, false);
    b(g, W / 2, 450, -Dp / 2 + 40, W / 2 + 60, 650, Dp / 2 - 40, K.bk); for (const s of [-1, 1]) b(g, W / 2, 750, s * (Dp / 2 - 250) - 120, W / 2 + 8, 850, s * (Dp / 2 - 250) + 120, mat('#E9ECEF', { r: 0.2 }), false);
    for (const s of [-1, 1]) b(g, W * 0.42, H * 0.62, s * (Dp / 2 + 40) - 20, W * 0.44, H * 0.75, s * (Dp / 2 + 40) + 20, K.bk, false);
    cylU(g, W * 0.12, 420, Dp / 2 - 200, 140, 700, K.st);
    for (const u of [-W * 0.35, -W * 0.22, W * 0.38]) for (const s of [-1, 1]) wheelW(g, u, 450, s * (Dp / 2 - 160), 450, 260); },
  server_rack: (g, t) => { const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;     // 42U rack, perforated door with servers behind
    b(g, -W / 2, 0, fw + 20, W / 2, H, Dp / 2, K.bk); b(g, -W / 2 + 10, 0, fw, W / 2 - 10, 80, fw + 20, K.bk);
    screen(g, 0, H / 2 + 20, fw - 1, W - 90, H - 200, texRack());
    b(g, -W / 2, 80, fw - 8, -W / 2 + 40, H - 30, fw, K.bk, false); b(g, W / 2 - 40, 80, fw - 8, W / 2, H - 30, fw, K.bk, false);
    b(g, -W / 2, H - 80, fw - 8, W / 2, H - 30, fw, K.bk, false); b(g, W / 2 - 70, H * 0.45, fw - 30, W / 2 - 55, H * 0.6, fw - 8, K.st, false);
    for (let k = 0; k < 4; k++) cyl(g, -W / 4 + (k % 2) * W / 2, H, -Dp / 4 + Math.floor(k / 2) * Dp / 2, 70, 6, K.dg); },
  desk_pc: makeDesk,
  meeting_table: (g, t) => { const W = t.W, Dp = t.D, H = t.H;
    b(g, -W / 2, H - 40, -Dp / 2, W / 2, H, Dp / 2, mat('#E9ECEF', { r: 0.4 })); for (const s of [-1, 1]) b(g, s * W * 0.32 - 60, 0, -Dp * 0.3, s * W * 0.32 + 60, H - 40, Dp * 0.3, K.mg);
    for (let k = 0; k < 3; k++) for (const s of [-1, 1]) chair(g, -W / 3 + k * W / 3, s * (Dp / 2 + 330), s > 0 ? 0 : Math.PI);
    b(g, -W * 0.05, H, -Dp * 0.25, W * 0.12, H + 12, -Dp * 0.05, K.dg, false); b(g, W * 0.2, H, Dp * 0.1, W * 0.3, H + 3, Dp * 0.3, K.wh, false); },
  video_wall: (g, t) => { const W = t.W, Dp = t.D, H = t.H, v0 = 650;        // display on a floor stand showing the live cell status
    for (const s of [-1, 1]) { b(g, s * W * 0.3 - 40, 0, -Dp / 2, s * W * 0.3 + 40, 40, Dp / 2, K.dg); b(g, s * W * 0.3 - 30, 40, -30, s * W * 0.3 + 30, v0 + 200, 30, K.st); }
    b(g, -W / 2, v0, -50, W / 2, H, 30, K.bk);
    WALL.tex = WALL.tex || canvasTex(1024, 576, () => { });
    screen(g, 0, (v0 + H) / 2, -51, W - 50, H - v0 - 50, WALL.tex); },
};
const MAKE = {
  sl600: makeSL600, sl1600: makeSL1600, sl2300: makeSL2300,
  washer: (g, t) => makeCabinet(g, t, 'wash'), uv_curer: (g, t) => makeCabinet(g, t, 'uv'),
  shelf: (g, t) => { for (const su of [-1, 1]) b(g, su * t.W / 2 - 25, 0, -t.D / 2, su * t.W / 2 + 25, t.H, t.D / 2, mat(C.steel, { m: 0.5 }));
    for (let k = 0; k < 4; k++) { const v = 150 + k * (t.H - 200) / 3; b(g, -t.W / 2, v, -t.D / 2, t.W / 2, v + 30, t.D / 2, mat('#AEB4BB'));
      if (k < 3) for (let q = 0; q < 3; q++) b(g, -t.W / 2 + 80 + q * t.W / 3, v + 30, -t.D / 2 + 60, -t.W / 2 + q * t.W / 3 + t.W / 3 - 40, v + 30 + 260, t.D / 2 - 60, mat(C.card)); } },
  glass_wall: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, t.H, t.D / 2, mat('#DDEBF0', { a: 0.3, r: 0.1 }), false); b(g, -t.W / 2, t.H - 40, -t.D / 2 - 10, t.W / 2, t.H, t.D / 2 + 10, mat(C.steel)); },
  ...MAKE_EXTRA,
};
// [v0.8.2] machines outside the simulated cell are drawn solid like the real factory, switched off
// (status light dark, no roof name plate, tooltip 'Not in model').
const VPP_TYPES = new Set(['sl600', 'sl1600', 'sl2300', 'washer', 'uv_curer']);
const SIM = [];        // {unit, g, label, t, e}
const pick = [];       // meshes with userData.tip
const EQ_UNITS = new Set();
// dark name plate lying on the machine roof (readable from above, like a floor sign)
function namePlate(g, t, name, sub) {
  const c = document.createElement('canvas'); c.width = 512; c.height = 256;
  const x = c.getContext('2d');
  x.fillStyle = '#23272D'; x.beginPath(); x.roundRect(0, 0, 512, 256, 28); x.fill();
  x.fillStyle = '#FFFFFF'; x.textAlign = 'center'; x.textBaseline = 'middle';
  x.font = '700 118px InterMES, Arial, sans-serif'; x.fillText(name, 256, 108);
  x.fillStyle = '#B9BFC6'; x.font = '600 52px InterMES, Arial, sans-serif'; x.fillText(String(sub || '').toUpperCase(), 256, 200);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  const w = Math.min(t.W * 0.86, t.D * 1.6), h = w / 2;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6, transparent: true }));
  m.rotation.x = -Math.PI / 2; m.scale.y = -1; m.position.set(0, t.H + 30, 0); m.renderOrder = 2; g.add(m);
}
if (E) E.items.forEach(e => {
  const t = E.types[e.type], make = MAKE[e.type];
  if (!t || !make) return;
  const decor = t.decor && e.unit < 0, off = !decor && e.unit < 0;
  const g = stateParts(new THREE.Group());
  make(g, t, e);
  if (off) for (const m of g.userData.leds.concat(g.userData.lamps)) { m.color.set('#9AA1AA'); m.emissiveIntensity = 0; }
  g.scale.setScalar(MM); g.position.set(e.x, 0, e.z); g.rotation.y = -(e.rot || 0);
  world.add(g);
  const dims = `Size ${t.W.toLocaleString()} × ${t.D.toLocaleString()} × ${t.H.toLocaleString()} mm${t.estimated ? ' (estimated)' : ''}`;
  let tipFn;
  if (e.unit >= 0) {
    EQ_UNITS.add(e.unit);
    const L = label('m', '', e.x, t.H * MM + 0.28, e.z);
    SIM.push({ unit: e.unit, g, L, t, e, name: e.simUnit, short: t.short });
    namePlate(g, t, e.simUnit, t.short);
    tipFn = () => { const s = stOf(e.unit), job = (cur.fa.j || [])[e.unit] || '';
      return `<b>${e.simUnit}</b> = ${e.id} · ${t.name}<br>${s.key} (${s.label})` + (job ? `<br>Job: ${job}` : '') + `<br>${dims}` + (e.auto ? '<br>(auto-linked: not set in layout.json)' : '') + (e.borrowed ? '<br>(drawn in a spare bay of another type; model specs unchanged)' : ''); };
  } else if (off) {
    tipFn = () => `<b>${e.id}</b> · ${t.name}<br>` + (VPP_TYPES.has(e.type) ? 'Not in model: the simulation covers one resin cell (machines with a roof name plate)'
      : 'Not in model: other process line, layout only') + (e.missing ? `<br>layout.json sim_unit '${e.missing}' does not exist in this run` : '') + `<br>${dims}`;
  } else tipFn = () => `<b>${t.name}</b> (${e.id})<br>Facility · not simulated (layout only)`;
  const hit = mesh(BOX, new THREE.MeshBasicMaterial({ visible: false }), false);
  hit.scale.set(t.W * MM, t.H * MM, t.D * MM); hit.position.set(e.x, t.H * MM / 2, e.z); hit.rotation.y = -(e.rot || 0);
  hit.userData.tip = tipFn; hit.userData.prio = e.unit >= 0 ? 2 : 1; world.add(hit); pick.push(hit);
});
// simulated units without a model in layout.json: simple cabinet at the room position
D.machines.forEach((m, i) => {
  if (EQ_UNITS.has(i)) return;
  const t = m.kind === 'printer' ? { W: 1250, D: 1335, H: 2000, short: 'printer', name: 'printer' } : { W: 2000, D: 2000, H: 1800, short: m.kind, name: m.kind };
  const g = stateParts(new THREE.Group());
  if (m.kind === 'printer') makeSL600(g, t); else makeCabinet(g, t, m.kind === 'uv' ? 'uv' : 'wash');
  g.scale.setScalar(MM); g.position.set(m.x, 0, m.y); world.add(g);
  const L = label('m', '', m.x, t.H * MM + 0.28, m.y);
  SIM.push({ unit: i, g, L, t, e: { x: m.x, z: m.y }, name: m.id, short: t.short });
  namePlate(g, t, m.id, t.short);
  const hit = mesh(BOX, new THREE.MeshBasicMaterial({ visible: false }), false);
  hit.scale.set(t.W * MM, t.H * MM, t.D * MM); hit.position.set(m.x, t.H * MM / 2, m.y);
  hit.userData.tip = () => { const s = stOf(i); return `<b>${m.id}</b> · ${s.key} (${s.label})`; }; hit.userData.prio = 2; world.add(hit); pick.push(hit);
});
const stOf = u => D.states[cur.fa.m[u]];

// ---------------------------------------------------------------- ⑤ plates inside the machines [v0.8.1]
// Printers (top-down laser SLA): the platform sinks into the resin vat, the newest layer is always at the resin surface.
// Washer / UV curer: the plate's parts sit on a rack behind the round door (UV rack turns).
// The MES console sends what each machine holds at the replay time: setBuilds({unit: {id, resin, side, sup, parts, built, done}}).
renderer.localClippingEnabled = true;
const BUILD = new Map();   // unit name -> chamber state
const steelM = mat(C.steel, { m: 0.6, r: 0.35 });
for (const s of SIM) {
  const ch = s.g.userData.chambers && s.g.userData.chambers[0];
  if (!ch) continue;
  const vg = new THREE.Group(); s.g.add(vg);
  const plat = new THREE.Group(), parts = new THREE.Group(); vg.add(plat); plat.add(parts);
  if (s.g.userData.post) {                       // rack on the chamber floor
    const fit = Math.min(1, (Math.min(ch.ww, ch.CD) - 80) / 640);
    b(plat, -330, -10, -330, 330, 0, 330, mat('#C9CED4', { m: 0.4, r: 0.4 }));
    for (let k = -3; k <= 3; k++) { b(plat, k * 95 - 4, 0, -330, k * 95 + 4, 6, 330, steelM, false); }
    plat.scale.setScalar(fit); plat.position.set(ch.cu, ch.v0 + 40, ch.cw);
    BUILD.set(s.name, { post: s.g.userData.post, ch, plat, parts, id: null });
    continue;
  }
  const surf = ch.v0 + (ch.v1 - ch.v0) * 0.52;
  const vat = mesh(BOX, own('#B9C3CC', { a: 0.3, r: 0.1 }), false);
  vat.scale.set(ch.ww - 60, surf - ch.v0 - 20, ch.CD - 70); vat.position.set(ch.cu, (ch.v0 + 20 + surf) / 2, ch.cw); vg.add(vat);
  const plane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e6);
  b(plat, -320, -12, -320, 320, 0, 320, steelM);
  for (const sx of [-1, 1]) b(plat, sx * 340 - 12, -12, -12, sx * 340 + 12, ch.v1 - surf + 300, 12, steelM);
  const spot = mesh(SPH, new THREE.MeshBasicMaterial({ color: '#8C7CFF' }), false); spot.scale.setScalar(14); spot.visible = false; vg.add(spot);
  plat.position.set(ch.cu, surf + 40, ch.cw);
  BUILD.set(s.name, { ch, surf, vat, plane, plat, parts, spot, id: null, foot: null });
}
function clearParts(B) { B.parts.traverse(o => { if (o.geometry && o.geometry !== SUP_GEO) o.geometry.dispose(); }); B.parts.clear(); B.id = null; }
function setBuilds(map) {
  for (const [name, B] of BUILD) {
    const v = (map || {})[name] || null;
    if (!v) { if (B.id) clearParts(B); if (!B.post) { B.plat.position.y = B.surf + 40; B.spot.visible = false; } continue; }
    const side = v.side || 600;
    if (v.id !== B.id) {
      clearParts(B); B.id = v.id;
      const m = resinMats(v.resin, B.post ? null : { cut: B.plane });
      for (const p of v.parts) B.parts.add(partGroup(p, side, B.post ? 0 : (v.sup ?? 6), m));
      B.parts.scale.setScalar(600 / side);
      if (!B.post) { B.vat.material.color.set(resinOf(v.resin)[0]); B.foot = v.parts.map(p => [p[2], p[3], p[4], p[5]]); }
    }
    if (B.post) continue;
    if (v.done || v.built == null) { B.plat.position.y = B.surf + 40; B.plane.constant = 1e6; B.spot.visible = false; }
    else { B.plat.position.y = B.surf - v.built * 600 / side; B.plane.constant = B.surf * MM; B.spot.visible = true; }
  }
}
window.setBuilds = setBuilds;
function laserSpots(ts) {
  for (const [, B] of BUILD) {
    if (B.post) { if (B.post === 'uv' && B.id) B.plat.rotation.y = ts / 5000; continue; }
    if (!B.spot.visible || !B.foot || !B.foot.length) continue;
    const k = Math.floor(ts / 900) % B.foot.length, f = B.foot[k], a = ts / 140, sd = 300;
    const x = f[0] + f[2] * (0.5 + 0.45 * Math.sin(a * 1.3)), y = f[1] + f[3] * (0.5 + 0.45 * Math.sin(a * 0.9 + 1));
    B.spot.position.set(B.ch.cu + (x - sd), B.surf + 2, B.ch.cw - (y - sd));
  }
}


// ---------------------------------------------------------------- ③ workers · orders
const CORRIDOR_Z = (() => { const c = D.rooms.find(r => r.corridor); return c ? (c.box[1] + c.box[3]) / 2 : 3.9; })();
function route(ra, A, rb, B) {
  if (!GEO) return [A, [A[0], CORRIDOR_Z], [B[0], CORRIDOR_Z], B];
  if (ra === rb) return [A, B];
  const ga = GEO[ra], gb = GEO[rb], P = [A];
  for (const q of ga.entry.slice().reverse()) P.push(q);
  P.push([ga.doorX != null ? ga.doorX : A[0], CORRIDOR_Z]);
  P.push([gb.doorX != null ? gb.doorX : B[0], CORRIDOR_Z]);
  for (const q of gb.entry) P.push(q);
  P.push(B);
  return P;
}
function pathPos(P, a) {
  const seg = [0]; for (let i = 1; i < P.length; i++) seg.push(seg[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
  const L = seg[seg.length - 1] || 1, s = Math.max(0, Math.min(1, a)) * L;
  for (let i = 1; i < P.length; i++) if (s <= seg[i] + 1e-9) {
    const k = (s - seg[i - 1]) / ((seg[i] - seg[i - 1]) || 1);
    return [P[i - 1][0] + (P[i][0] - P[i - 1][0]) * k, P[i - 1][1] + (P[i][1] - P[i - 1][1]) * k];
  }
  return P[P.length - 1];
}
// [v0.8.3] walk only during the model's own walk inside this frame step (A[5] = [start, end] as 0-1 of the step)
function moverPos(A, B, a) {
  if (!A || !B) return [A ? A[0] : 0, A ? A[1] : 0, false];
  if (a <= 0 || (A[3] === B[3] && Math.hypot(A[0] - B[0], A[1] - B[1]) < 1e-6)) return [A[0], A[1], false];
  const mv = A[5];
  let k = a;
  if (mv && mv[1] > mv[0]) { if (a <= mv[0]) return [A[0], A[1], false]; if (a >= mv[1]) return [B[0], B[1], false]; k = (a - mv[0]) / (mv[1] - mv[0]); }
  return [...pathPos(route(A[3], [A[0], A[1]], B[3], [B[0], B[1]]), k), true];
}
function workerPos(fa, fb, j, a) { return moverPos(fa.w[j], fb.w[j], a); }
const H_PERSON = 1720 * MM;
const WORKERS = D.workers.map((id, j) => {
  const g = new THREE.Group(), s = H_PERSON;
  const shirt = own(C.idle, { r: 0.8 });
  const legL = mesh(CYL, mat(C.pants)); legL.scale.set(0.055 * s, 0.47 * s, 0.06 * s); legL.position.set(-0.045 * s, 0.235 * s, 0); g.add(legL);
  const legR = legL.clone(); legR.position.x = 0.045 * s; g.add(legR);
  const body = mesh(CYL, shirt); body.scale.set(0.24 * s, 0.33 * s, 0.15 * s); body.position.set(0, 0.63 * s, 0); g.add(body);
  for (const k of [-1, 1]) { const arm = mesh(CYL, shirt); arm.scale.set(0.05 * s, 0.3 * s, 0.05 * s); arm.position.set(k * 0.145 * s, 0.63 * s, 0); g.add(arm); }
  const head = mesh(SPH, mat(C.skin, { r: 0.6 })); head.scale.setScalar(0.13 * s); head.position.set(0, 0.88 * s, 0); g.add(head);
  world.add(g);
  const hit = mesh(BOX, new THREE.MeshBasicMaterial({ visible: false }), false); hit.scale.set(0.3 * s, s, 0.3 * s); hit.position.y = s / 2; g.add(hit);
  hit.userData.tip = () => `<b>${id}</b> · ${(cur.fa.w[j] || [])[4] || 'idle (no task)'}`; hit.userData.prio = 3; pick.push(hit);
  const L = label('p', id, 0, 0, 0);
  return { g, shirt, L, legL, legR };
});
// [v0.8.3] AMRs (transport robots) — low cart with a lamp, grey idle / dark when carrying
const id_of = j => (D.amrs || [])[j];
const AMRS = (D.amrs || []).map((id, j) => {
  const g = new THREE.Group();
  // [v0.9.1] AMR look: low rounded-end chassis, roller top (lift table), front lidar + bumper, rear beacon mast, crate when carrying.
  // front = +x. All parts share `body` (grey idle / dark when working) except the accessories.
  const body = own(C.idle, { r: 0.5 });
  const mid = mesh(BOX, body); mid.scale.set(0.16, 0.15, 0.46); mid.position.y = 0.14; g.add(mid);
  for (const sx of [-1, 1]) { const cap = mesh(CYL, body); cap.scale.set(0.46, 0.15, 0.46); cap.position.set(sx * 0.08, 0.14, 0); g.add(cap); }
  const skirt = mesh(BOX, mat('#2B3036')); skirt.scale.set(0.62, 0.035, 0.44); skirt.position.y = 0.04; g.add(skirt);
  const deck = mesh(BOX, mat('#D9DDE2', { r: 0.4 })); deck.scale.set(0.4, 0.025, 0.36); deck.position.y = 0.2275; g.add(deck);
  for (let k = -2; k <= 2; k++) { const rl = mesh(CYL, mat('#8A929C', { m: 0.5, r: 0.4 })); rl.scale.set(0.03, 0.32, 0.03);
    rl.rotation.x = Math.PI / 2; rl.position.set(k * 0.075, 0.25, 0); g.add(rl); }                    // conveyor rollers
  const bump = mesh(BOX, mat('#F2B800')); bump.scale.set(0.03, 0.05, 0.26); bump.position.set(0.305, 0.09, 0); g.add(bump);
  const lidar = mesh(CYL, mat('#1F2328')); lidar.scale.set(0.1, 0.06, 0.1); lidar.position.set(0.22, 0.255, 0); g.add(lidar);
  const lens = mesh(CYL, mat('#E5484D')); lens.scale.set(0.103, 0.012, 0.103); lens.position.set(0.22, 0.262, 0); g.add(lens);
  for (const [dx, dz] of [[-0.2, -0.19], [0.2, -0.19], [-0.2, 0.19], [0.2, 0.19]]) {
    const w = mesh(CYL, mat('#2B3036')); w.scale.set(0.1, 0.05, 0.1); w.rotation.x = Math.PI / 2; w.position.set(dx, 0.05, dz); g.add(w); }
  const mast = mesh(CYL, mat('#2B3036')); mast.scale.set(0.02, 0.16, 0.02); mast.position.set(-0.22, 0.3, 0); g.add(mast);
  const lamp = mesh(SPH, own('#9AA1AA')); lamp.scale.setScalar(0.06); lamp.position.set(-0.22, 0.4, 0); g.add(lamp);
  const haloMat = new THREE.MeshBasicMaterial({ color: '#3B6FD8', transparent: true, opacity: 0.35, depthWrite: false });
  const halo = mesh(CYL, haloMat, false); halo.scale.set(1.15, 0.01, 1.15); halo.position.y = 0.014; halo.visible = false; g.add(halo);   // charging glow
  const load = new THREE.Group(); load.visible = false; g.add(load);                                  // crate shown while carrying
  const crate = mesh(BOX, mat(ORDER_WAIT, { r: 0.7 })); crate.scale.set(0.34, 0.15, 0.28); crate.position.y = 0.315; load.add(crate);
  const strap = mesh(BOX, mat('#7A5A3A')); strap.scale.set(0.05, 0.155, 0.285); strap.position.y = 0.315; load.add(strap);
  world.add(g);
  const hit = mesh(BOX, new THREE.MeshBasicMaterial({ visible: false }), false); hit.scale.set(0.7, 0.5, 0.6); hit.position.y = 0.25; g.add(hit);
  hit.userData.tip = () => `<b>${id}</b> · ${((cur.fa.a || [])[j] || [])[4] || 'parked (no task)'}`; hit.userData.prio = 3; pick.push(hit);
  const L = label('p', id, 0, 0, 0);
  return { g, body, lamp, load, halo, haloMat, L };
});
// [v0.9.1] charging pad on the corridor floor in front of the charger room's door (AMR_CHARGER, default Print Room) (where AMRs charge): blue pad + label
(() => {
  const ri = D.rooms.findIndex(r => r.key === (D.charger || 'Print Room')), gx = GEO && GEO[ri] && GEO[ri].doorX;
  if (!AMRS.length || ri < 0 || gx == null) return;
  const pad = mesh(BOX, mat('#BFD3F5'), false); pad.scale.set(Math.max(1.3, 0.75 * AMRS.length + 0.5), 0.012, 0.66);
  pad.position.set(gx, 0.02, CORRIDOR_Z0 + 0.24); pad.receiveShadow = true; world.add(pad);
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(pad.scale.x, 0.001, pad.scale.z)),
                                      new THREE.LineBasicMaterial({ color: 0x3B6FD8 }));
  edge.position.copy(pad.position); edge.position.y = 0.03; world.add(edge);
  label('n', '⚡ AMR charger', gx, 0.05, CORRIDOR_Z0 + 0.7);
})();
const MAX_ORDERS = 900, OS = 0.13, OGAP = 0.18;
const orders = new THREE.InstancedMesh(BOX, new THREE.MeshStandardMaterial({ roughness: 0.6 }), MAX_ORDERS);
orders.castShadow = true; orders.receiveShadow = true; orders.count = 0; orders.frustumCulled = false; world.add(orders);
const COL_W = new THREE.Color(ORDER_WORK), COL_Q = new THREE.Color(ORDER_WAIT), M4 = new THREE.Matrix4();
const MORE = D.rooms.map(() => label('n', '', 0, 0, 0));
function placeOrders(fr) {
  let n = 0;
  D.rooms.forEach((r, i) => {
    const [x0, z0, x1, z1] = r.box, [wait, proc] = fr.r[i];
    let zs, cols, xs;
    if (r.corridor) { xs = x0 + 0.4; zs = z0 + 0.22; cols = Math.max(1, Math.floor((x1 - x0 - 4.5) / OGAP)); }
    else { xs = x0 + 0.3; zs = z1 - 0.32; cols = Math.max(1, Math.floor((x1 - x0 - 0.6) / OGAP)); }
    const zone = E && E.zones.find(q => q.room === r.key), G = GEO && GEO[i];
    if (G && G.orders && !r.corridor) { xs = G.orders[0]; zs = G.orders[1]; if (G.cols) cols = G.cols; }
    if (zone && zone.orderZ != null) zs = zone.orderZ;
    if (zone && zone.orderX != null) { xs = zone.orderX; cols = Math.min(cols, 9); }
    const rows = r.corridor ? 2 : 3, perLayer = cols * rows, total = proc + wait, shown = Math.min(total, perLayer * 3, MAX_ORDERS - n);
    for (let k = 0; k < shown; k++) {
      const layer = Math.floor(k / perLayer), rem = k % perLayer, row = Math.floor(rem / cols), col = rem % cols;
      M4.makeScale(OS, OS, OS).setPosition(xs + col * OGAP + OS / 2, layer * (OS + 0.01) + OS / 2, zs - row * OGAP * (r.corridor ? -1 : 1));
      orders.setMatrixAt(n, M4); orders.setColorAt(n, k < proc ? COL_W : COL_Q); n++;
    }
    const L = MORE[i];
    L.show = total > shown;
    if (L.show) { L.el.textContent = `+${total - shown}`; L.p.set(xs + cols * OGAP * 0.5, 3 * (OS + 0.01) + 0.15, zs); }
  });
  orders.count = n; orders.instanceMatrix.needsUpdate = true; if (orders.instanceColor) orders.instanceColor.needsUpdate = true;
}

// ---------------------------------------------------------------- per-frame update
const cur = { fa: D.frames[0] };
const TMP = new THREE.Color();
function ink(hex) { const c = new THREE.Color(hex); return (0.299 * c.r + 0.587 * c.g + 0.114 * c.b) > 0.55 ? '#1F2328' : '#FFFFFF'; }
let lastFrame = -1;
function update(ts) {
  const i = Math.min(N - 1, Math.max(0, Math.floor(playhead))), a = playhead - i;
  const fa = D.frames[i], fb = D.frames[Math.min(N - 1, i + 1)];
  cur.fa = fa;
  const pulse = 0.5 + 0.5 * Math.sin((ts || 0) / 220);
  for (const s of SIM) {
    const st = D.states[fa.m[s.unit]].key, col = LED[st] || LED.Idle, alarm = !!ALARM[st];
    for (const m of s.g.userData.leds) { m.color.set(col); m.emissive.set(col); m.emissiveIntensity = alarm ? 0.5 + 0.5 * pulse : st === 'Running' ? 0.25 : 0.1; }
    for (const m of s.g.userData.lamps) {
      if (alarm) { m.color.set(col); m.emissive.set(col); m.emissiveIntensity = 0.6 + 0.9 * pulse; }
      else { m.color.set(st === 'Running' || st === 'Setup' ? '#E9ECEF' : '#9AA1AA'); m.emissive.set(st === 'Running' ? '#FFFFFF' : '#000000'); m.emissiveIntensity = st === 'Running' ? 0.35 : 0; }
    }
    for (const m of s.g.userData.glow) m.emissiveIntensity = st === 'Running' ? 0.45 : 0;   // lit chamber while printing
    if (i !== lastFrame) {
      const job = (fa.j || [])[s.unit] || '';
      s.L.el.innerHTML = `<b>${s.name}</b> · ${s.short}<i style="background:${col};color:${ink(col)}">${st}</i>` + (job ? `<br><span>${job}</span>` : '');
    }
  }
  WORKERS.forEach((w, j) => {
    const [x, z, moving] = workerPos(fa, fb, j, a);
    w.g.position.set(x, 0, z);
    const busy = fa.w[j][2] === 1;
    w.shirt.color.set(busy ? WORKER_BUSY : C.idle);
    const sw = moving && playing ? Math.sin(performance.now() / 110) * 0.35 : 0;
    w.legL.rotation.x = sw; w.legR.rotation.x = -sw;
    w.L.p.set(x, H_PERSON + 0.08, z);
  });
  AMRS.forEach((m, j) => {
    const A = (fa.a || [])[j], B = (fb.a || [])[j];
    if (!A) { m.g.visible = false; m.L.show = false; return; }
    const [x, z0] = moverPos(A, B, a);
    const busy = A[2] === 1, chg = A[6] === 1;
    // [v0.9.2] two-lane corridor: AMRs keep to one side per driving direction (the model has one lane per direction); charging AMRs sit on the pad
    const dx0 = x - (m.px === undefined ? x : m.px);
    if (chg) m.laneT = 0.24; else if (Math.abs(dx0) > 1e-4) m.laneT = dx0 > 0 ? -0.12 : 0.12; else if (!busy) m.laneT = 0;
    m.lane = (m.lane || 0) + ((m.laneT || 0) - (m.lane || 0)) * 0.12;
    const z = z0 + m.lane;
    m.g.visible = true; m.L.show = true; m.g.position.set(x, 0, z);
    m.body.color.set(busy ? WORKER_BUSY : C.idle);
    m.lamp.material.color.set(chg ? '#3B6FD8' : (busy ? '#E9ECEF' : '#9AA1AA'));
    m.load.visible = busy && /^transport/i.test(A[4] || '');                                   // loaded trip only
    m.halo.visible = chg; m.haloMat.opacity = 0.3 + 0.15 * Math.sin(performance.now() / 220); m.L.prio = chg ? 4 : 1;   // charging: glow + label always shown
    m.lamp.scale.setScalar(chg ? 0.075 + 0.025 * Math.sin(performance.now() / 220) : 0.06);   // charging: blue, pulsing
    if (m.chg !== chg) { m.chg = chg; m.L.el.innerHTML = chg ? `${id_of(j)} ⚡ charging` : id_of(j); }
    const dx = x - (m.px === undefined ? x : m.px); m.px = x;                                 // face the driving direction
    if (Math.abs(dx) > 1e-4) m.want = dx > 0 ? 0 : Math.PI;
    if (m.want !== undefined) { let d = m.want - m.g.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); m.g.rotation.y += d * 0.25; }
    m.L.p.set(x, 0.55, z);
  });
  if (i !== lastFrame) {
    placeOrders(fa);
    D.rooms.forEach((r, k) => { const L = ROOM_LB[k]; if (!L) return;
      const [wait, proc] = fa.r[k];
      L.el.innerHTML = `${r.label.split(' (')[0]}<small>${proc} in work · ${wait} waiting</small>`; L.el.classList.toggle('hot', wait >= 10); });
    document.getElementById('hudT').textContent = fa.l;
    document.getElementById('hudK').textContent = `WIP ${fa.k[0]} · completed ${fa.k[1]} · late (open) ${fa.k[2]}`;
    document.getElementById('now').textContent = `${fa.l}  (${i + 1}/${N})`;
    drawWall(fa);
    if (document.activeElement !== slider) slider.value = i;
    lastFrame = i;
  }
}

// ---------------------------------------------------------------- ④ camera · controls · tooltip
const HOME = SITE ? { az: -0.62, el: 0.8, dist: 24, tx: CX, ty: 0, tz: CZ } : { az: -0.32, el: 0.86, dist: 18.5, tx: CX, ty: 0, tz: CZ };
const TOP = { az: 0, el: 1.53, dist: SITE ? 23 : 19.5, tx: CX, ty: 0, tz: CZ };
const SLA = (() => {
  const s = SIM.find(q => q.t && /sl\d/.test(q.e.type || '')) || SIM[0];
  if (!s) return null;
  const r = D.rooms.find(q => q.key === 'Print Room');
  const [x0, z0, x1, z1] = r ? r.box : [s.e.x - 2, s.e.z - 2, s.e.x + 2, s.e.z + 2];
  return { az: -0.3, el: 0.5, dist: 10, tx: (x0 + x1) / 2, ty: 0.35, tz: (z0 + z1) / 2 - 0.4 };
})();
const cam = Object.assign({}, HOME); let camGoal = null, spin = false, dragging = null;
function placeCamera() {
  const ce = Math.cos(cam.el), se = Math.sin(cam.el);
  camera.position.set(cam.tx + cam.dist * ce * Math.sin(cam.az), cam.ty + cam.dist * se, -(cam.tz - cam.dist * ce * Math.cos(cam.az)));
  camera.lookAt(cam.tx, cam.ty, -cam.tz);
}
function resize() {
  const W = wrap.clientWidth, H = wrap.clientHeight;
  renderer.setSize(W, H, false); camera.aspect = W / Math.max(1, H); camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize); resize();
cv.addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('pointerdown', e => {
  dragging = { x: e.clientX, y: e.clientY, pan: !(e.button === 2 || e.shiftKey || e.ctrlKey || e.altKey) }; camGoal = null; cv.classList.add('drag');
  cv.setPointerCapture(e.pointerId); tip.style.display = 'none';
});
cv.addEventListener('pointerup', e => { dragging = null; cv.classList.remove('drag'); });
cv.addEventListener('pointermove', e => {
  if (dragging) {
    const dx = e.clientX - dragging.x, dy = e.clientY - dragging.y; dragging.x = e.clientX; dragging.y = e.clientY;
    if (dragging.pan) {
      const k = 2 * cam.dist * Math.tan(camera.fov * Math.PI / 360) / Math.max(1, cv.clientHeight), ca = Math.cos(cam.az), sa = Math.sin(cam.az);
      cam.tx -= (dx * ca + dy * sa) * k; cam.tz -= (dx * sa - dy * ca) * k;
    } else { cam.az -= dx * 0.006; cam.el = Math.max(0.04, Math.min(1.55, cam.el + dy * 0.005)); }
    return;
  }
  hover(e);
});
cv.addEventListener('pointerleave', () => { tip.style.display = 'none'; });
// wheel: smooth zoom toward the point under the cursor (down to about 1 m from the target)
const GROUND = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), GP = new THREE.Vector3();
function groundAt(e) {
  const r = cv.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hit = ray.intersectObjects(pick, false)[0];
  if (hit) return world.worldToLocal(hit.point.clone());
  return ray.ray.intersectPlane(GROUND, GP) ? world.worldToLocal(GP.clone()) : null;
}
cv.addEventListener('wheel', e => {
  e.preventDefault(); spin = false; vSpin.classList.remove('on');
  const g = camGoal || Object.assign({}, cam);
  const k = Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * 0.0028), nd = Math.max(0.9, Math.min(90, g.dist * k));
  const p = groundAt(e), f = 1 - nd / g.dist;
  if (p) { g.tx += (p.x - g.tx) * f; g.tz += (p.z - g.tz) * f; g.ty += (Math.min(p.y, 1.6) * 0.6 - g.ty) * Math.max(0, f); }
  g.dist = nd; g.ty = Math.max(0, Math.min(2, g.ty)); camGoal = g;
}, { passive: false });
// double-click a machine or person: fly close to it
cv.addEventListener('dblclick', e => {
  const r = cv.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const h = ray.intersectObjects(pick, false)[0]; if (!h) return;
  const c = world.worldToLocal(h.object.getWorldPosition(new THREE.Vector3()));
  stopTour(); spin = false; vSpin.classList.remove('on');
  camGoal = { az: cam.az, el: 0.42, dist: 4.2, tx: c.x, ty: Math.min(1.3, c.y), tz: c.z };
});
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
function hover(e) {
  const r = cv.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hits = ray.intersectObjects(pick.concat(pickRooms), false);
  if (!hits.length) { tip.style.display = 'none'; return; }
  hits.sort((p, q) => (q.object.userData.prio - p.object.userData.prio) || (p.distance - q.distance));
  tip.innerHTML = hits[0].object.userData.tip();
  tip.style.display = 'block';
  const x = e.clientX - r.left + 14, y = e.clientY - r.top + 14;
  tip.style.left = Math.min(x, r.width - tip.offsetWidth - 8) + 'px'; tip.style.top = Math.min(y, r.height - tip.offsetHeight - 8) + 'px';
}
const vSpin = document.getElementById('vSpin');
const goView = v => { spin = false; vSpin.classList.remove('on'); camGoal = Object.assign({}, v); };
document.getElementById('vHome').onclick = () => goView(HOME);
document.getElementById('vTop').onclick = () => goView(TOP);
const vSla = document.getElementById('vSla');
if (SLA) vSla.onclick = () => goView(SLA); else vSla.style.display = 'none';
vSpin.onclick = () => { stopTour(); spin = !spin; vSpin.classList.toggle('on', spin); };

// zones: jump the camera to one room; tour = visit the rooms in process order
const FLOW_ROOMS = ['Print Room', 'Wash Room', 'UV Room', 'Post-processing Room', 'Inspection Room', 'Packing Room']
  .map(k => D.rooms.findIndex(r => r.key === k)).filter(i => i >= 0);
function roomView(i) {
  const [x0, z0, x1, z1] = D.rooms[i].box, span = Math.max(x1 - x0, (z1 - z0) * 1.6);
  return { az: -0.35, el: 0.72, dist: Math.max(6, span * 1.35 + 2.5), tx: (x0 + x1) / 2, ty: 0.3, tz: (z0 + z1) / 2 };
}
const zonesEl = document.getElementById('zones');
const ZONES = [['all', 'Whole site']].concat(D.rooms.map((r, i) => r.corridor ? null : [i, r.short || r.label]).filter(Boolean));
zonesEl.innerHTML = ZONES.map(([k, t]) => `<button data-z="${k}" class="${k === 'all' ? 'on' : ''}">${t}</button>`).join('');
function markZone(k) { zonesEl.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.z === String(k))); }
zonesEl.onclick = e => { const bt = e.target.closest('button'); if (!bt) return; stopTour();
  const k = bt.dataset.z; goView(k === 'all' ? HOME : roomView(+k)); markZone(k); };
let tourTimer = null, tourIx = 0;
const vTour = document.getElementById('vTour');
function stopTour() { if (tourTimer) { clearInterval(tourTimer); tourTimer = null; } vTour.classList.remove('on'); }
function tourStep() {
  if (tourIx >= FLOW_ROOMS.length) { stopTour(); goView(HOME); markZone('all'); return; }
  const i = FLOW_ROOMS[tourIx++]; camGoal = roomView(i); markZone(i);
}
vTour.onclick = () => { if (tourTimer) { stopTour(); return; }
  spin = false; vSpin.classList.remove('on'); vTour.classList.add('on'); tourIx = 0; tourStep(); tourTimer = setInterval(tourStep, 3500); };
['vHome', 'vTop', 'vSla'].forEach(id => document.getElementById(id).addEventListener('click', () => { stopTour(); markZone(id === 'vHome' ? 'all' : '-'); }));
cv.addEventListener('pointerdown', () => { if (tourTimer) stopTour(); });

// flow line: the order route from room to room (through the corridor), drawn on the floor
const FLOW = new THREE.Group(); FLOW.visible = false; world.add(FLOW);
(() => {
  const cen = i => { const [x0, z0, x1, z1] = D.rooms[i].box; return [(x0 + x1) / 2, (z0 + z1) / 2]; };
  const m = new THREE.LineDashedMaterial({ color: 0x137A79, dashSize: 0.25, gapSize: 0.12, linewidth: 2 });
  for (let k = 0; k + 1 < FLOW_ROOMS.length; k++) {
    const a = FLOW_ROOMS[k], c = FLOW_ROOMS[k + 1];
    const P = route(a, cen(a), c, cen(c)).map(q => new THREE.Vector3(q[0], 0.05 + k * 0.004, q[1]));
    const ln = new THREE.Line(new THREE.BufferGeometry().setFromPoints(P), m); ln.computeLineDistances(); FLOW.add(ln);
    const end = P[P.length - 1], prev = P[P.length - 2] || P[0];
    const cone = mesh(new THREE.ConeGeometry(0.12, 0.3, 12), mat('#137A79'), false);
    cone.position.copy(end).lerp(prev, 0.12); cone.position.y = 0.08;
    const dir = new THREE.Vector3().subVectors(end, prev).normalize();
    cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir); FLOW.add(cone);
    const n = label('n', String(k + 1), P[0].x, 0.25, P[0].z); n.flow = true;
  }
  const n = label('n', String(FLOW_ROOMS.length), cen(FLOW_ROOMS[FLOW_ROOMS.length - 1])[0], 0.25, cen(FLOW_ROOMS[FLOW_ROOMS.length - 1])[1]); n.flow = true;
})();
const FLOW_LB = LABELS.filter(L => L.flow);
function toggle(id, on) { document.getElementById(id).classList.toggle('on', on); }
let showLabels = true;
document.getElementById('tLabels').onclick = () => { showLabels = !showLabels; labelsEl.style.display = showLabels ? '' : 'none'; toggle('tLabels', showLabels); };
document.getElementById('tWalls').onclick = () => { WALLS.visible = !WALLS.visible; toggle('tWalls', WALLS.visible); };
document.getElementById('tFlow').onclick = () => { FLOW.visible = !FLOW.visible; toggle('tFlow', FLOW.visible); };
if (!SITE) document.getElementById('tWalls').style.display = 'none';
if (FLOW_ROOMS.length < 2) document.getElementById('tFlow').style.display = 'none';
if (E && E.note) { const nt = document.getElementById('note'); nt.textContent = 'ⓘ ' + [E.note, SITE && SITE.note].filter(Boolean).join(' · '); nt.style.display = 'block'; }
const slider = document.getElementById('slider'); slider.max = Math.max(0, N - 1);
slider.oninput = () => { playhead = +slider.value; lastTs = null; };
document.getElementById('play').onclick = () => setPlaying(!playing);
document.getElementById('legend').innerHTML = ['Running', 'Setup', 'Idle', 'Blocked', 'Down', 'Maintenance']
  .map(k => `<span><i style="background:${LED[k]};border:1px solid #B9BFC6"></i>${k.toLowerCase()}</span>`).join('') +
  (AMRS.length ? `<span><i style="background:#3B6FD8;border-radius:50%"></i>AMR charging</span>` : '') + `<span><i style="background:${WORKER_BUSY};border-radius:50%"></i>worker busy</span><span><i style="background:${ORDER_WORK}"></i>order in work</span><span><i style="background:${ORDER_WAIT}"></i>order waiting</span>`;

// labels: project to screen; hide behind the camera, off screen, or where a more important label already is
const V = new THREE.Vector3();
function drawLabels() {
  const W = wrap.clientWidth, H = wrap.clientHeight, vis = [];
  for (const L of LABELS) {
    if (!L.show || (L.flow && !FLOW.visible)) { L.el.style.display = 'none'; continue; }
    V.copy(L.p).applyMatrix4(world.matrixWorld).project(camera);
    if (V.z > 1 || V.x < -1.2 || V.x > 1.2 || V.y < -1.2 || V.y > 1.2) { L.el.style.display = 'none'; continue; }
    L.x = (V.x + 1) / 2 * W; L.y = (1 - V.y) / 2 * H + L.dy; L.d = V.z;
    if (L.el.style.display === 'none') L.el.style.display = '';
    L.w = L.el.offsetWidth; L.h = L.el.offsetHeight;
    vis.push(L);
  }
  vis.sort((a, b) => (b.prio - a.prio) || (a.d - b.d));
  const placed = [];
  for (const L of vis) {
    const r = [L.x - L.w / 2, L.y - L.h, L.x + L.w / 2, L.y];
    if (placed.some(q => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) { L.el.style.display = 'none'; continue; }
    if (L.prio > 0) placed.push(r);
    L.el.style.transform = `translate(${L.x.toFixed(1)}px, ${L.y.toFixed(1)}px) translate(-50%, -100%)`;
  }
}

function loop(ts) {
  if (playing) {
    if (lastTs !== null) { playhead += (ts - lastTs) / (D.frameMs / speed); if (playhead >= N - 1) { playhead = N - 1; setPlaying(false); } }
    lastTs = ts;
  }
  if (camGoal) {
    let done = true;
    for (const k of ['az', 'el', 'dist', 'tx', 'ty', 'tz']) { const d = camGoal[k] - cam[k]; cam[k] += d * 0.12; if (Math.abs(d) > 1e-4) done = false; }
    if (done) { Object.assign(cam, camGoal); camGoal = null; }
  }
  if (spin && !dragging) cam.az += 0.0025;
  const near = Math.max(0.02, Math.min(0.3, cam.dist * 0.01));
  if (Math.abs(camera.near - near) > 1e-3) { camera.near = near; camera.updateProjectionMatrix(); }
  placeCamera();
  update(ts);
  laserSpots(ts || 0);
  renderer.render(scene, camera);
  drawLabels();
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
window.GL_READY = true;
}
</script>
</body></html>
"""
