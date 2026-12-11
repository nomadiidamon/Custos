"""Custos event vocabulary, transported by Mercurius."""

from typing import Any

from Mercurius import Event

from .types import VMState

VM_STATE_CHANGED = "custos.vm.state_changed"


def vm_state_event(
    vm_id: str,
    state: VMState,
    *,
    operation: str,
    previous_state: VMState | None = None,
    **details: Any,
) -> Event:
    """Create a VM lifecycle event with optional operation-specific details."""
    return Event(
        VM_STATE_CHANGED,
        {
            "vm_id": vm_id,
            "state": state,
            "previous_state": previous_state,
            "operation": operation,
            "details": details,
        },
        source="Custos.VMManager",
    )
