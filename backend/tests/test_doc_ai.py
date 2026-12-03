"""Hồ sơ chứng từ DB-03: AI doc_split — batching, offset merge, fallback, untrusted answers. Transport is faked."""
import io
import json
from types import SimpleNamespace as NS

import pypdfium2 as pdfium
import pytest

from app import ai_platform
from app.database import SessionLocal
from app.models import AiCache, AiRun
from app.spend import ai as transport
from app.spend import doc_ai
from app.spend.models import SpendAiConfig

from test_ai_platform import KEY
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)


def make_pdf(n):
    d = pdfium.PdfDocument.new()
    for _ in range(n):
        d.new_page(200, 200)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def seg(a, b, cat, **kw):
    return {"from": a, "to": b, "category": cat, "title": "T", "docNumber": "", "issuedOn": "", "vendor": "", "amount": "",
            "serials": [], "continuesPrevious": False, "confidence": "high", **kw}


@pytest.fixture()
def db(app_):
    s = SessionLocal()
    for m in (AiRun, AiCache, SpendAiConfig):
        s.query(m).delete()
    s.commit()
    yield s
    s.close()


def _enable(admin, on=True):
    r = admin.put("/api/admin/ai", json={"provider": "anthropic", "apiKey": KEY, "allowExternal": True, "tasks": {"doc_split": on}})
    assert r.status_code == 200, r.text


def _script(monkeypatch, answers):
    sent, it = [], iter(answers)

    def fake(cfg, key, system, pdf, instruction, schema, max_tokens):
        sent.append(pdf)
        ai_platform.note_usage(NS(model="claude-opus-5-5", usage=NS(input_tokens=1000, output_tokens=100)))
        return json.dumps({"segments": next(it)})
    monkeypatch.setattr(transport, "PDF_JSON_CALL", fake)
    return sent


def test_off_by_default_is_one_other_segment(db, admin):
    assert doc_ai.enabled(db) is False
    segs, note = doc_ai.analyze(db, None, make_pdf(3), 3)
    assert note and [(s["pageFrom"], s["pageTo"], s["category"]) for s in segs] == [(1, 3, "other")]
    _enable(admin)
    assert doc_ai.enabled(db) is True


def test_two_batches_merge_with_offset(db, admin, monkeypatch):
    _enable(admin)
    pdf = make_pdf(40)
    sent = _script(monkeypatch, [
        [seg(1, 10, "invoice", docNumber="INV-1", amount="1.500.000"), seg(11, 30, "contract", docNumber="HD-9")],
        [seg(1, 1, "contract", continuesPrevious=True), seg(2, 11, "handover", issuedOn="2026-11-30", serials=["SN1", 5])],
    ])
    segs, note = doc_ai.analyze(db, None, pdf, 40)
    assert note is None and len(sent) == 2
    assert [(s["pageFrom"], s["pageTo"], s["category"]) for s in segs] == [(1, 10, "invoice"), (11, 30, "contract"), (31, 40, "handover")]
    assert segs[0]["amount"] == 1_500_000 and segs[2]["issuedOn"] == "2026-11-30" and segs[2]["serials"] == ["SN1"]
    assert segs[0]["source"] == "ai"
    again, _ = doc_ai.analyze(db, None, pdf, 40)                     # same batches: cache, no new call
    assert len(sent) == 2 and again == segs


def test_garbage_answer_cleaned_or_rejected(db, admin, monkeypatch):
    _enable(admin)
    _script(monkeypatch, [[seg("1", 2, "invoice"), seg(2, 99, "invoice"), "x",
                           seg(1, 3, "bogus", amount="abc", issuedOn="31/12", confidence="sure", title="a" * 999)]])
    segs, note = doc_ai.analyze(db, None, make_pdf(3), 3)
    assert note is None and len(segs) == 1
    s = segs[0]
    assert (s["category"], s["amount"], s["issuedOn"], s["confidence"], len(s["title"])) == ("other", None, None, "low", 200)
    _script(monkeypatch, [[seg(1, 2, "invoice")]])                              # page 3 uncovered -> fallback
    db.query(AiCache).delete()
    db.commit()
    segs, note = doc_ai.analyze(db, None, make_pdf(3), 3)
    assert note and "chưa thuộc tài liệu nào" in note and [(s["pageFrom"], s["pageTo"]) for s in segs] == [(1, 3)]
