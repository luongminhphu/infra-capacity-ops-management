"""Inbox chung (trang chủ) and Lịch việc & nhắc hạn — docs/design/super-app.md §2.2.

Each module contributes items from data already in the database (snapshots, backup jobs,
spend tables): no call to vCenter / NetBackup here. Items carry the minimum role / feature
needed to see them; the router filters per user and applies the user's acks.

Levels follow the 4 standard statuses: crit (VƯỢT NGƯỠNG), bad (CẢNH BÁO), warn (THEO DÕI),
plus task (việc chờ ai đó xử lý) and info."""
from urllib.parse import quote
import datetime as dt
import hashlib
import json
import logging
import math
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session, aliased
from .models import AuditLog, DatastoreState, User
from . import vm_ip
from .cmdb.models import vc_key
from .shared.text import vn_g
from .storage import paths

logger = logging.getLogger(__name__)

LEVELS = ("crit", "bad", "warn", "task", "info")
LEVEL_RANK = {k: i for i, k in enumerate(LEVELS)}
LEVEL_LABELS = {"crit": "VƯỢT NGƯỠNG", "bad": "CẢNH BÁO", "warn": "THEO DÕI", "task": "Chờ xử lý", "info": "Thông tin"}
SOURCE_LABELS = {      # sidebar order (Vận hành → Quy hoạch → Danh mục → Tài chính): home cards follow it
    "capacity": "Capacity", "headroom": "Capacity vượt ngưỡng", "runway": "Capacity sắp chạm ngưỡng", "contention": "Hiệu suất VM", "anomaly": "Bất thường", "reclaim": "Dọn rác hệ thống",
    "datastore": "Datastore", "guestdisk": "Ổ đĩa trong HĐH", "snapshot": "Snapshot VM", "alarm": "Alarm vCenter", "storage": "Mảng lưu trữ", "health": "Cảm biến host", "endpoint": "Bảo vệ endpoint", "agents": "Tuân thủ agent",
    "hardware": "Máy chủ", "backup": "Backup", "flex": "Flex Appliance", "dr": "Khôi phục & DR", "config": "Lệch cấu hình", "lifecycle": "Vòng đời & bản vá",
    "license": "License", "iso": "ISO 27001", "xcheck": "Đối soát dữ liệu", "asset": "Thiết bị Data Center", "system": "Hệ thống & Owner", "review": "Rà soát owner",
    "spend": "Ngân sách & hợp đồng", "storage_blob": "Kho file", "database": "Cơ sở dữ liệu"}
CACHE_SECONDS = 60
MAX_PER_SOURCE = 60           # shown per source to one person, after the items they marked done or hid (routers/home)
MAX_KEPT = 5 * MAX_PER_SOURCE # kept per source in the shared list, so hiding a full page brings up the next items
PUSH_LEVEL_PCT = 90.0
MAX_EVENTS = 20                # drill-down rows per inbox item          # decision 5: Discord alert at the 90 % level


def _key(*parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return raw if len(raw) <= 200 else raw[:150] + "#" + hashlib.sha1(raw.encode()).hexdigest()[:16]


def item(source: str, level: str, key: str, title: str, detail: str = "", page: str = "", query: str = "",
         due: Optional[dt.date] = None, feature: Optional[str] = None, role: Optional[str] = None,
         push: bool = False, alert_key: Optional[str] = None, page_label: str = "",
         facts: Optional[List[Dict[str, Any]]] = None, links: Optional[List[Dict[str, Any]]] = None,
         events: Optional[List[Dict[str, Any]]] = None, ci: Optional[Dict[str, Any]] = None, threat: Optional[str] = None) -> Dict[str, Any]:
    """role: None (any signed-in user) | 'spend:viewer|editor|approver' | 'admin'.
    alert_key: identity for Discord alerts when it must not change with the level (the inbox key does
    change, so a worsened item reappears after "Xong"); defaults to the key.
    page_label: text of the "open page" button when page + query point at this very object.
    facts: deep-dive rows of the detail pane, {label, value, kind?} (kind 'datetime' = ISO time).
    links: extra jumps, {label, page, query} (a page of the app), {label, entity: {type, name, vc}} (an entity card)
    or {label, href} (an external https link built by a checked helper, e.g. vcenter/links.object_url).
    events: the concrete events behind the item (alerts, failed jobs, sensors, parts), newest / worst first,
    {level, title, detail?, at?, page?, query?, entity?} — the drill-down to the root cause (max MAX_EVENTS).
    ci: the CI the item is about, for the event store (events/service.CiResolver): {type, key} or {type, name, vc?}.
    threat: 'malware' | 'open' — how "Làm trước" of the home page ranks an endpoint item (display only, not in any key)."""
    return {"key": key[:255], "source": source, "level": level, "title": title[:300], "detail": detail[:600], "page": page,
            "query": query, "pageLabel": page_label, "due": due, "feature": feature, "role": role, "push": push,
            "alertKey": (alert_key or key)[:255], "facts": facts or [], "links": links or [],
            "events": (events or [])[:MAX_EVENTS], "ci": ci, "threat": threat}


def _fact(label: str, value: Any, kind: str = "") -> Optional[Dict[str, Any]]:
    if value is None or value == "":
        return None
    return {"label": label, "value": value, **({"kind": kind} if kind else {})}


def _facts(*rows: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in rows if r]


def _entity_link(etype: str, name: Optional[str], vc: Optional[str]) -> List[Dict[str, Any]]:
    """Entity card link for a host / VM (other types have no card addressed by name)."""
    if etype not in ("host", "vm") or not name:
        return []
    return [{"label": f"Thẻ {'host' if etype == 'host' else 'VM'} {name}", "entity": {"type": etype, "name": name, "vc": vc or ""}}]


def _event(level: str, title: str, detail: str = "", at: Optional[str] = None, **jump: Any) -> Dict[str, Any]:
    ev = {"level": level, "title": str(title)[:300], "detail": str(detail or "")[:500], "at": at}
    ev.update({k: v for k, v in jump.items() if v})
    return ev


def _num(v: Optional[float], digits: int = 1) -> str:
    """vi-VN number for detail text (1.234,5)."""
    if v is None or not isinstance(v, (int, float)) or not math.isfinite(v):
        return "—"
    return f"{v:,.{digits}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


ALARM_STATUS_TEXT = {"red": "Đỏ", "yellow": "Vàng"}
ALARM_EVENT_LEVEL = {"red": "crit", "yellow": "bad"}
SEVERITY_LEVEL = {"critical": "crit", "error": "crit", "major": "bad", "warning": "warn", "minor": "warn", "info": "na"}
ENTITY_TEXT = {"host": "Host", "vm": "VM", "datastore": "Datastore", "cluster": "Cluster", "other": "Khác"}


def _pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:.0f}%"


# ---------------------------------------------------------------- providers
def capacity_items(db: Session) -> List[Dict[str, Any]]:
    from . import capacity, data_access
    from .config import get_settings
    hosts, vms, _ = data_access.get_latest_combined(db, None)
    if not hosts:
        return []
    policy = data_access.get_effective_policy(db, get_settings())
    out = []
    host_rows: Dict[tuple, List[Dict[str, Any]]] = {}
    for h in capacity.build_host_rows(hosts, vms, policy):
        host_rows.setdefault((h.get("vcenterKey") or "", h.get("cluster") or ""), []).append(h)

    def _hot(h: Dict[str, Any]) -> float:
        return max([x for x in (h.get("cpuPct"), h.get("ramPct")) if isinstance(x, (int, float)) and math.isfinite(x)] or [0])
    cluster_rows = capacity.build_cluster_rows(hosts, vms, policy)
    dup = {r["name"] for r in cluster_rows if r["label"] != r["name"]}      # same name on several vCenters
    for r in cluster_rows:
        cls = r["overall"]["cls"]
        m = r["model"]
        ckey = (r["vcenterKey"], r["name"]) if r["name"] in dup else (r["name"],)   # C-115: single-vCenter keys unchanged
        cpu, ram = (v if isinstance(v, (int, float)) and math.isfinite(v) else None for v in (m.get("cpuPct"), m.get("ramPct")))
        peak = max([x for x in (cpu, ram) if x is not None] or [0])
        if cls not in ("crit", "bad", "warn") and peak < PUSH_LEVEL_PCT:
            continue
        level = cls if cls in ("crit", "bad", "warn") else "warn"
        out.append(item("capacity", level, _key("cap", *ckey, level),
                        f"Cluster {r['label']}: CPU {_pct(cpu)} · RAM {_pct(ram)}",
                        f"{r['hosts']} host, {r['vms']} VM — {r['overall']['text']}. Xem chi tiết và đề xuất ở Capacity.",
                        page="dashboard", push=peak >= PUSH_LEVEL_PCT,
                        alert_key=_key("cap", *ckey),      # BEQ-04: one alert per cluster, whatever the level
                        ci={"type": "cluster", "key": vc_key(r["vcenterKey"], r["name"])},
                        facts=_facts(_fact("CPU (so với ngưỡng)", _pct(cpu)), _fact("RAM (so với ngưỡng)", _pct(ram)),
                                     _fact("Overcommit vCPU : core", _num(m.get("cpuOvercommit"), 2)),
                                     _fact("RAM cấp / RAM vật lý", _num(m.get("ramOvercommit"), 2)),
                                     _fact("Host · VM bật", f"{r['hosts']} · {m.get('poweredOnCount', 0)}")),
                        events=[_event(h["overall"]["cls"] if h["overall"]["cls"] in ("ok", "warn", "bad", "crit") else "na",
                                       f"Host {h.get('host')}: CPU {_pct(h.get('cpuPct'))} · RAM {_pct(h.get('ramPct'))}",
                                       f"{h.get('vmCount', 0)} VM bật, {_num(h.get('vcpuUsed'), 0)} vCPU, {_num(h.get('ramUsedGB'), 0)} GB RAM cấp.",
                                       entity={"type": "host", "name": h.get("host"), "vc": h.get("vcenterKey") or ""})
                                for h in sorted(host_rows.get((r["vcenterKey"], r["name"]), []), key=_hot, reverse=True)[:8]]))
    return out


def headroom_items(db: Session) -> List[Dict[str, Any]]:
    """One item per cluster with a host VƯỢT NGƯỠNG or that cannot lose one host — the two things the Capacity page shows red
    that the 90 % `capacity` item (cluster totals) misses. Inbox only, like `runway`: no event, no alert, no SLA / score."""
    from . import capacity, data_access
    from .config import get_settings
    hosts, vms, _ = data_access.get_latest_combined(db, None)
    if not hosts:
        return []
    policy = data_access.get_effective_policy(db, get_settings())
    over: Dict[tuple, List[Dict[str, Any]]] = {}
    for h in capacity.build_host_rows(hosts, vms, policy):
        if h["overall"]["cls"] == "crit":
            over.setdefault((h.get("vcenterKey") or "", h.get("cluster") or ""), []).append(h)
    out = []
    for r in capacity.evaluate_ha_headroom(hosts, vms, policy):
        ckey = (r["vcenterKey"] or "", r["cluster"] or "")
        hot, lost = over.get(ckey, []), r["eligible"] and not r["survives"] and not r["overNow"]      # over already: the `capacity` item says it
        if not hot and not lost:
            continue
        what = [n for n, k in (("CPU", "cpuStatus"), ("RAM", "ramStatus")) if any(h[k]["cls"] == "crit" for h in hot)]
        why = ([f"{len(hot)} host vượt ngưỡng {', '.join(what)}"] if hot else []) + (["không chịu được mất 1 host"] if lost else [])
        after = ([f"Mất 1 host: CPU {_num(r['cpuPctAfter'])}\u00a0% · RAM {_num(r['ramPctAfter'])}\u00a0% ngưỡng."] if lost else [])
        names = [f"Host {h.get('host')}: CPU {_num(h.get('cpuPct'))}\u00a0% · RAM {_num(h.get('ramPct'))}\u00a0%" for h in hot]
        out.append(item("headroom", "crit", _key("headroom", *ckey, *(["host"] if hot else []), *(["n1"] if lost else [])), f"Cluster {r['label']}: {', '.join(why)}",
                        " ".join(after + ([f"{'; '.join(names[:3])}."] if names else [])) + " Dời VM hoặc bổ sung host.",
                        page="dashboard", ci={"type": "cluster", "key": vc_key(r["vcenterKey"], r["cluster"])},
                        events=[_event("crit", n, entity={"type": "host", "name": h.get("host"), "vc": ckey[0]}) for n, h in zip(names, hot)]))
    return out


def backup_items(db: Session) -> List[Dict[str, Any]]:
    from .config import get_settings
    if not get_settings().netbackups():
        return []
    from .backup.service import build_summary
    rep = build_summary(db, "all", 7)
    if not rep.get("available", True) and not rep.get("kpis"):
        return []
    out = []
    k = rep.get("kpis") or {}
    for metric, label, page in (("successRate", "Tỷ lệ backup thành công 7 ngày", "bk-jobs"),
                                ("coveragePct", "Độ phủ backup VM", "bk-coverage"),
                                ("rpoCompliancePct", "Client đạt RPO", "bk-clients")):
        v = k.get(metric)
        if v is not None and v < PUSH_LEVEL_PCT:
            out.append(item("backup", "bad", _key("bk", metric, "lt90"), f"{label}: {v:.1f}% (dưới 90%)".replace(".", ","),
                            "Mức cảnh báo vận hành — đã gửi Discord nếu có kênh nhận cảnh báo.", page=page, feature="backup", push=True))
    sev = {"critical": "crit", "warning": "warn"}     # same level as the Backup page (BK_SEV: critical → VƯỢT NGƯỠNG)
    failed = rep.get("failedJobs") or []
    group_key = {g["label"]: g["group"] for g in rep.get("failureGroups") or []}

    def job_event(j: Dict[str, Any]) -> Dict[str, Any]:
        return _event("crit" if (j.get("status") or 0) > 1 else "warn",
                      f"Job {j.get('jobId')} · {j.get('client') or '—'} · status {j.get('status')}",
                      f"{(j.get('statusText') or '').rstrip('.')}. Policy {j.get('policy') or '—'}{(', ' + j['schedule']) if j.get('schedule') else ''}.".strip(),
                      j.get("startTime"), page="bk-jobs", query=f"q={quote(str(j.get('jobId')))}")
    for f in rep.get("findings") or []:
        level = sev.get(f.get("severity"))
        if not level:
            continue
        area, ent = f.get("area"), f.get("entity") or ""
        page, query, page_label, events = "bk-overview", "", "", []
        if area == "Client" and not ent.endswith(" client"):
            page, query, page_label = "bk-clients", f"client={quote(ent)}", "Xem client này"
            events = [job_event(j) for j in failed if j.get("client") == ent]
        elif area == "Client":
            names = [n.strip() for n in (f.get("detail") or "").split(",") if n.strip()]
            page = "bk-clients"
            events = [_event("warn", n, "Quá RPO", page="bk-clients", query=f"client={quote(n)}") for n in names]
        elif area == "Nguyên nhân lỗi":
            page, page_label = "bk-jobs", "Xem job lỗi"
            events = [job_event(j) for j in failed if j.get("group") == ent or group_key.get(ent) == j.get("group")]
        elif area == "Policy" and not ent.endswith(" policy"):
            page, query, page_label = "bk-jobs", f"q={quote(ent)}", "Xem job của policy"
            events = [job_event(j) for j in failed if j.get("policy") == ent]
        elif area == "Job" and (f.get("title") or "").startswith("Job "):
            page, query, page_label = "bk-jobs", f"q={quote((f.get('title') or '').split()[1])}", "Xem job này"
        elif area == "Job" and "thành công" in (f.get("title") or ""):
            page = "bk-jobs"
            events = [job_event(j) for j in failed]
        elif area == "Storage":
            page = "bk-storage"
        title = f.get("title") or ""
        if ent and ent not in title:        # the entity once: schedule findings already start with it ("WIN-FS-DAILY: 2 đêm …")
            title = f"{title} — {ent}"
        # the numbers of the title change at every sync ("23 job lỗi …" → "18 job lỗi …"): kept in the key they dropped the assignee
        raw = f.get("title") or ""
        ident = f.get("key") or f"{re.sub(r'^[0-9]+ ', '# ', ent)}|{' '.join(raw.split()[:2]) if raw.startswith('Job ') else re.sub(r'[0-9][0-9.,]*', '#', raw)}"
        out.append(item("backup", level, _key("bkf", area, ident, level), title,
                        f"{f.get('detail') or ''} {('→ ' + f['action']) if f.get('action') else ''}".strip(),
                        page=page, query=query, page_label=page_label, feature="backup",
                        alert_key=_key("bkf", area, ident),      # one incident per object while its title or level changes
                        facts=_facts(_fact("Nhóm", area), _fact("Đối tượng", ent)), events=events,
                        ci={"type": "backup_client", "name": ent} if area == "Client" and ent else None))
    return out


def license_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    from .models import LicenseEntitlement
    from .spend import renewals
    out, muted = [], renewals.mutes(db, "entitlement")
    for e in db.query(LicenseEntitlement).filter(LicenseEntitlement.valid_to.isnot(None), LicenseEntitlement.kind == "owned"):
        if str(e.id) in muted:
            continue
        days = (e.valid_to.date() - today).days
        if days > 90:
            continue
        level = "crit" if days < 0 else ("bad" if days <= 30 else "warn")
        out.append(item("license", level, _key("lic", e.id, level),
                        f"License {e.product} ({vn_g(e.quantity)} {e.metric}) {'đã hết hạn' if days < 0 else f'hết hạn sau {days} ngày'}",
                        f"Phạm vi: {e.scope_cluster or e.scope_vcenter or 'toàn bộ'}.", page="lic-assess",
                        due=e.valid_to.date(), feature="license"))
    return out


def _due_text(d: int, upcoming: str = "Đến hạn sau") -> str:
    return f"Quá hạn {-d} ngày" if d < 0 else f"{upcoming} {d} ngày"


def _due_level(d: int, bad_days: int) -> str:
    return "crit" if d < 0 else ("bad" if d <= bad_days else "warn")


def spend_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    from .spend import renewals, service, settings as spend_settings
    from .spend.models import Contract, ContractPayment, OpexItem, Proposal, Quotation, QuoteRequest
    cfg = spend_settings.load(db)
    out = []
    horizon = today + dt.timedelta(days=max(cfg.reminder_days))
    ending = (db.query(OpexItem).filter(OpexItem.status == "active", OpexItem.end_date <= horizon)
              .order_by(OpexItem.end_date).limit(MAX_KEPT).all())
    muted = renewals.opex_mutes(db, [o.id for o in ending], today)
    for o in ending:
        if str(o.id) in muted:
            continue
        st = service.derived_status(o, today, cfg)
        level = {"crit": "crit", "bad": "bad", "warn": "warn"}.get(st["tone"])
        if not level:
            continue
        d = st["daysLeft"]
        out.append(item("spend", level, _key("opx", o.code, level), f"{o.code} — {o.title}",
                        f"{_due_text(d, 'Hết hạn sau')} ({service.date_vn(o.end_date)}) · "
                        f"{service.money_vn(o.amount_gross)}.", page="spend-opex", query=f"code={quote(o.code)}", due=o.end_date,
                        feature="spend", role="spend:viewer"))
    pays = (db.query(ContractPayment, Contract).join(Contract, Contract.id == ContractPayment.contract_id)
            .filter(ContractPayment.status.in_(("pending", "submitted")), ContractPayment.due_date.isnot(None),
                    ContractPayment.due_date <= today + dt.timedelta(days=30))
            .order_by(ContractPayment.due_date).limit(MAX_KEPT).all())
    for p, c in pays:
        d = (p.due_date - today).days
        level = _due_level(d, 7)
        out.append(item("spend", level, _key("pay", p.id, level), f"{c.code} — đợt {p.seq}: {p.title}",
                        f"{_due_text(d)} ({service.date_vn(p.due_date)}) · "
                        f"{service.money_vn(p.amount)} · {'đã nộp hồ sơ' if p.status == 'submitted' else 'chờ hồ sơ'}.",
                        page="spend-contracts", query=f"code={quote(c.code)}&pay={p.id}", due=p.due_date, feature="spend", role="spend:viewer"))
    comparing = db.query(QuoteRequest).filter(QuoteRequest.status == "comparing").limit(MAX_KEPT).all()
    # Quotation counts per (request, state) in one grouped query (not one query per request).
    q_counts: Dict[Tuple[int, str], int] = {}
    if comparing:
        q_counts = {(rid, st): n for rid, st, n in
                    db.query(Quotation.request_id, Quotation.state, func.count(Quotation.id))
                    .filter(Quotation.request_id.in_([r.id for r in comparing]),
                            Quotation.state.in_(("verified", "extracted")))
                    .group_by(Quotation.request_id, Quotation.state).all()}
    for r in comparing:
        verified = q_counts.get((r.id, "verified"), 0)
        waiting = q_counts.get((r.id, "extracted"), 0)
        if waiting:
            out.append(item("spend", "task", _key("qtv", r.code, waiting), f"{r.code} — {waiting} báo giá chờ kiểm tra",
                            f"{r.title}: đối chiếu dòng đọc được với file gốc rồi bấm “Đã kiểm tra”.", page="spend-quotes",
                            feature="spend", role="spend:editor"))
        if verified >= r.min_quotes:
            out.append(item("spend", "task", _key("qts", r.code), f"{r.code} — đủ {verified} báo giá, chờ chọn nhà cung cấp",
                            r.title, page="spend-quotes", feature="spend", role="spend:approver"))
    for p in db.query(Proposal).filter(Proposal.status == "submitted").limit(MAX_KEPT):
        out.append(item("spend", "task", _key("tt", p.code), f"{p.code} — tờ trình chờ duyệt", p.subject,
                        page="spend-proposals", feature="spend", role="spend:approver"))
    from .spend import renovation as rv
    for m in rv.open_milestones(db, today + dt.timedelta(days=rv.MILESTONE_SOON_DAYS), limit=MAX_KEPT):
        d = (m.due_date - today).days
        level = _due_level(d, 3)
        out.append(item("spend", level, _key("ms", m.id, level), f"{m.code} — mốc {m.name}",
                        f"{_due_text(d)} ({service.date_vn(m.due_date)}) · giai đoạn {rv.PHASE_LABELS[m.phase]} · {m.project}.",
                        page="spend-renovations", query=f"code={quote(m.code)}", due=m.due_date, feature="spend", role="spend:viewer"))
    from .spend.models import BudgetPlan
    for bp in db.query(BudgetPlan).filter(BudgetPlan.status == "submitted").limit(MAX_KEPT):
        out.append(item("spend", "task", _key("kh", bp.id, bp.row_version), f"Kế hoạch ngân sách FY {bp.fiscal_year} (v{bp.version}) chờ duyệt",
                        bp.name, page="spend-plan", feature="spend", role="spend:approver"))
    return out


def system_items(db: Session) -> List[Dict[str, Any]]:
    """Admin-only: AI cost of the month at / over the alert threshold (decision: 50 USD) or the budget."""
    from . import ai_platform
    cfg = ai_platform.config(db)
    if cfg is None or not cfg.provider or cfg.provider == "none":
        return []
    spent = ai_platform.month_cost(db)
    budget = cfg.budget_usd if cfg.budget_usd is not None else 100
    alert = cfg.alert_usd if cfg.alert_usd is not None else 50
    if spent < alert:
        return []
    level = "crit" if spent >= budget else "bad"
    month = dt.date.today().strftime("%Y-%m")
    return [item("system", level, _key("ai-cost", month, level),
                 f"Chi phí AI tháng này {spent:.2f} USD".replace(".", ",") + (" — đã chạm hạn mức, AI tạm dừng" if level == "crit" else f" (≥ {alert} USD)"),
                 f"Hạn mức {budget} USD / tháng. Xem theo tác vụ ở Cài đặt → AI & MCP.", page="set-ai", role="admin")]


# ---------------------------------------------------------------- infrastructure health (app/infra.py)
ALARM_CI_TYPE = {"host": "hypervisor_host"}           # alarm entityType → CI type (vm / datastore / cluster are the same)


def datastore_items(db: Session) -> List[Dict[str, Any]]:
    from . import infra
    out = []
    for d in infra.datastores(db):
        if d["level"] == "ok":
            continue
        out.append(item("datastore", d["level"], _key("ds", d["vcenterKey"], d["key"], d["level"]),
                        f"Datastore {d['name']}: dùng {_pct(d['usedPct'])}"
                        + _full(d),
                        "; ".join(d["reasons"]) + f". Cluster: {', '.join(d['clusters']) or '—'}.",
                        page="infra-ds", query=f"ds={quote(d['vcenterKey'] + '|' + d['key'])}",
                        page_label="Xem datastore này", alert_key=_key("ds", d["vcenterKey"], d["key"]),
                        ci={"type": "datastore", "key": vc_key(d["vcenterKey"], d["key"])},
                        facts=_facts(_fact("vCenter", d["vcenterKey"]), _fact("Cluster", ", ".join(d["clusters"])),
                                     _fact("Đã dùng", _pct(d["usedPct"])),
                                     _fact("Đầy sau", f"~{max(1, round(d['daysToFull']))} ngày" if d.get("daysToFull") is not None else None),
                                     _fact("Storage", f"{d['storage']['array']} · {d['storage']['volume']}" if d.get("storage") else None)),
                        events=[_event(d["level"], r) for r in d["reasons"]]))
    return out


def _full(d: Dict[str, Any]) -> str:
    return f" · đầy sau ~{max(1, round(d['daysToFull']))} ngày" if d.get("daysToFull") is not None else ""


def guestdisk_items(db: Session) -> List[Dict[str, Any]]:
    """GD-2: one item per VM with a partition at CẢNH BÁO or worse, or one that fills within 30 days (steady THEO DÕI stays on the VM card)."""
    from .monitoring import service as monitoring
    out = []
    for m in monitoring.vm_metrics(db).values():
        bad = [d for d in m["disks"] if monitoring.needs_action(d)]
        if not bad:
            continue
        top, vc, vm = bad[0], m["vcenterKey"], m["vm"]
        level = _slow_burn(m["level"])      # a full partition is a lasting state, not an outage (no SLA downtime)
        ip_only = "" if m.get("confidence") == "high" else " (host Zabbix ghép theo IP — kiểm tra đúng máy)"
        capped = " · Ổ đang VƯỢT NGƯỠNG; Inbox ghi CẢNH BÁO vì đầy dần, chưa tính là gián đoạn." if m["level"] == "crit" else ""
        out.append(item("guestdisk", level, _key("gd", vc, vm, level), f"VM {vm}: ổ {top['fs']} dùng {_num(top['usedPct'])} %{_full(top)}",
                        "; ".join(f"{d['fs']} {_num(d['usedPct'])} %{_full(d)}" for d in bad) + ip_only + capped, alert_key=_key("gd", vc, vm),
                        page="infra-guest", query=f"vm={quote(vm)}", page_label="Xem ổ đĩa của VM",
                        ci={"type": "vm", "name": vm, "vc": vc}, links=_entity_link("vm", vm, vc),
                        facts=_facts(_fact("vCenter", vc), _fact("Số phân vùng", str(len(m["disks"])))),
                        events=[_event(_slow_burn(d["level"]), f"{vm}: ổ {d['fs']} dùng {_num(d['usedPct'])} %{_full(d)}", at=d["measuredAt"],
                                       entity={"type": "vm", "name": vm, "vc": vc}) for d in bad]))
    return out


def snapshot_items(db: Session) -> List[Dict[str, Any]]:
    from . import infra
    out = []
    for s in infra.snapshots(db):
        if s["level"] in ("ok", "warn"):      # watch-level snapshots: page only
            continue
        out.append(item("snapshot", s["level"], _key("snap", s["vcenterKey"], s["vm"], s["level"]),
                        f"VM {s['vm']}: {s['count']} snapshot, cũ nhất {s['ageDays']:.0f} ngày".replace(".", ","),
                        "; ".join(s["reasons"]) + ". Xoá / hợp nhất snapshot sau khi xác nhận với chủ VM.",
                        page="infra-snap", query=f"vm={quote(s['vm'])}", page_label="Xem snapshot của VM",
                        alert_key=_key("snap", s["vcenterKey"], s["vm"]), ci={"type": "vm", "name": s["vm"], "vc": s["vcenterKey"]},
                        facts=_facts(_fact("vCenter", s["vcenterKey"]), _fact("Cluster", s.get("cluster")), _fact("Host", s.get("host")),
                                     _fact("Snapshot cũ nhất", s.get("oldestAt"), "datetime")),
                        events=[_event(s["level"], f"Snapshot {i.get('name') or '—'}", i.get("description") or "", i.get("createdAt"))
                                for i in sorted(s.get("items") or [], key=lambda i: i.get("createdAt") or "")],
                        links=_entity_link("vm", s["vm"], s["vcenterKey"])))
    return out


def alarm_items(db: Session) -> List[Dict[str, Any]]:
    """One item per active alarm; events = every active alarm on the same object + its hardware sensors
    (several alarms on one host usually share one root cause)."""
    from . import infra
    out = []
    every = infra.alarms(db)
    by_entity: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for x in every:
        by_entity.setdefault((x["vcenterKey"], x["entityType"], x["entity"]), []).append(x)
    sensors = {(h["vcenterKey"], h["host"]): h for h in infra.host_health(db) if h["level"] != "ok"}
    # A storage alarm of a host gets the LUNs behind it (VC-5), read once and only when there is such an alarm.
    on_storage = lambda a: a["entityType"] == "host" and "storage" in a["alarm"].lower()  # noqa: E731
    readings, used = {}, {}
    names = {a["entity"] for a in every if on_storage(a) and not a["acknowledged"]}
    if names:
        readings, used = paths.current(db, hosts=names), paths.used_luns(db.query(DatastoreState))
    for a in every:
        if a["acknowledged"]:
            continue
        found = paths.problems(a["vcenterKey"], readings.get((a["vcenterKey"], a["entity"])), used) if on_storage(a) else {}
        luns = [(kind, r) for kind in paths.KINDS for r in found.get(kind, [])][:8]
        out.append(item("alarm", a["level"], _key("alarm", a["vcenterKey"], a["key"], a["status"]),
                        f"Alarm {a['alarm']} — {a['entity']}",
                        f"vCenter {a['vcenterKey']}, {a['entityType']}{(', cluster ' + a['cluster']) if a.get('cluster') else ''}.",
                        page="infra-alarm", query=f"alarm={quote(a['vcenterKey'] + '|' + a['key'])}", page_label="Xem alarm này",
                        alert_key=_key("alarm", a["vcenterKey"], a["key"]),
                        ci={"type": ALARM_CI_TYPE.get(a["entityType"], a["entityType"]), "name": a["entity"], "vc": a["vcenterKey"]},
                        facts=_facts(_fact("Alarm", a["alarm"]), _fact("Trạng thái trên vCenter", ALARM_STATUS_TEXT.get(a["status"], a["status"])),
                                     _fact("Đối tượng", f"{ENTITY_TEXT.get(a['entityType'], a['entityType'])} {a['entity']}"),
                                     _fact("Cluster", a.get("cluster")), _fact("vCenter", a["vcenterKey"]),
                                     _fact("Kích hoạt lúc", a.get("at"), "datetime")),
                        events=[_event(ALARM_EVENT_LEVEL.get(x["status"], "warn"), f"Alarm {x['alarm']}",
                                       ("Alarm đang xem. " if x is a else "Cùng đối tượng. ") + ("Đã xác nhận trên vCenter." if x["acknowledged"] else "Chưa xác nhận."),
                                       x.get("at"), page="infra-alarm", query=f"alarm={quote(x['vcenterKey'] + '|' + x['key'])}")
                                for x in by_entity.get((a["vcenterKey"], a["entityType"], a["entity"]), [])]
                        + [_event("bad" if kind == paths.LOST else "warn", f"LUN {r['lun']}", paths.lun_text(r)) for kind, r in luns]
                        + [_event(i.get("state") == "red" and "crit" or "bad", f"Cảm biến {i.get('name')}",
                                  f"{i.get('kind') or ''}{(' · ' + str(i['reading'])) if i.get('reading') is not None else ''}".strip(" ·"),
                                  page="infra-health", query=f"host={quote(a['entity'])}")
                           for i in (sensors.get((a["vcenterKey"], a["entity"])) or {}).get("issues", []) if a["entityType"] == "host"],
                        links=([{"label": "Mở trên vSphere Client", "href": a["vsphereUrl"]}] if a.get("vsphereUrl") else [])
                        + _entity_link(a["entityType"], a["entity"], a["vcenterKey"])
                        + ([{"label": "Đối soát đường tới LUN", "page": "assets-xcheck", "query": "rule=X10"}] if luns else [])
                        + ([{"label": f"Datastore {a['entity']}", "page": "infra-ds", "query": f"ds={quote(a['vcenterKey'] + '|' + a['entity'])}"}]
                           if a["entityType"] == "datastore" else [])
                        + ([{"label": f"Sức khoẻ phần cứng {a['entity']}", "page": "infra-health", "query": f"host={quote(a['entity'])}"}]
                           if a["entityType"] == "host" else [])))
    return out


def health_items(db: Session) -> List[Dict[str, Any]]:
    from . import infra
    out = []
    for h in infra.host_health(db):
        if h["level"] == "ok" or h["maintenance"]:
            continue
        out.append(item("health", h["level"], _key("hh", h["vcenterKey"], h["host"], h["level"]),
                        f"Host {h['host']}: phần cứng {infra.LEVEL_TEXT[h['level']].lower()}",
                        "; ".join(h["reasons"][:4]) or "Trạng thái tổng của host không xanh.",
                        page="infra-health", query=f"host={quote(h['host'])}", page_label="Xem sức khoẻ host này",
                        alert_key=_key("hh", h["vcenterKey"], h["host"]), ci={"type": "hypervisor_host", "key": vc_key(h["vcenterKey"], h["host"])},
                        facts=_facts(_fact("vCenter", h["vcenterKey"]), _fact("Cluster", h.get("cluster")),
                                     _fact("Kết nối", h.get("connection")), _fact("Trạng thái tổng", h.get("overallStatus"))),
                        events=([_event("crit", f"Host {h['connection']} với vCenter")] if h["connection"] != "connected" else [])
                        + [_event(i.get("state") == "red" and "crit" or "bad", f"{i.get('name')}",
                                  f"{i.get('kind') or ''}{(' · ' + str(i['reading'])) if i.get('reading') is not None else ''}".strip(" ·"))
                           for i in h["issues"]],
                        links=_entity_link("host", h["host"], h["vcenterKey"])))
    return out


def config_items(db: Session) -> List[Dict[str, Any]]:
    """Baseline deviations (G9a): one item per host / cluster deviation; VM deviations grouped per rule and cluster."""
    from .baseline import service as baseline
    rep = baseline.report(db)
    out, vm_groups = [], {}
    for f in rep["findings"]:
        if f["scope"] == "vm":
            vm_groups.setdefault((f["vcenterKey"], f["cluster"] or "", f["rule"]), []).append(f)
            continue
        ci = {"type": "hypervisor_host" if f["scope"] == "host" else "cluster", "key": vc_key(f["vcenterKey"], f["entity"])}
        out.append(item("config", f["level"], _key("cfg", f["code"], f["level"]), f"{f['scope'] == 'host' and 'Host' or 'Cluster'} {f['entity']}: chưa đạt “{f['label']}”",
                        f"{f['detail']} · mã {f['code']}", page="infra-config", query=f"q={quote(f['entity'])}", page_label="Xem lệch cấu hình",
                        alert_key=_key("cfg", f["code"]), ci=ci,
                        facts=_facts(_fact("Mã", f["code"]), _fact("vCenter", f["vcenterKey"]), _fact("Cluster", f.get("cluster"))),
                        links=_entity_link(f["scope"], f["entity"], f["vcenterKey"])))
    for (vc, cluster, rule), rows in vm_groups.items():
        lv = rows[0]["level"]
        names = ", ".join(f"{r['entity']}{' (' + r['ip'] + ')' if r.get('ip') else ''}" for r in rows[:8]) + (" …" if len(rows) > 8 else "")
        out.append(item("config", lv, _key("cfg", vc, cluster, rule, lv), f"{len(rows)} VM ở cluster {cluster or '—'}: chưa đạt “{rows[0]['label']}”",
                        names, page="infra-config", query=f"rule={quote(rule)}&q={quote(cluster)}", page_label="Xem lệch cấu hình",
                        alert_key=_key("cfg", vc, cluster, rule),
                        ci={"type": "cluster", "key": vc_key(vc, cluster)} if cluster else None,
                        events=[_event(lv, f"{r['entity']}", f"{r['detail']} · mã {r['code']}", entity={"type": "vm", "name": r["entity"], "vc": vc})
                                for r in rows]))
    return out


def _slow_burn(level: str) -> str:
    """Out-of-support versions and unpatched VMSAs are planned work, not today's fire: at most CẢNH BÁO in the inbox, so
    VƯỢT NGƯỠNG keeps meaning "act now" (backup failing, host down). The lifecycle page keeps its own levels."""
    return "bad" if level == "crit" else level


def lifecycle_items(db: Session) -> List[Dict[str, Any]]:
    """G9b: versions past / near End of General Support (grouped per product line), open VMSAs (one per advisory), TLS certificates
    expiring (one per endpoint). Unreadable certificates and versions without an EoGS row stay on the page only."""
    from .lifecycle import service as lifecycle
    rep = lifecycle.report(db)
    out = []
    lines: Dict[tuple, List[Dict[str, Any]]] = {}
    for r in rep["lifecycle"]:
        if r["level"] in ("crit", "bad", "warn"):
            lines.setdefault((r["product"], r["line"], r["level"]), []).append(r)
    for (product, line, lv), rows in lines.items():
        r0 = rows[0]
        lv = _slow_burn(lv)
        when = "đã hết hỗ trợ" if r0["daysLeft"] < 0 else f"hết hỗ trợ sau {r0['daysLeft']} ngày"
        out.append(item("lifecycle", lv, _key("lc", "eogs", product, line, lv), f"{len(rows)} {r0['productLabel']} {line} {when} ({'/'.join(reversed(r0['eogs'].split('-')))})",
                        ", ".join(x["name"] for x in rows[:10]) + (" …" if len(rows) > 10 else ""), page="infra-lifecycle",
                        page_label="Xem vòng đời", alert_key=_key("lc", "eogs", product, line),
                        events=[_event(lv, x["name"], f"{x['productLabel']} {x['version']} build {x['build']}", entity={"type": "host", "name": x["name"], "vc": x["vcenterKey"]} if product == "esxi" else None)
                                for x in rows]))
    adv: Dict[str, List[Dict[str, Any]]] = {}
    for r in rep["vmsa"]:
        adv.setdefault(r["vmsa"], []).append(r)
    for vmsa, rows in adv.items():
        r0 = max(rows, key=lambda x: x["cvss"])
        out.append(item("lifecycle", _slow_burn(r0["level"]), _key("lc", "vmsa", vmsa, r0["level"]), f"{vmsa} (CVSS {r0['cvss']:g}) chưa vá trên {len(rows)} đối tượng",
                        f"{r0.get('title') or ''} · " + ", ".join(f"{x['name']} (build {x['build']} < {x['fixedBuild']})" for x in rows[:8]),
                        page="infra-lifecycle", query=f"q={quote(vmsa)}", page_label="Xem VMSA", alert_key=_key("lc", "vmsa", vmsa),
                        events=[_event(x["level"], x["name"], f"{x['productLabel']} {x['version']} build {x['build']}, cần ≥ {x['fixedBuild']}") for x in rows]))
    for c in rep["certs"]:
        if c["level"] not in ("crit", "bad", "warn"):
            continue
        when = "đã hết hạn" if c["daysLeft"] < 0 else f"hết hạn sau {c['daysLeft']} ngày"
        out.append(item("lifecycle", c["level"], _key("lc", "tls", c["target"], c["level"]), f"Chứng chỉ {c['kindLabel']} {c['name']} {when}",
                        f"{c['host']}:{c['port']} · {c.get('issuer') or ''}{' · tự ký' if c.get('selfSigned') else ''}",
                        page="infra-lifecycle", query=f"q={quote(c['host'])}", page_label="Xem chứng chỉ", alert_key=_key("lc", "tls", c["target"]),
                        ci={"type": "hypervisor_host", "key": vc_key(c["vcenterKey"], c["host"])} if c["kind"] == "esxi" else None,
                        facts=_facts(_fact("Hết hạn", c["notAfter"], "datetime"), _fact("Subject", c.get("subject")), _fact("Issuer", c.get("issuer")))))
    return out


def credential_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Enabled UI sources whose API key / password expires within CREDENTIAL_WARN_DAYS (or already has)."""
    from .config import get_settings
    from .flex.models import FlexSourceState
    from .models import DataSource
    from .sources import CREDENTIAL_WARN_DAYS
    out = []
    limit = today + dt.timedelta(days=CREDENTIAL_WARN_DAYS)

    def add(kind: str, key: str, name: str, host: str, expires: dt.date) -> None:
        days = (expires - today).days
        lv = "crit" if days < 0 else "warn"
        when = "đã hết hạn" if days < 0 else "hết hạn hôm nay" if days == 0 else f"hết hạn sau {days} ngày"
        out.append(item("lifecycle", lv, _key("lc", "cred", kind, key, lv), f"Key / mật khẩu nguồn {name} {when}",
                        f"{kind} · {host} · hạn {expires:%d/%m/%Y}. Gia hạn rồi cập nhật ở Cài đặt → Nguồn dữ liệu.",
                        page="set-sources", page_label="Sửa nguồn", due=expires, role="admin", push=True))

    for r in db.query(DataSource).filter(DataSource.enabled.is_(True), DataSource.credential_expires.isnot(None)):
        if r.credential_expires <= limit:
            add(r.kind, r.key, r.name, r.host, r.credential_expires)
    # Flex token expiry read from the JWT (covers environment sources); an admin-entered date on the same source wins.
    cfgs = {c.key: c for c in get_settings().flex()}
    if cfgs:
        admin_dated = {k for (k,) in db.query(DataSource.key).filter(DataSource.kind == "flex", DataSource.enabled.is_(True),
                                                                    DataSource.credential_expires.isnot(None))}
        for st in db.query(FlexSourceState).filter(FlexSourceState.source_key.in_(cfgs), FlexSourceState.token_expires_at.isnot(None),
                                                   FlexSourceState.token_expires_at < limit + dt.timedelta(days=1)):
            c = cfgs[st.source_key]
            if c.key not in admin_dated:
                add("flex", c.key, c.name or c.key, c.host, st.token_expires_at.date())
    return out


def blob_items(db: Session) -> List[Dict[str, Any]]:
    """Result of the last daily object-store check (blob_jobs.check): missing objects, store errors, orphans (reported only)."""
    from . import blob_jobs
    from .config import get_settings
    res = blob_jobs.last_check(db)
    if not res:
        return []
    release = get_settings().blob_db_release
    out = []
    kw = dict(role="admin")
    if res.get("error"):
        out.append(item("storage_blob", "bad", "blob|error", "Không kiểm tra được kho file", str(res["error"]), **kw))
    if res.get("missing"):
        out.append(item("storage_blob", "crit" if release else "bad", "blob|missing", f"{res['missing']} file có dòng trong database nhưng thiếu trong kho",
                        "Khôi phục object từ bản sao lưu kho, hoặc tải lại file từ báo cáo / chứng từ gốc.", **kw))
    if res.get("orphans"):
        out.append(item("storage_blob", "warn", "blob|orphans", f"{res['orphans']} object trong kho không có dòng database",
                        "Chỉ báo cáo, chưa xoá. Object ghi dở của lượt tải lên đang chạy cũng được đếm ở đây.", **kw))
    if res.get("toCopy") or (release and res.get("inDb")):
        out.append(item("storage_blob", "info", "blob|pending", f"Kho file: {res.get('toCopy', 0)} dòng chưa chép, {res.get('inDb', 0)} dòng còn byte trong database",
                        "Gỡ volume hoặc xoá cột chỉ khi cả hai số về 0.", **kw))
    return out


def anomaly_items(db: Session) -> List[Dict[str, Any]]:
    from . import anomaly
    return anomaly.items(db)


def database_items(db: Session) -> List[Dict[str, Any]]:
    from . import db_health
    return db_health.items(db)


def contention_items(db: Session) -> List[Dict[str, Any]]:
    """G9c: clusters where ≥ 20 % of the VMs are contended (one item each, the VMs as events), then each VM / host at CẢNH BÁO
    that is not already inside a cluster item."""
    from .contention import service as contention
    from .contention.rules import LATENCY
    rep = contention.report(db)

    def waits_disk(r):                        # its disk is the only reason, one of them, or not at all
        return "" if (r["latencyMs"] or 0) < LATENCY[0] else "only" if len(r["reasons"]) == 1 else "also"
    out, covered = [], set()
    for c in rep["clusters"]:
        if c["level"] == "ok":
            continue
        rows = [v for v in rep["vms"] if v["vcenterKey"] == c["vcenterKey"] and (v.get("cluster") or "") == c["cluster"] and v["level"] != "ok"]
        covered |= {(v["vcenterKey"], v["name"]) for v in rows}
        out.append(item("contention", c["level"], _key("ct", "cl", c["vcenterKey"], c["cluster"], c["level"]),
                        f"Cluster {c['cluster']}: {c['hot']}/{c['vms']} VM bị nghẽn ({_num(c['sharePct'])} %)",
                        f"CPU ready trung bình {_num(c['readyAvg'], 2)} %. VM nghẽn: " + ", ".join(v["name"] for v in rows[:8]) + (" …" if len(rows) > 8 else ""),
                        page="cap-contention", query=f"q={quote(c['cluster'])}", page_label="Xem Hiệu suất VM",
                        alert_key=_key("ct", "cl", c["vcenterKey"], c["cluster"]), ci={"type": "cluster", "key": vc_key(c["vcenterKey"], c["cluster"])},
                        events=[_event(v["level"], f"{v['name']}{' (' + v['ip'] + ')' if v.get('ip') else ''}", "; ".join(v["reasons"]),
                                       entity={"type": "vm", "name": v["name"], "vc": v["vcenterKey"]}) for v in rows]))
        why = {waits_disk(v) for v in rows}
        out[-1].update(disk="only" if why == {"only"} else "also" if why - {""} else "", waiting=[(v["vcenterKey"], v["name"]) for v in rows] if why == {"only"} else [])
    for r in rep["vms"] + rep["hosts"]:
        if r["level"] != "bad" or (r["vcenterKey"], r["name"]) in covered:
            continue
        what = "VM" if r["kind"] == "vm" else "Host"
        out.append(item("contention", "bad", _key("ct", r["kind"], r["vcenterKey"], r["name"]), f"{what} {r['name']}: nghẽn tài nguyên",
                        "; ".join(r["reasons"]), page="cap-contention", query=f"q={quote(r['name'])}", page_label="Xem Hiệu suất VM",
                        alert_key=_key("ct", r["kind"], r["vcenterKey"], r["name"]),
                        ci={"type": "vm", "name": r["name"], "vc": r["vcenterKey"]} if r["kind"] == "vm"
                        else {"type": "hypervisor_host", "key": vc_key(r["vcenterKey"], r["name"])},
                        facts=_facts(_fact("IP", r.get("ip")), _fact("Cluster", r.get("cluster")), _fact("vCenter", r["vcenterKey"])),
                        links=_entity_link(r["kind"], r["name"], r["vcenterKey"])))
        if r["kind"] == "vm":
            out[-1].update(disk=waits_disk(r), waiting=[(r["vcenterKey"], r["name"])])
    return out


def reclaim_items(db: Session) -> List[Dict[str, Any]]:
    """VMs that got worse after their vCPU / RAM was cut (showback/cut_effect.py)."""
    from .showback import cut_effect
    return [item("reclaim", "bad", _key("rcw", r["id"]), f"VM {r['vm']}: xấu đi sau khi giảm {'vCPU' if r['kind'] == 'rightsize' else 'RAM'}", r["text"],
                 page="systems-reclaim", page_label="Xem Đã dọn", ci={"type": "vm", "name": r["vm"], "vc": r["vcenterKey"]},
                 facts=_facts(_fact("IP", r["ip"]), _fact("Hệ thống", r["system"]), _fact("Đã đổi", r["evidence"]), _fact("vCenter", r["vcenterKey"])),
                 links=_entity_link("vm", r["vm"], r["vcenterKey"])) for r in cut_effect.worse(db, dt.datetime.utcnow())]


def dr_items(db: Session) -> List[Dict[str, Any]]:
    """G9d: VCSA health / backup problems, and systems of criticality 1–2 without an immutable backup copy or a recent drill."""
    from .dr import service as dr
    rep = dr.report(db)
    out = []
    for v in rep["vcsa"]:
        if v["level"] not in ("crit", "bad", "warn"):
            continue
        out.append(item("dr", v["level"], _key("dr", "vcsa", v["vcenterKey"], v["level"]), f"VCSA {v['vcenterKey']}: " + "; ".join(v["reasons"][:2]),
                        "; ".join(v["reasons"]), page="bk-dr", page_label="Xem khôi phục & DR", alert_key=_key("dr", "vcsa", v["vcenterKey"]),
                        facts=_facts(_fact("Backup gần nhất", v.get("lastJobAt"), "datetime"), _fact("Thành công gần nhất", v.get("lastSuccessAt"), "datetime"),
                                     _fact("Nơi lưu", v.get("location")))))
    for s in rep["systems"]:
        if s["level"] == "ok":
            continue
        bad_vms = [r for r in s["vmRows"] if r["lastBackupAt"] and not r["immutable"]]
        out.append(item("dr", s["level"], _key("dr", "sys", s["id"], s["level"]), f"Hệ thống {s['code']} {s['name']} (mức {s['criticality']}): DR chưa đạt",
                        "; ".join(s["reasons"]), page="bk-dr", query=f"q={quote(s['code'])}", page_label="Xem khôi phục & DR",
                        alert_key=_key("dr", "sys", s["id"]),
                        events=[_event("bad", f"{r['vm']}{' (' + r['ip'] + ')' if r.get('ip') else ''}", "không có bản backup trên storage immutable",
                                       entity={"type": "vm", "name": r["vm"], "vc": r["vcenterKey"]}) for r in bad_vms]))
    return out


def storage_items(db: Session) -> List[Dict[str, Any]]:
    from . import infra
    out = []
    for a in infra.storage_arrays(db):
        if a["level"] == "ok":
            continue
        out.append(item("storage", a["level"], _key("st", a["sourceKey"], a["level"]),
                        f"Storage {a['name']}{(' (' + a['model'] + ')') if a.get('model') else ''}: {infra.LEVEL_TEXT[a['level']].lower()}",
                        "; ".join(a["reasons"][:4]) + ".", page="infra-storage", query=f"array={quote(a['sourceKey'])}",
                        page_label="Xem mảng này", alert_key=_key("st", a["sourceKey"]), ci={"type": "storage_array", "key": a["sourceKey"]},
                        facts=_facts(_fact("Hãng · model", " · ".join(x for x in (a.get("vendor"), a.get("model")) if x)),
                                     _fact("Phiên bản", a.get("version")), _fact("Đã dùng", _pct(a.get("usedPct"))),
                                     _fact("Độ trễ đọc / ghi", f"{_num(a.get('latencyReadMs'), 2)} / {_num(a.get('latencyWriteMs'), 2)} ms"
                                           if a.get("latencyReadMs") is not None else None),
                                     _fact("Lỗi đọc gần nhất", a.get("lastError")), _fact("Đọc được lần cuối", a.get("lastOkAt"), "datetime")),
                        events=[_event(SEVERITY_LEVEL.get(str(x.get("severity") or "").lower(), "warn"),
                                       x.get("summary") or "Alert", f"{(x.get('severity') or '').upper()}{(' · ' + x['component']) if x.get('component') else ''}"
                                       f"{(' · #' + str(x['id'])) if x.get('id') else ''}", x.get("at"))
                                for x in sorted(a.get("alerts") or [], key=lambda x: (LEVEL_RANK.get(SEVERITY_LEVEL.get(str(x.get("severity") or "").lower(), "warn"), 9),
                                                                                   -(dt.datetime.fromisoformat(x["at"].replace("Z", "+00:00")).timestamp() if x.get("at") else 0)))]
                        + [_event("bad", str(hw.get("name") or hw.get("component") or hw) if isinstance(hw, dict) else str(hw),
                                  str(hw.get("status") or hw.get("detail") or "") if isinstance(hw, dict) else "")
                           for hw in a.get("hardwareIssues") or []]))
    return out + _slow_volume_items(db)


def _slow_volume_items(db: Session) -> List[Dict[str, Any]]:
    """LK-4b: one item for a volume that makes several VMs wait; it stays while its event is open and anything still measures it as slow."""
    from .config import get_settings
    from .events.models import OpsEventOpen
    from .storage import chain
    from .timeutil import to_vn_str
    held = {k for (k,) in db.query(OpsEventOpen.event_key).filter(OpsEventOpen.source == "storage", OpsEventOpen.event_key.startswith("stv|"))}
    now = dt.datetime.utcnow()
    out = []
    for v in chain.slow_volumes(db, lambda vol: _key("stv", *vol) in held, bool(held), now):
        src, container, name = v["volume"]
        vms, top = v["vms"], v["top"]
        late = now - v["readAt"] > dt.timedelta(minutes=2 * get_settings().poll_minutes)
        names = ", ".join(f"{x['vm']}{' (' + x['ip'] + ')' if x['ip'] else ''} {_num(x['latencyMs'], 0)} ms" for x in vms[:5]) + (f" và {len(vms) - 5} VM khác" if len(vms) > 5 else "")
        detail = [f"Số đo cũ lúc {to_vn_str(v['readAt'])}." if late else "", v["why"], f"{len(vms)} VM đang chờ disk: {names}." if vms else "Không còn VM nào chậm nhưng mảng vẫn đo volume chậm.",
                  f"Xem trước tải của VM {top['vm']}{' (' + top['ip'] + ')' if top['ip'] else ''}: {top['text']}volume." if top else ""]
        out.append(item("storage", "bad", _key("stv", src, container, name), f"Volume {name} trên {v['array']} chậm",
                        " ".join(x for x in detail if x), page="infra-path", query=f"array={quote(src)}", page_label="Xem đường đi storage",
                        ci={"type": "storage_volume", "key": ":".join(v["volume"])},
                        facts=_facts(_fact("Mảng", v["array"]), _fact("Số đo lúc", v["readAt"].isoformat() + "Z", "datetime")),
                        events=[_event("bad" if x["latencyMs"] >= chain.LATENCY[1] else "warn", x["vm"], f"Chờ disk {_num(x['latencyMs'], 1)} ms. {x['text']}".strip(),
                                       entity={"type": "vm", "name": x["vm"], "vc": x["vcenterKey"]}) for x in vms]))
        out[-1]["slowVms"] = [(x["vcenterKey"], x["vm"], x["latencyMs"], x["most"]) for x in vms]          # for _name_volumes and the event store, not for people
    return out


def _name_volumes(items: List[Dict[str, Any]]) -> None:
    """The item of a VM, or of a cluster whose VMs all wait for the same thing, says which slow volume that is (`volume` = alert key of its item:
    the event store puts both in one incident)."""
    on: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
    for it in items:
        for vc, vm, ms, most in it.get("slowVms", ()):
            if most and ms > on.get((vc, vm), (0,))[0]:               # not one that waits longer elsewhere
                on[(vc, vm)] = (ms, it)
    for it in items:
        waiting = it.pop("waiting", ())
        vol = on.get(waiting[0], (0, None))[1] if waiting and it["disk"] else None
        if vol and all(on.get(x, (0, None))[1] is vol for x in waiting):
            name = vol["ci"]["key"].split(":", 2)[2]
            it.update(volume=vol["alertKey"], detail=f"{it['detail']}; cùng volume {name}"[:600],
                      links=it["links"] + [{"label": f"Đường đi storage của volume {name}", "page": vol["page"], "query": vol["query"]}])


def asset_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Grouped by level (a Data Center holds hundreds of devices): ≥ 5 years without HW warranty, ≥ 5 years,
    reaching 5 years within the warning window."""
    from . import dc_assets
    from .config import get_settings
    s = get_settings()
    data = dc_assets.listing(db, today, s.asset_age_limit_months, s.asset_age_warn_months, False)
    by_level: Dict[str, List[Dict[str, Any]]] = {"crit": [], "bad": [], "warn": []}
    for a in data["items"]:
        if not a["removed"] and a["level"] in by_level:
            by_level[a["level"]].append(a)
    limit = dc_assets.age_text(s.asset_age_limit_months)
    titles = {"crit": f"{{n}} thiết bị Data Center dùng từ {limit}, không còn bảo hành phần cứng",
              "bad": f"{{n}} thiết bị Data Center dùng từ {limit}",
              "warn": f"{{n}} thiết bị Data Center sắp đủ {limit} hoặc hết bảo hành / license"}
    out = []
    for level, rows in by_level.items():
        if not rows:
            continue
        names = ", ".join(r["deviceId"] or r["assetTag"] or r["serial"] or "?" for r in rows[:6])
        more = f" và {len(rows) - 6} thiết bị khác" if len(rows) > 6 else ""
        out.append(item("asset", level, _key("as", level, len(rows)), titles[level].format(n=vn_g(len(rows))),
                        f"{names}{more}. Đưa vào Kế hoạch năm sau → Thay thế thiết bị.", page="dc-assets",
                        query=f"level={level}", alert_key=_key("as", level)))
    out.extend(warranty_items(db, today))
    out.extend(reservation_items(db, today))
    return out


def reservation_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Rack reservations (RD-5) that expire within EXPIRING_DAYS or already did: the admin extends or frees them."""
    from .racks.models import DcRack, DcReservation
    from .racks.text import EXPIRING_DAYS
    q = (db.query(DcReservation.project, DcRack.name).join(DcRack, DcRack.id == DcReservation.rack_id)
         .filter(DcReservation.until <= today + dt.timedelta(days=EXPIRING_DAYS)))
    n = q.count()
    if not n:
        return []
    names = ", ".join(f"{p} ({r})" for p, r in q.order_by(DcReservation.until, DcReservation.id).limit(6)) + (f" và {n - 6} chỗ giữ khác" if n > 6 else "")
    return [item("asset", "warn", _key("ar", n), f"{vn_g(n)} chỗ giữ trong rack sắp hết hạn hoặc đã quá hạn",
                 f"{names}. Gia hạn hoặc xoá để trả chỗ.", page="assets-racks", alert_key=_key("ar"))]


WARRANTY_TITLES = {
    "no_opex": "{n} máy chủ có bảo hành Dell nhưng chưa có Opex bảo hành",
    "opex_before_dell": "{n} máy chủ có Opex bảo hành hết hạn trước bảo hành Dell",
    "dell_expired_opex_active": "{n} máy chủ hết bảo hành Dell nhưng Opex bảo hành còn hiệu lực",
    "expired_critical": "{n} máy chủ hết bảo hành đang chạy VM của hệ thống quan trọng (mức 1–2)",
}
WARRANTY_ACTIONS = {
    "no_opex": "Bổ sung service tag vào Opex bảo hành, hoặc ghi nhận bảo hành đi kèm máy.",
    "opex_before_dell": "Kiểm tra lại ngày Opex / có cần gia hạn khi Dell còn bảo hành.",
    "dell_expired_opex_active": "Kiểm tra Opex có đúng máy (bảo hành bên thứ ba?) hay danh sách SN sai.",
    "expired_critical": "Gia hạn bảo hành hoặc chuyển VM — dòng gia hạn có ở Kế hoạch năm sau → Bảo hành Dell.",
}


def warranty_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Dell warranty (OME) ↔ Opex reconciliation (hardware/warranty.py), one item per case with its codes."""
    from .hardware import warranty
    by_case: Dict[str, List[Dict[str, Any]]] = {}
    from .correlation.rules import WARRANTY_RULE
    from .correlation.service import ignored_codes
    ignored = ignored_codes(db, WARRANTY_RULE.values())
    for f in warranty.reconcile(db, today):
        if f["code"] not in ignored:            # "Bỏ qua" on Đối soát dữ liệu (S10–S13) hides it here too
            by_case.setdefault(f["case"], []).append(f)
    out = []
    for case, rows in by_case.items():
        level = warranty.CASES[case][2]
        refs = ", ".join(f"{r['code']} {r['serviceTag']}" for r in rows[:6]) + (f" và {len(rows) - 6} máy khác" if len(rows) > 6 else "")
        out.append(item("asset", level, _key("aw", case, len(rows)), WARRANTY_TITLES[case].format(n=vn_g(len(rows))),
                        f"Đối soát: {refs}. {WARRANTY_ACTIONS[case]}", page="dc-assets", query=f"warranty={case}",
                        alert_key=_key("aw", case)))
    return out


def endpoint_items(db: Session) -> List[Dict[str, Any]]:
    """Bảo vệ endpoint (Sophos Central, đợt E7): endpoint/service.inbox_items."""
    from .endpoint.service import inbox_items
    return inbox_items(db)


def agent_items(db: Session) -> List[Dict[str, Any]]:
    """Tuân thủ agent: std_agents/compliance.inbox_items."""
    from .std_agents.compliance import inbox_items
    return inbox_items(db)


XCHECK_PER_CI = ("S14", "X01", "P01", "P02")       # one item per machine (CI for the event store); other rules grouped


def xcheck_items(db: Session) -> List[Dict[str, Any]]:
    """Đối soát dữ liệu (correlation/, đợt E): open findings except "thông tin" and the 4 warranty cases (source asset)."""
    from .cmdb.models import Ci
    from .correlation.models import XcheckFinding
    from .correlation.rules import RULES, WARRANTY_RULE
    rows = (db.query(XcheckFinding).filter(XcheckFinding.state == "open", XcheckFinding.level != "info",
                                           ~XcheckFinding.rule.in_(list(WARRANTY_RULE.values())))
            .order_by(XcheckFinding.rule, XcheckFinding.code).all())
    cis = {cid: (t, k) for cid, t, k in db.query(Ci.id, Ci.type, Ci.source_key).filter(
        Ci.id.in_({r.ci_id for r in rows if r.ci_id} or {-1}))}
    out, groups = [], {}
    for r in rows:
        meta = RULES.get(r.rule)
        role = "spend:viewer" if meta and meta.role == "spend" else None
        if r.rule in XCHECK_PER_CI or (r.rule == "X10" and r.level == "bad"):     # a host about to lose a datastore
            hint = {"type": cis[r.ci_id][0], "key": cis[r.ci_id][1]} if r.ci_id in cis else None
            out.append(item("xcheck", r.level, _key("xc", r.code, r.level), f"{r.code} · {r.title}", meta.label if meta else "",
                            page="assets-xcheck", query=f"q={quote(r.code)}", role=role, alert_key=_key("xc", r.code), ci=hint,
                            facts=_facts(_fact("Mã đối soát", r.code), _fact("Từ", r.first_seen.isoformat() + "Z", "datetime"))))
        else:
            groups.setdefault(r.rule, []).append(r)
    for rid, rs in groups.items():
        meta = RULES.get(rid)
        level = min((x.level for x in rs), key=lambda lv: LEVEL_RANK.get(lv, 9))
        refs = ", ".join(x.code for x in rs[:6]) + (f" và {len(rs) - 6} mã khác" if len(rs) > 6 else "")
        out.append(item("xcheck", level, _key("xc", rid, len(rs), level), f"{meta.label if meta else rid}: {vn_g(len(rs))} phát hiện",
                        f"Mã đối soát: {refs}.", page="itsm-provision" if rid == "X07" else "assets-xcheck",
                        query="" if rid == "X07" else f"rule={rid}",
                        role="spend:viewer" if meta and meta.role == "spend" else None, alert_key=_key("xc", rid),
                        events=[_event(x.level, f"{x.code} · {x.title}", at=x.first_seen.isoformat() + "Z") for x in rs]))
    return out


def hardware_items(db: Session) -> List[Dict[str, Any]]:
    """Dell OME (G4b): servers with a failed / degraded part, disks predicting failure (VƯỢT NGƯỠNG), firmware
    behind the baseline (THEO DÕI, grouped)."""
    from .hardware.models import HwAlert, HwComponentHealth, HwDeviceState, HwDiskState, HwFirmwareState, HwPartState
    from .config import get_settings
    keys = [c.key for c in get_settings().hardware()]
    if not keys:
        return []
    # Every device of the enabled sources, stale ones too: a source that stopped syncing keeps its last faults (no false
    # "Đã hết"), the others still report new ones. Open events keep the CI they were opened with (events.record_transitions).
    devs = {(d.source_key, d.device_id): d for d in db.query(HwDeviceState).filter(HwDeviceState.source_key.in_(keys))}
    if not devs:
        return []

    from .shared.identity import norm_serial

    def link(d) -> Dict[str, Any]:            # Phần cứng → this server (#/hardware?s=&d=), card of the physical server
        return {"ci": {"type": "physical_server", "key": norm_serial(d.service_tag)} if d.service_tag else None, "page": "hardware", "query": f"s={quote(d.source_key)}&d={d.device_id}", "page_label": "Xem máy chủ này",
                "links": ([{"label": f"Thẻ máy chủ {d.service_tag}", "page": "entity", "query": f"type=server&name={quote(d.service_tag)}"}]
                          if d.service_tag else []),
                "facts": _facts(_fact("Model", d.model), _fact("Service tag", d.service_tag), _fact("iDRAC", d.idrac_ip),
                                _fact("Bật / tắt", d.power_state), _fact("Mã trạng thái OME", d.status_code))}
    reasons: Dict[Tuple[str, int], List[str]] = {}
    evs: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    for h in db.query(HwComponentHealth).filter(HwComponentHealth.source_key.in_(keys), HwComponentHealth.status.in_(("bad", "crit"))):
        reasons.setdefault((h.source_key, h.device_id), []).append(f"{h.subsystem}: {h.detail or h.status}")
        evs.setdefault((h.source_key, h.device_id), []).append(_event(h.status, f"Nhóm {h.subsystem}", h.detail or f"Mã OME {h.status_code or '—'}"))
    for p in db.query(HwPartState).filter(HwPartState.source_key.in_(keys), HwPartState.status.in_(("bad", "crit"))):
        reasons.setdefault((p.source_key, p.device_id), []).append(f"{p.name}{(' (' + p.model + ')') if p.model else ''} lỗi")
        evs.setdefault((p.source_key, p.device_id), []).append(
            _event(p.status, f"{p.name}{(' (' + p.model + ')') if p.model else ''}",
                   " · ".join(x for x in (p.detail, f"SN {p.serial}" if p.serial else "") if x)))
    from .hardware.service import ALERT_DAYS, ALERT_LEVELS
    since = dt.datetime.utcnow() - dt.timedelta(days=ALERT_DAYS)
    for al in (db.query(HwAlert).filter(HwAlert.source_key.in_(keys), HwAlert.at >= since, HwAlert.severity.in_(ALERT_LEVELS))
               .order_by(HwAlert.at.desc()).limit(500)):
        evs.setdefault((al.source_key, al.device_id), []).append(
            _event(al.severity, f"{al.message_id or 'Alert'} · {al.category or ''}".strip(" ·"), al.message or "",
                   al.at.isoformat() + "Z" if al.at else None))
    out = []
    for k, d in devs.items():
        level = d.status if d.status in ("bad", "crit") else ("bad" if k in reasons else None)
        if level is None:
            continue
        out.append(item("hardware", level, _key("hw", d.source_key, d.device_id, level),
                        f"Máy chủ {d.name} ({d.service_tag or d.device_id}): linh kiện {'hỏng' if level == 'crit' else 'cảnh báo'}",
                        "; ".join(dict.fromkeys(reasons.get(k) or [f"Trạng thái OME {d.status_code or '—'}"]))[:500] + ".",
                        alert_key=_key("hw", d.source_key, d.device_id), events=evs.get(k, []), **link(d)))
    for x in db.query(HwDiskState).filter(HwDiskState.source_key.in_(keys), HwDiskState.predictive_failure.is_(True)):
        d = devs.get((x.source_key, x.device_id))
        if d is None:
            continue
        out.append(item("hardware", "crit", _key("hwd", x.source_key, x.device_id, x.slot),
                        f"Ổ đĩa dự báo hỏng — {d.name} ({d.service_tag or d.device_id})",
                        f"{x.slot}{(' · ' + x.model) if x.model else ''}{(' · SN ' + x.serial) if x.serial else ''}. Thay ổ trước khi hỏng hẳn.",
                        events=[_event("crit", f"Ổ {x.slot}: dự báo hỏng (predictive failure)",
                                       " · ".join(v for v in (x.model, x.media, f"{_num(x.size_gb, 0)} GB" if x.size_gb else "", f"SN {x.serial}" if x.serial else "") if v))]
                        + evs.get((x.source_key, x.device_id), []), **link(d)))
    behind = {(f.source_key, f.device_id) for f in db.query(HwFirmwareState.source_key, HwFirmwareState.device_id)
              .filter(HwFirmwareState.source_key.in_(keys), HwFirmwareState.compliance.in_(("upgrade", "downgrade")))}
    behind &= set(devs)
    if behind:
        names = sorted(devs[k].name for k in behind)
        out.append(item("hardware", "warn", _key("hwf", len(behind)), f"{vn_g(len(behind))} máy chủ có firmware lệch baseline OME",
                        ", ".join(names[:6]) + (f" và {len(names) - 6} máy khác" if len(names) > 6 else "") + ".",
                        page="hardware", page_label="Xem máy chủ", alert_key="hwf"))
    return out


def flex_items(db: Session) -> List[Dict[str, Any]]:
    """Flex Appliance (N0b-1c): one item per node (worst of failed parts / hardware data not readable / read error / stale
    hardware data) and one per source whose allocated capacity reaches 80 % of the physical capacity. The rules are
    flex/service.py's (node_reasons, capacity_of), the same as the Flex page."""
    from .config import get_settings
    from .flex import service as fx
    from .flex.models import FlexComponent, FlexNode, FlexSourceState
    from .timeutil import to_vn_str
    cfgs = {c.key: c for c in get_settings().flex()}
    if not cfgs:
        return []
    now = dt.datetime.utcnow()
    comps: Dict[Tuple[str, str], List[Any]] = {}
    for c in db.query(FlexComponent).filter(FlexComponent.source_key.in_(cfgs), FlexComponent.level.in_(("bad", "crit"))):
        comps.setdefault((c.source_key, c.node), []).append(c)
    kw = dict(feature="backup", page="bk-appliance", page_label="Xem appliance")
    out = []
    for n in db.query(FlexNode).filter(FlexNode.source_key.in_(cfgs)):
        reasons = fx.node_reasons(n, comps.get((n.source_key, n.name), []), now)
        if not reasons:
            continue                                                 # a single failed read alone is not an item (flaps)
        parts = sorted((r for r in reasons if r["kind"] == "component"), key=lambda r: (LEVEL_RANK[r["level"]], r["comp"].type, r["comp"].comp_id))
        groups = [(r["level"], r["title"][0].lower() + r["title"][1:], r["summary"]) for r in reasons if r["kind"] != "component"]
        if parts:                                                    # (level, title tail, detail); the failed parts make one group
            lv = parts[0]["level"]
            groups.insert(0, (lv, "linh kiện hỏng" if lv == "crit" else "linh kiện cảnh báo", "; ".join(r["title"] for r in parts[:8])[:500] + "."))
        level = min((g[0] for g in groups), key=LEVEL_RANK.get)
        tail = next(g[1] for g in groups if g[0] == level)
        texts = [g[2] for g in groups] + ([f"Lần đọc gần nhất lỗi: {n.error[:200]}"] if n.error else [])
        evs = [_event(r["level"], r["comp"].comp_id if r["comp"].comp_id.startswith(r["comp"].type) else f"{r['comp'].type} {r['comp'].comp_id}",
                      fx.state_text(r["comp"]) + (f" · từ {to_vn_str(r['since'])}" if r["since"] else "")) for r in parts]
        out.append(item("flex", level, _key("flex", n.source_key, n.name, level), f"Flex {n.name}: {tail}",
                        " ".join(texts), query=f"s={quote(n.source_key)}&n={quote(n.name)}",
                        alert_key=fx.node_key(n.source_key, n.name), events=evs, **kw,
                        facts=_facts(_fact("Phiên bản Flex", n.version), _fact("Serial", n.serial), _fact("IPMI", n.ipmi_ip),
                                     _fact("Lần đọc phần cứng", n.last_cached.isoformat() + "Z" if n.last_cached else None, "datetime"))))
    for st in db.query(FlexSourceState).filter(FlexSourceState.source_key.in_(cfgs)):
        cap = fx.capacity_of(st)
        if cap is None or cap["level"] == "ok":
            continue
        level, pct, avail = cap["level"], cap["pct"], cap["available"]
        name = cfgs[st.source_key].name or st.source_key
        left = f", còn trống {fx.fmt_bytes(avail)}" if avail is not None else ""
        out.append(item("flex", level, _key("flexcap", st.source_key, level),
                        f"Flex {name}: " + ("đã cấp phát vượt dung lượng vật lý" if level == "crit" else f"dung lượng cấp phát {fx.fmt_num(pct)} %"),
                        f"Cấp phát {fx.fmt_bytes(cap['allocated'])} / tổng {fx.fmt_bytes(cap['total'])} ({fx.fmt_num(pct)} %){left}."
                        + (" Không tạo / nới được instance, volume." if level == "crit" else ""),
                        query=f"s={quote(st.source_key)}", alert_key=fx.capacity_key(st.source_key), **kw))
    return out


def review_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Owner reviews (G3b): undecided VMs of closed periods (team hạ tầng decides), VMs to re-assign
    (chuyển owner / không phải của tôi), "Thu hồi" past its date while the VM is still active (chưa dọn)."""
    from .owners import review
    from .owners.models import ReviewCampaign, ReviewItem
    out = []
    root = func.coalesce(ReviewCampaign.parent_id, ReviewCampaign.id)      # a batch counts under its parent (one entry per period)
    counts = (db.query(root, func.count(ReviewItem.id)).join(ReviewItem, ReviewItem.campaign_id == ReviewCampaign.id)
              .filter(ReviewCampaign.status == "closed", ReviewItem.owner_email.isnot(None), ReviewItem.decision.is_(None),
                      review.not_leftover()).group_by(root).all())     # "/x" = VMs no batch took, never e-mailed
    labels = dict(db.query(ReviewCampaign.id, ReviewCampaign.period_label).filter(ReviewCampaign.id.in_([r for r, _ in counts]))) if counts else {}
    for rid, n in counts:
        out.append(item("review", "task", _key("rv-undecided", rid, n), f"Kỳ rà soát {labels[rid]}: {vn_g(n)} VM chờ team hạ tầng xác nhận",
                        "Owner chưa quyết định trước khi kỳ đóng. Mở Cài đặt → Rà soát owner → Kết quả để quyết định thay.",
                        page="set-reviews", role="admin", alert_key=_key("rv-undecided", rid)))
    kid = aliased(ReviewCampaign)
    empty = db.query(ReviewCampaign).filter(ReviewCampaign.batched.is_(True), ReviewCampaign.status == "open",
                                            ~db.query(kid.id).filter(kid.parent_id == ReviewCampaign.id).exists()).all()
    for c in empty:
        out.append(item("review", "task", _key("rv-nobatch", c.id), f"Kỳ rà soát {c.period_label} theo đợt chưa có đợt nào",
                        "Chưa có email nào được gửi. Mở Cài đặt → Rà soát owner → Tạo đợt.", page="set-reviews", role="admin",
                        alert_key=_key("rv-nobatch", c.id)))
    q = db.query(func.count(ReviewItem.id)).filter(ReviewItem.decision.in_(("transfer", "not_mine")), ReviewItem.resolved_at.is_(None)).scalar() or 0
    if q:
        out.append(item("review", "task", _key("rv-queue", q), f"{vn_g(q)} VM cần gán lại owner sau rà soát",
                        "Owner báo chuyển owner / không phải của mình. Gán lại ở Hệ thống & Owner rồi đánh dấu đã xử lý.",
                        page="set-reviews", role="admin", alert_key="rv-queue"))
    left = review.not_cleaned(db, today)
    if left:
        names = ", ".join(i.vm_name for i in left[:6]) + (f" và {len(left) - 6} VM khác" if len(left) > 6 else "")
        out.append(item("review", "bad", _key("rv-left", len(left)), f"{vn_g(len(left))} VM đã quyết định thu hồi nhưng chưa dọn",
                        f"Quá ngày thu hồi dự kiến mà VM vẫn còn trong vCenter: {names}.", page="set-reviews", role="admin",
                        alert_key="rv-left"))
    return out


RUNWAY_MIN_DAYS = 60           # history span needed before a growth rate is trusted
RUNWAY_BAD_DAYS = 90           # purchase lead time ~3 months
RUNWAY_WARN_DAYS = 180
RUNWAY_MIN_PCT = 60.0          # below this a fast ramp-up (new cluster, migration) is not extrapolated
RUNWAY_FRESH_DAYS = 3          # a series that stopped (cluster removed, source gone) is not forecast
_runway_lock = threading.Lock()
# not in events.SOURCES on purpose: a forecast is not an incident
_runway_memo: Dict[str, Any] = {"run": None, "history": None}   # rebuilt only when a new ok run lands


def _runway_history(db: Session, policy: Any) -> Dict[str, Any]:
    from . import history
    from .models import SnapshotRun
    run_id = (db.query(func.max(SnapshotRun.id)).filter(SnapshotRun.status == "ok").scalar(),
              policy.cpu_overcommit_max, policy.ram_overcommit_max)   # thresholds rescale every cpuPct / ramPct
    with _runway_lock:
        if run_id[0] is None or _runway_memo["run"] != run_id or _runway_memo["history"] is None:
            _runway_memo.update(run=run_id, history=history.get_resource_history(db, None, 3, "cluster", policy, include_import=False))
        return _runway_memo["history"]


def runway_items(db: Session) -> List[Dict[str, Any]]:
    """Clusters that reach 100 % of the threshold within the purchase horizon at the observed growth of
    their own CPU / RAM % (so adding hosts is accounted for). Inbox only, never pushed (the 90 % `capacity` item pushes)."""
    from . import data_access, planning
    from .config import get_settings
    from .spend.fiscal import today_vn
    from .timeutil import to_vn_str
    policy = data_access.get_effective_policy(db, get_settings())
    out = []
    for grp in (_runway_history(db, policy).get("groups") or []):
        series = grp.get("series") or []
        if len(series) < 2:
            continue
        try:
            last = dt.date.fromisoformat(series[-1]["date"][:10])
            span = (last - dt.date.fromisoformat(series[0]["date"][:10])).days
        except (KeyError, ValueError):
            continue
        if span < RUNWAY_MIN_DAYS or (today_vn() - last).days > RUNWAY_FRESH_DAYS:
            continue
        now = {"CPU": series[-1].get("cpuPct"), "RAM": series[-1].get("ramPct")}
        peak = max([v for v in now.values() if v is not None] or [0])
        if peak >= PUSH_LEVEL_PCT or peak < RUNWAY_MIN_PCT:
            continue
        growth = {"CPU": planning._quarterly_growth_from_series(series, "cpuPct"),
                  "RAM": planning._quarterly_growth_from_series(series, "ramPct")}
        months = {k: planning.months_to_threshold(now[k], growth[k]) if now[k] is not None and growth[k] is not None else None
                  for k in now}
        hit = {k: m for k, m in months.items() if m is not None}
        if not hit:
            continue
        first = min(hit, key=hit.get)
        days = hit[first] * 30.4
        level = "bad" if days <= RUNWAY_BAD_DAYS else "warn" if days <= RUNWAY_WARN_DAYS else None
        if level is None:
            continue
        vc, _, name = grp["key"].partition("::")
        when = dt.datetime.combine(last, dt.time(12), dt.timezone.utc) + dt.timedelta(days=days)   # from the last point, not today
        out.append(item("runway", level, _key("runway", grp["key"], level),
                        f"Cluster {grp['label']}: dự kiến chạm ngưỡng {first} sau khoảng {_num(days, 0)} ngày",
                        f"CPU {_pct(now['CPU'])} · RAM {_pct(now['RAM'])}, tăng {_num(growth[first])} % / quý. Cần đặt mua trước mốc này.",
                        page="planning", feature="planning", alert_key=_key("runway", grp["key"]),
                        facts=_facts(_fact("CPU hiện tại", _pct(now["CPU"])), _fact("RAM hiện tại", _pct(now["RAM"])),
                                     _fact("CPU tăng / quý", None if growth["CPU"] is None else f"{_num(growth['CPU'])} %"),
                                     _fact("RAM tăng / quý", None if growth["RAM"] is None else f"{_num(growth['RAM'])} %"),
                                     _fact("Chiều chạm trước", first),
                                     _fact("Ngày dự kiến", to_vn_str(when, "%d/%m/%Y")),
                                     _fact("Mốc", "100 % ngưỡng")),
                        ci={"type": "cluster", "name": name, "vc": vc}))
    return out


def iso_items(db: Session, today: dt.date) -> List[Dict[str, Any]]:
    """Documents to review again, corrective actions and recurring work, due within 30 days or late. Drills and documents of the schedule are not repeated."""
    from .iso import actions, documents, schedule
    out = []
    for d in documents.due(db, today, documents.SOON_DAYS):
        lv = _due_level(d["daysLeft"], 7)
        out.append(item("iso", lv, _key("iso", "doc", d["id"], d["reviewOn"], lv), f"{d['name']}: rà soát lại tài liệu",
                        " · ".join(x for x in (_due_text(d["daysLeft"]), f"phiên bản {d['version']}", d["owner"]) if x), page="iso-documents",
                        query=f"q={quote(d['code'] or d['title'])}", page_label="Mở danh mục tài liệu", due=dt.date.fromisoformat(d["reviewOn"]),
                        alert_key=_key("iso", "doc", d["id"])))
    for a in actions.due(db, today, documents.SOON_DAYS):
        lv = _due_level(a["daysLeft"], 7)
        out.append(item("iso", lv, _key("iso", "act", a["id"], a["dueOn"], lv), f"{a['code']} {a['title']}: khắc phục",
                        " · ".join(x for x in (_due_text(a["daysLeft"]), a["owner"]) if x), page="iso-actions", query=f"id={a['id']}",
                        page_label="Mở điểm khắc phục", due=dt.date.fromisoformat(a["dueOn"]), alert_key=_key("iso", "act", a["id"])))
    for a in actions.unchecked(db, today):
        out.append(item("iso", "warn", _key("iso", "chk", a["id"], a["doneOn"]), f"{a['code']} {a['title']}: chờ kiểm tra hiệu quả",
                        f"đã khắc phục {dt.date.fromisoformat(a['doneOn']):%d/%m/%Y}, xem đã hết lỗi chưa rồi đóng", page="iso-actions", query=f"id={a['id']}",
                        page_label="Mở điểm khắc phục", alert_key=_key("iso", "chk", a["id"])))
    for t in schedule.reminders(db, today, documents.SOON_DAYS):
        n = t["daysLeft"]
        lv = "bad" if t["never"] else _due_level(n, 7)      # a part never done: no date to count from
        out.append(item("iso", lv, _key("iso", t["key"], t["due"], lv), f"{t['title']}: việc định kỳ",
                        " · ".join(x for x in (t["never"] or _due_text(n), t["detail"], t["owner"]) if x),
                        page=t["page"] or "iso-schedule", query="" if t["page"] else f"q={quote(t['title'])}", role="admin" if t["auto"] else None,
                        page_label="Mở trang" if t["page"] else "Mở lịch định kỳ", due=dt.date.fromisoformat(t["due"]) if t["due"] else None, alert_key=_key("iso", t["key"])))
    return out


PROVIDERS: List[Tuple[str, Callable[..., List[Dict[str, Any]]], bool]] = [
    ("capacity", capacity_items, False), ("headroom", headroom_items, False), ("runway", runway_items, False), ("backup", backup_items, False),
    ("datastore", datastore_items, False), ("guestdisk", guestdisk_items, False), ("snapshot", snapshot_items, False),
    ("alarm", alarm_items, False), ("health", health_items, False), ("storage", storage_items, False), ("asset", asset_items, True),
    ("license", license_items, True), ("spend", spend_items, True), ("system", system_items, False),
    ("review", review_items, True), ("hardware", hardware_items, False), ("flex", flex_items, False), ("config", config_items, False),
    ("lifecycle", lifecycle_items, False), ("lifecycle", credential_items, True), ("contention", contention_items, False), ("anomaly", anomaly_items, False), ("reclaim", reclaim_items, False),
    ("storage_blob", blob_items, False), ("database", database_items, False),
    ("dr", dr_items, False), ("xcheck", xcheck_items, False), ("endpoint", endpoint_items, False),
    ("agents", agent_items, False), ("iso", iso_items, True),
]

_cache: Dict[str, Any] = {"at": 0.0, "items": None, "errors": []}
_lock = threading.Lock()
_compute_lock = threading.Lock()
MIN_REFRESH_SECONDS = 10


SHARED_SECONDS = 300          # age limit of the shared row (L2): the leader rewrites it every poll round


def _shared_get(db: Session) -> Optional[Tuple[List[Dict[str, Any]], List[str]]]:
    from .models import CacheEntry, utcnow
    try:
        row = db.get(CacheEntry, "inbox")
        if row is None or utcnow() - row.computed_at > dt.timedelta(seconds=SHARED_SECONDS):
            return None
        data = json.loads(row.value)
    except Exception:  # noqa: BLE001 — the shared copy is an optimisation, never a failure
        logger.warning("Inbox shared cache unreadable", exc_info=True)
        return None
    for it in data["items"]:
        it["due"] = dt.date.fromisoformat(it["due"]) if it.get("due") else None
    return data["items"], data["errors"]


def _shared_put(items: Optional[List[Dict[str, Any]]], errors: List[str]) -> None:
    """Own short session: the caller's may hold uncommitted work (monthly report, alert round) that must not be committed
    here. Once per recompute, so the extra connection is brief and rare. items None = drop the row (every pod recomputes)."""
    from .database import SessionLocal
    from .models import CacheEntry, utcnow
    try:
        with SessionLocal() as s:
            if items is None:
                s.query(CacheEntry).filter(CacheEntry.key == "inbox").delete()
            else:
                s.merge(CacheEntry(key="inbox", computed_at=utcnow(),
                                   value=json.dumps({"items": items, "errors": errors}, default=str, ensure_ascii=False)))
            s.commit()
    except Exception:  # noqa: BLE001 — e.g. two pods writing at once: the next round writes again
        logger.warning("Inbox shared cache not written", exc_info=True)


def collect(db: Session, today: Optional[dt.date] = None, use_cache: bool = True) -> Tuple[List[Dict[str, Any]], List[str]]:
    """All items of every module (unfiltered), cached for CACHE_SECONDS in this process and SHARED_SECONDS in the shared
    row the other pods (and the leader's poll round) wrote. A failing provider is reported, never blocks the others."""
    from .spend.fiscal import today_vn
    with _lock:
        age = time.monotonic() - _cache["at"]
        # A forced refresh is ignored while the cache is younger than MIN_REFRESH_SECONDS.
        if _cache["items"] is not None and (age < MIN_REFRESH_SECONDS or (use_cache and age < CACHE_SECONDS)):
            return _cache["items"], _cache["errors"]
    with _lock:
        # an old copy is served only while it is recent; older than SHARED_SECONDS every caller waits for the rebuild
        stale = ((_cache["items"], _cache["errors"]) if _cache["items"] is not None
                 and time.monotonic() - _cache["at"] < SHARED_SECONDS else None)
    # Expired but a copy exists: one thread rebuilds, every other caller gets the old copy at once (no queue behind it).
    if stale is not None and use_cache:
        if not _compute_lock.acquire(blocking=False):
            return stale
    else:
        _compute_lock.acquire()          # nothing to show yet (or forced refresh): wait for the single rebuild
    try:
        with _lock:
            if _cache["items"] is not None and time.monotonic() - _cache["at"] < MIN_REFRESH_SECONDS:
                return _cache["items"], _cache["errors"]
        shared = _shared_get(db) if use_cache else None
        if shared is not None:
            with _lock:
                _cache.update(at=time.monotonic(), items=shared[0], errors=shared[1])
            return shared
        if stale is not None and use_cache and not _pg_try_build_lock(db):
            return stale                 # another pod is rebuilding; its row reaches us next call
        _, listed, errors = _build(db, today or today_vn())
        return listed, errors   # same list _build cached; not re-read (invalidate() may clear it meanwhile)
    finally:
        _compute_lock.release()


def _pg_try_build_lock(db: Session) -> bool:
    """Non-blocking cross-pod lock held to the end of db's transaction; always True off PostgreSQL."""
    from . import leader
    if not leader.is_postgres():
        return True
    sp = db.begin_nested()          # a failed statement must not abort the request's transaction
    try:
        got = bool(db.execute(text("SELECT pg_try_advisory_xact_lock(:ns, :k)"),
                              {"ns": leader.SOURCE_NS, "k": leader.source_key("inbox", "build")}).scalar())
        sp.commit()
        return got
    except Exception:  # noqa: BLE001 — the lock is an optimisation: build rather than fail
        sp.rollback()
        return True


def _compute(db: Session, today: dt.date) -> Tuple[List[Dict[str, Any]], List[str]]:
    items, _, errors = _build(db, today)
    return items, errors


def _build(db: Session, today: dt.date) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """(every item, what people see, failed providers); the CI lookup runs once per rebuild."""
    items, errors = [], []
    for name, fn, wants_today in PROVIDERS:
        # Each provider runs in a SAVEPOINT: on PostgreSQL a failed SQL statement aborts the whole
        # transaction, so without it one broken module would fail every later one (and the Discord
        # 90 % alerts that reuse this session) — BEQ-02.
        sp = db.begin_nested()
        try:
            items.extend(fn(db, today) if wants_today else fn(db))
            sp.commit()
        except Exception:  # noqa: BLE001 — one module down must not empty the home page
            sp.rollback()
            logger.exception("Inbox provider %s failed", name)
            errors.append(name)
    _name_volumes(items)
    items.sort(key=lambda x: (LEVEL_RANK.get(x["level"], 9), x["due"] or dt.date.max, x["title"]))
    capped = _listed(db, items)
    with _lock:
        _cache.update(at=time.monotonic(), items=capped, errors=errors)
    _shared_put(capped, errors)
    return items, capped, errors


def _listed(db: Session, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """What people see: grouped, each item / grouped event given its `ciId` (one lookup per rebuild), capped per source."""
    items = [{k: v for k, v in it.items() if k != "slowVms"} if "slowVms" in it else it for it in items]
    return _capped(_attach_ci(db, _attach_vm_ip(db, _named_apart(_grouped(items)))))


def _named_apart(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Clusters, datastores, hosts and VMs of two vCenters can share a name: their titles get the vCenter's name. Matched by the
    object, not the title (it carries the reading). Key, alert key and the raw items (events, Discord) stay as they are."""
    from .config import get_settings

    def obj(it):
        ci = it.get("ci") or {}
        vc, name = ci.get("vc"), ci.get("name")
        if not vc and ci.get("type") in ("cluster", "datastore", "hypervisor_host"):
            vc, _, name = str(ci.get("key") or "").partition(":")
        return (it["source"], ci.get("type"), name), vc
    objs = [obj(it) for it in items]
    vcs: Dict[Any, set] = {}
    for o, vc in objs:
        if vc:
            vcs.setdefault(o, set()).add(vc)
    if all(len(v) < 2 for v in vcs.values()):
        return items
    names = {c.key: c.name for c in get_settings().vcenters()}
    return [{**it, "title": f"{it['title']} · {names.get(vc, vc)}"[:300]} if vc and len(vcs[o]) > 1 and o[0] not in ("capacity", "headroom") else it
            for it, (o, vc) in zip(items, objs)]      # these two name them themselves (capacity._labels)


def _attach_vm_ip(db: Session, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rule 9: events about a VM carry its `ip` (one index read for the whole list). Events are copied, so the raw items that
    _compute hands to the event store / Discord stay unchanged; a failed read keeps the items without IPs."""
    pairs = []
    out = []
    for it in items:
        evs = it.get("events")
        if evs:
            evs = [dict(e) for e in evs]
            it = {**it, "events": evs}
            for e in evs:
                h = e.get("entity") or e.get("ci") or {}
                if h.get("type") == "vm" and h.get("name"):
                    pairs.append((e, {"vm": h["name"], "vc": h.get("vc") or ""}))
        out.append(it)
    if not pairs:
        return items
    sp = db.begin_nested()
    try:
        vm_ip.attach(db, [r for _, r in pairs], vm_key="vm", vc_key="vc")
        sp.commit()
    except Exception:  # noqa: BLE001 — the IP is a nicety: never lose the items (or the Discord alerts) over it
        sp.rollback()
        logger.warning("Inbox VM IP lookup failed", exc_info=True)
        return items
    for e, r in pairs:
        if r.get("ip"):
            e["ip"] = r["ip"]
    return out


def _attach_ci(db: Session, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """`ciId` for items (and the events of a group) whose `ci` hint names exactly one active CI: a key hint is exact, a name hint
    needs its vCenter — without one, a name shared by several CIs is not guessed. Items stay unchanged for _compute's callers."""
    hints = [h for it in items for h in (it.get("ci"), *(e.get("ci") for e in it.get("events", ()))) if h]
    if not hints:
        return items
    sp = db.begin_nested()
    try:
        out = _resolve_ci(db, items, hints)
        sp.commit()
        return out
    except Exception:  # noqa: BLE001 — the CI link is a nicety: never lose the items (or the Discord alerts) over it
        sp.rollback()
        logger.warning("Inbox CI lookup failed", exc_info=True)
        return items


def _resolve_ci(db: Session, items: List[Dict[str, Any]], hints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    from .cmdb.models import Ci
    from .events.service import CI_TYPES
    keys = {h["key"] for h in hints if h.get("key")}
    names = {str(h["name"]).lower() for h in hints if not h.get("key") and h.get("name")}
    by_key: Dict[Tuple[str, str], int] = {}
    by_name: Dict[Tuple[str, str], List[Tuple[int, str]]] = {}
    for cid, typ, key, name, attrs in (db.query(Ci.id, Ci.type, Ci.source_key, Ci.name, Ci.attrs)
                                       .filter(Ci.status == "active", Ci.type.in_(CI_TYPES),
                                               or_(Ci.source_key.in_(keys), func.lower(Ci.name).in_(names)))):
        by_key[(typ, key)] = cid
        by_name.setdefault((typ, (name or "").lower()), []).append((cid, json.loads(attrs or "{}").get("vcenterKey") or ""))

    def resolve(h: Optional[Dict[str, Any]]) -> Optional[int]:
        if not h:
            return None
        if h.get("key"):
            return by_key.get((h["type"], h["key"]))
        cands = by_name.get((h["type"], str(h.get("name") or "").lower()), [])
        if h.get("vc"):
            cands = [c for c in cands if c[1] == h["vc"]]
        return cands[0][0] if len(cands) == 1 else None

    out = []
    for it in items:
        evs = [{**{k: v for k, v in e.items() if k != "ci"}, **({"ciId": c} if (c := resolve(e.get("ci"))) else {})}
               for e in it.get("events", ())]
        out.append({**it, "events": evs, **({"ciId": c} if (c := resolve(it.get("ci"))) else {})})
    return out


# What people see groups the per-object items of these sources into one item per (source, level), like Backup does:
# 12 near-identical "VM … snapshot" rows otherwise bury a host power failure. _compute still returns every object, so
# the event store (one event per CI), incidents and Discord alerts are unchanged.
GROUPED = {"snapshot": "{n} VM có snapshot tồn lâu", "alarm": "{n} alarm vCenter chưa xác nhận",
           "health": "{n} host có cảm biến phần cứng bất thường"}


def _grouped(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for it in items:
        if it["source"] in GROUPED:
            groups.setdefault((it["source"], it["level"]), []).append(it)
    out, done = [], set()
    for it in items:
        g = groups.get((it["source"], it["level"]))
        if g is None or len(g) < 2:
            out.append(it)
            continue
        gk = (it["source"], it["level"])
        if gk in done:
            continue
        done.add(gk)
        first = g[0]
        grp = item(it["source"], it["level"], _key("grp", it["source"], it["level"], *sorted(x["key"] for x in g)),
                        GROUPED[it["source"]].format(n=len(g)),
                        f"Gồm: {', '.join(x['title'] for x in g[:3])}{f' và {len(g) - 3} mục khác' if len(g) > 3 else ''}.",
                        page=first["page"], page_label="Mở trang", feature=first.get("feature"), role=first.get("role"),
                        due=min((x["due"] for x in g if x["due"]), default=None),
                        events=[_event(it["level"], x["title"], x["detail"], page=x["page"], query=x["query"], ci=x.get("ci")) for x in g])
        grp["objects"] = len(g)        # the domain chips and page headlines count objects (8 VM), not inbox rows
        grp["members"] = [x["alertKey"] for x in g]     # event-store keys of the grouped items (routers/home: "new in 24 h")
        out.append(grp)
    out.sort(key=lambda x: (LEVEL_RANK.get(x["level"], 9), x["due"] or dt.date.max, x["title"]))
    return out


def _capped(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """What people see (collect): the worst MAX_KEPT items per source. _compute returns every item, so the Discord
    alerts and the event store never take an item cut from the list for a cleared one."""
    seen: Dict[str, int] = {}
    out = []
    for it in items:
        seen[it["source"]] = seen.get(it["source"], 0) + 1
        if seen[it["source"]] <= MAX_KEPT:
            out.append(it)
    return out


def changed(db: Session, user: User, action: str, detail: Dict[str, Any], report: Callable[[Session], Dict[str, Any]]) -> Dict[str, Any]:
    """After an admin change that moves Inbox items: audit row + commit, drop the cache, answer with the fresh report."""
    db.add(AuditLog(username=user.username, action=action, detail=json.dumps(detail, ensure_ascii=False, default=str)))
    db.commit()
    invalidate()
    return report(db)


def invalidate() -> None:
    with _lock:
        _cache.update(items=None)
    _shared_put(None, [])


def visible(it: Dict[str, Any], user, features: Dict[str, bool]) -> bool:
    from .access import can_open
    from .access.routes import ALWAYS, FEATURE_AREA, SOURCE_AREA
    from .security import is_admin
    from .spend.roles import has_role
    if it.get("feature") and features.get(it["feature"]) is False:
        return False
    if not (can_open(user, SOURCE_AREA.get(it["source"], "settings")) and can_open(user, FEATURE_AREA.get(it.get("feature"), ALWAYS))):
        return False
    role = it.get("role")
    if role == "admin":
        return is_admin(user)
    if role and role.startswith("spend:"):
        return has_role(user, role.split(":", 1)[1])
    return True
