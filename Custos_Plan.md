# Project Kickoff: Custos — Cross-Platform VM Automation & Security Suite

## 0. What this document is

A starting plan for a new repository, **Custos**, providing programmatic (API),
command-line (CLI), and embeddable (GUI-ready) control over virtual machines across
Linux, macOS, and Windows — beginning with the Python implementation (package name
**`custos-security`**), with C++ to follow using the same concepts and semantics (not
a Python-wraps-C++ binding).

**Naming note and future scope:** the name Custos is deliberately borrowed from
Domus-AI's own `Custos` subsystem (security, permissions, and MCP boundary —
https://nomadiidamon.github.io/Domus-AI/namespaceCustos.html). That is not a
coincidence: this repo is intended to **eventually absorb Domus-AI's `Custos`
subsystem** into itself, becoming the shared security/permissions/sandboxing layer
that both VM management and Domus-AI's agent permission boundary are built on,
rather than those two concerns living in two separate codebases long-term. This is a
deliberate, named **future goal**, not part of this milestone — see Section 12 for
what that means concretely and what it does not mean yet.

This doc assumes the repo will be structured the way `Hestia` is structured:
sibling `python/` and `cpp/` trees, one shared `project.ini` for project-wide
metadata, docs split into shared (`docs/`) vs. per-language
(`docs/python/README.md`, `docs/cpp/README.md`), and independent CI jobs per
language. See Section 5 for the concrete layout.

---

## 1. Problem statement and immediate goal

**Long-term goal:** a reusable, cross-platform library/CLI/API for creating, running,
and managing virtual machines programmatically, embeddable into both headless
(server/CI) and GUI (desktop) contexts.

**Immediate/preliminary goal:** use this tool to spin up VMs that run a cross-platform
project's test suite on Linux, macOS, and Windows guests, for CI/CD purposes. This
means the first real success criterion is *not* "a generic VM API" — it's "I can
define a VM image/config once, boot it identically-enough on all three host
platforms, run a test suite inside it, and collect the result." Every early design
decision should be judged against that use case first, generality second.

## 2. Engine / backend decision (and why)

A key stated goal is **minimal functional/usability difference between host
platforms.** That constraint, more than any other, drives the engine choice.

**Decision: QEMU as the common execution core on all three platforms, with native
acceleration per OS where available, wrapped behind a `Backend` abstraction so other
engines can be added later without touching the CLI/API.**

Why not the alternatives:
- **libvirt (Linux) + Hyper-V (Windows) + Virtualization.framework (macOS):** this is
  the conventional "native hypervisor per OS" approach, and it's a reasonable
  long-term option — but these three backends have real, divergent feature sets
  (snapshotting, networking modes, disk formats, headless operation) and would
  produce exactly the kind of per-platform behavioral drift you said you want to
  avoid.
- **VirtualBox:** genuinely cross-platform and simpler to script than raw QEMU, but
  it's a heavier dependency, Oracle-governed (open-core, not fully community-driven),
  slower-moving, and has historically had weaker CI/headless/driver story on some
  Linux kernels. Kept as a *possible second backend* later, not the first.
- **Writing a VMM from scratch:** out of scope — enormous effort for no benefit here.
- **Firecracker / microVMs:** excellent for the eventual lightweight-VM goal, but
  Linux-only (relies on KVM directly) and not a fit for a Mac/Windows CI runner. This
  becomes a second backend later, not the first.

**QEMU** is free and open source (GPLv2), runs unmodified on Linux/macOS/Windows,
supports the same disk image formats (notably `qcow2`) and the same machine/CLI
semantics everywhere, and can use hardware acceleration on each host without changing
the VM definition:
- Linux: KVM
- macOS: HVF (Hypervisor.framework)
- Windows: WHPX (Windows Hypervisor Platform) or HAXM as fallback

This gives you one real engine, one config format, and one set of semantics across
all three hosts — the acceleration backend changes, but the VM's observable behavior
should not.

**Architecture consequence:** the core library never talks to QEMU's CLI flags
directly from business logic. There is a `Backend` protocol/interface; `QEMUBackend`
is the only implementation for now; `VMManager` and everything above it only ever
talks to `Backend`. This is what makes a later libvirt backend, Firecracker backend,
or VirtualBox backend additive instead of a rewrite.

## 2a. macOS guest restriction — mandatory host check

Apple's macOS EULA permits running macOS as a guest VM only when the physical host
is Apple-branded hardware. This is a license restriction, not a technical one — QEMU
is fully capable of booting a macOS guest on non-Apple hardware, which is exactly why
this cannot be left as an assumption and must be an enforced check in code.

**Rule:** before `QEMUBackend` (or any future backend) creates or starts a VM whose
`VMConfig.guest_os` is `macOS`, the core must verify the *host* is genuine Apple
hardware, and refuse with a clear error if it is not. This check happens in
`manager.py`/`backends/base.py` — i.e., in shared logic above any single backend —
so every current and future backend inherits the restriction automatically rather
than needing to reimplement it.

**Enforcement mechanism:** use **Hestia**
(https://nomadiidamon.github.io/Hestia/index.html), the hardware-discovery package
referenced in Section 0, as the host-hardware check. Hestia already does
platform/hardware detection (see its `hardware/platform.py` in the Python package
layout) as a reusable, already-built dependency, rather than reimplementing
Apple-hardware sniffing from scratch. Concretely:
- Add Hestia as a Python dependency (this is a deliberate, justified exception to
  the "as few dependencies as possible" preference in Section 7 — it replaces
  hand-rolled, easy-to-get-wrong platform/vendor detection with an existing,
  purpose-built tool).
- At the point of create/start for a `macOS` guest config, call into Hestia's
  hardware/platform detection to confirm the host is Apple hardware (e.g. Apple
  silicon or genuine Mac vendor/model identifiers, not just "the OS reports
  Darwin," since the check must detect *hardware*, not just host OS — someone could
  in principle be checking this from a non-macOS host OS, or the detection should
  not be fooled by OS-level spoofing).
- If Hestia reports anything other than confirmed Apple hardware, the backend must
  refuse the operation outright (raise a typed error, e.g. `UnsupportedGuestHostError`
  or similar — not a warning, not a prompt to override) and the CLI/API/GUI layers
  must surface that refusal clearly rather than swallowing it.
- This check is part of the **shared cross-language semantics** (Section 4 /
  `docs/Semantics.md`): the C++ implementation must enforce the identical rule,
  using Hestia's C++ implementation once it exists, or an equivalent hardware check
  if Hestia's C++ side isn't ready when C++ work begins.
- No override flag for this check in this milestone. If a legitimate future need
  for an override emerges (e.g. a verified Apple-hardware CI fleet with unusual
  detection results), that is a deliberate, separately-reviewed decision — not a
  default escape hatch baked in now.

This check should be written and tested *before* any macOS-guest support is added
to the QEMU backend at all — i.e., the refusal path should exist even while macOS
guest support itself is still unimplemented, so there is never a window where
macOS-guest creation works without the host check in front of it.

## 3. VM type scope and use cases

Two named use cases now sit alongside the original CI/test-suite goal, each pulling
toward a different point on the full-VM/microVM spectrum. Scoping them now — even
though only one backend is built in this milestone — is what keeps `VMConfig` and
`Backend` from needing disruptive rework later.

| Use case | VM weight | Why |
|---|---|---|
| CI / cross-platform test-suite execution (Section 1) | Full OS | Needs a real installed toolchain, real filesystem, realistic guest behavior. |
| Full-OS sandboxing (isolated dev environment, **local AI agent execution**) | Full OS | The agent/dev-environment needs a real, generally-capable OS to act inside — same weight class as CI, different intent (isolation/containment rather than test execution). |
| Lightweight sandboxing — testing small code snippets, opening unfamiliar files | Lightweight / microVM | Needs to be fast and disposable above all; a full OS boot per file-open or per snippet-run is the wrong cost profile. |
| Lightweight sandboxing — running an unfamiliar/untrusted **application** | Lightweight, but with more capability than the above | Still wants fast, disposable isolation, but an application (vs. a snippet or a file viewer) is more likely to need a GUI surface, persistent-enough state for one session, and broader syscall/device access — see the note below. |

- **Now:** full traditional VMs — persistent disk image, boots a real guest OS
  (Linux/macOS*/Windows guest). Serves both the CI test-suite goal (Section 1) and
  full-OS sandboxing, including **local AI agent usage** (an agent that needs a real,
  disposable, or snapshot-revertible OS environment to act in). (*macOS-as-a-guest
  has real licensing/legal restrictions outside Apple hardware — flag this explicitly
  before building macOS-guest support; Linux and Windows guests have no such
  restriction. See Section 2a for the enforcement mechanism, which applies equally
  to agent-driven and CI usage of a macOS guest.)
- **Later:** lightweight/microVM backend (Firecracker-style) for fast-boot,
  throwaway, single-purpose VMs — added as a second `Backend` implementation once the
  interface has been proven out by QEMU. This backend now has two sub-goals rather
  than one:
  1. **Snippet/file sandboxing** — the primary, narrower target: run a small piece
     of untrusted code, or open an unfamiliar/untrusted file in an isolated viewer,
     and tear the VM down immediately after. Optimized for minimum boot latency and
     footprint; a minimal guest (small kernel + just enough userspace) is
     appropriate here, matching Firecracker's native design point.
  2. **Unfamiliar-application sandboxing** — a secondary but explicitly in-scope
     goal: run an entire unfamiliar/untrusted *application* (not just a snippet) in
     the same lightweight tier. This asks more of the lightweight backend than (1)
     does — potentially a GUI surface for the guest, a broader base image/userspace
     than a bare minimal kernel, and session-length (not single-call) persistence —
     but it still belongs in the lightweight tier rather than the full-OS tier,
     because the point is still fast, disposable, per-use isolation rather than a
     durable environment. This sub-goal should be treated as the stress-test of how
     far the lightweight backend can reasonably stretch before a use case actually
     belongs in the full-OS tier instead; if a given "unfamiliar application" turns
     out to need full-OS-level capability, that's a signal to route it to the
     full-OS sandboxing path above instead of forcing the lightweight backend to
     cover it.

## 3a. Persistent agent state: import, shared paths, and safety

This section covers the full-OS agent use case from Section 3 in concrete detail:
how a local AI agent's persistent memory gets into the VM, and what that implies for
safety and development, given the agreed default that **fresh/ephemeral state is the
safer baseline** and persistence is an explicit opt-in per VM.

**Agent system in view:** Domus-AI (https://nomadiidamon.github.io/Domus-AI/), whose
`Janus` subsystem owns configuration, paths, and install/lifecycle management
(including first-run initialization of the agent directory if absent), and whose
`Mentis` subsystem owns runtime context and durable memory. Custos's job is to get
Janus's directory into the guest safely — not to understand, parse, or validate
what's inside it.

### Import mechanism: mount the directory, not the files

Rather than importing individual memory files, Custos mounts **the entire Domus-AI
agent directory** that `Janus` manages, via the `shared_paths` field (Section 6),
read-write, into the guest at the path Janus expects there. Reasons this is the
right level of abstraction rather than file-level import:
- Janus already owns the logic for "create this directory structure if it's
  missing" — re-implementing that in Custos as a file-copy step duplicates logic
  that will drift out of sync with Domus-AI's own init process over time.
- Memory file *format* is Domus-AI's concern (`Mentis`), not Custos's. Mounting the
  directory whole means Custos never needs to know or care what's inside it, which
  is also what keeps Custos's job narrowly scoped to transport/isolation rather than
  agent-memory semantics.
- First-run and subsequent-run become the same mount operation from Custos's point
  of view: if the directory doesn't exist yet, the guest-side Janus init creates it
  on the mounted path exactly as it would on bare metal; if it exists, the agent's
  prior state is simply there already.

### Shared paths and accessible directories/files — general rule, not just agent-specific

The agent-directory case is the motivating example for a rule that applies to
`shared_paths` generally, across every use case in Section 3, not only agent use:

- **Default to the narrowest possible share.** One file for "open this unfamiliar
  file." One directory for "give this agent its memory." Never a whole home
  directory or whole filesystem as a convenience default.
- **Read-only unless write is specifically required by the use case.** Opening an
  unfamiliar file: read-only by default. Agent memory: read-write by necessity,
  since the agent must be able to write new memory — but that's the *only* path
  that should be writable, not a side effect of a broader share.
- **Every mounted path should be named/declared, never inferred.** `shared_paths`
  entries should be an explicit list the caller (CLI flag, API request, or GUI
  action) states plainly, so what's exposed to a given VM is always auditable from
  its `VMConfig` alone, without needing to inspect how the VM was actually launched.
- **Host-to-guest path translation must be exact and tested**, especially across
  guest OSes: Janus's expected agent-directory path inside a Linux guest differs
  from inside a Windows guest, independent of what host OS Custos itself is running
  on. This is a concrete, testable instance of the repo's cross-platform-parity goal
  (Section 1/Section 9.5), not just an abstract concern.

### Safety considerations for persistent state

- **Persistence is what lets a bad session outlive its own session.** With
  `disk_mode: ephemeral_overlay`, anything that goes wrong — corrupted output,
  unwanted side effects, a compromised run — is discarded at teardown.
  `disk_mode: persistent` (required for agent memory to accumulate at all) means
  that protection is gone by design for that one mounted path; the blast radius of
  "something went wrong" is now bounded only by the scope of `shared_paths`, which
  is exactly why the scoping rule above is load-bearing, not a nice-to-have.
- **The mounted directory is a privilege boundary.** Domus-AI's `Custos` subsystem
  (the one this repo's name and future scope are drawn from — Section 12) exists
  specifically to separate permission policy from execution. This repo's VM layer
  should treat the mounted agent directory as that subsystem's jurisdiction: enforce
  *that only this path* is writable, but do not attempt to interpret, filter, or
  "sanitize" what Domus-AI writes there — that's a layering violation the same way
  it would be wrong for a disk driver to parse the filesystem it's serving.
- **Snapshot-before-session as a safety net.** Because the state now persists and
  accumulates, the ability to snapshot the agent directory (or the whole VM state)
  immediately before a session and roll back if something clearly went wrong is a
  real safety mechanism here, not just a development convenience — worth treating as
  a near-term feature request once persistent agent VMs exist at all, even though
  general VM snapshotting (Section 8) is out of scope for the initial milestone.
- **No silent broadening of scope over time.** It should not become easy, via
  convenience flags or defaults, for a "mount the agent directory" request to
  quietly become "mount the user's home directory" because that was simpler to
  implement. This should be treated as a design smell to watch for in review, not
  just a one-time decision.

### Development considerations for persistent state

- **Two code paths, not one:** "agent directory exists, mount as-is" and "agent
  directory absent, let guest-side init create it" are different behaviors and
  should both be explicitly tested, not just the common case.
- **No format/version coupling.** Custos must not attempt to validate, migrate, or
  understand Domus-AI's memory file format or version. If Domus-AI changes that
  format between releases, that is entirely Domus-AI's/Janus's concern; Custos's
  contract is "the directory is mounted intact," full stop. This boundary should be
  written into `docs/Semantics.md` explicitly so it isn't assumed differently later.
- **Testing a persistent-state VM is more expensive than an ephemeral one.** Beyond
  the ephemeral-teardown tests already planned for M1/M2, a persistent-agent test
  needs to confirm (a) state actually survives a stop/start cycle, and (b) a
  negative test — the guest genuinely cannot read or write outside the mounted
  path(s) — which is a materially different test shape than what's currently
  scoped and should be accounted for when M4a (Section 10) is actually built.

## 4. Language split: Python first, C++ second, no binding

- Python is built **first**, standalone — not a prototype to be discarded, a real
  implementation on its own merits. It is the more abstract/flexible language, so
  concepts, state models, and CLI semantics get hardened there before C++ work
  starts.
- C++ is a **separate, parallel implementation** of the same concepts, built after
  Python's core is stable — not a binding, not Python-calls-C++. If, during C++
  development, it turns out some piece is genuinely impractical to keep standalone,
  it is acceptable for the **Python side** to shell out to or embed the C++ tool —
  never the reverse, and never as the default plan.
- Both implementations must agree on: VM lifecycle states, configuration schema
  concepts, CLI command names/verbs/flags, and exit-code/error semantics. This
  "shared semantics" contract should itself be written down (see `docs/Semantics.md`
  below) so the C++ implementation has a spec to build against instead of needing to
  reverse-engineer the Python code.

## 5. Repository layout

Modeled directly on the Hestia repo structure:

```
.
+-- cpp/                          # placeholder until Python core is solid
|   +-- premake5.lua
|   +-- include/
|   +-- src/
|   +-- scripts/
|   +-- tool/
|
+-- python/
|   +-- pyproject.toml            # packaging + `custos` console-script entry point;
|   |                              # distribution name `custos-security`
|   +-- setup.py                  # reads shared metadata from ../project.ini
|   +-- src/Custos/               # package source — matches Hestia's `src/Hestia/` convention
|   |   +-- __init__.py           # stable public facade
|   |   +-- cli.py                # `custos` console-script command layer (THIN)
|   |   +-- types.py              # shared enums: VMState, BackendKind, GuestOS, etc.
|   |   +-- config.py             # VM config schema (load/validate/serialize)
|   |   +-- events.py             # Custos event vocabulary on Mercurius
|   |   +-- manager.py            # VMManager: orchestration, no backend-specific code
|   |   +-- backends/
|   |   |   +-- base.py           # Backend protocol/ABC — the one contract everything targets
|   |   |   +-- qemu/
|   |   |       +-- backend.py
|   |   |       +-- accel.py      # KVM/HVF/WHPX selection per host OS
|   |   |       +-- image.py      # qcow2 / disk image handling
|   |   +-- api/                  # scaffolded only in this milestone
|   |   |   +-- server.py         # headless API endpoint entrypoint (e.g. FastAPI app)
|   |   |   +-- schemas.py        # request/response models, reuse types.py/config.py
|   |   +-- gui_bridge/           # scaffolded only in this milestone
|   |       +-- contracts.py      # the interface a desktop GUI would call into
|   +-- tests/                    # pytest; mirrors Hestia's "run every example" pattern
|   +-- scripts/                  # dev script wrappers (.sh/.bat) for clean/run_tests
|   +-- tools/                    # dev tools (clean.py, run_tests.py), per-subpackage
|
+-- examples/
|   +-- cpp/                      # placeholder
|   +-- python/                   # runnable, test-covered examples
|
+-- docs/
|   +-- Architecture.md           # this repo's version of Hestia's Architecture.md
|   +-- Concepts.md               # VM, Backend, Manager, Config — domain vocabulary
|   +-- Semantics.md              # cross-language behavioral contract (critical doc)
|   +-- python/README.md
|   +-- cpp/README.md
|
+-- .github/workflows/
|   +-- build.yml                 # independent cpp/ and python/ jobs
|   +-- documentation.yml
|
+-- project.ini                   # shared metadata: version, contributors, min versions
+-- README.md
+-- LICENSE
```

Key structural rules carried over from Hestia, stated explicitly so they don't erode
over time:
1. Each language's native tooling is the source of truth for its own tree (premake5
   knows nothing about Python; pyproject.toml knows nothing about premake5).
2. `project.ini` is the **only** place version/author/license/min-language-version
   facts live. Both languages' build systems read from it; neither hand-maintains a
   duplicate.
3. `cli.py` (and its future C++ equivalent) is a **thin presentation layer only** —
   argument parsing and output formatting. All real logic lives in `manager.py` /
   `backends/` / `config.py`, callable identically from the API layer, the GUI
   bridge, or tests, without going through the CLI.
4. `api/` and `gui_bridge/` are **headless and GUI endpoints respectively** — two
   distinct entrypoints into the same `VMManager`, matching your requirement that
   "headless and GUI should be two separate endpoints." Neither should contain VM
   logic of its own.

## 6. Core concepts (for `docs/Concepts.md`)

- **VM** — a single managed virtual machine instance: identity, config, current
  state, backend reference.
- **VMConfig** — declarative description of a VM (guest OS type, CPU/RAM, disk
  image/path, network mode, boot source). Backend-agnostic; a `QEMUBackend`
  translates it into QEMU flags, a future backend translates it into its own terms.
  Per Section 3, the schema should **reserve** (even if unused/defaulted until a
  backend needs them) isolation-oriented fields driven by the sandboxing use cases:
  - `disk_mode`: `persistent` (CI, full-OS sandboxing/agent use) vs.
    `ephemeral_overlay` (lightweight sandboxing — base image stays read-only, all
    writes discarded on teardown).
  - `network_mode`: `none` / `nat` / `bridged` — untrusted snippets and files
    default toward `none`; an unfamiliar application being sandboxed may need `nat`
    but not `bridged`.
  - `shared_paths`: explicit, scoped list of host paths exposed into the guest
    (e.g. just the one file being opened), rather than a broad/implicit share —
    this is the field that actually makes "open this unfamiliar file" safe.
  - `lifetime_hint`: `durable` (CI VM you start/stop repeatedly, agent environment
    you keep around) vs. `single_use` (destroy-after-run) — informs which backend
    tier (full-OS vs. lightweight) a request is really asking for, and lets the
    `VMManager` auto-teardown single-use VMs without relying on the caller to
    remember to delete them.
  - `guest_surface`: `headless` vs. `display` — most lightweight snippet/file
    sandboxing is headless; unfamiliar-application sandboxing (Section 3) may need
    `display`, which is itself a signal that a given request is pushing toward the
    upper edge of what the lightweight backend should take on.
  These fields are **config surface, not new backend behavior**, in this milestone —
  `QEMUBackend` can honor the ones that map cleanly onto QEMU flags now (disk mode,
  network mode, shared paths) and the rest simply sit unused until the lightweight
  backend exists.
- **VMState** — lifecycle enum: `DEFINED -> CREATING -> STOPPED <-> RUNNING ->
  DELETING -> DELETED` (plus `ERROR`). This state machine is part of the
  cross-language contract — Python and C++ must agree on these states and their
  legal transitions.
- **Backend** — the interface that actually talks to a hypervisor/engine
  (create/start/stop/delete/list/inspect). `QEMUBackend` is the only implementation
  now.
- **VMManager** — orchestrates one or more VMs through a `Backend`; owns no
  engine-specific knowledge itself; this is what CLI, API, and GUI bridge all call.
  Lifecycle events use `VMState` and carry the VM ID, operation, previous state,
  and optional details. Auctor logging uses `Custos.VM.<VMName/InstanceID>`
  categories. The manager delegates to an injected backend. The Windows QEMU
  backend now persists definitions and enforces basic lifecycle transitions.
- **Registry/store** — where VM definitions and state persist between CLI
  invocations (a local file/dir store is enough for this milestone; no database
  dependency).

### Guest initialization assessment

A list of tools can be supplied in a versioned manifest or constructed through
an API, but QEMU starting an existing disk does not install anything inside the
guest. The manifest needs guest-specific package identifiers, versions and
installation sources, plus explicit network and privilege requirements. It
should be treated as trusted input, not as a sandbox policy.

For Linux, a cloud-init-enabled image can consume generated first-boot user-data
via a seed disk; the guest must already contain cloud-init and an appropriate
package manager. For Windows, an image-preparation workflow using unattended
setup or a preinstalled guest agent/management service is needed; a Linux
cloud-init manifest is not portable to Windows. Prebuilt images are an
alternative when deterministic, offline startup matters.

Before implementing either path, define how the guest image is prepared, how
credentials and networking are supplied, how installation failures and
completion are reported, how repeat boots remain idempotent, and whether a tool
list can run on an already-initialized image. Avoid embedding secrets in a
reusable seed image or implicitly running arbitrary host-supplied commands.
None of these provisioning mechanisms is implemented yet.

The Windows-host CLI now has a local image library for user-obtained Microsoft
evaluation media and can convert existing installed disks for individual VMs.
It does not redistribute Windows, install a guest from an ISO, configure a TPM,
or verify that a Windows guest has reached a usable state.

## 7. Dependency philosophy

- Prefer the **standard library** over third-party packages wherever reasonable.
- Where a dependency is required, prefer actively-maintained **open source**
  projects with permissive-or-copyleft-but-compatible licenses over closed-source or
  single-vendor tools.
- Expected early dependencies (Python):
  - **Hestia** (https://nomadiidamon.github.io/Hestia/index.html) — host
    hardware/platform detection, used specifically to enforce the macOS-guest
    host-hardware restriction in Section 2a. This is a deliberate exception
    to "as few dependencies as possible": it replaces hand-rolled Apple-hardware
    detection with an existing, purpose-built, open tool, and the two projects
    already share an author/ecosystem and structural conventions.
  - **Mercurius** (`mercurius-events`) — queue-based cross-module event delivery;
    Custos defines its own VM lifecycle event language in `events.py`.
  - **Auctor** (`auctor-utils`) — Livy logging and categories, and Carmen/Scriptor
    file I/O and configuration parsing/serialization. VM configurations currently
    support JSON files.
  - `argparse` (stdlib) for the CLI, not a third-party CLI framework.
  - When the `api/` layer is actually built out (post-milestone), a minimal ASGI
    framework (e.g. FastAPI + uvicorn) is reasonable, but that decision can wait
    until the CLI/core is solid, per your own prioritization.
- QEMU itself is an **external system dependency**, not a Python package — it must
  be installed on the host (document install steps per OS), and Hestia-style
  "configured dependency checks" (Hestia has exactly this pattern already) are a
  natural fit for a later `doctor`-style command that verifies QEMU + acceleration
  are present and usable.
- **Domus-AI is explicitly NOT a dependency in this milestone.** Section 3a's
  agent-directory mount works against a path Domus-AI's `Janus` subsystem is known
  to use, but Custos does not import, call, or require Domus-AI's package at all —
  it only needs to know (or be told, via config) where that directory lives. See
  Section 12 for why this stays a one-directional, narrow relationship for now.

## 8. Milestone definition (this initiation)

Matches what you described: CLI first and solid, API/GUI scaffolded but not
functional yet.

**In scope now:**
1. Repo scaffold matching Section 5.
2. `project.ini` + Python packaging reading from it.
3. `types.py`, `config.py` (VM config schema), `backends/base.py` (the `Backend`
   contract).
4. `backends/qemu/` — a working QEMU backend sufficient to:
   - create a VM definition (disk image path/size, guest OS hint, CPU/RAM)
   - start it (launch QEMU process with correct acceleration flag for the host OS)
   - stop it (graceful shutdown attempt, then force)
   - delete it (remove definition + optionally disk)
   - list all known VMs and their state
   - refuse create/start for `guest_os = macOS` unless Hestia confirms Apple
     hardware (Section 2a) — implemented and tested even before any real macOS
     guest-boot support exists
5. `manager.py` wiring the above together, with a local file-based registry for VM
   state/definitions (no external DB).
6. `cli.py` exposing exactly: `create`, `start`, `stop`, `delete`, `list` (matches
   your stated minimum command set) via `argparse`, registered as the `custos`
   console script.
7. `api/` and `gui_bridge/` — **directory + module scaffolding only**: defined
   interfaces/schemas that mirror `VMManager`'s methods, with clear `NotImplemented`
   or stub bodies, so the shape exists before the behavior does.
8. `docs/Concepts.md` and `docs/Semantics.md` drafted now, even in skeleton form,
   because they are the artifact the future C++ implementation will build against.
9. Basic `pytest` suite covering config validation, state transitions, and the QEMU
   backend against a tiny throwaway VM image (or mocked subprocess calls where an
   actual guest boot is too slow/heavy for CI).

**Explicitly out of scope now:** C++ implementation, functional API server,
functional GUI, libvirt/Hyper-V/HVF-native backends, microVM/Firecracker backend
(and both of its sandboxing sub-goals from Section 3), macOS-guest support,
snapshotting, live migration, networking beyond basic NAT/user networking,
agent-specific tooling beyond "the full-OS backend works for agent use the same way
it works for CI use." The isolation-oriented `VMConfig` fields above are added as
schema now, but only exercised as far as `QEMUBackend`/full-OS use requires.

## 9. End goals (for the top-level README's vision section)

1. One conceptual VM model, two independent language implementations (Python, C++),
   kept in semantic lockstep via `docs/Semantics.md`.
2. One CLI surface per language (`custos` in Python; C++ equivalent later), both
   thin wrappers over the same core concepts.
3. A programmatic API (headless) and a GUI bridge (desktop-embeddable), as two
   separate, equally-first-class entrypoints into the same manager/backend core —
   neither is "the real one."
4. Near-zero required third-party dependencies; QEMU as the one external system
   dependency; genuinely open-source components preferred throughout.
5. Functional parity across Linux/macOS/Windows hosts as a hard design constraint,
   achieved by standardizing on QEMU + per-OS acceleration rather than per-OS native
   hypervisors.
6. Practical near-term payoff: define a test VM once, run a project's test suite on
   Linux/macOS/Windows guests from the same tool, usable in CI/CD.
7. A second practical full-OS payoff, same backend: isolated, disposable or
   revertible environments for **full-OS sandboxing**, including giving a local AI
   agent a real OS to act in without risking the host.
8. A third payoff, lightweight backend: fast, disposable sandboxes for running
   unfamiliar small code and opening unfamiliar files safely, with a stretch goal of
   covering unfamiliar whole applications in the same tier (Section 3).
9. Long-term extensibility: additional `Backend` implementations (libvirt,
   Firecracker/microVM, possibly VirtualBox) addable without touching CLI, API, or
   GUI bridge code — the lightweight backend's priority is now reinforced by two
   independent motivations (the original "eventually" lightweight goal, and the
   sandboxing use cases), rather than one.
10. A named, distant end goal (Section 12): Custos becomes the shared
    security/permissions/sandboxing layer absorbed from Domus-AI's own `Custos`
    subsystem — not attempted in this milestone, but the reason for the repo's name
    and part of why isolation logic (Sections 2a, 3a) is being kept in clearly
    bounded modules from the start.

## 10. Marker objectives / checkpoints

- [ ] **M0 — Scaffold:** repo structure exists matching Section 5; `project.ini`
      populated; `custos-security` installs with `pip install -e .`; `custos --help`
      runs and shows the five core commands (even as stubs).
- [ ] **M1 — Config & contract:** `VMConfig` (including the isolation-oriented
      fields in Section 6: `disk_mode`, `network_mode`, `shared_paths`,
      `lifetime_hint`, `guest_surface`), `VMState`, and `Backend` protocol defined
      and unit-tested; `docs/Concepts.md` and `docs/Semantics.md` drafted;
      macOS-guest host-hardware refusal (Section 2a) implemented and tested against
      Hestia's detection, independent of whether macOS guest support itself exists
      yet.
- [ ] **M2 — QEMU backend, single platform:** full create/start/stop/delete/list
      working end-to-end against real QEMU on your primary development OS.
- [ ] **M3 — Cross-platform parity:** same CLI commands, same `VMConfig` shape,
      verified working on all three host OSes (acceleration backend auto-selected:
      KVM/HVF/WHPX), with any unavoidable per-OS differences explicitly documented
      in `Semantics.md` rather than left implicit.
- [ ] **M4 — CI pilot:** a real cross-platform project's test suite executed inside
      a VM created by this tool, on all three hosts, in an actual CI pipeline —
      this is the "it actually solved the problem" milestone for the CI use case.
- [ ] **M4a — Full-OS sandboxing pilot:** the same full-OS `QEMUBackend`, using the
      `disk_mode`/`network_mode`/`shared_paths` fields from Section 6, used to run
      one isolated dev-environment or local-AI-agent session end to end — validates
      that "CI VM" and "sandboxed agent VM" really are the same backend wearing
      different config, not two backends in disguise.
- [ ] **M5 — API/GUI scaffolding solidified:** `api/` and `gui_bridge/` interfaces
      finalized (still not necessarily functional) once CLI/core behavior is proven
      stable enough that those two layers won't need to change underneath them.
- [ ] **M6 — C++ kickoff:** begin the C++ implementation against the now-stable
      `docs/Semantics.md` contract, in `cpp/`, as its own standalone implementation.
- [ ] **M7 — Lightweight backend, snippet/file sandboxing:** second `Backend`
      implementation (Firecracker or equivalent microVM engine) covering the
      narrower sandboxing sub-goal from Section 3: run an untrusted snippet or open
      an unfamiliar file, torn down immediately after, optimized for boot latency.
- [ ] **M8 — Lightweight backend, unfamiliar-application stretch goal:** extend the
      lightweight backend to cover running an entire unfamiliar/untrusted
      application (Section 3's second sub-goal), explicitly treated as a stretch
      test of the lightweight tier's upper bound rather than a guaranteed outcome —
      any use case that turns out to need full-OS capability routes to the
      full-OS/sandboxing path (M4a) instead.

## 11. Open questions to settle during scaffolding (not blocking M0)

- Repo name (**Custos**) and Python distribution name (**`custos-security`**) are
  now settled per your decision; the importable package itself is `Custos` (matching
  Hestia's `src/Hestia/` convention — distribution name and import name differing is
  normal and already the pattern Hestia uses, where the distribution is
  `hestia-system` and the package is `Hestia`).
- Where VM disk images and definitions live on disk by default per OS (XDG dirs on
  Linux, `~/Library/Application Support` on macOS, `%LOCALAPPDATA%` on Windows), and
  whether that path is configurable from day one.
- C++ standard (goes in `project.ini` per the Hestia pattern).
- **Planned Python minimum increase:** raise the current `>=3.10` requirement to
  a verified Python release that works with newer pytest. Python 3.10.0 fails
  with pytest 9.2.0, so the development extra currently pins pytest 8.4.2.
  Determine the minimum compatible Python release, test the supported versions,
  update `project.ini`, CI, and setup documentation, then remove or relax the
  pytest pin so shared development environments can use newer pytest versions.
  The pin applies to the development extra, not normal runtime installs.
- License choice for the new repo.
- Whether guest OS images for the CI use case are built by this tool (e.g. driving
  an unattended installer) or supplied pre-built by the user for the first
  milestone — recommend **supplied pre-built** for M0–M3, with image-building
  tooling as a later milestone, to keep the initial scope achievable.

## 12. Future scope: absorbing Domus-AI's Custos subsystem

This is a **named long-term goal, explicitly not part of this milestone or the
milestones in Section 10.** Recorded now because it's the reason for the repo's name
and because it should shape a few decisions early (narrow, well-defined boundaries
in Sections 2a and 3a) even though the absorption itself happens much later.

**What "absorb" means:** Domus-AI's own `Custos` subsystem
(https://nomadiidamon.github.io/Domus-AI/namespaceCustos.html) — "security,
permissions, and MCP subsystem" / "permission and MCP client boundary" — moves out
of Domus-AI and into this repo, becoming the one shared security/permissions layer
that both (a) this repo's own VM sandboxing/isolation logic and (b) Domus-AI's agent
permission boundary are built on top of. Domus-AI would then depend on this repo for
that functionality, rather than owning its own copy of it.

**Why this is a good fit, not scope creep:** the isolation/scoping discipline this
plan already requires for VM sandboxing (Section 3a's shared-path scoping, the
"policy vs. execution" separation already named as a Domus-AI architectural
principle) is the same discipline a permissions/security subsystem needs. The two
problems — "what can this VM touch" and "what can this agent do" — are close enough
in kind that a shared implementation is reasonable, which is the justification for
the repo being named and structured around that eventual merge now rather than
bolting it on awkwardly later.

**What this does NOT mean for the current milestone:**
- No code from Domus-AI's `Custos` subsystem is imported, wrapped, or depended on in
  M0–M8 (Section 10). This repo does not take on Domus-AI as a dependency, and
  Domus-AI is not modified as part of this plan.
- Custos (this repo) does not attempt to reimplement or anticipate Domus-AI's
  `Custos` API surface speculatively. Building toward a merge that hasn't been
  scoped yet risks guessing wrong and having to unwind it.
- The relationship stays one-directional and narrow for now: Section 3a's integration
  point is Custos *mounting a directory Domus-AI manages* — nothing more. That's the
  full extent of Custos/Domus-AI coupling until the absorption itself is separately
  planned.

**What it DOES mean for current decisions:**
- Keep the VM-layer security/permission logic (host-hardware checks in Section 2a,
  path-scoping rules in Section 3a) in its own clearly-bounded module(s) rather than
  scattered through `manager.py`/`backends/`, so that a future "this is now the
  shared permissions layer" refactor has a natural seam to work from.
- `docs/Concepts.md` and `docs/Semantics.md` should note this future direction
  briefly, so a future contributor (including future-you) understands why the repo
  is named Custos despite currently "just" being a VM tool, and doesn't mistake the
  name for a documentation error.
- When the absorption is eventually scoped as real work, it deserves its own
  planning document and milestone sequence — this section is a placeholder/pointer
  for that future conversation, not a substitute for it.
