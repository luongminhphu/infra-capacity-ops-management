"""New-VM request ↔ built VM check (itsm/fulfil.py): readers, points of a line, request status, hand-over snapshot."""
import datetime as dt
import json
from types import SimpleNamespace as NS

import pytest

from app import source_status
from app.cmdb.models import Ci
from app.correlation.models import NetIface
from app.dr.models import BackupImage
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
    assert [fulfil.read_backup(x) for x in ("Không cần backup", "Không backup", "No backup", "Không có backup", "Có (Zabbix)", "Có backup")] == \
        ["no", "no", "no", "no", "yes", "yes"]
    assert fulfil.read_ips("10.1.2.0/24, gw 10.1.2.1") == {"10.1.2.1"}              # network address of /24 is not a host
    assert fulfil.read_ips("10.1.2.3/24") == {"10.1.2.3"}


def test_points_resources_and_disk_threshold():
    p = _check(_line(vcpu=4, ram_gb=8, disk_gb=200))["points"]
    assert (p["vcpu"]["state"], p["ramGB"]["state"], p["diskGB"]["state"]) == ("ok", "diff", "ok")
    assert (p["ramGB"]["expected"], p["ramGB"]["actual"]) == (8, 16)
    assert _check(_line(disk_gb=100))["points"]["diskGB"]["state"] == "ok"        # extra disk is not a difference
    assert _check(_line(disk_gb=250))["points"]["diskGB"]["state"] == "diff"      # 200 is 20 % short
    assert _check(_line(disk_gb=222))["points"]["diskGB"]["state"] == "ok"        # 200 ≥ 222 × 0.9
    assert _check(_line(vcpu=4), vm={"snap": None})["points"]["vcpu"]["state"] == "nodata"
    assert _check(_line())["points"]["vcpu"]["state"] == "na"


def test_points_ip_subnet_os():
    assert _check(_line(ip="10.1.2.3/24"))["points"]["ip"]["state"] == "ok"
    assert _check(_line(ip="10.1.2.3, 10.1.2.9"))["points"]["ip"]["state"] == "ok"          # partial delivery is not a difference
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
    db.add_all([ItsmRequestLine(request_id=r.id, line_no=i, **{"qty": 1, **kw}) for i, kw in enumerate(lines, 1)])
    db.flush()
    return r


def _link(db, req, line_no, ci, match="strong"):
    db.add(ItsmRequestCi(request_id=req.id, line_no=line_no, ci_id=ci, match=match, matched_by="name"))


_img_n = [0]


def _image(db, client, at, expires=T(2027, 1, 1)):
    _img_n[0] += 1
    db.add(BackupImage(nbu_key="nbu", backup_id=f"b{_img_n[0]}", client_key=client, client=client, kind="FULL", backup_time=at, expires_at=expires))


@pytest.fixture()
def ok_sources(monkeypatch):
    from app import vm_ip
    vm_ip.invalidate()
    monkeypatch.setattr(source_status, "status_all", lambda db, now=None: [{"family": "backup", "state": "ok"}, {"family": "monitoring", "state": "ok"}])


def test_report_statuses_and_handover_snapshot(db, ok_sources):  # noqa: F811
    good, upgraded, short = _ci(db, "app-01"), _ci(db, "app-02"), _ci(db, "app-03")
    gone = _ci(db, "app-04", status="retired")
    _snap(db, "app-01", T(2026, 11, 2))
    _snap(db, "app-02", T(2026, 11, 2), ram=16)
    _snap(db, "app-02", T(2026, 11, 20), ram=64)                       # upgraded after hand-over: still the same grade
    _snap(db, "app-03", T(2026, 11, 2), ram=8)
    db.add(NetIface(source_kind="vcenter", source_key="vc1", owner_kind="vm", owner_ref="u", owner_name="app-01", role="guest", ip="10.1.2.77"))
    _image(db, "app-01", T(2026, 11, 29))
    sysid = _system(db, "Core Banking")
    db.add(SystemMember(ci_id=good, system_id=sysid, source="manual"))
    ok = _req(db, 1, [dict(vm_name="app-01", vcpu=4, ram_gb=16, disk_gb=200, ip="10.1.2.3", backup_policy="Daily")], system_id=sysid)
    up = _req(db, 2, [dict(vm_name="app-02", ram_gb=16)])
    bad = _req(db, 3, [dict(vm_name="app-03", ram_gb=16)])
    _req(db, 4, [dict(vm_name="nope-01", ram_gb=4)], resolved=T(2026, 11, 10))
    _req(db, 5, [dict(vm_name="nope-02", ram_gb=4)], resolved=T(2026, 11, 25))
    weak = _req(db, 6, [dict(vm_name="app-01", ram_gb=4)])
    multi = _req(db, 7, [dict(vm_name="app-01", ram_gb=4, qty=3)])
    _req(db, 8, [dict(vm_name="app-05", ram_gb=4)], resolved=None, status="Đang xử lý")
    _req(db, 9, [dict(vm_name="app-01", ram_gb=4)], status="Cancelled")
    retired = _req(db, 10, [dict(vm_name="app-04", ram_gb=4)])
    for r, ci in ((ok, good), (up, upgraded), (bad, short), (multi, good), (retired, gone)):
        _link(db, r, 1, ci)
    _link(db, weak, 1, good, "weak")
    db.commit()
    rep = fulfil.report(db, {"now": NOW})
    st = {r["reqId"]: r["status"] for r in rep["requests"]}
    assert st == {"1": "ok", "2": "ok", "3": "diff", "4": "missing", "5": "processing", "6": "unlinked", "7": "unlinked",
                  "8": "processing", "10": "retired"}
    assert rep["summary"]["ok"] == 2 and rep["summary"]["diff"] == 1 and sum(rep["summary"].values()) == 9
    line1 = next(r for r in rep["requests"] if r["reqId"] == "1")["lines"][0]
    assert line1["ip"] == "10.1.2.3" and line1["basis"] == "handover" and line1["points"]["backup"]["state"] == "ok"
    assert line1["points"]["owner"]["state"] == "ok"
    ram3 = next(r for r in rep["requests"] if r["reqId"] == "3")["lines"][0]["points"]["ramGB"]
    assert (ram3["expected"], ram3["actual"]) == (16, 8)
    assert [r["reqId"] for r in fulfil.report(db, {"status": "diff", "now": NOW})["requests"]] == ["3"]
    assert fulfil.report(db, {"since": T(2026, 11, 20), "now": NOW})["summary"]["processing"] == 1       # only #5 (resolved 25/11)
    # card of one VM: its own requests only
    assert sorted(r["reqId"] for r in fulfil.for_vm(db, good)) == ["1"]
    assert fulfil.for_vm(db, gone)[0]["status"] == "retired" and fulfil.for_vm(db, 99999) == []


def test_latest_snapshot_when_none_after_handover(db, ok_sources):  # noqa: F811
    c = _ci(db, "app-10")
    _snap(db, "app-10", T(2026, 10, 1), ram=8)                         # only before resolved_at
    r = _req(db, 20, [dict(vm_name="app-10", ram_gb=8)])
    _link(db, r, 1, c)
    db.commit()
    line = fulfil.report(db, {"now": NOW})["requests"][0]["lines"][0]
    assert line["basis"] == "latest" and line["status"] == "ok"


# ---------- X07, API, files, demo seed ----------

def _two_requests(db):
    """#1 diff (RAM 8 asked, 16 built), #2 missing, #3 ok, #4 unlinked: all resolved 1/11/2026 (30 days before NOW)."""
    a, b = _ci(db, "app-01"), _ci(db, "app-02")
    _snap(db, "app-01", T(2026, 11, 2))
    _snap(db, "app-02", T(2026, 11, 2))
    r1 = _req(db, 1, [dict(vm_name="app-01", ram_gb=8, vcpu=4)])
    _req(db, 2, [dict(vm_name="nope-01", ram_gb=4)])
    r3 = _req(db, 3, [dict(vm_name="app-02", ram_gb=16)])
    _req(db, 4, [dict(vm_name="app-03", ram_gb=4, qty=2)])
    _link(db, r1, 1, a)
    _link(db, r3, 1, b)
    db.commit()
    return a


def _x07_ctx(db, **kw):
    from app.correlation import index
    c = index.Ctx(now=NOW)
    c.configured = {"itsm": ["sdp-t"], "virtualization": ["vc1"]}
    c.provision = fulfil.report(db, {"now": NOW})
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_x07_findings_only_for_diff_and_missing(db, ok_sources):  # noqa: F811
    from app.correlation import rules
    a = _two_requests(db)
    got = rules.RULES["X07"].fn(_x07_ctx(db), {"days": 60})
    assert {(f.subject_kind, f.ci_id, f.level) for f in got} == {("ci", None, "warn"), ("ci", a, "warn")} and len(got) == 2
    diff = next(f for f in got if f.ci_id == a)
    assert diff.subject.endswith("|1") and diff.subject.startswith("req:")
    assert "app-01" in diff.title and "10.1.2.3" in diff.title and "SDP 1" in diff.title
    assert [(d["field"], d["value"]) for d in diff.detail] == [("RAM (GB)", "phiếu 8.0 → thực tế 16.0")]
    miss = next(f for f in got if f.ci_id is None)
    assert "SDP 2" in miss.title and "nope-01" in miss.title and miss.detail == []
    assert rules.RULES["X07"].fn(_x07_ctx(db), {"days": 20}) == []          # resolved 30 days ago: outside the window
    assert rules.RULES["X07"].fn(_x07_ctx(db, itsm_backfilled=False), {"days": 60}) is None
    assert rules.RULES["X07"].fn(_x07_ctx(db, configured={"virtualization": ["vc1"]}), {"days": 60}) == []
    from app.correlation.models import FINDING_RULES, XcheckFinding
    assert {"X07", "X08", "X09", "X10", "X11"} <= set(FINDING_RULES) and any("X11" in str(getattr(c, "sqltext", "")) for c in XcheckFinding.__table__.constraints)


def test_provision_api_and_files(db, ok_sources):  # noqa: F811
    from io import BytesIO
    from fastapi import HTTPException
    from openpyxl import load_workbook
    from app.routers import itsm as router
    from app.scope import OwnerScope
    a = _two_requests(db)
    user = NS(display_name="Tester", username="t")
    args = dict(status=None, month=None, since=None, osc=OwnerScope(), user=user, db=db)
    rep = router.provision(**args)
    assert rep["summary"]["diff"] == 1 and rep["summary"]["missing"] == 1 and rep["statusLabels"]["ok"] == "Đạt"
    assert sorted(r["reqId"] for r in router.provision(**{**args, "status": "diff,ok"})["requests"]) == ["1", "3"]
    assert [r["reqId"] for r in router.provision(**{**args, "month": "2026-11"})["requests"]]
    assert router.provision(**{**args, "month": "2026-10"})["requests"] == []
    with pytest.raises(HTTPException):
        router.provision(**{**args, "status": "bogus"})
    with pytest.raises(HTTPException):
        router.provision(**{**args, "since": "xx"})
    pdf, xlsx = router.provision_pdf(**args), router.provision_xlsx(**args)
    assert pdf.media_type == "application/pdf" and pdf.body[:4] == b"%PDF"
    assert xlsx.media_type.endswith("spreadsheetml.sheet")
    wb = load_workbook(BytesIO(xlsx.body))
    assert wb.sheetnames == ["Phiếu", "Dòng & điểm"]
    assert any("RAM (GB): 8.0 → 16.0" in str(c.value) for row in wb["Dòng & điểm"].iter_rows() for c in row)
    # owner scope: only the lines of VMs in scope
    assert [r["reqId"] for r in fulfil.restrict(rep, {a})["requests"]] == ["1"]
    assert fulfil.restrict(rep, set())["summary"]["diff"] == 0 and fulfil.restrict(rep, None) is rep


def test_report_escapes_text(db, ok_sources):  # noqa: F811
    from app import report_provision
    c = _ci(db, "app-01")
    _snap(db, "app-01", T(2026, 11, 2))
    r = _req(db, 1, [dict(vm_name="app-01", ram_gb=8)])
    r.project = "<b>x</b>"
    _link(db, r, 1, c)
    db.commit()
    html = report_provision.render_html(fulfil.report(db, {"now": NOW}), "<i>u</i>")
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html and "<i>u</i>" not in html


def test_seed_demo_is_idempotent_and_covers_cases(db, ok_sources):  # noqa: F811
    for i in range(4):
        _ci(db, f"demo-{i}")
        _snap(db, f"demo-{i}", T(2026, 11, 20), ip=f"10.0.0.{i}")
    _image(db, "demo-0", T(2026, 11, 29))
    db.commit()
    fulfil.seed_demo(db, "sdp-demo")
    fulfil.seed_demo(db, "sdp-demo")
    db.commit()
    assert db.query(ItsmRequest).filter(ItsmRequest.req_id.like("DEMO-PV-%")).count() == 5
    rep = fulfil.report(db, {"now": dt.datetime.utcnow()})
    st = {r["subject"]: r["status"] for r in rep["requests"]}
    assert sorted(st.values()) == ["diff", "diff", "missing", "ok", "unlinked"]
    assert st["Cấp VM đúng cấu hình (demo)"] == "ok" and st["VM chưa được tạo (demo)"] == "missing"


# ---------- Gate 2 fixes (V-02b) ----------

def test_ip_partial_gateway_and_disk_zero():
    assert _check(_line(ip="10.1.2.3, 10.1.2.1"))["points"]["ip"]["state"] == "ok"          # gateway / extra address on the request
    p = _check(_line(ip="10.1.2.3, 10.1.2.1"))["points"]["ip"]
    assert p["note"] and _check(_line(ip="10.1.2.3"))["points"]["ip"]["note"] is None
    assert _check(_line(ip="10.1.2.9, 10.1.2.1"))["points"]["ip"]["state"] == "diff"          # nothing in common
    assert _check(_line(ip="10.1.2.0/24"))["points"]["ip"]["state"] == "na"                  # only a network on the line
    assert _check(_line(disk_gb=100), vm={"snap": {**SNAP, "diskProvGB": 0}})["points"]["diskGB"]["state"] == "nodata"


def test_handover_and_latest_both_must_differ():
    newer = {**SNAP, "ramGB": 32}
    p = _check(_line(ram_gb=32), vm={"snap": SNAP, "snapNow": newer})["points"]["ramGB"]        # fixed after hand-over
    assert (p["state"], p["actual"], p["actualNow"]) == ("ok", 16, 32)
    p = _check(_line(ram_gb=16), vm={"snap": SNAP, "snapNow": newer})["points"]["ramGB"]        # upgraded later, hand-over was right
    assert (p["state"], p["actualNow"]) == ("ok", 32)
    p = _check(_line(ram_gb=64), vm={"snap": SNAP, "snapNow": newer})["points"]["ramGB"]        # still wrong now
    assert (p["state"], p["actual"], p["actualNow"]) == ("diff", 16, 32)
    win = {**SNAP, "guestFullName": "Windows Server 2022 (64-bit)", "guestId": "windows2019srvNext_64Guest"}
    assert _check(_line(os="Windows Server"), vm={"snap": SNAP, "snapNow": win})["points"]["os"]["state"] == "ok"


def test_backup_image_ten_days_old_still_valid(db, ok_sources):  # noqa: F811
    c = _ci(db, "app-01")
    _snap(db, "app-01", T(2026, 11, 2))
    _image(db, "app-01", T(2026, 11, 21), expires=T(2026, 12, 21))                  # 10 days old, not expired
    _image(db, "other", T(2026, 11, 30))                                            # another client: not read for this VM
    r = _req(db, 1, [dict(vm_name="app-01", backup_policy="Daily")], resolved=T(2026, 11, 1))
    _link(db, r, 1, c)
    db.commit()
    assert fulfil.report(db, {"now": NOW})["requests"][0]["lines"][0]["points"]["backup"]["state"] == "ok"
    db.query(BackupImage).filter(BackupImage.client_key == "app-01").update({"expires_at": T(2026, 11, 25)})     # expired
    db.commit()
    assert fulfil.report(db, {"now": NOW})["requests"][0]["lines"][0]["points"]["backup"]["state"] == "diff"


def test_owner_scope_before_status_and_month_vn(db, ok_sources):  # noqa: F811
    a = _two_requests(db)
    rep = fulfil.report(db, {"now": NOW, "ciIds": {a}, "status": "diff"})
    assert [r["reqId"] for r in rep["requests"]] == ["1"] and rep["summary"]["diff"] == 1 and rep["usable"] == USABLE
    assert fulfil.report(db, {"now": NOW, "ciIds": {a}, "status": "missing"})["requests"] == []
    r = _req(db, 9, [dict(vm_name="nope-09", ram_gb=4)], resolved=T(2026, 10, 31, 20))      # 03:00 on 1/11 in Việt Nam
    db.commit()
    assert "9" in [x["reqId"] for x in fulfil.report(db, {"now": NOW, "month": "2026-11"})["requests"]]
    assert r.id and "9" not in [x["reqId"] for x in fulfil.report(db, {"now": NOW, "month": "2026-10"})["requests"]]


def test_x07_pauses_when_source_down_and_index_survives_fulfil_error(db, ok_sources, monkeypatch):  # noqa: F811
    from app.correlation import index, rules
    _two_requests(db)
    assert rules.RULES["X07"].fn(_x07_ctx(db, configured={"itsm": ["s"], "backup": ["nbu"]}, fam_ok={"backup": False}), {"days": 60}) is None
    assert len(rules.RULES["X07"].fn(_x07_ctx(db, configured={"itsm": ["s"], "backup": ["nbu"]}, fam_ok={"backup": True}), {"days": 60})) == 2
    c = index.Ctx(now=NOW)
    c.configured = {"itsm": ["sdp-t"]}
    monkeypatch.setattr(fulfil, "report", lambda *a, **k: 1 / 0)
    index._load_itsm(db, c)                                                         # must not raise
    assert c.provision is None and rules.RULES["X07"].fn(c, {"days": 60}) is None


def test_demo_seed_skipped_with_real_vcenter(db, monkeypatch):  # noqa: F811
    from app.collectors import scheduler
    calls = []
    monkeypatch.setattr(fulfil, "seed_demo", lambda *a: calls.append(a))
    monkeypatch.setattr(scheduler, "SessionLocal", lambda: db)
    settings = NS(vcenters=lambda: [NS(demo=True), NS(demo=False)], itsm=lambda: [NS(demo=True, key="k")])
    monkeypatch.setattr(scheduler, "get_settings", lambda: settings)
    scheduler._seed_demo_fulfil()
    assert calls == []
    settings.vcenters = lambda: [NS(demo=True)]
    scheduler._seed_demo_fulfil()
    assert len(calls) == 1
