"""Leader step "xcheck": serial index + IP history, then the reconciliation rules (correlation/rules.py)."""
import datetime as dt
import logging
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from .. import metrics
from ..collectors.retention import delete_chunked, months_ago
from ..config import get_settings
from . import index
from .models import IpBinding, SerialIndex

logger = logging.getLogger(__name__)

RETENTION_MONTHS = 13            # IP history and resolved findings (decision 14.3 of ico-correlation.md)


def run(db: Session, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    ctx, counts = index.build(db, now)
    metrics.record(db, "correlation", [("build", "seconds", (counts.get("ms") or 0) / 1000),
                                       ("build", "serials", counts.get("serials"))], at=ctx.now)
    db.commit()
    return counts


def purge(db: Session, now: Optional[dt.datetime] = None) -> int:
    """Ended IP bindings older than 13 months, serial rows not seen for CMDB_RETIRE_DAYS. Chunked."""
    now = now or dt.datetime.utcnow()
    n = delete_chunked(db, IpBinding, IpBinding.ended_at < months_ago(now, RETENTION_MONTHS))
    n += delete_chunked(db, SerialIndex, SerialIndex.last_seen < now - dt.timedelta(days=max(1, get_settings().cmdb_retire_days)))
    return n
