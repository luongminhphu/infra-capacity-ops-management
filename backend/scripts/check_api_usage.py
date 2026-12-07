"""Static check: frontend code calls the API only through the generated library (frontend/js/api_client.js).

usage: python scripts/check_api_usage.py [file.js ...]   (no files = every file under frontend/js + index.html)
Exit 1 and one line per problem when a file:
  - calls apiRequest / apiCached / uiDownload, uses API_BASE or writes an /api path by hand,
  - calls a flat helper api.<fn>( from js/api.js instead of api.<group>.<fn>(,
  - calls api.<group>.<fn> that the library does not have,
  - passes encodeURIComponent(...) to a library call (the library encodes path parameters itself).
"""
import re
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
CLIENT = FRONTEND / "js" / "api_client.js"

# The library's own core may talk to the API directly. Everything else listed here is one line, with the reason.
CORE = {"js/api.js", "js/api_client.js", "js/owner_scope.js"}
ALLOWED_LINES = {
    "js/ui.js": [r"async function uiDownload\(", r"await fetch\(url"],                     # defines uiDownload
    "index.html": [r'href="/api/auth/oidc/login"', r'placeholder="/gestioip/api/api\.cgi"'],                                         # static SSO link
    "js/app.js": [r"/api/auth/oidc/login"],                                                 # SSO redirect
    "js/views/passkey.js": [r"<code>PUBLIC_URL/api/auth/oidc/callback</code>"],              # help text
    "js/views/spend_admin.js": [r"https://discord\.com/api/webhooks/"],                     # placeholder URL
}
DIRECT = re.compile(r"\b(apiRequest|apiCached|uiDownload)\(|\bAPI_BASE\b|/api[/'\"`$]")
CALL = re.compile(r"\bapi\.(\w+)(?:\.(\w+))?")


def library() -> dict:
    lib, ns = {}, None
    for line in CLIENT.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*api\.(\w+) = \{", line)
        if m:
            ns = lib.setdefault(m.group(1), set())
            continue
        m = re.match(r"\s*'(\w+)': _apiFn\(", line)
        if m and ns is not None:
            ns.add(m.group(1))
    return lib


def problems(rel: str, text: str, lib: dict) -> list:
    out = []
    allowed = [re.compile(p) for p in ALLOWED_LINES.get(rel, [])]
    for no, line in enumerate(text.splitlines(), 1):
        where = f"{rel}:{no}"
        if DIRECT.search(line) and not any(a.search(line) for a in allowed):
            out.append(f"{where}: gọi API trực tiếp — dùng api.<nhóm>.<hàm>(…) / .url / .download")
        for m in CALL.finditer(line):
            ns, fn = m.group(1), m.group(2)
            if ns not in lib:
                if line[m.end():m.end() + 1] == "(":
                    out.append(f"{where}: api.{ns}( là hàm phẳng cũ — dùng api.<nhóm>.<hàm>")
                continue
            if fn and fn not in lib[ns]:
                out.append(f"{where}: api.{ns}.{fn} không có trong thư viện")
            if fn and "encodeURIComponent(" in line[m.end():]:
                out.append(f"{where}: thư viện tự mã hoá tham số đường dẫn — bỏ encodeURIComponent")
    return out


def main(argv: list) -> int:
    lib = library()
    files = [Path(a).resolve() for a in argv] or sorted((FRONTEND / "js").rglob("*.js")) + [FRONTEND / "index.html"]
    found = []
    for f in files:
        rel = f.relative_to(FRONTEND).as_posix()
        if rel in CORE:
            continue
        found += problems(rel, f.read_text(encoding="utf-8"), lib)
    print("\n".join(found) or "OK")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
