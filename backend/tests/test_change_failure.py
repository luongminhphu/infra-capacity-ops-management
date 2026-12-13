"""Thay đổi → sự cố (F9): failure_marks, failure_stats, GET /api/changes/stats, KPI changeFailPct."""
import datetime as dt
import json

import pytest

from app.cmdb.models import Ci, CiLink
from app.database import SessionLocal
from app.events import changes
from app.events.models import ChangeLog, OpsEvent, OpsIncident
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

H = dt.timedelta(hours=1)
T = dt.datetime(2026, 11, 20, 10, 0)
NOW = dt.datetime(2026, 11, 28, 3, 0)


def test_failure_marks():
    inc = {1: [T + 10 * H, T + 25 * H + dt.timedelta(minutes=1)], 2: [T - H]}
    got = changes.failure_marks([(T, 1), (T, 2), (T + 2 * H, 1), (T - 30 * H, 1), (T, None), (T, 9)], inc)
    assert got == [False, False, True, False, False, False]    # both incidents on CI 1 credit the last change before them only
    assert changes.failure_marks([(T, 1)], {1: [T + 25 * H]}) == [False]        # 25 h after: outside the window


def _wipe(db):
    for m in (OpsEvent, OpsIncident, ChangeLog):
        db.query(m).delete()
    ids = [i for (i,) in db.query(Ci.id).filter(Ci.source_key.like("cf%"))]
    db.query(CiLink).filter(CiLink.from_ci.in_(ids or [-1])).delete(synchronize_session=False)
    db.query(Ci).filter(Ci.id.in_(ids or [-1])).delete(synchronize_session=False)
    db.commit()


@pytest.fixture()
def db(app_):
    s = SessionLocal()
    _wipe(s)
    yield s
    _wipe(s)
    s.close()


def test_failure_stats_and_api(app_, admin, db):
    def ci(typ, key, name):
        c = Ci(type=typ, source_kind="vcenter", source_key=key, name=name, status="active", attrs=json.dumps({"vcenterKey": "cfvc"}))
        db.add(c)
        db.flush()
        return c.id
    cl, host, vm1, vm2 = ci("cluster", "cf-c", "cf-cluster"), ci("hypervisor_host", "cf-h", "cf-esx"), ci("vm", "cf-v1", "cf-vm1"), ci("vm", "cf-v2", "cf-vm2")
    for f, t, rel in ((host, cl, "member_of"), (vm1, host, "hosted_on"), (vm2, host, "hosted_on")):
        db.add(CiLink(from_ci=f, to_ci=t, relation=rel, source="test", confidence="strong", first_seen=T, last_seen=T))
    n = [0]

    def chg(kind, at, c, user="ops"):
        n[0] += 1
        db.add(ChangeLog(at=at, vcenter_key="cfvc", vc_event_id=n[0], kind=kind, ci_id=c, user_name=user, detail="{}"))
    chg("vm_reconfigured", T, vm1)                     # 17:00 VN, incident on vm1 at +10 h → failed
    chg("vm_created", T - dt.timedelta(days=1, hours=8), vm2)   # 09:00 VN, no incident
    chg("vm_powered_off", T + dt.timedelta(days=1, hours=6), vm2)   # 23:00 VN, no incident
    chg("alarm_status", T, vm1)                        # not a change action
    chg("ha_vm_restarted", T, vm1)                     # point-in-time event, not a change action
    chg("vm_migrated", T + H, vm1, None)                # DRS move: no user, not counted
    chg("vm_reconfigured", NOW - H, vm1)                # window still open: not counted
    cl2 = ci("cluster", "cf-c2", "cf-cluster")          # same name on another vCenter
    db.query(Ci).filter(Ci.id == cl2).update({"attrs": json.dumps({"vcenterKey": "cfvc2"})})
    inc = OpsIncident(ci_id=vm1, root_ci_id=vm1, group_key=f"ci:{vm1}", source="vcenter", title="x", status="open", peak_level="bad", opened_at=T + 10 * H)
    db.add(inc)
    db.flush()
    db.add(OpsEvent(incident_id=inc.id, ci_id=vm1, source="vcenter", event_key="k", at=T + 10 * H, level="bad", transition="open", title="x"))
    db.commit()

    s = changes.failure_stats(db, 12, None, NOW)
    assert s["total"] == {"changes": 3, "failed": 1, "pct": 33.3} and s["windowHours"] == 24
    assert [m["changes"] for m in s["byMonth"]][-1] == 3 and s["byMonth"][-1] == {"month": "2026-11", "changes": 3, "failed": 1, "pct": 33.3}
    assert s["byKind"][0] == {"kind": "vm_reconfigured", "label": "Đổi cấu hình VM", "changes": 1, "failed": 1, "pct": 100.0}
    assert {k["kind"] for k in s["byKind"]} == {"vm_reconfigured", "vm_created", "vm_powered_off"}
    assert s["byCluster"] == [{"clusterId": cl, "cluster": "cf-cluster", "changes": 3, "failed": 1, "pct": 33.3}]
    assert changes._cluster_labels(db, [cl, cl2]) == {cl: "cf-cluster (cfvc)", cl2: "cf-cluster (cfvc2)"}
    h = {x["hour"]: x for x in s["byHour"]}
    assert len(s["byHour"]) == 24 and h[17] == {"hour": 17, "changes": 1, "failed": 1} and h[23]["changes"] == 1 and h[9]["changes"] == 1

    r = _login(app_, "viewer1")
    got = r.get("/api/changes/stats")
    assert got.status_code == 200 and len(got.json()["byHour"]) == 24
    k = r.get("/api/kpi").json()
    assert len(k["changeFailPct"]) == 12 and len(k["changes"]) == 12


def test_listing_followed_flag_and_timeline(app_, db, monkeypatch):
    def ci(key):
        c = Ci(type="vm", source_kind="vcenter", source_key=key, name=key, status="active", attrs=json.dumps({"vcenterKey": "cfvc"}))
        db.add(c)
        db.flush()
        return c.id
    vm, vm2 = ci("cf-t1"), ci("cf-t2")
    n = [0]

    def chg(kind, at, c, user="ops"):
        n[0] += 1
        db.add(ChangeLog(at=at, vcenter_key="cfvc", vc_event_id=n[0], kind=kind, ci_id=c, user_name=user, object_type="vm", object_name="x", detail="{}"))
        db.flush()
        return n[0]
    cfg = chg("vm_reconfigured", T, vm)                      # 10:00, last change before the incident is 10:30 -> not flagged
    on = chg("vm_powered_on", T + dt.timedelta(minutes=30), vm)
    drs = chg("vm_migrated", T + H, vm2, None)               # no user -> null
    late = chg("vm_powered_off", NOW - H, vm2)               # last 24 h -> null
    db.add(OpsIncident(ci_id=vm, root_ci_id=vm, group_key=f"ci:{vm}", source="vcenter", title="x", status="open", peak_level="bad", opened_at=T + H))
    db.commit()

    got = changes.listing(db, days=10, now=NOW)
    flag = {i["id"]: i["followedByIncident"] for i in got["items"]}
    assert flag == {cfg: False, on: True, drs: None, late: None}
    assert got["followed"] == {"actions": 2, "followed": 1, "windowHours": 24, "pct": 50.0}
    assert got["followed"]["followed"] == changes.failure_stats(db, 12, None, NOW)["total"]["failed"]
    f = changes.listing(db, kind="vm_reconfigured", days=10, now=NOW)       # filtered: flag and count still on the full reference set
    assert [i["followedByIncident"] for i in f["items"]] == [False] and f["followed"] == got["followed"]

    tl = got["timeline"]
    assert tl["bucketMinutes"] == 1440 and tl["lanes"] == ["Cấu hình / nguồn VM", "Di chuyển VM"]
    assert sum(p["n"] for p in tl["points"]) == 4 and sum(p["followed"] for p in tl["points"]) == 1
    assert changes.listing(db, days=3, now=NOW)["timeline"]["bucketMinutes"] == 60

    monkeypatch.setattr(changes, "MAX_LIST", 2)
    cut = changes.listing(db, days=10, now=NOW)
    assert cut["truncated"] is True and len(cut["items"]) == 2 and sum(p["n"] for p in cut["timeline"]["points"]) == 4


def test_listing_owner_scope_limits_flags_and_timeline(app_, db, monkeypatch):
    from app.events import service as ev
    cis = []
    for key in ("cf-s1", "cf-s2"):
        c = Ci(type="vm", source_kind="vcenter", source_key=key, name=key, status="active", attrs=json.dumps({"vcenterKey": "cfvc"}))
        db.add(c)
        db.flush()
        cis.append(c.id)
    for n, c in enumerate(cis + cis, 1):
        db.add(ChangeLog(at=T + n * H, vcenter_key="cfvc", vc_event_id=n, kind="vm_reconfigured", ci_id=c, user_name="ops",
                         object_type="vm", object_name="x", detail="{}"))
    db.commit()
    assert changes.listing(db, days=10, now=NOW)["followed"]["actions"] == 4
    monkeypatch.setattr(ev, "scope_ci_ids", lambda _db, _osc: {cis[0]})        # owner of one system
    got = changes.listing(db, days=10, now=NOW, osc=object())
    assert got["followed"]["actions"] == 2 and len(got["items"]) == 2
    assert sum(p["n"] for p in got["timeline"]["points"]) == 2


def test_listing_recent_change_takes_the_incident(app_, db):
    c = Ci(type="vm", source_kind="vcenter", source_key="cf-r1", name="cf-r1", status="active", attrs=json.dumps({"vcenterKey": "cfvc"}))
    db.add(c)
    db.flush()
    for n, at in ((1, NOW - 30 * H), (2, NOW - 12 * H)):         # A, then B inside the last 24 h
        db.add(ChangeLog(at=at, vcenter_key="cfvc", vc_event_id=n, kind="vm_reconfigured", ci_id=c.id, user_name="ops",
                         object_type="vm", object_name="x", detail="{}"))
    db.add(OpsIncident(ci_id=c.id, root_ci_id=c.id, group_key=f"ci:{c.id}", source="vcenter", title="x", status="open",
                       peak_level="bad", opened_at=NOW - 10 * H))
    db.commit()
    got = changes.listing(db, days=10, now=NOW)
    assert {i["followedByIncident"] for i in got["items"]} == {False, None}    # B (still open) takes the incident, not A
    assert got["followed"]["followed"] == 0
