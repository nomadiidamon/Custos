"""Persistent, Windows-host QEMU lifecycle backend."""

import ctypes
import hashlib
import json
import msvcrt
import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Iterator

from ..base import Backend, GuestReadiness, VM
from ...config import VMConfig
from ...images import validate_bootable_iso
from ...types import GuestReadinessState, VMState
from .accel import Accelerator
from .backend import build_start_command


def _check_qemu_sdl(executable: str) -> None:
    binary = shutil.which(executable)
    if binary is None or not Path(binary).name.lower().startswith("qemu-system-"):
        return
    directory = Path(binary).resolve().parent
    sdl2 = directory / "SDL2.dll"
    if not sdl2.is_file() or b"sdl2-compat" not in sdl2.read_bytes().lower():
        return
    search = [directory, Path.cwd()]
    system_root = os.environ.get("SystemRoot")
    if system_root:
        search.append(Path(system_root) / "System32")
    search.extend(Path(part) for part in os.environ.get("PATH", "").split(os.pathsep) if part)
    if not any((path / "SDL3.dll").is_file() for path in search):
        raise FileNotFoundError(
            "QEMU's SDL2 compatibility library requires SDL3.dll, which was not found. "
            "Repair or reinstall the QEMU distribution and its runtime dependencies."
        )


def _process(pid: int, expected: int | None = None, *, terminate: bool = False) -> int | None:
    """Return a live process's creation time, optionally terminating that exact process."""
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
    )
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel.TerminateProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x1000 | 0x100000 | (1 if terminate else 0), False, pid)
    if not handle:
        if ctypes.get_last_error() == 87:
            return None
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        creation, exit_time, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time),
                                      ctypes.byref(kernel_time), ctypes.byref(user_time)):
            raise ctypes.WinError(ctypes.get_last_error())
        token = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        if expected is not None and token != expected:
            return None
        wait = kernel.WaitForSingleObject(handle, 0)
        if wait == 0:
            return None
        if wait != 0x102:
            raise ctypes.WinError(ctypes.get_last_error())
        if terminate and not kernel.TerminateProcess(handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        return token
    finally:
        kernel.CloseHandle(handle)


def _qmp(port: int, vm_uuid: str, command: str) -> None:
    with socket.create_connection(("127.0.0.1", port), timeout=2) as connection:
        connection.settimeout(2)
        with connection.makefile("rwb") as stream:
            greeting = json.loads(stream.readline())
            if "QMP" not in greeting:
                raise RuntimeError("Invalid QMP greeting")

            def execute(name: str) -> object:
                stream.write((json.dumps({"execute": name}) + "\r\n").encode("utf-8"))
                stream.flush()
                while True:
                    line = stream.readline()
                    if not line:
                        raise RuntimeError("QMP connection closed unexpectedly")
                    response = json.loads(line)
                    if "error" in response:
                        raise RuntimeError(f"QMP {name} failed: {response['error']}")
                    if "return" in response:
                        return response["return"]

            execute("qmp_capabilities")
            identity = execute("query-uuid")
            if not isinstance(identity, dict) or identity.get("UUID") != vm_uuid:
                raise RuntimeError("QMP endpoint does not belong to this VM")
            execute(command)


class WindowsQEMUBackend(Backend):
    """Manage existing disk images with QEMU on a Windows host."""

    def __init__(self, state_dir: Path, *, accelerator: Accelerator | None = None,
                 shutdown_timeout: float = 10.0) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WindowsQEMUBackend requires a Windows host")
        if shutdown_timeout < 0:
            raise ValueError("shutdown_timeout must be non-negative")
        self.state_dir = Path(state_dir).resolve()
        self.accelerator = accelerator
        self.shutdown_timeout = shutdown_timeout
        self.state_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _lock(self) -> Iterator[None]:
        with (self.state_dir / ".lock").open("a+b") as lock:
            lock.seek(0)
            deadline = time.monotonic() + 60
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Timed out acquiring VM registry lock")
                    time.sleep(0.1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

    def _dir(self, vm_id: str) -> Path:
        if not isinstance(vm_id, str) or not vm_id.strip():
            raise ValueError("vm_id must be a non-empty string")
        name = hashlib.sha256(vm_id.encode("utf-8")).hexdigest()
        legacy = self.state_dir / name
        current = self.state_dir / "vms" / name
        if legacy.exists():
            if current.exists():
                raise RuntimeError(f"VM exists in both legacy and current registry: {vm_id}")
            return legacy
        return current

    def _load(self, vm_id: str) -> tuple[Path, VMConfig]:
        directory = self._dir(vm_id)
        identity = directory / "id"
        if not identity.is_file():
            raise KeyError(f"Unknown VM: {vm_id}")
        if identity.read_text(encoding="utf-8") != vm_id:
            raise RuntimeError("VM registry identity mismatch")
        return directory, VMConfig.from_file(directory / "config.json")

    @staticmethod
    def _runtime(directory: Path) -> dict | None:
        path = directory / "runtime.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or type(data.get("pid")) is not int
                or type(data.get("created")) is not int or type(data.get("port")) is not int
                or not isinstance(data.get("uuid"), str)):
            raise ValueError(f"Invalid VM runtime metadata: {path}")
        return data

    def _inspect(self, vm_id: str) -> VM:
        directory, config = self._load(vm_id)
        runtime = self._runtime(directory)
        running = runtime is not None and _process(runtime["pid"], runtime["created"]) is not None
        return VM(vm_id, config, VMState.RUNNING if running else VMState.STOPPED)

    @staticmethod
    def _readiness(directory: Path) -> GuestReadiness:
        path = directory / "readiness.json"
        if not path.exists():
            return GuestReadiness(GuestReadinessState.UNKNOWN)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("state"), str):
            raise ValueError(f"Invalid guest readiness metadata: {path}")
        try:
            state = GuestReadinessState(data["state"])
        except ValueError:
            raise ValueError(f"Invalid guest readiness metadata: {path}") from None
        detail = data.get("detail")
        if detail is not None and not isinstance(detail, str):
            raise ValueError(f"Invalid guest readiness metadata: {path}")
        return GuestReadiness(state, detail)

    @staticmethod
    def _write_readiness(directory: Path, result: GuestReadiness) -> None:
        temporary = directory / "readiness.tmp"
        temporary.write_text(json.dumps({
            "state": result.state.value,
            "detail": result.detail,
        }, sort_keys=True), encoding="utf-8")
        os.replace(temporary, directory / "readiness.json")

    def guest_readiness(self, vm_id: str) -> GuestReadiness:
        with self._lock():
            directory, config = self._load(vm_id)
            if self._inspect(vm_id).state != VMState.RUNNING:
                return GuestReadiness(GuestReadinessState.UNKNOWN,
                                      "guest is stopped; readiness is unknown")
            if config.guest_ready_address is None:
                return GuestReadiness(GuestReadinessState.ERROR,
                                      "guest_ready_address is not configured")
            return self._readiness(directory)

    def wait_ready(self, vm_id: str, timeout: float = 300.0,
                   poll_interval: float = 0.2) -> GuestReadiness:
        if type(timeout) not in (int, float) or timeout < 0:
            raise ValueError("timeout must be a non-negative number")
        if type(poll_interval) not in (int, float) or poll_interval <= 0:
            raise ValueError("poll_interval must be a positive number")
        timeout = float(timeout)
        poll_interval = float(poll_interval)
        with self._lock():
            directory, config = self._load(vm_id)
            if self._inspect(vm_id).state != VMState.RUNNING:
                result = GuestReadiness(GuestReadinessState.ERROR, "guest is not running")
                self._write_readiness(directory, result)
                return result
            if config.guest_ready_address is None:
                result = GuestReadiness(GuestReadinessState.ERROR,
                                        "guest_ready_address is not configured")
                self._write_readiness(directory, result)
                return result
            host, _, port_text = config.guest_ready_address.rpartition(":")
            port = int(port_text)
            deadline = time.monotonic() + timeout
            while True:
                try:
                    with socket.create_connection((host, port), timeout=min(1.0, poll_interval)):
                        pass
                    result = GuestReadiness(GuestReadinessState.READY,
                                            f"TCP readiness signal at {config.guest_ready_address}")
                    self._write_readiness(directory, result)
                    return result
                except OSError:
                    if time.monotonic() >= deadline:
                        result = GuestReadiness(
                            GuestReadinessState.TIMEOUT,
                            f"guest readiness signal not reachable within {timeout:g}s "
                            f"at {config.guest_ready_address}",
                        )
                        self._write_readiness(directory, result)
                        return result
                    time.sleep(poll_interval)

    def create(self, vm_id: str, config: VMConfig) -> VM:
        with self._lock():
            build_start_command(config, accelerator=self.accelerator)
            disk = config.disk_path.resolve()
            if not disk.is_file():
                raise FileNotFoundError(f"VM disk image does not exist: {disk}")
            for label, path in (("Firmware image", config.firmware_code), ("Firmware image", config.firmware_vars),
                                ("Installation media", config.cdrom_path)):
                if path is not None and not path.is_file():
                    raise FileNotFoundError(f"{label} does not exist: {path}")
            if config.cdrom_path is not None:
                validate_bootable_iso(config.cdrom_path)
            for other in self._list():
                if other.config.cdrom_path is not None and disk == other.config.cdrom_path.resolve():
                    raise ValueError(f"VM disk is installation media used by VM: {other.id}")
                if config.cdrom_path is not None and config.cdrom_path.resolve() == other.config.disk_path.resolve():
                    raise ValueError(f"Installation media is a disk used by VM: {other.id}")
                other_vars = other.config.firmware_vars
                if other.config.cdrom_path is not None and config.firmware_vars is not None and (
                    other.config.cdrom_path.resolve() == config.firmware_vars.resolve()
                ):
                    raise ValueError(f"Firmware variables are installation media used by VM: {other.id}")
                if other_vars is not None and config.cdrom_path is not None and (
                    config.cdrom_path.resolve() == other_vars.resolve()
                ):
                    raise ValueError(f"Installation media is firmware variables used by VM: {other.id}")
                if other_vars is not None and (
                    disk == other_vars.resolve()
                    or (config.firmware_code is not None and config.firmware_code.resolve() == other_vars.resolve())
                    or (config.firmware_vars is not None and config.firmware_vars.resolve() == other_vars.resolve())
                ):
                    raise ValueError(f"Firmware variables are already in use by VM: {other.id}")
                if config.firmware_vars is not None and (
                    config.firmware_vars.resolve() == other.config.disk_path.resolve()
                    or (other.config.firmware_code is not None
                        and config.firmware_vars.resolve() == other.config.firmware_code.resolve())
                ):
                    raise ValueError(f"Firmware variables conflict with VM: {other.id}")
            directory = self._dir(vm_id)
            directory.parent.mkdir(parents=True, exist_ok=True)
            try:
                directory.mkdir()
            except FileExistsError:
                raise ValueError(f"VM already exists: {vm_id}") from None
            config = replace(
                config, disk_path=disk,
                firmware_code=config.firmware_code.resolve() if config.firmware_code else None,
                firmware_vars=config.firmware_vars.resolve() if config.firmware_vars else None,
                cdrom_path=config.cdrom_path.resolve() if config.cdrom_path else None,
            )
            try:
                config.to_file(directory / "config.json")
                (directory / "id").write_text(vm_id, encoding="utf-8")
            except Exception:
                for path in directory.iterdir():
                    path.unlink()
                directory.rmdir()
                raise
            return VM(vm_id, config, VMState.STOPPED)

    def start(self, vm_id: str) -> VM:
        with self._lock():
            directory, config = self._load(vm_id)
            if self._inspect(vm_id).state != VMState.STOPPED:
                raise ValueError(f"VM is already running: {vm_id}")
            if not config.disk_path.is_file():
                raise FileNotFoundError(f"VM disk image does not exist: {config.disk_path}")
            if config.cdrom_path is not None and not config.cdrom_path.is_file():
                raise FileNotFoundError(f"Installation media does not exist: {config.cdrom_path}")
            if config.cdrom_path is not None:
                validate_bootable_iso(config.cdrom_path)
            command = build_start_command(config, accelerator=self.accelerator)
            _check_qemu_sdl(command[0])
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            vm_uuid = str(uuid.uuid4())
            command += ["-uuid", vm_uuid, "-qmp", f"tcp:127.0.0.1:{port},server=on,wait=off",
                        "-monitor", "none", "-serial", "none"]
            with (directory / "qemu.log").open("ab") as log:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
            runtime_path = directory / "runtime.json"
            try:
                created = _process(process.pid)
                if created is None:
                    raise RuntimeError(f"QEMU exited during startup; see {directory / 'qemu.log'}")
                runtime = {"pid": process.pid, "created": created, "port": port, "uuid": vm_uuid}
                temporary = directory / "runtime.tmp"
                temporary.write_text(json.dumps(runtime), encoding="utf-8")
                os.replace(temporary, runtime_path)
                (directory / "readiness.json").unlink(missing_ok=True)
                (directory / "readiness.tmp").unlink(missing_ok=True)
                deadline = time.monotonic() + 10
                while True:
                    if process.poll() is not None:
                        raise RuntimeError(f"QEMU exited during startup; see {directory / 'qemu.log'}")
                    try:
                        _qmp(port, vm_uuid, "query-status")
                        break
                    except (ConnectionRefusedError, TimeoutError):
                        if time.monotonic() >= deadline:
                            raise RuntimeError(f"QEMU monitor did not start; see {directory / 'qemu.log'}")
                        time.sleep(0.1)
            except Exception:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                runtime_path.unlink(missing_ok=True)
                (directory / "runtime.tmp").unlink(missing_ok=True)
                raise
            return VM(vm_id, config, VMState.RUNNING)

    def stop(self, vm_id: str) -> VM:
        with self._lock():
            directory, config = self._load(vm_id)
            runtime = self._runtime(directory)
            if runtime is None or _process(runtime["pid"], runtime["created"]) is None:
                raise ValueError(f"VM is not running: {vm_id}")
            _qmp(runtime["port"], runtime["uuid"], "system_powerdown")
            deadline = time.monotonic() + self.shutdown_timeout
            while _process(runtime["pid"], runtime["created"]) is not None:
                if time.monotonic() >= deadline:
                    _process(runtime["pid"], runtime["created"], terminate=True)
                    deadline = time.monotonic() + 5
                    while _process(runtime["pid"], runtime["created"]) is not None:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("QEMU did not exit after forced termination")
                        time.sleep(0.1)
                    break
                time.sleep(0.1)
            (directory / "runtime.json").unlink(missing_ok=True)
            (directory / "readiness.json").unlink(missing_ok=True)
            (directory / "readiness.tmp").unlink(missing_ok=True)
            return VM(vm_id, config, VMState.STOPPED)

    def delete(self, vm_id: str, *, delete_disk: bool = False) -> None:
        with self._lock():
            directory, config = self._load(vm_id)
            if self._inspect(vm_id).state == VMState.RUNNING:
                raise ValueError(f"Cannot delete a running VM: {vm_id}")
            if delete_disk:
                for other in self._list():
                    if other.id != vm_id and (other.config.disk_path == config.disk_path
                                              or other.config.cdrom_path == config.disk_path):
                        raise ValueError("Cannot delete a disk used by another VM")
                config.disk_path.unlink()
            for name in ("runtime.json", "runtime.tmp", "readiness.json", "readiness.tmp",
                         "qemu.log", "config.json", "id"):
                (directory / name).unlink(missing_ok=True)
            directory.rmdir()

    def inspect(self, vm_id: str) -> VM:
        with self._lock():
            return self._inspect(vm_id)

    def _list(self) -> list[VM]:
        result = []
        roots = [(self.state_dir, {"images", "disks", "vms"})]
        vm_library = self.state_dir / "vms"
        if vm_library.exists():
            roots.append((vm_library, {"disks"}))
        for root, excluded in roots:
            for directory in sorted(root.iterdir()):
                if not directory.is_dir() or directory.name in excluded:
                    continue
                vm_id = (directory / "id").read_text(encoding="utf-8")
                if self._dir(vm_id) != directory:
                    raise RuntimeError(f"Invalid VM registry directory: {directory}")
                result.append(self._inspect(vm_id))
        return sorted(result, key=lambda vm: vm.id)

    def list(self) -> list[VM]:
        with self._lock():
            return self._list()
