"""Loại thiết bị + quy tắc mã tài sản (dc_assets.py): template render, kind match, bulk re-code, import identity."""
import datetime as dt

import pytest

from app import dc_assets
from app.database import SessionLocal
from app.models import DcAsset, DcAssetKind
from app.racks.models import DcRack, DcSite

from test_dc_assets import _book
from test_spend_opex import app_  # noqa: F401,F811  (fixture used by `db`)

TPL = dc_assets.DEFAULT_TEMPLATE


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()

    def wipe():
        s.rollback()
        for m in (DcAsset, DcRack, DcSite, DcAssetKind):
            s.query(m).delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def _facts(**kw):
    return {"site": "HO", "group": "NET", "type": "SW", "year": 2026, "now": 2026, "serial": "FOC1148Y03C", **kw}


def test_render_and_validate():
    assert dc_assets.render(TPL, _facts()) == ("HO-NET-2026-SW-Y03C", [])
    assert dc_assets.render(TPL, _facts(year=None, now=2027))[0] == "HO-NET-2027-SW-Y03C"
    assert dc_assets.render(TPL, _facts(serial="AB1")) == (None, ["SN"])
    assert dc_assets.render(TPL, _facts(serial="TOBEFILLEDBYOEM")) == (None, ["SN"])          # junk serial
    assert dc_assets.render(TPL, _facts(type=None, group=None)) == (None, ["loại thiết bị"])
    assert dc_assets.render(TPL, _facts(site=None)) == (None, ["địa điểm (Site)"])
    assert dc_assets.render("{site}-{sn10}", _facts(serial="A" * 40))[0] == "HO-AAAAAAAAAA"
    assert dc_assets.render("{site}-{sn1}-" + "x" * 70, _facts()) == (None, ["độ dài"])
    for bad in ("{foo}", "<script>", "ABC-123", "{site}<b>", "{sn11}", "{site", ""):
        with pytest.raises(dc_assets.ImportError_):
            dc_assets.validate_template(bad)
    assert dc_assets.validate_template("{site}/{now}-{sn6}") == "{site}/{now}-{sn6}"


def test_match_and_suggest_kind():
    k = dc_assets.DEFAULT_KINDS
    m = dc_assets.match_kind
    assert m("Server Switch", "network", k) == "SW" and m("Server Switch", "other", k) is None
    assert m("AP Wifi", "network", k) == "AP" and m("Load Balance", "network", k) == "LB"
    assert m("SAP App", "server", k) is None and m("laptop", "other", k) is None
    assert m("Layer 2", "network", k) == "SW" and m("sw", "network", k) == "SW"
    a = DcAsset(category="server", business_function="SAP App", model="PowerEdge", device_id="svr1")
    assert dc_assets.suggest_kind(a, k) == "SR"
    a = DcAsset(category="network", business_function="Router", model="x", device_id="y")
    assert dc_assets.suggest_kind(a, k) == "RT"
    assert dc_assets.suggest_kind(DcAsset(category="other", business_function="UPS"), k) is None


def test_kind_catalogue(db):
    assert len(dc_assets.kinds(db)) == 9 and db.query(DcAssetKind).count() == 0
    dc_assets.save_kind(db, "pdu", {"name": "PDU", "grp": "pwr", "category": "other", "keywords": "pdu, power strip"}, "admin", True)
    db.commit()
    ks = {k["code"]: k for k in dc_assets.kinds(db)}
    assert db.query(DcAssetKind).count() == 10 and ks["PDU"]["keywords"] == ["pdu", "power strip"] and ks["PDU"]["grp"] == "PWR"
    for bad in ({"name": "", "grp": "A", "category": "other"}, {"name": "x", "grp": "a b", "category": "other"},
                {"name": "x", "grp": "A", "category": "zzz"}):
        with pytest.raises(dc_assets.ImportError_):
            dc_assets.save_kind(db, "X1", bad, "admin", True)
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_kind(db, "PDU", {"name": "PDU", "grp": "P", "category": "other"}, "admin", True)      # duplicate
    db.add(DcAsset(asset_key="k1", category="other", device_id="d", kind="PDU"))
    db.commit()
    with pytest.raises(dc_assets.ImportError_, match="Loại PDU đang dùng cho 1 thiết bị."):
        dc_assets.delete_kind(db, "PDU")
    dc_assets.delete_kind(db, "AC")
    assert db.query(DcAssetKind).count() == 9


def _import(db, data, kinds=None):
    p = dc_assets.plan(db, dc_assets.parse(data, kinds), False)
    res = dc_assets.apply(db, p, "admin")
    db.commit()
    return p, res


def test_recode_survives_reimport_and_is_idempotent(db):
    data = _book()
    _import(db, data)
    db.add_all([DcSite(code="HO", name="Head office")])
    db.commit()
    site = db.query(DcSite).one()
    rack = DcRack(name="R1", site_id=site.id, u_count=42)
    db.add(rack)
    db.flush()
    keys = {a.id: (a.asset_key, a.asset_tag) for a in db.query(DcAsset)}
    for a in db.query(DcAsset).filter(DcAsset.category == "server", DcAsset.removed.is_(False)):
        a.kind, a.rack_id = "SR", rack.id
    db.commit()
    plan = dc_assets.recode_plan(db, TPL, dt.date(2026, 12, 15))
    ch = {c["deviceId"]: c for c in plan["changes"]}
    assert ch["svr124"]["new"] == "HO-SYS-2023-SR-6WY3" and ch["svr124"]["old"] == "HSC-SVR-124-2023"
    assert ch["svr126"]["new"] == "HO-SYS-2023-SR-HKZ3"                        # serial "71FHKZ3 ": last 4 of the normalised key
    assert {s["reason"] for s in plan["skipped"]} == {"Thiếu địa điểm (Site), loại thiết bị"}      # storage / network: no kind, no rack
    n = dc_assets.recode_apply(db, plan, "admin")
    db.commit()
    assert n == len(plan["changes"]) > 0
    svr = db.query(DcAsset).filter(DcAsset.device_id == "svr124").one()
    assert svr.asset_tag == ch["svr124"]["new"] and svr.asset_tag_prev == "HSC-SVR-124-2023" and svr.asset_key == keys[svr.id][0]
    assert dc_assets.recode_plan(db, TPL, dt.date(2026, 12, 15))["changes"] == []             # second round: nothing
    # same (old) file again: no new device, nothing missing, tag and key kept
    p, _ = _import(db, data)
    assert len(p["new"]) == 0 and len(p["missing"]) == 0 and len(p["update"]) == 0
    db.refresh(svr)
    assert svr.asset_tag == ch["svr124"]["new"] and svr.asset_key == keys[svr.id][0]
    # a file carrying the new tags: matched by current tag, still nothing new
    r = dc_assets.parse(data)["rows"]
    for row in r:
        if row["deviceId"] == "svr124":
            row["assetTag"], row["key"] = svr.asset_tag, "tag:" + svr.asset_tag
    p = dc_assets.plan(db, {"rows": r, "sheets": dc_assets.parse(data)["sheets"]}, False)
    assert not [x for x in p["new"] if x["deviceId"] == "svr124"] and not [m for m in p["missing"] if m.id == svr.id]
    # a manual device may not take the old code of another device
    with pytest.raises(dc_assets.ImportError_, match="Trùng mã cũ của svr124"):
        dc_assets.save_manual(db, None, {"category": "server", "deviceId": "new1", "serial": "ZZ9", "assetTag": "hsc-svr-124-2023"}, "admin")


def test_recode_adds_suffix_for_equal_codes(db):
    site = DcSite(code="HO", name="HO")
    db.add(site)
    db.flush()
    rack = DcRack(name="R1", site_id=site.id, u_count=42)
    db.add(rack)
    db.flush()
    for i, key in enumerate(("a", "b")):
        db.add(DcAsset(asset_key=key, category="network", device_id=key, serial="X" + str(i) + "ABCD", serial_key="X" + str(i) + "ABCD",
                       kind="SW", rack_id=rack.id, acquired_on=dt.date(2020, 1, 1)))
    db.add(DcAsset(asset_key="c", category="network", device_id="c", serial="Q9ABCD", serial_key="Q9ABCD", kind="SW", rack_id=rack.id,
                   acquired_on=dt.date(2020, 1, 1)))
    db.commit()
    plan = dc_assets.recode_plan(db, "{site}-{type}-{sn4}", dt.date(2026, 12, 15))
    assert [c["new"] for c in plan["changes"]] == ["HO-SW-ABCD", "HO-SW-ABCD-2", "HO-SW-ABCD-3"]
    dc_assets.recode_apply(db, plan, "admin")
    db.commit()
    assert dc_assets.recode_plan(db, "{site}-{type}-{sn4}", dt.date(2026, 12, 15))["changes"] == []


def test_manual_tag_change_keeps_key_and_records_previous(db):
    a = dc_assets.save_manual(db, None, {"category": "server", "deviceId": "s1", "serial": "AA11", "assetTag": "T-1", "kind": "sr"}, "admin")
    db.commit()
    assert a.asset_key == "tag:T-1" and a.kind == "SR"
    a = dc_assets.save_manual(db, a, {"category": "server", "deviceId": "s1", "serial": "AA11", "assetTag": "T-2"}, "admin")
    db.commit()
    assert (a.asset_key, a.asset_tag, a.asset_tag_prev, a.kind) == ("tag:T-1", "T-2", "T-1", "SR")      # kind untouched: no "kind" key
    with pytest.raises(dc_assets.ImportError_, match="Loại thiết bị không có trong danh mục."):
        dc_assets.save_manual(db, a, {"category": "server", "deviceId": "s1", "serial": "AA11", "assetTag": "T-2", "kind": "ZZ"}, "admin")
    with pytest.raises(dc_assets.ImportError_, match="Đã có thiết bị cùng asset tag."):
        dc_assets.save_manual(db, None, {"category": "server", "deviceId": "s2", "serial": "BB22", "assetTag": "t-2"}, "admin")


def test_old_file_with_loai_thiet_bi_column_gives_category_and_kind(db):
    from openpyxl import Workbook
    import io
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["ID", "SN", "Loại thiết bị", "MODEL", "ASSET TAG"])
    ws.append(["sw1", "FOC1", "Switch", "C9300", "T-SW1"])
    ws.append(["x1", "FOC2", "Máy lạ", "M", "T-X1"])
    buf = io.BytesIO()
    wb.save(buf)
    rows = {r["deviceId"]: r for r in dc_assets.parse(buf.getvalue())["rows"]}
    assert (rows["sw1"]["category"], rows["sw1"]["kind"], rows["sw1"]["key"]) == ("network", "SW", "tag:T-SW1")
    assert rows["x1"]["kind"] == "" and not dc_assets.parse(buf.getvalue())["errors"]
    _import(db, buf.getvalue())
    assert db.query(DcAsset).filter(DcAsset.device_id == "sw1").one().kind == "SW"


def _xlsx(sheet, header, rows):
    from openpyxl import Workbook
    import io
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


H = ["ID", "SN", "MODEL", "ASSET TAG"]


@pytest.mark.parametrize("flip", [False, True])
def test_f1_duplicate_tag_with_other_serial_does_not_overwrite(db, flip):
    _import(db, _xlsx("DC-Server", H, [["a", "SNA111", "M", "T-9"]]))
    rows = [["a", "SNA111", "M", "T-9"], ["b", "SNB222", "M", "T-9"]]
    data = _xlsx("DC-Server", H, rows[::-1] if flip else rows)
    p, _ = _import(db, data)
    a = db.query(DcAsset).filter(DcAsset.device_id == "a").one()
    assert a.serial == "SNA111" and db.query(DcAsset).count() == 1       # b: tag held by a, other SN -> conflict, not created
    assert [c["deviceId"] for c in p["conflicts"]] == ["b"] and not p["new"]


def test_f2a_previous_tag_matches_and_f2b_conflict(db):
    a = dc_assets.save_manual(db, None, {"category": "server", "deviceId": "s1", "serial": "AA1111", "assetTag": ""}, "admin")
    db.commit()
    assert a.asset_key.startswith("sn:")
    a = dc_assets.save_manual(db, a, {"category": "server", "deviceId": "s1", "serial": "AA1111", "assetTag": "T-1"}, "admin")
    db.commit()
    assert a.asset_key.startswith("sn:") and a.asset_tag == "T-1"        # key stays: only a device without a tag follows its SN
    db.add(DcSite(code="HO", name="HO"))
    db.commit()
    rack = DcRack(name="R1", site_id=db.query(DcSite).one().id, u_count=42)
    db.add(rack)
    db.flush()
    a.kind, a.rack_id = "SR", rack.id
    db.commit()
    plan = dc_assets.recode_plan(db, "{site}-{type}-{sn4}", dt.date(2026, 12, 15))
    dc_assets.recode_apply(db, plan, "admin")
    db.commit()
    assert (a.asset_tag, a.asset_tag_prev) == ("HO-SR-1111", "T-1")
    p, _ = _import(db, _xlsx("DC-Server", H, [["s1", "AA1111", "M", "T-1"]]))
    assert len(p["new"]) == 0 and len(p["missing"]) == 0 and not p["conflicts"]
    # a new row carrying the old code of another device (other SN): conflict, nothing created
    p, _ = _import(db, _xlsx("DC-Server", H, [["s1", "AA1111", "M", "T-1"], ["s9", "ZZ9999", "M", "T-1"]]))
    assert [c["deviceId"] for c in p["conflicts"]] == ["s9"] and db.query(DcAsset).count() == 1
    pub = dc_assets.public_plan(dc_assets.parse(_xlsx("DC-Server", H, [["s9", "ZZ9999", "M", "T-1"]])), p)
    assert pub["counts"]["errors"] == len(pub["errors"]) and pub["errors"][0]["errors"][0].startswith("Asset tag trùng mã (cũ) của s1")


def test_f3_device_type_column_does_not_set_category(db):
    data = _xlsx("DC-Network", ["ID", "SN", "Device type", "MODEL"], [["x", "FOC1", "Server Switch", "C9"]])
    r = dc_assets.parse(data)["rows"][0]
    assert (r["category"], r["kind"]) == ("network", "SW")


def test_f3_file_without_kind_column_keeps_kind(db):
    _import(db, _xlsx("DC-Network", H, [["x", "FOC1", "M", "T-X"]]))
    a = db.query(DcAsset).one()
    a.kind = "SW"
    db.commit()
    _import(db, _xlsx("DC-Network", H, [["x", "FOC1", "M2", "T-X"]]))
    db.refresh(a)
    assert a.kind == "SW" and a.model == "M2"


def test_f4_untagged_key_follows_current_serial(db):
    d = {"category": "server", "deviceId": "n1", "serial": "S1AAAA"}
    a = dc_assets.save_manual(db, None, d, "admin")
    db.commit()
    dc_assets.save_manual(db, a, {**d, "serial": "S2BBBB"}, "admin")
    db.commit()
    assert a.asset_key == "sn:server:S2BBBB:n1"
    b = dc_assets.save_manual(db, None, d, "admin")                       # old SN + name is free again
    db.commit()
    assert b.id != a.id
    with pytest.raises(dc_assets.ImportError_, match="Đã có thiết bị cùng SN và tên."):
        dc_assets.save_manual(db, None, {**d, "serial": "S2BBBB"}, "admin")
    with pytest.raises(dc_assets.ImportError_, match="Đã có thiết bị cùng SN và tên."):
        dc_assets.save_manual(db, b, {**d, "serial": "S2BBBB"}, "admin")  # edit into another device's identity


def test_site_of_unracked_device_rack_then_saved_then_location(db):
    ab, ho = DcSite(code="AB", name="AB Tower"), DcSite(code="HO", name="Head office")
    db.add_all([ab, ho])
    db.flush()
    rack = DcRack(name="R1", site_id=ho.id, u_count=42)
    db.add(rack)
    db.flush()
    kw = dict(category="network", kind="SW", acquired_on=dt.date(2020, 1, 1))
    db.add_all([DcAsset(asset_key="loc", device_id="loc", serial="L1ABCD", serial_key="L1ABCD", location="ab  tower", **kw),
                DcAsset(asset_key="sav", device_id="sav", serial="S2ABCD", serial_key="S2ABCD", location="AB TOWER", site_id=ho.id, **kw),
                DcAsset(asset_key="rck", device_id="rck", serial="R3ABCD", serial_key="R3ABCD", location="AB TOWER", site_id=ab.id, rack_id=rack.id, **kw),
                DcAsset(asset_key="non", device_id="non", serial="N4ABCD", serial_key="N4ABCD", location="elsewhere", **kw)])
    db.commit()
    plan = dc_assets.recode_plan(db, "{site}-{type}-{sn4}", dt.date(2026, 12, 15))
    assert {c["deviceId"]: c["new"] for c in plan["changes"]} == {"loc": "AB-SW-ABCD", "sav": "HO-SW-ABCD", "rck": "HO-SW-ABCD-2"}
    assert [x["deviceId"] for x in plan["skipped"]] == ["non"]
    got = {i["deviceId"]: (i["siteCode"], i["siteFrom"]) for i in dc_assets.listing(db, dt.date(2026, 12, 15), 60, 48, False)["items"]}
    assert got == {"loc": ("AB", "location"), "sav": ("HO", "device"), "rck": ("HO", "rack"), "non": (None, None)}


def test_save_manual_site_id(db):
    s = DcSite(code="AB", name="AB Tower")
    db.add(s)
    db.commit()
    d = {"category": "other", "deviceId": "x", "serial": "SN1234"}
    a = dc_assets.save_manual(db, None, {**d, "siteId": s.id}, "admin")
    db.commit()
    assert a.site_id == s.id
    assert dc_assets.save_manual(db, a, d, "admin").site_id == s.id                # key missing keeps it
    assert dc_assets.save_manual(db, a, {**d, "siteId": ""}, "admin").site_id is None
    with pytest.raises(dc_assets.ImportError_):
        dc_assets.save_manual(db, a, {**d, "siteId": 9999}, "admin")


def test_matched_row_cannot_take_tag_of_other_device(db):
    _import(db, _xlsx("DC-Server", H, [["a", "SNA111", "M", "T-1"], ["b", "SNB222", "M", ""]]))
    p, _ = _import(db, _xlsx("DC-Server", H, [["a", "SNA111", "M", "T-1"], ["b", "SNB222", "M", "T-1"]]))
    b = db.query(DcAsset).filter(DcAsset.device_id == "b").one()
    assert [c["deviceId"] for c in p["conflicts"]] == ["b"] and not b.asset_tag     # b keeps no tag, a stays sole holder
