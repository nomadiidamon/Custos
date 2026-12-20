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
sandboxing are not part of that milestone.

The Python package provides host readiness checks, VM configuration, and a
Windows-host QEMU lifecycle backend. It can copy or convert existing Windows
disk images and boot installation ISOs for interactive setup, but does not automate
installation or provision guest tools. macOS guests are refused, and
the planned shared Apple-hardware check is not yet implemented. See
[VM semantics](https://nomadiidamon.github.io/Custos/semantics.html) for the supported configuration subset and
its limitations. This is not yet a verified security sandbox.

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
| [Python](https://nomadiidamon.github.io/Custos/python_readme.html) | Python package overview |

## External requirement

The planned VM backend uses QEMU, which must be installed separately on the
host system. QEMU installation and host acceleration requirements will depend
on the operating system.
