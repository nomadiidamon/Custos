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
