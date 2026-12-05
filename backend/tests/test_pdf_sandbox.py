import io

import pypdfium2 as pdfium
import pytest

from app.shared import pdf_sandbox as sb


def make_pdf(n, size=(200, 300)):
    pdf = pdfium.PdfDocument.new()
    for _ in range(n):
        pdf.new_page(*size)
    buf = io.BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def test_count_and_split_12_pages():
    data = make_pdf(12)
    assert sb.page_count(data) == 12
    files = sb.split(data, [(1, 4), (5, 9), (10, 12)])
    assert [len(pdfium.PdfDocument(f)) for f in files] == [4, 5, 3]


def test_split_bad_range():
    with pytest.raises(sb.PdfSandboxError):
        sb.split(make_pdf(3), [(2, 5)])


def test_broken_pdf():
    with pytest.raises(sb.PdfSandboxError) as e:
        sb.page_count(b"%PDF-1.4 garbage")
    assert "Traceback" not in str(e.value)


def test_too_many_pages():
    with pytest.raises(sb.PdfSandboxError, match="101"):
        sb.page_count(make_pdf(101, (50, 50)))
    assert sb.page_count(make_pdf(100, (50, 50))) == 100


def test_absurd_page_size():
    with pytest.raises(sb.PdfSandboxError, match="khổ"):
        sb.page_count(make_pdf(1, (6000, 100)))


def test_thumbs_sizes():
    from PIL import Image
    pages = sb.render_thumbs(make_pdf(2), sizes=(160, 900))
    assert len(pages) == 2
    assert Image.open(io.BytesIO(pages[0][0])).size == (160, 240)
    assert Image.open(io.BytesIO(pages[0][1])).size == (900, 1350)


def test_thumbs_pixel_cap():
    with pytest.raises(sb.PdfSandboxError, match="quá lớn"):
        sb.render_thumbs(make_pdf(1, (100, 4000)), sizes=(900,))


def test_timeout():
    with pytest.raises(sb.PdfSandboxError, match="quá thời gian"):
        sb.page_count(make_pdf(1), timeout=0.001)


def test_thumbs_one_render_shrunk(monkeypatch):
    out = sb.render_thumbs(make_pdf(2), (160, 900))
    from PIL import Image
    sizes = [[Image.open(io.BytesIO(x)).size for x in page] for page in out]
    assert sizes == [[(160, 240), (900, 1350)]] * 2


def test_child_env_is_minimal(monkeypatch):
    seen = {}
    real = sb.subprocess.run

    def spy(*a, **kw):
        seen.update(kw["env"])
        return real(*a, **kw)
    monkeypatch.setenv("SECRET_KEY", "x")
    monkeypatch.setattr(sb.subprocess, "run", spy)
    sb.page_count(make_pdf(1))
    assert set(seen) == {"PATH", "LANG"}


def test_extract_text_errors_say_file_not_pdf():
    from app.shared.pdf_sandbox import PdfSandboxError, extract_text
    with pytest.raises(PdfSandboxError) as e:
        extract_text(b"not a pdf at all", "application/pdf")
    assert "PDF" not in str(e.value)
