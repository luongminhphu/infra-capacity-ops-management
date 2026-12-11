"""Nháp email thông báo bảo trì (prechange/mail.py + GET /api/prechange/mail-drafts): owners, Cc, escape, quyền."""
import datetime as dt
import email
import io
import zipfile
from email import policy

import pytest

from app.prechange import mail, service
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

T0 = dt.datetime(2026, 12, 12, 15, 0)             # 22:00 VN


def S(i, code, owner, deputy=None, support=()):
    return {"id": i, "code": code, "name": f"Sys {i}", "ownerEmail": owner, "ownerName": f"Owner {owner[0].upper()}" if owner else None,
            "deputyEmail": deputy, "supportEmails": list(support)}


def VM(name, ip, system, on=True):
    return {"vm": name, "ip": ip, "system": system, "powerOn": on}


REPORT = {"target": {"type": "host", "vcenterKey": "vct", "name": "esxA", "id": "host:vct:esxA"}, "from": T0, "to": T0 + dt.timedelta(hours=4),
          "verdict": {"code": "stop", "label": "Không nên làm"},
          "systems": [S(1, "SYS-1", "a@x.vn"), S(2, "SYS-2", "A@x.vn", deputy="d@x.vn"), S(3, "SYS-3", "b@x.vn", "d@x.vn", ("s1@x.vn", "s2@x.vn", "b@x.vn", "S1@x.vn")),
                      S(4, "SYS-4", None)],
          "vms": [VM("vm-a1", "10.0.0.1", 1), VM("vm-a2", "10.0.0.2", 2, on=False), VM("<script>x</script>", "10.0.0.3", 3), VM("vm-none", "10.0.0.9", 4)]}
REPORT["recipients"] = mail.recipients(REPORT)


@pytest.fixture()
def canned(monkeypatch):
    monkeypatch.setattr(service, "report", lambda db, t, start=None, end=None, now=None: REPORT)


def _msg(data):
    return email.message_from_bytes(data, policy=policy.default)


def test_two_owners_cc_and_escape(app_, admin, canned):  # noqa: F811
    r = admin.get("/api/prechange/mail-drafts?t=host:vct:esxA&owner=B@x.vn")
    assert r.status_code == 200 and r.headers["content-disposition"].startswith('attachment; filename="bao-tri-esxa-b.eml"')
    m = _msg(r.content)
    assert m["X-Unsent"] == "1" and m["To"] == "b@x.vn" and m["Cc"] == "d@x.vn, s1@x.vn, s2@x.vn"
    assert m["Subject"] == "[ICO] Thông báo bảo trì host esxA — 12/12/2026 22:00 → 13/12/2026 02:00"
    text, html = m.get_body(("plain",)).get_content(), m.get_body(("html",)).get_content()
    assert "<script>x</script>" in text and "10.0.0.3" in text and "vm-a1" not in text and "Không nên làm" not in text
    assert "&lt;script&gt;x&lt;/script&gt;" in html and "<script>" not in html and list(m.iter_attachments()) == []
    a = _msg(admin.get("/api/prechange/mail-drafts?t=host:vct:esxA&owner=a@x.vn").content)       # two systems of A, deputy D from the second
    assert a["Cc"] == "d@x.vn"
    body = a.get_body(("plain",)).get_content()
    assert "vm-a1" in body and "vm-a2" in body and "Tắt" in body and "vm-none" not in body


def test_zip_and_errors(app_, admin, canned, monkeypatch):  # noqa: F811
    r = admin.get("/api/prechange/mail-drafts?t=host:vct:esxA")
    assert r.status_code == 200 and "bao-tri-esxa.zip" in r.headers["content-disposition"]
    assert sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist()) == ["bao-tri-esxa-a.eml", "bao-tri-esxa-b.eml"]
    assert admin.get("/api/prechange/mail-drafts?t=host:vct:esxA&owner=zz@x.vn").status_code == 404
    monkeypatch.setattr(service, "report", lambda *a, **k: {**REPORT, "recipients": []})
    r = admin.get("/api/prechange/mail-drafts?t=host:vct:esxA")
    assert r.status_code == 422 and r.json()["detail"] == "Không có owner nào để gửi."


def test_viewer_cannot_download_but_reads_report(app_, canned):  # noqa: F811
    v = _login(app_, "viewer1")
    assert v.get("/api/prechange/mail-drafts?t=host:vct:esxA").status_code == 403
    assert v.get("/api/prechange?t=host:vct:esxA").status_code == 200
    assert v.get("/api/prechange/recipients?t=host:vct:esxA").status_code == 404           # folded into /api/prechange (key "recipients")


def test_subject_cuts_long_name():
    rep = {**REPORT, "target": {**REPORT["target"], "name": "x" * 300}}
    subject = mail.render(rep, mail.recipients(rep)[0], "S")[0]
    assert "x" * 120 in subject and "x" * 121 not in subject
