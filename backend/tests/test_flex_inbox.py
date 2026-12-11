"""N0b-1c: Flex Appliance in the inbox (per-node item, capacity item), event store, feature hiding, token expiry."""
import base64
import datetime as dt
import json

import pytest

from app import inbox
from app.database import SessionLocal
from app.events import service as ev
from app.events.models import OpsEvent, OpsEventOpen, OpsIncident
from app.flex import FlexConfig, collector
from app.flex.models import FlexComponent, FlexNode, FlexSourceState
from app.models import DataSource
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)

KEY = "flex-i"


@pytest.fixture()
def db(app_, admin):
    from app import sources
    s = SessionLocal()
    for m in (FlexComponent, FlexNode, FlexSourceState, OpsEvent, OpsEventOpen, OpsIncident):
        s.query(m).delete()
    s.query(DataSource).filter(DataSource.kind == "flex").delete()
    s.commit()
    assert admin.post("/api/admin/sources", json={"kind": "flex", "key": KEY, "name": "Flex test", "demo": True}).status_code == 200
    sources.invalidate_cache()
    yield s
    s.query(DataSource).filter(DataSource.kind == "flex").delete()
    for m in (FlexComponent, FlexNode, FlexSourceState, OpsEvent, OpsEventOpen, OpsIncident):
        s.query(m).delete()
    s.commit()
    sources.invalidate_cache()
    s.close()


def _sync(db):
    collector.sync(db, FlexConfig(key=KEY, name="Flex test", host="", demo=True))


def _items(db):
    return inbox.flex_items(db)


def _set_storage(db, cap, alloc, avail):
    st = db.get(FlexSourceState, KEY)
    st.storage_json = json.dumps({"capacity": cap, "allocated": alloc, "available": avail})
    db.commit()


def _node_items(db):
    return [i for i in _items(db) if i["alertKey"].startswith("flex|")]


def _cap_items(db):
    return [i for i in _items(db) if i["alertKey"].startswith("flexcap|")]


def test_demo_node_is_crit_with_part_events(db):
    _sync(db)
    its = _node_items(db)
    assert len(its) == 1 and its[0]["level"] == "crit" and its[0]["feature"] == "backup"
    assert its[0]["alertKey"] == f"flex|{KEY}|flex-demo-n1" and its[0]["title"] == "Flex flex-demo-n1: linh kiện hỏng"
    titles = {e["title"] for e in its[0]["events"]}
    assert titles == {"Power Power Supply 2", "Disk Disk 7"}
    assert _cap_items(db) == []                                   # demo: 62 % allocated


def test_hardware_gathering_error_old_is_crit_without_support_hint(db):
    _sync(db)
    db.query(FlexComponent).delete()
    n = db.query(FlexNode).one()
    n.hw_error_code, n.hw_last_failed = "V-476-0-30002", dt.datetime.utcnow() - dt.timedelta(days=226)
    db.commit()
    its = _node_items(db)
    assert len(its) == 1 and its[0]["level"] == "crit"
    assert "V-476-0-30002" in its[0]["detail"] and "support" not in its[0]["detail"].lower()
    n.hw_last_failed = dt.datetime.utcnow() - dt.timedelta(days=2)
    db.commit()
    assert _node_items(db)[0]["level"] == "bad"


def test_stale_hardware_data_is_warn(db):
    _sync(db)
    db.query(FlexComponent).delete()
    n = db.query(FlexNode).one()
    n.last_cached = n.polled_at - dt.timedelta(hours=3)
    db.commit()
    its = _node_items(db)
    assert len(its) == 1 and its[0]["level"] == "warn" and "cũ" in its[0]["title"]
    n.last_cached = n.polled_at - dt.timedelta(hours=1)
    db.commit()
    assert _node_items(db) == []


def test_capacity_levels(db):
    _sync(db)
    _set_storage(db, 82003982381219, 82521411645939, -517429264720)
    c = _cap_items(db)
    assert len(c) == 1 and c[0]["level"] == "crit" and "100,6 %" in c[0]["detail"] and "−517,4 GB" in c[0]["detail"]
    for alloc, level in ((85, "warn"), (91, "bad"), (70, None)):
        _set_storage(db, 100 * 10 ** 12, alloc * 10 ** 12, (100 - alloc) * 10 ** 12)
        got = _cap_items(db)
        assert [i["level"] for i in got] == ([level] if level else [])


def test_events_recorded_and_hidden_without_backup_feature(db):
    _sync(db)
    cur = ev.current_from_items(db, inbox.flex_items(db))
    ev.record_transitions(db, cur)
    inc = db.query(OpsIncident).filter(OpsIncident.source == "flex").all()
    assert len(inc) == 1 and db.query(OpsEvent).filter(OpsEvent.source == "flex").count() == 1
    assert "flex" in ev.SOURCES and ev.SOURCE_FEATURE["flex"] == "backup"


def test_hidden_when_backup_feature_off(db, monkeypatch):
    monkeypatch.setattr("app.features.is_on", lambda f, feat: feat != "backup")
    assert {"flex", "backup"} <= ev._hidden_sources(db)


def _jwt(exp):
    seg = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    return f"x.{seg}.y"


def test_token_expiry_fills_credential_expires_once(db):
    from app.flex.client import token_expires_at
    exp = int(dt.datetime(2027, 3, 1, 12, tzinfo=dt.timezone.utc).timestamp())
    assert token_expires_at(_jwt(exp)) == dt.datetime(2027, 3, 1, 12)
    row = db.query(DataSource).filter_by(kind="flex", key=KEY).one()
    data = {"nodes": [], "storage": None, "instances": [], "note": None, "tokenExpiresAt": dt.datetime(2027, 3, 1, 12)}
    cfg = FlexConfig(key=KEY, name="n", host="")
    collector.store(db, cfg, data, dt.datetime.utcnow())
    db.commit()
    db.refresh(row)
    assert row.credential_expires == dt.date(2027, 3, 1)
    data["tokenExpiresAt"] = dt.datetime(2027, 6, 1)
    collector.store(db, cfg, data, dt.datetime.utcnow())
    db.commit()
    db.refresh(row)
    assert row.credential_expires == dt.date(2027, 3, 1)
    row.credential_expires = dt.date(2028, 1, 1)
    db.commit()
    collector.store(db, cfg, data, dt.datetime.utcnow())
    db.commit()
    db.refresh(row)
    assert row.credential_expires == dt.date(2028, 1, 1)
