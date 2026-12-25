"""One-shot undo of a delete: the rows are kept server-side for 24 hours, in the transaction that deletes them.

Kept in `cache_entry` (key `undo.<kind>.<id>`): not shown by any page, not in the config backup, dropped when used or expired."""
import datetime as dt
import json
from typing import Any, Dict, List

from fastapi import HTTPException
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import Base
from .models import CacheEntry, utcnow

WINDOW = dt.timedelta(hours=24)
GONE = "Không còn bản để hoàn tác: đã hoàn tác rồi hoặc đã quá 24 giờ."


def keep(db: Session, kind: str, id_: int, objs: List[Any], **extra) -> None:
    """Remember `objs` (parents first) + `extra` before the caller deletes them; the caller commits."""
    from .config_backup.export import _json_value
    rows = [[o.__tablename__, {c.name: _json_value(getattr(o, c.key)) for c in o.__table__.columns}] for o in objs]
    db.merge(CacheEntry(key=f"undo.{kind}.{id_}", value=json.dumps({"rows": rows, **extra}, ensure_ascii=False), computed_at=utcnow()))


def purge(db: Session) -> int:
    """Expired records (retention job)."""
    return db.query(CacheEntry).filter(CacheEntry.key.like("undo.%"), CacheEntry.computed_at < utcnow() - WINDOW).delete(synchronize_session=False)


def take(db: Session, kind: str, id_: int) -> Dict[str, Any]:
    """The kept record, removed in this transaction so only one caller gets it (a rollback puts it back); 409 when there is none."""
    q = db.query(CacheEntry).filter(CacheEntry.key == f"undo.{kind}.{id_}", CacheEntry.computed_at >= utcnow() - WINDOW)
    value = q.with_entities(CacheEntry.value).scalar()
    if value is None or q.delete(synchronize_session=False) != 1:
        raise HTTPException(409, GONE)
    return json.loads(value)


def put_back(db: Session, rows: List[List[Any]]) -> None:
    """Insert kept rows with their old ids; a unique clash or a missing required reference raises IntegrityError.
    An optional reference deleted meanwhile (rack, supplier …) becomes NULL, as ON DELETE SET NULL would have left it."""
    from .config_backup.restore import _decode
    for name, row in rows:
        table = Base.metadata.tables[name]
        for fk in table.foreign_keys:
            v = row.get(fk.parent.name)
            if v is not None and db.execute(select(fk.column).where(fk.column == v)).first() is None:
                if not fk.parent.nullable:      # SQLite does not check it on insert
                    raise IntegrityError(f"{name}.{fk.parent.name}", None, ValueError("missing reference"))
                row[fk.parent.name] = None
        db.execute(insert(table), _decode(table, [row]))
