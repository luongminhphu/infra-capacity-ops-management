"""Blob store backends (memory / fs / S3 via moto) and Chi phí files going through them."""
import hashlib

import boto3
import pytest
from moto import mock_aws

from app.config import get_settings
from app.database import SessionLocal
from app.shared import blobstore
from app.shared.blobstore import BlobError, BlobNotFound, FsStore, MemoryStore, S3Store, safe_error
from app.spend import files
from app.spend.models import SpendFile
from test_spend_opex import _opex, app_, editor  # noqa: F401  (fixtures)

PDF = b"%PDF-1.7\n%test\n"


def _s3():
    return S3Store("", "k", "s", "us-east-1", True)


@pytest.fixture()
def s3():
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ico-files")
        yield _s3()


def _roundtrip(st, bucket="ico-files"):
    assert not st.exists(bucket, "abc123") and st.stat(bucket, "abc123") is None
    st.put(bucket, "abc123", b"hello", "text/plain")
    assert st.exists(bucket, "abc123") and st.get(bucket, "abc123") == b"hello" and st.stat(bucket, "abc123") == {"size": 5}
    st.delete(bucket, "abc123")
    st.delete(bucket, "abc123")                      # missing = no error
    with pytest.raises(BlobNotFound):
        st.get(bucket, "abc123")


def test_memory_store():
    _roundtrip(MemoryStore())


def test_fs_store_keeps_legacy_path_for_files_bucket(tmp_path):
    st = FsStore(tmp_path, "ico-files")
    _roundtrip(st)
    _roundtrip(st, "ico-reports")
    st.put("ico-files", "abcdef", b"x")
    st.put("ico-reports", "abcdef", b"y")
    assert (tmp_path / "ab" / "abcdef").read_bytes() == b"x"            # same path as before the blob store
    assert (tmp_path / "ico-reports" / "abcdef").read_bytes() == b"y"
    with pytest.raises(BlobError):
        st.put("ico-files", "../evil", b"z")


def test_s3_store(s3):
    _roundtrip(s3)


def test_s3_error_hides_endpoint():
    st = S3Store("http://127.0.0.1:1", "k", "s", "us-east-1", True)
    st.client.meta.config.retries = {"max_attempts": 1}
    with pytest.raises(BlobError) as e:
        st.get("secret-bucket", "secretkey")
    text = safe_error(e.value) + str(e.value)
    assert "127.0.0.1" not in text and "secret-bucket" not in text and "secretkey" not in text
    assert "127.0.0.1" not in safe_error(RuntimeError("http://127.0.0.1:1 failed"))


@pytest.fixture(params=["fs", "memory", "s3"])
def backend(request, monkeypatch):
    s = get_settings()
    blobstore._build.cache_clear()
    monkeypatch.setattr(s, "blob_backend", request.param)
    if request.param == "s3":
        monkeypatch.setattr(s, "s3_access_key", "k")
        monkeypatch.setattr(s, "s3_secret_key", "s")
        with mock_aws():
            boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=s.s3_bucket_files)
            yield "s3"
    else:
        yield request.param
    blobstore._build.cache_clear()


def test_spend_upload_download_delete(backend, app_, editor):
    item = editor.post("/api/spend/opex", json=_opex()).json()
    url = f"/api/spend/opex/{item['code']}/attachments"
    fid = editor.post(url, files={"file": ("a.pdf", PDF, "application/pdf")}).json()[0]["id"]
    db = SessionLocal()
    row = db.get(SpendFile, fid)
    assert row.blob_backend == backend and files.exists(row) and files.read_bytes(row) == PDF
    assert editor.get(f"/api/spend/files/{fid}").content == PDF
    # Altered bytes: sha256 mismatch is an error, the download answers 503 without leaking details.
    blobstore.store(backend).put(get_settings().s3_bucket_files, row.storage_key, b"%PDF-1.7\nother")
    with pytest.raises(BlobError):
        files.read_bytes(row)
    assert editor.get(f"/api/spend/files/{fid}").status_code == 503
    blobstore.store(backend).put(get_settings().s3_bucket_files, row.storage_key, PDF)
    assert len(editor.delete(f"{url}/{fid}").json()) == 0
    assert not files.exists(row)
    assert editor.get(f"/api/spend/files/{fid}").status_code == 404
    db.close()


def test_failed_commit_deletes_the_object(backend, app_):
    db = SessionLocal()
    row, tmp, final = files.store(db, PDF, "a.pdf", "u")
    assert files.exists(row)
    db.rollback()
    files.discard(tmp)
    assert not blobstore.store(backend).exists(get_settings().s3_bucket_files, tmp.key)
    db.close()


def test_old_row_without_blob_backend_reads_from_fs(app_, monkeypatch):
    key = "ab" * 16
    data = PDF
    blobstore.store("fs").put(get_settings().s3_bucket_files, key, data)
    db = SessionLocal()
    row = SpendFile(storage_key=key, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data), mime="application/pdf",
                    original_name="old.pdf", uploaded_by="u")                  # blob_backend NULL
    monkeypatch.setattr(get_settings(), "blob_backend", "memory")              # configured backend changed since
    blobstore._build.cache_clear()
    assert files.read_bytes(row) == data
    files.remove(row)
    assert not files.exists(row)
    blobstore._build.cache_clear()
    db.close()


def test_remove_swallows_store_errors(monkeypatch):
    class Broken(MemoryStore):
        def delete(self, bucket, key):
            raise BlobError()
    monkeypatch.setattr(blobstore, "store", lambda backend=None: Broken())
    files.remove(SpendFile(storage_key="k1", blob_backend="s3"))               # must not raise


def test_disk_usage_s3_has_no_statvfs(monkeypatch):
    monkeypatch.setattr(get_settings(), "blob_backend", "s3")
    assert files.disk_usage() == {"backend": "s3"}


def test_s3_backend_needs_endpoint_and_keys(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("BLOB_BACKEND", "s3")
    for k in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ValueError) as e:
        Settings(_env_file=None)
    assert "S3_ENDPOINT" in str(e.value) and "S3_SECRET_KEY" in str(e.value)
    monkeypatch.setenv("S3_ENDPOINT", "http://x:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "k")
    monkeypatch.setenv("S3_SECRET_KEY", "topsecret")
    assert Settings(_env_file=None).blob_backend == "s3"


def test_missing_bucket_is_an_error_not_a_404():
    with mock_aws():
        with pytest.raises(BlobError) as e:
            _s3().get("no-such-bucket", "abc123")
    assert not isinstance(e.value, BlobNotFound)


def test_key_with_trailing_newline_rejected():
    with pytest.raises(BlobError):
        MemoryStore().put("b", "abc\n", b"x")


def test_sha_mismatch_raises_blob_error(backend, app_, caplog):
    db = SessionLocal()
    row, _, _ = files.store(db, PDF, "a.pdf", "u")
    row.sha256 = "0" * 64
    with pytest.raises(BlobError):
        files.read_bytes(row)
    assert "mismatch" in caplog.text
    db.rollback()
    db.close()
