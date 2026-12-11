"""Backend-independent orchestration of VM lifecycle operations."""

from typing import Callable, ParamSpec, TypeVar

from Auctor.Livy import Livy
from Mercurius import EventBus

from .backends.base import Backend, VM
from .config import VMConfig
from .events import vm_state_event
from .types import GuestOS, VMState

P = ParamSpec("P")
R = TypeVar("R", VM, None)


class VMManager:
    """Coordinate a backend using a caller-owned event bus and Livy instance."""

    def __init__(self, backend: Backend, bus: EventBus, livy: Livy) -> None:
        if not bus.is_running:
            raise ValueError("event bus must be running")
        if not livy.is_initialized():
            raise ValueError("Livy must be initialized")
        self.backend = backend
        self.bus = bus
        self.livy = livy

    def _emit(self, vm_id: str, state: VMState, operation: str,
              previous_state: VMState | None = None, **details: object) -> None:
        self.livy.create_category(f"Custos.VM.{vm_id}").info(
            "VM lifecycle", state=state.value, operation=operation, **details
        )
        if not self.bus.publish(vm_state_event(
            vm_id, state, operation=operation, previous_state=previous_state, **details
        )):
            raise RuntimeError("VM event was not accepted by any event queue")

    def _operate(self, vm_id: str, operation: str, previous: VMState | None,
                 action: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
        if not self.bus.is_running:
            raise RuntimeError("event bus must be running")
        try:
            result = action(*args, **kwargs)
        except Exception as exc:
            self.livy.create_category(f"Custos.VM.{vm_id}").exception(exc, f"{operation} failed")
            try:
                self._emit(vm_id, VMState.ERROR, operation, previous, error=str(exc))
            except RuntimeError as event_error:
                self.livy.create_category(f"Custos.VM.{vm_id}").exception(
                    event_error, "Failed to publish VM error event"
                )
            raise
        state = VMState.DELETED if result is None else result.state
        self._emit(vm_id, state, operation, previous)
        return result

    @staticmethod
    def _check_guest(config: VMConfig) -> None:
        if config.guest_os == GuestOS.MACOS:
            raise NotImplementedError("macOS guests are disabled until host hardware verification is implemented")

    @staticmethod
    def _check_id(vm_id: str) -> None:
        if not isinstance(vm_id, str) or not vm_id.strip():
            raise ValueError("vm_id must be a non-empty string")

    def create(self, vm_id: str, config: VMConfig) -> VM:
        self._check_id(vm_id)
        self._check_guest(config)
        self._emit(vm_id, VMState.CREATING, "create", VMState.DEFINED)
        return self._operate(vm_id, "create", VMState.CREATING, self.backend.create, vm_id, config)

    def start(self, vm_id: str) -> VM:
        self._check_id(vm_id)
        vm = self.backend.inspect(vm_id)
        self._check_guest(vm.config)
        return self._operate(vm_id, "start", vm.state, self.backend.start, vm_id)

    def stop(self, vm_id: str) -> VM:
        self._check_id(vm_id)
        vm = self.backend.inspect(vm_id)
        return self._operate(vm_id, "stop", vm.state, self.backend.stop, vm_id)

    def delete(self, vm_id: str, *, delete_disk: bool = False) -> None:
        self._check_id(vm_id)
        vm = self.backend.inspect(vm_id)
        self._emit(vm_id, VMState.DELETING, "delete", vm.state)
        self._operate(vm_id, "delete", VMState.DELETING, self.backend.delete,
                      vm_id, delete_disk=delete_disk)

    def inspect(self, vm_id: str) -> VM:
        self._check_id(vm_id)
        return self.backend.inspect(vm_id)

    def list(self) -> list[VM]:
        return self.backend.list()
