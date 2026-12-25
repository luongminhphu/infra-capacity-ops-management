"""Budget execution: what the contracts of an Opex item / Capex project scheduled and paid against its budget.

One source of numbers for the Opex and Capex details, the contracts list and the budget overview.
- budget    = Opex amount_gross, or Σ amount_gross of the Capex project's items (after VAT);
- scheduled = Σ amount of every instalment of every contract of the line (the payment schedule, after VAT);
- paid      = Σ paid_amount (else amount) of the instalments marked paid.
Contracts carry no value of their own, so "scheduled" is the payment schedule, not a signed price."""
import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, Iterable, Optional, Tuple

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..shared.money import split as split_money
from . import fiscal
from .contracts import STATUS_LABELS
from .models import CapexItem, CapexProject, Contract, ContractPayment, OpexItem

PAID = func.coalesce(ContractPayment.paid_amount, ContractPayment.amount)
_COLS = {"opex": Contract.opex_id, "capex": Contract.capex_project_id}


def level(budget: int, scheduled: int, paid: int, contracts: int, no_schedule: int) -> Tuple[str, Optional[str]]:
    """(level, note) of one line or a total; levels as shared/levels.py plus "na" (nothing to judge yet)."""
    if paid > budget:
        return "bad", "Đã trả vượt ngân sách"
    if scheduled > budget:
        return "warn", "Lịch thanh toán vượt ngân sách"
    if contracts == 0:
        return "na", "Chưa có hợp đồng"
    if budget == 0:
        return "na", "Chưa có ngân sách"
    if contracts == no_schedule and paid == 0:
        return "na", "Chưa khai đợt thanh toán"
    return "ok", None


def budgets(db: Session, opex_ids: Iterable[int] = (), capex_ids: Iterable[int] = ()) -> Dict[Tuple[str, int], int]:
    opex_ids, capex_ids = set(opex_ids), set(capex_ids)
    out: Dict[Tuple[str, int], int] = {("capex", i): 0 for i in capex_ids}
    if opex_ids:
        out.update((("opex", i), int(v or 0)) for i, v in db.query(OpexItem.id, OpexItem.amount_gross).filter(OpexItem.id.in_(opex_ids)))
    if capex_ids:
        out.update((("capex", i), int(v or 0)) for i, v in db.query(CapexItem.project_id, func.sum(CapexItem.amount_gross))
                   .filter(CapexItem.project_id.in_(capex_ids)).group_by(CapexItem.project_id))
    return out


def paid_by(db: Session, kind: str, ids: Iterable[int]) -> Dict[int, int]:
    """{line id: paid} — only lines with at least one paid instalment."""
    ids, col = set(ids), _COLS[kind]
    if not ids:
        return {}
    return {i: int(v) for i, v in db.query(col, func.sum(PAID)).join(ContractPayment, ContractPayment.contract_id == Contract.id)
            .filter(col.in_(ids), ContractPayment.status == "paid").group_by(col)}


def by_contract(db: Session, contract_ids: Iterable[int]) -> Dict[int, Dict[str, int]]:
    ids = set(contract_ids)
    out = {i: {"scheduled": 0, "paid": 0, "payments": 0} for i in ids}
    if ids:
        for cid, sched, paid, n in (db.query(ContractPayment.contract_id, func.sum(ContractPayment.amount),
                                             func.sum(case((ContractPayment.status == "paid", PAID), else_=0)), func.count(ContractPayment.id))
                                    .filter(ContractPayment.contract_id.in_(ids)).group_by(ContractPayment.contract_id)):
            out[cid] = {"scheduled": int(sched or 0), "paid": int(paid or 0), "payments": int(n)}
    return out


def contract_rows(db: Session, rows: Iterable[Contract]) -> list:
    """Contracts of one budget line for its detail: code, title, status and their own schedule / paid."""
    rows = list(rows)
    money = by_contract(db, [c.id for c in rows])
    return [{"code": c.code, "title": c.title, "status": c.status, "statusLabel": STATUS_LABELS[c.status],
             "scheduled": money[c.id]["scheduled"], "paid": money[c.id]["paid"], "payments": money[c.id]["payments"]} for c in rows]


def _entry(budget: int) -> Dict[str, Any]:
    return {"budget": budget, "scheduled": 0, "paid": 0, "contracts": 0, "signed": 0, "noSchedule": 0}


def _judge(e: Dict[str, Any]) -> Dict[str, Any]:
    e["level"], e["note"] = level(e["budget"], e["scheduled"], e["paid"], e["contracts"], e["noSchedule"])
    return e


def by_line(db: Session, opex_ids: Iterable[int] = (), capex_ids: Iterable[int] = ()) -> Dict[Tuple[str, int], Dict[str, Any]]:
    """{(kind, id): {budget, scheduled, paid, contracts, signed, noSchedule, level, note}}; a fixed number of queries."""
    opex_ids, capex_ids = set(opex_ids), set(capex_ids)
    out = {k: _entry(v) for k, v in budgets(db, opex_ids, capex_ids).items()}
    if opex_ids or capex_ids:
        rows = db.query(Contract.id, Contract.opex_id, Contract.capex_project_id, Contract.status).filter(
            Contract.opex_id.in_(opex_ids or {0}) | Contract.capex_project_id.in_(capex_ids or {0})).all()
        money = by_contract(db, [r.id for r in rows])
        for r in rows:
            e = out.get(("opex", r.opex_id) if r.opex_id else ("capex", r.capex_project_id))
            if e is None:
                continue
            m = money[r.id]
            e["scheduled"] += m["scheduled"]
            e["paid"] += m["paid"]
            e["contracts"] += 1
            e["signed"] += r.status == "signed"
            e["noSchedule"] += m["payments"] == 0
    return {k: _judge(e) for k, e in out.items()}


def cashflow(db: Session, ids: Dict[Tuple[str, int], str], t: Dict[str, Any], years: Iterable[int], start_month: int,
             today: Optional[dt.date] = None) -> Dict[str, Any]:
    """Instalments of the same lines as `for_report` (`t` = their `totals`), by month (quarter past 24 months): paid (paid_at,
    paid amount) and still to pay (due_date, instalment amount) split by whether the contract is signed (Contract.status ==
    "signed", as `by_line`). The axis runs without gaps from the first to the last fiscal year of the filter. Outside it:
    "before" / "after"; no date: "none". `current` = the column holding today."""
    years = sorted(set(years))
    months = fiscal.month_span(fiscal.fiscal_range(years[0], start_month)[0], fiscal.fiscal_range(years[-1], start_month)[1])
    quarterly = len(months) > 24
    cols = {}
    for d in months:
        key, label, _ = fiscal.period_label(d, start_month, quarterly)
        cols.setdefault(key, {"key": key, "label": label})
    order = [{"key": "before", "label": "Trước"}, *cols.values(), {"key": "after", "label": "Sau"}, {"key": "none", "label": "Chưa có hạn"}]
    out = {c["key"]: {**c, "paid": 0, "dueSigned": 0, "dueUnsigned": 0} for c in order}

    def column(d: dt.date) -> str:
        key = fiscal.period_label(d, start_month, quarterly)[0]
        return key if key in cols else "before" if d < months[0] else "after"

    opex = {i for k, i in ids if k == "opex"}
    capex = {i for k, i in ids if k == "capex"}
    if opex or capex:
        q = (db.query(ContractPayment.status, ContractPayment.due_date, ContractPayment.paid_at, ContractPayment.amount, PAID, Contract.status)
             .join(Contract, Contract.id == ContractPayment.contract_id)
             .filter(Contract.opex_id.in_(opex or {0}) | Contract.capex_project_id.in_(capex or {0})))
        for pstatus, due, paid_at, amount, paid, cstatus in q:
            d = paid_at if pstatus == "paid" else due
            c = out["none" if d is None else column(d)]
            if pstatus == "paid":
                c["paid"] += int(paid)
            else:
                c["dueSigned" if cstatus == "signed" else "dueUnsigned"] += int(amount)
    return {"granularity": "quarter" if quarterly else "month", "columns": [out[c["key"]] for c in order], "current": column(today or fiscal.today_vn()),
            "coverage": {"itemsWithSchedule": t["withSchedule"], "items": t["items"],
                         "scheduled": t["scheduled"], "budget": t["budget"],
                         "pct": round(t["scheduled"] * 100.0 / t["budget"], 1) if t["budget"] else None}}


def for_report(db: Session, rows: Iterable[Dict[str, Any]], fiscal_years: Iterable[int] = (), start_month: int = 1,
               item_scope: bool = True, with_cashflow: bool = True, today: Optional[dt.date] = None) -> Dict[str, Any]:
    """Execution of the Opex items / Capex projects present in the budget overview rows ({kind, code, fiscalYear}).
    Against their FULL budget (contracts are per item / project, not per filtered Capex item line); a project with
    several rows counts once. An Opex item split over fiscal years (row `split`, `yearShares`) spreads its scheduled / paid
    over its years by the share of each (`byYear` keeps the years present in the rows). `item_scope` False = the filter narrows by category / vendor / amount, so paid / scheduled
    (whole items) no longer match the filtered budget: consumers must not show them per year. `with_cashflow` False skips
    the instalment series (PDF / Excel do not print it)."""
    shown: Dict[Tuple[str, str], Dict[int, int]] = defaultdict(lambda: defaultdict(int))  # (kind, code) -> {fiscal year in the rows: budget}
    full: Dict[Tuple[str, str], Dict[int, int]] = {}       # ... -> {every fiscal year of a split Opex item: gross share}
    for r in rows:
        k = (r["kind"], r["code"])
        shown[k][r["fiscalYear"]] += r["amountGross"]
        if r.get("split"):
            full[k] = r["yearShares"]
    codes = {k: {c for kind, c in shown if kind == k} for k in ("opex", "capex")}
    ids: Dict[Tuple[str, int], str] = {}
    if codes["opex"]:
        ids.update((("opex", i), c) for i, c in db.query(OpexItem.id, OpexItem.code).filter(OpexItem.code.in_(codes["opex"])))
    if codes["capex"]:
        ids.update((("capex", i), c) for i, c in db.query(CapexProject.id, CapexProject.code).filter(CapexProject.code.in_(codes["capex"])))
    lines = by_line(db, [i for k, i in ids if k == "opex"], [i for k, i in ids if k == "capex"])
    by_year: Dict[int, list] = {}
    for key, e in lines.items():
        k = (key[0], ids[key])
        if k in full:       # scheduled / paid follow the share of each year of the item; keep the years of the rows
            order = sorted(full[k])
            w = [Decimal(full[k][y]) for y in order]
            part = dict(zip(order, zip(split_money(e["scheduled"], w), split_money(e["paid"], w))))
            for y, budget in shown[k].items():
                by_year.setdefault(y, []).append({**e, "budget": budget, "scheduled": part[y][0], "paid": part[y][1]})
        else:
            by_year.setdefault(next(iter(shown[k])), []).append(e)
    t = totals(lines.values())
    out = {"totals": t, "itemScope": item_scope,
           "scheduleOverLines": [{"kind": key[0], "code": ids[key], "over": e["scheduled"] - e["budget"]}
                                 for key, e in lines.items() if e["scheduled"] > e["budget"]],
           "byYear": [{"fiscalYear": y, **{k: v for k, v in totals(es).items() if k in ("budget", "scheduled", "paid")}}
                      for y, es in sorted(by_year.items())]}
    if fiscal_years and with_cashflow:
        out["cashflow"] = cashflow(db, ids, t, fiscal_years, start_month, today)
    return out


def totals(entries: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Sums of several lines. The level is the worst LINE (one line paid over budget is not hidden by another's headroom)."""
    t = {**_entry(0), "over": 0, "scheduleOver": 0, "noContract": 0, "items": 0, "withSchedule": 0}
    for e in entries:
        for k in ("budget", "scheduled", "paid", "contracts", "signed", "noSchedule"):
            t[k] += e[k]
        t["noContract"] += e["contracts"] == 0
        t["items"] += 1
        t["withSchedule"] += e["scheduled"] > 0
        t["over"] += e["level"] == "bad"
        t["scheduleOver"] += e["level"] == "warn"
    if t["over"]:
        t["level"], t["note"] = "bad", f"{t['over']} khoản đã trả vượt ngân sách"
    elif t["scheduleOver"]:
        t["level"], t["note"] = "warn", f"{t['scheduleOver']} khoản có lịch thanh toán vượt ngân sách"
    else:
        _judge(t)
    return t
