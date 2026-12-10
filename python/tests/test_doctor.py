import pytest

from Custos import doctor


@pytest.mark.parametrize(
    ("machine", "binary"),
    [("x86_64", "qemu-system-x86_64"), ("AMD64", "qemu-system-x86_64"), ("arm64", "qemu-system-aarch64")],
)
def test_native_system_binary(machine, binary):
    assert doctor.native_system_binary(machine) == binary


def test_unsupported_architecture():
    with pytest.raises(RuntimeError):
        doctor.native_system_binary("riscv64")


def test_missing_qemu_is_reported(monkeypatch):
    monkeypatch.setenv("PATH", "")
    report = doctor.run_doctor("x86_64")
    assert not report.healthy
    assert {d.dependency_name for d in report.diagnostics} == {"qemu-system-x86_64", "qemu-img"}
    assert all(d.recommendation for d in report.diagnostics)
