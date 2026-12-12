"""Run: py examples\\python\\arguments.py"""

import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    # Each run gets an isolated registry and a disposable source disk.
    state = Path(tempfile.mkdtemp(prefix="custos-arguments-"))
    source = state / "blank.raw"
    vm_id = "arguments-example"
    options = ["--state-dir", str(state), "--accelerator", "tcg"]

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
        # qemu-img creates a small empty disk solely for demonstrating the CLI.
        disk_command = ["qemu-img", "create", "-f", "raw", str(source), "8M"]
        print(f"\nNext: create a disposable blank disk\n> {subprocess.list2cmdline(disk_command)}", flush=True)
        subprocess.run(disk_command, check=True)
        run("convert the source into a private disk and register the VM",
            "create", vm_id, "--image", str(source), "--image-format", "raw",
            "--cpus", "1", "--memory-mib", "512", "--network", "none", "--headless")
        run("inspect the stopped VM", "inspect", vm_id)
        run("list registered VMs", "list")
        run("start QEMU (guest readiness is not checked)", "start", vm_id)
        run("inspect the running process", "inspect", vm_id)
        # Stop may forcibly terminate QEMU after its shutdown timeout.
        run("stop the VM", "stop", vm_id)
        run("delete the VM and its private disk", "delete", vm_id, "--delete-disk")
        run("list VMs after deletion", "list")
        print("\nNext: remove the disposable source disk", flush=True)
        source.unlink()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Step failed: {exc}. State retained at {state}. "
              f"Inspect the VM and stop it if running before deleting anything.", file=sys.stderr)
        return 1
    print(f"\nDone. Remaining registry files are in {state}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
