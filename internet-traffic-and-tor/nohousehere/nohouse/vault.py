"""What must stay secret: one folder that only its owner can read, and the house's memory in one file there."""

import json
import os
import re
import secrets
import tempfile
import unicodedata
from pathlib import Path


class Mistake(Exception):
    """Something a person can put right. The text is shown to them as it is."""


def private_folder(path):
    """Makes the folder if needed. Refuses one that other users of this computer could read."""
    path = Path(path).expanduser().absolute()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    probe = path / f".probe-{secrets.token_hex(4)}"
    try:
        os.chmod(path, 0o700)
        probe.touch(mode=0o600)
        os.chmod(probe, 0o600)
        private = not (path.stat().st_mode & 0o077 or probe.stat().st_mode & 0o077) and path.stat().st_uid == os.getuid()
    except OSError:
        private = False
    finally:
        probe.unlink(missing_ok=True)
    if not private:
        raise Mistake(f"Everyone on this computer could read the folder {path}, and the keys to your home would lie in it. "
                      "Drives formatted for Windows or cameras (exFAT, FAT, NTFS) are like this. Choose a folder on the "
                      "computer's own disk, for example ~/nohousehere.")
    if len(str(path)) > 80:
        raise Mistake(f"The name of the folder is too long for Tor: {path}. Choose a shorter one.")
    return path


def write_private(path, data):
    """Replaces the file in one step, so that a power cut leaves the old one or the new one."""
    path = Path(path)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".new-")  # mkstemp makes files with mode 600
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


class Memory(dict):
    """A dictionary that is kept in a private JSON file."""

    def __init__(self, path, empty):
        self._path = Path(path)
        super().__init__(json.loads(self._path.read_bytes()) if self._path.exists() else empty)

    def keep(self):
        write_private(self._path, json.dumps(self, ensure_ascii=False, indent=1).encode())


def letters(count=16):
    """A random word nobody can guess: five bits a letter."""
    return "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz234567") for _ in range(count))


# Kinds of files that a desktop does not run and does not treat as a page when somebody clicks on them.
_CALM = {"jpg", "jpeg", "png", "gif", "webp", "heic", "txt", "pdf", "mp4", "mov", "mkv", "webm", "mp3", "m4a", "ogg", "flac", "wav",
         "csv", "zip", "epub", "odt", "ods"}


def tame_name(name):
    """A file name from a stranger's computer, made harmless: no path, no hidden or steering characters, no program."""
    name = re.split(r"[/\\]", unicodedata.normalize("NFC", name))[-1]
    name = "".join(c if unicodedata.category(c)[0] not in "CZ" or c == " " else "_" for c in name)
    name = re.sub(r'[<>:"|?*]', "_", name).strip(" .") or "file"
    stem, dot, end = name.rpartition(".")
    if not dot:
        stem, end = name, ""
    stem = stem.encode()[:120].decode(errors="ignore")
    if end.lower() in _CALM:
        return f"{stem}.{end}"
    return f"{stem}.{end[:12]}.unopened" if end else f"{stem}.unopened"
