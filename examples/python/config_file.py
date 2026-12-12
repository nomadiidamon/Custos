"""Run: py examples\\python\\config_file.py"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from Auctor.Stylus.Colors import Colors, Style
from Custos.images import validate_bootable_iso


def main() -> int:
    state = Path(tempfile.mkdtemp(prefix="custos-config-"))
    disk = state / "private.qcow2"
    iso = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Custos" / "images" / "windows-server.iso"
    config_path = state / "vm.json"
    vm_id = "config-example"
    options = ["--state-dir", str(state), "--accelerator", "tcg"]
    config = {
        "guest_os": "windows",
        "cpus": 2,
        "memory_mib": 4096,
        "disk_path": str(disk),
        "disk_format": "qcow2",
        "cdrom_path": str(iso),
        "network_mode": "none",
        "guest_surface": "display",
        "cpu_model": "max",
        "use_case": "general",
    }

    def run(message: str, *command: str) -> None:
        print(f"\n{Style(f'Next: {message}', Colors.OKCYAN)}", flush=True)
        print(f"> {subprocess.list2cmdline(['custos', *options, *command])}", flush=True)
        subprocess.run([sys.executable, "-m", "Custos.cli", *options, *command], check=True)

    print(f"State directory: {state}", flush=True)
    print(Style("Note: Windows setup is interactive; QEMU running does not mean the guest is ready.",
                Colors.OKYELLOW), flush=True)
    try:
        if not iso.is_file():
            raise FileNotFoundError(f"Import the Server ISO into the default library first: {iso}")
        validate_bootable_iso(iso)
        disk_command = ["qemu-img", "create", "-f", "qcow2", str(disk), "64G"]
        print(f"\n{Style('Next: create a private installation disk', Colors.OKCYAN)}", flush=True)
        print(f"> {subprocess.list2cmdline(disk_command)}", flush=True)
        subprocess.run(disk_command, check=True)
        print(f"\n{Style('Next: write a JSON configuration', Colors.OKCYAN)}", flush=True)
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(config, indent=2), flush=True)
        run("register the VM from the config file", "create", vm_id, str(config_path))
        run("start the installer in a QEMU window", "start", vm_id)
        run("inspect the running process", "inspect", vm_id)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Step failed: {exc}. State retained at {state}. "
              "Inspect the VM and stop it if running before deleting anything.", file=sys.stderr)
        return 1
    print("\nComplete Windows setup in the QEMU window; press a key if prompted to boot from CD.")
    print(f"Keep the VM and disk for subsequent starts. Use --state-dir {state} with custos commands.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
