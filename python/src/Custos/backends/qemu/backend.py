"""Prepare QEMU commands without starting or managing a VM."""

from ...config import VMConfig
from ...doctor import native_system_binary
from ...types import DiskMode, GuestOS, GuestSurface, LifetimeHint, NetworkMode
from .accel import Accelerator, host_accelerator


class UnsupportedConfigurationError(ValueError):
    """The requested VM configuration is not implemented by QEMU preparation."""


def build_start_command(
    config: VMConfig,
    *,
    accelerator: Accelerator | None = None,
    machine: str | None = None,
    host_platform: str | None = None,
) -> list[str]:
    """Return a QEMU argument list for the implemented configuration subset."""
    if config.guest_os == GuestOS.MACOS:
        raise UnsupportedConfigurationError("macOS guests are not supported")
    if config.disk_mode != DiskMode.PERSISTENT:
        raise UnsupportedConfigurationError("ephemeral disk overlays are not supported")
    if config.network_mode not in (NetworkMode.NONE, NetworkMode.NAT):
        raise UnsupportedConfigurationError("bridged networking is not supported")
    if config.shared_paths:
        raise UnsupportedConfigurationError("shared paths are not supported")
    if config.lifetime_hint != LifetimeHint.DURABLE:
        raise UnsupportedConfigurationError("single-use VM lifecycle is not supported")
    if config.guest_surface != GuestSurface.HEADLESS:
        raise UnsupportedConfigurationError("guest displays are not supported")
    if accelerator is not None and not isinstance(accelerator, Accelerator):
        raise ValueError("accelerator must be an Accelerator")

    selected_accelerator = accelerator if accelerator is not None else host_accelerator(host_platform)
    disk_path = str(config.disk_path.resolve()).replace(",", ",,")
    return [
        native_system_binary(machine),
        "-accel",
        selected_accelerator.value,
        "-smp",
        str(config.cpus),
        "-m",
        str(config.memory_mib),
        "-drive",
        f"file={disk_path},format={config.disk_format.value},if=virtio",
        "-nic",
        "none" if config.network_mode == NetworkMode.NONE else "user",
        "-display",
        "none",
    ]
