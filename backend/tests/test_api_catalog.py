"""API library core: closed public docs, catalog derived from the app, admin endpoints, generated JS client."""
import collections
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gen_api_client  # noqa: E402

from app import api_catalog  # noqa: E402


@pytest.fixture(scope="module")
def items():
    from app.main import app
    return api_catalog.build(app)


def _find(items, method, path):
    return next(i for i in items if i["method"] == method and i["path"] == path)


def test_public_docs_are_closed(app_):
    c = TestClient(app_)
    for p in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(p).status_code == 404, p


@pytest.mark.parametrize("path", ["/api/admin/api-catalog", "/api/admin/openapi.json"])
def test_admin_endpoints_access(app_, admin, path):
    assert TestClient(app_).get(path).status_code == 401
    assert _login(app_, "viewer1").get(path).status_code == 403
    r = admin.get(path)
    assert r.status_code == 200
    if path.endswith("catalog"):
        body = r.json()
        assert len(body["items"]) == len(api_catalog.build(app_)) and len(body["groups"]) == len(api_catalog.GROUPS)
    else:
        assert r.json()["paths"]["/api/admin/api-catalog"]["get"]


def test_every_route_has_a_known_group_and_access(items):
    assert len(items) > 550
    assert not [i for i in items if i["group"] not in api_catalog.GROUPS], "tag missing in api_catalog.GROUPS"
    assert not [i for i in items if not i["access"] or not i["ns"] or not i["jsName"]]


def test_every_route_has_a_vietnamese_summary(items):
    """Rule 13: a new endpoint states what it does, for the API library page."""
    bad = [f"{i['method']} {i['path']}" for i in items if not i["summary"] or len(i["summary"]) > 80]
    assert not bad, "Thêm summary=\"<tiếng Việt, ≤ 80 ký tự>\" vào decorator: " + ", ".join(bad[:20])


def test_js_names_unique_per_namespace(items):
    c = collections.Counter((i["ns"], i["jsName"]) for i in items)
    assert [k for k, n in c.items() if n > 1] == [], "add name=... on the decorator"


def test_access_is_derived_from_dependencies(items):
    assert _find(items, "GET", "/api/admin/api-catalog")["access"] == "admin"
    assert _find(items, "POST", "/api/auth/login")["access"] == "public"
    assert _find(items, "GET", "/api/auth/me")["access"] == "session"
    assert _find(items, "GET", "/api/owner/systems")["access"] == "owner"
    assert _find(items, "GET", "/api/spend/opex")["access"] == "spend:viewer"
    assert _find(items, "POST", "/api/spend/opex")["access"] == "spend:editor"
    assert _find(items, "POST", "/api/assets/dc/decision")["access"] == "other:_decider"
    assert _find(items, "GET", "/api/systems/coverage")["access"] in ("user", "owner_admin")
    assert _find(items, "GET", "/api/spend/opex")["feature"] == "spend"


def test_params_and_body_are_derived(items):
    q = _find(items, "GET", "/api/spend/opex/{code}")
    assert q["pathParams"] == ["code"]
    imp = _find(items, "POST", "/api/spend/import/preview")
    assert imp["body"] == "form" and {"name": "kind", "required": True} in imp["queryParams"]
    assert _find(items, "POST", "/api/spend/quotes")["body"] == "json"
    assert _find(items, "GET", "/api/health")["body"] == "none"


def test_client_on_disk_matches_generator(items):
    assert gen_api_client.OUT.read_text(encoding="utf-8") == gen_api_client.render(items), \
        "frontend/js/api_client.js is stale: run `cd backend && python scripts/gen_api_client.py`"


JS_HARNESS = r"""
const fs = require('fs');
const calls = [];
globalThis.API_BASE = '/api';
globalThis.api = {};
globalThis.apiRequest = (p, o) => { calls.push(['req', p, o]); return Promise.resolve(1); };
globalThis.apiCached = (p, o) => { calls.push(['cache', p, o]); return Promise.resolve(2); };
globalThis.ownerScopeApply = (u) => 'SCOPED:' + u;
globalThis.uiDownload = (u, o, n) => { calls.push(['dl', u, o, n]); return Promise.resolve(3); };
eval(fs.readFileSync(process.argv[1], 'utf8'));
const out = {};
const f = api.spend.getOpex;
out.qs = (f.url('A', { a: undefined, b: null, c: '', d: [1, 2] })).replace('SCOPED:/api/spend/opex/A', '');
out.enc = f.url('a/b').replace('SCOPED:/api/spend/opex/', '');
try { f.url(undefined); out.throws = false; } catch (e) { out.throws = e instanceof TypeError; }
try { f({}); out.throwsObj = false; } catch (e) { out.throwsObj = e instanceof TypeError; }
out.url = f.url('A');
(async () => {
  await api.spend.createOpex({ body: { x: 1 }, query: { q: 'z' } });
  await f('A', { cache: true });
  await api.spend.getOpex.download('A', { query: { fmt: 'pdf' } }, 'x.pdf');
  out.calls = calls;
  console.log(JSON.stringify(out));
})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_js_client_runtime(items):
    names = {(i["ns"], i["jsName"]) for i in items}
    assert ("spend", "getOpex") in names and ("spend", "createOpex") in names
    r = subprocess.run(["node", "-e", JS_HARNESS, str(gen_api_client.OUT)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["qs"] == "?c=&d=1&d=2"
    assert o["enc"] == "a%2Fb"
    assert o["throws"] is True and o["throwsObj"] is True
    assert o["url"] == "SCOPED:/api/spend/opex/A"
    post, cached, dl = o["calls"]
    assert post[1] == "/spend/opex?q=z" and post[2]["method"] == "POST" and post[2]["body"] == '{"x":1}'
    assert post[2]["headers"] == {"Content-Type": "application/json"}
    assert cached == ["cache", "/spend/opex/A", None]
    assert dl[1] == "/api/spend/opex/A?fmt=pdf" and dl[2] == {"method": "GET"} and dl[3] == "x.pdf"


JS_MISUSE = r"""
const fs = require('fs');
const calls = [];
globalThis.API_BASE = '/api';
globalThis.api = {};
globalThis.apiRequest = (p, o) => { calls.push([p, o]); return 1; };
globalThis.apiCached = (p, o) => { calls.push(['cache', p]); return 2; };
globalThis.ownerScopeApply = (u) => u;
globalThis.uiDownload = (u, o, n) => { calls.push([u, o, n]); return 3; };
eval(fs.readFileSync(process.argv[1], 'utf8'));
const g = api.spend.getOpex, c = api.spend.createOpex;
const bad = {
  optsNotPlain: () => g('A', new Date()),
  optsArray: () => g('A', []),
  payloadAsOpts: () => c({ name: 'x' }),
  extraArg: () => g('A', {}, 1),
  urlExtra: () => g.url('A', {}, 1),
  downloadExtra: () => g.download('A', {}, 'x.pdf', 1),
  downloadNameInOpts: () => g.download('A', 'x.pdf'),
  downloadNameNotString: () => g.download('A', {}, 5),
  cachePost: () => c({ cache: true }),
  cacheBody: () => g('A', { cache: true, body: {} }),
  emptyPathParam: () => g(''),
  queryObject: () => g('A', { query: { a: { b: 1 } } }),
  bodyDate: () => c({ body: new Date() }),
  bodyNumber: () => c({ body: 5 }),
};
const out = {};
for (const [k, f] of Object.entries(bad)) { try { f(); out[k] = 'no error'; } catch (e) { out[k] = e instanceof TypeError && e.message.includes('spend.') ? 'ok' : String(e); } }
const fd = new FormData(), bl = new Blob(['x']), us = new URLSearchParams('a=1');
c({ body: fd }); c({ body: bl }); c({ body: us }); c({ body: 'raw' }); c({ body: [1] }); g.download('A', { query: { f: 1 } }, 'x.pdf');
out.calls = calls.map(([p, o]) => [p, o && o.body === fd, o && o.body === bl, o && o.body === us, o && o.body, o && o.headers]);
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_js_client_rejects_misuse():
    r = subprocess.run(["node", "-e", JS_MISUSE, str(gen_api_client.OUT)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    calls = o.pop("calls")
    assert {k: v for k, v in o.items() if v != "ok"} == {}
    json_h = {"Content-Type": "application/json"}
    assert calls[0][1] and calls[0][5] is None                      # FormData untouched, no JSON header
    assert calls[1][2] and calls[1][5] is None                      # Blob
    assert calls[2][3] and calls[2][5] is None                      # URLSearchParams
    assert calls[3][4] == "raw" and calls[3][5] is None             # string
    assert calls[4][4] == "[1]" and calls[4][5] == json_h           # array -> JSON
    assert calls[5][0] == "/api/spend/opex/A?f=1" and calls[5][5] is None


def test_render_rejects_path_converter():
    with pytest.raises(SystemExit):
        gen_api_client.render([{"ns": "zz", "method": "GET", "path": "/api/x/{p:path}", "jsName": "f", "pathParams": ["p"]}])
