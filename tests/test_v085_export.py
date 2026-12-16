# -*- coding: utf-8 -*-
"""[v0.8.5] 결과 내보내기: 한 실행의 표 묶음 -> Excel(.xlsx) · CSV 묶음(.zip)."""
import io
import zipfile

import pandas as pd
import pytest

from dashboard import data, mes_data as M


@pytest.fixture(scope="module")
def run():
    res = M.run_ext("Normal", 2, 42, "FCFS", ())
    return res, data.summarize(res)


def test_export_tables_match_the_run(run):
    res, s = run
    t = M.export_tables(res, s, [("Scenario", "Normal")], run_log=pd.DataFrame([{"#": 1}]))
    for sheet in ("Run", "KPIs", "Orders", "Plates", "Resources", "Order stages (h)", "Daily", "Machine states",
                  "Events", "Run log"):
        assert sheet in t, sheet
    assert len(t["Orders"]) == len(res.orders) and len(t["Plates"]) == len(res.batches)
    assert len(t["Events"]) == len(res.log.events) and len(t["Machine states"]) == len(res.machine_phases)
    assert not any(str(c).startswith("_") for df in t.values() for c in df.columns)        # 화면 내부 열 없음
    k = t["KPIs"].set_index("Key")["Value"]
    assert k["on_time_all"] == s["kpis"]["on_time_all"]
    # KPI 에 들어간 주문 = 워밍업 뒤 접수 (화면 · 보고서와 같음)
    assert t["Orders"]["Counted in KPIs"].sum() == sum(o.arrival_time >= M.measure_start(res) for o in res.orders)
    assert t["Events"]["after_warmup"].any() and not t["Events"]["after_warmup"].all()
    assert t["Run"]["Value"].iloc[0] == M.EXPORT_NOTE


def test_excel_and_csv_zip_round_trip(run):
    res, s = run
    t = M.export_tables(res, s, [("Scenario", "Normal")])
    xl = M.to_excel(t)
    back = pd.read_excel(io.BytesIO(xl), sheet_name=None)
    assert list(back) == list(t) and len(back["Events"]) == len(t["Events"])
    z = zipfile.ZipFile(io.BytesIO(M.to_csv_zip(t)))
    names = z.namelist()
    assert len(names) == len(t) and names[0] == "01_run.csv"
    raw = z.read([n for n in names if n.endswith("_orders.csv")][0])
    assert raw.startswith(b"\xef\xbb\xbf")                          # UTF-8 BOM: 엑셀에서 바로 열림
    assert len(pd.read_csv(io.BytesIO(raw))) == len(res.orders)


def test_export_buttons_on_screens():
    src = open("dashboard/mes_app.py", encoding="utf-8").read()
    for key in ("def export_buttons", 'export_buttons(params, "kpi_export")', "def _compare_download", "M.to_excel(",
                "M.to_csv_zip(", "def export_settings"):
        assert key in src, key
    assert "openpyxl" in open("requirements.txt", encoding="utf-8").read()
