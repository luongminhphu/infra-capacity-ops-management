"""Configuration file (.zip): manifest.json + tables/<table>.json + secrets.enc (B2).
Secrets never appear in plain text outside secrets.enc, which only opens with the file password."""
import base64
import datetime as dt
import decimal
import hashlib
import io
import json
import zipfile
from typing import Any, Dict, List, Tuple

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import secrets_box
from ..cmdb.models import Ci
from ..config import get_settings
from ..database import Base
from . import crypto, registry as R

FORMAT = 1
_CHUNK = 500


def _json_value(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return str(v)
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return base64.b64encode(bytes(v)).decode()
    return v


def _ci_refs(db: Session, ids: set) -> Dict[int, Dict[str, Any]]:
    """Identity of each CI as the builder rebuilds it on another install (type + source_kind + source_key; the CI ids differ)."""
    out: Dict[int, Dict[str, Any]] = {}
    ids = sorted(ids)
    for i in range(0, len(ids), _CHUNK):
        for cid, type_, name, kind, key, attrs in db.execute(
                select(Ci.id, Ci.type, Ci.name, Ci.source_kind, Ci.source_key, Ci.attrs).where(Ci.id.in_(ids[i:i + _CHUNK]))):
            out[cid] = {"type": type_, "sourceKind": kind, "sourceKey": key,
                        "vcenterKey": json.loads(attrs or "{}").get("vcenterKey") or "", "name": name}
    return out


def _table_rows(db: Session, name: str, entry: R.Entry) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """(rows without secret columns, secrets {pk: {col: value}}, unreadable [{table, column, pk}])."""
    table = Base.metadata.tables[name]
    stmt = select(table)
    if entry.where:
        stmt = stmt.where(text(entry.where))
    pk = [c.name for c in table.primary_key.columns]
    stmt = stmt.order_by(*table.primary_key.columns)
    secret_cols = [c for t, c in R.SECRET_COLUMNS if t == name]
    rows, secrets, unreadable = [], {}, []
    for rec in db.execute(stmt).mappings():
        if name == "app_settings" and R.setting_saved(rec["key"]) is not True:
            continue
        row = {c: _json_value(v) for c, v in rec.items() if c not in entry.skip_cols and c not in secret_cols}
        key = "|".join(str(rec[c]) for c in pk)
        for col in secret_cols:
            token = rec[col]
            if not token:
                continue
            try:
                secrets.setdefault(key, {})[col] = token if (name, col) == ("users", "password_hash") else secrets_box.decrypt(token)
            except secrets_box.SecretUnreadable:
                unreadable.append({"table": name, "column": col, "pk": key})
        rows.append(row)
    return rows, secrets, unreadable


def build(db: Session, passphrase: str) -> bytes:
    if db.get_bind().dialect.name == "postgresql":
        db.rollback()      # a transaction can only change isolation before its first query; one snapshot for every table
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
    files: Dict[str, bytes] = {}
    tables, secrets, unreadable = [], {}, []
    for name, entry in R.TABLES.items():
        rows, sec, bad = _table_rows(db, name, entry)
        if entry.mode == "relink" and rows:
            ci_col = entry.ci_col
            refs = _ci_refs(db, {r[ci_col] for r in rows if r.get(ci_col) is not None
                                 and (name != "maint_window" or r.get("scope") == "ci")})
            for r in rows:
                if name == "maint_window" and r.get("scope") != "ci":
                    continue
                r["ciRef"] = refs.get(r.get(ci_col))     # None = the CI is gone: restore reports it as unmatched
        if sec:
            secrets[name] = sec
        unreadable += bad
        data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
        files[f"tables/{name}.json"] = data
        tables.append({"name": name, "group": entry.group, "mode": entry.mode, "rows": len(rows),
                       "sha256": hashlib.sha256(data).hexdigest()})
    params = crypto.params_new()
    keys = crypto.derive(params, passphrase)          # PBKDF2 runs once per export
    sealed = crypto.seal(secrets, keys)
    files["secrets.enc"] = sealed
    manifest = {
        "format": FORMAT, "app": "ico", "appVersion": get_settings().app_version,
        "exportedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "groups": [{"key": k, "label": lbl, "rows": sum(t["rows"] for t in tables if t["group"] == k)} for k, lbl in R.GROUPS],
        "tables": tables, "kdf": params, "secretsSha256": hashlib.sha256(sealed).hexdigest(),
        "unreadableSecrets": unreadable,
    }
    manifest["hmac"] = crypto.mac(manifest, keys)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        for fname, data in files.items():
            z.writestr(fname, data)
    return buf.getvalue()
