"""Ransomware readiness per system, DB side: one source of numbers for the page / PDF / Excel / evidence. Reads the database only
(rule 1). Only powered-on VMs count; a VM name shared by several VMs of the inventory (ambiguous) is left out of rpo / worm, so
the figures differ from the Khôi phục & DR page on purpose. Missing data is never a pass (see calc.py)."""
import datetime as dt
import json
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..timeutil import to_vn_date
from . import calc

FACT_MAX_AGE = dt.timedelta(days=2)
AGENT_LABEL = {"sophos": "Sophos Central", "pmp": "Patch Manager Plus"}
NOT_SEEN = "Không thấy VM trong kiểm kê"
NOTES = ["Chỉ tính VM đang bật; VM trùng tên ở nhiều vCenter không gán được backup nên không tính vào RPO và WORM.",
         "Bất biến = có ít nhất một bản WORM còn hạn trong catalog 8 ngày gần nhất."]


def _item(ci: int, v: Dict[str, Any], **extra) -> Dict[str, Any]:
    return {"ciId": ci, "vm": v["vm"], "vcenterKey": v.get("vcenterKey") or "", "ip": v.get("ipAddress"), **extra}


def _backup_reason(db: Session, statuses: List[Dict[str, Any]], now: dt.datetime) -> Tuple[Optional[str], str]:
    """(code, text) of why backup data cannot be trusted: off · nosource · error · stale; (None, "") = usable. The sync status alone is not
    enough: the catalog table must also have been read within FACT_MAX_AGE."""
    from sqlalchemy import func
    from ..dr.models import BackupImageState
    from ..features import get_features, is_on
    if not is_on(get_features(db), "backup"):
        return "off", "Module backup đang tắt"
    nbu = [s for s in statuses if s["family"] == "backup"]
    if not nbu:
        return "nosource", "Chưa khai báo nguồn NetBackup"
    bad = [s["name"] for s in nbu if s["state"] != "ok"]
    if bad:
        return "error", f"Nguồn NetBackup {', '.join(bad)} lỗi hoặc dữ liệu cũ"
    at = db.query(func.max(BackupImageState.captured_at)).filter(BackupImageState.nbu_key.in_([s["key"] for s in nbu])).scalar()
    if at is None or now - at > FACT_MAX_AGE:
        return "stale", "Catalog NetBackup chưa đọc được hoặc đã cũ"
    return None, ""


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


def _agent_component(code: str, vms, cells, src: Dict[str, Any], now: dt.datetime, notes: List[str]) -> Dict[str, Any]:
    from ..endpoint.service import sophos_healthy
    name = AGENT_LABEL[code]
    if not src["configured"]:
        return calc.unmeasured(f"Chưa khai báo nguồn {name}")
    if not src["ok"]:
        return calc.unmeasured(src.get("reason") or f"Nguồn {name} không đồng bộ được")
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
                items.append(_item(ci, v, reason=why))
    if exempt:
        notes.append(f"{AGENT_LABEL[code]}: {exempt} VM miễn trừ, không tính.")
    if unknown:
        notes.append(f"{AGENT_LABEL[code]}: {unknown} VM chưa ghép được agent, không tính.")
    if not total and not unknown:
        return calc.na("Mọi VM miễn trừ hoặc ngoài phạm vi agent")
    return calc.covered(passed, total, unknown, items, "VM ghép được agent")


def _ssh_component(vms, hosts: Dict[Tuple[str, str], str], facts, exc, today: dt.date, now: dt.datetime, notes: List[str]):
    from ..baseline import rules as R
    keys = {((v.get("vcenterKey") or ""), str(v.get("host") or "")) for _ci, v in vms if v.get("host")}
    if not keys:
        return calc.unmeasured("VM không có thông tin host"), 0
    items, passed, total, excepted, off, stale, nofact = [], 0, 0, 0, 0, 0, 0
    for vc, host in sorted(keys):
        if hosts.get((vc, host.lower()), "vmware") not in ("vmware", None):
            off += 1
            continue
        hit = facts.get((vc, host.lower()))
        if hit is None:
            nofact += 1
            continue
        f, cluster, at = hit
        if now - at > FACT_MAX_AGE:
            stale += 1
            continue
        res = {r: R.RULES[r][5](f, None)[0] for r in ("esxi_ssh", "esxi_shell")}
        if None in res.values():
            nofact += 1
            continue
        ref = {"vcenterKey": vc, "scope": "host", "entity": host, "cluster": cluster}
        state = {r: "ok" if ok else "exception" if R.excepted(exc, r, ref, today) else "fail" for r, ok in res.items()}
        total += 1
        if "fail" not in state.values():
            passed += 1
            excepted += "exception" in state.values()
        else:
            items.append({"vcenterKey": vc, "host": host, "ssh": state["esxi_ssh"], "shell": state["esxi_shell"]})
    if excepted:
        notes.append(f"SSH / Shell: {excepted} host có ngoại lệ đã duyệt, tính là đạt.")
    skipped = off + stale + nofact
    if skipped:
        notes.append(f"SSH / Shell: {skipped} host không tính ({off} không phải VMware, {stale} dữ liệu cấu hình quá 2 ngày, {nofact} chưa đọc được).")
    if not total and off and not skipped - off:
        return calc.na("Không có host VMware"), 0
    return calc.covered(passed, total, skipped - off, items, "host VMware có dữ liệu cấu hình còn mới"), excepted


def _build(db: Session, osc, now: Optional[dt.datetime], only: Optional[int] = None) -> Dict[str, Any]:
    from .. import data_access, source_status
    from ..baseline import service as baseline
    from ..baseline.models import CfgFactState
    from ..dr import rules as DR
    from ..dr import service as dr
    from ..dr.models import RestoreDrill
    from ..owners.models import System
    from ..prechange.service import vm_cands
    from ..std_agents.compliance import agent_sources, matrix
    now = now or dt.datetime.utcnow()
    today = to_vn_date(now)
    fp = osc.footprint(db) if osc is not None else None
    sq = db.query(System).filter(System.status == "active")
    if only is not None:
        sq = sq.filter(System.id == only)
    if fp is not None:
        sq = sq.filter(System.id.in_(fp["systemIds"] or [-1]))
    systems = sq.all()
    if only is not None and not systems:
        raise HTTPException(404, "Không có hệ thống này.")
    sids = {s.id for s in systems}
    members = _members(db, sids)
    # include_import=False on purpose (CIs are built from live runs only); the footprint above reads the import run too, but the per-run
    # row cache (data_access._run_rows) makes this second read a dict copy, not a second load
    all_hosts, all_vms, _meta = data_access.get_latest_combined(db, include_import=False)
    row_of: Dict[str, Dict[str, Any]] = {}
    for v in reversed(all_vms):                                    # first row wins on a shared key, like the builder's lookup order
        for k in vm_cands(v):
            row_of[k] = v
    vms_of: Dict[int, List[Tuple[int, Dict[str, Any]]]] = {}
    for sid, ms in members.items():
        vms_of[sid] = [(ci, row_of[k]) for ci, k in ms if k in row_of]
    live = {sid: [(ci, v) for ci, v in vs if v.get("isPoweredOn")] for sid, vs in vms_of.items()}
    live_ci = {ci for vs in live.values() for ci, _v in vs}
    crit = {s.id: {"criticality": s.criticality} for s in systems}
    sys_of = {ci: crit[sid] for sid, vs in live.items() for ci, _v in vs}

    statuses = source_status.status_all(db, now)
    b_code, b_reason = _backup_reason(db, statuses, now)
    vc_down = {s["key"]: s["name"] for s in statuses if s["family"] == "virtualization" and s["state"] != "ok"}
    per_vm = dr.vm_backups(db, {ci: v for sid in live for ci, v in live[sid]}, now, systems=sys_of, universe=all_vms) if live_ci and not b_reason else {}
    sources = agent_sources(db, now, statuses)
    cols = [c for c in AGENT_LABEL if sources[c]["configured"] and sources[c]["ok"]]
    cells = {ci.id: (attrs, c) for ci, attrs, c in matrix(db, live_ci, now, sources, cols)} if cols and live_ci else {}

    facts: Dict[Tuple[str, str], Tuple[Dict[str, Any], Optional[str], dt.datetime]] = {}
    for f in db.query(CfgFactState).filter(CfgFactState.scope == "host"):
        facts[(f.vcenter_key, f.entity.lower())] = (json.loads(f.facts or "{}"), f.cluster, f.captured_at)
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
                    bad_rpo = [_item(ci, v, state=per_vm[ci]["state"], lastBackupAt=per_vm[ci]["lastBackupAt"], immutable=per_vm[ci]["immutable"])
                               for ci, v in base if per_vm[ci]["state"] != "ok"]
                    bad_worm = [_item(ci, v, state=per_vm[ci]["state"], lastBackupAt=per_vm[ci]["lastBackupAt"], immutable=per_vm[ci]["immutable"])
                                for ci, v in base if not (per_vm[ci]["state"] in ("ok", "late") and per_vm[ci]["immutable"])]
                    comps["rpo"] = calc.covered(len(base) - len(bad_rpo), len(base), len(amb), bad_rpo, "VM gán được backup")
                    comps["worm"] = calc.covered(len(base) - len(bad_worm), len(base), len(amb), bad_worm, "VM gán được backup")
            if amb:
                notes.append(f"{len(amb)} VM trùng tên ở nhiều vCenter, không tính backup.")
            for code, key in (("sophos", "sophos"), ("pmp", "patch")):
                comps[key] = _agent_component(code, lv, cells, sources[code], now, notes)
            comps["ssh"], ssh_exc = _ssh_component(lv, platform, facts, exc, today, now, notes)
        if missing:
            notes.append(f"{missing} VM của hệ thống không thấy trong kiểm kê.")
        notes += [f"Dữ liệu vCenter {name} đã cũ: số liệu có thể không còn đúng." for k, name in vc_down.items()
                  if any((v.get("vcenterKey") or "") == k for _ci, v in vms_of.get(s.id, []))]
        exempt = sum(1 for ci, _v in lv if (cells.get(ci) and any(c["state"] == "exempt" for c in cells[ci][1].values())))
        rows.append({"id": s.id, "code": s.code, "name": s.name, "criticality": s.criticality, "vms": len(lv), "notInInventory": missing,
                     "noVms": not lv and not not_seen, "ambiguous": len(amb), "exempt": exempt, "sshExceptions": ssh_exc, "notes": notes, **calc.score(comps)})
    rows.sort(key=lambda r: (r["score"] is not None, r["score"] or 0, r["name"].lower()))
    h_ok = bool(facts)
    srcs = {"backup": {"ok": b_code is None, "reason": b_reason or None},
            **{c: {"ok": sources[c]["configured"] and sources[c]["ok"],
                   "reason": None if sources[c]["configured"] and sources[c]["ok"]
                   else f"Chưa khai báo nguồn {AGENT_LABEL[c]}" if not sources[c]["configured"] else sources[c].get("reason") or "Nguồn không đồng bộ được"}
               for c in AGENT_LABEL},
            "baseline": {"ok": h_ok, "reason": None if h_ok else "Chưa có dữ liệu cấu hình host"}}
    return {"systems": rows, "sources": srcs, "notes": NOTES, "ownerScope": osc.describe(db) if fp is not None else "",
            "summary": {"systems": len(rows), "ready": sum(r["level"] == "ok" for r in rows),
                        "attention": sum(r["level"] not in (None, "ok") for r in rows), "noData": sum(r["score"] is None and not r["noVms"] for r in rows),
                        "noVms": sum(r["noVms"] for r in rows)}}


def report(db: Session, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Every active system (owner filter `osc` applies) with its score, components and the items that fail."""
    return _build(db, osc, now)


def entity(db: Session, system_id: int, osc=None, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """The row of one system plus the report's sources / notes. Same pass as report(), restricted to that system in SQL (404 = unknown
    or outside the owner filter)."""
    rep = _build(db, osc, now, only=system_id)
    return {**rep["systems"][0], "sources": rep["sources"], "notes": rep["systems"][0]["notes"] + rep["notes"], "ownerScope": rep["ownerScope"]}
