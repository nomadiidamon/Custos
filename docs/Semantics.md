@page semantics Custos Semantics

# Shared VM semantics

This is an initial contract; Python is the only implementation so far.

VM lifecycle states are `defined`, `creating`, `stopped`, `running`,
`deleting`, `deleted` and `error`. The Python manager delegates lifecycle
operations to a supplied backend and emits Mercurius events. The Windows QEMU
backend persists definitions and observes process state across CLI invocations.
It rejects starting a running VM, stopping a stopped VM, and deleting a running VM.
An error event reports an operation failure, not a confirmed backend state.
The manager refuses macOS create/start until host hardware verification exists.

VM configurations specify the guest OS, positive CPU and memory quantities,
an existing-image path and explicit disk format, disk and network modes,
declared shared paths, lifetime, guest surface, and a descriptive use case
(`general`, `ci_cd`, `sandbox`, or `ai_agent`). Use cases do not change VM
behavior or guarantee isolation. Shared paths default to
read-only and are never inferred. A shared path is transport only: Custos
does not interpret or validate the contents of an agent directory.

The initial QEMU launch preparation supports persistent disks, no network or
user-mode NAT, and durable VMs. Windows guests additionally support a display
and explicit UEFI firmware code and writable variables files. It does not mount shared
paths or create disks. On Windows, the backend starts and manages QEMU using
an existing image; other hosts do not yet have a lifecycle backend. Stop
requests ACPI shutdown, followed by forced termination on timeout. Unsupported
settings are rejected, not silently ignored. Hardware acceleration is selected by host OS but is not
probed; callers must verify its availability. Software emulation can be
selected explicitly.

The CLI can acquire or import user-provided Windows media into a local image
library. An HTTPS download can optionally be verified against an expected
SHA-256; without one, no checksum verification is performed. Custos does not
independently establish the checksum's authenticity. Creating a Windows VM
from an installed disk converts it into an independent QCOW2 disk. For an ISO,
Custos creates a blank private disk and attaches the ISO read-only for manual
Windows installation. Installation has not been verified end to end. Automated
installation and TPM setup are not implemented. An optional TCP readiness probe
reports endpoint reachability separately from QEMU state; it does not
authenticate the endpoint or prove guest usability.
Firmware variable files are caller-owned and must not be
shared between VMs.

macOS guest launch preparation is refused on every host. Before create or
start is implemented, a shared, fail-closed hardware check using Hestia must
be added for all backends; guest support itself is not yet implemented. The
current unconditional refusal does not establish that check.

The QEMU monitor uses unauthenticated loopback TCP, accessible to other local
processes. QEMU isolation is not yet verified and this code must not be used to
claim a security sandbox.
