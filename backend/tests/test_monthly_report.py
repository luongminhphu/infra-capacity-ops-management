"""ICO v2 G10b: alert channels (Teams / Slack / Telegram / e-mail next to an unchanged Discord, escaped, per-channel lowest
level, quiet hours) and the monthly report outbox (dry run lists the mail, then exactly one e-mail per recipient per month,
also with two pods / a re-run; a claimed row is never resent)."""
import datetime as dt

import pytest
from sqlalchemy.orm import sessionmaker

from app import alert_rules, ops_alerts, secrets_box
from app.monthly import service
from app.monthly.models import MonthlyReportNotice, MonthlyReportRun
from app.shared import webhook as W
from app.spend.models import SpendNotifyChannel, SpendSmtpConfig
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

DISCORD = "https://discord.com/api/webhooks/123456789012345678/abcDEF_-1"
TEAMS = "https://corp.webhook.office.com/webhookb2/abc@def/IncomingWebhook/x/y"
SLACK = "https://hooks.slack.com/services/T000/B000/XXXX"
TG_TOKEN = "123456789:AAEhBP0av28_DZ7h4yOT1xxxxxxxxxxxxxx"


def test_url_checks_and_escaping():
    assert W.validate_teams_url(TEAMS) == TEAMS
    assert W.validate_teams_url("https://prod-12.westeurope.logic.azure.com/workflows/abc/triggers/manual/paths/invoke?sig=x")
    for bad in ("http://corp.webhook.office.com/x", "https://evil.com/webhook.office.com", "https://a.webhook.office.com.evil.com/x",
                "https://u:p@corp.webhook.office.com/x", "https://corp.webhook.office.com:8443/x"):
        with pytest.raises(W.WebhookError):
            W.validate_teams_url(bad)
    assert W.validate_slack_url(SLACK) == SLACK
    for bad in ("https://hooks.slack.com/other/x", "https://hooks.slack.com.evil.com/services/x", "https://hooks.slack.com/services/x?y=1"):
        with pytest.raises(W.WebhookError):
            W.validate_slack_url(bad)
    url = W.telegram_url(TG_TOKEN)
    assert url == f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage" and W.validate_telegram_url(url) == url
    with pytest.raises(W.WebhookError):
        W.telegram_url("not-a-token")
    with pytest.raises(W.WebhookError):
        W.validate_telegram_url("https://api.telegram.org/bot123/getUpdates")
    assert W.validate_telegram_chat("-1001234567890") == "-1001234567890" and W.validate_telegram_chat("@ha_tang")
    with pytest.raises(W.WebhookError):
        W.validate_telegram_chat("1; drop")
    assert W.teams_escape("[x](http://evil) **b** <at>u</at>\x07") == r"\[x\]\(http://evil\) \*\*b\*\* \<at\>u\</at\> "
    assert W.slack_escape("<!channel> a&b <http://e|x>") == "&lt;!channel&gt; a&amp;b &lt;http://e|x&gt;"


def _item(key, level, title, source="capacity"):
    return {"key": key, "alertKey": key, "source": source, "level": level, "title": title}


def _channels(db):  # noqa: F811
    rows = [SpendNotifyChannel(kind="discord", name="d", webhook_enc=secrets_box.encrypt(DISCORD)),
            SpendNotifyChannel(kind="teams", name="t", webhook_enc=secrets_box.encrypt(TEAMS), ops_min_level="crit"),
            SpendNotifyChannel(kind="slack", name="s", webhook_enc=secrets_box.encrypt(SLACK)),
            SpendNotifyChannel(kind="telegram", name="g", webhook_enc=secrets_box.encrypt(W.telegram_url(TG_TOKEN)), chat_id="-100123"),
            SpendNotifyChannel(kind="email", name="e", recipients="ops@example.com", include_owner=True)]
    for r in rows:
        r.enabled, r.ops_alerts, r.created_by = True, True, "t"
    db.add_all(rows)
    db.add(SpendSmtpConfig(id=1, host="smtp.example.com", port=25, security="none", from_addr="ico@example.com", updated_by="t"))
    db.add(alert_rules.AppSetting(key="alerts.capacity", value="1|bad|"))       # capacity from CẢNH BÁO up
    db.commit()


def test_alert_channels_payloads_min_level_and_quiet(db, monkeypatch):  # noqa: F811
    _channels(db)
    posts, mails = [], []
    post = lambda url, p: posts.append((url, p))  # noqa: E731
    mail = lambda cfg, to, subject, text, html, *a: mails.append((to, subject, text, html))  # noqa: E731
    items = [_item("cap|a", "crit", "Cluster [PRD](http://evil) <!channel> @everyone"), _item("cap|b", "bad", "Cluster DEV")]
    r = ops_alerts.check_and_notify(db, post=post, computed=(items, []), mail=mail)
    assert r == {"new": 2, "resolved": 0, "sent": 5, "failed": 0}
    by = {u: p for u, p in posts}
    d = by[DISCORD]                                       # Discord: unchanged shape and escaping
    assert d["allowed_mentions"] == {"parse": []} and d["username"] == "ICO cảnh báo" and "\\[PRD\\]\\(http" in d["content"]
    card = by[TEAMS]["attachments"][0]["content"]
    texts = [b["text"] for b in card["body"]]
    assert texts[0] == "ICO — cảnh báo vận hành" and len(texts) == 2                  # min level crit: DEV (bad) not sent
    assert r"\[PRD\]\(http://evil\)" in texts[1] and "<!channel>" not in texts[1]
    sl = by[SLACK]["text"]
    assert "&lt;!channel&gt;" in sl and "<!channel>" not in sl and "Cluster DEV" in sl and by[SLACK]["unfurl_links"] is False
    tg = by[W.telegram_url(TG_TOKEN)]
    assert tg["chat_id"] == "-100123" and tg["disable_web_page_preview"] is True and "parse_mode" not in tg
    assert mails[0][0] == ["ops@example.com"] and "&lt;!channel&gt;" in mails[0][3] and mails[0][1].startswith("[ICO] Cảnh báo vận hành: 2 mới")
    assert ops_alerts.check_and_notify(db, post=post, computed=(items, []), mail=mail)["sent"] == 0          # once per channel
    # Quiet hours: a new CẢNH BÁO waits, a new VƯỢT NGƯỠNG goes out.
    monkeypatch.setattr(alert_rules.Quiet, "active", lambda self, now_utc=None: True)
    posts.clear()
    items2 = items + [_item("cap|c", "bad", "Cluster QA"), _item("cap|d", "crit", "Cluster DR")]
    ops_alerts.check_and_notify(db, post=post, computed=(items2, []), mail=mail)
    sent = " ".join(str(p) for _u, p in posts)
    assert "Cluster DR" in sent and "Cluster QA" not in sent


def test_toggle_keeps_ops_alerts(db):  # noqa: F811
    from app.routers.spend_admin import _apply_channel
    row = SpendNotifyChannel(kind="slack", name="s", webhook_enc=secrets_box.encrypt(SLACK), ops_alerts=True, ops_min_level="bad")
    _apply_channel(row, {"name": "s", "enabled": False, "recipients": "", "includeOwner": False})          # list on / off switch
    assert row.ops_alerts is True and row.ops_min_level == "bad" and row.enabled is False
    tg = SpendNotifyChannel(kind="telegram")
    assert _apply_channel(tg, {"name": "g", "botToken": TG_TOKEN, "chatId": "@ha_tang", "opsAlerts": True}) is True
    assert secrets_box.decrypt(tg.webhook_enc).endswith("/sendMessage") and tg.chat_id == "@ha_tang"


def test_calendar():
    assert service.first_working_day(2026, 11) == dt.date(2026, 11, 2)            # 01/11/2026 is a Sunday
    assert service.previous_month(dt.date(2026, 1, 5)) == "2025-12"
    assert service.window("2026-10") == (dt.datetime(2026, 9, 30, 17), dt.datetime(2026, 10, 31, 17))


def test_holidays(db):  # noqa: F811
    h = lambda *d: frozenset(dt.date.fromisoformat(x) for x in d)  # noqa: E731
    assert service.first_working_day(2027, 1) == dt.date(2027, 1, 1)
    assert service.first_working_day(2027, 1, h("2027-01-01")) == dt.date(2027, 1, 4)
    assert service.first_working_day(2027, 2, h(*(f"2027-02-0{i}" for i in range(1, 6)))) == dt.date(2027, 2, 8)
    every = h(*(f"2027-03-{i:02d}" for i in range(1, 32)))
    assert service.first_working_day(2027, 3, every) == dt.date(2027, 3, 1)       # whole month off: no endless loop
    service.save_config(db, {"enabled": True, "holidays": "2027-02-01,\n2027-01-01 2027-01-01"}, "admin")
    assert service.config_out(db)["holidays"] == ["2027-01-01", "2027-02-01"]
    service.save_config(db, {"enabled": True, "recipients": "a@example.com"}, "admin")   # no key: kept
    assert service.config_out(db)["holidays"] == ["2027-01-01", "2027-02-01"]
    with pytest.raises(ValueError, match="2026-02-30"):
        service.save_config(db, {"holidays": "2026-02-30"}, "admin")
    service.save_config(db, {"holidays": ""}, "admin")
    assert service.config_out(db)["holidays"] == []
    service.save_config(db, {"holidays": ["2027-02-01", "2027-01-01"]}, "admin")             # a JSON list is accepted, not wiped
    assert service.config_out(db)["holidays"] == ["2027-01-01", "2027-02-01"]
    with pytest.raises(ValueError):
        service.save_config(db, {"holidays": 5}, "admin")


def test_monthly_report_dry_run_then_once_per_recipient(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.report_archive.save", lambda *a, **k: None)
    db.add(SpendSmtpConfig(id=1, host="smtp.example.com", port=25, security="none", from_addr="ico@example.com", updated_by="t"))
    db.commit()
    sent = []
    send = lambda cfg, to, subject, text, html, att: sent.append((tuple(to), subject, att[0][0], att[0][1][:4]))  # noqa: E731
    sunday, monday = dt.date(2026, 11, 1), dt.date(2026, 11, 2)
    assert service.tick(db, monday, send=send) is None                                 # off
    service.save_config(db, {"enabled": True, "dryRun": True, "recipients": "a@example.com, b@example.com"}, "admin")
    db.commit()
    assert service.tick(db, sunday, send=send) is None                                 # not the first working day yet
    r = service.tick(db, monday, send=send)
    assert r == {"month": "2026-10", "dryRun": True, "recipients": 2, "sent": 0, "failed": 0} and sent == []
    assert sorted((n.recipient, n.status) for n in db.query(MonthlyReportNotice)) == [("a@example.com", "preview"), ("b@example.com", "preview")]
    assert db.query(MonthlyReportRun).one().pdf.startswith(b"%PDF")
    service.save_config(db, {"enabled": True, "dryRun": False, "recipients": "a@example.com, b@example.com"}, "admin")
    db.commit()
    other = sessionmaker(bind=db.get_bind())()                                         # a second pod on the same database
    r1 = service.tick(db, monday, send=send)
    r2 = service.tick(other, monday + dt.timedelta(days=1), send=send)
    assert (r1["sent"], r2) == (2, None) and len(sent) == 2
    assert sent[0][1] == "[ICO] Báo cáo vận hành tháng 10/2026" and sent[0][2] == "ICO_Bao_cao_thang_2026-10.pdf" and sent[0][3] == b"%PDF"
    assert db.query(MonthlyReportRun).count() == 1
    # A recipient added later this month gets one e-mail; a row left "sending" by a crash is never resent.
    service.save_config(db, {"enabled": True, "dryRun": False, "recipients": "a@example.com, b@example.com, c@example.com"}, "admin")
    db.add(MonthlyReportNotice(month="2026-10", recipient="d@example.com", status="sending", attempts=1))
    db.commit()
    assert service.tick(db, monday, send=send)["sent"] == 1 and [s[0] for s in sent[2:]] == [("c@example.com",)]
    assert service.tick(db, monday, send=send) is None and len(sent) == 3
    other.close()


def test_monthly_report_build_degrades_and_pdf(db, monkeypatch):  # noqa: F811
    from app import report_monthly
    monkeypatch.setattr("app.healthscore.service.report", lambda _db: (_ for _ in ()).throw(RuntimeError("x")))
    d = service.build(db, "2026-10", dt.date(2026, 11, 2))
    assert d["health"] is None and d["changes"] == {"total": 0, "byKind": []} and d["headline"].startswith("Tháng 10/2026:")
    html = report_monthly.render_html(d, "admin")
    assert "Không đọc được dữ liệu của phần này." in html and "Báo cáo vận hành tháng 10/2026" in html
