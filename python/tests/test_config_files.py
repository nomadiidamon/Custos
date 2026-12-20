from pathlib import Path

import pytest

from Custos.config import SharedPath, VMConfig
from Custos.types import DiskFormat, GuestOS, NetworkMode, VMUseCase


def test_config_file_round_trip(tmp_path):
    config = VMConfig(
        GuestOS.LINUX, 2, 1024, Path("guest.qcow2"), DiskFormat.QCOW2,
        network_mode=NetworkMode.NAT,
        shared_paths=(SharedPath(Path("source"), "/guest", False),),
        use_case=VMUseCase.AI_AGENT,
        firmware_code=Path("code.fd"), firmware_vars=Path("vars.fd"),
        cpu_model="max", cdrom_path=Path("server.iso"),
        guest_ready_address="127.0.0.1:5999",
    )
    path = tmp_path / "vm.json"
    config.to_file(path)
    assert VMConfig.from_file(path) == config


def test_existing_config_defaults_to_general_use_case(tmp_path):
    path = tmp_path / "vm.json"
    path.write_text(
        '{"guest_os":"linux","cpus":1,"memory_mib":512,"disk_path":"disk","disk_format":"raw"}',
        encoding="utf-8",
    )
    assert VMConfig.from_file(path).use_case is VMUseCase.GENERAL


@pytest.mark.parametrize("address", ["localhost", "127.0.0.1:0", "127.0.0.1:not-a-port"])
def test_guest_ready_address_must_be_host_port(tmp_path, address):
    with pytest.raises(ValueError, match="host:port"):
        VMConfig(
            GuestOS.WINDOWS, 2, 1024, tmp_path / "disk.raw", DiskFormat.RAW,
            guest_ready_address=address,
        )


@pytest.mark.parametrize("text", [
    "[]",
    '{"guest_os": "invalid"}',
    '{"use_case": "invalid"}',
    '{"shared_paths": {}}',
    '{"shared_paths": [42]}',
    '{"disk_path": ""}',
    '{"unknown": 1}',
    "{broken",
])
def test_invalid_config_file_rejected(tmp_path, text):
    path = tmp_path / "vm.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises((ValueError, TypeError)):
        VMConfig.from_file(path)


def test_config_io_failures_are_reported(tmp_path):
    with pytest.raises(OSError, match="Cannot read"):
        VMConfig.from_file(tmp_path / "missing.json")
    config = VMConfig(GuestOS.LINUX, 1, 512, Path("disk"), DiskFormat.RAW)
    with pytest.raises(OSError, match="Cannot write"):
        config.to_file(tmp_path)
