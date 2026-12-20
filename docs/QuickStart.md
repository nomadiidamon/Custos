@page quickstart Custos Quick Start

This guide separates the guest operating system from the host running Custos.
The only lifecycle backend currently implemented is QEMU on a Windows host.
Installation is interactive and guest boot and readiness are not yet verified
end to end. Custos is not a verified security sandbox.

## Windows VM

### Windows host

Install QEMU separately, including `qemu-img` on `PATH`. Windows Hypervisor
Platform is required for WHPX acceleration; use TCG for software emulation.
Windows guest launch currently targets x86-64 hosts.

From the repository root, create a Python environment and check pip. These
commands work in both PowerShell and Command Prompt:

```text
py -3 -m venv .\python\.venv
.\python\.venv\Scripts\python.exe -m pip --version
```

Editable installation requires pip 21.3 or newer. If pip is missing, first run
the following in either shell:

```text
.\python\.venv\Scripts\python.exe -m ensurepip --upgrade
```

If pip is older than 21.3, upgrade it in either shell:

```text
.\python\.venv\Scripts\python.exe -m pip install --upgrade "pip>=21.3"
```

Then install and activate Custos.

PowerShell:

```powershell
.\python\.venv\Scripts\python.exe -m pip install -e .\python
.\python\.venv\Scripts\Activate.ps1
custos help
```

Command Prompt:

```bat
.\python\.venv\Scripts\python.exe -m pip install -e .\python
.\python\.venv\Scripts\activate.bat
custos help
```

See the [contribution guide](https://nomadiidamon.github.io/Custos/contributing.html)
for development setup. The default state root is `%LOCALAPPDATA%\Custos`;
`--state-dir` selects another. `images` is the shared image library, and
`vms` holds persistent definitions and private disks.

#### Obtain Windows media

No Windows media is bundled or downloaded automatically. Review Microsoft's
terms and obtain appropriate media. These commands work in both PowerShell and
Command Prompt. The default source is Server 2025; `--windows-type desktop`
selects Windows 11 Enterprise.

```text
custos images source
custos images source --windows-type desktop
custos images import C:\Downloads\server.vhd
custos images import C:\Downloads\win11.iso --windows-type desktop
custos images list
```

Alternatively, explicitly authorize a download using a direct HTTPS URL.
Replace the example URL with the actual media URL; this command works in both
shells:

```text
custos images download --windows-type server --url https://example.com/direct-download-url
```

For Desktop use `--windows-type desktop`. `--format` accepts `vhd`, `vhdx`,
`qcow2`, `raw`, or `iso`; the defaults are `vhd` for Server and `iso` for
Desktop. Add `--sha256 <sha256>` to verify the downloaded file against the
exact media's 64-digit SHA-256 from an independently trusted source. Without a
checksum, the download is not verified against one. Imports and downloads
never overwrite existing library images.

#### Create and manage a VM

An already-installed image is converted with `qemu-img` into a separate QCOW2
disk; the source image is not modified. These commands work in both shells:

```text
custos create server-vm
custos create desktop-vm --windows-type desktop --image C:\VMs\windows.qcow2
custos --accelerator tcg start server-vm
custos list
custos inspect server-vm
custos stop server-vm
custos delete server-vm --delete-disk
```

`--delete-disk` permanently deletes the VM disk, including a disk supplied
directly through JSON. Without it, deletion preserves the disk. Stop requests
ACPI shutdown, then forcibly terminates QEMU after 10 seconds if necessary;
unsaved guest data can be lost. Image transfers, disk preparation, startup and
shutdown report Hestia progress. Download progress uses bytes when a content
length is available; boot and shutdown duration is not estimated.

To install Windows Server from an imported installation ISO:

PowerShell:

```powershell
custos create server-install --image "$env:LOCALAPPDATA\Custos\images\windows-server.iso"
custos start server-install
```

Command Prompt:

```bat
custos create server-install --image "%LOCALAPPDATA%\Custos\images\windows-server.iso"
custos start server-install
```

Complete Windows Setup in the QEMU window, pressing a key if prompted to boot
from CD. The private disk defaults to 64 GiB and grows as needed; use
`--disk-size-gib` to change its virtual capacity and ensure sufficient host
space. Keep the ISO available for subsequent starts; the disk is tried first.
Do not delete the VM or disk while installing, and shut down from Windows when
possible. Installation is manual and has not been verified end to end.

The ISO must contain an El Torito boot record; Features on Demand and language
pack ISOs are not installation media. This check does not guarantee successful
boot. `--image-format` identifies media with ambiguous extensions. An ISO is
installation media, not an installed disk.

Windows disks use IDE by default. Windows guests display a QEMU window unless
`--headless` is supplied. Legacy BIOS is the default; for a UEFI-installed
image, supply compatible `--uefi-code` and `--uefi-vars` files. The variables
file is writable and persistent: use a separate copy per VM and manage its
deletion yourself. `--cpu-model` can select an available QEMU CPU model; `max`
selects emulated features with TCG. TPM and Secure Boot setup are not
implemented. Networking defaults to none; `--network nat` opts in to QEMU
user-mode networking, which may be needed for evaluation activation.

`running` reports a QEMU process, not a fully booted guest. Startup failures
are recorded in the VM's `qemu.log`. If QEMU reports `Failed loading SDL3
library`, repair or reinstall QEMU with its runtime DLLs. A crash during launch
can leave an untracked QEMU process requiring manual cleanup. The QMP monitor
uses unauthenticated loopback TCP; other local processes may control it, so do
not rely on the backend as a security boundary on a shared host.

#### Use a JSON configuration

`VMConfig.from_file(path)` and `config.to_file(path)` use Auctor to read and
write JSON. Paths are relative to the process working directory, and unknown
fields and invalid values are rejected. For example:

```json
{
  "guest_os": "windows",
  "cpus": 2,
  "memory_mib": 2048,
  "disk_path": "guest.qcow2",
  "disk_format": "qcow2",
  "use_case": "ci_cd"
}
```

The disk must already exist. `use_case` is descriptive: `general` (default),
`ci_cd`, `sandbox`, or `ai_agent`; it does not enable isolation or change
QEMU settings. Configuration paths are resolved when the VM is created. These
commands work in both shells:

```text
custos create my-vm .\vm.json
custos start my-vm
custos inspect my-vm
custos stop my-vm
custos delete my-vm
```

See the [CLI reference](https://nomadiidamon.github.io/Custos/cli.html) for
all options, and the [examples](https://nomadiidamon.github.io/Custos/custos_examples.html)
for runnable workflows.

### Linux host

Windows VM lifecycle management on Linux hosts is not implemented. Python can
prepare a QEMU command for an x86-64 Windows configuration, but this does not
start or manage the VM or establish guest readiness. Command preparation
selects KVM by default; accelerator availability must be checked separately.
See [command preparation](#windows_command_preparation) below.

### macOS host

Windows VM lifecycle management on macOS hosts is not implemented. Python can
prepare a QEMU command for an x86-64 Windows configuration, but this does not
start or manage the VM or establish guest readiness. Command preparation
selects HVF by default; accelerator availability must be checked separately.
See [command preparation](#windows_command_preparation) below.

@anchor windows_command_preparation
### Windows command preparation

With the Python package installed and a valid Windows `VMConfig` JSON file,
Linux or macOS callers can inspect the arguments that QEMU would receive:

```python
from Custos.backends.qemu.backend import build_start_command
from Custos.config import VMConfig

config = VMConfig.from_file("vm.json")
command = build_start_command(config)
print(command)
```

This only builds an argument list. Windows guest command preparation currently
requires an x86-64 host; it is not an implemented Linux or macOS lifecycle
backend. See [contributing](https://nomadiidamon.github.io/Custos/contributing.html)
for installing the package.

## Linux VM

End-to-end Linux guest support is not implemented or verified. The Windows
backend can prepare and start some headless Linux disk configurations, but
this does not establish a working guest or readiness.

### Windows host

Only the limited QEMU lifecycle and command preparation described above are
available; Linux guest boot and provisioning remain unverified.

### Linux host

The Linux-host lifecycle backend and Linux guest workflow are not implemented.

### macOS host

The macOS-host lifecycle backend and Linux guest workflow are not implemented.

## macOS VM

macOS guests are disabled pending the required Apple-hardware verification.
There is no implemented macOS guest workflow on any host.

### Windows host

Not implemented.

### Linux host

Not implemented.

### macOS host

Not implemented.
