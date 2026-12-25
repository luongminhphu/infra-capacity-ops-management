"""The common look of the e-mails (shared/mail_frame.py): escaping, logo, classification, links."""
import base64
import email
import io
from email import policy
from types import SimpleNamespace

import pytest
from PIL import Image

from app import inbox, ops_alerts
from app.config import get_settings
from app.owners.mail_drafts import build_eml
from app.shared import mail_frame as mf
from app.shared import mailer
from app.spend import notify

BAD = '<b onclick="x">x'
CFG = mailer.SmtpSettings("h", 25, "none", "", "", "ico@corp.example")


def _png(size=(900, 300)):
    buf = io.BytesIO()
    Image.new("RGB", size, "#074B9B").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@pytest.fixture()
def logo(monkeypatch):
    from app.documents import service
    real = service.frame

    def use(value):
        monkeypatch.setattr(service, "frame", lambda key: {**real(key), "logo": value})
    return use


def test_every_helper_escapes_text_and_keeps_its_own_markup():
    html = mf.page(BAD, BAD, [mf.p(BAD, mf.b(BAD)), mf.h2(BAD), mf.ul([BAD]), mf.pill("crit", BAD), mf.table([BAD], [[BAD], [mf.vm(BAD, BAD, BAD)]])], BAD)
    assert "<b onclick" not in html and html.count("&lt;b onclick=&quot;x&quot;&gt;x") == 14          # title twice (<title> + heading), kind, …
    assert mf.esc("a\n96 %") == "a<br>96\u00a0%"
    assert "chưa có IP" in mf.vm("vm-1")
    assert mf.link(BAD, "javascript:alert(1)") == mf.esc(BAD)


def test_a_wide_table_names_each_value_for_a_phone():
    row = ("vm-1", "10.0.0.1", "SYS-1", "Bật")
    assert 'class="l"' not in mf.table(("VM", "IP", "Hệ thống"), [row[:3]])
    assert mf.table(("VM", "IP", "Hệ thống", "Nguồn"), [row]).count('class="l"') == 4


def test_page_carries_the_classification_of_its_document():
    from app.documents.service import frame
    for key in (None, "monthly", "dc-aged"):
        assert f"Phân loại: {frame(key)['classification']}</b>" in mf.page("K", "T", [], doc=key)


def test_button_needs_an_http_public_url(monkeypatch):
    for base, there in (("https://ico.corp.example", True), ("", False), ("javascript:x", False)):
        monkeypatch.setattr(type(get_settings()), "public_base", lambda self, b=base: b)
        assert ("https://ico.corp.example/#/incidents" in mf.button("Mở", "/#/incidents")) is there


@pytest.mark.parametrize("build", [lambda h: mailer.build_message(CFG, ["a@corp.example"], "S", "text", h, [("a.pdf", b"%PDF-", "application/pdf")]),
                                   lambda h: email.message_from_bytes(build_eml("a@corp.example", [], "S", "text", h, None, [(b"%PDF-", "application", "pdf", "a.pdf")]),
                                                                      policy=policy.default)])
def test_logo_is_an_inline_picture_and_the_attachment_stays(logo, build):
    logo(_png())
    msg = build(mf.page("K", "T", [mf.p("x")]))
    html = msg.get_body(("html",)).get_content()
    assert 'src="cid:ico-logo" width="120" height="40"' in html and "data:" not in html
    pic = next(p for p in msg.walk() if p.get_content_type() == "image/png")
    assert pic["Content-ID"] == "<ico-logo>" and Image.open(io.BytesIO(pic.get_content())).size == (600, 200)
    assert [a.get_filename() for a in msg.iter_attachments()] == ["a.pdf"]
    assert msg.get_body(("plain",)).get_content().strip() == "text"


@pytest.mark.parametrize("value", [None, "", "data:image/svg+xml;base64,PHN2Zy8+", "data:image/png;base64,AAAA", "junk"])
def test_a_missing_or_broken_logo_leaves_the_name(logo, value):
    logo(value)
    msg = mailer.build_message(CFG, ["a@corp.example"], "S", "text", mf.page("K", "T", []))
    assert mf.LOGO in msg.get_body(("html",)).get_content() and not [p for p in msg.walk() if p.get_content_maintype() == "image"]


def test_alert_mail_has_level_and_ip_but_no_more_than_the_text_part():
    new = [inbox.item("infra", "crit", "k1", BAD, "chi tiết 1", facts=[{"label": "IP", "value": "10.1.2.3"}]),
           inbox.item("spend", "bad", "k2", "Hợp đồng", "1.000.000 đ")]
    html = ops_alerts.mail_html(new, [SimpleNamespace(title="Đã xong", key="infra:x", source="infra")])
    assert "2 cảnh báo mới, 1 cảnh báo đã hết" in html and "&lt;b onclick" in html and "<b onclick" not in html
    assert "IP 10.1.2.3" in html and "chi tiết 1" not in html and "1.000.000" not in html
    assert "VƯỢT NGƯỠNG" in html and "ĐÃ HẾT" in html


def test_reminder_mail_escapes_and_links_only_http():
    ln = notify.ReminderLine(**{**{f: "" for f in notify.ReminderLine.__dataclass_fields__}, "code": BAD, "title": BAD, "days_left": 3, "link": "https://ico/#/x"})
    html = notify.email_content([ln])[2]
    assert "<b onclick" not in html and 'href="https://ico/#/x"' in html
