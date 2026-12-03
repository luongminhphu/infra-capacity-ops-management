"""Untrusted-PDF operations (count / thumbnails / split) run in a child process.

The child is this same file run as a script (`python -I pdf_sandbox.py`): it imports only the
stdlib + pypdfium2, has RLIMIT_AS set and is killed on timeout, so a malformed PDF can crash
or hang PDFium without touching the web process. Callers only see PdfSandboxError (Vietnamese,
no stack trace).
"""
import base64
import json
import subprocess
import sys

MAX_PAGES = 100
MAX_EDGE_PT = 5000
MAX_PIXELS_PAGE = 4_000_000
MAX_PIXELS_TOTAL = 150_000_000
MEM_LIMIT = 1 << 30
TIMEOUTS = {"count": 10, "thumbs": 60, "split": 60}


class PdfSandboxError(Exception):
    """Safe message for the user (Vietnamese)."""


# ---------------------------------------------------------------- parent side
def _run(op: str, data: bytes, timeout: float | None = None, **args) -> dict:
    req = json.dumps({"op": op, "args": args, "pdf": base64.b64encode(data).decode()})
    try:
        p = subprocess.run([sys.executable, "-I", __file__], input=req.encode(), capture_output=True,
                           timeout=TIMEOUTS[op] if timeout is None else timeout)
    except subprocess.TimeoutExpired:
        raise PdfSandboxError("Xử lý PDF quá thời gian cho phép.") from None
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise PdfSandboxError("Không đọc được file PDF (file hỏng hoặc quá nặng).") from None
    if not out.get("ok"):
        raise PdfSandboxError(str(out.get("error") or "Không đọc được file PDF."))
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


# ----------------------------------------------------------------- child side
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
    try:
        import io

        import pypdfium2 as pdfium
        req = json.loads(sys.stdin.read())
        args = req["args"]
        pdf = _open(pdfium, base64.b64decode(req["pdf"]))
        n = len(pdf)
        if req["op"] == "count":
            out = {"pages": n}
        elif req["op"] == "thumbs":
            total, thumbs = 0, []
            for i in range(n):
                w, h = pdf[i].get_size()
                row = []
                for width in args["sizes"]:
                    scale = width / w
                    px = int(width * h * scale)
                    total += px
                    if px > MAX_PIXELS_PAGE or total > MAX_PIXELS_TOTAL:
                        raise PdfSandboxError("Ảnh thu nhỏ quá lớn, không tạo được.")
                    buf = io.BytesIO()
                    pdf[i].render(scale=scale).to_pil().convert("RGB").save(buf, "JPEG", quality=80)
                    row.append(base64.b64encode(buf.getvalue()).decode())
                thumbs.append(row)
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
        out = {"ok": False, "error": "File PDF quá nặng để xử lý."}
    except Exception:  # never leak a stack trace
        out = {"ok": False, "error": "Không xử lý được file PDF."}
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__":
    _child_main()
