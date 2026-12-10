"""Packaging entry point; shared metadata is read from ../project.ini."""

import configparser
from pathlib import Path

from setuptools import setup

INI_PATH = Path(__file__).resolve().parent.parent / "project.ini"


def _load_metadata() -> dict:
    parser = configparser.ConfigParser(inline_comment_prefixes=None)
    parser.read(INI_PATH, encoding="utf-8")
    project = parser["project"]
    maintainers = parser.get("contributors", "maintainers", fallback="").strip()
    metadata = {
        "version": project["version"].strip(),
        "description": project["description"].strip().strip('"'),
        "python_requires": parser.get("compatibility", "python_requires", fallback=">=3.10").strip(),
        "license": project.get("license", "").strip(),
        "url": project.get("homepage", "").strip(),
    }
    if maintainers:
        metadata["author"] = maintainers
    return metadata


meta = _load_metadata()
setup(
    version=meta["version"],
    description=meta["description"],
    python_requires=meta["python_requires"],
    license=meta["license"],
    url=meta["url"],
    author=meta.get("author"),
)
