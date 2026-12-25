"""DX-6: device lifecycle -> budget. capex_asset links old devices (replaced) and new ones (new) to a Capex project; plan lines
(frozen plan_assets) reach the devices by assetId / serial; the chain is read on the device profile, list, quotes and proposals."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import event

from app import dc_assets, dc_profile
from app.database import SessionLocal, engine
from app.models import AuditLog, DcAsset, User
from app.racks.models import DcRack
from app.spend import fiscal
from app.spend.models import BudgetPlan, BudgetPlanLine, CapexAsset, CapexProject, SpendCategory

from test_spend_opex import _cat_id, _login, admin, app_, editor  # noqa: F401  (fixtures)

TODAY = dt.date(2026, 12, 20)
YEAR = fiscal.fiscal_year(fiscal.today_vn(), 1) + 6        # a plan year no other test uses


@pytest.fixture()
def world(app_):  # noqa: F811
    db = SessionLocal()

    def wipe():
        db.rollback()
        db.query(AuditLog).filter(AuditLog.action.like("dc_assets.%") | AuditLog.action.like("spend.capex.%")).delete(synchronize_session=False)
        db.query(DcAsset).update({DcAsset.parent_id: None})
        db.query(DcAsset).delete()                       # capex_asset follows (ON DELETE CASCADE)
        db.query(DcRack).filter_by(name="T-RK-L1").delete()
        db.commit()
    wipe()

    def dev(key, serial="", **kw):
        a = DcAsset(**{"asset_key": f"sn:server:{key}", "category": "server", "device_id": key, "serial": serial or None,
                       "serial_key": serial.upper() if serial else None, **kw})
        db.add(a)
        db.flush()
        return a
    yield {"db": db, "dev": dev}
    wipe()
    db.close()


def _line(**kw):
    return NS(id=kw.pop("id"), plan_assets=json.dumps(kw.pop("els")) if "els" in kw else None)


# ---------------------------------------------------------------- D2
def test_plan_line_asset_ids(world):
    db, dev = world["db"], world["dev"]
    a = dev("a", "AAAA1111")
    b_old, b_new = dev("b-old", "BBBB2222", removed=True), dev("b-new", "BBBB2222")
    c1, c2 = dev("c1", "CCCC3333"), dev("c2", "CCCC3333")
    e = dev("e", "EEEE5555", removed=True)
    d = dev("d")                                          # no serial: only assetId reaches it
    db.commit()
    lines = [
        _line(id=1, els=[{"serial": None, "assetId": a.id},                     # assetId
                         {"serial": "bbbb 2222"},                                # serial → the live one of two
                         {"serial": "CCCC3333"},                                 # two live devices: ambiguous → skipped
                         {"serial": "unknown"},                                  # junk serial → skipped
                         {"serial": "ZZZZ9999"},                                 # nothing in the table → skipped
                         {"assetId": 987654, "serial": "AAAA1111"},              # device gone: falls back to serial (same device, no duplicate)
                         {"serial": "EEEE5555"},                                 # only a decommissioned one: still it (history)
                         {"serial": None, "assetId": d.id}]),
        _line(id=2),                                                             # no plan_assets
        _line(id=3, els=[{"serial": "AAAA1111"}, {"serial": None}]),
        _line(id=4, els=[{"serial": "BBBB2222", "assetId": b_old.id},             # renamed on re-import: follows the live row
                         {"serial": "EEEE5555", "assetId": e.id}]),              # decommissioned, no live twin: stays
    ]
    seen = []
    listener = lambda conn, cur, stmt, *x: seen.append(stmt) if "dc_assets" in stmt else None  # noqa: E731
    event.listen(engine, "before_cursor_execute", listener)
    try:
        ids, skipped = dc_assets.plan_line_asset_ids(db, lines)
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    assert len(seen) == 1                                                        # one dc_assets query for every line
    assert ids == {1: [a.id, b_new.id, e.id, d.id], 3: [a.id], 4: [b_new.id, e.id]} and skipped == {1: 3, 3: 1}
    assert c1.id not in ids[1] and c2.id not in ids[1] and b_old.id not in ids[1]


def test_plan_suggestions_carry_asset_id_even_without_serial(world):
    db, dev = world["db"], world["dev"]
    a = dev("old-1", "OLDS0001", acquired_on=dt.date(2015, 1, 1), business_function="TRADING")
    b = dev("old-2", acquired_on=dt.date(2015, 1, 1), business_function="TRADING")     # no serial
    db.commit()
    if not db.query(SpendCategory).filter(SpendCategory.active.is_(True)).first():
        pytest.skip("no spend category seeded")
    lines = [s for s in dc_assets.plan_suggestions(db, dt.date(2027, 1, 1), dt.date(2027, 12, 31), 60) if s["source"] == "replace"]
    els = [e for s in lines for e in s["planAssets"]]
    assert {(e["assetId"], e["serial"]) for e in els if e["assetId"] in (a.id, b.id)} == {(a.id, "OLDS0001"), (b.id, None)}


# ---------------------------------------------------------------- D3 apply
def _plan_with_line(db, els, title="Thay thế máy chủ TRADING", year=YEAR, version=1, status="approved", applied=None):
    plan = BudgetPlan(fiscal_year=year, version=version, name="KH", status=status, created_by="t", row_version=1)
    db.add(plan)
    db.flush()
    line = BudgetPlanLine(plan_id=plan.id, source="replace", source_id=els[0].get("assetId") or 1, source_code="x", kind="capex",
                          category_id=_cat_id(), title=title, start_date=dt.date(year, 3, 1), base_net=0, amount_net=100_000_000,
                          amount_gross=110_000_000, included=True, plan_assets=json.dumps(els), applied_code=applied)
    db.add(line)
    db.commit()
    return plan, line


def test_apply_replace_line_writes_capex_assets(world, app_):  # noqa: F811
    db, dev = world["db"], world["dev"]
    a, b = dev("a", "AAAA1111"), dev("b", "BBBB2222", removed=True)         # a decommissioned device is still linked (history)
    db.commit()
    plan, _ = _plan_with_line(db, [{"serial": "AAAA1111", "assetId": a.id}, {"serial": "BBBB2222"}, {"serial": "NOPE0000"}, {"serial": None}])
    out = _login(app_, "approver1").post(f"/api/spend/plans/{plan.id}/apply").json()["applied"]
    code = out["created"][0]
    assert code.startswith("CPX-") and out["skipped"] == ["Thay thế máy chủ TRADING: 2 thiết bị không ghép được vào dự án Capex"]
    db.expire_all()
    pid = db.query(CapexProject.id).filter_by(code=code).scalar()
    rows = db.query(CapexAsset.asset_id, CapexAsset.role, CapexAsset.created_by).filter_by(project_id=pid).order_by(CapexAsset.asset_id).all()
    assert rows == [(a.id, "replaced", "approver1"), (b.id, "replaced", "approver1")]
    assert _login(app_, "approver1").post(f"/api/spend/plans/{plan.id}/apply").json()["applied"]["created"] == []      # idempotent


# ---------------------------------------------------------------- D4 PUT assets
def _capex(editor):
    r = editor.post("/api/spend/capex", json={"name": "Thay máy chủ", "goLiveDate": "2026-06-15", "items": [
        {"categoryId": _cat_id("HW_SERVER"), "description": "2 máy chủ", "vendorName": "Dell Việt Nam", "amountNet": 100_000_000,
         "vatPct": 10, "coverageYears": 0}]})
    assert r.status_code == 200, r.text
    return r.json()["code"]


def test_put_assets_rules(world, app_, editor):  # noqa: F811
    db, dev = world["db"], world["dev"]
    old1, old2, removed = dev("old1", "OLD10001"), dev("old2", "OLD20002"), dev("gone", "GONE0003", removed=True)
    chassis = dev("chassis", "CHAS0004")
    comp = dev("ctrl", "CTRL0005", parent_id=chassis.id, slot="Ctrl A")
    new1 = dev("new1", "NEW10006")
    db.commit()
    code = _capex(editor)
    url = f"/api/spend/capex/{code}/assets"
    put = lambda body, c=editor: c.put(url, json=body)  # noqa: E731
    r = put({"role": "replaced", "add": [old1.id, old2.id, removed.id, old1.id]})
    assert r.status_code == 200, r.text
    got = r.json()["assets"]
    assert [x["deviceId"] for x in got["replaced"]] == ["old1", "old2", "gone"] and got["new"] == []
    assert got["replaced"][2]["removed"] is True and set(got["replaced"][0]) == {"id", "deviceId", "model", "serial", "removed", "rackId", "rackText", "ageMonths", "ageText"}
    assert put({"role": "replaced", "add": [old1.id]}).status_code == 200                      # already there: no duplicate
    assert db.query(CapexAsset).filter_by(role="replaced").count() == 3
    assert put({"role": "replaced", "add": [comp.id]}).status_code == 400                      # inner component
    assert put({"role": "replaced", "add": [987654]}).status_code == 400                       # unknown id
    assert put({"role": "new", "add": [old1.id]}).status_code == 400                           # not both roles in one project
    assert put({"role": "boss", "add": [new1.id]}).status_code == 400
    assert put({"role": "new", "add": ["1"]}).status_code == 400
    assert put({"role": "new", "add": [new1.id]}).json()["assets"]["new"][0]["deviceId"] == "new1"
    assert put({"role": "replaced", "remove": [removed.id, 55555]}).status_code == 200         # remove: no check on the id
    db.expire_all()
    assert {r.asset_id for r in db.query(CapexAsset).filter_by(role="replaced")} == {old1.id, old2.id}
    assert put({"role": "replaced", "add": list(range(10_000, 10_201))}).status_code == 400    # > 200 per role
    assert put({"role": "new", "add": [new1.id]}, _login(app_, "viewer1")).status_code == 403
    audit = [json.loads(x.detail) for x in db.query(AuditLog).filter_by(action="spend.capex.assets").order_by(AuditLog.id)]
    assert audit[0] == {"code": code, "role": "replaced", "add": [old1.id, old2.id, removed.id], "remove": []}
    assert audit[-1] == {"code": code, "role": "replaced", "add": [], "remove": [removed.id, 55555]}
    detail = editor.get(f"/api/spend/capex/{code}").json()["assets"]
    assert len(detail["replaced"]) == 2 and len(detail["new"]) == 1
    # a closed project is read-only
    p = db.query(CapexProject).filter_by(code=code).one()
    p.status = "closed"
    db.commit()
    assert put({"role": "new", "remove": [new1.id]}).status_code == 409


def test_capex_assets_rack_and_age_in_one_query(world, app_, editor):  # noqa: F811
    db, dev = world["db"], world["dev"]
    rack = DcRack(name="T-RK-L1")
    db.add(rack)
    db.flush()
    a = dev("n1", "NNNN0001", rack_id=rack.id, u_start=20, u_height=2, model="R760", acquired_on=dt.date(2025, 1, 15))
    db.commit()
    code = _capex(editor)
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "new", "add": [a.id]})
    row = editor.get(f"/api/spend/capex/{code}").json()["assets"]["new"][0]
    assert (row["rackId"], row["rackText"], row["model"]) == (rack.id, "T-RK-L1 · U20–21 · Cả thân", "R760")
    assert row["ageMonths"] == (fiscal.today_vn().year - 2025) * 12 + fiscal.today_vn().month - 1 - (fiscal.today_vn().day < 15)


# ---------------------------------------------------------------- D5 / D7 / D6
def _chain(db, dev):
    """old (in plan lines of two versions + Capex replaced) -> new; plus a second old one."""
    old, old2, new = dev("old", "OLD10001"), dev("old2", "OLD20002"), dev("new", "NEW10001")
    p1, _ = _plan_with_line(db, [{"serial": "OLD10001", "assetId": old.id}], version=1, status="superseded")
    p2, l2 = _plan_with_line(db, [{"serial": "OLD10001", "assetId": old.id}, {"serial": "OLD20002", "assetId": old2.id}], version=2, applied="CPX-2027-0001")
    cx = CapexProject(code="CPX-2027-0001", fiscal_year=YEAR, name="Thay máy", status="approved", created_by="t", row_version=1)
    db.add(cx)
    db.flush()
    from app.spend.models import CapexItem
    db.add(CapexItem(project_id=cx.id, category_id=_cat_id(), description="x", quantity=1, amount_net=200, amount_gross=220, vat_pct=10, coverage_years=0))
    db.add_all([CapexAsset(project_id=cx.id, asset_id=old.id, role="replaced"), CapexAsset(project_id=cx.id, asset_id=old2.id, role="replaced"),
                CapexAsset(project_id=cx.id, asset_id=new.id, role="new")])
    db.commit()
    return old, old2, new


def test_profile_lifecycle_with_and_without_spend(world, app_):  # noqa: F811
    db, dev = world["db"], world["dev"]
    old, _old2, new = _chain(db, dev)
    full = dc_profile.profile(db, User(username="v", spend_role="viewer"), old.id, None, TODAY)["lifecycle"]
    assert [x["deviceId"] for x in full["replacedBy"]] == ["new"] and full["replaces"] == [] and full["inPlan"] and full["hasCapex"]
    assert [(p["code"], p["status"], p["amountGross"], p["deviceCount"], p["appliedCode"]) for p in full["plans"]] == [
        (f"KH-{YEAR}-v2", "approved", 110_000_000, 2, "CPX-2027-0001")]                  # only the latest version of the year
    assert full["capex"] == [{"code": "CPX-2027-0001", "name": "Thay máy", "status": "approved", "statusLabel": full["capex"][0]["statusLabel"],
                              "amountGross": 220, "deviceCount": 2, "quoteCount": 0, "contractCount": 0}]
    back = dc_profile.profile(db, User(username="v", spend_role="viewer"), new.id, None, TODAY)["lifecycle"]
    assert [x["deviceId"] for x in back["replaces"]] == ["old", "old2"] and back["replacedBy"] == [] and not back["inPlan"] and back["hasCapex"]
    p = dc_profile.profile(db, User(username="n", spend_role="none"), old.id, None, TODAY)
    lc = p["lifecycle"]
    assert "plans" not in lc and "capex" not in lc and lc["inPlan"] and lc["hasCapex"] and [x["deviceId"] for x in lc["replacedBy"]] == ["new"]
    raw = json.dumps(p)
    assert "CPX-" not in raw and "KH-" not in raw


def test_listing_replaced_by_for_everyone(world, app_):  # noqa: F811
    db, dev = world["db"], world["dev"]
    _chain(db, dev)
    dev("solo", "SOLO0001")
    db.commit()
    for client in (_login(app_, "nobody1"), _login(app_, "viewer1")):
        r = client.get("/api/assets/dc")
        by = {i["deviceId"]: i for i in r.json()["items"]}
        assert by["old"]["replacedBy"] == [{"id": by["new"]["id"], "deviceId": "new"}] and by["old"]["replaces"] == []
        assert [x["deviceId"] for x in by["new"]["replaces"]] == ["old", "old2"] and by["solo"]["replacedBy"] == [] == by["solo"]["replaces"]
        assert "CPX-" not in r.text


def test_quote_and_proposal_detail_carry_capex_assets_but_ai_does_not(world, app_, editor, monkeypatch):  # noqa: F811
    from app.spend import ai
    from test_spend_proposals import KEY, template
    db, dev = world["db"], world["dev"]
    old, new = dev("OLDSECRET", "OLD10001", model="ModelSecretX"), dev("NEWSECRET", "NEW10001", model="ModelSecretY")
    db.commit()
    code = _capex(editor)
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "replaced", "add": [old.id]})
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "new", "add": [new.id]})
    want = {"replaced": [{"id": old.id, "deviceId": "OLDSECRET", "model": "ModelSecretX"}],
            "new": [{"id": new.id, "deviceId": "NEWSECRET", "model": "ModelSecretY"}]}
    q = editor.post("/api/spend/quotes", json={"title": "Báo giá máy chủ", "workstream": "network", "capexCode": code})
    assert q.status_code == 200, q.text
    assert q.json()["capexAssets"] == want
    assert editor.post("/api/spend/quotes", json={"title": "Không Capex", "workstream": "network"}).json()["capexAssets"] is None
    admin_ = _login(app_, "admin", "Admin12345!")
    tpl = admin_.post("/api/spend/proposals/templates", files={"file": ("mau-a.docx", template())}, data={"kind": "A", "name": "Mẫu A"}).json()
    sent = []
    monkeypatch.setattr(ai, "CALL", lambda cfg, key, messages: sent.append(messages[0]["content"]) or json.dumps({"intro": "ok", "sections": []}))
    admin_.put("/api/spend/proposals/ai", json={"provider": "anthropic", "apiKey": KEY, "allowExternal": True})
    p = editor.post("/api/spend/proposals", json={"kind": "A", "templateId": tpl["id"], "subject": "Thay máy chủ", "capexCode": code})
    assert p.status_code == 200, p.text
    assert p.json()["capexAssets"] == want
    g = editor.post(f"/api/spend/proposals/{p.json()['code']}/generate", json={})
    assert g.status_code == 200 and sent and code in sent[0]
    assert "OLDSECRET" not in sent[0] and "ModelSecretX" not in sent[0] and "NEWSECRET" not in sent[0] and "capexAssets" not in sent[0]   # A4


# ---------------------------------------------------------------- D9 / D10 / D11
def test_reimport_rename_repoints_capex_links(world, app_, editor):  # noqa: F811
    db, dev = world["db"], world["dev"]
    old = dev("old-name", "RENM0001", sheet="S")
    db.commit()
    code = _capex(editor)
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "replaced", "add": [old.id]})
    parsed = {"rows": [{"sheet": "S", "row": 2, "category": "server", "business": "", "bizType": "", "env": "", "deviceId": "new-name",
                        "brand": "", "model": "", "serial": "RENM0001", "serialKey": "RENM0001", "assetTag": "", "acquiredOn": None,
                        "location": "", "qty": 1, "removed": False, "notes": "", "key": "sn:server:RENM0001:new-name", "kind": None}],
              "errors": [], "sheets": [{"category": "server"}]}
    p = dc_assets.plan(db, parsed, True)
    assert [(r["deviceId"], o.id) for r, o in p["carry"]] == [("new-name", old.id)]         # carried only because of the Capex link
    dc_assets.apply(db, p, "t")
    db.commit()
    db.expire_all()
    new = db.query(DcAsset).filter_by(asset_key="sn:server:RENM0001:new-name").one()
    assert [(r.asset_id, r.role) for r in db.query(CapexAsset)] == [(new.id, "replaced")]
    assert [x["deviceId"] for x in editor.get(f"/api/spend/capex/{code}").json()["assets"]["replaced"]] == ["new-name"]


def test_deleting_a_device_or_a_capex_cleans_the_links(world, app_, admin, editor):  # noqa: F811
    db, dev = world["db"], world["dev"]
    a, b = dev("da", "DELA0001"), dev("db", "DELB0002")
    db.commit()
    code, code2 = _capex(editor), _capex(editor)
    for c in (code, code2):
        editor.put(f"/api/spend/capex/{c}/assets", json={"role": "replaced", "add": [a.id]})
    editor.put(f"/api/spend/capex/{code2}/assets", json={"role": "new", "add": [b.id]})
    assert admin.delete(f"/api/assets/dc/{a.id}").status_code == 200
    assert db.query(CapexAsset).filter_by(asset_id=a.id).count() == 0 and db.query(CapexAsset).filter_by(asset_id=b.id).count() == 1
    d = json.loads(db.query(AuditLog).filter_by(action="dc_assets.delete").order_by(AuditLog.id.desc()).first().detail)
    assert d["capex"] == sorted([code, code2])
    assert admin.delete(f"/api/spend/capex/{code2}").status_code == 200
    assert db.query(CapexAsset).count() == 0
    assert db.get(DcAsset, b.id) is not None                                               # the device stays


def test_config_backup_keeps_links_and_old_file_without_the_table(world, app_, admin, editor):  # noqa: F811
    from app.config_backup import export
    from test_config_backup_restore import PASS, _count, _empty, _post, _rebuild
    db, dev = world["db"], world["dev"]
    a, n = dev("ba", "BKPA0001"), dev("bn", "BKPN0002")
    db.commit()
    code = _capex(editor)
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "replaced", "add": [a.id]})
    editor.put(f"/api/spend/capex/{code}/assets", json={"role": "new", "add": [n.id]})
    s = SessionLocal()
    data = export.build(s, PASS)
    s.close()
    import io
    import zipfile
    m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("manifest.json"))
    assert "capex_asset" in {t["name"] for t in m["tables"]}
    old_file = _rebuild(data, drop=["tables/capex_asset.json"], manifest={"tables": [t for t in m["tables"] if t["name"] != "capex_asset"]})
    try:
        _empty()
        assert _count(CapexAsset) == 0
        assert _post(admin, "restore", data).status_code == 200
        db.expire_all()
        assert sorted((r.role, db.get(DcAsset, r.asset_id).device_id) for r in db.query(CapexAsset)) == [("new", "bn"), ("replaced", "ba")]
        r = _post(admin, "restore", old_file, overwrite="true")                             # D11: a file without the table, over links
        assert r.status_code == 200, r.text
        assert _count(CapexAsset) == 0 and _count(CapexProject) == 1
    finally:
        _empty()


def test_deleted_device_comes_back_once_with_its_links(world, app_, admin, editor):  # noqa: F811
    from app.models import CacheEntry
    db, dev = world["db"], world["dev"]
    a = dev("ua", "UNDA0001", notes="Giữ cho dự án X", decision="extend", decision_reason="good", power_w=750, u_start=5, u_height=2)
    kid, moved, other = dev("uk", "UNDK0001", parent_id=a.id), dev("um", "UNDM0001", parent_id=a.id), dev("uo", "UNDO0001")
    rack = DcRack(name="T-RK-L1", u_count=42)
    db.add(rack)
    db.flush()
    a.rack_id = rack.id
    db.commit()
    aid, kid_id, moved_id, other_id = a.id, kid.id, moved.id, other.id
    code, gone = _capex(editor), _capex(editor)
    for c in (code, gone):
        editor.put(f"/api/spend/capex/{c}/assets", json={"role": "replaced", "add": [aid]})
    assert admin.post(f"/api/assets/dc/{aid}/restore").status_code == 409                   # nothing deleted yet
    assert admin.delete(f"/api/assets/dc/{aid}").status_code == 200
    assert admin.delete(f"/api/spend/capex/{gone}").status_code == 200                      # its link is not brought back
    db.expire_all()
    db.query(DcRack).filter_by(name="T-RK-L1").delete()                                     # optional reference gone: comes back empty
    db.get(DcAsset, moved_id).parent_id = other_id                                          # got another parent meanwhile: left alone
    db.commit()
    assert editor.post(f"/api/assets/dc/{aid}/restore").status_code == 403
    assert admin.post(f"/api/assets/dc/{aid}/restore").json() == {"ok": True, "id": aid}
    db.expire_all()
    a = db.get(DcAsset, aid)
    assert (a.device_id, a.notes, a.decision, a.power_w, a.u_start, a.u_height, a.rack_id) == ("ua", "Giữ cho dự án X", "extend", 750, None, None, None)
    assert (db.get(DcAsset, kid_id).parent_id, db.get(DcAsset, moved_id).parent_id) == (aid, other_id)
    assert [x["deviceId"] for x in editor.get(f"/api/spend/capex/{code}").json()["assets"]["replaced"]] == ["ua"]
    assert db.query(CapexAsset).filter_by(asset_id=aid).count() == 1
    assert admin.post(f"/api/assets/dc/{aid}/restore").status_code == 409                   # once
    # the same tag / serial was imported again: refused, nothing written, the copy is still there for a retry
    admin.delete(f"/api/assets/dc/{aid}")
    twin = dev("ua", "UNDA0001")
    twin.id = aid + 1000
    db.commit()
    r = admin.post(f"/api/assets/dc/{aid}/restore")
    assert r.status_code == 409 and "cùng asset tag" in r.json()["detail"]
    db.expire_all()
    db.delete(db.get(DcAsset, aid + 1000))
    db.commit()
    kept = db.query(CacheEntry).filter_by(key=f"undo.dc_asset.{aid}").one()
    kept.computed_at -= dt.timedelta(hours=25)
    db.commit()
    assert admin.post(f"/api/assets/dc/{aid}/restore").status_code == 409                   # past 24 hours
    db.query(CacheEntry).filter(CacheEntry.key.like("undo.%")).delete()
    db.commit()
