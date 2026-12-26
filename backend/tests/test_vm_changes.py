"""VC-1: what a VmReconfiguredEvent changed, without keeping any free text of the VM (vcenter/vm_changes.py)."""
import datetime as dt
import json

from pyVmomi import vim

from app.vcenter import demo_generator as demo
from app.vcenter import events, vm_changes as V

SECRET = "hunter2-S3cr3t"
AT = dt.datetime(2026, 12, 20, 3, 0)


def _ev(modified=None, added=None, spec=None, diff=True):
    e = vim.event.VmReconfiguredEvent(key=7, createdTime=AT, userName="LAB\\an", vm=vim.event.VmEventArgument(name="app.01", vm=vim.VirtualMachine("vm-1")),
                                      configSpec=vim.vm.ConfigSpec(**(spec or {})))
    if diff:
        e.configChanges = vim.event.ChangesInfoEventArgument(modified=modified, added=added)
    e.fullFormattedMessage = f"Reconfigured app.01 on esx in dc.\n\nModified:\n{modified or ''}\nAdded:\n{added or ''}"
    return e


def _disk(op, kb, key=2001):
    return vim.vm.device.VirtualDeviceSpec(operation=op, device=vim.vm.device.VirtualDisk(key=key, capacityInKB=kb))


def test_old_and_new_values_from_both_sources():
    r = events.parse(_ev("\n\nconfig.hardware.numCPU: 8 -> 4; \n\nconfig.hardware.memoryMB: 16384 -> 8192; \n\nconfig.cpuAllocation.limit: -1 -> 2000; \n",
                         spec={"numCPUs": 4, "memoryMB": 8192, "cpuAllocation": vim.ResourceAllocationInfo(limit=2000)}))
    assert r["kind"] == "vm_reconfigured" and r["detail"]["changeState"] == "resource"
    assert r["detail"]["changes"] == [{"key": "vcpu", "from": 8, "to": 4}, {"key": "ramMB", "from": 16384, "to": 8192},
                                      {"key": "cpuLimitMhz", "from": -1, "to": 2000}]
    assert r["message"] == "vCPU 8 → 4, RAM 16 → 8 GB, CPU limit không giới hạn → 2.000 MHz"


def test_no_free_text_is_kept_and_a_value_cannot_forge_a_change():
    evil = f'{SECRET}"; \n\nconfig.hardware.numCPU: 1 -> 9; \n\nconfig.hardware.memoryMB: 1 -> 2; \n'
    r = events.parse(_ev(f'config.extraConfig("guestinfo.userdata").value: "" -> "{evil}"; \n', added=f'config.annotation: "{SECRET}"',
                         spec={"annotation": SECRET, "extraConfig": [vim.option.OptionValue(key="guestinfo.userdata", value=evil)]}))
    assert SECRET not in json.dumps(r, default=str) and "guestinfo" not in json.dumps(r, default=str)
    assert r["detail"]["changes"] == [] and r["detail"]["changeState"] == "other"
    assert r["message"].startswith("Tham số khác")


def test_a_resent_value_is_not_a_change():
    """Terraform sends numCPUs in every spec; only the note changed."""
    d = V.read(_ev('config.annotation: "a" -> "b"; \n', spec={"numCPUs": 4, "memoryMB": 8192, "annotation": "b"}))
    assert d == {"changes": [], "changeState": "other"}


def test_unread_text_is_unknown_not_other():
    assert V.read(_ev("numCPU = 4 (was 8)", spec={"numCPUs": 4}))["changeState"] == "unknown"
    assert V.read(_ev(None, spec={}, diff=False)) == {"changes": [], "changeState": "unknown"}
    assert V.describe({"changes": [], "changeState": "unknown"}) == "Có đổi cấu hình, chưa rõ nội dung"
    d = V.read(_ev(spec={"numCPUs": 4}, diff=False))                             # no text at all: the new value only
    assert (d["changeState"], V.describe(d)) == ("resource", "vCPU → 4 (chưa rõ giá trị trước)")


def test_devices():
    nic = vim.vm.device.VirtualDeviceSpec(operation="add", device=vim.vm.device.VirtualVmxnet3(key=-1))
    d = V.read(_ev("config.hardware.device(2001).capacityInKB: 104857600 -> 209715200; \n", added="config.hardware.device(2002): (…)",
                   spec={"deviceChange": [_disk("edit", 209715200), _disk("add", 52428800, 2002), _disk("add", 52428800, 2003), _disk("remove", 0, 2004), nic]}))
    assert d["changeState"] == "resource"
    assert V.describe(d) == "Sửa đĩa 100 → 200 GB, thêm đĩa 50 GB × 2, bớt đĩa, thêm card mạng"
    only = V.read(_ev("config.hardware.device(2001).shares.shares: 1000 -> 2000; \n", spec={"deviceChange": [_disk("edit", 0)]}))
    assert (only["changeState"], V.describe(only)) == ("other", "Sửa đĩa")
    odd = V.read(_ev("config.hardware.device(2001).capacityInKB: 100 GB => 200 GB; \n", spec={"deviceChange": [_disk("edit", 209715200)]}))
    assert odd["changeState"] == "unknown"                                       # resized, in a form not read here
    cd = vim.vm.device.VirtualDeviceSpec(operation="edit", device=vim.vm.device.VirtualCdrom(key=3000))
    assert V.read(_ev("x", spec={"deviceChange": [cd]}))["changeState"] == "other"


def test_an_event_that_breaks_the_reader_does_not_stop_the_log(monkeypatch):
    monkeypatch.setattr(V, "read", lambda ev: 1 / 0)
    assert events.parse(_ev(spec={"numCPUs": 4}))["message"] == "Có đổi cấu hình, chưa rõ nội dung"


def test_every_field_has_a_sentence():
    ch = [{"key": k, "from": None, "to": True if k.endswith("Add") else 1536} for k in V.FIELDS]
    assert V.describe({"changes": ch, "changeState": "resource"}) == (
        "vCPU chưa đặt → 1.536, core mỗi socket chưa đặt → 1.536, RAM chưa đặt → 1,5 GB, CPU limit chưa đặt → 1.536 MHz, "
        "CPU reservation chưa đặt → 1.536 MHz, memory limit chưa đặt → 1,5 GB, memory reservation chưa đặt → 1,5 GB, "
        "CPU hot-add chưa đặt → bật, memory hot-add chưa đặt → bật")


def test_demo_events_have_the_same_shape():
    from app.config import VCenterConfig
    cfg = VCenterConfig("vc1", "Demo", "demo", 443, "", "", False, demo=True)
    hosts, vms = demo.collect_inventory(cfg)[:2]
    got = [e for e in demo.collect_events(cfg, hosts, vms, AT - dt.timedelta(hours=24), AT) if e["kind"] == "vm_reconfigured"]
    assert got and all(e["message"] == V.describe(e["detail"]) for e in got)
    assert {"resource", "other"} == {e["detail"]["changeState"] for e in got}
