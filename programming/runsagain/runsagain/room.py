"""The closed room: every foreign program and every compiler that reads foreign text runs in it.

No network, no files of this computer except the tools it is given, no other processes to see, and
limits on time, memory and what it may write. bubblewrap makes it, without root.
"""

import resource
import subprocess

MEGA = 1 << 20


class Broken(Exception):
    """The work in the room did not end by itself. It says so in words for whoever sent it."""


def run(command, show, out=None, stdin=b"", seconds=20, memory=1500 * MEGA, largest=32 * MEGA, threads=64):
    """Runs a command that sees only "show" ({path in the room: (path here)}) and, to write into, the
    folder "out" as /out. "seconds" are those of the processor, so a busy machine changes no answer.
    Returns (exit code, output, errors)."""
    # Without /proc: it would tell the paths of this computer, and so end up in what is built.
    room = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--setenv", "TMPDIR", "/tmp", "--setenv", "HOME", "/", "--setenv", "LC_ALL", "C",
            "--setenv", "SOURCE_DATE_EPOCH", "0", "--cap-drop", "ALL",
            "--dev", "/dev", "--size", str(16 * MEGA), "--tmpfs", "/tmp"]
    for inside, here in show.items():
        room += ["--ro-bind", str(here), inside]
    if out:
        room += ["--bind", str(out), "/out"]
    room += ["--remount-ro", "/", "--chdir", "/", "--"]

    def limits():
        if memory:
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_FSIZE, (largest, largest))
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds + 1))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    try:
        p = subprocess.run(room + command, input=stdin, capture_output=True, timeout=seconds * 8, preexec_fn=limits)
    except subprocess.TimeoutExpired:
        raise Broken(f"it took longer than {seconds} seconds") from None
    if p.stderr.startswith(b"bwrap:"):
        raise SystemExit("the closed room does not work, so nothing foreign is run: " + p.stderr.decode())
    if p.returncode in (128 + 24, 128 + 9, -24, -9):
        raise Broken(f"it computed longer than {seconds} seconds")
    return p.returncode, p.stdout, p.stderr
