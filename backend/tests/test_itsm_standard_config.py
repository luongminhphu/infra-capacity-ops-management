"""Procurement M-02: a server configuration of a checked vendor quote becomes the standard host of next year's plan."""
import datetime as dt

import pytest

from app.itsm import annual, standard_config as sc
from app.solution import service as quotes
from test_annual_plan import _seed_clusters
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)
from test_spend_opex import _login, admin, app_, editor  # noqa: F401  (fixtures)

CPU, RAM = "2 × Intel Xeon Gold 6526Y 2.8G, 16C/32T", "512 GB (16 × 32GB RDIMM)"


def _quote(db, *, qty=4, basis="per_unit", cur="USD", state="checked", ram=RAM, cpu=CPU, prices=(10000, 2000, 900), cat="server"):
    """A server configuration: hw line, support line, subscription line (amounts as the config's price_basis says)."""
    hw, sup, sub = prices
    item = lambda pn, p, cls, **kw: {"pn": pn, "desc": pn, "qty": 1, "price": p, "total": p, "costClass": cls, **kw}  # noqa: E731
    parsed = {"projectName": "Q", "currency": cur, "configs": [{
        "title": "R770", "category": cat, "qty": qty, "qtyMode": "per_unit", "priceBasis": basis,
        "summary": [["CPU", cpu], ["RAM", ram]],
        "items": [item("hw", hw, "hw"), item("sup", sup, "support", termMonths=60), item("sub", sub, "subscription", termMonths=36)]}]}
    q = quotes.create(db, parsed, file_name="q.xlsx", user="t")
    q.state, q.quote_no = state, "Q-1"
    db.commit()
    return quotes._load(db, q)[0][0].id


def test_unit_price_per_unit_and_total_basis_and_license_split(db):  # noqa: F811
    a = sc.standard_profile(db, _quote(db, qty=4, basis="per_unit"), 26000)      # lines are for ONE machine
    assert (a["sockets"], a["coresPerSocket"], a["ramGB"]) == (2, 16, 512)
    assert a["unitPrice"] == (10000 + 2000) * 26000 == 312_000_000               # subscription 900 apart
    assert a["licenseExcluded"] == 900 * 26000 and a["fxRate"] == 26000 and a["quoteCode"] == "Q-1"
    b = sc.standard_profile(db, _quote(db, qty=4, basis="total", prices=(40000, 8000, 3600)), 26000)   # lines are for all 4
    assert (b["unitPrice"], b["licenseExcluded"]) == (312_000_000, 900 * 26000)


def test_vnd_quote_needs_no_rate_and_usd_needs_one(db):  # noqa: F811
    v = sc.standard_profile(db, _quote(db, cur="VND", prices=(400_000_000, 0, 50_000_000), qty=1), None)
    assert (v["unitPrice"], v["fxRate"], v["fxDate"]) == (400_000_000, None, None)
    cid = _quote(db)
    for bad in (None, 0, "x", -5):
        with pytest.raises(sc.Invalid, match="tỷ giá"):
            sc.standard_profile(db, cid, bad)


def test_invalid_sources(db):  # noqa: F811
    with pytest.raises(sc.Invalid, match="RAM"):
        sc.standard_profile(db, _quote(db, ram="n/a"), 26000)
    with pytest.raises(sc.Invalid, match="chưa được kiểm tra"):
        sc.standard_profile(db, _quote(db, state="read"), 26000)
    with pytest.raises(sc.Invalid, match="máy chủ"):
        sc.standard_profile(db, _quote(db, cat="storage"), 26000)
    with pytest.raises(sc.Invalid, match="không còn"):
        sc.standard_profile(db, 99999, 26000)
    ok = _quote(db)
    assert [o["configId"] for o in sc.options(db)].count(ok) == 1 and len(sc.options(db)) == 1     # only checked server configs with CPU / RAM


def test_apply_changes_hosts_survives_form_save_and_snapshot(db):  # noqa: F811
    now = dt.datetime.utcnow().replace(microsecond=0)
    _seed_clusters(db, now, [("vc1", "PROD", 2)])
    year = now.year
    before = annual.build(db, year, now)["forecast"]
    small = sc.standard_profile(db, _quote(db, cpu="1 × Xeon 8C/16T", ram="128 GB (4 × 32GB)"), 26000)
    assert (small["sockets"], small["coresPerSocket"], small["ramGB"]) == (1, 8, 128)
    inp = annual.inputs(db, year + 1)
    annual.save_inputs(db, year + 1, sc.apply(inp["params"], small), inp["projects"], "t")
    db.commit()
    d = annual.build(db, year, now)
    node = d["forecast"]["node"]
    assert (node["sockets"], node["coresPerSocket"], node["ramGB"], node["unitPrice"]) == (1, 8, 128, small["unitPrice"])
    assert d["forecast"]["totals"]["nodes"] > before["totals"]["nodes"]                       # smaller host → more hosts
    assert d["forecast"]["totals"]["amount"] == d["forecast"]["totals"]["nodes"] * small["unitPrice"]
    # the page sends the form back (with standardConfig carried by itsm.js): the key is kept
    params, _ = annual.clean_inputs({"params": {**{k: "" if v is None else str(v) for k, v in d["inputs"]["params"].items() if k != "standardConfig"},
                                                "standardConfig": d["inputs"]["params"]["standardConfig"]}, "projects": []})
    assert params["standardConfig"] == {"id": small["standardConfigId"], "fxRate": 26000.0, "fxDate": small["fxDate"], "title": "R770",
                                        "quoteCode": "Q-1", "unitPrice": small["unitPrice"], "sockets": 1, "coresPerSocket": 8, "ramGB": 128}
    snap = annual.push(db, d, "t")
    assert snap["profile"] == {"sockets": 1, "coresPerSocket": 8, "ramGB": 128, "unitPrice": small["unitPrice"]}
    assert snap["standardConfig"]["id"] == small["standardConfigId"]
    pcts = snap["clusterPct"]["PROD"]
    assert set(pcts) == {"cpuPct", "ramPct", "cpuPctAfter", "ramPctAfter"}
    assert annual.inputs(db, year + 1)["pushed"]["profile"] == snap["profile"]


def test_status_detects_price_change_and_deletion(db):  # noqa: F811
    cid = _quote(db)
    std = sc.apply({}, sc.standard_profile(db, cid, 26000))["standardConfig"]
    assert sc.status(db, std)["state"] == "ok" and sc.status(db, None)["state"] == "none"
    line = db.query(quotes.VendorQuoteLine).filter_by(config_id=cid, pn="hw").one()
    line.total_minor += 100_00
    db.commit()
    assert sc.status(db, std) == {"state": "changed", "unitPriceNow": std["unitPrice"] + 100 * 26000}
    db.query(quotes.VendorQuote).delete()
    db.query(quotes.VendorQuoteConfig).delete()
    db.commit()
    assert sc.status(db, std)["state"] == "missing"


def test_routes_admin_only_and_apply(app_, admin, editor):  # noqa: F811
    from app.database import SessionLocal
    from app.spend.fiscal import today_vn
    db = SessionLocal()
    cid = _quote(db)
    db.close()
    py = today_vn().year + 1
    url = f"/api/itsm/annual/{py}/standard-config"
    assert editor.post(url, json={"configId": cid, "fxRate": 26000}).status_code == 403
    assert editor.get(url + "/options").status_code == 403
    assert admin.post(url, json={"configId": cid}).status_code == 422                 # USD without a rate
    assert admin.post(url, json={"configId": 0, "fxRate": 26000}).status_code == 422
    assert [o["configId"] for o in admin.get(url + "/options").json()["items"]] == [cid]
    r = admin.post(url, json={"configId": cid, "fxRate": 26000})
    assert r.status_code == 200
    p = r.json()["inputs"]["params"]
    assert (p["unitPrice"], p["standardConfig"]["id"]) == (312_000_000, cid)
    assert admin.get(url).json()["state"] == "ok" and admin.get(url).json()["standardConfig"]["unitPrice"] == 312_000_000
    nobody = _login(app_, "nobody1")                                                   # G6: no Chi phí role -> state only, no price
    got = nobody.get(url)
    assert got.status_code == 200 and got.json() == {"state": "ok"}
    for bad in ("NaN", "Infinity", 50, 999, 100001, "x"):                              # G7: rate outside 1.000 - 100.000 -> 422
        assert admin.post(url, json={"configId": cid, "fxRate": bad}).status_code == 422, bad
    assert admin.post(url, json={"configId": cid, "fxRate": 1000}).status_code == 200


def test_hand_edit_after_apply_drops_standard_and_limits(db):  # noqa: F811  (G2 / G7)
    cid = _quote(db)
    std = sc.standard_profile(db, cid, 26000)
    p = sc.apply({}, std)
    assert annual.clean_inputs({"params": {k: str(v) if k != "standardConfig" else v for k, v in p.items()}})[0]["standardConfig"]["sockets"] == 2
    edited = {**{k: str(v) for k, v in p.items() if k != "standardConfig"}, "standardConfig": p["standardConfig"], "sockets": "2", "coresPerSocket": "32"}
    assert "standardConfig" not in annual.clean_inputs({"params": edited})[0]                      # 2 x 32C is not the quoted 2 x 16C
    forged = {**{k: str(v) for k, v in p.items() if k != "standardConfig"}, "standardConfig": {**p["standardConfig"], "unitPrice": 10 ** 14}}
    with pytest.raises(ValueError):
        annual.clean_inputs({"params": forged})
    huge = _quote(db, prices=(10 ** 14, 0, 0), cur="VND", qty=1)
    with pytest.raises(sc.Invalid, match="giới hạn"):
        sc.standard_profile(db, huge, None)


def test_demo_seed_gives_a_usable_standard_host(db):  # noqa: F811
    quotes.seed_demo(db)
    quotes.seed_demo(db)                                                     # only while no quote exists
    db.commit()
    [o] = sc.options(db)
    p = sc.standard_profile(db, o["configId"], 26000)
    assert (p["sockets"], p["coresPerSocket"], p["ramGB"], p["unitPrice"], p["licenseExcluded"]) == (2, 16, 512, 17_000 * 26000, 900 * 26000)
