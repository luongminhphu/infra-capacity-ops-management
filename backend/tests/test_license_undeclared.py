"""UI10-5 (D6): an undeclared licence reads "Chưa khai", never "0 owned"; saving the same result twice keeps one snapshot."""
import io

from openpyxl import load_workbook

from app.excel_asset_summary import build_xlsx
from app.licensing.summary import undeclared
from app.routers.licensing import _same_scope
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)


def test_undeclared_is_nothing_entered_and_nothing_compared():
    assert undeclared({"entitled": 0, "shortfall": None})
    assert not undeclared({"entitled": 0, "shortfall": 64})      # declared zero against a demand: a real shortage
    assert not undeclared({"entitled": 96, "shortfall": None})
    assert not undeclared({"entitled": None, "shortfall": None})  # a line that is never compared


def test_asset_summary_excel_says_not_declared(app_, admin):  # noqa: F811
    d = admin.get("/api/licensing/summary").json()
    d["licenses"] = [{**d["licenses"][0], "entitled": 0, "shortfall": None}]
    ws = load_workbook(io.BytesIO(build_xlsx(d))).worksheets[0]
    values = [c for row in ws.iter_rows(values_only=True) for c in row]
    assert "Chưa khai" in values


def test_same_snapshot_twice_is_not_stored_twice(app_, admin):  # noqa: F811
    before = len(admin.get("/api/licensing/assessments").json())
    first = admin.post("/api/licensing/assessments", json={"vcenter": "all"}).json()
    again = admin.post("/api/licensing/assessments", json={"vcenter": "all"}).json()
    assert again["id"] == first["id"] and again["unchanged"] is True
    assert len(admin.get("/api/licensing/assessments").json()) == before + 1
    named = admin.post("/api/licensing/assessments", json={"vcenter": "all", "title": "Quý 4"}).json()
    assert named["id"] != first["id"]
    # the title-less result now equals an older snapshot, not the newest one: another scope or a note is stored as well
    noted = admin.post("/api/licensing/assessments", json={"vcenter": "all", "note": "Trước đấu thầu"}).json()
    assert noted["id"] != named["id"] and "unchanged" not in noted
    scoped = admin.post("/api/licensing/assessments", json={"vcenter": "vc-khong-co"}).json()
    again = admin.post("/api/licensing/assessments", json={"vcenter": "all"}).json()
    assert again["id"] > scoped["id"] and "unchanged" not in again      # A → B → A keeps the third one


def test_scope_compare_ignores_the_sync_run_only():
    a = {"vcenterKeys": ["vc1"], "clusters": [], "runs": [{"finishedAt": "2026-12-25T01:00:00Z"}]}
    assert _same_scope(a, {**a, "runs": [{"finishedAt": "2026-12-25T02:00:00Z"}]})
    assert not _same_scope(a, {**a, "clusters": ["PROD"]})
