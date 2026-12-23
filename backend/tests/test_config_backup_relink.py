"""B4: attachment pack restore + "Gán lại VM" relink."""
import datetime as dt
import hashlib
import io
import json
import zipfile

import pytest

from app.cmdb.models import Ci
from app.config_backup import attachments, export
from app.database import SessionLocal
from app.events.models import MaintWindow
from app.models import User
from app.owners.models import System, SystemMember
from app.security import hash_password
from app.shared import blobstore
from app.spend import files as spend_files
from app.spend.models import SpendFile
from app.std_agents.models import StdAgentExemption
from test_spend_opex import PW, _login, admin, app_  # noqa: F401  (fixtures)

PASS = "correct horse battery"
URL = "/api/admin/config-backup"


def _file(s, data: bytes, name: str):
    key = hashlib.md5(name.encode()).hexdigest()
    backend = blobstore.configured_backend()
    blobstore.store(backend).put(spend_files._bucket(), key, data, "application/pdf")
    row = SpendFile(storage_key=key, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data), mime="application/pdf",
                    original_name=name, uploaded_by="t", blob_backend=backend)
    s.add(row)
    s.flush()
    return row


def _drop_blob(row):
    blobstore.store(row.blob_backend).delete(spend_files._bucket(), row.storage_key)


def _upload(client, path, data, **form):
    return client.post(f"{URL}/{path}", files={"file": ("f.zip", data)}, data=form)


def _zip(index, blobs=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("index.json", json.dumps(index))
        for k, v in (blobs or {}).items():
            z.writestr(f"blobs/{k}", v)
    return buf.getvalue()


def test_attachment_restore(admin, app_):  # noqa: F811
    s = SessionLocal()
    s.query(SpendFile).delete()
    s.commit()
    a, b, c = (_file(s, bytes([i]) * 30, f"b4-{i}.pdf") for i in (1, 2, 3))
    s.commit()
    try:
        pack = attachments.part(s, 1, a.id, c.id)
        for r in (a, b):
            _drop_blob(r)
        r = _upload(admin, "restore/attachments", pack)
        assert r.status_code == 200
        assert r.json() == {"part": 1, "stored": 2, "already": 1, "skipped": 0, "failed": 0}
        s.expire_all()
        assert spend_files.read_bytes(s.get(SpendFile, a.id)) == bytes([1]) * 30
        assert _upload(admin, "restore/attachments", pack).json()["already"] == 3          # idempotent
        # row missing at the target / other sha → skipped; altered blob → failed
        _drop_blob(b)
        s.query(SpendFile).filter(SpendFile.id == a.id).delete()
        s.query(SpendFile).filter(SpendFile.id == c.id).update({"sha256": "0" * 64})
        s.commit()
        assert _upload(admin, "restore/attachments", pack).json() == {"part": 1, "stored": 1, "already": 0, "skipped": 2, "failed": 0}
        _drop_blob(b)
        z = zipfile.ZipFile(io.BytesIO(pack))
        bad = _zip(json.loads(z.read("index.json")), {b.sha256: b"tampered"})
        assert _upload(admin, "restore/attachments", bad).json()["failed"] == 1
        assert _upload(admin, "restore/attachments", b"not a zip").status_code == 400
        assert _upload(admin, "restore/attachments", _zip({"part": 1})).status_code == 400
    finally:
        s.query(SpendFile).delete()
        s.commit()
        s.close()


@pytest.fixture()
def relink_src(app_):  # noqa: F811
    """Export of an install with manual + auto members, an exemption and CI / system maintenance windows; the CIs are
    then replaced by CIs with other ids (a new install)."""
    s = SessionLocal()
    for m in (MaintWindow, StdAgentExemption, SystemMember):
        s.query(m).delete()
    s.query(System).filter(System.code == "SYS-B4").delete()
    s.query(Ci).filter(Ci.name.like("b4-%")).delete(synchronize_session=False)
    sysm = System(code="SYS-B4", name="Hệ thống B4", name_norm="he thong b4", owner_email="o@corp.example", department="D",
                  project="P", criticality=1, env="prod")
    s.add(sysm)
    cis = [Ci(type="vm", name=f"b4-vm{i}", source_kind="vcenter", source_key=f"uuid-b4-{i}", status="active",
              attrs=json.dumps({"vcenterKey": "vc-b4"})) for i in (1, 2, 3)]
    s.add_all(cis)
    s.flush()
    t0 = dt.datetime(2026, 12, 1, 8)
    s.add_all([SystemMember(ci_id=cis[0].id, system_id=sysm.id, source="manual"),
               SystemMember(ci_id=cis[1].id, system_id=sysm.id, source="manual"),      # this CI is absent at the target
               StdAgentExemption(ci_id=cis[0].id, agent="sophos", reason="lab"),
               MaintWindow(title="ci", series_id="s-b4", scope="ci", scope_id=cis[0].id, starts_at=t0, ends_at=t0 + dt.timedelta(hours=2)),
               MaintWindow(title="sys", scope="system", scope_id=sysm.id, starts_at=t0, ends_at=t0 + dt.timedelta(hours=2))])
    s.commit()
    data = export.build(s, PASS)
    # new install: other CI ids, vm2 never appears; an automatic row already holds vm1
    for m in (MaintWindow, StdAgentExemption, SystemMember):
        s.query(m).delete()
    s.query(Ci).filter(Ci.name.like("b4-%")).delete(synchronize_session=False)
    s.add(Ci(type="hypervisor_host", name="b4-pad", source_kind="vcenter", source_key="pad", status="active", attrs="{}"))
    s.flush()
    new1 = Ci(type="vm", name="b4-vm1", source_kind="vcenter", source_key="uuid-b4-1", status="active", attrs="{}")
    s.add(new1)
    s.flush()
    s.add(SystemMember(ci_id=new1.id, system_id=sysm.id, source="rule"))
    s.commit()
    yield data, new1.id
    for m in (MaintWindow, StdAgentExemption, SystemMember):
        s.query(m).delete()
    s.query(System).filter(System.code == "SYS-B4").delete()
    s.query(Ci).filter(Ci.name.like("b4-%")).delete(synchronize_session=False)
    s.commit()
    s.close()


def test_relink(admin, relink_src):  # noqa: F811
    data, new1 = relink_src
    for _ in range(2):                                                  # the second run changes nothing
        r = _upload(admin, "restore/relink", data, passphrase=PASS)
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["matched"] == {"system_members": 1, "std_agent_exemption": 1, "maint_window": 1}
        assert out["kept"] == 0
        assert out["unmatched"] == 1 and out["samples"] == [{"table": "system_members", "name": "b4-vm2", "type": "vm"}]
        s = SessionLocal()
        m = s.query(SystemMember).filter(SystemMember.ci_id == new1).all()
        assert [(x.source, x.confidence) for x in m] == [("manual", "strong")]       # manual replaced the automatic row
        assert s.query(StdAgentExemption).filter_by(ci_id=new1, agent="sophos").count() == 1
        assert [(w.scope_id, w.series_id) for w in s.query(MaintWindow).filter_by(scope="ci")] == [(new1, "s-b4")]
        assert s.query(MaintWindow).count() == 1                       # the system window comes with the restore, not here
        s.close()
    assert _upload(admin, "restore/relink", data, passphrase="wrong password!!").status_code == 400


def test_relink_needs_cis(admin, relink_src):  # noqa: F811
    data, _ = relink_src
    s = SessionLocal()
    saved = s.query(Ci).all()
    rows = [{c.name: getattr(x, c.name) for c in Ci.__table__.columns} for x in saved]
    s.query(SystemMember).delete()
    s.query(Ci).delete()
    s.commit()
    try:
        r = _upload(admin, "restore/relink", data, passphrase=PASS)
        assert r.status_code == 409 and "Chưa có dữ liệu kiểm kê" in r.json()["detail"]
    finally:
        s.execute(Ci.__table__.insert(), rows)
        s.commit()
        s.close()


def test_relink_refused(app_, admin, relink_src):  # noqa: F811
    data, _ = relink_src
    s = SessionLocal()
    s.add_all([User(username="b4.plain", password_hash=hash_password(PW)),
               User(username="b4.owner", password_hash=hash_password(PW), access_scope="owner")])
    s.commit()
    s.close()
    try:
        for name in ("b4.plain", "b4.owner"):
            c = _login(app_, name)
            assert _upload(c, "restore/relink", data, passphrase=PASS).status_code == 403
            assert _upload(c, "restore/attachments", data).status_code == 403
    finally:
        s = SessionLocal()
        s.query(User).filter(User.username.in_(["b4.plain", "b4.owner"])).delete(synchronize_session=False)
        s.commit()
        s.close()


def test_relink_wrong_file_kept_and_missing_system(admin, relink_src):  # noqa: F811
    data, new1 = relink_src
    s = SessionLocal()
    other = System(code="SYS-B4X", name="Hệ thống B4X", name_norm="he thong b4x", owner_email="o@corp.example", department="D",
                   project="P", criticality=1, env="prod")
    s.add(other)
    s.flush()
    s.query(SystemMember).filter(SystemMember.ci_id == new1).update({"system_id": other.id, "source": "manual"})
    s.commit()
    try:
        out = _upload(admin, "restore/relink", data, passphrase=PASS).json()
        assert out["kept"] == 1 and out["matched"]["system_members"] == 0
        assert s.query(SystemMember).filter(SystemMember.ci_id == new1).one().system_id == other.id
        # the system of the file is gone here: counted as unmatched with the reason
        s.query(System).filter(System.code == "SYS-B4").delete()
        s.commit()
        out = _upload(admin, "restore/relink", data, passphrase=PASS).json()
        assert [x.get("reason") for x in out["samples"] if x["table"] == "system_members" and x["name"] == "b4-vm1"] == ["Hệ thống không còn ở bản cài này"]
        # same id, other code = the target was not restored from this file
        fid = next(r["id"] for r in json.loads(zipfile.ZipFile(io.BytesIO(data)).read("tables/systems.json")) if r["code"] == "SYS-B4")
        s.query(System).filter(System.code == "SYS-B4X").delete()
        s.add(System(id=fid, code="SYS-B4Z", name="Khác", name_norm="khac b4", owner_email="o@corp.example", department="D",
                     project="P", criticality=1, env="prod"))
        s.commit()
        r = _upload(admin, "restore/relink", data, passphrase=PASS)
        assert r.status_code == 409 and "không khớp" in r.json()["detail"]
    finally:
        s.query(SystemMember).delete()
        s.query(System).filter(System.code.in_(["SYS-B4X", "SYS-B4Z", "SYS-B4"])).delete(synchronize_session=False)
        s.commit()
        s.close()



def test_restore_writes_system_windows_and_relink_roundtrip(admin, relink_src):  # noqa: F811
    data, new1 = relink_src
    s = SessionLocal()
    s.add(SpendFile(storage_key="b4k1", sha256="1" * 64, size_bytes=1, mime="application/pdf", original_name="s3.pdf", uploaded_by="t"))
    s.commit()
    for _ in range(2):
        r = _upload(admin, "restore", data, passphrase=PASS, overwrite="true")
        assert r.status_code == 200, r.text
        s.expire_all()
        assert [w.title for w in s.query(MaintWindow).filter_by(scope="system")] == ["sys"]
        assert _upload(admin, "restore/relink", data, passphrase=PASS).json()["matched"]["maint_window"] == 1
        assert sorted(w.scope for w in s.query(MaintWindow)) == ["ci", "system"]
    s.query(SpendFile).delete()
    s.commit()
    s.close()


def test_restored_files_point_at_this_store(admin, app_):  # noqa: F811
    s = SessionLocal()
    s.query(SpendFile).delete()
    s.commit()
    a = _file(s, b"q1" * 20, "q1.pdf")
    s.commit()
    try:
        pack = attachments.part(s, 1, a.id, a.id)
        a.blob_backend = "s3"                       # exported from an install that used S3
        s.commit()
        data = export.build(s, PASS)
        s.commit()                                  # end the REPEATABLE READ snapshot of the export
        _drop_blob(SpendFile(storage_key=a.storage_key, blob_backend=blobstore.configured_backend()))
        assert _upload(admin, "restore", data, passphrase=PASS, overwrite="true").status_code == 200
        s.expire_all()
        row = s.get(SpendFile, a.id)
        assert row.blob_backend == blobstore.configured_backend()
        assert _upload(admin, "restore/attachments", pack).json()["stored"] == 1
        assert spend_files.read_bytes(s.get(SpendFile, a.id)) == b"q1" * 20
    finally:
        s.query(SpendFile).delete()
        s.commit()
        s.close()


def test_pack_plan_and_load_limits(admin, app_):  # noqa: F811
    s = SessionLocal()
    s.query(SpendFile).delete()
    s.add_all(SpendFile(storage_key=f"b4p{i}", sha256=f"{i:064d}", size_bytes=1, mime="application/pdf", original_name=f"p{i}.pdf", uploaded_by="t")
              for i in range(450))
    s.commit()
    try:
        assert [p["files"] for p in attachments.plan(s)] == [400, 50]
    finally:
        s.query(SpendFile).delete()
        s.commit()
        s.close()
    big = _zip({"part": 1, "firstId": 1, "lastId": 1, "files": []}, {f"{i:064d}": b"x" for i in range(900)})   # older build: > 500 entries
    assert _upload(admin, "restore/attachments", big).status_code == 200
