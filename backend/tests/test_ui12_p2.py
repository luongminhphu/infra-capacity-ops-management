"""UI12 P2: the guest-disk list and its Inbox wording (same VMs, levels unchanged)."""
from app import inbox, infra


def _metrics(level):
    disk = {"fs": "/data", "usedPct": 97.0, "totalGB": 100.0, "daysToFull": None, "level": level, "stale": False, "measuredAt": None}
    ok = {**disk, "fs": "/", "usedPct": 40.0, "level": "ok"}
    return {("vc1", "vm-a"): {"vcenterKey": "vc1", "vm": "vm-a", "confidence": "high", "level": level, "disks": [disk, ok], "memory": None}}


def test_guest_disks_rows_and_inbox_wording(monkeypatch):
    from app import data_access, vm_ip
    from app.monitoring import service as monitoring
    monkeypatch.setattr(monitoring, "vm_metrics", lambda db: _metrics("crit"))
    monkeypatch.setattr(data_access, "get_latest_combined", lambda db, keys=None: ([], [{"vcenterKey": "vc1", "vm": "vm-a", "cluster": "C1", "host": "h1"}], []))
    monkeypatch.setattr(vm_ip, "attach", lambda db, rows: rows)

    rows = infra.guest_disks(None)
    assert [(r["fs"], r["level"], r["cluster"], r["inbox"]) for r in rows] == [("/data", "crit", "C1", True)]   # AN TOÀN partitions left out

    it = inbox.guestdisk_items(None)[0]
    assert it["level"] == "bad" and it["page"] == "infra-guest" and it["query"] == "vm=vm-a"
    assert "Ổ đang VƯỢT NGƯỠNG; Inbox ghi CẢNH BÁO" in it["detail"]

    monkeypatch.setattr(monitoring, "vm_metrics", lambda db: _metrics("bad"))
    assert "Inbox ghi CẢNH BÁO" not in inbox.guestdisk_items(None)[0]["detail"]
