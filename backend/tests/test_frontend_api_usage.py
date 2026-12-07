"""Rule 13: the frontend reaches the backend only through the generated library (api.<group>.<fn>)."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_api_usage.py"
_spec = importlib.util.spec_from_file_location("check_api_usage", SCRIPT)
chk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chk)


def test_frontend_uses_only_the_api_library():
    lib = chk.library()
    files = sorted((chk.FRONTEND / "js").rglob("*.js")) + [chk.FRONTEND / "index.html"]
    found = []
    for f in files:
        rel = f.relative_to(chk.FRONTEND).as_posix()
        if rel not in chk.CORE:
            found += chk.problems(rel, f.read_text(encoding="utf-8"), lib)
    assert not found, "\n".join(found)


def test_checker_catches_direct_calls():
    lib = {"spend": {"getOpex"}}
    bad = [
        "apiRequest('/spend/opex')",
        "uiDownload(`/api/x`)",
        "fetch('/api/spend/opex')",
        "api.getLatestData()",
        "api.spend.missingFn(code)",
        "api.spend.getOpex(encodeURIComponent(code))",
    ]
    for line in bad:
        assert chk.problems("js/views/x.js", line, lib), line
    assert not chk.problems("js/views/x.js", "api.spend.getOpex(code, { query: { a: 1 } })", lib)
