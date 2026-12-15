"""RD-3: bulk placement from Excel (racks/importer.py): template, preview (no write), commit, identity / rack / face rules."""
import io

import pytest
from openpyxl import Workbook, load_workbook

from app.database import SessionLocal
from app.models import AuditLog, DcAsset
from app.racks import importer
from app.racks.models import DcDeviceType, DcRack, DcSite

from test_racks_api import clean as _clean  # noqa: F401  (fixture)
from test_spend_opex import _login, admin, app_  # noqa: F401,F811  (fixtures)

HEAD = importer.HEAD


@pytest.fixture()
def clean(_clean):
    def wipe():
        db = SessionLocal()
        db.query(DcDeviceType).delete()
        db.commit()
        db.close()
    wipe()
    yield
    wipe()


def _book(rows, sheet="Vị trí", head=HEAD):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(head)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _post(c, path, data, **params):
    return c.post(f"/api/racks/import/{path}", params=params, files={"file": ("v.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


def _line(a=None, name="", serial="", tag="", rack="", u="", h="", face="", w="", site="", model=""):
    return [a, name, serial, tag, model, site, rack, u, h, face, w]


def _mk(name, serial, tag=None, model="PowerEdge R760", qty=1, removed=False, rack=None, u=None, h=None):
    db = SessionLocal()
    a = DcAsset(asset_key=f"t:{name}", category="server", device_id=name, serial=serial, serial_key=serial.upper(), asset_tag=tag, qty=qty,
                removed=removed, model=model, rack_id=rack, u_start=u, u_height=h)
    db.add(a)
    db.commit()
    i = a.id
    db.close()
    return i


def _rack(name, site=None, u=42):
    db = SessionLocal()
    sid = None
    if site:
        s = db.query(DcSite).filter_by(code=site).first() or DcSite(code=site, name=f"Site {site}")
        db.add(s)
        db.flush()
        sid = s.id
    r = DcRack(name=name, u_count=u, site_id=sid)
    db.add(r)
    db.commit()
    i = r.id
    db.close()
    return i


def _asset(i):
    db = SessionLocal()
    a = db.get(DcAsset, i)
    out = (a.rack_id, a.u_start, a.u_height, a.face, a.power_w)
    db.close()
    return out


def _type(model, u=2, face="full"):
    db = SessionLocal()
    db.add(DcDeviceType(model=model, model_key=importer.norm_text(model), u_height=u, face=face))
    db.commit()
    db.close()


def test_template_lists_unplaced_only(app_, admin, clean):  # noqa: F811
    r = _rack("R1")
    a = _mk("svr1", "S1")
    _mk("svr2", "S2", removed=True)
    _mk("svr3", "S3", qty=2)
    _mk("svr4", "S4", rack=r, u=1, h=1)
    _type("poweredge r760", 2, "front")
    assert _login(app_, "viewer1").get("/api/racks/import/template.xlsx").status_code == 403
    wb = load_workbook(io.BytesIO(admin.get("/api/racks/import/template.xlsx").content))
    rows = list(wb["Vị trí"].iter_rows(min_row=2, values_only=True))
    assert [(x[0], x[1], x[8], x[9]) for x in rows] == [(a, "svr1", 2, "Trước")]
    assert "Hướng dẫn" in wb.sheetnames


def test_preview_does_not_write_commit_does(app_, admin, clean):  # noqa: F811
    r = _rack("R1")
    a = _mk("svr1", "S1")
    b = _mk("svr2", "S2")
    _type("PowerEdge R760", 2, "front")
    data = _book([_line(a, rack="R1", u=5, w="450"), _line(None, serial="s2", rack="R1", u=10, h=1, face="Sau")])
    res = _post(admin, "preview", data).json()
    assert res["counts"]["place"] == 2 and _asset(a)[0] is None
    assert _post(admin, "commit", data).json()["counts"]["place"] == 2
    assert _asset(a) == (r, 5, 2, "front", 450)          # Cao + Mặt from the template
    assert _asset(b) == (r, 10, 1, "rear", None)
    db = SessionLocal()
    assert db.query(AuditLog).filter_by(action="racks.import").count() == 1
    db.close()
    assert _login(app_, "viewer1").post("/api/racks/import/commit", files={"file": ("v.xlsx", data)}).status_code == 403


def _one(admin, rows, **params):
    res = _post(admin, "preview", _book(rows), **params).json()
    return res["rows"], res["counts"]


def test_identity_rules(app_, admin, clean):  # noqa: F811
    _rack("R1")
    a = _mk("svr1", "S1", tag="T1")
    b = _mk("svr2", "S2")
    rows, c = _one(admin, [
        _line(name="nope", rack="R1", u=1, h=1),                               # not found
        _line(9999, serial="S2", rack="R1", u=2, h=1),                         # wrong ICO id does not fall to serial
        _line(a, serial="S2", rack="R1", u=3, h=1),                            # code and serial point to different devices
        _line(None, name="svr1", rack="R1", u=4, h=1),                         # svr1 twice ...
        _line(None, tag="t1", rack="R1", u=6, h=1),                            # ... both rows fail
        _line(b, rack="R1", u=8, h=1),                                         # fine
        _line(None, rack="R1", u=9, h=1),                                      # no identity
    ])
    assert [r["status"] for r in rows] == ["error"] * 5 + ["place", "error"]
    assert "Không tìm thấy" in rows[0]["reason"] and "Mã ICO" in rows[1]["reason"] and "cùng một thiết bị" in rows[2]["reason"]
    assert "nhiều dòng" in rows[3]["reason"] and c["error"] == 6 and c["place"] == 1


def test_rack_face_height_errors(app_, admin, clean):  # noqa: F811
    _rack("R1", "DC", 10)
    _rack("R1", "DR")
    _rack("R2", "DC", 10)
    for i in range(1, 6):
        _mk(f"s{i}", f"S{i}", model="Odd")
    rows, _ = _one(admin, [
        _line(name="s1", rack="R1", u=1, h=1),                   # R1 in two sites, Site empty
        _line(name="s2", rack="Nope", u=1, h=1),
        _line(name="s3", rack="R2", u=10, h=2, site="DC"),       # over the rack end
        _line(name="s4", rack="R2", u=1),                        # no height, no template
        _line(name="s5", rack="R1", site="DR", u=1, h=1, face="xyz"),
    ])
    assert [r["status"] for r in rows] == ["error"] * 5
    assert "nhiều site" in rows[0]["reason"] and "Không có tủ" in rows[1]["reason"] and "vượt" in rows[2]["reason"]
    assert "Thiếu Cao" in rows[3]["reason"] and "Mặt" in rows[4]["reason"]
    rows, _ = _one(admin, [_line(name="s1", rack="R1", site="DR", u=1, h=1)])
    assert rows[0]["status"] == "place"


def test_overlap_warns_on_later_row(app_, admin, clean):  # noqa: F811
    _rack("R1")
    _mk("s1", "S1")
    _mk("s2", "S2")
    rows, c = _one(admin, [_line(name="s1", rack="R1", u=1, h=2), _line(name="s2", rack="R1", u=2, h=2)])
    assert not rows[0]["warnings"] and rows[1]["warnings"] and c["warn"] == 1


def test_move_needs_flag_and_same_is_noop(app_, admin, clean):  # noqa: F811
    r1, r2 = _rack("R1"), _rack("R2")
    a = _mk("s1", "S1", rack=r1, u=1, h=2)
    b = _mk("s2", "S2", rack=r1, u=5, h=1)
    data = _book([_line(a, rack="R2", u=3), _line(b, rack="R1", u=5)])
    res = _post(admin, "commit", data).json()
    assert res["counts"]["skipped"] == 1 and res["counts"]["same"] == 1 and res["counts"]["move"] == 0
    assert _asset(a) == (r1, 1, 2, None, None)
    res = _post(admin, "commit", data, allowMove="true").json()
    assert res["counts"]["move"] == 1 and res["rows"][0]["fromText"] == "R1 U1–2"
    assert _asset(a) == (r2, 3, 2, None, None)      # height kept from the placed device


def test_bad_files(app_, admin, clean):  # noqa: F811
    assert _post(admin, "preview", b"not an xlsx").status_code == 415
    assert _post(admin, "preview", _book([], sheet="Khác")).status_code == 422
    assert _post(admin, "preview", _book([], head=["Tên"])).status_code == 422
    _rack("R1")
    assert _post(admin, "preview", _book([_line(name="x", rack="R1", u=1, h=1)] * 501)).status_code == 422
