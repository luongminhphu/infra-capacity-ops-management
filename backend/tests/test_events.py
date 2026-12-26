"""ICO v2 G5: event store transitions, incident lifecycle, failed source kept open, flapping, MTTA / MTTR, API."""
import datetime as dt
import json

import pytest

from app.cmdb.models import Ci
from app.database import SessionLocal
from app.events import service as ev
from app.events.models import OpsEvent, OpsEventOpen, OpsIncident
from app.models import AuditLog
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 11, 2, 1, 0)


def _wipe(db):
    for m in (OpsEvent, OpsEventOpen, OpsIncident):
        db.query(m).delete()
    db.query(Ci).filter(Ci.source_key.like("g5vc:%")).delete(synchronize_session=False)
    db.commit()


@pytest.fixture()
def db(app_):
    s = SessionLocal()
    _wipe(s)
    yield s
    _wipe(s)
    s.close()


def _ci(db, name="esx-g5", typ="hypervisor_host", key="g5vc:esx-g5"):
    c = Ci(type=typ, source_kind="vcenter", source_key=key, name=name, status="active", attrs='{"vcenterKey": "g5vc"}')
    db.add(c)
    db.commit()
    return c.id


def _round(db, level, ci_id=None, minutes=0, source="health", key="hh|vc1|esx-g5", unknown=()):
    cur = {source: ({key: (level, ci_id, "Host esx-g5: phần cứng", "PSU 1")} if level != "ok" else {})}
    return ev.record_transitions(db, cur, unknown, now=T0 + dt.timedelta(minutes=minutes))


def test_ok_bad_crit_bad_ok_gives_four_events_and_one_resolved_incident(db):
    cid = _ci(db)
    for i, lv in enumerate(("ok", "bad", "crit", "bad", "ok")):
        _round(db, lv, cid, minutes=10 * i)
    assert [e.transition for e in db.query(OpsEvent).order_by(OpsEvent.id)] == ["open", "worse", "better", "clear"]
    incs = db.query(OpsIncident).all()
    assert len(incs) == 1
    i = incs[0]
    assert (i.status, i.resolved_by, i.peak_level, i.ci_id, i.event_count) == ("resolved", "system", "crit", cid, 1)
    assert i.resolved_at - i.opened_at == dt.timedelta(minutes=30)
    assert db.query(OpsEventOpen).count() == 0


def test_same_round_twice_writes_nothing_new(db):
    _round(db, "bad")
    _round(db, "bad", minutes=5)
    assert db.query(OpsEvent).count() == 1


def test_events_of_one_ci_join_one_incident(db):
    cid = _ci(db)
    _round(db, "bad", cid)
    _round(db, "crit", cid, source="alarm", key="alarm|vc1|a1")
    _round(db, "bad", cid, minutes=1)               # health still open (alarm source untouched: not in this round)
    assert db.query(OpsIncident).count() == 1
    assert db.query(OpsIncident).one().event_count == 2
    assert db.query(OpsIncident).one().peak_level == "crit"


def test_failed_source_keeps_its_events_open(db):
    _round(db, "bad")
    _round(db, "ok", minutes=5, unknown=("health",))
    assert db.query(OpsEventOpen).count() == 1
    assert db.query(OpsIncident).one().status == "open"
    assert [e.transition for e in db.query(OpsEvent)] == ["open"]


def test_flapping_after_four_opens_in_six_hours_alerts_once(db, monkeypatch):
    for i in range(4):
        _round(db, "bad", minutes=60 * i)
        _round(db, "ok", minutes=60 * i + 30)
    flapping = db.query(OpsIncident).filter(OpsIncident.flapping.is_(True)).all()
    assert len(flapping) == 1 and db.query(OpsIncident).count() == 4
    from app import ops_alerts, secrets_box
    from types import SimpleNamespace as NS
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: [NS(id=1, kind="discord", ops_min_level=None, webhook_enc=secrets_box.encrypt("https://discord.com/api/webhooks/1/abc"))])
    sent = []
    at = T0 + dt.timedelta(hours=4)
    assert ev.notify_flapping(db, post=lambda url, payload: sent.append(payload), now=at) == 1
    assert ev.notify_flapping(db, post=lambda url, payload: sent.append(payload), now=at) == 0
    assert len(sent) == 1 and "chập chờn" in sent[0]["content"]


def test_five_opens_outside_the_window_do_not_flap(db):
    for i in range(5):
        _round(db, "bad", minutes=200 * i)
        _round(db, "ok", minutes=200 * i + 30)
    assert db.query(OpsIncident).filter(OpsIncident.flapping.is_(True)).count() == 0


def test_mtta_mttr_per_month_and_source(db):
    db.add_all([
        OpsIncident(group_key="a", source="health", title="A", status="resolved", peak_level="crit", opened_at=T0,
                    acked_at=T0 + dt.timedelta(minutes=10), resolved_at=T0 + dt.timedelta(minutes=60), event_count=1),
        OpsIncident(group_key="b", source="health", title="B", status="resolved", peak_level="bad", opened_at=T0,
                    acked_at=T0 + dt.timedelta(minutes=20), resolved_at=T0 + dt.timedelta(minutes=120), event_count=1),
        OpsIncident(group_key="c", source="datastore", title="C", status="open", peak_level="warn", opened_at=T0, event_count=1)])
    db.commit()
    s = ev.stats(db, months=1, now=T0 + dt.timedelta(days=1))
    month = s["byMonth"][0]
    assert (month["key"], month["incidents"], month["crit"], month["open"], month["mttaMin"], month["mttrMin"]) == \
        ("2026-11", 3, 1, 1, 15.0, 90.0)
    assert month["acked"] == 2                                              # how many incidents MTTA averages over
    by_src = {r["key"]: r for r in s["bySource"]}
    assert by_src["health"]["mttrMin"] == 90.0 and by_src["datastore"]["mttrMin"] is None


def test_items_resolve_to_ci_and_api_flow(db, admin, monkeypatch):  # noqa: F811
    cid = _ci(db)
    items = [{"source": "health", "level": "bad", "alertKey": "hh|vc1|esx-g5", "title": "Host esx-g5", "detail": "",
              "ci": {"type": "hypervisor_host", "key": "g5vc:esx-g5"}},
             {"source": "alarm", "level": "crit", "alertKey": "alarm|vc1|x", "title": "Alarm", "detail": "",
              "ci": {"type": "hypervisor_host", "name": "ESX-G5", "vc": "g5vc"}},
             {"source": "spend", "level": "crit", "alertKey": "sp", "title": "not watched"}]
    counts = ev.run(db, items, errors=[])
    assert counts["open"] == 2
    inc = db.query(OpsIncident).one()
    assert inc.ci_id == cid and inc.event_count == 2

    from app import inbox
    monkeypatch.setattr(inbox, "collect", lambda _db, use_cache=True: (
        [{**i, "key": i["alertKey"], "links": [], "due": None} for i in items if i["source"] != "spend"], []))
    # sidebar badge of "Sự cố & thay đổi": incidents nobody picked up yet, with their worst level
    assert admin.get("/api/inbox").json()["incidents"] == {"count": 1, "worst": inc.peak_level, "crit": int(inc.peak_level == "crit"), "bad": int(inc.peak_level == "bad")}
    # inbox items of an incident carry it (Sự cố #N · state · assignee): one record, two views
    linked = [i for i in admin.get("/api/inbox").json()["items"] if i.get("incident")]
    assert len(linked) == 2 and all(i["incident"] == {"id": inc.id, "status": "open", "assignee": None, "assigneeName": None, "ackedBy": None, "count": 1,
                                                              "openIds": [inc.id]}
               for i in linked)
    r = admin.get("/api/incidents?status=active").json()
    assert [i["id"] for i in r["items"]] == [inc.id] and r["items"][0]["ci"]["name"] == "esx-g5"
    d = admin.get(f"/api/incidents/{inc.id}").json()
    assert {e["transition"] for e in d["events"]} == {"open"}
    assert d["activeFaults"] == r["items"][0]["activeFaults"] == 2           # faults the source still reports
    assert admin.post(f"/api/incidents/{inc.id}/ack").json()["status"] == "acked"
    assert admin.post(f"/api/incidents/{inc.id}/ack").status_code == 409
    ppl = admin.get(f"/api/incidents/{inc.id}/assignees").json()
    who = [p["username"] for p in ppl]
    assert who and all(set(p) == {"username", "displayName"} for p in ppl)
    assert admin.get("/api/incidents/999999/assignees").status_code == 404
    bad = admin.post(f"/api/incidents/{inc.id}/assign", json={"assignee": "noc-khong-ton-tai"})
    assert bad.status_code == 400 and "không tồn tại" in bad.json()["detail"]
    assert admin.post(f"/api/incidents/{inc.id}/assign", json={"assignee": who[0]}).json()["assignee"] == who[0]
    assert admin.get(f"/api/incidents/{inc.id}").json()["assignee"] == who[0]
    # the inbox reads who picked the incident up (Trang chủ "Chưa ai nhận" = the Sự cố page's "chưa ai nhận")
    got = next(i["incident"] for i in admin.get("/api/inbox").json()["items"] if i.get("incident"))
    assert (got["status"], got["assignee"], got["count"]) == ("acked", who[0], 1) and got["ackedBy"]
    assert admin.post(f"/api/incidents/{inc.id}/assign", json={"assignee": ""}).json()["assignee"] is None
    assert admin.post(f"/api/incidents/{inc.id}/resolve", json={"note": "Đã thay PSU"}).json()["status"] == "resolved"
    assert admin.post(f"/api/incidents/{inc.id}/delete").status_code == 422
    assert db.query(AuditLog).filter(AuditLog.action.like("incident.%")).count() >= 3
    tl = admin.get(f"/api/ci/{cid}/timeline").json()
    # the card shows the worst still-open event of the CI (bad + crit open → crit), not only the capacity status
    assert len(tl["items"]) == 2 and (tl["openWorst"], tl["openCount"]) == ("crit", 2) and tl["openTitle"]
    assert all(o["incidentId"] for o in tl["open"])        # the card links to the incident of its worst event
    assert admin.get("/api/incidents/999999").status_code == 404
    assert admin.get("/api/incidents/stats?months=2").status_code == 200


def test_grouped_inbox_row_finds_incident_of_its_members(db, admin, monkeypatch):  # noqa: F811
    """A grouped row (snapshot / alarm …) has its own key: its incident is looked up through its members, and it
    counts as picked up only when every member incident is (open beats acked)."""
    from app import inbox
    member = lambda k: {"source": "alarm", "level": "crit", "alertKey": k, "title": k, "detail": "", "ci": {"type": "hypervisor_host", "name": k, "vc": "g5vc"}}
    ev.run(db, [member("alarm|vc1|a"), member("alarm|vc1|b")], errors=[])
    a, b = sorted(db.query(OpsIncident).all(), key=lambda i: i.id)
    admin.post(f"/api/incidents/{a.id}/ack")
    row = {"key": "grp|alarm", "source": "alarm", "level": "crit", "alertKey": "grp|alarm", "title": "2 alarm", "detail": "", "links": [],
           "members": ["alarm|vc1|a", "alarm|vc1|b"], "objects": 2, "due": None}
    monkeypatch.setattr(inbox, "collect", lambda _db, use_cache=True: ([row], []))
    got = admin.get("/api/inbox").json()["items"][0]["incident"]
    assert (got["id"], got["status"], got["count"]) == (b.id, "open", 2)
    admin.post(f"/api/incidents/{b.id}/ack")
    assert admin.get("/api/inbox").json()["items"][0]["incident"]["status"] == "acked"


def test_incident_assignees_scope_and_hidden_source(db, admin):  # noqa: F811
    from app.models import User
    from app.security import hash_password
    bk = OpsIncident(group_key="bk", source="backup", title="B", status="open", peak_level="bad", opened_at=T0, event_count=1)
    db.add(bk)
    # 501 accounts, the one we want sorts last by name: the old "first 500" lookup would miss it
    pw = hash_password("x")
    db.add_all([User(username=f"aa{i:03d}", display_name=f"A{i:03d}", password_hash=pw) for i in range(501)])
    db.add(User(username="zz-portal", display_name="Portal", access_scope="owner", password_hash=hash_password("x")))
    db.add(User(username="zz-last", display_name="Zz", password_hash=hash_password("x")))
    db.commit()
    try:
        names = {p["username"] for p in admin.get(f"/api/incidents/{bk.id}/assignees").json()}
        assert "zz-portal" not in names
        assert admin.post(f"/api/incidents/{bk.id}/assign", json={"assignee": "zz-portal"}).status_code == 400
        assert admin.post(f"/api/incidents/{bk.id}/assign", json={"assignee": "zz-last"}).json()["assignee"] == "zz-last"
        admin.put("/api/settings/features", json={"features": {"backup": False}})
        assert admin.get(f"/api/incidents/{bk.id}/assignees").status_code == 404
        assert admin.post(f"/api/incidents/{bk.id}/assign", json={"assignee": "zz-last"}).status_code == 404
    finally:
        admin.put("/api/settings/features", json={"features": {"backup": True}})
        db.query(User).filter((User.username.like("aa%")) | (User.username.like("zz-%"))).delete(synchronize_session=False)
        db.commit()


def test_ensure_schema_adds_ai_runs_cost_column(app_):  # noqa: F811
    """Audit: a duplicate "ai_runs" key in the additive dict dropped cost_usd_micros on upgraded databases."""
    from sqlalchemy import inspect, text
    from app.database import engine, ensure_schema
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE ai_runs DROP COLUMN cost_usd_micros"))
    ensure_schema()
    assert "cost_usd_micros" in {c["name"] for c in inspect(engine).get_columns("ai_runs")}


def test_inbox_cap_only_limits_what_people_see(monkeypatch):
    """Audit: the 60-per-source cap of the Inbox made items past #60 look cleared to Discord and the event store."""
    from app import inbox
    many = [inbox.item("datastore", "bad", f"ds|{i}", f"Datastore {i:03d}") for i in range(inbox.MAX_KEPT + 15)]
    monkeypatch.setattr(inbox, "PROVIDERS", [("datastore", lambda db: many, False)])
    db = SessionLocal()
    try:
        full, _ = inbox._compute(db, dt.date(2026, 11, 2))
        shown, _ = inbox.collect(db, use_cache=True)
    finally:
        db.close()
        inbox.invalidate()
    assert len(full) == inbox.MAX_KEPT + 15 and len(shown) == inbox.MAX_KEPT


def test_flapping_alert_per_channel_and_not_for_old_incidents(db, monkeypatch):
    """Review G5: one channel failing marked the alert sent for all; an old flapping incident was announced when a first
    channel was added later."""
    from types import SimpleNamespace as NS
    from app import ops_alerts, secrets_box
    from app.shared.webhook import WebhookError
    for i in range(4):
        _round(db, "bad", minutes=60 * i)
        _round(db, "ok", minutes=60 * i + 30)
    hook = lambda n: secrets_box.encrypt(f"https://discord.com/api/webhooks/{n}/abc")      # noqa: E731
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: [NS(id=1, kind="discord", ops_min_level=None, webhook_enc=hook(1)), NS(id=2, kind="discord", ops_min_level=None, webhook_enc=hook(2))])
    posts, failed_once = [], []

    def flaky(url, payload):
        if "/2/" in url and not failed_once:
            failed_once.append(1)
            raise WebhookError("HTTP 429")
        posts.append(url)
    at = T0 + dt.timedelta(hours=4)
    assert ev.notify_flapping(db, post=flaky, now=at) == 0            # channel 2 failed: not done yet
    assert ev.notify_flapping(db, post=flaky, now=at) == 1            # now channel 2 only
    assert [p.split("/")[-2] for p in posts] == ["1", "2"]
    inc = db.query(OpsIncident).filter(OpsIncident.flapping.is_(True)).one()
    inc.flap_alerted, inc.flap_sent_channels = False, None
    db.commit()
    assert ev.notify_flapping(db, post=flaky, now=T0 + dt.timedelta(days=2)) == 0 and len(posts) == 2


def _flap(db):
    for i in range(4):
        _round(db, "bad", minutes=60 * i)
        _round(db, "ok", minutes=60 * i + 30)
    return db.query(OpsIncident).filter(OpsIncident.flapping.is_(True)).one()


def _ch(cid, kind, url, level=None, **kw):
    from types import SimpleNamespace as NS
    from app import secrets_box
    return NS(id=cid, kind=kind, ops_min_level=level, webhook_enc=url and secrets_box.encrypt(url), **kw)


DISCORD = "https://discord.com/api/webhooks/1/abc"


def test_flapping_goes_to_every_kind_of_channel(db, monkeypatch):
    from types import SimpleNamespace as NS
    from app import ops_alerts
    from app.spend.notify import discord_escape
    inc = _flap(db)
    monkeypatch.setattr("app.spend.notify.smtp_settings", lambda *a: NS())
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: [
        _ch(1, "discord", DISCORD), _ch(2, "teams", "https://prod-01.westeurope.logic.azure.com:443/workflows/a/triggers/manual/paths/invoke?sig=x"),
        _ch(3, "slack", "https://hooks.slack.com/services/T0/B0/x"), _ch(4, "telegram", "https://api.telegram.org/bot123456:" + "A" * 35 + "/sendMessage", chat_id="-100"), _ch(5, "email", None, recipients="ops@example.com")])
    posts, mails, at = [], [], T0 + dt.timedelta(hours=4)
    args = dict(post=lambda u, p: posts.append((u, json.dumps(p, ensure_ascii=False))), mail=lambda cfg, to, subject, text, html: mails.append((to, subject, text, html)), now=at)
    assert ev.notify_flapping(db, **args) == 1 and ev.notify_flapping(db, **args) == 0
    assert len(posts) == 4 and all(f"#{inc.id}" in p and "≥ 4 lần trong 6 giờ" in p for _u, p in posts)
    assert json.loads(posts[0][1])["content"] == f"**ICO — sự cố chập chờn**\n• Sự cố #{inc.id}: {discord_escape(inc.title)} — mở / hết ≥ 4 lần trong 6 giờ"
    [(to, subject, text, html)] = mails
    assert (to, subject) == (["ops@example.com"], "[ICO] Sự cố chập chờn: 1") and f"#{inc.id}" in text and f"#{inc.id}" in html
    assert inc.flap_sent_channels == "1,2,3,4,5"


def test_a_flapping_incident_is_not_owed_to_every_channel(db, monkeypatch):
    from app import alert_rules, ops_alerts
    from app.events.models import MaintWindow
    inc = _flap(db)                                                                   # CẢNH BÁO
    posts, at = [], T0 + dt.timedelta(hours=4)
    go = lambda: ev.notify_flapping(db, post=lambda u, p: posts.append(u), now=at)    # noqa: E731
    channels = [_ch(1, "discord", DISCORD)]
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: channels)
    db.add(w := MaintWindow(title="x", scope="all", starts_at=at - dt.timedelta(hours=1), ends_at=at + dt.timedelta(hours=1), created_by="t"))
    db.commit()
    assert go() == 0 and not posts                                                    # maintenance: held
    db.delete(w)
    db.commit()
    monkeypatch.setattr(alert_rules, "quiet", lambda _db: alert_rules.Quiet(True, "00:00", "23:59"))
    assert go() == 0 and not posts and not inc.flap_alerted                           # quiet hours: held
    monkeypatch.setattr(alert_rules, "quiet", lambda _db: alert_rules.Quiet(False, "", ""))
    monkeypatch.setattr(alert_rules, "rules", lambda _db: {"health": alert_rules.Rule("health", False, "bad", ())})
    assert go() == 1 and not posts                                                    # alerts of the source are off: nobody is owed it
    monkeypatch.undo()
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: channels)
    inc.flap_alerted = False
    db.commit()
    channels.append(_ch(2, "discord", DISCORD.replace("/1/", "/2/"), "crit"))
    assert go() == 1 and [u.split("/")[-2] for u in posts] == ["1"] and inc.flap_alerted      # channel 2 takes VƯỢT NGƯỠNG only and holds nothing back
    _round(db, "bad", minutes=241)                                                    # the same object starts again: one message is enough
    assert db.query(OpsIncident).filter(OpsIncident.flapping.is_(True)).count() == 2
    assert go() == 1 and len(posts) == 1


def test_held_incidents_do_not_crowd_out_a_critical_one(db, monkeypatch):
    from app import alert_rules, ops_alerts
    monkeypatch.setattr(ops_alerts, "_channels", lambda _db: [_ch(1, "discord", DISCORD)])
    monkeypatch.setattr(alert_rules, "quiet", lambda _db: alert_rules.Quiet(True, "00:00", "23:59"))
    db.add_all([OpsIncident(group_key=f"g{i}", source="alarm", title=f"T{i}", status="open", peak_level="crit" if i == 14 else "bad", opened_at=T0, flapping=True) for i in range(15)])
    db.commit()
    posts = []
    assert ev.notify_flapping(db, post=lambda u, p: posts.append(p["content"]), now=T0) == 1
    assert len(posts) == 1 and "T14" in posts[0] and "T0" not in posts[0]


def test_stats_window_is_in_vietnam_months(db):
    """Review G5: at 20:00 UTC on 30/11 it is already December in Vietnam — a 1-month window must not hold November."""
    db.add(OpsIncident(group_key="x", source="health", title="X", status="open", peak_level="bad",
                       opened_at=dt.datetime(2026, 11, 15), event_count=1))
    db.commit()
    s = ev.stats(db, months=1, now=dt.datetime(2026, 11, 30, 20, 0))
    assert s["total"] == 0 and s["byMonth"] == []


def test_inbox_item_links_its_open_incident(db, admin, monkeypatch):  # noqa: F811
    from app import inbox
    cid = _ci(db)
    item = inbox.item("health", "bad", "hh|g5vc|esx-g5|bad", "Host esx-g5", alert_key="hh|g5vc|esx-g5",
                      ci={"type": "hypervisor_host", "key": "g5vc:esx-g5"})
    ev.run(db, [item], [])
    iid = db.query(OpsIncident).one().id
    monkeypatch.setattr(inbox, "PROVIDERS", [("health", lambda _db: [dict(item)], False)])
    inbox.invalidate()
    try:
        got = next(i for i in admin.get("/api/inbox?fresh=true").json()["items"] if i["alertKey"] == "hh|g5vc|esx-g5")
    finally:
        inbox.invalidate()
    assert {"label": f"Sự cố #{iid}", "page": "incidents", "query": f"id={iid}"} in got["links"] and "ci" not in got


def test_incident_ticket_ref_validation_url_and_merge(db, admin, monkeypatch):  # noqa: F811
    from types import SimpleNamespace as NS
    from urllib import request as urlrequest
    from app import config
    monkeypatch.setattr(urlrequest, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network call")))
    _ci(db)
    ev.run(db, [{"source": "health", "level": "bad", "alertKey": "hh|vc1|esx-g5", "title": "Host", "detail": "",
                 "ci": {"type": "hypervisor_host", "key": "g5vc:esx-g5"}}], errors=[])
    iid = db.query(OpsIncident).one().id
    cfg = NS(itsm_base_url="", itsm=lambda: [])
    monkeypatch.setattr(config, "get_settings", lambda: cfg)
    post = lambda ref: admin.post(f"/api/incidents/{iid}/ticket", json={"note": ref})      # noqa: E731
    assert post("<script>").status_code == 400
    r = post(" INC-2026 ").json()
    assert (r["ticketRef"], r["ticketUrl"], r["note"]) == ("INC-2026", None, None)
    r = post("1234").json()                                  # number but no base and no source: no link
    assert (r["ticketRef"], r["ticketUrl"]) == ("1234", None)
    cfg.itsm_base_url = "https://sdp.corp.local:8080/"
    assert post("1234").json()["ticketUrl"] == "https://sdp.corp.local:8080/WorkOrder.do?woMode=viewWO&woID=1234"
    assert post("INC-2026").json()["ticketUrl"] is None      # letters: never a woID
    cfg.itsm_base_url = ""
    cfg.itsm = lambda: [NS(key="a", host="sdp01", port=8443, demo=False)]
    assert admin.get(f"/api/incidents/{iid}").json()["ticketUrl"] is None
    post("77")
    assert admin.get("/api/incidents").json()["items"][0]["ticketUrl"] == "https://sdp01:8443/WorkOrder.do?woMode=viewWO&woID=77"
    cfg.itsm = lambda: [NS(key="a", host="s1", port=1, demo=False), NS(key="b", host="s2", port=1, demo=False)]
    assert admin.get("/api/incidents").json()["items"][0]["ticketUrl"] is None   # several sources: no guessing
    admin.post(f"/api/incidents/{iid}/resolve")
    assert post("88").json()["ticketRef"] == "88"            # allowed on a closed incident
    assert post("").json()["ticketRef"] is None
    a = db.get(OpsIncident, iid)
    other = OpsIncident(source="health", group_key="g2", title="x", status="open", peak_level="bad", opened_at=a.opened_at, ticket_ref="55", event_count=1)
    db.add(other)
    db.flush()
    c = ev._Correlator.__new__(ev._Correlator)
    c.db, c.incidents, c.by_id = db, {}, {}
    a.ticket_ref = None
    c._merge(other, a)
    assert a.ticket_ref == "55"
    assert db.query(AuditLog).filter(AuditLog.action == "incident.ticket").count() >= 3


def test_channel_list_shows_ops_sources(app_, admin):  # noqa: F811
    """Channel -> sources view: a rule limited to channel A lists only on A; an unlimited rule lists on every ops channel."""
    from app import alert_rules
    from app.models import AppSetting
    from app.spend.models import SpendNotifyChannel
    db = SessionLocal()
    try:
        db.query(SpendNotifyChannel).delete()
        db.add_all([SpendNotifyChannel(id=i, kind="discord", name=n, enabled=True, ops_alerts=o, created_by="t", webhook_enc="x") for i, n, o in ((11, "A", True), (12, "B", True), (13, "C", False))])
        vals = {src: "0|warn|" for src in alert_rules.SOURCES} | {"backup": "1|warn|11", "capacity": "1|warn|"}
        for src, v in vals.items():
            db.merge(AppSetting(key=f"alerts.{src}", value=v))
        db.commit()
        got = {c["id"]: {s["key"] for s in c["opsSources"]} for c in admin.get("/api/spend/admin/channels").json()}
        assert got == {11: {"backup", "capacity"}, 12: {"capacity"}, 13: set()}
    finally:
        db.query(AppSetting).filter(AppSetting.key.like("alerts.%")).delete(synchronize_session=False)
        db.query(SpendNotifyChannel).delete()
        db.commit()
        db.close()


def test_vm_ip_on_incident_ci_and_inbox_events(db, monkeypatch):
    from app import inbox
    monkeypatch.setattr("app.vm_ip.index", lambda _db: {("g5vc", "vm-g5"): "10.5.5.5"})
    cid = _ci(db, name="vm-g5", typ="vm", key="g5vc:vm-g5")
    assert ev._ci_names(db, [cid])[cid] == {"id": cid, "type": "vm", "name": "vm-g5", "ip": "10.5.5.5"}
    host = _ci(db, name="esx-g5b", typ="hypervisor_host", key="g5vc:esx-g5b")
    assert "ip" not in ev._ci_names(db, [host])[host]
    items = [{"events": [{"title": "vm-g5", "ci": {"type": "vm", "name": "vm-g5", "vc": "g5vc"}},
                         {"title": "vm-x", "entity": {"type": "vm", "name": "vm-x", "vc": "g5vc"}}]}]
    got = inbox._attach_vm_ip(db, items)[0]["events"]
    assert [e.get("ip") for e in got] == ["10.5.5.5", None]


def _titled(db, level, ci_id, title, key, source="health", minutes=0):
    ev.record_transitions(db, {source: {key: (level, ci_id, title, "")}}, now=T0 + dt.timedelta(minutes=minutes))


def test_incident_title_follows_worst_event(db):
    # (i) VM warn opens, host crit on the same CI joins -> title of the crit event
    cid = _ci(db)
    _titled(db, "warn", cid, "VM nhẹ", "k1", source="alarm")
    _titled(db, "crit", cid, "Host hỏng", "k2", minutes=1)
    assert db.query(OpsIncident).one().title == "Host hỏng"
    # (iii) equal level keeps the title
    _titled(db, "crit", cid, "Host hỏng 2", "k3", source="storage", minutes=2)
    assert db.query(OpsIncident).one().title == "Host hỏng"
    # (ii) same event turning worse renames it
    _wipe(db)
    cid = _ci(db)
    _titled(db, "warn", cid, "Cũ", "k1")
    _titled(db, "bad", cid, "Mới", "k1", minutes=1)
    assert db.query(OpsIncident).one().title == "Mới"


def test_merge_takes_title_of_worse_incident(db):
    mk = lambda t, lv: OpsIncident(source="health", group_key=t, title=t, status="open", peak_level=lv, opened_at=T0, event_count=1)  # noqa: E731
    a, b = mk("a-warn", "warn"), mk("b-crit", "crit")
    db.add_all([a, b])
    db.flush()
    c = ev._Correlator.__new__(ev._Correlator)
    c.db, c.incidents, c.by_id = db, {}, {}
    c._merge(b, a)
    assert (a.title, a.peak_level) == ("b-crit", "crit")


def _incident(db, minutes=0, level="bad", **kw):
    _round(db, level, minutes=minutes, **kw)
    return db.query(OpsIncident).one().id


def test_unack_only_by_owner_or_admin_and_keeps_assignee(db, admin, app_):  # noqa: F811
    iid = _incident(db)
    post = lambda c, a: c.post(f"/api/incidents/{iid}/{a}")                        # noqa: E731
    assert post(admin, "unack").status_code == 409                                 # not picked up yet
    admin.post(f"/api/incidents/{iid}/assign", json={"assignee": "editor1"})
    post(admin, "ack")
    r = post(_login(app_, "editor1"), "unack")
    assert r.status_code == 403 and "quản trị viên" in r.json()["detail"]
    got = post(admin, "unack").json()
    assert (got["status"], got["ackedAt"], got["ackedBy"], got["assignee"]) == ("open", None, None, "editor1")
    post(_login(app_, "editor1"), "ack")
    assert post(admin, "unack").json()["status"] == "open"                         # admin may release someone else's
    assert db.query(AuditLog).filter(AuditLog.action == "incident.unack").count() >= 2


def test_reopen_restores_state_and_next_round_keeps_it(db, admin):  # noqa: F811
    iid = _incident(db)
    post = lambda a: admin.post(f"/api/incidents/{iid}/{a}")                       # noqa: E731
    assert post("reopen").status_code == 409                                       # not closed
    post("resolve")                                                                # closed before anyone picked it up
    _round(db, "crit", minutes=5)                                                  # the open event worsens after the close
    got = post("reopen").json()
    assert (got["status"], got["ackedAt"], got["ackedBy"], got["resolvedAt"], got["level"]) == ("open", None, None, None, "crit")
    post("ack")
    admin.post(f"/api/incidents/{iid}/resolve", json={"note": "Đã xem"})
    got = post("reopen").json()
    assert got["status"] == "acked" and got["ackedAt"]
    _round(db, "crit", minutes=10)
    db.expire_all()
    assert [(i.id, i.status) for i in db.query(OpsIncident)] == [(iid, "acked")]


def test_closing_a_critical_incident_still_broken_needs_a_note(db, admin):  # noqa: F811
    iid = _incident(db)
    _round(db, "crit", minutes=5)
    close = lambda **kw: admin.post(f"/api/incidents/{iid}/resolve", **kw)          # noqa: E731
    r = close(json={"note": "  "})
    assert r.status_code == 400 and "ghi lý do" in r.json()["detail"] and admin.get(f"/api/incidents/{iid}").json()["status"] == "open"
    admin.post(f"/api/incidents/{iid}/note", json={"note": "Chờ thay PSU"})
    got = close(json={"note": ""}).json()                                            # the note already written counts and stays
    assert (got["status"], got["note"]) == ("resolved", "Chờ thay PSU")
    admin.post(f"/api/incidents/{iid}/reopen")
    admin.post(f"/api/incidents/{iid}/note", json={"note": ""})
    assert close(json={"note": "Lỗi giả của cảm biến"}).json()["note"] == "Lỗi giả của cảm biến"


def test_reopen_409_without_open_events_with_successor_or_too_old(db, admin):  # noqa: F811
    iid = _incident(db)
    admin.post(f"/api/incidents/{iid}/resolve")
    reopen = lambda: admin.post(f"/api/incidents/{iid}/reopen")                    # noqa: E731
    inc = db.get(OpsIncident, iid)
    db.add(OpsIncident(group_key=inc.group_key, source="health", title="Mới", status="open", peak_level="bad", opened_at=T0))
    db.commit()
    r = reopen()
    assert r.status_code == 409 and "đang mở cho đối tượng này" in r.json()["detail"]
    inc.resolved_at = dt.datetime.utcnow() - dt.timedelta(days=8)
    db.commit()
    r = reopen()
    assert r.status_code == 409 and "quá 7 ngày" in r.json()["detail"]
    inc.resolved_at = dt.datetime.utcnow()
    db.query(OpsEventOpen).delete()
    db.commit()
    assert reopen().json()["detail"] == "Không còn sự kiện nào đang mở nên không cần mở lại."


def test_reopen_a_fresh_one_off_incident(db, admin):  # noqa: F811
    """HA restart / host lost never has an open event: closing it by mistake can be undone until the round would close it itself."""
    now = dt.datetime.utcnow()
    inc = OpsIncident(group_key="ci:77", source="vcenter", title="HA: host lỗi: h1", status="open", peak_level="crit", opened_at=now, event_count=1)
    db.add(inc)
    db.flush()
    db.add(OpsEvent(at=now, source="vcenter", incident_id=inc.id, event_key="vce|vc1|9", level="crit", transition="open", title="HA: host lỗi: h1"))
    db.commit()
    admin.post(f"/api/incidents/{inc.id}/resolve")
    assert admin.get(f"/api/incidents/{inc.id}").json()["canReopen"] is True
    assert admin.post(f"/api/incidents/{inc.id}/reopen").json()["status"] == "open"
    admin.post(f"/api/incidents/{inc.id}/resolve")
    db.refresh(inc)
    inc.opened_at = now - dt.timedelta(hours=2)
    db.commit()
    assert admin.get(f"/api/incidents/{inc.id}").json()["canReopen"] is False
    assert admin.post(f"/api/incidents/{inc.id}/reopen").status_code == 409


def test_bulk_ack_skips_closed_and_validates(db, admin):  # noqa: F811
    ev.record_transitions(db, {"health": {f"hh|vc1|h{n}": ("bad", None, f"Host {n}", "") for n in range(4)}}, now=T0)
    ids = sorted(i for (i,) in db.query(OpsIncident.id))
    admin.post(f"/api/incidents/{ids[0]}/resolve")
    bulk = lambda v: admin.post("/api/incidents/bulk/ack", json={"ids": v})        # noqa: E731
    assert bulk(ids + [999999]).json() == {"acked": ids[1:], "skipped": 2}
    assert bulk(ids).json() == {"acked": [], "skipped": len(ids)}
    for bad in (None, [], "1", [1, 1], [True], ["1"], [1.5], list(range(1, 202))):
        assert bulk(bad).status_code == 400, bad
    assert db.query(AuditLog).filter(AuditLog.action == "incident.ack").count() >= len(ids) - 1


def test_two_open_incidents_of_one_group_both_close(db):
    """A reopen committed while a round runs can leave two open incidents of one group_key: neither may stay open for ever."""
    cid = _ci(db)
    for n in (1, 2):
        db.add(OpsIncident(ci_id=cid, root_ci_id=cid, group_key=f"ci:{cid}", source="health", title=f"#{n}", status="open",
                           peak_level="bad", opened_at=T0, event_count=1))
        db.flush()
        db.add(OpsEventOpen(source="health", event_key=f"k{n}", ci_id=cid, incident_id=n, level="bad", title="x", opened_at=T0, last_seen=T0))
    db.commit()
    ev.record_transitions(db, {"health": {}}, now=T0 + dt.timedelta(hours=1))
    assert [i.status for i in db.query(OpsIncident)] == ["resolved", "resolved"]
