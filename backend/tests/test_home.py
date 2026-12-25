"""Super app SA2: Inbox (inbox), lịch việc, tuỳ chọn người dùng, cảnh báo Discord ở mức 90 %,
danh sách đợt thanh toán, kết quả quy hoạch trên màn hình."""
import datetime as dt
import json

import pytest

from app import inbox, ops_alerts, secrets_box
from app.database import SessionLocal
from app.models import AuditLog, InboxAck, InboxAssignment, OpsAlertState, UserPref
from app.spend.fiscal import today_vn
from app.spend.models import SpendNotifyChannel

from test_spend_opex import _login, _opex, admin, app_, editor  # noqa: F401  (fixtures)

HOSTS = [{"host": f"esx{i}", "cluster": "PRD", "cores": 32, "ramGB": 512} for i in range(2)] + \
        [{"host": "esx9", "cluster": "DEV", "cores": 32, "ramGB": 512}]
# PRD: RAM 940 / 1024 GB = 91.8 % (≥ 90 %: push), CPU 200 / (64 × 2 × 6) = 26 %. DEV: low.
VMS = [{"name": f"vm{i}", "cluster": "PRD", "host": "esx0", "vcpu": 20, "ramGB": 94, "isPoweredOn": True} for i in range(10)] + \
      [{"name": "dev1", "cluster": "DEV", "host": "esx9", "vcpu": 4, "ramGB": 16, "isPoweredOn": True}]


@pytest.fixture(autouse=True)
def _clean(app_, monkeypatch):
    db = SessionLocal()
    for m in (InboxAck, InboxAssignment, UserPref, OpsAlertState):
        db.query(m).delete()
    db.commit()
    db.close()
    inbox.invalidate()
    from app import data_access
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS, []))
    yield
    inbox.invalidate()


def test_capacity_items_and_push_level():
    db = SessionLocal()
    items = inbox.capacity_items(db)
    db.close()
    assert [i["title"] for i in items] == ["Cluster PRD: CPU 26% · RAM 92%"]
    it = items[0]
    assert it["level"] == "warn" and it["push"] and it["page"] == "dashboard"


def test_inbox_roles_acks_and_snooze(app_, admin, editor):
    viewer, nobody = _login(app_, "viewer1"), _login(app_, "nobody1")
    end = today_vn() + dt.timedelta(days=10)
    o = editor.post("/api/spend/opex", json=_opex(endDate=end.isoformat(), startDate=(end - dt.timedelta(days=365)).isoformat())).json()
    editor.post(f"/api/spend/opex/{o['code']}/activate") if o["status"] != "active" else None
    inbox.invalidate()
    r = viewer.get("/api/inbox").json()
    spend = [i for i in r["items"] if i["source"] == "spend"]
    assert spend and spend[0]["title"].startswith(o["code"]) and spend[0]["level"] in ("bad", "crit", "warn")
    assert spend[0]["page"] == "spend-opex" and spend[0]["query"] == f"code={o['code']}"
    assert any(i["source"] == "capacity" for i in r["items"]) and r["sources"]["spend"]["count"] >= 1
    assert r["unavailable"] == []
    assert "role" not in spend[0] and "push" not in spend[0]
    # No spend role: no spend items, no spend source card.
    r2 = nobody.get("/api/inbox").json()
    assert not any(i["source"] == "spend" for i in r2["items"]) and "spend" not in r2["sources"]
    # Done → hidden for this user only; undo brings it back; snooze hides until a date.
    key = spend[0]["key"]
    assert viewer.post("/api/inbox/ack", json={"key": key, "action": "done"}).status_code == 200
    assert key not in [i["key"] for i in viewer.get("/api/inbox").json()["items"]]
    assert key in [i["key"] for i in viewer.get("/api/inbox?show=done").json()["items"]]
    assert key in [i["key"] for i in editor.get("/api/inbox").json()["items"]]
    viewer.post("/api/inbox/ack", json={"key": key, "action": "undo"})
    s = viewer.post("/api/inbox/ack", json={"key": key, "action": "snooze", "days": 3}).json()
    assert s["until"] == (today_vn() + dt.timedelta(days=3)).isoformat()
    assert key not in [i["key"] for i in viewer.get("/api/inbox").json()["items"]]
    assert viewer.post("/api/inbox/ack", json={"key": key, "action": "snooze", "days": 400}).status_code == 400
    assert viewer.post("/api/inbox/ack", json={"key": key, "action": "x"}).status_code == 400
    # Bulk ("Ẩn / xong cả nhóm"): several keys in one call, undone together; at most 200 keys.
    keys = [i["key"] for i in viewer.get("/api/inbox").json()["items"][:3]]
    assert viewer.post("/api/inbox/ack", json={"keys": keys, "action": "done"}).json()["count"] == 3
    assert not set(keys) & {i["key"] for i in viewer.get("/api/inbox").json()["items"]}
    viewer.post("/api/inbox/ack", json={"keys": keys, "action": "undo"})
    assert set(keys) <= {i["key"] for i in viewer.get("/api/inbox").json()["items"]}
    assert viewer.post("/api/inbox/ack", json={"keys": [f"k{i}" for i in range(201)], "action": "done"}).status_code == 400


def test_quote_and_proposal_tasks_follow_roles(app_, editor):
    from test_spend_quotes import _new_request, _quote_file, _upload
    approver = _login(app_, "approver1")
    rq = _new_request(editor, minQuotes=1)
    q = _upload(editor, rq["code"], "Alpha", _quote_file()).json()["quotations"][0]
    inbox.invalidate()
    titles = [i["title"] for i in editor.get("/api/inbox").json()["items"]]
    assert f"{rq['code']} — 1 báo giá chờ kiểm tra" in titles
    assert not any("chờ chọn nhà cung cấp" in t for t in titles)
    editor.post(f"/api/spend/quotes/{rq['code']}/quotations/{q['id']}/verify")
    inbox.invalidate()
    assert not any("chờ chọn" in i["title"] for i in editor.get("/api/inbox").json()["items"])     # editor cannot select
    assert any("chờ chọn nhà cung cấp" in i["title"] for i in approver.get("/api/inbox").json()["items"])


def test_agenda_lists_dated_events(app_, editor):
    viewer = _login(app_, "viewer1")
    end = today_vn() + dt.timedelta(days=45)
    o = editor.post("/api/spend/opex", json=_opex(endDate=end.isoformat(), startDate=(end - dt.timedelta(days=365)).isoformat())).json()
    c = editor.post("/api/spend/contracts", json={"title": "HĐ bảo hành", "opexCode": o["code"]}).json()
    due = today_vn() + dt.timedelta(days=5)
    editor.post(f"/api/spend/contracts/{c['code']}/payments", json={"title": "Đợt 1", "amount": 100_000_000, "dueDate": due.isoformat()})
    a = viewer.get("/api/agenda?days=60").json()
    kinds = [(x["kind"], x["date"], x["tone"]) for x in a["items"]]
    assert ("payment", due.isoformat(), "bad") in kinds and ("opex", end.isoformat(), "warn") in kinds
    # a payment deadline opens that contract and instalment, on the agenda and in the inbox
    pid = viewer.get("/api/spend/payments").json()["items"][0]["id"]
    link = f"code={c['code']}&pay={pid}"
    assert [x["query"] for x in a["items"] if x["kind"] == "payment"] == [link]
    inbox.invalidate()
    assert [i["query"] for i in viewer.get("/api/inbox").json()["items"] if " — đợt 1: " in i["title"]] == [link]
    assert [x["date"] for x in a["items"]] == sorted(x["date"] for x in a["items"])
    assert {i["kind"] for i in _login(app_, "nobody1").get("/api/agenda").json()["items"]} <= {"drill"}   # no spend / license rights; drills follow the backup module
    pays = viewer.get("/api/spend/payments").json()
    assert pays["items"][0]["contractCode"] == c["code"] and pays["openTotal"] == 100_000_000
    assert pays["items"][0]["tone"] == "warn" and pays["items"][0]["docsTotal"] == 5


def test_prefs_are_per_user_and_bounded(app_, editor):
    viewer = _login(app_, "viewer1")
    assert editor.put("/api/me/prefs", json={"theme": "light", "evil": "x"}).json() == {"theme": "light"}
    assert editor.get("/api/me/prefs").json() == {"theme": "light"} and viewer.get("/api/me/prefs").json() == {}
    assert editor.put("/api/me/prefs", json={"ownerScope": "x" * 5000}).status_code == 413
    # Merge, not replace: each screen sends only its own keys; booleans / enums are validated.
    got = editor.put("/api/me/prefs", json={"historyMonths": 6, "historyGroup": "vcenter", "reportAi": True,
                                            "reportArchive": "yes", "agendaDays": 60}).json()
    assert got == {"theme": "light", "historyMonths": 6, "historyGroup": "vcenter", "reportAi": True, "agendaDays": 60}
    assert editor.put("/api/me/prefs", json={"theme": "dark", "historyMonths": 7}).json()["historyMonths"] == 6
    assert editor.get("/api/me/prefs").json()["theme"] == "dark" and viewer.get("/api/me/prefs").json() == {}
    assert editor.put("/api/me/prefs", json={"theme": "system"}).json()["theme"] == "system"
    put = lambda v: editor.put("/api/me/prefs", json={"rackSite": v}).json().get("rackSite")  # noqa: E731
    assert put("12") == "12" and put("none") == "none" and put("") == "" and put("x1") == "" and put("1" * 10) == ""
    scope = lambda v: editor.put("/api/me/prefs", json={"vcenterScope": v}).json().get("vcenterScope")  # noqa: E731
    assert scope("vc1") == "vc1" and scope("<x>") == "vc1" and scope("a" * 65) == "vc1" and scope("all") == "all"


def test_list_filter_pref_shape(editor):
    put = lambda v: editor.put("/api/me/prefs", json={"listFilter": v}).json().get("listFilter")  # noqa: E731
    good = '{"opex": "q=Dell&chip=soon", "capex": "year=2026"}'
    assert json.loads(put(good)) == {"opex": "q=Dell&chip=soon", "capex": "year=2026"}
    assert json.loads(put('{"opex": "q=a", "evil": "q=b", "payments": "<x>", "report": "' + "a" * 301 + '"}')) == {"opex": "q=a"}
    assert put('{"opex": "<script>"}') == "" and put("not json") == "" and put('["opex"]') == ""   # "" clears


def test_recent_spend_pref_shape(editor):
    put = lambda v: editor.put("/api/me/prefs", json={"recentSpend": v}).json().get("recentSpend")  # noqa: E731
    items = [{"type": "opex", "code": f"OPX-2026-{i:04d}", "title": "T" * 200} for i in range(10)]
    got = json.loads(put(json.dumps(items)))
    assert len(got) == 8 and got[0]["code"] == "OPX-2026-0000" and len(got[0]["title"]) == 120
    bad = [{"type": "evil", "code": "OPX-1"}, {"type": "opex", "code": "<x>"}, {"type": "capex", "code": "CPX-2026-0001", "title": "ok"}]
    assert json.loads(put(json.dumps(bad))) == [{"type": "capex", "code": "CPX-2026-0001", "title": "ok"}]
    assert put("not json") == "" and put('{"a": 1}') == ""


def test_recent_entity_and_pinned_pages_pref_shape(editor):
    put = lambda k, v: editor.put("/api/me/prefs", json={k: v}).json().get(k)  # noqa: E731
    rows = [{"type": "vm", "name": f"vm{i}", "vc": "vc1", "kind": "vm", "sub": "10.0.0.1 " + "x" * 90} for i in range(10)]
    got = json.loads(put("recentEntity", json.dumps(rows)))
    assert len(got) == 8 and got[0] == {"type": "vm", "name": "vm0", "vc": "vc1", "id": None, "kind": "vm", "sub": "10.0.0.1 " + "x" * 71}
    odd = [{"type": "evil", "name": "a"}, {"type": "vm"}, {"type": "ci", "name": "C1", "id": "7", "kind": "<b>"}, {"type": "ci", "name": "C2", "id": 7, "kind": "cluster"}, 5]
    assert [(x["name"], x["id"], x["kind"]) for x in json.loads(put("recentEntity", json.dumps(odd)))] == [("C1", None, "ci"), ("C2", 7, "cluster")]
    assert put("recentEntity", "not json") == "" and put("recentEntity", '{"a": 1}') == ""
    pages = ["dashboard", "dashboard", "<x>", 3] + [f"p-{i}" for i in range(20)]
    assert json.loads(put("pinnedPages", json.dumps(pages))) == ["dashboard"] + [f"p-{i}" for i in range(11)]
    assert put("pinnedPages", "[]") == ""
    ok = {"name": "Host lệch", "hash": "#/security?sev=crit&svc=vc-1"}
    bad = [{"name": "x", "hash": "javascript:alert(1)//#/a?b"}, {"name": "x", "hash": "https://evil/#/a?b=1"}, {"name": "", "hash": "#/a?b=1"}, {"name": "x", "hash": '#/a?b="><i>'}, {"name": "x", "hash": "#/home"}]
    assert json.loads(put("savedViews", json.dumps([ok, *bad]))) == [ok]
    assert len(json.loads(put("savedViews", json.dumps([ok] * 12)))) == 8


def test_ops_alerts_sent_once_and_rearmed(monkeypatch):
    monkeypatch.setattr(inbox, "PROVIDERS", [("capacity", inbox.capacity_items, False)])
    db = SessionLocal()
    db.query(SpendNotifyChannel).delete()
    db.add(SpendNotifyChannel(kind="discord", name="ops", enabled=True, ops_alerts=True, created_by="t",
                              webhook_enc=secrets_box.encrypt("https://discord.com/api/webhooks/123456789012345678/abcDEF_-1")))
    db.add(SpendNotifyChannel(kind="discord", name="spend only", enabled=True, ops_alerts=False, created_by="t",
                              webhook_enc=secrets_box.encrypt("https://discord.com/api/webhooks/223456789012345678/zzzDEF_-2")))
    db.commit()
    posts = []
    post = lambda url, payload: posts.append((url, payload))  # noqa: E731
    r = ops_alerts.check_and_notify(db, post=post)
    assert r == {"new": 1, "resolved": 0, "sent": 1, "failed": 0}
    assert posts[0][0].endswith("/123456789012345678/abcDEF_-1") and "Cluster PRD" in posts[0][1]["content"] and posts[0][1]["allowed_mentions"] == {"parse": []}
    assert ops_alerts.check_and_notify(db, post=post)["new"] == 0 and len(posts) == 1          # still active: not resent
    from app import data_access
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS[:3], []))
    r = ops_alerts.check_and_notify(db, post=post)
    assert r["resolved"] == 1 and "Đã hết" in posts[-1][1]["content"]
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None, include_import=True: (HOSTS, VMS, []))
    assert ops_alerts.check_and_notify(db, post=post)["new"] == 1 and len(posts) == 3          # re-armed
    db.query(SpendNotifyChannel).delete()
    db.commit()
    db.close()


def test_planning_result_on_screen(admin):
    r = admin.get("/api/reports/planning?growth=5,10&horizon=24")
    assert r.status_code == 200, r.text
    d = r.json()
    assert all(c["label"] and "vcenterKey" in c for c in d["clusters"])
    assert [c["name"] for c in d["clusters"]] == ["DEV", "PRD"]
    prd = d["clusters"][1]
    assert prd["nodes"] >= 1 and prd["firstNeedLabel"] and prd["hosts"] == 2
    assert len(d["totals"]) == len(d["scenarios"]) and d["recommendations"]["recommendations"] if isinstance(d["recommendations"], dict) else True
    assert admin.get("/api/reports/planning?lead=99").status_code == 422


def test_hardening_inputs_and_retry(app_, admin, editor, monkeypatch):
    from app.routers import home
    r = editor.post("/api/inbox/ack", content=b'{"key": "x", "action": "snooze", "days": Infinity}', headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    assert admin.get("/api/reports/planning?growth=inf").status_code == 400
    assert admin.get("/api/reports/planning?growth=5,600").status_code == 400
    # inbox filters are no longer saved: an older page that still sends them is ignored, not refused
    r = editor.put("/api/me/prefs", json={"agendaDays": 7, "inboxFilter": {"level": "crit", "source": "spend"}, "theme": "x"})
    assert r.status_code == 200 and r.json() == {}
    monkeypatch.setattr(home, "MAX_ACKS", 3)
    for i in range(5):
        assert editor.post("/api/inbox/ack", json={"key": f"k{i}", "action": "done"}).status_code == 200
    db = SessionLocal()
    assert db.query(InboxAck).filter_by(username="editor1").count() == 3
    db.close()
    # A forced refresh right after a computation reuses the cache (no recompute storm).
    calls = []
    monkeypatch.setattr(inbox, "PROVIDERS", [("capacity", lambda db: calls.append(1) or [], False)])
    inbox.invalidate()
    editor.get("/api/inbox?fresh=true")
    editor.get("/api/inbox?fresh=true")
    assert len(calls) == 1


def test_ops_alerts_respect_features_and_retry_failed_sends(app_, admin, monkeypatch):
    monkeypatch.setattr(inbox, "PROVIDERS", [("capacity", inbox.capacity_items, False), ("backup", lambda db: [
        inbox.item("backup", "bad", "bk|x", "Độ phủ 50%", feature="backup", push=True)], False)])
    db = SessionLocal()
    db.query(SpendNotifyChannel).delete()
    db.add(SpendNotifyChannel(kind="discord", name="ops", enabled=True, ops_alerts=True, created_by="t",
                              webhook_enc=secrets_box.encrypt("https://discord.com/api/webhooks/123456789012345678/abcDEF_-1")))
    db.commit()
    from app.spend.notify import NotifyError

    def boom(url, payload):
        raise NotifyError("Discord trả mã HTTP 500.")
    assert ops_alerts.check_and_notify(db, post=boom) == {"new": 2, "resolved": 0, "sent": 0, "failed": 1}
    posts = []
    admin.put("/api/settings/features", json={"features": {"backup": False}})
    r = ops_alerts.check_and_notify(db, post=lambda u, p: posts.append(p))
    assert r["new"] == 1 and "Độ phủ" not in posts[0]["content"]          # retried capacity; backup is switched off
    admin.put("/api/settings/features", json={"features": {"backup": True}})
    long = [{"level": "bad", "title": "x" * 300} for _ in range(20)]
    assert len(ops_alerts.messages(long, [])) >= 4 and all(len(m) <= 1900 for m in ops_alerts.messages(long, []))
    db.query(SpendNotifyChannel).delete()
    db.commit()
    db.close()


def test_inbox_assignee_set_shown_cleared_and_permission_checked(app_, admin, editor):
    items = admin.get("/api/inbox").json()["items"]
    cap = next(i for i in items if i["source"] == "capacity")
    assert cap["assignee"] is None
    names = {u["username"] for u in admin.get("/api/inbox/assignees", params={"key": cap["key"]}).json()}
    assert {"admin", "editor1"} <= names
    # not a user directory: an item key is required and must be visible to the caller
    assert admin.get("/api/inbox/assignees").status_code == 404
    assert editor.get("/api/inbox/assignees", params={"key": "no-such-item"}).status_code == 404
    r = admin.post("/api/inbox/assign", json={"key": cap["key"], "assignee": "editor1"})
    assert r.status_code == 200 and r.json()["assignee"]["username"] == "editor1"
    # shared: the editor sees who handles it, and so does anyone else
    mine = next(i for i in editor.get("/api/inbox").json()["items"] if i["key"] == cap["key"])
    assert mine["assignee"]["username"] == "editor1" and mine["assignee"]["assignedBy"]
    db = SessionLocal()
    assert db.query(AuditLog).filter_by(action="inbox.assign").count() >= 1
    db.close()
    assert admin.post("/api/inbox/assign", json={"key": cap["key"], "assignee": "nobody"}).status_code == 400
    assert admin.post("/api/inbox/assign", json={"key": "no-such-item", "assignee": "editor1"}).status_code == 404
    assert admin.post("/api/inbox/assign", json={"key": cap["key"], "assignee": 5}).status_code == 400
    # An owner-portal account cannot open the inbox: not offered, and an item cannot be parked with it.
    from app.models import User
    from app.security import hash_password
    db = SessionLocal()
    if not db.query(User).filter_by(username="portal.only@corp.example").first():
        db.add(User(username="portal.only@corp.example", password_hash=hash_password("x" * 12), email="portal.only@corp.example",
                    access_scope="owner"))
        db.commit()
    db.close()
    names = {u["username"] for u in admin.get("/api/inbox/assignees", params={"key": cap["key"]}).json()}
    assert "portal.only@corp.example" not in names
    assert admin.post("/api/inbox/assign", json={"key": cap["key"], "assignee": "portal.only@corp.example"}).status_code == 400
    r = editor.post("/api/inbox/assign", json={"key": cap["key"], "assignee": None})
    assert r.status_code == 200 and r.json()["assignee"] is None
    assert next(i for i in admin.get("/api/inbox").json()["items"] if i["key"] == cap["key"])["assignee"] is None


def test_inbox_assign_refuses_people_who_cannot_see_the_item(app_, admin, editor):
    # admin-only items (role 'admin') cannot be given to a non-admin
    from app import inbox as ib
    key = "test|admin-only"
    ib.invalidate()
    import pytest as _pt
    mp = _pt.MonkeyPatch()
    mp.setattr(ib, "PROVIDERS", [("system", lambda db: [ib.item("system", "warn", key, "Chỉ admin", role="admin")], False)])
    try:
        r = admin.post("/api/inbox/assign", json={"key": key, "assignee": "editor1"})
        assert r.status_code == 400 and "không có quyền" in r.json()["detail"]
        assert editor.post("/api/inbox/assign", json={"key": key, "assignee": "admin"}).status_code == 404
    finally:
        mp.undo()
        ib.invalidate()


def test_ops_alerts_skip_while_another_pod_sends(app_, monkeypatch):  # noqa: F811
    """Audit: "Chạy ngay" on another pod during the leader's round sent the same alerts twice."""
    import contextlib
    from app import leader, ops_alerts
    from app.database import SessionLocal

    @contextlib.contextmanager
    def busy(kind, key):
        yield False
    monkeypatch.setattr(leader, "db_source_lock", busy)
    posts = []
    db = SessionLocal()
    try:
        r = ops_alerts.check_and_notify(db, post=lambda u, p: posts.append(p))
    finally:
        db.close()
    assert r == {"new": 0, "resolved": 0, "sent": 0, "failed": 0} and posts == []


def test_backup_critical_finding_is_vuot_nguong_like_the_backup_page(monkeypatch):
    """Inbox and the Backup page show the same level: a "critical" backup finding is VƯỢT NGƯỠNG (crit), not CẢNH BÁO."""
    from types import SimpleNamespace as NS
    from app import inbox
    from app.backup import service
    from app.config import get_settings
    monkeypatch.setattr(get_settings().__class__, "netbackups", lambda self: [NS(key="nbu")])
    monkeypatch.setattr(service, "build_summary", lambda db, server, days: {"kpis": {}, "findings": [
        {"severity": "critical", "area": "Storage", "entity": "pool-a", "title": "Disk pool đầy 97%", "detail": ""},
        {"severity": "warning", "area": "Storage", "entity": "pool-b", "title": "Disk pool 85%", "detail": ""}]})
    got = {i["title"]: i["level"] for i in inbox.backup_items(None)}
    assert [lv for t, lv in got.items() if "97%" in t] == ["crit"] and [lv for t, lv in got.items() if "85%" in t] == ["warn"]


def test_inbox_groups_per_object_sources_for_display_only():
    """Snapshot / alarm / host-sensor items of one level show as one inbox item (events = each object); a lone item and
    other sources stay as they are; _compute keeps every object for the event store."""
    from app import inbox
    snaps = [inbox.item("snapshot", "crit", f"snap|vc|vm{i}", f"VM vm{i}: 1 snapshot, cũ nhất 9 ngày", "x", page="infra-snap",
                        query=f"vm=vm{i}") for i in range(3)]
    lone = inbox.item("alarm", "crit", "alarm|vc|a", "Alarm A — esx01", page="infra-alarm")
    other = inbox.item("backup", "crit", "bk|1", "Job lỗi", page="bk-jobs")
    got = inbox._grouped(snaps + [lone, other])
    titles = sorted(i["title"] for i in got)
    assert titles == sorted(["3 VM có snapshot tồn lâu", "Alarm A — esx01", "Job lỗi"])
    grp = next(i for i in got if i["source"] == "snapshot")
    assert grp["level"] == "crit" and [e["query"] for e in grp["events"]] == ["vm=vm0", "vm=vm1", "vm=vm2"] and grp["page"] == "infra-snap"
    assert grp["objects"] == 3 and all("objects" not in i for i in got if i is not grp)


def test_inbox_marks_items_new_in_the_last_24_hours(app_, admin, monkeypatch):
    """`fresh` = the item (or one object of a grouped item) opened / got worse in the event store within 24 h: page
    verdicts lead with these and call the rest backlog. Internal `members` never reach the API."""
    from app.events.models import OpsEvent
    from app.models import utcnow
    snaps = [inbox.item("snapshot", "crit", f"snap|vc|vm{i}", f"VM vm{i}: snapshot cũ", page="infra-snap") for i in range(2)]
    old = inbox.item("alarm", "crit", "alarm|vc|a", "Alarm A — esx01", page="infra-alarm")
    monkeypatch.setattr(inbox, "collect", lambda db, use_cache=True: (inbox._grouped(snaps + [old]), []))
    with SessionLocal() as db:
        db.add_all([OpsEvent(source="snapshot", event_key="snap|vc|vm1", level="crit", transition="worse", title="x", at=utcnow()),
                    OpsEvent(source="alarm", event_key="alarm|vc|a", level="crit", transition="open", title="x",
                             at=utcnow() - dt.timedelta(days=2))])
        db.commit()
    items = {i["source"]: i for i in admin.get("/api/inbox").json()["items"]}
    assert items["snapshot"]["fresh"] is True and items["snapshot"]["objects"] == 2 and "members" not in items["snapshot"]
    assert items["alarm"]["fresh"] is False


def test_backup_finding_title_names_its_entity_once(monkeypatch):
    from types import SimpleNamespace as NS
    from app.backup import service
    from app.config import get_settings
    monkeypatch.setattr(get_settings().__class__, "netbackups", lambda self: [NS(key="nbu")])
    monkeypatch.setattr(service, "build_summary", lambda db, server, days: {"kpis": {}, "findings": [
        {"severity": "critical", "area": "Lịch", "entity": "WIN-FS", "title": "WIN-FS: 2 đêm backup thiếu / lỗi", "detail": ""},
        {"severity": "warning", "area": "Storage", "entity": "pool-b", "title": "Disk pool 85%", "detail": ""}]})
    assert sorted(i["title"] for i in inbox.backup_items(None)) == ["Disk pool 85% — pool-b", "WIN-FS: 2 đêm backup thiếu / lỗi"]


def test_help_guide_served_to_signed_in_users(app_, admin):  # noqa: F811
    from fastapi.testclient import TestClient
    r = admin.get("/api/help/guide")
    assert r.status_code == 200 and r.json()["markdown"].startswith("# Hướng dẫn sử dụng ICO")
    assert TestClient(app_).get("/api/help/guide").status_code == 401


def test_user_guide_has_a_section_per_menu_entry():
    """The help dialog opens the section titled like the page's menu entry: every entry needs one."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    routes = (root / "frontend" / "js" / "routes.js").read_text(encoding="utf-8")
    labels = re.findall(r"\{ key: '[\w-]+', label: '([^']+)'", routes)
    heads = set(re.findall(r"^## (.+)$", (root / "docs" / "huong-dan-su-dung.md").read_text(encoding="utf-8"), re.M))
    assert len(labels) >= 10 and not [x for x in labels if x not in heads]


def test_inbox_collect_returns_the_cached_grouped_list_on_every_call(app_, admin, monkeypatch):
    """B1: the request that recomputes sees the same grouped + capped list as the ones served from cache, so a `grp|` key
    shown to the user can be assigned; _compute still returns every object (alerts, event store)."""
    snaps = [inbox.item("snapshot", "crit", f"snap|vc|vm{i}", f"VM vm{i}: snapshot cũ", page="infra-snap") for i in range(3)]
    monkeypatch.setattr(inbox, "PROVIDERS", [("snapshot", lambda db: snaps, False)])
    db = SessionLocal()
    try:
        inbox.invalidate()
        first, _ = inbox.collect(db, use_cache=False)
        inbox._cache["at"] = 0.0
        second, _ = inbox.collect(db, use_cache=False)
        assert [i["key"] for i in first] == [i["key"] for i in second] and first[0]["key"].startswith("grp|") and len(first) == 1
        raw, _ = inbox._compute(db, today_vn())
        assert [i["key"] for i in raw] == [f"snap|vc|vm{i}" for i in range(3)]
    finally:
        db.close()
    inbox._cache["at"] = 0.0
    inbox.invalidate()
    r = admin.post("/api/inbox/assign", json={"key": first[0]["key"], "assignee": "admin"})
    assert r.status_code == 200


def test_savepoint_wrappers_roll_back_and_swallow_errors(monkeypatch):
    """B2: a failing comparison / inventory read returns the empty result and leaves the session usable."""
    from sqlalchemy import text
    from app import dc_assets, history
    from app.events import changes
    from app.services import entities

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(history, "get_vm_changes", boom)
    monkeypatch.setattr(entities, "_latest", boom)
    with SessionLocal() as db:
        assert changes._unexplained(db, 7, []) == []
        assert dc_assets._host_names(db) == {}
        assert db.execute(text("select 1")).scalar() == 1


def test_leader_jobs_release_the_transaction_before_network_calls(monkeypatch):
    """B3: no DB transaction is held open while the appliance read / TLS handshakes run."""
    from types import SimpleNamespace
    from app.dr import service as dr
    from app.lifecycle import tls
    from app.vcenter import appliance
    seen = []
    with SessionLocal() as db:
        monkeypatch.setattr(appliance, "read", lambda cfg: seen.append(db.in_transaction()) or {})
        dr.maybe_read_vcsa(db, SimpleNamespace(key="vc-b3", demo=False))
        db.rollback()
    assert seen == [False]
    seen.clear()
    monkeypatch.setattr(tls, "targets", lambda settings, hosts: [])
    real_scan = tls.scan
    monkeypatch.setattr(tls, "scan", lambda db, *a, **k: seen.append(db.in_transaction()) or real_scan(db, *a, **k))
    tls.maybe_scan()
    assert seen == [False]


def test_search_backup_client_hit_carries_the_client_query(app_, admin, monkeypatch):
    """B4: Ctrl + K opens the backup client page filtered to the client."""
    from app.services import entities
    monkeypatch.setattr(entities, "_backup_clients", lambda db: ["web 01.corp"])
    hit = next(h for h in admin.get("/api/search", params={"q": "web"}).json()["items"] if h["type"] == "client")
    assert hit["query"] == "client=web%2001.corp"


def test_inbox_reports_capped_sources_and_expired_snooze(app_, admin, monkeypatch):
    monkeypatch.setattr(inbox, "PROVIDERS", [("capacity", lambda db: [inbox.item("capacity", "warn", f"cap|{i}", f"Cụm {i}")
                                                                      for i in range(5)], False)])
    inbox.invalidate()
    d = admin.get("/api/inbox").json()
    assert (d["total"], d["capped"], len(d["items"])) == (5, [], 5)
    monkeypatch.setattr(inbox, "MAX_PER_SOURCE", 3)
    inbox.invalidate()
    d = admin.get("/api/inbox").json()
    assert (d["total"], d["capped"], len(d["items"])) == (3, ["capacity"], 3)
    key = d["items"][0]["key"]
    assert admin.post("/api/inbox/ack", json={"key": key, "action": "snooze", "days": 7}).status_code == 200
    d = admin.get("/api/inbox").json()      # hiding one of a capped source brings up the next, not a shorter list
    assert key not in {i["key"] for i in d["items"]}
    assert (d["total"], d["capped"], d["hidden"]) == (3, ["capacity"], {"done": 0, "snooze": 1})
    db = SessionLocal()
    db.query(InboxAck).filter_by(item_key=key).update({"until": dt.date.today() - dt.timedelta(days=2)})
    db.commit(); db.close()
    back = next(i for i in admin.get("/api/inbox").json()["items"] if i["key"] == key)
    assert back["ack"] is None      # counted, badged and listed as open again
    inbox.invalidate()


def test_inbox_titles_shared_by_two_vcenters_name_the_vcenter(app_, admin, monkeypatch):
    def ds(vc, name, pct):
        return inbox.item("datastore", "bad", f"ds|{vc}|{name}", f"Datastore {name}: dùng {pct}%", ci={"type": "datastore", "key": f"{vc}:{name}"})
    monkeypatch.setattr(inbox, "PROVIDERS", [("datastore", lambda db: [ds("vcA", "DS1", 94), ds("vcB", "DS1", 91), ds("vcA", "DS2", 94)], False)])
    inbox.invalidate()
    titles = {i["title"] for i in admin.get("/api/inbox").json()["items"]}
    assert titles == {"Datastore DS1: dùng 94% · vcA", "Datastore DS1: dùng 91% · vcB", "Datastore DS2: dùng 94%"}
    inbox.invalidate()


def test_inbox_items_and_group_events_carry_ci_id_only_when_unambiguous(app_, monkeypatch):
    """T-09: `ciId` from the item's ci hint (one lookup per rebuild): key = exact, name + vCenter = exact, name alone = only when
    one CI has it; group events get their own. _compute returns the raw items unchanged."""
    from app.cmdb.models import Ci, vc_key
    with SessionLocal() as db:
        db.add_all([Ci(type="datastore", name="ZqDs", source_kind="vcenter", source_key=vc_key("vcA", "ZqDs"), status="active"),
                    Ci(type="vm", name="zq-vm", source_kind="vcenter", source_key="vcA:zq-vm", status="active", attrs='{"vcenterKey": "vcA"}'),
                    Ci(type="vm", name="zq-dup", source_kind="vcenter", source_key="vcA:zq-dup", status="active", attrs='{"vcenterKey": "vcA"}'),
                    Ci(type="vm", name="zq-dup", source_kind="vcenter", source_key="vcB:zq-dup", status="active", attrs='{"vcenterKey": "vcB"}')])
        db.commit()
        ids = {n: i for n, i in db.query(Ci.source_key, Ci.id)}
    ds = inbox.item("datastore", "crit", "ds|1", "ZqDs đầy", ci={"type": "datastore", "key": vc_key("vcA", "ZqDs")})
    snaps = [inbox.item("snapshot", "crit", f"snap|{n}", f"{n} snapshot", ci={"type": "vm", "name": n, **({"vc": v} if v else {})})
             for n, v in (("zq-vm", "vcA"), ("zq-dup", None), ("zq-dup", "vcB"))]
    monkeypatch.setattr(inbox, "PROVIDERS", [("a", lambda db: [ds] + snaps, False)])
    db = SessionLocal()
    try:
        inbox.invalidate()
        items, _ = inbox.collect(db, use_cache=False)
        got = {i["source"]: i for i in items}
        assert got["datastore"]["ciId"] == ids["vcA:ZqDs"] and "ciId" not in got["snapshot"]          # the group item itself: none
        assert sorted((e.get("ciId") or 0) for e in got["snapshot"]["events"]) == sorted([0, ids["vcA:zq-vm"], ids["vcB:zq-dup"]])   # 0 = the vCenter-less duplicate
        assert all("ci" not in e for e in got["snapshot"]["events"])
        raw, _ = inbox._compute(db, today_vn())
        assert sorted(i["key"] for i in raw) == ["ds|1", "snap|zq-dup", "snap|zq-dup", "snap|zq-vm"] and all("ciId" not in i for i in raw)
    finally:
        db.close()
        with SessionLocal() as d:
            d.query(Ci).filter(Ci.name.in_(["ZqDs", "zq-vm", "zq-dup"])).delete(synchronize_session=False)
            d.commit()
        inbox._cache["at"] = 0.0
        inbox.invalidate()


def test_attach_ci_failure_keeps_the_items(app_, monkeypatch):
    """C-29: a failing CI lookup loses only `ciId`, never the items (nor the alerts that reuse _compute)."""
    ds = inbox.item("datastore", "crit", "ds|9", "ZqX đầy", ci={"type": "datastore", "key": "vcA:ZqX"})
    monkeypatch.setattr(inbox, "PROVIDERS", [("a", lambda db: [ds], False)])

    def boom(*a, **k):
        raise RuntimeError("db down")
    monkeypatch.setattr(inbox, "_resolve_ci", boom)
    db = SessionLocal()
    try:
        inbox.invalidate()
        items, errors = inbox.collect(db, use_cache=False)
        assert [i["key"] for i in items] == ["ds|9"] and "ciId" not in items[0] and errors == []
        raw, _ = inbox._compute(db, today_vn())
        assert [i["key"] for i in raw] == ["ds|9"]
    finally:
        db.close()
        inbox._cache["at"] = 0.0
        inbox.invalidate()


def test_open_incident_badge_counts_by_level(admin):
    from app.events.models import OpsIncident
    from app.models import utcnow
    db = SessionLocal()
    before = admin.get("/api/inbox").json()
    rows = [OpsIncident(group_key=f"lz1-{i}", source="capacity", title="t", peak_level=lv, status=st, opened_at=utcnow())
            for i, (lv, st) in enumerate((("crit", "open"), ("crit", "open"), ("bad", "open"), ("warn", "open"), ("crit", "acked")))]
    db.add_all(rows)
    db.commit()
    got = admin.get("/api/inbox").json()
    for r in rows:
        db.delete(r)
    db.commit()
    db.close()
    assert got["incidents"]["count"] - before["incidents"]["count"] == 4 and got["incidents"]["worst"] == "crit"
    assert [got["incidents"][k] - before["incidents"][k] for k in ("crit", "bad")] == [2, 1]


def test_open_incidents_behind_put_away_items_are_reported(app_):
    from app.events.models import OpsEventOpen, OpsIncident
    viewer = _login(app_, "viewer1")
    it = next(i for i in viewer.get("/api/inbox").json()["items"] if i["source"] == "capacity")
    db = SessionLocal()
    inc = OpsIncident(group_key="k", source="capacity", title="t", status="open", peak_level="crit", event_count=1)
    db.add(inc)
    db.flush()
    db.add(OpsEventOpen(source="capacity", event_key=it["alertKey"], incident_id=inc.id, level="crit", title="t"))
    db.commit()
    try:
        assert viewer.get("/api/inbox").json()["hiddenIncidents"] == {"count": 0, "worst": None}
        viewer.post("/api/inbox/ack", json={"key": it["key"], "action": "done"})
        # the item's current level (warn), not the incident's peak
        assert viewer.get("/api/inbox").json()["hiddenIncidents"] == {"count": 1, "worst": "warn"}
        inc.status = "resolved"
        db.commit()
        assert viewer.get("/api/inbox").json()["hiddenIncidents"]["count"] == 0
    finally:
        db.query(OpsEventOpen).filter_by(incident_id=inc.id).delete()
        db.delete(inc)
        db.commit()
        db.close()


def test_backup_finding_key_survives_a_changed_count(monkeypatch):
    """The key holds the assignee and the snooze: "23 job lỗi" becoming "18 job lỗi" at the next sync is the same work."""
    from types import SimpleNamespace as NS
    from app.backup import service
    from app.config import get_settings
    monkeypatch.setattr(get_settings().__class__, "netbackups", lambda self: [NS(key="nbu")])

    def items(cause, clients, job, hours=5):
        monkeypatch.setattr(service, "build_summary", lambda db, server, days: {"kpis": {}, "findings": [
            {"severity": "critical", "area": "Nguyên nhân lỗi", "entity": "Snapshot", "title": f"{cause} job lỗi do Snapshot", "detail": ""},
            {"severity": "warning", "area": "Client", "entity": f"{clients} client", "title": f"{clients} client quá RPO mục tiêu", "detail": ""},
            {"severity": "warning", "area": "Job", "entity": "vm-01", "title": f"Job {job} kẹt ({hours} giờ)", "detail": ""}]})
        return [(i["key"], i["alertKey"]) for i in inbox.backup_items(None)]
    a, b = items(23, 4, 100), items(18, 12, 101)
    assert a[:2] == b[:2] and a[2] != b[2] and len({k for k, _ in a}) == 3
    assert items(23, 4, 100, hours=6) == a
