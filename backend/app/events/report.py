"""Báo cáo "Sự cố & SLA" — one source of numbers for the PDF, the Excel and the ISO A.5.24-A.5.27 evidence.

Covers [start, end) (UTC): incident statistics, the incidents opened in it, the vCenter changes in it and — only when the
period is one month — the SLA of every system. Incident status is the one at export time, not at the end of the period."""
import datetime as dt
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from . import changes, service, sla
from .. import vm_ip
from ..timeutil import to_iso_utc

MAX_INCIDENTS = 2000                 # Excel ceiling; the PDF lists PDF_ROWS and points to the Excel for the rest
MAX_CHANGES = 2000
PDF_ROWS = 200


def build(db: Session, start: dt.datetime, end: dt.datetime, label: str, osc=None, month: Optional[str] = None) -> Dict[str, Any]:
    """month 'YYYY-MM' = the period is that Vietnam month → SLA included; None (quarter / year) → no SLA."""
    last = end - dt.timedelta(seconds=1)
    vs, vl = (t + dt.timedelta(hours=7) for t in (start, last))
    months = (vl.year - vs.year) * 12 + vl.month - vs.month + 1
    inc = service.list_incidents(db, osc=osc, limit=MAX_INCIDENTS, since=start, until=end)
    rows = changes.between(db, start, end, osc, MAX_CHANGES + 1)
    by_kind = changes.count_by_kind(db, start, end, osc)
    stats = service.stats(db, months, osc, now=last, until=end)
    # rule 9: one IP lookup for every VM CI shown (incident object / root, top objects); matched on the VM name alone
    vm_ip.attach(db, [c for i in inc["items"] for c in (i["ci"], i["root"]) if c and c["type"] == "vm"]
                 + [t["ci"] for t in stats["topCis"] if t["ci"] and t["ci"]["type"] == "vm"], vm_key="name", vc_key=None)
    return {"label": label, "start": to_iso_utc(start), "end": to_iso_utc(end), "generatedAt": to_iso_utc(dt.datetime.utcnow()),
            "stats": stats,
            "incidents": {"items": inc["items"], "truncated": inc["truncated"]},
            "changes": {"total": sum(r["count"] for r in by_kind), "byKind": by_kind, "items": rows[:MAX_CHANGES], "truncated": len(rows) > MAX_CHANGES},
            "sla": sla.report(db, month, sla.scope_system_ids(db, osc)) if month else None,
            "ownerScope": osc.describe(db) if osc is not None and osc.active else ""}


def vn_time(iso: Optional[str]) -> str:
    from ..timeutil import to_vn_str
    return to_vn_str(dt.datetime.fromisoformat(iso.rstrip("Z"))) if iso else ""


def record_note(s: Optional[Dict[str, Any]]) -> str:
    """What the SLA of this month cannot vouch for (sla.report), "" when the whole month was recorded."""
    if not s:
        return ""
    if s["noData"]:
        return "Chưa tính SLA: ICO chưa ghi nhận sự kiện nào trong hoặc trước tháng này."
    if s["noRecord"]:
        return "ICO chưa ghi nhận sự kiện nào: 100 % nghĩa là chưa có dữ liệu gián đoạn, chưa phải bằng chứng."
    return f"ICO ghi nhận sự kiện đầu tiên lúc {vn_time(s['recordedFrom'])}: phần tháng trước đó tính là không gián đoạn vì chưa có dữ liệu." if s["recordedFrom"] else ""


def minutes(v: Optional[float]) -> str:
    from ..pdf_kit import vn
    return "—" if v is None else f"{vn(v)} phút"


def sla_pass_pct(d: Dict[str, Any]) -> Optional[float]:
    s = d["sla"]["summary"] if d.get("sla") else None
    return round((s["systems"] - s["breach"]) * 100 / s["systems"], 1) if s and s["systems"] else None
