from dataclasses import replace

import Mercurius
import pytest
from Auctor.Livy import Livy
from Mercurius import EventBus

from Custos.backends.base import Backend, VM
from Custos.config import VMConfig
from Custos.events import VM_STATE_CHANGED
from Custos.manager import VMManager
from Custos.types import DiskFormat, GuestOS, VMState


class MemoryBackend(Backend):
    def __init__(self):
        self.vms = {}

    def create(self, vm_id, config):
        if vm_id in self.vms:
            raise ValueError("duplicate VM")
        self.vms[vm_id] = VM(vm_id, config, VMState.STOPPED)
        return self.vms[vm_id]

    def start(self, vm_id):
        self.vms[vm_id] = replace(self.vms[vm_id], state=VMState.RUNNING)
        return self.vms[vm_id]

    def stop(self, vm_id):
        self.vms[vm_id] = replace(self.vms[vm_id], state=VMState.STOPPED)
        return self.vms[vm_id]

    def delete(self, vm_id, *, delete_disk=False):
        del self.vms[vm_id]

    def inspect(self, vm_id):
        return self.vms[vm_id]

    def list(self):
        return list(self.vms.values())


@pytest.fixture
def resources(tmp_path):
    Mercurius.init()
    bus = EventBus()
    livy = Livy("test", path=tmp_path / "test.log")
    assert livy.initialize()
    events = []
    bus.subscribe(VM_STATE_CHANGED, events.append)
    yield VMManager(MemoryBackend(), bus, livy), events, tmp_path / "test.log"
    assert bus.shutdown()
    livy.shutdown()


@pytest.fixture
def config(tmp_path):
    return VMConfig(GuestOS.LINUX, 2, 1024, tmp_path / "disk.qcow2", DiskFormat.QCOW2)


def test_manager_events_and_vm_log_categories(resources, config):
    manager, events, log = resources
    manager.create("one", config)
    manager.create("two", config)
    assert manager.start("one").state == VMState.RUNNING
    assert manager.inspect("two").state == VMState.STOPPED
    assert len(manager.list()) == 2
    manager.stop("one")
    manager.delete("one")
    assert manager.bus.shutdown()
    assert [(event.payload["vm_id"], event.payload["state"]) for event in events] == [
        ("one", VMState.CREATING), ("one", VMState.STOPPED),
        ("two", VMState.CREATING), ("two", VMState.STOPPED),
        ("one", VMState.RUNNING), ("one", VMState.STOPPED),
        ("one", VMState.DELETING), ("one", VMState.DELETED),
    ]
    assert events[4].payload["previous_state"] == VMState.STOPPED
    assert "Custos.VM.one" in log.read_text(encoding="utf-8")
    assert "Custos.VM.two" in log.read_text(encoding="utf-8")


def test_backend_failure_emits_error_and_preserves_exception(resources, config):
    manager, events, _ = resources
    manager.create("one", config)
    with pytest.raises(ValueError, match="duplicate VM"):
        manager.create("one", config)
    assert manager.bus.shutdown()
    assert events[-1].payload["state"] == VMState.ERROR
    assert events[-1].payload["details"]["error"] == "duplicate VM"
    assert manager.inspect("one").state == VMState.STOPPED


def test_macos_is_refused_before_create_and_start(resources, config):
    manager, _, _ = resources
    mac = replace(config, guest_os=GuestOS.MACOS)
    with pytest.raises(NotImplementedError):
        manager.create("mac", mac)
    manager.backend.create("mac", mac)
    with pytest.raises(NotImplementedError):
        manager.start("mac")
    assert manager.inspect("mac").state == VMState.STOPPED


def test_stopped_event_bus_prevents_backend_operation(resources, config):
    manager, _, _ = resources
    manager.create("one", config)
    assert manager.bus.shutdown()
    with pytest.raises(RuntimeError, match="event bus"):
        manager.start("one")
    assert manager.inspect("one").state == VMState.STOPPED
