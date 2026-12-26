"""Vietnamese / English number and text helpers shared by every importer (báo giá, BOM, cải tạo…)."""
import datetime as dt
import math
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, List, Optional

_NUM = re.compile(r"[-+]?\d[\d.,\s]*")


def parse_number(value: Any) -> Optional[Decimal]:
    """1.234.567 / 1,234,567 / 1.234,5 / 1,234.5 / "12.977 triệu" (unit words ignored) -> Decimal.
    A single separator followed by exactly 3 digits is a thousands separator (VN and EN usage)."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return _bounded(Decimal(str(value)))
        except InvalidOperation:
            return None
    m = _NUM.search(str(value).replace(" ", " "))
    if not m:
        return None
    s = m.group(0).replace(" ", "").strip(".,")
    if not s or s in "+-":
        return None
    dots, commas = s.count("."), s.count(",")
    if dots and commas:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif dots or commas:
        sep = "." if dots else ","
        parts = s.split(sep)
        if len(parts) > 2 or (len(parts[-1]) == 3 and parts[0].lstrip("+-") not in ("", "0")):
            s = s.replace(sep, "")                       # thousands separators
        else:
            s = s.replace(sep, ".")                      # decimal separator
    try:
        return _bounded(Decimal(s))
    except InvalidOperation:
        return None


MAX_ABS = Decimal("1e15")          # larger than any quotation; keeps BIGINT / NUMERIC(18,2) safe


def _bounded(d: Decimal) -> Optional[Decimal]:
    return d if d.is_finite() and abs(d) < MAX_ABS else None


def to_int(d: Optional[Decimal]) -> Optional[int]:
    return None if d is None else int(d.quantize(Decimal(1), ROUND_HALF_UP))


def parse_day(v: Any, error: str) -> Optional[dt.date]:
    """yyyy-mm-dd, dd/mm/yyyy or a date cell -> date; empty -> None; anything else = ValueError(error)."""
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(str(v).strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(error)


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "").replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def vn_num(v: Any, decimals: int = 0) -> str:
    """Vietnamese display of a number: 1234567.891 -> "1.234.567,9" (decimals=1). Same convention as
    the web (decision Q7: `.` thousands, `,` decimals). Only for text people read — never for SVG
    coordinates, CSS lengths or anything parsed back."""
    s = f"{float(v):,.{max(0, int(decimals))}f}"
    return s.replace(",", "\u00a7").replace(".", ",").replace("\u00a7", ".")


def vn_1(v: Any) -> str:
    """vn_num with one decimal, none when whole: 100 -> "100", 1.5 -> "1,5"."""
    return vn_num(v, 0 if float(v) == int(v) else 1)


def vn_g(v: Any) -> str:
    """Short form like format(v, "g") with a Vietnamese decimal comma: 1.5 -> "1,5", 2.0 -> "2"."""
    return format(float(v), "g").replace(".", ",")


def like_pattern(q: str) -> str:
    """`%q%` for `.like(pattern, escape="\\")`: `\\`, `%` and `_` in the query match themselves."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def parse_vnd(s: Any) -> Optional[int]:
    """'1.234.567' / '1,234,567' / '1 234 567 đ' → 1234567 (VND has no decimals). None when unreadable."""
    t = re.sub(r"[^\d.,]", "", str(s or ""))
    if not t:
        return None
    m = re.match(r"^(.*?)[.,](\d{1,2})$", t)              # drop a 1–2 digit decimal part ("1.000.000,00")
    if m and re.search(r"[.,]\d{3}", m.group(1) + "x"):
        t = m.group(1)
    d = re.sub(r"\D", "", t)
    if not d or len(d) > 15:
        return None
    return int(d)


def percentile(values: List[float], pct: float) -> Optional[float]:
    """Nearest-rank percentile (None for no values): p95 of 10 values = the 10th, of 20 = the 19th."""
    if not values:
        return None
    v = sorted(values)
    return v[max(0, math.ceil(pct / 100 * len(v)) - 1)]


def login_name(name: Optional[str]) -> str:
    """Entra sign-in names are e-mail addresses: files and logs people read keep the part before "@" only."""
    return (name or "").split("@")[0]
