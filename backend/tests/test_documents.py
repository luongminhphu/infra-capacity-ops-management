"""Document register: one code per report, printed on every PDF page; an administrator edits it; a report never fails because of it."""
import io
import pathlib
import re

import pdfplumber
import pytest

from app import exports, report_pdf
from app.database import SessionLocal
from app.documents import service
from app.documents.models import ControlledDocument
from app.documents.registry import AREAS, CLASSIFICATIONS, DEFAULTS, KINDS
from app.models import AuditLog
from app.pdf_kit import html_to_pdf_bytes, report_page
from test_spend_opex import admin, app_  # noqa: F401,F811  (fixtures)

APP = pathlib.Path(service.__file__).resolve().parents[1]
URL = "/api/settings/documents"


@pytest.fixture(autouse=True)
def _empty_register(app_):  # noqa: F811
    def wipe():
        with SessionLocal() as db:
            db.query(ControlledDocument).delete()
            db.commit()
        service.invalidate()
    wipe()
    yield
    wipe()


def _put(c, key, **k):
    return c.put(f"{URL}/{key}", json={"code": DEFAULTS[key].code, "version": "0.1", "classification": "restricted", **k})


def test_every_export_names_its_document():
    assert all("doc" in e for e in exports.EXPORTS), "add `doc` (documents/registry.py key, None = data file)"
    assert {e["doc"] for e in exports.EXPORTS} - {None} == set(DEFAULTS)
    assert not [e["id"] for e in exports.EXPORTS if e["format"] == "pdf" and not e["doc"]]


def test_default_codes_follow_the_rule_and_are_unique():
    codes = [d.code for d in DEFAULTS.values()]
    assert len(set(codes)) == len(codes)
    for d in DEFAULTS.values():
        org, kind, area, no = d.code.split("-")
        assert org == "ITD" and kind in KINDS and area in AREAS and re.fullmatch(r"\d\d", no) and d.classification in CLASSIFICATIONS


def test_every_report_module_uses_the_common_frame():
    for f in APP.glob("report_*.py"):
        s = f.read_text(encoding="utf-8")
        assert "Infrastructure Capacity Ops" not in s and "cover-header" not in s, f.name
        if "<!DOCTYPE html>" in s and f.name != "report_pdf.py":
            assert "frame(" in s or "build_doc(" in s, f"{f.name}: no document code"


def test_head_and_foot_of_a_page():
    body = "<p>nội dung</p>" + '<div style="break-before:page">trang hai</div>'
    with pdfplumber.open(io.BytesIO(html_to_pdf_bytes(report_page("vcaccess", "Quyền &amp; vai trò", "<span>Kỳ: <b>1</b></span>", body, "10:00 26/12/2026")))) as pdf:
        one, two = (p.extract_text() for p in pdf.pages)
    assert "Quyền & vai trò" in one and "ITD-BC-AT-02" in one and "0.1" in one
    assert "Quyền & vai trò · ITD-BC-AT-02" in two                       # running title from page 2
    for n, text in ((1, one), (2, two)):
        assert "BẢO MẬT" in text and f"Trang {n} / 2" in text and "Tạo từ ICO lúc 10:00 26/12/2026" in text


def test_a_code_nobody_gave_is_a_dotted_line_and_values_are_escaped():
    doc = {"numbered": True, "code": None, "version": "1.0", "classification": "NỘI BỘ", "logo": 'x" onerror="1'}
    head = report_pdf.report_head(doc, "T")
    assert "Mã tài liệu: <span class=\"dots\">" in head and '" onerror="' not in head
    assert "<b>&lt;b&gt;</b>" in report_pdf.report_head({**doc, "code": "<b>"}, "T")
    assert "Mã tài liệu" not in report_pdf.report_head({**doc, "numbered": False}, "T")
    assert "</style>" not in report_pdf._base_css("</style>", "now", {**doc, "classification": "</style>"})


def test_edit_shows_on_the_next_report_and_is_audited(admin):  # noqa: F811
    assert service.frame("monthly")["code"] == "ITD-BC-HT-01"
    r = _put(admin, "monthly", code=" itd-bc-ht-99 ", version="1.0", classification="public")
    assert r.status_code == 200 and r.json()["code"] == "ITD-BC-HT-99"
    assert {k: v for k, v in service.frame("monthly").items() if k != "logo"} == {"numbered": True, "code": "ITD-BC-HT-99", "version": "1.0", "classification": "CÔNG KHAI", "signers": list(DEFAULTS["monthly"].signers)}
    item = next(d for d in admin.get(URL).json()["items"] if d["reportKey"] == "monthly")
    assert item["edited"] and item["classification"] == "public"
    d = DEFAULTS["monthly"]
    back = _put(admin, "monthly", code=d.code, version="0.1", classification=d.classification)      # undo: no row is kept
    assert back.status_code == 200 and not back.json()["edited"]
    with SessionLocal() as db:
        assert db.query(ControlledDocument).count() == 0
        assert db.query(AuditLog).filter_by(action="documents.update").count() >= 1


def test_bad_values_and_a_taken_code(admin):  # noqa: F811
    assert admin.put(f"{URL}/nope", json={"version": "1.0", "classification": "public"}).status_code == 404
    assert _put(admin, "monthly", code="MÃ 1").status_code == 400
    assert _put(admin, "monthly", version="v1").status_code == 400
    assert _put(admin, "monthly", classification="secret").status_code == 400
    r = _put(admin, "monthly", code="ITD-BC-HT-02")                      # the default of "capacity", nobody edited it
    assert r.status_code == 409 and "Capacity" in r.json()["detail"]
    assert _put(admin, "monthly", code="").json()["code"] is None         # no code yet
    assert _put(admin, "capacity", code="").json()["code"] is None        # two documents without a code are fine


def test_only_an_administrator(app_):  # noqa: F811
    from fastapi.testclient import TestClient
    with TestClient(app_) as c:
        assert c.get(URL).status_code == 401 and _put(c, "monthly").status_code in (401, 403)


def test_a_report_comes_out_when_the_register_cannot_be_read(monkeypatch):
    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(service, "SessionLocal", broken)
    service.invalidate()
    monkeypatch.setitem(service._cache, "docs", None)
    assert service.frame("dr")["code"] == "ITD-BC-BK-04"
    assert service.frame(None)["numbered"] is False


def test_sizing_keeps_what_was_typed_else_the_register(admin):  # noqa: F811
    from app.report_sizing_full import build_doc
    assert _put(admin, "sizing", code="HSC-SZ-01", version="2.0").status_code == 200
    got = lambda **k: (lambda d: (d["code"], d["version"]))(build_doc("26/12/2026", **k))  # noqa: E731
    assert got() == got(version="1.0") == ("HSC-SZ-01", "2.0")            # "1.0" alone = the old default of a saved scenario
    assert got(document_code="KH-1", version="1.0") == ("KH-1", "1.0") and got(version="3.0")[1] == "3.0"


def test_a_pdf_worker_stays_free_of_the_database():
    import subprocess
    import sys
    code = "import sys, app.report_pdf; sys.exit('sqlalchemy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=APP.parent).returncode == 0


def test_a_long_title_keeps_to_one_line_of_the_margin():
    css = report_pdf._base_css("Kế hoạch " * 40, "now", service.frame("rollout"))
    line = next(x for x in css.splitlines() if "@top-right" in x and "content: none" not in x)
    assert "…" in line and "ITD-BC-HT-07" in line and len(line) < 330


def test_only_reports_of_the_common_page_can_carry_signatures():
    used = {k for f in APP.glob("report_*.py") for k in re.findall(r'report_page\(\s*"([a-z-]+)"', f.read_text(encoding="utf-8"))}
    assert {k for k, d in DEFAULTS.items() if d.signers is not None} == used - {"rack-elevation", "vendor-quote"}      # a drawing, a vendor's own quote


def test_signature_block_follows_the_register(admin):  # noqa: F811
    page = lambda key: report_page(key, "T", "", "", "now")  # noqa: E731
    assert "Giám đốc IT, FAD" in page("dc-aged") and "sign-room\"" not in page("dr")
    r = _put(admin, "dr", classification="restricted", signers=[" Trưởng phòng  Hạ tầng ", "", "<b>x | y"])
    assert r.json()["signers"] == ["Trưởng phòng Hạ tầng", "<b>x y"]
    assert "&lt;b&gt;x y" in page("dr") and page("dr").count('<div class="sign-room">') == 2
    assert _put(admin, "dr", version="0.2").json()["signers"] == ["Trưởng phòng Hạ tầng", "<b>x y"]          # an older page sends no roles: kept
    none = _put(admin, "monthly", classification="internal", signers=[]).json()
    assert none["signers"] == [] and none["edited"] and '<div class="sign-room">' not in page("monthly")
    back = _put(admin, "monthly", classification="internal", signers=list(DEFAULTS["monthly"].signers)).json()
    assert not back["edited"] and back["signers"] == list(DEFAULTS["monthly"].signers)
    assert _put(admin, "dr", signers=["a"] * 5).status_code == 400 and _put(admin, "dr", signers=["x" * 61]).status_code == 400
    assert _put(admin, "sizing", signers=["a"]).status_code == 400                                             # draws its own
    items = {d["reportKey"]: d["signers"] for d in admin.get(URL).json()["items"]}
    assert items["sizing"] is None and items["infra"] == [] and items["review"][1] == "Trưởng phòng An toàn thông tin"
