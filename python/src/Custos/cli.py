"""Command-line entry point for the VM manager."""

import argparse
import os
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Iterator

import Mercurius
from Auctor.Livy import Livy
from Hestia.software.installer import InstallActionStatus, InstallProgress, InstallProgressTracker
from Mercurius import EventBus

from .backends.qemu.accel import Accelerator
from .config import VMConfig
from .events import VM_STATE_CHANGED
from .images import (
    IMAGE_FORMATS, WINDOWS_SOURCES, default_image, delete_iso, image_dir, import_image, install_image, prepare_disk,
    rename_image,
)
from .manager import VMManager
from .types import DiskFormat, GuestOS, GuestSurface, NetworkMode


@contextmanager
def _progress(action: str, label: str) -> Iterator[InstallProgressTracker]:
    tracker = InstallProgressTracker(stream=sys.stderr)
    tracker(InstallProgress(action, label, "Starting"))
    try:
        yield tracker
    except BaseException:
        tracker(InstallProgress(action, label, "Failed", status=InstallActionStatus.FAILED))
        raise
    else:
        tracker(InstallProgress(action, label, "Finished", 1.0, InstallActionStatus.SUCCEEDED))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="custos",
        description="Manage QEMU virtual machines and a local Windows image library on a Windows host.",
        epilog="Use 'custos COMMAND --help' or 'custos images COMMAND --help' for command details.",
    )
    default_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Custos"
    parser.add_argument("--state-dir", type=Path, default=default_dir,
                        help="Custos root for VM and image libraries (default: LOCALAPPDATA/Custos or ~/Custos)")
    parser.add_argument("--accelerator", choices=("whpx", "tcg"), default="whpx",
                        help="QEMU accelerator: Windows Hypervisor Platform or software emulation (default: whpx)")
    commands = parser.add_subparsers(dest="command", title="commands", required=True)
    commands.add_parser("help", help="show this help")
    create = commands.add_parser(
        "create", help="register a VM from a JSON config or Windows image",
        description="Register a VM using CONFIG, convert an installed Windows image, or prepare an ISO installation. "
                    "Image options cannot be combined with CONFIG.",
    )
    create.add_argument("vm_id", help="unique VM identifier")
    create.add_argument("config", type=Path, nargs="?", help="JSON configuration file; its disk is used directly")
    create.add_argument("--windows-type", choices=tuple(WINDOWS_SOURCES),
                        help="image-library selection (default: server)")
    create.add_argument("--image", type=Path, help="disk image or installation ISO instead of the library default")
    create.add_argument("--image-format", choices=tuple(IMAGE_FORMATS),
                        help="source image format (default: inferred from extension)")
    create.add_argument("--disk-size-gib", type=int, help="new disk size for ISO installation (default: 64 GiB)")
    create.add_argument("--cpus", type=int, help="number of virtual CPUs (default: 2)")
    create.add_argument("--memory-mib", type=int, help="guest memory in MiB (default: 4096)")
    create.add_argument("--network", choices=("none", "nat"), help="network mode (default: none)")
    create.add_argument("--cpu-model", help="explicit QEMU CPU model (default: QEMU's default)")
    create.add_argument("--headless", action="store_true", help="disable the QEMU display (default: display)")
    create.add_argument("--uefi-code", type=Path, help="read-only UEFI firmware image; requires --uefi-vars")
    create.add_argument("--uefi-vars", type=Path, help="writable, VM-specific UEFI variables; requires --uefi-code")
    create.add_argument("--guest-ready-address", help="explicit host guest-ready TCP signal in host:port form")
    images = commands.add_parser("images", help="manage Windows media; use 'custos images list' to check the library",
                                 description="Find, import, download, list, rename, or delete image library files.")
    image_commands = images.add_subparsers(dest="image_command", title="image commands", required=True)
    source = image_commands.add_parser("source", help="show Microsoft's evaluation page",
                                       description="Show the Microsoft evaluation page for the selected Windows type.")
    imported = image_commands.add_parser("import", help="copy an image into the library",
                                         description="Copy a local media file into the library without overwriting.")
    imported.add_argument("path", type=Path, help="existing image file to copy")
    download = image_commands.add_parser("download", help="download an image",
                                         description="Download explicitly authorized media over HTTPS; "
                                                     "verify SHA-256 if provided.")
    download.add_argument("--url", required=True, help="direct HTTPS image URL obtained from Microsoft")
    download.add_argument("--sha256", help="optional expected 64-digit SHA-256 from a trusted source")
    download.add_argument("--format", choices=tuple(IMAGE_FORMATS),
                          help="downloaded format (default: vhd for server, iso for desktop)")
    for image_command in (source, imported, download):
        image_command.add_argument("--windows-type", choices=tuple(WINDOWS_SOURCES), default="server",
                                   help="Windows edition (default: server)")
    image_commands.add_parser(
        "list", help="check the shared image library",
        description="List visible image library files in <state-dir>/images without creating the directory. "
                    "Reports a missing or empty library on stderr.",
    )
    delete_image = image_commands.add_parser(
        "delete", help="permanently delete an ISO from the image library",
        description="Permanently delete an ISO by its filename in the image library.",
    )
    delete_image.add_argument("name", help="ISO filename, including .iso (not a path)")
    rename = image_commands.add_parser(
        "rename", help="rename an image in the image library",
        description="Rename a library image without overwriting; keep the original file extension.",
    )
    rename.add_argument("name", help="current image filename (not a path)")
    rename.add_argument("new_name", help="new image filename with the same extension (not a path)")
    descriptions = {
        "start": "launch a stopped VM; running does not imply the guest has booted",
        "stop": "request ACPI shutdown, then forcibly terminate after a timeout",
        "delete": "delete a stopped VM definition, preserving its disk by default",
        "inspect": "show a VM's identifier and observed state",
    }
    for name, description in descriptions.items():
        command = commands.add_parser(name, help=description, description=description.capitalize() + ".")
        command.add_argument("vm_id", help="identifier of the VM")
        if name == "delete":
            command.add_argument("--delete-disk", action="store_true",
                                 help="also permanently delete the VM's disk, including a config-supplied disk")
    wait_ready = commands.add_parser(
        "wait-ready", help="wait for an explicit guest readiness TCP signal",
        description="Wait for the configured guest TCP readiness signal without changing process lifecycle.",
    )
    wait_ready.add_argument("vm_id", help="identifier of the VM")
    wait_ready.add_argument("--timeout", type=float, default=300.0, help="timeout in seconds (default: 300)")
    wait_ready.add_argument("--poll-interval", type=float, default=0.2, help="poll interval in seconds")
    commands.add_parser("list", help="list VM identifiers, states, use cases, and disk paths",
                        description="List registered VMs and their observed states, use cases, and disk paths.")
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    if args.command == "help":
        parser.print_help()
        return 0

    try:
        if sys.platform != "win32":
            raise RuntimeError("The VM lifecycle backend currently supports Windows hosts only")
        if args.command == "images" and args.image_command == "list":
            library = args.state_dir.resolve() / "images"
            try:
                entries = sorted(library.iterdir())
            except FileNotFoundError:
                print(f"Image library does not exist: {library}", file=sys.stderr)
                return 0
            files = [path for path in entries if path.is_file() and not path.name.startswith(".")]
            if not files:
                print(f"Image library is empty: {library}", file=sys.stderr)
            for path in files:
                print(path)
            return 0
        if args.command == "images" and args.image_command in ("delete", "rename"):
            library = args.state_dir.resolve() / "images"
            if args.image_command == "delete":
                delete_iso(library, args.name)
                print(f"{args.name}\tdeleted")
            else:
                print(rename_image(library, args.name, args.new_name))
            return 0
        from .backends.qemu.windows import WindowsQEMUBackend

        backend = WindowsQEMUBackend(args.state_dir, accelerator=Accelerator(args.accelerator))
        library = image_dir(backend.state_dir)
        if args.command == "images":
            if args.image_command == "source":
                print(WINDOWS_SOURCES[args.windows_type])
                print("Review Microsoft's terms and obtain the image or a direct download URL.")
            elif args.image_command == "import":
                action = args.image_command
                with _progress(action, "Windows image") as tracker:
                    def report(message: str, completed: float | None) -> None:
                        tracker(InstallProgress(action, "Windows image", message, completed))

                    path = import_image(library, args.windows_type, args.path, report)
                print(path)
            else:
                extension = args.format or ("vhd" if args.windows_type == "server" else "iso")
                if args.sha256 is None:
                    print("Warning: image download will not be verified against a SHA-256 checksum.", file=sys.stderr)
                tracker = InstallProgressTracker(stream=sys.stderr)
                path = install_image(library, args.windows_type, extension, args.url, args.sha256, tracker)
                print(path)
            return 0
        Mercurius.init()
        bus = EventBus()
        bus.subscribe(VM_STATE_CHANGED, lambda event: None)
        livy = Livy("custos", path=backend.state_dir / "custos.log")
        if not livy.initialize():
            bus.shutdown()
            raise RuntimeError("Could not initialize Custos logging")
        try:
            manager = VMManager(backend, bus, livy)
            if args.command == "create":
                if args.config is not None:
                    if any((args.image is not None, args.image_format is not None, args.uefi_code is not None,
                            args.uefi_vars is not None, args.windows_type is not None, args.cpus is not None,
                            args.memory_mib is not None, args.network is not None,
                            args.cpu_model is not None, args.disk_size_gib is not None, args.headless)):
                        raise ValueError("Windows image flags cannot be combined with a configuration file")
                    vm = manager.create(args.vm_id, VMConfig.from_file(args.config))
                else:
                    try:
                        manager.inspect(args.vm_id)
                    except KeyError:
                        pass
                    else:
                        raise ValueError(f"VM already exists: {args.vm_id}")
                    source = args.image if args.image is not None else default_image(
                        library, args.windows_type or "server"
                    )
                    is_iso = (args.image_format or source.suffix.lower().lstrip(".")) == "iso"
                    if args.disk_size_gib is not None and not is_iso:
                        raise ValueError("--disk-size-gib requires an installation ISO")
                    config = VMConfig(
                        GuestOS.WINDOWS, args.cpus if args.cpus is not None else 2,
                        args.memory_mib if args.memory_mib is not None else 4096,
                        source, DiskFormat.QCOW2,
                        network_mode=NetworkMode(args.network or "none"),
                        guest_surface=GuestSurface.HEADLESS if args.headless else GuestSurface.DISPLAY,
                        firmware_code=args.uefi_code, firmware_vars=args.uefi_vars,
                        cpu_model=args.cpu_model,
                        guest_ready_address=args.guest_ready_address,
                    )
                    for firmware in (config.firmware_code, config.firmware_vars):
                        if firmware is not None and not firmware.is_file():
                            raise FileNotFoundError(f"Firmware image does not exist: {firmware}")
                    with _progress("prepare", "VM disk"):
                        disk = prepare_disk(source, backend.state_dir / "vms" / "disks",
                                            args.vm_id, args.image_format,
                                            disk_size_gib=args.disk_size_gib if args.disk_size_gib is not None else 64)
                    try:
                        vm = manager.create(args.vm_id, replace(
                            config, disk_path=disk, cdrom_path=source if is_iso else None,
                        ))
                    except Exception:
                        try:
                            manager.inspect(args.vm_id)
                        except KeyError:
                            disk.unlink(missing_ok=True)
                        raise
            elif args.command == "start":
                with _progress("start", args.vm_id):
                    vm = manager.start(args.vm_id)
            elif args.command == "stop":
                with _progress("stop", args.vm_id):
                    vm = manager.stop(args.vm_id)
            elif args.command == "wait-ready":
                vm = manager.inspect(args.vm_id)
                result = manager.backend.wait_ready(
                    args.vm_id, timeout=args.timeout, poll_interval=args.poll_interval
                )
                print(f"{vm.id}\t{vm.state.value}\tguest\t{result.state.value}")
                if result.detail:
                    print(result.detail, file=sys.stderr if result.state.value != "ready" else sys.stdout)
                if result.state.value != "ready":
                    return 1
                return 0
            elif args.command == "delete":
                manager.delete(args.vm_id, delete_disk=args.delete_disk)
                print(f"{args.vm_id}\tdeleted")
                return 0
            elif args.command == "inspect":
                vm = manager.inspect(args.vm_id)
                readiness = manager.backend.guest_readiness(args.vm_id)
                print(f"{vm.id}\t{vm.state.value}\tguest\t{readiness.state.value}")
                if readiness.detail:
                    print(readiness.detail, file=sys.stderr)
                return 0
            else:
                for vm in manager.list():
                    print(f"{vm.id}\t{vm.state.value}\t{vm.config.use_case.value}\t{vm.config.disk_path}")
                return 0
            print(f"{vm.id}\t{vm.state.value}")
            return 0
        finally:
            try:
                if not bus.shutdown():
                    raise RuntimeError("event bus shutdown failed")
            finally:
                livy.shutdown()
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, NotImplementedError) as exc:
        print(f"custos: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
