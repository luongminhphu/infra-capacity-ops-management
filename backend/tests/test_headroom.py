"""Inbox `headroom` (host over threshold / cluster that cannot lose a host) and the amount in over-limit findings."""
from app import alert_rules, capacity, data_access, inbox
from app.events import service as events

HOSTS = [{"host": f"h{i}", "cluster": "c1", "vcenterKey": "vc1", "cores": 32, "ramGB": 256} for i in range(3)]


def _vms(per_host_ram):
    return [{"vm": f"v{i}", "host": f"h{i}", "cluster": "c1", "vcenterKey": "vc1", "vcpu": 4, "ramGB": ram,
             "isPoweredOn": True} for i, ram in enumerate(per_host_ram)]


def _items(monkeypatch, vms):
    policy = capacity.Policy(ram_overcommit_max=0.6)
    monkeypatch.setattr(data_access, "get_latest_combined", lambda *a, **k: (HOSTS, vms, None))
    monkeypatch.setattr(data_access, "get_effective_policy", lambda *a, **k: policy)
    return inbox.headroom_items(None), policy


def test_one_item_per_cluster(monkeypatch):
    # limit 0,6 x 256 = 153,6 GB; h0 = 208 GB (135 %) is over; after losing one host 448 / 512 GB = 146 %
    items, policy = _items(monkeypatch, _vms([208, 120, 120]))
    assert [(i["level"], i["page"], i["ci"]["type"]) for i in items] == [("crit", "dashboard", "cluster")]
    assert items[0]["title"] == "Cluster c1: 1 host vượt ngưỡng RAM, không chịu được mất 1 host"
    ram = [f for f in capacity.build_compliance_findings(HOSTS, _vms([208, 120, 120]), policy) if f["type"] == "host_ram" and f["entity"] == "h0"][0]
    assert ram["recommendation"].startswith("Cần dời ít nhất 55 GB RAM")


def test_nothing_when_within_limits(monkeypatch):
    assert _items(monkeypatch, _vms([64, 64, 64]))[0] == []


def test_inbox_only():
    assert "headroom" not in events.SOURCES and "headroom" not in alert_rules.SOURCES
