"""Page-fill measure shared by the PDF tests (SKILL pdf-report, "Lấp đầy trang").
fill = (lowest content bottom - top margin) / (page height - top - bottom margin); content = chars / rects / lines /
curves / images inside the print area, so the running header and footer (in the @page margins) do not count."""
import io
from typing import List

import pdfplumber

MM = 72 / 25.4


def page_fill(pdf_bytes: bytes, top_mm: float = 16, bottom_mm: float = 18) -> List[float]:
    """Per page share (0..1) of the print area reached by the lowest ink. Defaults = report_pdf._base_css margins."""
    out = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            h = float(page.height)
            top, bottom = top_mm * MM, h - bottom_mm * MM
            ys = [float(o["bottom"]) for kind in ("chars", "rects", "lines", "curves", "images") for o in getattr(page, kind)
                  if float(o["top"]) >= top - 1 and float(o["bottom"]) <= bottom + 1 and float(o["bottom"]) - float(o["top"]) < h * 0.9]
            out.append(max(0.0, min(1.0, (max(ys) - top) / (bottom - top))) if ys else 0.0)
    return out


def selftest():
    """A4 page, 16/18 mm margins, header + footer, one block ending at 50 % of the print area, then a full second page."""
    from weasyprint import HTML
    usable = 297 - 16 - 18
    css = ("@page{size:A4;margin:16mm 14mm 18mm 14mm;@top-left{content:'HEAD'}@bottom-right{content:'Trang 1'}}"
           f"body{{margin:0}} div{{height:{usable / 2}mm;background:#036}} .full{{height:{usable - 1}mm}}")
    pdf = HTML(string=f"<style>{css}</style><div></div><div class=full style='break-before:page'></div>").write_pdf()
    f = page_fill(pdf)
    assert abs(f[0] - 0.5) < 0.01 and f[1] > 0.98, f
    return f

