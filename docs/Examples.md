@page custos_examples Custos Examples

## Windows VM

### Windows host

The Python examples are runnable source files in the repository. They require a
Windows host, the Python package, QEMU and `qemu-img` on `PATH`, plus a bootable
Windows Server installation ISO imported into the Custos image library. They
start interactive Windows setup; a running QEMU process does not prove that the
guest is ready. Both accept `--state-dir` to select the Custos root.

From the repository root, with the Python environment activated:

```powershell
custos images import C:\Downloads\windows-server.iso
py examples\python\arguments.py
custos --state-dir C:\VMs\custos images import C:\Downloads\windows-server.iso
py examples\python\config_file.py --state-dir C:\VMs\custos
```

Import the ISO into the same state directory used by the example. The examples
create persistent disks; inspect and stop any running VM before deleting it.

#### Command-line arguments

[View arguments.py](https://github.com/nomadiidamon/Custos/blob/main/examples/python/arguments.py).
This example creates and starts a VM through CLI arguments.

@include python/arguments.py

#### JSON configuration

[View config_file.py](https://github.com/nomadiidamon/Custos/blob/main/examples/python/config_file.py).
This example creates a disk and JSON configuration before registering the VM.

@include python/config_file.py

### Linux host

The Windows VM lifecycle backend is not implemented on Linux hosts, so these
examples cannot run there. See the
[quick start](https://nomadiidamon.github.io/Custos/quickstart.html) for
Windows QEMU command preparation without VM lifecycle management.

### macOS host

The Windows VM lifecycle backend is not implemented on macOS hosts, so these
examples cannot run there. See the
[quick start](https://nomadiidamon.github.io/Custos/quickstart.html) for
Windows QEMU command preparation without VM lifecycle management.

## Linux VM

End-to-end Linux guest support is not implemented or verified, and there are
no Linux VM examples yet.

### Windows host

No Linux guest example is available; limited headless Linux QEMU lifecycle
support exists but guest boot and provisioning are unverified.

### Linux host

The Linux-host lifecycle backend is not implemented.

### macOS host

The macOS-host lifecycle backend is not implemented.

## macOS VM

macOS guests are disabled pending Apple-hardware verification. There are no
macOS VM examples.

### Windows host

Not implemented.

### Linux host

Not implemented.

### macOS host

Not implemented.
