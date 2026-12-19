# -*- coding: utf-8 -*-
"""
3D Factory Replay [명세서 13절]: data.replay_states() 의 시각별 상태 -> 브라우저 3D 화면 (HTML 한 장).

  2D Replay (replay.py) 와 같은 데이터·같은 방 배치(data.ROOM_LAYOUT, ⚠️ 임의 배치)를 3D 로 그린다.
  - 방 = 바닥 + 낮은 벽, 설비 = 상자 (상태 6종 색), 작업자 = 사람 모양 (작업 중 / 대기, 방 이동은 복도 경유),
    주문 = 방 안의 작은 상자 (작업 중 · 대기), 방 위에 주문 수와 설비 대기열
  - 전체 기간 연속 재생: Play / Pause / 속도 ×1 ×2 ×5 ×10 / 타임라인 슬라이더 (날짜 눈금)
  - 마우스: 드래그 = 회전, 휠 = 확대/축소, 오른쪽 드래그(또는 Shift+드래그) = 이동, 올리면 상태 표시
  - 실시간 모드(tracks 전달): 작업자·AMR·설비를 이벤트 시각 그대로 그림. 작업자는 작업 위치(방 안) <-> 문 앞(복도)
    <-> 다른 방으로 걷고(빈손 / 짐), AMR 은 복도에서만 문 앞 선반 사이를 오감 (적재·하역 동안 정지).
    문 앞 선반에 놓인 운반물 수도 표시. 이동 이벤트 없이 위치가 바뀌면 '순간이동' 으로 빨갛게 표시 (distance 모드면 0건)
  - 실물 없는 주문(접수·작업 배정·배치 구성·출력 대기)은 방에 두지 않고 왼쪽 위 '실물 없음(전산)' 에 숫자로
  - SLA 구역 장비(layout.json): 링크솔루션 LINK SL-600 / SL-1600 / SL-2300 을 공개 사진 비율대로 기본 도형
    (상자·둥근 덮개·원기둥·면 장식)을 조합해 그림 (makeSL600 / makeSL1600 / makeSL2300). 상태 = LED 띠 색,
    Running 이면 창 안이 주황빛. layout.json 의 sim_unit 으로 시뮬레이션 설비(P1, P2 …)와 연결, 없으면 회색 반투명 '모델 미포함'
  외부 라이브러리 없이 Canvas 로 직접 그림 (인터넷 연결 없이 동작).
"""
import base64
import functools
import io
import json
import math
from pathlib import Path

from dashboard.data import M_PER_UNIT, ROOM_LABELS, ROOM_LAYOUT, VIRTUAL_GROUPS
from src.analysis.event_schema import MACHINE_STATES
from dashboard.i18n import DAY_EN
from dashboard.replay import (MAX_IDS, QUEUE_TEXT, STATE_COLORS, STATE_LABELS, _machine_positions,
                              _queue_key, _worker_positions)

# 상태 번호 = MACHINE_STATES 순서 (0 Idle, 1 Setup, 2 Running …). data.replay_tracks 의 상태 구간도 같은 번호를 씀
# (예전에 STATE_COLORS 순서를 써서 실시간 모드에서 Running <-> Idle 이 뒤바뀌던 버그 수정)
_STATES = list(MACHINE_STATES)
ROOM_SHORT = {"Print Room": "Print", "Post-processing Room": "Post-proc", "Corridor": "Corridor", "Packing Room": "Packing",
              "Inspection Room": "Inspection", "UV Room": "UV", "Wash Room": "Wash"}


def _kind(unit):
    if unit.startswith("WASH"):
        return "wash"
    if unit.startswith("UV"):
        return "uv"
    return "printer"


LAYOUT_PATH = Path(__file__).with_name("layout.json")


def load_layout(path=LAYOUT_PATH):
    """SLA 구역 장비 배치 (dashboard/layout.json). 파일이 없으면 None -> 예전처럼 상자로 그림."""
    path = Path(path)
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _room_front(room):
    """방의 복도 쪽 벽 z 와 방 안쪽 방향 (+1 = 복도 위쪽 방, -1 = 아래쪽 방)."""
    x0, y0, x1, y1 = ROOM_LAYOUT[room]
    side = 1 if y0 >= ROOM_LAYOUT["Corridor"][3] else -1
    return x0, (y0 if side == 1 else y1), side


_U = 1 / M_PER_UNIT                                   # m -> 화면 단위
# 시뮬레이션 설비 종류 -> 자동 연결할 장비 종류
# [v0.8.3] 빈 자리가 모자라면 다음 종류의 빈 장비 자리에 연결 (예전에는 프린터 5대 이상이면 방 가운데 기본 상자로 겹침).
#   모델 설비 사양은 그대로 (SL-600 가정) — 자리만 빌려 그리고, 이름표 · 툴팁에 표시
_AUTO_TYPE = {"printer": ("sl600", "sl1600", "sl2300"), "wash": ("washer",), "uv": ("uv_curer",)}


def _p(p):
    return [round(p[0] * _U, 4), round(p[1] * _U, 4)]


def _b(b):
    return [round(v * _U, 4) for v in b]


@functools.lru_cache(maxsize=16)
def _texture_uri(file, crop, max_w=720):
    """layout.json 'texture' (사진 파일 + 장비 영역 crop [x0, y0, x1, y1] px) -> 잘라 줄인 JPEG data URI.
    사진·Pillow 가 없으면 None (그러면 도형만으로 그림)."""
    try:
        from PIL import Image
        im = Image.open(Path(__file__).with_name("assets") / Path(file).relative_to("assets")).convert("RGB").crop(tuple(crop))
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=86)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None


def equipment_payload(layout, units):
    """layout.json -> 화면용 장비 목록. units = 시뮬레이션 설비 이름 순서 (payload machines 와 같은 순서).

    sim_unit 이 시뮬레이션에 있으면 그 설비 번호(unit)로 연결, 없거나 null 이면 unit = -1 (모델 미포함).
    sim_unit 키가 없는 decor 종류(선반·작업대 …)는 시설로 실색 그림.
    어느 장비에도 연결되지 않은 설비는 같은 종류의 빈 장비(sim_unit = null)에 차례로 자동 연결 (auto = True).
    좌표: x_m·z_m (공장 전체 좌표, m) 또는 예전 형식 room + x_m·y_m (방 기준)."""
    if not layout:
        return None
    types = {k: {"name": t["name"], "short": t.get("short", t["name"]), "W": t["outer_mm"]["W"],
                 "D": t["outer_mm"]["D"], "H": t["outer_mm"]["H"], "estimated": bool(t.get("estimated")),
                 "decor": bool(t.get("decor")), "labelGhost": bool(t.get("label_ghost")),
                 "tex": _texture_uri(t["texture"]["file"], tuple(t["texture"]["crop"])) if t.get("texture") else None}
             for k, t in layout["equipment_types"].items()}
    items, used = [], set()
    for m in layout["machines"]:
        if "z_m" in m:
            x, z = m["x_m"] * _U, m["z_m"] * _U
            rot = math.radians(m.get("rot_deg", 0))
        else:
            x0, zf, side = _room_front(m["room"])
            x, z = x0 + m["x_m"] * _U, zf + side * m["y_m"] * _U
            rot = 0.0 if side == 1 else math.pi
        sim = m.get("sim_unit")
        unit = units.index(sim) if sim in units and sim not in used else -1
        if unit >= 0:
            used.add(sim)
        items.append({"id": m["id"], "type": m["type"], "x": round(x, 4), "z": round(z, 4), "rot": round(rot, 6),
                      "unit": unit, "simUnit": sim if unit >= 0 else None, "missing": sim if sim and unit < 0 else None,
                      "auto": False, "borrowed": False})
    for u in units:
        wants = _AUTO_TYPE.get(_kind(u))
        if u in used or not wants:
            continue
        for want in wants:
            free = [it for it in items if it["unit"] < 0 and it["type"] == want and not it["missing"]]
            if free:
                free[0].update(unit=units.index(u), simUnit=u, auto=True, borrowed=want != wants[0])
                used.add(u)
                break
    zones = []
    for z in layout.get("zones", []):                  # 예전 형식 (방 기준 주문 위치)
        x0, zf, side = _room_front(z["room"])
        zones.append({"name": z["name"], "room": z["room"],
                      "orderZ": None if z.get("order_y_m") is None else round(zf + side * z["order_y_m"] * _U, 4),
                      "orderX": None if z.get("order_x_m") is None else round(x0 + z["order_x_m"] * _U, 4)})
    return {"types": types, "items": items, "zones": zones, "note": layout.get("note", "")}


def site_payload(layout, rooms):
    """layout.json 의 공장 배치 (site = 구역 판·통로·케이블, rooms = 시뮬레이션 방 -> 구역). 없으면 None (예전 방 배치)."""
    if not layout or "site" not in layout or "rooms" not in layout:
        return None
    site, R = layout["site"], layout["rooms"]
    geo = []
    for r in rooms:
        g = R.get(r, {})
        geo.append({"box": _b(g["box_m"]) if "box_m" in g else list(ROOM_LAYOUT[r]), "label": g.get("label"),
                    "doorX": None if g.get("door_x_m") is None else round(g["door_x_m"] * _U, 4),
                    "side": g.get("side", 1), "work": _p(g["work_m"]) if "work_m" in g else None,
                    "slot": _p(g.get("slot_step_m", [1.05, 0])), "lane": _p(g.get("lane_step_m", [0, 0.4])),
                    "entry": [_p(q) for q in g.get("entry_m", [])],
                    "orders": _p(g["orders_m"]) if "orders_m" in g else None, "cols": g.get("order_cols")})
    return {
        "platforms": [{"id": p["id"], "name": p["name"], "sub": p.get("sub", ""), "box": _b(p["box_m"]),
                       "outside": bool(p.get("outside"))} for p in site.get("platforms", [])],
        "zones": [{"name": z["name"], "box": _b(z["box_m"])} for z in site.get("zones", [])],
        "walkways": [_b(w) for w in site.get("walkways", [])],
        "cables": [{"color": c["color"], "pts": [_p(q) for q in c["pts_m"]]} for c in site.get("cables", [])],
        "geo": geo,
        "note": layout.get("site_note", ""),
    }


def _site_worker_positions(workers, rooms, geo):
    """공장 배치에서 작업자 자리: 방의 작업 위치(work)부터 slot 간격으로 차례로 (복도는 가운데부터)."""
    count, pos = {}, {}
    for w, info in workers.items():
        r = rooms.index(info["room"]) if info["room"] in rooms else rooms.index("Corridor")
        k = count.get(r, 0)
        count[r] = k + 1
        g = geo[r]
        if g["work"]:
            pos[w] = (g["work"][0] + k * g["slot"][0], g["work"][1] + k * g["slot"][1])
        else:
            x0, z0, x1, z1 = g["box"]
            pos[w] = ((x0 + x1) / 2 + k * 0.5, (z0 + z1) / 2)
    return pos


def _site_tracks(tracks, rooms, geo):
    """실시간 궤적을 공장 배치로: 문 위치·방향을 layout 값으로, AMR 위치(설정의 문 x)를 layout 의 문 x 로 옮김."""
    old = [g["doorX"] for g in tracks["roomGeo"]]
    pairs = [(o, geo[i]["doorX"]) for i, o in enumerate(old) if o is not None and geo[i]["doorX"] is not None]

    def remap(x):
        return min(pairs, key=lambda p: abs(p[0] - x))[1] if pairs else x

    t = dict(tracks)
    t["roomGeo"] = [{"doorX": g["doorX"], "side": g["side"]} for g in geo]
    t["amrs"] = [dict(a, x0=remap(a["x0"]), segs=[[g[0], g[1], remap(g[2]), remap(g[3]), *g[4:]] for g in a["segs"]])
                 for a in tracks.get("amrs", [])]
    return t


AMR_HALF = (0.31, 0.24)        # [v0.8.3] 3D AMR 반 크기 (x, z) m — replay3d_gl.py 의 운반차 크기와 같음
AMR_GAP = 0.75                  # 같은 문 앞 AMR 사이 간격 m


DEFAULT_SPEEDS = ((1, "×1"), (2, "×2"), (5, "×5"), (10, "×10"))
# 실시간 모드: 프레임 1장 = 1분 = 60초 동안 보여줌 -> ×1 = 현실 시간 그대로
REALTIME_SPEEDS = ((1, "Real time ×1"), (10, "×10"), (60, "×60 (1 s = 1 min)"), (600, "×600 (1 s = 10 min)"))


def build_payload(states, frame_ms=400, speeds=DEFAULT_SPEEDS, tracks=None, layout="default", palette=None):
    """시각별 상태 목록 -> 3D 화면용 JSON 직렬화 가능한 dict (정적 배치 + 프레임별 변화).

    tracks = data.replay_tracks(...) 이면 실시간 모드: 작업자·설비를 프레임이 아니라 이벤트 시각으로 그리고 초 단위 시계.
    layout = layout.json 내용 (dict). "default" = dashboard/layout.json 읽기, None = SLA 장비 모형 없이 예전 상자.
    palette = 색 바꾸기 (MES 콘솔의 Going Gray, mes_console.PALETTE_3D). None = 기존 색 그대로 (app.py) [v0.8.0]"""
    if layout == "default":
        layout = load_layout()
    units = list(states[0]["machines"])
    rooms = list(ROOM_LAYOUT)
    workers = list(states[0]["workers"])
    amr_ids = list(states[0].get("amrs", {}))
    site = site_payload(layout, rooms)                   # 공장 그림 배치 (없으면 예전 방 배치)
    geo = site["geo"] if site else None
    if geo:
        if tracks:
            tracks = _site_tracks(tracks, rooms, geo)
        by_room, mpos = {}, {}
        for u, m in states[0]["machines"].items():
            by_room.setdefault(m["room"], []).append(u)
        for room, us in by_room.items():
            x0, z0, x1, z1 = geo[rooms.index(room) if room in rooms else rooms.index("Corridor")]["box"]
            for i, u in enumerate(us):
                mpos[u] = (x0 + (i + 1) * (x1 - x0) / (len(us) + 1), (z0 + z1) / 2)
    else:
        mpos = _machine_positions(states[0]["machines"])

    frames, day_ticks, prev_day = [], [], None
    for i, s in enumerate(states):
        parts = s["label"].split()                       # "Day 1 09:00 (월)"
        day = f"D{parts[1]}{parts[3]}"
        if day != prev_day:
            day_ticks.append([i, day])
            prev_day = day

        qtext = {}
        for u, m in s["machines"].items():
            q = _queue_key(u)
            if q:
                qtext[m["room"]] = f"{QUEUE_TEXT[q]} {s['queues'].get(q, 0)}"
        rdata = []
        for room in rooms:
            r = s["rooms"][room]
            n = r["waiting"] + r["processing"]
            if room == "Corridor":
                text = f"orders in transit {n}"
            else:
                text = f"orders {n} (in work {r['processing']} · waiting {r['waiting']})"
                if room in qtext:
                    text += f" · {qtext[room]}"
            detail = "<br>".join(f"{k}: {v}" for k, v in sorted(r["by_process"].items())) or "no orders"
            ids = r["ids"][:MAX_IDS]
            more = f" +{len(r['ids']) - MAX_IDS} more" if len(r["ids"]) > MAX_IDS else ""
            hover = f"<b>{ROOM_LABELS[room]}</b><br>{detail}" + (f"<br>{' '.join(ids)}{more}" if ids else "")
            rdata.append([r["waiting"], r["processing"], text, hover])

        wpos = _site_worker_positions(s["workers"], rooms, geo) if geo else _worker_positions(s["workers"])
        t_here = s["t"]
        t_next = states[i + 1]["t"] if i + 1 < len(states) else t_here

        def mv_frac(info):
            """[v0.8.3] 이 프레임 ~ 다음 프레임 사이에 실제로 걷는 구간 (0–1). 없으면 None (= 예전처럼 프레임 간격 전체)."""
            mv = info.get("mv")
            if not mv or t_next <= t_here:
                return None
            f = lambda x: round(min(1.0, max(0.0, (x - t_here) / (t_next - t_here))), 4)
            return [f(mv[0]), f(mv[1])]
        wdata = []
        for w in workers:
            info = s["workers"][w]
            x, y = wpos[w]
            wdata.append([round(x, 3), round(y, 3), 1 if info["task"] else 0, rooms.index(info["room"])
                          if info["room"] in rooms else rooms.index("Corridor"), info["task"] or "", mv_frac(info)])
        adata = []
        for a_id, info in s.get("amrs", {}).items():           # [v0.8.3] AMR (문 앞 운반 로봇)
            r = rooms.index(info["room"]) if info["room"] in rooms else rooms.index("Corridor")
            if geo:                                             # 그 방 문 앞 복도 가운데 선 (3D 이동 경로와 같은 선)
                g, cg = geo[rooms.index(info["room"])] if info["room"] in rooms else geo[r], geo[rooms.index("Corridor")]
                cz = (cg["box"][1] + cg["box"][3]) / 2           # [v0.8.3] 예전 ± 0.45 m 는 폭 0.9 m 복도의 벽 위였음
                k = amr_ids.index(a_id)
                x0 = g["doorX"] if g.get("doorX") is not None else (cg["box"][0] + cg["box"][2]) / 2
                x = min(cg["box"][2] - AMR_HALF[0], max(cg["box"][0] + AMR_HALF[0], x0 + AMR_GAP * (k - (len(amr_ids) - 1) / 2)))
                z = cz
            else:
                x, z = wpos.get(a_id, (0.0, 0.0)) if a_id in wpos else (0.0, 0.0)
            # 방 번호 = 복도: 모델의 AMR 은 복도를 따라 문 앞 사이만 오감 (1차원) -> 3D 경로도 복도 가운데 직선
            chg = info.get("charge") is not None              # [v0.9.1] 충전 중 (3D: 파란 표시등)
            adata.append([round(x, 3), round(z, 3), 1 if info["task"] and not chg else 0, rooms.index("Corridor"),
                          info["task"] or "", mv_frac(info), 1 if chg else 0])
        if geo and len(adata) > 1:                             # [v0.8.3] 가까운 두 문(세척 · UV) 앞에서 AMR 끼리 겹치지 않게
            cg = geo[rooms.index("Corridor")]["box"]
            order = sorted(range(len(adata)), key=lambda j: adata[j][0])
            for i1, i2 in zip(order, order[1:]):
                if adata[i2][0] - adata[i1][0] < AMR_GAP:
                    adata[i2][0] = round(adata[i1][0] + AMR_GAP, 3)
            over = adata[order[-1]][0] - (cg[2] - AMR_HALF[0])
            if over > 0:
                for j in order:
                    adata[j][0] = round(adata[j][0] - over, 3)

        frames.append({
            "t": round(s["t"], 6),
            "v": [s.get("virtual", {}).get(g, 0) for g in VIRTUAL_GROUPS],
            "sh": [s["rooms"][r].get("shelf", 0) for r in rooms],
            "l": s["label"],
            "k": [s["wip"], s["completed"], s["late"], round(s["resin_L"], 1)],
            "m": [_STATES.index(s["machines"][u]["state"]) for u in units],
            "j": [s.get("jobs", {}).get(u, "") or (f"{s['done'][u]} job(s) done since last frame" if s.get("done", {}).get(u) else "")
                  for u in units],                                # 설비별 지금 작업 (이름표용) [v0.8.3 + 사이에 끝난 작업]
            "w": wdata,
            "a": adata,
            "r": rdata,
        })

    return {
        "frameMs": frame_ms,
        "speeds": [list(v) for v in speeds],
        "rt": tracks,
        "dayNames": list(DAY_EN),
        "virtualGroups": list(VIRTUAL_GROUPS),
        "states": [{"key": st, "label": STATE_LABELS[st],
                    "color": ((palette or {}).get("states") or STATE_COLORS).get(st, STATE_COLORS[st])} for st in _STATES],
        "palette": palette,
        "rooms": [{"key": r, "label": (geo and geo[i]["label"]) or ROOM_LABELS[r], "short": ROOM_SHORT.get(r, r),
                   "box": geo[i]["box"] if geo else list(ROOM_LAYOUT[r]), "corridor": r == "Corridor"}
                  for i, r in enumerate(rooms)],
        "site": site,
        "machines": [{"id": u, "x": mpos[u][0], "y": mpos[u][1], "kind": _kind(u)} for u in units],
        "equip": equipment_payload(layout, units),
        "workers": workers,
        "amrs": amr_ids,
        "charger": states[0].get("charger", "Print Room"),
        "dayTicks": day_ticks,
        "frames": frames,
    }


def replay3d_html(states, frame_ms=400, height=760, speeds=DEFAULT_SPEEDS, tracks=None, layout="default", palette=None):
    """3D Replay HTML (streamlit.components.v1.html 로 띄움). tracks 를 주면 실시간(이벤트 기반) 모드."""
    payload = json.dumps(build_payload(states, frame_ms, speeds, tracks, layout, palette), ensure_ascii=False,
                         separators=(",", ":"))
    payload = payload.replace("</", "<\\/")               # </script> 로 끊기지 않게
    return _TEMPLATE.replace("__HEIGHT__", str(int(height))).replace("__PAYLOAD__", payload)


_TEMPLATE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<style>
  :root { --bg:#f1f5f9; --panel:rgba(255,255,255,.92); --ink:#0f172a; --muted:#475569; --line:#cbd5e1; --accent:#1e40af; }
  * { box-sizing:border-box; }
  html,body { margin:0; height:100%; background:var(--bg); font-family:"Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif; color:var(--ink); }
  #wrap { position:relative; width:100%; height:__HEIGHT__px; overflow:hidden; border-radius:10px; background:linear-gradient(#e2e8f0,#f8fafc 55%); }
  canvas { position:absolute; inset:0; width:100%; height:100%; cursor:grab; }
  canvas.drag { cursor:grabbing; }
  .panel { position:absolute; background:var(--panel); border:1px solid var(--line); border-radius:8px; box-shadow:0 1px 3px rgba(15,23,42,.08); }
  #hud { top:10px; left:10px; padding:8px 12px; font-size:14px; line-height:1.5; }
  #hud .t { font-size:17px; font-weight:700; }
  #hud .k span { margin-right:12px; white-space:nowrap; }
  #hud .v { font-size:12px; color:var(--muted); }
  #hud .m { font-size:12px; max-width:560px; }
  #hud .m .j { color:#b91c1c; font-weight:700; }
  #view { top:10px; right:10px; padding:6px; display:flex; gap:6px; }
  #note { top:56px; right:10px; padding:4px 10px; font-size:12px; color:var(--muted); display:none; }
  #legend { left:10px; bottom:86px; padding:6px 10px; font-size:12px; display:flex; flex-wrap:wrap; gap:4px 12px; max-width:calc(100% - 20px); }
  #legend i { display:inline-block; width:12px; height:12px; border:1px solid #475569; vertical-align:-2px; margin-right:4px; }
  #legend i.c { border-radius:50%; border:2px solid #0d9488; }
  #bar { left:10px; right:10px; bottom:10px; padding:8px 12px 20px; display:flex; align-items:center; gap:10px; }
  button { font:inherit; font-size:13px; padding:4px 10px; border:1px solid var(--line); background:#fff; border-radius:6px; cursor:pointer; color:var(--ink); }
  button:hover { border-color:#94a3b8; }
  button.on { background:var(--accent); color:#fff; border-color:var(--accent); }
  #play { min-width:78px; font-weight:600; }
  #track { position:relative; flex:1; min-width:120px; }
  #slider { width:100%; margin:0; accent-color:var(--accent); }
  #ticks { position:absolute; left:0; right:0; top:22px; height:14px; font-size:10px; color:var(--muted); }
  #ticks span { position:absolute; transform:translateX(-50%); white-space:nowrap; }
  #ticks span::before { content:""; position:absolute; left:50%; top:-6px; height:5px; border-left:1px solid #94a3b8; }
  #now { min-width:150px; text-align:right; font-size:13px; color:var(--muted); font-variant-numeric:tabular-nums; }
  #tip { position:absolute; pointer-events:none; display:none; padding:6px 9px; font-size:12px; line-height:1.45; background:#0f172a; color:#f8fafc; border-radius:6px; max-width:320px; z-index:5; }
  #speeds { display:flex; gap:4px; }
</style></head>
<body>
<div id="wrap">
  <canvas id="cv"></canvas>
  <div id="hud" class="panel"><div class="t" id="hudT"></div><div class="k" id="hudK"></div>
    <div class="v" id="hudV"></div><div class="m" id="hudM"></div></div>
  <div id="view" class="panel">
    <button id="vHome" title="Back to the start view">Home view</button>
    <button id="vTop" title="Look straight down">Top view</button>
    <button id="vSla" title="Zoom to the SLA machines">SLA zone</button>
    <button id="vSpin" title="Rotate slowly">Auto-rotate</button>
  </div>
  <div id="note" class="panel"></div>
  <div id="legend" class="panel"></div>
  <div id="bar" class="panel">
    <button id="play">▶ Play</button>
    <div id="speeds"></div>
    <div id="track"><input id="slider" type="range" min="0" value="0" step="1"><div id="ticks"></div></div>
    <div id="now"></div>
  </div>
  <div id="tip"></div>
</div>
<script>
const D = __PAYLOAD__;
const N = D.frames.length;
const cv = document.getElementById('cv'), ctx = cv.getContext('2d');
const wrap = document.getElementById('wrap'), tip = document.getElementById('tip');
const slider = document.getElementById('slider'), playBtn = document.getElementById('play');
slider.max = Math.max(0, N - 1);

// ---------------------------------------------------------------- 좌표: 2D (x, y) -> 3D (X = x, Z = y, Y = 높이)
const CORRIDOR_Z = (() => { const c = D.rooms.find(r => r.corridor); return c ? (c.box[1] + c.box[3]) / 2 : 3.9; })();
// 공장 그림 배치 (layout.json site): 구역 판 · 통로 · 케이블 · 방별 문·작업 위치. 없으면 예전 방 배치
const SITE = D.site, GEO = SITE ? SITE.geo : null;
const CORRIDOR_MID = (() => { const c = D.rooms.find(r => r.corridor); return c ? (c.box[0] + c.box[2]) / 2 : 6; })();
const EXT = (() => {
  if (!SITE) return { x0: -0.6, z0: -0.6, x1: 12.6, z1: 8.6 };
  const bs = SITE.platforms.map(p => p.box).concat(SITE.walkways);
  return { x0: Math.min(...bs.map(b => b[0])), z0: Math.min(...bs.map(b => b[1])),
           x1: Math.max(...bs.map(b => b[2])), z1: Math.max(...bs.map(b => b[3])) };
})();
const SC = D.states.map(s => s.color);
const PAL = D.palette || {};                          // MES 콘솔 색 (Going Gray). 없으면 기존 색
const ROOM_FLOOR = Object.assign({ 'Print Room':'#e0e7ff', 'Post-processing Room':'#e0f2fe', 'Corridor':'#e5e7eb', 'Packing Room':'#fef3c7',
                     'Inspection Room':'#dcfce7', 'UV Room':'#fae8ff', 'Wash Room':'#ccfbf1' },
                     PAL.floor ? Object.fromEntries(D.rooms.map(r => [r.key, PAL.floor])) : {});
const FLOOR_LINE = PAL.floorLine || 'rgba(30,64,175,.45)';
const WORKER_BUSY = PAL.workerBusy || '#0d9488', WORKER_IDLE = '#ffffff';
const ORDER_PROC = PAL.orderWork || '#1e3a8a', ORDER_WAIT = PAL.orderWait || '#f59e0b';

// ---------------------------------------------------------------- 카메라
const EXC = [(EXT.x0 + EXT.x1) / 2, (EXT.z0 + EXT.z1) / 2];
const HOME = SITE ? { az: -0.62, el: 0.74, dist: 31, tx: EXC[0], ty: 0.0, tz: EXC[1] - 0.8 }    // 공장 그림처럼 비스듬히
                  : { az: -0.32, el: 0.86, dist: 18.5, tx: 6.0, ty: 0.0, tz: 4.2 };
const TOP  = SITE ? { az: 0.0, el: 1.53, dist: 33, tx: EXC[0], ty: 0.0, tz: EXC[1] }
                  : { az: 0.0,  el: 1.53, dist: 19.5, tx: 6.0, ty: 0.0, tz: 4.5 };
const SLA  = (() => {   // SLA 구역 (프린터실) 가까이
  const z = D.equip && D.equip.zones[0], r = D.rooms.find(q => q.key === (z ? z.room : 'Print Room'));
  if (!r || !D.equip) return null;
  const [x0, z0, x1, z1] = r.box;
  return SITE ? { az: -0.3, el: 0.5, dist: 10, tx: (x0 + x1) / 2, ty: 0.35, tz: (z0 + z1) / 2 - 0.4 }
              : { az: -0.22, el: 0.42, dist: 8.2, tx: (x0 + x1) / 2, ty: 0.35, tz: (z0 + z1) / 2 };
})();
let cam = Object.assign({}, HOME), camGoal = null, spin = false;
let W = 0, H = 0, DPR = 1;
let basis = null;

function resize() {
  DPR = window.devicePixelRatio || 1;
  W = wrap.clientWidth; H = wrap.clientHeight;
  cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);
}
function setupCamera() {
  const ce = Math.cos(cam.el), se = Math.sin(cam.el);
  const ex = cam.tx + cam.dist * ce * Math.sin(cam.az);
  const ey = cam.ty + cam.dist * se;
  const ez = cam.tz - cam.dist * ce * Math.cos(cam.az);
  let fx = cam.tx - ex, fy = cam.ty - ey, fz = cam.tz - ez;
  const fl = Math.hypot(fx, fy, fz); fx /= fl; fy /= fl; fz /= fl;
  // r = up x f (up = +Y), u = f x r
  let rx = fz, ry = 0, rz = -fx; const rl = Math.hypot(rx, rz) || 1; rx /= rl; rz /= rl;
  const ux = fy * rz - fz * ry, uy = fz * rx - fx * rz, uz = fx * ry - fy * rx;
  const scale = Math.min(W, H * 1.6) * 1.05;
  basis = { ex, ey, ez, fx, fy, fz, rx, ry, rz, ux, uy, uz, scale, cx: W / 2, cy: H * 0.47 };
}
function proj(x, y, z) {
  const b = basis, px = x - b.ex, py = y - b.ey, pz = z - b.ez;
  const zc = px * b.fx + py * b.fy + pz * b.fz;
  if (zc < 0.2) return null;
  const xc = px * b.rx + py * b.ry + pz * b.rz, yc = px * b.ux + py * b.uy + pz * b.uz;
  return [b.cx + b.scale * xc / zc, b.cy - b.scale * yc / zc, zc];
}

// ---------------------------------------------------------------- 그리기 목록 (painter's algorithm)
let items = [];
const LIGHT = (() => { const v = [-0.45, 0.85, -0.35]; const l = Math.hypot(...v); return v.map(a => a / l); })();
function shade(hex, k) {
  const n = parseInt(hex.slice(1), 16);
  const f = c => Math.max(0, Math.min(255, Math.round(c * k)));
  return `rgb(${f(n >> 16)},${f((n >> 8) & 255)},${f(n & 255)})`;
}
function quad(pts3, color, normal, opts) {
  const b = basis;
  // back-face culling (바닥 평면 제외)
  if (normal && !(opts && opts.noCull)) {
    const c = pts3.reduce((a, p) => [a[0] + p[0] / 4, a[1] + p[1] / 4, a[2] + p[2] / 4], [0, 0, 0]);
    if ((b.ex - c[0]) * normal[0] + (b.ey - c[1]) * normal[1] + (b.ez - c[2]) * normal[2] <= 0) return;
  }
  const pp = []; let depth = 0;
  for (const p of pts3) { const q = proj(p[0], p[1], p[2]); if (!q) return; pp.push(q); depth += q[2]; }
  const lit = normal ? 0.62 + 0.38 * Math.max(0, normal[0] * LIGHT[0] + normal[1] * LIGHT[1] + normal[2] * LIGHT[2]) : 1;
  items.push({ t: 'poly', pp, depth: depth / pp.length + ((opts && opts.bias) || 0), fill: shade(color, lit),
               stroke: opts && opts.stroke, alpha: opts && opts.alpha, layer: (opts && opts.layer != null) ? opts.layer : 1 });
}
function box(x0, y0, z0, x1, y1, z1, color, opts) {
  const o = Object.assign({ stroke: 'rgba(15,23,42,.35)' }, opts || {});
  quad([[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]], color, [0, 1, 0], o);   // 윗면
  quad([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]], color, [0, 0, -1], o);  // 앞 (z0)
  quad([[x1, y0, z1], [x0, y0, z1], [x0, y1, z1], [x1, y1, z1]], color, [0, 0, 1], o);   // 뒤 (z1)
  quad([[x0, y0, z1], [x0, y0, z0], [x0, y1, z0], [x0, y1, z1]], color, [-1, 0, 0], o);  // 왼쪽
  quad([[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]], color, [1, 0, 0], o);   // 오른쪽
}
function circle(x, y, z, r, fill, stroke) {
  const q = proj(x, y, z); if (!q) return;
  items.push({ t: 'circle', q, r: basis.scale * r / q[2], depth: q[2], fill, stroke, layer: 1 });
}

// ---------------------------------------------------------------- SLA 장비 모형 (공개 사진 기반 근사, 로컬 단위 mm)
// 로컬 좌표: u = 가로 (정면에서 봐서 왼쪽 -> 오른쪽), v = 높이, w = 깊이 (w < 0 이 정면). 원점 = 장비 바닥 가운데
const MM = 1 / 2500;                                   // 화면 1칸 = 2.5 m
const EQ_WHITE = '#F5F5F5', EQ_SIDE = '#C9CDD1', EQ_WIN = '#1E1E1E', EQ_BASE = '#2B2B2B', EQ_GHOST = '#A7AEB5';
const EQ_SIDE2 = '#E8EBED', EQ_DOOR = '#BEC3C8', EQ_SEAM = '#D3D7DA', EQ_TEAL = '#3CC8B4';
// 상태 -> LED 색 (실제 장비처럼 LED 띠로 상태 표시)
const LED = Object.assign({ Running: '#2EE6D6', Setup: '#7DD3FC', Idle: '#DCE3E8', Waiting: '#DCE3E8', Down: '#EF4444', Maintenance: '#F59E0B', Blocked: '#FACC15' }, PAL.led || {});
const LED_GLOW = PAL.ledGlow || { Running: 'rgba(46,230,214,.9)', Setup: 'rgba(125,211,252,.9)', Down: 'rgba(239,68,68,.95)', Maintenance: 'rgba(245,158,11,.9)', Blocked: 'rgba(250,204,21,.9)' };
function hex2rgb(h) { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
function mix(a, b, t) {
  const A = hex2rgb(a), B = hex2rgb(b);
  return '#' + A.map((v, i) => Math.round(v + (B[i] - v) * t).toString(16).padStart(2, '0')).join('');
}
function ledColor(st, pulse) { return st === 'Down' ? mix(LED.Down, '#7f1d1d', 0.55 * pulse) : LED[st] || LED.Idle; }

const TEX = {};                                         // machine type -> { img, ok } (layout.json 'texture' photo)
for (const [k, t] of Object.entries((D.equip && D.equip.types) || {})) {
  if (!t.tex) continue;
  const o = { img: new Image(), ok: false };
  o.img.onload = () => { o.ok = true; };
  o.img.src = t.tex; TEX[k] = o;
}

class Model {
  constructor(e, ghost) {
    this.c = Math.cos(e.rot || 0); this.s = Math.sin(e.rot || 0); this.x = e.x; this.z = e.z;
    this.k = [1, 1, 1];                                 // 사진 기준 치수 -> layout.json 치수 배율
    this.ghost = ghost; this.faces = [];
    this.tex = TEX[e.type];                              // site photo of the machine front (undefined = plain shapes); ghosts get it semi-transparent
  }
  hasTex() { return !!(this.tex && this.tex.ok); }
  // Photo on a front face. The photo is the machine's whole front view: reference width RW × height RH
  // (u = -RW/2..RW/2 -> image x 0..1, v = 0..RH -> image y 1..0). Grid points are projected one by one, so it follows the camera.
  photo(par, u0, v0, u1, v1, w, RW, RH) {
    const f = this.front(par, u0, v0, u1, v1, w, '#FFFFFF', { stroke: null });
    if (!f || !this.hasTex()) return f;
    const img = this.tex.img, N = 4, q = [];
    for (let j = 0; j <= N; j++) for (let i = 0; i <= N; i++) {
      const u = u0 + (u1 - u0) * i / N, v = v0 + (v1 - v0) * j / N, p = this.P(u, v, w), s = proj(p[0], p[1], p[2]);
      if (!s) return f;
      q.push([s[0], s[1], (u + RW / 2) / RW * img.naturalWidth, (1 - v / RH) * img.naturalHeight]);
    }
    const n = this.N([0, 0, -1]);
    f.tex = { img, N, q, dark: 0.16 * (1 - Math.max(0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2])) };
    return f;
  }
  P(u, v, w) {
    u *= this.k[0]; v *= this.k[1]; w *= this.k[2];
    return [this.x + (u * this.c - w * this.s) * MM, v * MM, this.z + (u * this.s + w * this.c) * MM];
  }
  N(n) { return [n[0] * this.c - n[2] * this.s, n[1], n[0] * this.s + n[2] * this.c]; }
  // 면 하나 (다각형). parent 를 주면 그 면 위의 장식: 부모가 안 보이면(null) 같이 숨고, 부모 바로 다음에 그림
  face(pts, color, n, o, parent) {
    o = o || {};
    if (parent === null) return null;
    const P = pts.map(p => this.P(p[0], p[1], p[2])), N = this.N(n), b = basis;
    if (!parent) {                                      // 뒷면 제거
      const c = P.reduce((a, p) => [a[0] + p[0] / P.length, a[1] + p[1] / P.length, a[2] + p[2] / P.length], [0, 0, 0]);
      if ((b.ex - c[0]) * N[0] + (b.ey - c[1]) * N[1] + (b.ez - c[2]) * N[2] <= 0) return null;
    }
    const pp = []; let depth = 0;
    for (const p of P) { const q = proj(p[0], p[1], p[2]); if (!q) return null; pp.push(q); depth += q[2]; }
    const col = this.ghost ? mix(color, EQ_GHOST, o.emit ? 0.85 : 0.7) : color;
    const lit = o.emit ? 1 : 0.84 + 0.16 * Math.max(0, N[0] * LIGHT[0] + N[1] * LIGHT[1] + N[2] * LIGHT[2]);   // 흰 장비가 회색으로 보이지 않게 약한 음영
    const f = { pp, depth: depth / pp.length, fill: shade(col, lit), alpha: (o.alpha || 1) * (this.ghost ? 0.4 : 1),
                stroke: o.stroke === undefined ? 'rgba(15,23,42,.22)' : o.stroke, glow: this.ghost ? null : o.glow, kids: [] };
    (parent ? parent.kids : this.faces).push(f);
    return f;
  }
  // 상자. col = 색 하나 또는 {top, front, back, left, right}. o.skip = 'top' 처럼 빼고 그릴 면
  box(u0, v0, w0, u1, v1, w1, col, o) {
    const C = typeof col === 'string' ? { top: col, front: col, back: col, left: col, right: col } : col;
    const sk = (o && o.skip) || '', f = (k, pts, n) => sk.includes(k) ? null : this.face(pts, C[k], n, o);
    return {
      top:   f('top',   [[u0, v1, w0], [u1, v1, w0], [u1, v1, w1], [u0, v1, w1]], [0, 1, 0]),
      front: f('front', [[u0, v0, w0], [u1, v0, w0], [u1, v1, w0], [u0, v1, w0]], [0, 0, -1]),
      back:  f('back',  [[u1, v0, w1], [u0, v0, w1], [u0, v1, w1], [u1, v1, w1]], [0, 0, 1]),
      left:  f('left',  [[u0, v0, w1], [u0, v0, w0], [u0, v1, w0], [u0, v1, w1]], [-1, 0, 0]),
      right: f('right', [[u1, v0, w0], [u1, v0, w1], [u1, v1, w1], [u1, v1, w0]], [1, 0, 0]),
    };
  }
  // 위 모서리가 둥근 덮개 (RoundedBox 의 윗부분): 높이 r, 단면을 seg 칸으로 쌓음
  cap(u0, w0, u1, w1, v0, r, col, seg = 3) {
    const C = typeof col === 'string' ? { top: col, front: col, back: col, left: col, right: col } : col;
    const o = { stroke: 'rgba(15,23,42,.07)' };
    const ring = k => { const a = k / seg * Math.PI / 2; return [r * (1 - Math.cos(a)), v0 + r * Math.sin(a)]; };
    for (let k = 0; k < seg; k++) {
      const [i0, y0] = ring(k), [i1, y1] = ring(k + 1), am = (k + 0.5) / seg * Math.PI / 2, cs = Math.cos(am), sn = Math.sin(am);
      this.face([[u0 + i0, y0, w0 + i0], [u1 - i0, y0, w0 + i0], [u1 - i1, y1, w0 + i1], [u0 + i1, y1, w0 + i1]], C.front, [0, sn, -cs], o);
      this.face([[u1 - i0, y0, w1 - i0], [u0 + i0, y0, w1 - i0], [u0 + i1, y1, w1 - i1], [u1 - i1, y1, w1 - i1]], C.back, [0, sn, cs], o);
      this.face([[u0 + i0, y0, w1 - i0], [u0 + i0, y0, w0 + i0], [u0 + i1, y1, w0 + i1], [u0 + i1, y1, w1 - i1]], C.left, [-cs, sn, 0], o);
      this.face([[u1 - i0, y0, w0 + i0], [u1 - i0, y0, w1 - i0], [u1 - i1, y1, w1 - i1], [u1 - i1, y1, w0 + i1]], C.right, [cs, sn, 0], o);
    }
    const v = v0 + r;
    return { top: this.face([[u0 + r, v, w0 + r], [u1 - r, v, w0 + r], [u1 - r, v, w1 - r], [u0 + r, v, w1 - r]], C.top, [0, 1, 0], o) };
  }
  cylY(u, w, v0, v1, r, color, seg = 10) {             // 세운 원기둥 (다리)
    const p = (k, v) => { const a = k / seg * 2 * Math.PI; return [u + r * Math.cos(a), v, w + r * Math.sin(a)]; }, o = { stroke: null };
    for (let k = 0; k < seg; k++) {
      const am = (k + 0.5) / seg * 2 * Math.PI;
      this.face([p(k, v0), p(k + 1, v0), p(k + 1, v1), p(k, v1)], color, [Math.cos(am), 0, Math.sin(am)], o);
    }
    this.face(Array.from({ length: seg }, (_, k) => p(k, v1)), color, [0, 1, 0], o);
  }
  cylX(u0, u1, v, w, r, color, seg = 10) {             // 눕힌 원기둥 (바퀴)
    const p = (k, u) => { const a = k / seg * 2 * Math.PI; return [u, v + r * Math.sin(a), w + r * Math.cos(a)]; }, o = { stroke: null };
    for (let k = 0; k < seg; k++) {
      const am = (k + 0.5) / seg * 2 * Math.PI;
      this.face([p(k, u0), p(k + 1, u0), p(k + 1, u1), p(k, u1)], color, [0, Math.sin(am), Math.cos(am)], o);
    }
    this.face(Array.from({ length: seg }, (_, k) => p(k, u0)), color, [-1, 0, 0], o);
    this.face(Array.from({ length: seg }, (_, k) => p(k, u1)), color, [1, 0, 0], o);
  }
  // 면 위 장식: 정면(w 평면) · 옆면(u 평면, sx = ±1) · 윗면(v 평면) · 정면 원판
  front(par, u0, v0, u1, v1, w, color, o) {
    return this.face([[u0, v0, w], [u1, v0, w], [u1, v1, w], [u0, v1, w]], color, [0, 0, -1], Object.assign({ stroke: null }, o), par);
  }
  side(par, w0, v0, w1, v1, u, sx, color, o) {
    return this.face([[u, v0, w0], [u, v0, w1], [u, v1, w1], [u, v1, w0]], color, [sx, 0, 0], Object.assign({ stroke: null }, o), par);
  }
  topd(par, u0, w0, u1, w1, v, color, o) {
    return this.face([[u0, v, w0], [u1, v, w0], [u1, v, w1], [u0, v, w1]], color, [0, 1, 0], Object.assign({ stroke: null }, o), par);
  }
  disc(par, u, v, w, r, color, o, seg = 12) {
    const pts = Array.from({ length: seg }, (_, k) => { const a = k / seg * 2 * Math.PI; return [u + r * Math.cos(a), v + r * Math.sin(a), w]; });
    return this.face(pts, color, [0, 0, -1], Object.assign({ stroke: null }, o), par);
  }
}
// 공통 부품 ------------------------------------------------------------
function eqGlass(M, par, u0, v0, u1, v1, w, st, pulse) {   // 창 유리: Running 이면 안쪽이 은은한 주황빛 (사진 inside 처럼)
  const run = st === 'Running';
  const g = M.front(par, u0, v0, u1, v1, w, run ? mix('#2A2A2A', '#C8693F', 0.48 + 0.14 * pulse) : '#272727',
                    { emit: run, glow: run ? 'rgba(255,140,80,.45)' : null });
  const gw = u1 - u0;                                   // 비스듬한 반사 띠 (약간 반사되는 유리)
  M.face([[u0 + 0.20 * gw, v1, w], [u0 + 0.30 * gw, v1, w], [u0 + 0.14 * gw, v0, w], [u0 + 0.04 * gw, v0, w]], '#FFFFFF', [0, 0, -1],
         { alpha: run ? 0.06 : 0.09, stroke: null, emit: true }, g);
  return g;
}
function eqGlassPhoto(M, par, u0, v0, u1, v1, w, st, pulse) {   // with a photo: only a warm tint over the window while Running
  if (st !== 'Running') return null;
  return M.front(par, u0, v0, u1, v1, w, mix('#2A2A2A', '#E8793F', 0.5 + 0.2 * pulse), { alpha: 0.32, emit: true, glow: 'rgba(255,140,80,.35)' });
}
function eqLed(M, par, u0, v0, u1, v1, w, st, pulse) {
  return M.front(par, u0, v0, u1, v1, w, ledColor(st, pulse), { emit: true, glow: LED_GLOW[st] });
}
function eqLogo(M, par, u, v, w, s) {                     // 로고 자리 (청록 표식 + 글자 띠)
  M.disc(par, u, v, w, 22 * s, EQ_TEAL, { emit: true });
  M.front(par, u + 40 * s, v - 13 * s, u + 330 * s, v + 13 * s, w, '#3D4247');
}
function eqDoors(M, par, w0, v0, w1, v1, u, sx, nh) {   // 옆면 양문 (손잡이 2개)
  const wm = (w0 + w1) / 2;
  for (const [a, b] of [[w0, wm - 6], [wm + 6, w1]]) M.side(par, a, v0, b, v1, u, sx, EQ_DOOR, { stroke: 'rgba(15,23,42,.45)' });
  const hv = nh != null ? nh : (v0 + v1) / 2;
  for (const d of [-40, 28]) M.side(par, wm + d, hv - 45, wm + d + 12, hv + 45, u, sx, '#4B5056');
}

// LINK SL-600 — 기준 외형 1,250 × 1,335 × 2,000 mm (공식, 옆 PC 제외). 사진 sl600_front/angle/top 비율
function makeSL600(M, T, st, pulse) {
  M.k = [T.W / 1250, T.H / 2000, T.D / 1335];
  const W2 = 625, D2 = 667.5, wf = -D2;
  for (const su of [-1, 1]) for (const sw of [-1, 1]) {           // 바퀴 4 + 수평 조절 다리 4
    M.box(su * 470 - 22, 80, sw * 540 - 28, su * 470 + 22, 120, sw * 540 + 28, '#3A3D40');
    M.cylX(su * 470 - 14, su * 470 + 14, 45, sw * 540, 45, '#1F2123');
    M.cylY(su * 585, sw * 615, 0, 16, 36, '#9AA0A6');
    M.cylY(su * 585, sw * 615, 16, 120, 10, '#B5BBC0');
  }
  M.box(-W2, 120, -D2, W2, 200, D2, EQ_BASE);                                    // 검은 받침
  const body = M.box(-W2, 200, -D2, W2, 1860, D2,
                     { top: EQ_WHITE, front: EQ_WHITE, back: EQ_SIDE, left: EQ_SIDE, right: EQ_SIDE }, { skip: 'top' });
  const cap = M.cap(-W2, -D2, W2, D2, 1860, 140, EQ_WHITE);                       // 위가 둥근 흰 덮개
  for (const [u, w] of [[-330, 0], [0, -300], [330, 0], [0, 300]])                 // 윗면 손잡이 홈 4
    M.topd(cap.top, u - 70, w - 18, u + 70, w + 18, 2000, '#7D838A');
  const F = body.front;
  if (M.hasTex()) {                                                               // front = site photo, state = LED strip + window tint
    M.photo(F, -W2, 200, W2, 1860, wf, 1250, 2000);
    eqGlassPhoto(M, F, -244, 993, 524, 1610, wf, st, pulse);
    eqLed(M, F, -383, 205, -355, 1712, wf, st, pulse);
  } else {
  const win = M.front(F, -W2, 898, W2, 1712, wf, EQ_WIN, { stroke: 'rgba(0,0,0,.35)' });   // 검은 창 구역 (높이 ~40%)
  eqGlass(M, win, -244, 993, 524, 1610, wf, st, pulse);
  M.disc(win, -535, 1383, wf, 17, '#D9DCDF'); M.disc(win, -462, 1383, wf, 17, '#D9DCDF');  // 버튼 2
  const es = M.front(win, -537, 1183, -463, 1257, wf, '#E3B931');                         // 비상정지 (노란 받침 + 빨강)
  M.disc(es, -500, 1220, wf, 24, '#D32F2F');
  eqLed(M, F, -383, 205, -355, 1712, wf, st, pulse);                                       // 세로 LED 띠 (위아래 전체)
  eqLogo(M, F, 190, 1772, wf, 1);
  }
  // 오른쪽 옆면: 연회색 + 정비용 문
  const door = M.side(body.right, -D2 + 190, 700, D2 - 330, 1650, W2, 1, EQ_DOOR, { stroke: 'rgba(15,23,42,.45)' });
  M.side(door, -D2 + 230, 1080, -D2 + 252, 1220, W2, 1, '#4B5056');
  for (const v of [500, 1000, 1500]) M.side(body.right, -D2 + 4, v, -D2 + 30, v + 50, W2, 1, '#9AA0A6');  // 경첩
  // 왼쪽 거치대: 팔 + 기둥 + 키보드 선반 + 모니터
  M.box(-965, 790, -560, -W2, 870, -470, '#D5D9DC');
  M.box(-990, 870, -560, -940, 1330, -505, '#E4E7EA');
  const shelf = M.box(-1230, 1100, -900, -760, 1125, -520, '#EEF0F2');
  if (shelf.top) M.topd(shelf.top, -1150, -820, -880, -700, 1125, '#26292C');
  const mon = M.box(-1230, 1330, -650, -710, 1620, -610, { front: '#151515', top: '#2A2D30', back: '#3A3D40', left: '#2A2D30', right: '#2A2D30' });
  M.front(mon.front, -1215, 1345, -725, 1605, -650, '#1C2328');
}

// LINK SL-1600 — 기준 외형 (추정) 2,900 × 1,400 × 2,100 mm. 사진 sl1600_front/angle 비율 (가로·세로를 비율로 배치)
function makeSL1600(M, T, st, pulse) {
  const RW = 2900, RD = 1400, RH = 2100, D2 = RD / 2, wf = -D2;
  M.k = [T.W / RW, T.H / RH, T.D / RD];
  const U = f => -RW / 2 + f * RW, V = f => f * RH;
  M.box(U(0) + 20, 0, -D2 + 20, U(1) - 20, V(.045), D2 - 20, EQ_BASE);          // 검은 받침
  const C = { front: EQ_WHITE, top: EQ_WHITE, left: EQ_SIDE2, back: EQ_SIDE2, right: EQ_SIDE };
  const body = M.box(U(0), V(.045), -D2, U(1), RH - 70, D2, C, { skip: 'top' });
  M.cap(U(0), -D2, U(1), D2, RH - 70, 70, C);
  const F = body.front, seam = (u0, v0, u1, v1) => M.front(F, u0, v0, u1, v1, wf, EQ_SEAM);
  if (M.hasTex()) {                                                               // front = site photo, state = LED strip + window tint
    M.photo(F, U(0), V(.045), U(1), RH - 70, wf, RW, RH);
    [[0, .268], [.268, .5], [.5, .732], [.732, 1]].forEach(([a, b], i) => {
      const m = 0.11 * (b - a);
      eqGlassPhoto(M, F, U(a + m), V(.425), U(i === 2 ? .64 : b - m), V(.705), wf, st, pulse);
    });
    eqLed(M, F, U(0), V(.3375), U(1), V(.3525), wf, st, pulse);
  } else {
  seam(U(0), V(.795), U(1), V(.80)); seam(U(0), V(.31), U(1), V(.315));
  for (const f of [.268, .732]) seam(U(f) - 4, V(.80), U(f) + 4, RH - 70);
  for (const f of [.268, .5, .732]) seam(U(f) - 4, V(.045), U(f) + 4, V(.31));
  const win = M.front(F, U(0), V(.3675), U(1), V(.7625), wf, EQ_WIN, { stroke: 'rgba(0,0,0,.35)' });   // 가로 검은 창 띠
  const panels = [[0, .268], [.268, .5], [.5, .732], [.732, 1]];
  panels.forEach(([a, b], i) => {                                                  // 패널 4칸
    const m = 0.11 * (b - a);
    eqGlass(M, win, U(a + m), V(.425), U(i === 2 ? .64 : b - m), V(.705), wf, st, pulse);
  });
  for (const f of [.268, .5, .732]) M.front(win, U(f) - 5, V(.3675), U(f) + 5, V(.7625), wf, '#3A3A3A');
  // 오른쪽에서 두 번째 칸: 터치스크린 + 버튼 5 + 비상정지
  const scr = M.front(win, U(.662), V(.512), U(.724), V(.598), wf, '#45494D');
  M.front(scr, U(.667), V(.522), U(.719), V(.588), wf, '#2B4A5E', { emit: true });
  for (const f of [.666, .679, .692, .707, .720]) M.disc(win, U(f), V(.49), wf, 11, '#E5E7EB');
  M.disc(win, U(.694), V(.4525), wf, 30, '#5A1D1D'); M.disc(win, U(.694), V(.4525), wf, 22, '#D32F2F');
  eqLed(M, F, U(0), V(.3375), U(1), V(.3525), wf, st, pulse);                     // 창 바로 아래 가로 LED 띠
  eqLogo(M, F, U(.045), V(.84), wf, 1.4);
  }
  // 오른쪽 끝: 연회색 캐비닛 (위아래 2단, 양문) — 사진 angle 에서 오른쪽 끝면
  eqDoors(M, body.right, -D2 + .14 * RD, V(.39), -D2 + .81 * RD, V(.79), U(1), 1);
  eqDoors(M, body.right, -D2 + .14 * RD, V(.05), -D2 + .81 * RD, V(.35), U(1), 1);
}

// LINK SL-2300 — 기준 외형 (추정) 3,700 × 1,700 × 2,600 mm. 사진 sl2300_front/angle 비율
// 사진에 LED 띠가 없어 좌우 기둥의 세로 슬롯 창을 상태 표시등으로 씀 (inside 사진에서 슬롯이 빛남)
function makeSL2300(M, T, st, pulse) {
  const RW = 3700, RD = 1700, RH = 2600, D2 = RD / 2, wf = -D2;
  M.k = [T.W / RW, T.H / RH, T.D / RD];
  const U = f => -RW / 2 + f * RW, V = f => f * RH;
  M.box(U(-.025), 0, -D2 - 80, U(1.025), V(.031), D2 + 80, EQ_BASE);            // 본체보다 넓은 검은 바닥 받침
  for (const [a, b] of [[0, .241], [.241, .759], [.759, 1]])
    M.box(U(a) + 12, V(.031), -D2 + 30, U(b) - 12, V(.067), D2 - 30, '#34373A');
  const CC = { front: EQ_WHITE, top: EQ_WHITE, left: EQ_SIDE2, back: EQ_SIDE2, right: EQ_SIDE2 };
  const Lc = M.box(U(0), V(.067), -D2, U(.241), V(.83), D2, CC);                  // 왼쪽 흰 기둥
  const Rc = M.box(U(.759), V(.067), -D2, U(1), V(.83), D2, Object.assign({}, CC, { right: EQ_SIDE }));   // 오른쪽 (끝면 = 캐비닛)
  const Cb = M.box(U(.241), V(.067), -D2, U(.759), V(.73), D2, CC);              // 가운데 몸체
  for (const [col, a, b] of [[Lc, 0, .241], [Rc, .759, 1]]) {
    const F = col.front, TX = M.hasTex();
    if (TX) M.photo(F, U(a), V(.067), U(b), V(.83), wf, RW, RH);
    else {
    M.front(F, U(a), V(.695), U(b), V(.73), wf, '#ECEEF0', { stroke: 'rgba(15,23,42,.15)' });   // 가로 턱
    M.front(F, U(a), V(.395), U(b), V(.4), wf, EQ_SEAM);
    }
    const s0 = a === 0 ? .079 : .902;                                             // 세로로 긴 검은 슬롯 창 = 상태 표시
    const slot = TX ? F : M.front(F, U(s0), V(.444), U(s0 + .019), V(.641), wf, '#1A1A1A');
    const lit = st === 'Idle' || st === 'Waiting';
    if (!TX || !lit) M.front(slot, U(s0 + .004), V(.455), U(s0 + .015), V(.630), wf, lit ? mix('#1A1A1A', LED.Idle, .35) : ledColor(st, pulse),
            { emit: true, glow: LED_GLOW[st] });
  }
  const F = Cb.front, TX = M.hasTex();
  if (!TX) eqLogo(M, Lc.front, U(.04), V(.765), wf, 1.6);
  if (TX) {
    M.photo(F, U(.241), V(.067), U(.759), V(.73), wf, RW, RH);
    for (const [a, b] of [[.255, .494], [.506, .745]]) eqGlassPhoto(M, F, U(a), V(.41), U(b), V(.642), wf, st, pulse);
  } else {
  M.front(F, U(.241), V(.695), U(.759), V(.73), wf, '#ECEEF0', { stroke: 'rgba(15,23,42,.15)' });
  M.front(F, U(.5) - 4, V(.067), U(.5) + 4, V(.397), wf, EQ_SEAM);                 // 아래 문 2짝
  const win = M.front(F, U(.243), V(.397), U(.757), V(.655), wf, EQ_WIN, { stroke: 'rgba(0,0,0,.35)' });   // 검은 창 2칸
  for (const [a, b] of [[.255, .494], [.506, .745]]) {
    const g = eqGlass(M, win, U(a), V(.41), U(b), V(.642), wf, st, pulse);
    for (const f of [.341, .406, .458, .528, .575, .643]) if (f > a && f < b)        // 작은 표시창 점들
      M.front(g, U(f), V(.505), U(f) + 70, V(.517), wf, '#9AA0A6', { emit: true });
  }
  M.front(win, U(.5) - 6, V(.397), U(.5) + 6, V(.655), wf, '#3A3A3A');
  }
  // 튀어나온 흰 상부 후드 (2단): 아래 단은 앞으로 250 mm 돌출, 위 단은 뒤로 물러남
  const hood = M.box(U(.243), V(.73), -D2 - 250, U(.756), V(.87) - 50, D2 - 150, CC, { skip: 'top' });
  M.cap(U(.243), -D2 - 250, U(.756), D2 - 150, V(.87) - 50, 50, CC);
  if (TX) M.photo(hood.front, U(.243), V(.73), U(.756), V(.87) - 50, -D2 - 250, RW, RH);
  else M.front(hood.front, U(.243), V(.73), U(.756), V(.76), -D2 - 250, '#B9BEC3');
  const upper = M.box(U(.265), V(.87), -D2 + 200, U(.737), RH - 60, D2 - 100, CC, { skip: 'top' });
  if (TX) M.photo(upper.front, U(.265), V(.87), U(.737), RH - 60, -D2 + 200, RW, RH);
  M.cap(U(.265), -D2 + 200, U(.737), D2 - 100, RH - 60, 60, CC);
  eqDoors(M, Rc.right, -D2 + .05 * RD, V(.09), D2 - .05 * RD, V(.82), U(1), 1, V(.47));   // 오른쪽 끝 연회색 양문
}
const MAKE = { sl600: makeSL600, sl1600: makeSL1600, sl2300: makeSL2300 };
// 그 밖의 장비·시설 (링크솔루션 공장 그림 기반 근사, 치수 추정) ----------------------------
const CARD = '#D9A35F', METAL = '#7B838C', DARK = '#2A2D30';
const WHITE_BOX = { front: EQ_WHITE, top: EQ_WHITE, left: EQ_SIDE2, right: EQ_SIDE2, back: EQ_SIDE2 };
function legs4(M, hx, hw, v1, s, col) {
  for (const su of [-1, 1]) for (const sw of [-1, 1]) M.box(su * hx - s, 0, sw * hw - s, su * hx + s, v1, sw * hw + s, col);
}
function makeCabinet(M, T, st, pulse, glow, topCol) {   // 세척기 · UV 경화기 (기준 1000 × 900 × 1700)
  M.k = [T.W / 1000, T.H / 1700, T.D / 900];
  const wf = -450, run = st === 'Running';
  M.box(-500, 0, -450, 500, 80, 450, EQ_BASE);
  const b = M.box(-500, 80, -450, 500, 1640, 450, WHITE_BOX, { skip: 'top' });
  M.cap(-500, -450, 500, 450, 1640, 60, topCol);
  const win = M.front(b.front, -330, 820, 330, 1420, wf, EQ_WIN, { stroke: 'rgba(0,0,0,.35)' });
  M.front(win, -290, 860, 290, 1380, wf, run ? mix('#272727', glow, 0.5 + 0.15 * pulse) : '#272727', { emit: run, glow: run ? glow : null });
  M.front(b.front, -330, 560, 330, 590, wf, EQ_SEAM);
  M.front(b.front, 60, 1480, 330, 1580, wf, '#45494D');
  M.disc(b.front, -250, 1530, wf, 24, '#D32F2F');
  eqLed(M, b.front, 400, 250, 432, 1420, wf, st, pulse);
}
function makeFDM(M, T, st, pulse) {                     // 기준 900 × 800 × 1100
  M.k = [T.W / 900, T.H / 1100, T.D / 800];
  const b = M.box(-450, 0, -400, 450, 1000, 400, WHITE_BOX);
  M.box(-430, 1000, -380, 430, 1100, 380, '#D5D9DC');
  const win = M.front(b.front, -330, 330, 330, 880, -400, EQ_WIN, { stroke: 'rgba(0,0,0,.3)' });
  eqGlass(M, win, -300, 360, 300, 850, -400, st, pulse);
  M.front(b.front, -330, 120, 330, 250, -400, EQ_SEAM);
}
function makeMBJ(M, T, st, pulse) {                     // 기준 1600 × 1200 × 2000
  M.k = [T.W / 1600, T.H / 2000, T.D / 1200];
  M.box(-800, 0, -600, 800, 90, 600, EQ_BASE);
  const b = M.box(-800, 90, -600, 380, 1940, 600, WHITE_BOX, { skip: 'top' });
  M.cap(-800, -600, 380, 600, 1940, 60, EQ_WHITE);
  const c = M.box(380, 90, -600, 800, 1800, 600, EQ_SIDE);
  const win = M.front(b.front, -760, 1000, 340, 1680, -600, EQ_WIN, { stroke: 'rgba(0,0,0,.3)' });
  eqGlass(M, win, -700, 1060, 280, 1620, -600, st, pulse);
  M.front(c.front, 585, 150, 595, 1750, -600, '#9AA1A7');
}
function makeCMM(M, T) {                                // 3차원 측정기 (기준 1500 × 1000 × 1800)
  M.k = [T.W / 1500, T.H / 1800, T.D / 1000];
  legs4(M, 600, 380, 600, 60, '#5B6168');
  M.box(-750, 600, -500, 750, 800, 500, '#4A4F55');
  for (const su of [-1, 1]) M.box(su * 650 - 50, 800, 180, su * 650 + 50, 1650, 320, '#D5D9DC');
  M.box(-720, 1650, 160, 720, 1780, 340, '#E9ECEE');
  M.box(-60, 1000, 100, 60, 1780, 220, '#C9CDD1');
  M.cylY(0, 160, 900, 1000, 20, '#B91C1C');
}
function makeRobotCell(M, T) {                          // 로봇 후가공 셀 (기준 1400 × 1400 × 2000)
  M.k = [T.W / 1400, T.H / 2000, T.D / 1400];
  const Y = '#F2B705', G = '#A5D8F0', o = { alpha: 0.28, stroke: 'rgba(15,23,42,.3)' };
  M.box(-700, 0, -700, 700, 40, 700, '#5B6168');
  M.cylY(0, 150, 40, 300, 160, '#3A3D40');
  M.box(-120, 300, 30, 120, 520, 270, Y);
  M.box(-80, 520, 90, 80, 1150, 230, Y);
  M.box(-70, 1050, -420, 70, 1170, 230, Y);
  M.box(-50, 850, -470, 50, 1170, -370, '#3A3D40');
  M.box(-260, 560, -560, 260, 620, -220, '#C9CDD1');
  M.box(-700, 40, 660, 700, 1900, 700, G, o);
  M.box(-700, 40, -700, -660, 1900, 660, G, o);
  M.box(660, 40, -700, 700, 1900, 660, G, o);
  for (const [u, w] of [[-680, -680], [680, -680], [-680, 680], [680, 680]]) M.box(u - 25, 40, w - 25, u + 25, 1950, w + 25, DARK);
}
function makeCNC(M, T, st, pulse) {                     // 기준 2000 × 1500 × 1900
  M.k = [T.W / 2000, T.H / 1900, T.D / 1500];
  M.box(-1000, 0, -750, 1000, 120, 750, EQ_BASE);
  const b = M.box(-1000, 120, -750, 550, 1800, 750, { front: '#E4E7EA', top: '#D5D9DC', left: '#C9CDD1', right: '#C9CDD1', back: '#C9CDD1' });
  const win = M.front(b.front, -850, 650, 350, 1550, -750, '#3A3F45', { stroke: 'rgba(0,0,0,.35)' });
  eqGlass(M, win, -800, 700, 300, 1500, -750, st, pulse);
  M.box(550, 120, -750, 1000, 1900, 750, '#5B6168');
  M.box(600, 1000, -830, 950, 1500, -750, DARK);
}
function makeBooth(M, T) {                              // 서포트 제거 부스 (기준 1000 × 800 × 1700)
  M.k = [T.W / 1000, T.H / 1700, T.D / 800];
  legs4(M, 430, 330, 600, 30, '#6B7178');
  const b = M.box(-500, 600, -400, 500, 1300, 400, '#9CA3AF');
  const h = M.box(-500, 1300, -250, 500, 1700, 400, '#9CA3AF');
  M.front(h.front, -420, 1340, 420, 1660, -250, '#3B4A57');
  M.disc(b.front, -220, 950, -400, 110, '#1F2123');
  M.disc(b.front, 220, 950, -400, 110, '#1F2123');
}
function makeInspect(M, T) {                            // 검사 작업대 + 확대경 팔 + 모니터 (기준 1200 × 700 × 1500)
  M.k = [T.W / 1200, T.H / 1500, T.D / 700];
  legs4(M, 560, 310, 720, 25, '#8A9096');
  M.box(-600, 720, -350, 600, 760, 350, '#F2F4F6');
  M.box(-300, 760, -150, 300, 785, 150, '#3A3D40');
  M.box(380, 760, 220, 430, 1350, 270, '#D5D9DC');
  M.box(80, 1300, 200, 430, 1340, 260, '#D5D9DC');
  M.cylY(80, 230, 1180, 1300, 70, '#E9ECEE');
  M.box(-340, 760, 245, -300, 900, 255, '#5B6168');
  const mon = M.box(-520, 900, 230, -120, 1180, 260, '#151515');
  M.front(mon.front, -505, 915, -135, 1165, 230, '#1C2E40');
}
function makeTable(M, T, items) {                       // 작업대 · 포장대 (기준 W × D × 900)
  M.k = [1, T.H / 900, 1];
  const hx = T.W / 2, hw = T.D / 2;
  legs4(M, hx - 60, hw - 60, 860, 25, '#8A9096');
  M.box(-hx, 860, -hw, hx, 900, hw, '#E9ECEE');
  M.box(-hx + 80, 300, -hw + 80, hx - 80, 330, hw - 80, '#B5BBC0');
  for (const [u0, w0, u1, w1, h, c] of items) M.box(u0, 900, w0, u1, 900 + h, w1, c);
}
function makeShelf(M, T) {                              // 선반 + 상자 (기준 1800 × 600 × 2000)
  M.k = [T.W / 1800, T.H / 2000, T.D / 600];
  for (const su of [-1, 1]) for (const sw of [-1, 1]) M.box(su * 880 - 20, 0, sw * 280 - 20, su * 880 + 20, 2000, sw * 280 + 20, METAL);
  const lv = [80, 700, 1320, 1940];
  lv.forEach((v, k) => {
    M.box(-900, v, -300, 900, v + 30, 300, '#9AA3AD');
    if (k < 3) [-560, 0, 560].forEach((u, i) => {
      if ((i + k) % 4 === 3) return;
      const h = 300 + ((i * 7 + k * 3) % 3) * 60;
      M.box(u - 250, v + 30, -230, u + 250, v + 30 + h, 230, i % 2 ? CARD : '#CF9550');
    });
  });
}
function makePallet(M, T) {                             // 팔레트 적재 (기준 1200 × 1000 × 1100)
  M.k = [T.W / 1200, T.H / 1100, T.D / 1000];
  M.box(-600, 0, -500, 600, 140, 500, '#B8895A');
  for (let l = 0; l < 2; l++) for (const u of [-300, 300]) for (const w of [-250, 250])
    M.box(u - 290, 140 + l * 470, w - 240, u + 290, 140 + l * 470 + 460, w + 240, (l + (u > 0) + (w > 0)) % 2 ? CARD : '#CF9550');
}
function makeForklift(M, T) {                           // 지게차 (기준 1200 × 2400 × 2100, 길이 = 깊이 방향)
  M.k = [T.W / 1200, T.H / 2100, T.D / 2400];
  M.box(-550, 150, -300, 550, 1000, 700, '#F59E0B');
  M.box(-550, 150, 700, 550, 1150, 1150, '#3A3D40');
  for (const [u, w] of [[-500, -250], [500, -250], [-500, 650], [500, 650]]) M.box(u - 30, 1000, w - 30, u + 30, 2100, w + 30, DARK);
  M.box(-560, 2060, -300, 560, 2110, 700, DARK);
  for (const su of [-1, 1]) M.box(su * 380 - 40, 100, -400, su * 380 + 40, 2000, -320, '#5B6168');
  for (const su of [-1, 1]) M.box(su * 250 - 50, 60, -1200, su * 250 + 50, 110, -320, '#5B6168');
  for (const su of [-1, 1]) for (const w of [-50, 850]) M.cylX(su * 560 - (su > 0 ? 0 : 150), su * 560 + (su > 0 ? 150 : 0), 230, w, 230, '#1F2123');
}
function makeTruck(M, T) {                              // 출하 트럭 (기준 6000 × 2300 × 3000, 길이 = 가로 방향)
  M.k = [T.W / 6000, T.H / 3000, T.D / 2300];
  M.box(-3000, 400, -1100, 3000, 900, 1100, '#2B2B2B');
  const tr = M.box(-3000, 900, -1150, 1800, 3000, 1150, EQ_WHITE);
  M.front(tr.front, -2800, 1700, 1500, 2350, -1150, '#E9ECEE');
  M.front(tr.front, -2600, 1850, -2200, 2250, -1150, EQ_TEAL, { emit: true });
  M.front(tr.front, -2100, 1950, 1200, 2150, -1150, '#3D4247');
  const cab = M.box(1900, 400, -1150, 3000, 2700, 1150, EQ_WHITE);
  M.front(cab.front, 2000, 1700, 2850, 2450, -1150, '#2B3540');
  if (cab.right) M.side(cab.right, -1000, 1600, 1000, 2500, 3000, 1, '#2B3540');
  for (const u of [-2300, -1500, 2400]) M.disc(undefined, u, 430, -1160, 420, '#1F2123');
}
function makeServer(M, T) {                             // MES 서버 랙 (기준 600 × 1000 × 2000)
  M.k = [T.W / 600, T.H / 2000, T.D / 1000];
  const b = M.box(-300, 0, -500, 300, 2000, 500, '#1B1D20');
  for (let v = 200; v < 1900; v += 200) {
    M.front(b.front, -240, v, 240, v + 130, -500, '#2A2E33');
    M.front(b.front, 150, v + 45, 200, v + 85, -500, '#22C55E', { emit: true });
  }
}
function makeDesk(M, T) {                               // PC 책상 + 모니터 2 + 의자 (기준 1400 × 700 × 1200)
  M.k = [T.W / 1400, T.H / 1200, T.D / 700];
  legs4(M, 650, 300, 720, 25, '#8A9096');
  M.box(-700, 720, -350, 700, 750, 350, '#F2F4F6');
  for (const u of [-330, 330]) {
    M.box(u - 20, 750, 180, u + 20, 850, 220, '#5B6168');
    const mon = M.box(u - 300, 850, 160, u + 300, 1200, 190, '#151515');
    M.front(mon.front, u - 285, 865, u + 285, 1185, 160, '#1C2E40');
  }
  M.box(-250, 430, -700, 250, 500, -420, DARK);
  M.box(-250, 500, -720, 250, 950, -680, DARK);
}
function makeMeeting(M, T) {                            // 회의 테이블 + 의자 6 (기준 2400 × 1200 × 750)
  M.k = [T.W / 2400, T.H / 750, T.D / 1200];
  M.box(-200, 0, -200, 200, 710, 200, '#8A9096');
  M.box(-1200, 710, -600, 1200, 750, 600, '#F2F4F6');
  for (const u of [-700, 0, 700]) for (const sw of [-1, 1]) {
    M.box(u - 220, 420, sw * 850 - 220, u + 220, 480, sw * 850 + 220, DARK);
    M.box(u - 220, 480, sw * 1050 - 30, u + 220, 900, sw * 1050 + 30, DARK);
  }
}
function makeVideoWall(M, T) {                          // 대형 화면 (기준 2000 × 300 × 1800)
  M.k = [T.W / 2000, T.H / 1800, T.D / 300];
  for (const su of [-1, 1]) M.box(su * 700 - 40, 0, -40, su * 700 + 40, 600, 40, '#5B6168');
  const s = M.box(-1000, 500, -60, 1000, 1800, 60, '#151515');
  M.front(s.front, -960, 540, 960, 1760, -60, '#1E3A5F', { emit: true });
  for (let k = 0; k < 4; k++) M.front(s.front, -880, 700 + k * 250, -100 + k * 150, 760 + k * 250, -60, '#38BDF8', { emit: true });
}
function makeGlass(M, T) {                              // 유리 칸막이 (기준 3000 × 60 × 2400)
  M.k = [T.W / 3000, T.H / 2400, T.D / 60];
  M.box(-1500, 0, -30, 1500, 2400, 30, '#A5D8F0', { alpha: 0.25, stroke: 'rgba(15,23,42,.35)' });
  M.box(-1500, 2350, -35, 1500, 2400, 35, '#9AA3AD');
}
Object.assign(MAKE, {
  washer: (M, T, s, p) => makeCabinet(M, T, s, p, '#4FA3D9', EQ_WHITE),
  uv_curer: (M, T, s, p) => makeCabinet(M, T, s, p, '#8B5CF6', '#D8DCE0'),
  fdm: makeFDM, mbj: makeMBJ, cmm: makeCMM, robot_cell: makeRobotCell, cnc: makeCNC, booth: makeBooth,
  inspect_station: makeInspect, shelf: makeShelf, pallet: makePallet, forklift: makeForklift, truck: makeTruck,
  server_rack: makeServer, desk_pc: makeDesk, meeting_table: makeMeeting, video_wall: makeVideoWall, glass_wall: makeGlass,
  workbench: (M, T) => makeTable(M, T, [[-500, -200, -100, 150, 120, '#5B6168'], [200, -150, 500, 150, 60, '#94A3B8']]),
  packing_table: (M, T) => makeTable(M, T, [[-700, -300, -200, 200, 300, CARD], [-100, -250, 300, 150, 220, '#CF9550'], [450, -100, 600, 50, 80, '#5B6168']]),
});
const EQ_UNITS = new Set(((D.equip && D.equip.items) || []).filter(e => e.unit >= 0).map(e => e.unit));

function addEquip(fr, pulse, T) {
  const E = D.equip; if (!E) return;
  E.items.forEach(e => {
    const t = E.types[e.type], make = MAKE[e.type];
    if (!t || !make) return;
    const decor = t.decor && e.unit < 0, ghost = !decor && e.unit < 0, idle = ghost || decor;
    const si = idle ? -1 : (T == null ? fr.m[e.unit] : rtMachine(e.unit, T, fr.m[e.unit]));
    const st = idle ? 'Idle' : D.states[si].key, job = idle ? '' : ((fr.j || [])[e.unit] || '');
    const M = new Model(e, ghost);
    make(M, t, st, pulse);
    const c = proj(e.x, t.H * MM / 2, e.z);
    if (c && M.faces.length) {                         // 장비 하나 = 한 덩어리 (장비끼리는 겹치지 않음), 안은 먼 면부터
      M.faces.sort((a, b) => b.depth - a.depth);
      items.push({ t: 'group', faces: M.faces, depth: c[2], layer: 1 });
    }
    const text = ghost ? `${e.id} · ${t.short} · not in model` : `${e.simUnit} · ${t.short} · ${st}` + (job ? ` · ${job}` : '');
    if (!decor && (!ghost || (t.labelGhost && cam.dist < 15)))   // 모델 미포함 이름표는 가까이 볼 때만
      labels.push({ x: e.x, y: t.H * MM + 0.2, z: e.z, text, size: 11, bold: !ghost, chip: true, ghost });
    const cs = Math.cos(e.rot || 0), sn = Math.sin(e.rot || 0), corners = [];
    for (const u of [-t.W / 2, t.W / 2]) for (const v of [0, t.H]) for (const w of [-t.D / 2, t.D / 2])
      corners.push([e.x + (u * cs - w * sn) * MM, v * MM, e.z + (u * sn + w * cs) * MM]);
    const dims = `Size ${t.W.toLocaleString()} × ${t.D.toLocaleString()} × ${t.H.toLocaleString()} mm${t.estimated ? ' (estimated)' : ''}`;
    pushHitBox(corners, decor ? `<b>${t.name}</b> (${e.id})<br>Facility · not simulated (layout only)` : ghost
      ? `<b>${e.id}</b> · ${t.name}<br>Not in model (no simulated unit linked)` +
        (e.missing ? `<br>layout.json sim_unit '${e.missing}' does not exist in this run` : '') + `<br>${dims}`
      : `<b>${e.simUnit}</b> = ${e.id} · ${t.name}<br>${st} (${D.states[si].label})` + (job ? `<br>Job: ${job}` : '') +
        `<br>${dims}` + (e.auto ? '<br>(auto-linked: not set in layout.json)' : '') + (e.borrowed ? '<br>(drawn in a spare bay of another type; model specs unchanged)' : ''), 1);
  });
}

// ---------------------------------------------------------------- 정적 장면
function slab(b, top, side, h, layer, opts) {    // 두께 있는 판 (윗면 y = 0, 옆면은 아래로)
  const [x0, z0, x1, z1] = b, y = -h, o = { layer: layer - 0.05, stroke: null };
  quad([[x0, 0, z0], [x1, 0, z0], [x1, 0, z1], [x0, 0, z1]], top, [0, 1, 0], Object.assign({ layer, stroke: 'rgba(15,23,42,.25)' }, opts));
  quad([[x0, y, z0], [x1, y, z0], [x1, 0, z0], [x0, 0, z0]], side, [0, 0, -1], o);
  quad([[x1, y, z1], [x0, y, z1], [x0, 0, z1], [x1, 0, z1]], side, [0, 0, 1], o);
  quad([[x0, y, z1], [x0, y, z0], [x0, 0, z0], [x0, 0, z1]], side, [-1, 0, 0], o);
  quad([[x1, y, z0], [x1, y, z1], [x1, 0, z1], [x1, 0, z0]], side, [1, 0, 0], o);
}
function strip(A, B, w, color, y, layer) {        // 바닥 위 선 (케이블 · 빗금)
  const dx = B[0] - A[0], dz = B[1] - A[1], L = Math.hypot(dx, dz) || 1, nx = -dz / L * w / 2, nz = dx / L * w / 2;
  quad([[A[0] + nx, y, A[1] + nz], [B[0] + nx, y, B[1] + nz], [B[0] - nx, y, B[1] - nz], [A[0] - nx, y, A[1] - nz]], color, [0, 1, 0],
       { layer, stroke: null, noCull: true });
}
function addSiteFloor() {
  const m = 3;
  quad([[EXT.x0 - m, -0.14, EXT.z0 - m], [EXT.x1 + m, -0.14, EXT.z0 - m], [EXT.x1 + m, -0.14, EXT.z1 + m], [EXT.x0 - m, -0.14, EXT.z1 + m]],
       '#262a30', [0, 1, 0], { layer: 0, stroke: null });
  for (const p of SITE.platforms) {
    slab(p.box, p.outside ? '#dde1e5' : '#eceff2', '#9aa3ad', 0.13, 0.4);
    const [x0, z0, x1, z1] = p.box;
    labels.push({ x: (x0 + x1) / 2, y: 0.02, z: z0 + 0.3, text: p.name, size: 19, heavy: true, floor: true, color: '#2f8f80' });
    labels.push({ x: (x0 + x1) / 2, y: 0.02, z: z0 + 0.3, dy: 17, text: p.sub, size: 11, floor: true, color: '#47705f' });
  }
  for (const w of SITE.walkways) slab(w, '#b9c0c8', '#7b838c', 0.06, 0.42);
  D.rooms.forEach(r => {                            // 시뮬레이션 방 = 옅은 색 바닥 (모델 범위)
    const [x0, z0, x1, z1] = r.box;
    if (r.corridor) {
      for (let x = x0 + 0.2; x < x1 - 0.3; x += 0.6) strip([x, CORRIDOR_Z], [x + 0.3, CORRIDOR_Z], 0.04, '#7b838c', 0.004, 0.6);
      return;
    }
    quad([[x0, 0.002, z0], [x1, 0.002, z0], [x1, 0.002, z1], [x0, 0.002, z1]], ROOM_FLOOR[r.key] || '#e5e7eb', [0, 1, 0],
         { layer: 0.5, alpha: 0.5, stroke: FLOOR_LINE });
  });
  const same = (a, b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-3);
  for (const z of SITE.zones) {                      // 구역 경계 노란 빗금 + 구역 이름
    const [x0, z0, x1, z1] = z.box;
    if (SITE.platforms.every(p => Math.abs(p.box[0] - x0) > 0.05))
      for (let q = z0 + 0.1; q < z1 - 0.2; q += 0.32) strip([x0, q], [x0, q + 0.16], 0.16, '#F4C542', 0.004, 0.55);
    if (!D.rooms.some(r => same(r.box, z.box)))
      labels.push({ x: (x0 + x1) / 2, y: 0.02, z: z1 - 0.35, text: z.name, size: 13, heavy: true, floor: true, color: '#2f8f80' });
  }
  for (const c of SITE.cables) for (let i = 1; i < c.pts.length; i++) strip(c.pts[i - 1], c.pts[i], 0.05, c.color, 0.006, 0.62);
}
function addFloor() {
  if (SITE) return addSiteFloor();
  quad([[-0.6, 0, -0.6], [12.6, 0, -0.6], [12.6, 0, 8.6], [-0.6, 0, 8.6]], '#cbd5e1', [0, 1, 0], { layer: 0, stroke: null });
  for (const r of D.rooms) {
    const [x0, z0, x1, z1] = r.box;
    quad([[x0, 0.002, z0], [x1, 0.002, z0], [x1, 0.002, z1], [x0, 0.002, z1]], ROOM_FLOOR[r.key] || '#e5e7eb', [0, 1, 0],
         { layer: 0.5, stroke: r.corridor ? 'rgba(100,116,139,.6)' : null });
    if (r.corridor) {  // 복도 가운데 점선
      for (let x = x0 + 0.2; x < x1 - 0.3; x += 0.6)
        quad([[x, 0.004, CORRIDOR_Z - 0.02], [x + 0.3, 0.004, CORRIDOR_Z - 0.02], [x + 0.3, 0.004, CORRIDOR_Z + 0.02], [x, 0.004, CORRIDOR_Z + 0.02]],
             '#94a3b8', [0, 1, 0], { layer: 0.6 });
    }
  }
}
function addWalls() {
  if (SITE) return;                                  // 공장 그림: 벽 없는 구역 판
  const t = 0.06, wallC = '#f8fafc';
  for (const r of D.rooms) {
    if (r.corridor) continue;
    const [x0, z0, x1, z1] = r.box;
    const hb = 0.42, hf = 0.12;                 // 뒤·옆 벽은 높게, 앞 벽은 낮게 (안이 보이도록)
    // 복도 쪽 벽에는 문(가운데 틈)
    const door = (a, b) => [[a, (a + b) / 2 - 0.35], [(a + b) / 2 + 0.35, b]];
    const zFront = z0, zBack = z1;
    const frontSegs = (Math.abs(z0 - 4.6) < 0.01) ? door(x0, x1) : [[x0, x1]];  // 윗줄 방: 앞(z0)이 복도 쪽
    const backSegs = (Math.abs(z1 - 3.2) < 0.01) ? door(x0, x1) : [[x0, x1]];   // 아랫줄 방: 뒤(z1)가 복도 쪽
    for (const [a, b] of frontSegs) box(a, 0, zFront - t / 2, b, hf, zFront + t / 2, wallC, { stroke: 'rgba(100,116,139,.5)' });
    for (const [a, b] of backSegs) box(a, 0, zBack - t / 2, b, hb, zBack + t / 2, wallC, { stroke: 'rgba(100,116,139,.5)' });
    box(x0 - t / 2, 0, z0, x0 + t / 2, hb, z1, wallC, { stroke: 'rgba(100,116,139,.5)' });
    box(x1 - t / 2, 0, z0, x1 + t / 2, hb, z1, wallC, { stroke: 'rgba(100,116,139,.5)' });
  }
}

// ---------------------------------------------------------------- 동적: 설비 · 작업자 · 주문
let hits = [];   // {kind, poly|rect, depth, html}
function lastStart(segs, T) {    // 시작 시각 <= T 인 마지막 구간 번호 (없으면 -1). segs 는 시작 시각 순
  let lo = 0, hi = segs.length - 1, k = -1;
  while (lo <= hi) { const mid = (lo + hi) >> 1; if (segs[mid][0] <= T) { k = mid; lo = mid + 1; } else hi = mid - 1; }
  return k;
}
function rtMachine(i, T, fallback) {
  const segs = D.rt.machines[i], k = lastStart(segs, T);
  return (k >= 0 && T < segs[k][1]) ? segs[k][2] : fallback;
}
function addMachines(fr, pulse, T) {
  D.machines.forEach((m, i) => {
    if (EQ_UNITS.has(i)) return;                      // SLA 장비 모형으로 그림 (addEquip)
    const st = T == null ? fr.m[i] : rtMachine(i, T, fr.m[i]), color = SC[st], x = m.x, z = m.y;
    let w = 0.78, d = 0.7, h = 1.05;
    if (m.kind !== 'printer') { w = 0.8; d = 0.8; h = 0.72; }
    box(x - w / 2, 0, z - d / 2, x + w / 2, h, z + d / 2, color);
    if (m.kind === 'printer') {   // 프린터: 위쪽 덮개 + 작업 창
      box(x - w / 2 + 0.06, h, z - d / 2 + 0.06, x + w / 2 - 0.06, h + 0.12, z + d / 2 - 0.06, color);
      quad([[x - 0.22, 0.42, z - d / 2 - 0.002], [x + 0.22, 0.42, z - d / 2 - 0.002], [x + 0.22, 0.85, z - d / 2 - 0.002], [x - 0.22, 0.85, z - d / 2 - 0.002]],
           st === 0 ? '#e2e8f0' : '#bae6fd', [0, 0, -1], { stroke: 'rgba(15,23,42,.4)', bias: -0.001 });
    } else {                      // 세척기·UV기: 둥근 투입구 느낌의 윗판
      box(x - 0.22, h, z - 0.22, x + 0.22, h + 0.05, z + 0.22, m.kind === 'uv' ? '#7c3aed' : '#0891b2');
    }
    const top = (m.kind === 'printer' ? h + 0.12 : h + 0.05);
    const key = D.states[st].key;
    if (key === 'Running') circle(x + w / 2 - 0.12, top + 0.08, z - d / 2 + 0.12, 0.05 + 0.02 * pulse, '#22c55e', '#14532d');
    if (key === 'Down') circle(x, top + 0.18, z, 0.09 + 0.03 * pulse, '#dc2626', '#7f1d1d');
    if (key === 'Maintenance') circle(x, top + 0.18, z, 0.08, '#f59e0b', '#78350f');
    labels.push({ x, y: top + 0.35, z, text: `${m.id} · ${key}`, sub: D.states[st].label, size: 12, bold: true });
    const corners = [[x - w / 2, 0, z - d / 2], [x + w / 2, 0, z - d / 2], [x + w / 2, top, z - d / 2], [x - w / 2, top, z - d / 2],
                     [x - w / 2, top, z + d / 2], [x + w / 2, top, z + d / 2], [x + w / 2, 0, z + d / 2], [x - w / 2, 0, z + d / 2]];
    pushHitBox(corners, `<b>${m.id}</b> · ${key} (${D.states[st].label})`, 1);
  });
}
function route(ra, da, A, rb, db, B) {   // 방 ra 의 A (문이면 da = 1) -> 방 rb 의 B
  if (!GEO) return [A, [A[0], CORRIDOR_Z], [B[0], CORRIDOR_Z], B];
  if (ra === rb && !da && !db) return [A, B];
  const ga = GEO[ra], gb = GEO[rb], P = [A];
  if (!da) for (const q of ga.entry.slice().reverse()) P.push(q);
  P.push([ga.doorX != null ? ga.doorX : A[0], CORRIDOR_Z]);
  P.push([gb.doorX != null ? gb.doorX : B[0], CORRIDOR_Z]);
  if (!db) for (const q of gb.entry) P.push(q);
  P.push(B);
  return P;
}
function pathPos(P, a) {      // 꺾은선 P 위 위치 (경로 길이에 비례), a = 0..1
  const B = P[P.length - 1];
  const seg = [0]; for (let i = 1; i < P.length; i++) seg.push(seg[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
  const L = seg[seg.length - 1] || 1, s = Math.max(0, Math.min(1, a)) * L;
  for (let i = 1; i < P.length; i++) if (s <= seg[i] + 1e-9) {
    const k = (s - seg[i - 1]) / ((seg[i] - seg[i - 1]) || 1);
    return [P[i - 1][0] + (P[i][0] - P[i - 1][0]) * k, P[i - 1][1] + (P[i][1] - P[i - 1][1]) * k];
  }
  return [B[0], B[1]];
}
function roomSlot(r, slot) { const b = D.rooms[r].box; return [b[0] + 0.4 + slot * 0.55, b[1] + 0.55]; }
// 실시간 모드 위치 (parameters 배치도와 같은 축척): 문 앞 = 복도 가운데, 작업 위치 = 문에서 방 안쪽으로 ROOM_DEPTH
function point(r, door, slot, lane) {
  const g = D.rt.roomGeo[r];
  if (g.doorX == null) return [GEO ? CORRIDOR_MID : 6, CORRIDOR_Z];
  if (door) return [g.doorX, CORRIDOR_Z];
  const G = GEO && GEO[r];                          // 공장 배치: 방의 작업 위치에서 slot·lane 간격
  if (G && G.work) return [G.work[0] + slot * G.slot[0] + lane * G.lane[0], G.work[1] + slot * G.slot[1] + lane * G.lane[1]];
  return [g.doorX + (slot - 1) * 0.42, CORRIDOR_Z + g.side * (D.rt.depth + lane * 0.16)];
}
function rtWorker(j, T) {        // 이벤트 기반 위치: 이동(걷기·운반) 구간만 움직이고, 작업 중·대기 중에는 제자리
  const w = D.rt.workers[j], k = lastStart(w.segs, T);
  const at = (r, d) => point(r, d, w.slot, w.lane);
  if (k < 0) { const [x, z] = at(w.room0, w.door0); return { x, z, busy: false, task: '' }; }
  const g = w.segs[k];
  if (T < g[1] && g[2]) {
    const [x, z] = pathPos(route(g[3], g[4], at(g[3], g[4]), g[5], g[6], at(g[5], g[6])), (T - g[0]) / ((g[1] - g[0]) || 1e-9));
    return { x, z, busy: true, task: moveText(w.id, g, T), moving: true, carrying: !g[7].startsWith('WALK') };
  }
  const [x, z] = at(g[5], g[6]);
  return T < g[1] ? { x, z, busy: true, task: g[7] } : { x, z, busy: false, task: '' };
}
const AMR_Z = () => CORRIDOR_Z + 0.24;            // AMR 주행 차선 (사람은 복도 가운데)
function rtAmr(k, T) {           // AMR: 적재 xfer 동안 출발 문에 정지 -> 주행 -> 하역 xfer 동안 도착 문에 정지
  const a = D.rt.amrs[k], i = lastStart(a.segs, T);
  if (i < 0) return { x: a.x0, loaded: false, task: 'idle' };
  const g = a.segs[i];
  if (T >= g[1]) return { x: g[3], loaded: false, task: 'idle' };
  const s = g[0] + g[5], e = g[1] - g[5];
  const f = T <= s ? 0 : T >= e ? 1 : (T - s) / ((e - s) || 1e-9);
  const phase = g[4] ? (T < s ? 'loading' : T > e ? 'unloading' : 'carrying') : 'empty move';
  return { x: g[2] + (g[3] - g[2]) * f, loaded: !!g[4] && T < g[1], task: phase, g };
}
function recentJump(j, T) {      // 방금(시뮬레이션 30초 또는 화면 2초 이내) 순간이동했으면 그 기록
  const win = Math.max(30, 2 * speed) / 3600;
  for (const J of D.rt.jumps) if (J[0] === j && T >= J[1] && T - J[1] < win) return J;
  return null;
}
function workerPos(fa, fb, j, a) {
  const A = fa.w[j], B = fb.w[j];
  if (a <= 0 || A[3] === B[3] && Math.hypot(A[0] - B[0], A[1] - B[1]) < 1e-6) return [A[0], A[1]];
  // [v0.8.3] walk only during the model's own walk inside this frame step (A[5] = [start, end] as 0-1)
  const mv = A[5];
  if (mv && mv[1] > mv[0]) { if (a <= mv[0]) return [A[0], A[1]]; if (a >= mv[1]) return [B[0], B[1]]; a = (a - mv[0]) / (mv[1] - mv[0]); }
  if (A[3] === B[3]) return [A[0] + (B[0] - A[0]) * a, A[1] + (B[1] - A[1]) * a];
  // 다른 방으로 이동: 출발 -> 복도 -> 도착 (경로 길이에 비례)
  const P = route(A[3], 0, [A[0], A[1]], B[3], 0, [B[0], B[1]]);
  const seg = [0]; for (let i = 1; i < P.length; i++) seg.push(seg[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
  const L = seg[seg.length - 1] || 1, s = a * L;
  for (let i = 1; i < P.length; i++) if (s <= seg[i] + 1e-9) {
    const k = (s - seg[i - 1]) / ((seg[i] - seg[i - 1]) || 1);
    return [P[i - 1][0] + (P[i][0] - P[i - 1][0]) * k, P[i - 1][1] + (P[i][1] - P[i - 1][1]) * k];
  }
  return [B[0], B[1]];
}
// 사람 모양 (화면 1칸 = 2.5 m -> 키 약 1.7 m = 0.68 칸): 다리 2 · 몸통 · 팔 2 · 머리. 작업 중 = 청록 상의, 대기 = 회색 상의.
// 걷는 중(실시간 모드 이동 구간)에는 재생 중일 때 다리·팔을 번갈아 흔듦, 운반 중에는 두 팔을 앞으로 뻗어 상자를 듦
const PERSON = { pants: '#334155', skin: '#F2C9A0', skinLine: '#9A6B47', idleShirt: '#E2E8F0' };
function drawPerson(x, z, busy, moving, carrying) {
  const shirt = busy ? WORKER_BUSY : PERSON.idleShirt, line = { stroke: 'rgba(15,23,42,.45)' };
  const sw = moving && playing ? Math.sin(performance.now() / 110) * 0.045 : 0;      // 걸음 (재생 중일 때만)
  box(x - 0.065, 0, z - 0.035 + sw, x - 0.012, 0.32, z + 0.035 + sw, PERSON.pants, line);      // 왼다리
  box(x + 0.012, 0, z - 0.035 - sw, x + 0.065, 0.32, z + 0.035 - sw, PERSON.pants, line);      // 오른다리
  box(x - 0.08, 0.31, z - 0.048, x + 0.08, 0.55, z + 0.048, shirt, { stroke: 'rgba(13,148,136,.9)' });   // 몸통
  if (carrying) {                                                                               // 두 팔을 앞으로
    box(x - 0.11, 0.46, z - 0.16, x - 0.08, 0.52, z, shirt, line);
    box(x + 0.08, 0.46, z - 0.16, x + 0.11, 0.52, z, shirt, line);
  } else {
    box(x - 0.112, 0.33, z - 0.03 - sw, x - 0.08, 0.54, z + 0.03 - sw, shirt, line);         // 왼팔
    box(x + 0.08, 0.33, z - 0.03 + sw, x + 0.112, 0.54, z + 0.03 + sw, shirt, line);         // 오른팔
  }
  box(x - 0.022, 0.55, z - 0.02, x + 0.022, 0.58, z + 0.02, PERSON.skin, line);                // 목
  circle(x, 0.625, z, 0.048, PERSON.skin, PERSON.skinLine);                                    // 머리
}
function addWorkers(fa, fb, a, T) {
  D.workers.forEach((id, j) => {
    let x, z, busy, task, moving = false, carrying = false;
    if (T == null) { [x, z] = workerPos(fa, fb, j, a); busy = fa.w[j][2] === 1; task = fa.w[j][4]; }
    else {
      const s = rtWorker(j, T); x = s.x; z = s.z; busy = s.busy; task = s.task; moving = !!s.moving; carrying = !!s.carrying;
      if (carrying) box(x - 0.09, 0.4, z - 0.22, x + 0.09, 0.52, z - 0.1, ORDER_WAIT, { stroke: 'rgba(120,53,15,.8)' });   // 운반물 (두 팔로 듦)
      const J = recentJump(j, T);
      if (J) {
        const [gx, gz] = point(J[2], 0, D.rt.workers[j].slot, D.rt.workers[j].lane);
        circle(gx, 0.3, gz, 0.14, 'rgba(254,226,226,.6)', '#dc2626');                       // 출발 방의 잔상
        circle(x, 0.47, z, 0.2, 'rgba(254,202,202,.35)', '#dc2626');
        labels.push({ x, y: 0.95, z, text: `⚡ teleport ${D.rooms[J[2]].short}→${D.rooms[J[3]].short}`, size: 11, bold: true });
      }
    }
    drawPerson(x, z, busy, moving, carrying);
    labels.push({ x, y: 0.82, z, text: id, size: 10 });
    const corners = [[x - 0.14, 0, z], [x + 0.14, 0, z], [x + 0.14, 0.72, z], [x - 0.14, 0.72, z]];
    pushHitBox(corners, `<b>${id}</b> · ${task || 'idle (no task)'}`, 2);
  });
}
function addAmrs(T) {
  D.rt.amrs.forEach((a, k) => {
    const s = rtAmr(k, T), x = s.x, z = AMR_Z();
    box(x - 0.26, 0.04, z - 0.17, x + 0.26, 0.2, z + 0.17, '#334155', { stroke: 'rgba(15,23,42,.8)' });
    circle(x + 0.18, 0.21, z, 0.035, s.task === 'idle' ? '#94a3b8' : '#22c55e', '#0f172a');      // 상태 표시등
    if (s.loaded) box(x - 0.13, 0.2, z - 0.11, x + 0.13, 0.36, z + 0.11, ORDER_WAIT, { stroke: 'rgba(120,53,15,.8)' });
    labels.push({ x, y: 0.55, z, text: a.id, size: 10, bold: true });
    pushHitBox([[x - 0.26, 0, z - 0.17], [x + 0.26, 0, z - 0.17], [x + 0.26, 0.36, z + 0.17], [x - 0.26, 0.36, z + 0.17]],
               `<b>${a.id}</b> · ${s.task}` + (s.g ? `<br>${s.g[6]}` : ''), 2);
  });
}
function addShelves(fr) {       // 문 앞 선반 (AMR 이 싣고 내리는 곳) + 놓인 운반물 수
  D.rooms.forEach((r, i) => {
    const g = D.rt.roomGeo[i];
    if (g.doorX == null) return;
    const x = g.doorX + 0.55, z = CORRIDOR_Z + g.side * 0.3, n = (fr.sh || [])[i] || 0;
    box(x - 0.16, 0, z - 0.08, x + 0.16, 0.22, z + 0.08, '#cbd5e1', { stroke: 'rgba(71,85,105,.7)' });
    for (let k = 0; k < Math.min(n, 4); k++)
      box(x - 0.12 + (k % 2) * 0.13, 0.22 + Math.floor(k / 2) * 0.09, z - 0.06, x - 0.01 + (k % 2) * 0.13, 0.3 + Math.floor(k / 2) * 0.09, z + 0.06, ORDER_WAIT);
    if (n) labels.push({ x, y: 0.5, z, text: `shelf ${n}`, size: 10, chip: true });
  });
}
function addOrders(fr) {
  D.rooms.forEach((r, i) => {
    const [x0, z0, x1, z1] = r.box;
    const [wait, proc, text, hover] = fr.r[i];
    const s = 0.13, gap = 0.18;
    let zs, cols, xs;
    if (r.corridor) { xs = x0 + 0.4; zs = z0 + 0.22; cols = Math.floor((x1 - x0 - 4.5) / gap); }
    else { xs = x0 + 0.3; zs = z1 - 0.32; cols = Math.max(1, Math.floor((x1 - x0 - 0.6) / gap)); }
    const zone = D.equip && D.equip.zones.find(q => q.room === r.key), G = GEO && GEO[i];
    if (G && G.orders && !r.corridor) { xs = G.orders[0]; zs = G.orders[1]; if (G.cols) cols = G.cols; }
    if (zone && zone.orderZ != null) zs = zone.orderZ;
    if (zone && zone.orderX != null) { xs = zone.orderX; cols = Math.min(cols, 9); }   // 장비 열 사이 문 뒤 통로에 모아 쌓음
    const rows = r.corridor ? 2 : 3, perLayer = cols * rows, maxShow = perLayer * 3;
    const total = proc + wait;
    let shown = Math.min(total, maxShow);
    if (D.rt && r.corridor) shown = 0;      // 실시간: 운반 중인 주문은 작업자 손의 운반물로 표시
    for (let k = 0; k < shown; k++) {
      const layer = Math.floor(k / perLayer), rem = k % perLayer, row = Math.floor(rem / cols), col = rem % cols;
      const x = xs + col * gap, z = zs - row * gap * (r.corridor ? -1 : 1), y = layer * (s + 0.01);
      box(x, y, z - s / 2, x + s, y + s, z + s / 2, k < proc ? ORDER_PROC : ORDER_WAIT, { stroke: 'rgba(15,23,42,.45)' });
    }
    if (total > shown && !(D.rt && r.corridor)) labels.push({ x: xs + cols * gap * 0.5, y: 3 * (s + 0.01) + 0.15, z: zs, text: `+${total - shown}`, size: 11, bold: true });
    // 방 이름 (바닥 앞쪽) · 방 정보 (뒤쪽 공중)
    if (r.corridor) {
      labels.push({ x: x1 - 2.0, y: 0.05, z: (z0 + z1) / 2, text: `${r.label} · ${text}`, size: 12, floor: true });
    } else {
      if (SITE) {                                    // 공장 배치: 방 이름은 통로 쪽(z1) 가장자리에 낮게
        labels.push({ x: (x0 + x1) / 2, y: 0.95, z: z1 - 0.1, text: r.label, size: 12, bold: true, chip: true });
        labels.push({ x: (x0 + x1) / 2, y: 0.95, z: z1 - 0.1, dy: 18, text, size: 10, chip: true });
      } else {
        const lift = zone ? 0.55 : 0;
        labels.push({ x: (x0 + x1) / 2, y: 1.75 + lift, z: z1 - 0.15, text: r.label + (zone ? ` · ${zone.name}` : ''), size: 13, bold: true, chip: true });
        labels.push({ x: (x0 + x1) / 2, y: 1.45 + lift, z: z1 - 0.62, text, size: 11, chip: true });
      }
    }
    const corners = [[x0, 0, z0], [x1, 0, z0], [x1, 0, z1], [x0, 0, z1]];
    pushHitBox(corners, hover, 0);
  });
}
function pushHitBox(corners3, html, prio) {
  const pts = []; let depth = 0;
  for (const c of corners3) { const q = proj(c[0], c[1], c[2]); if (!q) return; pts.push(q); depth += q[2]; }
  hits.push({ pts: hull(pts), depth: depth / pts.length, html, prio });
}
function hull(p) {     // 투영된 점들의 볼록 껍질 (마우스 판정용)
  const a = p.map(q => [q[0], q[1]]).sort((u, v) => u[0] - v[0] || u[1] - v[1]);
  const cross = (o, u, v) => (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0]);
  const lo = [], up = [];
  for (const q of a) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
  for (let i = a.length - 1; i >= 0; i--) { const q = a[i]; while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], q) <= 0) up.pop(); up.push(q); }
  return lo.slice(0, -1).concat(up.slice(0, -1));
}
function inside(pt, poly) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) c = !c;
  }
  return c;
}

// ---------------------------------------------------------------- 렌더
let labels = [];
let playhead = 0, playing = false, speed = D.speeds[0][0], lastTs = null;

function render(ts) {
  if (camGoal) {   // 시점 전환 부드럽게
    let done = true;
    for (const k of ['az', 'el', 'dist', 'tx', 'ty', 'tz']) {
      const d = camGoal[k] - cam[k]; cam[k] += d * 0.15; if (Math.abs(d) > 1e-3) done = false;
    }
    if (done) { Object.assign(cam, camGoal); camGoal = null; }
  }
  if (spin && !dragging) cam.az += 0.0025;
  setupCamera();
  items = []; labels = []; hits = [];
  const i = Math.min(N - 1, Math.floor(playhead)), a = playhead - i;
  const fa = D.frames[i], fb = D.frames[Math.min(N - 1, i + 1)];
  const pulse = 0.5 + 0.5 * Math.sin((ts || 0) / 220);
  const T = D.rt ? fa.t + a * (fb.t - fa.t) : null;          // 실시간 모드: 프레임 사이 연속 시각 [h]

  addFloor(); addWalls(); addOrders(fa); addMachines(fa, pulse, T); addEquip(fa, pulse, T); addWorkers(fa, fb, a, T);
  if (T != null && D.rt.amrs.length) { addAmrs(T); addShelves(fa); }

  items.sort((p, q) => (p.layer - q.layer) || (q.depth - p.depth));
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  ctx.clearRect(0, 0, W, H);
  for (const it of items) {
    ctx.globalAlpha = it.alpha || 1;
    if (it.t === 'group') { for (const f of it.faces) drawFace(f); continue; }
    if (it.t === 'poly') {
      ctx.beginPath(); ctx.moveTo(it.pp[0][0], it.pp[0][1]);
      for (let k = 1; k < it.pp.length; k++) ctx.lineTo(it.pp[k][0], it.pp[k][1]);
      ctx.closePath(); ctx.fillStyle = it.fill; ctx.fill();
      if (it.stroke) { ctx.strokeStyle = it.stroke; ctx.lineWidth = 0.8; ctx.stroke(); }
    } else {
      ctx.beginPath(); ctx.arc(it.q[0], it.q[1], Math.max(1.5, it.r), 0, Math.PI * 2);
      ctx.fillStyle = it.fill; ctx.fill();
      if (it.stroke) { ctx.strokeStyle = it.stroke; ctx.lineWidth = 1.5; ctx.stroke(); }
    }
  }
  ctx.globalAlpha = 1;
  drawLabels();
  updateHud(fa, i, T);
}
function drawFace(f) {           // 장비 모형의 면 + 그 위 장식 (부모 다음에 자식)
  ctx.globalAlpha = f.alpha;
  ctx.beginPath(); ctx.moveTo(f.pp[0][0], f.pp[0][1]);
  for (let k = 1; k < f.pp.length; k++) ctx.lineTo(f.pp[k][0], f.pp[k][1]);
  ctx.closePath(); ctx.fillStyle = f.fill;
  if (f.glow) { ctx.shadowColor = f.glow; ctx.shadowBlur = 10; }
  ctx.fill();
  if (f.glow) { ctx.shadowBlur = 0; ctx.shadowColor = 'transparent'; }
  if (f.tex) drawTex(f);
  if (f.stroke) { ctx.strokeStyle = f.stroke; ctx.lineWidth = 0.7; ctx.stroke(); }
  for (const k of f.kids) drawFace(k);
}
function drawTex(f) {            // photo on a face: N × N grid of triangles, each mapped by an affine transform
  const T = f.tex, N = T.N, at = (i, j) => T.q[j * (N + 1) + i];
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const a = at(i, j), b = at(i + 1, j), c = at(i + 1, j + 1), d = at(i, j + 1);
    texTri(T.img, a, b, c); texTri(T.img, a, c, d);
  }
  if (T.dark > 0.005) {          // light shading like the plain faces
    ctx.beginPath(); ctx.moveTo(f.pp[0][0], f.pp[0][1]);
    for (let k = 1; k < f.pp.length; k++) ctx.lineTo(f.pp[k][0], f.pp[k][1]);
    ctx.closePath(); ctx.fillStyle = 'rgba(0,0,0,' + T.dark.toFixed(3) + ')'; ctx.fill();
  }
}
function texTri(img, p0, p1, p2) {   // p = [screen x, screen y, image x, image y]
  const [x0, y0, u0, v0] = p0, [x1, y1, u1, v1] = p1, [x2, y2, u2, v2] = p2;
  const det = (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0);
  if (Math.abs(det) < 1e-9) return;
  const a = ((x1 - x0) * (v2 - v0) - (x2 - x0) * (v1 - v0)) / det, c = ((x2 - x0) * (u1 - u0) - (x1 - x0) * (u2 - u0)) / det;
  const b = ((y1 - y0) * (v2 - v0) - (y2 - y0) * (v1 - v0)) / det, d = ((y2 - y0) * (u1 - u0) - (y1 - y0) * (u2 - u0)) / det;
  const gx = (x0 + x1 + x2) / 3, gy = (y0 + y1 + y2) / 3, g = (x, y) => {   // clip slightly larger: no hairline gaps between triangles
    const dx = x - gx, dy = y - gy, L = Math.hypot(dx, dy) || 1; return [x + dx / L * 0.7, y + dy / L * 0.7];
  };
  ctx.save();
  ctx.beginPath(); const s0 = g(x0, y0), s1 = g(x1, y1), s2 = g(x2, y2);
  ctx.moveTo(s0[0], s0[1]); ctx.lineTo(s1[0], s1[1]); ctx.lineTo(s2[0], s2[1]); ctx.closePath(); ctx.clip();
  ctx.transform(a, b, c, d, x0 - a * u0 - c * v0, y0 - b * u0 - d * v0);
  ctx.drawImage(img, 0, 0);
  ctx.restore();
}
function drawLabels() {
  const L = labels.map(l => Object.assign(l, { q: proj(l.x, l.y, l.z) })).filter(l => l.q).sort((a, b) => b.q[2] - a.q[2]);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  for (const l of L) {
    const k = Math.max(0.75, Math.min(1.25, 14 / l.q[2]));
    ctx.font = `${l.bold || l.heavy ? '700 ' : ''}${Math.round(l.size * k)}px "Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif`;
    const txt = l.text, w = ctx.measureText(txt).width;
    if (l.chip || l.bold) {
      ctx.fillStyle = 'rgba(255,255,255,.85)';
      const h = l.size * k + 6;
      const cy = l.q[1] + (l.dy || 0) * k;
      ctx.beginPath(); ctx.roundRect ? ctx.roundRect(l.q[0] - w / 2 - 5, cy - h / 2, w + 10, h, 4) : ctx.rect(l.q[0] - w / 2 - 5, cy - h / 2, w + 10, h);
      ctx.fill();
    }
    ctx.fillStyle = l.color || (l.ghost ? '#64748b' : l.floor ? '#334155' : '#0f172a');
    ctx.fillText(txt, l.q[0], l.q[1] + (l.dy || 0) * k);
  }
}
function fmtT(T) {      // 달력 h -> "Day 2 10:03:27 (화)" (t=0 = Day 1 09:00)
  const h = T + 9; let day = Math.floor(h / 24) + 1, sec = Math.round((h - (day - 1) * 24) * 3600);
  if (sec >= 86400) { day += 1; sec -= 86400; }
  const p = n => String(n).padStart(2, '0');
  return `Day ${day} ${p(Math.floor(sec / 3600))}:${p(Math.floor(sec / 60) % 60)}:${p(sec % 60)} (${D.dayNames[(day - 1) % 7]})`;
}
const CIRC = ['', '①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨'];
const KIND = { WALK: 'walk', HANDOFF: 'drop on shelf', RECEIVE: 'pick from shelf', TRANSPORT: 'carry', AMR: 'empty' };
const locName = (r, door) => D.rooms[r].short + (door ? ' door' : '');
function leftText(e, T) { const left = Math.max(0, Math.round((e - T) * 3600)); return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`; }
function moveText(id, g, T) {    // "PP2 ② 선반에 놓기 후공정실→후공정실 문 B00003-W1 (10건) · 남은 0:03"
  const m = /^(WALK|HANDOFF|RECEIVE|TRANSPORT)_?(\d)?\S*\s+(.*)$/.exec(g[7]) || [null, '', '', g[7]];
  const what = m[1] === 'WALK' ? '' : ' ' + m[3];
  return `${id} ${CIRC[+m[2]] || ''} ${KIND[m[1]] || ''} ${locName(g[3], g[4])}→${locName(g[5], g[6])}${what} · left ${leftText(g[1], T)}`;
}
function updateHud(fr, i, T) {
  const t = T != null ? fmtT(T) : fr.l;
  document.getElementById('hudT').textContent = t;
  document.getElementById('hudV').textContent = 'Not physical yet (IT only): ' + D.virtualGroups.map((g, k) => `${g} ${fr.v[k]}`).join(' · ');
  if (T != null) {
    const moves = [];
    D.rt.workers.forEach(w => { const k = lastStart(w.segs, T); if (k >= 0 && w.segs[k][2] && T < w.segs[k][1]) moves.push(moveText(w.id, w.segs[k], T)); });
    const amrs = D.rt.amrs.map((a, k) => { const s = rtAmr(k, T); return s.g ? `${a.id} ${s.task} ${s.g[6].replace(/^\S+\s/, '')} · left ${leftText(s.g[1], T)}` : null; }).filter(Boolean);
    const nj = D.rt.jumps.filter(J => J[1] <= T).length;
    document.getElementById('hudM').innerHTML = (moves.length ? '🚶 ' + moves.join(' / ') : 'no worker moving') +
      (D.rt.amrs.length ? '<br>🤖 ' + (amrs.length ? amrs.join(' / ') : 'AMRs idle') : '') +
      (D.rt.jumps.length ? `<br><span class="j">⚡ teleports ${nj}</span> / ${D.rt.jumps.length} in this window — location changed without a move event`
                         : '<br>✓ 0 teleports — every worker move (even empty-handed) is modelled');
  }
  document.getElementById('hudK').innerHTML =
    `<span>WIP <b>${fr.k[0]}</b></span><span>Completed <b>${fr.k[1]}</b></span>` +
    `<span>Late (open) <b>${fr.k[2]}</b></span><span>Resin used <b>${fr.k[3].toFixed(1)}</b> L</span>`;
  document.getElementById('now').textContent = T != null ? t : `${t}  (${i + 1}/${N})`;
  if (document.activeElement !== slider) slider.value = i;
}

function loop(ts) {
  if (playing) {
    if (lastTs !== null) {
      playhead += (ts - lastTs) / (D.frameMs / speed);
      if (playhead >= N - 1) { playhead = N - 1; setPlaying(false); }
    }
    lastTs = ts;
  }
  render(ts);
  requestAnimationFrame(loop);
}
function setPlaying(p) {
  playing = p; lastTs = null;
  if (p && playhead >= N - 1) playhead = 0;
  playBtn.textContent = p ? '⏸ Pause' : '▶ Play';
}

// ---------------------------------------------------------------- UI
playBtn.onclick = () => setPlaying(!playing);
slider.oninput = () => { playhead = +slider.value; lastTs = null; };
const sp = document.getElementById('speeds');
D.speeds.forEach(([v, lbl], k) => {
  const b = document.createElement('button'); b.textContent = lbl; if (k === 0) b.classList.add('on');
  b.onclick = () => { speed = v; [...sp.children].forEach(c => c.classList.toggle('on', c === b)); };
  sp.appendChild(b);
});
const ticks = document.getElementById('ticks');
D.dayTicks.forEach(([idx, lbl]) => {
  const s = document.createElement('span'); s.textContent = lbl;
  s.style.left = (N > 1 ? 100 * idx / (N - 1) : 0) + '%'; ticks.appendChild(s);
});
const lg = document.getElementById('legend');
lg.innerHTML = (D.equip ? '<span><b>SLA machine LED</b></span>' +
    [['Running', 'running'], ['Setup', 'setup'], ['Idle', 'idle / waiting'], ['Blocked', 'blocked (no empty platform)'], ['Down', 'down'], ['Maintenance', 'maintenance']]
      .map(([k, t]) => `<span><i style="background:${LED[k]}"></i>${t}</span>`).join('') +
    '<span><i style="background:#B8603C"></i>orange window = printing</span><span><i style="background:#A7AEB5;opacity:.5"></i>grey see-through = not in model</span>' +
    (SITE ? '<span><i style="background:#4FA3D9"></i>blue wash window · <i style="background:#8B5CF6"></i>purple UV window = running</span>' +
            '<span><i style="background:#e0e7ff;border-color:#1e40af"></i>tinted floor = simulated room</span><span>3D Design · MES = outside the model</span>' : '') +
    '<span style="flex-basis:100%;height:0"></span><span><b>Other units</b></span>' : '') +
  D.states.map(s => `<span><i style="background:${s.color}"></i>${s.key} (${s.label})</span>`).join('') +
  `<span><i class="c" style="background:${WORKER_BUSY}"></i>Worker: busy (teal shirt)</span><span><i class="c" style="background:${PERSON.idleShirt}"></i>Worker: idle (grey shirt)</span>` +
  `<span><i style="background:${ORDER_PROC}"></i>Order: in work</span><span><i style="background:${ORDER_WAIT}"></i>Order: waiting</span>` +
  (D.rt ? `<span><i style="background:${ORDER_WAIT}"></i>orange box in hand / on AMR: in transit</span>` +
          (D.rt.amrs.length ? `<span><i style="background:#334155"></i>AMR (corridor only)</span><span><i style="background:#cbd5e1"></i>door shelf</span>` : '') +
          `<span style="color:#b91c1c">⚡ teleport = location changed without a move event</span>` : '');
document.getElementById('vHome').onclick = () => { spin = false; vSpin.classList.remove('on'); camGoal = Object.assign({}, HOME); };
document.getElementById('vTop').onclick = () => { spin = false; vSpin.classList.remove('on'); camGoal = Object.assign({}, TOP); };
const vSla = document.getElementById('vSla');
if (SLA) vSla.onclick = () => { spin = false; vSpin.classList.remove('on'); camGoal = Object.assign({}, SLA); };
else vSla.style.display = 'none';
if (D.equip && D.equip.note) { const nt = document.getElementById('note'); nt.textContent = 'ⓘ ' + [D.equip.note, SITE && SITE.note].filter(Boolean).join(' · '); nt.style.display = 'block'; }
const vSpin = document.getElementById('vSpin');
vSpin.onclick = () => { spin = !spin; vSpin.classList.toggle('on', spin); };

// 마우스: 회전 · 이동 · 확대 · 툴팁
let dragging = false, dragMode = null, lx = 0, ly = 0;
cv.addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('mousedown', e => {
  dragging = true; camGoal = null; dragMode = (e.button === 2 || e.shiftKey) ? 'pan' : 'rot';
  lx = e.clientX; ly = e.clientY; cv.classList.add('drag');
});
window.addEventListener('mouseup', () => { dragging = false; cv.classList.remove('drag'); });
window.addEventListener('mousemove', e => {
  if (dragging) {
    const dx = e.clientX - lx, dy = e.clientY - ly; lx = e.clientX; ly = e.clientY;
    if (dragMode === 'rot') {
      cam.az -= dx * 0.008;
      cam.el = Math.max(0.12, Math.min(1.53, cam.el + dy * 0.006));
    } else {
      const k = cam.dist / 900;
      cam.tx -= (dx * Math.cos(cam.az) + dy * Math.sin(cam.az)) * k;
      cam.tz -= (dx * Math.sin(cam.az) - dy * Math.cos(cam.az)) * k;
    }
    tip.style.display = 'none';
    return;
  }
  const r = cv.getBoundingClientRect(), pt = [e.clientX - r.left, e.clientY - r.top];
  if (pt[0] < 0 || pt[1] < 0 || pt[0] > r.width || pt[1] > r.height) { tip.style.display = 'none'; return; }
  const cand = hits.filter(h => inside(pt, h.pts)).sort((a, b) => (b.prio - a.prio) || (a.depth - b.depth));
  if (!cand.length) { tip.style.display = 'none'; return; }
  tip.innerHTML = cand[0].html; tip.style.display = 'block';
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  tip.style.left = Math.min(pt[0] + 14, r.width - tw - 6) + 'px';
  tip.style.top = Math.min(pt[1] + 14, r.height - th - 6) + 'px';
});
cv.addEventListener('mouseleave', () => { tip.style.display = 'none'; });
cv.addEventListener('wheel', e => {
  e.preventDefault(); camGoal = null;
  cam.dist = Math.max(5, Math.min(SITE ? 70 : 30, cam.dist * Math.exp(e.deltaY * 0.001)));
}, { passive: false });
window.addEventListener('keydown', e => { if (e.code === 'Space' && e.target === document.body) { e.preventDefault(); setPlaying(!playing); } });
window.addEventListener('resize', resize);

resize();
requestAnimationFrame(loop);
</script></body></html>
"""
