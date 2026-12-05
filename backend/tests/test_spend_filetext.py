"""spend/filetext: sandboxed text extraction of Chi phí files, leader tick, purge cleanup."""
import datetime as dt
import io

import pytest
from weasyprint import HTML

from app.shared.blobstore import BlobError, BlobNotFound
from app.spend import contracts, files, filetext
from app.spend.models import CapexProject, Contract, ContractVersion, SpendFile, SpendFileText
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _docx() -> bytes:
    import docx
    d = docx.Document()
    d.add_paragraph("Hợp đồng bảo trì")
    d.add_table(rows=1, cols=2).rows[0].cells[1].text = "Ô bảng 42"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _xlsx() -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["Mã", "Số tiền"])
    wb.active.append(["ABC", 1500])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_extract_each_format():
    pdf = HTML(string="<p>Invoice INV-2026-77</p>").write_pdf()
    r = filetext.extract(pdf, PDF)
    assert r["status"] == "ok" and "INV-2026-77" in r["text"] and r["pages"] == 1
    r = filetext.extract(_docx(), DOCX)
    assert r["status"] == "ok" and "Hợp đồng bảo trì" in r["text"] and "Ô bảng 42" in r["text"]
    r = filetext.extract(_xlsx(), XLSX)
    assert r["status"] == "ok" and "ABC 1500" in r["text"]


def test_extract_empty_and_garbage():
    assert filetext.extract(HTML(string="<div></div>").write_pdf(), PDF)["status"] == "empty"
    assert filetext.extract(b"not a pdf at all", PDF)["status"] == "error"
    assert filetext.extract(b"not a zip", DOCX)["status"] == "error"


def _file(db, i, data, mime=PDF, **kw):
    f = SpendFile(storage_key=f"k{i}", sha256="0" * 64, size_bytes=len(data), mime=mime, original_name=f"a{i}", uploaded_by="t", **kw)
    db.add(f)
    db.commit()
    return f


@pytest.fixture()
def blobs(monkeypatch):
    store = {}

    def read(row):
        if row.storage_key not in store:
            raise BlobNotFound()
        return store[row.storage_key]
    monkeypatch.setattr(files, "read_bytes", read)
    return store


def test_tick_batches_and_is_idempotent(db, blobs):  # noqa: F811
    pdf = HTML(string="<p>hello</p>").write_pdf()
    for i in range(filetext.BATCH + 2):
        blobs[f"k{i}"] = pdf
        _file(db, i, pdf)
    _file(db, 99, pdf, purged_at=dt.datetime.utcnow())          # purged: never read
    _file(db, 100, pdf)                                         # blob missing
    assert filetext.tick(db) == {"done": filetext.BATCH, "failed": 1}      # newest first: the missing blob is in this batch
    assert filetext.tick(db) == {"done": 3, "failed": 0}
    assert filetext.tick(db) is None
    assert db.query(SpendFileText).count() == filetext.BATCH + 3
    missing = db.query(SpendFileText).join(SpendFile).filter(SpendFile.storage_key == "k100").one()
    assert missing.status == "error" and missing.error == "Không đọc được file trong kho."
    ok = db.query(SpendFileText).filter_by(status="ok").first()
    assert ok.text_norm and "hello" in ok.text_norm


def test_store_outage_writes_nothing_and_bad_file_does_not_block(db, blobs, monkeypatch):  # noqa: F811
    pdf = HTML(string="<p>hello</p>").write_pdf()
    for i in range(3):
        blobs[f"k{i}"] = pdf
        _file(db, i, pdf)

    def down(row):
        raise BlobError()
    monkeypatch.setattr(files, "read_bytes", down)
    assert filetext.tick(db) == {"done": 0, "failed": 0}       # outage: no rows, retried next round
    assert db.query(SpendFileText).count() == 0
    monkeypatch.setattr(files, "read_bytes", lambda row: blobs[row.storage_key])
    real, calls = filetext.extract, []

    def flaky(data, mime):          # the first file read (newest) crashes the extractor
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real(data, mime)
    monkeypatch.setattr(filetext, "extract", flaky)
    assert filetext.tick(db) == {"done": 3, "failed": 1}       # newest (k2) fails, the two older ones still get their text
    assert db.query(SpendFileText).filter_by(status="ok").count() == 2


def test_purge_and_cascade_delete(db, blobs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(files, "remove", lambda f: None)
    blobs.update(k1=_xlsx(), k2=_xlsx())
    f1, f2 = _file(db, 1, b"x", XLSX), _file(db, 2, b"x", XLSX)
    p = CapexProject(code="P-1", fiscal_year=2026, name="p", created_by="t")
    db.add(p)
    db.flush()
    c = Contract(code="HD-1", title="t", created_by="t", capex_project_id=p.id, status="final", current_version_no=2, final_version_no=2,
                 purge_due_at=dt.datetime(2020, 1, 1))
    db.add(c)
    db.flush()
    db.add_all([ContractVersion(contract_id=c.id, version_no=1, editor_party="legal", file_id=f1.id, uploaded_by="t"),
                ContractVersion(contract_id=c.id, version_no=2, editor_party="legal", file_id=f2.id, uploaded_by="t")])
    db.commit()
    filetext.tick(db)
    assert db.query(SpendFileText).count() == 2
    assert contracts.purge_due(db) == ["HD-1"]
    assert [r.file_id for r in db.query(SpendFileText)] == [f2.id]          # only the purged v1 lost its text
    db.delete(db.get(ContractVersion, db.query(ContractVersion).filter_by(version_no=2).one().id))
    db.delete(db.get(SpendFile, f2.id))                                     # FK cascade (SQLite foreign_keys=ON)
    db.commit()
    assert db.query(SpendFileText).count() == 0


def test_error_rows_retry_after_seven_days(db, blobs):  # noqa: F811
    pdf = HTML(string="<p>hello</p>").write_pdf()
    now = dt.datetime.utcnow()
    ages = {"old": (8, "error"), "young": (6, "error"), "ok": (30, "ok"), "empty": (30, "empty")}
    for i, (name, (days, status)) in enumerate(ages.items()):
        blobs[f"k{i}"] = pdf
        f = _file(db, i, pdf)
        db.add(SpendFileText(file_id=f.id, status=status, error="x" if status == "error" else None, truncated=False,
                             extracted_at=now - dt.timedelta(days=days)))
    db.commit()
    assert filetext.tick(db) == {"done": 1, "failed": 0}        # only the 8-day-old error row
    old = db.query(SpendFileText).join(SpendFile).filter(SpendFile.storage_key == "k0").one()
    assert old.status == "ok" and "hello" in old.text and old.extracted_at > now - dt.timedelta(minutes=1)
    assert db.query(SpendFileText).count() == 4
    assert filetext.tick(db) is None                            # 6-day error, ok, empty stay untouched


def test_retry_skips_row_rewritten_meanwhile(db, blobs, monkeypatch):  # noqa: F811
    pdf = HTML(string="<p>hello</p>").write_pdf()
    blobs["k0"] = pdf
    f = _file(db, 0, pdf)
    db.add(SpendFileText(file_id=f.id, status="error", error="old", truncated=False, extracted_at=dt.datetime.utcnow() - dt.timedelta(days=9)))
    db.commit()
    real = filetext.extract

    def other_pod(data, mime):          # another pod finishes the retry while this one extracts
        with db.get_bind().connect() as c:
            c.execute(SpendFileText.__table__.update().values(status="ok", text="x"))
            c.commit()
        return real(data, mime)
    monkeypatch.setattr(filetext, "extract", other_pod)
    assert filetext.tick(db) == {"done": 0, "failed": 0}      # rowcount 0: not counted
    assert db.query(SpendFileText).one().text == "x"        # not overwritten


def test_failed_retry_is_stamped_again(db, blobs):  # noqa: F811
    f = _file(db, 0, b"x")                                      # blob missing -> error again
    db.add(SpendFileText(file_id=f.id, status="error", error="old", truncated=False, extracted_at=dt.datetime.utcnow() - dt.timedelta(days=9)))
    db.commit()
    assert filetext.tick(db) == {"done": 1, "failed": 1}
    assert filetext.tick(db) is None
