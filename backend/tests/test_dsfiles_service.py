"""R2-2b: datastore file scan service — pick / claim / store / prune / rows / scan_round (SQLite, fake client)."""
import contextlib
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app.config import VCenterConfig
from app.database import SessionLocal
from app.dsfiles import service
from app.dsfiles.models import WHOLE, DsFileFinding, DsScanState
from app.models import AuditLog, DatastoreState
from app.vcenter import dsfiles as client
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime(2026, 12, 14, 8, 0)
FILE = {"folder": "[d1] vm1/", "name": "old-flat.vmdk", "sizeBytes": 2 * 1024 ** 3, "modified": "2026-01-01T00:00:00Z"}
DESC = {"folder": "[d1] vm1/", "name": "old.vmdk", "sizeBytes": 600, "modified": "2026-01-01T00:00:00Z"}
SCAN = {"files": [DESC, FILE], "used": [], "vmxDirs": [], "blocked": None}


def _cfg(key="dv1", scan=True, demo=False):
    return VCenterConfig(key, key, "h", 443, "u", "p", False, demo=demo, ds_scan=scan)


def _ds(vc, key, naa=None, ds_type="vmfs", name=None, **kw):
    return DatastoreState(vcenter_key=vc, ds_key=key, name=name or f"n-{key}", ds_type=ds_type, accessible=True,
                          maintenance="normal", backing=json.dumps({"naa": [naa or f"naa.{vc}{key}"]}), **kw)


@pytest.fixture()
def db(app_, monkeypatch):  # noqa: F811
    monkeypatch.setattr(service, "_prune_tried", {})
    s = SessionLocal()
    for m in (DsFileFinding, DsScanState, DatastoreState):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (DsFileFinding, DsScanState, DatastoreState):
        s.query(m).delete()
    s.commit()
    s.close()


def _settings(monkeypatch, *cfgs):
    monkeypatch.setattr(service, "get_settings", lambda: NS(vmware_vcenters=lambda: list(cfgs)))


def _fake(monkeypatch, res=SCAN, exc=None):
    calls = []

    def scan(cfg, ds_key, timeout):
        with SessionLocal() as other:     # claim must already be committed
            row = other.query(DsScanState).filter_by(vcenter_key=cfg.key, ds_key=ds_key).one()
            calls.append((cfg.key, ds_key, row.status))
        if exc:
            raise exc
        return res
    monkeypatch.setattr(client, "scan", scan)
    monkeypatch.setattr(client, "read_used", lambda cfg, keys: {k: {"used": [], "vmxDirs": [], "blocked": None} for k in keys})
    return calls


def test_one_datastore_per_round_and_claim_before_client(db, monkeypatch):
    db.add_all([_ds("dv1", "a"), _ds("dv1", "b")])
    db.commit()
    _settings(monkeypatch, _cfg())
    calls = _fake(monkeypatch)
    assert service.scan_round(NOW) == {"scanned": 1, "findings": 1, "errors": 0}
    assert calls == [("dv1", "a", "running")]                      # running was visible from another session
    assert service.scan_round(NOW) == {"scanned": 1, "findings": 1, "errors": 0}
    assert [c[1] for c in calls] == ["a", "b"]                     # same hour: the other datastore, not "a" again
    assert service.scan_round(NOW)["scanned"] == 0                 # both scanned within DSSCAN_HOURS
    db.expire_all()
    assert {s.status for s in db.query(DsScanState)} == {"ok"}


def test_disabled_vcenter_and_skips(db, monkeypatch):
    db.add_all([_ds("dv1", "a"), _ds("off", "x")])
    db.add(DatastoreState(vcenter_key="dv1", ds_key="e", name="empty", ds_type="vmfs", accessible=True, maintenance="normal", backing=None))
    db.add_all([_ds("dv1", "s", naa="naa.shared"), _ds("dv2", "s2", naa="NAA.SHARED")])
    db.commit()
    calls = _fake(monkeypatch)
    _settings(monkeypatch, _cfg("off", scan=False))
    assert service.scan_round(NOW) is None and calls == []
    _settings(monkeypatch, _cfg("dv1"), _cfg("dv2", scan=False), _cfg("off", scan=False))
    service.scan_round(NOW)
    assert [c[:2] for c in calls] == [("dv1", "a")]
    db.expire_all()
    st = {s.ds_key: s for s in db.query(DsScanState)}
    assert st["e"].status == "skipped" and "LUN" in st["e"].note
    assert st["s"].status == "skipped" and "vCenter khác" in st["s"].note
    assert "x" not in st and "s2" not in st


def test_timeout_rests_vcenter(db, monkeypatch):
    db.add_all([_ds("dv1", "a"), _ds("dv1", "b")])
    db.commit()
    _settings(monkeypatch, _cfg())
    calls = _fake(monkeypatch, exc=client.DsScanTimeout("quá giờ"))
    assert service.scan_round(NOW)["errors"] == 1
    db.expire_all()
    st = {s.ds_key: s for s in db.query(DsScanState)}
    assert st["a"].status == "error" and st[WHOLE].status == "error" and st[WHOLE].note == "quá giờ"
    assert service.scan_round(NOW + dt.timedelta(hours=2)) == {"scanned": 0, "findings": 0, "errors": 0}
    assert len(calls) == 1                                          # rested: client not called again within 24 h


def test_no_permission_and_generic_error(db, monkeypatch):
    db.add(_ds("dv1", "a"))
    db.commit()
    _settings(monkeypatch, _cfg())
    _fake(monkeypatch, exc=client.DsScanNoPermission("Host.Config.Storage tại HostSystem host-1"))
    service.scan_round(NOW)
    db.expire_all()
    s = db.query(DsScanState).filter_by(ds_key="a").one()
    assert (s.status, s.note) == ("no_permission", "Tài khoản ICO thiếu quyền Host.Config.Storage tại HostSystem host-1")
    assert db.query(DsScanState).filter_by(ds_key=WHOLE).one().note == s.note + " – datastore n-a"     # whole vCenter rests a day
    db.add(_ds("dv1", "b"))
    db.commit()
    calls = _fake(monkeypatch)
    service.scan_round(NOW + dt.timedelta(hours=2))
    assert calls == []                                                           # not one datastore after another
    service.scan_round(NOW + dt.timedelta(hours=25))
    service.scan_round(NOW + dt.timedelta(hours=25))
    assert [c[1] for c in calls] == ["b", "a"]          # never-scanned first, then the failed one again after a day (not 7)


def test_store_seen_count_first_seen_and_blocked(db, monkeypatch):
    t2 = NOW + dt.timedelta(days=7)
    service.store(db, "dv1", "a", SCAN, NOW)
    f = db.query(DsFileFinding).one()
    assert (f.seen_count, f.first_seen, f.kind, f.size_gb, f.files) == (1, NOW, "orphan_vmdk", 2.0, 2)
    service.store(db, "dv1", "a", SCAN, t2)
    f = db.query(DsFileFinding).one()
    assert (f.seen_count, f.first_seen, f.last_seen) == (2, NOW, t2)
    service.store(db, "dv1", "a", {**SCAN, "blocked": "VM không kết nối"}, t2)
    assert db.query(DsFileFinding).one().seen_count == 2           # blocked: old findings untouched
    assert db.query(DsScanState).one().status == "skipped"
    service.store(db, "dv1", "a", {**SCAN, "used": ["[d1] vm1/old.vmdk"]}, t2)
    assert db.query(DsFileFinding).count() == 0                    # path gone from the findings
    assert db.query(DsScanState).one().status == "ok"


def test_prune_and_rows(db, monkeypatch):
    service.store(db, "dv1", "a", SCAN, NOW)
    service.store(db, "dv1", "a", SCAN, NOW + dt.timedelta(days=7))
    later = NOW + dt.timedelta(days=7)
    assert [r["path"] for r in service.rows(db, ["dv1"], later)] == ["[d1] vm1/old.vmdk"]
    assert service.rows(db, ["dv2"], later) == []
    assert service.rows(db, ["dv1"], later + dt.timedelta(days=7 * 3)) == []        # last_seen older than 1,5 cycles
    reads = []
    monkeypatch.setattr(client, "read_used", lambda cfg, keys: reads.append(keys) or {
        "a": {"used": ["[D1] VM1/old-flat.vmdk"], "vmxDirs": [], "blocked": "x"}})
    assert service.prune(db, _cfg(), later) == 0 and reads == []                      # verified by the scan this hour: no read
    day = later + dt.timedelta(hours=25)
    assert service.prune(db, _cfg(), day) == 0 and reads == [["a"]]                   # blocked: nothing removed, not verified
    assert service.status(db, [_cfg()], day)[0]["note"].endswith(": x")                    # the page says why
    assert service.prune(db, _cfg(), day + dt.timedelta(minutes=5)) == 0 and len(reads) == 1   # no re-read every round
    assert service.rows(db, ["dv1"], day) == []                                       # in-use set not confirmed for a day: hidden
    day += dt.timedelta(hours=2)
    monkeypatch.setattr(client, "read_used", lambda cfg, keys: {"a": {"used": ["[D1] VM1/old-flat.vmdk"], "vmxDirs": [], "blocked": None}})
    assert service.prune(db, _cfg(), day) == 1 and db.query(DsFileFinding).count() == 0   # any member of the disk group counts
    assert service.status(db, [_cfg()], day)[0]["note"] is None
    service.store(db, "dv1", "a", SCAN, NOW)
    assert service.rows(db, ["dv1"], NOW) == []                                         # seen once: not shown yet


def test_status_counts(db):
    service.store(db, "dv1", "a", SCAN, NOW)
    db.query(DsScanState).update({DsScanState.skipped_dirs: 3})
    db.add(DsScanState(vcenter_key="dv1", ds_key="b", ds_name="B", scanned_at=NOW, status="skipped", note="x"))
    db.commit()
    got = service.status(db, [_cfg(), _cfg("off", scan=False)], NOW)
    assert [(g["key"], g["ok"], g["skipped"], g["error"]) for g in got] == [("dv1", 1, 1, 0)]
    assert (got[0]["skippedDirs"], got[0]["note"]) == (3, "B: x")
    assert service.status(db, [_cfg()], NOW + dt.timedelta(days=30))[0]["note"] is None      # old reason: not shown


def test_demo_round_all_kinds_visible(db, monkeypatch):
    cfg = _cfg("dsdemo", demo=True)
    # the demo datastore keys (no full demo sync: it would leave change_log / CI data behind for other test files)
    db.add_all([_ds("dsdemo", f"datastore-{1000 + i}") for i in range(12)])
    db.commit()
    _settings(monkeypatch, cfg)
    kinds, n = set(), 0
    while n < 20 and kinds != {"orphan_vmdk", "orphan_snapshot", "unregistered_vm"}:
        n += 1
        service.scan_round(NOW + dt.timedelta(hours=n * 200))    # each round > DSSCAN_HOURS later: next datastore
        kinds = {r["kind"] for r in service.rows(db, ["dsdemo"], NOW + dt.timedelta(hours=n * 200))}
    assert kinds == {"orphan_vmdk", "orphan_snapshot", "unregistered_vm"}
    db.query(DatastoreState).filter_by(vcenter_key="dsdemo").delete()
    db.commit()


def test_blocked_scan_is_not_retried_next_round(db, monkeypatch):
    db.add(_ds("dv1", "a"))
    db.commit()
    _settings(monkeypatch, _cfg())
    calls = _fake(monkeypatch, res={**SCAN, "blocked": "VM mất kết nối"})
    assert service.scan_round(NOW)["scanned"] == 1
    assert service.scan_round(NOW)["scanned"] == 0 and len(calls) == 1     # rests a full cycle, no Task every round
    db.expire_all()
    assert db.query(DsScanState).filter_by(ds_key="a").one().status == "skipped"


def test_shared_lun_of_a_switched_off_vcenter_and_unsynced_vcenter(db, monkeypatch):
    db.add_all([_ds("dv1", "a", naa="naa.shared"), _ds("off", "x", naa="naa.shared")])   # "off" not declared any more / disabled
    db.commit()
    _settings(monkeypatch, _cfg())
    calls = _fake(monkeypatch)
    service.scan_round(NOW)
    assert calls == [] and db.query(DsScanState).filter_by(ds_key="a").one().note == service.SHARED
    _settings(monkeypatch, _cfg(), _cfg("dv9", scan=False))                     # declared, never synced: nothing is safe
    db.add(_ds("dv1", "b"))
    db.commit()
    service.scan_round(NOW)
    assert calls == [] and db.query(DsScanState).filter_by(ds_key=WHOLE).one().note == service.UNSYNCED


def test_manual_scan_ends_the_no_permission_rest(db, monkeypatch):
    db.add_all([_ds("dv1", "a"), _ds("dv1", "b")])
    db.commit()
    _settings(monkeypatch, _cfg())
    monkeypatch.setattr(service.leader, "is_leader", lambda: False)       # a web pod is never the leader
    _fake(monkeypatch, exc=client.DsScanNoPermission("x"))
    assert service.scan_round(NOW, manual=True)["errors"] == 1
    later = NOW + dt.timedelta(minutes=5)
    calls = _fake(monkeypatch)
    monkeypatch.setattr(service.leader, "is_leader", lambda: True)
    assert service.scan_round(later)["scanned"] == 0                      # the schedule still rests a day
    monkeypatch.setattr(service.leader, "is_leader", lambda: False)
    assert service.scan_round(later, manual=True) == {"scanned": 1, "findings": 1, "errors": 0}
    assert calls == [("dv1", "a", "running")]                             # the refused datastore first, before "b"
    db.expire_all()
    assert db.query(DsScanState).filter_by(ds_key=WHOLE).count() == 0
    assert service.status(db, [_cfg()], later)[0]["note"] is None         # the old reason is gone
    assert [service.scan_round(later, manual=True)["scanned"] for _ in range(3)] == [1, 0, 0]     # "b", then nothing is due
    db.expire_all()
    assert {f.seen_count for f in db.query(DsFileFinding)} == {1}         # clicking again never makes files show early
    assert service.rows(db, ["dv1"], later) == []


def test_refusals_of_several_days_end_with_the_schedule(db, monkeypatch):
    """Every refused day marks another datastore; once the right is there the schedule rescans them without a day of rest each."""
    db.add_all([_ds("dv1", k) for k in "abcd"])
    db.commit()
    _settings(monkeypatch, _cfg())
    _fake(monkeypatch, exc=client.DsScanNoPermission("Datastore.Browse tại datastore này"))
    for day in range(3):
        service.scan_round(NOW + dt.timedelta(hours=25 * day))
    at = NOW + dt.timedelta(hours=52)
    whole = db.query(DsScanState).filter_by(ds_key=WHOLE).one()
    whole.note = "Tài khoản ICO thiếu quyền Datastore.Browse"             # as written before the note named the object
    db.commit()
    calls = _fake(monkeypatch)
    assert service.scan_round(at, manual=True)["scanned"] == 1
    assert [service.scan_round(at)["scanned"] for _ in range(4)] == [1, 1, 1, 0]
    assert [c[1] for c in calls] == ["a", "d", "b", "c"]                  # clicked: refused first; schedule: never tried first
    db.expire_all()
    st = service.status(db, [_cfg()], at)[0]
    assert (st["ok"], st["noPermission"], st["note"]) == (4, 0, None)


def test_manual_scan_keeps_timeout_error_and_unscannable_rests(db, monkeypatch):
    db.add_all([_ds("dv1", "a"), _ds("dv1", "b")])
    db.commit()
    _settings(monkeypatch, _cfg())
    _fake(monkeypatch, exc=client.DsScanTimeout("quá giờ"))
    service.scan_round(NOW, manual=True)
    calls = _fake(monkeypatch)
    service.scan_round(NOW + dt.timedelta(hours=2), manual=True)
    assert calls == []                                                    # the abandoned Task may still run
    db.query(DsScanState).delete()
    db.query(DatastoreState).delete()
    db.add_all([_ds("dv1", "s", naa="naa.shared"), _ds("dv2", "s2", naa="naa.shared")])
    db.commit()
    _settings(monkeypatch, _cfg("dv1"), _cfg("dv2"), _cfg("dv9", scan=False))
    service.scan_round(NOW, manual=True)
    assert calls == [] and {s.note for s in db.query(DsScanState)} == {service.UNSYNCED}
    db.add(_ds("dv9", "z"))
    db.add(_ds("dv1", "b"))
    db.commit()
    service.scan_round(NOW)                                               # synced now: no day of rest, shared LUN still left out
    assert [c[:2] for c in calls] == [("dv1", "b")]
    db.expire_all()
    assert db.query(DsScanState).filter_by(ds_key=WHOLE).count() == 0


def test_scan_now_api(app_, admin, db, monkeypatch):  # noqa: F811
    import time

    from app.routers import showback
    db.add(_ds("dv1", "a"))
    db.commit()
    url = "/api/showback/reclaim/scan"
    monkeypatch.setattr(showback, "get_settings", lambda: NS(vmware_vcenters=lambda: [_cfg(scan=False)]))
    assert admin.post(url).status_code == 409
    monkeypatch.setattr(showback, "get_settings", lambda: NS(vmware_vcenters=lambda: [_cfg()]))
    _settings(monkeypatch, _cfg())
    _fake(monkeypatch)

    def click():
        start = admin.post(url)
        assert start.status_code == 202 and start.json()["deadlineSeconds"] > 900
        for _ in range(100):
            st = admin.get(f"{url}-runs/{start.json()['runId']}").json()
            if st["done"]:
                break
            time.sleep(0.05)
        assert db.query(AuditLog).filter(AuditLog.action == "dsfiles.scan", AuditLog.detail.contains(start.json()["runId"])).count() == 1
        return st["run"]
    run = click()
    assert (run["status"], run["trigger"], run["counters"]) == ("ok", "manual", {"scanned": 1, "findings": 1, "errors": 0})
    monkeypatch.setattr(service.leader, "db_source_lock", lambda kind, key: contextlib.nullcontext(False))   # another pod scans
    assert click()["status"] == "skipped"
    assert admin.get(f"{url}-runs/unknown").json() == {"done": False}
    viewer = _login(app_, "viewer1")
    assert viewer.post(url).status_code == 403 and viewer.get(f"{url}-runs/x").status_code == 403
