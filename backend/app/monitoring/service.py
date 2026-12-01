"""Zabbix block of the VM card: reads exactly the hosts the CI registry matched (attrs.zabbix), not the whole table."""
import json
from typing import Any, Dict, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .models import ZbxHost


def vm_block(db: Session, z: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    refs = [(h["source"], h["hostid"]) for h in (z or {}).get("hosts") or []]
    if not refs:
        return None
    rows = db.query(ZbxHost).filter(or_(*[and_(ZbxHost.source_key == s, ZbxHost.hostid == i) for s, i in refs])).order_by(ZbxHost.host).all()
    return {"monitored": bool(z.get("monitored")), "matchedBy": z.get("matchedBy") or [], "confidence": z.get("confidence"),
            "hosts": [{"host": h.host, "name": h.name, "enabled": bool(h.enabled), "maintenance": bool(h.maintenance),
                       "discovered": bool(h.discovered), "available": h.available,
                       "groups": json.loads(h.groups_json or "[]")} for h in rows]}
