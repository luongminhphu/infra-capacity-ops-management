"""Budget plan report: ONE function builds every number shown on the web dashboard, in the
PDF and in the Excel workbook (build_budget_report), so the three can never disagree.

Rows are unified across the two sources:
* Opex item  -> one row per fiscal year its service period falls in (spend/alloc.py);
* Capex item -> one row (fiscal year of its project; cost centre / status of the project).

Filters (all optional): fiscalYears, kind (opex|capex|all), categoryIds, vendorIds,
costCenterIds, opexStatuses, capexStatuses, expiryFrom/expiryTo (Opex end date; Capex rows are
left out when an expiry range is set), amountMin/amountMax (amount after VAT of the WHOLE item, `itemGross`).
"""
import datetime as dt
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from . import alloc, execution, fiscal, service
from .fiscal import fiscal_quarter
from .models import (
    CATEGORY_GROUPS, OPEX_STATUSES, CapexItem, CapexProject, OpexItem, SpendCategory, SpendCostCenter, SpendVendor,
)
from .settings import SpendSettings

CAPEX_STATUSES = ("draft", "approved", "in_progress", "closed")
DEFAULT_OPEX_STATUSES = ["planned", "active", "renewed"]          # "stopped" is not spent
DEFAULT_CAPEX_STATUSES = ["approved", "in_progress", "closed"]    # drafts are proposals, not budget
CAPEX_LABELS = {"draft": "Nháp", "approved": "Đã duyệt", "in_progress": "Đang triển khai", "closed": "Đã đóng"}
JSON_ROW_LIMIT = 500
EXPIRY_HORIZON_DAYS = 365
EXPIRY_QUARTER_MONTHS = 18          # expiry matrix: a longer window is grouped by fiscal quarter
EXPIRY_MAX_QUARTERS = 12            # ... and quarters past this many go to the "Sau" column
GROUP_LABELS = {"hw_warranty": "Bảo hành phần cứng", "license": "License", "dc_maintenance": "Bảo trì DC",
                "outsourced": "Thuê ngoài", "other": "Khác"}


class FilterError(ValueError):
    pass


def _ints(v: Any, label: str) -> List[int]:
    if v in (None, "", []):
        return []
    if not isinstance(v, list):
        v = [v]
    try:
        out = sorted({int(x) for x in v})
    except (TypeError, ValueError) as exc:
        raise FilterError(f"{label}: phải là danh sách số.") from exc
    if len(out) > 200:
        raise FilterError(f"{label}: tối đa 200 giá trị.")
    return out


def _date(v: Any, label: str) -> Optional[dt.date]:
    if v in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(v))
    except ValueError as exc:
        raise FilterError(f"{label} không hợp lệ (YYYY-MM-DD).") from exc


def _money(v: Any, label: str) -> Optional[int]:
    if v in (None, ""):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError) as exc:
        raise FilterError(f"{label} phải là số nguyên đồng.") from exc
    if n < 0:
        raise FilterError(f"{label} không được âm.")
    return n


def parse_filters(data: Optional[Dict[str, Any]], cfg: SpendSettings, today: dt.date) -> Dict[str, Any]:
    """Validated, normalised filters. Default: current and next fiscal year, spent statuses."""
    data = data or {}
    cur = fiscal.fiscal_year(today, cfg.fiscal_start_month)
    f = {
        "fiscalYears": _ints(data.get("fiscalYears"), "Năm tài chính") or [cur, cur + 1],
        "kind": data.get("kind") or "all",
        "categoryIds": _ints(data.get("categoryIds"), "Loại chi phí"),
        "vendorIds": _ints(data.get("vendorIds"), "Nhà cung cấp"),
        "costCenterIds": _ints(data.get("costCenterIds"), "Trung tâm chi phí"),
        "opexStatuses": list(data.get("opexStatuses") or DEFAULT_OPEX_STATUSES),
        "capexStatuses": list(data.get("capexStatuses") or DEFAULT_CAPEX_STATUSES),
        "expiryFrom": _date(data.get("expiryFrom"), "Hết hạn từ ngày"),
        "expiryTo": _date(data.get("expiryTo"), "Hết hạn đến ngày"),
        "amountMin": _money(data.get("amountMin"), "Số tiền từ"),
        "amountMax": _money(data.get("amountMax"), "Số tiền đến"),
    }
    if f["kind"] not in ("all", "opex", "capex"):
        raise FilterError("Loại báo cáo phải là all, opex hoặc capex.")
    if any(s not in OPEX_STATUSES for s in f["opexStatuses"]) or any(s not in CAPEX_STATUSES for s in f["capexStatuses"]):
        raise FilterError("Trạng thái lọc không hợp lệ.")
    if any(not 2000 <= y <= 2100 for y in f["fiscalYears"]) or len(f["fiscalYears"]) > 10 or \
            (f["fiscalYears"] and max(f["fiscalYears"]) - min(f["fiscalYears"]) >= 10):
        raise FilterError("Năm tài chính: tối đa 10 năm liền nhau, từ 2000 đến 2100.")
    if f["expiryFrom"] and f["expiryTo"] and f["expiryTo"] < f["expiryFrom"] or \
            any(d and not 2000 <= d.year <= 2100 for d in (f["expiryFrom"], f["expiryTo"])):
        raise FilterError("Khoảng ngày hết hạn không hợp lệ (từ năm 2000 đến 2100).")
    if f["amountMin"] is not None and f["amountMax"] is not None and f["amountMax"] < f["amountMin"]:
        raise FilterError("Khoảng số tiền không hợp lệ.")
    return f


def public_filters(f: Dict[str, Any]) -> Dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in f.items()}


# ---------------------------------------------------------------- rows
def _rows(db: Session, f: Dict[str, Any], lk: service.Lookups, fsm: int, today: dt.date) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    def keep(amount: int) -> bool:
        return ((f["amountMin"] is None or amount >= f["amountMin"]) and
                (f["amountMax"] is None or amount <= f["amountMax"]))

    def names(cat_id, ven_id, cc_id):
        cat, ven, cc = lk.categories.get(cat_id), lk.vendors.get(ven_id), lk.cost_centers.get(cc_id)
        return {"categoryId": cat_id, "category": cat.name if cat else "—", "categoryGroup": cat.grp if cat else "other",
                "vendorId": ven_id, "vendor": ven.name if ven else "—",
                "costCenterId": cc_id, "costCenter": f"{cc.code} — {cc.name}" if cc else "—"}

    if f["kind"] in ("all", "opex"):
        q = db.query(OpexItem)
        if f["categoryIds"]:
            q = q.filter(OpexItem.category_id.in_(f["categoryIds"]))
        if f["vendorIds"]:
            q = q.filter(OpexItem.vendor_id.in_(f["vendorIds"]))
        if f["costCenterIds"]:
            q = q.filter(OpexItem.cost_center_id.in_(f["costCenterIds"]))
        if f["expiryFrom"]:
            q = q.filter(OpexItem.end_date >= f["expiryFrom"])
        if f["expiryTo"]:
            q = q.filter(OpexItem.end_date <= f["expiryTo"])
        if f["fiscalYears"] is None:                        # any year, whole item (the expiring list)
            pairs = [(o, None) for o in q.filter(OpexItem.status.in_(f["opexStatuses"])).all()]
        else:                                               # one row per (item, fiscal year share), NS-3
            pairs = alloc.year_amounts(db, f["fiscalYears"], f["opexStatuses"], fsm, query=q)
        wanted = set(f["fiscalYears"] or ())
        cpx_ids = {o.capex_project_id for o, _ in pairs if o.capex_project_id}
        cpx_codes = dict(db.query(CapexProject.id, CapexProject.code).filter(CapexProject.id.in_(cpx_ids))) if cpx_ids else {}
        for o, sh in pairs:
            if not keep(o.amount_gross):
                continue
            parts = ({o.fiscal_year: (o.amount_net, o.amount_gross)} if sh is None
                     else {fy: v for fy, v in sh.items() if fy in wanted})
            for fy, (net, gross) in sorted(parts.items()):
                rows.append({"kind": "opex", "code": o.code, "title": o.title, "fiscalYear": fy,
                             **names(o.category_id, o.vendor_id, o.cost_center_id),
                             "startDate": o.start_date, "endDate": o.end_date, "status": o.status,
                             "statusLabel": service.status_label(o, today), "notStarted": service.not_started(o, today), "origin": o.origin,
                             "originLabel": service.ORIGIN_LABELS[o.origin], "capexCode": cpx_codes.get(o.capex_project_id),
                             "owner": o.owner_name, "amountNet": net, "amountGross": gross,
                             "itemGross": o.amount_gross, "split": sh is not None and len(sh) > 1,
                             "yearShares": {y: v[1] for y, v in sh.items()} if sh is not None else None})

    if f["kind"] in ("all", "capex") and not (f["expiryFrom"] or f["expiryTo"]):
        q = (db.query(CapexItem, CapexProject).join(CapexProject, CapexProject.id == CapexItem.project_id)
             .filter(CapexProject.fiscal_year.in_(f["fiscalYears"]), CapexProject.status.in_(f["capexStatuses"])))
        if f["categoryIds"]:
            q = q.filter(CapexItem.category_id.in_(f["categoryIds"]))
        if f["vendorIds"]:
            q = q.filter(CapexItem.vendor_id.in_(f["vendorIds"]))
        if f["costCenterIds"]:
            q = q.filter(CapexProject.cost_center_id.in_(f["costCenterIds"]))
        for it, p in q.all():
            if not keep(it.amount_gross):
                continue
            rows.append({"kind": "capex", "code": p.code, "title": f"{p.name} — {it.description}", "fiscalYear": p.fiscal_year,
                         **names(it.category_id, it.vendor_id, p.cost_center_id),
                         "startDate": it.start_date or p.go_live_date, "endDate": None, "status": p.status,
                         "statusLabel": CAPEX_LABELS[p.status], "origin": "capex", "originLabel": "Đầu tư",
                         "capexCode": p.code, "owner": p.owner_name or "", "amountNet": it.amount_net,
                         "amountGross": it.amount_gross, "itemGross": it.amount_gross, "split": False})
    rows.sort(key=lambda r: (r["fiscalYear"], r["kind"], r["category"], r["code"]))
    return rows


# ---------------------------------------------------------------- aggregates
def _compare(cur_y: Dict[str, Any], next_y: Dict[str, Any], in_filter: bool) -> Dict[str, Any]:
    """Next fiscal year against this one, Opex with Opex and Capex with Capex (no Capex comparison while next year has none).
    `deltaPct` (total) stays for the previous build; `deltaText` is the one wording for web / PDF / Excel."""
    d_opex = fiscal.pct_change(cur_y["opex"], next_y["opex"])
    d_capex = fiscal.pct_change(cur_y["capex"], next_y["capex"]) if next_y["capex"] > 0 else None
    capex = f"Capex {fiscal.vn_pct(d_capex)}" if next_y["capex"] > 0 else "chưa có Capex"
    return {"current": cur_y, "next": next_y, "deltaPct": fiscal.pct_change(cur_y["total"], next_y["total"]),
            "deltaOpexPct": d_opex, "deltaCapexPct": d_capex, "deltaText": f"Opex {fiscal.vn_pct(d_opex)} · {capex}",
            "inFilter": in_filter}


def _headline_compare(cmp_: Dict[str, Any]) -> str:
    cur_y, next_y = cmp_["current"], cmp_["next"]
    fy = cur_y["fiscalYear"]
    d_opex = f" ({fiscal.vn_pct(cmp_['deltaOpexPct'])} so với FY {fy})" if cmp_["deltaOpexPct"] is not None else ""
    d_capex = f" ({fiscal.vn_pct(cmp_['deltaCapexPct'])})" if cmp_["deltaCapexPct"] is not None else ""
    capex = (f"{service.money_vn(next_y['capex'])} Capex{d_capex}" if next_y["capex"] > 0
             else f"chưa có Capex (FY {fy}: {service.money_vn(cur_y['capex'])})")
    return f"Ngân sách FY {next_y['fiscalYear']}: {service.money_vn(next_y['opex'])} Opex{d_opex}; {capex}."


def _expiry_matrix(cells: Dict[Any, List[int]], lo: dt.date, hi: dt.date, start_month: int) -> Dict[str, Any]:
    """Category group x (overdue | month / quarter) from cells {(group, "overdue" | first day of month): [count, total]}."""
    months = fiscal.month_span(lo, hi)
    quarterly = len(months) > EXPIRY_QUARTER_MONTHS
    cols: Dict[str, Dict[str, Any]] = {"overdue": {"key": "overdue", "label": "Quá hạn", "quarterKey": None}}
    col_of: Dict[Any, str] = {"overdue": "overdue"}
    for m in months:
        key, label, qkey = fiscal.period_label(m, start_month, quarterly)
        if quarterly and key not in cols and len(cols) > EXPIRY_MAX_QUARTERS:
            key, label, qkey = "after", "Sau", None
        cols.setdefault(key, {"key": key, "label": label, "quarterKey": qkey})
        col_of[m] = key
    grid: Dict[str, Dict[str, List[int]]] = {}
    for (grp, k), (n, amount) in cells.items():
        c = grid.setdefault(grp, {}).setdefault(col_of.get(k, next(reversed(cols))), [0, 0])   # past 2100: last column
        c[0] += n
        c[1] += amount
    out_rows, tot = [], {k: [0, 0] for k in cols}
    for grp in (g for g in CATEGORY_GROUPS if g in grid):
        cs = [{"count": grid[grp].get(k, [0, 0])[0], "total": grid[grp].get(k, [0, 0])[1]} for k in cols]
        for k, c in zip(cols, cs):
            tot[k][0] += c["count"]
            tot[k][1] += c["total"]
        out_rows.append({"group": grp, "label": GROUP_LABELS[grp], "cells": cs,
                         "count": sum(c["count"] for c in cs), "total": sum(c["total"] for c in cs)})
    return {"granularity": "quarter" if quarterly else "month", "columns": list(cols.values()), "rows": out_rows,
            "totals": {"cells": [{"count": c[0], "total": c[1]} for c in tot.values()],
                       "count": sum(c[0] for c in tot.values()), "total": sum(c[1] for c in tot.values())}}


def build_budget_report(db: Session, filters: Dict[str, Any], cfg: SpendSettings,
                        today: Optional[dt.date] = None, cashflow: bool = True) -> Dict[str, Any]:
    """`cashflow` False (PDF / Excel) skips the monthly instalment series only the web chart reads."""
    today = today or fiscal.today_vn()
    lk = service.Lookups(db)
    rows = _rows(db, filters, lk, cfg.fiscal_start_month, today)
    cur = fiscal.fiscal_year(today, cfg.fiscal_start_month)

    by_year: Dict[int, Dict[str, int]] = {y: {"opex": 0, "capex": 0} for y in filters["fiscalYears"]}
    by_cat: Dict[str, Dict[str, Any]] = {}
    vendors: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        by_year.setdefault(r["fiscalYear"], {"opex": 0, "capex": 0})[r["kind"]] += r["amountGross"]
        c = by_cat.setdefault(r["category"], {"category": r["category"], "opex": 0, "capex": 0, "count": 0})
        c[r["kind"]] += r["amountGross"]
        c["count"] += 1
        if r["vendorId"] is not None:
            v = vendors.setdefault(r["vendor"], {"vendor": r["vendor"], "total": 0, "count": 0, "opex": 0, "capex": 0})
            v["total"] += r["amountGross"]
            v[r["kind"]] += r["amountGross"]
            v["count"] += 1

    total = sum(r["amountGross"] for r in rows)
    years = [{"fiscalYear": y, "opex": v["opex"], "capex": v["capex"], "total": v["opex"] + v["capex"]}
             for y, v in sorted(by_year.items())]
    cats = sorted(({**c, "total": c["opex"] + c["capex"]} for c in by_cat.values()), key=lambda c: -c["total"])
    for c in cats:
        c["sharePct"] = round(c["total"] * 100.0 / total, 1) if total else 0.0
    top = sorted(vendors.values(), key=lambda v: (-v["total"], v["vendor"]))[:10]
    for v in top:
        v["sharePct"] = round(v["total"] * 100.0 / total, 1) if total else 0.0
    top_total = sum(v["total"] for v in top)
    vendors_other = {"vendors": len(vendors) - len(top), "unassigned": sum(r["amountGross"] for r in rows if r["vendorId"] is None),
                     "total": total - top_total}
    top3 = round(sum(v["total"] for v in top[:3]) * 100.0 / total, 1) if total else 0.0

    year_of = {y["fiscalYear"]: y for y in years}
    zero = {"opex": 0, "capex": 0, "total": 0}
    cur_y, next_y = {**zero, **year_of.get(cur, {}), "fiscalYear": cur}, {**zero, **year_of.get(cur + 1, {}), "fiscalYear": cur + 1}
    compare = _compare(cur_y, next_y, cur in filters["fiscalYears"] and cur + 1 in filters["fiscalYears"])

    # Expiring Opex (still to decide: planned / active), grouped by fiscal quarter of the end date. Read for any fiscal year:
    # a yearly term that started last fiscal year still expires inside this one.
    horizon = today + dt.timedelta(days=EXPIRY_HORIZON_DAYS)
    window = {} if filters["expiryFrom"] or filters["expiryTo"] else {"expiryFrom": today - dt.timedelta(days=90), "expiryTo": horizon}
    undecided = [s for s in filters["opexStatuses"] if s in ("planned", "active")]
    exp_rows = (_rows(db, {**filters, **window, "kind": "opex", "fiscalYears": None, "opexStatuses": undecided}, lk, cfg.fiscal_start_month, today)
                if filters["kind"] in ("all", "opex") else [])
    quarters: Dict[str, Dict[str, Any]] = {}
    cells: Dict[Any, List[int]] = {}
    for r in exp_rows:
        if r["endDate"] is None:
            continue
        cell = cells.setdefault((r["categoryGroup"], "overdue" if r["endDate"] < today else r["endDate"].replace(day=1)), [0, 0])
        cell[0] += 1
        cell[1] += r["amountGross"]
        fq = fiscal_quarter(r["endDate"], cfg.fiscal_start_month)
        g = quarters.setdefault(fq["key"], {**fq, "count": 0, "total": 0, "items": []})
        g["count"] += 1
        g["total"] += r["amountGross"]
        g["items"].append({"code": r["code"], "title": r["title"], "vendor": r["vendor"], "status": r["status"], "endDate": r["endDate"].isoformat(),
                           "daysLeft": (r["endDate"] - today).days,
                           "tone": service.expiry_tone((r["endDate"] - today).days, cfg), "amountGross": r["amountGross"], "owner": r["owner"]})
    expiring = [quarters[k] for k in sorted(quarters)]
    ends = [k[1] for k in cells if k[1] != "overdue"]
    expiry_matrix = _expiry_matrix(cells, max(filters["expiryFrom"] or today, today),
                                   min(max([filters["expiryTo"] or horizon, *ends]), dt.date(2100, 12, 31)), cfg.fiscal_start_month)
    for g in expiring:
        g["items"].sort(key=lambda i: i["endDate"])

    from_capex = [r for r in rows if r["kind"] == "opex" and r["origin"] == "capex"]
    capex_by_year = defaultdict(int)
    for r in from_capex:
        capex_by_year[r["fiscalYear"]] += r["amountGross"]

    planned_next = [r for r in rows if r["kind"] == "opex" and r["status"] == "planned" and r["fiscalYear"] == cur + 1]
    n_planned = len({r["code"] for r in planned_next})
    soon = [i for g in expiring for i in g["items"] if 0 <= i["daysLeft"] <= max(cfg.reminder_days)]
    overdue = [i for g in expiring for i in g["items"] if i["daysLeft"] < 0]
    decisions = []
    if overdue:
        decisions.append({"cls": "crit", "title": f"{len(overdue)} khoản đã quá hạn nhưng chưa gia hạn / ngừng",
                          "decision": "Quyết định gia hạn hoặc ngừng ngay", "amount": sum(i["amountGross"] for i in overdue),
                          "timeframe": "Ngay"})
    if soon:
        n_draft = sum(1 for i in soon if i.get("status") == "planned")      # the Opex list counts active only
        split = f" ({len(soon) - n_draft} đang hiệu lực, {n_draft} dự kiến)" if n_draft else ""
        decisions.append({"cls": "bad", "title": f"{len(soon)} khoản{split} hết hạn trong {max(cfg.reminder_days)} ngày",
                          "decision": "Duyệt gia hạn (hoặc ngừng) trước ngày hết hạn", "amount": sum(i["amountGross"] for i in soon),
                          "timeframe": f"Trong {max(cfg.reminder_days)} ngày"})
    if planned_next:
        decisions.append({"cls": "warn", "title": f"{n_planned} khoản Opex dự kiến của FY {cur + 1}",
                          "decision": f"Duyệt đưa vào ngân sách FY {cur + 1}", "amount": sum(r["amountGross"] for r in planned_next),
                          "timeframe": f"Trước FY {cur + 1}"})

    opex_total = sum(r["amountGross"] for r in rows if r["kind"] == "opex")
    capex_total = total - opex_total
    if compare["inFilter"] and cur_y["total"] and not next_y["total"]:
        headline = (f"Chưa có Opex / Capex nào cho FY {cur + 1} — lập kế hoạch ở Ngân sách năm sau "
                    f"(FY {cur}: {service.money_vn(cur_y['total'])}).")
    elif compare["inFilter"] and cur_y["total"]:
        headline = _headline_compare(compare)
    else:
        headline = f"Tổng ngân sách theo bộ lọc: {service.money_vn(total)} ({len(rows)} dòng)."

    # paid / scheduled count whole items: a category / vendor / amount filter shrinks only the budget side (itemScope False)
    ex = execution.for_report(db, rows, filters["fiscalYears"], cfg.fiscal_start_month,
                              item_scope=not (filters["categoryIds"] or filters["vendorIds"]
                                              or filters["amountMin"] is not None or filters["amountMax"] is not None),
                              with_cashflow=cashflow, today=today)
    if ex["itemScope"]:       # one source per year for the page, the PDF and the Excel
        done = {e["fiscalYear"]: e for e in ex["byYear"]}
        for y in years:
            y["scheduled"], y["paid"] = (done.get(y["fiscalYear"]) or {}).get("scheduled", 0), (done.get(y["fiscalYear"]) or {}).get("paid", 0)
    return {
        "generatedFor": today.isoformat(), "currentFiscalYear": cur, "filters": public_filters(filters),
        "headline": headline,
        "totals": {"total": total, "opex": opex_total, "capex": capex_total, "net": sum(r["amountNet"] for r in rows),
                   "count": len(rows), "vendorCount": len(vendors)},
        "byYear": years, "byCategory": cats, "compare": compare, "expiringByQuarter": expiring,
        "expiryMatrix": expiry_matrix, "vendorsOther": vendors_other, "top3SharePct": top3,
        "fromCapex": {"total": sum(r["amountGross"] for r in from_capex), "count": len({r["code"] for r in from_capex}),
                      "byYear": [{"fiscalYear": y, "total": v} for y, v in sorted(capex_by_year.items())],
                      "items": [{k: r[k] for k in ("code", "title", "fiscalYear", "vendor", "capexCode", "status",
                                                   "statusLabel", "notStarted", "amountGross", "split")} for r in from_capex]},
        "topVendors": top, "decisions": decisions, "rows": rows,
        "execution": ex,
    }


def to_json(report: Dict[str, Any]) -> Dict[str, Any]:
    """API shape: dates as ISO strings, detail rows capped (Excel carries every row)."""
    rows = report["rows"]
    out = {k: v for k, v in report.items() if k != "rows"}
    out["rowsTotal"] = len(rows)
    out["rows"] = [{k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in r.items()} for r in rows[:JSON_ROW_LIMIT]]
    return out


def filter_summary(db: Session, f: Dict[str, Any]) -> str:
    """One line describing the filters, for report headers (values are escaped by the caller)."""
    parts = ["FY " + ", ".join(str(y) for y in f["fiscalYears"])]
    parts.append({"all": "Opex + Capex", "opex": "chỉ Opex", "capex": "chỉ Capex"}[f["kind"]])
    if f["categoryIds"]:
        parts.append("loại: " + ", ".join(c.name for c in db.query(SpendCategory).filter(SpendCategory.id.in_(f["categoryIds"]))))
    if f["vendorIds"]:
        parts.append("NCC: " + ", ".join(v.name for v in db.query(SpendVendor).filter(SpendVendor.id.in_(f["vendorIds"]))))
    if f["costCenterIds"]:
        parts.append("cost center: " + ", ".join(c.code for c in db.query(SpendCostCenter).filter(SpendCostCenter.id.in_(f["costCenterIds"]))))
    if f["expiryFrom"] or f["expiryTo"]:
        parts.append(f"hết hạn {service.date_vn(f['expiryFrom']) if f['expiryFrom'] else '…'} – "
                     f"{service.date_vn(f['expiryTo']) if f['expiryTo'] else '…'}")
    if f["amountMin"] is not None or f["amountMax"] is not None:
        parts.append(f"số tiền {service.money_vn(f['amountMin']) if f['amountMin'] is not None else '0'} – "
                     f"{service.money_vn(f['amountMax']) if f['amountMax'] is not None else '…'}")
    return " · ".join(parts)
