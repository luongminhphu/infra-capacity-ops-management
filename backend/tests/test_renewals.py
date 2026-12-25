"""Reminders for every renewal source: license entitlements, Dell warranties, vSphere keys, the overdue notice,
"Bỏ qua nhắc", long digests and the combined reminder log."""
import datetime as dt
import json
import re
from types import SimpleNamespace as NS

import pytest

from app.config import get_settings
from app.database import SessionLocal
from app.hardware import warranty
from app.hardware.models import HwDeviceState, HwWarranty
from app.models import DcAsset, LicenseEntitlement
from app.spend import notify, reminders
from app.spend.models import RenewalMute, RenewalReminderLog
from app.spend.notify import ReminderLine
from app.vclicense.models import VcLicenseState

from test_spend_opex import _cat_id, _opex, admin, app_, editor  # noqa: F401  (fixtures)
from test_spend_reminders import NOW, TODAY, WEBHOOK, _log, _run

DAY = dt.timedelta(days=1)
TABLES = (RenewalReminderLog, RenewalMute, LicenseEntitlement, HwWarranty, HwDeviceState, VcLicenseState, DcAsset)


def _add(*rows):
    db = SessionLocal()
    db.add_all(rows)
    db.commit()
    ids = [r.id for r in rows]
    db.close()
    return ids


def _clear():
    db = SessionLocal()
    for model in TABLES:
        db.query(model).delete()
    db.commit()
    db.close()


@pytest.fixture(autouse=True)
def _sources(app_, monkeypatch):  # noqa: F811
    _clear()
    monkeypatch.setattr(warranty, "_sources", lambda: ["ome-t"])
    monkeypatch.setattr(type(get_settings()), "vmware_vcenters", lambda self: [NS(key="vc1"), NS(key="vc2")])
    yield
    _clear()


@pytest.fixture()
def lines(monkeypatch):
    """Every delivery as (kind, [ReminderLine])."""
    calls = []
    monkeypatch.setitem(notify.SENDERS, "discord", lambda url, ls, test=False: calls.append(("discord", list(ls))))
    return calls


@pytest.fixture()
def discord(admin):  # noqa: F811
    assert admin.post("/api/spend/admin/channels", json={"kind": "discord", "name": "Discord", "webhookUrl": WEBHOOK}).status_code == 200


def _entitlement(days, **kw):
    end = dt.datetime.combine(TODAY + days * DAY, dt.time())
    return _add(LicenseEntitlement(**{"product": "vcf", "quantity": 64, "metric": "core", "valid_to": end, **kw}))[0]


def _dell(tag, days, name="esx01", source="ome-t", device=None):
    n = device if device is not None else abs(hash(tag)) % 100000
    _add(HwDeviceState(source_key=source, device_id=n, service_tag=tag, name=name, model="R750", status="ok"),
         HwWarranty(source_key=source, service_tag=tag, end_date=TODAY + days * DAY))


def _key(days, key="key-1", vc="vc1", used=2, tail="AB12C", is_eval=False):
    _add(VcLicenseState(vcenter_key=vc, key_id=key, key_tail=tail, name="vSphere 8", used=used, is_eval=is_eval,
                        expires_at=dt.datetime.combine(TODAY + days * DAY, dt.time(1, 0))))


def _rlog():
    db = SessionLocal()
    rows = [(r.source, r.threshold_days, r.status) for r in db.query(RenewalReminderLog).order_by(RenewalReminderLog.id)]
    db.close()
    return rows


def _codes(calls):
    return [[ln.code for ln in ls] for _, ls in calls]


@pytest.mark.parametrize("source,make,code", [
    ("entitlement", _entitlement, "License VMware Cloud Foundation (VCF)"),
    ("dell", lambda days: _dell("TAG0001", days), "Bảo hành Dell"),
    ("vsphere", _key, "License vSphere 8"),
])
def test_each_source_once_per_threshold(discord, lines, source, make, code):
    make(60)
    s = _run()
    assert (s["items"], s["sent"], s["skipped"]) == (1, 1, 1)
    assert _run()["sent"] == 0 and len(lines) == 1
    ln = lines[0][1][0]
    assert (ln.code, ln.days_left, ln.vendor, ln.amount, ln.owner) == (code, 60, "", "", "")
    assert sorted(_rlog()) == [(source, 60, "sent"), (source, 90, "skipped")] and _log() == []
    _run(NOW + 30 * DAY)
    assert len(lines) == 2 and lines[1][1][0].days_left == 30


def test_new_end_date_starts_a_new_cycle(discord, lines):
    eid = _entitlement(30)
    _run()
    db = SessionLocal()
    db.get(LicenseEntitlement, eid).valid_to += 25 * DAY
    db.commit()
    db.close()
    _run(NOW + dt.timedelta(hours=1))
    assert [ls[0].days_left for _, ls in lines] == [30, 55]


def test_overdue_once_for_30_days_but_never_dell(discord, lines, editor):  # noqa: F811
    _entitlement(-5)
    _entitlement(-31)
    _dell("TAG0001", -5)
    end = (TODAY - 2 * DAY).isoformat()
    code = editor.post("/api/spend/opex", json=_opex(startDate="2025-01-01", endDate=end)).json()["code"]
    assert _run()["sent"] == 2 and _run(NOW + DAY)["sent"] == 0
    assert _codes(lines) == [["License VMware Cloud Foundation (VCF)", code]]
    assert sorted(_rlog()) == [("entitlement", 0, "sent"), ("opex", 0, "sent")] and _log() == []
    assert "đã quá hạn 5 ngày" in notify.discord_messages(lines[0][1])[0]


def test_dell_covered_by_opex_removed_source_or_kept_without_warranty(discord, lines, editor):  # noqa: F811
    _dell("COVERED", 30)
    editor.post("/api/spend/opex", json=_opex(endDate=(TODAY + 200 * DAY).isoformat(),
                                              assets=[{"serial": "COVERED", "vcenterKey": "vc1", "hostName": "h"}]))
    _dell("OLDSRC", 30, source="ome-gone")
    for tag, kw in (("NOCOVER", {"decision": "nocover"}), ("REMOVED", {"removed": True}),
                    ("LAPSED", {"decision": "nocover", "decision_until": TODAY - DAY})):
        _dell(tag, 30, name=f"host-{tag}")
        _add(DcAsset(asset_key=f"tag:{tag}", category="server", serial=tag, serial_key=tag, **kw))
    s = _run()
    assert (s["items"], s["sent"]) == (1, 1)
    assert lines[0][1][0].title == "1 máy chủ: LAPSED (host-LAPSED)"


def test_dell_same_end_date_is_one_line_one_log_each(discord, lines):
    for i in range(12):
        _dell(f"TAG{i:04d}", 30, name=f"esx{i:02d}", device=i)
    assert _run()["sent"] == 12
    (ln,), = [ls for _, ls in lines]
    assert ln.title.startswith("12 máy chủ: TAG0000 (esx00), ") and ln.title.endswith("TAG0009 (esx09), … và 2 máy khác")
    assert [r for r in _rlog() if r[2] == "sent"] == [("dell", 30, "sent")] * 12


def test_warranty_opex_is_silent_only_when_every_device_needs_no_renewal(discord, lines, editor):  # noqa: F811
    for sn, kw in (("OUT1", {"decision": "nocover"}), ("OUT2", {"removed": True}), ("IN1", {})):
        _add(DcAsset(asset_key=f"tag:{sn}", category="server", serial=sn, serial_key=sn, **kw))
    end = (TODAY + 30 * DAY).isoformat()

    def opex(*serials, **kw):
        assets = [{"serial": s, "vcenterKey": "vc1", "hostName": "h"} for s in serials]
        return editor.post("/api/spend/opex", json=_opex(endDate=end, assets=assets, **kw)).json()["code"]

    silent = opex("OUT1", "OUT2")
    expected = [opex("OUT1", "IN1"), opex("OUT1", "UNKNOWN"), opex(), opex("OUT1", categoryId=_cat_id("LIC_VMWARE"))]
    _run()
    assert sorted(_codes(lines)[0]) == sorted(expected) and silent not in _codes(lines)[0]


def test_mute_survives_a_new_end_date_until_unmuted(discord, lines):
    eid = _entitlement(30)
    _add(RenewalMute(source="entitlement", ref=str(eid), end_date=TODAY + 30 * DAY, muted_by="t"))
    s = _run()
    assert s["items"] == 0 and lines == [] and _rlog() == []
    db = SessionLocal()
    db.get(LicenseEntitlement, eid).valid_to += 365 * DAY
    db.commit()
    db.close()
    _run(NOW + 365 * DAY)
    assert lines == []
    db = SessionLocal()
    db.query(RenewalMute).delete()
    db.commit()
    db.close()
    _run(NOW + 365 * DAY)
    assert len(lines) == 1


def test_vsphere_eval_unused_long_expired_and_shared_key(discord, lines):
    _key(30, key="eval", is_eval=True)
    _key(30, key="unused", used=0)
    _key(-31, key="old")
    _key(60, key="shared", vc="vc1", tail="")
    _key(30, key="shared", vc="vc2", tail="")
    _run()
    (ln,), = [ls for _, ls in lines]
    assert (ln.days_left, ln.title) == (30, "nhiều key bị vCenter che")


def test_license_feature_off(admin, discord, lines):  # noqa: F811
    _entitlement(30)
    _key(30)
    assert admin.put("/api/settings/features", json={"features": {"license": False}}).status_code == 200
    try:
        assert _run()["items"] == 0 and lines == []
    finally:
        admin.put("/api/settings/features", json={"features": {"license": True}})


def test_failing_channel_is_retried_and_does_not_block(admin, discord, lines, monkeypatch):  # noqa: F811
    admin.post("/api/spend/admin/channels", json={"kind": "email", "name": "Mail", "recipients": "it@corp.example"})
    mails = []
    monkeypatch.setitem(notify.SENDERS, "email", lambda cfg, ch, ls, test=False: mails.append(len(ls)))

    def boom(url, ls, test=False):
        raise notify.NotifyError("Discord trả mã HTTP 500.")
    monkeypatch.setitem(notify.SENDERS, "discord", boom)
    _entitlement(10)
    for i in range(reminders.MAX_ATTEMPTS + 2):
        _run(NOW + dt.timedelta(minutes=15 * i))
    db = SessionLocal()
    attempts = sorted((r.status, r.attempts) for r in db.query(RenewalReminderLog).filter_by(threshold_days=30))
    db.close()
    assert attempts == [("failed", reminders.MAX_ATTEMPTS), ("sent", 1)] and mails == [1]


def test_email_line_nobody_receives_is_failed(admin, editor, monkeypatch):  # noqa: F811
    """Owner-only e-mail channel: the Opex line reaches its owner, the license line reaches nobody."""
    got = []
    monkeypatch.setattr(notify, "smtp_send", lambda cfg, to, *a: got.append(to[0]))
    admin.put("/api/spend/admin/smtp", json={"host": "smtp.corp.example", "fromAddr": "ico@corp.example"})
    admin.post("/api/spend/admin/channels", json={"kind": "email", "name": "Mail", "includeOwner": True})
    _entitlement(30)
    s = _run()
    assert (s["sent"], s["failed"]) == (0, 1) and got == []
    db = SessionLocal()
    assert "không có email phụ trách" in db.query(RenewalReminderLog).filter_by(status="failed").one().last_error
    db.close()
    editor.post("/api/spend/opex", json=_opex(startDate="2026-01-01", endDate=(TODAY + 30 * DAY).isoformat()))
    s = _run(NOW + dt.timedelta(minutes=15))
    assert (s["sent"], s["failed"]) == (1, 1) and got == ["a@corp.example"]
    assert _log()[-1] == (30, "sent", 1) and ("entitlement", 30, "failed") in _rlog()


@pytest.mark.parametrize("kind,url,limit", [
    ("teams", "https://x.webhook.office.com/webhookb2/abc", notify.TEAMS_LIMIT),
    ("slack", "https://hooks.slack.com/services/T0/B0/abc", notify.CHAT_LIMIT),
    ("telegram", "https://api.telegram.org/bot123456789:" + "A" * 35 + "/sendMessage", notify.CHAT_LIMIT),
])
def test_long_digest_is_split_without_losing_a_line(monkeypatch, kind, url, limit):
    ls = [ReminderLine(code=f"OPX{i:04d}", title="Gia hạn bảo hành máy chủ " * 3, vendor="", end_date="01/01/2027",
                       days_left=30, amount="", owner="", owner_email=None, link=None) for i in range(150)]
    posts = []
    monkeypatch.setattr(notify, "_post_json", lambda u, p: posts.append(p))
    kw = {"chat_id": "-100"} if kind == "telegram" else {}
    notify.SENDERS[kind](url, ls, **kw)
    if kind == "teams":
        texts = ["\n".join(b["text"] for b in p["attachments"][0]["content"]["body"]) for p in posts]
        assert max(len(json.dumps(p)) for p in posts) <= 28_000          # Teams refuses larger messages
    else:
        texts = [p["text"] for p in posts]
    assert len(posts) > 1 and all(len(t) <= limit for t in texts)
    assert [c for t in texts for c in re.findall(r"OPX\d{4}", t)] == [ln.code for ln in ls]
    assert "()" not in texts[0] and "—  " not in texts[0] and "Phụ trách" not in texts[0]

    def second_fails(u, p):
        if posts:
            raise notify.NotifyError("HTTP 429")
        posts.append(p)
    posts.clear()
    monkeypatch.setattr(notify, "_post_json", second_fails)
    with pytest.raises(notify.PartialDelivery) as e:
        notify.SENDERS[kind](url, ls, **kw)
    first = re.findall(r"OPX\d{4}", texts[0])
    assert e.value.unreached == ls[len(first):]          # only what nobody received is retried


def test_log_api_merges_both_tables_and_retries_the_right_one(admin, editor, monkeypatch):  # noqa: F811
    def boom(url, ls, test=False):
        raise notify.NotifyError("HTTP 500")
    monkeypatch.setitem(notify.SENDERS, "discord", boom)
    cid = admin.post("/api/spend/admin/channels", json={"kind": "discord", "name": "D", "webhookUrl": WEBHOOK}).json()["id"]
    editor.post("/api/spend/opex", json=_opex(startDate="2026-01-01", endDate=(TODAY + 80 * DAY).isoformat()))
    _entitlement(80)
    _run()
    log = admin.get("/api/spend/admin/reminders").json()
    assert log["counts"] == {"failed": 2} and sorted((r["log"], r["code"][:3]) for r in log["items"]) == [("opex", "OPX"), ("renewal", "Lic")]
    assert len(admin.get("/api/spend/admin/reminders?limit=1").json()["items"]) == 1
    row = next(r for r in log["items"] if r["log"] == "renewal")
    assert admin.post(f"/api/spend/admin/reminders/{row['id']}/retry?log=bad").status_code == 422
    db = SessionLocal()
    db.query(RenewalReminderLog).update({RenewalReminderLog.attempts: reminders.MAX_ATTEMPTS})
    db.commit()
    assert admin.post(f"/api/spend/admin/reminders/{row['id']}/retry?log=renewal").status_code == 200
    assert db.query(RenewalReminderLog.attempts).scalar() == 0
    db.close()
    assert admin.delete(f"/api/spend/admin/channels/{cid}").status_code == 200
    assert _rlog() == [] and _log() == []


def test_second_part_failure_is_retried_alone(admin, monkeypatch):  # noqa: F811
    """90 identical lines: the parts that went out are not repeated, the rest goes with the next run."""
    admin.post("/api/spend/admin/channels", json={"kind": "discord", "name": "D", "webhookUrl": WEBHOOK})
    for _ in range(90):
        _entitlement(80)
    posts, broken = [], [True]

    def post(url, payload):
        if posts and broken[0]:
            raise notify.NotifyError("HTTP 429")
        posts.append(payload["content"].count("• "))
    monkeypatch.setattr(notify, "_post_json", post)
    s = _run()
    assert 0 < posts[0] < 90 and (s["sent"], s["failed"]) == (posts[0], 90 - posts[0])
    broken[0] = False
    s = _run(NOW + dt.timedelta(minutes=15))
    assert s["failed"] == 0 and sum(posts) == 90
    assert _run(NOW + dt.timedelta(minutes=30))["sent"] == 0 and sum(posts) == 90
