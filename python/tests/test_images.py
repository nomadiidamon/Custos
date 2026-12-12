import hashlib
import io
import sys
from email.message import Message
from pathlib import Path
from urllib.request import Request

import pytest

from Custos import images


class Response(io.BytesIO):
    def __init__(self, data, content_type="application/octet-stream", url="https://example.test/image"):
        super().__init__(data)
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(data))
        self.url = url

    def geturl(self):
        return self.url


def test_download_verifies_digest_and_reports_progress(tmp_path, monkeypatch):
    data = b"disk image"
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(data))
    progress = []
    path = images.download_image(
        tmp_path, "server", "vhd", "https://example.test/image",
        hashlib.sha256(data).hexdigest(), lambda message, value: progress.append((message, value)),
    )
    assert path.read_bytes() == data
    assert images.default_image(tmp_path, "server") == path
    assert progress[-1] == ("Downloading", 1.0)
    with pytest.raises(FileExistsError):
        images.download_image(tmp_path, "server", "vhd", "https://example.test/image",
                              hashlib.sha256(data).hexdigest(), lambda *_: None)


def test_download_without_digest(tmp_path, monkeypatch):
    data = b"disk image"
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(data))
    path = images.download_image(
        tmp_path, "server", "vhd", "https://example.test/image", None, lambda *_: None,
    )
    assert path.read_bytes() == data


@pytest.mark.parametrize("digest", ["", "not-a-hash"])
def test_download_rejects_invalid_supplied_digest(tmp_path, digest):
    with pytest.raises(ValueError, match="64 hexadecimal"):
        images.download_image(tmp_path, "server", "vhd", "https://example.test/image", digest, lambda *_: None)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("response", "digest", "message"),
    [
        (Response(b"data"), "0" * 64, "SHA-256"),
        (Response(b"<html>", content_type="text/html"), "0" * 64, "web page"),
        (Response(b"data", url="http://example.test/image"), "0" * 64, "non-HTTPS"),
        (Response(b"<html>", content_type="text/html"), None, "web page"),
        (Response(b"data", url="http://example.test/image"), None, "non-HTTPS"),
        (Response(b""), None, "empty"),
    ],
)
def test_failed_download_does_not_leave_an_image(tmp_path, monkeypatch, response, digest, message):
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: response)
    with pytest.raises(ValueError, match=message):
        images.download_image(tmp_path, "desktop", "iso", "https://example.test/image",
                              digest, lambda *_: None)
    assert list(tmp_path.iterdir()) == []


def test_incomplete_download_without_digest_is_not_published(tmp_path, monkeypatch):
    response = Response(b"data")
    response.headers.replace_header("Content-Length", "10")
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: response)
    with pytest.raises(ValueError, match="incomplete"):
        images.download_image(tmp_path, "server", "vhd", "https://example.test/image", None, lambda *_: None)
    assert list(tmp_path.iterdir()) == []


def test_insecure_redirect_is_blocked_before_following():
    handler = images._HttpsRedirectHandler()
    with pytest.raises(ValueError, match="non-HTTPS"):
        handler.redirect_request(Request("https://example.test"), None, 302, "redirect",
                                 Message(), "http://example.test/image")


def test_hestia_installer_downloads_and_rechecks(tmp_path, monkeypatch):
    from Hestia.software.installer import InstallActionStatus

    data = b"media"
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(data))
    events = []
    path = images.install_image(
        tmp_path, "server", "vhd", "https://example.test/image",
        hashlib.sha256(data).hexdigest(), events.append,
    )
    assert path.read_bytes() == data
    assert any(event.message == "Downloading" for event in events)
    assert events[-1].status == InstallActionStatus.SUCCEEDED


def test_hestia_installer_downloads_without_digest(tmp_path, monkeypatch):
    data = b"media"
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(data))
    path = images.install_image(tmp_path, "server", "vhd", "https://example.test/image", None, lambda _: None)
    assert path.read_bytes() == data


@pytest.mark.skipif(sys.platform != "win32", reason="CLI supports Windows hosts")
def test_cli_download_without_checksum(tmp_path, monkeypatch, capsys):
    from Custos.cli import main

    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(b"media"))
    assert main(["--state-dir", str(tmp_path), "images", "download",
                 "--url", "https://example.test/image"]) == 0
    path = tmp_path / "images" / "windows-server.vhd"
    assert path.read_bytes() == b"media"
    result = capsys.readouterr()
    assert str(path) in result.out
    assert "not be verified" in result.err


def test_hestia_installer_surfaces_failed_download(tmp_path, monkeypatch):
    from Hestia.software.installer import InstallActionStatus

    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: Response(b"media"))
    events = []
    with pytest.raises(RuntimeError, match="SHA-256"):
        images.install_image(tmp_path, "server", "vhd", "https://example.test/image", "0" * 64, events.append)
    assert events[-1].status == InstallActionStatus.FAILED
    assert list(tmp_path.iterdir()) == []


def test_import_and_default_selection(tmp_path):
    source = tmp_path / "source.raw"
    source.write_bytes(b"disk")
    library = tmp_path / "library"
    path = images.import_image(library, "desktop", source, lambda *_: None)
    assert path.read_bytes() == b"disk"
    assert images.default_image(library, "desktop") == path
    with pytest.raises(FileExistsError):
        images.import_image(library, "desktop", source, lambda *_: None)
    (library / "windows-desktop.iso").write_bytes(b"media")
    assert images.default_image(library, "desktop") == path
    (library / "windows-desktop.qcow2").write_bytes(b"disk")
    with pytest.raises(ValueError, match="Multiple"):
        images.default_image(library, "desktop")


def test_image_rename_does_not_replace_or_change_format(tmp_path):
    source = tmp_path / "server.iso"
    source.write_bytes(b"first")
    destination = tmp_path / "other.iso"
    destination.write_bytes(b"second")
    with pytest.raises(FileExistsError, match="already exists"):
        images.rename_image(tmp_path, source.name, destination.name)
    with pytest.raises(ValueError, match="original file extension"):
        images.rename_image(tmp_path, source.name, "server.vhd")
    with pytest.raises(ValueError, match="filename"):
        images.rename_image(tmp_path, source.name, r"..\outside.iso")
    assert source.read_bytes() == b"first"
    assert destination.read_bytes() == b"second"


def test_rename_supports_installed_disk_images(tmp_path):
    source = tmp_path / "server.vhd"
    source.write_bytes(b"disk")
    renamed = images.rename_image(tmp_path, source.name, "previous-server.vhd")
    assert renamed.read_bytes() == b"disk"
    assert not source.exists()


@pytest.mark.parametrize("name", ["../outside.iso", r"..\outside.iso", r"C:\outside.iso",
                                  "image.iso:stream", ".hidden.iso"])
def test_image_operations_reject_paths_and_hidden_names(tmp_path, name):
    with pytest.raises(ValueError, match="filename"):
        images.delete_iso(tmp_path, name)
    with pytest.raises(ValueError, match="filename"):
        images.rename_image(tmp_path, name, "new.iso")


def test_image_delete_is_restricted_to_isos(tmp_path):
    disk = tmp_path / "server.vhd"
    disk.write_bytes(b"disk")
    with pytest.raises(ValueError, match="Only ISO"):
        images.delete_iso(tmp_path, disk.name)
    assert disk.read_bytes() == b"disk"


def test_installation_iso_creates_blank_private_disk(tmp_path, monkeypatch):
    source = tmp_path / "windows.iso"
    descriptor = b"\x00CD001\x01" + b"EL TORITO SPECIFICATION".ljust(32, b" ")
    source.write_bytes(b"\0" * (16 * 2048) + descriptor.ljust(2048, b"\0"))
    commands = []
    monkeypatch.setattr(images.shutil, "which", lambda _: "qemu-img")
    def run(command, **kwargs):
        commands.append(command)
        return type("Result", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(images.subprocess, "run", run)
    disk = images.prepare_disk(source, tmp_path / "disks", "vm", disk_size_gib=80)
    assert commands[0][:4] == ["qemu-img", "create", "-f", "qcow2"]
    assert commands[0][-1] == "80G"
    assert disk.is_file()
    assert source.read_bytes().endswith(descriptor.ljust(2048, b"\0"))
    with pytest.raises(ValueError, match="positive"):
        images.prepare_disk(source, tmp_path / "disks", "other", disk_size_gib=0)


def test_non_bootable_iso_is_rejected_without_creating_a_disk(tmp_path):
    source = tmp_path / "features.iso"
    descriptor = b"\xffCD001\x01".ljust(2048, b"\0")
    source.write_bytes(b"\0" * (16 * 2048) + descriptor)
    with pytest.raises(ValueError, match="no El Torito boot record"):
        images.prepare_disk(source, tmp_path / "disks", "vm")
    assert not (tmp_path / "disks").exists()
