"""The agent's memory folder as one hash, and what differs from an earlier look at it."""

import hashlib
import json
from pathlib import Path

from . import curve


def scan(folder: Path) -> dict[str, str]:
    """SHA-256 of every file, by its path in the folder. A link counts as its target's name."""
    if not folder.is_dir():
        raise ValueError(f"the memory folder does not exist: {folder}")
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            digest = hashlib.sha256(b"link " + str(path.readlink()).encode()).hexdigest()
        elif path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            continue
        found[path.relative_to(folder).as_posix()] = digest
    return found


def root(files: dict[str, str]) -> bytes:
    return curve.keccak(b"onlyme memory", json.dumps(files, sort_keys=True).encode())


def differences(sealed: dict[str, str], now: dict[str, str]) -> dict[str, list[str]]:
    return {
        "changed": [name for name in now if name in sealed and now[name] != sealed[name]],
        "added": [name for name in now if name not in sealed],
        "missing": [name for name in sealed if name not in now],
    }
