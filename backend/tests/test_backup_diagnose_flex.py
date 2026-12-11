"""N0b-2c (NB-F1): Flex hardware as evidence in backup diagnosis — evidence only, never a cause."""
import datetime as dt
from types import SimpleNamespace

from app.backup import service as bk_service
from app.config import get_settings
from app.flex import service as flex_service
from app.flex.models import FlexComponent, FlexNode
from test_backup_diagnose import DAY, job, run, vn
from test_flex_service import KEY, NBU, db  # noqa: F401  (fixture)
from test_spend_opex import admin, app_  # noqa: F401  (fixtures)


def jobs(group_code=129, media="media01", n=40):
    return [job(i, group_code, vn(1) + dt.timedelta(minutes=i), media=media) for i in range(1, n + 1)]


def comp(type_, id_, since, state="Failed"):
    return {"type": type_, "id": id_, "state": state, "level": "crit", "since": since}


def hw(components=(), media=("media01",), nbu="n", responding=True, hw_error=None):
    return [{"nbuKey": nbu, "mediaHosts": set(media), "node": "node1", "lastCached": vn(8), "responding": responding,
             "hwError": hw_error, "components": list(components)}]


FIRST = vn(1, 1)                                   # firstAt of jobs() = the job ending at 01:01 VN time (job 1)
FLEX = lambda d: [e for e in d["evidence"] if e["kind"] == "flex"]  # noqa: E731


def test_old_psu_failure_is_no_evidence_but_old_disk_is_current_only():
    base = run(jobs())["diagnoses"][0]
    old = dt.datetime.utcnow() - dt.timedelta(days=20)
    d = run(jobs(), flex_hw=hw([comp("PSU", "1", old)]))["diagnoses"][0]
    assert FLEX(d) == [] and (d["cause"], d["confidence"], d["level"]) == (base["cause"], base["confidence"], base["level"])
    d = run(jobs(), flex_hw=hw([comp("Disk", "7", old, "Degraded")]))["diagnoses"][0]
    assert [(e["confidence"], e["text"].startswith("Node node1: Disk 7 Degraded (từ ")) for e in FLEX(d)] == [("current_only", True)]
    assert "không chắc liên quan" in FLEX(d)[0]["text"] and FLEX(d)[0]["measuredAt"]
    assert (d["cause"], d["confidence"], d["level"]) == (base["cause"], base["confidence"], base["level"])


def test_disk_failing_just_before_the_cluster_is_matched_yet_cause_stays_code_only():
    d = run(jobs(), flex_hw=hw([comp("Disk", "3", FIRST - dt.timedelta(minutes=30))]), slack=dt.timedelta(hours=2))["diagnoses"][0]
    assert [e["confidence"] for e in FLEX(d)] == ["matched"] and "không chắc" not in FLEX(d)[0]["text"]
    assert d["confidence"] == "code_only" and d["cause"].endswith("chưa có bằng chứng ngoài mã lỗi")
    assert any(t["text"].startswith("Node node1: Disk 3") for t in d["timeline"])


def test_other_media_server_or_nbu_key_gets_nothing():
    c = [comp("Disk", "1", FIRST)]
    assert FLEX(run(jobs(media="media02"), flex_hw=hw(c))["diagnoses"][0]) == []
    assert FLEX(run(jobs(), flex_hw=hw(c, nbu="other"))["diagnoses"][0]) == []


def test_group_mapping_client_yes_window_no():
    nic = [comp("NIC", "eth0", FIRST)]
    assert len(FLEX(run(jobs(58), flex_hw=hw(nic))["diagnoses"][0])) == 1      # 58 = client group
    assert FLEX(run(jobs(150), flex_hw=hw(nic))["diagnoses"][0]) == []         # 150 = window group


def test_unresponsive_node_and_hw_error_apply_to_every_group():
    win = run(jobs(150), flex_hw=hw(responding=False, hw_error={"code": "E5", "since": FIRST}))["diagnoses"][0]
    assert win["group"] == "window"
    assert [e["text"] for e in FLEX(win)] == ["Node node1 không phản hồi ở lần đọc gần nhất",
                                              "Không đọc được sức khoẻ phần cứng node node1 (mã E5) từ " + FLEX(win)[1]["text"].split(" từ ")[1]]
    assert {e["confidence"] for e in FLEX(win)} == {"current_only"}


def test_at_most_five_flex_evidence():
    d = run(jobs(), flex_hw=hw([comp("Disk", str(i), FIRST) for i in range(7)]))["diagnoses"][0]
    assert len(FLEX(d)) == 5


def test_diagnose_hw_reads_flex_once_and_report_passes_it(db, monkeypatch):
    node = db.query(FlexNode).filter_by(source_key=KEY).first()
    db.query(FlexComponent).filter_by(source_key=KEY).delete()
    db.add(FlexComponent(source_key=KEY, node=node.name, enclosure_kind="n", enclosure_id="", type="Disk", comp_id="7", state="Failed",
                         level="crit", state_since=dt.datetime(2026, 12, 9, 1)))
    db.add(FlexComponent(source_key=KEY, node=node.name, enclosure_kind="n", enclosure_id="", type="Fan", comp_id="1", state="OK", level="ok"))
    from app.flex.models import FlexSourceState
    st = db.get(FlexSourceState, KEY)
    st.instances_json = '[{"application": "NetBackupMaster", "hostname": "nbu.demo.local", "nodes": ["%s"]}]' % node.name
    db.commit()
    real = get_settings()
    monkeypatch.setattr(flex_service, "get_settings", lambda: SimpleNamespace(flex=real.flex, netbackups=lambda: [SimpleNamespace(key=NBU, host="nbu.demo.local")]))
    out = flex_service.diagnose_hw(db)
    assert [(e["nbuKey"], e["mediaHosts"], e["responding"], [(c["type"], c["id"]) for c in e["components"]]) for e in out
            if e["node"] == node.name] == [(NBU, {"nbu"}, not node.error, [("Disk", "7")])]
    calls = []
    monkeypatch.setattr(flex_service, "diagnose_hw", lambda d: calls.append(1) or [])
    bk_service.diagnose_report(db, [NBU], DAY)
    assert calls == [1]
