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


def _library_image_path(directory: Path, name: str) -> Path:
    if (not name or name.startswith(".") or name.endswith((" ", "."))
            or any(character in name for character in '<>:"/\\|?*')
            or any(ord(character) < 32 for character in name)):
        raise ValueError("Image name must be a filename in the image library, not a path")
    return directory / name


def _existing_library_image(directory: Path, name: str) -> Path:
    path = _library_image_path(directory, name)
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Image not found in library: {name}")
    if path.suffix.lower().lstrip(".") not in IMAGE_FORMATS:
        raise ValueError(f"Unsupported image format: {name}")
    return path


def delete_iso(directory: Path, name: str) -> None:
    """Permanently remove a named ISO from the image library."""
    path = _existing_library_image(directory, name)
    if path.suffix.lower() != ".iso":
        raise ValueError("Only ISO images can be deleted with this command")
    path.unlink()


def rename_image(directory: Path, name: str, new_name: str) -> Path:
    """Rename a library image without replacing an existing file."""
    source = _existing_library_image(directory, name)
    destination = _library_image_path(directory, new_name)
    if source.suffix.lower() != destination.suffix.lower():
        raise ValueError("Renamed image must retain its original file extension")
    _publish(source, destination)
    try:
        source.unlink()
    except OSError as exc:
        raise OSError(f"Image was linked as {destination}, but the original could not be removed: {exc}") from exc
    return destination


def download_image(directory: Path, windows_type: str, extension: str, url: str,
                   sha256: str | None, progress: Progress, *, timeout_seconds: float = 7200) -> Path:
    """Download a user-authorized image, verifying its SHA-256 if provided."""
    destination = _destination(directory, windows_type, extension)
    if destination.exists():
        raise FileExistsError(f"Image already exists: {destination}")
    if sha256 is not None and not re.fullmatch(r"[a-fA-F0-9]{64}", sha256):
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
            digest = hashlib.sha256() if sha256 is not None else None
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
                    if digest is not None:
                        digest.update(chunk)
                    count += len(chunk)
                    progress("Downloading", min(count / total, 1.0) if total else None)
            if not count or (total is not None and count != total):
                raise ValueError("Image download was empty or incomplete")
            if digest is not None and sha256 is not None and digest.hexdigest() != sha256.lower():
                raise ValueError("Image SHA-256 does not match the expected value")
        _publish(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class ImageDownloadBackend:
    """Hestia installation backend for a single approved image download."""

    def __init__(self, directory: Path, windows_type: str, extension: str,
                 url: str, sha256: str | None) -> None:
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


def install_image(directory: Path, windows_type: str, extension: str, url: str, sha256: str | None,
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


def validate_bootable_iso(path: Path) -> None:
    """Require an ISO 9660 El Torito boot record for CD boot."""
    with path.open("rb") as media:
        media.seek(16 * 2048)
        for _ in range(256):
            descriptor = media.read(2048)
            if len(descriptor) != 2048 or descriptor[1:6] != b"CD001" or descriptor[6] != 1:
                break
            if descriptor[0] == 0 and descriptor[7:39].rstrip(b" \0") == b"EL TORITO SPECIFICATION":
                return
            if descriptor[0] == 255:
                break
    raise ValueError(f"Installation ISO has no El Torito boot record: {path}. "
                     "Use bootable Windows Server installation media, not a features or language pack ISO.")


def prepare_disk(source: Path, directory: Path, name: str, image_format: str | None = None,
                 *, disk_size_gib: int = 64) -> Path:
    """Create a private qcow2 disk for installation media or convert an installed image."""
    source = source.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Image does not exist: {source}")
    extension = image_format or source.suffix.lower().lstrip(".")
    if extension not in IMAGE_FORMATS:
        raise ValueError("Unknown disk format; use --image-format")
    input_format = IMAGE_FORMATS[extension]
    if type(disk_size_gib) is not int or disk_size_gib <= 0:
        raise ValueError("disk_size_gib must be a positive integer")
    if input_format is None:
        validate_bootable_iso(source)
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
        if input_format is None:
            command = ["qemu-img", "create", "-f", "qcow2", str(temporary), f"{disk_size_gib}G"]
        else:
            command = ["qemu-img", "convert", "-f", input_format, "-O", "qcow2",
                       str(source), str(temporary)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(f"qemu-img disk preparation failed: {result.stderr.strip()}")
        _publish(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
