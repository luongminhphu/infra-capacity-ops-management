"""ND-3: "Nhân bản" of Opex, Capex and quote requests. The pure `…CloneOf` helpers run in node on real GET payloads,
and the body built from their result must be accepted by the create API."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from test_spend_opex import _cat_id, app_, editor  # noqa: F401  (fixtures)

JS = Path(__file__).resolve().parents[2] / "frontend" / "js"


def _fn(file: str, name: str) -> str:
    src = (JS / file).read_text(encoding="utf-8")
    start = src.index(f"function {name}(")
    return src[start:src.index("\n}\n", start) + 3]


def _run(code: str, *args):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not on PATH")
    call = _fn("ui.js", "uiCloneName") + _fn("views/spend.js", "spActiveId") + code + f"console.log(JSON.stringify(run(...{json.dumps(args)})))"
    return json.loads(subprocess.run([node, "-e", call], capture_output=True, text=True, check=True).stdout)


def _ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_opex_clone(editor):
    meta = _ok(editor.get("/api/spend/meta"))
    periods = [{"startDate": "2026-07-01", "endDate": "2026-12-31", "amountNet": 100, "vatPct": 8, "amountVat": 8},
               {"startDate": "2027-01-01", "endDate": "2027-06-30", "amountNet": 200, "vatPct": 10, "amountVat": 20}]
    src = _ok(editor.post("/api/spend/opex", json={
        "categoryId": _cat_id(), "title": "x" * 255, "vendorName": "NCC A", "startDate": "2026-07-01", "endDate": "2027-06-30",
        "amountNet": 0, "ownerName": "An", "poRef": "PO-1", "contractRef": "HD-1", "periods": periods,
        "assets": [{"serial": "SN123456"}]}))
    before = _ok(editor.get(f"/api/spend/opex/{src['code']}"))
    clone = _run(_fn("views/spend.js", "spCloneOf") + "const run = spCloneOf;", before, meta)
    assert set(clone) == {"categoryId", "title", "description", "vendorName", "billingCycle", "amountNet", "vatPct",
                          "costCenterId", "ownerName", "ownerEmail", "status"}
    assert (clone["amountNet"], clone["vatPct"], clone["status"]) == (300, 10, "planned")
    assert len(clone["title"]) == 255 and clone["title"].endswith(" (bản sao)")
    off = {**meta, "categories": [{**c, "active": False} for c in meta["categories"]]}
    assert _run(_fn("views/spend.js", "spCloneOf") + "const run = spCloneOf;", before, off)["categoryId"] is None
    body = {k: v for k, v in clone.items() if v is not None}
    new = _ok(editor.post("/api/spend/opex", json={**body, "startDate": "2027-07-01", "endDate": "2028-06-30"}))
    assert new["code"] != src["code"] and new["status"] == "planned" and new["assets"] == []
    assert _ok(editor.get(f"/api/spend/opex/{src['code']}")) == before


def test_capex_clone_keeps_quantity(editor):
    meta = _ok(editor.get("/api/spend/meta"))
    src = _ok(editor.post("/api/spend/capex", json={"name": "Mở rộng PROD", "goLiveDate": "2026-05-01", "items": [
        {"categoryId": _cat_id(), "description": "Máy chủ", "vendorName": "NCC A", "quantity": 3, "amountNet": 900,
         "coverageYears": 3, "startDate": "2026-06-01", "renewalPct": 10}]}))
    before = _ok(editor.get(f"/api/spend/capex/{src['code']}"))
    clone = _run(_fn("views/spend_capex.js", "cpxBodyOf") + _fn("views/spend_capex.js", "cpxCloneOf") + "const run = cpxCloneOf;", before, meta)
    assert set(clone) == {"name", "description", "costCenterId", "ownerName", "items", "fiscalYear", "goLiveDate"}
    assert clone["fiscalYear"] is None and clone["goLiveDate"] is None
    assert set(clone["items"][0]) == {"categoryId", "description", "vendorName", "quantity", "amountNet", "vatPct",
                                      "coverageYears", "renewalPct", "renewalAmount"}
    new = _ok(editor.post("/api/spend/capex", json={**clone, "goLiveDate": "2027-01-15"}))     # the user fills the go-live date
    assert new["code"] != src["code"] and new["status"] == "draft"
    assert (new["items"][0]["quantity"], new["items"][0]["amountNet"], new["amountNet"]) == (3, 900, 900)
    assert _ok(editor.get(f"/api/spend/capex/{src['code']}")) == before

    # edit path: the body rebuilt by cpxBodyOf keeps the quantity
    body = _run(_fn("views/spend_capex.js", "cpxBodyOf") + "const run = cpxBodyOf;", new, True)
    saved = _ok(editor.put(f"/api/spend/capex/{new['code']}", json={**body, "rowVersion": new["rowVersion"]}))
    assert saved["items"][0]["quantity"] == 3


def test_quote_clone(editor):
    src = _ok(editor.post("/api/spend/quotes", json={"title": "Cáp FL9", "workstream": "network", "description": "Phạm vi",
                                                     "estimateAmount": 5000, "minQuotes": 4}))
    before = _ok(editor.get(f"/api/spend/quotes/{src['code']}"))
    clone = _run(_fn("views/spend_quote.js", "qtCloneOf") + "const run = qtCloneOf;", before)
    assert set(clone) == {"title", "workstream", "description", "estimateAmount", "minQuotes"}
    new = _ok(editor.post("/api/spend/quotes", json=clone))
    assert new["code"] != src["code"]
    assert (new["title"], new["minQuotes"], new["estimateAmount"], new["capex"]) == ("Cáp FL9 (bản sao)", 4, 5000, None)
    assert _ok(editor.get(f"/api/spend/quotes/{src['code']}")) == before
