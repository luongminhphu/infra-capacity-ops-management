"""PDF / Excel "Bảo vệ endpoint": the agent <-> VM match column and sheet come from the same report dict as the page."""
import io

from openpyxl import load_workbook

from app.excel_endpoint import build_xlsx
from app.report_endpoint import match_text, render_html

K = {"endpoints": 2, "vmsProtected": 1, "vmsMissing": 0, "coveragePct": 100.0, "unhealthy": 1, "tamperOff": 0, "stale": 0,
     "alerts7d": 0, "alertsHigh": 0, "alertsActive": 0, "vmsServers": 1}


def _ep(eid, vm, state, by, why, conf, pinned=None, cands=()):
    return {"endpointId": eid, "hostname": eid, "type": "server", "os": "Windows", "health": "bad", "level": "bad", "tamper": True,
            "agentVersion": "1", "lastSeenAt": "2026-11-30T01:00:00Z", "stale": False, "vm": vm, "sourceKey": "s1",
            "match": {"state": state, "reason": why, "matchedBy": by, "confidence": conf, "candidates": list(cands), "pinnedBy": pinned}}


D = {"kpi": K, "alerts": [], "missing": [], "ownerScope": None, "endpoints": [
    _ep("app01", {"id": 1, "name": "app01", "ip": "10.0.0.1"}, "matched", ["mac", "hostname"], "", "medium"),
    _ep("db02", {"id": 2, "name": "db02", "ip": "10.0.0.2"}, "pinned", ["pin"], "Ghép tay", "high", pinned="admin"),
    _ep("web03", None, "ambiguous", [], "2 VM cùng điểm", None, cands=[{"name": "web03a", "ip": "10.0.0.3", "score": 70}])]}


def test_match_text():
    assert match_text(D["endpoints"][0]["match"]) == "Đã ghép — MAC · tên máy"
    assert match_text(D["endpoints"][1]["match"]) == "Ghép tay — bởi admin"
    assert match_text(D["endpoints"][2]["match"]) == "Nhiều ứng viên — 2 VM cùng điểm"


def test_pdf_and_excel_have_match():
    assert "Ghép VM" in render_html(D, "t") and "Ghép tay — bởi admin" in render_html(D, "t")
    wb = load_workbook(io.BytesIO(build_xlsx(D)))
    ws = wb["Đối soát agent ↔ VM"]
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    hdr = next(i for i, r in enumerate(rows) if r[0] == "Endpoint")
    assert rows[hdr + 1][2:7] == ["Đã ghép", "app01", "10.0.0.1", "MAC · tên máy", "Vừa"]
    assert rows[hdr + 3][7] == "web03a (10.0.0.3) · 70" and rows[hdr + 2][8] == "ghép tay bởi admin"
    assert "Ghép VM" in [c.value for r in wb["Agent"].iter_rows() for c in r]


def test_pdf_marks_blocked_alert():
    d = {**D, "alerts": [{"at": "2026-11-30T01:00:00Z", "level": "warn", "blocked": True, "vm": None, "hostname": "h1",
                          "description": "Mã độc X", "type": "t"}]}
    assert "(đã chặn)" in render_html(d, "t")
