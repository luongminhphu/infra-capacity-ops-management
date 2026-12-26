"""LK-4b: a slow volume is one inbox item and one incident with the VMs that wait for it."""
import datetime as dt
import json

import pytest

from app import inbox, metrics
from app.cmdb.models import Ci, CiLink
from app.contention.models import ContentionState
from app.events import assist, service as events, sla
from app.events.models import MaintWindow, OpsEvent, OpsEventOpen, OpsIncident
from app.models import DatastoreState, DsTopVm, StorageArrayState, StorageVolumeState, VmDatastoreState
from app.owners import profile
from app.owners.models import System, SystemMember
from app.storage import chain
from app.storage.collector import volume_entity
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

M = dt.timedelta(minutes=1)
NOW = dt.datetime.utcnow().replace(microsecond=0) - 5 * M
NAA = "naa.624a9370%02d"
HOUR = 60 * M


class World:
    """DS_FC on Pure volume vol1; DS_NFS on ONTAP nfs1; LUN1 / LUN2 on two LUNs of FlexVol fv."""

    def __init__(self, db, monkeypatch):  # noqa: F811
        self.db, self.vms = db, []
        monkeypatch.setattr("app.infra._configured", lambda: None)
        monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: ([], self.vms, None))
        db.add_all([StorageArrayState(source_key="fa1", vendor="pure", name="FA-01", last_ok_at=NOW),
                    StorageArrayState(source_key="na1", vendor="netapp", name="NA-01", last_ok_at=NOW, nfs_endpoints='[{"svm": "svm", "ip": "10.0.0.5"}]')])
        for src, name, i, kw in (("fa1", "vol1", 1, {}), ("na1", "/vol/fv/lun1", 2, {"kind": "lun", "container": "svm"}), ("na1", "/vol/fv/lun2", 3, {"kind": "lun", "container": "svm"}),
                                 ("na1", "fv", None, {"container": "svm"}), ("na1", "nfs1", None, {"container": "svm", "nfs_path": "/nfs1"})):
            db.add(StorageVolumeState(source_key=src, name=name, naa=i and NAA % i, size_gb=100, used_gb=50, **{"kind": "volume", "captured_at": NOW, "latency_ms": 1.0, **kw}))
        for name, i in (("DS_FC", 1), ("LUN1", 2), ("LUN2", 3), ("DS_NFS", None)):
            db.add(DatastoreState(vcenter_key="vc1", ds_key=name, name=name, capacity_gb=100, free_gb=50, vm_count=3,
                                  backing=json.dumps({"naa": [NAA % i] if i else [], "nfsHost": None if i else "10.0.0.5", "nfsPath": None if i else "/nfs1"})))
        db.add_all([ContentionState(vcenter_key="vc1", kind="vm", name=f"quiet{i}", cluster="c1", captured_at=NOW) for i in range(40)])
        db.commit()

    def vm(self, name, ds, ms, general=None, on=True, ready=None, at=NOW):
        """One reading of a VM: what it waits on that datastore, and its own latency (the same unless told)."""
        db = self.db  # noqa: F811
        if name not in [v["vm"] for v in self.vms]:
            self.vms.append({"vm": name, "vcenterKey": "vc1", "instanceUuid": f"u-{name}", "host": "esx1", "datastore": ds, "ipAddress": f"10.1.0.{len(self.vms) + 1}", "isPoweredOn": on})
        db.query(VmDatastoreState).filter_by(vm=name, ds_key=ds).delete()
        db.query(ContentionState).filter_by(kind="vm", name=name).delete()
        db.add(VmDatastoreState(vcenter_key="vc1", vm=name, instance_uuid=f"u-{name}", ds_key=ds, used_gb=5, iops=100, mbps=1, latency_ms=ms, captured_at=at))
        db.add(ContentionState(vcenter_key="vc1", kind="vm", name=name, cluster="c1", latency_ms=ms if general is None else general, ready_pct=ready, captured_at=at))
        db.commit()

    def volume(self, name, ms, at=NOW, device=None):
        """What the array measures, and the host's figure of the LUN behind it."""
        db = self.db  # noqa: F811
        v = db.query(StorageVolumeState).filter_by(name=name).one()
        v.latency_ms, v.captured_at = ms, at
        if v.naa and device is not None:
            host = db.query(ContentionState).filter_by(kind="host").first()
            if host is None:
                host = ContentionState(vcenter_key="vc1", kind="host", name="esx1", luns="{}")
                db.add(host)
            host.luns, host.captured_at = json.dumps({**json.loads(host.luns), v.naa.removeprefix("naa."): [device, 0.1]}), at
        db.commit()

    def slow(self, *open_, now=NOW):
        return chain.slow_volumes(self.db, lambda v: v in open_, bool(open_), now)

    def cis(self):
        """Registry rows by hand (no vCenter snapshot in this world): VM → datastore → volume → array."""
        db = self.db  # noqa: F811
        g = {}
        for typ, key, name in (*(("vm", f"u-{v['vm']}", v["vm"]) for v in self.vms), *(("datastore", f"vc1:{d}", d) for d in ("DS_FC", "LUN1", "LUN2", "DS_NFS")),
                               *(("storage_volume", f"{v.source_key}:{v.container or ''}:{v.name}", v.name) for v in db.query(StorageVolumeState)),
                               ("storage_array", "fa1", "FA-01"), ("storage_array", "na1", "NA-01")):
            c = Ci(type=typ, source_kind="vcenter", source_key=key, name=name, status="active", attrs='{"vcenterKey": "vc1"}')
            db.add(c)
            db.flush()
            g[name] = c.id
        links = [(v["vm"], v["datastore"], "stored_on") for v in self.vms] + [
            ("DS_FC", "vol1", "backed_by"), ("LUN1", "/vol/fv/lun1", "backed_by"), ("LUN2", "/vol/fv/lun2", "backed_by"), ("DS_NFS", "nfs1", "backed_by"),
            ("/vol/fv/lun1", "fv", "on"), ("/vol/fv/lun2", "fv", "on"), ("vol1", "FA-01", "on"), ("fv", "NA-01", "on"), ("nfs1", "NA-01", "on")]
        for a, b, rel in links:
            link(db, g[a], g[b], rel)
        db.commit()
        return g

    def round(self, now, *extra, unknown=()):
        """One leader round: the real inbox providers of storage and contention, then the real event store."""
        items = [*inbox.storage_items(self.db), *inbox.contention_items(self.db)]
        items = [i for i in items if not i["key"].startswith("st|")] + list(extra)
        inbox._name_volumes(items)
        self.items = items
        out = events.record_transitions(self.db, events.current_from_items(self.db, items), unknown, now, waits=events.disk_waits(items))
        events._keep_waiting(self.db, items, events.CiResolver(self.db))
        return out

    def open(self):
        return self.db.query(OpsIncident).filter(OpsIncident.status != "resolved").order_by(OpsIncident.id).all()


def link(db, a, b, rel, conf="strong"):  # noqa: F811
    db.add(CiLink(from_ci=a, to_ci=b, relation=rel, source="t", confidence=conf, first_seen=NOW, last_seen=NOW))


@pytest.fixture
def w(db, monkeypatch):  # noqa: F811
    return World(db, monkeypatch)


FC, NFS, FV = ("fa1", "", "vol1"), ("na1", "svm", "nfs1"), ("na1", "svm", "fv")


# ---------------------------------------------------------------- which volumes
@pytest.mark.parametrize("ms,array,got", [
    ((60, 25, 21), 40, ["a", "b", "c"]),              # three wait, one of them very long
    ((60, 19), 40, None), ((49, 45, 40), 40, None),   # only one; none very long
    ((60, 25), 1.0, None),                            # the array is not slow: not this volume's fault, as far as measured
])
def test_a_fibre_channel_volume(w, ms, array, got):
    for n, x in zip("abc", ms):
        w.vm(n, "DS_FC", x)
    w.volume("vol1", array, device=45)
    r = w.slow()
    assert ([x["vm"] for x in r[0]["vms"]] if r else None) == got
    if got:
        assert r[0]["volume"] == FC and r[0]["array"] == "FA-01" and r[0]["vms"][0]["ip"] == "10.1.0.1" and "mảng tự đo 40,0 ms" in r[0]["why"]


def test_nfs_and_two_luns_of_one_flexvol(w):
    for n, ds in (("a", "DS_NFS"), ("b", "DS_NFS"), ("c", "LUN1"), ("d", "LUN2")):
        w.vm(n, ds, 55)
    w.vm("off", "LUN1", 90, on=False)
    w.volume("nfs1", 40)
    w.volume("/vol/fv/lun1", 40, device=50)
    w.volume("/vol/fv/lun2", 40, device=50)
    assert {x["volume"]: [v["vm"] for v in x["vms"]] for x in w.slow()} == {NFS: ["a", "b"], FV: ["c", "d"]}


def test_nothing_slow_reads_nothing_more(w, monkeypatch):
    w.vm("a", "DS_FC", 5)
    monkeypatch.setattr("app.infra._correlation", lambda db: pytest.fail("read for nothing"))
    assert w.slow() == []


def test_an_open_volume_stays_until_nothing_measures_it_slow(w):
    w.vm("a", "DS_FC", 25)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 1.0, device=3)
    assert w.slow() == [] and [x["volume"] for x in w.slow(FC)] == [FC]             # one VM at 25 ms is enough to stay
    w.vm("a", "DS_FC", 5, general=80)                                                # slow, but for another reason than this datastore
    assert w.slow(FC) == []
    w.volume("vol1", 22, device=3)
    assert w.slow(FC)[0]["vms"] == []                                               # the array still says so
    assert w.slow(FC, now=NOW + 5 * HOUR) and w.slow(FC, now=NOW + 7 * HOUR) == []   # old figures: six hours at most


def test_a_volume_without_any_figure_keeps_its_last_one_for_six_hours(w):
    w.volume("vol1", None)
    metrics.record(w.db, "volume", [(volume_entity("fa1", None, "vol1", NAA % 1, None), "latencyMs", 30.0)], NOW - 5 * HOUR)
    w.db.commit()
    assert w.slow(FC) and w.slow(FC, now=NOW + 2 * HOUR) == []


def test_a_stretched_volume_does_not_jump_between_arrays(w):
    w.db.add(StorageArrayState(source_key="fa2", vendor="pure", name="FA-02", last_ok_at=NOW))
    w.db.add(StorageVolumeState(source_key="fa2", name="vol1", naa=NAA % 1, size_gb=100, used_gb=50, kind="volume", latency_ms=60, captured_at=NOW))
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 30)
    host = ContentionState(vcenter_key="vc1", kind="host", name="esx1", luns=json.dumps({"624a937001": [50, 0.1]}), captured_at=NOW)
    w.db.add(host)
    w.db.commit()
    assert [x["volume"] for x in w.slow()] == [("fa2", "", "vol1")]
    assert [x["volume"] for x in w.slow(FC)] == [FC]


# ---------------------------------------------------------------- one incident
def _three_slow(w, ds="DS_FC", vol="vol1"):
    for n, ms in (("a", 60), ("b", 52), ("c", 25)):
        w.vm(n, ds, ms)
    w.volume(vol, 40, device=45)


@pytest.mark.parametrize("ds,vol", [("DS_FC", "vol1"), ("DS_NFS", "nfs1")])
def test_one_volume_three_vms_one_incident(w, ds, vol):
    _three_slow(w, ds, vol)
    g = w.cis()
    w.round(NOW)
    [inc] = w.open()
    assert inc.root_ci_id == g[vol] and inc.title == f"Volume {vol} trên {'FA-01' if vol == 'vol1' else 'NA-01'} chậm" and inc.source == "storage"
    item = w.items[0]
    assert "3 VM đang chờ disk: a (10.1.0.1) 60 ms, b (10.1.0.2) 52 ms, c (10.1.0.3) 25 ms." in item["detail"]
    assert [x["title"] for x in w.items[1:]] == ["VM a: nghẽn tài nguyên", "VM b: nghẽn tài nguyên"]                       # kept, each says why
    assert all(x["detail"].endswith(f"; cùng volume {vol}") and x["links"][-1]["page"] == "infra-path" for x in w.items[1:])
    assert {e.ci_id for e in w.db.query(OpsEvent).filter_by(incident_id=inc.id)} == {g[vol], g["a"], g["b"]}
    assert w.round(NOW + 15 * M) == {} and len(w.open()) == 1                                                             # same input, nothing written
    detail = events.incident_detail(w.db, inc.id)
    assert (detail["volume"]["sourceKey"], detail["volume"]["name"]) == (("fa1" if vol == "vol1" else "na1"), vol)


def test_the_array_alert_of_the_same_round_is_the_root(w):
    _three_slow(w)
    g = w.cis()
    w.round(NOW, inbox.item("storage", "crit", "st|fa1", "Storage FA-01", ci={"type": "storage_array", "key": "fa1"}))
    [inc] = w.open()
    assert inc.root_ci_id == g["FA-01"] and inc.title == "Storage FA-01" and events.incident_detail(w.db, inc.id)["volume"]["name"] == "vol1"


def test_the_vm_came_hours_before_the_volume(w):
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 40, device=45)
    g = w.cis()
    w.round(NOW)
    [first] = w.open()
    first.note, first.acked_at, first.acked_by = "đang xem", NOW, "phu"
    w.db.commit()
    w.vm("b", "DS_FC", 30)
    assert "clear" not in w.round(NOW + 3 * HOUR)
    [inc] = w.open()
    assert (inc.id, inc.root_ci_id, inc.note, inc.acked_by) == (first.id, g["vol1"], "đang xem", "phu") and inc.title.startswith("Volume vol1")
    w.vm("b", "DS_FC", 55)                                                            # and the second VM gets worse later still
    w.round(NOW + 6 * HOUR)
    assert [i.id for i in w.open()] == [first.id] and inc.event_count == 3


def test_a_vm_short_of_cpu_keeps_its_own_incident(w):
    _three_slow(w)
    w.vm("cpu", "DS_FC", 2, ready=15)
    g = w.cis()
    w.round(NOW)
    assert sorted((i.ci_id, i.root_ci_id) for i in w.open()) == sorted([(g["vol1"], g["vol1"]), (g["cpu"], g["cpu"])])
    # and when the VM comes first
    for m in (OpsEvent, OpsEventOpen, OpsIncident):
        w.db.query(m).delete()
    w.db.commit()
    w.volume("vol1", 1.0, device=3)
    for n in "abc":
        w.vm(n, "DS_FC", 3)
    w.round(NOW)
    _three_slow(w)
    w.round(NOW + 10 * M)
    assert len(w.open()) == 2


def test_a_cluster_that_only_waits_for_that_volume(w):
    _three_slow(w)
    w.db.query(ContentionState).filter(ContentionState.name.like("quiet%")).delete()
    g = w.cis()
    c = Ci(type="cluster", source_kind="vcenter", source_key="vc1:c1", name="c1", status="active", attrs="{}")
    w.db.add(c)
    w.db.commit()
    w.round(NOW)
    [inc] = w.open()
    assert inc.root_ci_id == g["vol1"] and [x["key"].split("|")[:2] for x in w.items] == [["stv", "fa1"], ["ct", "cl"]]
    w.vm("cpu", "DS_FC", 2, ready=15)                                                 # one VM waits for something else: the cluster speaks for itself
    items = [*inbox.storage_items(w.db), *inbox.contention_items(w.db)]
    inbox._name_volumes(items)
    assert [("volume" in x, x["disk"]) for x in items if x["source"] == "contention"] == [(False, "also")]


def test_an_incident_about_something_else_too_is_not_pulled_in(w):
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 40, device=45)
    w.cis()
    alarm = inbox.item("alarm", "bad", "alarm|a", "Alarm VM a", ci={"type": "vm", "name": "a", "vc": "vc1"})
    w.round(NOW, alarm)
    w.vm("b", "DS_FC", 30)
    w.round(NOW + 3 * HOUR, alarm)
    assert len(w.open()) == 2


def test_moving_around_the_threshold_opens_once(w):
    w.vm("a", "DS_FC", 55)
    w.vm("b", "DS_FC", 22)
    w.volume("vol1", 40, device=45)
    w.cis()
    for i, (a, b) in enumerate(((55, 22), (45, 18), (55, 18), (45, 22), (55, 22), (45, 18))):
        w.vm("a", "DS_FC", a)
        w.vm("b", "DS_FC", b)
        w.round(NOW + i * 15 * M)
    keys = [(e.event_key.split("|")[0], e.transition) for e in w.db.query(OpsEvent)]
    assert keys.count(("stv", "open")) == 1 and keys.count(("stv", "clear")) == 0 and w.db.query(OpsIncident).count() == 1


def test_a_failed_read_does_not_close_and_the_end_does(w):
    _three_slow(w)
    w.cis()
    w.round(NOW)
    assert "clear" not in w.round(NOW + 15 * M, unknown=("storage",))
    for n in "abc":
        w.vm(n, "DS_FC", 3)
    w.volume("vol1", 1.0, device=3)
    w.round(NOW + 30 * M)
    assert w.open() == []


def _volume_fast_a_short_of_cpu(w):
    for n in "abc":
        w.vm(n, "DS_FC", 2, ready=15 if n == "a" else None)
    w.volume("vol1", 1, device=3)


def test_the_incident_of_a_volume_closes_when_only_cpu_is_left_and_does_not_take_the_next_wave(w):
    _three_slow(w)
    g = w.cis()
    w.round(NOW)
    [first] = w.open()
    first.acked_at, first.acked_by, first.assignee = NOW, "phu", "phu"
    w.db.commit()
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + HOUR)
    [own] = w.open()
    assert (first.status, first.resolved_at, first.resolved_by, first.assignee) == ("resolved", NOW + HOUR, "system", "phu")
    assert (own.ci_id, own.source, own.opened_at, own.title, own.assignee, own.flapping) == (g["a"], "contention", NOW + HOUR, "VM a: nghẽn tài nguyên", None, False)
    opened = w.db.query(OpsEvent).filter_by(transition="open").all()                  # moved, not written again: flapping counts these rows
    assert sorted((e.ci_id, e.incident_id) for e in opened) == sorted([(g["vol1"], first.id), (g["b"], first.id), (g["a"], own.id)])
    assert (first.event_count, own.event_count) == (2, 1)
    assert w.round(NOW + HOUR + 15 * M) == {} and [i.id for i in w.open()] == [own.id]

    _three_slow(w)                                                                    # two days later: an incident of its own, that starts then
    w.round(NOW + 48 * HOUR)
    [second] = w.open()
    assert (second.opened_at, second.source, second.ci_id, second.event_count) == (NOW + 48 * HOUR, "storage", g["vol1"], 3)
    w.db.refresh(own)
    assert (own.status, own.opened_at, own.title) == ("resolved", NOW + HOUR, "VM a: nghẽn tài nguyên")
    assert len({first.id, own.id, second.id}) == 3


def test_work_on_a_vm_since_long_before_the_volume_is_not_closed_with_it(w):
    _volume_fast_a_short_of_cpu(w)
    g = w.cis()
    w.round(NOW)
    [own] = w.open()
    own.acked_at, own.assignee, own.ticket_ref, own.security = NOW, "phu", "SDP-1", True
    w.db.commit()
    _three_slow(w)
    w.round(NOW + 8 * HOUR)
    volume = next(i for i in w.open() if i is not own)
    assert (own.source, own.ci_id, volume.source, volume.ci_id, volume.opened_at) == ("contention", g["a"], "storage", g["vol1"], NOW + 8 * HOUR)
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + 9 * HOUR)
    assert [(i.id, i.ticket_ref, i.assignee) for i in w.open()] == [(own.id, "SDP-1", "phu")] and volume.status == "resolved"


def test_a_volume_that_joined_the_incident_of_a_vm_closes_too(w):
    """The VM was minutes earlier than the volume: one incident, about the volume."""
    w.vm("a", "DS_FC", 30, ready=15)
    w.vm("b", "DS_FC", 2)
    w.vm("c", "DS_FC", 2)
    g = w.cis()
    w.round(NOW)
    [first] = w.open()
    _three_slow(w)
    w.round(NOW + 5 * M)
    assert [(i.id, i.source, i.ci_id) for i in w.open()] == [(first.id, "storage", g["vol1"])]
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + HOUR)
    assert first.status == "resolved" and [(i.source, i.ci_id) for i in w.open()] == [("contention", g["a"])]


def test_a_volume_incident_waits_for_a_round_that_reads_contention(w):
    _three_slow(w)
    g = w.cis()
    w.round(NOW)
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + HOUR, unknown=("contention",))
    assert [i.ci_id for i in w.open()] == [g["vol1"]]
    w.round(NOW + 2 * HOUR)
    assert [i.ci_id for i in w.open()] == [g["a"]]


def test_what_is_left_joins_the_incident_its_vm_already_has(w):
    _three_slow(w)
    g = w.cis()
    w.round(NOW)
    alarm = inbox.item("alarm", "bad", "alarm|a", "Alarm VM a", ci={"type": "vm", "name": "a", "vc": "vc1"})
    w.db.add(own := OpsIncident(ci_id=g["a"], root_ci_id=g["a"], group_key=f"ci:{g['a']}", source="alarm", title="Alarm VM a", status="open", peak_level="bad", opened_at=NOW, event_count=1))
    w.db.flush()
    w.db.add(OpsEventOpen(source="alarm", event_key="alarm|a", ci_id=g["a"], incident_id=own.id, level="bad", title="Alarm VM a", opened_at=NOW, last_seen=NOW))
    w.db.commit()
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + HOUR, alarm)
    assert [(i.id, i.event_count) for i in w.open()] == [(own.id, 2)]


# ---------------------------------------------------------------- what an owner sees
def _systems(w, g, names):
    out = []
    for n in names:
        w.db.add(s := System(name=f"SYS {n}", name_norm=f"sys {n}", code=f"SYS-{n}"))
        w.db.flush()
        w.db.add(SystemMember(system_id=s.id, ci_id=g[n]))
        out.append(s.id)
    w.db.commit()
    return out


def _seen(w, sid):
    return [(i["title"], i["level"]) for i in profile.build(w.db, sid, False)["incidents"]]


def test_a_vm_waiting_less_than_its_own_event_is_told_about_the_volume(w):
    _three_slow(w)                                                                    # c waits 25 ms: no event of its own
    w.vm("other", "DS_NFS", 2)
    g = w.cis()
    a, c, other = _systems(w, g, ("a", "c", "other"))
    w.round(NOW)
    volume = ("Volume vol1 trên FA-01 chậm", "bad")
    assert (_seen(w, a), _seen(w, c), _seen(w, other)) == ([volume], [volume], [])
    o = profile.overview(w.db, [a, c, other])
    assert (o["incidents"], o["level"], o["incidentSystems"]) == (1, "bad", [{"id": a, "incidents": 1}, {"id": c, "incidents": 1}])
    assert [vms for vms in events.waiting_vms(w.db).values()] == [{g["a"], g["b"], g["c"]}]
    assert not any("slowVms" in it for it in inbox._listed(w.db, w.items))
    _volume_fast_a_short_of_cpu(w)
    w.round(NOW + HOUR)
    assert (_seen(w, a), _seen(w, c)) == ([("VM a: nghẽn tài nguyên", "bad")], [])


@pytest.mark.parametrize("ci,first,title", [
    ({"type": "hypervisor_host", "name": "esx1", "vc": "vc1"}, "health", "Host esx1 mất kết nối"),
    ({"type": "datastore", "key": "vc1:DS_FC"}, "datastore", "Datastore DS_FC sắp đầy"),
])
def test_an_incident_on_shared_infrastructure_does_not_name_a_vm_of_another_system(w, ci, first, title):
    w.vm("mine", "DS_FC", 1)
    w.vm("hr-db", "DS_FC", 1)
    g = w.cis()
    w.db.add(h := Ci(type="hypervisor_host", source_kind="vcenter", source_key="vc1:h", name="esx1", status="active", attrs='{"vcenterKey": "vc1"}'))
    w.db.flush()
    for n in ("mine", "hr-db"):
        link(w.db, g[n], h.id, "hosted_on")
    mine, theirs = _systems(w, g, ("mine", "hr-db"))
    shared = inbox.item(first, "bad", f"{first}|1", title, ci=ci)
    alarm = inbox.item("alarm", "crit", "alarm|x", "Alarm VM hr-db", ci={"type": "vm", "name": "hr-db", "vc": "vc1"})
    w.round(NOW, shared)
    w.round(NOW + 5 * M, shared, alarm)
    assert w.open()[0].title == "Alarm VM hr-db" and len(w.open()) == 1
    assert _seen(w, mine) == [(title, "bad")] and _seen(w, theirs) == [("Alarm VM hr-db", "crit")]
    assert profile.build(w.db, mine, False)["level"] == profile.overview(w.db, [mine])["level"] == "bad"
    w.round(NOW + 10 * M, alarm)                                                      # the shared part has cleared: its history still names it
    assert _seen(w, mine) == [(title, "bad")]


# ---------------------------------------------------------------- which incidents an event joins (no slow-volume list)
@pytest.fixture
def g(db):  # noqa: F811
    """VM on datastores on volumes A and B of two arrays, on host H (server P, cluster C); backup client BC."""
    out = {}
    for typ, name in (("vm", "VM"), ("vm", "VM2"), ("hypervisor_host", "H"), ("physical_server", "P"), ("cluster", "C"), ("backup_client", "BC"), ("datastore", "DA"), ("datastore", "DB"),
                      ("datastore", "WIDE"), ("storage_volume", "A"), ("storage_volume", "B"), ("storage_volume", "FV"), ("storage_volume", "LUN"),
                      ("storage_array", "X"), ("storage_array", "Y")):
        c = Ci(type=typ, source_kind="vcenter", source_key=name, name=name, status="active", attrs="{}")
        db.add(c)
        db.flush()
        out[name] = c.id
    for a, b, rel in (("VM", "H", "hosted_on"), ("VM2", "H", "hosted_on"), ("H", "P", "runs_on"), ("H", "C", "member_of"), ("VM", "BC", "protected_by"), ("VM", "DA", "stored_on"),
                      ("VM", "DB", "stored_on"), ("DA", "A", "backed_by"), ("DB", "B", "backed_by"), ("A", "X", "on"), ("B", "Y", "on"), ("WIDE", "A", "backed_by"), ("WIDE", "B", "backed_by"),
                      ("LUN", "FV", "on"), ("LUN", "Y", "on"), ("FV", "Y", "on")):
        link(db, out[a], out[b], rel)
    db.commit()
    return out


@pytest.mark.parametrize("first,then,groups", [
    (["A", "B"], ["VM"], [{"A", "VM"}, {"B"}]),                                    # one VM on two volumes does not tie them together
    (["A", "B"], ["VM", "BC"], [{"A", "VM", "BC"}, {"B"}]),
    (["A", "B"], ["BC"], [{"A", "BC"}, {"B"}]),
    (["X", "Y"], ["WIDE"], [{"X", "WIDE"}, {"Y"}]),
    (["A", "B"], ["H"], [{"A"}, {"B"}, {"H"}]),
    (["H", "A", "B"], ["VM"], [{"H", "A", "VM"}, {"B"}]),
    (["FV", "Y"], ["LUN"], [{"FV", "Y", "LUN"}]),
    (["VM", "VM2"], ["H"], [{"VM", "VM2", "H"}]),
    (["H", "P", "C"], ["VM"], [{"H", "P", "C", "VM"}]),
    (["VM"], ["A"], [{"VM", "A"}]),
])
def test_which_incidents_an_event_joins(db, g, first, then, groups):  # noqa: F811
    cur = {s: {} for s in events.SOURCES}
    names = {v: k for k, v in g.items()}
    for i, n in enumerate(first):                         # one round each, unrelated so far or tied by the graph itself
        cur["alarm"][n] = ("bad", g[n], n, "")
        events.record_transitions(db, cur, now=NOW + i * M)
    for i, n in enumerate(then):
        cur["alarm"][n] = ("bad", g[n], n, "")
        events.record_transitions(db, cur, now=NOW + (5 + i) * M)
    got = {}
    for e in db.query(OpsEvent):
        got.setdefault(e.incident_id, set()).add(names[e.ci_id])
    assert sorted(map(sorted, got.values())) == sorted(map(sorted, groups))


def test_two_volumes_of_an_array_with_an_incident_are_one(db, g):  # noqa: F811
    link(db, g["B"], g["X"], "on")
    db.commit()
    cur = {s: {} for s in events.SOURCES}
    for i, n in enumerate(("A", "B", "X")):
        cur["alarm"][n] = ("bad", g[n], n, "")
        events.record_transitions(db, cur, now=NOW + i * M)
    [inc] = db.query(OpsIncident).all()
    assert inc.root_ci_id == g["X"]


def test_a_volume_does_not_take_the_vm_of_another_one(db, g):  # noqa: F811
    cur = {s: {} for s in events.SOURCES}
    for i, n in enumerate(("A", "VM", "B")):
        cur["alarm"][n] = ("bad", g[n], n, "")
        events.record_transitions(db, cur, now=NOW + i * M)
    assert sorted(i.root_ci_id for i in db.query(OpsIncident)) == sorted([g["A"], g["B"]])


# ---------------------------------------------------------------- maintenance, assistant
def test_a_window_on_the_array_holds_the_disk_alerts_of_its_vms_only(w):
    _three_slow(w)
    w.vm("cpu", "DS_FC", 60, ready=15)
    w.vm("nfs", "DS_NFS", 60)
    g = w.cis()
    w.round(NOW)
    w.db.add(MaintWindow(title="FA-01", scope="ci", scope_id=g["FA-01"], starts_at=NOW - HOUR, ends_at=NOW + HOUR, created_by="t"))
    w.db.commit()
    backup = inbox.item("backup", "bad", "bk|a", "Backup a", ci={"type": "vm", "name": "a", "vc": "vc1"})
    muted = sla.muted_alert_keys(w.db, w.items + [backup], NOW)
    assert {k.split("|")[-1] for k in muted} == {"vol1", "a", "b"}
    for it in w.items:
        it.pop("volume", None)                             # the volume has no item yet: every datastore of the VM is covered
    assert {k.split("|")[-1] for k in sla.muted_alert_keys(w.db, w.items, NOW)} == {"vol1", "a", "b"}
    link(w.db, g["a"], g["DS_NFS"], "stored_on")
    w.db.commit()
    assert {k.split("|")[-1] for k in sla.muted_alert_keys(w.db, w.items, NOW)} == {"vol1", "b"}


def test_assistant_names_the_vm_that_loaded_the_volume(w):
    _three_slow(w)
    g = w.cis()
    w.round(NOW)
    [inc] = w.open()
    load = lambda: [c for c in assist.assist(w.db, inc.id)["causes"] if c["kind"] == "load"]  # noqa: E731
    assert load() == []
    e = volume_entity("fa1", None, "vol1", NAA % 1, None)
    metrics.record(w.db, "volume", [(e, "iops", 4000.0), (e, "mbps", 20.0)], NOW - 5 * M)
    w.db.add_all([DsTopVm(vcenter_key="vc1", ds_key="DS_FC", at=NOW - 3 * M, vm="c", iops=2600, mbps=9), DsTopVm(vcenter_key="vc1", ds_key="DS_FC", at=NOW - 3 * M, vm="a", iops=300, mbps=9),
                  DsTopVm(vcenter_key="vc1", ds_key="DS_FC", at=NOW - HOUR, vm="b", iops=4000, mbps=9)])
    w.db.commit()
    [c] = load()
    assert c["title"] == "VM c chiếm 65 % IOPS mảng đo được trên volume lúc bắt đầu" and c["confidence"] == "medium" and c["ci"]["id"] == g["vol1"] and c["vms"][0]["vm"] == "c"
    w.db.query(DsTopVm).filter_by(vm="c").update({"iops": 1100})                      # 28 %: not enough to name it
    w.db.commit()
    assert load() == []


# ---------------------------------------------------------------- Gate 2
def _window_on(w, ci):
    w.db.add(MaintWindow(title="FA-01", scope="ci", scope_id=ci, starts_at=NOW - HOUR, ends_at=NOW + HOUR, created_by="t"))
    w.db.commit()


def test_a_vm_that_waits_longer_on_another_volume(w):
    _three_slow(w)
    w.vm("x", "DS_FC", 25, general=80)
    w.vm("x", "DS_NFS", 80, general=80)
    w.volume("nfs1", 40)
    g = w.cis()
    link(w.db, g["x"], g["DS_NFS"], "stored_on")
    w.db.commit()
    w.round(NOW)
    x = next(i for i in w.items if i["title"].startswith("VM x"))
    assert x["disk"] == "only" and "volume" not in x
    _window_on(w, g["FA-01"])
    assert x["alertKey"] not in sla.muted_alert_keys(w.db, w.items, NOW)


def test_incidents_somebody_works_on_are_kept(w):
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 40, device=45)
    g = w.cis()
    alarm = inbox.item("alarm", "bad", "alarm|a", "Alarm VM a", ci={"type": "vm", "name": "a", "vc": "vc1"})
    w.round(NOW, alarm)
    [first] = w.open()
    first.assignee = "binh"
    w.vm("b", "DS_FC", 30)
    w.round(NOW + 3 * HOUR, alarm)
    second = w.open()[1]
    second.status, second.acked_at, second.acked_by, second.ticket_ref = "acked", NOW + 4 * HOUR, "an", "SDP-9"
    w.db.commit()
    w.round(NOW + 5 * HOUR)                                      # the alarm clears: a only waits for the volume, but both have their person
    assert [(i.assignee, i.ticket_ref) for i in w.open()] == [("binh", None), (None, "SDP-9")]
    first.assignee = None
    w.db.commit()
    kept = second.id
    w.round(NOW + 6 * HOUR)
    [inc] = w.open()
    assert (inc.id, inc.status, inc.acked_by, inc.ticket_ref, inc.opened_at, inc.root_ci_id) == (kept, "acked", "an", "SDP-9", NOW, g["vol1"])


def test_a_volume_does_not_join_a_vm_that_is_no_longer_slow(w):
    """The VM's item gave way to one of its cluster in the round the volume opens: nothing says that it waited for its disk."""
    w.vm("cpu", "DS_FC", 2, ready=15)
    for name in "abc":
        w.vm(name, "DS_FC", 2)
    w.volume("vol1", 1)
    w.cis()
    w.round(NOW)
    [cpu] = w.open()
    _three_slow(w)
    w.db.query(ContentionState).filter(ContentionState.name == "cpu").update({"ready_pct": 0})
    w.db.commit()
    w.round(NOW + 5 * M)
    assert [i.title for i in w.open()] == ["Volume vol1 trên FA-01 chậm"] and cpu.status == "resolved"


def test_the_owner_still_sees_the_incident_of_the_volume(w, monkeypatch):
    _three_slow(w)
    g = w.cis()
    w.round(NOW)
    monkeypatch.setattr(events, "scope_ci_ids", lambda db, osc: {g["b"]})
    assert len(events.list_incidents(w.db)["items"]) == 1
    monkeypatch.setattr(events, "scope_ci_ids", lambda db, osc: {10 ** 6})
    assert events.list_incidents(w.db)["items"] == []


def test_many_open_incidents_cost_a_round_little(w):
    import time
    _three_slow(w)
    w.cis()
    w.round(NOW)
    for n in range(1000):
        inc = OpsIncident(group_key=f"ev:x:{n}", source="xcheck", title="t", status="open", peak_level="warn", opened_at=NOW - 50 * HOUR, event_count=2)
        w.db.add(inc)
        w.db.flush()
        w.db.add_all(OpsEventOpen(source="xcheck", event_key=f"x|{n}|{j}", incident_id=inc.id, level="warn", title="t", opened_at=NOW, last_seen=NOW) for j in range(2))
    w.db.commit()
    current = {**events.current_from_items(w.db, w.items), "xcheck": {f"x|{n}|{j}": ("warn", None, "t", "") for n in range(1000) for j in range(2)}}
    t = time.time()
    events.record_transitions(w.db, current, (), NOW + 15 * M, waits=events.disk_waits(w.items))
    assert time.time() - t < 2


def test_the_system_profile_counts_the_incident_of_the_volume(w):
    from app.owners import profile
    from app.owners.models import System, SystemMember
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 40, device=45)
    g = w.cis()
    for n in "ab":
        w.db.add(s := System(name=f"SYS {n}", name_norm=f"sys {n}", code=f"SYS-{n}"))
        w.db.flush()
        w.db.add(SystemMember(system_id=s.id, ci_id=g[n]))
    w.db.commit()
    ids = [i for (i,) in w.db.query(System.id).order_by(System.id)]
    w.round(NOW)                                                 # a alone: its own incident
    w.vm("b", "DS_FC", 52)
    w.round(NOW + 3 * HOUR)
    [inc] = w.open()
    assert (inc.ci_id, inc.group_key) == (g["vol1"], f"ci:{g['vol1']}")
    assert [[i["title"] for i in profile.build(w.db, i, False)["incidents"]] for i in ids] == [["Volume vol1 trên FA-01 chậm"]] * 2
    inc.title = "Alarm của VM khác"
    assert profile.build(w.db, ids[1], False)["incidents"][0]["title"] == "Volume vol1 trên FA-01 chậm"
    over = profile.overview(w.db, ids)
    assert over["incidents"] == 1 and over["incidentSystems"] == [{"id": i, "incidents": 1} for i in ids]
    w.round(NOW + 6 * HOUR, inbox.item("alarm", "bad", "alarm|a", "Alarm VM a", ci={"type": "vm", "name": "a", "vc": "vc1"}))
    assert len(w.open()) == 2                                    # hours later, another matter of the VM


def test_a_worse_event_of_the_array_does_not_hide_the_incident_from_the_other_system(w):
    from app.owners import profile
    from app.owners.models import System, SystemMember
    w.vm("a", "DS_FC", 60)
    w.vm("b", "DS_FC", 5)
    w.volume("vol1", 40, device=45)
    g = w.cis()
    for n in "ab":
        w.db.add(s := System(name=f"SYS {n}", name_norm=f"sys {n}", code=f"SYS-{n}"))
        w.db.flush()
        w.db.add(SystemMember(system_id=s.id, ci_id=g[n]))
    w.db.commit()
    ids = [i for (i,) in w.db.query(System.id).order_by(System.id)]
    w.round(NOW)
    w.vm("b", "DS_FC", 52)
    w.round(NOW + 3 * HOUR, inbox.item("storage", "crit", "st|fa1", "Storage FA-01", ci={"type": "storage_array", "key": "fa1"}))
    [inc] = w.open()
    assert (inc.title, inc.source, inc.ci_id, inc.root_ci_id) == ("Storage FA-01", "storage", g["vol1"], g["FA-01"])
    assert [[i["id"] for i in profile.build(w.db, i, False)["incidents"]] for i in ids] == [[inc.id]] * 2
    over = profile.overview(w.db, ids)
    assert over["incidents"] == 1 and over["incidentSystems"] == [{"id": i, "incidents": 1} for i in ids]
    inc.ci_id, inc.source = g["a"], "contention"                 # a VM that came first and kept the incident, minutes before the volume
    w.db.commit()
    assert [len(profile.build(w.db, i, False)["incidents"]) for i in ids] == [1, 1]
    assert profile.overview(w.db, ids)["incidentSystems"] == [{"id": i, "incidents": 1} for i in ids]


def test_a_round_that_could_not_read_contention_keeps_nothing_apart(w):
    w.vm("a", "DS_FC", 60)
    w.volume("vol1", 40, device=45)
    g = w.cis()
    w.round(NOW)
    current = {s: {} for s in events.SOURCES} | {"storage": {"st|fa1": ("bad", g["FA-01"], "FA-01", "")}}
    events.record_transitions(w.db, current, ("contention",), NOW + 5 * M, waits={})
    assert len(w.open()) == 1
