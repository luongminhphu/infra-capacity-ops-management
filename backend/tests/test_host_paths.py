"""VC-5: reading the paths from hosts to their LUNs (real pyVmomi objects) and what is kept of them."""
import datetime as dt
import json
import socket
from types import SimpleNamespace as NS

import pytest
from pyVmomi import vim

import app.vcenter.client as vc
from app import infra
from app.database import SessionLocal, ensure_schema
from app.models import DatastoreState, HostPathState
from app.storage import paths as store
from app.vcenter import extras, paths, readonly
from test_vc_readonly import CFG, Server

H = vim.host
FC, ISCSI, SAS = H.FibreChannelTargetTransport(), H.InternetScsiTargetTransport(), H.SerialAttachedTargetTransport()
NAA = "naa.624A9370AAAA"
NOW = dt.datetime(2026, 12, 26, 12, 0)
MIN = dt.timedelta(minutes=1)


def _disk(key, name=NAA, cls=H.ScsiDisk, lun_type="disk", state=("ok",), **kw):
    return cls(key=key, canonicalName=name, lunType=lun_type, operationalState=list(state), **kw)


def _unit(key, states, transport=FC):
    return H.MultipathInfo.LogicalUnit(lun=key, path=[H.MultipathInfo.Path(state=s, pathState=s, transport=transport) for s in states])


def _parse(*pairs):
    return paths.parse(H.MultipathInfo(lun=[u for _d, u in pairs]), [d for d, _u in pairs])


def test_parse_counts_alive_and_dead_paths():
    old = H.MultipathInfo.LogicalUnit(lun="k4", path=[H.MultipathInfo.Path(pathState="dead")])
    got = _parse((_disk("k1", localDisk=False), _unit("k1", ["active", "standby", "dead", "dead"])),
                 (_disk("k2", "naa.b", localDisk=False), _unit("k2", ["active", "disabled", "unknown"])),
                 (_disk("k3", "mpx.vmhba0", localDisk=True), _unit("k3", ["active"])),
                 (_disk("k4", "naa.c", localDisk=False), old),
                 (_disk("k5", "mpx.cd", cls=H.ScsiLun, lun_type="cdrom"), _unit("k5", ["active"])),
                 (_disk("k6", "naa.fc", cls=H.ScsiLun), _unit("k6", ["active"])),            # no localDisk, FC path
                 (_disk("k7", "naa.sas", cls=H.ScsiLun), _unit("k7", ["active"], SAS)),      # no localDisk, stays in the box
                 (_disk("k8", "naa.e8"), _unit("k8", ["active"], ISCSI)),                 # localDisk unset
                 (_disk("k11", "naa.d6", localDisk=False), _unit("k11", ["active"], SAS)),   # a local RAID disk that says it is not local
                 (_disk("k9", "naa.off", state=("off",), localDisk=False), _unit("k9", ["dead"])),
                 (_disk("k10", "naa.nopath", localDisk=False), H.MultipathInfo.LogicalUnit(lun="k10")))
    assert got == {"624a9370aaaa": {"up": 2, "total": 4, "dead": 2}, "b": {"up": 1, "total": 3, "dead": 0},
                   "c": {"up": 0, "total": 1, "dead": 1}, "fc": {"up": 1, "total": 1, "dead": 0},
                   "e8": {"up": 1, "total": 1, "dead": 0}}
    assert paths.parse(None, None) == {}


def _hosts(n, state="connected"):
    hosts = {f"host-{i}": (vim.HostSystem(f"host-{i}"), {"summary": NS(runtime=NS(connectionState=state))}) for i in range(n)}
    return hosts, {m: (f"esx{m[5:].zfill(2)}", "C") for m in hosts}


def _content(fail=None, seen=None):
    """PropertyCollector answering every requested host; `fail` = {call number: exception}."""
    calls = []

    def retrieve(specs, options):
        calls.append(1)
        refs = [o.obj for o in specs[0].objectSet]
        if seen is not None:
            seen.append([r._moId for r in refs])
        if fail and len(calls) in fail:
            raise fail[len(calls)]
        info = H.MultipathInfo(lun=[_unit("k", ["active", "dead"])])
        disks = [_disk("k", localDisk=False)]
        return NS(token=None, objects=[NS(obj=r, propSet=[NS(name=paths.PROPS[0], val=info), NS(name=paths.PROPS[1], val=disks)])
                                       for r in refs])
    return NS(propertyCollector=NS(RetrievePropertiesEx=retrieve))


def test_read_takes_the_longest_untried_first_and_skips_what_is_not_due():
    hosts, names = _hosts(4)
    hosts["host-3"][1]["summary"].runtime.connectionState = "disconnected"
    seen = []
    got = paths.read(_content(seen=seen), hosts, names, {"esx00": (False, NOW), "esx01": (False, NOW - MIN), "esx02": None})
    assert seen == [["host-1", "host-0"]]
    assert got == {n: {"624a9370aaaa": {"up": 1, "total": 2, "dead": 1}} for n in ("esx01", "esx00")}
    seen.clear()
    paths.read(_content(seen=seen), hosts, names, {"esx00": (False, NOW)})       # never tried goes before tried
    assert seen == [["host-1", "host-2", "host-0"]]
    seen.clear()
    paths.read(_content(seen=seen), hosts, names, {"esx00": (True, NOW - MIN), "esx01": (True, NOW)})    # failed last time: last and alone
    assert seen == [["host-2"], ["host-0"], ["host-1"]]


def test_read_keeps_what_it_has_when_the_link_dies_or_time_runs_out():
    hosts, names = _hosts(12)
    got = paths.read(_content({2: socket.timeout("t")}), hosts, names, {})
    assert len(got) == 10 and sum(v is None for v in got.values()) == 5         # third batch never asked
    got = paths.read(_content({1: RuntimeError("x")}), hosts, names, {})
    assert len(got) == 12 and sum(v is None for v in got.values()) == 5
    with pytest.raises(readonly.ReadOnlyViolation):
        paths.read(_content({1: readonly.ReadOnlyViolation("x")}), hosts, names, {})
    assert paths.read(_content(), hosts, names, {}, budget=0) == {}


def test_a_dead_link_in_the_path_read_keeps_the_inventory(monkeypatch):
    Server(monkeypatch)
    def boom(*a, **kw):
        raise ConnectionError("gone")
    monkeypatch.setattr(paths, "read", boom)
    hosts, vms, extra = vc.collect_inventory_full(CFG)
    assert len(hosts) == 3 and len(vms) == 1 and extra["paths"] is None


def test_datastore_hosts():
    info = {f"h{i}": (f"esx{i}", "C" if i < 5 else "D") for i in range(1, 6)}

    def mount(i, **kw):
        return NS(key=vim.HostSystem(f"h{i}"), mountInfo=NS(**{"mounted": True, "accessible": True, **kw}))
    got = extras.datastore_hosts([mount(1), mount(2, mounted=False), mount(3, accessible=False, inaccessibleReason="PermanentDataLoss")], info)
    assert got == {"on": ["esx1"], "off": {"esx2": {"why": "unmounted"}, "esx3": {"why": "PermanentDataLoss"},
                                           "esx4": {"why": "notMounted"}}}
    assert extras.datastore_hosts([mount(1)], info) == {"on": ["esx1"], "off": {}}
    assert extras.datastore_hosts([mount(1, accessible=None)], info)["off"] == {}
    assert extras.datastore_hosts([mount(1, accessible=False), mount(2, accessible=False)], info) == {
        "on": [], "off": {"esx1": {"why": "inaccessible"}, "esx2": {"why": "inaccessible"}}}


@pytest.fixture()
def db():
    ensure_schema()
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()


def _lun(up, total=4, dead=0):
    return {"up": up, "total": total, "dead": dead}


def test_a_malformed_row_does_not_stop_the_sync(db, monkeypatch):
    from app.collectors import scheduler
    from app.config import VCenterConfig, get_settings
    db.add(HostPathState(vcenter_key="vc-bad", host="x", luns='{"l": {"up": 1, "dead": 1}}', captured_at=NOW, tried_at=NOW))
    db.commit()
    cfg = VCenterConfig(key="vc-bad", name="B", host="demo", username="", password="", port=443, verify_ssl=False, demo=True)
    assert scheduler.sync_vcenter(db, cfg, get_settings()).status == "ok"
    assert db.query(HostPathState).filter_by(vcenter_key="vc-bad", host="x").count() == 0


def test_store_known_and_problems(db):
    hosts = [{"host": h} for h in ("a", "b", "c")]
    bad = {"l1": _lun(1, dead=3), "l2": _lun(4), "l3": _lun(1, 1), "l4": _lun(0, dead=4), "l5": _lun(2, dead=2)}
    store.store(db, "vc-p", {"paths": {"a": bad, "b": {"l2": _lun(4)}, "c": None}}, hosts, NOW)
    db.flush()
    used = {("vc-p", "l1"): {"name": "DS1", "hosts": 3, "vms": 12}, ("vc-p", "l3"): {"name": "DS3", "hosts": 2, "vms": 1}}
    reading = store.current(db, NOW, ["a"])[("vc-p", "a")]
    assert store.problems("vc-p", reading, used) == {}                       # seen once only
    k = store.known(db, "vc-p", NOW)                                          # unconfirmed: again next round
    assert k == {"a": (False, NOW), "b": None, "c": None}
    assert store.known(db, "vc-p", NOW + 59 * MIN)["c"] is None and store.known(db, "vc-p", NOW + 60 * MIN)["c"] == (True, NOW)
    assert store.known(db, "vc-p", NOW + 359 * MIN)["b"] is None and store.known(db, "vc-p", NOW + 360 * MIN)["b"] == (False, NOW)

    later = NOW + 30 * MIN
    store.store(db, "vc-p", {"paths": {"a": {k: dict(v) for k, v in bad.items()}, "b": None}}, hosts, later)
    db.flush()
    reading = store.current(db, later, ["a"])[("vc-p", "a")]
    got = store.problems("vc-p", reading, used)
    assert {kind: [r["lun"] for r in rows] for kind, rows in got.items()} == {
        "lost": ["l1"], "single": ["l3"], "unused": ["l4"], "degraded": ["l5"]}
    assert json.loads(db.query(HostPathState).filter_by(vcenter_key="vc-p", host="a").one().luns)["l1"]["since"] == "2026-12-26T12:00:00Z"
    assert got["lost"][0]["level"] == "bad" and store.lun_text(got["lost"][0]) == "1/4 đường · datastore DS1 (12 VM)"
    assert store.known(db, "vc-p", later)["a"] is None                        # confirmed: hourly from here
    assert store.known(db, "vc-p", later + 60 * MIN)["a"] == (False, later)
    row = db.query(HostPathState).filter_by(vcenter_key="vc-p", host="b").one()
    assert json.loads(row.luns) == {"l2": _lun(4)} and row.captured_at == NOW and row.tried_at == later   # failed read keeps figures
    assert store.current(db, NOW + dt.timedelta(hours=24, minutes=1), ["b"]) == {}
    store.store(db, "vc-p", {"paths": None}, hosts[:2], later)                  # nothing read: rows stay, host c left
    db.flush()
    assert sorted(r.host for r in db.query(HostPathState).filter_by(vcenter_key="vc-p")) == ["a", "b"]


def test_a_lun_that_gets_worse_is_confirmed_anew(db):
    used = {("vc-p", "l"): {"name": "DS1", "hosts": 3, "vms": 12}}

    def step(minutes, lun):
        at = NOW + minutes * MIN
        store.store(db, "vc-p", {"paths": {"a": {"l": lun}}}, [{"host": "a"}], at)
        db.flush()
        return list(store.problems("vc-p", store.current(db, at, ["a"])[("vc-p", "a")], used)), store.known(db, "vc-p", at)["a"]
    assert step(0, _lun(1, 1)) == ([], None) and step(400, _lun(1, 1)) == (["single"], None)
    assert store.known(db, "vc-p", NOW + 750 * MIN)["a"] is None                   # one healthy path does not bring a host back early
    assert step(800, _lun(0, 1, 1)) == ([], (False, NOW + 800 * MIN))
    assert step(830, _lun(2, dead=2))[0] == ["degraded"]
    assert step(840, _lun(1, dead=3)) == (["degraded"], (False, NOW + 840 * MIN))   # still degraded; "lost" waits for a second read
    assert step(870, _lun(1, dead=3)) == (["lost"], None)


def test_datastore_off_since_is_carried(db):
    def ds(why):
        return {"key": "datastore-1", "name": "DS", "type": "VMFS", "capacityGB": 1, "freeGB": 1,
                "hosts": {"on": ["a"], "off": {"b": {"why": why}}}}
    off = lambda: json.loads(db.query(DatastoreState.hosts).filter_by(vcenter_key="vc-p").scalar())["off"]["b"]  # noqa: E731
    infra.store(db, "vc-p", {"datastores": [ds("notMounted")]}, NOW)
    infra.store(db, "vc-p", {"datastores": [ds("notMounted")]}, NOW + 30 * MIN)
    assert off() == {"why": "notMounted", "since": "2026-12-26T12:00:00Z"} and store.confirmed(off()["since"], NOW + 30 * MIN)
    assert not store.confirmed(off()["since"], NOW + 29 * MIN)
    infra.store(db, "vc-p", {"datastores": [ds("AllPathsDown_Start")]}, NOW + 60 * MIN)    # another kind of problem starts over
    assert off()["since"] == "2026-12-26T13:00:00Z"
    infra.store(db, "vc-p", {"datastores": [ds("AllPathsDown_Timeout")]}, NOW + 70 * MIN)
    assert off() == {"why": "AllPathsDown_Timeout", "since": "2026-12-26T13:00:00Z"}
    infra.store(db, "vc-p", {"datastores": [ds("inaccessible")], "health": [{"host": "b", "connection": "disconnected"}]}, NOW + 80 * MIN)
    assert off()["since"] is None and not store.confirmed(None, NOW)               # the clock starts when the host is back
    infra.store(db, "vc-p", {"datastores": [ds("inaccessible")], "health": [{"host": "b", "connection": "connected"}]}, NOW + 90 * MIN)
    assert off()["since"] == "2026-12-26T13:30:00Z"
    infra.store(db, "vc-p", {"datastores": [{**ds("x"), "hosts": None}]}, NOW)
    assert db.query(DatastoreState.hosts).filter_by(vcenter_key="vc-p").scalar() is None
