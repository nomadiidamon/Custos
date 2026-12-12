# Custos

Custos is a planned cross-platform virtual machine and sandboxing suite. Its
near-term goal is to make it possible to define a VM once and use it to run a
project's tests on Linux, macOS, and Windows guests from Linux, macOS, or
Windows hosts.

## Project direction

- Python is the first standalone implementation; a separate C++ implementation
  is planned once the shared concepts and behavior are established.
- QEMU is the initial VM backend, with host-specific hardware acceleration
  where available.
- A common VM model and backend interface are intended to support a CLI first,
  with API and GUI entrypoints scaffolded for later development.
- Future goals include full-OS isolation and lightweight, disposable sandboxes.

The initial milestone focuses on the Python core and CLI. Functional API and
GUI layers, a C++ implementation, additional VM backends, and lightweight
sandboxing are not part of that milestone. See [Custos_Plan.md](Custos_Plan.md)
for the detailed scope and milestones.

The Python package provides host readiness checks, VM configuration, and a
Windows-host QEMU lifecycle backend. It can copy or convert existing Windows
disk images and boot installation ISOs for interactive setup, but does not automate
installation or provision guest tools. macOS guests are refused, and
the planned shared Apple-hardware check is not yet implemented. See
[VM semantics](docs/Semantics.md) for the supported configuration subset and
its limitations. This is not yet a verified security sandbox.

`VMConfig.from_file(path)` and `config.to_file(path)` read and write JSON
using Auctor. Paths in the configuration are used as supplied (relative paths
are relative to the process working directory). Unknown fields and invalid
values are rejected.

For example:

```json
{
  "guest_os": "linux",
  "cpus": 2,
  "memory_mib": 2048,
  "disk_path": "guest.qcow2",
  "disk_format": "qcow2",
  "use_case": "ci_cd"
}
```

`use_case` is descriptive: `general` (default), `ci_cd`, `sandbox`, or
`ai_agent`. It does not enable isolation or change QEMU settings.

On Windows, install QEMU separately. From the repository root, create a
virtual environment and check its pip version:

```powershell
py -3 -m venv .\python\.venv
.\python\.venv\Scripts\python.exe -m pip --version
```

Editable installation requires pip 21.3 or newer. Python 3.10.0 may provide
pip 21.2.3; newer Python installations may already have a suitable version.
If pip is older than 21.3, upgrade it:

```powershell
.\python\.venv\Scripts\python.exe -m pip install --upgrade "pip>=21.3"
```

Then install Custos and activate the environment:

```powershell
.\python\.venv\Scripts\python.exe -m pip install -e .\python
.\python\.venv\Scripts\Activate.ps1
```

If pip is missing, first run
`.\python\.venv\Scripts\python.exe -m ensurepip --upgrade`. See the
[development setup](CONTRIBUTING.md#python) for more details.
With the environment active and Windows Hypervisor Platform enabled:

```powershell
custos help
custos create my-vm .\vm.json
custos start my-vm
custos list
custos inspect my-vm
custos stop my-vm
custos delete my-vm
```

For every command and option, see the [CLI reference](docs/CLI.md). Runnable
argument- and config-based examples are in [examples/python](examples/python).
They display stages in cyan and notes in yellow without styling command output.

The default Custos root is `%LOCALAPPDATA%\Custos` (or `--state-dir`).
Its `images` directory is the shared image library, and `vms` holds persistent
VM definitions and private disks. `custos images list` checks the image
library without creating it. No Windows media is bundled or downloaded
automatically. Get media and review the terms at Microsoft's evaluation page:

```powershell
custos images source                         # Server 2025, the default
custos images source --windows-type desktop # Windows 11 Enterprise
custos images import C:\Downloads\server.vhd
custos images import C:\Downloads\win11.iso --windows-type desktop
custos images list
```

Alternatively, after obtaining a direct HTTPS download URL, explicitly
authorize Hestia's installer to download it into the library:

```powershell
custos images download --windows-type server --url <direct-https-url>
```

For Desktop use `--windows-type desktop`; `--format` selects `vhd`, `vhdx`,
`qcow2`, `raw`, or `iso` if the default (`vhd` for Server, `iso` for Desktop)
does not match the download. Optionally add `--sha256 <sha256>` to verify the
download against a 64-digit SHA-256 for the exact media from an independently
trusted source. Without a checksum, the image is not verified against one.
Imports and downloads never overwrite existing library images.

Create a VM from an **already installed** image in the library, or from an
explicit path. Custos converts it with `qemu-img` into a separate per-VM QCOW2
disk; the source image is not modified:

```powershell
custos create server-vm
custos create desktop-vm --windows-type desktop --image C:\VMs\windows.qcow2
custos --accelerator tcg start server-vm
custos stop server-vm
custos delete server-vm --delete-disk
```

To install Windows Server interactively from the imported Server ISO:

```powershell
custos create server-install --image "$env:LOCALAPPDATA\Custos\images\windows-server.iso"
custos start server-install
```

In the QEMU window, press a key if prompted to boot from CD, and complete
Windows Setup on the new 64 GiB private disk. `--disk-size-gib` changes its
virtual capacity; the disk grows as needed and requires sufficient host space.
Keep the ISO available for subsequent starts. The disk is tried before the ISO
on later boots. Do not delete the VM or disk while installing. `custos stop`
can forcibly terminate the VM; shut down from Windows when possible.
Installation is manual and has not yet been verified end to end.
The ISO must contain an El Torito boot record; Features on Demand and language
pack ISOs are not Windows installation media. This check does not guarantee
that a particular ISO will boot or install successfully.

`--image-format` can identify media whose file extension is ambiguous. An
ISO is installation media, **not an installed disk**. The default Windows
disk interface is IDE to avoid requiring virtio storage drivers. Windows
guests display a QEMU window by default; pass `--headless` to disable it.
Legacy BIOS is the default. For an image installed with UEFI, provide both
`--uefi-code` and `--uefi-vars` with compatible QEMU firmware images.
The equivalent JSON configuration fields are `firmware_code` and `firmware_vars`.
`--cpu-model` (or JSON `cpu_model`) can select a QEMU CPU model when the
default lacks instructions the guest needs. Model availability depends on the
host and accelerator; for example, `max` selects TCG's emulated features.
The variables file is writable and persistent: use a separate copy for each
VM, and manage its deletion yourself. TPM and Secure Boot setup are not
implemented. A QEMU process reporting running does not establish that Windows
has booted or completed setup.

Image transfer, disk preparation, startup, and shutdown show Hestia progress
in a terminal. Download progress is based on bytes when the server supplies a
content length; boot and shutdown durations are not estimated.

Use `custos --accelerator tcg start my-vm` for slower software emulation.
`--state-dir` selects the registry (default `%LOCALAPPDATA%\Custos`).
Windows guest boot currently targets x86-64 hosts. Networking defaults to
none; `custos create server-vm --network nat` opts in to user-mode networking,
which may be needed for evaluation activation.
`stop` requests an ACPI shutdown, then forcibly terminates QEMU after 10
seconds if needed; unsaved guest data can be lost. `delete` preserves the
disk unless `--delete-disk` is explicitly supplied. Failed startup details are
in the VM's `qemu.log` under the registry. Configuration paths are resolved
relative to the working directory when the VM is created.
If QEMU reports `Failed loading SDL3 library`, repair or reinstall the QEMU
distribution with all of its runtime DLLs. Custos detects a missing SDL3 DLL
for QEMU's SDL2 compatibility wrapper before starting the process.

The QEMU monitor listens on an unauthenticated loopback TCP port while a VM
runs. Other local users/processes may be able to control it; do not use this
backend as a security boundary on a shared host. A crash during process launch
can leave an untracked QEMU process requiring manual cleanup.

`VMManager(backend, bus, livy)` delegates operations to a `Backend`; callers
initialize and own the Mercurius `EventBus` and Auctor `Livy` and shut them down.
Subscribe to `Custos.events.VM_STATE_CHANGED` for events containing `vm_id`,
`state` and `previous_state` (`VMState` values), `operation`, and `details`.
Delivery is asynchronous. VM log categories are `Custos.VM.<vm_id>`. A failed
operation emits `ERROR`, which does not assert the backend's actual state.
If event publication fails after a backend operation, inspect the backend before
retrying: the operation may already have completed.
The manager delegates persistence and transition enforcement to its backend.
macOS create/start remains disabled pending host verification.

## Repository layout

- `python/` — Python package and tests
- `cpp/` — future C++ implementation
- `examples/` — usage examples
- `docs/` — project documentation
- `project.ini` — shared project metadata

## External requirement

The planned VM backend uses QEMU, which must be installed separately on the
host system. QEMU installation and host acceleration requirements will depend
on the operating system.
