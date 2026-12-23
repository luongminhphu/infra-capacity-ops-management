"""DD: paste a serial / an Excel row to fill the device form (dc_lookup.py + POST /api/assets/dc/lookup)."""
import datetime as dt
import json

import pytest

from app import dc_assets, dc_lookup
from app.correlation.models import SerialAlias, SerialIndex
from app.database import SessionLocal
from app.models import DcAsset
from app.routers.home import _clean_prefs
from app.spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor

from test_spend_opex import admin, app_, editor  # noqa: F401  (fixtures)

URL = "/api/assets/dc/lookup"
NOW = dt.datetime(2026, 12, 24, 3, 0)
TODAY = dt.date(2026, 12, 24)
HEAD = "ID\tBRAND\tMODEL\tSN\tASSET TAG\tACQUISITION DATE\tEnv"


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()

    def wipe():
        s.rollback()
        mine = s.query(OpexItem).filter(OpexItem.code.like("OPX-DD-%"))
        s.query(OpexAsset).filter(OpexAsset.opex_id.in_(mine.with_entities(OpexItem.id).scalar_subquery())).delete(synchronize_session=False)
        mine.delete(synchronize_session=False)
        s.query(SpendVendor).filter(SpendVendor.name.like("DD %")).delete(synchronize_session=False)
        for m in (DcAsset, SerialIndex, SerialAlias):
            s.query(m).delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def seen(db, sn, family, ref, label, model=None, age_h=1, scope="device", **attrs):
    at = NOW - dt.timedelta(hours=age_h)
    db.add(SerialIndex(serial_key=sn, scope=scope, family=family, source_key="s1", ref_type=ref, ref_id=f"s1:{label}" if ref != "zbx_device" else label,
                       label="core-sw" if ref == "zbx_device" else label, model=model, attrs=json.dumps(attrs), first_seen=at, last_seen=at))
    db.flush()


def server(db, sn="7XK2P13"):
    seen(db, sn, "hardware", "ome_device", "idrac-01", "PowerEdge R750", shipDate="2024-03-15")
    seen(db, sn, "virtualization", "host", "ESX-01.corp.local", "PowerEdge R750", vendor="Dell Inc.")
    seen(db, sn, "ipam", "ipam_host", "esx-01-mgmt", ip="10.1.1.5")


def look(db, text, columns=None, spend=True):
    return dc_lookup.lookup(db, text, columns, spend, TODAY, NOW)


def opex(db, sn, code="OPX-DD-1"):
    v = SpendVendor(name="DD Vendor", name_norm="dd vendor", active=True)
    db.add(v)
    db.flush()
    cat = db.query(SpendCategory).filter(SpendCategory.grp == "hw_warranty").first()
    o = OpexItem(code=code, title="Bảo hành máy chủ", category_id=cat.id, vendor_id=v.id, fiscal_year=2026, start_date=dt.date(2026, 1, 1),
                 end_date=dt.date(2027, 12, 31), status="active", billing_cycle="yearly", amount_net=1, amount_gross=1, owner_name="t", owner_email="t@x.vn", created_by="t", updated_by="t")
    db.add(o)
    db.flush()
    db.add(OpexAsset(opex_id=o.id, serial=sn))
    db.flush()
    return v.id


def test_serial_known_everywhere(db):
    server(db)
    vid = opex(db, "7xk2p13")
    r = look(db, " 7xk2p13 \r\n")
    assert r["values"] == {"serial": "7xk2p13", "category": "server", "brand": "Dell", "model": "PowerEdge R750", "acquiredOn": "2024-03-15",
                           "deviceId": "ESX-01", "vendorId": vid, "kind": "SR"}
    assert (r["from"]["model"], r["from"]["deviceId"], r["from"]["vendorId"]) == ("Dell OME", "Ảo hoá", "Opex")
    assert r["others"] == []
    assert [s["source"] for s in r["seen"]] == ["Dell OME", "Ảo hoá", "IPAM", "Opex"] and not db.new and not db.dirty


def test_no_spend_right_hides_opex(db):
    server(db)
    opex(db, "7XK2P13")
    seen(db, "7XK2P13", "finance", "opex_asset", "OPX-DD-1", age_h=99, title="mật")
    r = look(db, "7XK2P13", spend=False)
    assert "vendorId" not in r["values"] and "OPX" not in json.dumps(r) and "mật" not in json.dumps(r, ensure_ascii=False)


def test_old_reading_is_listed_not_used(db):
    seen(db, "7XK2P13", "hardware", "ome_device", "srv", "PowerEdge R750", age_h=25)
    r = look(db, "7XK2P13")
    assert r["values"] == {"serial": "7XK2P13"} and r["seen"][0]["fresh"] is False
    assert any("24 giờ" in n for n in r["notes"])


def test_conflict_stack_component_and_alias(db):
    seen(db, "FOC111", "monitoring", "zbx_device", "z1:7:1", "C9300", vendor="Cisco", stack=True)
    r = look(db, "FOC111")
    assert r["values"]["brand"] == "Cisco" and "model" not in r["values"] and "deviceId" not in r["values"]
    seen(db, "DISK99", "hardware", "ome_disk", "Ổ 1", "SSD", scope="component")
    r = look(db, "DISK99")
    assert r["values"] == {"serial": "DISK99"} and any("linh kiện" in n for n in r["notes"])
    server(db)
    db.add(SerialAlias(alias_key="BLOCK77", canonical_key="7XK2P13", reason="x"))
    db.flush()
    assert look(db, "BLOCK77")["values"]["model"] == "PowerEdge R750"
    # two OME devices with one tag: not known which one
    seen(db, "7XK2P13", "hardware", "ome_device", "other", "PowerEdge R640")
    assert look(db, "7XK2P13")["from"]["model"] == "Ảo hoá"


def test_serial_already_in_ledger_reads_the_ledger_itself(db):
    server(db)
    a = DcAsset(asset_key="tag:X1", category="server", device_id="old-01", serial="7xk2p13", serial_key="7XK2P13", removed=True)
    db.add(a)
    db.flush()
    r = look(db, "7XK2P13")
    assert r["holder"] == {"id": a.id, "name": "old-01", "removed": True} and r["values"] == {}


def test_row_with_header(db):
    server(db)
    r = look(db, f"{HEAD}\nesx-new\t\tR750xs\t7XK2P13\tHSC-1\t15/03/2023\tPROD")
    assert r["values"] == {"deviceId": "esx-new", "model": "R750xs", "serial": "7XK2P13", "assetTag": "HSC-1", "acquiredOn": "2023-03-15", "env": "PROD",
                           "category": "server", "brand": "Dell", "kind": "SR"}      # no group column: the sources name it, not "Khác"
    assert {"field": "acquiredOn", "value": "2024-03-15", "source": "Dell OME"} in r["others"]
    assert r["columns"] == ["deviceId", "brand", "model", "serial", "assetTag", "acquired", "env"]


def test_header_of_icos_own_list(db):
    head = ["STT", "Mã tài sản", "Thiết bị", "Nhóm", "Loại thiết bị", "Hãng", "Model", "Serial", "Số lượng", "Chức năng", "Môi trường", "Site", "Vị trí",
            "Tủ rack", "Đưa vào dùng", "Tuổi (năm)"]
    row = ["1", "HSC-1", "sw-01", "Mạng", "Switch", "Cisco", "C9300", "FOC333", "1", "", "PROD", "DC", "Tầng 5", "R1", "01/02/2022", "4,9"]
    v = look(db, "\t".join(head) + "\n" + "\t".join(row))["values"]
    assert v == {"assetTag": "HSC-1", "deviceId": "sw-01", "category": "network", "kind": "SW", "brand": "Cisco", "model": "C9300", "serial": "FOC333", "qty": 1,
                 "env": "PROD", "location": "Tầng 5", "acquiredOn": "2022-02-01"}


def test_one_type_column_gives_the_group(db):
    for cell, want in (("Switch", ("network", "SW")), ("Lưu trữ", ("storage", "ST"))):
        v = look(db, f"Thiết bị\tLoại thiết bị\tSN\nx\t{cell}\tSNNEW01")["values"]
        assert (v["category"], v["kind"]) == want, cell


def test_file_import_headers_are_unchanged():
    """The extra headers are for a pasted row only: in a file they would rename / regroup / move known devices."""
    for head in (["Thiết bị", "Hostname", "SN", "Model"], ["Nhóm", "Hostname", "SN", "Model"]):
        assert dc_assets._header([head])[1] == {"deviceId": 1, "serial": 2, "model": 3}
    assert dc_assets._header([["Site", "Hostname", "SN", "Location"]])[1]["location"] == 0


def test_remembered_columns(db):
    cols = look(db, f"{HEAD}\nx\t\t\tSNNEW01\t\t\t")["columns"]
    server(db)
    r = look(db, "esx-new\tHPE\tDL380\t7XK2P13\tHSC-1\t15/03/2023\tPROD", cols)
    assert r["readBy"] == "remembered" and r["values"]["env"] == "PROD"
    assert r["values"]["model"] == "PowerEdge R750" and {"field": "model", "value": "DL380", "source": "Nội dung dán"} in r["others"]   # a source wins
    # a bare serial stays a serial
    assert look(db, "7XK2P13", cols)["readBy"] == "serial"
    # another table: serial in another column, unreadable date, more columns → the serial only
    for text in ("7XK2P13\tHPE\tDL380\tABC1234\t\t\t", "e\tHPE\tDL380\t7XK2P13\t\tPROD\tx", "e\tHPE\tDL380\t7XK2P13\t\t\tx\ty"):
        r = look(db, text, cols)
        assert r["readBy"] == "serial" and r["values"]["serial"] == "7XK2P13" and "env" not in r["values"], text


@pytest.mark.parametrize("text,msg", [
    ("", "Dán một serial"), (HEAD, "thiếu dòng thiết bị"), (f"{HEAD}\na\t\t\tS111\t\t\t\nb\t\t\tS222\t\t\t", "Có 2 dòng"),
    ("abc\tdef", "thứ tự cột"), ("9.52248E+11", "Text"), ("N/A", "không hợp lệ"), ("x" * 20001, "quá dài"), (None, "quá dài")])
def test_refused(db, text, msg):
    with pytest.raises(dc_assets.ImportError_, match=msg):
        look(db, text)


def test_quotes_and_bad_cells(db):
    v = look(db, f'{HEAD}\n"tên\nhai dòng"\t\t\tSNQ001\t\t31/31/2023\t')
    assert v["values"]["deviceId"] == "tên hai dòng" and "acquiredOn" not in v["values"] and "31/31/2023" in v["notes"][0]
    assert look(db, f'{HEAD}\ncore\t\t24" rack\tSNQ001\t\t\t')["values"]["model"] == '24" rack'
    v = look(db, f"{HEAD}\ncore\t\t\tN/A\tHSC-9\t\t")
    assert "serial" not in v["values"] and v["values"]["assetTag"] == "HSC-9"


def test_api_admin_only_and_pref(app_, admin, db):  # noqa: F811
    server(db)
    for s in db.query(SerialIndex):
        s.first_seen = s.last_seen = dt.datetime.utcnow()
    db.commit()
    r = admin.post(URL, json={"text": "7XK2P13"})
    assert r.status_code == 200 and r.json()["values"]["model"] == "PowerEdge R750"
    assert admin.post(URL, json={"text": "a\tb"}).status_code == 400 and admin.post(URL, json={}).status_code == 400
    assert _clean_prefs({"dcPasteCols": '["serial", "<x>", 3, "model"]'})["dcPasteCols"] == '["serial", "", "", "model"]'
    assert _clean_prefs({"dcPasteCols": ""})["dcPasteCols"] == ""


def test_api_refuses_non_admin(editor):  # noqa: F811
    assert editor.post(URL, json={"text": "7XK2P13"}).status_code == 403
