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

The Python package currently provides host readiness checks, initial VM
configuration and backend contracts, and QEMU launch-command preparation.
It does not yet create or run VMs. macOS guests are refused, and the planned
shared Apple-hardware check is not yet implemented. See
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
  "disk_format": "qcow2"
}
```

`VMManager(backend, bus, livy)` delegates operations to a `Backend`; callers
initialize and own the Mercurius `EventBus` and Auctor `Livy` and shut them down.
Subscribe to `Custos.events.VM_STATE_CHANGED` for events containing `vm_id`,
`state` and `previous_state` (`VMState` values), `operation`, and `details`.
Delivery is asynchronous. VM log categories are `Custos.VM.<vm_id>`. A failed
operation emits `ERROR`, which does not assert the backend's actual state.
If event publication fails after a backend operation, inspect the backend before
retrying: the operation may already have completed.
The manager does not persist VMs or enforce transitions, and is not a QEMU
implementation. macOS create/start remains disabled pending host verification.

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
