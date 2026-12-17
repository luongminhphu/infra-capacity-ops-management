"""Nhập file AOP của FAD (.xlsx, sheet "Ngân sách") vào kế hoạch ngân sách nháp (NS-4).

Every row with an L8 code becomes a plan line (source `fad`, keeps the code) or is written onto the ICO line(s) it matches:
`ico` splits the FAD net amount over the usable lines of the target (one Opex = committed + renewal lines) by base_net,
`fad` adds a line, `skip` ignores the row. Importing again replaces every `fad` line of the plan.
`parse` is pure; `preview` reads the database only; `commit` writes inside the caller's transaction."""
import datetime as dt
import difflib
import hashlib
import re
from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, Request

from ..models import User
from ..shared import xlsx_io
from ..shared.money import split
from ..shared.text import norm_text, to_int
from . import budget_plan as bp, fiscal, service
from .models import BudgetPlan, BudgetPlanLine, SpendCategory
from .settings import SpendSettings
from .vat import rate_on

UNITS = {1: "đồng", 10 ** 6: "triệu đồng", 10 ** 9: "tỷ đồng"}
ACTIONS = ("ico", "fad", "skip")
SHEET = "ngan sach"
MAX_ROWS = 2000
TITLE_MATCH = 0.8
TITLE_MATCH_BUDGET = 200_000          # shortcut: rows x lines above this skips the title-similarity step, raise it when a plan needs it
SCALE_RANGE = (Decimal("0.1"), Decimal(10))
_ROMAN = re.compile(r"^[IVXLC]+[.)]?$", re.I)
_SPLIT = re.compile(r"[,;]")


class AopError(HTTPException):
    """The file cannot be imported; the message is safe to show."""

    def __init__(self, msg: str):
        super().__init__(400, msg)


# ---------------------------------------------------------------- amounts
def _off_scale(fad: int, ico: int) -> bool:
    return bool(fad and ico and not SCALE_RANGE[0] <= Decimal(fad) / ico <= SCALE_RANGE[1])


# ---------------------------------------------------------------- parser (pure)
def _cell(row: List[Any], i: Optional[int]) -> Any:
    return row[i] if i is not None and i < len(row) else None


def _txt(v: Any) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip() if v is not None else ""


def _codes(text: str) -> List[str]:
    out: List[str] = []
    for c in _SPLIT.split(text or ""):
        c = c.strip()
        if c and c.upper() not in (x.upper() for x in out):
            out.append(c)
    return out


def _unit_of(rows: List[List[Any]]) -> Optional[int]:
    for row in rows:
        words = norm_text(" ".join(_txt(c) for c in row)).split()
        if "dvt" in words:
            for w, u in (("trieu", 10 ** 6), ("ty", 10 ** 9), ("ti", 10 ** 9), ("dong", 1)):
                if w in words:
                    return u
    return None


def _group_kind(name: str) -> Tuple[str, bool]:
    n = norm_text(name)
    if "depreciation" in n:
        return "opex", True
    return ("capex" if "investment" in n else "opex"), False


def _value(v: Any) -> Tuple[Optional[Decimal], Optional[str]]:
    """(number, None) | (None, None) for an empty cell | (None, text) for text in a number cell."""
    if v is None or (isinstance(v, str) and v.strip() in ("", "-", "–")):
        return None, None
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)):
        return None, _txt(v)[:40]
    return Decimal(str(v)), None


def parse(data: bytes, year: int) -> Dict[str, Any]:
    """Rows of the "Ngân sách" sheet for the column `Y<year>`. Raises AopError when the file has no usable structure."""
    try:
        sheets = xlsx_io.read_rows(data, max_sheets=20, max_rows=MAX_ROWS, max_cols=60, only=lambda t: norm_text(t) == SHEET)
    except xlsx_io.XlsxError as exc:
        raise AopError(str(exc)) from None
    rows = sheets[0][1] if sheets else None
    if rows is None:
        raise AopError("Không thấy sheet “Ngân sách” trong file.")
    head = next((i for i, r in enumerate(rows)
                 if any("l8 code" in norm_text(_txt(c)) for c in r) and any("categories" in norm_text(_txt(c)) for c in r)), None)
    if head is None:
        raise AopError("Không thấy dòng tiêu đề có “L8 Code” và “Categories”.")
    i_code = next(i for i, c in enumerate(rows[head]) if "l8 code" in norm_text(_txt(c)))
    i_title = next(i for i, c in enumerate(rows[head]) if "categories" in norm_text(_txt(c)))
    label = f"Y{year}"
    cols = {i for r in rows[max(0, head - 2):head + 3] for i, c in enumerate(r) if _txt(c).upper() == label}
    if len(cols) != 1:
        raise AopError(f"Không thấy cột {label} trong file." if not cols else f"Có {len(cols)} cột {label} trong file — chỉ giữ một.")
    i_val = cols.pop()
    i_owner = next((i for i, c in enumerate(rows[head]) if norm_text(_txt(c)) in ("phu trach", "owner")), None)

    groups: Dict[str, Dict[str, Any]] = {}
    out: List[Dict[str, Any]] = []
    errors: List[str] = []
    skipped = {"noCode": 0, "total": 0}
    group = ""
    for n, r in enumerate(rows[head + 1:], head + 2):
        if any(norm_text(_txt(c)) == "total" for c in r[:4]):
            skipped["total"] += 1
            continue
        codes = _codes(_txt(_cell(r, i_code)))
        if _ROMAN.match(_txt(_cell(r, 0))) and not codes:
            group = next((_txt(c) for c in r[1:] if _txt(c)), "")
            kind, skip = _group_kind(group)
            groups.setdefault(group, {"name": group, "kind": kind, "defaultSkip": skip})
            continue
        number, text = _value(_cell(r, i_val))
        title = _txt(_cell(r, i_title))
        if not codes:
            skipped["noCode"] += bool(title or number or text)
            continue
        if text is not None:
            errors.append(f"Dòng {n}: ô {label} là chữ “{text}”, cần số.")
            continue
        if number is not None and number < 0:
            errors.append(f"Dòng {n}: ô {label} là số âm.")
            continue
        if group not in groups:
            groups[group] = {"name": group, "kind": "opex", "defaultSkip": False}   # rows above the first group row
        out.append({"row": n, "group": group, "l8": codes, "l8Text": ", ".join(codes), "title": title or codes[0],
                    "value": number, "owner": _txt(_cell(r, i_owner)) or None})
    if not out:
        raise AopError("Không có dòng nào có mã L8 trong file.")
    if all(not r["value"] for r in out):
        raise AopError(f"Cột {label} trống hoặc bằng 0 ở mọi dòng — ô công thức chưa có giá trị đã tính: mở file bằng Excel rồi lưu lại.")
    unit = _unit_of(rows[:head + 3])
    return {"unit": unit, "groups": list(groups.values()), "rows": out, "errors": errors,
            "skipped": skipped}


# ---------------------------------------------------------------- matching FAD rows with the plan
def _usable(l: BudgetPlanLine) -> bool:
    """Can take FAD money: included, and either current or only flagged "base changed" (the FAD number is the new base)."""
    return bool(l.included and (not l.stale or bp.base_changed(l)))


def _gone(l: BudgetPlanLine) -> bool:
    """Included but its source is gone: still in the plan total, so FAD money must not land next to it."""
    return bool(l.included and l.stale and not bp.base_changed(l))


def _skey(source: str, source_id: int) -> Tuple[str, int]:
    """The thing a line comes from: committed + renewal lines of one Opex share a key (they are one cost split by period)."""
    return ("opex" if source in ("committed", "renewal") else source, source_id)


def _key(l: BudgetPlanLine) -> Tuple[str, int]:
    return _skey(l.source, l.source_id) if l.source_id is not None else ("line", l.id)


def _analyse(db, plan: BudgetPlan, parsed: Dict[str, Any], unit: Optional[int], cfg: SpendSettings) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Per FAD row: amount, suggested target lines + default action. ctx = what commit needs (ORM lines, groups, vat)."""
    ys = fiscal.fiscal_range(plan.fiscal_year, cfg.fiscal_start_month)[0]
    pct = rate_on(service.vat_calendar(db), ys, Decimal(10))     # VAT of a new fad line; ico lines use their own vat_pct
    all_lines = db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == plan.id).order_by(BudgetPlanLine.sort_order, BudgetPlanLine.id).all()
    lines = [l for l in all_lines if l.source != "fad"]
    targets: Dict[Tuple[str, int], List[BudgetPlanLine]] = defaultdict(list)
    by_code: Dict[str, List[BudgetPlanLine]] = defaultdict(list)
    for l in lines:
        targets[_key(l)].append(l)
        for c in _codes(l.l8_code or ""):
            by_code[c.upper()].append(l)
    prev: Dict[str, set] = defaultdict(set)         # L8 code -> source keys of last year's plan lines that carried it
    for code, src, sid in (db.query(BudgetPlanLine.l8_code, BudgetPlanLine.source, BudgetPlanLine.source_id)
                           .join(BudgetPlan, BudgetPlan.id == BudgetPlanLine.plan_id)
                           .filter(BudgetPlan.fiscal_year == plan.fiscal_year - 1, BudgetPlanLine.l8_code.isnot(None),
                                   BudgetPlanLine.source_id.isnot(None), BudgetPlanLine.source != "fad")):
        for c in _codes(code):
            prev[c.upper()].add(_skey(src, sid))
    cands = [(norm_text(l.title), l) for l in lines if _usable(l)]
    by_title = len(parsed["rows"]) * len(cands) <= TITLE_MATCH_BUDGET
    cats = db.query(SpendCategory).filter(SpendCategory.active.is_(True)).order_by(SpendCategory.sort_order).all()
    gcat = {norm_text(c.name): c.id for c in cats}
    skip_group = {g["name"]: g["defaultSkip"] for g in parsed["groups"]}

    def pick(keys) -> List[BudgetPlanLine]:
        got = sorted({k for k in keys if any(_usable(l) for l in targets.get(k, ()))},
                     key=lambda k: min((l.sort_order, l.id) for l in targets[k]))
        return [l for k in got for l in targets[k] if _usable(l)]

    seen = defaultdict(int)
    for r in parsed["rows"]:
        for c in r["l8"]:
            seen[c.upper()] += 1
    rows = []
    for r in parsed["rows"]:
        ck = [c.upper() for c in r["l8"] if seen[c.upper()] == 1]   # a code on several FAD rows says nothing about which row it is
        suggest, rule = pick(_key(l) for c in ck for l in by_code.get(c, ())), "l8"
        if not suggest:
            suggest, rule = pick(k for c in ck for k in prev.get(c, ())), "previous"
        held = not suggest and any(l.included for c in r["l8"] for l in by_code.get(c.upper(), ()))
        if not suggest and by_title:
            sm = difflib.SequenceMatcher(autojunk=False)
            sm.set_seq2(norm_text(r["title"]))
            best = (TITLE_MATCH, None)
            for t, l in cands:
                sm.set_seq1(t)
                if t and sm.real_quick_ratio() >= best[0] and sm.quick_ratio() >= best[0] and sm.ratio() > best[0]:
                    best = (sm.ratio(), l)
            suggest, rule = (pick([_key(best[1])]) if best[1] else []), "title"
        gross = to_int(r["value"] * unit) if unit and r["value"] is not None else None
        net = service.net_of(gross, pct) if gross is not None else None
        if not r["value"] or skip_group.get(r["group"]):
            action = "skip"
        else:
            action = "ico" if suggest or held else "fad"   # held: an ICO line carries the (repeated) code — the user picks
        rows.append({**r, "gross": gross, "net": net, "suggest": [l.id for l in suggest], "suggestRule": rule if suggest else None,
                     "locked": bool(suggest) and rule != "title", "defaultAction": action, "groupSkip": bool(skip_group.get(r["group"])),
                     "categoryId": gcat.get(norm_text(r["group"]))})
    return rows, {"lines": lines, "targets": targets, "old_fad": len(all_lines) - len(lines), "vat": pct, "start": ys,
                  "categories": cats}


def _file_total(rows: List[Dict[str, Any]]) -> int:
    """Net total of the file (groups skipped by default left out): the base of the unit check, whatever the user picks."""
    return sum(r["net"] or 0 for r in rows if not r["groupSkip"])


def _unit(v: Any) -> int:
    try:
        u = int(v)
    except (TypeError, ValueError):
        u = 0
    if u not in UNITS:
        raise AopError("Chọn đơn vị của file (đồng, triệu đồng, tỷ đồng).")
    return u


def preview(db, plan: BudgetPlan, data: bytes, cfg: SpendSettings, unit: Any = None) -> Dict[str, Any]:
    parsed = parse(data, plan.fiscal_year)
    chosen = _unit(unit) if unit not in (None, "") else parsed["unit"]
    rows, ctx = _analyse(db, plan, parsed, chosen, cfg)
    lines = ctx["lines"]
    hit = {i for r in rows if r["defaultAction"] == "ico" for i in r["suggest"]}
    inc = [l for l in lines if l.included]
    fad, ico = _file_total(rows), sum(l.amount_net for l in inc)
    return {
        "sha256": hashlib.sha256(data).hexdigest(), "rowVersion": plan.row_version,
        "unit": chosen, "detectedUnit": parsed["unit"], "units": [{"value": v, "label": k} for v, k in UNITS.items()],
        "vatPct": float(ctx["vat"]),
        "groups": [{**g, "rows": sum(r["group"] == g["name"] for r in rows),
                    "categoryId": next((r["categoryId"] for r in rows if r["group"] == g["name"]), None)} for g in parsed["groups"]],
        "categories": [{"id": c.id, "name": c.name} for c in ctx["categories"]],
        "rows": [{"row": r["row"], "group": r["group"], "l8Text": r["l8Text"], "title": r["title"], "amountNet": r["net"], "suggest": r["suggest"],
                  "suggestRule": r["suggestRule"], "locked": r["locked"], "defaultAction": r["defaultAction"]} for r in rows],
        "lines": [{"id": l.id, "title": l.title, "sourceLabel": bp.SOURCE_LABELS.get(l.source, l.source), "amountNet": l.amount_net}
                  for l in lines],
        "errors": parsed["errors"], "skipped": parsed["skipped"], "replaceCount": ctx["old_fad"],
        "totals": {"fad": fad, "ico": ico, "icoReceived": sum(l.amount_net for l in inc if l.l8_code),
                   "icoOpexOpen": sum(l.amount_net for l in inc if l.kind == "opex" and not l.l8_code and l.id not in hit)},
        "scaleWarning": _off_scale(fad, ico),
    }


# ---------------------------------------------------------------- commit
def _ids(v: Any, row: int) -> List[int]:
    if not isinstance(v, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in v):
        raise AopError(f"Dòng {row}: đích không hợp lệ.")
    return v


def commit(db, plan: BudgetPlan, data: bytes, cfg: SpendSettings, user: User, request: Optional[Request],
           choices: Dict[str, Any]) -> Dict[str, Any]:
    """Apply the user's choices in the caller's transaction (the caller has already bumped the plan's rowVersion)."""
    digest = hashlib.sha256(data).hexdigest()
    if choices.get("sha256") != digest:
        raise HTTPException(409, "File khác với lúc xem trước — chọn file và xem trước lại.")
    parsed = parse(data, plan.fiscal_year)
    if parsed["errors"]:
        raise AopError("; ".join(parsed["errors"][:5]))
    unit = _unit(choices.get("unit"))
    rows, ctx = _analyse(db, plan, parsed, unit, cfg)
    given, cats = choices.get("rows") or {}, choices.get("categories") or {}
    if not isinstance(given, dict) or not isinstance(cats, dict):
        raise AopError("Lựa chọn không hợp lệ.")
    by_id = {l.id: l for l in ctx["lines"]}
    amount: Dict[int, int] = defaultdict(int)
    codes: Dict[int, List[str]] = defaultdict(list)
    share: Dict[int, Dict[str, int]] = defaultdict(lambda: defaultdict(int))     # ICO line -> FAD heading -> gross it took
    adds: List[Tuple[Dict[str, Any], int]] = []
    in_play = set()                                 # L8 codes of the rows written this time (ico or fad)
    skipped = 0
    for r in rows:
        c = given.get(str(r["row"])) or {}
        if not isinstance(c, dict):
            raise AopError(f"Dòng {r['row']}: lựa chọn không hợp lệ.")
        action = c.get("action", r["defaultAction"])
        if action not in ACTIONS:
            raise AopError(f"Dòng {r['row']}: lựa chọn không hợp lệ.")
        if action == "skip":
            skipped += 1
            continue
        if not r["net"]:
            raise AopError(f"Dòng {r['row']}: không có số tiền — chọn Bỏ qua.")
        in_play.update(x.upper() for x in r["l8"])
        target = _ids(c.get("target", r["suggest"] if action == "ico" else []), r["row"])
        if action == "fad":
            if target or r["locked"]:
                raise AopError(f"Dòng {r['row']}: đã có dòng ICO tương ứng — ghi vào dòng đó hoặc bỏ qua, không thêm dòng FAD (trùng số).")
            cat = cats.get(r["group"], r["categoryId"])
            if isinstance(cat, bool) or not isinstance(cat, int) or cat not in {x.id for x in ctx["categories"]}:
                raise AopError(f"Chọn loại chi phí cho nhóm “{r['group']}”.")
            adds.append((r, cat))
            continue
        if not target or any(i not in by_id for i in target):
            raise AopError(f"Dòng {r['row']}: chọn dòng ICO thuộc kế hoạch này.")
        group = [l for k in {_key(by_id[i]) for i in target} for l in ctx["targets"][k]]
        gone = next((l for l in group if _gone(l)), None)
        if gone:
            raise AopError(f"Dòng ICO “{gone.title}” không còn nguồn — bỏ khỏi kế hoạch hoặc xoá dòng đó trước khi ghi số FAD vào.")
        use = sorted((l for l in group if _usable(l)), key=lambda l: (l.sort_order, l.id))
        if not use:
            raise AopError(f"Dòng {r['row']}: đích không có dòng nào đưa vào kế hoạch.")
        for l, part in zip(use, split(int(r["gross"]), [Decimal(l.base_net) for l in use])):
            amount[l.id] += service.net_of(part, l.vat_pct)
            share[l.id][r["group"]] += part
            codes[l.id] += [x for x in r["l8"] if x.upper() not in (y.upper() for y in codes[l.id])]
    # An ICO line that got these codes from an earlier import but is not written now (target moved): its FAD amount
    # leaves with the code, so it goes back to its own amount — otherwise the money sits on both lines.
    reset = []
    for l in ctx["lines"]:
        old = _codes(l.l8_code or "")
        if l.id in amount or not {x.upper() for x in old} & in_play:
            continue
        if _gone(l):
            raise AopError(f"Dòng ICO “{l.title}” không còn nguồn mà đang giữ số FAD — bỏ khỏi kế hoạch hoặc xoá dòng đó trước.")
        if any(x.upper() not in in_play for x in old):
            raise AopError(f"Dòng ICO “{l.title}” giữ số của nhiều mã L8 và chỉ một phần đổi đích — ghi cả các mã đó vào cùng đích hoặc bỏ qua.")
        reset.append(l)
    ico = sum(l.amount_net for l in ctx["lines"] if l.included)
    fad_total = _file_total(rows)
    if _off_scale(fad_total, ico) and not choices.get("confirmScale"):
        raise AopError(f"Tổng số FAD ({service.money_vn(fad_total)}) lệch quá xa kế hoạch hiện tại ({service.money_vn(ico)}) — kiểm tra lại đơn vị rồi xác nhận.")
    if len(ctx["lines"]) + len(adds) > bp.MAX_LINES:
        raise AopError(f"Tối đa {bp.MAX_LINES} dòng trong một kế hoạch.")

    now = dt.datetime.utcnow()
    heads = {g["name"]: i for i, g in enumerate(parsed["groups"], 1)}     # FAD heading -> its place in the file
    stored = {}                                                           # heading as the column keeps it -> heading
    for g in heads:
        stored.setdefault(g[:255], g)

    def place(l: BudgetPlanLine, group: Optional[str]) -> None:
        """Heading the line is listed under; none (or the unnamed part above the first heading) clears it."""
        l.fad_group, l.fad_order = (group[:255], heads[group]) if group else (None, None)

    for lid, total in amount.items():
        l = by_id[lid]
        # a line fed by rows of several headings sits under the named one that gave it the most (ties: the earlier heading)
        place(l, max(share[lid].items(), key=lambda kv: (bool(kv[0]), kv[1], -heads[kv[0]]))[0])
        l.l8_code = ", ".join(codes[lid])
        if len(l.l8_code) > 255:
            raise AopError(f"Dòng ICO “{l.title}” nhận quá nhiều mã L8 (tối đa 255 ký tự).")
        l.amount_mode, l.amount_net = "manual", total
        l.updated_at, l.updated_by = now, user.username
        bp.clear_base_changed(l)
        bp.line_amounts(l, plan)
    reset_ids = {l.id for l in reset}
    for l in ctx["lines"]:      # kept from an earlier file: same heading gets this file's place, a heading gone is cleared
        if l.id not in amount and l.id not in reset_ids and l.fad_group:
            place(l, stored.get(l.fad_group))
    for l in reset:
        l.l8_code, l.amount_mode = None, "auto"
        place(l, None)
        l.updated_at, l.updated_by = now, user.username
        bp.line_amounts(l, plan)
    db.query(BudgetPlanLine).filter(BudgetPlanLine.plan_id == plan.id, BudgetPlanLine.source == "fad").delete(synchronize_session=False)
    order = max([l.sort_order for l in ctx["lines"]] or [0])
    kinds = {g["name"]: g["kind"] for g in parsed["groups"]}
    for r, cat in adds:
        order += 1
        l = BudgetPlanLine(plan_id=plan.id, source="fad", kind=kinds[r["group"]],
                           category_id=cat, title=r["title"][:255], start_date=ctx["start"], terms=1, base_net=r["net"],
                           uplift_pct=0, amount_mode="auto", vat_pct=ctx["vat"], priority="should", included=True, sort_order=order,
                           l8_code=r["l8Text"][:255], detail=f"FAD · {r['group']} · dòng {r['row']}"[:1000],
                           updated_at=now, updated_by=user.username)
        place(l, r["group"])
        bp.line_amounts(l, plan)
        db.add(l)
    stats = {"added": len(adds), "updated": len(amount), "reset": len(reset), "skipped": skipped, "replaced": ctx["old_fad"]}
    service.audit(db, user, request, "spend.plan.import", plan=bp.plan_label(plan), sha256=digest, lines=stats)
    return stats
