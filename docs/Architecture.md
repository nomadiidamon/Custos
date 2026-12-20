@page architecture Custos Architecture

## Status and boundaries

Custos is Python-first. Its current lifecycle backend manages QEMU on Windows
hosts; other host backends, the C++ implementation, API/GUI layers and
lightweight sandboxes remain planned.

```text
CLI / Python callers
        |
        v
VMManager -- lifecycle events --> Mercurius
    |       -- logs -----------> Auctor Livy
    v
Backend contract
    |
    v
Windows QEMU backend --> QEMU process / QMP monitor
    |                  --> VM disk and optional firmware / installation media
    v
VM registry and runtime metadata
```

`VMConfig` describes a VM independently of the backend. `VMManager` delegates
lifecycle operations to the backend and publishes events and logs. The backend
persists definitions, checks the QEMU process and enforces supported
configuration and transitions. The CLI presents these operations and manages
the image library; Hestia supplies diagnostics and installation progress.

Python callers supply `VMManager(backend, bus, livy)` with an initialized
Mercurius `EventBus` and Auctor `Livy`, and own their shutdown. Subscribe to
`Custos.events.VM_STATE_CHANGED` for asynchronous events containing `vm_id`,
`state`, `previous_state`, `operation` and `details`. VM log categories are
`Custos.VM.<vm_id>`. An `ERROR` event reports an operation failure, not the
backend's actual state. If event publication fails after a backend operation,
inspect the backend before retrying; the operation may already have completed.
Persistence and transition enforcement are delegated to the backend.

## Repository layout

- `python/` - Python package and tests.
- `cpp/` - future C++ implementation.
- `examples/` - usage examples.
- `docs/` - project documentation.
- `project.ini` - shared project metadata.

## Platform support

### Windows VM

The lifecycle backend runs on Windows hosts. Windows guest command preparation
also works on supported x86-64 Linux and macOS hosts, but those hosts have no
implemented lifecycle backend.

### Linux VM

The Windows backend can prepare and start some headless Linux disks; guest
boot, provisioning and end-to-end support are unverified. Linux and macOS
host lifecycle backends are not implemented.

### macOS VM

macOS guests are disabled pending Apple-hardware verification.

## Storage and lifecycle

The Custos state root contains the shared `images` library and the `vms`
registry. Image-based creation prepares a separate QCOW2 disk in `vms/disks`;
a JSON configuration instead references its supplied disk directly. Writable
UEFI variables are caller-managed and must not be shared. VM deletion preserves
the disk by default; `--delete-disk` also applies to config-supplied disks.
Consult the [CLI reference](https://nomadiidamon.github.io/Custos/cli.html)
before deleting any data.

The Windows backend records the QEMU process identity and uses a local QMP
connection for lifecycle control. `running` indicates a QEMU process, not a
booted or usable guest. An optional TCP readiness probe reports a separate
observation of an operator-configured endpoint. A successful connection alone
does not authenticate the guest or prove its usability; routing and guest
service setup are external to Custos. Real Windows Server guest readiness and
installation remain unverified.

## Security and portability

The QMP monitor is an unauthenticated loopback endpoint and the current backend
is not a verified security boundary. Do not rely on it for isolation on shared
hosts. Unsupported VM options are rejected, and macOS guests are disabled
pending host hardware verification. The
[semantics](https://nomadiidamon.github.io/Custos/semantics.html) describe the
shared contract and limitations.
