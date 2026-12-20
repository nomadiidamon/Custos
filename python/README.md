@page python_readme Custos Python

The `custos-security` Python package provides VM configuration, host
diagnostics, a CLI and a Windows-host QEMU lifecycle backend. Python 3.10 or
newer and a separately installed QEMU are required. Guest installation is
interactive and Windows Server guest readiness has not yet been verified
end to end.

## Windows VM

### Windows host

From the repository root on Windows:

```powershell
py -3 -m venv .\python\.venv
.\python\.venv\Scripts\python.exe -m pip install -e ".\python[dev]"
.\python\.venv\Scripts\Activate.ps1
custos help
python -m pytest python\tests
```

See the [contribution guide](https://nomadiidamon.github.io/Custos/contributing.html)
for pip requirements, other shells and development setup.

For media, VM creation and lifecycle commands, see the
[quick start](https://nomadiidamon.github.io/Custos/quickstart.html).

### Linux host

The Windows VM lifecycle backend is not implemented on Linux hosts. Python can
prepare, but not manage, a Windows QEMU command on x86-64 hosts; see the
[quick start](https://nomadiidamon.github.io/Custos/quickstart.html).

### macOS host

The Windows VM lifecycle backend is not implemented on macOS hosts. Python
can prepare, but not manage, a Windows QEMU command on x86-64 hosts; see the
[quick start](https://nomadiidamon.github.io/Custos/quickstart.html).

## Linux VM

End-to-end Linux guest support is not implemented or verified.

### Windows host

The Windows QEMU backend can prepare and start some headless Linux disks, but
guest boot and provisioning remain unverified.

### Linux host

The Linux-host lifecycle backend and Linux guest workflow are not implemented.

### macOS host

The macOS-host lifecycle backend and Linux guest workflow are not implemented.

## macOS VM

macOS guests are disabled pending Apple-hardware verification.

### Windows host

Not implemented.

### Linux host

Not implemented.

### macOS host

Not implemented.

## Documentation

| Document | Description |
| --- | --- |
| [Quick start](https://nomadiidamon.github.io/Custos/quickstart.html) | Installation and guest/host usage |
| [Semantics](https://nomadiidamon.github.io/Custos/semantics.html) | Shared behavior and current limitations |
| [Architecture](https://nomadiidamon.github.io/Custos/architecture.html) | Components and implementation boundaries |
| [Concepts](https://nomadiidamon.github.io/Custos/concepts.html) | Core VM concepts |
| [CLI](https://nomadiidamon.github.io/Custos/cli.html) | Commands and configuration |
| [Changelog](https://nomadiidamon.github.io/Custos/changelog.html) | Project history |
| [Code of Conduct](https://nomadiidamon.github.io/Custos/code_of_conduct.html) | Community expectations |
| [Contributing](https://nomadiidamon.github.io/Custos/contributing.html) | Development and contribution guidance |
| [Examples](https://nomadiidamon.github.io/Custos/custos_examples.html) | Runnable examples and source |
