"""N1-1 helpers: systems_of_vms, dr.vm_backups, sla.ci_cover over member_of, events.open_on."""
import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.backup.analysis import BackupThresholds
from app.cmdb.models import Ci, CiLink
from app.database import Base
from app.dr import service as dr
from app.dr.models import BackupImageState
from app.events import sla
from app.events.models import MaintWindow, OpsEventOpen, OpsIncident
from app.events.service import open_on
from app.owners import service as owners
from app.owners.models import System, SystemMember

NOW = dt.datetime(2026, 12, 11, 12, 0)
H = dt.timedelta(hours=1)


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'pc.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def _ci(db, typ, name):
    c = Ci(type=typ, name=name, source_kind="vcenter", source_key=name, attrs="{}", first_seen=NOW, last_seen=NOW, status="active")
    db.add(c)
    db.flush()
    return c.id


def _link(db, f, t, rel):
    db.add(CiLink(from_ci=f, to_ci=t, relation=rel, confidence="strong", source="vcenter", first_seen=NOW, last_seen=NOW))


def _system(db, i, crit, status="active"):
    db.add(System(id=i, code=f"SYS-{i}", name=f"s{i}", name_norm=f"s{i}", criticality=crit, env="prod", status=status))


def test_systems_of_vms_only_active(db):
    v = [_ci(db, "vm", f"v{i}") for i in range(3)]
    _system(db, 1, 1)
    _system(db, 2, 2, status="retired")
    db.flush()
    db.add_all([SystemMember(system_id=1, ci_id=v[0], source="manual"), SystemMember(system_id=2, ci_id=v[1], source="manual")])
    db.commit()
    got = owners.systems_of_vms(db, v)
    assert list(got) == [v[0]] and got[v[0]]["code"] == "SYS-1" and got[v[0]]["criticality"] == 1


def _img(db, key, hours_ago, nbu="n1"):
    db.add(BackupImageState(nbu_key=nbu, client_key=key, client=key, last_backup_at=NOW - hours_ago * H, copies=1, immutable=False, captured_at=NOW))


def test_vm_backups_states(db):
    th = BackupThresholds(rpo_hours=26.0)
    rows = {1: {"vm": "a1", "vcenterKey": "vc1"}, 2: {"vm": "a2", "vcenterKey": "vc1"}, 3: {"vm": "a3", "vcenterKey": "vc1"},
            4: {"vm": "dup", "vcenterKey": "vc1"}, 5: {"vm": "dup", "vcenterKey": "vc2"}, 6: {"vm": "free", "vcenterKey": "vc1"}}
    for k, h in (("a1", 10), ("a2", 30), ("dup", 5), ("free", 40)):
        _img(db, k, h)
    db.commit()
    sysd = {1: {"criticality": 1}, 2: {"criticality": 1}}
    out = dr.vm_backups(db, rows, NOW, th, sysd)
    assert out[1]["state"] == "ok" and out[1]["hoursSince"] == 10.0 and out[1]["rpoHours"] == 24.0
    assert out[2]["state"] == "late" and out[2]["hoursSince"] == 30.0
    assert out[3]["state"] == "none" and out[3]["lastBackupAt"] is None
    assert out[4]["state"] == out[5]["state"] == "ambiguous" and out[4]["hoursSince"] is None
    assert out[6]["state"] == "late" and out[6]["rpoHours"] == 26.0           # no system → rpo_hours 26 < 40 h


def test_vm_backups_universe_exposes_shared_key_outside_the_subset(db):
    _img(db, "web01", 5)
    db.commit()
    v1, v2 = {"vm": "web01", "vcenterKey": "vc1"}, {"vm": "web01", "vcenterKey": "vc2"}
    assert dr.vm_backups(db, {1: v1}, NOW, BackupThresholds(rpo_hours=26.0))[1]["state"] == "ok"
    assert dr.vm_backups(db, {1: v1}, NOW, BackupThresholds(rpo_hours=26.0), universe=[v1, v2])[1]["state"] == "ambiguous"


def test_ci_cover_cluster_and_muted_keys(db):
    c, h1, h2, v1, c2, v2 = (_ci(db, t, n) for t, n in (("cluster", "C"), ("hypervisor_host", "H1"), ("hypervisor_host", "H2"), ("vm", "V1"), ("cluster", "C2"), ("vm", "V2")))
    h3 = _ci(db, "hypervisor_host", "H3")
    _link(db, h1, c, "member_of")
    _link(db, h2, c, "member_of")
    _link(db, v1, h1, "hosted_on")
    _link(db, h3, c2, "member_of")
    _link(db, v2, h3, "hosted_on")
    db.add(MaintWindow(title="w", scope="ci", scope_id=c, starts_at=NOW - H, ends_at=NOW + H))
    db.commit()
    assert sla.ci_cover(db, {c})[c] == {c, h1, h2, v1}
    items = [{"key": "k1", "ci": {"type": "vm", "key": "V1"}}, {"key": "k2", "ci": {"type": "vm", "key": "V2"}}]
    assert sla.muted_alert_keys(db, items, NOW) == {"k1"}


def test_open_on(db):
    h, v, other = _ci(db, "hypervisor_host", "H"), _ci(db, "vm", "V"), _ci(db, "hypervisor_host", "X")
    db.add_all([
        OpsIncident(id=1, ci_id=other, root_ci_id=h, group_key="g1", source="vcenter", title="open root", status="open", peak_level="crit", opened_at=NOW),
        OpsIncident(id=2, ci_id=h, root_ci_id=h, group_key="g2", source="vcenter", title="closed", status="resolved", peak_level="crit", opened_at=NOW),
        OpsIncident(id=3, ci_id=other, root_ci_id=other, group_key="g3", source="vcenter", title="elsewhere", status="open", peak_level="warn", opened_at=NOW),
        OpsEventOpen(source="alarm", event_key="e1", ci_id=v, level="bad", title="vm event", opened_at=NOW, last_seen=NOW)])
    db.commit()
    got = open_on(db, [h, v])
    assert [i["id"] for i in got["incidents"]] == [1]
    assert [(e["title"], e["ciId"]) for e in got["events"]] == [("vm event", v)]
    assert got["incidents"][0]["rootCiId"] == h
