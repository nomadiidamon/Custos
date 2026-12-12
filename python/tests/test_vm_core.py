from dataclasses import replace
from pathlib import Path

import pytest

from Custos.backends.base import Backend
from Custos.backends.qemu.accel import Accelerator, host_accelerator
from Custos.backends.qemu.backend import UnsupportedConfigurationError, build_start_command
from Custos.config import SharedPath, VMConfig
from Custos.types import DiskFormat, DiskMode, GuestOS, GuestSurface, LifetimeHint, NetworkMode, VMUseCase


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
        ("cpu_model", ""),
        ("disk_path", Path()),
        ("guest_os", "linux"),
        ("use_case", "sandbox"),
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


def test_use_case_does_not_change_qemu_launch(config):
    assert build_start_command(replace(config, use_case=VMUseCase.SANDBOX), machine="x86_64") == (
        build_start_command(config, machine="x86_64")
    )


def test_windows_boot_uses_ide_display_and_explicit_firmware(config, tmp_path):
    windows = replace(
        config, guest_os=GuestOS.WINDOWS, guest_surface=GuestSurface.DISPLAY,
        firmware_code=tmp_path / "code.fd", firmware_vars=tmp_path / "vars.fd", cpu_model="max",
    )
    command = build_start_command(windows, machine="x86_64", host_platform="win32")
    assert ",if=ide" in command[command.index("-drive") + 1]
    assert "-display" not in command
    assert command[command.index("-machine") + 1] == "q35"
    assert command[command.index("-cpu") + 1] == "max"
    assert any("unit=0" in arg and "readonly=on" in arg for arg in command)
    assert any("unit=1" in arg and str(windows.firmware_vars) in arg for arg in command)
    with pytest.raises(ValueError, match="supplied together"):
        replace(windows, firmware_vars=None)
    with pytest.raises(UnsupportedConfigurationError, match="x86-64"):
        build_start_command(windows, machine="arm64")


def test_windows_installation_media_is_read_only_and_disk_boots_first(config, tmp_path):
    iso = tmp_path / "server,installer.iso"
    windows = replace(config, guest_os=GuestOS.WINDOWS, cdrom_path=iso)
    command = build_start_command(windows, machine="x86_64", host_platform="win32")
    assert f"file={str(iso.resolve()).replace(',', ',,')},media=cdrom,format=raw,if=ide,readonly=on" in command
    assert command[command.index("-boot") + 1] == "order=cd,menu=on"
    with pytest.raises(ValueError, match="separate"):
        replace(windows, cdrom_path=windows.disk_path)
    with pytest.raises(UnsupportedConfigurationError, match="installation media"):
        build_start_command(replace(config, cdrom_path=iso), machine="x86_64")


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
