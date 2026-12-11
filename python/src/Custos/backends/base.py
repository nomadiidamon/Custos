"""Backend interface, independent of any VM engine."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..config import VMConfig
from ..types import VMState


@dataclass(frozen=True)
class VM:
    """A managed VM's identity, configuration and observed state."""

    id: str
    config: VMConfig
    state: VMState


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
