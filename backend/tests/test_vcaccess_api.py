"""N4-2: vCenter access service + API — demo sync, admin only, confirm clears V03, store keep / clear semantics."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest

from app.database import SessionLocal
from app.vcaccess import service
from app.vcaccess.models import VcAccessState, VcPermReview, VcPermState
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

KEYS = ["vca1", "vca2"]


def _clean(db):
    for m in (VcPermReview, VcPermState, VcAccessState):
        db.query(m).delete()
    db.commit()


@pytest.fixture()
def synced(app_, monkeypatch):  # noqa: F811
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    db = SessionLocal()
    _clean(db)
    for k in KEYS:
        assert scheduler.sync_vcenter(db, VCenterConfig(k, k, "demo", 443, "u", "p", False, demo=True), get_settings()).status == "ok"
    monkeypatch.setattr(service, "get_settings", lambda: NS(vcenters=lambda: [NS(key=k, name=k.upper(), platform="vmware") for k in KEYS]))
    yield db
    _clean(db)
    db.close()


def test_report_admin_only_and_v01_on_second_vcenter(synced, admin, app_):  # noqa: F811
    r = admin.get("/api/vcaccess")
    assert r.status_code == 200
    d = r.json()
    assert d["grants"] and d["note"].startswith("Không gồm Global Permission")
    assert [(v["key"], v["icoStatus"]) for v in d["vcenters"]] == [("vca1", "ok"), ("vca2", "bad")]
    assert {f["vcenterKey"] for f in d["findings"] if f["rule"] == "V01"} == {"vca2"}
    assert any(f["rule"] == "V03" for f in d["findings"]) and any(f["rule"] == "V02" for f in d["findings"])
    assert _login(app_, "viewer1").get("/api/vcaccess").status_code == 403
    assert _login(app_, "viewer1").post("/api/vcaccess/confirm", json={"ids": [1]}).status_code == 403


def test_confirm_removes_v03_of_that_row(synced, admin):
    before = admin.get("/api/vcaccess?vcenter=vca1").json()
    row = next(g for g in before["grants"] if any(c.startswith("V03") for c in g["findings"]))
    assert admin.post("/api/vcaccess/confirm", json={"ids": [row["id"], 999999], "note": "ok"}).json() == {"confirmed": 1}
    after = admin.get("/api/vcaccess?vcenter=vca1").json()
    g = next(x for x in after["grants"] if x["id"] == row["id"])
    assert g["review"]["status"] == "confirmed" and not any(c.startswith("V03") for c in g["findings"])
    assert after["summary"]["V03"] == before["summary"]["V03"] - 1
    assert admin.post("/api/vcaccess/confirm", json={"ids": []}).status_code == 422


def test_store_clears_without_key_and_keeps_on_none(synced):
    db = synced
    n = db.query(VcPermState).filter_by(vcenter_key="vca1").count()
    assert n > 0
    service.store(db, "vca1", {"permissions": None})
    assert db.query(VcPermState).filter_by(vcenter_key="vca1").count() == n
    service.store(db, "vca1", {})
    db.commit()
    assert db.query(VcPermState).filter_by(vcenter_key="vca1").count() == 0 and db.get(VcAccessState, "vca1") is None


def test_unchecked_ico_keeps_last_check_until_26_hours(synced):
    from app.vcenter.demo_generator import collect_permissions
    db = synced
    base = dt.datetime(2026, 12, 12, 8)
    perm = collect_permissions(NS(key="vca2"), [], [])
    assert perm["icoExtra"]
    service.store(db, "vca2", {"permissions": perm}, base)
    service.store(db, "vca2", {"permissions": {**perm, "icoExtra": None, "icoNote": "thiếu quyền"}}, base + dt.timedelta(hours=3))
    db.commit()
    v = next(x for x in service.report(db, base + dt.timedelta(hours=4))["vcenters"] if x["key"] == "vca2")
    assert v["icoStatus"] == "bad" and v["icoNote"] == "thiếu quyền" and v["icoCheckedAt"].startswith("2026-12-12T08")
    old = service.report(db, base + dt.timedelta(hours=27))
    assert next(x for x in old["vcenters"] if x["key"] == "vca2")["icoStatus"] == "unknown" and old["summary"]["V01"] == 0
    service.store(db, "vca1", {}, base)
    service.store(db, "vca1", {"permissions": {**perm, "icoExtra": None}}, base)      # never checked
    db.commit()
    assert next(x for x in service.report(db, base)["vcenters"] if x["key"] == "vca1")["icoStatus"] == "unknown"
