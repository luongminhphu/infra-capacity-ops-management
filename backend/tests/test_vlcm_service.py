"""R5-2: vLCM store / rows / maybe_read / note (SQLite; the network read is the monkeypatched boundary)."""
import datetime as dt

import pytest

from app.config import VCenterConfig
from app.database import SessionLocal
from app.vcenter import vlcm
from app.vlcm import service
from app.vlcm.models import VlcmHostState, VlcmSourceState
from test_spend_opex import app_  # noqa: F401  (fixture: schema)

NOW = dt.datetime(2026, 12, 15, 8, 0)


def _h(name, status="NON_COMPLIANT", **kw):
    return {"host": name, "status": status, "impact": None, "baseStatus": None, "baseCur": "8.0.3-0.0.1",
            "baseTgt": "8.0.3-0.0.2", "scanTime": "2026-12-14T08:00:00Z", "compBad": 0, **kw}


def _c(moid, result="ok", *hosts):
    return {"moid": moid, "name": f"cl-{moid}", "result": result, "hosts": list(hosts)}


def _data(*clusters, status="ok"):
    return {"status": status, "error": None, "clusters": list(clusters), "skipped": 0}


@pytest.fixture()
def db(app_, monkeypatch):  # noqa: F811
    s = SessionLocal()
    for m in (VlcmHostState, VlcmSourceState):
        s.query(m).delete()
    s.commit()
    yield s
    for m in (VlcmHostState, VlcmSourceState):
        s.query(m).delete()
    s.commit()


def _hosts(db, vc="v1"):
    return sorted(h for (h,) in db.query(VlcmHostState.host).filter(VlcmHostState.vcenter_key == vc))


def test_store_host_moved_from_unread_cluster(db):
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a")), _c("domain-c2", "ok")), NOW)
    service.store(db, "v1", _data(_c("domain-c1", "cut"), _c("domain-c2", "ok", _h("a", "COMPLIANT"))), NOW)   # a moved c1 → c2
    r = service.rows(db, ["v1"], NOW)[("v1", "a")]
    assert r["cluster"] == "cl-domain-c2" and r["status"] == "COMPLIANT" and _hosts(db) == ["a"]


def test_store_replaces_per_cluster(db):
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a"), _h("b")), _c("domain-c2", "ok", _h("c"))), NOW)
    assert _hosts(db) == ["a", "b", "c"]
    r = service.rows(db, ["v1"], NOW)[("v1", "a")]
    assert r["baseTgt"] == "8.0.3-0.0.2" and r["scanTime"] == dt.datetime(2026, 12, 14, 8, 0) and r["cluster"] == "cl-domain-c1"
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a")), _c("domain-c2", "noResult")), NOW)   # c1 shrinks, c2 has no result
    assert _hosts(db) == ["a"]
    service.store(db, "v1", _data(_c("domain-c1", "denied"), _c("domain-c3", "ok", _h("d"))), NOW)    # denied keeps; c2 gone already
    assert _hosts(db) == ["a", "d"]
    service.store(db, "v1", _data(_c("domain-c3", "cut")), NOW)   # c1 vanished from the list → removed, cut keeps c3
    assert _hosts(db) == ["d"]
    service.store(db, "v1", _data(status="noPermission"), NOW)
    assert _hosts(db) == ["d"]
    service.store(db, "v1", _data(_c("domain-c3", "ok", _h("x"), _h("x", "COMPLIANT"))), NOW)   # duplicate name: first wins
    assert _hosts(db) == ["x"] and service.rows(db, ["v1"], NOW)[("v1", "x")]["status"] == "NON_COMPLIANT"
    s = db.query(VlcmSourceState).one()
    assert (s.clusters, s.read_at) == (1, NOW)


def test_state_counts(db):
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a", "INCOMPATIBLE")), _c("domain-c2", "noResult"), _c("domain-c3", "denied"),
                                  _c("domain-c4", "error"), _c("domain-c5", "cut")), NOW)
    s = db.query(VlcmSourceState).one()
    assert (s.clusters, s.no_result, s.denied, s.failed, s.cut, s.incompatible) == (5, 1, 1, 1, 1, 1)


def test_rows_drop_old_by_row(db):
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("old"))), NOW - dt.timedelta(hours=49))
    service.store(db, "v1", _data(_c("domain-c2", "ok", _h("new")), _c("domain-c1", "denied")), NOW)
    assert set(service.rows(db, None, NOW)) == {("v1", "new")}
    assert service.rows(db, ["v9"], NOW) == {}


def test_maybe_read_cadence_and_prefer(db, monkeypatch):
    seen = []
    monkeypatch.setattr(vlcm, "read", lambda cfg, prefer=(), budget=60.0: seen.append(list(prefer)) or _data(
        _c("domain-c1", "ok", _h("a")), _c("domain-c2", "ok", _h("b"))))
    cfg = VCenterConfig("v1", "V1", "h", 443, "u", "p", False)
    assert service.maybe_read(db, cfg, NOW) is True and seen == [[]]
    assert service.maybe_read(db, cfg, NOW + dt.timedelta(hours=5)) is False
    db.query(VlcmHostState).filter(VlcmHostState.host == "b").update({"captured_at": NOW - dt.timedelta(hours=9)})
    db.commit()
    assert service.maybe_read(db, cfg, NOW + dt.timedelta(hours=6)) is True
    assert seen[1] == ["domain-c2", "domain-c1"]


def test_note(db):
    assert service.note(db, None) is None
    service.store(db, "v1", _data(status="noPermission"), NOW)
    assert "chưa có quyền Image Privileges" in service.note(db, ["v1"])
    assert service.note(db, ["v2"]) is None
    service.store(db, "v1", _data(_c("domain-c1", "noResult"), _c("domain-c2", "ok", _h("a", "INCOMPATIBLE"))), NOW)
    n = service.note(db, None)
    assert "1 cluster chưa có kết quả" in n and "1 host không áp được image" in n
    service.store(db, "v1", _data(), NOW)
    assert "danh sách cluster rỗng" in service.note(db, None)
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a", "COMPLIANT"))), NOW)
    assert service.note(db, None) is None


def test_demo(db):
    ok = service.maybe_read(db, VCenterConfig("demo1", "D1", "h", 443, "u", "p", False, demo=True), NOW)
    assert ok
    st = db.query(VlcmSourceState).one()
    assert st.status == "ok" and st.clusters >= 2 and st.no_result == 1 and st.incompatible == 1
    rows = service.rows(db, ["demo1"], NOW)
    assert any(r["baseTgt"] != r["baseCur"] for r in rows.values()) and any(r["hspTgt"] for r in rows.values())
    service.maybe_read(db, VCenterConfig("demo2", "D2", "h", 443, "u", "p", False, demo=True), NOW)
    s2 = db.query(VlcmSourceState).filter(VlcmSourceState.vcenter_key == "demo2").one()
    assert s2.status == "noPermission" and not any(k[0] == "demo2" for k in service.rows(db, None, NOW))


def test_store_empty_list_keeps_rows_and_cuts_long_strings(db):
    service.store(db, "v1", _data(_c("domain-c1", "ok", _h("a", "NON_COMPLIANT" + "X" * 20, commit="c" * 100))), NOW)
    r = service.rows(db, ["v1"], NOW)[("v1", "a")]
    assert len(r["status"]) == 16 and len(r["commit"]) == 64
    service.store(db, "v1", _data(), NOW)                          # no cluster listed: keep, rows age out after KEEP
    assert _hosts(db) == ["a"]


def test_note_counts_stale_hosts(db):
    assert service.note(db, None, 2) == "vLCM — 2 host có kết quả kiểm tra cũ hơn build hiện tại, không đưa vào kế hoạch — chạy lại Check compliance"
