"""Trợ lý sự cố (events/assist.py): ranked probable causes with evidence, similar incidents and how they were handled, note action, AI."""
import datetime as dt
import json

import pytest

from app import ai_platform, vm_ip
from app.cmdb.models import Ci, CiLink, vc_key
from app.config import get_settings
from app.database import SessionLocal
from app.events import assist as A
from app.events.models import ChangeCursor, ChangeLog, MaintWindow, OpsEvent, OpsEventOpen, OpsIncident
from app.models import AuditLog, JobRun, SnapshotRun, VmSnapshot
from app.shared import ai_transport as transport
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

T = dt.datetime(2026, 11, 20, 10, 0)
M, H, D = dt.timedelta(minutes=1), dt.timedelta(hours=1), dt.timedelta(days=1)
VC = "tlvc"


# ---------------------------------------------------------------- pure
def test_signature_drops_object_and_measures_but_keeps_codes():
    assert A.signature("VM app01: ổ C: dùng 92,5 % · đầy sau ~5 ngày", "app01") == A.signature("VM db-7: ổ C: dùng 81 %", "db-7")
    assert A.signature("Host esx1: phần cứng cảnh báo", "esx1") == A.signature("Host esx2: phần cứng vượt ngưỡng", "esx2")
    assert A.signature("x: lỗi 129 trên 4 VM") != A.signature("x: lỗi 13 trên 4 VM")
    assert A.signature("Máy chủ esx-r7-01 (ABC1234): linh kiện hỏng", "ABC1234", "esx-r7-01") == A.signature("Máy chủ db9 (XYZ): linh kiện hỏng", "XYZ", "db9")
    assert A.signature("12 client quá RPO") == A.signature("13 client quá RPO")
    assert "/database" in A.signature("VM db: ổ /database dùng 90 %", "db")
    assert A.signature("S01-1A2B · Serial lệch") == A.signature("S01-9F00 · Serial lệch")


def test_change_confidence_one_hour_poll():
    c = lambda ago, user="LAB\\an": A.change_confidence(T - ago, user, T, H)       # noqa: E731
    assert c(90 * M) == ("high", False)
    assert c(20 * H) == ("medium", False)
    assert c(30 * M) == ("medium", True)                    # inside the read interval: may be the repair
    assert c(90 * M, None) == ("low", False)                # DRS
    assert c(90 * M, "LAB\\svc-netbackup") == ("low", False)
    assert A.change_confidence(T - 5 * M, "LAB\\an", T, 0 * M) == ("high", False)      # vCenter event: exact time


def test_event_confidence():
    e = lambda ago, level="crit", weak=False: A.event_confidence(T - ago, level, weak, T, H)      # noqa: E731
    assert (e(0 * H), e(3 * H), e(4 * H), e(26 * H)) == ("high", "high", "medium", None)
    assert (e(0 * H, "warn"), e(0 * H, weak=True)) == ("low", "low")


# ---------------------------------------------------------------- database
def _wipe(db):
    db.query(JobRun).filter(JobRun.source_key == VC).delete()
    for m in (OpsEvent, OpsEventOpen, OpsIncident, ChangeLog, ChangeCursor, MaintWindow):
        db.query(m).delete()
    ids = [i for (i,) in db.query(Ci.id).filter(Ci.source_key.like(f"{VC}:%"))]
    db.query(CiLink).filter(CiLink.from_ci.in_(ids or [-1])).delete(synchronize_session=False)
    db.query(Ci).filter(Ci.id.in_(ids or [-1])).delete(synchronize_session=False)
    db.query(VmSnapshot).filter(VmSnapshot.vcenter_key == VC).delete()
    db.query(SnapshotRun).filter(SnapshotRun.vcenter_key == VC).delete()
    db.commit()


class World:
    def __init__(self, db):
        self.db, self.n = db, 0
        db.add(ChangeCursor(vcenter_key=VC, until=T + D))

    def ci(self, typ, name, key=None):
        c = Ci(type=typ, source_kind="vcenter", source_key=vc_key(VC, key or name), name=name, status="active", attrs=json.dumps({"vcenterKey": VC}))
        self.db.add(c)
        self.db.flush()
        return c.id

    def link(self, a, b, rel, conf="strong"):
        self.db.add(CiLink(from_ci=a, to_ci=b, relation=rel, source="test", confidence=conf, first_seen=T, last_seen=T))

    def inc(self, ci, source="alarm", title="Alarm CPU — x", at=T, level="crit", key=None, **kw):
        """An incident with its opening event."""
        self.n += 1
        i = OpsIncident(ci_id=ci, root_ci_id=ci, group_key=f"g{self.n}", source=source, title=title, status=kw.pop("status", "open"), peak_level=level,
                        opened_at=at, event_count=1, **kw)
        self.db.add(i)
        self.db.flush()
        self.ev(i.id, ci, source, title, at, level, key)
        return i.id

    def ev(self, iid, ci, source, title, at, level="crit", key=None, transition="open"):
        self.db.add(OpsEvent(at=at, source=source, ci_id=ci, incident_id=iid, event_key=key or f"{source}|{ci}", level=level, transition=transition, title=title))
        self.db.flush()

    def chg(self, ci, kind, at, user="LAB\\an", name="x", state=None):
        self.n += 1
        self.db.add(ChangeLog(at=at, vcenter_key=VC, vc_event_id=self.n, kind=kind, ci_id=ci, user_name=user, object_type="vm", object_name=name,
                              detail=json.dumps({"changeState": state} if state else {})))

    def run(self, at, vms):
        """vms = [(name, host, datastore, used GB)]"""
        r = SnapshotRun(vcenter_key=VC, status="ok", source="live", started_at=at, finished_at=at)
        self.db.add(r)
        self.db.flush()
        for name, host, ds, gb in vms:
            self.db.add(VmSnapshot(run_id=r.id, vcenter_key=VC, vm=name, host=host, datastore=ds, disk_used_gb=gb, captured_at=at, cluster="c", ip_address="10.9.0.7"))


@pytest.fixture()
def w(app_, monkeypatch):
    monkeypatch.setattr(get_settings(), "poll_interval_minutes", 60)
    vm_ip.invalidate()
    s = SessionLocal()
    _wipe(s)
    yield World(s)
    s.rollback()
    _wipe(s)
    s.close()


def _causes(w, iid):
    w.db.commit()
    r = A.assist(w.db, iid)
    return r, [(c["kind"], c["confidence"], c["title"]) for c in r["causes"]]


def test_failed_host_of_a_vm_that_ha_already_moved(w):
    vm, old, new = w.ci("vm", "tl-app"), w.ci("hypervisor_host", "tl-esx1"), w.ci("hypervisor_host", "tl-esx2")
    srv = w.ci("physical_server", "TLTAG1")
    w.link(vm, new, "hosted_on")                             # the CI registry already shows the new host
    w.link(old, srv, "runs_on")
    w.run(T - 2 * H, [("tl-app", "tl-esx1", "ds", 10)])
    w.run(T - 2 * M, [("tl-app", "tl-esx2", "ds", 10)])
    w.ev(None, srv, "hardware", "Máy chủ TLTAG1: linh kiện hỏng", T)
    iid = w.inc(vm)
    r, got = _causes(w, iid)
    assert got == [("event", "high", "Máy chủ TLTAG1: linh kiện hỏng")]
    assert r["causes"][0]["ci"]["name"] == "TLTAG1" and "cùng lượt đọc" in r["causes"][0]["detail"] and r["lagMinutes"] == 60


def test_old_cleared_weak_and_unrelated_events(w):
    vm, ds, host = w.ci("vm", "tl-app"), w.ci("datastore", "tl-ds"), w.ci("hypervisor_host", "tl-esx1")
    w.link(vm, ds, "stored_on")
    w.link(vm, host, "hosted_on", "weak")
    w.ev(None, ds, "datastore", "Datastore tl-ds: dùng 91 %", T - 40 * D, "bad")                     # full for weeks: background
    w.ev(None, ds, "storage", "Mảng lỗi đã hết", T - 5 * H, key="s1")
    w.ev(None, ds, "storage", "Mảng lỗi đã hết", T - 4 * H, None, "s1", "clear")                     # over before the onset
    w.ev(None, ds, "lifecycle", "Datastore hết hỗ trợ", T)                                          # no cause of an alarm
    w.ev(None, host, "health", "Host tl-esx1: phần cứng", T)                                          # only a weak link
    w.ev(None, host, "alarm", "Alarm mở quá muộn", T + 3 * H)
    r, got = _causes(w, w.inc(vm))
    assert got == [("event", "low", "Host tl-esx1: phần cứng")]
    assert [c["title"] for c in r["standing"]] == ["Datastore tl-ds: dùng 91 %"]


def test_main_event_is_the_new_peak_of_a_long_lived_incident(w):
    vm = w.ci("vm", "tl-app")
    iid = w.inc(vm, "snapshot", "VM tl-app: 1 snapshot", T - 60 * D, "warn")
    w.db.get(OpsIncident, iid).peak_level = "crit"
    w.ev(iid, vm, "alarm", "Alarm CPU — tl-app", T)
    w.chg(vm, "vm_reconfigured", T - 90 * M)
    w.chg(vm, "vm_reconfigured", T - 20 * H)
    w.chg(vm, "vm_migrated", T - 90 * M, None)
    r, got = _causes(w, iid)
    assert r["event"]["title"] == "Alarm CPU — tl-app"
    assert got == [("change", "high", "Đổi cấu hình VM: x"), ("change", "low", "Di chuyển VM: x")]
    assert "2 lần trong 24 giờ" in r["causes"][0]["detail"] and "không do người" in r["causes"][1]["detail"]
    assert [c["title"] for c in r["standing"]] == ["VM tl-app: 1 snapshot"]


def test_old_peak_that_cleared_does_not_lead(w):
    vm = w.ci("vm", "tl-app")
    iid = w.inc(vm, "alarm", "Alarm cũ", T - 30 * D, "crit", "old")
    w.ev(iid, vm, "alarm", "Alarm cũ", T - 29 * D, None, "old", "clear")
    w.ev(iid, vm, "contention", "VM tl-app: nghẽn", T, "bad", "new")
    assert _causes(w, iid)[0]["event"]["title"] == "VM tl-app: nghẽn"


def test_backup_client_is_its_vm_unless_ambiguous(w):
    cli, vm, host = w.ci("backup_client", "tl-app.x"), w.ci("vm", "tl-app"), w.ci("hypervisor_host", "tl-h")
    w.link(vm, cli, "protected_by", "weak")
    w.link(vm, host, "hosted_on")
    w.ev(None, host, "health", "Host tl-h: phần cứng", T)
    w.chg(vm, "vm_powered_off", T - 90 * M, name="tl-app")
    iid = w.inc(cli, "backup", "tl-app.x: lỗi 58")
    assert sorted(_causes(w, iid)[1]) == [("change", "high", "Tắt VM: tl-app"), ("event", "high", "Host tl-h: phần cứng")]
    vm2 = w.ci("vm", "tl-app2")
    w.link(vm2, cli, "protected_by", "weak")
    assert _causes(w, iid)[1] == [("event", "low", "Host tl-h: phần cứng")]


def test_onset_window_grows_while_the_source_was_not_read(w):
    vm = w.ci("vm", "tl-app")
    for ago, status in ((5 * H, "ok"), (4 * H, "error"), (2 * H, "error"), (3 * M, "ok")):
        w.db.add(JobRun(job="sync", family="virtualization", source_key=VC, started_at=T - ago, status=status))
    w.chg(vm, "vm_reconfigured", T - 6 * H)
    w.chg(vm, "vm_powered_off", T - 3 * H)
    r, got = _causes(w, w.inc(vm))
    assert r["lagMinutes"] == 300 and sorted(g[:2] for g in got) == [("change", "high"), ("change", "medium")]
    assert "thao tác xử lý" in next(c for c in r["causes"] if c["confidence"] == "medium")["detail"]


def test_cluster_capacity_host_in_maintenance_and_new_vms(w):
    cl, h1 = w.ci("cluster", "tl-cl"), w.ci("hypervisor_host", "tl-esx1")
    w.link(h1, cl, "member_of")
    for n in range(20):
        v = w.ci("vm", f"tl-v{n}")
        w.link(v, h1, "hosted_on")
        if n < 4:
            w.chg(v, "vm_created", T - 5 * H, name=f"tl-v{n}")
        w.chg(v, "vm_reconfigured", T - 5 * H, "LAB\\svc-backup")            # nightly backup: ignored
    w.chg(h1, "host_maintenance_enter", T - 3 * H, name="tl-esx1")
    w.run(T - 2 * H, [("tl-v3", "tl-esx1", "ds", 1)])
    r, got = _causes(w, w.inc(cl, "capacity", "Cluster tl-cl: CPU 95 % · RAM 80 %"))
    assert got == [("load", "high", "Host vào bảo trì: tl-esx1"), ("load", "medium", "Tạo VM: 4 VM trong 24 giờ trước")]
    assert [(v["vm"], v["ip"]) for v in r["causes"][1]["vms"]] == [("tl-v3", "10.9.0.7"), ("tl-v2", None), ("tl-v1", None)]        # rule 9


def test_a_note_on_a_vm_is_no_strong_cause(w):
    vm, host = w.ci("vm", "tl-app"), w.ci("hypervisor_host", "tl-h")
    w.link(vm, host, "hosted_on")
    w.chg(vm, "vm_reconfigured", T - 5 * M, name="tl-app", state="other")
    assert _causes(w, w.inc(vm))[1] == [("change", "low", "Đổi cấu hình VM: tl-app")]
    assert [g for g in _causes(w, w.inc(host, "capacity", "Host tl-h: CPU 95 %"))[1] if g[0] == "load"] == []
    w.chg(vm, "vm_reconfigured", T - 6 * M, name="tl-app", state="resource")          # an older real one still counts
    assert [g[0] for g in _causes(w, w.inc(host, "capacity", "Host tl-h: CPU 95 %"))[1]].count("load") == 1
    assert _causes(w, w.inc(vm))[1][0][1] != "low"


def test_datastore_growth(w):
    ds = w.ci("datastore", "tl-ds", "datastore-9")
    w.run(T - 8 * D, [("tl-a", "h", "tl-ds", 100), ("tl-b", "h", "tl-ds", 50)])
    w.run(T - 1 * H, [("tl-a", "h", "tl-ds", 400), ("tl-b", "h", "tl-ds", 50)])
    w.run(T + 5 * D, [("tl-a", "h", "tl-ds", 9000)])                          # after the incident: not evidence
    r, got = _causes(w, w.inc(ds, "datastore", "Datastore tl-ds: dùng 91 %"))
    assert got == [("growth", "medium", "VM tăng dung lượng trong 7 ngày trước: 1 VM nhiều nhất thêm 300 GB")]
    assert r["causes"][0]["vms"][0]["gb"] == 300 and r["causes"][0]["vms"][0]["how"] == "tăng"


def test_shared_datastore_and_unrelated_neighbours(w):
    cl, h, ds = w.ci("cluster", "tl-cl"), w.ci("hypervisor_host", "tl-h"), w.ci("datastore", "tl-ds")
    w.link(h, cl, "member_of")
    vms = [w.ci("vm", f"tl-v{n}") for n in range(20)]
    for n, v in enumerate(vms):
        w.link(v, h, "hosted_on")
        if n < 4:
            w.link(v, ds, "stored_on")
    ids = [w.inc(v, title=f"Alarm disk — tl-v{n}", at=T + n * M) for n, v in enumerate(vms[:3])]
    r, got = _causes(w, ids[0])
    assert [g[:2] for g in got] == [("shared", "medium")]                     # 3 of the 4 VMs of tl-ds; 3 of 20 on the host says nothing
    assert r["causes"][0]["ci"]["name"] == "tl-ds"


def test_shared_root_of_an_open_contention_incident(w, monkeypatch):
    """The pool or host behind many slow VMs: only while open, only for a VM of the root / the host that is the root."""
    from app.contention import advice, service as contention
    cl, h, vm, far = w.ci("cluster", "tl-cl"), w.ci("hypervisor_host", "tl-h"), w.ci("vm", "tl-v1"), w.ci("vm", "tl-far")
    pool = {"kind": "pool_cpu", "name": "RP-secret", "vms": ["tl-v1", "b", "c"], "count": 3, "text": "Pool RP-secret đầy.", "action": "Nâng limit.",
            "title": "3 VM cùng bị một resource pool giữ lại"}
    host = {**pool, "kind": "paths", "name": "tl-h", "title": "3 VM chờ disk trên một host đang mất đường tới LUN", "text": "Mất đường."}
    asked = []
    monkeypatch.setattr(contention, "for_entity", lambda db, kind, name, vc: {"cluster": "tl-cl", "latencyMs": 30.0})
    monkeypatch.setattr(advice, "cluster_roots", lambda db, vc, name: asked.append((vc, name)) or ([pool, host], T))
    r, got = _causes(w, w.inc(vm, "contention", "VM tl-v1: nghẽn tài nguyên"))
    assert got == [("root", "medium", "3 VM cùng bị một resource pool giữ lại"), ("root", "medium", "3 VM chờ disk trên một host đang mất đường tới LUN")]
    assert [c["ci"]["name"] for c in r["causes"]] == ["tl-cl", "tl-h"] and "Theo số đo lúc 17:00 20/11" in r["causes"][0]["detail"]
    assert "RP-secret" not in json.dumps(A.ai_facts(r), ensure_ascii=False)          # the pool name is not masked, so it is not sent
    assert [t for *_, t in _causes(w, w.inc(h, "contention", "Host tl-h: nghẽn tài nguyên"))[1]] == ["3 VM chờ disk trên một host đang mất đường tới LUN"]
    assert len(_causes(w, w.inc(cl, "contention", "Cluster tl-cl: 5/9 VM bị nghẽn"))[1]) == 2 and set(asked) == {(VC, "tl-cl")}
    asked.clear()
    for i in (w.inc(vm, "contention", "VM tl-v1: nghẽn tài nguyên", status="resolved"), w.inc(vm, "alarm")):
        assert "root" not in [k for k, *_ in _causes(w, i)[1]]
    assert asked == []
    assert _causes(w, w.inc(far, "contention", "VM tl-far: nghẽn tài nguyên"))[1] == []


def test_maintenance_window_and_static_source(w):
    host = w.ci("hypervisor_host", "tl-h")
    srv = w.ci("physical_server", "TLTAG2")
    w.link(host, srv, "runs_on")
    w.db.add(MaintWindow(title="Vá ESXi", scope="ci", scope_id=host, starts_at=T - H, ends_at=T + H))
    w.ev(None, srv, "hardware", "Máy chủ hỏng", T)
    w.chg(host, "host_maintenance_enter", T - 90 * M, name="tl-h")
    _, got = _causes(w, w.inc(host, "health", "Host tl-h: phần cứng"))
    assert got[0] == ("maint", "high", "Trong cửa sổ bảo trì “Vá ESXi”") and ("event", "high", "Máy chủ hỏng") in got
    r, got = _causes(w, w.inc(host, "config", "Host tl-h: chưa đạt “NTP”"))      # an audit finding is not caused by the window
    assert got == [("change", "medium", "Host vào bảo trì: tl-h")]
    assert [c["title"] for c in r["context"]] == ["Trong cửa sổ bảo trì “Vá ESXi”"] and r["context"][0]["endsAt"]


def test_a_window_over_everything_is_context_not_a_cause(w):
    host = w.ci("hypervisor_host", "tl-h")
    w.db.add(MaintWindow(title="Bảo trì đêm", scope="all", starts_at=T - H, ends_at=T + H))
    r, got = _causes(w, w.inc(host, "health", "Host tl-h: phần cứng"))
    assert not [c for c in got if c[0] == "maint"]
    assert [c["title"] for c in r["context"]] == ["Trong cửa sổ bảo trì “Bảo trì đêm”"]


def test_nothing_found_says_what_is_missing(w):
    vm = w.ci("vm", "tl-app")
    w.db.query(ChangeCursor).update({"until": T - 30 * M})                 # read earlier in the same round: complete
    iid = w.inc(vm)
    assert _causes(w, iid)[0]["gaps"] == []
    w.db.query(ChangeCursor).delete()
    r, got = _causes(w, iid)
    assert got == [] and r["gaps"] == ["ICO không có nhật ký thay đổi của tlvc."]
    r, got = _causes(w, w.inc(None, "backup", "Tỷ lệ thành công 80 %", key="bk"))
    assert got == [] and "không gắn với đối tượng" in r["gaps"][0]


def test_similar_incidents_and_how_they_were_handled(w):
    a, b = w.ci("vm", "tl-a"), w.ci("vm", "tl-b")
    done = dict(status="resolved", resolved_by="system")
    noted = w.inc(a, title="Alarm CPU — tl-a", at=T - 90 * D, resolved_at=T - 90 * D + 2 * H, note="Tăng 2 vCPU", **done)
    acted = w.inc(a, title="Alarm CPU — tl-a", at=T - 30 * D, resolved_at=T - 30 * D + 4 * H, **done)
    w.chg(a, "vm_powered_off", T - 30 * D + H)
    w.inc(a, title="Alarm CPU — tl-a", at=T - 10 * D, resolved_at=T - 10 * D + 1 * H, **done)            # cleared by itself
    other = w.inc(b, title="Alarm CPU — tl-b", at=T - 5 * D, resolved_at=T - 5 * D + H, note="Tắt antivirus quét", **done)
    w.inc(b, title="Alarm CPU — tl-b", at=T - 4 * D, resolved_at=T - 4 * D + H, **done)                   # elsewhere without a note
    w.inc(b, title="Alarm RAM — tl-b", at=T - 3 * D, note="Khác loại", **done)
    w.inc(a, title="Alarm CPU — tl-a", at=T + D, note="Sau đó", **done)
    iid = w.inc(a, title="Alarm CPU — tl-a")
    w.db.commit()
    s = A.assist(w.db, iid)["similar"]
    assert [(i["id"], i["why"]) for i in s["items"]] == [(noted, "same"), (acted, "same"), (other, "kind")]
    assert [x["label"] for x in s["items"][1]["actions"]] == ["Tắt VM"]
    assert (s["total"], s["unexplained"], s["medianMinutes"]) == (3, 1, 120)


def test_note_on_a_closed_incident_keeps_the_old_text_in_the_audit(w, admin):
    iid = w.inc(None, key="n1", status="resolved", resolved_at=T, resolved_by="system", note="Cũ")
    w.db.commit()
    r = admin.post(f"/api/incidents/{iid}/note", json={"note": " Thay nguồn PSU 2 "})
    assert r.status_code == 200 and r.json()["note"] == "Thay nguồn PSU 2" and r.json()["status"] == "resolved"
    row = w.db.query(AuditLog).filter(AuditLog.action == "incident.note").order_by(AuditLog.id.desc()).first()
    assert json.loads(row.detail)["oldNote"] == "Cũ"


def test_api_and_ai_off_by_default_without_notes_or_people(w, admin, monkeypatch):
    vm = w.ci("vm", "tl-secret-vm")
    w.inc(vm, title="Alarm CPU — tl-secret-vm", at=T - 9 * D, note="Ghi chú riêng", status="resolved", resolved_at=T - 8 * D)
    w.chg(vm, "vm_reconfigured", T - 90 * M, "LAB\\nguyen.van.an", "tl-secret-vm")
    w.db.add(MaintWindow(title="Gọi anh Nam", scope="all", starts_at=T - H, ends_at=T + H, note="mã tạm abc"))
    iid = w.inc(vm, title="Alarm CPU — tl-secret-vm")
    w.db.commit()
    assert admin.get(f"/api/incidents/{iid}/assist").json()["causes"][0]["user"] == "LAB\\nguyen.van.an"
    assert admin.get("/api/incidents/99999999/assist").status_code == 404
    seen = []

    def fake(cfg, system, text, schema, max_tokens):
        seen.append(text)
        return {"summary": "Xem thay đổi cấu hình trước.", "checks": ["c"] * 9, "unknowns": []}
    monkeypatch.setattr(transport, "complete_json", fake)
    admin.put("/api/admin/ai", json={"provider": "anthropic", "apiKey": "sk-ant-test-0123456789", "allowExternal": True})
    assert ai_platform.TASKS["incident_assist"][2] is False
    assert admin.post(f"/api/incidents/{iid}/assist/ai").status_code == 409 and seen == []
    admin.put("/api/admin/ai", json={"tasks": {"incident_assist": True}})
    r = admin.post(f"/api/incidents/{iid}/assist/ai")
    assert r.status_code == 200, r.text
    assert len(r.json()["checks"]) == 6
    assert "nguyen.van.an" not in seen[0] and "Ghi chú riêng" not in seen[0] and "Đổi cấu hình VM" in seen[0]
    assert "anh Nam" not in seen[0] and "mã tạm" not in seen[0]


def test_every_source_has_a_sync_family_or_is_an_audit():
    from app.events.service import SOURCES, SYNC_FAMILY
    from app.source_status import FAMILIES
    assert set(SOURCES) == set(SYNC_FAMILY) | A.STATIC and set(SYNC_FAMILY.values()) <= set(FAMILIES)


def test_vcenter_solution_users_are_not_people():
    assert not A.by_person("VSPHERE.LOCAL\\machine-1f2e3d4c-aaaa-bbbb-cccc-0123456789ab")
    assert A.by_person("LAB\\machine-ops")


def test_strong_link_wins_over_weak_between_the_same_cis(w):
    from app.cmdb.impact import DependencyGraph
    from app.cmdb.models import primary_links
    a, b = w.ci("vm", "a"), w.ci("hypervisor_host", "b")
    w.link(a, b, "hosted_on")
    w.link(a, b, "runs_on", "weak")
    w.db.flush()
    g = DependencyGraph(w.db, primary_links())
    assert g.reach(a, g.up) == {b: False} and set(g.reach(b, g.down, strong=True)) == {a}


def test_list_sig_groups_the_same_problem_on_other_objects():
    assert A.list_sig("arch01.corp.local: chưa backup được", None) == A.list_sig("arch16.corp.local: chưa backup được", "arch16")
    assert A.list_sig("WIN-FS-DAILY: 3 đêm backup thiếu / lỗi", None) == A.list_sig("SQL-DB-DAILY: 2 đêm backup thiếu / lỗi", None)
    assert A.list_sig("arch01.corp.local: chưa backup được", None) != A.list_sig("arch01.corp.local: lỗi liên tiếp", None)
    assert A.list_sig("Storage: lỗi", None) != A.list_sig("Backup: lỗi", None)          # a plain word is not an object name
