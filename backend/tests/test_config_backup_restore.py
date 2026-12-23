"""B3: restore of a configuration file — validation, preview, one-transaction overwrite, users upsert, secrets."""
import datetime as dt
import hashlib
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app import leader, secrets_box
from app.config_backup import crypto, registry as R, restore
from app.database import Base, SessionLocal
from app.models import AppSetting, AuditLog, DataSource, User, UserPref
from app.correlation.models import XcheckFinding
from app.owners.models import OwnerProposal, OwnerRule, System
from app.models import DcAsset
from app.racks.models import DcCage, DcDeviceType, DcRack, DcRackFeed, DcRackItem, DcReservation, DcSite
from app.security import hash_password
from app.spend.models import (Contract, ContractPayment, OpexItem, SpendCategory, SpendNotifyChannel, SpendSequence,
                              SpendVendor)
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

PASS = "correct horse battery"
SRC_PW, HOOK = "vc-secret-Pw-91827", "https://discord.com/api/webhooks/123/tok-ABCDEF-secret"
URL = "/api/admin/config-backup"


def _empty():
    """A fresh install: registry tables emptied (parents last), seed rows kept, only the operator account left."""
    s = SessionLocal()
    s.execute(text("DELETE FROM api_tokens WHERE user_id IN (SELECT id FROM users WHERE username <> 'admin')"))
    s.execute(text("DELETE FROM user_passkeys WHERE user_id IN (SELECT id FROM users WHERE username <> 'admin')"))
    s.execute(text("DELETE FROM passkey_invites WHERE user_id IN (SELECT id FROM users WHERE username <> 'admin')"))
    for t in reversed(Base.metadata.sorted_tables):
        e = R.TABLES.get(t.name)
        if e is None or e.mode != "replace":
            continue
        if e.filtered:
            s.execute(delete(t).where(t.c.key.in_([k for (k,) in s.execute(select(t.c.key)) if R.setting_saved(k) is True])))
        else:
            s.execute(delete(t).where(text(e.where)) if e.where else delete(t))
    s.execute(text("DELETE FROM users WHERE username <> 'admin'"))
    s.commit()
    s.close()


def _snapshot():
    """Every registry table as comparable rows: secrets decrypted, run-state columns dropped, users by username."""
    s = SessionLocal()
    out = {}
    for name, e in R.TABLES.items():
        if e.mode == "relink":
            continue
        t = Base.metadata.tables[name]
        secret = [c for tn, c in R.SECRET_COLUMNS if tn == name]
        stmt = select(t).where(text(e.where)) if e.where else select(t)
        rows = []
        for r in s.execute(stmt).mappings():
            if name == "app_settings" and R.setting_saved(r["key"]) is not True:
                continue
            d = {k: (secrets_box.decrypt(v) if k in secret and name != "users" and v else v)
                 for k, v in r.items() if k not in e.skip_cols}
            if name == "users":
                d = {k: d[k] for k in ("username", "password_hash", "email", "is_admin", "spend_role", "owner_admin", "access_scope")}
            elif e.mode == "upsert":
                d.pop("id", None)
            rows.append(json.dumps(d, sort_keys=True, default=str))
        out[name] = sorted(rows)
    s.close()
    return out


@pytest.fixture()
def src(app_):  # noqa: F811
    """Source install with data in the five groups; yields the export bytes (the test empties the DB; teardown empties it again)."""
    _empty()
    s = SessionLocal()
    s.add(DataSource(kind="vcenter", key="b3-vc", name="VC B3", host="vc.b3.local", port=443, username="svc",
                     password_enc=secrets_box.encrypt(SRC_PW)))
    s.add(SpendNotifyChannel(kind="discord", name="Kênh B3", webhook_enc=secrets_box.encrypt(HOOK), created_by="t", updated_by="t"))
    s.add(User(username="b3.user", password_hash=hash_password(PW), email="b3@corp.example", spend_role="editor",
               spend_role_source="ui", owner_admin=True, external_id="oid-b3"))
    s.add(UserPref(username="b3.user", data='{"theme":"dark"}'))
    s.add_all([AppSetting(key="retention.b3test", value="30"), AppSetting(key="spend.state.b3keep", value="x")])
    sysm = System(code="SYS-B3", name="Hệ thống B3", name_norm="he thong b3", owner_email="o@corp.example",
                  department="D", project="P", criticality=1, env="prod")
    s.add(sysm)
    s.flush()
    s.add(OwnerRule(match_kind="folder", pattern="/b3", system_id=sysm.id))
    site = DcSite(code="B3", name="Site B3")                    # RD-1: site -> cage -> rack in a cell survive a round trip
    s.add(site)
    s.flush()
    cage = DcCage(site_id=site.id, name="Cage B3", rows=2, cols=2)
    s.add(cage)
    s.flush()
    rack = DcRack(name="B3-R1", site_id=site.id, cage_id=cage.id, grid_row=2, grid_col=1, feed_mode="shared", max_kg=900)
    s.add(rack)
    s.flush()
    s.add(DcRackFeed(rack_id=rack.id, name="A", breaker_a=32, volts=230, phases=1, derate_pct=80))      # RD-4 / RD-5
    s.add(DcReservation(rack_id=rack.id, u_start=10, u_height=2, face="full", power_w=800, project="B3 core", until=dt.date(2027, 1, 31)))
    s.add(DcRackItem(rack_id=rack.id, kind="partner", partner="VNPT", label="DS-B3", u_start=40, u_height=1, face="rear", power_w=450, feed="A", weight_kg=45))   # RD-2
    s.add(DcDeviceType(brand="Dell", model="PowerEdge B3", model_key="poweredge b3", u_height=2, face="full", rated_w=1400, weight_kg=28.5))   # RD-3
    vendor, cat = SpendVendor(name="NCC B3", name_norm="ncc b3"), SpendCategory(code="B3CAT", name="Loại B3", grp="other")
    s.add_all([vendor, cat])
    s.flush()
    s.add(DcAsset(asset_key="b3:sw", category="network", device_id="b3-sw", qty=1, removed=False, rack_id=rack.id,
                  u_start=40, u_height=1, face="front", feed="AB", vendor_id=vendor.id))      # DX-9: supplier survives restore
    old = OpexItem(code="OPX-B3-1", fiscal_year=2026, category_id=cat.id, title="Cũ", vendor_id=vendor.id,
                   start_date=dt.date(2026, 1, 1), end_date=dt.date(2026, 12, 31), billing_cycle="yearly",
                   amount_net=1000, amount_gross=1100, owner_name="x", status="renewed", created_by="t")
    s.add(old)
    s.flush()
    s.add(OpexItem(code="OPX-B3-2", fiscal_year=2027, category_id=cat.id, title="Mới", vendor_id=vendor.id,
                   start_date=dt.date(2027, 1, 1), end_date=dt.date(2027, 12, 31), billing_cycle="yearly",
                   amount_net=1200, amount_gross=1320, owner_name="x", status="planned", created_by="t",
                   renewed_from_id=old.id, origin="renewal"))
    ct = Contract(code="CT-B3", title="Hợp đồng B3", created_by="t", opex_id=old.id)
    s.add(ct)
    s.flush()
    s.add(ContractPayment(contract_id=ct.id, seq=1, title="Đợt 1", amount=500, created_by="t"))
    s.add(SpendSequence(kind="OPX", year=2099, last_no=7))
    s.commit()
    s.close()
    from app.config_backup import export
    s = SessionLocal()
    data = export.build(s, PASS)
    s.close()
    yield data
    _empty()                                     # leave no b3 rows for the other test files sharing this database


def _rebuild(data, tables=None, manifest=None, extra=None, drop=None, passphrase=PASS, resign=True):
    """A modified copy of a file: table rows replaced, manifest fields set, entries added / removed, hashes + HMAC redone."""
    z = zipfile.ZipFile(io.BytesIO(data))
    parts = {n: z.read(n) for n in z.namelist()}
    m = json.loads(parts["manifest.json"])
    for name, rows in (tables or {}).items():
        body = json.dumps(rows).encode()
        parts[f"tables/{name}.json"] = body
        if name not in {t["name"] for t in m["tables"]}:
            m["tables"].append({"name": name, "group": "x", "mode": "replace", "rows": len(rows)})
        for t in m["tables"]:
            if t["name"] == name:
                t["sha256"], t["rows"] = hashlib.sha256(body).hexdigest(), len(rows)
    m.update(manifest or {})
    if resign:
        m["hmac"] = crypto.mac(m, crypto.derive(m["kdf"], passphrase))
    parts["manifest.json"] = json.dumps(m).encode()
    parts.update(extra or {})
    for n in drop or ():
        parts.pop(n)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for n, b in parts.items():
            out.writestr(n, b)
    return buf.getvalue()


def _post(client, path, data, passphrase=PASS, **form):
    return client.post(f"{URL}/{path}", files={"file": ("c.zip", data, "application/zip")}, data={"passphrase": passphrase, **form})


def _count(model):
    s = SessionLocal()
    n = s.query(model).count()
    s.close()
    return n


def test_round_trip_all_groups(admin, src):  # noqa: F811
    before = _snapshot()
    assert before["data_sources"] and before["spend_sequences"] and before["opex_items"] and before["user_prefs"]
    _empty()
    assert _count(DataSource) == 0 and _count(OpexItem) == 0
    pv = _post(admin, "restore/preview", src)
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    assert pv["targetHasData"] is False                       # seed rows (license rule sets, admin) do not count
    by = {g["key"]: g for g in pv["groups"]}
    assert by["sources"]["rows"] == 1 and by["sources"]["targetRows"] == 0 and by["spend"]["rows"] >= 6
    r = _post(admin, "restore", src)
    assert r.status_code == 200, r.text
    after = _snapshot()
    for name in before:
        assert after[name] == before[name], name
    s = SessionLocal()
    row = s.query(OpexItem).filter_by(code="OPX-B3-2").one()
    assert s.get(OpexItem, row.renewed_from_id).code == "OPX-B3-1"            # self reference restored
    assert s.query(DataSource).filter_by(key="b3-vc").one().password_enc.startswith("f1:")
    rk = s.query(DcRack).filter_by(name="B3-R1").one()
    assert (rk.grid_row, rk.grid_col, s.get(DcCage, rk.cage_id).name, s.get(DcSite, rk.site_id).code) == (2, 1, "Cage B3", "B3")
    it = s.query(DcRackItem).one()
    assert (it.rack_id, it.kind, it.partner, it.label, it.u_start, it.face, it.power_w, it.feed, it.weight_kg) == (rk.id, "partner", "VNPT", "DS-B3", 40, "rear", 450, "A", 45)
    assert (rk.feed_mode, rk.max_kg) == ("shared", 900)
    assert [(f.rack_id, f.name, f.breaker_a) for f in s.query(DcRackFeed)] == [(rk.id, "A", 32)]
    assert [(v.rack_id, v.project, v.until) for v in s.query(DcReservation)] == [(rk.id, "B3 core", dt.date(2027, 1, 31))]
    sw = s.query(DcAsset).filter_by(asset_key="b3:sw").one()
    assert (sw.face, sw.feed) == ("front", "AB")
    assert s.get(SpendVendor, sw.vendor_id).name == "NCC B3"
    dt_ = s.query(DcDeviceType).one()
    assert (dt_.model_key, dt_.u_height, dt_.rated_w, float(dt_.weight_kg)) == ("poweredge b3", 2, 1400, 28.5)
    assert secrets_box.decrypt(s.query(SpendNotifyChannel).one().webhook_enc) == HOOK
    assert s.query(AppSetting).filter_by(key="spend.state.b3keep").one().value == "x"       # run state never touched
    audit = s.query(AuditLog).filter_by(action="config_backup.restore").order_by(AuditLog.id.desc()).first()
    s.close()
    assert audit and PASS not in audit.detail and SRC_PW not in audit.detail
    assert _post(admin, "restore", src).status_code == 409                    # target now has data


def test_wrong_passphrase_and_tampering_write_nothing(admin, src):  # noqa: F811
    _empty()
    r = _post(admin, "restore/preview", src, passphrase="another wrong password")
    assert r.status_code == 400 and r.json()["detail"] == "Mật khẩu file không đúng hoặc file đã bị sửa."
    assert _post(admin, "restore", _rebuild(src, manifest={"exportedAt": "2000-01-01"}, resign=False)).status_code == 400
    assert _post(admin, "restore", b"not a zip").status_code == 400
    assert _post(admin, "restore", _rebuild(src, extra={"tables/evil.json": b"[]"})).status_code == 400    # entry outside the manifest
    assert _post(admin, "restore", _rebuild(src, drop=["tables/contracts.json"])).status_code == 400
    assert _post(admin, "restore", _rebuild(src, manifest={"format": 2})).status_code == 400
    assert _post(admin, "restore", _rebuild(src, manifest={"app": "other"})).status_code == 400
    assert _post(admin, "restore", _rebuild(src, tables={"audit_log": []})).status_code == 400              # table outside the registry
    bad_sha = _rebuild(src, tables={"contracts": []}, resign=False)
    assert _post(admin, "restore", bad_sha).status_code == 400
    z = zipfile.ZipFile(io.BytesIO(src))
    m = json.loads(z.read("manifest.json"))
    m["tables"][0]["sha256"] = "0" * 64
    m["hmac"] = crypto.mac(m, crypto.derive(m["kdf"], PASS))
    assert _post(admin, "restore", _rebuild(src, manifest={"tables": m["tables"]})).status_code == 400      # table sha256 wrong
    assert _count(DataSource) == 0 and _count(OpexItem) == 0 and _count(Contract) == 0


def test_zip_limits(admin, src):  # noqa: F811
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", b"0" * (5 * 1024 * 1024))
    r = _post(admin, "restore/preview", bomb.getvalue())
    assert r.status_code == 400 and "quá lớn" in r.json()["detail"]
    many = io.BytesIO()
    with zipfile.ZipFile(many, "w") as z:
        for i in range(501):
            z.writestr(f"tables/t{i}.json", b"[]")
    assert _post(admin, "restore/preview", many.getvalue()).status_code == 400


def test_target_with_data_needs_overwrite(admin, src):  # noqa: F811
    _empty()
    s = SessionLocal()
    s.add(DataSource(kind="vcenter", key="b3-keep", name="Giữ", host="h.local", port=443, username="u"))
    s.commit()
    s.close()
    assert _post(admin, "restore/preview", src).json()["targetHasData"] is True
    assert _post(admin, "restore", src).status_code == 409
    assert _count(DataSource) == 1
    assert _post(admin, "restore", src, overwrite="true").status_code == 200
    s = SessionLocal()
    assert [d.key for d in s.query(DataSource)] == ["b3-vc"]                  # replaced, not merged
    s.close()


def test_failure_rolls_everything_back(admin, src):  # noqa: F811
    _empty()
    s = SessionLocal()
    s.add(DataSource(kind="vcenter", key="b3-keep", name="Giữ", host="h.local", port=443, username="u"))
    s.add(SpendVendor(name="Giữ NCC", name_norm="giu ncc"))
    s.commit()
    s.close()
    bad = _rebuild(src, tables={"contracts": [{"id": 1, "code": "CT-X", "title": "x", "status": "zzz", "created_by": "t"}]})
    r = _post(admin, "restore", bad, overwrite="true")
    assert r.status_code == 500 and "hoàn tác" in r.json()["detail"] and "contracts" not in r.json()["detail"]
    s = SessionLocal()
    assert [d.key for d in s.query(DataSource)] == ["b3-keep"] and s.query(SpendVendor).count() == 1
    assert s.query(User).filter_by(username="b3.user").count() == 0
    s.close()


def test_users_upsert_keeps_sessions_and_operator(admin, src):  # noqa: F811
    _empty()
    s = SessionLocal()
    s.add(User(username="b3.user", password_hash="$keep", spend_role="none", session_version=9, external_id="oid-1", is_admin=False))
    s.commit()
    op = s.query(User).filter_by(username="admin").one()
    op_before = (op.session_version, op.password_hash, op.is_admin)
    s.close()
    assert _post(admin, "restore", src, overwrite="true").status_code == 200
    s = SessionLocal()
    u = s.query(User).filter_by(username="b3.user").one()
    assert (u.spend_role, u.owner_admin, u.email) == ("editor", True, "b3@corp.example")       # permissions from the file
    assert (u.session_version, u.external_id, u.password_hash) == (10, "oid-1", "$keep")       # rights changed → signed out; identity kept
    op = s.query(User).filter_by(username="admin").one()
    assert (op.session_version, op.password_hash, op.is_admin) == op_before
    assert s.query(UserPref).filter_by(username="b3.user").one().data == '{"theme":"dark"}'
    s.close()
    _empty()
    assert _post(admin, "restore", src).status_code == 200
    s = SessionLocal()
    assert s.query(User).filter_by(username="b3.user").one().password_hash.startswith("$2")   # new account: hash from secrets
    s.close()


def test_maintenance_lock_modes(admin, src):  # noqa: F811
    _empty()
    with leader.maintenance_exclusive() as got:
        assert got
        with leader.maintenance_exclusive() as again:
            assert again is False
        r = _post(admin, "restore", src)
        assert r.status_code == 409 and "Đang đồng bộ hoặc khôi phục" in r.json()["detail"]
    with leader.maintenance_shared() as a, leader.maintenance_shared() as b:       # background runs do not block each other
        assert a and b
        with leader.maintenance_exclusive() as got:
            assert got is False
        r = _post(admin, "restore", src)                                           # a running sync / reminder → 409
        assert r.status_code == 409 and "Đang đồng bộ hoặc khôi phục" in r.json()["detail"]
    assert _count(DataSource) == 0
    assert _post(admin, "restore", src).status_code == 200


def test_new_user_gets_external_id_existing_does_not(admin, src):  # noqa: F811
    _empty()
    assert _post(admin, "restore", src).status_code == 200
    s = SessionLocal()
    assert s.query(User).filter_by(username="b3.user").one().external_id == "oid-b3"
    s.close()


def test_manifest_checked_before_other_entries(monkeypatch, src):  # noqa: F811
    read = []
    real = restore.read_entry
    monkeypatch.setattr(restore, "read_entry", lambda z, name, limit=restore.MAX_PART: read.append(name) or real(z, name, limit))
    with pytest.raises(restore.RestoreError):
        restore.parse(src, "another wrong password")
    assert read == ["manifest.json"]


def test_failure_log_has_no_sql_parameters(admin, src, caplog):  # noqa: F811
    _empty()
    bad = _rebuild(src, tables={"contracts": [{"id": 1, "code": "CT-X", "title": "x", "status": "zzz", "created_by": "t"}]})
    with caplog.at_level("DEBUG"):
        assert _post(admin, "restore", bad).status_code == 500
    assert "contracts" in caplog.text
    assert "password_hash" not in caplog.text and "$2" not in caplog.text and "INSERT" not in caplog.text
    assert not [r for r in caplog.records if r.exc_info and "restore" in r.getMessage().lower()]


def _finding(code, state, fid=None):
    now = dt.datetime(2026, 1, 1)
    return XcheckFinding(id=fid, code=code, rule="S01", subject_kind="serial", subject=code, level="warn", title="t", state=state,
                         first_seen=now, last_seen=now, ignored_by="u" if state == "ignored" else None,
                         ignored_reason="r" if state == "ignored" else None)


def test_xcheck_findings_upsert_by_code(admin, src):  # noqa: F811
    from app.config_backup import export
    codes = ("B3A", "B3B")
    s = SessionLocal()
    probe = _finding("B3B", "open")
    s.add(probe)
    s.commit()
    fid = probe.id                                              # the sequence is past this id: later explicit-id inserts are safe
    s.delete(probe)
    s.add(_finding("B3A", "ignored", fid))
    s.commit()
    data = export.build(s, PASS)
    try:
        s.query(XcheckFinding).filter_by(code="B3A").delete()
        s.add(_finding("B3B", "open", fid))                    # same id as the file's row, other code
        s.commit()
        _empty()
        assert _post(admin, "restore", data, overwrite="true").status_code == 200
        rows = {r.code: r for r in s.query(XcheckFinding).filter(XcheckFinding.code.in_(codes))}
        s.expire_all()
        assert rows["B3B"].id == fid and rows["B3B"].state == "open"             # not overwritten
        assert rows["B3A"].id != fid and rows["B3A"].state == "ignored" and rows["B3A"].ignored_reason == "r"
        s.query(XcheckFinding).filter_by(code="B3A").delete()                  # same code, now open at the target
        s.add(_finding("B3A", "open"))
        s.commit()
        assert _post(admin, "restore", data, overwrite="true").status_code == 200
        s.expire_all()
        a = s.query(XcheckFinding).filter_by(code="B3A").one()
        assert a.state == "ignored" and a.ignored_by == "u" and s.query(XcheckFinding).filter_by(code="B3A").count() == 1
    finally:
        s.query(XcheckFinding).filter(XcheckFinding.code.in_(codes)).delete(synchronize_session=False)
        s.commit()
        s.close()


def test_systems_replace_warns_and_keeps_proposal_links(admin, src):  # noqa: F811
    s = SessionLocal()
    sysm = s.query(System).filter_by(code="SYS-B3").one()
    other = System(code="SYS-B3X", name="Khác", name_norm="khac", owner_email="o@corp.example", department="D", project="P",
                   criticality=1, env="prod")
    s.add(other)
    s.flush()
    s.add_all([OwnerProposal(key="system:b3-keep", system_id=sysm.id), OwnerProposal(key="system:b3-gone", system_id=other.id)])
    s.commit()
    keep_sid = sysm.id
    s.close()
    try:
        pv = _post(admin, "restore/preview", src).json()
        w = [x for x in pv["warnings"] if "Gán lại VM" in x]
        assert w and "2 mục rà soát / đề xuất owner" in w[0] and "vòng đồng bộ sau" in w[0]
        assert _post(admin, "restore", src, overwrite="true").status_code == 200
        s = SessionLocal()
        by = {p.key: p.system_id for p in s.query(OwnerProposal).filter(OwnerProposal.key.like("system:b3-%"))}
        assert by == {"system:b3-keep": keep_sid, "system:b3-gone": None}       # the second system is not in the file
        s.close()
    finally:
        s = SessionLocal()
        s.query(OwnerProposal).filter(OwnerProposal.key.like("system:b3-%")).delete(synchronize_session=False)
        s.commit()
        s.close()


def test_channel_without_readable_webhook_is_dropped(admin, src):  # noqa: F811
    s = SessionLocal()
    s.query(SpendNotifyChannel).update({SpendNotifyChannel.webhook_enc: "f1:not-a-valid-token"})
    s.commit()
    from app.config_backup import export
    data = export.build(s, PASS)
    s.close()
    _empty()
    r = _post(admin, "restore", data)
    assert r.status_code == 200 and r.json()["droppedChannels"] == 1 and _count(SpendNotifyChannel) == 0


def test_refused_for_non_admin_and_owner_scope(app_, admin, src):  # noqa: F811
    s = SessionLocal()
    s.add_all([User(username="b3.plain", password_hash=hash_password(PW)),
               User(username="b3.owner", password_hash=hash_password(PW), access_scope="owner")])
    s.commit()
    s.close()
    try:
        for name in ("b3.plain", "b3.owner"):
            c = _login(app_, name)
            assert _post(c, "restore/preview", src).status_code == 403
            assert _post(c, "restore", src).status_code == 403
        assert _count(OpexItem) >= 2                                            # untouched
    finally:
        s = SessionLocal()
        s.query(User).filter(User.username.in_(["b3.plain", "b3.owner"])).delete(synchronize_session=False)
        s.commit()
        s.close()


def test_apply_service_api_on_plain_session(admin, src):  # noqa: F811
    """restore.apply on a plain session: same result as the route (service API for B4)."""
    _empty()
    s = SessionLocal()
    op = s.query(User).filter_by(username="admin").one()
    out = restore.apply(s, src, PASS, op)
    s.close()
    assert out["groups"]["sources"] == 1 and out["groups"]["spend"] >= 6


def test_restore_changing_permissions_signs_account_out(admin, src):  # noqa: F811
    """Existing account whose rights / email change gets session_version + 1; an unchanged one keeps it."""
    _empty()
    s = SessionLocal()
    s.add_all([User(username="b3.user", password_hash="$keep", spend_role="none", session_version=9, email="old@corp.example"),
               User(username="b3.same", password_hash="$keep", spend_role="none", session_version=4)])
    s.commit()
    s.close()
    rows = json.loads(zipfile.ZipFile(io.BytesIO(src)).read("tables/users.json"))
    same = next(r for r in rows if r["username"] == "b3.user")
    rows.append({**same, "username": "b3.same", "spend_role": "none", "email": None, "owner_admin": False, "id": 9999})
    data = _rebuild(src, tables={"users": rows})
    pv = _post(admin, "restore/preview", data).json()
    warn = [w for w in pv["warnings"] if "đăng xuất" in w]
    assert len(warn) == 1 and "b3.user (" in warn[0] and "b3.same" not in warn[0] and "password" not in warn[0]
    assert _post(admin, "restore", data, overwrite="true").status_code == 200
    s = SessionLocal()
    assert s.query(User).filter_by(username="b3.user").one().session_version == 10
    assert s.query(User).filter_by(username="b3.same").one().session_version == 4
    s.close()


def test_export_and_restore_need_recent_sign_in(app_, admin, src):  # noqa: F811
    from test_passkeys import _old_session
    old = _old_session(TestClient(app_), "admin")
    assert old.post(f"{URL}/export", json={"passphrase": PASS}).status_code == 428
    assert _post(old, "restore", src, overwrite="true").status_code == 428
    assert _post(old, "restore/preview", src).status_code == 200                    # read-only step stays open
    assert admin.post(f"{URL}/export", json={"passphrase": PASS}).status_code == 200
