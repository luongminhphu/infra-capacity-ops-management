"""Ransomware readiness per system, DB side: one source of numbers for the page / PDF / Excel / evidence. Reads the database only
(rule 1). Only powered-on VMs count; a VM name shared by several VMs of the inventory (ambiguous) is left out of rpo / worm, so
the figures differ from the Khôi phục & DR page on purpose. Missing data is never a pass (see calc.py). Every failing item carries
its Vietnamese `detail`, every system its `criticalityLabel`: the page, PDF and Excel print them as they are."""
import datetime as dt
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..timeutil import iso_tree, to_vn_date
from . import calc

FACT_MAX_AGE = dt.timedelta(days=2)
AGENT_LABEL = {"sophos": "Sophos Central", "pmp": "Patch Manager Plus"}
SSH_RULES = ("esxi_ssh", "esxi_shell")
NOT_SEEN = "Không thấy VM trong kiểm kê"
NOTES = ["Chỉ tính VM đang bật; VM trùng tên ở nhiều vCenter không gán được backup nên không tính vào RPO và WORM.",
         "Bất biến = có ít nhất một bản WORM còn hạn trong catalog 8 ngày gần nhất."]
BACKUP_TEXT = {"late": "Trễ RPO", "none": "Chưa có backup", "ambiguous": "Trùng tên"}

# shared by the PDF and the Excel
NO_SCORE = "Chưa đủ dữ liệu"
KPI = (("systems", "Hệ thống"), ("ready", "Sẵn sàng"), ("attention", "Cần chú ý"), ("noData", NO_SCORE), ("noVms", "Không có VM bật"))
COMPONENTS = (("worm", "WORM"), ("rpo", "RPO"), ("drill", "Diễn tập"), ("sophos", "Sophos"), ("patch", "PMP"), ("ssh", "SSH / Shell"))


def coverage_text(s: Dict[str, Any]) -> str:
    c = s["coverage"]
    return f"Đo được {c['measured']} / {c['applicable']} thành phần"


def group_score(s: Dict[str, Any], key: str) -> Any:
    return next(g["score"] for g in s["groups"] if g["key"] == key)


def failing(s: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flat failing items of one system: component, object, vCenter, IP (VMs only), detail."""
    return [{"component": c["label"], "object": i["vm"] if "vm" in i else i["host"], "vcenter": i.get("vcenterKey") or "", "ip": i.get("ip") or "",
             "detail": i["detail"]} for c in s["components"] for i in c["items"]]


def _item(ci: int, v: Dict[str, Any], detail: str, **extra) -> Dict[str, Any]:
    return {"ciId": ci, "vm": v["vm"], "vcenterKey": v.get("vcenterKey") or "", "ip": v.get("ipAddress"), "detail": detail, **extra}


def _backup_item(ci: int, v: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    detail = BACKUP_TEXT.get(b["state"], "Không đạt") + ("" if b["immutable"] else "; chưa có bản bất biến")
    return _item(ci, v, detail, state=b["state"], lastBackupAt=b["lastBackupAt"], immutable=b["immutable"])


def _members(db: Session, ids: Optional[Set[int]]) -> Dict[int, List[Tuple[int, str]]]:
    """system id → [(VM CI id, CI source key)] of the active VM CIs, filtered in SQL."""
    from ..cmdb.models import Ci
    from ..owners.models import SystemMember
    q = db.query(SystemMember.system_id, Ci.id, Ci.source_key).join(Ci, Ci.id == SystemMember.ci_id).filter(Ci.status == "active", Ci.type == "vm")
    if ids is not None:
        q = q.filter(SystemMember.system_id.in_(ids or [-1]))
    out: Dict[int, List[Tuple[int, str]]] = defaultdict(list)
    for sid, ci, key in q:
        out[sid].append((ci, key))
    return out


def _src_reason(code: str, src: Dict[str, Any]) -> Optional[str]:
    """Why the agent source `code` cannot be measured; None = usable."""
    if not src["configured"]:
        return f"Chưa khai báo nguồn {AGENT_LABEL[code]}"
    if not src["ok"]:
        return src.get("reason") or f"Nguồn {AGENT_LABEL[code]} không đồng bộ được"
    return None


def _agent_component(code: str, vms, cells, reason: Optional[str], now: dt.datetime, notes: List[str]) -> Dict[str, Any]:
    from ..endpoint.service import sophos_healthy
    if reason:
        return calc.unmeasured(reason)
    items, passed, total, exempt, unknown = [], 0, 0, 0, 0
    for ci, v in vms:
        hit = cells.get(ci)
        state = hit[1][code]["state"] if hit else "unknown"
        if state == "na":
            continue
        if state == "exempt":
            exempt += 1
        elif state == "unknown":
            unknown += 1
        else:
            total += 1
            if state == "ok" and (code != "sophos" or sophos_healthy(hit[0].get("sophos"), now)):
                passed += 1
            else:
                why = {"missing": "Thiếu agent", "stale": "Mất liên lạc"}.get(state)
                if not why:
                    s = hit[0].get("sophos") or {}
                    why = "Tamper protection tắt" if s.get("tamper") is False else f"Sức khoẻ: {s.get('health') or 'không rõ'}"
                items.append(_item(ci, v, why))
    if exempt:
        notes.append(f"{AGENT_LABEL[code]}: {exempt} VM miễn trừ, không tính.")
    if unknown:
        notes.append(f"{AGENT_LABEL[code]}: {unknown} VM chưa ghép được agent, không tính.")
    if not total and not unknown:
        return calc.na("Mọi VM miễn trừ hoặc ngoài phạm vi agent")
    return calc.covered(passed, total, unknown, items, "VM ghép được agent")


def _ssh_component(vms, platform: Dict[Tuple[str, str], str], facts, rules: List[Dict[str, Any]], exc, today: dt.date, now: dt.datetime, notes: List[str]):
    """(component, hosts passing only through an approved exception). A host passes when the baseline engine finds nothing for the
    enabled SSH / Shell rules (rules = those rules, enabled only)."""
    from ..baseline import rules as R
    if not rules:
        return calc.na("Quy tắc SSH / Shell đang tắt ở Lệch cấu hình"), 0
    keys = {((v.get("vcenterKey") or ""), str(v.get("host") or "")) for _ci, v in vms if v.get("host")}
    if not keys:
        return calc.unmeasured("VM không có thông tin host"), 0
    items, passed, total, excepted, off, stale, nofact = [], 0, 0, 0, 0, 0, 0
    for vc, host in sorted(keys):
        if platform.get((vc, host.lower()), "vmware") not in ("vmware", None):
            off += 1
            continue
        hit = facts.get((vc, host.lower()))
        if hit is None:
            nofact += 1
            continue
        row, at = hit
        if now - at > FACT_MAX_AGE:
            stale += 1
            continue
        res = R.evaluate([row], rules, exc, today)
        if not any(res["checked"].values()):
            nofact += 1
            continue
        total += 1
        if res["findings"]:
            items.append({"vcenterKey": vc, "host": host, "detail": "; ".join(f"{f['label']} ({f['detail']})" for f in res["findings"])})
        else:
            passed += 1
            excepted += bool(res["excepted"])
    if excepted:
        notes.append(f"SSH / Shell: {excepted} host có ngoại lệ đã duyệt, tính là đạt.")
    skipped = off + stale + nofact
    if skipped:
        notes.append(f"SSH / Shell: {skipped} host không tính ({off} không phải VMware, {stale} dữ liệu cấu hình quá 2 ngày, {nofact} chưa đọc được).")
    if not total and off and not skipped - off:
        return calc.na("Không có host VMware"), 0
    return calc.covered(passed, total, skipped - off, items, "host VMware có dữ liệu cấu hình còn mới"), excepted


def report(db: Session, osc=None, now: Optional[dt.datetime] = None, only: Optional[int] = None) -> Dict[str, Any]:
    """Every active system (owner filter `osc` applies; `only` = one system id, 404 when unknown or outside the filter) with its
    score, components and the items that fail."""
    from sqlalchemy import exists
    from .. import data_access, source_status
    from ..baseline import service as baseline
    from ..baseline.models import CfgFactState
    from ..dr import rules as DR
    from ..dr import service as dr
    from ..dr.models import RestoreDrill
    from ..owners.models import System
    from ..owners.service import CRITICALITY_LABELS
    from ..prechange.service import vm_cands
    from ..std_agents.compliance import agent_sources, matrix
    now = now or dt.datetime.utcnow()
    today = to_vn_date(now)
    scope = osc.resolve(db) if osc is not None else None
    sq = db.query(System).filter(System.status == "active")
    if only is not None:
        sq = sq.filter(System.id == only)
    if scope is not None:
        sq = sq.filter(System.id.in_(scope["systemIds"] or [-1]))
    systems = sq.all()
    if only is not None and not systems:
        raise HTTPException(404, "Không có hệ thống này.")
    sids = {s.id for s in systems}
    members = _members(db, sids)
    # include_import=False on purpose: CIs are built from live runs only
    all_hosts, all_vms, _meta = data_access.get_latest_combined(db, include_import=False)
    row_of: Dict[str, Dict[str, Any]] = {}
    for v in reversed(all_vms):                                    # first row wins on a shared key, like the builder's lookup order
        for k in vm_cands(v):
            row_of[k] = v
    vms_of: Dict[int, List[Tuple[int, Dict[str, Any]]]] = {sid: [(ci, row_of[k]) for ci, k in ms if k in row_of] for sid, ms in members.items()}
    live = {sid: [(ci, v) for ci, v in vs if v.get("isPoweredOn")] for sid, vs in vms_of.items()}
    live_vm = {ci: v for vs in live.values() for ci, v in vs}
    crit = {s.id: s.criticality for s in systems}
    sys_of = {ci: {"criticality": crit[sid]} for sid, vs in live.items() for ci, _v in vs}

    statuses = source_status.status_all(db, now, families={"backup", "virtualization", "std_agents", "endpoint"})
    unusable = dr.backup_unusable(db, now, statuses, check_catalog=True)
    b_code, b_reason = unusable or (None, "")
    vc_down = {s["key"]: s["name"] for s in statuses if s["family"] == "virtualization" and s["state"] != "ok"}
    per_vm = dr.vm_backups(db, live_vm, now, systems=sys_of, universe=all_vms) if live_vm and not b_reason else {}
    sources = agent_sources(db, now, statuses)
    reasons = {c: _src_reason(c, sources[c]) for c in AGENT_LABEL}
    cols = [c for c, why in reasons.items() if why is None]
    cells = {ci.id: (attrs, c) for ci, attrs, c in matrix(db, set(live_vm), now, sources, cols)} if cols and live_vm else {}

    # host facts: only the hosts running a selected powered-on VM, parsed after the exact (vCenter, host) match
    need = {((v.get("vcenterKey") or ""), str(v["host"]).lower()) for v in live_vm.values() if v.get("host")}
    fq = db.query(CfgFactState).filter(CfgFactState.scope == "host", CfgFactState.vcenter_key.in_({k for k, _h in need}), func.lower(CfgFactState.entity).in_({h for _k, h in need}))
    kept = [f for f in fq if (f.vcenter_key, f.entity.lower()) in need] if need else []
    facts = {(r["vcenterKey"], r["entity"].lower()): (r, f.captured_at) for r, f in zip(baseline.fact_rows(kept), kept)}
    ssh_rules = [r for r in baseline.rules(db) if r["rule"] in SSH_RULES and r["enabled"]]
    exc = baseline.exceptions(db)
    platform = {(h.get("vcenterKey") or "", str(h["host"]).lower()): h.get("platform") for h in all_hosts}

    last: Dict[int, Any] = {}
    for d in db.query(RestoreDrill).filter(RestoreDrill.system_id.in_(sids or [-1])).order_by(RestoreDrill.drilled_on.desc(), RestoreDrill.id.desc()):
        last.setdefault(d.system_id, d)

    rows = []
    for s in sorted(systems, key=lambda x: x.code):
        notes: List[str] = []
        lv = live.get(s.id, [])
        missing = len(members.get(s.id, [])) - len(vms_of.get(s.id, []))
        amb = [(ci, v) for ci, v in lv if per_vm.get(ci, {}).get("state") == "ambiguous"]
        not_seen = bool(missing and not vms_of.get(s.id))
        comps: Dict[str, Dict[str, Any]] = {}
        ssh_exc = 0
        d = last.get(s.id)
        comps["drill"] = (calc.unmeasured(b_reason) if b_code == "off"
                          else calc.drill_component(DR.drill_credit(s.criticality, d.drilled_on if d else None, d.result if d else None, today)))
        if not lv:
            none = calc.unmeasured(NOT_SEEN) if not_seen else calc.na("Hệ thống không có VM đang bật")
            comps.update({k: none for k in ("rpo", "worm", "sophos", "patch", "ssh")})
        else:
            if b_reason:
                comps["rpo"] = comps["worm"] = calc.unmeasured(b_reason)
            else:
                base = [(ci, v) for ci, v in lv if per_vm[ci]["state"] != "ambiguous"]
                if not base:
                    comps["rpo"] = comps["worm"] = calc.unmeasured("Mọi VM trùng tên ở nhiều vCenter, không gán được backup")
                else:
                    for key, fails in (("rpo", lambda b: b["state"] != "ok"), ("worm", lambda b: not (b["state"] in ("ok", "late") and b["immutable"]))):
                        bad = [_backup_item(ci, v, per_vm[ci]) for ci, v in base if fails(per_vm[ci])]
                        comps[key] = calc.covered(len(base) - len(bad), len(base), len(amb), bad, "VM gán được backup")
            if amb:
                notes.append(f"{len(amb)} VM trùng tên ở nhiều vCenter, không tính backup.")
            for code, key in (("sophos", "sophos"), ("pmp", "patch")):
                comps[key] = _agent_component(code, lv, cells, reasons[code], now, notes)
            comps["ssh"], ssh_exc = _ssh_component(lv, platform, facts, ssh_rules, exc, today, now, notes)
        if missing:
            notes.append(f"{missing} VM của hệ thống không thấy trong kiểm kê.")
        notes += [f"Dữ liệu vCenter {name} đã cũ: số liệu có thể không còn đúng." for k, name in vc_down.items()
                  if any((v.get("vcenterKey") or "") == k for _ci, v in vms_of.get(s.id, []))]
        exempt = sum(1 for ci, _v in lv if (cells.get(ci) and any(c["state"] == "exempt" for c in cells[ci][1].values())))
        rows.append({"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "criticalityLabel": CRITICALITY_LABELS.get(s.criticality),
                     "vms": len(lv), "notInInventory": missing, "noVms": not lv and not not_seen, "ambiguous": len(amb), "exempt": exempt,
                     "sshExceptions": ssh_exc, "notes": notes, **calc.score(comps)})
    rows.sort(key=lambda r: (r["score"] is not None, r["score"] or 0, r["name"].lower()))
    h_ok = db.query(exists().where(CfgFactState.scope == "host")).scalar()
    srcs = {"backup": {"ok": b_code is None, "reason": b_reason or None},
            **{c: {"ok": why is None, "reason": why} for c, why in reasons.items()},
            "baseline": {"ok": h_ok, "reason": None if h_ok else "Chưa có dữ liệu cấu hình host"}}
    return iso_tree({"systems": rows, "sources": srcs, "notes": NOTES, "ownerScope": osc.describe(db) if scope is not None else "",
                     "summary": {"systems": len(rows), "ready": sum(r["level"] == "ok" for r in rows),
                                 "attention": sum(r["level"] not in (None, "ok") for r in rows), "noData": sum(r["score"] is None and not r["noVms"] for r in rows),
                                 "noVms": sum(r["noVms"] for r in rows)}})


def entity(db: Session, system_id: int, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """The row of one system plus the report's sources / notes (404 = unknown or outside the owner filter)."""
    rep = report(db, osc, now, only=system_id)
    return {**rep["systems"][0], "sources": rep["sources"], "notes": rep["systems"][0]["notes"] + rep["notes"], "ownerScope": rep["ownerScope"]}
