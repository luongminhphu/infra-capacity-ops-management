"""Inventory & License Assessment API.

Reads use the cookie-JWT auth (`get_current_user`); writes to shared configuration (rule
versions / activation, entitlements) need `require_admin`. Assessments use the
latest snapshot per vCenter from data_access, so live-polled and imported
inventories are assessed through the same path.
"""
import logging
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import data_access, report_license
from ..access import can, require_operate
from ..config import get_settings
from ..database import get_db
from ..shared.money import to_minor
from ..licensing import assess as assess_mod
from ..licensing import os_classify, rules as rules_mod, whatif as whatif_mod
from ..models import LicenseAssessment, LicenseEntitlement, LicenseRuleSet, User, VmOsOverride
from ..features import require_feature
from ..security import get_current_user, require_admin
from ..shared.fastjson import FastJSON
from ..spend import renewals
from ..spend.roles import has_role
from ..timeutil import now_vn_str, to_iso_utc, to_vn_str

from ..scope import scope_keys as _scope_keys
from ..licensing.inventory import _ent_dict, _entitlements, _load_inventory, _override_dict, _parse_clusters, _rules, without_prices  # noqa: E402

logger = logging.getLogger("vco.routers.licensing")
router = APIRouter(prefix="/api/licensing", tags=["licensing"])
# Asset endpoints above (clusters, inventory, OS overrides) serve Tài sản → ESXi / Hệ điều hành and stay on
# whatever the License module switch says. Everything that is license assessment lives on this router.
license_router = APIRouter(prefix="/api/licensing", tags=["licensing"], dependencies=[Depends(require_feature("license"))])


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _scope(vcenter: Optional[str], cluster: Optional[str], run_meta, clusters: Optional[Any] = None) -> Dict[str, Any]:
    sc = _parse_clusters(cluster, clusters)
    all_keys = (run_meta or {}).get("allClusterKeys") or []
    runs = (run_meta or {}).get("runs")
    in_scope = [k for k in all_keys if assess_mod.cluster_in_scope({"vcenterKey": k.split("::", 1)[0] or None, "cluster": k.split("::", 1)[1]}, sc)]
    excluded = [k for k in all_keys if k not in in_scope]
    return {"vcenterKeys": _scope_keys(vcenter), "clusters": sc["clusters"], "clusterKeys": sc["clusterKeys"],
            "allClusterKeys": all_keys, "excludedClusterKeys": excluded, "partial": bool(excluded),
            "runs": runs}


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

@router.get("/clusters", summary="Danh sách cluster trong phạm vi vCenter")
def clusters_list(vcenter: Optional[str] = Query(default="all"), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    """Every cluster in the vCenter scope (no cluster filter) — drives the
    purchase-scope selector so a subset of production clusters can be licensed first."""
    hosts, vms, _ = data_access.get_latest_combined(db, _scope_keys(vcenter), include_import=True)
    out: Dict[str, Dict[str, Any]] = {}
    for h in hosts:
        k = f"{h.get('vcenterKey') or ''}::{h.get('cluster') or ''}"
        row = out.setdefault(k, {"key": k, "vcenterKey": h.get("vcenterKey"), "cluster": h.get("cluster"), "hostCount": 0,
                                 "physicalCores": 0, "vmCount": 0, "ha": False, "drs": False})
        row["hostCount"] += 1
        row["physicalCores"] += int(h.get("cores") or 0)
        row["ha"] = row["ha"] or bool(h.get("clusterHa"))
        row["drs"] = row["drs"] or bool(h.get("clusterDrs"))
    for v in vms:
        k = f"{v.get('vcenterKey') or ''}::{v.get('cluster') or ''}"
        if k in out:
            out[k]["vmCount"] += 1
    return sorted(out.values(), key=lambda r: (str(r["vcenterKey"]), str(r["cluster"])))


@router.get("/inventory", summary="Kiểm kê VM và host phục vụ đánh giá license")
def inventory(vcenter: Optional[str] = Query(default="all"), cluster: Optional[str] = Query(default=None),
              clusters: Optional[str] = Query(default=None),
              db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    """ESXi hardware inventory (vCenter → cluster → host) + VM OS classification."""
    hosts, classified, run_meta = _load_inventory(db, vcenter, cluster, clusters)
    rules = _rules(db)
    ws = (rules.get("windows_server") or {}).get("params") or {}
    vmc = (rules.get("vmware") or {}).get("params") or {}
    legacy = rules.get("vmware_cpu_legacy")
    host_rows = [assess_mod.host_license_row(h, ws, vmc, (legacy or {}).get("params") if legacy and legacy.get("isActive") else None) for h in hosts]
    vm_by_host: Dict[Any, int] = {}
    for v in classified:
        k = (v.get("vcenterKey"), v.get("host"))
        vm_by_host[k] = vm_by_host.get(k, 0) + 1
    for r in host_rows:
        r["vmCount"] = vm_by_host.get((r["vcenterKey"], r["host"]), 0)
    vm_rows = [{
        "vcenterKey": v.get("vcenterKey"), "cluster": v.get("cluster"), "host": v.get("host"), "vm": v.get("vm"),
        "instanceUuid": v.get("instanceUuid"), "isPoweredOn": v.get("isPoweredOn"), "ipAddress": v.get("ipAddress"),
        "vcpu": v.get("vcpu"), "ramGB": v.get("ramGB"),
        "overrideKey": v.get("overrideKey"),
        # An overridden VM also carries what the evidence alone says, so the editor keeps showing it
        "os": {**v["os"], "inferred": os_classify.classify_vm(v)} if v["os"].get("overridden") else v["os"],
    } for v in classified]
    summary = os_classify.summarize(classified)
    # ESXi version / model distribution
    dist: Dict[str, Dict[str, int]] = {"esxiVersion": {}, "model": {}}
    for r in host_rows:
        for k in dist:
            val = r.get(k) or "—"
            dist[k][val] = dist[k].get(val, 0) + 1
    return FastJSON({"hosts": host_rows, "vms": vm_rows, "summary": summary, "distribution": dist, "runMeta": run_meta.get("runs"),
                     "scope": _scope(vcenter, cluster, run_meta, clusters),
                     "totals": {"hosts": len(host_rows), "sockets": sum(h["sockets"] for h in host_rows),
                                "physicalCores": sum(h["cores"] for h in host_rows),
                                "logicalThreads": sum((h["threads"] or 0) for h in host_rows),
                                "vcpuAllocated": sum(float(v.get("vcpu") or 0) for v in classified), "vms": len(classified)}})


# ---------------------------------------------------------------------------
# OS overrides
# ---------------------------------------------------------------------------

class OverrideIn(BaseModel):
    vcenterKey: Optional[str] = None
    instanceUuid: Optional[str] = None
    vm: str
    category: str
    osVersion: Optional[str] = None
    osEdition: Optional[str] = None
    note: Optional[str] = None


@router.get("/overrides", summary="Danh sách phân loại HĐH đã chỉnh tay")
def list_overrides(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return [_override_dict(o) for o in db.query(VmOsOverride).order_by(VmOsOverride.updated_at.desc()).all()]


@router.put("/overrides", summary="Thêm hoặc sửa phân loại HĐH của VM")
def upsert_override(payload: OverrideIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    if payload.category not in os_classify.CATEGORIES:
        raise HTTPException(400, f"category phải thuộc {os_classify.CATEGORIES}")
    # Select-then-insert can race (double click, two users); the partial unique indexes created in
    # ensure_schema reject the second INSERT, and the retry then updates the row the winner wrote.
    for attempt in range(2):
        row = _same_override(db, payload.vcenterKey, payload.instanceUuid, payload.vm).first()
        if not row:
            row = VmOsOverride(vcenter_key=payload.vcenterKey, instance_uuid=payload.instanceUuid, vm=payload.vm)
            db.add(row)
        row.vm = payload.vm
        row.category = payload.category
        row.os_version = payload.osVersion
        row.os_edition = payload.osEdition
        row.note = payload.note
        row.updated_by = user.username
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if attempt:
                raise HTTPException(409, "Override vừa được người khác lưu — tải lại rồi thử lại.")
            continue
        db.refresh(row)
        return _override_dict(row)


def _same_override(db: Session, vcenter_key: Optional[str], instance_uuid: Optional[str], vm: str):
    """Rows for one VM (by uuid when known, else by name), newest first — a database created before
    the unique indexes may still hold duplicates; the newest one is the effective override."""
    q = db.query(VmOsOverride).filter(VmOsOverride.vcenter_key == vcenter_key)
    if instance_uuid:
        q = q.filter(VmOsOverride.instance_uuid == instance_uuid)
    else:
        q = q.filter(VmOsOverride.instance_uuid.is_(None), VmOsOverride.vm == vm)
    return q.order_by(VmOsOverride.updated_at.desc(), VmOsOverride.id.desc())


@router.delete("/overrides/{override_id}", summary="Xoá một phân loại HĐH đã chỉnh tay")
def delete_override(override_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    row = db.query(VmOsOverride).filter(VmOsOverride.id == override_id).first()
    if not row:
        raise HTTPException(404, "Không tìm thấy override")
    # Remove older duplicates too, otherwise one of them would silently become effective.
    for r in _same_override(db, row.vcenter_key, row.instance_uuid, row.vm).all():
        db.delete(r)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Rule sets
# ---------------------------------------------------------------------------

class RuleVersionIn(BaseModel):
    params: Dict[str, Any]
    name: Optional[str] = None
    sourceUrl: Optional[str] = Field(default=None, max_length=500)
    sourceNote: Optional[str] = None
    activate: bool = False

    @field_validator("sourceUrl")
    @classmethod
    def _http_url_only(cls, v: Optional[str]) -> Optional[str]:
        # Rendered as a link for every user: only http(s), never javascript: / data: / file:.
        if v is None:
            return None
        v = v.strip()
        if not v:
            return ""                   # explicit clear (None keeps the previous version's link)
        if not v.lower().startswith(("http://", "https://")) or any(c in v for c in " \t\r\n<>\"'"):
            raise ValueError("Link nguồn phải là địa chỉ http:// hoặc https:// hợp lệ.")
        return v


class RuleVerifyIn(BaseModel):
    note: Optional[str] = None


@license_router.get("/rules", summary="Danh sách bộ quy tắc license và phiên bản")
def list_rules(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    rules_mod.seed_rule_sets(db)
    return rules_mod.list_rules(db)


@license_router.post("/rules/{rule_id}/versions", summary="Thêm phiên bản cho bộ quy tắc license")
def new_rule_version(rule_id: int, payload: RuleVersionIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    base = db.query(LicenseRuleSet).filter(LicenseRuleSet.id == rule_id).first()
    if not base:
        raise HTTPException(404, "Không tìm thấy rule")
    nv = rules_mod.create_version(db, base, payload.params, payload.name, payload.sourceUrl, payload.sourceNote, user.username, payload.activate)
    return rules_mod.rule_to_dict(nv)


@license_router.post("/rules/{rule_id}/activate", summary="Kích hoạt một bộ quy tắc license")
def activate_rule(rule_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    r = db.query(LicenseRuleSet).filter(LicenseRuleSet.id == rule_id).first()
    if not r:
        raise HTTPException(404, "Không tìm thấy rule")
    rules_mod.set_active(db, r)
    db.commit()
    return rules_mod.list_rules(db)


@license_router.post("/rules/{rule_id}/deactivate", summary="Ngừng kích hoạt một bộ quy tắc license")
def deactivate_rule(rule_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    r = db.query(LicenseRuleSet).filter(LicenseRuleSet.id == rule_id).first()
    if not r:
        raise HTTPException(404, "Không tìm thấy rule")
    r.is_active = False
    db.commit()
    return rules_mod.list_rules(db)


@license_router.post("/rules/{rule_id}/verify", summary="Kiểm tra bộ quy tắc license")
def verify_rule(rule_id: int, payload: RuleVerifyIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_admin)):
    r = db.query(LicenseRuleSet).filter(LicenseRuleSet.id == rule_id).first()
    if not r:
        raise HTTPException(404, "Không tìm thấy rule")
    rules_mod.mark_verified(db, r, user.username, payload.note)
    return rules_mod.rule_to_dict(r)


# ---------------------------------------------------------------------------
# Entitlements
# ---------------------------------------------------------------------------

class EntitlementIn(BaseModel):
    product: str
    metric: str = "core"
    kind: str = "owned"          # owned | none ("Chưa có" — xác nhận chưa mua license sản phẩm này)
    quantity: float = Field(default=0, ge=0)
    unitPrice: Optional[float] = Field(default=None, ge=0)
    currency: str = "VND"
    hasSa: bool = False
    scopeVcenter: Optional[str] = None
    scopeCluster: Optional[str] = None
    validTo: Optional[str] = None
    note: Optional[str] = None


@license_router.get("/entitlements", summary="Danh sách quyền sử dụng license")
def list_entitlements(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return {"items": _entitlements(db, _sees_prices(user)), "products": assess_mod.PRODUCT_LABEL, "orgWide": sorted(assess_mod.EXTRA_PRODUCTS),
            "metrics": {"core": "core", "pack2": "pack 2 core", "pack16": "pack 16 core", "cpu": "CPU (legacy)", "device": "thiết bị"},
            "allowedMetrics": {p: list(m) for p, m in assess_mod.ALLOWED_METRICS.items()},
            "kinds": {"owned": "Đang sở hữu", "none": "Chưa có (chưa mua)"}}


def _apply_ent(row: LicenseEntitlement, p: EntitlementIn, user: User):
    if p.product not in assess_mod.PRODUCT_LABEL:
        raise HTTPException(400, f"product phải thuộc {list(assess_mod.PRODUCT_LABEL)}")
    if p.metric not in assess_mod.ALLOWED_METRICS[p.product]:
        raise HTTPException(400, f"Metric của {assess_mod.PRODUCT_LABEL[p.product]} phải thuộc {list(assess_mod.ALLOWED_METRICS[p.product])}")
    if p.product in assess_mod.EXTRA_PRODUCTS and (p.scopeVcenter or p.scopeCluster):
        raise HTTPException(400, f"{assess_mod.PRODUCT_LABEL[p.product]} áp dụng toàn tổ chức, không đặt phạm vi vCenter / cluster")
    if p.kind not in ("owned", "none"):
        raise HTTPException(400, "kind phải là 'owned' hoặc 'none'")
    if p.kind == "owned" and not (p.quantity > 0):
        raise HTTPException(400, "Số lượng entitlement phải lớn hơn 0 (hoặc chọn 'Chưa có' nếu chưa mua license)")
    row.kind = p.kind
    row.product, row.metric, row.quantity = p.product, p.metric, (0.0 if p.kind == "none" else p.quantity)
    row.currency, row.has_sa = (p.currency or "VND").upper()[:8], p.hasSa
    row.unit_price_minor = to_minor(p.unitPrice, row.currency)          # DAT-10: integer minor units only
    row.scope_vcenter = p.scopeVcenter or None
    row.scope_cluster = p.scopeCluster or None
    row.valid_to = datetime.fromisoformat(p.validTo[:10]) if p.validTo else None
    row.note = p.note
    row.updated_by = user.username


@license_router.post("/entitlements", summary="Thêm quyền sử dụng license")
def create_entitlement(payload: EntitlementIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    row = LicenseEntitlement()
    _apply_ent(row, payload, user)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _ent_dict(row)


@license_router.put("/entitlements/{ent_id}", summary="Cập nhật quyền sử dụng license")
def update_entitlement(ent_id: int, payload: EntitlementIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    row = db.query(LicenseEntitlement).filter(LicenseEntitlement.id == ent_id).first()
    if not row:
        raise HTTPException(404, "Không tìm thấy entitlement")
    _apply_ent(row, payload, user)
    db.commit()
    db.refresh(row)
    return _ent_dict(row)


@license_router.delete("/entitlements/{ent_id}", summary="Xoá quyền sử dụng license")
def delete_entitlement(ent_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    row = db.query(LicenseEntitlement).filter(LicenseEntitlement.id == ent_id).first()
    if not row:
        raise HTTPException(404, "Không tìm thấy entitlement")
    renewals.forget(db, "entitlement", [str(row.id)])
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Assessment (live + snapshots)
# ---------------------------------------------------------------------------

def _sees_prices(user: User) -> bool:
    """Unit prices are Chi phí data; whoever keeps the entitlements types them in."""
    return has_role(user, "viewer") or can(user, "license", "edit")


def _stored_result(s: LicenseAssessment, user: User) -> Dict[str, Any]:
    """The saved result; without the prices it is computed again from the saved inputs (safer than stripping every money key;
    after a change of the engine the two readers of an old snapshot can differ)."""
    result = json.loads(s.result_json)
    if _sees_prices(user):
        return result
    i = json.loads(s.inputs_json)
    return {**assess_mod.assess(i["hosts"], i["vms"], i["rules"], without_prices(i["entitlements"]), i["scope"]),
            "generatedAt": result.get("generatedAt"), "resultHash": result.get("resultHash")}


def _run_assess(db: Session, vcenter: Optional[str], cluster: Optional[str], clusters: Optional[Any] = None, prices: bool = True):
    hosts, classified, run_meta = _load_inventory(db, vcenter, cluster, clusters)
    rules = _rules(db)
    ents = _entitlements(db, prices)
    scope = _scope(vcenter, cluster, run_meta, clusters)
    result = assess_mod.assess(hosts, classified, rules, ents, scope)
    result["generatedAt"] = datetime.utcnow().isoformat() + "Z"
    result["resultHash"] = assess_mod.result_hash(result)
    inputs = {"hosts": hosts, "vms": classified, "rules": rules, "entitlements": ents, "scope": scope}
    return result, inputs


@license_router.get("/assess", summary="Đánh giá license trực tiếp theo phạm vi")
def assess_live(vcenter: Optional[str] = Query(default="all"), cluster: Optional[str] = Query(default=None),
                clusters: Optional[str] = Query(default=None),
                db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    result, _ = _run_assess(db, vcenter, cluster, clusters, _sees_prices(user))
    return result


class SnapshotIn(BaseModel):
    vcenter: Optional[str] = "all"
    cluster: Optional[str] = None
    clusters: Optional[List[str]] = None
    title: Optional[str] = None
    note: Optional[str] = None


def _snap_meta(s: LicenseAssessment) -> Dict[str, Any]:
    try:
        res = json.loads(s.result_json)
        summary = {"overallStatus": res.get("overallStatus"), "totals": res.get("totals"),
                   "vmware": {k: res["vmware"].get(k) for k in ("demandCores", "entitledCores", "shortfallCores", "status")},
                   "windowsServer": {ed: {k: res["windowsServer"][ed].get(k) for k in ("demandCores", "demandCoresMax", "entitledCores", "shortfallCores", "status")} for ed in ("standard", "datacenter")}}
    except Exception:
        summary = None
    return {"id": s.id, "createdAt": to_iso_utc(s.created_at), "createdBy": s.created_by, "title": s.title, "note": s.note,
            "scope": json.loads(s.scope_json or "{}"), "resultHash": s.result_hash, "summary": summary}


def _same_scope(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """`runs` (which sync the figures come from) differs after every sync and says nothing new when the result is the same."""
    return {**a, "runs": None} == {**b, "runs": None}


@license_router.post("/assessments", summary="Lưu bản chụp đánh giá license")
def create_snapshot(payload: SnapshotIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    result, inputs = _run_assess(db, payload.vcenter, payload.cluster, payload.clusters)
    scope_json = json.dumps(result["scope"], ensure_ascii=False, default=str)
    if not payload.title and not payload.note:      # the newest snapshot already says this: point at it instead of a copy
        last = db.query(LicenseAssessment).order_by(LicenseAssessment.id.desc()).first()
        if last and last.result_hash == result["resultHash"] and _same_scope(json.loads(last.scope_json or "{}"), json.loads(scope_json)):
            return {**_snap_meta(last), "unchanged": True}
    snap = LicenseAssessment(
        created_by=user.username, title=payload.title or f"Đánh giá {to_vn_str(datetime.utcnow())}",
        note=payload.note, scope_json=scope_json,
        inputs_json=json.dumps(inputs, ensure_ascii=False, default=str),
        result_json=json.dumps(result, ensure_ascii=False, default=str), result_hash=result["resultHash"],
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return _snap_meta(snap)


@license_router.get("/assessments", summary="Danh sách bản chụp đánh giá license")
def list_snapshots(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    rows = db.query(LicenseAssessment).order_by(LicenseAssessment.created_at.desc()).limit(100).all()
    return [_snap_meta(s) for s in rows]


@license_router.get("/assessments/{snap_id}", summary="Chi tiết một bản chụp đánh giá license")
def get_snapshot(snap_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    s = db.query(LicenseAssessment).filter(LicenseAssessment.id == snap_id).first()
    if not s:
        raise HTTPException(404, "Không tìm thấy snapshot")
    meta = _snap_meta(s)
    meta["result"] = _stored_result(s, user)
    return meta


@license_router.post("/assessments/{snap_id}/recompute", summary="Tính lại một bản chụp đánh giá license")
def recompute_snapshot(snap_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    """Re-run the engine on the stored inputs and compare hashes — proves the
    snapshot is reproducible independent of the current inventory."""
    s = db.query(LicenseAssessment).filter(LicenseAssessment.id == snap_id).first()
    if not s:
        raise HTTPException(404, "Không tìm thấy snapshot")
    inputs = json.loads(s.inputs_json)
    res = assess_mod.assess(inputs["hosts"], inputs["vms"], inputs["rules"], inputs["entitlements"], inputs["scope"])
    h = assess_mod.result_hash(res)
    return {"id": s.id, "storedHash": s.result_hash, "recomputedHash": h, "reproducible": h == s.result_hash}


@license_router.delete("/assessments/{snap_id}", summary="Xoá một bản chụp đánh giá license")
def delete_snapshot(snap_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require_operate)):
    s = db.query(LicenseAssessment).filter(LicenseAssessment.id == snap_id).first()
    if not s:
        raise HTTPException(404, "Không tìm thấy snapshot")
    db.delete(s)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# What-if
# ---------------------------------------------------------------------------

class WhatifIn(BaseModel):
    vcenter: Optional[str] = "all"
    cluster: Optional[str] = None
    clusters: Optional[List[str]] = None
    scenario: Dict[str, Any]


@license_router.post("/whatif", summary="Mô phỏng what-if cho license")
def whatif(payload: WhatifIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    if payload.scenario.get("type") not in whatif_mod.SCENARIO_TYPES:
        raise HTTPException(400, f"scenario.type phải thuộc {whatif_mod.SCENARIO_TYPES}")
    hosts, classified, run_meta = _load_inventory(db, payload.vcenter, None)   # capacity needs every cluster
    rules = _rules(db)
    ents = _entitlements(db, _sees_prices(user))
    scope = _scope(payload.vcenter, payload.cluster, run_meta, payload.clusters)   # license totals follow purchase scope
    policy = data_access.get_effective_policy(db, get_settings())
    try:
        return whatif_mod.run_whatif(hosts, classified, rules, ents, scope, policy, payload.scenario, os_classify.classify_vm)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ---------------------------------------------------------------------------
# Executive summary PDF (per-cluster license overview)
# ---------------------------------------------------------------------------

def _ascii_slug(v: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", v or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")[:40]


@license_router.get("/report/pdf", summary="Tải PDF tóm tắt nhu cầu và thiếu hụt license")
def report_pdf(vcenter: Optional[str] = Query(default="all"), cluster: Optional[str] = Query(default=None),
               clusters: Optional[str] = Query(default=None), snapshot: Optional[int] = Query(default=None),
               preparedBy: Optional[str] = Query(default=None),
               db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    """Executive summary of license demand/shortfall per cluster — from the live
    scope or from a stored snapshot (same renderer, so the PDF matches the UI)."""
    snap_meta = None
    if snapshot:
        s = db.query(LicenseAssessment).filter(LicenseAssessment.id == snapshot).first()
        if not s:
            raise HTTPException(404, "Không tìm thấy snapshot")
        result = _stored_result(s, user)
        snap_meta = _snap_meta(s)
    else:
        result, _ = _run_assess(db, vcenter, cluster, clusters, _sees_prices(user))
    try:
        pdf_bytes = report_license.build_license_pdf(result, logo_data_url=data_access.logo_data_url(db), prepared_by=preparedBy or user.username,
                                                     snapshot=snap_meta)
    except Exception as exc:  # noqa: BLE001 — details go to the log, not to the client
        logger.exception("License PDF render failed")
        raise HTTPException(status_code=500, detail="Không thể tạo PDF. Vui lòng thử lại hoặc báo quản trị viên kiểm tra log.") from exc
    sc = result.get("scope") or {}
    label = "_".join(_ascii_slug(c) for c in (sc.get("clusters") or [])[:3]) or (_ascii_slug(vcenter) if vcenter and vcenter != "all" else "tat_ca")
    filename = f"ICO_License_executive_summary_{label}{('_snapshot' + str(snapshot)) if snapshot else ''}_{now_vn_str('%Y%m%d_%H%M')}.pdf"
    from urllib.parse import quote
    headers = {"Content-Disposition": f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"}
    return StreamingResponse(iter([pdf_bytes]), media_type="application/pdf", headers=headers)


# ---- Kiểm kê → Tổng hợp tài sản: one summary.build() per request for the page, PDF and Excel ----
def _asset_summary(db: Session) -> Dict[str, Any]:
    from ..features import get_features, is_on
    from ..licensing import summary
    return summary.build(db, is_on(get_features(db), "license"))


@license_router.get("/vsphere", summary="License vSphere đọc từ vCenter")
def vsphere_licenses(vcenter: Optional[str] = Query(None, max_length=64), db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from ..vclicense import service
    return service.report(db, _scope_keys(vcenter))


@router.get("/summary", summary="Tổng hợp tài sản và license toàn tổ chức")
def asset_summary(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return _asset_summary(db)


@router.get("/summary/items", summary="Danh sách đối tượng sau một con số của Tổng hợp tài sản")
def asset_summary_items(group: str = Query(..., max_length=200), type: Optional[str] = Query(None, max_length=64),
                        platform: Optional[str] = Query(None, max_length=64), state: Optional[str] = Query(None, max_length=16), db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(get_current_user)):
    from ..licensing import summary
    try:
        return summary.items(db, group, type, platform, state)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/summary.pdf", summary="Tải PDF tổng hợp tài sản và license")
def asset_summary_pdf(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from ..downloads import attachment, stamp
    from ..report_asset_summary import build_pdf
    return attachment(build_pdf(_asset_summary(db), user.display_name or user.username), f"ICO_Tong_hop_tai_san_{stamp()}.pdf")


@router.get("/summary.xlsx", summary="Tải Excel tổng hợp tài sản và license")
def asset_summary_xlsx(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    from ..downloads import attachment, stamp
    from ..excel_asset_summary import build_xlsx
    return attachment(build_xlsx(_asset_summary(db)), f"ICO_Tong_hop_tai_san_{stamp()}.xlsx")
