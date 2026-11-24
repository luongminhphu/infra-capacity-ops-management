"""How to read a quotation table: try the known layouts, keep the one that lands on the vendor's printed totals.

The lines come in as transcribed (AI, Excel, Word, PDF text) — every printed row, with the STT as printed. Vendors lay
the same content out differently (price on the group row, a bundle quoted N times with the breakdown of one set,
"Cộng nhóm" / "Cộng trang" rows, optional items). Each layout is a transform that only changes which rows count
(line_type) and how many times (sets). `reconcile` tries every combination, scores it with the arithmetic checks of
quotes.check against the printed Trước VAT / VAT / Tổng, and keeps the best one; ties go to the layout remembered
for the vendor, then to the simplest. Pure: no DB, no AI.
"""
import itertools
import re
from dataclasses import astuple, dataclass, replace
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .quotes import LIMITS, SUMMARY_TYPES, Line, _close, _summary_type, base_amount, check, items_sum, norm_text, vnd

ROMAN = re.compile(r"^(?=[ivxlc]+$)c{0,3}(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")


def _priced(l: Line) -> bool:
    return l.unit_price is not None or l.amount is not None


def _rows(l: Line) -> bool:
    return l.line_type in ("item", "note")


def _group_row(g: Line, kids: Sequence[Line]) -> bool:
    """A priced row followed by rows without a price is a group, not an item whose neighbour lost its price, when the
    STT says so (I, II… or numbered while the rows below are not); without STT, only with two part rows or more."""
    seq = norm_text(g.seq or "")
    if seq:
        return bool(ROMAN.match(seq)) or not any(norm_text(k.seq or "") for k in kids)
    return len(kids) >= 2


# ---------------------------------------------------------------- layouts (each changes `lines` in place)
def priced_groups(lines: List[Line]) -> List[str]:
    """Network / server quotes price the GROUP row ("II. Catalyst 9300 — SL 2 — đơn giá — thành tiền") and list its
    part numbers below with a quantity but no price: the group row counts, the part lines are its detail."""
    groups, parts = [], 0
    for i, g in enumerate(lines):
        if not _rows(g) or not _priced(g):
            continue
        kids = []
        for l in lines[i + 1:]:
            if not _rows(l) or _priced(l):
                break
            if l.line_type == "item":
                kids.append(l)
        if kids and _group_row(g, kids):
            g.line_type = "item"
            for l in kids:
                l.line_type = "note"
            groups.append(g)
            parts += len(kids)
    if not groups:
        return []
    return [f"{len(groups)} nhóm có giá trên dòng nhóm (vd “{groups[0].description[:60]}”): {parts} dòng mã linh kiện "
            "không có giá bên dưới là chi tiết của nhóm."]


def _multi(l: Line) -> bool:
    """A row quoted N times (whole N ≥ 2): a bundle candidate."""
    return _rows(l) and l.qty is not None and 2 <= l.qty < LIMITS["sets"] and l.qty == l.qty.to_integral_value()


def bundles(lines: List[Line]) -> List[str]:
    """A bundle row "Phòng họp — SL 2 — đơn giá X" (or the same as a heading) followed by the breakdown of ONE set
    that adds up exactly to X: the bundle row becomes a heading and its breakdown counts × N (Line.sets)."""
    notes = []
    for i, b in enumerate(lines):
        if not _multi(b):
            continue
        unit = b.unit_price if b.unit_price is not None else (b.amount / b.qty if b.amount is not None else None)
        if not unit:
            continue
        seg, run = [], Decimal(0)
        for j in range(i + 1, len(lines)):
            l = lines[j]
            if l.line_type in SUMMARY_TYPES:
                break
            a = base_amount(l) if l.line_type == "item" else None
            if a is None:
                continue
            seg.append(l)
            run += a
            if len(seg) >= 2 and _close(run, unit):
                nxt = next((x for x in lines[j + 1:] if x.line_type != "note"), None)
                if nxt is None or nxt.line_type in SUMMARY_TYPES or (_multi(nxt) and _priced(nxt)):   # next bundle
                    b.line_type = "note"
                    for x in seg:
                        x.sets = (x.sets or Decimal(1)) * b.qty
                    notes.append(f"“{b.description[:60]}” là gói {vnd(b.qty)} × {vnd(unit)}; {len(seg)} dòng chi tiết "
                                 f"bên dưới là cho 1 gói nên được nhân {vnd(b.qty)}.")
                break
            if run > unit + 1000:
                break
    return notes


CARRY_WORDS = ("chuyen sang", "mang sang", "chuyen trang")      # page carry-over; "Cộng … / Tổng …": quotes._summary_type


def group_sums(lines: List[Line]) -> List[str]:
    """"Cộng nhóm" / "Cộng trang" / "Chuyển sang trang sau" rows read as items: they repeat lines already counted.
    A row qualifies by its wording (no quantity, no unit price) or by its value (= the items since the last heading)."""
    hit, run, since = [], Decimal(0), 0
    for l in lines:
        if l.line_type == "note":
            run, since = Decimal(0), 0
            continue
        a = base_amount(l) if l.line_type == "item" else None
        if a is None:
            continue
        worded = (_summary_type(l.description) in ("subtotal", "total")
                  or norm_text(l.description).startswith(CARRY_WORDS))
        if l.qty is None and l.unit_price is None and (worded or (since >= 2 and _close(a, run))):
            l.line_type = "note"
            hit.append(l)
            run, since = Decimal(0), 0
            continue
        run += a * (l.sets or 1)
        since += 1
    if not hit:
        return []
    return [f"{len(hit)} dòng cộng nhóm / cộng trang (vd “{hit[0].description[:60]}”) không tính lại vào tổng."]


OPTION_WORDS = ("tuy chon", "option", "optional", "khong bao gom", "khong tinh vao tong", "phuong an thay the")


def options(lines: List[Line]) -> List[str]:
    """Optional / alternative items printed in the table but left out of the vendor's total."""
    hit = []
    for l in lines:
        t = norm_text(f"{l.description} {l.model or ''}")
        if l.line_type == "item" and any(w in t for w in OPTION_WORDS):
            l.line_type = "note"
            hit.append(l)
    if not hit:
        return []
    return [f"{len(hit)} hạng mục tuỳ chọn (vd “{hit[0].description[:60]}”) không tính vào tổng."]


# key → (label shown to the person, transform). Applied in this order.
# Rows that repeat or leave out money go first, so a bundle followed by its "Cộng 1 phòng" row is still seen.
LAYOUTS: Dict[str, Tuple[str, Callable[[List[Line]], List[str]]]] = {
    "group_sums": ("Bỏ dòng cộng nhóm / cộng trang", group_sums),
    "options": ("Bỏ hạng mục tuỳ chọn", options),
    "priced_groups": ("Giá trên dòng nhóm", priced_groups),
    "bundles": ("Gói × N, chi tiết cho 1 bộ", bundles),
}


def label(keys: Sequence[str]) -> str:
    return " + ".join(LAYOUTS[k][0] for k in keys) or "Giữ nguyên các dòng đã đọc"


def parse_keys(text: Optional[str]) -> Tuple[str, ...]:
    """"priced_groups,bundles" → in LAYOUTS order; unknown keys raise ValueError."""
    keys = [k for k in (text or "").split(",") if k]
    bad = [k for k in keys if k not in LAYOUTS]
    if bad:
        raise ValueError(f"Cách hiểu không hợp lệ: {', '.join(bad)}")
    return tuple(k for k in LAYOUTS if k in keys)


def apply(lines: Sequence[Line], keys: Sequence[str]) -> Tuple[List[Line], List[str]]:
    """A copy of `lines` read with the given layouts, and one sentence per change."""
    out = [replace(l) for l in lines]
    notes: List[str] = []
    for k in LAYOUTS:
        if k in keys:
            notes += LAYOUTS[k][1](out)
    return out, notes


# ---------------------------------------------------------------- fingerprint (vendor memory, ICO quote parsing B4)
def signature(lines: Sequence[Line], method: str) -> str:
    """Coarse shape of a transcribed table — same vendor + same shape → the same layout applies.
    R: groups numbered I, II…  P: rows with a quantity but no price  V: tax printed per line  S: sum rows in the table."""
    seqs = [norm_text(l.seq or "") for l in lines]
    flags = [("R", any(ROMAN.match(s) for s in seqs if s)),
             ("P", any(_rows(l) and l.qty is not None and not _priced(l) for l in lines)),
             ("V", any(l.vat_amount is not None for l in lines)),
             ("S", any(l.line_type in SUMMARY_TYPES for l in lines))]
    return f"{method}:{''.join(f for f, on in flags if on)}"


METHODS = {"ai": "Đọc bằng AI", "excel": "Excel", "docx": "Word", "pdf": "PDF có lớp chữ"}
SHAPE = {"R": "nhóm I, II…", "P": "dòng chỉ có SL", "V": "VAT từng dòng", "S": "có dòng tổng"}


def describe(sig: str) -> str:
    """"ai:RPV" → "Đọc bằng AI · nhóm I, II… · dòng chỉ có SL · VAT từng dòng"."""
    method, _, flags = sig.partition(":")
    return " · ".join([METHODS.get(method, method or "—")] + [SHAPE[f] for f in flags if f in SHAPE])


# ---------------------------------------------------------------- reconcile
@dataclass
class Stated:
    subtotal: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    vat: Optional[Decimal] = None
    total: Optional[Decimal] = None
    vat_pct: Optional[Decimal] = None        # field order = quotes.check arguments

    @classmethod
    def of(cls, ex) -> "Stated":
        """From quotes.Extracted (or anything with the same five attributes)."""
        return cls(ex.subtotal, ex.discount, ex.vat, ex.total, ex.vat_pct)


@dataclass
class Candidate:
    keys: Tuple[str, ...]
    lines: List[Line]
    notes: List[str]
    subtotal: Decimal
    matched: int                 # printed totals (Trước VAT / VAT / Tổng) the reading lands on
    printed: int                 # printed totals available to check against
    missing: int                 # item rows without qty / price / amount

    @property
    def label(self) -> str:
        return label(self.keys)

    def out(self) -> Dict[str, object]:
        return {"layout": ",".join(self.keys), "label": self.label, "subtotal": int(self.subtotal),
                "matched": self.matched, "printed": self.printed, "missing": self.missing}


@dataclass
class Choice:
    best: Candidate
    candidates: List[Candidate]  # distinct readings, best first
    ambiguous: bool = False      # another reading lands on the printed totals as well, with a different subtotal


def _score(lines: List[Line], st: Stated) -> Tuple[int, int, int]:
    f, _ = check(lines, *astuple(st))
    codes = [x.code for x in f]
    printed = matched = 0
    for code, v in (("SUBTOTAL", st.subtotal), ("VAT", st.vat), ("TOTAL", st.total)):
        if v is not None:
            printed += 1
            matched += code not in codes and "EMPTY" not in codes
    return matched, printed, codes.count("MISSING")


def readings(lines: Sequence[Line], st: Stated) -> List[Candidate]:
    """Every distinct reading of the table (each combination of layouts that changes something), scored."""
    seen: Dict[Tuple, Candidate] = {}
    for n in range(len(LAYOUTS) + 1):
        for keys in itertools.combinations(LAYOUTS, n):
            out, notes = apply(lines, keys)
            if n and len(notes) < n:
                continue                                       # a layout that changed nothing: not a distinct reading
            shape = tuple((l.line_type, l.sets) for l in out)
            if shape in seen:
                continue
            matched, printed, missing = _score(out, st)
            seen[shape] = Candidate(keys, out, notes, items_sum(out), matched, printed, missing)
    return list(seen.values())


def choose(cands: Sequence[Candidate], prior: Sequence[str] = ()) -> Choice:
    """Keep the reading that matches most printed totals, then has fewest rows without a price, then is the one
    remembered for the vendor (`prior`), then the simplest."""
    prior = tuple(prior)
    ranked = sorted(cands, key=lambda c: (-c.matched, c.missing, c.keys != prior, len(c.keys)))
    best = ranked[0]
    if best.printed and not best.matched:
        # totals are printed but no reading lands on them: a layout is not proven, keep the remembered one or the rows
        # as transcribed so the findings point at the real gap
        best = next((c for c in ranked if c.keys == prior), None) or next(c for c in ranked if not c.keys)
        ranked = [best] + [c for c in ranked if c is not best]
    ambiguous = best.printed > 0 and any(c.matched == best.matched and not _close(c.subtotal, best.subtotal)
                                         for c in ranked[1:])
    return Choice(best, ranked, ambiguous)


def reconcile(lines: Sequence[Line], st: Stated, prior: Sequence[str] = ()) -> Choice:
    return choose(readings(lines, st), prior)


def text_readings(ex, max_lines: int) -> Optional[List[Candidate]]:
    """Readings of a table taken from a PDF text layer, or None when it cannot stand in for the AI: no item rows, or
    the vendor printed a subtotal and no reading lands on any printed total."""
    lines = ex.lines[:max_lines]
    if not any(l.line_type == "item" for l in lines):
        return None
    cands = readings(lines, Stated.of(ex))
    return cands if ex.subtotal is None or any(c.matched for c in cands) else None
