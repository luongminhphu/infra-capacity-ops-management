"""UI12 P5: rules of the sizing / planning / request pages that a later edit could silently undo."""
from pathlib import Path

from app import sizing

VIEWS = Path(__file__).resolve().parents[2] / "frontend" / "js" / "views"


def _js(name):
    return (VIEWS / name).read_text(encoding="utf-8")


def test_sizing_findings_say_cluster():
    vms = [sizing.VmSpec(name="db-backup-01", qty=40, vcpu=16, ram_gb=128, disk_gb=500)]
    profiles = [sizing.HostProfile(name="2x32", sockets=2, cores_per_socket=32, ram_gb=512)]
    text = str(sizing.build_sizing(vms, sizing.SizingParams(), profiles)["analysis"])
    assert "cluster" in text and "cụm" not in text.lower()


def test_budget_push_is_not_offered_without_a_host_price():
    js = _js("itsm.js")
    body = js[js.index("function itsmPushBtn"):js.index("function itsmPlanVerdict")]
    assert body.index("node.unitPrice === null") < body.index("data-itsm-push")
    assert "sẽ ghi 0 đ" not in js


def test_sizing_compares_with_policy_when_ratios_differ():
    js = _js("sizing_result.js")
    assert "buildCapacityModel(Array.from" in js and "% so với chính sách" in js
