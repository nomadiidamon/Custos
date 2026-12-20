"""Backend interface, independent of any VM engine."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..config import VMConfig
from ..types import GuestReadinessState, VMState


@dataclass(frozen=True)
class VM:
    """A managed VM's identity, configuration and observed state."""

    id: str
    config: VMConfig
    state: VMState


@dataclass(frozen=True)
class GuestReadiness:
    """Observable guest readiness result."""

    state: GuestReadinessState
    detail: str | None = None


class Backend(ABC):
    """Contract for VM lifecycle operations."""

    @abstractmethod
    def create(self, vm_id: str, config: VMConfig) -> VM:
        """Create a stopped VM."""

    @abstractmethod
    def start(self, vm_id: str) -> VM:
        """Start a stopped VM."""

    @abstractmethod
    def stop(self, vm_id: str) -> VM:
        """Stop a running VM."""

    @abstractmethod
    def delete(self, vm_id: str, *, delete_disk: bool = False) -> None:
        """Delete a VM definition and optionally its disk."""

    @abstractmethod
    def inspect(self, vm_id: str) -> VM:
        """Inspect one VM."""

    @abstractmethod
    def list(self) -> list[VM]:
        """List known VMs."""

    def guest_readiness(self, vm_id: str) -> GuestReadiness:
        """Report the last known guest readiness, or UNKNOWN if it is not supported."""
        return GuestReadiness(GuestReadinessState.UNKNOWN,
                             "guest readiness probing is not implemented by this backend")

    def wait_ready(self, vm_id: str, timeout: float = 300.0,
                   poll_interval: float = 0.2) -> GuestReadiness:
        """Wait for an explicit guest readiness signal."""
        raise NotImplementedError("guest readiness probing is not implemented by this backend")
