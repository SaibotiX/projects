"""Runs vendor/silt, the native evidence scanner."""

import json
import subprocess
from pathlib import Path

SILT = Path(__file__).resolve().parent.parent / "vendor" / "silt"


class ScanError(Exception):
    pass


def command(*args):
    if not SILT.exists():
        raise ScanError(f"{SILT} is missing: run build.sh once")
    return [str(SILT), *map(str, args)]


def run(args, lines):
    done = subprocess.run(command(*args), input="\n".join(lines), capture_output=True, text=True)
    if done.returncode:
        raise ScanError(done.stderr.strip() or f"silt ended with {done.returncode}")
    return done.stdout.splitlines()


def seed_lines(chain, heights):
    return [f"{h} {chain.epochs[h][0]}" for h in heights]


def carve(path, chain, threads):
    lines = run(["carve", path, threads], seed_lines(chain, chain.epochs))
    return [json.loads(line) for line in lines]


def hashes(pairs):
    """RandomX hashes, as hex, of (seed hex, blob hex) pairs."""
    return run(["hash"], [f"{seed} {blob}" for seed, blob in pairs])
