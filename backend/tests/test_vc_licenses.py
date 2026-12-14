import datetime as dt
from types import SimpleNamespace as NS

import pytest

from app.config import VCenterConfig
from app.vcenter import demo_generator, licenses

RAW = "AAAAA-BBBBB-CCCCC-DDDDD-AB12C"
MASKED = "XXXXX-XXXXX-XXXXX-XXXXX-AB12C"
ED = "esx.vsphere8EnterprisePlus.cpuPackageCoreLimited"
UUID = "uuid-1"


class StrictAM:
    def __init__(self, items=None, exc=None):
        self._items, self._exc = items, exc

    def QueryAssignedLicenses(self):
        if self._exc:
            raise self._exc
        return self._items

    def __getattr__(self, name):
        raise AssertionError(f"forbidden LicenseAssignmentManager.{name}")


class StrictLM:
    def __init__(self, lics, am):
        object.__setattr__(self, "licenses", lics)
        object.__setattr__(self, "licenseAssignmentManager", am)

    def __getattr__(self, name):
        raise AssertionError(f"forbidden LicenseManager.{name}")


def lic(key=RAW, ed=ED, total=64, used=10, exp=None):
    props = [NS(key="expirationDate", value=exp)] if exp else [NS(key="feature", value="x")]
    return NS(licenseKey=key, editionKey=ed, name="n", costUnit="core", total=total, used=used, properties=props, labels=[NS(key="k", value=key)])


def asg(eid, key=RAW, scope=UUID, ed=ED):
    return NS(entityId=eid, scope=scope, entityDisplayName="d-" + eid, assignedLicense=NS(licenseKey=key, editionKey=ed, properties=[]))


def content(lics, assigned, uuid=UUID, exc=None):
    return NS(licenseManager=StrictLM(lics, StrictAM(assigned, exc)), about=NS(instanceUuid=uuid))


HN = {"host-1": ("esx1", "C")}


def test_key_ident():
    assert licenses.key_ident(ED, RAW) == (f"{ED}:AB12C", "AB12C", False)
    assert licenses.key_ident(ED, MASKED) == licenses.key_ident(ED, " " + RAW.lower() + " ")
    assert licenses.key_ident("eval", "00000-00000-00000-00000-00000") == ("eval:eval", None, True)
    assert licenses.key_ident(ED, "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX") == (f"{ED}:masked", None, False)   # fully masked ≠ eval
    assert licenses.key_ident(ED, "*****-*****-*****-*****-*****") == (f"{ED}:masked", None, False)


def test_read_whitelist_filter_dedupe_and_no_raw_key():
    exp = dt.datetime(2027, 1, 2, 3, 4, 5)
    c = content([lic(exp=exp), lic()], [asg("host-1"), asg("host-1"), asg(UUID), asg("x-9"), asg("host-1", scope="other")])
    out = licenses.read(c, HN)
    assert len(out["licenses"]) == 1
    l0 = out["licenses"][0]
    assert set(l0) == {"keyId", "keyTail", "name", "editionKey", "costUnit", "total", "used", "expiresAt", "eval"}
    assert l0["expiresAt"] == "2027-01-02T03:04:05+00:00" and l0["keyId"] == f"{ED}:AB12C" and l0["eval"] is False
    assert [(a["entityId"], a["kind"], a["entityName"]) for a in out["assignments"]] == [
        ("host-1", "host", "esx1"), (UUID, "vcenter", "d-" + UUID), ("x-9", "other", "d-x-9")]
    assert "AAAAA" not in repr(out) and "BBBBB" not in repr(out)


def test_same_key_across_vcenters_and_masked_same_id():
    a = licenses.read(content([lic(RAW)], [], uuid="u1"), HN)
    b = licenses.read(content([lic(MASKED)], [], uuid="u2"), HN)
    assert a["licenses"][0]["keyId"] == b["licenses"][0]["keyId"]


def test_eval_detected_when_masked():
    out = licenses.read(content([lic("XXXXX-XXXXX-XXXXX-XXXXX-XXXXX", ed="eval")], []), HN)
    assert out["licenses"][0]["eval"] is True and out["licenses"][0]["keyTail"] is None


def test_query_error_raises():
    c = content([lic()], None, exc=RuntimeError(f"fault with {RAW}"))
    with pytest.raises(RuntimeError):
        licenses.read(c, HN)


def test_demo_shape_and_shared_key():
    out = {}
    for k in ("vc1", "vc2"):
        cfg = VCenterConfig(k, k, "h", 443, "u", "p", False, demo=True)
        hosts = [{"host": f"esx{i}", "cluster": "C"} for i in range(3)]
        out[k] = demo_generator.collect_licenses(cfg, hosts)
    l1, l2 = out["vc1"]["licenses"], out["vc2"]["licenses"]
    assert {x["keyId"] for x in l1} == {x["keyId"] for x in l2}
    ent = next(x for x in l1 if x["keyTail"] == "AB12C")
    assert (ent["total"], ent["used"]) == (512, 384)
    assert any(x["eval"] for x in l1) and any(x["used"] == 0 and not x["eval"] for x in l1)
    assert sum(a["keyId"] == "eval:eval" for a in out["vc1"]["assignments"]) == 1
    assert not any(a["keyId"] == "eval:eval" for a in out["vc2"]["assignments"])
    assert "AB12C" in ent["keyId"] and "XXXXX" not in repr(out)


def test_masked_same_edition_keys_add_up():
    """Two fully masked keys of one edition share an id: totals add up, not first-wins (Gate 2 v2 F2)."""
    import datetime as dt
    m = "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX"
    out = licenses.read(content([lic(m, total=16, used=0, exp=dt.datetime(2028, 1, 1)),
                                 lic(m, total=64, used=64, exp=dt.datetime(2027, 6, 1))], []), HN)
    (k,) = out["licenses"]
    assert (k["keyId"], k["total"], k["used"]) == (f"{ED}:masked", 80, 64) and k["expiresAt"].startswith("2027-06-01")
