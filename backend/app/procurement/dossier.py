"""Hồ sơ mua sắm năm sau: one source of numbers for the page / PDF / Excel BOM / .docx, built from the lines of a Kế hoạch năm sau.

Year mapping (Q2): the plan of fiscal year Y reads `itsm_year_plan.year == Y` — the same key `itsm/annual.plan_suggestions` uses
(`sourceId` = the year). `fiscal_start_month` only moves the dates of the lines (fiscal_range), never the year label, so with
`fiscal_start_month = 4` FY 2027 (01/04/2027 - 31/03/2028) still reads the year plan 2027.

Money is never recomputed here: totals come from `budget_plan.summary`, line amounts are the lines' own. Prices are suggestions only
(`price_for`, standard config, paid warranty Opex); nothing is written until `use-price` (router) copies one into a draft line.
Capacity numbers come from the frozen `ItsmYearPlan.pushed`, so a plan approved earlier keeps its own story: when a later push
disagrees with the line, the dossier warns instead of silently showing the new numbers.
"""
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import dc_assets
from ..config import get_settings
from ..hardware import warranty
from ..itsm import standard_config as sc
from ..itsm.models import ItsmYearPlan
from ..lifecycle import rules as lc_rules, service as lifecycle
from ..shared.money import exponent
from ..solution import service as quotes
from ..solution.models import VendorQuote, VendorQuoteConfig, VendorQuoteLine
from ..spend import budget_plan as bp, fiscal, prices, settings as spend_settings
from ..spend.models import BudgetPlan, BudgetPlanLine, OpexAsset, OpexItem
from ..timeutil import to_iso_utc

QUOTE_NEEDED = "Cần báo giá"
GROUPS = (("capacity", "Mở rộng host ảo hoá", ("capacity",)),
          ("replace", "Thay thế / dùng tiếp thiết bị cũ", ("replace", "extend")),
          ("warranty", "Gia hạn bảo hành", ("warranty",)),
          ("lifecycle", "Nâng cấp phiên bản hết hỗ trợ", ("lifecycle",)),
          ("license", "License cho host mới", ("license",)),
          ("other", "Hạng mục khác", ("new", "capex")))
_NODES = re.compile(r"^(\d+)\s*host")


def _vn(v: Any, d: int = 0) -> str:
    from ..pdf_kit import vn
    return vn(v, d)


def _vnd(d: Decimal) -> int:
    return int(d.quantize(Decimal(1), ROUND_HALF_UP))


# ---------------------------------------------------------------- prices
def _price_out(amount: int, unit: Optional[int], n: int, source: str, note: str, complete: bool = True, **extra: Any) -> Dict[str, Any]:
    return {"amountNet": amount, "unitVnd": unit, "n": n, "source": source, "noteText": note, "complete": complete, **extra}


def _quote_price(db: Session, model: str, n: int, memo: Dict[str, Any], today: Optional[dt.date]) -> Optional[Dict[str, Any]]:
    # shortcut: one price_for query per distinct model (memoised), fine for tens of models; batch if lists grow
    if model not in memo:
        memo[model] = prices.price_for(db, model, today=today)
    p = memo[model]
    if not p:
        return None
    s = p["sources"][0]
    return _price_out(p["latestVnd"] * n, p["latestVnd"], n, f"Báo giá {s['quoteCode']} {s['date']}, {s['vendor']}",
                      f"Giá theo {s['quoteCode']} {s['date']}, {s['vendor']}", medianVnd=p["medianVnd"], samples=p["n"],
                      reference=p["reference"])


def _paid_warranty(db: Session, serials: List[str]) -> Dict[str, Dict[str, Any]]:
    """serial key -> per-device price of the newest warranty Opex that listed it (Opex net ÷ devices on it). Three queries."""
    keys = {dc_assets.serial_key(s) for s in serials if s}
    best: Dict[str, Dict[str, Any]] = {}
    for k, items in dc_assets.opex_links(db, keys).items():
        live = [o for o in items if o["grp"] == "hw_warranty" and o["status"] != "stopped"]
        if live:
            best[k] = max(live, key=lambda o: o["end"])
    ids = {o["id"] for o in best.values()}
    if not ids:
        return {}
    net = dict(db.query(OpexItem.id, OpexItem.amount_net).filter(OpexItem.id.in_(ids)))
    cnt = dict(db.query(OpexAsset.opex_id, func.count(OpexAsset.id)).filter(OpexAsset.opex_id.in_(ids)).group_by(OpexAsset.opex_id))
    return {k: {"unitVnd": _vnd(Decimal(net[o["id"]]) / max(cnt.get(o["id"], 1), 1)), "code": o["code"]} for k, o in best.items()}


def _warranty_price(serials: List[str], paid: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    got = [paid.get(dc_assets.serial_key(s)) for s in serials]
    hit = [g for g in got if g]
    if not hit:
        return None
    codes = ", ".join(sorted({g["code"] for g in hit}))
    return _price_out(sum(g["unitVnd"] for g in hit), None, len(serials), f"Opex bảo hành đã trả {codes}",
                      f"Giá theo Opex bảo hành {codes} đã trả cho cùng thiết bị", complete=len(hit) == len(got), priced=len(hit))


# ---------------------------------------------------------------- capacity
def _bom(db: Session, std: Dict[str, Any], hosts: int) -> Optional[Dict[str, Any]]:
    """Lines of the standard configuration × hosts. Host price = every line except license / subscription (same split and
    rounding as standard_config.standard_profile), so hostTotalVnd == unitPrice × hosts."""
    c = db.get(VendorQuoteConfig, std["id"])
    q = db.get(VendorQuote, c.quote_id) if c else None
    if not c or not q:
        return None
    rate = Decimal(str(std["fxRate"])) if q.currency == "USD" and std.get("fxRate") else Decimal(1)
    scale = Decimal(c.qty) * Decimal(10) ** exponent(q.currency)
    rows, host, lic = [], Decimal(0), Decimal(0)
    for ln in db.query(VendorQuoteLine).filter_by(config_id=c.id).order_by(VendorQuoteLine.seq):
        per = Decimal((ln.total_minor or 0) * quotes._mult(c)) / scale          # major units of ONE machine, quote currency
        in_host = ln.cost_class not in sc.NOT_HOST_PRICE
        host, lic = (host + per, lic) if in_host else (host, lic + per)
        rows.append({"pn": ln.pn or "", "desc": ln.description, "costClass": ln.cost_class, "inHostPrice": in_host,
                     "qty": float(ln.qty) if ln.qty is not None else None, "perHost": float(per), "total": float(per * hosts),
                     "perHostVnd": _vnd(per * rate), "totalVnd": _vnd(per * rate * hosts)})
    per_host_vnd = _vnd(host * rate)
    return {"configId": c.id, "title": c.title, "quoteCode": q.quote_no or f"#{q.id}", "currency": q.currency,
            "fxRate": float(rate) if q.currency == "USD" else None, "fxDate": std.get("fxDate"), "hosts": hosts, "lines": rows,
            "hostPerUnit": float(host), "licensePerUnit": float(lic), "hostPerUnitVnd": per_host_vnd,
            "hostTotalVnd": per_host_vnd * hosts, "licenseTotalVnd": _vnd(lic * rate) * hosts}


def _capacity(db: Session, line: BudgetPlanLine, snap: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    why, warns, bom, price = [line.detail] if line.detail else [], [], None, None
    m = _NODES.match(line.source_code or "")
    hosts = int(m.group(1)) if m else None
    if not snap:
        warns.append("Không có kết quả Nhu cầu hạ tầng → Kế hoạch năm sau cho năm này — đẩy lại sang kế hoạch ngân sách.")
        return {"why": why, "bom": None, "price": None, "warnings": warns}
    if hosts is not None and snap.get("nodes") != hosts:
        warns.append(f"Lần đẩy gần nhất từ Nhu cầu hạ tầng có {snap.get('nodes')} host, dòng kế hoạch ghi {hosts} host "
                     f"— số liệu cụm / BOM bên dưới theo dòng kế hoạch, hãy làm mới dòng hoặc đẩy lại.")
    else:
        pct = snap.get("clusterPct") or {}
        for name, n in (snap.get("clusters") or {}).items():
            p = pct.get(name)
            if p:
                why.append(f"{name}: CPU {_vn(p['cpuPct'], 1)} % → {_vn(p['cpuPctAfter'], 1)} %, RAM {_vn(p['ramPct'], 1)} % → "
                           f"{_vn(p['ramPctAfter'], 1)} %, thêm {n} host.")
    std = snap.get("standardConfig")
    if not std or not hosts:
        warns.append("Chưa chọn cấu hình chuẩn ở Nhu cầu hạ tầng — chưa có BOM.")
        return {"why": why, "bom": None, "price": None, "warnings": warns}
    st = sc.status(db, std)
    if st["state"] == "missing":
        warns.append(f"Cấu hình chuẩn không còn dùng được: {st['message']}")
    elif st["state"] == "changed":
        warns.append(f"Báo giá nguồn của cấu hình chuẩn đã đổi (đơn giá nay {_vn(st['unitPriceNow'])} đ, kế hoạch dùng {_vn(std['unitPrice'])} đ).")
    bom = _bom(db, std, hosts)
    if bom and bom["hostTotalVnd"] != line.amount_net:
        warns.append(f"BOM × tỷ giá = {_vn(bom['hostTotalVnd'])} đ ≠ số tiền dòng {_vn(line.amount_net)} đ (dòng sửa tay hoặc báo giá nguồn đổi).")
    if bom:
        price = _price_out(bom["hostTotalVnd"], bom["hostPerUnitVnd"], hosts, f"Cấu hình chuẩn {bom['title']} (báo giá {bom['quoteCode']})",
                           f"Giá theo cấu hình chuẩn {bom['title']}, báo giá {bom['quoteCode']}"
                           + (f", tỷ giá {_vn(bom['fxRate'])}" if bom["fxRate"] else ""))
    return {"why": why, "bom": bom, "price": price, "warnings": warns}


# ---------------------------------------------------------------- replace / extend
def _devices(assets: List[Any], l: BudgetPlanLine, ys: dt.date, ye: dt.date, limit: int) -> List[Any]:
    """Devices of a replace / extend line (same grouping as dc_assets.plan_suggestions; `assets` loaded once)."""
    a0 = next((a for a in assets if a.id == l.source_id), None)
    if a0 is None:
        return []
    key = (a0.category, (a0.business_function or "").strip())
    out = []
    for a in assets:
        if (a.category, (a.business_function or "").strip()) != key or bp.add_months(a.acquired_on, limit) > ye:
            continue
        kept = dc_assets.extended_until(a, ys)
        kept_all_year = kept is not None and kept >= ye
        if (l.source == "extend" and a.decision == "extend" and kept_all_year) or (l.source == "replace" and not kept_all_year):
            out.append(a)
    return out


def _device_rows(devs: List[Any], ys: dt.date) -> List[Dict[str, Any]]:
    return [{"serial": a.serial, "deviceId": a.device_id, "model": " ".join(x for x in (a.brand, a.model) if x) or None,
             "acquiredOn": a.acquired_on.isoformat(), "age": dc_assets.age_text(dc_assets.months_between(a.acquired_on, ys)),
             "qty": a.qty or 1} for a in devs]


# ---------------------------------------------------------------- lifecycle
def _lifecycle_why(db: Session, ye: dt.date) -> List[str]:
    eogs = lifecycle.eogs_rows(db)
    hits: Dict[tuple, List[str]] = defaultdict(list)
    for p in lifecycle.products(db):
        e = lc_rules.match_eogs(p, eogs)
        if e and e["eogs"] <= ye:
            hits[(p["product"], e["version"], e["eogs"])].append(p["name"])
    return [f"{lifecycle.PRODUCT_LABELS[prod]} {ver}: hết hỗ trợ {eogs_d.strftime('%d/%m/%Y')}, {len(names)} đối tượng "
            f"({', '.join(sorted(names)[:5])}{'…' if len(names) > 5 else ''})." for (prod, ver, eogs_d), names in sorted(hits.items(), key=lambda kv: kv[0][2])]


def _license(snap: Optional[Dict[str, Any]], line: BudgetPlanLine) -> Dict[str, Any]:
    why, warns, price = [], [], None
    lic = (snap or {}).get("license")
    if not lic:
        warns.append("Không có kết quả license trong lần đẩy từ Nhu cầu hạ tầng.")
        return {"why": [line.detail] if line.detail else [], "price": None, "warnings": warns}
    for label, cores, amount in (("VMware", lic.get("vmwareCores"), lic.get("vmwareAmount")),
                                 ("Windows Server Datacenter", lic.get("windowsCores"), lic.get("windowsAmount"))):
        if cores is None:
            continue
        why.append(f"{label}: {_vn(cores)} core × {_vn(amount // cores if cores else 0)} đ = {_vn(amount)} đ" if amount is not None
                   else f"{label}: {_vn(cores)} core (chưa nhập đơn giá)")
    if lic.get("amount") is not None:
        price = _price_out(int(lic["amount"]), None, int(lic.get("vmwareCores") or 0), "Đơn giá core trong tham số năm",
                           "Giá theo đơn giá core trong tham số Nhu cầu hạ tầng", complete=lic.get("vmwareAmount") is not None)
    return {"why": why, "price": price, "warnings": warns}


# ---------------------------------------------------------------- build
def build(db: Session, plan: BudgetPlan, today: Optional[dt.date] = None) -> Dict[str, Any]:
    cfg = spend_settings.load(db)
    ys, ye = fiscal.fiscal_range(plan.fiscal_year, cfg.fiscal_start_month)
    all_lines = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == plan.id).order_by(BudgetPlanLine.sort_order, BudgetPlanLine.id).all()
    summary = bp.summary(db, plan, all_lines, cfg)
    lines = [l for l in all_lines if l.included]
    draft = plan.status == "draft"
    yp = db.query(ItsmYearPlan).filter(ItsmYearPlan.year == plan.fiscal_year).first()
    snap = json.loads(yp.pushed) if yp and yp.pushed else None
    memo: Dict[str, Any] = {}
    by_src: Dict[str, List[BudgetPlanLine]] = defaultdict(list)
    for l in lines:
        by_src[l.source].append(l)

    assets: List[Any] = []
    if draft and (by_src["replace"] or by_src["extend"]):
        assets = db.query(dc_assets.DcAsset).filter(dc_assets.DcAsset.removed.is_(False), dc_assets.DcAsset.acquired_on.isnot(None)).all()
    limit = get_settings().asset_age_limit_months
    devs = {l.id: _devices(assets, l, ys, ye, limit) for l in by_src["replace"] + by_src["extend"]}
    frozen = {l.id: [a["serial"] for a in bp._line_assets(db, l, ys, ye) if a.get("serial")] for l in by_src["warranty"] + by_src["extend"]}
    wserials = sorted({s for l in by_src["warranty"] + by_src["extend"] for s in (frozen[l.id] or [a.serial for a in devs.get(l.id, []) if a.serial])})
    paid = _paid_warranty(db, wserials) if wserials else {}
    dell = warranty.dell_coverage(db, wserials) if wserials else {}
    models = {t: d.model for t, d in warranty.servers(db).items()} if by_src["warranty"] else {}

    per_line: Dict[int, Dict[str, Any]] = {}
    extra: Dict[str, Dict[str, Any]] = {}
    for l in by_src["capacity"]:
        r = _capacity(db, l, snap)
        per_line[l.id], extra["capacity"] = {"price": r["price"], "why": r["why"], "warnings": r["warnings"]}, {"bom": r["bom"]}
    for l in by_src["license"]:
        per_line[l.id] = _license(snap, l)
    for l in by_src["replace"]:
        d = devs[l.id]
        n = sum(a.qty or 1 for a in d)
        top: Counter = Counter()
        for a in d:
            if a.model:
                top[a.model] += a.qty or 1
        price = _quote_price(db, top.most_common(1)[0][0], n, memo, today) if top else None
        why = ([l.detail] if l.detail else []) + ([f"{n} thiết bị, model chủ đạo {top.most_common(1)[0][0]}."] if top else [])
        per_line[l.id] = {"price": price, "why": why, "warnings": [], "devices": _device_rows(d, ys)}
    for l in by_src["extend"]:
        sers = frozen[l.id] or [a.serial for a in devs[l.id] if a.serial]
        per_line[l.id] = {"price": _warranty_price(sers, paid), "why": [l.detail] if l.detail else [], "warnings": [],
                          "devices": _device_rows(devs[l.id], ys) if devs[l.id] else [{"serial": s} for s in sers]}
    for l in by_src["warranty"]:
        sers = frozen[l.id]
        devices = [{"serial": s, "model": models.get(s), "endDate": dell[s]["end"].isoformat() if s in dell else None,
                    "paidUnitVnd": (paid.get(dc_assets.serial_key(s)) or {}).get("unitVnd")} for s in sers]
        why = ([l.detail] if l.detail else []) + [f"{len(sers)} máy chủ hết bảo hành Dell trước cuối năm tài chính."]
        per_line[l.id] = {"price": _warranty_price(sers, paid), "why": why, "warnings": [], "devices": devices}
    for l in by_src["lifecycle"]:
        per_line[l.id] = {"price": None, "why": (_lifecycle_why(db, ye) if draft else []) or ([l.detail] if l.detail else []), "warnings": []}
    for l in by_src["new"] + by_src["capex"]:
        per_line[l.id] = {"price": None, "why": [x for x in (l.detail, l.note) if x], "warnings": []}

    items = []
    for key, title, sources in GROUPS:
        ls = [l for l in lines if l.source in sources]
        if not ls:
            continue
        out_lines, why, warns = [], [], []
        for l in ls:
            r = per_line[l.id]
            why += r["why"]
            warns += r["warnings"]
            if l.stale:
                warns.append(f"Dòng “{l.title}” không còn được nguồn dữ liệu gợi ý.")
            if not l.amount_net:
                warns.append(f"Dòng “{l.title}” chưa có dự toán.")
            out_lines.append({"id": l.id, "title": l.title, "source": l.source, "sourceCode": l.source_code, "amountNet": l.amount_net,
                              "amountGross": l.amount_gross, "priority": l.priority, "amountMode": l.amount_mode, "stale": l.stale,
                              "note": l.note, "price": r["price"], "priceNote": None if r["price"] and r["price"]["complete"] else QUOTE_NEEDED,
                              "devices": r.get("devices")})
        ps = [x["price"] for x in out_lines]
        full = all(p and p["complete"] for p in ps)
        price = {"amountNet": sum(p["amountNet"] for p in ps), "source": "; ".join(sorted({p["source"] for p in ps}))} if full else None
        items.append({"key": key, "title": title, "lines": out_lines, "amountNet": sum(l.amount_net for l in ls),
                      "amountGross": sum(l.amount_gross for l in ls), "why": why, "price": price,
                      "priceNote": None if full else QUOTE_NEEDED, "bom": extra.get(key, {}).get("bom"), "warnings": warns})
    return {"plan": {"code": bp.plan_label(plan), "status": plan.status, "statusLabel": bp.STATUS_LABELS[plan.status],
                     "fiscalYear": plan.fiscal_year, "generatedAt": to_iso_utc(dt.datetime.utcnow())},
            "totals": {k: summary[k] for k in ("total", "count", "byKind", "bySource", "byPriority", "cap", "overCap")},
            "items": items}
