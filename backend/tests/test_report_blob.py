"""Kho báo cáo + báo cáo tháng: ghi kép (cột cũ + object), đọc object trước, xoá object cùng dòng."""
import datetime as dt
import hashlib

import pytest
from sqlalchemy.orm import sessionmaker

from app import report_archive as ra, retention_policy
from app.config import get_settings
from app.database import SessionLocal
from app.models import ReportArchive
from app.monthly import service
from app.monthly.models import MonthlyReportRun
from app.shared import blobstore
from app.shared.blobstore import BlobError, MemoryStore
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import app_  # noqa: F401  (fixture)

PDF = b"%PDF-1.7\nreport body\n"
PATH = "/api/capacity/report.pdf"


@pytest.fixture()
def mem(monkeypatch):
    st = MemoryStore()
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "memory")
    monkeypatch.setattr(blobstore, "store", lambda backend=None: st)
    return st


@pytest.fixture()
def arch(app_, mem):
    """Archive rows on the app's database (save() opens its own session)."""
    s = SessionLocal()
    s.query(ReportArchive).delete()
    s.commit()
    yield s
    s.query(ReportArchive).delete()
    s.commit()
    s.close()


def _save(arch, user="u1", body=PDF, now=None):
    path = next(p for p in ("/api/capacity/report/pdf", "/api/backup/report/pdf") if ra.kind_of(p))
    return ra.save(user, path, "", "", body, now)


def test_save_dual_write_and_read_from_object(arch, mem):
    rid = _save(arch)
    row = arch.get(ReportArchive, rid)
    assert row.content == PDF and row.storage_key.startswith("archive/") and row.blob_backend == "memory"
    bucket = get_settings().s3_bucket_reports
    assert mem.get(bucket, row.storage_key) == PDF
    mem.put(bucket, row.storage_key, b"%PDF other")                       # altered -> falls back to the column
    assert ra.content_of(row) == PDF
    mem.delete(bucket, row.storage_key)                                   # missing -> falls back too
    assert ra.content_of(row) == PDF
    mem.put(bucket, row.storage_key, PDF)
    row.content = b"x"                                                    # intact object wins over the column
    assert ra.content_of(row) == PDF


def test_put_failure_still_saves_row(arch, monkeypatch):
    class Broken(MemoryStore):
        def put(self, *a, **k):
            raise BlobError()
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "memory")
    monkeypatch.setattr(blobstore, "store", lambda backend=None: Broken())
    row = arch.get(ReportArchive, _save(arch))
    assert row.storage_key is None and row.blob_backend is None and ra.content_of(row) == PDF


def test_delete_trim_and_purge_remove_objects(arch, mem, monkeypatch):
    bucket = get_settings().s3_bucket_reports
    rid = _save(arch, body=PDF + b"1")
    key = arch.get(ReportArchive, rid).storage_key
    assert ra.delete_where(arch, ReportArchive.id == rid) == 1 and not mem.exists(bucket, key)
    monkeypatch.setattr(ra, "MAX_PER_USER", 2)
    ids = [_save(arch, body=PDF + str(i).encode()) for i in range(3)]
    left = arch.query(ReportArchive).all()
    assert len(left) == 2 and len(mem.objects) == 2 and ids[0] not in [r.id for r in left]
    old = dt.datetime.utcnow() - dt.timedelta(days=3000)
    _save(arch, user="u2", body=PDF + b"old", now=old)
    assert retention_policy.purge_simple(arch)["report_archive"] == 1
    assert arch.query(ReportArchive).count() == 2 and len(mem.objects) == 2


def test_monthly_run_object_and_deliver(db, mem, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.report_archive.save", lambda *a, **k: None)
    monkeypatch.setattr("app.report_monthly.build_pdf", lambda *a, **k: PDF)
    monkeypatch.setattr(service, "build", lambda *a, **k: {"headline": "h"})
    run = service._ensure_run(db, "2026-10")
    bucket = get_settings().s3_bucket_reports
    assert run.pdf == PDF and run.sha256 == hashlib.sha256(PDF).hexdigest() and run.storage_key.startswith("monthly/2026-10-")
    assert mem.get(bucket, run.storage_key) == PDF
    mem.put(bucket, run.storage_key, b"%PDF tampered")
    assert service.pdf_of(run) == PDF                                      # sha mismatch -> column
    mem.put(bucket, run.storage_key, PDF)
    sent = []
    monkeypatch.setattr(service, "deliver_notices", lambda *a, **k: sent.append(a[5]()))   # a[5] = make_message
    service._deliver(db, run, ["a@example.com"], None, dt.datetime.utcnow())
    assert sent[0][3] == [("ICO_Bao_cao_thang_2026-10.pdf", PDF, "application/pdf")]


def test_monthly_losing_unique_deletes_own_object(db, mem, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.report_archive.save", lambda *a, **k: None)
    monkeypatch.setattr("app.report_monthly.build_pdf", lambda *a, **k: PDF)
    monkeypatch.setattr(service, "build", lambda *a, **k: {"headline": "h"})
    other = sessionmaker(bind=db.get_bind())()
    real_query = db.query
    first = {"done": False}

    def racing(*a, **k):                                                   # the other pod commits between our check and insert
        q = real_query(*a, **k)
        if not first["done"] and a and a[0] is MonthlyReportRun:
            first["done"] = True
            other.add(MonthlyReportRun(month="2026-09", pdf=b"%PDF-theirs", headline="t"))
            other.commit()
        return q
    monkeypatch.setattr(db, "query", racing)
    run = service._ensure_run(db, "2026-09")
    assert run.pdf == b"%PDF-theirs" and not mem.objects
    other.close()


def test_fs_backend_keeps_only_the_column(arch, mem, monkeypatch):
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "fs")
    row = arch.get(ReportArchive, _save(arch))
    assert row.storage_key is None and row.blob_backend is None and row.content == PDF and not mem.objects


def test_download_released_row_missing_object_is_an_error(arch, mem, app_):
    rid = _save(arch)
    row = arch.get(ReportArchive, rid)
    row.content = None
    arch.commit()
    mem.delete(get_settings().s3_bucket_reports, row.storage_key)
    with pytest.raises(BlobError):
        ra.content_of(row)
    from app.main import _blob_error
    from app.shared.blobstore import BlobNotFound
    import asyncio
    assert asyncio.run(_blob_error(None, BlobNotFound())).status_code == 404     # app-wide handler: gone → 404, store down → 503
    assert asyncio.run(_blob_error(None, BlobError("x"))).status_code == 503


def test_monthly_released_missing_object_sends_nothing(db, mem, monkeypatch):  # noqa: F811
    monkeypatch.setattr("app.report_archive.save", lambda *a, **k: None)
    monkeypatch.setattr("app.report_monthly.build_pdf", lambda *a, **k: PDF)
    monkeypatch.setattr(service, "build", lambda *a, **k: {"headline": "h"})
    monkeypatch.setattr("app.spend.notify.smtp_settings", lambda *a, **k: object())
    run = service._ensure_run(db, "2026-08")
    run.pdf = None
    db.commit()
    mem.delete(get_settings().s3_bucket_reports, run.storage_key)
    with pytest.raises(BlobError):
        service.pdf_of(run)
    from app.monthly.models import MonthlyReportNotice
    db.add(MonthlyReportNotice(month="2026-08", recipient="a@example.com", status="pending"))
    db.commit()
    sent = []
    res = service._deliver(db, run, ["a@example.com"], lambda *a: sent.append(a), dt.datetime.utcnow())
    n = db.query(MonthlyReportNotice).one()
    assert res == {"sent": 0, "failed": 1} and not sent and n.status == "pending" and n.attempts == 0 and n.error   # retried next round
