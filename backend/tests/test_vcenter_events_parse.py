"""vcenter/events.parse: clone / deploy / register events become vm_created for the target VM."""
import datetime as dt
from types import SimpleNamespace as NS

from pyVmomi import SoapAdapter, vim

from app.vcenter import events


def _ev(cls_name):
    cls = type(cls_name, (), {})
    e = cls()
    e.key, e.vm, e.userName = 5, NS(name="new01"), "ops"
    e.createdTime = dt.datetime(2026, 11, 1, 3, 0)
    return e


def test_clone_deploy_register_are_vm_created():
    for t in ("VmClonedEvent", "VmDeployedEvent", "VmRegisteredEvent", "VmCreatedEvent"):
        r = events.parse(_ev(t))
        assert (r["kind"], r["objectType"], r["objectName"], r["eventType"]) == ("vm_created", "vm", "new01", t)


AT = dt.datetime(2026, 11, 1, 3, 0, tzinfo=dt.timezone.utc)


def _wire(e):
    """The event as pyVmomi hands it over after reading vCenter's answer."""
    return SoapAdapter.Deserialize(SoapAdapter.Serialize(e, version="vim.version.version9"), type(e))


def test_every_watched_type_exists_in_pyvmomi():
    """pyVmomi names its classes "vim.event.X": before VC-1 no event of a real vCenter was kept."""
    for name, kind in events.KIND_OF.items():
        assert events.parse(getattr(vim.event, name)())["kind"] == kind


def test_ha_names_the_failed_host():
    host = vim.event.HostEventArgument(name="esx01", host=vim.HostSystem("host-1"))
    r = events.parse(_wire(vim.event.DasHostFailedEvent(key=5, userName="", createdTime=AT, failedHost=host)))
    assert (r["objectType"], r["objectName"], r["detail"]["host"]) == ("host", "esx01", "esx01")
