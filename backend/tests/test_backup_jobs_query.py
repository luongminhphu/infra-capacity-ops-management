"""analysis.query_jobs: SQL filter + page must equal the old Python filter over iter_jobs."""
import datetime as dt

from app.backup import analysis
from app.database import SessionLocal
from app.models import BackupJob
from test_spend_opex import admin, app_  # noqa: F401  (fixtures: app_ creates the schema)

NOW = dt.datetime(2026, 11, 11, 3, 0, 0)
SINCE = NOW - dt.timedelta(days=7)
# (nbu_key, job_id, category, status, client, policy, hours ago)
ROWS = [("a", 1001, "backup", 0, "web01.corp", "WIN-FS", 1), ("a", 1002, "backup", 1, "db01.corp", "SQL-PROD", 2),
        ("a", 1003, "backup", 96, "web01.corp", "SQL-PROD", 3), ("a", 1004, "copy", None, "app_01", "VM-COPY", 4),
        ("b", 1005, "backup", 9999, "db02.corp", "WIN-FS", 5), ("b", 1006, "copy", 0, "web02", "VM-COPY", 6),
        ("b", 1007, "backup", 0, "web02", "100%_X", 7), ("a", 1008, "backup", 0, "old01", "WIN-FS", 24 * 30)]


def _seed(app_):
    db = SessionLocal()
    db.query(BackupJob).delete()
    for i, (k, jid, cat, st, cl, pol, h) in enumerate(ROWS):
        db.add(BackupJob(nbu_key=k, job_id=jid, category=cat, status=st, client_name=cl, policy_name=pol, start_time=NOW - dt.timedelta(hours=h)))
    db.commit()
    return db


def _old(db, keys, category, outcome, needle):
    out = []
    for j in analysis.iter_jobs(db, keys, SINCE):
        if category != "all" and j["category"] != category:
            continue
        if outcome and j["outcome"] != outcome:
            continue
        if needle and not any(needle in str(j.get(f) or "").lower() for f in ("clientName", "policyName", "jobId", "statusText")):
            continue
        out.append(j["jobId"])
    return out


def _ids(db, keys=None, category="all", outcome=None, needle="", offset=0, limit=100):
    rows, total = analysis.query_jobs(db, keys, SINCE, category, outcome, needle, offset, limit)
    return [r["jobId"] for r in rows], total


def test_filters_match_old_python_filter_with_exact_counts(app_):
    db = _seed(app_)
    cases = [  # (keys, category, outcome, needle, expected ids)
        (None, "all", None, "", [1001, 1002, 1003, 1004, 1005, 1006, 1007]),
        (["a"], "all", None, "", [1001, 1002, 1003, 1004]),
        (None, "backup", None, "", [1001, 1002, 1003, 1005, 1007]),
        (None, "copy", None, "", [1004, 1006]),
        (None, "all", "success", "", [1001, 1006, 1007]),
        (None, "all", "partial", "", [1002]),
        (None, "all", "failed", "", [1003, 1005]),
        (None, "all", "running", "", [1004]),
        (None, "all", None, "WEB01".lower(), [1001, 1003]),
        (None, "all", None, "sql-prod", [1002, 1003]),
        (None, "all", None, "1005", [1005]),
        (None, "all", None, "100%_x", [1007]),
        (None, "all", None, "thành công một phần", [1002]),
        (None, "all", None, "đang chạy", [1004]),
        (None, "all", None, "mã lỗi 9999", [1005]),
        (["b"], "backup", "failed", "mã lỗi", [1005]),
    ]
    for keys, cat, out, needle, want in cases:
        assert _ids(db, keys, cat, out, needle) == (want, len(want)), (keys, cat, out, needle)
        assert _old(db, keys, cat, out, needle) == want, (keys, cat, out, needle)


def test_paging_total_is_unaffected_by_page(app_):
    db = _seed(app_)
    assert _ids(db, offset=0, limit=3) == ([1001, 1002, 1003], 7)
    assert _ids(db, offset=3, limit=3) == ([1004, 1005, 1006], 7)
    assert _ids(db, offset=6, limit=3) == ([1007], 7)
    assert _ids(db, offset=9, limit=3) == ([], 7)


def test_night_and_policy_are_filtered_in_sql(app_, admin):  # noqa: F811
    """One backup day = 12:00 → 12:00 VN, whatever `days` says; policies match exactly."""
    _seed(app_).close()
    ids = lambda **p: [r["jobId"] for r in admin.get("/api/backup/jobs", params={"category": "all", "days": 1, "limit": 1000, **p}).json()["rows"]]  # noqa: E731
    assert ids(night="2026-11-10") == [1001, 1002, 1003, 1004, 1005, 1006, 1007]      # 03:00–09:00 on the 11th belong to the 10th
    assert ids(night="2026-11-10", policy="SQL-PROD,VM-COPY") == [1002, 1003, 1004, 1006]
    assert ids(night="2026-11-11") == [] and ids(night="2026-10-11") == [1008]
    assert ids(night="2026-11-10", policy="SQL") == []


def test_bare_number_is_exact_code_or_job_id_and_ip_uses_the_ip_column(app_, monkeypatch):
    from app import vm_ip
    db = _seed(app_)
    monkeypatch.setattr(vm_ip, "index", lambda _db: {("", "web01"): "10.1.1.1", ("", "db02"): "10.1.1.12"})
    assert _ids(db, needle="96") == ([1003], 1)                      # error code, exactly (not 9999, not job 1096-like)
    assert _ids(db, needle="1005") == ([1005], 1) and _ids(db, needle="100") == ([1007], 1)   # part of the policy "100%_X", not of a job id
    assert _ids(db, needle="096") == ([], 0)                          # a leading zero is part of a name, never a code
    assert _ids(db, needle="01") == ([1001, 1002, 1003, 1004], 4)   # and a bare number still finds it in a name
    assert _ids(db, needle="10.1.1.1") == ([1001, 1003], 2)          # full IP = equal; FQDN client web01.corp → VM web01
    assert _ids(db, needle="10.1.1.") == ([1001, 1003, 1005], 3)     # incomplete = prefix (db02.corp → db02)
