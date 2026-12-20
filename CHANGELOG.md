@page changelog Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [SemVer](https://semver.org/).

## Unreleased

The repository has no release tags; these entries describe the history of the
project so far, not published releases.

### Added

- Repository scaffold, project metadata, licensing, contribution guidance,
  documentation and automation (2026-12-10).
- Pre-commit checks for merge conflicts, encoding, version consistency and tests
  (2026-12-10).
- Python package and QEMU host diagnostics (2026-12-10).
- VM configuration persistence, lifecycle contracts, QEMU command preparation,
  manager events and logging (2026-12-11).
- Windows-host QEMU process lifecycle, Windows image library, CLI, and Python
  examples (2026-12-11).
- Interactive Windows ISO installation support, boot-media validation, image
  library management and an implementation phases plan (2026-12-12).
- Explicit TCP guest-readiness reporting and an opt-in Windows Server
  acceptance test; real guest readiness remains unverified.
- Architecture documentation, a guest/host quick start with PowerShell and
  Command Prompt instructions, a Python README, and an examples guide.

### Changed

- Windows VM configuration accepts an optional TCP readiness endpoint.
  `wait-ready` reports readiness separately from the QEMU process state, and
  `inspect` displays the last readiness result.
- Streamlined the main README and added documentation-site links to both
  READMEs. Doxygen includes the documentation pages and displays runnable
  examples without parsing them as implementation source.
- The documentation workflow builds on pull requests, checks required inputs,
  ASCII encoding, pages, expected README links, examples and the PDF, and
  deploys successful non-PR builds to GitHub Pages.
- Image downloads accept an optional checksum; downloads without one are not
  verified against a checksum (2026-12-12).
- Examples use the shared default image library and accept a state directory for
  reuse (2026-12-15).
