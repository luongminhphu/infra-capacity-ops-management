"""Untrusted-PDF operations (count / thumbnails / split) run in a child process.

The child is this same file run as a script (`python -I pdf_sandbox.py`): it imports only the
stdlib + pypdfium2, has RLIMIT_AS set and is killed on timeout, so a malformed PDF can crash
or hang PDFium without touching the web process. Callers only see PdfSandboxError (Vietnamese,
no stack trace).
"""
import base64
import json
import os
import subprocess
import sys
import threading

MAX_PAGES = 100
MAX_EDGE_PT = 5000
MAX_PIXELS_PAGE = 4_000_000
MAX_PIXELS_TOTAL = 150_000_000
MEM_LIMIT = 1 << 30
TIMEOUTS = {"count": 10, "thumbs": 60, "split": 60, "text": 60}
MAX_TEXT_CHARS = 200_000
XLSX_LIMITS = (10, 5000, 40)                # sheets, rows, columns
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_SLOTS = threading.BoundedSemaphore(2)      # at most two child processes (1 GB each) at once per web process


class PdfSandboxError(Exception):
    """Safe message for the user (Vietnamese)."""


# ---------------------------------------------------------------- parent side
def _run(op: str, data: bytes, timeout: float | None = None, **args) -> dict:
    what = "file" if op == "text" else "file PDF"     # the text op also reads docx / xlsx
    req = json.dumps({"op": op, "args": args, "pdf": base64.b64encode(data).decode()})
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}      # no secrets from the web process
    try:
        with _SLOTS:
            p = subprocess.run([sys.executable, "-I", __file__], input=req.encode(), capture_output=True, env=env,
                               timeout=TIMEOUTS[op] if timeout is None else timeout)
    except subprocess.TimeoutExpired:
        raise PdfSandboxError(f"Xử lý {what} quá thời gian cho phép.") from None
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise PdfSandboxError(f"Không đọc được {what} (file hỏng hoặc quá nặng).") from None
    if not out.get("ok"):
        raise PdfSandboxError(str(out.get("error") or f"Không đọc được {what}."))
    return out


def page_count(data: bytes, timeout: float | None = None) -> int:
    return _run("count", data, timeout)["pages"]


def render_thumbs(data: bytes, sizes: tuple[int, ...] = (160, 900), timeout: float | None = None) -> list[list[bytes]]:
    """Per page, one JPEG per size (width in px), in the order of `sizes`."""
    out = _run("thumbs", data, timeout, sizes=list(sizes))
    return [[base64.b64decode(x) for x in page] for page in out["thumbs"]]


def split(data: bytes, ranges: list[tuple[int, int]], timeout: float | None = None) -> list[bytes]:
    """1-based inclusive page ranges -> one PDF per range."""
    out = _run("split", data, timeout, ranges=[list(r) for r in ranges])
    return [base64.b64decode(x) for x in out["files"]]


def extract_text(data: bytes, mime: str, timeout: float | None = None) -> dict:
    """{"text", "pages" (PDF only, else None), "truncated"} of a PDF / docx / xlsx, read in the child process."""
    if mime != "application/pdf":
        from .xlsx_io import XlsxError, guard_zip
        try:
            guard_zip(data)             # before the child: the zip sizes are checked without parsing anything
        except XlsxError as exc:
            raise PdfSandboxError(str(exc)) from None
        except Exception:  # noqa: BLE001 — zipfile raises NotImplementedError / UnicodeDecodeError on odd archives
            raise PdfSandboxError("File không đúng định dạng.") from None
    out = _run("text", data, timeout, mime=mime)
    return {"text": out["text"], "pages": out.get("pages"), "truncated": bool(out.get("truncated"))}


# ----------------------------------------------------------------- child side
def _text_of(raw: bytes, mime: str) -> dict:
    import io
    import unicodedata
    parts, pages = [], None
    if mime == "application/pdf":
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(raw)
        except pdfium.PdfiumError:
            raise PdfSandboxError("File hỏng, có mật khẩu hoặc không đúng định dạng.") from None
        pages = len(pdf)
        for i in range(min(pages, MAX_PAGES)):
            parts.append(pdf[i].get_textpage().get_text_range())
        truncated = pages > MAX_PAGES
    elif mime == _DOCX:
        import docx
        d = docx.Document(io.BytesIO(raw))
        parts = [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
        truncated = False
    else:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        sheets, rows, cols = XLSX_LIMITS
        truncated = len(wb.worksheets) > sheets
        for ws in wb.worksheets[:sheets]:
            for n, row in enumerate(ws.iter_rows(max_col=cols, values_only=True)):
                if n >= rows:
                    truncated = True
                    break
                parts.append(" ".join(str(v) for v in row if v is not None))
    text = unicodedata.normalize("NFC", "\n".join(parts)).replace("\x00", "")      # PostgreSQL text rejects NUL
    return {"text": text[:MAX_TEXT_CHARS], "pages": pages, "truncated": truncated or len(text) > MAX_TEXT_CHARS}


def _open(pdfium, raw: bytes):
    try:
        pdf = pdfium.PdfDocument(raw)
    except pdfium.PdfiumError as e:
        if getattr(e, "err_code", None) == 4:
            raise PdfSandboxError("File PDF có mật khẩu, không xử lý được.") from None
        raise PdfSandboxError("File PDF hỏng hoặc không đúng định dạng.") from None
    n = len(pdf)
    if n < 1:
        raise PdfSandboxError("File PDF không có trang nào.")
    if n > MAX_PAGES:
        raise PdfSandboxError(f"File PDF có {n} trang, vượt giới hạn {MAX_PAGES} trang.")
    for i in range(n):
        w, h = pdf[i].get_size()
        if not (0 < w <= MAX_EDGE_PT and 0 < h <= MAX_EDGE_PT):
            raise PdfSandboxError(f"Trang {i + 1} có khổ giấy bất thường.")
    return pdf


def _child_main() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEM_LIMIT, MEM_LIMIT))
    except (ImportError, ValueError, OSError):
        pass  # non-Linux: timeout still applies
    what = "file PDF"     # the text op also reads docx / xlsx
    try:
        import io

        import pypdfium2 as pdfium
        req = json.loads(sys.stdin.read())
        args = req["args"]
        if req["op"] == "text":
            what = "file"
            sys.stdout.write(json.dumps({"ok": True, **_text_of(base64.b64decode(req["pdf"]), args["mime"])}))
            return
        pdf = _open(pdfium, base64.b64decode(req["pdf"]))
        n = len(pdf)
        if req["op"] == "count":
            out = {"pages": n}
        elif req["op"] == "thumbs":
            sizes = sorted(args["sizes"], reverse=True)
            total, thumbs = 0, []
            for i in range(n):
                w, h = pdf[i].get_size()
                px = int(sizes[0] * h * sizes[0] / w)
                total += px
                if px > MAX_PIXELS_PAGE or total > MAX_PIXELS_TOTAL:
                    raise PdfSandboxError("Ảnh thu nhỏ quá lớn, không tạo được.")
                big = pdf[i].render(scale=sizes[0] / w).to_pil().convert("RGB")     # render once, shrink for the other sizes
                row = {}
                for width in sizes:
                    img = big if width == sizes[0] else big.resize((width, max(1, round(big.height * width / big.width))))
                    buf = io.BytesIO()
                    img.save(buf, "JPEG", quality=80)
                    row[width] = base64.b64encode(buf.getvalue()).decode()
                thumbs.append([row[x] for x in args["sizes"]])
            out = {"thumbs": thumbs}
        elif req["op"] == "split":
            files = []
            for a, b in args["ranges"]:
                if not (1 <= a <= b <= n):
                    raise PdfSandboxError(f"Khoảng trang {a}-{b} không hợp lệ (file có {n} trang).")
                new = pdfium.PdfDocument.new()
                new.import_pages(pdf, list(range(a - 1, b)))
                if len(new) != b - a + 1:
                    raise PdfSandboxError("Tách trang không đủ số trang.")
                buf = io.BytesIO()
                new.save(buf)
                files.append(base64.b64encode(buf.getvalue()).decode())
            out = {"files": files}
        else:
            raise PdfSandboxError("Thao tác không hợp lệ.")
        out["ok"] = True
    except PdfSandboxError as e:
        out = {"ok": False, "error": str(e)}
    except MemoryError:
        out = {"ok": False, "error": "File quá nặng để xử lý." if what == "file" else "File PDF quá nặng để xử lý."}
    except Exception:  # never leak a stack trace
        out = {"ok": False, "error": f"Không xử lý được {what}."}
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    _child_main()
