"""VC-5: rules X09 / X10 on host → datastore / LUN paths, and where the same reading shows (Inbox, chain, host card)."""
import datetime as dt
import json

import pytest

from app import inbox
from app.correlation import engine, rules
from app.correlation.models import XcheckFinding
from app.models import DatastoreState, HostHealthState, HostPathState, VcAlarmState
from app.services.entities import _host_paths
from app.shared.identity import norm_naa
from app.storage import chain
from app.timeutil import iso_z
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_storage_chain import LUN, PURE, world  # noqa: F401  (fixture)

NOW = dt.datetime(2026, 12, 15, 2, 0)
HOSTS = ["esx1", "esx2", "esx3", "esx4"]
AGO = dt.timedelta(minutes=45)
NAA = "naa.600000000000001"


def _off(why="inaccessible", ago=AGO):
    return {"why": why, "since": iso_z(NOW - ago)}


def _lun(up, total=4, ago=AGO):
    return {"up": up, "total": total, "dead": total - up, "since": iso_z(NOW - ago), **({"low": iso_z(NOW - ago)} if up <= 1 else {})}


def _ds(key, name, on, off, naa=(NAA,), hosts=True):
    return DatastoreState(vcenter_key="vct", ds_key=key, name=name, capacity_gb=10, free_gb=5, vm_count=7, host_count=len(on) + len(off),
                          backing=json.dumps({"naa": list(naa)}), hosts=json.dumps({"on": on, "off": off}) if hosts else None, captured_at=NOW)


def _path(host, luns):
    return HostPathState(vcenter_key="vct", host=host, luns=json.dumps(luns), captured_at=NOW, tried_at=NOW)


@pytest.fixture
def fleet(db, monkeypatch):  # noqa: F811
    """Cluster c1 of four hosts on one declared, healthy vCenter."""
    monkeypatch.setattr("app.source_status.status_all", lambda *a: [{"family": "virtualization", "key": "vct", "state": "ok"}])
    hosts = [{"host": h, "cluster": "c1", "vcenterKey": "vct"} for h in HOSTS]
    monkeypatch.setattr("app.data_access.get_latest_combined", lambda *a, **k: (hosts, [], None))
    db.add_all([HostHealthState(vcenter_key="vct", host=h) for h in HOSTS])
    db.commit()
    return hosts


def _on(db, *rids):
    engine.save_config(db, {r: {"on": True} for r in rids})


def _open(db, rid):
    return {f.subject: (f.level, f.title) for f in db.query(XcheckFinding).filter(XcheckFinding.rule == rid, XcheckFinding.state == "open")}


def test_off_by_default(db, fleet):  # noqa: F811
    db.add(_ds("d1", "DS1", HOSTS[1:], {"esx1": _off()}))
    db.commit()
    cfg = engine.config(db)
    assert not cfg["X09"]["on"] and not cfg["X10"]["on"] and cfg["X01"]["on"]
    engine.run(db, NOW)
    assert not _open(db, "X09")


@pytest.mark.parametrize("off,on,level,words", [
    ({"esx1": _off()}, HOSTS[1:], "bad", "esx1 không truy cập được datastore DS1 (không truy cập được), 3 host khác vẫn dùng được"),
    ({"esx1": _off("notMounted")}, HOSTS[1:], "warn", "esx1 chưa mount datastore DS1 mà 3 host khác cùng cluster đang dùng"),
    ({"esx1": _off(ago=dt.timedelta(minutes=29))}, HOSTS[1:], None, ""),
    ({"esx1": _off("notMounted"), "esx2": _off("notMounted")}, HOSTS[2:], None, ""),      # 2 of 4: more than a third
    ({"esx1": _off("notMounted")}, HOSTS[1:2], None, ""),                                 # one host uses it
])
def test_x09(db, fleet, off, on, level, words):  # noqa: F811
    db.add(_ds("d1", "DS1", on, off))
    db.commit()
    _on(db, "X09")
    engine.run(db, NOW)
    got = _open(db, "X09")
    assert got == ({"vct:esx1|d1": (level, words)} if level else {})


def test_x09_evidence_says_whether_the_host_sees_the_lun(db, fleet):  # noqa: F811
    db.add_all([_ds("d1", "DS1", HOSTS[1:], {"esx1": _off("notMounted")}), _path("esx1", {})])
    db.commit()
    _on(db, "X09")
    engine.run(db, NOW)
    detail = db.query(XcheckFinding).filter(XcheckFinding.rule == "X09").one().detail
    assert "không thấy LUN → kiểm zoning, masking" in detail


def test_x09_a_disconnected_host_does_not_count_as_still_using_it(db, fleet):  # noqa: F811
    db.add(_ds("d1", "DS1", HOSTS[1:], {"esx1": _off()}))
    _on(db, "X09")
    db.query(HostHealthState).filter_by(host="esx2").one().connection = "disconnected"
    db.commit()
    engine.run(db, NOW)
    assert [t for _, t in _open(db, "X09").values()] == ["esx1 không truy cập được datastore DS1 (không truy cập được), 2 host khác vẫn dùng được"]


def test_held_keeps_and_leaving_resolves(db, fleet):  # noqa: F811
    d = _ds("d1", "DS1", HOSTS[1:], {"esx1": _off()})
    db.add_all([d, _path("esx1", {norm_naa(NAA): _lun(1)})])
    db.commit()
    _on(db, "X09", "X10")
    engine.run(db, NOW)
    assert _open(db, "X09") and _open(db, "X10")

    host = db.query(HostHealthState).filter_by(host="esx1").one()
    host.maintenance = True
    d.hosts = json.dumps({"on": HOSTS, "off": {}})
    db.commit()
    engine.run(db, NOW)
    assert _open(db, "X09") and _open(db, "X10")

    host.maintenance, d.hosts = False, None          # vCenter no longer tells which hosts: X09 keeps, X10 judges
    db.query(HostPathState).delete()
    db.commit()
    engine.run(db, NOW)
    assert _open(db, "X09") and _open(db, "X10")      # no reading: X10 keeps too

    fleet.pop(0)                                      # the host left the inventory
    engine.run(db, NOW)
    assert not _open(db, "X09") and not _open(db, "X10")


def test_x10_kinds_inbox_and_single_does_not_hide_lost(db, fleet):  # noqa: F811
    naas = [f"naa.60000000000000{i}" for i in range(1, 5)]
    single = {"up": 1, "total": 1, "dead": 0, "since": iso_z(NOW - AGO)}
    db.add_all([_ds(f"d{i}", f"DS{i}", HOSTS, {}, (n,)) for i, n in enumerate(naas[:3], 1)])
    db.add(_path("esx1", {norm_naa(naas[0]): _lun(1), norm_naa(naas[1]): _lun(3), norm_naa(naas[2]): single, norm_naa(naas[3]): _lun(0)}))
    db.commit()
    _on(db, "X10")
    engine.run(db, NOW)
    got = _open(db, "X10")
    assert {k.split("|")[1]: v[0] for k, v in got.items()} == {"lost": "bad", "degraded": "warn", "single": "warn", "unused": "warn"}
    assert "1/4 đường · datastore DS1 (7 VM)" in got["vct:esx1|lost"][1]

    row = db.query(XcheckFinding).filter_by(subject="vct:esx1|single").one()
    row.state = "ignored"
    db.commit()
    engine.run(db, NOW)
    assert "vct:esx1|lost" in _open(db, "X10")

    items = [i for i in inbox.xcheck_items(db) if "X10" in i["key"] + i["title"]]
    bad = [i for i in items if i["level"] == "bad"]
    assert len(bad) == 1 and "esx1" in bad[0]["title"] and len(items) == 2        # lost on its own, the warn kinds in one

    card = _host_paths(db, "vct", "esx1")
    assert card["luns"] == 4 and [p["kind"] for p in card["problems"]] == ["lost", "degraded", "single", "unused"]
    assert _host_paths(db, "vct", "esx2") is None


def test_storage_alarm_gets_the_luns(db, fleet):  # noqa: F811
    now = dt.datetime.utcnow()
    db.add_all([_ds("d1", "DS1", HOSTS, {}),
                HostPathState(vcenter_key="vct", host="esx1", captured_at=now, tried_at=now, luns=json.dumps({norm_naa(NAA): _lun(1)})),
                *(VcAlarmState(vcenter_key="vct", alarm_key=k, entity_type="host", entity="esx1", alarm=a, status="red")
                  for k, a in (("a1", "Cannot connect to Storage"), ("a2", "Host memory usage")))])
    db.commit()
    by = {i["title"].split(" — ")[0]: i for i in inbox.alarm_items(db)}
    storage, other = by["Alarm Cannot connect to Storage"], by["Alarm Host memory usage"]
    assert any(e["title"].startswith("LUN ") and "1/4 đường" in e["detail"] for e in storage["events"])
    assert any(x.get("query") == "rule=X10" for x in storage["links"])
    assert not any(e["title"].startswith("LUN ") for e in other["events"]) and not any(x.get("query") == "rule=X10" for x in other["links"])


def test_chain_hop_shows_paths_and_keeps_its_verdict(db, world):  # noqa: F811
    before = chain.hops(db, world)[("vc1", "u-app")]
    now = dt.datetime.utcnow()
    db.add(HostPathState(vcenter_key="vc1", host="esx1", captured_at=now, tried_at=now,
                         luns=json.dumps({norm_naa(PURE): _lun(1), norm_naa(LUN): {"up": 1, "total": 1, "dead": 0}})))
    db.commit()
    after = chain.hops(db, world)[("vc1", "u-app")]
    assert [h["at"] for h in after] == [h["at"] for h in before]
    ds1, ds2 = after
    assert (ds1["paths"]["up"], ds1["paths"]["total"]) == (1, 4) and "esx1 còn 1/4 đường tới LUN này" in ds1["text"]
    assert (ds2["paths"]["up"], ds2["paths"]["dead"]) == (1, 0) and before[0]["paths"] is None
    from app.contention.diagnose import storage_actions
    assert "HBA" in storage_actions(ds1) and "HBA" not in storage_actions(ds2)


def test_every_rule_has_a_sentence():
    assert rules.WHEN.keys() >= rules.RULES.keys()
