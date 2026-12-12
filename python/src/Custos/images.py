"""User-supplied Windows media and local image library."""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from Hestia.software.dependency import DependencyRegistry, FileDependency
from Hestia.software.installer import (
    InstallActionStatus, InstallAuthorization, InstallOutcome, InstallProgress, InstallRequest, Installer,
)

WINDOWS_SOURCES = {
    "server": "https://www.microsoft.com/en-us/evalcenter/evaluate-windows-server-2025",
    "desktop": "https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise",
}
IMAGE_FORMATS = {"vhd": "vpc", "vhdx": "vhdx", "qcow2": "qcow2", "raw": "raw", "iso": None}
Progress = Callable[[str, float | None], None]


class _HttpsRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme.lower() != "https":
            raise ValueError("Image download redirected to a non-HTTPS URL")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_download(url: str, timeout: float):
    return build_opener(_HttpsRedirectHandler()).open(Request(url), timeout=timeout)


def image_dir(state_dir: Path) -> Path:
    directory = state_dir / "images"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _destination(directory: Path, windows_type: str, extension: str) -> Path:
    if windows_type not in WINDOWS_SOURCES or extension not in IMAGE_FORMATS:
        raise ValueError("Unsupported Windows type or image format")
    return directory / f"windows-{windows_type}.{extension}"


def _publish(temporary: Path, destination: Path) -> None:
    try:
        os.link(temporary, destination)
    except FileExistsError:
        raise FileExistsError(f"Image already exists: {destination}") from None


def download_image(directory: Path, windows_type: str, extension: str, url: str,
                   sha256: str, progress: Progress, *, timeout_seconds: float = 7200) -> Path:
    """Download a user-authorized image and verify its expected SHA-256."""
    destination = _destination(directory, windows_type, extension)
    if destination.exists():
        raise FileExistsError(f"Image already exists: {destination}")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", sha256):
        raise ValueError("Expected SHA-256 must contain 64 hexadecimal characters")
    if urlsplit(url).scheme.lower() != "https":
        raise ValueError("Image download URL must use HTTPS")
    if timeout_seconds <= 0:
        raise ValueError("Download timeout must be positive")
    directory.mkdir(parents=True, exist_ok=True)
    temporary = None
    deadline = time.monotonic() + timeout_seconds
    try:
        with _open_download(url, timeout=min(30, timeout_seconds)) as response:
            if urlsplit(response.geturl()).scheme.lower() != "https":
                raise ValueError("Image download redirected to a non-HTTPS URL")
            content_type = response.headers.get_content_type()
            if content_type in ("text/html", "application/xhtml+xml"):
                raise ValueError("Download URL returned a web page, not an image")
            length = response.headers.get("Content-Length")
            total = int(length) if length is not None else None
            if total is not None and total <= 0:
                raise ValueError("Image download is empty")
            digest = hashlib.sha256()
            count = 0
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".download-", delete=False) as output:
                temporary = Path(output.name)
                while True:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Image download timed out")
                    chunk = response.read1(1024 * 1024)
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Image download timed out")
                    if not chunk:
                        break
                    output.write(chunk)
                    digest.update(chunk)
                    count += len(chunk)
                    progress("Downloading", min(count / total, 1.0) if total else None)
            if not count or (total is not None and count != total):
                raise ValueError("Image download was empty or incomplete")
            if digest.hexdigest() != sha256.lower():
                raise ValueError("Image SHA-256 does not match the expected value")
        _publish(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class ImageDownloadBackend:
    """Hestia installation backend for a single approved image download."""

    def __init__(self, directory: Path, windows_type: str, extension: str,
                 url: str, sha256: str) -> None:
        self.directory = directory
        self.windows_type = windows_type
        self.extension = extension
        self.url = url
        self.sha256 = sha256

    def install(self, request: InstallRequest, *, timeout_seconds: float,
                report_progress: Progress) -> InstallOutcome:
        path = download_image(self.directory, self.windows_type, self.extension, self.url,
                              self.sha256, report_progress, timeout_seconds=timeout_seconds)
        return InstallOutcome(True, f"Image saved: {path}")


def install_image(directory: Path, windows_type: str, extension: str, url: str, sha256: str,
                  progress: Callable[[InstallProgress], None]) -> Path:
    """Execute an explicitly authorized Hestia image-install plan."""
    destination = _destination(directory, windows_type, extension)
    if destination.exists():
        raise FileExistsError(f"Image already exists: {destination}")
    registry = DependencyRegistry()
    registry.register(FileDependency(destination, name="Windows image"))
    backend = ImageDownloadBackend(directory, windows_type, extension, url, sha256)
    installer = Installer(registry, {"download": backend}, timeout_seconds=7200)
    request = InstallRequest("download", "windows-image", "Windows image", "download", str(destination))
    plan = installer.plan([request], registry.check_all())
    if not plan.actions:
        raise FileExistsError(f"Image already exists: {destination}")
    report = installer.execute(
        plan, InstallAuthorization(plan.group_id, frozenset({"download"})), progress=progress,
    )
    errors = [action.message for action in report.actions if action.status != InstallActionStatus.SUCCEEDED]
    errors.extend(result.message for result in report.rechecks.values() if not result.is_satisfied)
    if not report.succeeded:
        errors.extend(report.progress_errors)
        raise RuntimeError("; ".join(errors) or "Image installation failed")
    if report.progress_errors:
        raise RuntimeError(f"Image saved at {destination}, but progress reporting failed: "
                           + "; ".join(report.progress_errors))
    return destination


def import_image(directory: Path, windows_type: str, source: Path, progress: Progress) -> Path:
    """Copy an existing image into the library without overwriting another image."""
    source = source.resolve()
    extension = source.suffix.lower().lstrip(".")
    destination = _destination(directory, windows_type, extension)
    if not source.is_file():
        raise FileNotFoundError(f"Image does not exist: {source}")
    if destination.exists():
        raise FileExistsError(f"Image already exists: {destination}")
    directory.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        total = source.stat().st_size
        if not total:
            raise ValueError("Image is empty")
        count = 0
        with source.open("rb") as input_file:
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".import-", delete=False) as output:
                temporary = Path(output.name)
                while True:
                    chunk = input_file.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    count += len(chunk)
                    progress("Importing", min(count / total, 1.0))
        if count != total:
            raise OSError("Image changed while importing")
        _publish(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def default_image(directory: Path, windows_type: str) -> Path:
    if windows_type not in WINDOWS_SOURCES:
        raise ValueError("Unsupported Windows type")
    matches = [directory / f"windows-{windows_type}.{ext}" for ext in IMAGE_FORMATS if ext != "iso"]
    matches = [path for path in matches if path.is_file()]
    if not matches:
        iso = directory / f"windows-{windows_type}.iso"
        if iso.is_file():
            return iso
    if not matches:
        raise FileNotFoundError(
            f"No {windows_type} image in {directory}; use 'custos images source' or pass --image"
        )
    if len(matches) != 1:
        raise ValueError(f"Multiple {windows_type} images found in {directory}; pass --image explicitly")
    return matches[0]


def prepare_disk(source: Path, directory: Path, name: str, image_format: str | None = None) -> Path:
    """Convert an installed image to a private per-VM qcow2 disk."""
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Image does not exist: {source}")
    extension = image_format or source.suffix.lower().lstrip(".")
    if extension == "iso":
        raise ValueError("Windows installation ISO is not an installed disk; installer support is not implemented")
    if extension not in IMAGE_FORMATS or IMAGE_FORMATS[extension] is None:
        raise ValueError("Unknown disk format; use --image-format")
    input_format = IMAGE_FORMATS[extension]
    if input_format is None:
        raise ValueError("An installation ISO cannot be converted to a VM disk")
    if not shutil.which("qemu-img"):
        raise FileNotFoundError("qemu-img is required to prepare a VM disk")
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / (hashlib.sha256(name.encode("utf-8")).hexdigest() + ".qcow2")
    if destination.exists():
        raise FileExistsError(f"VM disk already exists: {destination}")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".disk-", suffix=".qcow2",
                                         delete=False) as output:
            temporary = Path(output.name)
        result = subprocess.run(
            ["qemu-img", "convert", "-f", input_format, "-O", "qcow2",
             str(source), str(temporary)], capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise RuntimeError(f"qemu-img conversion failed: {result.stderr.strip()}")
        _publish(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
