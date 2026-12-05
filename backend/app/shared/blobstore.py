"""Object storage for uploaded files: one interface, three backends (fs, s3, memory).

* `fs` keeps the pre-S3 layout for the files bucket (`<root>/<key[:2]>/<key>`) so existing files are read in place;
  other buckets are sub-directories `<root>/<bucket>/<key>`.
* `s3` talks to any S3-compatible service (SeaweedFS, Ceph RGW, ...) through boto3.
* `memory` is for tests only: the BLOB_BACKEND setting accepts fs | s3.
Errors never carry the endpoint, bucket or key (rule 7): callers log `safe_error(exc)`.
"""
import hashlib
import logging
import os
import re
import threading
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Iterator, Optional

from ..config import get_settings

logger = logging.getLogger("vco.blobstore")
_SEGMENT = re.compile(r"[A-Za-z0-9._-]+")


class BlobError(Exception):
    """Object store unavailable or refused the call. The message is safe to log and show."""

    def __init__(self, message: str = "Kho file đang lỗi, thử lại sau."):
        super().__init__(message)


class BlobNotFound(BlobError):
    def __init__(self):
        super().__init__("Không tìm thấy file trong kho lưu trữ.")


class BlobCorrupt(BlobError):
    """The object is there but its bytes do not match the sha256 kept in the DB."""

    def __init__(self):
        super().__init__("File trong kho lưu trữ không khớp mã băm đã ghi.")


def safe_error(exc: BaseException) -> str:
    """One line for logs / jobs / Inbox: our own message, else the exception class only."""
    return str(exc) if isinstance(exc, BlobError) else f"Lỗi kho file ({type(exc).__name__})."


def _check_key(key: str) -> None:
    if not key or not all(_SEGMENT.fullmatch(p) and p not in (".", "..") for p in key.split("/")):
        raise BlobError("Khoá file không hợp lệ.")


class FsStore:
    def __init__(self, root: Path, files_bucket: str):
        self.root, self.files_bucket = Path(root), files_bucket

    def _path(self, bucket: str, key: str) -> Path:
        _check_key(key)
        if bucket == self.files_bucket:
            return self.root / key[:2] / key
        return self.root / bucket / key

    def put(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        path = self._path(bucket, key)
        tmp = path.with_name(f".{path.name}.{threading.get_ident()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            os.replace(tmp, path)
        except OSError:
            tmp.unlink(missing_ok=True)
            raise BlobError("Không ghi được file lên volume lưu trữ (đầy hoặc chưa gắn volume).") from None

    def get(self, bucket: str, key: str) -> bytes:
        try:
            return self._path(bucket, key).read_bytes()
        except FileNotFoundError:
            raise BlobNotFound() from None
        except OSError:
            raise BlobError() from None

    def delete(self, bucket: str, key: str) -> None:
        try:
            self._path(bucket, key).unlink(missing_ok=True)
        except OSError:
            raise BlobError() from None

    def stat(self, bucket: str, key: str) -> Optional[dict]:
        try:
            return {"size": self._path(bucket, key).stat().st_size}
        except FileNotFoundError:
            return None
        except OSError:
            raise BlobError() from None

    def exists(self, bucket: str, key: str) -> bool:
        return self.stat(bucket, key) is not None

    def keys(self, bucket: str, prefix: str = "") -> Iterator[str]:
        files = bucket == self.files_bucket
        try:
            for p in self.root.glob("*/*") if files else (self.root / bucket).rglob("*"):
                # the files bucket shares the root with other buckets' directories: only its 2-character shards count
                if p.is_file() and not p.name.startswith(".") and (not files or len(p.parent.name) == 2):
                    k = p.name if files else p.relative_to(self.root / bucket).as_posix()
                    if k.startswith(prefix):
                        yield k
        except OSError:
            raise BlobError() from None


class MemoryStore:
    def __init__(self):
        self.objects: Dict[tuple, bytes] = {}

    def put(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        _check_key(key)
        self.objects[(bucket, key)] = bytes(data)

    def get(self, bucket: str, key: str) -> bytes:
        try:
            return self.objects[(bucket, key)]
        except KeyError:
            raise BlobNotFound() from None

    def delete(self, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)

    def stat(self, bucket: str, key: str) -> Optional[dict]:
        data = self.objects.get((bucket, key))
        return None if data is None else {"size": len(data)}

    def exists(self, bucket: str, key: str) -> bool:
        return (bucket, key) in self.objects

    def keys(self, bucket: str, prefix: str = "") -> Iterator[str]:
        return (k for b, k in list(self.objects) if b == bucket and k.startswith(prefix))


class S3Store:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, region: str, verify):
        import boto3
        from botocore.config import Config
        self.client = boto3.client(
            "s3", endpoint_url=endpoint or None, aws_access_key_id=access_key, aws_secret_access_key=secret_key,
            region_name=region, verify=verify,
            config=Config(connect_timeout=5, read_timeout=30, retries={"max_attempts": 3, "mode": "standard"},
                          s3={"addressing_style": "path"}))

    def _call(self, fn, **kw):
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            return fn(**kw)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                raise BlobNotFound() from None
            raise BlobError() from None
        except (BotoCoreError, OSError):
            raise BlobError() from None

    def put(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        _check_key(key)
        self._call(self.client.put_object, Bucket=bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, bucket: str, key: str) -> bytes:
        _check_key(key)
        resp = self._call(self.client.get_object, Bucket=bucket, Key=key)
        try:
            return resp["Body"].read()
        except Exception:  # network cut mid-body (urllib3 / botocore errors)
            raise BlobError() from None

    def delete(self, bucket: str, key: str) -> None:
        _check_key(key)
        self._call(self.client.delete_object, Bucket=bucket, Key=key)

    def stat(self, bucket: str, key: str) -> Optional[dict]:
        _check_key(key)
        try:
            return {"size": self._call(self.client.head_object, Bucket=bucket, Key=key)["ContentLength"]}
        except BlobNotFound:
            return None

    def exists(self, bucket: str, key: str) -> bool:
        return self.stat(bucket, key) is not None

    def keys(self, bucket: str, prefix: str = "") -> Iterator[str]:
        paginator = self.client.get_paginator("list_objects_v2")
        try:
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                for o in page.get("Contents", []):
                    yield o["Key"]
        except Exception:  # noqa: BLE001 — botocore errors must not leak endpoint / bucket
            raise BlobError() from None


@lru_cache(maxsize=8)
def _build(backend: str, cfg: tuple):
    root, files_bucket, endpoint, access, secret, region, verify = cfg
    if backend == "fs":
        return FsStore(Path(root), files_bucket)
    if backend == "s3":
        return S3Store(endpoint, access, secret, region, verify)
    if backend == "memory":
        return MemoryStore()
    raise BlobError("Kiểu kho file không hợp lệ.")


def configured_backend() -> str:
    return get_settings().blob_backend


def store(backend: Optional[str] = None):
    """The backend named (a row's `blob_backend`) or the configured one; built once per configuration."""
    s = get_settings()
    verify = (s.s3_ca_file or True) if s.s3_verify else False
    cfg = (s.spend_files_dir, s.s3_bucket_files, s.s3_endpoint, s.s3_access_key, s.s3_secret_key, s.s3_region, verify)
    return _build(backend or s.blob_backend, cfg)


def read_verified(backend: str, bucket: str, key: str, sha256: str) -> bytes:
    """The object's bytes, checked against the sha256 kept in the DB. BlobError when missing, unreadable or altered."""
    data = store(backend).get(bucket, key)
    if hashlib.sha256(data).hexdigest() != sha256:
        logger.error("blob sha256 mismatch")
        raise BlobCorrupt()
    return data


def read_or(backend: str, bucket: str, key: Optional[str], sha256: str, fallback: Callable[[], bytes], what: str) -> bytes:
    """The verified object when the row has a key and it is intact, else `fallback()` (the DB column, read only when needed).
    A released column (NULL / empty) is no copy: the object's own error is raised again (BlobNotFound when the row has no key)."""
    err: BlobError = BlobNotFound()
    if key:
        try:
            return read_verified(backend, bucket, key, sha256)
        except BlobError as exc:
            err = exc
            logger.warning("%s object unusable, using the database copy: %s", what, safe_error(exc))
    data = fallback()
    if not data:
        raise err
    return data


REPORT_PREFIXES = ("archive/", "monthly/")


def report_key(kind: str, month: Optional[str] = None) -> str:
    """Object key of a report PDF: `archive/<uuid>` or `monthly/<YYYY-MM>-<uuid>`."""
    return f"{kind}/{month + '-' if month else ''}{uuid.uuid4().hex}"


def put_quiet(bucket: str, key: str, data: bytes, content_type: str) -> Optional[str]:
    """Write a report object to the configured backend; its name, or None when nothing was written.
    None for the `fs` backend (the DB column is the only copy: no doubling on the volume) and when the store failed (only logged)."""
    try:
        backend = configured_backend()
        if backend == "fs":
            return None
        store(backend).put(bucket, key, data, content_type)
        return backend
    except Exception as exc:  # noqa: BLE001 — a store outage must not break the caller (the DB copy stays)
        logger.warning("blob put failed: %s", safe_error(exc))
        return None


def delete_quiet(backend: Optional[str], bucket: str, key: Optional[str]) -> None:
    """Delete an object after the DB decision (no backend = never written); a store error is only logged."""
    if not key or not backend:
        return
    try:
        store(backend).delete(bucket, key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("blob delete failed: %s", safe_error(exc))
