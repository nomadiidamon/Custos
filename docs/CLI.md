# Custos command-line reference

The CLI currently manages QEMU VMs on Windows hosts. Follow the
[Windows installation instructions](../README.md) to create a virtual
environment, check pip, and install Custos. Install QEMU separately, including
`qemu-img` on `PATH`. WHPX acceleration requires Windows Hypervisor Platform;
use `--accelerator tcg` for software emulation.

Run `custos`, `custos -h`, or `custos help` for the command overview.
Run `custos <command> --help` or `custos images <command> --help` for
options. Global options must appear **before** the command:

```powershell
custos --state-dir C:\VMs\custos --accelerator tcg list
```

## Global options

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | Show help and exit. Also supported for each subcommand. |
| `--state-dir PATH` | Custos root directory. Defaults to `%LOCALAPPDATA%\Custos`, or `~/Custos` when `LOCALAPPDATA` is unset. Use the same root for all commands addressing a VM or its image library. |
| `--accelerator {whpx,tcg}` | QEMU accelerator, default `whpx`. Specify it again when starting a VM; it is not saved in its configuration. |

`custos help` displays the overview. Command errors return a nonzero exit
status and are reported on stderr. Progress is also printed to stderr.

## Persistent libraries

The Custos root contains two libraries shared by commands using that root:

* `images` contains imported and downloaded media. The current acquisition
  commands support Windows Server and Desktop; the library is not separated
  by guest platform yet.
* `vms` contains VM definitions and `vms\disks` contains private disks
  prepared by image-based creation. VMs remain registered across invocations.

The older root-level VM definitions and `disks` remain accessible in place;
they are not moved automatically. Config-based VMs use the disk path supplied
in the config, which can be outside the Custos root. Firmware files are also
caller-owned and may be outside the root. `--state-dir` selects a different
root, with its own image and VM libraries.

## `create VM_ID [CONFIG]`

Registers a stopped VM. `VM_ID` is a unique, nonempty identifier. There are
two mutually exclusive creation paths:

* With `CONFIG`, read a JSON file and use its existing disk **directly**.
  The file must contain the required configuration fields below. Image
  options cannot be combined with a configuration file.
* Without `CONFIG`, prepare a Windows VM by converting an existing installed
  disk into a private QCOW2 disk under the state directory. Choose the source
  with `--image` or use the selected image-library entry. The source is not
  modified. An installation ISO is not an installed disk.

Options for the image-based path:

| Option | Meaning |
| --- | --- |
| `--windows-type {server,desktop}` | Select a library entry; default `server`. |
| `--image PATH` | Use an existing installed disk instead of the library entry. |
| `--image-format {vhd,vhdx,qcow2,raw,iso}` | Source format, normally inferred from its extension. ISO installation is not implemented. |
| `--cpus N` | Positive virtual CPU count; default `2`. |
| `--memory-mib N` | Positive memory in MiB; default `4096`. |
| `--network {none,nat}` | Networking; default `none`. `nat` uses QEMU user-mode networking. |
| `--cpu-model MODEL` | Explicit QEMU CPU model; otherwise QEMU chooses its default. |
| `--headless` | Disable the guest display; otherwise Windows guests display a QEMU window. |
| `--uefi-code PATH` | Read-only UEFI firmware image; must be supplied with `--uefi-vars`. |
| `--uefi-vars PATH` | Writable UEFI variables image; must be supplied with `--uefi-code` and must be separate from other VMs' disks and variables. |

Examples:

```powershell
custos create web --image C:\VMs\server.vhd --cpus 2 --memory-mib 4096 --network nat
custos create web-from-config .\vm.json
```

### JSON configuration

Paths are relative to the process working directory, not the configuration
file. The disk must already exist. Unknown fields and invalid values are
rejected. Required fields are `guest_os`, `cpus`, `memory_mib`, `disk_path`,
and `disk_format`:

```json
{
  "guest_os": "windows",
  "cpus": 2,
  "memory_mib": 4096,
  "disk_path": "C:\\VMs\\my-private-disk.qcow2",
  "disk_format": "qcow2",
  "network_mode": "nat",
  "guest_surface": "display"
}
```

| Field | Values and default |
| --- | --- |
| `guest_os` | Required: `windows` or `linux`. `macos` is rejected. |
| `cpus`, `memory_mib` | Required positive integers. |
| `disk_path` | Required path to the disk used directly by the VM. |
| `disk_format` | Required: `qcow2` or `raw`. Convert VHD/VHDX before using this path. |
| `disk_mode` | Default `persistent`; `ephemeral_overlay` is not implemented. |
| `network_mode` | `none` (default) or `nat`; `bridged` is not implemented. |
| `shared_paths` | Array of `{ "host_path": "...", "guest_path": "...", "read_only": true }`; defaults to `[]` and `read_only` defaults to `true`. Nonempty shares are not implemented. |
| `lifetime_hint` | Default `durable`; `single_use` is not implemented. |
| `guest_surface` | `headless` (default) or `display`; display is currently supported only for Windows guests. |
| `use_case` | `general` (default), `ci_cd`, `sandbox`, or `ai_agent`; descriptive only, not an isolation guarantee. |
| `firmware_code`, `firmware_vars` | Optional paths or `null`; supply both for Windows UEFI, using distinct files and a separate writable variables file per VM. Legacy BIOS is the default. |
| `cpu_model` | Optional nonempty QEMU CPU model string or `null`. |

The JSON defaults differ from image-based `create`: in particular,
`guest_surface` defaults to `headless`.

## VM lifecycle

* `custos start VM_ID` launches a stopped VM. A running QEMU process does
  **not** prove the guest has booted. There is no guest installation or
  initialization/provisioning command yet.
* `custos inspect VM_ID` prints its identifier and observed state, separated
  by a tab. It does not currently print the full configuration.
* `custos list` prints one tab-separated line per VM: identifier, observed
  state, use case, and disk path.
* `custos stop VM_ID` requests an ACPI shutdown, then forcibly terminates
  QEMU after 10 seconds if needed. Unsaved guest data can be lost.
* `custos delete VM_ID [--delete-disk]` removes a stopped VM's definition.
  The disk is preserved by default. `--delete-disk` permanently deletes
  the VM disk, **including a disk supplied directly in a JSON config**;
  it does not delete the original image used by image-based creation or
  the caller-owned firmware files. Stop the VM before deletion.

There is no bulk `clear` command. Delete individual stopped VMs; their image
library and remaining state files are not automatically cleared.

## `images` commands

No Windows media is bundled. Obtain and use media according to Microsoft's
terms. The library is `<state-dir>\images`; imports and downloads do not
overwrite an existing library file.

* `custos images source [--windows-type {server,desktop}]` prints the
  Microsoft evaluation page. The default is `server`.
* `custos images import PATH [--windows-type {server,desktop}]` copies the
  local `PATH` into the library. The source extension must be `vhd`, `vhdx`,
  `qcow2`, `raw`, or `iso`; the default Windows type is `server`.
* `custos images download --url URL --sha256 HASH [--windows-type {server,desktop}] [--format {vhd,vhdx,qcow2,raw,iso}]`
  downloads explicitly authorized media via HTTPS using Hestia. `URL` must
  be a direct HTTPS image URL; `HASH` must be its 64-character hexadecimal
  SHA-256 from an independently trusted source. The default Windows type is
  `server`; the default format is `vhd` for Server and `iso` for Desktop.
* `custos images list` prints the paths of visible files in the shared image
  library, one per line. It does not create the library; a missing or empty
  library is reported on stderr and returns success. To inspect another
  root, use `custos --state-dir C:\VMs\custos images list`. Hidden files and
  subdirectories are not listed.

The library may store ISO files, but Custos cannot install Windows from them.
If several installed disks match an edition, choose one explicitly with
`create --image`. TPM, Secure Boot, and guest readiness checks are not yet
implemented. Windows boot has not been verified by the project's lifecycle
tests. This backend is not a verified security sandbox; its QEMU monitor is
accessible to other local processes.

## Runnable examples

See [arguments.py](../examples/python/arguments.py) and
[config_file.py](../examples/python/config_file.py) for command-by-command
examples. On a Windows host with Custos installed and QEMU and `qemu-img` on
`PATH`, run them without arguments from the repository root:

```powershell
py examples\python\arguments.py
py examples\python\config_file.py
```

Both print each step and its equivalent CLI command, use TCG and a headless
display, and check the default shared image library without modifying it.
Each creates a blank disk and an isolated temporary state directory: QEMU
starts, but no guest OS is installed or booted. They stop and delete the VM
and its disposable disks on success, but leave the state directory and any
config file for inspection. On failure, they retain the state and disk so a
running VM can be inspected and stopped safely.
