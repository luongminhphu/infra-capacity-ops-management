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
    assert _login(app_, "viewer1").post("/api/vcaccess/confirm", json={"items": [{"id": 1, "grantHash": "x"}]}).status_code == 403


def test_confirm_removes_v03_of_that_row(synced, admin):
    db = synced
    before = admin.get("/api/vcaccess?vcenter=vca1").json()
    row = next(g for g in before["grants"] if any(c.startswith("V03") for c in g["findings"]))
    assert service.confirm(db, [(row["id"], row["grantHash"]), (999999, "x")], "admin", "ok") == {"confirmed": 1, "skipped": 1}
    db.commit()
    after = admin.get("/api/vcaccess?vcenter=vca1").json()
    g = next(x for x in after["grants"] if x["id"] == row["id"])
    assert g["review"]["status"] == "confirmed" and not any(c.startswith("V03") for c in g["findings"])
    assert after["summary"]["V03"] == before["summary"]["V03"] - 1


def test_confirm_skips_hash_mismatch_and_stale(synced):
    db = synced
    row = db.query(VcPermState).filter_by(vcenter_key="vca1").first()
    assert service.confirm(db, [(row.id, "deadbeef")], "a", "") == {"confirmed": 0, "skipped": 1}
    st = db.get(VcAccessState, "vca1")
    st.captured_at = dt.datetime.utcnow() - dt.timedelta(hours=27)
    db.commit()
    assert service.confirm(db, [(row.id, row.grant_hash)], "a", "") == {"confirmed": 0, "skipped": 1}


def test_store_keeps_ids_and_first_seen_across_syncs(synced):
    from app.vcenter.demo_generator import collect_permissions
    db = synced
    perm = collect_permissions(NS(key="vca1"), [], [])
    t = dt.datetime(2026, 12, 1)
    service.store(db, "vca1", {"permissions": perm, "vcenterUuid": "u1"}, t)
    ids = {r.id: r.first_seen for r in db.query(VcPermState).filter_by(vcenter_key="vca1")}
    service.store(db, "vca1", {"permissions": perm, "vcenterUuid": "u1"}, t + dt.timedelta(days=1))
    db.commit()
    assert {r.id: r.first_seen for r in db.query(VcPermState).filter_by(vcenter_key="vca1")} == ids
    service.store(db, "vca1", {"permissions": perm, "vcenterUuid": "u2"}, t + dt.timedelta(days=2))   # other vCenter behind the key
    db.commit()
    assert {r.first_seen for r in db.query(VcPermState).filter_by(vcenter_key="vca1")} == {t + dt.timedelta(days=2)}


def test_other_ico_user_does_not_inherit_check_and_empty_read_keeps_state(synced):
    from app.vcenter.demo_generator import collect_permissions
    db = synced
    perm = collect_permissions(NS(key="vca2"), [], [])
    t = dt.datetime(2026, 12, 12, 8)
    service.store(db, "vca2", {"permissions": perm}, t)
    n = db.query(VcPermState).filter_by(vcenter_key="vca2").count()
    assert service.store(db, "vca2", {"permissions": {**perm, "permissions": []}}, t) == 0
    assert service.store(db, "vca2", {"permissions": {**perm, "roles": []}}, t) == 0
    assert db.query(VcPermState).filter_by(vcenter_key="vca2").count() == n
    service.store(db, "vca2", {"permissions": {**perm, "user": "OTHER\\x", "icoExtra": None}}, t)
    db.commit()
    assert next(v for v in service.report(db, t)["vcenters"] if v["key"] == "vca2")["icoStatus"] == "unknown"
    service.store(db, "vca2", {"permissions": {**perm, "user": perm["user"].upper(), "icoExtra": ["X.Y"]}}, t)
    service.store(db, "vca2", {"permissions": {**perm, "user": perm["user"].lower(), "icoExtra": None}}, t)
    db.commit()
    assert next(v for v in service.report(db, t)["vcenters"] if v["key"] == "vca2")["icoStatus"] == "bad"


def test_review_day_is_vietnam_day(synced):
    db = synced
    row = db.query(VcPermState).filter_by(vcenter_key="vca1", kind="person").first()
    row.first_seen = dt.datetime(2026, 1, 1)
    at = dt.datetime(2026, 6, 14, 17, 30)               # 00:30 on 15/06 in Vietnam
    db.get(VcAccessState, "vca1").captured_at = at
    service.confirm(db, [(row.id, row.grant_hash)], "a", "", at)
    db.commit()

    def status(now):
        g = next(x for x in service.report(db, now, "vca1")["grants"] + service.report(db, now, "vca1")["builtin"] if x["id"] == row.id)
        return g["review"]["status"]
    day183 = dt.datetime(2026, 12, 15, 5)               # 15/06 + 183 days, VN
    assert status(day183) != "expired"
    assert (dt.date(2026, 12, 16) - dt.date(2026, 6, 15)).days == 184
    assert status(dt.datetime(2026, 12, 16, 5)) == "expired"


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


def test_confirm_over_http(synced, admin):  # noqa: F811
    row = next(g for g in admin.get("/api/vcaccess?vcenter=vca1").json()["grants"] if any(c.startswith("V03") for c in g["findings"]))
    r = admin.post("/api/vcaccess/confirm", json={"items": [{"id": row["id"], "grantHash": row["grantHash"]}, {"id": 999999, "grantHash": "old"}], "note": "ok"})
    assert r.status_code == 200 and r.json() == {"confirmed": 1, "skipped": 1}
    assert admin.post("/api/vcaccess/confirm", json={"items": [], "note": ""}).status_code == 422


def test_browse_role_allowed_only_on_vcenter_with_datastore_scan(app_, admin, monkeypatch):  # noqa: F811
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    db = SessionLocal()
    _clean(db)
    for k in KEYS:
        cfg = VCenterConfig(k, k, "demo", 443, "u", "p", False, demo=True, ds_scan=True)
        assert scheduler.sync_vcenter(db, cfg, get_settings()).status == "ok"
    try:
        for scan, want, texts in ((True, ("ok", 0), ("", "Datastore.Browse (quét datastore), StorageProfile.View (storage policy), VcIntegrity.lifecycleSoftwareSpecification.Read (vLCM)")),
                                  (False, ("bad", 1), ("Datastore.Browse", "StorageProfile.View (storage policy), VcIntegrity.lifecycleSoftwareSpecification.Read (vLCM)"))):
            monkeypatch.setattr(service, "get_settings", lambda s=scan: NS(vcenters=lambda: [
                NS(key="vca1", name="VCA1", platform="vmware", ds_scan=s)]))
            d = admin.get("/api/vcaccess").json()
            v = d["vcenters"][0]
            assert (v["icoStatus"], d["summary"]["V01"]) == want and (v["icoExtraText"], v["icoAllowedText"]) == texts
            ico = [r for r in d["builtin"] if r["kind"] == "ico"]
            assert ico and ico[0]["tier"] == "B" and ico[0]["roleName"] == "ICO-ReadOnly-Browse"
    finally:
        _clean(db)
        db.close()


def test_reads_follow_every_sync_even_when_the_permissions_fail(synced):
    from app.vcaccess.service import store
    vc = next(v for v in service.report(synced)["vcenters"] if v["key"] == "vca1")
    assert vc["readFailed"] == [] and vc["readBlocked"] == []
    store(synced, "vca1", {"permissions": None, "perf": None, "config": {"spbm": {"status": "noPermission"}}, "blocked": ["PerformanceManager.QueryPerf"]})
    vc = next(v for v in service.report(synced)["vcenters"] if v["key"] == "vca1")
    assert vc["read"] and vc["readBlocked"] == ["PerformanceManager.QueryPerf"]
    assert vc["readFailed"] == ["phân quyền", "số đo hiệu suất", "storage policy (thiếu quyền StorageProfile.View)"]
