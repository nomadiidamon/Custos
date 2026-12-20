"""Backend-independent VM vocabulary."""

from enum import Enum


class VMState(str, Enum):
    """States in the planned VM lifecycle."""

    DEFINED = "defined"
    CREATING = "creating"
    STOPPED = "stopped"
    RUNNING = "running"
    DELETING = "deleting"
    DELETED = "deleted"
    ERROR = "error"


class GuestOS(str, Enum):
    """Supported guest OS categories."""

    LINUX = "linux"
    WINDOWS = "windows"
    MACOS = "macos"


class GuestReadinessState(str, Enum):
    """Observed guest usability independent of QEMU process state."""

    UNKNOWN = "unknown"
    READY = "ready"
    TIMEOUT = "timeout"
    ERROR = "error"


class VMUseCase(str, Enum):
    """Caller intent; does not by itself provide isolation."""

    GENERAL = "general"
    CI_CD = "ci_cd"
    SANDBOX = "sandbox"
    AI_AGENT = "ai_agent"


class DiskMode(str, Enum):
    PERSISTENT = "persistent"
    EPHEMERAL_OVERLAY = "ephemeral_overlay"


class DiskFormat(str, Enum):
    QCOW2 = "qcow2"
    RAW = "raw"


class NetworkMode(str, Enum):
    NONE = "none"
    NAT = "nat"
    BRIDGED = "bridged"


class LifetimeHint(str, Enum):
    DURABLE = "durable"
    SINGLE_USE = "single_use"


class GuestSurface(str, Enum):
    HEADLESS = "headless"
    DISPLAY = "display"
