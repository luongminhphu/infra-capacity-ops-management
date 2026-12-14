"""X3-1: changes.detail — flag equals listing's, credited change per incident, own incident of point events, nearby, 404."""
import datetime as dt
import json

import pytest

from app.cmdb.models import Ci
from app.database import SessionLocal
from app.events import changes
from app.events import service as ev
from app.events.models import ChangeLog, OpsEvent, OpsIncident
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

H = dt.timedelta(hours=1)
T = dt.datetime(2026, 11, 20, 10, 0)
NOW = dt.datetime(2026, 11, 28, 3, 0)


def _wipe(db):
    for m in (OpsEvent, OpsIncident, ChangeLog):
        db.query(m).delete()
    db.query(Ci).filter(Ci.source_key.like("cd-%")).delete(synchronize_session=False)
    db.commit()


@pytest.fixture()
def db(app_):
    s = SessionLocal()
    _wipe(s)
    yield s
    _wipe(s)
    s.close()


def _ci(db, key):
    c = Ci(type="vm", source_kind="vcenter", source_key=key, name=key, status="active", attrs=json.dumps({"vcenterKey": "cdvc"}))
    db.add(c)
    db.flush()
    return c.id


_n = [100]


def _chg(db, kind, at, ci, user="ops"):
    _n[0] += 1
    r = ChangeLog(at=at, vcenter_key="cdvc", vc_event_id=_n[0], kind=kind, ci_id=ci, user_name=user, object_type="vm", object_name="x", detail="{}")
    db.add(r)
    db.flush()
    return r


def _inc(db, ci, at, source="vcenter", title="inc", with_event_ci=None):
    i = OpsIncident(ci_id=ci, root_ci_id=ci, group_key=f"ci:{ci}", source=source, title=title, status="open", peak_level="bad", opened_at=at)
    db.add(i)
    db.flush()
    if with_event_ci:
        db.add(OpsEvent(incident_id=i.id, ci_id=with_event_ci, source=source, event_key=f"k{i.id}", at=at, level="bad", transition="open", title=title))
    return i


def test_detail_flag_matches_listing_and_credit(db, monkeypatch):
    vm, vm2, vm3 = _ci(db, "cd-1"), _ci(db, "cd-2"), _ci(db, "cd-3")
    a = _chg(db, "vm_reconfigured", T, vm)
    b = _chg(db, "vm_powered_on", T + H, vm)
    drs = _chg(db, "vm_migrated", T + H, vm2, None)
    late = _chg(db, "vm_powered_off", NOW - H, vm2)
    nociac = _chg(db, "vm_reconfigured", T, None)
    ha = _chg(db, "ha_vm_restarted", T, vm3)
    near = _chg(db, "vm_powered_on", T - 2 * H, vm)
    inc = _inc(db, vm, T + 2 * H)
    _inc(db, vm, T + 3 * H, source="backup", title="hidden")
    via = _inc(db, vm2, T + 5 * H, title="via event", with_event_ci=vm)       # CI match only through OpsEvent.ci_id
    db.commit()
    monkeypatch.setattr(ev, "_hidden_sources", lambda _db: {"backup"})

    flags = {i["id"]: i["followedByIncident"] for i in changes.listing(db, days=10, now=NOW)["items"]}
    assert flags[a.id] is False and flags[b.id] is True
    for r in (a, b, drs, late, nociac):
        assert changes.detail(db, r.id, NOW)["item"]["followedByIncident"] == flags[r.id]
    da, db_ = changes.detail(db, a.id, NOW), changes.detail(db, b.id, NOW)
    assert [(x["id"], x["creditedChangeId"]) for x in da["incidents"]] == [(inc.id, b.id), (via.id, b.id)]
    assert [x["id"] for x in db_["incidents"]] == [inc.id, via.id] and db_["incidents"][0]["title"] == "inc"
    assert {x["id"] for x in da["nearby"]} == {b.id, near.id} and da["nearby"][0]["id"] == b.id and "ip" in da["nearby"][0]
    assert changes.detail(db, late.id, NOW)["item"]["followedReason"] == "recent"
    assert changes.detail(db, drs.id, NOW)["item"]["followedReason"] == "no_user"
    assert changes.detail(db, ha.id, NOW)["item"]["followedReason"] == "not_action"
    assert changes.detail(db, a.id, NOW)["item"]["followedReason"] is None
    c = changes.detail(db, nociac.id, NOW)
    assert c["incidents"] == [] and c["nearby"] == [] and c["item"]["followedByIncident"] is False
    assert changes.detail(db, 999999, NOW) is None


def test_detail_own_incident_of_point_event(db, monkeypatch):
    vm = _ci(db, "cd-4")
    r = _chg(db, "host_connection_lost", T, vm, None)
    i = _inc(db, vm, T, title="host lost")
    db.add(OpsEvent(incident_id=i.id, ci_id=vm, source="vcenter", event_key=f"vce|cdvc|{r.vc_event_id}", at=T, level="crit", transition="open", title="t"))
    db.commit()
    got = changes.detail(db, r.id, NOW)["ownIncident"]
    assert got["id"] == i.id and got["title"] == "host lost" and got["status"] == "open"
    monkeypatch.setattr(ev, "_hidden_sources", lambda _db: {"vcenter"})
    assert changes.detail(db, r.id, NOW)["ownIncident"] is None


def test_detail_api(app_, admin, db):
    r = _chg(db, "vm_reconfigured", T, _ci(db, "cd-5"))
    db.commit()
    c = _login(app_, "viewer1")
    got = c.get(f"/api/changes/{r.id}")
    assert got.status_code == 200 and got.json()["item"]["id"] == r.id
    assert c.get("/api/changes/999999").status_code == 404


@pytest.mark.parametrize("gap, followed", [(dt.timedelta(0), False), (dt.timedelta(microseconds=1), True), (24 * H, True),
                                           (24 * H + dt.timedelta(microseconds=1), False)])
def test_flag_matches_listing_at_window_edges(db, gap, followed):
    """Incident opened exactly at the change (not after it), at +1 µs, at +24 h (in) and just past it (out)."""
    ci = _ci(db, f"cd-edge-{gap.total_seconds()}")
    c = _chg(db, "vm_reconfigured", T, ci)
    _inc(db, ci, T + gap)
    db.commit()
    listed = {i["id"]: i["followedByIncident"] for i in changes.listing(db, days=30, now=NOW)["items"]}
    assert listed[c.id] is followed and changes.detail(db, c.id, now=NOW)["item"]["followedByIncident"] is followed


def test_same_instant_actions_credit_the_higher_id(db):
    ci = _ci(db, "cd-tie")
    a, b = _chg(db, "vm_reconfigured", T, ci), _chg(db, "vm_reconfigured", T, ci)
    _inc(db, ci, T + H)
    db.commit()
    listed = {i["id"]: i["followedByIncident"] for i in changes.listing(db, days=30, now=NOW)["items"]}
    assert (listed[a.id], listed[b.id]) == (False, True)
    assert [changes.detail(db, x.id, now=NOW)["item"]["followedByIncident"] for x in (a, b)] == [False, True]
