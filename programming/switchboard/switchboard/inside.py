"""Runs inside the sandbox: builds one scene, runs one command in it and tells what came of it.

Reads one JSON object from standard input and writes one to standard output."""
import base64
import hashlib
import json
import os
import resource
import signal
import stat
import subprocess
import sys
import tempfile

HOME = "/home/you"
THEN = 1577880000                       # 2020-01-01 12:00 UTC, the age of everything in a scene
KEEP = 20000                            # bytes of each output that are kept
ENV = {"PATH": "/usr/bin:/usr/games", "HOME": HOME, "USER": "you", "LOGNAME": "you", "LANG": "C.UTF-8",
       "TZ": "UTC", "PAGER": "cat", "GIT_PAGER": "cat", "TERM": "xterm",
       "GIT_AUTHOR_DATE": "2020-01-01T12:00:00Z", "GIT_COMMITTER_DATE": "2020-01-01T12:00:00Z",
       "GIT_AUTHOR_NAME": "You", "GIT_AUTHOR_EMAIL": "you@example.org",
       "GIT_COMMITTER_NAME": "You", "GIT_COMMITTER_EMAIL": "you@example.org"}


def limits():
    for what, most in ((resource.RLIMIT_AS, 1000 << 20), (resource.RLIMIT_CPU, 15),
                       (resource.RLIMIT_FSIZE, 4 << 20), (resource.RLIMIT_NPROC, 64),
                       (resource.RLIMIT_NOFILE, 128), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(what, (most, most))


def build(files):
    late = []
    for item in files:
        path = os.path.join(HOME, item["name"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if item.get("dir"):
            os.makedirs(path, exist_ok=True)
        elif "link" in item:
            os.symlink(item["link"], path)
        elif "same" in item:
            os.link(os.path.join(HOME, item["same"]), path)
        else:
            with open(path, "wb") as out:
                out.write(base64.b64decode(item["base64"]) if "base64" in item
                          else item.get("text", "").encode())
        late.append((path, item))
    for path, item in reversed(late):
        if "mode" in item and "link" not in item:
            os.chmod(path, int(item["mode"], 8))


def age(times):
    """Everything made so far looks as old as the scene says; the rest is one fixed day."""
    for folder, folders, names in os.walk(HOME, topdown=False):
        for name in names + folders + [""]:
            path = os.path.join(folder, name)
            when = times.get(os.path.relpath(path, HOME).rstrip("/"), THEN)
            os.utime(path, (when, when), follow_symlinks=False)


def run(argv, text, env, patience=6):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as given:
        given.write(text)
        given.seek(0)
        try:
            child = subprocess.Popen(argv, stdin=given, stdout=out, stderr=err, env=env, cwd=HOME,
                                     preexec_fn=limits, start_new_session=True)
        except (OSError, ValueError) as problem:
            return {"problem": f"cannot start {argv[0]}: {problem}"}
        try:
            code = child.wait(timeout=patience)
        except subprocess.TimeoutExpired:
            code = None
        try:
            os.killpg(child.pid, signal.SIGKILL)            # also what it left running behind it
        except ProcessLookupError:
            pass
        child.wait()
        if code is None:
            return {"problem": f"{argv[0]} ran longer than {patience} seconds"}
        result = {"exit": code}
        for name, stream in (("out", out), ("err", err)):
            size = stream.seek(0, 2)
            stream.seek(0)
            result[name] = base64.b64encode(stream.read(KEEP)).decode()
            result[name + "_size"] = size
        return result


def listing():
    found = {}
    for folder, folders, names in os.walk(HOME):
        folders.sort()
        if ".git" in folders:
            folders.remove(".git")
        for name in sorted(names + folders):
            path = os.path.join(folder, name)
            info = os.lstat(path)
            entry = {"mode": stat.filemode(info.st_mode), "links": info.st_nlink if stat.S_ISREG(info.st_mode) else 1,
                     "time": int(info.st_mtime) if info.st_mtime < 1.75e9 else "now"}
            if stat.S_ISLNK(info.st_mode):
                entry["link"] = os.readlink(path)
            elif stat.S_ISREG(info.st_mode):
                entry["size"] = info.st_size
                entry["blocks"] = info.st_blocks if info.st_blocks * 512 < info.st_size else 0
                try:
                    data = open(path, "rb").read()
                    entry["sha256"] = hashlib.sha256(data).hexdigest()
                    entry["data"] = base64.b64encode(data[:KEEP]).decode()
                except OSError:
                    entry["sha256"] = "unreadable"
            else:
                del entry["time"]
            found[os.path.relpath(path, HOME)] = entry
            if len(found) > 200:
                return found
    return found


def prepare(job):
    """Builds the scene; returns what is wrong with it, if anything."""
    try:
        build(job.get("files", []))
    except (OSError, ValueError) as problem:
        return f"the scene cannot be built: {problem}"
    times = {item["name"].rstrip("/"): item["time"] for item in job.get("files", []) if "time" in item}
    age(times)
    for step in job.get("setup", []):
        done = run(step, b"", ENV | {"SOURCE_DATE_EPOCH": str(THEN)})
        if "problem" in done or done["exit"]:
            words = done.get("problem") or base64.b64decode(done["err"]).decode("utf-8", "replace")[:300]
            return f"the setup step {json.dumps(step)} failed: {words}"
        age(times)
    return None


def perform(job, argv):
    env = ENV | job.get("env", {}) | job.get("preload", {})
    if "code" in job:                                       # a Python program; argv holds its text
        with open("/tmp/code.json", "w") as out:
            json.dump({"call": job["code"], "code": argv[0]}, out)
        argv, env = ["/usr/bin/python3", "-B", "/runner.py"], env | {"PYTHONHASHSEED": "0"}
        job = {"patience": 15} | job
    result = run(argv, job.get("stdin", "").encode(), env, job.get("patience", 6))
    if "problem" not in result:
        result["files"] = listing()
    return result


def many(job):
    """The same scene again and again, each time new, with another command."""
    import shutil
    shutil.copytree(HOME, "/tmp/keep", symlinks=True)
    for argv in job["many"]:
        for name in os.listdir(HOME):
            path = os.path.join(HOME, name)
            shutil.rmtree(path, True) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
        shutil.copytree("/tmp/keep", HOME, symlinks=True, dirs_exist_ok=True)
        yield perform(job, argv)


os.umask(0o022)
task = json.load(sys.stdin)
trouble = prepare(task)
if trouble:
    json.dump({"problem": trouble}, sys.stdout)
else:
    json.dump(list(many(task)) if "many" in task else perform(task, task["argv"]), sys.stdout)
