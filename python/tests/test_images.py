import hashlib
import io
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


@pytest.mark.parametrize(
    ("response", "digest", "message"),
    [
        (Response(b"data"), "0" * 64, "SHA-256"),
        (Response(b"<html>", content_type="text/html"), "0" * 64, "web page"),
        (Response(b"data", url="http://example.test/image"), "0" * 64, "non-HTTPS"),
    ],
)
def test_failed_download_does_not_leave_an_image(tmp_path, monkeypatch, response, digest, message):
    monkeypatch.setattr(images, "_open_download", lambda *args, **kwargs: response)
    with pytest.raises(ValueError, match=message):
        images.download_image(tmp_path, "desktop", "iso", "https://example.test/image",
                              digest, lambda *_: None)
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


def test_installation_iso_is_not_treated_as_installed_disk(tmp_path):
    source = tmp_path / "windows.iso"
    source.write_bytes(b"iso")
    with pytest.raises(ValueError, match="installer support is not implemented"):
        images.prepare_disk(source, tmp_path / "disks", "vm")
