"""Restore of a configuration file (B3): validate → preview → overwrite the registry tables in ONE transaction.

Nothing is written unless every check passes; any error rolls back the whole transaction. Tables outside
registry.TABLES are never touched. `relink` tables (rows pointing at a CI) are not written here: the separate
"Gán lại VM" step (B4) reads them from the file again."""
import base64
import datetime as dt
import decimal
import hashlib
import io
import json
import logging
import zipfile
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Tuple

from sqlalchemy import bindparam, delete, exists, func, insert, select, text, update
from sqlalchemy import types as sqltypes
from sqlalchemy.orm import Session

from .. import leader, secrets_box
from ..shared import blobstore
from ..database import Base
from ..models import User
from . import crypto, registry as R
from .export import FORMAT

logger = logging.getLogger(__name__)

MAX_ENTRIES = 500
MAX_TOTAL = 200 * 1024 * 1024
MAX_PART = 64 * 1024 * 1024
MAX_RATIO = 100
BAD_PASSPHRASE = "Mật khẩu file không đúng hoặc file đã bị sửa."
# a restored account that already exists keeps its sessions / external id / password; only these are taken from the file
_USER_UPDATE = ("is_admin", "spend_role", "spend_role_source", "owner_admin", "access_scope", "app_role", "app_role_source", "email", "auth_source")
_USER_NOT_INSERTED = ("id", "session_version")
_USER_PERM = ("is_admin", "access_scope", "spend_role", "owner_admin", "app_role", "auth_source", "email")   # a change here signs the account out
# upsert tables: the only columns a row that already exists takes from the file
_SYSTEM_LINKED = ("review_items", "owner_proposals")      # system_id is SET NULL when `systems` is replaced
_UPDATE_COLS = {"users": _USER_UPDATE, "xcheck_finding": ("state", "ignored_by", "ignored_reason", "ignored_until")}


class RestoreError(Exception):
    """A refusal with a message safe to show (status = HTTP code the router answers with)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Parsed:
    def __init__(self, manifest: Dict[str, Any], rows: Dict[str, List[Dict[str, Any]]], secrets: Dict[str, Any]):
        self.manifest, self.rows, self.secrets = manifest, rows, secrets


# ---------------------------------------------------------------- file checks
MAX_MANIFEST = 4 * 1024 * 1024       # the manifest is read (and authenticated) before any other entry is inflated


def open_zip(data: bytes, max_entries: int = MAX_ENTRIES) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise RestoreError("File không phải file cấu hình ICO (.zip hợp lệ).") from None
    infos = z.infolist()
    names = [i.filename for i in infos]
    total = sum(i.file_size for i in infos)
    if (len(infos) > max_entries or total > MAX_TOTAL or any(i.file_size > MAX_PART for i in infos)
            or total > MAX_RATIO * max(len(data), 1)):
        raise RestoreError("File quá lớn khi giải nén (nghi ngờ file nén bất thường).")
    if len(set(names)) != len(names):
        raise RestoreError("File cấu hình có mục trùng tên.")
    return z


def read_entry(z: zipfile.ZipFile, name: str, limit: int = MAX_PART) -> bytes:
    try:
        info = z.getinfo(name)
        with z.open(info) as f:
            body = f.read(limit + 1)
    except KeyError:
        return b""
    except Exception:  # noqa: BLE001 — corrupt member
        raise RestoreError("File cấu hình bị hỏng, không giải nén được.") from None
    if len(body) > limit or len(body) != info.file_size:
        raise RestoreError("File cấu hình bị hỏng (kích thước mục không khớp).")
    return body


def _decode(table, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """JSON values → the column's Python type; columns the target table lacks are dropped."""
    types = {c.name: c.type for c in table.columns}
    out = []
    for r in rows:
        row = {}
        for k, v in r.items():
            if k == "ciRef":                 # identity of the CI, read by the "Gán lại VM" step (relink.py)
                row[k] = v
                continue
            t = types.get(k)
            if t is None:
                continue
            if v is not None:
                if isinstance(t, sqltypes.DateTime):
                    v = dt.datetime.fromisoformat(v)
                elif isinstance(t, sqltypes.Date):
                    v = dt.date.fromisoformat(v)
                elif isinstance(t, sqltypes.Numeric) and getattr(t, "asdecimal", False):
                    v = decimal.Decimal(v)
                elif isinstance(t, sqltypes.LargeBinary):
                    v = base64.b64decode(v)
            row[k] = v
        out.append(row)
    return out


def parse(data: bytes, passphrase: str) -> Parsed:
    z = open_zip(data)
    try:
        manifest = json.loads(read_entry(z, "manifest.json", MAX_MANIFEST))
        if not isinstance(manifest, dict):
            raise ValueError
    except ValueError:
        raise RestoreError("File không phải file cấu hình ICO (thiếu hoặc hỏng manifest.json).") from None
    if manifest.get("app") != "ico":
        raise RestoreError("File không phải file cấu hình ICO.")
    fmt = manifest.get("format")
    if type(fmt) is not int or fmt < 1:
        raise RestoreError("File cấu hình không đọc được (định dạng không hợp lệ).")
    if fmt > FORMAT:
        raise RestoreError("File được tạo bởi phiên bản ICO mới hơn: hãy nâng cấp bản cài này rồi khôi phục lại.")
    try:
        keys = crypto.derive(manifest.get("kdf"), passphrase)
    except crypto.WrongPassphrase:
        raise RestoreError(BAD_PASSPHRASE) from None
    if not crypto.verify_mac(manifest, keys):
        raise RestoreError(BAD_PASSPHRASE)
    # the manifest is authentic from here on
    entries = manifest.get("tables")
    if not isinstance(entries, list) or not all(isinstance(t, dict) for t in entries):
        raise RestoreError("File cấu hình không đọc được (manifest sai cấu trúc).")
    expected = {"manifest.json", "secrets.enc"} | {f"tables/{t.get('name')}.json" for t in entries}
    if set(z.namelist()) != expected or len(expected) != len(entries) + 2:
        raise RestoreError("File cấu hình có mục thiếu hoặc thừa so với manifest.")
    sealed = read_entry(z, "secrets.enc")
    if hashlib.sha256(sealed).hexdigest() != manifest.get("secretsSha256"):
        raise RestoreError("File cấu hình bị sửa (mã kiểm tra bí mật không khớp).")
    rows: Dict[str, List[Dict[str, Any]]] = {}
    for t in entries:
        name = t["name"]
        if name not in R.TABLES or name not in Base.metadata.tables:
            raise RestoreError(f"File có bảng không thuộc phạm vi khôi phục: {str(name)[:60]}.")
        body = read_entry(z, f"tables/{name}.json")
        if hashlib.sha256(body).hexdigest() != t.get("sha256"):
            raise RestoreError(f"File cấu hình bị sửa (mã kiểm tra bảng {name} không khớp).")
        try:
            raw = json.loads(body)
            if not isinstance(raw, list) or not all(isinstance(r, dict) for r in raw):
                raise ValueError
            rows[name] = _decode(Base.metadata.tables[name], raw)
        except (ValueError, TypeError, decimal.InvalidOperation):
            raise RestoreError(f"File cấu hình có dữ liệu bảng {name} không đọc được.") from None
    try:
        secrets = crypto.open_(sealed, keys)
    except crypto.WrongPassphrase:
        raise RestoreError(BAD_PASSPHRASE) from None
    if not isinstance(secrets, dict):
        raise RestoreError("File cấu hình bị hỏng (bí mật sai cấu trúc).")
    return Parsed(manifest, rows, secrets)


# ---------------------------------------------------------------- target state
def _setting_keys(db: Session) -> List[str]:
    return [k for (k,) in db.execute(select(Base.metadata.tables["app_settings"].c.key)) if R.saved_key(k)]


def _scoped(name: str, entry: R.Entry, operator: Optional[str]):
    """(table, WHERE clauses) of the rows a restore replaces: the registry filter, minus the operator's own account."""
    table = Base.metadata.tables[name]
    conds = [text(entry.where)] if entry.where else []
    if name == "users" and operator:
        conds.append(table.c.username != operator)
    return table, conds


def _count(db: Session, name: str, entry: R.Entry, operator: Optional[str] = None) -> int:
    if entry.filtered:
        return len(_setting_keys(db))
    table, conds = _scoped(name, entry, operator)
    return db.execute(select(func.count()).select_from(table).where(*conds)).scalar() or 0


def _has_data(db: Session, parsed: Parsed, operator: str) -> bool:
    """Does the target hold rows a replace / users restore would overwrite? Stops at the first table that does."""
    for name in parsed.rows:
        entry = R.TABLES[name]
        if not (entry.mode == "replace" or name == "users"):
            continue
        if entry.filtered:
            if _setting_keys(db):
                return True
            continue
        table, conds = _scoped(name, entry, operator)
        if db.execute(select(exists().where(*conds).select_from(table))).scalar():
            return True
    return False


def _fk_warnings(parsed: Parsed) -> List[str]:
    """Rows whose parent row is not in the file (the insert would fail on a real foreign key)."""
    out = []
    for name, rows in parsed.rows.items():
        if R.TABLES[name].mode != "replace" or not rows:
            continue
        for fk in Base.metadata.tables[name].foreign_keys:
            parent = fk.column.table.name
            if parent == name or parent not in parsed.rows or R.TABLES[parent].mode != "replace" or R.TABLES[parent].where or R.TABLES[parent].filtered:
                continue
            have = {r.get(fk.column.name) for r in parsed.rows[parent]}
            bad = sum(1 for r in rows if r.get(fk.parent.name) is not None and r[fk.parent.name] not in have)
            if bad:
                out.append(f"Bảng {name}: {bad} dòng trỏ tới dòng cha không có trong file ({parent}).")
    return out


def _systems_warning(db: Session, parsed: Parsed) -> List[str]:
    """Replacing `systems` deletes their VM assignments (cascade) and detaches review items / owner proposals."""
    if "systems" not in parsed.rows:
        return []
    T = Base.metadata.tables
    members = T["system_members"]
    n = lambda stmt: db.execute(stmt).scalar() or 0     # noqa: E731
    manual = n(select(func.count()).select_from(members).where(members.c.source == "manual"))
    auto = n(select(func.count()).select_from(members).where(members.c.source != "manual"))
    linked = sum(n(select(func.count()).select_from(T[t]).where(T[t].c.system_id.isnot(None))) for t in _SYSTEM_LINKED)
    if not (manual or auto or linked):
        return []
    return [f"Ghi đè hệ thống sẽ xoá {manual} dòng gán VM thủ công và {auto} dòng gán tự động ở bản cài này; "
            f"{linked} mục rà soát / đề xuất owner được giữ liên kết nếu hệ thống cùng mã số còn trong file. "
            "Sau khi khôi phục hãy dùng \"Gán lại VM\" để lấy lại gán thủ công; gán tự động sẽ chạy lại ở vòng đồng bộ sau."]


def preview(db: Session, data: bytes, passphrase: str, user: User) -> Dict[str, Any]:
    return _preview(db, parse(data, passphrase), user)


def _warnings(db: Session, parsed: Parsed, operator: str) -> List[str]:
    m = parsed.manifest
    warnings = _fk_warnings(parsed) + _systems_warning(db, parsed) + _users_warning(db, parsed, operator)
    relink = sum(len(r) for n, r in parsed.rows.items() if R.TABLES[n].mode == "relink" and n != "maint_window")
    ci_windows = sum(1 for r in parsed.rows.get("maint_window", []) if R.ci_window(r))
    if relink or ci_windows:
        warnings.append(f"{relink} dòng gán theo VM và {ci_windows} cửa sổ bảo trì theo VM sẽ được xử lý ở bước Gán lại VM, không ghi lúc này.")
    if m.get("unreadableSecrets"):
        warnings.append(f"{len(m['unreadableSecrets'])} mật khẩu / khoá không đọc được lúc xuất, cần nhập lại sau khi khôi phục.")
    return warnings


def _preview(db: Session, parsed: Parsed, user: User) -> Dict[str, Any]:
    m = parsed.manifest
    groups, has_data = [], False
    for key, label in R.GROUPS:
        rows = target = 0
        for name, rws in parsed.rows.items():
            e = R.TABLES[name]
            if e.group != key or e.mode == "relink":
                continue
            rows += len(rws)
            n = _count(db, name, e, user.username)
            target += n
            has_data = has_data or (e.mode == "replace" or name == "users") and n > 0
        groups.append({"key": key, "label": label, "rows": rows, "targetRows": target})
    return {"exportedAt": m.get("exportedAt"), "appVersion": m.get("appVersion"), "groups": groups,
            "targetHasData": has_data, "warnings": _warnings(db, parsed, user.username)}


# ---------------------------------------------------------------- write
def _delete_target(db: Session, name: str, entry: R.Entry) -> None:
    table = Base.metadata.tables[name]
    if entry.filtered:
        keys = _setting_keys(db)
        for i in range(0, len(keys), R.CHUNK):
            db.execute(delete(table).where(table.c.key.in_(keys[i:i + R.CHUNK])))
        return
    stmt = delete(table)
    if entry.where:
        stmt = stmt.where(text(entry.where))
    db.execute(stmt)


def _batches(rows: List[Dict[str, Any]]):
    """Consecutive rows with the same column set (one executemany each)."""
    batch: List[Dict[str, Any]] = []
    for r in rows:
        if batch and r.keys() != batch[0].keys():
            yield batch
            batch = []
        batch.append(r)
        if len(batch) >= R.CHUNK:
            yield batch
            batch = []
    if batch:
        yield batch


def _pk_key(table, row: Dict[str, Any]) -> str:
    return "|".join(str(row.get(c.name)) for c in table.primary_key.columns)


def _with_secrets(name: str, table, rows: List[Dict[str, Any]], secrets: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int]:
    """Put the file's secrets back (encrypted with this install's key). Returns (rows, rows dropped)."""
    if name == "spend_files":         # the bytes come with the attachment packs and go to the store of THIS install
        backend = blobstore.configured_backend()
        for r in rows:
            r["blob_backend"] = backend
    cols = [c for t, c in R.SECRET_COLUMNS if t == name and c in table.c]
    if not cols:
        return rows, 0
    mine, kept, dropped = secrets.get(name) or {}, [], 0
    for r in rows:
        sec = mine.get(_pk_key(table, r)) or {}
        for c in cols:
            v = sec.get(c)
            r[c] = v if (name, c) == ("users", "password_hash") else secrets_box.encrypt(v)
        if name == "spend_notify_channels" and not r.get("webhook_enc") and r.get("kind") != "email":
            dropped += 1                      # secret unreadable at export: the CHECK would refuse a channel without its webhook
            continue
        kept.append(r)
    return kept, dropped


def _insert_rows(db: Session, table, rows: List[Dict[str, Any]]) -> None:
    """Core insert keeping ids; self-referencing columns go in as NULL and are set after the table is in."""
    selfref = [fk.parent.name for fk in table.foreign_keys if fk.column.table is table]
    pk = list(table.primary_key.columns)
    later: List[Dict[str, Any]] = []
    for r in rows:
        for col in selfref:
            if r.get(col) is not None and len(pk) == 1:
                later.append({"b_pk": r[pk[0].name], "b_col": col, "b_val": r[col]})
                r[col] = None
    for batch in _batches(rows):
        db.execute(insert(table), batch)
    for col in {x["b_col"] for x in later}:
        db.execute(update(table).where(pk[0] == bindparam("b_pk")).values({col: bindparam("b_val")}),
                   [{"b_pk": x["b_pk"], "b_val": x["b_val"]} for x in later if x["b_col"] == col])


def _user_perms(db: Session) -> Dict[str, Dict[str, Any]]:
    t = Base.metadata.tables["users"]
    return {r["username"]: dict(r) for r in db.execute(select(t.c.username, *[t.c[c] for c in _USER_PERM])).mappings()}


def _perm_changes(target: Optional[Dict[str, Any]], vals: Dict[str, Any]) -> List[str]:
    """Permission / identity columns the file would change on an existing account."""
    return [c for c in _USER_PERM if target and c in vals and (vals[c] or None) != (target[c] or None)]


def _users_warning(db: Session, parsed: Parsed, operator: str) -> List[str]:
    perms, out = _user_perms(db), []
    for r in parsed.rows.get("users", []):
        if r.get("username") == operator:
            continue
        ch = _perm_changes(perms.get(r.get("username")), {k: v for k, v in r.items() if k in _USER_PERM})
        if ch:
            out.append(f"{r['username']} ({', '.join(ch)})")
    if not out:
        return []
    more = f" và {len(out) - 20} tài khoản khác" if len(out) > 20 else ""
    return [f"{len(out)} tài khoản đã có sẽ đổi quyền / email và bị đăng xuất: {'; '.join(out[:20])}{more}."]


def _upsert(db: Session, name: str, entry: R.Entry, rows: List[Dict[str, Any]], operator: str) -> int:
    table = Base.metadata.tables[name]
    nk = entry.natural_key
    existing = {tuple(r) for r in db.execute(select(*[table.c[c] for c in nk]))}
    pk = [c.name for c in table.primary_key.columns]
    skip = _USER_NOT_INSERTED if name == "users" else pk
    only = _UPDATE_COLS.get(name)
    new, changed = [], 0
    perms = _user_perms(db) if name == "users" else {}
    for r in rows:
        key = tuple(r.get(c) for c in nk)
        if name == "users" and r.get("username") == operator:
            continue
        if key not in existing:
            new.append({k: v for k, v in r.items() if k not in skip})
        else:
            vals = {k: v for k, v in r.items() if (only is None or k in only) and k not in nk and k not in pk}
            if name == "users" and _perm_changes(perms.get(r.get("username")), vals):
                vals["session_version"] = table.c.session_version + 1       # old sessions stop working
            if vals:
                db.execute(update(table).where(*[table.c[c] == v for c, v in zip(nk, key)]).values(vals))
                changed += 1
    for batch in _batches(new):
        db.execute(insert(table), batch)
    return len(new) + changed


def _linked_systems(db: Session) -> Dict[str, Dict[int, int]]:
    """{table: {row id: system_id}} of rows that would lose their system when `systems` is replaced."""
    out = {}
    for name in _SYSTEM_LINKED:
        t = Base.metadata.tables[name]
        out[name] = {i: sid for i, sid in db.execute(select(t.c.id, t.c.system_id).where(t.c.system_id.isnot(None)))}
    return out


def _relink_systems(db: Session, linked: Dict[str, Dict[int, int]], present: set) -> None:
    for name, rows in linked.items():
        t = Base.metadata.tables[name]
        params = [{"b_id": i, "b_sid": sid} for i, sid in rows.items() if sid in present]
        if params:
            db.execute(update(t).where(t.c.id == bindparam("b_id")).values(system_id=bindparam("b_sid")), params)


def _reset_sequences(db: Session, names: List[str]) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    for name in names:
        pk = list(Base.metadata.tables[name].primary_key.columns)
        if len(pk) == 1 and pk[0].name == "id" and isinstance(pk[0].type, sqltypes.Integer):
            db.execute(text(f'SELECT setval(pg_get_serial_sequence(\'"{name}"\', \'id\'), COALESCE(MAX(id), 1), '
                            f'MAX(id) IS NOT NULL) FROM "{name}"'))


def invalidate_caches() -> None:
    from .. import inbox, mcp_config, sources
    from ..documents import service as documents
    from ..owners import service as owners
    for fn in (sources.invalidate_cache, inbox.invalidate, mcp_config.invalidate, owners.invalidate_scope_cache, documents.invalidate):
        try:
            fn()
        except Exception:  # noqa: BLE001 — a cache that fails to clear only goes stale for its TTL
            logger.exception("Cache invalidation after restore failed")


@contextmanager
def exclusive_write(db: Session, what: str, failed: str) -> Iterator[Dict[str, str]]:
    """Maintenance lock (409 when busy) + one transaction: commit on success, roll back on any error. Take the lock BEFORE
    reading the file, so a parse / preview never runs beside a sync. The yielded dict's "table" names the step for the log;
    an unexpected error becomes RestoreError(failed, 500) and the caches are dropped (the failed write may have touched them)."""
    ctx = {"table": "-"}
    with leader.maintenance_exclusive() as got:
        if not got:
            raise RestoreError("Đang đồng bộ hoặc khôi phục, thử lại sau.", 409)
        try:
            if db.get_bind().dialect.name == "postgresql":
                db.execute(text("SET LOCAL lock_timeout = '5s'"))
            yield ctx
            db.commit()
        except RestoreError:
            db.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            # no exc_info: a SQLAlchemy error carries the statement and its parameters (password hashes)
            logger.error("%s failed on %s (%s): %s", what, ctx["table"], type(exc).__name__, str(getattr(exc, "orig", exc))[:300])
            invalidate_caches()
            raise RestoreError(failed, 500) from None
    invalidate_caches()


def apply(db: Session, data: bytes, passphrase: str, user: User, overwrite: bool = False) -> Dict[str, Any]:
    """Overwrite the registry tables with the file. Raises RestoreError (409 target has data / locked; 400 bad file)."""
    counts: Dict[str, int] = {}
    dropped = 0
    with exclusive_write(db, "Configuration restore",
                         "Khôi phục lỗi, đã hoàn tác toàn bộ — dữ liệu hiện tại không đổi. Xem log máy chủ.") as ctx:
        parsed = parse(data, passphrase)
        if not overwrite and _has_data(db, parsed, user.username):
            raise RestoreError("Bản cài này đã có dữ liệu cấu hình. Hãy tick xác nhận ghi đè nếu muốn tiếp tục.", 409)
        warnings = _warnings(db, parsed, user.username)
        order = {t.name: i for i, t in enumerate(Base.metadata.sorted_tables)}
        todo = sorted((n for n in parsed.rows if R.TABLES[n].mode != "relink"), key=order.__getitem__)
        linked = _linked_systems(db) if "systems" in todo else {}
        for name in reversed(todo):
            ctx["table"] = name
            if R.TABLES[name].mode == "replace":
                _delete_target(db, name, R.TABLES[name])
        if "capex_asset" not in todo and {"dc_assets", "capex_projects"} & set(todo):
            # a file from before DX-6: drop the links, or (SQLite without FK) they would point at restored ids
            db.execute(Base.metadata.tables["capex_asset"].delete())
        for name in todo:
            ctx["table"] = name
            entry, table = R.TABLES[name], Base.metadata.tables[name]
            rows = parsed.rows[name]
            if entry.filtered:
                rows = [r for r in rows if R.saved_key(r.get("key", ""))]
            rows, drop = _with_secrets(name, table, rows, parsed.secrets)
            dropped += drop
            if entry.mode == "upsert":
                counts[name] = _upsert(db, name, entry, rows, user.username)
            else:
                _insert_rows(db, table, rows)
                counts[name] = len(rows)
        if "maint_window" in parsed.rows:       # windows of scope all / system keep their meaning; scope ci is relinked
            mw = Base.metadata.tables["maint_window"]
            db.execute(delete(mw).where(mw.c.scope != "ci"))
            keep = [{k: v for k, v in r.items() if k not in ("id", "ciRef")} for r in parsed.rows["maint_window"] if not R.ci_window(r)]
            for batch in _batches(keep):
                db.execute(insert(mw), batch)
            counts["maint_window"] = len(keep)
        if linked:
            _relink_systems(db, linked, {r["id"] for r in parsed.rows["systems"] if r.get("id") is not None})
        ctx["table"] = "sequences"
        _reset_sequences(db, todo)
    groups = {key: sum(c for n, c in counts.items() if R.TABLES[n].group == key) for key, _ in R.GROUPS}
    return {"groups": groups, "droppedChannels": dropped, "warnings": warnings}
