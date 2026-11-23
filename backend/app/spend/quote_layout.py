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
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .quotes import LIMITS, SUMMARY_TYPES, Line, _close, base_amount, check, items_sum, norm_text, vnd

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


def _bundle_like(l: Line) -> bool:
    """The next bundle of a multi-bundle quotation ("Phòng loại A × 2", then "Phòng loại B × 3")."""
    return (_rows(l) and l.qty is not None and l.qty >= 2 and l.qty == l.qty.to_integral_value() and _priced(l))


def bundles(lines: List[Line]) -> List[str]:
    """A bundle row "Phòng họp — SL 2 — đơn giá X" (or the same as a heading) followed by the breakdown of ONE set
    that adds up exactly to X: the bundle row becomes a heading and its breakdown counts × N (Line.sets)."""
    notes = []
    for i, b in enumerate(lines):
        if (not _rows(b) or b.qty is None or b.qty < 2 or b.qty >= LIMITS["sets"] or b.qty != b.qty.to_integral_value()):
            continue
        unit = b.unit_price if b.unit_price is not None else (b.amount / b.qty if b.amount is not None else None)
        if not unit:
            continue
        seg, run = [], Decimal(0)
        for j in range(i + 1, len(lines)):
            l = lines[j]
            if l.line_type in SUMMARY_TYPES:
                break
            if l.line_type != "item" or base_amount(l) is None:
                continue
            seg.append(l)
            run += base_amount(l)
            if len(seg) >= 2 and _close(run, unit):
                nxt = next((x for x in lines[j + 1:] if x.line_type != "note"), None)
                if nxt is None or nxt.line_type in SUMMARY_TYPES or _bundle_like(nxt):
                    b.line_type = "note"
                    for x in seg:
                        x.sets = (x.sets or Decimal(1)) * b.qty
                    notes.append(f"“{b.description[:60]}” là gói {vnd(b.qty)} × {vnd(unit)}; {len(seg)} dòng chi tiết "
                                 f"bên dưới là cho 1 gói nên được nhân {vnd(b.qty)}.")
                break
            if run > unit + 1000:
                break
    return notes


SUM_WORDS = ("cong nhom", "cong muc", "cong phan", "tong muc", "tong nhom", "tong phan", "cong trang", "chuyen sang",
             "mang sang", "chuyen trang", "sub total", "subtotal", "cong", "tong cong", "tong")


def group_sums(lines: List[Line]) -> List[str]:
    """"Cộng nhóm" / "Cộng trang" / "Chuyển sang trang sau" rows read as items: they repeat lines already counted.
    A row qualifies by its wording (no quantity, no unit price) or by its value (= the items since the last heading)."""
    hit, run, since = [], Decimal(0), 0
    for l in lines:
        if l.line_type == "note":
            run, since = Decimal(0), 0
            continue
        if l.line_type != "item" or base_amount(l) is None:
            continue
        t = norm_text(l.description)
        worded = l.qty is None and l.unit_price is None and any(t == w or t.startswith(w + " ") for w in SUM_WORDS)
        if worded or (since >= 2 and l.qty is None and l.unit_price is None and _close(base_amount(l), run)):
            l.line_type = "note"
            hit.append(l)
            run, since = Decimal(0), 0
            continue
        run += base_amount(l) * (l.sets or 1)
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
    return " + ".join(LAYOUTS[k][0] for k in keys) or "Như bản chép"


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


# ---------------------------------------------------------------- reconcile
@dataclass
class Stated:
    subtotal: Optional[Decimal] = None
    discount: Optional[Decimal] = None
    vat: Optional[Decimal] = None
    total: Optional[Decimal] = None
    vat_pct: Optional[Decimal] = None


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
    candidates: List[Candidate] = field(default_factory=list)   # distinct readings, best first
    ambiguous: bool = False      # another reading lands on the printed totals as well, with a different subtotal


def _score(lines: List[Line], st: Stated) -> Tuple[int, int, int]:
    f, _ = check(lines, st.subtotal, st.discount, st.vat, st.total, st.vat_pct)
    codes = [x.code for x in f]
    printed = matched = 0
    for code, v in (("SUBTOTAL", st.subtotal), ("VAT", st.vat), ("TOTAL", st.total)):
        if v is not None:
            printed += 1
            matched += code not in codes and "EMPTY" not in codes
    return matched, printed, codes.count("MISSING")


def reconcile(lines: Sequence[Line], st: Stated, prior: Sequence[str] = ()) -> Choice:
    """Try every combination of layouts; keep the reading that matches most printed totals, then has fewest rows
    without a price, then is the one remembered for the vendor (`prior`), then the simplest."""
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
    prior = tuple(prior)
    ranked = sorted(seen.values(), key=lambda c: (-c.matched, c.missing, c.keys != prior, len(c.keys)))
    best = ranked[0]
    if best.printed and not best.matched:
        # totals are printed but no reading lands on them: a layout is not proven, keep the remembered one or the rows
        # as transcribed so the findings point at the real gap
        best = next((c for c in ranked if c.keys == prior), None) or next(c for c in ranked if not c.keys)
        ranked = [best] + [c for c in ranked if c is not best]
    ambiguous = best.printed > 0 and any(c.matched == best.matched and not _close(c.subtotal, best.subtotal)
                                         for c in ranked[1:])
    return Choice(best, ranked, ambiguous)
