"""Dọn rác khép vòng (showback/reclaim_track.py): a real in-memory database walked day by day, fixed prices.
VM "app": 8 vCPU × 100.000 + 32 GB × 20.000 = 1.440.000 compute, 100 GB × 1.000 = 100.000 disk."""
import datetime as dt
import json
import uuid
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import app.main  # noqa: F401  (every model registered)
from app.config import Settings
from app.dsfiles import service as dsfiles
from app.events.models import ChangeLog
from app.models import Base, DatastoreState, HostSnapshot, SnapshotRun, VmSnapshot, VmSnapshotState
from app.showback import reclaim_track as T
from app.showback.models import ReclaimItem, UnitPrice

DAY = dt.timedelta(days=1)
D0 = dt.datetime.utcnow().replace(hour=3, minute=0, second=0, microsecond=0) - 60 * DAY      # 10:00 in Vietnam
COMPUTE, DISK = 1_440_000, 100_000


class World:
    def __init__(self, db):
        self.db, self.n, self.ev = db, -1, 0

    @property
    def now(self):
        return D0 + self.n * DAY

    def day(self, vms, vc="vc1", n=1, hours_ago=1, others=()):
        """Sync `vms` into `vc` and look once a day, n times."""
        out = None
        for _ in range(n):
            self.n += 1
            for key, rows in ((vc, vms), *others):
                at = self.now - dt.timedelta(hours=hours_ago)
                run = SnapshotRun(vcenter_key=key, source="live", status="ok", started_at=at, finished_at=at)
                run.hosts = [HostSnapshot(vcenter_key=key, cluster="CL", host="esx1", cores=64, ram_gb=1024, cpu_usage_pct_raw=20, ram_usage_pct_raw=20)]
                run.vms = [VmSnapshot(**{"vcenter_key": key, "cluster": "CL", "host": "esx1", "datastore": "DS1", **v}) for v in rows]
                self.db.add(run)
            self.db.commit()
            out = T.track(self.db, self.now)
            self.db.commit()
        return out

    def event(self, kind, name="app", vc="vc1", user="HSC\\an"):
        self.ev += 1
        self.db.add(ChangeLog(at=self.now + dt.timedelta(hours=2), vcenter_key=vc, vc_event_id=self.ev, kind=kind, object_name=name, user_name=user))
        self.db.commit()

    def items(self, **kw):
        return self.db.query(ReclaimItem).filter_by(**kw).order_by(ReclaimItem.id).all()


@pytest.fixture()
def w(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    cfgs = [NS(key=k, name=k, platform="vmware", ds_scan=True) for k in ("vc1", "vc2")]
    monkeypatch.setattr(Settings, "vcenters", lambda self: cfgs)
    db = Session(engine)
    for fy in range(D0.year - 1, D0.year + 3):
        for item, amount in (("vcpu", 100_000), ("ram_gb", 20_000), ("disk_gb", 1_000), ("backup_gb", 500)):
            db.add(UnitPrice(fiscal_year=fy, item=item, amount=amount))
    db.add(DatastoreState(vcenter_key="vc1", ds_key="ds-1", name="DS1", ds_type="VMFS", vm_count=3, host_count=4, capacity_gb=1000, backing='{"naa": ["naa.1"]}'))
    db.commit()
    world = World(db)
    world.cfgs = cfgs
    cfgs.pop()                     # one vCenter unless a test adds the second
    yield world
    db.close()


def vm(name="app", uid=None, on=True, **kw):
    return {"vm": name, "instance_uuid": uid or str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "is_powered_on": on, "vcpu": 8, "ram_gb": 32, "disk_prov_gb": 100, "ds_count": 1,
            "ip_address": "10.0.0.5", "cpu_usage_pct_raw": 50, **kw}


IDLE = vm(last_activity_days=40)
OFF = vm(on=False, power_off_days=60, last_activity_days=60)
OTHER = vm("other")


def test_deleted_vm_waits_three_days_and_confirms_compute_only(w):
    w.day([IDLE, OTHER])
    it, = w.items()
    assert (it.kind, it.state, it.saving, it.saving_unsure, it.place, it.ip) == ("idle", "open", COMPUTE, DISK, "ds-1", "10.0.0.5")
    w.event("vm_removed")
    w.day([OTHER], n=3)                                      # noticed on the first of these days
    assert it.state == "open" and it.noticed_at
    assert w.day([OTHER])["done"] == 1
    assert (it.state, it.outcome, it.saving, it.saving_unsure, it.done_by) == ("done", "deleted", COMPUTE, DISK, "HSC\\an")
    assert it.done_at == D0 + dt.timedelta(hours=2)
    assert T.cleaned(w.db, now=w.now)["year"] == {
        "count": 1, "unsureCount": 0, "saving": COMPUTE, "savingUnsure": DISK, "lateSaving": 0, "fileGb": 0, "reverted": 0, "revertedSaving": 0}


def test_no_removal_event_confirms_nothing(w):
    w.day([IDLE, OTHER])
    w.day([OTHER], n=4)
    it, = w.items()
    assert (it.state, it.saving, it.saving_unsure, it.done_by) == ("done", 0, COMPUTE + DISK, None)
    w.n += 10
    dsfiles.store(w.db, "vc1", "ds-1", _files(("[DS1] other/", "other.vmdk")), w.now)
    assert (it.saving, it.saving_unsure) == (0, COMPUTE + DISK)          # a scan without its files is no proof either
    w.n -= 10
    w.day([IDLE, OTHER])                                     # back without ever being confirmed: forgotten, proposed again
    assert [i.state for i in w.items()] == ["open"]


def test_glitch_and_vm_seen_elsewhere_are_no_cleanup(w):
    w.day([IDLE, OTHER])
    w.day([OTHER], n=2)
    w.day([IDLE, OTHER])                                     # one bad read: the wait starts over
    it, = w.items()
    assert it.state == "open" and it.noticed_at is None
    w.cfgs.append(NS(key="vc2", name="vc2", platform="vmware", ds_scan=False))
    w.day([OTHER], n=9, others=(("vc2", [IDLE]),))           # moved to the other vCenter
    assert not w.items(state="done")


def test_unreadable_source_makes_the_wait_longer_and_a_stale_one_is_not_judged(w):
    w.cfgs.append(NS(key="vc2", name="vc2", platform="proxmox", ds_scan=False))
    w.day([IDLE, OTHER])
    w.event("vm_removed")
    w.day([OTHER], n=7)
    assert w.items()[0].state == "open"                      # vc2 never read: the VM may be there
    w.day([OTHER], hours_ago=30)                             # read 30 hours ago: too old to conclude
    assert w.items()[0].state == "open"
    w.day([OTHER])
    it, = w.items()                                          # a removal event, but the VM may live on in vc2: nothing confirmed
    assert (it.state, it.saving, it.saving_unsure) == ("done", 0, COMPUTE + DISK)


def test_idle_vm_powered_off_then_on_again(w):
    w.day([IDLE])
    w.event("vm_powered_off")
    w.day([vm(on=False, power_off_days=1)], n=4)
    it, = w.items()
    assert (it.state, it.outcome, it.saving, it.saving_unsure) == ("done", "off", COMPUTE, 0)
    w.day([vm()])
    assert (it.state, it.saving) == ("reverted", COMPUTE)
    got = T.month(w.db, w.now - DAY, w.now + DAY)
    assert (got["count"], got["saving"], got["reverted"], got["revertedSaving"]) == (0, 0, 1, COMPUTE)


def test_long_off_vm_is_disk_money_until_a_scan_finds_no_file(w):
    w.day([OFF, OTHER])
    it, = w.items()
    assert (it.kind, it.saving, it.saving_unsure) == ("decommission", 0, DISK)
    w.event("vm_removed")
    w.day([OTHER], n=4)
    assert (it.state, it.saving, it.saving_unsure) == ("done", 0, DISK)

    def scan(*files):
        res = {"files": [{"folder": "[DS1] other/", "name": "other.vmx", "sizeBytes": 1, "modified": None},
                         *({"folder": f, "name": n, "sizeBytes": 2 ** 30, "modified": (D0 - 90 * DAY).isoformat() + "Z"} for f, n in files)],
               "used": [], "vmxDirs": ["[DS1] other"], "blocked": None}
        dsfiles.store(w.db, "vc1", "ds-1", res, w.now)
    scan()
    assert it.saving_unsure == DISK                          # too early: files of a fresh unregister are not orphans yet
    w.day([OTHER], n=6)
    scan(("[DS1] app/", "app.vmx"), ("[DS1] app/", "app.vmdk"))
    assert it.saving_unsure == DISK and "vẫn còn file" in it.evidence
    scan(("[DS1] old-name/", "old-name.vmx"), ("[DS1] old-name/", "old-name.vmdk"))      # renamed VM, unregistered only
    assert it.saving_unsure == DISK
    scan()
    assert (it.saving, it.saving_unsure) == (DISK, 0) and "không còn file" in it.evidence
    # the removal month stays "unsure", the money belongs to the period of the scan
    pick = lambda d: (d["count"], d["unsureCount"], d["saving"], d["savingUnsure"], d["lateSaving"])  # noqa: E731
    cut = it.decided_at + DAY
    assert pick(T.month(w.db, D0, cut)) == (0, 1, 0, DISK, 0)
    assert pick(T.month(w.db, cut, w.now + DAY)) == (0, 0, DISK, 0, DISK)
    assert pick(T.month(w.db, D0, w.now + DAY)) == (1, 0, DISK, 0, 0)


def test_blocked_scan_confirms_nothing(w):
    w.day([OFF, OTHER])
    w.event("vm_removed")
    w.day([OTHER], n=12)
    dsfiles.store(w.db, "vc1", "ds-1", {"files": [], "used": [], "vmxDirs": [], "blocked": "thiếu quyền"}, w.now)
    assert w.items()[0].saving_unsure == DISK


QUIET = {"cpu_busy_pct": 3, "cpu_peak_pct": 10, "cpu_days": 20}


def test_vcpu_cut_counts_the_real_cut_and_shrinks_when_it_grows_back(w):
    big = dict(vcpu=16, **QUIET)
    w.day([vm(**big)])
    it, = w.items()
    assert (it.kind, it.qty_before, it.saving) == ("rightsize", 16, 800_000)         # proposal: 16 → 8 vCPU
    w.day([vm(vcpu=0, cpu_usage_pct_raw=0)], n=5)                                    # config not readable: no cut
    assert it.state == "open"
    w.day([vm(vcpu=10)], n=4)
    assert (it.state, it.qty_after, it.saving, it.evidence) == ("done", 10, 600_000, "16 → 10 vCPU")
    w.day([vm(vcpu=12)])
    assert (it.state, it.qty_after, it.saving) == ("done", 12, 400_000)
    w.day([vm(vcpu=16)])
    assert it.state == "reverted"


def test_a_note_after_the_cut_does_not_take_the_credit(w):
    w.db.add_all([ChangeLog(at=w.now + dt.timedelta(hours=h), vcenter_key="vc1", vc_event_id=900 + h, kind="vm_reconfigured", object_name="app", user_name=u,
                            detail=f'{{"changeState": "{s}"}}') for h, u, s in ((1, "cutter", "resource"), (2, "writer", "other"))])
    w.db.flush()
    it = T.Item(kind="rightsize", vcenter_key="vc1", name="app", last_seen=w.now, noticed_at=w.now, qty_before=8, unit_price=1)
    T._decide(it, "cut", 4, NS(db=w.db, at=w.now + DAY, all_read=True))
    assert it.done_by == "cutter"


def test_vcpu_proposal_waits_while_the_history_is_rebuilt(w):
    w.day([vm(vcpu=16, **QUIET)])
    w.day([vm(vcpu=16, **{**QUIET, "cpu_days": 5})], n=10)     # not proposed now, yet nothing says it stopped being true
    assert [i.state for i in w.items()] == ["open"]
    w.day([vm(vcpu=16, cpu_busy_pct=65, cpu_peak_pct=80, cpu_days=14)])      # measured: busy after all
    assert not w.items()


def test_vcpu_proposal_of_a_removed_vm_is_dropped(w):
    w.day([vm(vcpu=16, **QUIET), OTHER])
    w.day([OTHER])
    assert not w.items()


def test_partly_removed_snapshots(w):
    def snap(age, gb):
        w.db.query(VmSnapshotState).delete()
        if gb is not None or age:
            w.db.add(VmSnapshotState(vcenter_key="vc1", vm="app", snapshot_count=1, oldest_at=w.now + DAY - age * DAY, size_gb=gb))
        w.db.commit()
    snap(40, 50)
    w.day([vm()])
    it, = w.items()
    assert (it.kind, it.saving) == ("snapshot", 50_000)
    for _ in range(5):                                       # size not readable: nothing to conclude
        snap(2, None)
        w.day([vm()])
    assert it.state == "open"
    for i in range(4):
        snap(10 + i, 20)                                     # the 40-day one is gone, a newer old one stays
        w.day([vm()])
    assert (it.state, it.saving, it.size_gb) == ("done", 30_000, 30)
    w.day([vm()])
    assert [(i.state, i.saving) for i in w.items()] == [("done", 30_000), ("open", 20_000)]


def test_no_longer_proposed_is_not_cleaned(w):
    w.day([IDLE])
    w.day([vm()], n=7)                                       # used again
    assert [i.state for i in w.items()] == ["open"]
    assert w.day([vm()])["dropped"] == 1 and not w.items()


def test_removed_source_duplicate_names_and_import_are_not_followed(w):
    w.day([IDLE, vm(uid=str(uuid.uuid4()), last_activity_days=40)])
    assert not w.items()                                     # two VMs "app" in one vCenter
    w.day([IDLE])
    assert len(w.items()) == 1
    w.cfgs[0] = NS(key="vc9", name="vc9", platform="vmware", ds_scan=False)
    w.day([], vc="vc9")
    assert not w.items()                                     # the vCenter left the configuration: not a clean-up
    w.cfgs.clear()
    assert T.track(w.db, w.now) is None


def test_empty_datastore(w):
    w.db.add(DatastoreState(vcenter_key="vc1", ds_key="ds-2", name="OLD", ds_type="VMFS", vm_count=0, host_count=4, capacity_gb=2048,
                            backing=json.dumps({"naa": ["naa.2"]})))
    w.day([OTHER])
    it, = w.items()
    assert (it.kind, it.name, it.saving) == ("empty_datastore", "OLD", 0)
    w.db.query(DatastoreState).filter_by(ds_key="ds-2").delete()
    for _ in range(4):
        w.db.query(DatastoreState).update({"captured_at": w.now + DAY})
        w.day([OTHER])
    assert (it.state, it.outcome, it.size_gb) == ("done", "returned", 2048)


def _files(*paths):
    return {"files": [{"folder": f, "name": n, "sizeBytes": 10 * 2 ** 30, "modified": (D0 - 90 * DAY).isoformat() + "Z"} for f, n in paths],
            "used": [], "vmxDirs": [], "blocked": None}


def test_orphan_files(w):
    a, a_flat, b, c = ("[DS1] x/", "a.vmdk"), ("[DS1] x/", "a-flat.vmdk"), ("[DS1] x/", "b.vmdk"), ("[DS1] y/", "c.vmdk")
    w.day([OTHER])
    for _ in range(2):
        dsfiles.store(w.db, "vc1", "ds-1", _files(a, a_flat, b, c), w.now)
    w.day([OTHER])
    dsfiles.store(w.db, "vc1", "ds-1", _files(a, a_flat, b, c), w.now)
    assert sorted(i.name for i in w.items(state="open")) == ["[DS1] x/a.vmdk", "[DS1] x/b.vmdk", "[DS1] y/c.vmdk"]
    # only the descriptor of a is gone (its data stays), b is really gone, c is in use again; the datastore was renamed meanwhile
    ren = [(f.replace("DS1", "DS-NEW"), n) for f, n in (a_flat, c)]
    dsfiles.store(w.db, "vc1", "ds-1", {**_files(*ren), "used": ["[DS-NEW] y/c.vmdk"]}, w.now)
    got = w.items()
    assert [(i.name, i.state, i.saving, i.size_gb) for i in got] == [("[DS1] x/b.vmdk", "done", 0, 10)]
    assert T.cleaned(w.db, now=w.now)["year"]["fileGb"] == 10


def test_drop_files_used_again(w):
    w.day([OTHER])
    w.db.add(ReclaimItem(kind="orphan_vmdk", vcenter_key="vc1", object_key=T._file_key("ds-1", "[DS1] x/a.vmdk"), name="[DS1] x/a.vmdk", place="ds-1",
                         last_seen=w.now, proposed_at=w.now))
    w.db.flush()
    T.drop_files(w.db, "vc1", [("ds-1", "[DS1] X/A.vmdk")])
    assert not w.items()


def test_once_per_vietnam_day(monkeypatch, w):
    import app.database as database
    monkeypatch.setattr(database, "SessionLocal", lambda: Session(w.db.get_bind()))
    w.day([IDLE])
    assert T.maybe_track(w.now)["open"] == 1
    assert T.maybe_track(w.now + dt.timedelta(hours=1)) is None
    assert T.maybe_track(w.now + DAY) is not None


def test_owner_filter_and_retention(w):
    from app.collectors.retention import purge_older_than
    for i, at in enumerate((w.now, w.now - 1200 * DAY)):
        w.db.add(ReclaimItem(kind="idle", vcenter_key="vc1", object_key=f"k{i}", name=f"v{i}", system_id=7, state="done", outcome="off", saving=5,
                             last_seen=at, proposed_at=at, decided_at=at))
    w.db.commit()
    scope = lambda ids: NS(active=True, resolve=lambda db: {"systemIds": frozenset(ids)})  # noqa: E731
    assert [x["name"] for x in T.cleaned(w.db, scope({7}), w.now)["items"]] == ["v0"]
    assert T.cleaned(w.db, scope({8}), w.now)["items"] == []
    assert purge_older_than(w.db, ReclaimItem, ReclaimItem.decided_at, 36, w.now) == 1


def test_monthly_report_and_excel(w):
    import io

    from openpyxl import load_workbook

    from app import excel_reclaim, report_monthly
    from app.monthly import service as monthly
    w.day([IDLE, OTHER])
    w.event("vm_removed")
    w.day([OTHER], n=4)
    month = (w.now + dt.timedelta(hours=7)).strftime("%Y-%m")
    c = T.month(w.db, *monthly.window(month))
    assert [(k["label"], k["count"], k["saving"], k["savingUnsure"]) for k in c["byKind"]] == [("Thu hồi VM không dùng", 1, COMPUTE, DISK)]
    html = report_monthly._cleaned(c)
    assert "1.440.000" in html and "100.000" in html and "HSC" not in html           # who did it stays out of the PDF
    assert report_monthly._cleaned(None) == report_monthly._NA
    assert "đã dọn 1 mục, tiết kiệm xác nhận 1.440.000 đ / tháng" in monthly.headline({"label": "x", "cleaned": c})
    d = {"items": [], "held": [], "bySystem": [], "year": 2026, "total": {"count": 0, "saving": 0}, "cleaned": T.cleaned(w.db, now=w.now), "hostSaving": None}
    rows = [[x.value for x in r] for r in load_workbook(io.BytesIO(excel_reclaim.build_xlsx(d)))["Đã dọn"].iter_rows()]
    assert rows[-1][:4] == ["Thu hồi VM không dùng", "app", "10.0.0.5", "vc1"] and rows[-1][8:10] == [COMPUTE, DISK] and rows[-1][11] == "HSC\\an"


def test_moved_vm_is_counted_once(w):
    w.cfgs.append(NS(key="vc2", name="vc2", platform="vmware", ds_scan=False))
    big = dict(vcpu=16, **QUIET)
    w.day([vm(**big), OTHER], others=(("vc2", [vm("x")]),))
    w.day([OTHER], others=(("vc2", [vm(**big)]),))
    assert [(i.vcenter_key, i.state) for i in w.items()] == [("vc2", "open")]
    w.day([OTHER], n=5, others=(("vc2", [vm(vcpu=10)]),))
    assert [(i.vcenter_key, i.saving) for i in w.items(state="done")] == [("vc2", 600_000)]


def test_disks_on_several_datastores_are_never_confirmed(w):
    w.day([{**OFF, "ds_count": 2}, {**IDLE, "vm": "b", "instance_uuid": str(uuid.uuid4()), "ds_count": None}])
    assert [i.place for i in w.items()] == [None, None]


def test_mass_disappearance_is_not_called_cleaned(w):
    from app.monthly.service import headline
    many = [vm(f"v{i}", last_activity_days=40) for i in range(5)]
    w.day([*many, OTHER])
    w.day([OTHER], n=4)                                      # e.g. the account lost a folder: no event
    y = T.cleaned(w.db, now=w.now)["year"]
    assert (y["count"], y["unsureCount"], y["saving"]) == (0, 5, 0) and "đã dọn" not in headline({"label": "x", "cleaned": y})


def test_unreadable_vm_is_not_powered_off(w):
    w.day([IDLE])
    w.day([vm(on=False, vcpu=0, ram_gb=0)], n=5)
    assert w.items()[0].state == "open" and w.items()[0].noticed_at is None


def test_scan_survives_a_failing_follow_up(w, monkeypatch):
    monkeypatch.setattr(T, "on_scan", lambda *a: 1 / 0)
    assert dsfiles.store(w.db, "vc1", "ds-1", _files(("[DS1] x/", "a.vmdk")), w.now) == 1
    from app.dsfiles.models import DsFileFinding, DsScanState
    assert w.db.query(DsFileFinding).count() == 1 and w.db.query(DsScanState).one().status == "ok"


def test_one_open_row_per_object(w):
    from sqlalchemy.exc import IntegrityError
    row = lambda state: ReclaimItem(kind="idle", vcenter_key="vc1", object_key="k", name="v", state=state, last_seen=w.now, proposed_at=w.now)  # noqa: E731
    w.db.add_all([row("open"), row("done"), row("done")])
    w.db.commit()
    w.db.add(row("open"))
    with pytest.raises(IntegrityError):
        w.db.flush()
    w.db.rollback()
