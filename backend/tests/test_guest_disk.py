"""GD-2: partition level (pure), per-VM metrics from Zabbix item state, Inbox source guestdisk, alert rule default."""
import datetime as dt
import json

from app import alert_rules, inbox
from app.cmdb.models import Ci
from app.monitoring import service as mon
from app.monitoring.models import ZbxItemState
from test_cmdb import db  # noqa: F401  (fixture: private SQLite)

NOW = dt.datetime.utcnow().replace(microsecond=0)
TB = 1024 ** 4


def test_fs_level_cases():
    assert mon.fs_level(95, None, None, None, NOW, NOW) == ("crit", None, False)
    assert mon.fs_level(90.5, None, None, None, NOW, NOW)[0] == "bad"
    assert mon.fs_level(86, None, None, None, NOW, NOW)[0] == "warn"
    assert mon.fs_level(70, None, 1.5, 30, NOW, NOW) == ("warn", 20.0, False)             # full in 20 days
    assert mon.fs_level(70, None, 1.5, 5, NOW, NOW) == ("ok", None, False)                # trend too short
    assert mon.fs_level(92, 2 * TB, None, None, NOW, NOW)[0] == "ok"                      # 163 GB free
    assert mon.fs_level(92, 2 * TB, 2.0, 30, NOW, NOW)[0] == "bad"                        # ... unless it fills in 4 days
    assert mon.fs_level(97, 100 * 1024 ** 3, None, None, NOW, NOW)[0] == "crit"           # 3 GB free
    assert mon.fs_level(97, None, None, None, NOW - dt.timedelta(days=2), NOW) == (None, None, True)
    assert mon.fs_level(None, None, None, None, None, NOW) == (None, None, False)


def _vm(db, name, hosts, confidence="high", vc="vc1"):
    db.add(Ci(type="vm", name=name, source_kind="vcenter", source_key=f"{vc}:{name}", attrs=json.dumps(
        {"vcenterKey": vc, "zabbix": {"monitored": True, "confidence": confidence, "hosts": [{"source": "z", "hostid": h} for h in hosts]}})))


def _fs(db, hostid, fs, used, total=100 * 1024 ** 3, slope=None, days=None, at=NOW):
    db.add(ZbxItemState(source_key="z", hostid=hostid, kind="fs", fs=fs, used_pct=used, total_bytes=total, measured_at=at,
                        slope_pct_day=slope, trend_days=days))


def test_vm_metrics_and_inbox_items(db):  # noqa: F811
    _vm(db, "vm-a", ["1"]), _vm(db, "vm-b", ["2"]), _vm(db, "vm-c", ["3"]), _vm(db, "vm-d", ["4", "5"])
    _fs(db, "1", "C:", 96.1), _fs(db, "1", "D:", 40)
    _fs(db, "2", "/", 86)                                    # steady THEO DÕI: card only
    _fs(db, "3", "/var", 60, slope=2.0, days=30)             # fills in 20 days
    db.add(ZbxItemState(source_key="z", hostid="1", kind="mem", fs="", used_pct=40, peak_pct=55, total_bytes=8 * 1024 ** 3, measured_at=NOW, trend_days=30, trend_at=NOW))
    db.add(ZbxItemState(source_key="z", hostid="4", kind="mem", fs="", used_pct=40, peak_pct=55, total_bytes=8 * 1024 ** 3, measured_at=NOW, trend_days=30))
    db.commit()
    m = mon.vm_metrics(db, NOW)
    assert m[("vc1", "vm-a")]["level"] == "crit" and [d["fs"] for d in m[("vc1", "vm-a")]["disks"]] == ["C:", "D:"]
    assert m[("vc1", "vm-a")]["memory"] == {"usedPct": 40, "peakPct": 55, "totalGB": 8.0, "trendDays": 30}
    assert m[("vc1", "vm-d")]["memory"] is None              # two hosts: no RAM figure
    assert mon.vm_metrics(db, NOW + dt.timedelta(days=3))[("vc1", "vm-a")]["memory"] is None   # Gate 2 F2: stale trend feeds no money
    assert mon.vm_block(db, {"hosts": [{"source": "z", "hostid": "1"}], "confidence": "medium"})["memory"] is None
    items = [i for i in inbox.guestdisk_items(db)]
    by = {i["title"]: i for i in items}
    assert len(items) == 2 and "VM vm-a: ổ C: dùng 96,1 %" in by and by["VM vm-a: ổ C: dùng 96,1 %"]["level"] == "bad"   # capped: not SLA downtime
    c = by["VM vm-c: ổ /var dùng 60,0 % · đầy sau ~20 ngày"]
    assert c["level"] == "warn" and c["alertKey"] == "gd|vc1|vm-c" and c["events"][0]["entity"]["name"] == "vm-c"


def test_guestdisk_rule_off_by_default():
    assert alert_rules.SOURCES["guestdisk"][1:] == (False, "bad")
    assert "guestdisk" in inbox.SOURCE_LABELS
