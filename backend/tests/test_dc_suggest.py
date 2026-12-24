"""HD-1: fill suggestions of the Data Center ledger (dc_suggest.py + /api/assets/dc/suggestions*)."""
import datetime as dt
import json

import pytest
from sqlalchemy import event

from app import dc_assets, dc_suggest
from app.cmdb.models import Ci
from app.database import SessionLocal, engine
from app.hardware.models import HwDeviceState, HwSourceState, HwWarranty
from app.models import AuditLog, DcAsset, DcAssetKind
from app.monitoring.models import ZbxDevice, ZbxHost
from app.racks.models import DcDeviceType
from app.spend.models import OpexAsset, OpexItem, SpendCategory, SpendVendor

from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

B = "/api/assets/dc"
S = f"{B}/suggestions"


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()

    def wipe():
        s.rollback()
        s.query(AuditLog).filter(AuditLog.action.like("dc_assets.%")).delete(synchronize_session=False)
        mine = s.query(OpexItem).filter(OpexItem.code.like("OPX-HD-%"))
        s.query(OpexAsset).filter(OpexAsset.opex_id.in_(mine.with_entities(OpexItem.id).scalar_subquery())).delete(synchronize_session=False)
        mine.delete(synchronize_session=False)
        s.query(SpendVendor).filter(SpendVendor.name.like("HD %")).delete(synchronize_session=False)
        s.query(Ci).filter(Ci.type == "dc_asset").delete()
        s.query(DcAsset).update({DcAsset.parent_id: None})
        for m in (DcAsset, DcAssetKind, DcDeviceType, HwDeviceState, HwSourceState, HwWarranty, ZbxDevice, ZbxHost):
            s.query(m).delete()
        s.commit()
    wipe()
    yield s
    wipe()
    s.close()


def dev(db, sn, **kw):
    """A tagged device with nothing to suggest unless the caller leaves a cell empty."""
    kw.setdefault("kind", "SW")
    a = DcAsset(**{"asset_key": f"tag:{sn}", "category": "network", "device_id": sn.lower(), "serial": sn, "serial_key": sn, **kw})
    db.add(a)
    db.flush()
    return a


def zbx(db, a, hostid, serial=None, model="", vendor="", age_h=0):
    db.add(ZbxHost(source_key="z1", hostid=hostid, host=f"H{hostid}"))
    db.add(ZbxDevice(source_key="z1", hostid=hostid, vendor=vendor, model=model,
                     serials_json=json.dumps([{"serial": serial, "member": None}] if serial else []),
                     measured_at=dt.datetime.utcnow() - dt.timedelta(hours=age_h)))
    now = dt.datetime.utcnow()
    db.add(Ci(type="dc_asset", name=a.device_id, source_kind="dc_asset", source_key=a.asset_key, first_seen=now, last_seen=now,
              attrs=json.dumps({"zabbix": [{"source": "z1", "hostid": hostid, "member": None, "matchedBy": "name"}]})))


def ome(db, tag, model="PowerEdge R750", ship=None, source="o1", device_id=1, age_h=0):
    if not db.query(HwSourceState).filter_by(source_key=source).count():
        db.add(HwSourceState(source_key=source, name=source, last_ok_at=dt.datetime.utcnow() - dt.timedelta(hours=age_h)))
        db.flush()                                                        # the session does not autoflush
    db.add(HwDeviceState(source_key=source, device_id=device_id, service_tag=tag, name=tag, model=model, status="ok"))
    if ship:
        db.add(HwWarranty(source_key=source, service_tag=tag, ship_date=ship))


def opex(db, serial, vendor="HD Vendor"):
    v = db.query(SpendVendor).filter_by(name=vendor).first()
    if v is None:
        v = SpendVendor(name=vendor, name_norm=vendor.lower())
        db.add(v)
    cat = db.query(SpendCategory).filter_by(grp="hw_warranty").first() or SpendCategory(code="T-hw", name="hw", grp="hw_warranty")
    db.add(cat)
    db.flush()
    o = OpexItem(code=f"OPX-HD-{serial}", fiscal_year=2026, category_id=cat.id, title="t", vendor_id=v.id, start_date=dt.date(2020, 1, 1),
                 end_date=dt.date(2099, 1, 1), billing_cycle="yearly", amount_net=1, amount_gross=1, owner_name="A", status="active",
                 created_by="t")
    db.add(o)
    db.flush()
    db.add(OpexAsset(opex_id=o.id, serial=serial))
    return v.id


def cells(client):
    return {(r["deviceId"], r["field"]): r for r in client.get(S).json()["items"]}


def pick(r):
    return {k: r[k] for k in ("id", "field", "old", "new")}


def apply(client, rows, dry=False):
    return client.post(f"{S}/apply", json={"items": [pick(r) for r in rows], "dryRun": dry})


def fresh(db, a):
    db.expire_all()
    return db.get(DcAsset, a.id)


# ---------------------------------------------------------------- sources
def test_each_source(db, admin):
    a = dev(db, "KW0001", kind=None, category="server", model="Rack Server X1")
    b = dev(db, "OPX0001")
    vid = opex(db, "OPX0001")
    z = dev(db, "ZOLD001", model="C9500")
    zbx(db, z, "1", serial="ZNEW001", model="C9300-24T", vendor="Cisco")
    o = dev(db, "SVC0001", category="server", kind="SR", model="R740")
    ome(db, "SVC0001", ship=dt.date(2022, 3, 5))
    db.add(HwWarranty(source_key="o1", service_tag="SVC0001", ship_date=dt.date(2023, 1, 1)))          # earliest wins
    db.commit()
    d = admin.get(S).json()
    assert d["runs"] == [] and d["ownerProposals"] == 0
    got = {(r["deviceId"], r["field"]): r for r in d["items"]}
    assert set(got) == {("kw0001", "kind"), ("opx0001", "vendorId"), ("zold001", "serial"), ("zold001", "model"), ("zold001", "brand"),
                        ("svc0001", "model"), ("svc0001", "brand"), ("svc0001", "acquiredOn")}
    k = got["kw0001", "kind"]
    assert (k["id"], k["old"], k["new"], k["newText"], k["sources"], k["selectable"]) == (a.id, None, "SR", "Server", ["keyword"], True)
    v = got["opx0001", "vendorId"]
    assert (v["id"], v["new"], v["newText"], v["sources"]) == (b.id, vid, "HD Vendor", ["opex"])
    m = got["zold001", "model"]
    assert (m["old"], m["new"], m["selectable"], m["note"]) == ("C9500", "C9300-24T", False, "Ghi đè giá trị đang có")
    assert got["zold001", "brand"]["new"] == "Cisco" and got["zold001", "brand"]["selectable"]
    assert got["zold001", "serial"]["new"] == "ZNEW001" and not got["zold001", "serial"]["selectable"]
    q = got["svc0001", "acquiredOn"]
    assert (q["id"], q["new"], q["newText"], q["sourceText"]) == (o.id, "2022-03-05", "05/03/2022", "Ngày giao hàng Dell")
    assert got["svc0001", "model"]["new"] == "PowerEdge R750" and got["svc0001", "brand"]["new"] == "Dell"


def test_two_sources_merge_or_conflict(db, admin):
    same = dev(db, "SAME001", brand="Dell")
    zbx(db, same, "1", model="R750")
    ome(db, "SAME001", model="R750", device_id=1)
    diff = dev(db, "DIFF001", brand="Dell")
    zbx(db, diff, "2", model="C9300")
    ome(db, "DIFF001", model="R750", device_id=2)
    db.commit()
    rows = admin.get(S).json()["items"]
    s = [r for r in rows if r["id"] == same.id]
    assert len(s) == 1 and s[0]["sources"] == ["zabbix", "ome"] and s[0]["sourceText"] == "Zabbix, Dell OME" and s[0]["selectable"]
    d = [r for r in rows if r["id"] == diff.id]
    assert {(r["new"], r["note"], r["selectable"]) for r in d} == {("C9300", "Các nguồn cho giá trị khác nhau", False), ("R750", "Các nguồn cho giá trị khác nhau", False)}
    assert apply(admin, d).status_code == 400                            # one value per cell


def test_model_compare_and_template_note(db, admin):
    dev(db, "EQ00001", model="r750", brand="Dell")
    ome(db, "EQ00001", model="PowerEdge R-750", device_id=1)             # same model → nothing
    dev(db, "TPL0001", model="R740", brand="Dell")
    ome(db, "TPL0001", model="PowerEdge R750", device_id=2)
    db.add(DcDeviceType(model="R740", model_key="r740"))
    db.commit()
    rows = admin.get(S).json()["items"]
    assert [(r["deviceId"], r["selectable"], r["note"]) for r in rows] == [("tpl0001", False, "Model mới không còn khớp mẫu thiết bị")]


def test_ome_exclusions(db, admin):
    dev(db, "STALE01", category="server")
    ome(db, "STALE01", source="old", age_h=30)
    dev(db, "TWOOME1", category="server")
    ome(db, "TWOOME1", device_id=2)
    ome(db, "TWOOME1", device_id=3)
    dev(db, "TWOROW1", category="server")
    dev(db, "TWOROW1", category="server", asset_key="tag:other", device_id="other")
    ome(db, "TWOROW1", device_id=4)
    parent = dev(db, "PARENT1", model="X", brand="Dell", acquired_on=dt.date(2020, 1, 1))
    dev(db, "COMP001", category="server", parent_id=parent.id, slot="Ctrl A")
    ome(db, "COMP001", device_id=5)
    dev(db, "GONE001", category="server", removed=True)
    ome(db, "GONE001", device_id=6)
    zs = dev(db, "ZSTALE1", model="C9500")
    zbx(db, zs, "9", model="C9300", age_h=30)
    db.commit()
    assert admin.get(S).json()["items"] == []


def test_sn_identity_never_gets_a_serial(db, admin):
    a = dev(db, "OLDSN01", model="C9300", brand="Cisco", asset_key="sn:network:OLDSN01:x")
    zbx(db, a, "1", serial="NEWSN01")
    db.commit()
    assert admin.get(S).json()["items"] == []


# ---------------------------------------------------------------- apply
def test_apply_dry_run_write_and_audit(db, admin):
    a = dev(db, "APP0001", category="server", kind="SR", rack_id=None, asset_tag="APP0001")
    ome(db, "APP0001", ship=dt.date(2015, 1, 1))
    imported = dt.datetime(2020, 1, 1)
    a.imported_at = imported
    db.commit()
    rows = list(cells(admin).values())
    assert len(rows) == 3
    r = apply(admin, rows, dry=True).json()
    assert (r["count"], r["devices"], r["warnings"]["plan"], r["warnings"]["recode"]) == (3, 1, 1, 1)
    assert fresh(db, a).model is None
    assert admin.post(f"{S}/apply", json={"items": [pick(rows[0])]}).json()["count"] == 1          # dryRun defaults to true
    r = apply(admin, rows).json()
    assert r["updated"] == 3
    x = fresh(db, a)
    assert (x.model, x.brand, x.acquired_on, x.asset_key, x.imported_at, x.updated_by) == (
        "PowerEdge R750", "Dell", dt.date(2015, 1, 1), "tag:APP0001", imported, "admin")
    log = db.query(AuditLog).filter_by(action="dc_assets.suggest_apply").one()
    assert log.id == r["runId"] and [a.id, "acquiredOn", None, "2015-01-01"] in json.loads(log.detail)["items"]
    runs = admin.get(S).json()["runs"]
    assert [(u["id"], u["user"], u["count"], u["undone"]) for u in runs] == [(r["runId"], "admin", 3, False)]


def test_apply_validation_and_409(db, admin):
    a, b = dev(db, "STL0001", kind=None, category="server"), dev(db, "STL0002", kind=None, category="server")
    db.commit()
    rows = list(cells(admin).values())
    for bad in ({"items": []}, {"items": [{"id": True, "field": "kind", "old": None, "new": "SR"}]},
                {"items": [{"id": a.id, "field": "notes", "old": None, "new": "x"}]},
                {"items": [{"id": a.id, "field": "kind", "new": "SR"}]},
                {"items": [pick(rows[0])], "dryRun": "false"}):
        assert admin.post(f"{S}/apply", json=bad).status_code == 400, bad
    b.kind = "SW"                                                        # edited since the page was read
    db.commit()
    r = apply(admin, rows)
    assert r.status_code == 409 and r.json()["detail"] == "Dữ liệu đã đổi từ lúc tải: stl0002 (Loại thiết bị)."
    assert fresh(db, a).kind is None and db.query(AuditLog).filter_by(action="dc_assets.suggest_apply").count() == 0


def test_duplicate_serial(db, admin):
    a = dev(db, "DUPA001", model="C9300", brand="Cisco")
    dev(db, "DUPB001", model="C9300", brand="Cisco")
    zbx(db, a, "1", serial="DUPB001")
    db.commit()
    row, = cells(admin).values()
    assert row["selectable"] is False and "dupb001" in row["note"]
    for dry in (True, False):                                            # the preview refuses what the write would refuse
        r = apply(admin, [row], dry=dry)
        assert r.status_code == 409 and "dupb001" in r.json()["detail"]
    assert fresh(db, a).serial == "DUPA001" and db.query(AuditLog).filter_by(action="dc_assets.suggest_apply").count() == 0


def test_write_allows_swap_within_one_lot(db):
    a, b = dev(db, "SWAPA01"), dev(db, "SWAPB01")
    dc_suggest.write(db, [(a, "serial", "SWAPB01"), (b, "serial", "SWAPA01")], "t")
    assert (a.serial_key, b.serial_key) == ("SWAPB01", "SWAPA01")
    with pytest.raises(dc_assets.ImportError_):
        dc_suggest.write(db, [(a, "serial", "SWAPA01")], "t")
    db.rollback()


def test_apply_500(db, admin):
    for i in range(500):
        dev(db, f"BIG{i:05d}", kind=None, category="server")
    db.commit()
    rows = admin.get(S).json()["items"]
    assert len(rows) == 500
    run = apply(admin, rows).json()["runId"]
    assert admin.post(f"{S}/undo", json={"runId": run}).json() == {"restored": 500, "kept": 0}


# ---------------------------------------------------------------- undo
def test_undo(db, admin):
    a, b = dev(db, "UND0001", kind=None, category="server"), dev(db, "UND0002", kind=None, category="server")
    db.commit()
    run = apply(admin, cells(admin).values()).json()["runId"]
    fresh(db, b).kind = "ST"                                             # edited after the run
    db.commit()
    assert admin.post(f"{S}/undo", json={"runId": run}).json() == {"restored": 1, "kept": 1}
    assert (fresh(db, a).kind, fresh(db, b).kind) == (None, "ST")
    assert admin.post(f"{S}/undo", json={"runId": run}).status_code == 409
    assert admin.get(S).json()["runs"][0]["undone"] is True
    assert db.query(AuditLog).filter_by(action="dc_assets.suggest_undo").count() == 1
    assert admin.post(f"{S}/undo", json={"runId": 999999}).status_code == 404
    other = db.query(AuditLog).filter_by(action="dc_assets.suggest_undo").one().id
    assert admin.post(f"{S}/undo", json={"runId": other}).status_code == 404


def test_undo_expires_and_duplicate_serial(db, admin):
    a = dev(db, "EXP0001", model="C9300", brand="Cisco")
    zbx(db, a, "1", serial="EXP0002")
    db.commit()
    run = apply(admin, cells(admin).values()).json()["runId"]
    dev(db, "EXP0001", asset_key="tag:taken", device_id="taken")           # the old SN was given to another device
    db.commit()
    assert admin.post(f"{S}/undo", json={"runId": run}).status_code == 409
    assert fresh(db, a).serial == "EXP0002"
    db.query(AuditLog).filter_by(id=run).update({"at": dt.datetime.utcnow() - dt.timedelta(hours=25)})
    db.commit()
    r = admin.post(f"{S}/undo", json={"runId": run})
    assert r.status_code == 409 and "24" in r.json()["detail"]
    assert admin.get(S).json()["runs"] == []


# ---------------------------------------------------------------- dismiss
def test_undo_leaves_cells_of_a_newer_run(db, admin):
    a = dev(db, "NEWR001", kind=None, category="server")
    db.commit()
    run1 = apply(admin, cells(admin).values()).json()["runId"]
    fresh(db, a).kind = None
    db.commit()
    run2 = apply(admin, cells(admin).values()).json()["runId"]
    assert admin.post(f"{S}/undo", json={"runId": run1}).json() == {"restored": 0, "kept": 1}
    assert fresh(db, a).kind == "SR"
    assert admin.post(f"{S}/undo", json={"runId": run2}).json() == {"restored": 1, "kept": 0}


def test_dismiss_and_restore(db, admin):
    a = dev(db, "DIS0001", brand="Dell")
    ome(db, "DIS0001", model="R750")
    zbx(db, a, "1", model="C9300")
    db.commit()
    rows = admin.get(S).json()["items"]
    body = {"items": [{"id": r["id"], "field": r["field"], "new": r["new"]} for r in rows]}
    assert admin.post(f"{S}/dismiss", json=body).json() == {"updated": 2}
    assert json.loads(fresh(db, a).suggest_dismissed) == {"model": ["C9300", "R750"]}
    assert [r["dismissed"] for r in admin.get(S).json()["items"]] == [True, True]
    r = rows[0]                             # a dismissed value is refused even when an old tab sends it
    assert admin.post(f"{S}/apply", json={"items": [{k: r[k] for k in ("id", "field", "old", "new")}], "dryRun": False}).status_code == 409
    assert admin.post(f"{S}/dismiss", json={"items": body["items"][:1], "restore": True}).json() == {"updated": 1}
    assert {r["new"]: r["dismissed"] for r in admin.get(S).json()["items"]} == {"C9300": False, "R750": True}
    assert admin.post(f"{S}/dismiss", json={"items": [{"id": a.id, "field": "model", "new": "nope"}]}).status_code == 409
    # a new value shows again, and the next write drops the values no longer proposed
    db.query(HwDeviceState).update({"model": "R760"})
    db.commit()
    assert {r["new"]: r["dismissed"] for r in admin.get(S).json()["items"]} == {"C9300": False, "R760": False}
    assert admin.post(f"{S}/dismiss", json={"items": [{"id": a.id, "field": "model", "new": "R760"}]}).status_code == 200
    assert json.loads(fresh(db, a).suggest_dismissed) == {"model": ["R760"]}


# ---------------------------------------------------------------- permissions
def test_permissions(db, app_, admin):  # noqa: F811
    dev(db, "PRM0001")
    vid = opex(db, "PRM0001")
    db.commit()
    rows = list(cells(admin).values())
    viewer = _login(app_, "viewer1")
    assert viewer.get(S).status_code == 403
    for path in ("apply", "undo", "dismiss"):
        assert viewer.post(f"{S}/{path}", json={}).status_code == 403
    run = apply(admin, rows).json()["runId"]
    assert admin.put("/api/settings/features", json={"features": {"spend": False}}).status_code == 200
    try:
        d = admin.get(S).json()
        assert d["items"] == []
        assert admin.post(f"{S}/apply", json={"items": [{"id": rows[0]["id"], "field": "vendorId", "old": None, "new": vid}]}).status_code == 403
        assert admin.post(f"{S}/undo", json={"runId": run}).status_code == 403
    finally:
        admin.put("/api/settings/features", json={"features": {"spend": True}})


# ---------------------------------------------------------------- import keeps what ICO holds
def test_blank_import_cells_keep_values(db):
    a = dev(db, "IMP0001", model="R750", brand="Dell", acquired_on=dt.date(2022, 3, 5), asset_tag="T-IMP1")
    db.commit()
    row = {"sheet": "S", "row": 2, "category": "network", "business": "", "bizType": "", "env": "", "deviceId": "imp0001",
           "brand": "", "model": "", "serial": "", "serialKey": "", "assetTag": "T-IMP1", "acquiredOn": None, "location": "",
           "qty": 1, "removed": False, "notes": "", "kind": "SW", "key": "tag:IMP0001"}
    parsed = {"sheets": [{"sheet": "S", "category": "network"}], "rows": [dict(row)], "errors": []}
    dc_assets.apply(db, dc_assets.plan(db, parsed, False), "t")
    db.commit()
    x = fresh(db, a)
    assert (x.serial, x.serial_key, x.model, x.brand, x.acquired_on) == ("IMP0001", "IMP0001", "R750", "Dell", dt.date(2022, 3, 5))
    parsed["rows"] = [{**row, "model": "R760"}]                           # a filled cell still wins
    dc_assets.apply(db, dc_assets.plan(db, parsed, False), "t")
    assert x.model == "R760" and x.brand == "Dell"
    db.commit()
    parsed["rows"] = [dict(row), {**row, "row": 3, "deviceId": "other", "serial": "IMP0001", "serialKey": "IMP0001", "assetTag": "T-IMP2", "key": "tag:T-IMP2"}]
    dc_assets.apply(db, dc_assets.plan(db, parsed, False), "t")          # another row of the file has that SN now: not kept twice
    assert not x.serial_key and x.brand == "Dell"


# ---------------------------------------------------------------- queries
def test_query_count_is_flat(db):
    def seed(lo, hi):
        for i in range(lo, hi):
            a = dev(db, f"QRY{i:04d}", kind=None, category="server")
            zbx(db, a, str(i), model="C9300")
            ome(db, a.serial, device_id=i, ship=dt.date(2022, 1, 1))
            opex(db, a.serial)
        db.commit()

    def count():
        n = []
        hook = lambda *a: n.append(1)  # noqa: E731
        db.expire_all()
        event.listen(engine, "before_cursor_execute", hook)
        try:
            rows = dc_suggest.build(db, dt.date(2026, 6, 15), True)
        finally:
            event.remove(engine, "before_cursor_execute", hook)
        assert {s for r in rows for s in r["sources"]} == {"keyword", "opex", "zabbix", "ome"}
        return len(n)
    seed(0, 5)
    few = count()
    seed(5, 40)
    assert count() == few


def test_weak_keyword_evidence_is_reviewed_apart(db, admin):
    """A kind taken from the device name alone or from disagreeing fields is shown with its evidence but not bulk-selectable."""
    dev(db, "M0001", kind=None, category="network", model="Catalyst Switch 9300")
    dev(db, "N0001", kind=None, category="network", device_id="core-sw-01")
    dev(db, "G0001", kind=None, category="server", model="PowerEdge R650", device_id="esx-01")
    dev(db, "P0001", kind=None, category="server", model="AP8853", device_id="pdu-a")      # no suggestion at all
    dev(db, "C0001", kind=None, category="network", model="Router 4000", device_id="edge-switch")
    db.commit()
    got = {r["serial"]: (r["new"], r["sourceText"], r["selectable"]) for r in admin.get(S).json()["items"] if r["field"] == "kind"}
    assert got == {"M0001": ("SW", "Từ khoá “switch” ở model", True), "N0001": ("SW", "Từ khoá “sw” ở tên máy", False),
                   "G0001": ("SR", "Theo nhóm thiết bị, không khớp từ khoá", True),
                   "C0001": ("RT", "Từ khoá “router” ở model; tên máy lại gợi ý Switch", False)}
