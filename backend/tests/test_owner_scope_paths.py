"""Every API route that takes the owner filter (scope.owner_scope_query) must be in frontend/js/owner_scope.js
OWNER_SCOPED_PATHS, or the browser never sends the filter and the page silently shows every system (found by graphify:
Máy chủ Dell (OME) ignored the filter)."""
import re
from pathlib import Path

from app.main import app
from app.scope import owner_scope_query

JS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "owner_scope.js"


def _js_patterns():
    block = re.search(r"OWNER_SCOPED_PATHS = \[(.*?)\];", JS.read_text(encoding="utf-8"), re.S).group(1)
    return [re.compile(m.replace("\\/", "/")) for m in re.findall(r"/(\^.*?)/(?=[,\s\]]|$)", block)]


def _takes_owner_filter(dep) -> bool:
    return any(d.call is owner_scope_query or _takes_owner_filter(d) for d in dep.dependencies)


def test_every_owner_scoped_route_gets_the_filter_from_the_browser():
    pats = _js_patterns()
    assert len(pats) >= 10
    scoped = sorted({r.path for r in app.routes if getattr(r, "dependant", None) is not None and _takes_owner_filter(r.dependant)
                     and r.path.startswith("/api/")})
    missing = [p for p in scoped if not any(rx.match(re.sub(r"\{[^}]+\}", "x", p[len("/api"):])) for rx in pats)]
    assert scoped and not missing, f"owner-scoped routes the browser never filters: {missing}"
    assert any(rx.match("/hardware?status=bad") for rx in pats) and any(rx.match("/dr/clients/vm1") for rx in pats)
