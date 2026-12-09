"""Endpoint ↔ VM diagnostics: last cmdb / xcheck run, P01 pause reason, NIC counts."""
import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import source_status
from app.cmdb.models import Ci
from app.correlation import engine
from app.correlation.models import NetIface
from app.database import Base
from app.endpoint import service
from app.models import JobRun

NOW = dt.datetime(2026, 12, 1, 4, 0)


@pytest.fixture()
def db():
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with sessionmaker(bind=eng)() as s:
        yield s


def job(db, name, status, at, error=None):
    db.add(JobRun(job=name, trigger="schedule", started_at=at, status=status, error=error))


def src(family, label, key, state):
    return {"family": family, "familyLabel": label, "key": key, "name": key, "state": state, "stateText": source_status.STATE_TEXT[state]}


def nic(kind, owner_kind, ref, ip=None, mac=None):
    return NetIface(source_kind=kind, source_key="k", owner_kind=owner_kind, owner_ref=ref, role="guest", ip=ip, mac=mac,
                    captured_at=NOW)


def test_diagnostics(db, monkeypatch):
    monkeypatch.setattr(source_status, "status_all", lambda _db, _now=None: [
        src("virtualization", "Ảo hoá", "vc1", "ok"), src("virtualization", "Ảo hoá", "vc2", "stale"),
        src("endpoint", "Endpoint", "sp", "ok"), src("backup", "Backup", "nbu", "error")])
    job(db, "cmdb", "ok", NOW - dt.timedelta(hours=3))
    job(db, "cmdb", "error", NOW - dt.timedelta(hours=1), "x" * 500)
    job(db, "xcheck", "skipped", NOW - dt.timedelta(hours=1), "Bỏ qua: dựng sổ CI lỗi.")
    db.add_all([nic("sophos", "endpoint", "e1", mac="aa:bb:cc:dd:ee:01", ip="10.0.0.1"), nic("sophos", "endpoint", "e1", ip="10.0.0.2"),
                nic("sophos", "endpoint", "e2", ip="10.0.0.3"), nic("sophos", "endpoint", "e3"),
                nic("vcenter", "vm", "u1", ip="10.0.1.1"), nic("vcenter", "vm", "u1", ip="10.0.1.2"), nic("vcenter", "host", "h1")])
    db.add_all([Ci(type="vm", source_kind="vcenter", source_key=f"vm{i}", name=f"vm{i}", status=s, first_seen=NOW, last_seen=NOW)
                for i, s in enumerate(["active", "active", "active", "retired"])])
    db.commit()
    d = service.diagnostics(db, 2, 5, source_status.status_all(db, NOW), engine.config(db)["P01"])
    assert d["cmdb"]["status"] == "error" and len(d["cmdb"]["error"]) == 300
    assert d["xcheck"]["status"] == "skipped"
    assert d["p01"]["paused"] and d["p01"]["reason"] == "Ảo hoá “vc2”: dữ liệu cũ" and d["p01"]["openFindings"] == 5
    assert d["net"] == {"endpointsWithMac": 1, "endpointsWithIp": 2, "vmsWithNic": 1, "vmsTotal": 3}
    assert d["matchedVms"] == 2


def test_not_paused_when_sources_ok_and_no_runs(db, monkeypatch):
    monkeypatch.setattr(source_status, "status_all", lambda _db, _now=None: [src("virtualization", "Ảo hoá", "vc1", "ok")])
    d = service.diagnostics(db, 0, 0, source_status.status_all(db, NOW), engine.config(db)["P01"])
    assert d["cmdb"]["status"] == "never" and not d["p01"]["paused"] and d["p01"]["reason"] is None
