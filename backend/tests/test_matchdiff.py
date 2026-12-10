"""K3a: matchdiff counts VMs by CI link `protected_by` (A) versus backup coverage by vm_client_keys (B)."""
import datetime as dt
import json

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cmdb import matchdiff
from app.cmdb.models import Ci, CiLink
from app.database import Base
from app.models import BackupJob, BackupPolicySnapshot, BackupSyncRun, SnapshotRun, VmSnapshot

NOW = dt.datetime(2026, 11, 10, 8, 0, 0)
OK = NOW - dt.timedelta(days=1)


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'md.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def _job(i, client, status):
    return BackupJob(nbu_key="nbu", job_id=i, category="backup", client_name=client, client_key=client, status=status,
                     start_time=OK, end_time=OK)


def test_counts_by_group_and_reason(db):
    run = SnapshotRun(vcenter_key="vct", source="live", status="ok", started_at=NOW, finished_at=NOW)
    db.add(run)
    db.flush()
    # name, ip, powered on
    vms = [("vm-both", "10.0.0.1", True), ("vm-failed", "10.0.0.2", True), ("vm-off", "10.0.0.3", False),
           ("vm-pol", "10.0.0.4", True), ("vm-ip", "10.0.0.050", True), ("vm-none", "10.0.0.6", True)]
    for name, ip, on in vms:
        db.add(VmSnapshot(run_id=run.id, vcenter_key="vct", cluster="PRD", host="esx", vm=name, ip_address=ip, is_powered_on=on))
        db.add(Ci(type="vm", name=name, source_kind="vcenter", source_key=name, first_seen=NOW, last_seen=NOW,
                  attrs=json.dumps({"vcenterKey": "vct"})))
    db.add(Ci(type="backup_client", name="x", source_kind="netbackup", source_key="x", first_seen=NOW, last_seen=NOW))
    db.flush()
    cid = {c.name: c.id for c in db.query(Ci)}
    for name in ("vm-both", "vm-failed", "vm-off", "vm-pol"):                      # protected_by links (A)
        db.add(CiLink(from_ci=cid[name], to_ci=cid["x"], relation="protected_by", source="netbackup", confidence="weak",
                      first_seen=NOW, last_seen=NOW))
    db.add_all([_job(1, "vm-both", 0), _job(2, "vm-failed", 96), _job(3, "10.0.0.050", 0)])
    sr = BackupSyncRun(nbu_key="nbu", status="ok", started_at=NOW, policy_count=1)
    db.add(sr)
    db.flush()
    db.add(BackupPolicySnapshot(run_id=sr.id, nbu_key="nbu", name="p", active=True, clients_json=json.dumps(["vm-pol.corp.local"])))
    db.commit()

    out = matchdiff.run(db, NOW)
    assert (out["totalVms"], out["both"], out["onlyA"], out["onlyB"], out["neither"]) == (6, 1, 3, 1, 1)
    assert out["onlyAReasons"] == {"clientOnlyInJobsNoRecentSuccess": 1, "vmOff": 1, "activePolicyNoRecentSuccess": 1}
    assert out["onlyBReasons"] == {"normalization": 1}
    assert "names" not in out
    assert matchdiff.run(db, NOW, names=True)["names"]["onlyB"]["normalization"] == ["vct/vm-ip (10.0.0.050)"]
