"""New-VM request ↔ built VM check (itsm/fulfil.py): readers, points of a line, request status, hand-over snapshot."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app import source_status
from app.cmdb.models import Ci
from app.correlation.models import NetIface
from app.dr.models import BackupImageState
from app.itsm import fulfil
from app.itsm.models import ItsmRequest, ItsmRequestCi, ItsmRequestLine
from app.models import SnapshotRun, VmSnapshot
from app.owners.models import SystemMember
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_owner_rules import _system

T = dt.datetime
NOW = T(2026, 12, 1, 8)
SNAP = {"vcpu": 4, "ramGB": 16, "diskProvGB": 200, "ip": "10.1.2.3", "guestFullName": "Ubuntu Linux (64-bit)", "guestId": "ubuntu64Guest"}
USABLE = {"backup": True, "monitoring": True}


def _line(**kw):
    base = dict(vcpu=None, ram_gb=None, disk_gb=None, ip=None, subnet=None, os=None, backup_policy=None, monitoring=None)
    return NS(**{**base, **kw})


def _check(line, vm=None, resolved=T(2026, 11, 1), usable=USABLE, **ctx):
    vm = {"snap": SNAP, "ips": {"10.1.2.3"}, "backupAt": None, "zabbix": None, "systemId": None, **(vm or {})}
    c = {"now": NOW, "resolvedAt": resolved, "systemId": None, "systems": {}, "usable": usable, **ctx}
    return fulfil.check_line(line, vm, c)


def test_readers():
    assert fulfil.read_ips("10.1.2.3/24, 10.1.2.4 ; 300.1.1.1 và 1.2.3.4.5") == {"10.1.2.3", "10.1.2.4"}
    assert fulfil.read_ips(None) == set()
    assert str(fulfil.read_subnet("VLAN 10 - 10.1.2.0/24")) == "10.1.2.0/24"
    assert str(fulfil.read_subnet("10.1.2.5/24")) == "10.1.2.0/24"
    assert fulfil.read_subnet("10.1.2.0") is None and fulfil.read_subnet("10.1.2.0/99") is None
    assert [fulfil.read_backup(x) for x in ("Có", "Daily", "VM-Weekly-7d", "Không", "none", "N/A", "", None, "tuỳ")] == \
        ["yes", "yes", "yes", "no", "no", None, None, None, None]


def test_points_resources_and_disk_threshold():
    p = _check(_line(vcpu=4, ram_gb=8, disk_gb=200))["points"]
    assert (p["vcpu"]["state"], p["ramGB"]["state"], p["diskGB"]["state"]) == ("ok", "diff", "ok")
    assert (p["ramGB"]["expected"], p["ramGB"]["actual"]) == (8, 16)
    assert _check(_line(disk_gb=100))["points"]["diskGB"]["state"] == "ok"        # extra disk is not a difference
    assert _check(_line(disk_gb=221))["points"]["diskGB"]["state"] == "diff"      # 200 < 221 × 0.9
    assert _check(_line(disk_gb=220))["points"]["diskGB"]["state"] == "ok"        # exactly 10 % short
    assert _check(_line(vcpu=4), vm={"snap": None})["points"]["vcpu"]["state"] == "nodata"
    assert _check(_line())["points"]["vcpu"]["state"] == "na"


def test_points_ip_subnet_os():
    assert _check(_line(ip="10.1.2.3/24"))["points"]["ip"]["state"] == "ok"
    assert _check(_line(ip="10.1.2.3, 10.1.2.9"))["points"]["ip"]["state"] == "diff"
    assert _check(_line(ip="trong sau"))["points"]["ip"]["state"] == "na"          # not readable → never a difference
    assert _check(_line(ip="10.1.2.3"), vm={"ips": set()})["points"]["ip"]["state"] == "nodata"
    assert _check(_line(subnet="10.1.2.0/24"))["points"]["subnet"]["state"] == "ok"
    assert _check(_line(subnet="10.9.0.0/16"))["points"]["subnet"]["state"] == "diff"
    assert _check(_line(subnet="VLAN 10"))["points"]["subnet"]["state"] == "na"
    assert _check(_line(os="Ubuntu 22.04"))["points"]["os"]["state"] == "ok"
    p = _check(_line(os="Windows Server 2022"))["points"]["os"]
    assert (p["state"], p["expected"], p["actual"]) == ("diff", "windows", "linux")
    assert _check(_line(os="Solaris"))["points"]["os"]["state"] == "na"


def test_points_backup_monitoring_owner():
    assert _check(_line(backup_policy="Không"))["points"]["backup"]["state"] == "na"
    assert _check(_line(backup_policy="N/A"))["points"]["backup"]["state"] == "na"
    assert _check(_line(backup_policy="Daily"), vm={"backupAt": T(2026, 11, 20)})["points"]["backup"]["state"] == "ok"
    r = _check(_line(backup_policy="Daily"), resolved=T(2026, 11, 28))                # 3 days after hand-over
    assert (r["points"]["backup"]["state"], r["status"]) == ("wait", "wait")
    r = _check(_line(backup_policy="Daily"), resolved=T(2026, 11, 20))                # 11 days, still none
    assert (r["points"]["backup"]["state"], r["status"]) == ("diff", "diff")
    assert _check(_line(backup_policy="Daily"), usable={"backup": False})["points"]["backup"]["state"] == "na"
    z = {"monitored": True, "matchedBy": "name", "confidence": "high"}
    assert _check(_line(monitoring="Có"), vm={"zabbix": z})["points"]["monitoring"]["state"] == "ok"
    assert _check(_line(monitoring="Có"), vm={"zabbix": {**z, "monitored": False}})["points"]["monitoring"]["state"] == "diff"
    assert _check(_line(monitoring="Có"), usable={"monitoring": False})["points"]["monitoring"]["state"] == "na"
    sys = {1: "Core", 2: "CRM"}
    assert _check(_line(), vm={"systemId": 1}, systemId=1, systems=sys)["points"]["owner"]["state"] == "ok"
    r = _check(_line(), vm={"systemId": 2}, systemId=1, systems=sys)                   # information only, never "diff"
    assert (r["points"]["owner"]["state"], r["status"]) == ("na", "nodata")
    assert fulfil.request_status(["ok", "wait", "diff", "missing"]) == "diff"
    assert fulfil.request_status(["ok", "processing"]) == "processing" and fulfil.request_status([]) == "unlinked"


# ---------- database ----------

def _ci(db, name, status="active"):
    c = Ci(type="vm", name=name, source_kind="vcenter", source_key=f"u-{name}", status=status, first_seen=T(2026, 1, 1), last_seen=T(2026, 11, 30),
           attrs=json.dumps({"vcenterKey": "vc1"}))
    db.add(c)
    db.flush()
    return c.id


def _snap(db, name, at, ram=16, vcpu=4, disk=200, ip="10.1.2.3"):
    run = SnapshotRun(vcenter_key="vc1", source="live", status="ok", started_at=at, finished_at=at)
    db.add(run)
    db.flush()
    db.add(VmSnapshot(run_id=run.id, vcenter_key="vc1", cluster="PRD", vm=name, vcpu=vcpu, ram_gb=ram, disk_prov_gb=disk, ip_address=ip,
                      guest_full_name="Ubuntu Linux (64-bit)", captured_at=at))


def _req(db, n, lines, resolved=T(2026, 11, 1), status="Đã đóng", system_id=None):
    r = ItsmRequest(source_key="sdp-t", req_id=str(n), subject=f"PR {n}", kind="new_vm", parse_status="parsed", status=status, project="Core Banking",
                    system_id=system_id, created_at=T(2026, 10, 25), resolved_at=resolved)
    db.add(r)
    db.flush()
    db.add_all([ItsmRequestLine(request_id=r.id, line_no=i, qty=1, **kw) for i, kw in enumerate(lines, 1)])
    db.flush()
    return r


def _link(db, req, line_no, ci, match="strong"):
    db.add(ItsmRequestCi(request_id=req.id, line_no=line_no, ci_id=ci, match=match, matched_by="name"))


@pytest.fixture()
def ok_sources(monkeypatch):
    monkeypatch.setattr(source_status, "status_all", lambda db, now=None: [{"family": "backup", "state": "ok"}, {"family": "monitoring", "state": "ok"}])


def test_report_statuses_and_handover_snapshot(db, ok_sources):  # noqa: F811
    good, upgraded, short = _ci(db, "app-01"), _ci(db, "app-02"), _ci(db, "app-03")
    gone = _ci(db, "app-04", status="retired")
    _snap(db, "app-01", T(2026, 11, 2))
    _snap(db, "app-02", T(2026, 11, 2), ram=16)
    _snap(db, "app-02", T(2026, 11, 20), ram=64)                       # upgraded after hand-over: still the same grade
    _snap(db, "app-03", T(2026, 11, 2), ram=8)
    db.add(NetIface(source_kind="vcenter", source_key="vc1", owner_kind="vm", owner_ref="u", owner_name="app-01", role="guest", ip="10.1.2.77"))
    db.add(BackupImageState(nbu_key="nbu", client_key="app-01", client="app-01", last_backup_at=T(2026, 11, 29)))
    sysid = _system(db, code="CB", name="Core Banking") if _system.__code__.co_argcount else None
    db.add(SystemMember(ci_id=good, system_id=sysid, source="manual"))
    ok = _req(db, 1, [dict(vm_name="app-01", vcpu=4, ram_gb=16, disk_gb=200, ip="10.1.2.3", backup_policy="Daily")], system_id=sysid)
    up = _req(db, 2, [dict(vm_name="app-02", ram_gb=16)])
    bad = _req(db, 3, [dict(vm_name="app-03", ram_gb=16)])
    ghost = _req(db, 4, [dict(vm_name="nope-01", ram_gb=4)], resolved=T(2026, 11, 10))
    fresh = _req(db, 5, [dict(vm_name="nope-02", ram_gb=4)], resolved=T(2026, 11, 25))
    weak = _req(db, 6, [dict(vm_name="app-01", ram_gb=4)])
    multi = _req(db, 7, [dict(vm_name="app-01", ram_gb=4, qty=3)])
    open_ = _req(db, 8, [dict(vm_name="app-05", ram_gb=4)], resolved=None, status="Đang xử lý")
    cancelled = _req(db, 9, [dict(vm_name="app-01", ram_gb=4)], status="Cancelled")
    retired = _req(db, 10, [dict(vm_name="app-04", ram_gb=4)])
    for r, ci in ((ok, good), (up, upgraded), (bad, short), (multi, good), (retired, gone)):
        _link(db, r, 1, ci)
    _link(db, weak, 1, good, "weak")
    db.commit()
    rep = fulfil.report(db)
    st = {r["reqId"]: r["status"] for r in rep["requests"]}
    assert st == {"1": "ok", "2": "ok", "3": "diff", "4": "missing", "5": "processing", "6": "unlinked", "7": "unlinked",
                  "8": "processing", "10": "retired"}
    assert rep["summary"]["ok"] == 2 and rep["summary"]["diff"] == 1 and sum(rep["summary"].values()) == 9
    line1 = next(r for r in rep["requests"] if r["reqId"] == "1")["lines"][0]
    assert line1["ip"] == "10.1.2.3" and line1["basis"] == "handover" and line1["points"]["backup"]["state"] == "ok"
    assert line1["points"]["owner"]["state"] == "ok"
    ram3 = next(r for r in rep["requests"] if r["reqId"] == "3")["lines"][0]["points"]["ramGB"]
    assert (ram3["expected"], ram3["actual"]) == (16, 8)
    assert [r["reqId"] for r in fulfil.report(db, {"status": "diff"})["requests"]] == ["3"]
    assert fulfil.report(db, {"since": T(2026, 11, 20)})["summary"]["processing"] == 1       # only #5 (resolved 25/11)
    # card of one VM: its own requests only
    assert sorted(r["reqId"] for r in fulfil.for_vm(db, good)) == ["1", "7"]
    assert fulfil.for_vm(db, gone)[0]["status"] == "retired" and fulfil.for_vm(db, 99999) == []


def test_latest_snapshot_when_none_after_handover(db, ok_sources):  # noqa: F811
    c = _ci(db, "app-10")
    _snap(db, "app-10", T(2026, 10, 1), ram=8)                         # only before resolved_at
    r = _req(db, 20, [dict(vm_name="app-10", ram_gb=8)])
    _link(db, r, 1, c)
    db.commit()
    line = fulfil.report(db)["requests"][0]["lines"][0]
    assert line["basis"] == "latest" and line["status"] == "ok"
