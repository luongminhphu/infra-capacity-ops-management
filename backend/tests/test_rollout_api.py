"""N2-2: staged upgrade plan — storage, service numbers, API roles, derived progress, maintenance windows."""
import datetime as dt

import pytest

from app import data_access
from app.cmdb.models import Ci, vc_key
from app.database import SessionLocal
from app.events.models import MaintWindow
from app.hardware.models import HwDeviceState, HwFirmwareState, HwSourceState
from app.lifecycle import service as lifecycle
from app.rollout.models import RolloutItem, RolloutPlan
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

NOW = dt.datetime.utcnow().replace(microsecond=0)
NEXT_MON = dt.date.today() + dt.timedelta(days=(7 - dt.date.today().weekday()) % 7 + 14)
PARAMS = {"startDate": NEXT_MON.isoformat(), "weekdays": [0, 1, 2, 3, 4], "startTime": "22:00", "endTime": "02:00",
          "minutesPerHost": 90, "maxPerNight": 4, "pilot": True}
KEY = "rvc|C1"
VMSA = [{"vmsa": "VMSA-RT-1", "cvss": 9.3, "product": "esxi", "version": "8.0", "fixedBuild": 24585383}]


def H(name, cluster="C1", build="24000000"):
    return {"vcenterKey": "rvc", "host": name, "cluster": cluster, "cores": 32, "ramGB": 256, "clusterHa": True, "clusterDrs": True,
            "serial": "SER" + name[-1], "esxiVersion": "8.0.3", "esxiBuild": build}


def V(name, host):
    return {"vcenterKey": "rvc", "vm": name, "host": host, "cluster": "C1", "ramGB": 16, "vcpu": 2, "isPoweredOn": True, "datastore": "DS1"}


def _clean():
    db = SessionLocal()
    try:
        db.query(RolloutItem).delete()
        db.query(RolloutPlan).delete()
        db.query(MaintWindow).filter(MaintWindow.title.like("Nâng cấp %")).delete(synchronize_session=False)
        db.query(Ci).filter(Ci.source_key.like("rvc:%")).delete(synchronize_session=False)
        for m in (HwFirmwareState, HwDeviceState, HwSourceState):
            db.query(m).filter(m.source_key == "rome").delete()
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def world(app_, monkeypatch):  # noqa: F811
    hosts = [H("esxA"), H("esxB"), H("esxC"), H("esxD"), H("esxE", cluster="C2", build="24674346")]
    vms = [V("vm1", "esxA"), V("vm2", "esxA"), V("vm3", "esxB"), V("vm4", "esxC")]       # esxD empty → the pilot host
    meta = [{"vcenterKey": "rvc", "source": "live", "finishedAt": NOW.isoformat() + "Z"}]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda d, keys=None, include_import=True, runs=None: (hosts, vms, meta))
    monkeypatch.setattr(lifecycle, "vmsa_rows", lambda d: VMSA)
    monkeypatch.setattr(lifecycle, "eogs_rows", lambda d: [])
    _clean()
    yield hosts
    _clean()


def _create(c, scope="esxi", **extra):
    r = c.post("/api/rollout", json={"title": "Đợt vá tháng 1", "scope": scope, "params": {**PARAMS, **extra}})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_preview_groups_waves_and_validation(admin, world):
    r = admin.post("/api/rollout/preview", json={"scope": "esxi", "params": PARAMS})
    assert r.status_code == 200
    out = r.json()
    assert out["excluded"] == 1 and out["totals"] == {"hosts": 4, "groups": 1, "waves": 3}
    g = out["groups"][0]
    assert g["vcenter"]
    assert g["key"] == KEY and g["safeParallel"] == 3 and g["parallel"] == 1
    sizes = [len(w["items"]) for w in out["waves"]]
    assert sizes == [1, 2, 1] and out["waves"][0]["items"][0]["host"] == "esxD"            # pilot: the host with no VM
    assert out["waves"][1]["items"][0]["startsAt"].endswith("+00:00")
    out2 = admin.post("/api/rollout/preview", json={"scope": "esxi", "params": {**PARAMS, "parallel": {KEY: 2}}}).json()
    assert out2["groups"][0]["parallel"] == 2 and [len(w["items"]) for w in out2["waves"]] == [1, 3]
    assert len(out2["waves"][1]["capacity"]) == 2                                          # two slots: 2 + 1 hosts out together
    assert admin.post("/api/rollout/preview", json={"scope": "firmware", "params": PARAMS}).json()["totals"]["hosts"] == 0
    for bad in ({"endTime": "22:00"}, {"startDate": "x"}, {"weekdays": []}, {"startTime": "25:00"}, {"minutesPerHost": 600}):
        assert admin.post("/api/rollout/preview", json={"scope": "esxi", "params": {**PARAMS, **bad}}).status_code == 422, bad
    assert admin.post("/api/rollout/preview", json={"scope": "nope", "params": PARAMS}).status_code == 422


def test_create_detail_roles_and_progress(app_, admin, world):
    editor = _login(app_, "editor1")
    body = {"title": "x", "scope": "esxi", "params": PARAMS}
    assert editor.post("/api/rollout", json=body).status_code == 403
    pid = _create(admin)
    d = editor.get(f"/api/rollout/{pid}")
    assert d.status_code == 200
    d = d.json()
    assert d["progress"] == {"done": 0, "pending": 4, "unconfirmed": 0, "skipped": 0, "failed": 0, "total": 4, "overdue": 0}
    assert d["plan"]["status"] == "active" and len(d["runbook"]) >= 4 and {i["state"] for i in d["items"]} == {"pending"}
    assert editor.post(f"/api/rollout/items/{d['items'][0]['id']}/mark", json={"state": "skipped"}).status_code == 403
    assert editor.post(f"/api/rollout/{pid}/waves/1/maintenance").status_code == 403
    assert [p["id"] for p in editor.get("/api/rollout").json()["items"]] == [pid]
    row = admin.get("/api/rollout").json()["items"][0]
    assert row["progress"]["pending"] == 4
    assert row["firstAt"] == min(i["startsAt"] for i in d["items"]) and row["lastAt"] == max(i["endsAt"] for i in d["items"])
    world[0]["esxiBuild"] = "24585383"                                                     # esxA patched by the next sync
    d = admin.get(f"/api/rollout/{pid}").json()
    assert {i["host"]: i["state"] for i in d["items"]}["esxA"] == "done" and d["progress"]["done"] == 1
    world[1]["esxiBuild"] = "x"                                                            # unreadable build is never "done"
    assert {i["host"]: i["state"] for i in admin.get(f"/api/rollout/{pid}").json()["items"]}["esxB"] == "unconfirmed"
    assert admin.post(f"/api/rollout/{pid}/close").status_code == 200
    assert admin.post(f"/api/rollout/{pid}/waves/1/maintenance").status_code == 409
    assert admin.delete(f"/api/rollout/{pid}").status_code == 200 and admin.get(f"/api/rollout/{pid}").status_code == 404


def test_firmware_done_needs_fresh_measurement(admin, world):
    db = SessionLocal()
    db.add_all([HwSourceState(source_key="rome", kind="ome", name="ome", last_ok_at=NOW),
                HwDeviceState(source_key="rome", device_id=1, service_tag="SERA", name="esxA", status="ok"),
                HwFirmwareState(source_key="rome", device_id=1, component="BIOS", version="1.0", baseline_version="2.0", compliance="upgrade", captured_at=NOW)])
    db.commit()
    pid = _create(admin, "firmware")
    d = admin.get(f"/api/rollout/{pid}").json()
    (item,) = d["items"]
    assert item["host"] == "esxA" and item["state"] == "pending" and item["target"]["firmware"][0]["target"] == "2.0"
    starts = dt.datetime.fromisoformat(item["startsAt"]).replace(tzinfo=None)
    row = db.query(HwFirmwareState).filter_by(source_key="rome").one()
    row.version, row.compliance, row.captured_at = "2.0", "ok", starts - dt.timedelta(hours=1)
    db.commit()
    assert admin.get(f"/api/rollout/{pid}").json()["items"][0]["state"] == "unconfirmed"      # measured before the start
    row.captured_at = starts + dt.timedelta(hours=1)
    db.commit()
    item = admin.get(f"/api/rollout/{pid}").json()["items"][0]
    assert item["state"] == "done" and item["fwMeasuredAt"] is not None
    db.delete(row)
    db.commit()
    db.close()
    assert admin.get(f"/api/rollout/{pid}").json()["items"][0]["state"] == "unconfirmed"      # no row: never guessed


def test_open_windows_idempotent_and_mark_removes(admin, world):
    db = SessionLocal()
    for h in ("esxA", "esxB", "esxC"):                                                      # esxD has no CI
        db.add(Ci(type="hypervisor_host", name=h, source_kind="vcenter", source_key=vc_key("rvc", h), attrs="{}", status="active", first_seen=NOW, last_seen=NOW))
    db.commit()
    pid = _create(admin)
    waves = sorted({i["wave"] for i in admin.get(f"/api/rollout/{pid}").json()["items"]})
    first = [admin.post(f"/api/rollout/{pid}/waves/{w}/maintenance").json() for w in waves]
    assert sum(r["created"] for r in first) == 3 and sum(r["noCi"] for r in first) == 1
    again = [admin.post(f"/api/rollout/{pid}/waves/{w}/maintenance").json() for w in waves]
    assert sum(r["created"] for r in again) == 0 and sum(r["existing"] for r in again) == 3
    assert db.query(MaintWindow).filter(MaintWindow.title.like("%kế hoạch #%")).count() == 3
    items = admin.get(f"/api/rollout/{pid}").json()["items"]
    with_win = next(i for i in items if i["maintWindowId"])
    r = admin.post(f"/api/rollout/items/{with_win['id']}/mark", json={"state": "skipped", "note": "Hoãn"})
    assert r.status_code == 200
    db.expire_all()
    assert db.query(MaintWindow).filter(MaintWindow.title.like("%kế hoạch #%")).count() == 2
    after = {i["id"]: i for i in admin.get(f"/api/rollout/{pid}").json()["items"]}[with_win["id"]]
    assert after["state"] == "skipped" and after["maintWindowId"] is None and after["note"] == "Hoãn"
    assert admin.post(f"/api/rollout/items/{with_win['id']}/mark", json={"state": "bogus"}).status_code == 422
    assert admin.delete(f"/api/rollout/{pid}").status_code == 200
    db.expire_all()
    assert db.query(MaintWindow).filter(MaintWindow.title.like("%kế hoạch #%")).count() == 0
    db.close()


def test_junk_serial_matches_by_name(admin, world):
    world[0]["serial"] = world[1]["serial"] = "To be filled by O.E.M."
    pid = _create(admin)
    items = {i["host"]: i for i in admin.get(f"/api/rollout/{pid}").json()["items"]}
    assert items["esxA"]["serviceTag"] is None and items["esxA"]["currentHost"] == "esxA" and items["esxB"]["currentHost"] == "esxB"
    world[0]["esxiBuild"] = "24585383"
    states = {i["host"]: i["state"] for i in admin.get(f"/api/rollout/{pid}").json()["items"]}
    assert states["esxA"] == "done" and states["esxB"] == "pending"


def test_close_freezes_state_and_removes_future_windows(admin, world):
    db = SessionLocal()
    for h in ("esxA", "esxB", "esxC"):
        db.add(Ci(type="hypervisor_host", name=h, source_kind="vcenter", source_key=vc_key("rvc", h), attrs="{}", status="active", first_seen=NOW, last_seen=NOW))
    db.commit()
    pid = _create(admin)
    for w in sorted({i["wave"] for i in admin.get(f"/api/rollout/{pid}").json()["items"]}):
        admin.post(f"/api/rollout/{pid}/waves/{w}/maintenance")
    like = MaintWindow.title.like("%kế hoạch #%")
    assert db.query(MaintWindow).filter(like).count() == 3
    mine = db.query(MaintWindow).filter(like).first()
    mine.scope, mine.scope_id = "all", None                                             # edited by hand: not ours any more
    db.commit()
    world[0]["esxiBuild"] = "24585383"                                                  # esxA done at close time
    assert admin.post(f"/api/rollout/{pid}/close").status_code == 200
    db.expire_all()
    assert db.query(MaintWindow).filter(like).count() == 1 and db.query(MaintWindow).filter(like).one().scope == "all"
    world[0]["esxiBuild"] = "1"                                                         # live data changes afterwards
    d = admin.get(f"/api/rollout/{pid}").json()
    assert {i["host"]: i["state"] for i in d["items"]}["esxA"] == "done" and d["progress"]["done"] == 1
    assert all(i["newReasons"] == [] for i in d["items"])
    assert admin.get("/api/rollout").json()["items"][0]["progress"]["done"] == 1
    db.close()


def test_open_windows_skips_past_and_done(admin, world):
    db = SessionLocal()
    for h in ("esxA", "esxB", "esxC", "esxD"):
        db.add(Ci(type="hypervisor_host", name=h, source_kind="vcenter", source_key=vc_key("rvc", h), attrs="{}", status="active", first_seen=NOW, last_seen=NOW))
    db.commit()
    pid = _create(admin)
    wave = min(i["wave"] for i in admin.get(f"/api/rollout/{pid}").json()["items"])
    world[3]["esxiBuild"] = "24585383"                                                  # esxD (wave 1) already patched
    r = admin.post(f"/api/rollout/{pid}/waves/{wave}/maintenance").json()
    assert r["created"] == 0 and r["skippedDone"] == 1 and r["skippedPast"] == 0
    row = db.query(RolloutItem).filter_by(plan_id=pid, host="esxD").one()
    row.ends_at = NOW - dt.timedelta(hours=1)
    db.commit()
    world[3]["esxiBuild"] = "24000000"
    r = admin.post(f"/api/rollout/{pid}/waves/{wave}/maintenance").json()
    assert r["created"] == 0 and r["skippedPast"] == 1
    db.close()


def test_start_date_range_and_conflicts(admin, world):
    far = (dt.date.today() + dt.timedelta(days=400)).isoformat()
    for bad in (far, "0001-01-01", "9999-12-31"):
        assert admin.post("/api/rollout/preview", json={"scope": "esxi", "params": {**PARAMS, "startDate": bad}}).status_code == 422, bad
    r = admin.post("/api/rollout", json={"title": "A", "scope": "esxi", "params": PARAMS})
    assert r.status_code == 200 and r.json()["totals"] == {"hosts": 4, "groups": 1, "waves": 3} and r.json()["id"]
    pv = admin.post("/api/rollout/preview", json={"scope": "esxi", "params": PARAMS}).json()
    assert sorted(c["host"] for c in pv["conflicts"]) == ["esxA", "esxB", "esxC", "esxD"] and pv["conflicts"][0]["planId"] == r.json()["id"]
    r2 = admin.post("/api/rollout", json={"title": "B", "scope": "esxi", "params": PARAMS})
    assert r2.status_code == 422 and "esxA" in r2.text


def test_report_downloads(app_, admin, world):
    import io
    from openpyxl import load_workbook
    pid = _create(admin)
    n = len(admin.get(f"/api/rollout/{pid}").json()["items"])
    r = admin.get(f"/api/rollout/{pid}/report.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    x = admin.get(f"/api/rollout/{pid}/report.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Kế hoạch", "Host", "Runbook"]
    assert sum(1 for row in wb["Host"].iter_rows(min_row=1) if isinstance(row[0].value, int)) == n
    assert admin.post(f"/api/rollout/{pid}/close").status_code == 200
    assert admin.get(f"/api/rollout/{pid}/report.pdf").content.startswith(b"%PDF")          # closed plan: no capacity
    assert admin.get("/api/rollout/99999/report.pdf").status_code == 404 and admin.get("/api/rollout/99999/report.xlsx").status_code == 404


def test_delete_keeps_window_with_other_scope_id(admin, world):
    db = SessionLocal()
    for h in ("esxA", "esxB", "esxC"):
        db.add(Ci(type="hypervisor_host", name=h, source_kind="vcenter", source_key=vc_key("rvc", h), attrs="{}", status="active", first_seen=NOW, last_seen=NOW))
    db.commit()
    pid = _create(admin)
    for w in sorted({i["wave"] for i in admin.get(f"/api/rollout/{pid}").json()["items"]}):
        admin.post(f"/api/rollout/{pid}/waves/{w}/maintenance")
    like = MaintWindow.title.like("%kế hoạch #%")
    moved = db.query(MaintWindow).filter(like).first()
    moved.scope_id = moved.scope_id + 1000                                              # same scope + start, another CI
    db.commit()
    assert admin.delete(f"/api/rollout/{pid}").status_code == 200
    db.expire_all()
    assert [w.id for w in db.query(MaintWindow).filter(like)] == [moved.id]
    db.close()


def test_vlcm_reason_note_and_progress(admin, world, monkeypatch):
    """Stored rows (vlcm.service.store) → preview reason + note → plan progress, end to end on the database."""
    from types import SimpleNamespace as NS
    from app.config import get_settings
    from app.vlcm import service as vlcm_service
    from app.vlcm.models import VlcmHostState, VlcmSourceState
    st, real = get_settings(), get_settings().vmware_vcenters
    monkeypatch.setattr(type(st), "vmware_vcenters", lambda self: [*real(), NS(key="rvc", name="RVC")])   # the fixture hosts live on "rvc"

    def put(status, base, scan):
        db = SessionLocal()
        host = {"host": "esxE", "status": status, "impact": None, "baseStatus": base, "baseCur": "8.0.3-0.0.24674346",
                "baseTgt": "8.0.3-0.0.25000000", "addonStatus": None, "addonCur": None, "addonTgt": None, "hspStatus": None, "hspCur": None,
                "hspTgt": None, "compBad": 0, "commit": "c1", "scanTime": scan.isoformat() + "Z"}
        vlcm_service.store(db, "rvc", {"status": "ok", "error": None, "skipped": 0, "clusters": [
            {"moid": "domain-c2", "name": "C2", "result": "ok", "hosts": [host]},
            {"moid": "domain-c3", "name": "C3", "result": "noResult", "hosts": []}]}, dt.datetime.utcnow())
        db.commit()
        db.close()
    try:
        put("NON_COMPLIANT", "NON_COMPLIANT", NOW - dt.timedelta(days=1))
        out = admin.post("/api/rollout/preview", json={"scope": "esxi", "params": PARAMS}).json()
        assert out["totals"]["hosts"] == 5 and out["excluded"] == 0 and "1 cluster chưa có kết quả kiểm tra" in out["vlcmNote"]
        e = next(i for w in out["waves"] for i in w["items"] if i["host"] == "esxE")
        assert e["reasons"][0]["key"] == "vlcm:image:8.0.3-0.0.25000000" and e["target"]["vlcm"]["commit"] == "c1"
        pid = _create(admin, "esxi")
        d = admin.get(f"/api/rollout/{pid}").json()
        assert d["vlcmNote"] == out["vlcmNote"]
        it = next(i for i in d["items"] if i["host"] == "esxE")
        assert it["state"] == "pending" and "Image vLCM còn lệch" in it["stateReasons"]          # last scan still lagging
        put("COMPLIANT", "COMPLIANT", NOW - dt.timedelta(hours=1))
        it = next(i for i in admin.get(f"/api/rollout/{pid}").json()["items"] if i["host"] == "esxE")
        assert it["state"] == "unconfirmed" and any("cũ hơn giờ bắt đầu" in r for r in it["stateReasons"])   # reached, but scanned before the slot
        put("COMPLIANT", "COMPLIANT", NOW + dt.timedelta(days=60))
        assert next(i for i in admin.get(f"/api/rollout/{pid}").json()["items"] if i["host"] == "esxE")["state"] == "done"
    finally:
        db = SessionLocal()
        db.query(VlcmHostState).filter(VlcmHostState.vcenter_key == "rvc").delete()
        db.query(VlcmSourceState).filter(VlcmSourceState.vcenter_key == "rvc").delete()
        db.commit()
        db.close()


def test_overdue_capacity_risk_and_skip_taken(admin, world):
    for h in world:
        h["ramGB"] = 12                                                                   # the VMs no longer fit while a host is out
    pid = _create(admin)
    row = admin.get("/api/rollout").json()["items"][0]
    assert row["progress"]["overdue"] == 0 and row["risk"]["level"] == "crit" and "RAM" in row["risk"]["text"]
    out = admin.post("/api/rollout/preview", json={"scope": "esxi", "params": {**PARAMS, "skipTaken": True}}).json()
    assert out["skippedTaken"] == 4 and out["totals"]["hosts"] == 0 and out["conflicts"] == [] and out["excluded"] == 1
    assert len(out["takenPlans"]) == 1      # the page links the plan that holds the skipped hosts
    db = SessionLocal()
    it = db.query(RolloutItem).filter_by(plan_id=pid, host="esxD").one()
    it.ends_at = NOW - dt.timedelta(hours=1)
    db.commit()
    db.close()
    d = admin.get(f"/api/rollout/{pid}").json()
    assert {i["host"] for i in d["items"] if i["overdue"]} == {"esxD"} and d["progress"]["overdue"] == 1 and d["progress"]["pending"] == 4
