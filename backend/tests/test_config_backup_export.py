"""B2: configuration file export (zip, secrets sealed by the file password) and the attachment packs."""
import datetime as dt
import hashlib
import io
import json
import zipfile

import pytest

from app import secrets_box
from app.cmdb.models import Ci
from app.config_backup import attachments, crypto
from app.database import SessionLocal
from app.events.models import MaintWindow
from app.models import AppSetting, DataSource, User
from app.owners.models import System, SystemMember
from app.security import hash_password
from app.shared import blobstore
from app.spend import files as spend_files
from app.spend.models import SpendFile, SpendNotifyChannel
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

PASS = "correct horse battery"
SRC_PW, HOOK = "vc-secret-Pw-91827", "https://discord.com/api/webhooks/123/tok-ABCDEF-secret"


def _wipe(s):
    s.query(SystemMember).delete()
    s.query(System).filter(System.code.like("SYS-B2%")).delete(synchronize_session=False)
    s.query(Ci).filter(Ci.name.like("b2-%") | (Ci.name == "B2TAG1")).delete(synchronize_session=False)
    s.query(DataSource).filter(DataSource.key.like("b2-%")).delete(synchronize_session=False)
    s.query(SpendNotifyChannel).delete()
    s.query(AppSetting).filter(AppSetting.key.in_(["retention.b2test", "spend.state.b2test"])).delete(synchronize_session=False)
    s.query(User).filter(User.username == "b2.user").delete()
    s.commit()


@pytest.fixture()
def seeded(app_):  # noqa: F811
    s = SessionLocal()
    _wipe(s)
    s.add(DataSource(kind="vcenter", key="b2-vc", name="VC B2", host="vc.b2.local", port=443, username="svc",
                     password_enc=secrets_box.encrypt(SRC_PW)))
    s.add(DataSource(kind="vcenter", key="b2-bad", name="VC kẹt", host="vc2.b2.local", port=443, username="svc",
                     password_enc="f1:not-a-valid-token"))
    s.add(SpendNotifyChannel(kind="discord", name="Kênh B2", webhook_enc=secrets_box.encrypt(HOOK), created_by="t", updated_by="t"))
    s.add(User(username="b2.user", password_hash=hash_password(PW), email="b2@corp.example"))
    s.add_all([AppSetting(key="retention.b2test", value="30"), AppSetting(key="spend.state.b2test", value="x")])
    sysm = System(code="SYS-B2", name="Hệ thống B2", name_norm="he thong b2", owner_email="o@corp.example",
                  department="D", project="P", criticality=1, env="prod")
    s.add(sysm)
    cis = []
    for n in ("b2-vm1", "b2-vm2"):
        c = Ci(type="vm", name=n, source_kind="vcenter", source_key=f"uuid-{n}", status="active",
               attrs=json.dumps({"vcenterKey": "vc-b2", "instanceUuid": f"uuid-{n}"}))
        s.add(c)
        cis.append(c)
    s.flush()
    s.add(SystemMember(ci_id=cis[0].id, system_id=sysm.id, source="manual"))
    s.add(SystemMember(ci_id=cis[1].id, system_id=sysm.id, source="rule"))
    s.commit()
    s.close()
    yield
    s = SessionLocal()
    _wipe(s)
    s.close()


def _post(client, passphrase=PASS):
    return client.post("/api/admin/config-backup/export", json={"passphrase": passphrase})


def _keys(m, passphrase=PASS):
    return crypto.derive(m["kdf"], passphrase)


def _open(resp):
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    return z, json.loads(z.read("manifest.json"))


def test_export_manifest_and_tables(admin, seeded):  # noqa: F811
    r = _post(admin)
    assert r.status_code == 200 and r.headers["content-disposition"].startswith('attachment; filename="ico-config-')
    z, m = _open(r)
    assert m["format"] == 1 and crypto.verify_mac(m, _keys(m)) and not crypto.verify_mac(m, _keys(m, PASS + "x"))
    by = {t["name"]: t for t in m["tables"]}
    assert set(by) == set(__import__("app.config_backup.registry", fromlist=["x"]).TABLES)
    for name, t in by.items():
        data = z.read(f"tables/{name}.json")
        assert hashlib.sha256(data).hexdigest() == t["sha256"] and len(json.loads(data)) == t["rows"]
    assert by["data_sources"]["rows"] == 2 and by["spend_notify_channels"]["rows"] == 1
    assert sum(g["rows"] for g in m["groups"]) == sum(t["rows"] for t in m["tables"])
    # no plain secret anywhere but secrets.enc
    for fname in z.namelist():
        if fname != "secrets.enc":
            blob = z.read(fname)
            assert SRC_PW.encode() not in blob and b"tok-ABCDEF-secret" not in blob and (b"password_enc" not in blob or fname == "manifest.json")
    assert b"password_hash" not in z.read("tables/users.json")
    assert [(u["table"], u["column"]) for u in m["unreadableSecrets"]] == [("data_sources", "password_enc")]
    assert "f1:not" not in json.dumps(m)


def test_secrets_open_only_with_the_password(admin, seeded):  # noqa: F811
    z, m = _open(_post(admin))
    sec = crypto.open_(z.read("secrets.enc"), _keys(m))
    vals = {t: {pk: c for pk, c in rows.items()} for t, rows in sec.items()}
    assert any(c.get("password_enc") == SRC_PW for c in vals["data_sources"].values())
    assert any(c.get("webhook_enc") == HOOK for c in vals["spend_notify_channels"].values())
    assert any(c.get("password_hash", "").startswith("$2") for c in vals["users"].values())    # hash kept as is
    with pytest.raises(crypto.WrongPassphrase):
        crypto.open_(z.read("secrets.enc"), _keys(m, "another wrong password"))


def test_settings_and_relink(admin, seeded):  # noqa: F811
    z, _ = _open(_post(admin))
    keys = {r["key"] for r in json.loads(z.read("tables/app_settings.json"))}
    assert "retention.b2test" in keys and "spend.state.b2test" not in keys
    members = json.loads(z.read("tables/system_members.json"))
    assert len(members) == 1                                         # manual only, the rule one is rebuilt
    assert members[0]["ciRef"] == {"type": "vm", "sourceKind": "vcenter", "sourceKey": "uuid-b2-vm1", "vcenterKey": "vc-b2", "name": "b2-vm1"}


def test_maint_window_ci_ref_host_and_physical(admin, seeded):  # noqa: F811
    s = SessionLocal()
    host = Ci(type="hypervisor_host", name="b2-esx1", source_kind="vcenter", source_key="vc-b2:b2-esx1", status="active",
              attrs=json.dumps({"vcenterKey": "vc-b2"}))
    phys = Ci(type="physical_server", name="B2TAG1", source_kind="hardware", source_key="B2TAG1", status="active", attrs="{}")
    s.add_all([host, phys])
    s.flush()
    ids = (host.id, phys.id)
    for cid in ids:
        s.add(MaintWindow(title=f"b2-mw{cid}", scope="ci", scope_id=cid, starts_at=dt.datetime(2026, 1, 1),
                          ends_at=dt.datetime(2026, 1, 2), created_by="t"))
    s.commit()
    s.close()
    try:
        z, _ = _open(_post(admin))
        refs = {r["ciRef"]["name"]: r["ciRef"] for r in json.loads(z.read("tables/maint_window.json")) if r["title"].startswith("b2-mw")}
        assert refs["b2-esx1"] == {"type": "hypervisor_host", "sourceKind": "vcenter", "sourceKey": "vc-b2:b2-esx1",
                                   "vcenterKey": "vc-b2", "name": "b2-esx1"}
        assert refs["B2TAG1"] == {"type": "physical_server", "sourceKind": "hardware", "sourceKey": "B2TAG1", "vcenterKey": "", "name": "B2TAG1"}
    finally:
        s = SessionLocal()
        s.query(MaintWindow).filter(MaintWindow.title.like("b2-mw%")).delete(synchronize_session=False)
        s.commit()
        s.close()


@pytest.mark.parametrize("bad", [
    lambda p: {**p, "iterations": "600000"}, lambda p: {**p, "iterations": 5_000_000},
    lambda p: {k: v for k, v in p.items() if k != "salt"}, lambda p: {**p, "salt": "AAAA"}, lambda p: {**p, "kdf": "x"}])
def test_crypto_rejects_bad_params(bad):
    with pytest.raises(crypto.WrongPassphrase):
        crypto.derive(bad(crypto.params_new()), PASS)
    with pytest.raises(crypto.WrongPassphrase):
        crypto.derive(None, PASS)


def test_refused(app_, admin, seeded):  # noqa: F811
    assert _post(admin, "short-pass").status_code == 400
    s = SessionLocal()
    s.add(User(username="b2.user", password_hash=hash_password(PW))) if not s.query(User).filter_by(username="b2.user").first() else None
    s.commit()
    s.close()
    plain = _login(app_, "b2.user")
    assert _post(plain).status_code == 403
    assert plain.get("/api/admin/config-backup/attachments").status_code == 403
    s = SessionLocal()
    s.add(User(username="b2.owner", password_hash=hash_password(PW), access_scope="owner"))
    s.commit()
    s.close()
    try:
        owner = _login(app_, "b2.owner")
        assert _post(owner).status_code == 403
        assert owner.get("/api/admin/config-backup/attachments/1?first=1&last=2").status_code == 403
    finally:
        s = SessionLocal()
        s.query(User).filter(User.username == "b2.owner").delete()
        s.commit()
        s.close()


# ---------------------------------------------------------------- attachments
def _file(s, data: bytes, name: str, tamper: bool = False):
    sha = hashlib.sha256(data).hexdigest()
    key = hashlib.md5(name.encode()).hexdigest()
    backend = blobstore.configured_backend()
    blobstore.store(backend).put(spend_files._bucket(), key, b"tampered!" if tamper else data, "application/pdf")
    row = SpendFile(storage_key=key, sha256=sha, size_bytes=len(data), mime="application/pdf", original_name=name,
                    uploaded_by="t", blob_backend=backend)
    s.add(row)
    s.flush()
    return row


def test_attachment_packs(admin, app_):  # noqa: F811
    s = SessionLocal()
    s.query(SpendFile).delete()
    s.commit()
    a, b, c = (_file(s, bytes([i]) * n, f"b2-{i}.pdf") for i, n in ((1, 40), (2, 40), (3, 150)))
    s.commit()
    try:
        assert attachments.plan(s, limit=100) == [{"part": 1, "firstId": a.id, "lastId": b.id, "files": 2, "bytes": 80},
                                                  {"part": 2, "firstId": c.id, "lastId": c.id, "files": 1, "bytes": 150}]
        for n, ids in ((1, [a.id, b.id]), (2, [c.id])):
            z = zipfile.ZipFile(io.BytesIO(attachments.part(s, n, ids[0], ids[-1])))
            meta = json.loads(z.read("index.json"))
            assert (meta["firstId"], meta["lastId"]) == (ids[0], ids[-1])
            assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist() if i.filename.startswith("blobs/"))
            idx = meta["files"]
            assert [i["id"] for i in idx] == ids
            for i in idx:
                assert hashlib.sha256(z.read(f"blobs/{i['sha256']}")).hexdigest() == i["sha256"] and not i.get("bad")
        with pytest.raises(LookupError):
            attachments.part(s, 3, c.id + 100, c.id + 200)
        # default limit: one pack; HTTP route
        assert admin.get("/api/admin/config-backup/attachments").json() == {"parts": [{"part": 1, "firstId": a.id, "lastId": c.id, "files": 3, "bytes": 230}]}
        assert admin.get(f"/api/admin/config-backup/attachments/2?first={c.id + 100}&last={c.id + 200}").status_code == 404
        r = admin.get(f"/api/admin/config-backup/attachments/1?first={a.id}&last={c.id}")
        assert r.status_code == 200 and "ico-attachments-001-" in r.headers["content-disposition"]
        # altered blob → bad, not written
        d = _file(s, b"\x09" * 20, "b2-bad.pdf", tamper=True)
        s.commit()
        z = zipfile.ZipFile(io.BytesIO(attachments.part(s, 1, a.id, d.id)))
        idx = {i["id"]: i for i in json.loads(z.read("index.json"))["files"]}
        assert idx[d.id]["bad"] is True and f"blobs/{d.sha256}" not in z.namelist()
    finally:
        s.query(SpendFile).delete()
        s.commit()
        s.close()
