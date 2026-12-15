import runpy
from pathlib import Path

import pytest
from Auctor.Stylus.Colors import Colors


@pytest.mark.parametrize("example", ["arguments.py", "config_file.py"])
def test_example_output_colors(example, tmp_path, monkeypatch, capsys):
    script = Path(__file__).resolve().parents[2] / "examples" / "python" / example
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    namespace = runpy.run_path(str(script))
    iso = tmp_path / "Custos" / "images" / "windows-server.iso"
    iso.parent.mkdir(parents=True)
    descriptor = b"\x00CD001\x01" + b"EL TORITO SPECIFICATION".ljust(32, b" ")
    iso.write_bytes(b"\0" * (16 * 2048) + descriptor.ljust(2048, b"\0"))
    commands = []

    def run(command, *, check):
        assert check
        commands.append(command)
        print("operation output")

    monkeypatch.setattr(namespace["subprocess"], "run", run)
    assert namespace["main"]([]) == 0

    output = capsys.readouterr().out
    lines = output.splitlines()
    stages = [line for line in lines if "Next:" in line]
    assert stages
    assert all(line.startswith(f"{Colors.OKCYAN}Next: ") and line.endswith(Colors.ENDC)
               for line in stages)
    assert output.count(Colors.OKCYAN) == len(stages)
    assert "Windows setup is interactive" in output
    assert "Complete Windows setup" in output
    assert any("start" in command for command in commands)
    assert not any("delete" in command or "stop" in command for command in commands)
    assert "\noperation output\n" in output
    assert all("\033" not in line for line in lines if line.startswith("> "))


@pytest.mark.parametrize("example", ["arguments.py", "config_file.py"])
def test_examples_reject_non_bootable_iso_before_starting(example, tmp_path, monkeypatch, capsys):
    script = Path(__file__).resolve().parents[2] / "examples" / "python" / example
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    namespace = runpy.run_path(str(script))
    iso = tmp_path / "Custos" / "images" / "windows-server.iso"
    iso.parent.mkdir(parents=True)
    iso.write_bytes(b"not bootable")
    assert namespace["main"]([]) == 1
    assert "no El Torito boot record" in capsys.readouterr().err
    assert not (tmp_path / "Custos" / "vms" / "disks").exists()


@pytest.mark.parametrize("example", ["arguments.py", "config_file.py"])
def test_examples_skip_creation_for_existing_vm(example, tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / "examples" / "python" / example
    namespace = runpy.run_path(str(script))
    vm_id = "arguments-example" if example == "arguments.py" else "config-example"
    config = tmp_path / "vms" / vm_id / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}", encoding="utf-8")
    commands = []
    monkeypatch.setattr(namespace["subprocess"], "run", lambda command, *, check: commands.append(command))
    assert namespace["main"](["--state-dir", str(tmp_path)]) == 0
    assert any("start" in command for command in commands)
    assert not any("create" in command for command in commands)
