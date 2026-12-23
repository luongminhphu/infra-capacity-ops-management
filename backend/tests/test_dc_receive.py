"""NB: receive a lot of one model from a serial list (preview / create), optional Capex link and the Capex prefill."""
import datetime as dt
import json

import pytest
from sqlalchemy import event

from app.database import SessionLocal, engine
from app.models import AuditLog, DcAsset
from app.spend import capex
from app.spend.models import (
    CapexAsset, CapexItem, CapexProject, Quotation, QuotationLine, QuoteRequest, SpendVendor,
)

from test_spend_opex import _cat_id, _login, admin, app_, editor  # noqa: F401  (fixtures)

URL = "/api/assets/dc/receive"
NAMES = ("NB Dell", "NB Cisco")
COMMON = {"category": "server", "brand": "Dell", "model": "R760", "location": "DC1", "acquiredOn": "2026-12-01",
          "env": "PROD", "business": "TRADING", "notes": "lô tháng 12"}


@pytest.fixture()
def world(app_):  # noqa: F811
    db = SessionLocal()

    def wipe():
        db.rollback()
        db.query(AuditLog).filter(AuditLog.action.like("dc_assets.%") | AuditLog.action.like("spend.capex.%")).delete(synchronize_session=False)
        db.query(QuotationLine).delete()
        db.query(QuoteRequest).filter(QuoteRequest.code.like("BG-NB-%")).update({QuoteRequest.status: "comparing",
                                                                               QuoteRequest.selected_quotation_id: None})
        ids = db.query(QuoteRequest.id).filter(QuoteRequest.code.like("BG-NB-%")).scalar_subquery()
        db.query(Quotation).filter(Quotation.request_id.in_(ids)).delete(synchronize_session=False)
        db.query(QuoteRequest).filter(QuoteRequest.code.like("BG-NB-%")).delete(synchronize_session=False)
        db.query(CapexProject).filter(CapexProject.code.like("CPX-NB-%")).delete(synchronize_session=False)   # items / assets cascade
        db.query(DcAsset).update({DcAsset.parent_id: None})
        db.query(DcAsset).delete()
        db.query(SpendVendor).filter(SpendVendor.name.in_(NAMES)).delete(synchronize_session=False)
        db.commit()
    wipe()

    def dev(serial, **kw):
        a = DcAsset(**{"asset_key": f"sn:server:{serial}", "category": "server", "device_id": serial, "serial": serial,
                       "serial_key": serial.replace("-", "").upper(), **kw})
        db.add(a)
        db.commit()
        return a

    def project(code="CPX-NB-1", **kw):
        p = CapexProject(code=code, fiscal_year=2026, name="Mua máy NB", status="approved", created_by="t", **kw)
        db.add(p)
        db.commit()
        return p
    yield {"db": db, "dev": dev, "project": project}
    wipe()
    db.close()


def _rows(*serials, **kw):
    return [{"serial": s, **kw} for s in serials]


def _post(client, rows, common=None, **kw):
    return client.post(URL, json={"common": common or COMMON, "rows": rows, **kw})


def _count(db):
    db.expire_all()
    return db.query(DcAsset).count()


def test_dry_run_then_create_three(world, admin):
    db = world["db"]
    rows = _rows(" SVR0001 ", "SVR0002") + [{"serial": "SVR0003", "deviceId": "esx03"}]
    r = _post(admin, rows)                                    # dryRun defaults to true
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["errors"] == 0 and out["capex"] is None and _count(db) == 0
    assert [(x["serial"], x["deviceId"], x["status"]) for x in out["rows"]] == [
        ("SVR0001", "SVR0001", "ok"), ("SVR0002", "SVR0002", "ok"), ("SVR0003", "esx03", "ok")]
    r = _post(admin, rows, dryRun=False)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 3 and len(r.json()["ids"]) == 3 and r.json()["capexCode"] is None
    assert _count(db) == 3
    got = {a.serial: a for a in db.query(DcAsset)}
    a = got["SVR0003"]
    assert (a.device_id, a.brand, a.model, a.location, a.env, a.business_function, a.notes, a.qty, a.removed, a.category) == (
        "esx03", "Dell", "R760", "DC1", "PROD", "TRADING", "lô tháng 12", 1, False, "server")
    assert a.acquired_on == dt.date(2026, 12, 1) and a.updated_by == "admin" and a.serial_key == "SVR0003"
    d = json.loads(db.query(AuditLog).filter_by(action="dc_assets.receive").one().detail)
    assert d["count"] == 3 and sorted(d["ids"]) == sorted(r.json()["ids"]) and d["capexCode"] is None
    # the same lot sent again: every serial is known, nothing is added
    r = _post(admin, rows, dryRun=False)
    assert r.status_code == 400 and "Dòng 1" in r.json()["detail"] and _count(db) == 3


def test_row_errors_block_the_whole_lot(world, admin):
    db = world["db"]
    world["dev"]("KNOWN-01", device_id="old-live")
    world["dev"]("GONE0001", device_id="old-gone", removed=True)
    rows = _rows("ABC-123", "ABC123", "known01", "GONE0001", "Unknown", "", "Z" * 129, "OK000001")
    out = _post(admin, rows).json()
    msgs = [" ".join(x["messages"]) for x in out["rows"]]
    assert [x["status"] for x in out["rows"]] == ["error"] * 7 + ["ok"] and out["errors"] == 7
    assert "trùng trong lô" in msgs[0] and "trùng trong lô" in msgs[1]
    assert "old-live" in msgs[2]
    assert "thanh lý old-gone" in msgs[3] and "đưa về dùng" in msgs[3]
    assert "không hợp lệ" in msgs[4] and "không hợp lệ" in msgs[5]
    assert "dài quá 128" in msgs[6]
    r = _post(admin, rows, dryRun=False)
    assert r.status_code == 400 and r.json()["detail"].startswith("Dòng 1 (ABC-123)") and _count(db) == 2


def test_tags_codes_and_name_warnings(world, admin):
    db = world["db"]
    world["dev"]("SEED0001", device_id="esx-old", asset_tag="TAG-9", asset_key="tag:TAG-9")
    out = _post(admin, [{"serial": "AAAA0001", "assetTag": "tag-9"}, {"serial": "AAAA0002", "assetTag": "N-1"},
                        {"serial": "AAAA0003", "assetTag": "n-1"}, {"serial": "AAAA0004", "assetTag": "x" * 65}]).json()
    assert [x["status"] for x in out["rows"]] == ["error"] * 4
    assert "esx-old" in out["rows"][0]["messages"][0]
    out = _post(admin, [{"serial": "AAAA0001", "deviceId": "esx-old"}, {"serial": "AAAA0002", "deviceId": "twin"},
                        {"serial": "AAAA0003", "deviceId": "twin"}]).json()
    assert out["errors"] == 0
    assert "đang dùng" in out["rows"][0]["warnings"][0] and "trong lô" in out["rows"][1]["warnings"][0]
    # generated codes: same last 4 serial characters → -2; a pasted tag of the lot is not reused
    saved = admin.get("/api/assets/dc/kinds").json()["template"]
    assert admin.put("/api/assets/dc/asset-code-rule", json={"template": "NB-{year}-{sn4}"}).status_code == 200
    try:
        rows = [{"serial": "AA-7777"}, {"serial": "BB-7777"}, {"serial": "CC-8888", "assetTag": "NB-2026-9999"},
                {"serial": "DD-9999"}, {"serial": "ABCD"}]
        out = _post(admin, rows, genTag=True).json()
        assert [x["assetTag"] for x in out["rows"]] == ["NB-2026-7777", "NB-2026-7777-2", "NB-2026-9999",
                                                       "NB-2026-9999-2", "NB-2026-ABCD"]
        assert out["errors"] == 0
        assert admin.put("/api/assets/dc/asset-code-rule", json={"template": "{site}-{sn4}"}).status_code == 200
        out = _post(admin, _rows("EE-1111"), genTag=True).json()
        assert out["rows"][0]["assetTag"] == "" and "địa điểm" in out["rows"][0]["warnings"][0] and out["errors"] == 0
    finally:
        admin.put("/api/assets/dc/asset-code-rule", json={"template": saved})
    assert _count(db) == 1


def test_bad_common_and_shape(world, admin):
    one = _rows("SHAPE001")
    for common in ({**COMMON, "category": "nope"}, {**COMMON, "kind": "ZZ"}, {**COMMON, "siteId": 999999},
                   {**COMMON, "vendorId": 999999}, {**COMMON, "acquiredOn": "31/02/2026"}, {**COMMON, "model": "m" * 129}):
        assert _post(admin, one, common).status_code == 400, common
    for rows in ([], _rows(*[f"SN{i:06d}" for i in range(201)]), ["x"], [{"serial": 1}], [{"serial": False}], None):
        assert _post(admin, rows).status_code == 400
    assert _post(admin, one, dryRun="no").status_code == 400
    assert _count(world["db"]) == 0


def test_dry_run_query_count_does_not_grow(world, admin):
    def queries(n):
        seen = []
        listener = lambda *a: seen.append(a[2])  # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            assert _post(admin, _rows(*[f"QC{i:06d}" for i in range(n)]), genTag=True).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(seen)
    assert queries(1) == queries(50)


def test_capex_link_limit_and_closed(world, admin):
    db = world["db"]
    old = world["dev"]("OLD00001", device_id="old-1")
    p = world["project"]()
    db.add(CapexAsset(project_id=p.id, asset_id=old.id, role="replaced", created_by="t"))
    db.commit()
    assert _post(admin, _rows("NEW00001"), capexCode="CPX-NB-X").status_code == 404
    assert _post(admin, _rows("NEW00001"), capexCode="CPX-NB-1").json()["capex"] == {"code": "CPX-NB-1", "name": "Mua máy NB"}
    r = _post(admin, _rows("NEW00001", "NEW00002"), capexCode="CPX-NB-1", dryRun=False)
    assert r.status_code == 200 and r.json()["capexCode"] == "CPX-NB-1", r.text
    ids = r.json()["ids"]
    db.expire_all()
    assert {x.asset_id for x in db.query(CapexAsset).filter_by(project_id=p.id, role="new")} == set(ids)
    assert [x["id"] for x in capex.replacements(db, [old.id])[old.id]["replacedBy"]] == ids
    assert [x["id"] for x in capex.replacements(db, ids)[ids[0]]["replaces"]] == [old.id]
    d = json.loads(db.query(AuditLog).filter_by(action="spend.capex.assets").one().detail)
    assert d["code"] == "CPX-NB-1" and d["role"] == "new" and d["add"] == ids
    # 2 linked + 199 = 201 > 200, also in the preview
    many = _rows(*[f"LIM{i:05d}" for i in range(199)])
    for dry in (True, False):
        r = _post(admin, many, capexCode="CPX-NB-1", dryRun=dry)
        assert r.status_code == 400 and "200" in r.json()["detail"]
    assert _post(admin, many[:198], capexCode="CPX-NB-1").status_code == 200
    assert _count(db) == 3
    db.query(CapexProject).filter_by(id=p.id).update({CapexProject.status: "closed"})
    db.commit()
    for dry in (True, False):
        assert _post(admin, _rows("NEW00009"), capexCode="CPX-NB-1", dryRun=dry).status_code == 409
    assert _count(db) == 3


def test_failure_midway_writes_nothing(world, admin, monkeypatch):
    from app import dc_assets
    world["project"]()
    real, calls = dc_assets.save_manual, []

    def flaky(*a, **kw):
        calls.append(1)
        if len(calls) == 2:
            raise dc_assets.ImportError_("mã vừa bị lấy")
        return real(*a, **kw)
    monkeypatch.setattr(dc_assets, "save_manual", flaky)
    r = _post(admin, _rows("MID00001", "MID00002"), capexCode="CPX-NB-1", dryRun=False)
    db = world["db"]
    assert r.status_code == 400 and len(calls) == 2 and _count(db) == 0
    assert db.query(CapexAsset).count() == 0 and db.query(AuditLog).filter_by(action="dc_assets.receive").count() == 0


def test_set_assets_over_limit_keeps_the_removed_link(world, editor, monkeypatch):
    db, p = world["db"], world["project"]()
    a, b, c, d = (world["dev"](f"SET0000{i}") for i in range(4))
    db.add_all(CapexAsset(project_id=p.id, asset_id=x.id, role="new", created_by="t") for x in (a, b))
    db.commit()
    monkeypatch.setattr(capex, "MAX_ASSETS", 2)
    r = editor.put("/api/spend/capex/CPX-NB-1/assets", json={"role": "new", "add": [c.id, d.id], "remove": [a.id]})
    db.expire_all()
    assert r.status_code == 400 and {x.asset_id for x in db.query(CapexAsset)} == {a.id, b.id}


def test_permissions(world, admin, editor):
    world["project"]()
    assert _post(editor, _rows("PERM0001")).status_code == 403
    v = SpendVendor(name="NB Dell", name_norm="nb dell")
    world["db"].add(v)
    world["db"].commit()
    assert admin.put("/api/settings/features", json={"features": {"spend": False}}).status_code == 200
    try:
        assert _post(admin, _rows("PERM0001"), {**COMMON, "vendorId": v.id}).status_code == 403
        assert _post(admin, _rows("PERM0001"), capexCode="CPX-NB-1").status_code == 403
        assert _post(admin, _rows("PERM0001"), capexCode="CPX-NB-KHONGCO", dryRun=False).status_code == 403
        assert _post(admin, _rows("PERM0001")).status_code == 200
    finally:
        admin.put("/api/settings/features", json={"features": {"spend": True}})
    assert _count(world["db"]) == 0


def test_receive_defaults(world, admin, editor, app_):  # noqa: F811
    db = world["db"]
    p = world["project"](go_live_date=dt.date(2027, 3, 1))
    a, b = (SpendVendor(name=n, name_norm=n.lower()) for n in NAMES)
    db.add_all([a, b])
    db.commit()
    item = dict(project_id=p.id, category_id=_cat_id(), description="Máy chủ", vendor_id=a.id, amount_net=987654321, amount_gross=987654321)
    db.add_all([CapexItem(**item), CapexItem(**item)])
    old = world["dev"]("OLD00002", device_id="old-2", model="R640")
    db.add(CapexAsset(project_id=p.id, asset_id=old.id, role="replaced", created_by="t"))
    for n, status in (("1", "selected"), ("2", "closed"), ("3", "comparing")):
        req = QuoteRequest(code=f"BG-NB-{n}", title="t", capex_project_id=p.id, status="comparing", created_by="t")
        db.add(req)
        db.flush()
        q = Quotation(request_id=req.id, vendor_id=a.id, created_by="t")
        db.add(q)
        db.flush()
        db.add_all([QuotationLine(quotation_id=q.id, seq=1, line_type="item", description=f"Server {n}", model="R760", qty=2,
                                  unit_price=123456789, amount=246913578),
                    QuotationLine(quotation_id=q.id, seq=2, line_type="total", description="Tổng", amount=246913578)])
        if status != "comparing":
            req.status, req.selected_quotation_id = status, q.id
    db.commit()
    url = "/api/spend/capex/CPX-NB-1/receive-defaults"
    r = editor.get(url)
    assert r.status_code == 200, r.text
    assert r.json() == {"code": "CPX-NB-1", "name": "Mua máy NB", "vendorId": a.id, "vendorName": "NB Dell", "goLiveDate": "2027-03-01",
                        "newCount": 0, "replaced": [{"id": old.id, "deviceId": "old-2", "model": "R640"}],
                        "lines": [{"model": "R760", "description": "Server 1", "qty": 2.0},
                                  {"model": "R760", "description": "Server 2", "qty": 2.0}]}
    assert "123456789" not in r.text and "987654321" not in r.text
    assert _login(app_, "viewer1").get(url).status_code == 403
    db.add(CapexItem(**{**item, "vendor_id": b.id}))             # two vendors: no hint
    db.commit()
    assert editor.get(url).json()["vendorId"] is None
