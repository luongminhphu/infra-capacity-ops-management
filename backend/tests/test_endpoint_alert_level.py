"""Sophos alert level: a blocked high alert is THEO DÕI unless the endpoint repeats; same level on page, inbox, PDF, Excel."""
import datetime as dt
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.endpoint import service
from app.endpoint.models import EpAlert

NOW = dt.datetime(2026, 12, 1, 6, 0)


def a(sev, typ="", desc=""):
    return NS(severity=sev, type=typ, description=desc)


def test_is_blocked():
    assert service.is_blocked(a("high", "Event::Endpoint::Threat::CleanedUp"))
    assert service.is_blocked(a("high", "x", "Mã độc Đã chặn"))
    assert service.is_blocked(a("high", "Event::Quarantine"))
    assert not service.is_blocked(a("high", "Event::Endpoint::Threat::Detected", "chưa xử lý được"))


def test_alert_level_cases():
    assert service.alert_level(a("high", "Threat::Detected"), 1) == "crit"
    assert service.alert_level(a("high", "Threat::CleanedUp"), 1) == "warn"
    assert service.alert_level(a("high", "Threat::CleanedUp"), 2) == "crit"
    assert service.alert_level(a("medium", "Detected"), 1) == "bad"
    assert service.alert_level(a("medium", "", "blocked"), 1) == "warn"
    assert service.alert_level(a("low", "Detected"), 1) == "warn"


def _alert(i, sev, typ, ep="e1", hours=1):
    return EpAlert(source_key="s", alert_id=f"a{i}", raised_at=NOW - dt.timedelta(hours=hours), severity=sev, type=typ,
                   description="d", endpoint_id=ep, hostname=ep, captured_at=NOW)


def test_high_repeats_counts_only_high_in_window():
    rows = [_alert(1, "high", "x"), _alert(2, "high", "x"), _alert(3, "medium", "x"), _alert(4, "high", "x", hours=24 * 8), _alert(5, "high", "x", ep="e2")]
    assert service.high_repeats(rows, NOW) == {"e1": 2, "e2": 1}


@pytest.fixture()
def db(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'a.db'}")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng)()


def test_inbox_all_blocked_is_warn(monkeypatch, db):
    monkeypatch.setattr(service, "get_settings", lambda: NS(endpoint=lambda: [NS(key="s")]))
    db.add_all([_alert(1, "high", "Threat::CleanedUp", ep="e1"), _alert(2, "high", "Threat::Detected", ep="e2")])
    db.commit()
    items = {i["title"].split(":")[0]: i for i in service.inbox_items(db, NOW)}
    assert items["e1"]["level"] == "warn" and items["e2"]["level"] == "crit"
