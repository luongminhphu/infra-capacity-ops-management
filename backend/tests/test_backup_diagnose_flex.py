"""N0b-2c (NB-F1): Flex hardware as evidence in backup diagnosis — evidence only, never a cause."""
import datetime as dt
from types import SimpleNamespace

from app.backup import diagnose, service as bk_service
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


def hw(components=(), media=("media01",), nbu="n", hw_error=None):
    return [{"nbuKey": nbu, "mediaHosts": set(media), "node": "node1", "lastCached": vn(8),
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


def test_hw_error_applies_to_every_group_only_when_it_began_before_the_cluster_ended():
    win = run(jobs(150), flex_hw=hw(hw_error={"code": "E5", "since": FIRST}))["diagnoses"][0]
    assert win["group"] == "window"
    assert [e["text"] for e in FLEX(win)] == ["Không đọc được sức khoẻ phần cứng node node1 (mã E5) từ " + FLEX(win)[0]["text"].split(" từ ")[1]]
    assert FLEX(win)[0]["text"].endswith("— lỗi phần cứng có thể không hiện") and FLEX(win)[0]["confidence"] == "current_only"
    late = FIRST + dt.timedelta(days=1)
    assert FLEX(run(jobs(150), flex_hw=hw(hw_error={"code": "E5", "since": late}))["diagnoses"][0]) == []
    assert FLEX(run(jobs(150), flex_hw=hw(hw_error={"code": "E5", "since": None}))["diagnoses"][0]) == []


def test_type_tokens_pick_the_group():
    def groups(t):
        c = [comp(t, "1", FIRST)]
        return (len(FLEX(run(jobs(), flex_hw=hw(c))["diagnoses"][0])), len(FLEX(run(jobs(58), flex_hw=hw(c))["diagnoses"][0])))
    for t in ("Enclosure Fan", "Enclosure Power", "Fan Controller", "Support", "Transport", "Mechanical"):
        assert groups(t) == (0, 0), t
    assert groups("Disk") == (1, 0) and groups("RAID Controller") == (1, 0)
    assert groups("Fibre Channel") == (0, 1) and groups("HBA") == (0, 1)


def test_component_that_began_after_the_cluster_is_dropped_and_matched_is_measured_at_since():
    assert FLEX(run(jobs(), flex_hw=hw([comp("Disk", "1", FIRST + dt.timedelta(days=1))]))["diagnoses"][0]) == []
    e = FLEX(run(jobs(), flex_hw=hw([comp("Disk", "1", FIRST)]))["diagnoses"][0])[0]
    assert e["confidence"] == "matched" and e["measuredAt"] == diagnose.to_iso_utc(FIRST)


def test_persistent_cluster_never_matches_and_unknown_since_is_current_only():
    d = run(jobs(), flex_hw=hw([comp("Disk", "1", FIRST), comp("Disk", "2", None)]))["diagnoses"][0]
    assert d["kind"] == "spike" and [e["confidence"] for e in FLEX(d)] == ["matched", "current_only"]
    assert "không rõ thời điểm" in FLEX(d)[1]["text"]
    prior = [job(1000 + i, 129, vn(1) - dt.timedelta(days=1 + i % 3) + dt.timedelta(minutes=i)) for i in range(150)]
    d = run(jobs(n=10) + prior, flex_hw=hw([comp("Disk", "1", FIRST)]))["diagnoses"][0]
    assert d["kind"] == "persistent" and [e["confidence"] for e in FLEX(d)] == ["current_only"]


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
    assert [(e["nbuKey"], e["mediaHosts"], [(c["type"], c["id"], c["state"]) for c in e["components"]]) for e in out
            if e["node"] == node.name] == [(NBU, {"nbu"}, [("Disk", "7", "Failed")])]
    calls = []
    monkeypatch.setattr(flex_service, "diagnose_hw", lambda d: calls.append(1) or [])
    bk_service.diagnose_report(db, [NBU], DAY)
    assert calls == [1]
