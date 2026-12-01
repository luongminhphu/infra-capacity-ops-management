"""ITSM learning foundation (L-01): grid(), header detection without the dictionary, unknown labels with data, label map by template."""
import hashlib
import json

import pytest

from app.database import SessionLocal
from app.itsm import process
from app.itsm.models import ItsmLabelMap, ItsmRequest, ItsmRequestLine
from app.itsm.parse import grid, parse_html
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)

TWO_TIER = """<table><tr><th colspan="2">Cấu hình</th><th rowspan="2">Tên VM</th></tr><tr><th>vCPU</th><th>RAM (TB)</th></tr>
<tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>"""
ALL_UNKNOWN = """<table><tr><th>Máy</th><th>Xử lý</th><th>Nhớ</th><th>Lưu trữ</th></tr><tr><td>a</td><td>4</td><td>32</td><td>32</td></tr></table>"""
UNKNOWN_DATA = """<table><tr><th>Tên VM</th><th>vCPU</th><th>RAM</th><th>Dung tích</th></tr><tr><td>b-01</td><td>4</td><td>8</td><td>100</td></tr></table>"""
ODD = """<table><tr><th>Máy chủ ảo</th><th>Số nhân</th><th>RAM</th></tr><tr><td>x-01</td><td>4</td><td>16</td></tr></table>"""


def test_grid_two_tier_header_with_units():
    [t] = grid("<table><tr><th>Nhóm</th><th>Nhóm</th><th>Tên VM</th></tr>"
               "<tr><th>vCPU</th><th>RAM (TB)</th><th>Tên VM</th></tr><tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>")
    assert t["orientation"] == "horizontal"
    assert t["head"] == ["vCPU", "RAM (TB)", "Tên VM"] and t["group"] == ["Nhóm", "Nhóm", ""]
    assert t["units"] == [None, "TB", None] and t["fields"] == ["vcpu", "ram_gb", "vm_name"]
    assert t["rows"] == [["4", "0,5", "a-01"]]
    assert parse_html("<table><tr><th>Nhóm</th><th>Nhóm</th><th>Tên VM</th></tr><tr><th>vCPU</th><th>RAM (TB)</th><th>Tên VM</th></tr>"
                      "<tr><td>4</td><td>0,5</td><td>a-01</td></tr></table>")["lines"][0]["ram_gb"] == 512


def test_grid_orientations():
    [v] = grid("<table><tr><td>vCPU</td><td>8</td></tr><tr><td>RAM</td><td>32</td></tr></table>")
    assert v["orientation"] == "vertical" and v["head"] == [] and v["fields"] == ["vcpu", "ram_gb"]
    [a] = grid("<table><tr><th>Thông số</th><th>As-is</th><th>To-be</th></tr><tr><td>vCPU</td><td>8</td><td>16</td></tr></table>")
    assert a["orientation"] == "asis" and a["fields"] == ["vcpu"] and a["rows"] == [["vCPU", "8", "16"]]


def test_header_of_unknown_labels_is_found_without_the_dictionary():
    [t] = grid(ALL_UNKNOWN)
    assert t["orientation"] == "horizontal" and t["head"] == ["Máy", "Xử lý", "Nhớ", "Lưu trữ"] and t["fields"] == [None] * 4
    r = parse_html(ALL_UNKNOWN)
    assert r["unknownLabels"] == ["Máy", "Xử lý", "Nhớ", "Lưu trữ"] and r["lines"] == [] and r["unknownData"] is True


def test_unknown_label_with_data_caps_confidence():
    r = parse_html(UNKNOWN_DATA)
    assert r["unknownLabels"] == ["Dung tích"] and r["unknownData"] is True
    assert r["lines"][0]["vcpu"] == 4 and r["confidence"] == 0.69       # would be 0.8 (vCPU + RAM, no disk column) without the cap
    assert parse_html(UNKNOWN_DATA, {"dung tich": "disk_gb"})["confidence"] == 1.0
    ok = parse_html("<table><tr><th>Tên VM</th><th>vCPU</th><th>RAM</th><th>Ghi chú</th></tr><tr><td>c</td><td>4</td><td>8</td><td>tạm</td></tr></table>")
    assert ok["unknownData"] is False


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()
    for m in (ItsmRequestLine, ItsmRequest, ItsmLabelMap):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (ItsmRequestLine, ItsmRequest, ItsmLabelMap):
        s.query(m).delete()
    s.commit()
    s.close()


def _req(db, n, body, template="T1"):
    r = ItsmRequest(source_key="sdp-t", req_id=str(n), template=template, subject=f"Y {n}", description=body)
    db.add(r)
    db.commit()
    return r


def test_labels_template_beats_global_and_proposed_is_not_applied(db):
    db.add_all([ItsmLabelMap(label_norm="so nhan", field="vcpu"),                                    # global (defaults: approved / manual / '')
                ItsmLabelMap(label_norm="so nhan", field="ram_gb", template="T1"),                   # same label, other template: allowed
                ItsmLabelMap(label_norm="may chu ao", field="vm_name", template="T1", status="proposed", source="learned", evidence=3)])
    db.commit()
    assert process.labels(db, "T1") == {"so nhan": "ram_gb"}
    assert process.labels(db, "T2") == {"so nhan": "vcpu"} and process.labels(db) == {"so nhan": "vcpu"}
    r = _req(db, 1, ODD, "T2")
    process.process(db, allow_ai=False)
    db.expire_all()
    assert r.parse_status == "parsed"                                          # vCPU + RAM read (0.8); proposed "Máy chủ ảo" not applied
    assert json.loads(r.unknown_labels) == ["Máy chủ ảo"]
    assert db.query(ItsmRequestLine).filter_by(request_id=r.id).one().vcpu == 4        # global "so nhan" → vcpu for T2


def test_review_stores_hash_and_api_labels_audit(db, admin):
    r = _req(db, 2, ODD)
    process.process(db, allow_ai=False)
    admin.post(f"/api/itsm/requests/{r.id}/review", json={"action": "approve", "lines": [{"vm_name": "x-01", "vcpu": 4, "ram_gb": 16}]})
    db.expire_all()
    assert db.get(ItsmRequest, r.id).reviewed_hash == hashlib.sha256(ODD.encode()).hexdigest()
    out = admin.post("/api/itsm/labels", json={"label": "Số nhân", "field": "vcpu", "template": "T1"}).json()
    assert out["template"] == "T1" and out["label"] == "so nhan"
    assert admin.post("/api/itsm/labels", json={"label": "Số nhân", "field": "ram_gb"}).status_code == 200      # global, same label
    ids = [x["id"] for x in admin.get("/api/itsm/labels").json()["custom"]]
    assert len(ids) == 2 and admin.delete(f"/api/itsm/labels/{ids[0]}").json()["ok"]
    from app.models import AuditLog
    acts = [a.action for a in db.query(AuditLog).filter(AuditLog.action.like("itsm.label.%"))]
    assert sorted(acts) == ["itsm.label.add", "itsm.label.add", "itsm.label.delete"]
