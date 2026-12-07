import json
from sqlalchemy.exc import IntegrityError
import pytest
from fastapi import HTTPException

from app.database import Base, SessionLocal, engine
from app.spend import codes
from app.spend.doc_bundles import CATEGORIES, merge_batches, validate_segments
from app.spend.models import DocBundle, DocItem, DocLink, SpendFile


@pytest.fixture()
def db():
    Base.metadata.create_all(engine)
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()


def seg(a, b, cat="invoice", **kw):
    return {"pageFrom": a, "pageTo": b, "category": cat, **kw}


def test_categories():
    assert len(CATEGORIES) == 12 and CATEGORIES["invoice"] == "Hóa đơn"


def test_validate_segments():
    assert validate_segments([seg(1, 3), seg(4, 8), seg(9, 12)], 12) == []
    assert validate_segments([seg(1, 5), seg(4, 12)], 12) == ["Trang 4-5 bị chồng giữa hai tài liệu"]
    assert validate_segments([seg(1, 5), seg(7, 12)], 12) == ["Trang 6-6 chưa thuộc tài liệu nào"]
    assert validate_segments([seg(1, 5)], 12) == ["Trang 6-12 chưa thuộc tài liệu nào"]
    assert validate_segments([seg(1, 13)], 12) == ["Trang 1-13 nằm ngoài phạm vi 1-12"]


def test_merge_different_invoices_not_joined():
    b1 = (1, [seg(1, 10, "contract"), seg(11, 30, docNumber="001")])
    b2 = (30, [seg(1, 3, docNumber="002"), seg(4, 26, "acceptance")])      # pages 30-32, 33-55
    out = merge_batches([b1, b2])
    assert [(s["pageFrom"], s["pageTo"], s.get("docNumber")) for s in out[:3]] == [
        (1, 10, None), (11, 30, "001"), (31, 32, "002")]
    assert out[3]["pageFrom"] == 33 and out[3]["pageTo"] == 55
    assert validate_segments(out, 55) == []


def test_merge_continues_previous():
    b1 = (1, [seg(1, 30, "contract")])
    b2 = (30, [seg(1, 10, "contract", continuesPrevious=True)])
    out = merge_batches([b1, b2])
    assert len(out) == 1 and out[0]["pageTo"] == 39


def test_merge_same_doc_number():
    out = merge_batches([(1, [seg(1, 30, docNumber="9")]), (30, [seg(1, 5, docNumber="9")])])
    assert len(out) == 1 and out[0]["pageTo"] == 34


def _bundle(db):
    f = SpendFile(storage_key="k1", sha256="0" * 64, size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t")
    db.add(f)
    db.flush()
    b = DocBundle(code=codes.next_code(db, "doc_bundle", 2026), title="x", file_id=f.id, page_count=12, created_by="t")
    db.add(b)
    db.flush()
    return b


def test_models(db):
    b = _bundle(db)
    assert b.code.startswith("HSCT-2026-")
    db.add(DocItem(bundle_id=b.id, seq=1, category="invoice", page_from=1, page_to=4, amount=10))
    db.flush()
    with pytest.raises(IntegrityError):                                 # a document needs a bundle or a project (P-03)
        with db.begin_nested():
            db.add(DocItem(bundle_id=None, seq=1, category="other"))
            db.flush()
    for bad in (dict(category="zzz"), dict(page_from=5, page_to=4), dict(page_from=2), dict(amount=-1)):
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(DocItem(bundle_id=b.id, seq=9, **{"category": "other", **bad}))
                db.flush()
    with pytest.raises(IntegrityError):                                 # unique (bundle, seq)
        with db.begin_nested():
            db.add(DocItem(bundle_id=b.id, seq=1, category="other"))
            db.flush()


def test_link_exactly_one(db):
    b = _bundle(db)
    for kw in ({}, {"project_id": 1, "contract_id": 1}):
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(DocLink(bundle_id=b.id, **kw))
                db.flush()


def test_superseded_item_frees_seq(db):
    import datetime as dt
    b = _bundle(db)
    db.add(DocItem(bundle_id=b.id, seq=1, category="other", superseded_at=dt.datetime(2026, 1, 1)))
    db.add(DocItem(bundle_id=b.id, seq=1, category="other"))            # current item with the same seq is fine
    db.flush()


def test_link_check_has_no_boolean_sum():
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable
    ddl = str(CreateTable(DocLink.__table__).compile(dialect=postgresql.dialect()))
    assert "IS NOT NULL) +" not in ddl and ddl.count("CASE WHEN") == 5 and "= 1" in ddl
    ddl_items = str(CreateTable(DocItem.__table__).compile(dialect=postgresql.dialect()))
    assert "ai_run_id" not in ddl_items and "superseded_at" in ddl_items


def test_fit_ai_rows_cuts_around_manual_and_fills_gaps():
    from app.spend.doc_bundles import _ai_row, fit_ai_rows
    kept = [{"pageFrom": 1, "pageTo": 2, "category": "contract", "source": "manual"}]
    fresh = [_ai_row(seg(1, 3, "invoice"), 8), _ai_row(seg(4, 6, "cq"), 8)]
    rows, adjusted = fit_ai_rows(fresh, kept, 8)
    assert adjusted and sorted((r["pageFrom"], r["pageTo"], r["category"]) for r in rows) == [(3, 3, "invoice"), (4, 6, "cq"), (7, 8, "other")]


def test_ai_row_drops_only_the_bad_field():
    from app.spend.doc_bundles import _ai_row
    r = _ai_row(seg(1, 2, "invoice", amount="abc", title="Hóa đơn", docNumber="07"), 4)
    assert r["amount"] is None and r["title"] == "Hóa đơn" and r["doc_number"] == "07"
    assert _ai_row(seg(1, 9, "invoice"), 4) is None and _ai_row(seg(1, 2, "zzz"), 4) is None


def test_row_amount_accepts_vi_vn_text():
    from app.spend.doc_bundles import _row
    base = {"category": "invoice", "pageFrom": 1, "pageTo": 2}
    for raw, want in (("412.000.000", 412_000_000), ("1.234.567", 1_234_567), (5_000, 5_000), ("", None), (None, None)):
        assert _row({**base, "amount": raw}, 4)["amount"] == want
    for bad in ("1.234,5", "abc", "-5"):
        with pytest.raises(HTTPException):
            _row({**base, "amount": bad}, 4)


def test_item_fields_dedupes_serials_before_the_limit():
    from app.spend.doc_bundles import item_fields
    f = item_fields({"category": "invoice", "serials": ["ab-12 ", "AB12", " ", "CD34", "ab.12"]}, 2)
    assert json.loads(f["serials"]) == ["ab-12", "CD34"]       # first spelling kept; 5 typed, 2 distinct = within the limit of 2
    with pytest.raises(HTTPException):
        item_fields({"category": "invoice", "serials": ["A1B2", "C3D4", "E5F6"]}, 2)


def test_item_fields_serial_types():
    from app.spend.doc_bundles import item_fields
    assert json.loads(item_fields({"category": "invoice", "serials": [None, "A1"]})["serials"]) == ["A1"]
    with pytest.raises(HTTPException) as e:
        item_fields({"category": "invoice", "serials": [{"a": 1}]})
    assert e.value.status_code == 400
