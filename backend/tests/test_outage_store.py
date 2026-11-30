"""Mô phỏng sự cố, storage: copies of each catalog image (self-healing), storage-unit rows, site CHECK, additive column."""
import datetime as dt
import inspect
import json
from types import SimpleNamespace as NS

import pytest
from sqlalchemy.exc import IntegrityError

from app.dr import service
from app.dr.models import BackupImage
from app.outage.models import OutageSite, OutageSiteMember, OutageStorageUnit
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

NOW = dt.datetime(2026, 11, 21, 3, 0)
D1, D2 = NOW + dt.timedelta(days=10), NOW + dt.timedelta(days=30)


def _im(copies, bid="b1"):
    t = NOW - dt.timedelta(days=1)
    return {"backupId": bid, "client": "vm1", "clientKey": "vm1", "backupTime": t, "kind": "FULL", "kbytes": 1,
            "copies": [{"storageUnit": u, "expiration": e} for u, e in copies]}


def _z(d):
    return d.isoformat() + "Z"


def test_second_copy_added_later_updates_row(db):  # noqa: F811
    service.store_restore_images(db, "nbu", [_im([("stu-msdp-01", D1)])], NOW)
    db.commit()
    row = db.query(BackupImage).one()
    assert (json.loads(row.storage_units), row.copies) == ([["stu-msdp-01", _z(D1)]], 1)
    service.store_restore_images(db, "nbu", [_im([("stu-msdp-dr-worm", D2), ("stu-msdp-01", D1)])], NOW)
    db.commit()
    row = db.query(BackupImage).one()
    assert json.loads(row.storage_units) == [["stu-msdp-01", _z(D1)], ["stu-msdp-dr-worm", _z(D2)]]
    assert (row.copies, row.expires_at) == (2, D2)


def test_expired_copy_not_listed(db):  # noqa: F811
    service.store_restore_images(db, "nbu", [_im([("a", NOW - dt.timedelta(days=1)), ("b", D1)])], NOW)
    db.commit()
    assert json.loads(db.query(BackupImage).one().storage_units) == [["b", _z(D1)]]


def _cfg():
    return NS(key="nbu-heal", demo=True)


def _since(db, monkeypatch):
    seen = []
    from app.backup import demo_generator
    monkeypatch.setattr(demo_generator, "images_payload", lambda cfg, names, now, since: seen.append(since) or [])
    service.sync_catalog(db, _cfg(), NOW)
    return seen[0]


def test_null_rows_force_long_window(db, monkeypatch):  # noqa: F811
    t = NOW - dt.timedelta(days=1)
    db.add(BackupImage(nbu_key="nbu-heal", backup_id="x", client_key="vm1", client="vm1", kind="FULL", backup_time=t, expires_at=D1))
    db.commit()
    assert _since(db, monkeypatch) == NOW - dt.timedelta(days=400)
    db.commit()
    assert db.query(BackupImage).one().storage_units == "[]"   # catalog had no such image: stamped as read
    assert _since(db, monkeypatch) == NOW - dt.timedelta(days=8)


def test_failed_read_keeps_null_and_long_window(db, monkeypatch):  # noqa: F811
    db.add(BackupImage(nbu_key="nbu-heal", backup_id="x", client_key="vm1", client="vm1", kind="FULL",
                       backup_time=NOW - dt.timedelta(days=1), expires_at=D1))
    db.commit()
    from app.backup import demo_generator

    def boom(*a):
        raise RuntimeError("down")
    monkeypatch.setattr(demo_generator, "images_payload", boom)
    assert service.sync_catalog(db, _cfg(), NOW) is None
    assert db.query(BackupImage).one().storage_units is None
    assert _since(db, monkeypatch) == NOW - dt.timedelta(days=400)


def test_null_expiry_row_forces_long_window(db, monkeypatch):  # noqa: F811
    db.add(BackupImage(nbu_key="nbu-heal", backup_id="x", client_key="vm1", client="vm1", kind="FULL",
                       backup_time=NOW - dt.timedelta(days=1), expires_at=None))
    db.commit()
    assert _since(db, monkeypatch) == NOW - dt.timedelta(days=400)


def test_unit_upsert_keeps_declared_location(db):  # noqa: F811
    db.add(OutageStorageUnit(nbu_key="nbu", name="stu-a", location="offsite"))
    db.commit()
    service._note_units(db, "nbu", {"stu-a", "stu-b"}, NOW)
    db.commit()
    got = {u.name: u.location for u in db.query(OutageStorageUnit)}
    assert got == {"stu-a": "offsite", "stu-b": None}


def test_site_rejects_self_dr(db):  # noqa: F811
    db.add(OutageSite(name="DC", dr_site="DC"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_seed_demo_groups_vcenters_into_sites(db, monkeypatch):  # noqa: F811
    import app.config as config
    cfg = NS(vcenters=lambda: [NS(key=k, demo=True) for k in ("a", "b", "c")],
             netbackups=lambda: [NS(key="nbu", demo=True)])
    monkeypatch.setattr(config, "get_settings", lambda: cfg)
    db.add_all([OutageStorageUnit(nbu_key="nbu", name="stu-msdp-01"), OutageStorageUnit(nbu_key="nbu", name="stu-msdp-dr-worm"),
                OutageStorageUnit(nbu_key="nbu", name="stu-staging")])
    db.commit()
    for _ in range(2):
        service._seed_outage_demo(db)
        db.commit()
    assert {s.name: s.dr_site for s in db.query(OutageSite)} == {"DC": "DR", "DR": None}
    assert {m.vcenter_key: m.site for m in db.query(OutageSiteMember)} == {"a": "DC", "b": "DC", "c": "DR"}
    assert {u.name: (u.location, u.site) for u in db.query(OutageStorageUnit)} == {
        "stu-msdp-01": ("site", "DC"), "stu-msdp-dr-worm": ("site", "DR"), "stu-staging": (None, None)}


def test_seed_respects_admin_changes(db, monkeypatch):  # noqa: F811
    import app.config as config
    cfg = NS(vcenters=lambda: [NS(key=k, demo=True) for k in ("a", "b")], netbackups=lambda: [NS(key="nbu", demo=True)])
    monkeypatch.setattr(config, "get_settings", lambda: cfg)
    db.add(OutageStorageUnit(nbu_key="nbu", name="stu-msdp-01", location=None, updated_by="admin"))
    db.commit()
    service._seed_outage_demo(db)
    db.commit()
    assert db.query(OutageStorageUnit).one().location is None
    db.query(OutageSiteMember).delete()
    db.query(OutageSite).delete()
    db.commit()
    service._seed_outage_demo(db)
    db.commit()
    assert {s.name for s in db.query(OutageSite)} == {"DC", "DR"}


def test_column_is_additive():
    from app import database
    src = inspect.getsource(database.ensure_schema)
    assert '"backup_image": [("storage_units", "TEXT")]' in src
