"""Measure how many quotations read right without a person fixing lines (ICO quote parsing B1).

Two sources:
  - a golden set: JSON files of transcribed rows + the totals printed on paper (backend/tests/fixtures/quotes);
  - the database: quotations a person verified — read right when the lines were not edited by hand and land on the
    printed totals.

    python -m app.spend.quote_eval tests/fixtures/quotes     # golden set (run from backend/)
    python -m app.spend.quote_eval --db                      # verified quotations (in a pod: DATABASE_URL is set)
"""
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from .quote_layout import Stated, reconcile
from .quotes import Line, _close, check

AUTO_BLOCKERS = {"SUBTOTAL", "VAT", "TOTAL", "MISSING", "EMPTY"}


def _d(v: Any) -> Optional[Decimal]:
    return None if v is None else Decimal(str(v))


def case_lines(case: Dict[str, Any]) -> List[Line]:
    """Golden-set row: [line_type, seq, description, model, qty, unit_price, amount, vat_amount]."""
    return [Line(t, desc, model=model, qty=_d(q), unit_price=_d(p), amount=_d(a), vat_amount=_d(v), seq=seq or None)
            for t, seq, desc, model, q, p, a, v in case["lines"]]


def run_case(case: Dict[str, Any]) -> Dict[str, Any]:
    s = case.get("stated") or {}
    st = Stated(_d(s.get("subtotal")), _d(s.get("discount")), _d(s.get("vat")), _d(s.get("total")), _d(s.get("vatPct")))
    best = reconcile(case_lines(case), st).best
    findings, comp = check(best.lines, st.subtotal, st.discount, st.vat, st.total, st.vat_pct)
    codes = sorted({f.code for f in findings} & AUTO_BLOCKERS)
    expect = _d(case.get("expectSubtotal"))
    ok = not codes and (expect is None or (comp["subtotal"] is not None and _close(comp["subtotal"], expect)))
    return {"name": case["name"], "ok": ok, "layout": best.label, "subtotal": comp["subtotal"], "expected": expect,
            "codes": codes}


def evaluate(cases: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = [run_case(c) for c in cases]
    auto = sum(r["ok"] for r in rows)
    return {"total": len(rows), "auto": auto, "rate": auto / len(rows) if rows else None, "rows": rows}


def load_dir(path: str) -> List[Dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(path).glob("*.json"))]


def db_stats(db) -> Dict[str, Any]:
    """Verified quotations read from a file: auto = lines kept as the layout read them and no total mismatch."""
    from .models import Quotation, QuotationFinding
    qs = db.query(Quotation).filter(Quotation.state == "verified", Quotation.extraction_method.in_(("ai", "excel", "docx", "pdf"))).all()
    bad = {qid for (qid,) in db.query(QuotationFinding.quotation_id).filter(
        QuotationFinding.code.in_(("SUBTOTAL", "VAT", "TOTAL")), QuotationFinding.quotation_id.in_([q.id for q in qs] or [0]))}
    by: Dict[str, List[int]] = {}
    for q in qs:
        t = by.setdefault(q.extraction_method, [0, 0])
        t[0] += 1
        t[1] += q.layout is not None and q.id not in bad
    total, auto = sum(t[0] for t in by.values()), sum(t[1] for t in by.values())
    return {"total": total, "auto": auto, "rate": auto / total if total else None,
            "byMethod": {m: {"total": t[0], "auto": t[1]} for m, t in sorted(by.items())}}


def _pct(rate: Optional[float]) -> str:
    return "—" if rate is None else f"{rate * 100:.0f} %"


def main(argv: List[str]) -> int:
    if argv[:1] == ["--db"]:
        from ..database import SessionLocal
        db = SessionLocal()
        try:
            r = db_stats(db)
        finally:
            db.close()
        print(f"Báo giá đã kiểm tra, đọc từ file: {r['total']} · tự khớp không sửa tay: {r['auto']} ({_pct(r['rate'])})")
        for m, t in r["byMethod"].items():
            print(f"  {m}: {t['auto']} / {t['total']}")
        return 0
    if len(argv) != 1:
        print(__doc__)
        return 2
    r = evaluate(load_dir(argv[0]))
    for x in r["rows"]:
        print(f"{'✓' if x['ok'] else '✗'} {x['name']}: {x['layout']} · cộng {x['subtotal']} / đúng {x['expected']}"
              + (f" · còn {', '.join(x['codes'])}" if x["codes"] else ""))
    print(f"Tự khớp: {r['auto']} / {r['total']} ({_pct(r['rate'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
