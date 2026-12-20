import os
import json
import shutil
import socket
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from Custos.config import VMConfig
from Custos.types import DiskFormat, GuestOS, GuestReadinessState, VMState, VMUseCase

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows QEMU backend")


@pytest.fixture
def backend(tmp_path):
    from Custos.backends.qemu.accel import Accelerator
    from Custos.backends.qemu.windows import WindowsQEMUBackend

    return WindowsQEMUBackend(tmp_path / "state", accelerator=Accelerator.TCG, shutdown_timeout=0.1)


@pytest.fixture
def config(tmp_path):
    disk = tmp_path / "disk.raw"
    disk.write_bytes(b"\0" * 1024 * 1024)
    return VMConfig(GuestOS.LINUX, 1, 128, disk, DiskFormat.RAW, use_case=VMUseCase.CI_CD)


def test_definition_persists_and_rejects_invalid_transitions(backend, config):
    assert backend.create("test", config).state == VMState.STOPPED
    assert backend._dir("test").parent == backend.state_dir / "vms"
    assert backend.list()[0].config.use_case == VMUseCase.CI_CD
    with pytest.raises(ValueError, match="already exists"):
        backend.create("test", config)
    with pytest.raises(ValueError, match="not running"):
        backend.stop("test")
    backend.delete("test")
    assert config.disk_path.exists()
    assert backend.list() == []


def test_legacy_and_new_vm_definitions_remain_accessible(backend, config):
    backend.create("old", config)
    old_dir = backend._dir("old")
    legacy = backend.state_dir / old_dir.name
    old_dir.rename(legacy)
    backend.create("new", config)

    assert backend._dir("old") == legacy
    assert [vm.id for vm in backend.list()] == ["new", "old"]
    backend.delete("old")
    assert not legacy.exists()
    assert backend.inspect("new").state == VMState.STOPPED


def test_duplicate_legacy_and_new_vm_is_reported(backend, config):
    backend.create("duplicate", config)
    current = backend._dir("duplicate")
    shutil.copytree(current, backend.state_dir / current.name)
    with pytest.raises(RuntimeError, match="both legacy and current"):
        backend.inspect("duplicate")


def test_rejects_missing_disk(backend, config):
    config.disk_path.unlink()
    with pytest.raises(FileNotFoundError):
        backend.create("test", config)


def test_firmware_variables_cannot_be_shared_between_vms(backend, config, tmp_path):
    code = tmp_path / "code.fd"
    variables = tmp_path / "vars.fd"
    code.write_bytes(b"code")
    variables.write_bytes(b"variables")
    windows = replace(config, guest_os=GuestOS.WINDOWS, firmware_code=code, firmware_vars=variables)
    backend.create("first", windows)
    with pytest.raises(ValueError, match="already in use"):
        backend.create("second", windows)


def test_cli_definition_and_errors(backend, config, tmp_path):
    config_path = tmp_path / "config.json"
    config.to_file(config_path)
    base = [sys.executable, "-m", "Custos.cli", "--state-dir", str(backend.state_dir)]

    def cli(*args):
        return subprocess.run(base + list(args), capture_output=True, text=True, timeout=30)

    created = cli("create", "test", str(config_path))
    assert created.returncode == 0, created.stderr
    listing = cli("list")
    assert listing.returncode == 0, listing.stderr
    assert "test\tstopped\tci_cd" in listing.stdout
    stopped = cli("stop", "test")
    assert stopped.returncode == 1
    assert "not running" in stopped.stderr
    assert cli("delete", "test").returncode == 0


@pytest.mark.skipif(shutil.which("qemu-img") is None, reason="qemu-img is not installed")
def test_cli_imports_default_image_and_creates_private_disk(backend, config):
    base = [sys.executable, "-m", "Custos.cli", "--state-dir", str(backend.state_dir)]

    def cli(*args):
        return subprocess.run(base + list(args), capture_output=True, text=True, timeout=30)

    imported = cli("images", "import", str(config.disk_path))
    assert imported.returncode == 0, imported.stderr
    created = cli("create", "win", "--headless")
    assert created.returncode == 0, created.stderr
    vm = backend.inspect("win")
    assert vm.config.guest_os == GuestOS.WINDOWS
    assert vm.config.disk_path != config.disk_path
    assert vm.config.disk_path.parent == backend.state_dir / "vms" / "disks"
    assert vm.config.disk_path.is_file()
    assert "win\tstopped" in cli("list").stdout
    assert cli("delete", "win", "--delete-disk").returncode == 0
    assert not vm.config.disk_path.exists()
    assert config.disk_path.exists()


@pytest.mark.skipif(shutil.which("qemu-img") is None, reason="qemu-img is not installed")
def test_vhd_conversion_creates_independent_qcow2(tmp_path):
    from Custos.images import prepare_disk

    source = tmp_path / "server.vhd"
    created = subprocess.run(["qemu-img", "create", "-f", "vpc", str(source), "8M"],
                             capture_output=True, text=True)
    assert created.returncode == 0, created.stderr
    result = prepare_disk(source, tmp_path / "disks", "server")
    compared = subprocess.run(["qemu-img", "compare", "-f", "vpc", "-F", "qcow2",
                               str(source), str(result)], capture_output=True, text=True)
    assert compared.returncode == 0, compared.stderr
    assert source.exists()


def qemu_available():
    binary = shutil.which("qemu-system-x86_64")
    if not binary:
        return False
    try:
        if sys.platform == "win32":
            from Custos.backends.qemu.windows import _check_qemu_sdl
            _check_qemu_sdl(binary)
        return subprocess.run([binary, "--version"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@pytest.mark.skipif(shutil.which("qemu-img") is None, reason="qemu-img is required")
def test_cli_creates_disk_for_library_iso(backend):
    library = backend.state_dir / "images"
    library.mkdir()
    iso = library / "windows-server.iso"
    descriptor = b"\x00CD001\x01" + b"EL TORITO SPECIFICATION".ljust(32, b" ")
    media = b"\0" * (16 * 2048) + descriptor.ljust(2048, b"\0")
    iso.write_bytes(media)
    base = [sys.executable, "-m", "Custos.cli", "--state-dir", str(backend.state_dir)]
    result = subprocess.run(base + ["create", "server", "--disk-size-gib", "8"],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    vm = backend.inspect("server")
    assert vm.config.cdrom_path == iso
    disk = vm.config.disk_path
    info = subprocess.run(["qemu-img", "info", "--output=json", str(disk)],
                          capture_output=True, text=True, check=True)
    assert json.loads(info.stdout)["virtual-size"] == 8 * 1024**3
    backend.delete("server", delete_disk=True)
    assert not disk.exists()
    assert iso.read_bytes() == media


def test_missing_sdl3_is_reported_before_qemu_starts(tmp_path, monkeypatch):
    from Custos.backends.qemu.windows import _check_qemu_sdl

    qemu = tmp_path / "qemu-system-x86_64.exe"
    qemu.touch()
    (tmp_path / "SDL2.dll").write_bytes(b"sdl2-compat")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("SystemRoot", str(tmp_path / "system"))
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="SDL3.dll"):
        _check_qemu_sdl(str(qemu))
    (tmp_path / "SDL3.dll").touch()
    _check_qemu_sdl(str(qemu))


@pytest.mark.skipif(not qemu_available(), reason="QEMU system emulator is unavailable or cannot run")
def test_cli_and_backend_manage_real_qemu_across_processes(backend, config, tmp_path):
    config_path = tmp_path / "config.json"
    config.to_file(config_path)
    base = [sys.executable, "-m", "Custos.cli", "--state-dir", str(backend.state_dir),
            "--accelerator", "tcg"]

    def cli(*args):
        return subprocess.run(base + list(args), capture_output=True, text=True, timeout=30)

    assert cli("create", "test", str(config_path)).returncode == 0
    start = cli("start", "test")
    assert start.returncode == 0, start.stderr
    try:
        listing = cli("list")
        assert listing.returncode == 0, listing.stderr
        assert "test\trunning\tci_cd" in listing.stdout
        assert backend.inspect("test").state == VMState.RUNNING
        with pytest.raises(ValueError, match="already running"):
            backend.start("test")
        with pytest.raises(ValueError, match="running VM"):
            backend.delete("test")
    finally:
        if backend.inspect("test").state == VMState.RUNNING:
            backend.stop("test")
    assert "test\tstopped" in cli("list").stdout
    assert cli("delete", "test").returncode == 0
    assert config.disk_path.exists()


@pytest.mark.parametrize("graceful", [True, False])
def test_process_lifecycle_with_qmp(backend, config, tmp_path, monkeypatch, graceful):
    from Custos.backends.qemu import windows

    program = tmp_path / "fake_qemu.py"
    program.write_text(
        """import json, socket, sys
port = int(sys.argv[sys.argv.index('-qmp') + 1].split(':')[2].split(',')[0])
identity = sys.argv[sys.argv.index('-uuid') + 1]
server = socket.socket()
server.bind(('127.0.0.1', port))
server.listen()
while True:
    conn, _ = server.accept()
    with conn, conn.makefile('rwb') as stream:
        stream.write(b'{"QMP": {}}\\r\\n')
        stream.flush()
        while True:
            line = stream.readline()
            if not line:
                break
            command = json.loads(line)['execute']
            result = {'UUID': identity} if command == 'query-uuid' else {}
            stream.write((json.dumps({'return': result}) + '\\r\\n').encode())
            stream.flush()
            if command == 'system_powerdown' and %s:
                sys.exit(0)
""" % graceful,
        encoding="utf-8",
    )
    monkeypatch.setattr(windows, "build_start_command", lambda *args, **kwargs: [sys.executable, str(program)])
    backend.create("test", config)
    assert backend.start("test").state == VMState.RUNNING
    try:
        runtime_path = backend._dir("test") / "runtime.json"
        runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
        original_uuid = runtime["uuid"]
        runtime["uuid"] = "wrong"
        runtime_path.write_text(json.dumps(runtime), encoding="utf-8")
        with pytest.raises(RuntimeError, match="does not belong"):
            backend.stop("test")
        assert backend.inspect("test").state == VMState.RUNNING
        runtime["uuid"] = original_uuid
        runtime_path.write_text(json.dumps(runtime), encoding="utf-8")
        assert backend.stop("test").state == VMState.STOPPED
    finally:
        if backend.inspect("test").state == VMState.RUNNING:
            runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
            windows._process(runtime["pid"], runtime["created"], terminate=True)


def test_guest_readiness_waits_for_explicit_tcp_signal(backend, config, tmp_path, monkeypatch):
    from Custos.backends.base import VM

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    windows = replace(config, guest_os=GuestOS.WINDOWS,
                      guest_ready_address=f"127.0.0.1:{port}")
    backend.create("test", windows)

    def accept_once():
        connection, _ = server.accept()
        connection.close()
        server.close()

    thread = threading.Thread(target=accept_once)
    thread.start()
    monkeypatch.setattr(backend, "_inspect",
                        lambda vm_id: VM(vm_id, windows, VMState.RUNNING))
    result = backend.wait_ready("test", timeout=1)
    thread.join(timeout=1)

    assert result.state is GuestReadinessState.READY
    assert backend.guest_readiness("test").state is GuestReadinessState.READY


def test_guest_readiness_timeout_is_persisted(backend, config, tmp_path, monkeypatch):
    from Custos.backends.base import VM

    reservation = socket.socket()
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
    reservation.close()
    windows = replace(config, guest_os=GuestOS.WINDOWS,
                      guest_ready_address=f"127.0.0.1:{port}")
    backend.create("test", windows)
    monkeypatch.setattr(backend, "_inspect",
                        lambda vm_id: VM(vm_id, windows, VMState.RUNNING))

    result = backend.wait_ready("test", timeout=0.05, poll_interval=0.01)

    assert result.state is GuestReadinessState.TIMEOUT
    assert "within" in result.detail
    assert backend._readiness(backend._dir("test")).state is GuestReadinessState.TIMEOUT


@pytest.mark.skipif(not os.environ.get("CUSTOS_TEST_WINDOWS_SERVER_DISK"),
                    reason="requires CUSTOS_TEST_WINDOWS_SERVER_DISK")
@pytest.mark.skipif(not os.environ.get("CUSTOS_TEST_WINDOWS_READY_ADDRESS"),
                    reason="requires CUSTOS_TEST_WINDOWS_READY_ADDRESS")
def test_real_windows_server_disk_boot_readiness_persistence_and_delete(backend, tmp_path):
    disk = Path(os.environ["CUSTOS_TEST_WINDOWS_SERVER_DISK"]).resolve()
    ready_address = os.environ["CUSTOS_TEST_WINDOWS_READY_ADDRESS"]
    assert disk.is_file()
    code = os.environ.get("CUSTOS_TEST_WINDOWS_FIRMWARE_CODE")
    variables = os.environ.get("CUSTOS_TEST_WINDOWS_FIRMWARE_VARS")
    if (code is None) != (variables is None):
        pytest.fail("UEFI firmware code and variables must be supplied together")
    firmware_code = Path(code).resolve() if code else None
    firmware_vars = Path(variables).resolve() if variables else None
    disk_format = DiskFormat(os.environ.get("CUSTOS_TEST_WINDOWS_DISK_FORMAT", "raw"))
    windows = VMConfig(
        GuestOS.WINDOWS, 2, 4096, disk, disk_format,
        firmware_code=firmware_code, firmware_vars=firmware_vars,
        guest_ready_address=ready_address,
    )
    backend.create("server-readiness", windows)
    disk_before = disk.stat().st_mtime_ns
    try:
        assert backend.start("server-readiness").state is VMState.RUNNING
        first = backend.wait_ready("server-readiness", timeout=300)
        assert first.state is GuestReadinessState.READY, first.detail
        assert backend.stop("server-readiness").state is VMState.STOPPED
        assert disk.stat().st_mtime_ns >= disk_before
        assert backend.start("server-readiness").state is VMState.RUNNING
        second = backend.wait_ready("server-readiness", timeout=300)
        assert second.state is GuestReadinessState.READY, second.detail
    finally:
        if backend.inspect("server-readiness").state is VMState.RUNNING:
            backend.stop("server-readiness")
    backend.delete("server-readiness")
    assert disk.is_file()


def test_pid_reuse_does_not_report_running(backend, config):
    backend.create("test", config)
    directory = backend._dir("test")
    (directory / "runtime.json").write_text(
        '{"pid": %d, "created": 0, "port": 1, "uuid": "wrong"}' % os.getpid(),
        encoding="utf-8",
    )
    assert backend.inspect("test").state == VMState.STOPPED
    with pytest.raises(ValueError, match="not running"):
        backend.stop("test")


def test_early_process_failure_is_reported_and_cleans_runtime(backend, config, monkeypatch):
    from Custos.backends.qemu import windows

    backend.create("test", config)
    monkeypatch.setattr(
        windows, "build_start_command",
        lambda *args, **kwargs: [sys.executable, "-c", "raise SystemExit(2)"],
    )
    with pytest.raises(RuntimeError, match="QEMU exited during startup"):
        backend.start("test")
    assert backend.inspect("test").state == VMState.STOPPED
    assert not (backend._dir("test") / "runtime.json").exists()


@pytest.mark.parametrize(("action", "state"), [("start", VMState.RUNNING), ("stop", VMState.STOPPED)])
def test_cli_reports_lifecycle_progress(tmp_path, config, monkeypatch, action, state):
    from Hestia.software.installer import InstallActionStatus
    from Custos import cli
    from Custos.backends.base import VM
    from Custos.backends.qemu.windows import WindowsQEMUBackend

    events = []

    class Tracker:
        def __init__(self, *, stream):
            pass

        def __call__(self, event):
            events.append(event)

    monkeypatch.setattr(cli, "InstallProgressTracker", Tracker)
    monkeypatch.setattr(WindowsQEMUBackend, "inspect", lambda self, vm_id: VM(vm_id, config, VMState.STOPPED))
    monkeypatch.setattr(WindowsQEMUBackend, action, lambda self, vm_id: VM(vm_id, config, state))
    assert cli.main(["--state-dir", str(tmp_path / "state"), action, "win"]) == 0
    assert events[0].action_id == action
    assert events[-1].status == InstallActionStatus.SUCCEEDED


def test_cli_reports_failed_start_progress(tmp_path, config, monkeypatch):
    from Hestia.software.installer import InstallActionStatus
    from Custos import cli
    from Custos.backends.base import VM
    from Custos.backends.qemu.windows import WindowsQEMUBackend

    events = []

    class Tracker:
        def __init__(self, *, stream):
            pass

        def __call__(self, event):
            events.append(event)

    def fail(self, vm_id):
        raise RuntimeError("startup failed")

    monkeypatch.setattr(cli, "InstallProgressTracker", Tracker)
    monkeypatch.setattr(WindowsQEMUBackend, "inspect", lambda self, vm_id: VM(vm_id, config, VMState.STOPPED))
    monkeypatch.setattr(WindowsQEMUBackend, "start", fail)
    assert cli.main(["--state-dir", str(tmp_path / "state"), "start", "win"]) == 1
    assert events[-1].status == InstallActionStatus.FAILED
