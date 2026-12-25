"""POST /api/assets/dc/bulk-update — sửa hàng loạt Thiết bị Data Center."""
import datetime as dt
import json

import pytest

from app.database import SessionLocal
from app.models import AuditLog, DcAsset, DcAssetKind
from app.racks.models import DcRack, DcSite

import test_spend_opex as _base

_login, admin, app_ = _base._login, _base.admin, _base.app_     # shared fixtures

URL = "/api/assets/dc/bulk-update"


@pytest.fixture()
def devs(app_):  # noqa: F811
    db = SessionLocal()

    def wipe():
        db.rollback()
        db.query(AuditLog).filter(AuditLog.action == "dc_assets.bulk_update").delete()
        for m in (DcAsset, DcAssetKind, DcRack, DcSite):
            db.query(m).delete()
        db.commit()
    wipe()
    db.add(DcAssetKind(code="SW", name="Switch", grp="NET", category="network"))
    db.add(DcSite(code="DC", name="DC chính"))
    db.flush()
    site = db.query(DcSite).one().id
    rack = DcRack(name="R1", site_id=site)
    db.add(rack)
    db.flush()
    rows = [
        DcAsset(asset_key="tag:T1", category="server", device_id="srv1", asset_tag="T1", env="PROD", rack_id=rack.id,
                acquired_on=dt.date(2019, 1, 1), notes="a"),
        DcAsset(asset_key="sn:server:S2:srv2", category="server", device_id="srv2", env="UAT", notes=None),
        DcAsset(asset_key="sn:server:S3:srv3", category="server", device_id="srv3", env="DEV", notes="x" * 480),
        DcAsset(asset_key="sn:server:S4:srv4", category="server", device_id="srv4", env="PROD", brand="Dell"),
    ]
    db.add_all(rows)
    db.commit()
    ids = [r.id for r in rows]
    yield {"ids": ids, "site": site, "db": db}
    wipe()
    db.close()


def _row(db, i):
    db.expire_all()
    return db.get(DcAsset, i)


def test_apply_env_and_kind(admin, devs):
    db, ids = devs["db"], devs["ids"]
    r = admin.post(URL, json={"ids": ids[:3], "fields": {"env": "prod", "kind": "sw"}, "dryRun": False})
    d = r.json()
    old = {c["id"]: c["changes"]["env"][0] for c in d.pop("changes")}      # what was really replaced: the page's Undo writes it back
    assert r.status_code == 200 and d == {"updated": 3, "unchanged": 0, "missing": 0} and (old[ids[0]], old[ids[2]]) == ("PROD", "DEV")
    for i in ids[:3]:
        a = _row(db, i)
        assert (a.env, a.kind, a.updated_by) == ("prod", "SW", "admin")
    assert (_row(db, ids[3]).env, _row(db, ids[3]).kind, _row(db, ids[3]).brand) == ("PROD", None, "Dell")
    assert _row(db, ids[0]).notes == "a" and _row(db, ids[1]).category == "server"      # fields not enabled stay
    a = _row(db, ids[1])
    assert a.asset_key == "sn:server:S2:srv2"
    audits = db.query(AuditLog).filter(AuditLog.action == "dc_assets.bulk_update").all()
    d = json.loads(audits[0].detail)
    assert len(audits) == 1 and d["count"] == 3 and d["fields"] == {"env": "prod", "kind": "SW"}
    assert d["old"][str(ids[0])] == {"env": "PROD", "kind": None} and d["old"][str(ids[2])]["env"] == "DEV"
    assert len(d["old"]) == 3
    # the same values again: nothing to change
    assert admin.post(URL, json={"ids": ids[:3], "fields": {"env": "prod", "kind": "SW"}}).json()["unchanged"] == 3


def test_dry_run_and_empty_to_none(admin, devs):
    db, ids = devs["db"], devs["ids"]
    r = admin.post(URL, json={"ids": ids + [999999], "fields": {"env": ""}, "dryRun": True}).json()
    assert r["missing"] == 1 and r["unchanged"] == 0 and len(r["changes"]) == 4
    assert {"env": ["PROD", None]} in [c["changes"] for c in r["changes"]]
    assert _row(db, ids[0]).env == "PROD" and db.query(AuditLog).filter_by(action="dc_assets.bulk_update").count() == 0
    admin.post(URL, json={"ids": ids, "fields": {"env": ""}})
    assert all(_row(db, i).env is None for i in ids)


def test_notes_modes(admin, devs):
    db, ids = devs["db"], devs["ids"]
    body = {"ids": [ids[0]], "fields": {"notes": "b"}}
    admin.post(URL, json=body)
    assert _row(db, ids[0]).notes == "a; b"
    r = admin.post(URL, json=body).json()
    assert r["unchanged"] == 1 and _row(db, ids[0]).notes == "a; b"                  # no double append
    admin.post(URL, json={**body, "notesMode": "replace"})
    assert _row(db, ids[0]).notes == "b"
    admin.post(URL, json={"ids": [ids[1]], "fields": {"notes": "n"}})
    assert _row(db, ids[1]).notes == "n"                                             # empty old: no separator
    r = admin.post(URL, json={"ids": [ids[2]], "fields": {"notes": "y" * 40}})
    assert r.status_code == 400 and "srv3" in r.json()["detail"] and _row(db, ids[2]).notes == "x" * 480


def test_validation_errors_leave_db_untouched(admin, devs):
    db, ids = devs["db"], devs["ids"]
    for fields, text in (({"category": "nope"}, "nhóm"), ({"category": ""}, "nhóm"), ({"kind": "ZZ", "env": "x"}, "Loại"),
                         ({"siteId": 9999, "env": "x"}, "Site"), ({"acquiredOn": ""}, "không được để trống"),
                         ({"acquiredOn": "31/02/2020"}, "không hợp lệ"), ({"model": "m"}, "Trường không"), ({}, "Bật ít nhất")):
        r = admin.post(URL, json={"ids": ids, "fields": fields})
        assert r.status_code == 400 and text in r.json()["detail"], (fields, r.text)
    assert admin.post(URL, json={"ids": ids, "fields": {"env": "x"}, "notesMode": "zz"}).status_code == 400
    assert admin.post(URL, json={"ids": list(range(1, 2002)), "fields": {"env": "x"}}).status_code == 400
    assert admin.post(URL, json={"ids": ["x"], "fields": {"env": "x"}}).status_code == 400
    assert admin.post(URL, json={"ids": [True], "fields": {"env": "x"}}).status_code == 400
    assert admin.post(URL, json={"ids": [], "fields": {"env": "x"}}).status_code == 400
    assert [_row(db, i).env for i in ids] == ["PROD", "UAT", "DEV", "PROD"]


def test_non_admin_forbidden(app_, devs):
    assert _login(app_, "viewer1").post(URL, json={"ids": devs["ids"], "fields": {"env": "x"}}).status_code == 403
    assert _login(app_, "editor1").post(URL, json={"ids": devs["ids"], "fields": {"env": "x"}}).status_code == 403


def test_category_keeps_asset_key_and_site_acquired(admin, devs):
    db, ids = devs["db"], devs["ids"]
    r = admin.post(URL, json={"ids": [ids[1]], "fields": {"category": "storage"}})
    a = _row(db, ids[1])
    assert r.json()["updated"] == 1 and a.category == "storage" and a.asset_key == "sn:server:S2:srv2"
    r = admin.post(URL, json={"ids": ids, "fields": {"siteId": str(devs["site"]), "acquiredOn": "01/02/2020"}})
    assert r.json()["updated"] == 4 and _row(db, ids[0]).site_id == devs["site"]
    assert _row(db, ids[0]).acquired_on == dt.date(2020, 2, 1) and _row(db, ids[0]).asset_key == "tag:T1"


def test_warnings(admin, devs):
    ids = devs["ids"]
    r = admin.post(URL, json={"ids": ids, "fields": {"siteId": devs["site"], "kind": "SW"}, "dryRun": True}).json()
    # srv1: tag + rack -> recode + rackSite; the others have no tag / rack
    assert r["warnings"] == {"plan": 0, "rackSite": 1, "cmdbGroup": 0, "recode": 1, "component": 0}
    r = admin.post(URL, json={"ids": ids, "fields": {"category": "network"}, "dryRun": True}).json()
    assert r["warnings"]["cmdbGroup"] == 4
    # srv1 acquired 2019: age >= limit - 12 months at any limit <= 5 years + 12 months
    r = admin.post(URL, json={"ids": ids, "fields": {"business": "DB"}, "dryRun": True}).json()
    assert r["warnings"]["plan"] == 1


def test_gate2_edges(admin, devs):
    db, ids = devs["db"], devs["ids"]
    far = (dt.date.today() + dt.timedelta(days=400)).strftime("%d/%m/%Y")
    assert "quá xa" in admin.post(URL, json={"ids": ids, "fields": {"acquiredOn": far}}).json()["detail"]
    assert admin.post(URL, json={"ids": ids, "fields": {"env": "x"}, "dryRun": "true"}).status_code == 400
    assert admin.post(URL, json={"ids": [ids[1], ids[1]], "fields": {"env": "QA"}}).json()["updated"] == 1   # duplicates count once
    # nothing changes: no audit row
    n = db.query(AuditLog).filter_by(action="dc_assets.bulk_update").count()
    assert admin.post(URL, json={"ids": [ids[1]], "fields": {"env": "QA"}}).json() == {"updated": 0, "unchanged": 1, "missing": 0}
    assert db.query(AuditLog).filter_by(action="dc_assets.bulk_update").count() == n
    # audit keeps the full old note and the old date (ISO)
    admin.post(URL, json={"ids": [ids[0]], "fields": {"notes": "b", "acquiredOn": "01/01/2021"}})
    d = json.loads(db.query(AuditLog).filter_by(action="dc_assets.bulk_update").order_by(AuditLog.id.desc()).first().detail)
    assert d["old"][str(ids[0])] == {"notes": "a", "acquiredOn": "2019-01-01"}
    # a component (has a parent): its age follows the parent, counted apart, never in "plan"
    a = _row(db, ids[3])
    a.parent_id = ids[1]
    db.commit()
    r = admin.post(URL, json={"ids": [ids[3]], "fields": {"acquiredOn": "01/01/2015"}, "dryRun": True}).json()
    assert r["warnings"]["component"] == 1 and r["warnings"]["plan"] == 0
