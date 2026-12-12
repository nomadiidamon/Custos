import sys

import pytest

from Custos.cli import main


def test_root_help_is_available_without_a_command(capsys):
    assert main([]) == 0
    expected = capsys.readouterr().out
    assert "create" in expected
    assert "custos images list" in expected
    assert "--state-dir" in expected

    with pytest.raises(SystemExit) as result:
        main(["-h"])
    assert result.value.code == 0
    assert capsys.readouterr().out == expected

    assert main(["help"]) == 0
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        (["create"], ["--image", "--image-format", "--cpus", "--memory-mib", "--network",
                      "--cpu-model", "--headless", "--uefi-code", "--uefi-vars", "config"]),
        (["images"], ["source", "import", "download", "list", "rename", "delete"]),
        (["images", "source"], ["--windows-type"]),
        (["images", "import"], ["path", "--windows-type"]),
        (["images", "download"], ["--url", "--sha256", "--format", "--windows-type"]),
        (["images", "list"], ["library", "without creating"]),
        (["images", "delete"], ["name", ".iso"]),
        (["images", "rename"], ["name", "new_name", "extension"]),
        (["start"], ["vm_id", "booted"]),
        (["stop"], ["vm_id", "forcibly"]),
        (["delete"], ["vm_id", "--delete-disk"]),
        (["inspect"], ["vm_id", "state"]),
        (["list"], ["states", "disk"]),
    ],
)
def test_command_help_explains_arguments(arguments, expected, capsys):
    with pytest.raises(SystemExit) as result:
        main([*arguments, "--help"])
    assert result.value.code == 0
    output = capsys.readouterr().out
    for text in expected:
        assert text in output


@pytest.mark.skipif(sys.platform != "win32", reason="CLI supports Windows hosts")
def test_image_list_reports_missing_and_empty_libraries_without_creating_them(tmp_path, capsys):
    root = tmp_path / "custos"
    args = ["--state-dir", str(root), "images", "list"]
    assert main(args) == 0
    result = capsys.readouterr()
    assert result.out == ""
    assert "does not exist" in result.err
    assert str(root / "images") in result.err
    assert not root.exists()

    (root / "images").mkdir(parents=True)
    assert main(args) == 0
    result = capsys.readouterr()
    assert result.out == ""
    assert "empty" in result.err
    assert list(root.iterdir()) == [root / "images"]


@pytest.mark.skipif(sys.platform != "win32", reason="CLI supports Windows hosts")
def test_image_list_uses_default_root_and_lists_visible_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    library = tmp_path / "Custos" / "images"
    library.mkdir(parents=True)
    (library / "windows-server.vhd").touch()
    (library / "windows-desktop.iso").touch()
    (library / ".partial").touch()
    (library / "nested").mkdir()

    assert main(["images", "list"]) == 0
    result = capsys.readouterr()
    assert result.out.splitlines() == [str(library / "windows-desktop.iso"),
                                       str(library / "windows-server.vhd")]
    assert result.err == ""


@pytest.mark.skipif(sys.platform != "win32", reason="CLI supports Windows hosts")
def test_image_list_reports_invalid_library_path(tmp_path, capsys):
    (tmp_path / "images").touch()
    assert main(["--state-dir", str(tmp_path), "images", "list"]) == 1
    assert "custos:" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "win32", reason="CLI supports Windows hosts")
def test_image_rename_and_delete_report_missing_names(tmp_path, capsys):
    root = tmp_path / "custos"
    base = ["--state-dir", str(root), "images"]
    for args in (["delete", "misspelled.iso"], ["rename", "misspelled.iso", "new.iso"]):
        assert main(base + args) == 1
        assert "Image not found in library: misspelled.iso" in capsys.readouterr().err
    assert not root.exists()

    library = root / "images"
    library.mkdir(parents=True)
    original = library / "windows-server.iso"
    original.write_bytes(b"media")
    for args in (["delete", "windows-sever.iso"], ["rename", "windows-sever.iso", "new.iso"]):
        assert main(base + args) == 1
        assert "Image not found in library: windows-sever.iso" in capsys.readouterr().err
    assert original.read_bytes() == b"media"
    assert main(base + ["rename", original.name, "server-features.iso"]) == 0
    assert "server-features.iso" in capsys.readouterr().out
    assert not original.exists()
    renamed = library / "server-features.iso"
    assert renamed.read_bytes() == b"media"
    assert main(base + ["delete", renamed.name]) == 0
    assert "deleted" in capsys.readouterr().out
    assert not renamed.exists()
