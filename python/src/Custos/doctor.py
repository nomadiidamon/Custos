"""Host readiness checks for the QEMU engine backend, built on Hestia's doctor framework."""

from __future__ import annotations

import platform
import sys
from typing import Mapping

from Hestia.software.dependency import (
    DependencyRegistry,
    DependencyResult,
    SystemCommandDependency,
)
from Hestia.software.doctor import (
    Diagnostic,
    DiagnosticSeverity,
    Doctor,
    DoctorReport,
)

QEMU_IMG = "qemu-img"

# Host CPU architecture (lowercased platform.machine()) -> native system emulator.
_SYSTEM_BINARIES = {
    "x86_64": "qemu-system-x86_64",
    "amd64": "qemu-system-x86_64",
    "arm64": "qemu-system-aarch64",
    "aarch64": "qemu-system-aarch64",
}

_INSTALL_HINTS = {
    "win32": "Install QEMU from https://www.qemu.org/download/#windows and add it to PATH "
    "(e.g. `winget install SoftwareFreedomConservancy.QEMU`).",
    "darwin": "Install QEMU with Homebrew: `brew install qemu`.",
    "linux": "Install QEMU with your package manager "
    "(e.g. `sudo apt install qemu-system qemu-utils` or `sudo dnf install qemu-kvm qemu-img`).",
}


def native_system_binary(machine: str | None = None) -> str:
    """Return the QEMU system emulator matching the host architecture."""
    machine = (machine or platform.machine()).lower()
    try:
        return _SYSTEM_BINARIES[machine]
    except KeyError:
        raise RuntimeError(f"Unsupported host architecture for QEMU backend: {machine!r}") from None


def build_registry(machine: str | None = None) -> DependencyRegistry:
    """Register every external binary the QEMU backend needs."""
    registry = DependencyRegistry()
    for command in (native_system_binary(machine), QEMU_IMG):
        registry.register(SystemCommandDependency(command, version_args=("--version",)))
    return registry


def _recommend(dependencies: Mapping[str, DependencyResult]) -> list[Diagnostic]:
    hint = _INSTALL_HINTS.get(sys.platform, _INSTALL_HINTS["linux"])
    diagnostics = []
    for name, result in dependencies.items():
        if result.is_satisfied:
            continue
        severity = DiagnosticSeverity.ERROR if result.is_blocking else DiagnosticSeverity.WARNING
        diagnostics.append(
            Diagnostic(
                f"qemu_{result.status.value}",
                f"{name}: {result.message}",
                severity,
                dependency_name=name,
                recommendation=hint,
            )
        )
    return diagnostics


def run_doctor(machine: str | None = None) -> DoctorReport:
    """Check that the QEMU engine backend is usable on this host."""
    return Doctor(build_registry(machine)).run(diagnostics=_recommend)


def format_report(report: DoctorReport) -> str:
    lines = []
    for name, result in report.dependencies.items():
        mark = "ok" if result.is_satisfied else result.status.value
        version = f" {result.version}" if result.version else ""
        lines.append(f"[{mark}] {name}{version}")
    for diagnostic in report.diagnostics:
        lines.append(f"  {diagnostic.severity.value}: {diagnostic.message}")
        if diagnostic.recommendation:
            lines.append(f"    -> {diagnostic.recommendation}")
    lines.append("QEMU backend ready." if report.healthy else "QEMU backend NOT ready.")
    return "\n".join(lines)


def main() -> int:
    report = run_doctor()
    print(format_report(report))
    return 0 if report.healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
