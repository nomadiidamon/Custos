# Custos Implementation Phases

This document compares [Custos_Plan.md](Custos_Plan.md) with the repository
state and is the active implementation checklist.

## Status legend

- **Complete**: implemented and covered by the passing test suite.
- **Partial**: some implementation exists, but end-to-end behavior or verification
  is incomplete.
- **Blocked**: requires a prerequisite or an external environment decision.
- **Not started**: no implementation is present.

## Plan versus repository

The original plan remains structurally accurate: Custos is a Python-first,
QEMU-based VM and sandboxing project. The first implementation milestone has
progressed past the scaffold and core lifecycle code.

The verified baseline is:

- 89 Python tests pass.
- VM configuration and JSON persistence are implemented.
- The lifecycle state/event model and backend contract are implemented.
- A Windows-host QEMU backend persists VM definitions and observed process state
  across CLI invocations.
- Create, start, stop, inspect, list, and delete operations exist.
- A local Windows image library supports import, download, and checksum
  verification.
- Existing Windows disk images are converted into private per-VM QCOW2 disks.
- Hestia-based host dependency diagnostics exist.
- WHPX and TCG acceleration selections exist.
- UEFI code/variables and display/headless launch options exist.
- Windows lifecycle and command behavior have unit and mocked-QEMU tests.
- macOS guest launch is fail-closed and remains disabled.

The following parts of the plan are not complete:

- Running a Windows guest has not been verified to reach the Windows desktop or
  server shell.
- ISO media can be booted for interactive installation; a complete installation
  has not yet been verified.
- Unattended Windows setup is not implemented.
- Guest initialization/provisioning is not implemented.
- Guest readiness and desired-init-system completion are not reported.
- Persistent state behavior has not been proven with a real Windows guest.
- Real disk deletion and recreation behavior have not been proven beyond unit
  coverage.
- Linux and macOS host backends do not exist.
- Cross-platform host parity is not complete.
- Shared paths, ephemeral overlays, and real NAT/bridged security behavior need
  the later sandbox milestones.
- macOS hardware verification and guest support are not implemented.
- API and GUI implementation are not present.
- C++ implementation is not started.

## Phase 1: Foundation

**Status: Complete**

Implemented:

- Python package and repository structure.
- `VMConfig`, `VMState`, `Backend`, and lifecycle event types.
- VM manager orchestration and persisted JSON configuration.
- QEMU command preparation.
- Windows-host lifecycle backend and local file registry.
- Windows image library and private disk preparation.
- CLI help, create/start/stop/delete/inspect/list behavior.
- Hestia dependency reporting.
- Unit coverage for configuration, events, command construction, image handling,
  lifecycle transitions, and mocked process/QMP behavior.

Evidence:

- [python/src/Custos/config.py](python/src/Custos/config.py)
- [python/src/Custos/manager.py](python/src/Custos/manager.py)
- [python/src/Custos/backends/qemu/backend.py](python/src/Custos/backends/qemu/backend.py)
- [python/src/Custos/backends/qemu/windows.py](python/src/Custos/backends/qemu/windows.py)
- [python/src/Custos/cli.py](python/src/Custos/cli.py)

This phase satisfies the plan's core scaffold and single-backend foundations,
but it is not the Windows guest-completion milestone.

## Phase 2: Windows Server VM Completion

**Status: In progress / current priority**

Objective:

Finish Windows Server support on Windows hosts so a VM can be installed or
prepared from approved media, boot fully, run a requested initialization
configuration, remain usable across stop/start cycles, and be deleted without
leaving unintended disk state.

### Required outcomes

1. **Reliable Windows Server boot**
   - A test Server image reaches a usable guest OS, not merely a running QEMU
     process.
   - Legacy BIOS and explicitly provided UEFI code/variables are exercised.
   - WHPX and TCG startup paths are exercised on their supported systems.
   - Boot failures produce the guest log and a concise failure state.

2. **Installation and preparation**
   - Custos boots an ISO for manual installation onto a private disk, but this
     workflow still requires real-guest verification. A controlled unattended
     workflow or validated preinstalled-image workflow remains necessary.
   - Preparation must not embed secrets in reusable seed/configuration media.
   - Installation and provisioning inputs are explicit and auditable.

3. **Desired initialization systems**
   - Define a guest-init contract before implementing automation.
   - The first supported workflow should be Windows-native and idempotent.
   - Implementation must report setup start, completion, and failure rather than
     inferring success from process state.
   - Repeat starts must not rerun setup destructively or duplicate changes.

4. **Persistence**
   - Stop/start must preserve the guest disk and guest state.
   - UEFI variables, where used, remain private to each VM.
   - Shared/private disk ownership and cleanup rules remain explicit.
   - Crash recovery must not silently register or lose VM state.

5. **Deletion**
   - Stopped VM deletion removes the definition and runtime files.
   - `--delete-disk` removes only the selected private disk and refuses to remove
     disks owned by another VM.
   - Config-supplied disks follow the documented deletion policy.
   - Firmware and image-library files are never deleted accidentally.

### Next step

**Add a real Windows Server boot/readiness test first.**

Interactive ISO boot support has been added to prepare a private Server disk,
but installation and guest readiness remain unverified. The next
implementation step is to establish the smallest verified Server
workflow using an approved, already-installed disk image supplied by the
operator:

1. Add a Windows-only integration test fixture that starts a real Server disk,
   waits for a guest-defined readiness signal, and verifies the disk survives
   a stop/start cycle.
2. Add a guest readiness API/contract and a timeout/error result so
   `running` means QEMU is running, while an additional state or report indicates
   guest usability.
3. Exercise persistence and deletion with the same test VM.
4. Only after this boot path is verified, add unattended ISO installation and
   first-run initialization.

This order prevents Custos from treating a launchable QEMU process as proof
that Windows Server is installed or usable.

### Exit criteria

Move to Windows Desktop only when all of the following are demonstrated:

- a real Server disk fully boots and reaches a readiness signal;
- the desired initialization workflow completes successfully and idempotently;
- stop/start preserves guest state;
- delete preserves or removes disks according to the explicit delete policy;
- failures are observable in logs and VM status;
- Windows-only tests cover lifecycle, persistence, and deletion behavior;
- host/native acceleration and software-emulation paths are documented against
  the environment where they were verified.

## Phase 3: Windows Desktop VM Completion

**Status: Not started / waiting for Phase 2**

Reuse the verified Server boot, readiness, initialization, persistence, and
deletion mechanisms with Windows 11 Enterprise/Desktop-specific configuration.
Add Desktop-only verification for display behavior and UEFI/TPM requirements
that differ from Server. Do not begin this phase until the Server exit criteria
are complete.

Required outcomes:

- full Desktop boot and guest readiness verification;
- Desktop initialization workflow;
- stop/start persistence;
- private disk ownership and deletion;
- Desktop display/headless behavior;
- documented TPM/Secure Boot support only if implemented and verified.

## Phase 4: Linux Host and Guest Support

**Status: Not started / waiting for Windows Server and Desktop**

After Windows Server and Desktop are complete, implement Linux support in this
order:

1. Linux host lifecycle backend and KVM readiness.
2. Linux guest boot/readiness verification.
3. cloud-init or an equivalent explicit guest initialization workflow.
4. persistent disk stop/start behavior.
5. private disk deletion and disk ownership rules.
6. Linux host parity tests with the Windows contracts.

Cross-platform work must preserve the same VM configuration and lifecycle
semantics. Linux-specific differences should be documented rather than silently
embedded in callers.

## Phase 5: Reassessment

**Status: Deferred**

After Linux support is complete, reassess the next implementation target using
measured evidence from the three host/guest paths. Candidates from the original
plan include:

- macOS host/guest support and the mandatory Apple-hardware check;
- API and GUI implementation;
- C++ implementation;
- shared paths and persistent agent state;
- ephemeral disk overlays;
- lightweight/microVM sandboxes;
- snapshots and snapshot rollback;
- CI guest test-suite execution.

No reassessment item becomes active until the Windows Server, Windows Desktop,
and Linux phases have working end-to-end acceptance evidence.

## Original marker status

| Marker | Status |
| --- | --- |
| M0 Scaffold | Complete |
| M1 Config and contract | Complete for the Python implementation; macOS host verification is missing |
| M2 QEMU backend, one platform | Partial: Windows lifecycle works, guest boot completion is unverified |
| M3 Cross-platform parity | Not started |
| M4 CI pilot | Not started |
| M4a Full-OS sandbox pilot | Not started |
| M5 API/GUI scaffolding | Not started |
| M6 C++ kickoff | Not started |
| M7 Lightweight snippet/file sandbox | Not started |
| M8 Lightweight application sandbox | Not started |

## Guardrails for all implementation phases

- Do not present QEMU process state as guest boot or initialization success.
- Do not add host or guest secrets to reusable disk/configuration artifacts.
- Keep VM lifecycle logic in `VMManager`/`Backend`; keep the CLI as a
  presentation layer.
- Preserve `VMConfig` portability; backend capabilities must reject unsupported
  options explicitly.
- macOS guests remain disabled until the Apple-hardware verification rule is
  implemented and tested.
- The unverified QEMU monitor is not a security boundary.
