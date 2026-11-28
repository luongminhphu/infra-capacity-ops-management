"""vcenter/events.parse: clone / deploy / register events become vm_created for the target VM."""
import datetime as dt
from types import SimpleNamespace as NS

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
