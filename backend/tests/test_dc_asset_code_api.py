"""API of device kinds + asset-code rule (routers/dc_assets.py)."""
import datetime as dt

import pytest

from app.database import SessionLocal
from app.models import AppSetting, DcAsset, DcAssetKind
from app.racks.models import DcRack, DcSite
from test_spend_opex import _login, admin, app_  # noqa: F401  (fixtures)

B = "/api/assets/dc"


@pytest.fixture()
def clean(app_):  # noqa: F811
    def wipe():
        db = SessionLocal()
        for m in (DcAsset, DcRack, DcSite, DcAssetKind):
            db.query(m).delete()
        db.query(AppSetting).filter(AppSetting.key == "dc.asset_code.template").delete()
        db.commit()
        db.close()
    wipe()
    yield
    wipe()


def test_kinds_crud_and_permissions(app_, admin, clean):  # noqa: F811
    viewer = _login(app_, "viewer1")
    r = viewer.get(f"{B}/kinds").json()
    assert r["template"] == r["defaultTemplate"] and {k["code"] for k in r["kinds"]} >= {"SW", "SR"} and r["tokens"]
    assert isinstance(r["sites"], list)
    assert viewer.post(f"{B}/kinds", json={}).status_code == 403
    new = {"name": "UPS", "grp": "pwr", "category": "other", "keywords": "ups"}
    assert admin.post(f"{B}/kinds", json={"code": "up", **new}).json()["code"] == "UP"
    assert admin.post(f"{B}/kinds", json={"code": "UP", **new}).status_code == 400
    assert admin.put(f"{B}/kinds/UP", json={**new, "name": "UPS 2"}).json()["name"] == "UPS 2"
    db = SessionLocal()
    db.add(DcAsset(asset_key="tag:X", device_id="x", category="other", kind="UP", qty=1))
    db.commit()
    db.close()
    assert admin.delete(f"{B}/kinds/UP").status_code == 409
    db = SessionLocal()
    db.query(DcAsset).delete()
    db.commit()
    db.close()
    assert admin.delete(f"{B}/kinds/UP").status_code == 200


def test_rule_asset_code_and_recode(app_, admin, clean):  # noqa: F811
    assert admin.put(f"{B}/asset-code-rule", json={"template": "{bad}"}).status_code == 400
    assert admin.put(f"{B}/asset-code-rule", json={"template": "{site}-{type}-{sn4}"}).json()["template"] == "{site}-{type}-{sn4}"
    assert admin.put(f"{B}/asset-code-rule", json={"template": ""}).json()["template"] == "{site}-{group}-{year}-{type}-{sn4}"
    db = SessionLocal()
    site = DcSite(code="HO", name="Head office")
    db.add(site)
    db.flush()
    rack = DcRack(name="R1", site_id=site.id, u_count=42)
    db.add(rack)
    db.flush()
    a = DcAsset(asset_key="tag:Z", device_id="z", category="network", serial="ABY03C", serial_key="ABY03C", qty=1, rack_id=rack.id)
    db.add(a)
    db.commit()
    aid, rid = a.id, rack.id
    db.close()
    body = {"kind": "sw", "serial": "ab-y03c", "acquiredOn": "01/03/2026"}
    r = admin.post(f"{B}/asset-code", json={**body, "id": aid}).json()
    assert (r["code"], r["site"], r["siteFrom"], r["suffixed"]) == ("HO-NET-2026-SW-Y03C", "HO", "rack", False)
    r = admin.post(f"{B}/asset-code", json={**body, "siteCode": "ho"}).json()
    assert (r["code"], r["siteFrom"]) == ("HO-NET-2026-SW-Y03C", "form")
    r = admin.post(f"{B}/asset-code", json=body).json()
    assert r["code"] is None and r["missing"] == ["địa điểm (Site)"]
    assert admin.post(f"{B}/asset-code", json={**body, "siteCode": "ZZ"}).status_code == 400
    # recode: dry run writes nothing, apply writes, second dry run is empty
    admin.put(f"{B}/kinds/SW", json={"name": "Switch", "grp": "NET", "category": "network"})
    db = SessionLocal()
    db.query(DcAsset).filter(DcAsset.id == aid).update({"kind": "SW", "acquired_on": dt.date(2026, 3, 1)})
    db.commit()
    db.close()
    d = admin.post(f"{B}/recode", json={"dryRun": True}).json()
    assert d["total"] == 1 and d["changes"][0]["new"] == "HO-NET-2026-SW-Y03C"
    assert SessionLocal().get(DcAsset, aid).asset_tag in (None, "")
    for bad in ({"dryRun": False}, {"dryRun": False, "expect": 0}, {"dryRun": False, "expect": True}):
        assert admin.post(f"{B}/recode", json=bad).status_code == 409
    assert SessionLocal().get(DcAsset, aid).asset_tag in (None, "")
    assert admin.post(f"{B}/recode", json={"dryRun": False, "expect": 1}).json()["changed"] == 1
    assert SessionLocal().get(DcAsset, aid).asset_tag == "HO-NET-2026-SW-Y03C"
    assert admin.post(f"{B}/recode", json={"dryRun": True}).json()["changes"] == []
    assert rid


def test_apply_suggestions(app_, admin, clean):  # noqa: F811
    db = SessionLocal()
    db.add(DcAsset(asset_key="tag:S", device_id="s", category="server", qty=1))
    db.commit()
    db.close()
    row = admin.get(f"{B}/suggestions").json()["items"][0]
    assert (row["field"], row["new"]) == ("kind", "SR")
    body = {"items": [{k: row[k] for k in ("id", "field", "old", "new")}]}
    assert admin.post(f"{B}/suggestions/apply", json={**body, "dryRun": True}).json()["count"] == 1
    assert SessionLocal().query(DcAsset).one().kind is None
    assert admin.post(f"{B}/suggestions/apply", json={**body, "dryRun": False}).json()["updated"] == 1
    assert SessionLocal().query(DcAsset).one().kind == "SR"


def test_asset_code_form_site_replaces_saved(app_, admin, clean):  # noqa: F811
    db = SessionLocal()
    ho = DcSite(code="HO", name="Head office")
    db.add(ho)
    db.flush()
    a = DcAsset(asset_key="tag:Q", device_id="q", category="network", serial="ABY03C", serial_key="ABY03C", qty=1, site_id=ho.id)
    db.add(a)
    db.commit()
    aid = a.id
    db.close()
    body = {"id": aid, "kind": "sw", "serial": "ab-y03c", "acquiredOn": "01/03/2026"}
    assert admin.post(f"{B}/asset-code", json=body).json()["code"] == "HO-NET-2026-SW-Y03C"   # saved Site
    r = admin.post(f"{B}/asset-code", json={**body, "siteCode": ""}).json()                   # form cleared it
    assert r["code"] is None and r["missing"] == ["địa điểm (Site)"]


def test_asset_code_skips_taken_suffix(app_, admin, clean):  # noqa: F811
    db = SessionLocal()
    ho = DcSite(code="HO", name="Head office")
    db.add(ho)
    db.flush()
    kw = dict(category="network", qty=1)
    db.add_all([DcAsset(asset_key="tag:HO-NET-2026-SW-Y03C", asset_tag="HO-NET-2026-SW-Y03C", device_id="a", **kw),
                DcAsset(asset_key="sn:x:1:b", asset_tag="HO-NET-2026-SW-Y03C-2", device_id="b", **kw)])
    db.commit()
    db.close()
    r = admin.post(f"{B}/asset-code", json={"kind": "sw", "serial": "ab-y03c", "acquiredOn": "01/03/2026", "siteCode": "HO"}).json()
    assert (r["code"], r["suffixed"]) == ("HO-NET-2026-SW-Y03C-3", True)
