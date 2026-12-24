"""Jobs: background processes that keep a leased address served, or shut, until the lease ends."""
import os, re, signal, subprocess, sys, time
from pathlib import Path

from . import lease as leases, store
from .descriptor import Invalid


def _running(folder):
    """The job's process id, or None. The command line guards against a reused id."""
    try:
        pid = int((folder / "pid").read_text())
        words = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (FileNotFoundError, ValueError):
        return None
    return pid if str(folder).encode() in words else None


def _folders():
    return sorted((store.home() / "jobs").glob("*"))


def ticket():
    text, secret = leases.new_ticket()
    store.write(store.home() / "tickets" / text[-12:], secret)
    return {"ticket": text, "note": "Give this text to the owner of the address. The lease that "
                                    "comes back opens only on this machine."}


def serve(path, local_port, onion_port):
    secrets = [p.read_bytes() for p in (store.home() / "tickets").glob("*")]
    lease = leases.unseal(Path(path).read_text(), secrets)
    if lease["until"] <= time.time():
        raise Invalid("this lease is over; ask the owner for a new one")
    return start(lease, local_port, onion_port)


def start(lease, local_port, onion_port):
    """Starts the job and waits until relays hold the address, or for two minutes."""
    folder = store.home() / "jobs" / f"{lease['address'][:16]}-{lease['serial']}"
    if _running(folder):
        raise Invalid("this lease is being used already; stop it first")
    (folder / "status.json").unlink(missing_ok=True)
    store.write(folder / "job.json", {"lease": lease, "local_port": local_port,
                                      "onion_port": onion_port})
    log = open(os.open(folder / "output", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w")
    child = subprocess.Popen(
        [sys.executable, "-m", "sublet.keeper", str(folder)], stdin=subprocess.DEVNULL, stdout=log,
        stderr=log, start_new_session=True, cwd=Path(__file__).resolve().parents[1])
    log.close()
    store.write(folder / "pid", str(child.pid).encode())
    deadline = time.time() + 120
    while time.time() < deadline and child.poll() is None:
        if _status(folder)["state"] in ("serving", "shut"):
            break
        time.sleep(0.5)
    return _status(folder)


def _status(folder):
    path = folder / "status.json"
    status = store.read(path) if path.exists() else {"state": "starting"}
    if not _running(folder) and status["state"] not in ("over", "stopped"):
        status = {**status, "state": "failed", "output": (folder / "output").read_text()[-800:]}
    return {"job": folder.name, "address": store.read(folder / "job.json")["lease"]["address"],
            **status}


def status():
    return {"jobs": [_status(f) for f in _folders()]}


def stop(job):
    if not re.fullmatch(r"[a-z2-7]{16}-\d+", job) or not (store.home() / "jobs" / job).exists():
        raise Invalid("no such job; status lists them")
    folder = store.home() / "jobs" / job
    pid = _running(folder)
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(100):
            if not _running(folder):
                break
            time.sleep(0.1)
    return _status(folder)
