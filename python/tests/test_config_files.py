from pathlib import Path

import pytest

from Custos.config import SharedPath, VMConfig
from Custos.types import DiskFormat, GuestOS, NetworkMode


def test_config_file_round_trip(tmp_path):
    config = VMConfig(
        GuestOS.LINUX, 2, 1024, Path("guest.qcow2"), DiskFormat.QCOW2,
        network_mode=NetworkMode.NAT,
        shared_paths=(SharedPath(Path("source"), "/guest", False),),
    )
    path = tmp_path / "vm.json"
    config.to_file(path)
    assert VMConfig.from_file(path) == config


@pytest.mark.parametrize("text", [
    "[]",
    '{"guest_os": "invalid"}',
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
