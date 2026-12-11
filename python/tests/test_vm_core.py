from dataclasses import replace
from pathlib import Path

import pytest

from Custos.backends.base import Backend
from Custos.backends.qemu.accel import Accelerator, host_accelerator
from Custos.backends.qemu.backend import UnsupportedConfigurationError, build_start_command
from Custos.config import SharedPath, VMConfig
from Custos.types import DiskFormat, DiskMode, GuestOS, GuestSurface, LifetimeHint, NetworkMode


@pytest.fixture
def config(tmp_path):
    return VMConfig(
        guest_os=GuestOS.LINUX,
        cpus=2,
        memory_mib=2048,
        disk_path=tmp_path / "guest,disk.qcow2",
        disk_format=DiskFormat.QCOW2,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cpus", 0),
        ("cpus", True),
        ("memory_mib", -1),
        ("disk_path", Path()),
        ("guest_os", "linux"),
        ("shared_paths", []),
    ],
)
def test_invalid_config_is_rejected(config, field, value):
    with pytest.raises(ValueError):
        replace(config, **{field: value})


def test_shared_path_is_explicit_and_read_only_by_default(tmp_path):
    share = SharedPath(tmp_path / "file", "/guest/file")
    assert share.read_only is True
    with pytest.raises(ValueError):
        SharedPath(tmp_path, "")
    with pytest.raises(ValueError):
        SharedPath(Path(), "/guest")


@pytest.mark.parametrize(
    ("platform", "accelerator"),
    [
        ("linux", Accelerator.KVM),
        ("darwin", Accelerator.HVF),
        ("win32", Accelerator.WHPX),
    ],
)
def test_host_accelerator(platform, accelerator):
    assert host_accelerator(platform) == accelerator


def test_unsupported_host_is_rejected():
    with pytest.raises(ValueError, match="Unsupported host"):
        host_accelerator("freebsd")


def test_qemu_command_defaults_to_no_network(config):
    command = build_start_command(config, machine="AMD64", host_platform="win32")
    assert command == [
        "qemu-system-x86_64", "-accel", "whpx", "-smp", "2", "-m", "2048",
        "-drive", f"file={str(config.disk_path.resolve()).replace(',', ',,')},format=qcow2,if=virtio",
        "-nic", "none", "-display", "none",
    ]


def test_nat_and_software_acceleration_are_explicit(config):
    command = build_start_command(
        replace(config, network_mode=NetworkMode.NAT, disk_format=DiskFormat.RAW),
        accelerator=Accelerator.TCG,
        machine="x86_64",
    )
    assert command[command.index("-accel") + 1] == "tcg"
    assert command[command.index("-nic") + 1] == "user"
    assert ",format=raw," in command[command.index("-drive") + 1]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("guest_os", GuestOS.MACOS, "macOS"),
        ("disk_mode", DiskMode.EPHEMERAL_OVERLAY, "overlays"),
        ("network_mode", NetworkMode.BRIDGED, "bridged"),
        ("shared_paths", (SharedPath(Path("host"), "/guest"),), "shared paths"),
        ("lifetime_hint", LifetimeHint.SINGLE_USE, "single-use"),
        ("guest_surface", GuestSurface.DISPLAY, "displays"),
    ],
)
def test_unimplemented_options_are_rejected(config, field, value, message):
    with pytest.raises(UnsupportedConfigurationError, match=message):
        build_start_command(replace(config, **{field: value}), machine="x86_64")


def test_backend_contract_cannot_be_instantiated():
    with pytest.raises(TypeError):
        Backend()
