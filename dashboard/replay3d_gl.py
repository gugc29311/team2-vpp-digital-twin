# -*- coding: utf-8 -*-
"""
3D Factory Replay — Three.js(WebGL) 판 [v0.8.0]. 기존 replay3d.py(Canvas 2D 직접 그리기)는 대체용으로 그대로 둔다.

  데이터는 replay3d.build_payload 와 같다 (같은 시각 목록 · 같은 layout.json 배치 · 같은 palette).
  ① 바닥 · 구역 판 · 통로 · 방 바닥 · 조명(반구광 + 그림자 있는 태양광)
  ② 설비: layout.json 장비 종류마다 기본 도형 모형 (SLA 프린터 · 세척기 · UV 경화기 · 시설). 시뮬레이션 설비는
     앞면 LED 띠와 위 신호등(stack light)으로 상태 표시 — 정상은 회색, 이상만 색 (palette). 모델 미포함 장비는 반투명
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
  .lb.z { color:#9CA3AF; font-size:14px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; }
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
  const f = mesh(BOX, mat(PAL.floor || '#E4E7EB'), false);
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
function makeSLA(g, t, nWin) {
  const W = t.W, Dp = t.D, H = t.H, fw = -Dp / 2;
  const ww = (W * 0.62) / nWin, gap = W * 0.04, v0 = H * 0.33, v1 = H * 0.72, CD = Math.min(780, Dp * 0.45);
  const body = mat(C.white, { r: 0.55 }), frame = mat(C.panel), wins = [];
  for (let k = 0; k < nWin; k++) { const u0 = -W * 0.36 + k * (ww + gap); wins.push([u0, u0 + ww]); }
  // hollow cabinet: build chamber behind each window (you can look in and see the plate)
  b(g, -W / 2 + 30, 0, -Dp / 2 + 30, W / 2 - 30, 90, Dp / 2 - 30, mat(C.dark));
  b(g, -W / 2 + 25, H - 140, -Dp / 2 + 25, W / 2 - 25, H, Dp / 2 - 25, mat(C.white2, { r: 0.5 }));
  b(g, -W / 2, 90, fw + CD, W / 2, H - 140, Dp / 2, body);
  b(g, -W / 2, 90, fw, W / 2, v0, fw + CD, body); b(g, -W / 2, v1, fw, W / 2, H - 140, fw + CD, body);
  let ue = -W / 2;
  for (const [a, c] of wins) { b(g, ue, v0, fw, a, v1, fw + CD, body); ue = c; }
  b(g, ue, v0, fw, W / 2, v1, fw + CD, body);
  g.userData.chambers = [];
  for (const [a, c] of wins) {
    const lit = own('#4A525B', { r: 0.7 }); lit.emissive = new THREE.Color('#D8E2EC'); lit.emissiveIntensity = 0;
    b(g, a, v0, fw + CD - 8, c, v1, fw + CD, lit, false); g.userData.glow.push(lit);                          // back wall (lit while printing)
    b(g, a - 25, v0 - 25, fw - 4, c + 25, v0, fw, frame, false); b(g, a - 25, v1, fw - 4, c + 25, v1 + 25, fw, frame, false);
    b(g, a - 25, v0, fw - 4, a, v1, fw, frame, false); b(g, c, v0, fw - 4, c + 25, v1, fw, frame, false);
    b(g, a, v0, fw - 6, c, v1, fw - 2, mat('#DCE6EE', { a: 0.14, r: 0.05 }), false);                           // glass
    g.userData.chambers.push({ cu: (a + c) / 2, cw: fw + CD / 2, v0, v1, ww: c - a, CD });
  }
  b(g, W * 0.33, H * 0.5, fw - 12, W * 0.45, H * 0.64, fw, mat(C.dark, { r: 0.3 }), false);        // touch panel
  b(g, W * 0.345, H * 0.515, fw - 14, W * 0.435, H * 0.625, fw - 12, mat('#3E6E8C', { r: 0.2 }), false);  // screen
  ledStrip(g, -W * 0.44, W * 0.44, H - 205, H - 175, fw);
  b(g, -W / 2 - 4, 90, -Dp * 0.1, -W / 2, H - 140, Dp * 0.1, mat(C.panel), false);                  // side seam
  detailFront(g, W, H, fw);
  stackLight(g, W / 2 - 120, -Dp / 2 + 120, H);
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
const MAKE = {
  sl600: (g, t) => makeSLA(g, t, 1), sl1600: (g, t) => makeSLA(g, t, 2), sl2300: (g, t) => makeSLA(g, t, 2),
  washer: (g, t) => makeCabinet(g, t, 'wash'), uv_curer: (g, t) => makeCabinet(g, t, 'uv'),
  fdm: (g, t) => { cabinetBase(g, t.W, t.D, t.H, '#E9EBEE'); b(g, -t.W * 0.35, t.H * 0.3, -t.D / 2 - 6, t.W * 0.35, t.H * 0.75, -t.D / 2, mat(C.glass, { r: 0.2 }), false); },
  mbj: (g, t) => { cabinetBase(g, t.W, t.D, t.H, '#D9DCE0'); b(g, -t.W * 0.4, t.H * 0.35, -t.D / 2 - 6, t.W * 0.1, t.H * 0.7, -t.D / 2, mat(C.glass, { r: 0.2 }), false); },
  cmm: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, 700, t.D / 2, mat('#4A4F56', { r: 0.4 }));
    for (const s of [-1, 1]) b(g, s * t.W * 0.42 - 50, 700, -t.D * 0.1, s * t.W * 0.42 + 50, t.H - 120, t.D * 0.1, mat(C.white2));
    b(g, -t.W * 0.47, t.H - 160, -t.D * 0.12, t.W * 0.47, t.H, t.D * 0.12, mat(C.white2)); b(g, -40, 900, -40, 40, t.H - 160, 40, mat(C.steel, { m: 0.5 })); },
  robot_cell: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, 60, t.D / 2, mat('#C9CED4'));
    for (const [u0, w0, u1, w1] of [[-1, -1, 1, -0.97], [-1, 0.97, 1, 1], [-1, -1, -0.97, 1], [0.97, -1, 1, 1]])
      b(g, u0 * t.W / 2, 60, w0 * t.D / 2, u1 * t.W / 2, t.H, w1 * t.D / 2, mat('#FFFFFF', { a: 0.28 }), false);
    cyl(g, 0, 60, 0, 180, 500, mat('#7A818A', { m: 0.4 })); b(g, -70, 560, -70, 70, 1200, 70, mat('#7A818A', { m: 0.4 }));
    b(g, -60, 1150, -60, 420, 1270, 60, mat('#7A818A', { m: 0.4 })); },
  cnc: (g, t) => { cabinetBase(g, t.W, t.D, t.H, '#DADDE1'); b(g, -t.W * 0.38, t.H * 0.3, -t.D / 2 - 6, t.W * 0.2, t.H * 0.75, -t.D / 2, mat(C.glass, { r: 0.2 }), false);
    b(g, t.W * 0.26, t.H * 0.45, -t.D / 2 - 14, t.W * 0.44, t.H * 0.7, -t.D / 2, mat(C.dark), false); },
  booth: (g, t) => { b(g, -t.W / 2, 0, t.D / 2 - 40, t.W / 2, t.H, t.D / 2, mat(C.white2)); b(g, -t.W / 2, 0, -t.D / 2, -t.W / 2 + 40, t.H, t.D / 2, mat(C.white2));
    b(g, t.W / 2 - 40, 0, -t.D / 2, t.W / 2, t.H, t.D / 2, mat(C.white2)); b(g, -t.W / 2, t.H - 60, -t.D / 2, t.W / 2, t.H, t.D / 2, mat(C.white2)); table(g, t.W - 100, t.D - 100, 850); },
  inspect_station: (g, t) => { table(g, t.W, t.D, 900); b(g, -250, 900, t.D / 2 - 120, 250, 1250, t.D / 2 - 90, mat(C.dark), false); b(g, -30, 900, t.D / 2 - 100, 30, 960, t.D / 2 - 60, mat(C.dark)); },
  workbench: (g, t) => table(g, t.W, t.D, t.H), packing_table: (g, t) => { table(g, t.W, t.D, t.H); b(g, -t.W * 0.3, t.H, -150, -t.W * 0.05, t.H + 220, 150, mat(C.card)); },
  shelf: (g, t) => { for (const su of [-1, 1]) b(g, su * t.W / 2 - 25, 0, -t.D / 2, su * t.W / 2 + 25, t.H, t.D / 2, mat(C.steel, { m: 0.5 }));
    for (let k = 0; k < 4; k++) { const v = 150 + k * (t.H - 200) / 3; b(g, -t.W / 2, v, -t.D / 2, t.W / 2, v + 30, t.D / 2, mat('#AEB4BB'));
      if (k < 3) for (let q = 0; q < 3; q++) b(g, -t.W / 2 + 80 + q * t.W / 3, v + 30, -t.D / 2 + 60, -t.W / 2 + q * t.W / 3 + t.W / 3 - 40, v + 30 + 260, t.D / 2 - 60, mat(C.card)); } },
  pallet: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, 140, t.D / 2, mat(C.wood)); b(g, -t.W / 2 + 40, 140, -t.D / 2 + 40, t.W / 2 - 40, t.H, t.D / 2 - 40, mat(C.card)); },
  forklift: (g, t) => { b(g, -t.W / 2, 150, -t.D * 0.25, t.W / 2, 1100, t.D / 2, mat('#8A929C', { r: 0.5 })); b(g, -t.W / 2 + 60, 1100, -t.D * 0.05, t.W / 2 - 60, t.H, t.D * 0.4, mat(C.dark, { a: 0.5 }));
    b(g, -t.W * 0.35, 0, -t.D / 2, t.W * 0.35, 1800, -t.D * 0.25 - 40, mat(C.dark)); for (const s of [-1, 1]) b(g, s * 250 - 50, 0, -t.D / 2 - 600, s * 250 + 50, 60, -t.D / 2, mat(C.dark)); },
  truck: (g, t) => { b(g, -t.W / 2, 450, -t.D / 2, t.W * 0.28, t.H, t.D / 2, mat('#F7F8F9', { r: 0.5 })); b(g, t.W * 0.3, 450, -t.D / 2 + 50, t.W / 2, t.H * 0.75, t.D / 2 - 50, mat('#8A929C'));
    b(g, t.W * 0.42, t.H * 0.45, -t.D / 2 + 40, t.W / 2 + 5, t.H * 0.7, t.D / 2 - 40, mat(C.glass), false);
    for (const u of [-t.W * 0.35, -t.W * 0.1, t.W * 0.38]) for (const s of [-1, 1]) cyl(g, u, 450, s * (t.D / 2 - 120), 450, 240, mat(C.dark), 'w'); },
  server_rack: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, t.H, t.D / 2, mat(C.dark, { r: 0.4 })); b(g, -t.W / 2 + 40, 200, -t.D / 2 - 4, t.W / 2 - 40, t.H - 100, -t.D / 2, mat('#454B53'), false); },
  desk_pc: (g, t) => { table(g, t.W, t.D, 740); for (const s of [-1, 1]) b(g, s * 280 - 250, 780, t.D / 2 - 150, s * 280 + 250, 1150, t.D / 2 - 120, mat(C.dark), false); b(g, -250, 0, -t.D / 2 - 450, 250, 480, -t.D / 2 - 50, mat('#5F6670')); },
  meeting_table: (g, t) => { table(g, t.W, t.D, t.H); for (let k = 0; k < 3; k++) for (const s of [-1, 1]) b(g, -t.W / 3 + k * t.W / 3 - 220, 0, s * (t.D / 2 + 350) - 220, -t.W / 3 + k * t.W / 3 + 220, 470, s * (t.D / 2 + 350) + 220, mat('#5F6670')); },
  video_wall: (g, t) => { b(g, -t.W / 2, 600, -t.D / 2, t.W / 2, t.H, t.D / 2, mat(C.dark, { r: 0.3 })); b(g, -60, 0, -60, 60, 600, 60, mat(C.steel)); },
  glass_wall: (g, t) => { b(g, -t.W / 2, 0, -t.D / 2, t.W / 2, t.H, t.D / 2, mat('#DDEBF0', { a: 0.3, r: 0.1 }), false); b(g, -t.W / 2, t.H - 40, -t.D / 2 - 10, t.W / 2, t.H, t.D / 2 + 10, mat(C.steel)); },
};
const GHOST = mat('#AEB4BB', { a: 0.28 });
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
  const decor = t.decor && e.unit < 0, ghost = !decor && e.unit < 0;
  const g = stateParts(new THREE.Group());
  make(g, t);
  if (ghost) g.traverse(o => { if (o.isMesh) { o.material = GHOST; o.castShadow = false; } });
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
      return `<b>${e.simUnit}</b> = ${e.id} · ${t.name}<br>${s.key} (${s.label})` + (job ? `<br>Job: ${job}` : '') + `<br>${dims}` + (e.auto ? '<br>(auto-linked: not set in layout.json)' : ''); };
  } else if (ghost) {
    tipFn = () => `<b>${e.id}</b> · ${t.name}<br>Not in model (no simulated unit linked)` + (e.missing ? `<br>layout.json sim_unit '${e.missing}' does not exist in this run` : '') + `<br>${dims}`;
  } else tipFn = () => `<b>${t.name}</b> (${e.id})<br>Facility · not simulated (layout only)`;
  const hit = mesh(BOX, new THREE.MeshBasicMaterial({ visible: false }), false);
  hit.scale.set(t.W * MM, t.H * MM, t.D * MM); hit.position.set(e.x, t.H * MM / 2, e.z); hit.rotation.y = -(e.rot || 0);
  hit.userData.tip = tipFn; hit.userData.prio = e.unit >= 0 ? 2 : 1; world.add(hit); pick.push(hit);
});
// simulated units without a model in layout.json: simple cabinet at the room position
D.machines.forEach((m, i) => {
  if (EQ_UNITS.has(i)) return;
  const t = m.kind === 'printer' ? { W: 1900, D: 1750, H: 2600, short: 'printer', name: 'printer' } : { W: 2000, D: 2000, H: 1800, short: m.kind, name: m.kind };
  const g = stateParts(new THREE.Group());
  if (m.kind === 'printer') makeSLA(g, t, 1); else makeCabinet(g, t, m.kind === 'uv' ? 'uv' : 'wash');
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
function workerPos(fa, fb, j, a) {
  const A = fa.w[j], B = fb.w[j];
  if (a <= 0 || (A[3] === B[3] && Math.hypot(A[0] - B[0], A[1] - B[1]) < 1e-6)) return [A[0], A[1], false];
  return [...pathPos(route(A[3], [A[0], A[1]], B[3], [B[0], B[1]]), a), true];
}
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
  if (i !== lastFrame) {
    placeOrders(fa);
    D.rooms.forEach((r, k) => { const L = ROOM_LB[k]; if (!L) return;
      const [wait, proc] = fa.r[k];
      L.el.innerHTML = `${r.label.split(' (')[0]}<small>${proc} in work · ${wait} waiting</small>`; L.el.classList.toggle('hot', wait >= 10); });
    document.getElementById('hudT').textContent = fa.l;
    document.getElementById('hudK').textContent = `WIP ${fa.k[0]} · completed ${fa.k[1]} · late (open) ${fa.k[2]}`;
    document.getElementById('now').textContent = `${fa.l}  (${i + 1}/${N})`;
    if (document.activeElement !== slider) slider.value = i;
    lastFrame = i;
  }
}

// ---------------------------------------------------------------- ④ camera · controls · tooltip
const HOME = SITE ? { az: -0.62, el: 0.74, dist: 29, tx: CX, ty: 0, tz: CZ } : { az: -0.32, el: 0.86, dist: 18.5, tx: CX, ty: 0, tz: CZ };
const TOP = { az: 0, el: 1.53, dist: SITE ? 27 : 19.5, tx: CX, ty: 0, tz: CZ };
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
  `<span><i style="background:${WORKER_BUSY};border-radius:50%"></i>worker busy</span><span><i style="background:${ORDER_WORK}"></i>order in work</span><span><i style="background:${ORDER_WAIT}"></i>order waiting</span>`;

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
    if (L.prio > 0 && placed.some(q => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) { L.el.style.display = 'none'; continue; }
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
