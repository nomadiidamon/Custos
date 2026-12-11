"""QEMU accelerator selection."""

import sys
from enum import Enum


class Accelerator(str, Enum):
    KVM = "kvm"
    HVF = "hvf"
    WHPX = "whpx"
    TCG = "tcg"


def host_accelerator(host_platform: str | None = None) -> Accelerator:
    """Select the native accelerator; availability must be checked separately."""
    host = sys.platform if host_platform is None else host_platform
    if host.startswith("linux"):
        return Accelerator.KVM
    if host == "darwin":
        return Accelerator.HVF
    if host == "win32":
        return Accelerator.WHPX
    raise ValueError(f"Unsupported host platform: {host!r}")
