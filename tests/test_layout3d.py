# -*- coding: utf-8 -*-
"""3D Replay 공장 배치(dashboard/layout.json) 검사: 치수·추정 표시, sim_unit 연결, 모델 미포함 처리, 공장 구역 배치."""
import copy

from dashboard.data import ROOM_LAYOUT
from dashboard.replay3d import equipment_payload, load_layout, replay3d_html, site_payload

UNITS = ["P1", "P2", "WASH1", "UV1"]
ROOMS = list(ROOM_LAYOUT)


def test_layout_types_and_estimates():
    lay = load_layout()
    t = lay["equipment_types"]
    assert t["sl600"]["outer_mm"] == {"W": 1250, "D": 1335, "H": 2000} and not t["sl600"]["estimated"]
    assert t["sl1600"]["estimated"] and t["sl2300"]["estimated"]
    assert t["sl1600"]["build_mm"] == {"W": 1550, "D": 800, "H": 550}
    assert t["sl2300"]["build_mm"] == {"W": 2300, "D": 850, "H": 1000}
    assert "estimate" in lay["note"]


def test_sim_units_linked_and_rest_not_in_model():
    eq = equipment_payload(load_layout(), UNITS)
    linked = {e["simUnit"]: e for e in eq["items"] if e["unit"] >= 0}
    assert set(linked) == set(UNITS)
    assert linked["P1"]["type"] == linked["P2"]["type"] == "sl600"
    assert linked["WASH1"]["type"] == "washer" and linked["UV1"]["type"] == "uv_curer"
    assert linked["P1"]["unit"] == 0 and linked["P2"]["unit"] == 1
    assert any(e["type"] == "sl2300" and e["unit"] < 0 for e in eq["items"])
    # SLA: 큰 장비(SL-2300·SL-1600)는 뒤쪽 열, SL-600 은 앞쪽 열 (통로에서 더 가까움)
    front = max(e["z"] for e in eq["items"] if e["type"] == "sl600")
    back = min(e["z"] for e in eq["items"] if e["type"] in ("sl1600", "sl2300"))
    assert front < back


def test_sim_unit_can_be_changed_and_missing_unit_is_flagged():
    lay = copy.deepcopy(load_layout())
    for m in lay["machines"]:
        if "sim_unit" in m and m["type"].startswith("sl"):
            m["sim_unit"] = {"SLA-03": "P1", "SLA-01": "P9"}.get(m["id"])
    eq = equipment_payload(lay, UNITS)
    by_id = {e["id"]: e for e in eq["items"]}
    assert by_id["SLA-03"]["simUnit"] == "P1"
    assert by_id["SLA-01"]["unit"] == -1 and by_id["SLA-01"]["missing"] == "P9"
    auto = [e for e in eq["items"] if e["simUnit"] == "P2"]          # P2 는 지정이 없어 빈 SL-600 에 자동 연결
    assert len(auto) == 1 and auto[0]["auto"] and auto[0]["type"] == "sl600"


def test_site_zones_follow_factory_picture():
    site = site_payload(load_layout(), ROOMS)
    names = {p["name"] for p in site["platforms"]}
    assert {"3D Printing Center", "Post-Processing", "Quality Control", "Delivery", "3D Design", "MES"} <= names
    geo = dict(zip(ROOMS, site["geo"]))
    corridor = geo["Corridor"]["box"]
    # 모든 작업 방은 통로에 문이 있고, 작업 위치가 방 안에 있음
    for r, g in geo.items():
        if r == "Corridor":
            continue
        x0, z0, x1, z1 = g["box"]
        assert corridor[0] <= g["doorX"] <= corridor[2], r
        assert x0 <= g["work"][0] <= x1 and z0 <= g["work"][1] <= z1, r
    # 프린터실은 통로 한쪽(위), 후공정·세척·UV·검사·포장은 반대쪽
    assert geo["Print Room"]["side"] == 1
    assert all(geo[r]["side"] == -1 for r in ("Post-processing Room", "Wash Room", "UV Room", "Inspection Room", "Packing Room"))


def test_html_has_procedural_models():
    states = [{"label": "Day 1 09:00 (월)", "t": 0.0, "wip": 0, "completed": 0, "late": 0, "resin_L": 0.0,
               "machines": {u: {"state": "Running", "room": "Print Room"} for u in ("P1", "P2")},
               "workers": {}, "queues": {}, "virtual": {}, "jobs": {"P1": "B00001 (27 orders)"},
               "rooms": {r: {"waiting": 0, "processing": 0, "by_process": {}, "ids": [], "shelf": 0} for r in ROOMS}}]
    html = replay3d_html(states)
    for fn in ("function makeSL600", "function makeSL1600", "function makeSL2300", "function makeCabinet", "B00001 (27 orders)"):
        assert fn in html
    plain = replay3d_html(states, layout=None)                       # layout 없으면 예전 방 배치 그대로
    assert '"equip":null' in plain and '"site":null' in plain


def test_sla_models_carry_site_photo_textures():
    """layout.json 'texture' (사진 + crop) -> payload types 에 JPEG data URI, 화면 코드에 사진 입히는 부분이 있음."""
    types = equipment_payload(load_layout(), ["P1", "P2"])["types"]
    for k in ("sl600", "sl1600", "sl2300"):
        assert types[k]["tex"].startswith("data:image/jpeg;base64,"), k
    assert types["washer"]["tex"] is None                          # 사진 없는 장비는 도형만
    states = [{"label": "Day 1 09:00 (월)", "t": 0.0, "wip": 0, "completed": 0, "late": 0, "resin_L": 0.0,
               "machines": {u: {"state": "Idle", "room": "Print Room"} for u in ("P1", "P2")},
               "workers": {}, "queues": {}, "virtual": {}, "jobs": {},
               "rooms": {r: {"waiting": 0, "processing": 0, "by_process": {}, "ids": [], "shelf": 0} for r in ROOMS}}]
    html = replay3d_html(states)
    assert "function drawTex" in html and "photo(par," in html and "hasTex()" in html
