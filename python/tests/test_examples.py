import runpy
from pathlib import Path

import pytest
from Auctor.Stylus.Colors import Colors


@pytest.mark.parametrize("example", ["arguments.py", "config_file.py"])
def test_example_output_colors(example, tmp_path, monkeypatch, capsys):
    script = Path(__file__).resolve().parents[2] / "examples" / "python" / example
    namespace = runpy.run_path(str(script))
    monkeypatch.setattr(namespace["tempfile"], "mkdtemp", lambda **kwargs: str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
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
    assert namespace["main"]() == 0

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
    namespace = runpy.run_path(str(script))
    monkeypatch.setattr(namespace["tempfile"], "mkdtemp", lambda **kwargs: str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    iso = tmp_path / "Custos" / "images" / "windows-server.iso"
    iso.parent.mkdir(parents=True)
    iso.write_bytes(b"not bootable")
    assert namespace["main"]() == 1
    assert "no El Torito boot record" in capsys.readouterr().err
    assert not (tmp_path / "private.qcow2").exists()
