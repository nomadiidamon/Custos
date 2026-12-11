# Shared VM semantics

This is an initial contract; Python is the only implementation so far.

VM lifecycle states are `defined`, `creating`, `stopped`, `running`,
`deleting`, `deleted` and `error`. The Python manager delegates lifecycle
operations to a supplied backend and emits Mercurius events; it does not persist
definitions or enforce transitions. No concrete lifecycle backend exists yet.
An error event reports an operation failure, not a confirmed backend state.
The manager refuses macOS create/start until host hardware verification exists.

VM configurations specify the guest OS, positive CPU and memory quantities,
an existing-image path and explicit disk format, disk and network modes,
declared shared paths, lifetime and guest surface. Shared paths default to
read-only and are never inferred. A shared path is transport only: Custos
does not interpret or validate the contents of an agent directory.

The initial QEMU launch preparation supports persistent disks, no network or
user-mode NAT, durable VMs, and headless output. It does not mount shared
paths, create disks, boot or manage VMs. Unsupported settings are rejected,
not silently ignored. Hardware acceleration is selected by host OS but is not
probed; callers must verify its availability. Software emulation can be
selected explicitly.

macOS guest launch preparation is refused on every host. Before create or
start is implemented, a shared, fail-closed hardware check using Hestia must
be added for all backends; guest support itself is not yet implemented. The
current unconditional refusal does not establish that check.

QEMU isolation is not yet verified and this code must not be used to claim a
security sandbox.
