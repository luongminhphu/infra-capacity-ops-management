"""Cửa sổ bảo trì + SLA theo hệ thống (events/sla.py): interval maths with numbers, SLA of a system from its VƯỢT NGƯỠNG
incidents minus maintenance, alerts held during a window (no new alert, no false "Đã hết"), API rights."""
import datetime as dt

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cmdb.models import Ci, CiLink
from app.database import Base
from app.events import sla
from app.events.models import MaintWindow, OpsIncident
from app.owners.models import System, SystemMember
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

H = dt.timedelta(hours=1)
M0 = dt.datetime(2026, 10, 31, 17, 0)          # 01/11/2026 00:00 Vietnam = 31/10 17:00 UTC
M1 = dt.datetime(2026, 11, 30, 17, 0)


def test_interval_maths():
    assert sla.merge([(M0, M0 + 2 * H), (M0 + H, M0 + 3 * H), (M0 + 5 * H, M0 + 6 * H)]) == [(M0, M0 + 3 * H), (M0 + 5 * H, M0 + 6 * H)]
    assert sla.subtract([(M0, M0 + 4 * H)], [(M0 + H, M0 + 2 * H)]) == [(M0, M0 + H), (M0 + 2 * H, M0 + 4 * H)]
    # 30-day month = 43 200 minutes; 4 h down, 1 h of it in maintenance → 180 min → 99,583 %
    pct, minutes = sla.availability([(M0 + 10 * H, M0 + 14 * H)], [(M0 + 13 * H, M0 + 15 * H)], M0, M1)
    assert (pct, minutes) == (99.583, 180.0)
    # an incident started before the month counts only inside it
    assert sla.availability([(M0 - 5 * H, M0 + H)], [], M0, M1) == (99.861, 60.0)


def test_month_range():
    label, start, end = sla.month_range("2026-10", today=dt.date(2026, 12, 5))
    assert (label, start, end) == ("10/2026", dt.datetime(2026, 9, 30, 17, 0), M0)
    _l, _s, end_now = sla.month_range(None)
    assert end_now <= dt.datetime.utcnow()                                  # the current month stops at now
    with pytest.raises(Exception):
        sla.month_range("2026-13")


def test_data_days_counts_recorded_vietnam_days():
    end = M0 + dt.timedelta(days=25)                                        # 01/11 .. 25/11 Vietnam
    assert sla.data_days(dt.datetime(2026, 11, 24, 5), M0, end) == (2, 25)
    assert sla.data_days(dt.datetime(2026, 9, 1), M0, end) == (25, 25)
    assert sla.data_days(None, M0, end) == (0, 25)


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'sla.db'}")
    Base.metadata.create_all(eng)
    s = sessionmaker(bind=eng)()
    yield s
    s.close()
    eng.dispose()


def _ci(db, typ, name):
    c = Ci(type=typ, name=name, source_kind="vcenter", source_key=name, attrs="{}", first_seen=M0, last_seen=M0, status="active")
    db.add(c)
    db.flush()
    return c.id


def test_sla_report_of_a_system(db, monkeypatch):
    monkeypatch.setattr(sla, "month_range", lambda month: ("11/2026", M0, M1))
    s1 = System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod", status="active")
    s2 = System(code="SYS-0002", name="Web", name_norm="web", criticality=3, env="prod", status="active")
    db.add_all([s1, s2])
    db.flush()
    vm, host, srv, vm2 = _ci(db, "vm", "core-01"), _ci(db, "hypervisor_host", "esx01"), _ci(db, "physical_server", "7FHKZ53"), _ci(db, "vm", "web-01")
    db.add_all([SystemMember(ci_id=vm, system_id=s1.id, source="manual"), SystemMember(ci_id=vm2, system_id=s2.id, source="manual"),
                CiLink(from_ci=vm, to_ci=host, relation="hosted_on", source="vcenter", confidence="strong", attrs="{}"),
                CiLink(from_ci=host, to_ci=srv, relation="runs_on", source="vcenter", confidence="strong", attrs="{}"),
                # server down 4 h (crit) — Core runs on it; a bad (not crit) incident on the VM does not count
                OpsIncident(ci_id=srv, root_ci_id=srv, group_key="a", source="hardware", title="PSU", status="resolved", peak_level="crit",
                            opened_at=M0 + 10 * H, resolved_at=M0 + 14 * H, event_count=1),
                OpsIncident(ci_id=vm, root_ci_id=vm, group_key="b", source="capacity", title="RAM", status="resolved", peak_level="bad",
                            opened_at=M0 + 20 * H, resolved_at=M0 + 30 * H, event_count=1),
                # nobody's object: counted beside the SLA, not in it
                OpsIncident(ci_id=None, root_ci_id=None, group_key="c", source="backup", title="NBU", status="open", peak_level="crit",
                            opened_at=M0 + 40 * H, event_count=1),
                MaintWindow(title="FW", scope="ci", scope_id=srv, starts_at=M0 + 13 * H, ends_at=M0 + 15 * H)])
    db.commit()
    r = {x["code"]: x for x in sla.report(db)["items"]}
    assert (r["SYS-0001"]["availability"], r["SYS-0001"]["downtimeMinutes"], r["SYS-0001"]["target"]) == (99.583, 180.0, 99.9)
    assert r["SYS-0001"]["level"] == "warn" and r["SYS-0001"]["maintenanceMinutes"] == 120.0
    assert len(r["SYS-0001"]["incidentIds"]) == 1 and r["SYS-0002"]["incidentIds"] == []
    assert (r["SYS-0002"]["availability"], r["SYS-0002"]["level"]) == (100.0, "ok")
    assert sla.report(db)["summary"]["outside"] == 1 and sla.report(db, system_ids=[s1.id])["summary"]["outside"] is None


def test_alerts_are_held_during_maintenance(db):
    vm = _ci(db, "vm", "core-01")
    db.add(MaintWindow(title="now", scope="ci", scope_id=vm, starts_at=dt.datetime.utcnow() - H, ends_at=dt.datetime.utcnow() + H))
    db.commit()
    items = [{"key": "a", "alertKey": "a", "ci": {"type": "vm", "key": "core-01"}}, {"key": "b", "alertKey": "b", "ci": None}]
    assert sla.muted_alert_keys(db, items) == {"a"}
    db.add(MaintWindow(title="all", scope="all", starts_at=dt.datetime.utcnow() - H, ends_at=dt.datetime.utcnow() + H))
    db.commit()
    assert sla.muted_alert_keys(db, items) == {"a", "b"}


def test_ops_alerts_hold_state_inside_window(app_, monkeypatch):
    """An active alert under maintenance is neither re-sent nor resolved; outside it resolves as usual."""
    from app import ops_alerts
    from app.database import SessionLocal
    from app.models import OpsAlertState
    with SessionLocal() as d:
        d.query(OpsAlertState).delete()
        d.add(OpsAlertState(key="held", source="capacity", title="x", active=True, first_at=dt.datetime.utcnow(), sent_channels=""))
        d.commit()
        monkeypatch.setattr("app.events.sla.muted_alert_keys", lambda _db, _items, now=None: {"held"})
        ops_alerts._check_and_notify(d, post=lambda *a, **k: None, computed=([], []))
        assert d.query(OpsAlertState).filter_by(key="held").one().active is True
        monkeypatch.setattr("app.events.sla.muted_alert_keys", lambda _db, _items, now=None: set())
        ops_alerts._check_and_notify(d, post=lambda *a, **k: None, computed=([], []))
        assert d.query(OpsAlertState).filter_by(key="held").one().active is False
        d.query(OpsAlertState).delete()
        d.commit()


def test_maintenance_api_rights_and_validation(app_, admin):
    now = dt.datetime.utcnow()
    body = {"title": "Nâng firmware", "scope": "all", "startsAt": (now + H).isoformat() + "Z", "endsAt": (now + 3 * H).isoformat() + "Z"}
    assert _login(app_, "viewer1").post("/api/maintenance", json=body).status_code == 403
    assert admin.post("/api/maintenance", json={**body, "endsAt": body["startsAt"]}).status_code == 422
    assert admin.post("/api/maintenance", json={**body, "endsAt": (now + 15 * 24 * H).isoformat() + "Z"}).status_code == 422
    assert admin.post("/api/maintenance", json={**body, "scope": "system", "scopeId": 999999}).status_code == 422
    wid = admin.post("/api/maintenance", json=body).json()["id"]
    items = _login(app_, "viewer1").get("/api/maintenance").json()["items"]
    assert any(w["id"] == wid and w["state"] == "planned" for w in items)
    assert admin.get("/api/sla").status_code == 200 and admin.get("/api/sla?month=2026-13").status_code == 422
    assert admin.delete(f"/api/maintenance/{wid}").json() == {"ok": True}


def test_a_month_before_the_first_record_is_not_reported_as_met(db):
    """No event recorded yet for a past month = "chưa có dữ liệu", never 100 % / AN TOÀN; the running month still counts."""
    now = dt.datetime.utcnow()
    db.add(System(code="SYS-0001", name="Core", name_norm="core", criticality=1, env="prod", status="active"))
    db.commit()
    old = sla.report(db, "2020-01")
    assert old["noData"] and old["items"] == [] and old["summary"]["systems"] == 0
    assert not sla.report(db)["noData"] and sla.report(db)["items"][0]["availability"] == 100
    cur = f"{sla.to_vn_date(now):%Y-%m}"
    assert sla.on_target_by_month(db, ["2020-01", cur]) == [None, 100.0]
    db.add(OpsIncident(group_key="a", source="backup", title="x", status="resolved", peak_level="bad",
                       opened_at=dt.datetime(2020, 1, 10, 3), resolved_at=dt.datetime(2020, 1, 11), event_count=1))
    db.commit()
    part = sla.report(db, "2020-01")
    assert not part["noData"] and part["recordedFrom"] .startswith("2020-01-10T03:00:00") and len(part["items"]) == 1
    assert sla.report(db, "2020-02")["recordedFrom"] is None and sla.report(db, "2019-12")["noData"]
