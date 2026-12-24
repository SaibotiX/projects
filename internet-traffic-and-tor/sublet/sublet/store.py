"""Where keys, leases and jobs live: one private folder on this machine."""
import json, os
from pathlib import Path


def home():
    path = Path(os.environ.get("SUBLET_HOME") or Path.home() / ".local/share/sublet").absolute()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise PermissionError(f"{path} can be read by others. Set SUBLET_HOME to a folder that "
                              "only this user can read; an exFAT drive cannot hold one")
    return path


def write(path, content):
    """Replaces a private file in one step."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = content if isinstance(content, bytes) else json.dumps(content, indent=1).encode()
    fd = os.open(f"{path}.new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f"{path}.new", path)


def read(path):
    return json.loads(Path(path).read_text())
