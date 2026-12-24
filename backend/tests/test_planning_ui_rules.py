"""Quy hoạch (UI9-5): what an approval needs per kind of request, and the host-removal limit of the licence what-if."""
import pytest

from app import capacity
from app.itsm import process
from app.licensing import whatif
from app.licensing.os_classify import classify_vm
from app.shared.errors import FieldError


def _refused(kind, lines):
    with pytest.raises(FieldError) as e:
        process.check_lines(kind, lines)
    return e.value.field


def test_new_vm_needs_vcpu_and_ram_on_every_row():
    assert _refused("new_vm", [{"vm_name": "", "vcpu": "", "ram_gb": "", "qty": "1"}]) == "items.0.vm_name"
    assert _refused("new_vm", [{"vm_name": "a", "vcpu": "4", "ram_gb": ""}]) == "items.0.ram_gb"
    assert _refused("new_vm", [{"vcpu": "4", "ram_gb": "8"}, {"vcpu": "x", "ram_gb": "8"}]) == "items.1.vcpu"
    assert _refused("new_vm", [{"vcpu": "4", "ram_gb": "8", "qty": "0"}]) == "items.0.qty"
    out = process.check_lines("new_vm", [{"vcpu": "4", "ram_gb": "8", "qty": ""}, {"vcpu": "", "ram_gb": "", "qty": "1"}])
    assert [(x["vcpu"], x["ram_gb"], x["qty"]) for x in out] == [(4.0, 8.0, 1)]


def test_resize_needs_one_to_be_value_and_decommission_one_row():
    assert _refused("resize", [{"vm_name": "a", "vcpu_before": "2"}]) == "items.0.vcpu"
    assert process.check_lines("resize", [{"vm_name": "a", "ram_gb": "16"}])[0]["ram_gb"] == 16.0
    assert process.check_lines("decommission", [{"vm_name": "a"}])[0]["vm_name"] == "a"
    assert _refused("decommission", []) == "items.0.vm_name"


@pytest.mark.parametrize("hosts,count,message", [(3, 3, "tối đa 2"), (3, 99, "tối đa 2"), (1, 1, "không giảm được")])
def test_whatif_remove_host_keeps_one_host(hosts, count, message):
    rows = [{"host": f"h{i}", "cluster": "CL1", "vcenterKey": "v", "cores": 32, "cpuSockets": 2, "ramGB": 512} for i in range(hosts)]
    with pytest.raises(ValueError, match=message):
        whatif.run_whatif(rows, [], {}, [], {}, capacity.Policy(), {"type": "remove_host", "cluster": "CL1", "count": count}, classify_vm)
