"""Runs inside the sandbox: one Python program of a miner, after making sure that the call in question
really goes to the function of the piece and not to another one of the same name."""
import builtins
import importlib
import json
import os
import sys

with open("/tmp/code.json") as given:
    job = json.load(given)
os.remove("/tmp/code.json")


def find(path):
    """The object a dotted name stands for, and the class it belongs to, if any."""
    parts, at, thing = path.split("."), len(path.split(".")), builtins
    while at and not hasattr(builtins, parts[0]):
        try:
            thing = importlib.import_module(".".join(parts[:at]))
            break
        except ImportError:
            at -= 1
    owner = None
    for name in parts[at:] if thing is not builtins else parts:
        owner, thing = thing, getattr(thing, name)
    return thing, owner if isinstance(owner, type) else None


target, owner = find(job["call"])


def same(thing):
    own = getattr(thing, "__self__", None)
    if thing is target or getattr(thing, "__func__", None) is target or (
            owner and getattr(thing, "__name__", "") == job["call"].rsplit(".", 1)[-1] and (isinstance(own, owner) or own is owner)):
        return thing
    sys.stderr.write("SWITCHBOARD: this call does not go to " + job["call"])
    sys.stderr.flush()
    os._exit(97)


builtins.__switch__ = same
sys.path[0], sys.argv = "/home/you", ["program.py"]
space = {"__name__": "__main__", "__builtins__": builtins}
code, job = job["code"], {"call": job["call"]}
exec(compile(code, "program.py", "exec"), space)
