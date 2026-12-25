"""Liên thông dữ liệu thiết bị DC (DX-5): which links each live device of the asset ledger has with the other sources — rack, running
in vCenter / OME / storage, Dell OME, IPAM, warranty, Opex, system owner. One source of numbers for the page and the Excel file.
Read-only, DB only. The ledger side (serials, aliases, Opex, warranty) is read directly; `serial_index` is read only for what the
external sources report. Opex never enters "đủ" and the result carries no Opex key without `spend_ok`."""
import datetime as dt
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Set, Tuple

from sqlalchemy.orm import Session

from . import source_status
from .cmdb.impact import reach_grouped
from .cmdb.models import Ci, CiLink
from .cmdb.registry import chunks
from .config import get_settings
from .correlation import engine
from .correlation.models import SerialAlias, SerialIndex, XcheckFinding
from .correlation.rules import RUN_FAMILIES, RUNNING
from .correlation.service import visible
from .dc_assets import site_ctx, category_labels, coverage, evaluate, exclude_components, extended_until, opex_links, site_code_of
from .hardware.models import HwWarranty
from .ipam.models import IpamHost
from .models import DcAsset
from .owners.service import systems_of_vms
from .racks import overlay
from .racks.models import DcRack
from .shared.identity import norm_serial, usable_serial

LABELS = {"rack": "Vị trí tủ", "running": "Đang chạy", "ome": "Dell OME", "ipam": "IP trong IPAM", "warranty": "Bảo hành còn hạn",
          "owner": "Hệ thống & owner", "opex": "Opex bảo hành"}
CORE = ("rack", "running", "ome", "ipam", "warranty", "owner")        # what "đủ" is made of (Opex is shown to Chi phí viewers only)
FINDING_ORDER = ("S03", "S05", "S04")
MAX_SYSTEMS = 5
SOURCE_FAMILIES = {"virtualization", "hardware", "storage", "ipam"}


def _in(db: Session, cols: Iterable[Any], col: Any, values: Iterable[str], *filters: Any) -> List[Any]:
    """Rows of `cols` where `col` is in `values` (chunked), plus `filters`."""
    out: List[Any] = []
    for part in chunks(sorted(set(values))):
        out += db.query(*cols).filter(col.in_(part), *filters).all()
    return out


def _rows(db: Session, alias: Dict[str, str]) -> List[Dict[str, Any]]:
    """Live devices that count as a row (no inner component), each with `keys` = canonical serials of the device + its live components."""
    assets = exclude_components(db.query(DcAsset)).filter(DcAsset.removed.is_(False)).order_by(DcAsset.category, DcAsset.device_id, DcAsset.id).all()
    canon = lambda v: (lambda sk: alias.get(sk, sk))(usable_serial(v))  # noqa: E731
    kids: Dict[int, List[Any]] = defaultdict(list)
    for k in db.query(DcAsset.parent_id, DcAsset.asset_key, DcAsset.serial_key, DcAsset.serial).filter(   # live inner components
            DcAsset.parent_id.isnot(None), DcAsset.removed.is_(False), DcAsset.rack_id.is_(None), DcAsset.slot.isnot(None)):
        kids[k[0]].append(k)
    out = []
    for a in assets:
        own = canon(a.serial_key or a.serial)
        keys = ({own} | {canon(k[2] or k[3]) for k in kids[a.id]}) - {""}
        out.append({"a": a, "own": own, "keys": keys, "assetKeys": [a.asset_key] + [k[1] for k in kids[a.id]]})
    return out


def _owner_cells(db: Session, rows: List[Dict[str, Any]], run_ci: Dict[str, Set[int]]) -> Tuple[Dict[int, Dict[str, Any]], bool]:
    """({row id: owner cell}, truncated): VMs reached from what the row records (own + components) or the sources report under its serials."""
    row_of = {k: r["a"].id for r in rows for k in r["assetKeys"]}
    dc = dict(_in(db, (Ci.id, Ci.source_key), Ci.source_key, row_of, Ci.type == "dc_asset"))
    roots: Dict[int, Set[int]] = defaultdict(set)
    for part in chunks(list(dc)):
        for frm, to in db.query(CiLink.from_ci, CiLink.to_ci).join(Ci, Ci.id == CiLink.to_ci).filter(
                CiLink.relation == "records", CiLink.from_ci.in_(part), Ci.status == "active"):
            roots[to].add(row_of[dc[frm]])
    by_ci: Dict[int, Set[int]] = defaultdict(set)
    for r in rows:
        for k in r["keys"]:
            for ci in run_ci.get(k, ()):
                by_ci[ci].add(r["a"].id)
    for (ci,) in _in(db, (Ci.id,), Ci.id, by_ci, Ci.status == "active"):
        roots[ci] |= by_ci[ci]
    reached, truncated = reach_grouped(db, roots, skip=("protected_by",), max_nodes=overlay.MAX_NODES) if roots else ({}, False)
    vms = [ci for (ci,) in _in(db, (Ci.id,), Ci.id, reached, Ci.status == "active", Ci.type == "vm")]
    of_vm = systems_of_vms(db, vms)
    per_row: Dict[int, Set[int]] = defaultdict(set)
    for vm in vms:
        for rid in reached[vm]:
            per_row[rid].add(vm)
    out = {}
    for r in rows:
        v = per_row[r["a"].id]
        codes = sorted({of_vm[x]["code"] for x in v if x in of_vm})
        state = "unknown" if truncated else "na" if not v else "yes" if codes else "no"
        out[r["a"].id] = {"state": state, "vms": len(v), "vmsWithSystem": sum(x in of_vm for x in v), "systems": codes[:MAX_SYSTEMS], "systemsTotal": len(codes)}
    return out, truncated


def build(db: Session, today: dt.date, spend_ok: bool) -> Dict[str, Any]:
    cfg = get_settings()
    alias = dict(db.query(SerialAlias.alias_key, SerialAlias.canonical_key))
    rows = _rows(db, alias)
    all_keys = {k for r in rows for k in r["keys"]}
    # What the external sources report under those serials (one chunked query), and the findings that matter.
    status = source_status.status_all(db, families=SOURCE_FAMILIES)
    configured = {i["family"] for i in status}
    seen: Dict[str, Set[str]] = defaultdict(set)           # serial → ref types reported ("host", "ome_device", …)
    run_fam: Dict[str, Set[str]] = defaultdict(set)        # serial → families that see it running
    run_ci: Dict[str, Set[int]] = defaultdict(set)
    for sk, ref, fam, ci in _in(db, (SerialIndex.serial_key, SerialIndex.ref_type, SerialIndex.family, SerialIndex.ci_id), SerialIndex.serial_key,
                                all_keys, SerialIndex.ref_type.in_(list(RUNNING) + ["ipam_host"])):
        seen[sk].add(ref)
        if ref in RUNNING:
            run_fam[sk].add(fam)
        if ref in RUNNING and ci:
            run_ci[sk].add(ci)
    s02_ignored: Set[str] = set()
    open_f: Dict[str, List[Any]] = defaultdict(list)
    for part in chunks(sorted(all_keys)):
        q = visible(db.query(XcheckFinding), spend_ok).filter(XcheckFinding.subject.in_(part), XcheckFinding.rule.in_(("S02",) + FINDING_ORDER),
                                                              XcheckFinding.state.in_(("open", "ignored")))
        for f in q:
            if f.rule == "S02":
                if f.state == "ignored":
                    s02_ignored.add(f.subject)
            elif f.state == "open":
                open_f[f.subject].append(f)
    # Ledger side, read directly (same functions as the Thiết bị page).
    links = opex_links(db, (r["a"].serial_key for r in rows))
    dell = {alias.get(norm_serial(t), norm_serial(t)) for (t,) in db.query(HwWarranty.service_tag).filter(HwWarranty.end_date >= today)}
    has_ome = bool(cfg.hardware())
    ipam_on = db.query(IpamHost.id).filter(IpamHost.serial.isnot(None), IpamHost.serial != "").first() is not None
    owners, truncated = _owner_cells(db, rows, run_ci)
    labels, (sites, rack_site, by_name) = category_labels(db), site_ctx(db)
    rack_names = dict(db.query(DcRack.id, DcRack.name))
    columns = [k for k in CORE if k != "ipam" or ipam_on] + (["opex"] if spend_ok else [])
    cover = {k: {"applicable": 0, "yes": 0} for k in columns}
    out_rows, complete = [], 0
    for r in rows:
        a, keys, qty = r["a"], r["keys"], r["a"].qty or 1
        missing_serial = not keys and qty == 1
        miss = "na" if not keys and qty > 1 else "no"      # a link read by serial: nothing to read with → n/a for a lot, missing for one unit

        ev = evaluate(a, links.get(a.serial_key or "", []), today, cfg.asset_age_limit_months, cfg.asset_age_warn_months)
        lk: Dict[str, str] = {"rack": "yes" if a.rack_id else "no"}
        fams = [f for f in RUN_FAMILIES.get(a.category, ()) if f in configured]   # no source of that kind declared → n/a, as S02
        found = any(run_fam[k] & set(fams) for k in keys)
        lk["running"] = "yes" if fams and found else "na" if not fams or keys & s02_ignored else miss
        lk["ome"] = ("na" if not has_ome or "dell" not in (a.brand or "").lower() or a.category != "server"
                     else "yes" if any("ome_device" in seen[k] for k in keys) else miss)
        if ipam_on:
            lk["ipam"] = "yes" if any("ipam_host" in seen[k] for k in keys) else miss
        active = ev["hw"]["state"] == "active" or any(k in dell for k in keys)
        kept_nocover = a.decision == "nocover" and extended_until(a, today) is not None
        lk["warranty"] = "yes" if active else "na" if kept_nocover else miss
        lk["owner"] = owners[a.id]["state"]
        opex_code = None
        if spend_ok:
            hw = [o for o in links.get(a.serial_key or "", []) if o["grp"] == "hw_warranty"]
            opex_code = (coverage(hw, today)["item"] or {}).get("code") if hw else None
            lk["opex"] = "yes" if hw else "na" if kept_nocover else miss
        for k in columns:
            cover[k]["applicable"] += lk[k] in ("yes", "no")
            cover[k]["yes"] += lk[k] == "yes"
        core_ok = not any(lk[k] == "no" for k in CORE if k in lk)
        complete += core_ok
        if core_ok and lk.get("opex") != "no":      # rows missing only Opex are listed for Chi phí viewers; x/y stays the same for everyone
            continue
        tips = ["Bổ sung serial"] if missing_serial else []
        for rule in FINDING_ORDER:
            tips += [f"{f.code}: {f.title}" for k in sorted(keys) for f in open_f[k] if f.rule == rule]
        tips += ["Đặt vào tủ"] * (lk["rack"] == "no") + ["Chưa thấy ở vCenter / OME / storage"] * (lk["running"] == "no")
        tips += ["Chưa thấy trong OME"] * (lk["ome"] == "no") + [{"expired": "Không còn bảo hành", "planned": "Bảo hành chưa bắt đầu"}.get(ev["hw"]["state"], "Chưa ghép bảo hành")] * (lk["warranty"] == "no")
        out_rows.append({"id": a.id, "name": a.device_id, "model": a.model, "brand": a.brand, "serial": a.serial, "qty": qty, "category": a.category,
                         "categoryLabel": labels.get(a.category, a.category), "site": site_code_of(a, sites, rack_site, by_name)[0],
                         "rack": rack_names.get(a.rack_id), "missingSerial": missing_serial, "links": lk, "owner": owners[a.id],
                         **({"opexCode": opex_code} if spend_ok else {}), "suggestions": tips})
    coverage_out = [{"key": k, "label": LABELS[k], "applicable": c["applicable"], "yes": c["yes"],
                     "pct": round(100 * c["yes"] / c["applicable"], 1) if c["applicable"] else None} for k, c in cover.items()]
    top = sorted((c for c in coverage_out if c["key"] in CORE and c["applicable"] > c["yes"]), key=lambda c: c["yes"] - c["applicable"])[:2]
    notes = []
    if not ipam_on:
        notes.append("Cột IP trong IPAM ẩn: nguồn IPAM chưa khai cột serial nên không đối chiếu được theo serial.")
    if truncated:
        notes.append("Chuỗi liên kết quá lớn, chưa đủ dữ liệu để xác định hệ thống & owner.")
    errors = sorted({i["familyLabel"] for i in status if i["state"] in ("error", "stale", "never")})
    notes += [f"Số của nguồn {x} có thể cũ hoặc chưa đồng bộ lần nào." for x in errors]
    s01_on = engine.config(db)["S01"]["on"]
    unreg = _unregistered(db, all_keys, spend_ok) if s01_on else []
    if not s01_on:
        notes.append("Quy tắc đối soát S01 đang tắt nên không liệt kê thiết bị đang chạy chưa có trong danh mục.")
    verdict = f"{complete}/{len(rows)} dòng thiết bị đủ liên kết" + (" (chưa xét hệ thống & owner)" if truncated else "")
    return {"verdict": verdict, "total": len(rows), "complete": complete, "topMissing": [{"key": c["key"], "label": c["label"], "missing": c["applicable"] - c["yes"]} for c in top],
            "coverage": coverage_out, "columns": columns, "rows": out_rows, "unregistered": unreg, "s01Enabled": s01_on, "sourceErrors": errors,
            "notes": notes, "truncated": truncated, "today": today.isoformat()}


def _unregistered(db: Session, ledger_keys: Set[str], spend_ok: bool) -> List[Dict[str, Any]]:
    """Open S01 findings (running, not in the ledger) minus serials the ledger already has (the finding lags a round)."""
    found = [f for f in visible(db.query(XcheckFinding), spend_ok).filter(XcheckFinding.rule == "S01", XcheckFinding.state == "open")
             .order_by(XcheckFinding.code) if f.subject not in ledger_keys]
    ref: Dict[str, Any] = {}
    rows = _in(db, (SerialIndex,), SerialIndex.serial_key, [f.subject for f in found], SerialIndex.ref_type.in_(list(RUNNING)))
    for r in sorted(rows, key=lambda x: (x.serial_key, x.ref_type, x.id)):      # stable pick when a serial has several running rows
        ref.setdefault(r.serial_key, r)
    out = []
    for f in found:
        r = ref.get(f.subject)
        ctl = r is not None and r.ref_type == "storage_controller"
        out.append({"code": f.code, "serial": f.subject, "model": r.model if r else None, "name": r.label if r else None,
                    "refType": r.ref_type if r else None,
                    "hint": "Thêm làm thành phần của mảng" if ctl else "Thêm vào danh mục thiết bị"})
    return out
