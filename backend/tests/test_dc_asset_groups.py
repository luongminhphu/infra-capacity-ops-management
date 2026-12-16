"""Nhóm thiết bị tự định nghĩa (dc_assets.categories) + xoá mã cũ."""
import datetime as dt
import io

import pytest
from openpyxl import Workbook

from app import dc_assets
from app.database import SessionLocal
from app.models import AppSetting, DcAsset, DcAssetKind

from test_spend_opex import admin, app_, editor  # noqa: F401  (fixtures)


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()

    def wipe():
        s.rollback()
        for m in (DcAsset, DcAssetKind):
            s.query(m).delete()
        s.query(AppSetting).filter(AppSetting.key.like("dc.asset_category.%")).delete(synchronize_session=False)
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def _file(sheet, rows, tag=False):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(["ID", "BRAND", "MODEL", "SN"] + (["ASSET TAG"] if tag else []))
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _import(db, data):
    p = dc_assets.plan(db, dc_assets.parse(data, None, dc_assets.categories(db)), False)
    dc_assets.apply(db, p, "admin")
    db.commit()
    return p


def test_category_crud_and_validation(db):
    assert [c["code"] for c in dc_assets.categories(db)] == ["server", "storage", "network", "office", "other"]
    dc_assets.save_category(db, "Kho_Le", "Kho lẻ", True)
    db.commit()
    assert dc_assets.category_labels(db)["kho_le"] == "Kho lẻ"
    assert dc_assets.categories(db)[-1] == {"code": "kho_le", "name": "Kho lẻ", "builtin": False}
    for code, name in (("Bad Code", "x"), ("a" * 17, "x"), ("kho_le", "Khác tên"), ("office", "x"), ("passive", "x"), ("k2", "kho LẺ"), ("k2", "Văn phòng"), ("k2", "")):
        with pytest.raises(dc_assets.ImportError_):
            dc_assets.save_category(db, code, name, True)
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_category(db, "nope", "x", False)
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_category(db, "server", "Server", False)
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.delete_category(db, "other")
    dc_assets.save_category(db, "kho_le", "Kho nhỏ", False)
    # device + kind of that group
    dc_assets.save_manual(db, None, {"category": "kho_le", "deviceId": "k1", "serial": "S1"}, "admin")
    dc_assets.save_kind(db, "KL", {"name": "Kệ lẻ", "grp": "KHO", "category": "kho_le"}, "admin", True)
    db.commit()
    with pytest.raises(dc_assets.KindInUse, match="1 thiết bị và 1 loại"):
        dc_assets.delete_category(db, "kho_le")
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_manual(db, None, {"category": "zzz", "deviceId": "k2", "serial": "S2"}, "admin")
    db.query(DcAsset).delete()
    db.query(DcAssetKind).delete()
    dc_assets.delete_category(db, "kho_le")
    db.commit()
    assert "kho_le" not in dc_assets.category_labels(db)


def test_category_of():
    c = dc_assets.category_of
    assert c("Văn phòng") == "office" and c("Server") == "server" and c("x", "Switch văn phòng") == "network"
    assert c("Sheet1") == "other" and c("Sheet1", "OFFICE") == "office"
    cats = dc_assets._builtin_categories() + [{"code": "kho_le", "name": "Kho lẻ", "builtin": False}]
    assert c("Kho lẻ", "", dc_assets.category_map(cats)) == "kho_le" and c("Kho lẻ") == "other"


def test_form_group_change_keeps_key_and_reimport_is_stable(db):
    data = _file("Sheet1", [["pc1", "HP", "Elite", "SN001"]])
    assert len(_import(db, data)["new"]) == 1
    a = db.query(DcAsset).one()
    key, cat = a.asset_key, a.category
    assert cat == "other" and key.startswith("sn:other:")
    dc_assets.save_manual(db, a, {"category": "office", "deviceId": "pc1", "serial": "SN001", "brand": "HP", "model": "Elite"}, "admin")
    db.commit()
    assert db.query(DcAsset).one().asset_key == key
    p = _import(db, data)
    assert len(p["new"]) == 0 and len(p["update"]) == 0 and db.query(DcAsset).count() == 1
    assert db.query(DcAsset).one().category == "office"
    # a file that names another group still finds the device (serial + name) and does not duplicate it
    p = _import(db, _file("Server", [["pc1", "HP", "Elite", "SN001"]]))
    assert len(p["new"]) == 0 and len(p["update"]) == 1 and db.query(DcAsset).one().category == "server"
    # sheet named like the group
    p = _import(db, _file("Văn phòng", [["pc2", "HP", "Elite", "SN002"]]))
    assert db.query(DcAsset).filter(DcAsset.device_id == "pc2").one().category == "office"


def test_clear_prev_tag_then_reimport_keeps_ico_tag(db):
    data = _file("Server", [["svr1", "Dell", "R660", "SN9", "OLD-1"]], tag=True)
    _import(db, data)
    a = db.query(DcAsset).one()
    a.asset_tag, a.asset_tag_prev = "HO-SYS-2026-SR-0SN9", "OLD-1"
    db.commit()
    a.asset_tag_prev = None                  # what the clear-prev-tag route does
    db.commit()
    p = _import(db, data)
    a = db.query(DcAsset).one()
    assert len(p["new"]) == 0 and not p["conflicts"] and a.asset_tag == "HO-SYS-2026-SR-0SN9"


def test_plan_suggestions_custom_group(db):
    dc_assets.save_category(db, "kho_le", "Kho lẻ", True)
    dc_assets.save_manual(db, None, {"category": "kho_le", "deviceId": "k1", "serial": "S1", "acquiredOn": "01/01/2018"}, "admin")
    dc_assets.save_manual(db, None, {"category": "office", "deviceId": "o1", "serial": "S2", "acquiredOn": "01/01/2018"}, "admin")
    db.commit()
    out = dc_assets.plan_suggestions(db, dt.date(2027, 1, 1), dt.date(2027, 12, 31))
    assert len(out) == 2 and all("thiết bị" in o["title"] or "×" in o["title"] or "Thay thế" in o["title"] for o in out)


def test_routes(app_, admin, editor, db):  # noqa: F811
    assert admin.post("/api/assets/dc/categories", json={"code": "kho_le", "name": "Kho lẻ"}).status_code == 200
    assert admin.post("/api/assets/dc/categories", json={"code": "kho_le", "name": "Kho lẻ"}).status_code == 400
    assert admin.put("/api/assets/dc/categories/kho_le", json={"name": "Kho nhỏ"}).json()["name"] == "Kho nhỏ"
    assert admin.put("/api/assets/dc/categories/office", json={"name": "x"}).status_code == 400
    assert admin.delete("/api/assets/dc/categories/other").status_code == 400
    ks = admin.get("/api/assets/dc/kinds").json()
    assert [c["code"] for c in ks["categories"]][-1] == "kho_le"
    assert admin.post("/api/assets/dc", json={"category": "office", "deviceId": "o1", "serial": "S1"}).status_code == 200
    assert admin.post("/api/assets/dc", json={"category": "kho_le", "deviceId": "k1", "serial": "S2"}).status_code == 200
    assert admin.delete("/api/assets/dc/categories/kho_le").status_code == 409
    items = {i["deviceId"]: i for i in admin.get("/api/assets/dc").json()["items"]}
    assert items["o1"]["categoryLabel"] == "Văn phòng" and items["k1"]["categoryLabel"] == "Kho nhỏ"
    # clear previous tags
    a = db.query(DcAsset).filter(DcAsset.device_id == "o1").one()
    a.asset_tag_prev = "OLD"
    db.commit()
    assert admin.post(f"/api/assets/dc/{a.id}/clear-prev-tag").status_code == 200
    assert admin.post(f"/api/assets/dc/{a.id}/clear-prev-tag").status_code == 400
    a.asset_tag_prev = "OLD2"
    db.commit()
    assert admin.post("/api/assets/dc/clear-prev-tags").json() == {"cleared": 1}
    db.expire_all()
    assert db.get(DcAsset, a.id).asset_tag_prev is None
    for method, url, body in (("post", "/api/assets/dc/categories", {"code": "x", "name": "x"}),
                              ("put", "/api/assets/dc/categories/kho_le", {"name": "x"}),
                              ("delete", "/api/assets/dc/categories/kho_le", None),
                              ("post", f"/api/assets/dc/{a.id}/clear-prev-tag", None),
                              ("post", "/api/assets/dc/clear-prev-tags", None)):
        r = getattr(editor, method)(url, **({"json": body} if body is not None else {}))
        assert r.status_code == 403, url


# ---- Gate 2 (F1–F4, F6)
def test_reimport_after_group_change_does_not_mark_other_group_missing(db):
    _import(db, _file("Misc", [["d1", "Dell", "X", "S1"], ["d2", "Dell", "X", "S2"]]))        # other
    _import(db, _file("Văn phòng", [["pc1", "HP", "Y", "P1"], ["pc2", "HP", "Y", "P2"]]))     # office
    a = db.query(DcAsset).filter_by(serial="S1").one()
    dc_assets.save_manual(db, a, {"category": "office", "deviceId": "d1", "serial": "S1"}, "admin")
    db.commit()
    f = _file("Misc", [["d1", "Dell", "X", "S1"], ["d2", "Dell", "X", "S2"]])
    p = dc_assets.plan(db, dc_assets.parse(f, None, dc_assets.categories(db)), True)
    assert p["missing"] == [] and p["new"] == []


def test_cleared_prev_on_sn_device_keeps_ico_tag(db):
    f = _file("Server", [["a", "Dell", "X", "S1", "T1"], ["b", "Dell", "X", "S2", "T1"]], tag=True)    # duplicate tag → sn: keys
    _import(db, f)
    for i, r in enumerate(db.query(DcAsset).order_by(DcAsset.id)):
        r.asset_tag, r.asset_tag_prev = f"ICO-{i}", None       # re-coded, then old code cleared
    db.commit()
    _import(db, f)
    assert [r.asset_tag for r in db.query(DcAsset).order_by(DcAsset.id)] == ["ICO-0", "ICO-1"]


def test_cleared_prev_form_tagged_sn_device_no_duplicate(db):
    _import(db, _file("Server", [["a", "Dell", "X", "SRV0001"]]))
    a = db.query(DcAsset).one()
    dc_assets.save_manual(db, a, {"category": "server", "deviceId": "a", "serial": "SRV0001", "assetTag": "T1"}, "admin")
    dc_assets.save_manual(db, a, {"category": "server", "deviceId": "a", "serial": "SRV0001", "assetTag": "ICO-1"}, "admin")
    a.asset_tag_prev = None
    db.commit()
    p = dc_assets.plan(db, dc_assets.parse(_file("Server", [["a", "Dell", "X", "SRV0001", "T1"]], tag=True), None, dc_assets.categories(db)), True)
    assert len(p["new"]) == 0 and len(p["missing"]) == 0 and not p["conflicts"]


@pytest.mark.parametrize("sheet,cell,want", [("Other", "Switch", "network"), ("Khác", "Firewall", "network"),
                                             ("Server", "SAN switch", "storage"), ("Văn phòng", "", "office"),
                                             ("Misc", "Văn phòng", "office"), ("Văn phòng", "Switch văn phòng", "network")])
def test_category_of_cell_before_sheet(sheet, cell, want):
    assert dc_assets.category_of(sheet, cell) == want


def test_group_name_cannot_take_another_code(db):
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_category(db, "lab", "Server", True)


def test_kind_of_orphan_group_stays_editable(db):
    db.add(DcAssetKind(code="PR", name="Printer", grp="OFF", category="gone", sort=0))
    db.commit()
    k = dc_assets.save_kind(db, "PR", {"name": "Máy in", "grp": "OFF", "category": "gone"}, "admin", False)
    assert k.name == "Máy in" and k.category == "gone"


# ---- Gate 2 vòng 2
def test_kept_ico_tag_is_reported(db):
    _import(db, _file("Server", [["a", "Dell", "X", "SRV0001", "T1"], ["b", "Dell", "X", "SRV0002", "T1"]], tag=True))
    parsed = dc_assets.parse(_file("Server", [["a", "Dell", "X", "SRV0001", "T1"], ["b", "Dell", "X", "SRV0002", "T2"]], tag=True),
                             None, dc_assets.categories(db))
    p = dc_assets.plan(db, parsed, False)
    assert [(k["deviceId"], k["fileTag"], k["tag"]) for k in p["kept"]] == [("b", "T2", "T1")]
    assert any("Giữ mã T1" in e["errors"][0] for e in dc_assets.public_plan(parsed, p)["errors"])


def test_new_kind_without_group_is_rejected(db):
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_kind(db, "PR", {"name": "Máy in", "grp": "OFF"}, "admin", True)


def test_group_code_cannot_equal_another_name(db):
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_category(db, "khac", "Phụ kiện", True)


def test_junk_serial_is_not_matched_by_name(db):
    _import(db, _file("Server", [["sw", "Cisco", "X", "N/A"]]))
    p = dc_assets.plan(db, dc_assets.parse(_file("Mạng", [["sw", "Aruba", "Y", "N/A", "T9"]], tag=True), None, dc_assets.categories(db)), False)
    assert len(p["new"]) == 1
