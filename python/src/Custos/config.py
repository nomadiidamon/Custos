"""Validated, backend-independent VM configuration."""

from dataclasses import dataclass, field
from pathlib import Path

from Auctor.Carmen import Cicero, Ovid
from Auctor.Scriptor.JSON import parse_json, serialize_json

from .types import DiskFormat, DiskMode, GuestOS, GuestSurface, LifetimeHint, NetworkMode


@dataclass(frozen=True)
class SharedPath:
    """An explicitly declared host path and its intended guest destination."""

    host_path: Path
    guest_path: str
    read_only: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.host_path, Path) or str(self.host_path) == ".":
            raise ValueError("host_path must be a non-empty Path")
        if not isinstance(self.guest_path, str) or not self.guest_path.strip():
            raise ValueError("guest_path must be a non-empty string")
        if not isinstance(self.read_only, bool):
            raise ValueError("read_only must be a boolean")


@dataclass(frozen=True)
class VMConfig:
    """Describe a VM using a caller-supplied disk image."""

    guest_os: GuestOS
    cpus: int
    memory_mib: int
    disk_path: Path
    disk_format: DiskFormat
    disk_mode: DiskMode = DiskMode.PERSISTENT
    network_mode: NetworkMode = NetworkMode.NONE
    shared_paths: tuple[SharedPath, ...] = field(default_factory=tuple)
    lifetime_hint: LifetimeHint = LifetimeHint.DURABLE
    guest_surface: GuestSurface = GuestSurface.HEADLESS

    def __post_init__(self) -> None:
        for name, enum_type in (
            ("guest_os", GuestOS),
            ("disk_format", DiskFormat),
            ("disk_mode", DiskMode),
            ("network_mode", NetworkMode),
            ("lifetime_hint", LifetimeHint),
            ("guest_surface", GuestSurface),
        ):
            if not isinstance(getattr(self, name), enum_type):
                raise ValueError(f"{name} must be a {enum_type.__name__}")
        for name in ("cpus", "memory_mib"):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if not isinstance(self.disk_path, Path) or str(self.disk_path) == ".":
            raise ValueError("disk_path must be a non-empty Path")
        if not isinstance(self.shared_paths, tuple) or not all(
            isinstance(path, SharedPath) for path in self.shared_paths
        ):
            raise ValueError("shared_paths must be a tuple of SharedPath entries")

    @classmethod
    def from_file(cls, path: str | Path) -> "VMConfig":
        """Read a JSON VM configuration using Auctor."""
        reader = Cicero(encoding="utf-8")
        content = reader.read_text(path)
        if content is None:
            raise OSError(f"Cannot read VM configuration {path}: {reader.get_last_operation()}")
        data = parse_json(content, strict=True)
        if not isinstance(data, dict):
            raise ValueError("VM configuration must be a JSON object")
        data = dict(data)
        for name, enum_type in (
            ("guest_os", GuestOS),
            ("disk_format", DiskFormat),
            ("disk_mode", DiskMode),
            ("network_mode", NetworkMode),
            ("lifetime_hint", LifetimeHint),
            ("guest_surface", GuestSurface),
        ):
            if name in data:
                data[name] = enum_type(data[name])
        if "disk_path" in data:
            data["disk_path"] = _file_path(data["disk_path"], "disk_path")
        if "shared_paths" in data:
            if not isinstance(data["shared_paths"], list):
                raise ValueError("shared_paths must be an array")
            shares = []
            for entry in data["shared_paths"]:
                if not isinstance(entry, dict):
                    raise ValueError("shared_paths entries must be objects")
                share = dict(entry)
                if "host_path" in share:
                    share["host_path"] = _file_path(share["host_path"], "host_path")
                shares.append(SharedPath(**share))
            data["shared_paths"] = tuple(shares)
        return cls(**data)

    def to_file(self, path: str | Path) -> None:
        """Write a JSON VM configuration using Auctor."""
        data = {
            "guest_os": self.guest_os.value,
            "cpus": self.cpus,
            "memory_mib": self.memory_mib,
            "disk_path": str(self.disk_path),
            "disk_format": self.disk_format.value,
            "disk_mode": self.disk_mode.value,
            "network_mode": self.network_mode.value,
            "shared_paths": [
                {"host_path": str(share.host_path), "guest_path": share.guest_path,
                 "read_only": share.read_only}
                for share in self.shared_paths
            ],
            "lifetime_hint": self.lifetime_hint.value,
            "guest_surface": self.guest_surface.value,
        }
        writer = Ovid(encoding="utf-8", atomic=True)
        if not writer.write_text(path, serialize_json(data, indent=2, strict=True) + "\n"):
            raise OSError(f"Cannot write VM configuration {path}: {writer.get_last_operation()}")


def _file_path(value: object, name: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty path string")
    return Path(value)
