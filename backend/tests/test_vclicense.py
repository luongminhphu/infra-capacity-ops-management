"""R3-3: vSphere license storage (replace per vCenter, None keeps, missing clears), savepoint isolation, report + API."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app import data_access
from app.database import SessionLocal
from app.vclicense import service
from app.vclicense.models import VcLicenseAssign, VcLicenseState
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 12, 14)
RAW = "AAAAA-BBBBB-CCCCC-DDDDD-ZQ9X7"


def _lic(kid, tail, total, used, exp=None, ev=False, ed="esx.vsphere8EnterprisePlus"):
    return {"keyId": kid, "keyTail": tail, "name": "n" * 300, "editionKey": ed, "costUnit": "core",
            "total": total, "used": used, "expiresAt": exp, "eval": ev}


def _extras(*lics, assigns=()):
    return {"licenses": {"licenses": list(lics), "assignments": list(assigns)}}


@pytest.fixture()
def db(app_):  # noqa: F811
    s = SessionLocal()
    for m in (VcLicenseAssign, VcLicenseState):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (VcLicenseAssign, VcLicenseState):
        s.query(m).delete()
    s.commit()
    s.close()


def _counts(db):
    return db.query(VcLicenseState).count(), db.query(VcLicenseAssign).count()


def test_store_replace_none_keeps_missing_clears(db):
    a = [{"entityId": "host-1", "entityName": "esx1", "kind": "host", "keyId": "k1"},
         {"entityId": "host-1", "entityName": "esx1", "kind": "host", "keyId": "k1"},      # duplicate: dropped
         {"entityId": "x", "entityName": "y", "kind": "weird", "keyId": "k1"}]
    assert service.store(db, "v1", _extras(_lic("k1", "AB12C", 100, 10), _lic("k2", None, 0, 0, ev=True, ed="eval"), assigns=a), NOW) == 2
    service.store(db, "v2", _extras(_lic("k1", "AB12C", 100, 10)), NOW)
    db.commit()
    assert _counts(db) == (3, 2)
    assert db.query(VcLicenseAssign).filter_by(vcenter_key="v1").count() == 2
    assert db.query(VcLicenseAssign).filter_by(entity_id="x").one().kind == "other"
    assert len(db.query(VcLicenseState).filter_by(key_id="k1", vcenter_key="v1").one().name) == 255
    service.store(db, "v1", {"licenses": None}, NOW)           # read failed: keep
    assert db.query(VcLicenseState).filter_by(vcenter_key="v1").count() == 2
    service.store(db, "v1", _extras(_lic("k9", "ZZ", 5, 1)), NOW)   # replaced
    assert [r.key_id for r in db.query(VcLicenseState).filter_by(vcenter_key="v1")] == ["k9"]
    assert db.query(VcLicenseAssign).filter_by(vcenter_key="v1").count() == 0
    service.store(db, "v1", {}, NOW)                           # key missing: source without licenses
    db.commit()
    assert db.query(VcLicenseState).filter_by(vcenter_key="v1").count() == 0
    assert db.query(VcLicenseState).filter_by(vcenter_key="v2").count() == 1


def test_store_failure_in_savepoint_keeps_the_rest(db):
    from app.models import AppSetting
    db.add(AppSetting(key="r3.probe", value="1"))
    try:
        with db.begin_nested():
            service.store(db, "v1", {"licenses": {"licenses": [{"no": "keyId"}], "assignments": []}}, NOW)
    except Exception:  # noqa: BLE001 — the scheduler logs the type and carries on
        pass
    db.commit()
    assert db.get(AppSetting, "r3.probe") is not None
    db.delete(db.get(AppSetting, "r3.probe"))
    db.commit()


def _fake(monkeypatch, hosts):
    monkeypatch.setattr(service, "get_settings", lambda: NS(vmware_vcenters=lambda: [NS(key="v1"), NS(key="v2"), NS(key="v3")]))
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys, include_import=True, runs=None: (hosts, [], []))


def _seed(db):
    exp = (NOW + dt.timedelta(days=20)).isoformat() + "Z"
    host = lambda i, k: {"entityId": f"host-{i}", "entityName": f"esx{i}", "kind": "host", "keyId": k}
    ent = _lic("esx.vsphere8EnterprisePlus:AB12C", "AB12C", 512, 384)
    service.store(db, "v1", _extras(ent, _lic("eval:eval", None, 0, 0, ev=True, ed="eval"), _lic("e2:ZZ", "ZZ", 64, 8, exp=exp),
                                    assigns=[host(1, ent["keyId"]), host(2, "eval:eval")]), NOW)
    service.store(db, "v2", _extras(ent, assigns=[host(3, ent["keyId"])]), NOW)     # Linked Mode: same key, same numbers
    db.commit()    # v3 has nothing: not read yet


def test_report_merge_eval_host_unread(db, monkeypatch):
    _seed(db)
    hosts = [{"vcenterKey": "v1", "host": "esx1", "cluster": "c", "status": "connected"},
             {"vcenterKey": "v1", "host": "esx2", "cluster": "c", "status": "connected"},
             {"vcenterKey": "v3", "host": "esx9", "cluster": "c", "status": "connected"}]
    _fake(monkeypatch, hosts)
    r = service.report(db, None, now=NOW)
    ent = next(k for k in r["keys"] if k["keyTail"] == "AB12C")
    assert (ent["total"], ent["used"], ent["vcenters"], ent["linked"]) == (512, 384, ["v1", "v2"], True)
    assert ent["hostCount"] == 2 and ent["level"] == "ok"
    assert [(h["vcenterKey"], h["host"], h["reason"]) for h in r["unlicensed"]["hosts"]] == [("v1", "esx2", "Đang dùng thử")]
    assert r["unlicensed"]["unread"] == ["v3"]
    assert [(v["key"], v["read"]) for v in r["vcenters"]] == [("v1", True), ("v2", True), ("v3", False)]
    assert r["hostCount"] == 3
    assert next(k for k in r["keys"] if k["keyTail"] == "ZZ")["level"] == "bad"      # 20 days left
    assert r["level"] == "bad"
    json.dumps(r)
    assert RAW not in json.dumps(r)


def test_api_scope_feature_and_no_raw_key(db, admin, monkeypatch, app_):  # noqa: F811
    _seed(db)
    _fake(monkeypatch, [])
    d = admin.get("/api/licensing/vsphere").json()
    assert {k["keyTail"] for k in d["keys"]} == {"AB12C", "ZZ", None}
    assert all("licenseKey" not in k and "key" not in k for k in d["keys"])
    assert [v["key"] for v in admin.get("/api/licensing/vsphere?vcenter=v2").json()["vcenters"]] == ["v2"]
    assert _login(app_, "viewer1").get("/api/licensing/vsphere").status_code == 200
    admin.put("/api/settings/features", json={"features": {"license": False}})
    try:
        assert admin.get("/api/licensing/vsphere").status_code in (403, 404)
    finally:
        admin.put("/api/settings/features", json={"features": {"license": True}})
