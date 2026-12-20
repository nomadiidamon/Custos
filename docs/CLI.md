@page cli Custos command-line reference

The CLI currently manages QEMU VMs on Windows hosts. Follow the
[Windows installation instructions](https://nomadiidamon.github.io/Custos/quickstart.html) to create a virtual
environment, check pip, and install Custos. Install QEMU separately, including
`qemu-img` on `PATH`. WHPX acceleration requires Windows Hypervisor Platform;
use `--accelerator tcg` for software emulation.

Run `custos`, `custos -h`, or `custos help` for the command overview.
Run `custos <command> --help` or `custos images <command> --help` for
options. Global options must appear **before** the command:

```powershell
custos --state-dir C:\VMs\custos --accelerator tcg list
```

## Platform support

### Windows VM

On Windows hosts the CLI provides the lifecycle commands below. Windows guest
boot and readiness are not verified end to end. Linux and macOS hosts do not
yet have lifecycle backends; Python can prepare a Windows QEMU command on
supported x86-64 hosts without starting or managing it.

### Linux VM

End-to-end support is not implemented or verified. The Windows backend can
prepare and start some headless Linux disk configurations; Linux and macOS
host lifecycle backends are not implemented.

### macOS VM

macOS guests are disabled pending Apple-hardware verification on all hosts.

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
* Without `CONFIG`, prepare a Windows VM from an installed disk or an installation
  ISO. An installed disk is converted to a private QCOW2 disk. An ISO is
  attached read-only and a new private QCOW2 disk is created for interactive
  installation. Choose the source with `--image` or use the selected
  image-library entry. The source is not modified.

Options for the image-based path:

| Option | Meaning |
| --- | --- |
| `--windows-type {server,desktop}` | Select a library entry; default `server`. |
| `--image PATH` | Use an installed disk or installation ISO instead of the library entry. |
| `--image-format {vhd,vhdx,qcow2,raw,iso}` | Source format, normally inferred from its extension. |
| `--disk-size-gib N` | Positive virtual disk size for ISO installation, default 64 GiB; not valid for installed disks. |
| `--cpus N` | Positive virtual CPU count; default `2`. |
| `--memory-mib N` | Positive memory in MiB; default `4096`. |
| `--network {none,nat}` | Networking; default `none`. `nat` uses QEMU user-mode networking. |
| `--cpu-model MODEL` | Explicit QEMU CPU model; otherwise QEMU chooses its default. |
| `--headless` | Disable the guest display; otherwise Windows guests display a QEMU window. |
| `--uefi-code PATH` | Read-only UEFI firmware image; must be supplied with `--uefi-vars`. |
| `--uefi-vars PATH` | Writable UEFI variables image; must be supplied with `--uefi-code` and must be separate from other VMs' disks and variables. |
| `--guest-ready-address HOST:PORT` | Optional explicit TCP readiness signal supplied by the guest or an operator-configured host-forwarded service. |

Examples:

```powershell
custos create web --image C:\VMs\server.vhd --cpus 2 --memory-mib 4096 --network nat
custos create server-install --image "$env:LOCALAPPDATA\Custos\images\windows-server.iso"
custos start server-install
custos create web-from-config .\vm.json
```

For ISO installation, use the displayed QEMU window to complete Windows Setup.
Press a key when prompted to boot from CD. The private disk is booted first on
subsequent starts; retain the ISO while it is attached. Setup is not automated
and has not been verified end to end. The ISO must contain an El Torito boot
record; this check does not guarantee successful boot or installation.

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
| `cdrom_path` | Optional path to Windows installation media, attached read-only, or `null`. Must differ from the disk and firmware files. |
| `guest_ready_address` | Optional `HOST:PORT` TCP readiness endpoint. Its network routing must be explicitly configured; Custos does not create guest services or secrets. |

The JSON defaults differ from image-based `create`: in particular,
`guest_surface` defaults to `headless`.

## VM lifecycle

* `custos start VM_ID` launches a stopped VM. A running QEMU process does
  **not** prove the guest has booted. ISO installation is interactive; there
  is no automated installation or initialization/provisioning command yet.
* `custos inspect VM_ID` prints its identifier and observed state, separated
  by a tab, followed by the guest readiness state. Guest readiness is separate
  from QEMU process state and is `unknown` while stopped or `error` when no
  explicit readiness endpoint is configured.
* `custos wait-ready VM_ID [--timeout SECONDS] [--poll-interval SECONDS]`
  probes the configured `guest_ready_address`. It returns success only when a
  TCP connection succeeds, and reports `timeout` or `error` when readiness
  cannot be established. The probe does not authenticate the endpoint or prove
  guest usability; configure the guest service and routing separately.
  `running` from QEMU never implies guest readiness.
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
* `custos images download --url URL [--sha256 HASH] [--windows-type {server,desktop}] [--format {vhd,vhdx,qcow2,raw,iso}]`
  downloads explicitly authorized media via HTTPS using Hestia. `URL` must
  be a direct HTTPS image URL. If supplied, `HASH` must be its 64-character
  hexadecimal SHA-256 from an independently trusted source. Without it, the
  download is not verified against a checksum. The default Windows type is
  `server`; the default format is `vhd` for Server and `iso` for Desktop.
* `custos images list` prints the paths of visible files in the shared image
  library, one per line. It does not create the library; a missing or empty
  library is reported on stderr and returns success. To inspect another
  root, use `custos --state-dir C:\VMs\custos images list`. Hidden files and
  subdirectories are not listed.
* `custos images rename NAME NEW_NAME` renames an image within the library
  without overwriting an existing file. Both arguments are filenames, not
  paths; the new name must keep the original extension.
* `custos images delete NAME` permanently deletes an ISO from the library.
  `NAME` is its filename, including `.iso`, not a path. Missing or misspelled
  names fail with an error; use `images list` to check the available names.

For example, preserve a Features on Demand ISO before importing installation
media:

```powershell
custos images rename windows-server.iso windows-server-features.iso
custos images import C:\Downloads\server-install.iso
```

Alternatively, `custos images delete windows-server.iso` permanently removes
the library copy. Renaming or deleting an ISO does not update VM configurations
that reference it; those VMs will not start until their media path is restored.

If installed disks and an ISO match an edition, the installed disk takes
precedence; select the ISO explicitly with `create --image`. If several
installed disks match an edition, choose one explicitly. TPM and Secure Boot
setup are not implemented. Windows boot has not been verified by the project's lifecycle
tests. This backend is not a verified security sandbox; its QEMU monitor is
accessible to other local processes.

## Runnable examples

See the [examples guide](https://nomadiidamon.github.io/Custos/custos_examples.html) for command-by-command
examples. On a Windows host with Custos installed and QEMU and `qemu-img` on
`PATH`, run them without arguments from the repository root:

```powershell
py examples\python\arguments.py
py examples\python\config_file.py
```

Both use the Server ISO in the default shared image library, TCG, and a QEMU
display. Each uses the default state directory unless `--state-dir` is supplied,
creates a persistent disk, and leaves the VM running for interactive setup.
Use the printed state directory with subsequent `custos --state-dir PATH`
commands. Guest readiness is not checked. On failure, state and disk are
retained for inspection.
