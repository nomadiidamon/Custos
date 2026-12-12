"""Run: py examples\\python\\config_file.py"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    # Config-based create uses the specified disk directly. This blank disk is
    # created just for the example, so deleting it cannot affect another VM.
    state = Path(tempfile.mkdtemp(prefix="custos-config-"))
    disk = state / "private.qcow2"
    config_path = state / "vm.json"
    vm_id = "config-example"
    options = ["--state-dir", str(state), "--accelerator", "tcg"]
    config = {
        "guest_os": "windows",
        "cpus": 1,
        "memory_mib": 512,
        "disk_path": str(disk),
        "disk_format": "qcow2",
        "network_mode": "none",
        "guest_surface": "headless",
        "use_case": "general",
    }

    def run(message: str, *command: str) -> None:
        print(f"\nNext: {message}\n> {subprocess.list2cmdline(['custos', *options, *command])}", flush=True)
        subprocess.run([sys.executable, "-m", "Custos.cli", *options, *command], check=True)

    print(f"State directory: {state}", flush=True)
    print("Note: guest OS installation and initialization are not implemented.", flush=True)
    print("This blank disk has no OS: QEMU can run, but no guest OS will boot.", flush=True)
    try:
        # Check the shared default library, not the isolated example registry.
        print("\nNext: check the shared Custos image library\n> custos images list", flush=True)
        subprocess.run([sys.executable, "-m", "Custos.cli", "images", "list"], check=True)
        disk_command = ["qemu-img", "create", "-f", "qcow2", str(disk), "8M"]
        print(f"\nNext: create a disposable blank disk\n> {subprocess.list2cmdline(disk_command)}", flush=True)
        subprocess.run(disk_command, check=True)
        print("\nNext: write a JSON configuration pointing to the private disk", flush=True)
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(config, indent=2), flush=True)
        run("register the VM from the config file", "create", vm_id, str(config_path))
        run("inspect the stopped VM", "inspect", vm_id)
        run("list registered VMs", "list")
        run("start QEMU (guest readiness is not checked)", "start", vm_id)
        run("inspect the running process", "inspect", vm_id)
        # Stop may forcibly terminate QEMU after its shutdown timeout.
        run("stop the VM", "stop", vm_id)
        run("delete the VM and its private disk", "delete", vm_id, "--delete-disk")
        run("list VMs after deletion", "list")
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Step failed: {exc}. State retained at {state}. "
              f"Inspect the VM and stop it if running before deleting anything.", file=sys.stderr)
        return 1
    print(f"\nDone. Config and registry files remain in {state}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
