"""Bulk INSERT that stays one executemany batch: SQLAlchemy drops None values and starts a new statement at every change of
the key set, so inventory rows with optional columns went out as ~1 INSERT per VM (976 statements for 1.278 VMs)."""
import functools
from typing import Any, Dict, List, Tuple

from sqlalchemy import insert, inspect
from sqlalchemy.orm import Session


@functools.lru_cache(maxsize=None)
def _defaults(model) -> Tuple[Dict[str, Any], frozenset]:
    """({column: constant default}, columns whose default only applies when the key is absent)."""
    const, absent = {}, set()
    for attr in inspect(model).column_attrs:
        col = attr.columns[0]
        if col.default is not None and col.default.is_scalar:
            const[attr.key] = col.default.arg
        elif col.default is not None or col.server_default is not None or col.primary_key:
            absent.add(attr.key)
    return const, frozenset(absent)


def insert_rows(db: Session, model, rows: List[Dict[str, Any]]) -> None:
    """INSERT dicts (attribute names, same keys in every row). None = the column's default when it has one, else NULL."""
    if not rows:
        return
    const, absent = _defaults(model)
    db.execute(insert(model).execution_options(render_nulls=True),
               [{k: const.get(k) if v is None else v for k, v in r.items() if v is not None or k not in absent} for r in rows])
