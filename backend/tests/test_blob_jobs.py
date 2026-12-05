"""blob_jobs: copy old rows into the store, integrity check, Inbox items."""
import hashlib
import json

import pytest

from app import blob_jobs, inbox
from app.config import get_settings
from app.models import AppSetting, ReportArchive
from app.monthly.models import MonthlyReportRun
from app.shared import blobstore
from app.shared.blobstore import BlobError, MemoryStore
from app.spend.models import SpendFile
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

PDF = b"%PDF-1.7\nold\n"
RB = get_settings().s3_bucket_reports
FB = get_settings().s3_bucket_files


def _sha(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture()
def stores(monkeypatch):
    """fs and s3 are two separate memory stores; configured backend = s3."""
    st = {"fs": MemoryStore(), "s3": MemoryStore()}
    blob_jobs._BAD.clear()
    blob_jobs._next_scan.clear()
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "s3")
    monkeypatch.setattr(blobstore, "store", lambda backend=None: st[backend or "s3"])
    return st


def _archives(db, n=3):
    for i in range(n):
        body = PDF + str(i).encode()
        db.add(ReportArchive(kind="capacity", scope="all", title="t", filename="a.pdf", size_bytes=len(body), sha256=_sha(body),
                             content=body, created_by="u"))
    db.add(MonthlyReportRun(month="2026-10", pdf=PDF, headline="h"))
    db.commit()


def test_migrate_copies_once(db, stores):  # noqa: F811
    _archives(db)
    assert blob_jobs.migrate(db) == {"copied": 4, "failed": 0, "remaining": 0}
    assert len(stores["s3"].objects) == 4
    row = db.query(ReportArchive).first()
    assert row.storage_key.startswith("archive/") and row.blob_backend == "s3"
    run = db.query(MonthlyReportRun).one()
    assert run.storage_key.startswith("monthly/2026-10-") and run.sha256 == _sha(PDF)
    assert blob_jobs.migrate(db)["copied"] == 0 and len(stores["s3"].objects) == 4


def test_put_failure_stops_without_key(db, stores, monkeypatch):  # noqa: F811
    _archives(db)

    class Broken(MemoryStore):
        def put(self, *a, **k):
            raise BlobError()
    monkeypatch.setattr(blobstore, "store", lambda backend=None: Broken())
    assert blob_jobs.migrate(db) == {"copied": 0, "failed": 1, "remaining": 4}
    assert db.query(ReportArchive).filter(ReportArchive.storage_key.isnot(None)).count() == 0


def test_altered_object_not_marked(db, stores, monkeypatch):  # noqa: F811
    _archives(db, 1)

    class Corrupt(MemoryStore):
        def get(self, bucket, key):
            return super().get(bucket, key) + b"x"
    bad = Corrupt()
    monkeypatch.setattr(blobstore, "store", lambda backend=None: bad)
    res = blob_jobs.migrate(db)
    assert res["copied"] == 0 and res["failed"] == 2 and res["remaining"] == 2
    assert not bad.objects                                                  # the bad copy was removed again


def test_spend_files_only_on_s3(db, stores, monkeypatch):  # noqa: F811
    data = b"contract"
    stores["fs"].put(FB, "k1", data)
    db.add_all([SpendFile(storage_key="k1", sha256=_sha(data), size_bytes=8, mime="application/pdf", original_name="a.pdf", uploaded_by="t"),
                SpendFile(storage_key="k2", sha256=_sha(data), size_bytes=8, mime="application/pdf", original_name="b.pdf", uploaded_by="t",
                          purged_at=__import__("datetime").datetime.utcnow())])
    db.commit()
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "fs")
    assert blob_jobs.migrate(db) == {"copied": 0, "failed": 0, "remaining": 0} and not stores["s3"].objects
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "s3")
    assert blob_jobs.migrate(db) == {"copied": 1, "failed": 0, "remaining": 0}
    assert stores["s3"].get(FB, "k1") == data and stores["fs"].exists(FB, "k1")
    assert db.query(SpendFile).filter(SpendFile.storage_key == "k1").one().blob_backend == "s3"
    assert db.query(SpendFile).filter(SpendFile.storage_key == "k2").one().blob_backend is None


def test_check_counts_and_inbox(db, stores):  # noqa: F811
    _archives(db, 2)
    blob_jobs.migrate(db)
    assert blob_jobs.check(db) == {"missing": 0, "orphans": 0}
    assert inbox.blob_items(db) == []
    key = db.query(ReportArchive).first().storage_key
    stores["s3"].delete(RB, key)
    stores["s3"].put(RB, "archive/stray", PDF)
    stores["s3"].put(FB, "loose", PDF)
    res = blob_jobs.check(db)
    assert res == {"missing": 1, "orphans": 2}
    db.add(AppSetting(key=blob_jobs.CHECK_KEY, value=json.dumps({"at": "2026-12-05T00:00:00", **res})))
    db.commit()
    items = inbox.blob_items(db)
    assert {i["key"]: i["level"] for i in items} == {"blob|missing": "bad", "blob|orphans": "warn"}
    assert all(i["source"] == "storage_blob" and i["role"] == "admin" for i in items)


def test_check_store_error(db, stores, monkeypatch):  # noqa: F811
    class Down(MemoryStore):
        def keys(self, *a, **k):
            raise BlobError()
    monkeypatch.setattr(blobstore, "store", lambda backend=None: Down())
    assert blob_jobs.check(db) == {"error": "Kho file đang lỗi, thử lại sau."}


def test_fs_keys(tmp_path):
    from app.shared.blobstore import FsStore
    st = FsStore(tmp_path, "ico-files")
    st.put("ico-files", "abcd", b"1")
    st.put("ico-reports", "archive/x1", b"1")
    st.put("ico-reports", "monthly/m1", b"1")
    assert list(st.keys("ico-files")) == ["abcd"]
    assert sorted(st.keys("ico-reports", "archive/")) == ["archive/x1"] and len(list(st.keys("ico-reports"))) == 2


def test_fs_backend_no_report_objects(db, stores, monkeypatch):  # noqa: F811
    _archives(db, 1)
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "fs")
    assert blobstore.put_quiet(RB, "archive/x", PDF, "application/pdf") is None and not stores["fs"].objects
    assert blob_jobs.migrate(db) == {"copied": 0, "failed": 0, "remaining": 0}
    assert db.query(ReportArchive).one().storage_key is None
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "s3")
    assert blob_jobs.migrate(db)["copied"] == 2 and len(stores["s3"].objects) == 2


def test_bad_rows_do_not_block_queue(db, stores):  # noqa: F811
    for i in range(5):                                         # bytes of the object are gone: copy fails for the row
        db.add(SpendFile(storage_key=f"gone{i}", sha256=_sha(b"x"), size_bytes=1, mime="application/pdf", original_name="a.pdf", uploaded_by="t"))
    stores["fs"].put(FB, "fine", b"ok")
    db.add(SpendFile(storage_key="fine", sha256=_sha(b"ok"), size_bytes=2, mime="application/pdf", original_name="b.pdf", uploaded_by="t"))
    db.commit()
    assert blob_jobs.migrate(db, max_rows=5) == {"copied": 0, "failed": 5, "remaining": 6}
    assert blob_jobs.migrate(db, max_rows=5) == {"copied": 1, "failed": 0, "remaining": 5}


def test_check_purged_and_thumbs(db, stores):  # noqa: F811
    import datetime as dt
    db.add_all([SpendFile(storage_key="held", sha256=_sha(b"x"), size_bytes=1, mime="application/pdf", original_name="a.pdf",
                          uploaded_by="t", blob_backend="s3"),
                SpendFile(storage_key="purged", sha256=_sha(b"x"), size_bytes=1, mime="application/pdf", original_name="b.pdf",
                          uploaded_by="t", blob_backend="s3", purged_at=dt.datetime.utcnow())])
    db.commit()
    stores["s3"].put(FB, "held", b"x")
    stores["s3"].put(FB, "thumbs/held/1-120", b"x")
    assert blob_jobs.check(db) == {"missing": 0, "orphans": 0}       # purged row without object is not missing; thumbnail is not an orphan
    stores["s3"].put(FB, "thumbs/other/1-120", b"x")
    assert blob_jobs.check(db) == {"missing": 0, "orphans": 1}
    stores["s3"].delete(FB, "held")
    assert blob_jobs.check(db)["missing"] == 1


def test_tick_skips_and_retries_after_error(db, stores, monkeypatch):  # noqa: F811
    import datetime as dt
    from app import database
    monkeypatch.setattr(database, "SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    at = (dt.datetime.utcnow() - dt.timedelta(hours=2)).isoformat()
    db.add(AppSetting(key=blob_jobs.CHECK_KEY, value=json.dumps({"at": at, "error": "x", "missing": 3})))
    db.commit()
    res = blob_jobs.tick()                                           # error older than 1 h → checked again
    assert res is not None and res["missing"] == 0 and blob_jobs.last_check(db).get("error") is None
    assert blob_jobs.tick() is None                                  # fresh check, nothing copied → skipped


@pytest.fixture()
def flag(monkeypatch):
    monkeypatch.setattr(get_settings(), "blob_db_release", True)


def _released(db, n=2):
    _archives(db, n)
    blob_jobs.migrate(db)


def test_release_off_and_fs_do_nothing(db, stores, monkeypatch):  # noqa: F811
    _released(db)
    assert blob_jobs.release(db) == (0, 0) and db.query(ReportArchive).filter(ReportArchive.content.is_(None)).count() == 0
    monkeypatch.setattr(get_settings(), "blob_db_release", True)
    monkeypatch.setattr(blobstore, "configured_backend", lambda: "fs")
    assert blob_jobs.release(db) == (0, 0) and db.query(ReportArchive).filter(ReportArchive.content.is_(None)).count() == 0


def test_release_verified_then_idempotent(db, stores, flag):  # noqa: F811
    _released(db)                                              # 2 archives + 1 monthly copied
    assert blob_jobs.pending(db) == {"toCopy": 0, "inDb": 3}
    assert blob_jobs.release(db) == (3, 0)
    assert blob_jobs.pending(db) == {"toCopy": 0, "inDb": 0}
    row = db.query(ReportArchive).order_by(ReportArchive.id).first()
    assert row.content is None
    from app import report_archive as ra
    assert ra.content_of(row) == PDF + b"0"                    # still readable from the object
    assert blob_jobs.release(db) == (0, 0)


def test_release_keeps_bytes_on_sha_mismatch_or_missing(db, stores, flag):  # noqa: F811
    _released(db)
    a, b = db.query(ReportArchive).order_by(ReportArchive.id).all()
    stores["s3"].put(RB, a.storage_key, b"%PDF tampered")
    stores["s3"].delete(RB, b.storage_key)
    assert blob_jobs.release(db) == (1, 2)                      # only the monthly row is released
    assert db.query(ReportArchive).filter(ReportArchive.content.isnot(None)).count() == 2
    assert db.query(MonthlyReportRun).one().pdf is None
    assert blob_jobs.pending(db)["inDb"] == 2


def test_release_stops_on_store_outage_without_marking_rows(db, stores, flag, monkeypatch):  # noqa: F811
    _released(db)
    blob_jobs._BAD.clear()
    real = blobstore.read_verified

    def down(*a, **k):
        raise BlobError("down")
    monkeypatch.setattr(blobstore, "read_verified", down)
    assert blob_jobs.release(db) == (0, 1)                      # stops at the first row, nothing blacklisted
    assert not any(blob_jobs._BAD.values())
    monkeypatch.setattr(blobstore, "read_verified", real)
    assert blob_jobs.release(db) == (3, 0)


def test_release_respects_row_cap(db, stores, flag):  # noqa: F811
    _released(db)
    assert blob_jobs.release(db, max_rows=2) == (2, 0)
    assert blob_jobs.release(db, max_rows=2) == (1, 0)


def test_released_row_with_missing_object_is_an_error(db, stores, flag):  # noqa: F811
    from app import report_archive as ra
    _released(db, 1)
    blob_jobs.release(db)
    row = db.query(ReportArchive).one()
    stores["s3"].delete(RB, row.storage_key)
    with pytest.raises(BlobError):
        ra.content_of(row)
    assert db.query(ReportArchive).one().content is None


def test_tick_reports_release_and_pending(db, stores, flag, monkeypatch):  # noqa: F811
    from app import database
    monkeypatch.setattr(database, "SessionLocal", lambda: db)
    monkeypatch.setattr(db, "close", lambda: None)
    _archives(db, 1)
    res = blob_jobs.tick()
    assert res["copied"] == 2 and res["released"] == 2 and res["toCopy"] == 0 and res["inDb"] == 0
    assert blob_jobs.last_check(db)["inDb"] == 0
    assert [i["level"] for i in inbox.blob_items(db)] == []
    db.merge(AppSetting(key=blob_jobs.CHECK_KEY, value=json.dumps({"at": "2026-12-05T00:00:00", "missing": 1, "orphans": 0})))
    db.commit()
    assert [i["level"] for i in inbox.blob_items(db)] == ["crit"]
