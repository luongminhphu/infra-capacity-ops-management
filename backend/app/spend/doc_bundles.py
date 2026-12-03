"""Hồ sơ chứng từ — pure parts: document categories, page-range check, merging of AI batches (no DB, no PDF)."""
from .models import DOC_CATEGORIES

CATEGORIES = dict(zip(DOC_CATEGORIES, (
    "Đề nghị thanh toán", "Hợp đồng", "Phụ lục hợp đồng", "Hóa đơn", "Phiếu bảo hành", "Warranty (hãng)",
    "CO", "CQ", "Biên bản bàn giao", "Chứng nhận dịch vụ / nghiệm thu", "Báo giá", "Khác")))


def validate_segments(segments, page_count: int) -> list[str]:
    """Vietnamese errors for segments [{pageFrom, pageTo}] that do not cover 1..page_count exactly once."""
    errors, expected = [], 1
    for s in sorted(segments, key=lambda s: (s["pageFrom"], s["pageTo"])):
        a, b = s["pageFrom"], s["pageTo"]
        if a < 1 or b < a or b > page_count:
            errors.append(f"Trang {a}-{b} nằm ngoài phạm vi 1-{page_count}")
            continue
        if a < expected:
            errors.append(f"Trang {a}-{min(b, expected - 1)} bị chồng giữa hai tài liệu")
        elif a > expected:
            errors.append(f"Trang {expected}-{a - 1} chưa thuộc tài liệu nào")
        expected = max(expected, b + 1)
    if expected <= page_count and not any(e.startswith("Trang") and "nằm ngoài" in e for e in errors):
        errors.append(f"Trang {expected}-{page_count} chưa thuộc tài liệu nào")
    return errors


def merge_batches(batches) -> list[dict]:
    """Join per-batch AI segments into one list. `batches` = [(first_page, segments)], segments with batch-relative
    pageFrom / pageTo (1-based) and optional continuesPrevious; consecutive batches share one or more overlap pages.
    A segment is glued to the previous batch's last segment only when it starts on the overlap, has
    continuesPrevious or the same docNumber, and the category matches; a segment wholly inside the overlap is dropped
    when it just repeats the previous last segment."""
    out: list[dict] = []
    for first, segs in batches:
        for i, s in enumerate(segs):
            seg = {**s, "pageFrom": s["pageFrom"] + first - 1, "pageTo": s["pageTo"] + first - 1}
            prev = out[-1] if out else None
            if prev is not None and i == 0:
                same_num = bool(seg.get("docNumber")) and seg.get("docNumber") == prev.get("docNumber")
                if seg["pageFrom"] <= prev["pageTo"]:        # starts on the overlap page(s)
                    if seg["category"] == prev["category"] and (seg.get("continuesPrevious") or same_num):
                        prev["pageTo"] = max(prev["pageTo"], seg["pageTo"])
                        continue
                    seg["pageFrom"] = prev["pageTo"] + 1       # different document: the overlap page belongs to prev
                    if seg["pageFrom"] > seg["pageTo"]:
                        continue
                elif seg.get("continuesPrevious") and seg["category"] == prev["category"]:
                    prev["pageTo"] = seg["pageTo"]
                    continue
            out.append(seg)
    return out
