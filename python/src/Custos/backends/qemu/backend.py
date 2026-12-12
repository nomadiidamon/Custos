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
    if config.guest_surface != GuestSurface.HEADLESS and config.guest_os != GuestOS.WINDOWS:
        raise UnsupportedConfigurationError("guest displays are not supported")
    if config.firmware_code is not None and config.guest_os != GuestOS.WINDOWS:
        raise UnsupportedConfigurationError("custom firmware is only supported for Windows guests")
    if config.cdrom_path is not None and config.guest_os != GuestOS.WINDOWS:
        raise UnsupportedConfigurationError("installation media is only supported for Windows guests")
    if accelerator is not None and not isinstance(accelerator, Accelerator):
        raise ValueError("accelerator must be an Accelerator")

    selected_accelerator = accelerator if accelerator is not None else host_accelerator(host_platform)
    binary = native_system_binary(machine)
    if config.guest_os == GuestOS.WINDOWS and binary != "qemu-system-x86_64":
        raise UnsupportedConfigurationError("Windows guest boot is currently supported on x86-64 hosts only")
    disk_path = str(config.disk_path.resolve()).replace(",", ",,")
    command = [
        binary,
        "-accel",
        selected_accelerator.value,
        "-smp",
        str(config.cpus),
        "-m",
        str(config.memory_mib),
        "-drive",
        f"file={disk_path},format={config.disk_format.value},if={'ide' if config.guest_os == GuestOS.WINDOWS else 'virtio'}",
        "-nic",
        "none" if config.network_mode == NetworkMode.NONE else "user",
    ]
    if config.cpu_model is not None:
        command += ["-cpu", config.cpu_model]
    if config.cdrom_path is not None:
        cdrom = str(config.cdrom_path.resolve()).replace(",", ",,")
        command += ["-drive", f"file={cdrom},media=cdrom,format=raw,if=ide,readonly=on",
                    "-boot", "order=cd,menu=on"]
    if config.guest_surface == GuestSurface.HEADLESS:
        command += ["-display", "none"]
    if config.firmware_code is not None and config.firmware_vars is not None:
        code = str(config.firmware_code.resolve()).replace(",", ",,")
        variables = str(config.firmware_vars.resolve()).replace(",", ",,")
        command += ["-machine", "q35", "-drive", f"if=pflash,unit=0,format=raw,readonly=on,file={code}",
                    "-drive", f"if=pflash,unit=1,format=raw,file={variables}"]
    return command
