"""Runs a command of the shelf in a scene, in bubblewrap: no network, no files of this machine, no
/proc, a few megabytes of memory-backed disk, seconds of time. Everything a miner sends is run only here."""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("SWITCHBOARD_ROOT", os.path.join(os.path.dirname(HERE), "root"))
LATER = {"LD_PRELOAD": "/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1", "FAKETIME": "+500d",
         "NO_FAKE_STAT": "1", "FAKETIME_DONT_RESET": "1"}


def box():
    """The words that put the command after them into the box."""
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--hostname", "box", "--uid", "1000", "--gid", "1000", "--cap-drop", "ALL",
            "--ro-bind", ROOT + "/usr", "/usr", "--ro-bind", ROOT + "/etc", "/etc",
            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--dev", "/dev",
            "--size", "16777216", "--tmpfs", "/tmp", "--size", "16777216", "--tmpfs", "/home/you",
            "--ro-bind", os.path.join(HERE, "inside.py"), "/inside.py", "--ro-bind", os.path.join(HERE, "runner.py"), "/runner.py",
            "--setenv", "PATH", "/usr/bin", "--setenv", "LANG", "C.UTF-8", "--chdir", "/home/you"]


def run(scene, argv, later=False):
    """What the command printed, how it ended and which files are there afterwards.

    argv may be a list of commands: each is run in a new copy of the scene.
    later: the same with the clock 500 days ahead, to find what depends on the time."""
    job = {key: scene[key] for key in ("files", "setup", "stdin", "env", "patience", "code") if key in scene}
    job["many" if argv and isinstance(argv[0], list) else "argv"] = argv
    if later:
        job["preload"] = LATER
    command = box() + ["/usr/bin/python3", "-I", "-S", "-B", "/inside.py"]
    try:
        done = subprocess.run(command, input=json.dumps(job).encode(), capture_output=True, timeout=60 if "argv" in job else 900)
        return json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        return {"problem": "building and running the scene took longer than 60 seconds"}
    except ValueError:
        return {"problem": "the sandbox gave no answer: " + done.stderr.decode("utf-8", "replace")[-200:]}
