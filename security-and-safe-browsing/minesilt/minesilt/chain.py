"""What the Monero chain says about time: RandomX seed periods and block headers.

The seed table ships with the product, so dating by seed needs no network. Finer dating needs
headers, and those are always fetched for a whole seed period of 2048 blocks: the node learns which
three days are of interest, never which block was found in the evidence.
"""

import json
import os
import threading
import time
import urllib.request
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path

PERIOD = 2048  # blocks that share one RandomX seed
LAG = 64  # a seed comes into use this many blocks after it was mined
BLOCK_SECONDS = 120
SETTLED = 20  # blocks deep enough to be treated as final
HERE = Path(__file__).resolve().parent


class ChainError(Exception):
    pass


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_height(height):
    """The height of the block whose id is the RandomX key for a block at this height."""
    return (height - LAG - 1) // PERIOD * PERIOD


class Chain:
    def __init__(self, node, epochs=HERE / "epochs.json", cache=HERE.parent / "cache"):
        self.node = node.rstrip("/") if node else None
        self.cache = Path(cache)
        self.epochs = {h: (i, t) for h, i, t in json.loads(Path(epochs).read_text())}
        self.newer = self.cache / "epochs.json"
        if self.newer.exists():
            self.epochs |= {h: (i, t) for h, i, t in json.loads(self.newer.read_text())}
        self.periods = {}
        self.lock = threading.RLock()

    def rpc(self, method, params):
        if not self.node:
            raise ChainError("no node is set (MINESILT_NODE)")
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        request = urllib.request.Request(
            self.node + "/json_rpc", body.encode(), {"Content-Type": "application/json"}
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=30) as reply:
                    answer = json.load(reply)
                break
            except (OSError, ValueError) as err:
                if attempt == 2:
                    raise ChainError(f"node {self.node}: {err}") from err
                time.sleep(1 + attempt)
        if "error" in answer:
            raise ChainError(f"node {self.node}: {answer['error'].get('message')}")
        return answer["result"]

    def save(self, path, value):
        self.cache.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(value))
        os.replace(part, path)

    def refresh(self):
        """Adds seeds mined since the table was made. Returns a warning, or None."""
        with self.lock:
            newest = max(self.epochs)
            age = time.time() - self.epochs[newest][1]
            if age < PERIOD * BLOCK_SECONDS:
                return None
            try:
                tip = self.rpc("get_last_block_header", {})["block_header"]["height"]
                for height in range(newest + PERIOD, tip - SETTLED, PERIOD):
                    block = self.rpc("get_block_header_by_height", {"height": height})
                    block = block["block_header"]
                    self.epochs[height] = (block["hash"], block["timestamp"])
                self.save(self.newer, [[h, *v] for h, v in sorted(self.epochs.items())])
            except ChainError as err:
                return f"seeds after {iso(self.epochs[newest][1])} are unknown: {err}"
        return None

    def period(self, height):
        """When the seed mined at this height could be known and was in use."""
        block_id, mined = self.epochs[height]
        following = self.epochs.get(height + PERIOD)
        lag = LAG * BLOCK_SECONDS
        return {
            "seed_height": height,
            "not_before": iso(mined),
            "in_use_from_about": iso(mined + lag),
            "in_use_until_about": iso(following[1] + lag) if following else None,
            "seed_hash": block_id,
        }

    def periods_between(self, after, before):
        """Seed heights in use at some moment between two unix times, newest first."""
        lag = LAG * BLOCK_SECONDS
        out = []
        for height, (_, mined) in self.epochs.items():
            following = self.epochs.get(height + PERIOD)
            ended = following[1] + lag if following else float("inf")
            if mined <= before and ended >= after:
                out.append(height)
        return sorted(out, reverse=True)

    def headers(self, start):
        """[id, time, difficulty, reward] of the blocks start .. start + 2047, as far as mined."""
        with self.lock:
            if start in self.periods:
                return self.periods[start]
            path = self.cache / f"{start}.json"
            if path.exists():
                self.periods[start] = json.loads(path.read_text())
                return self.periods[start]
            tip = self.rpc("get_last_block_header", {})["block_header"]["height"]
            rows, previous = [], None
            for first in range(start, min(start + PERIOD, tip + 1), 512):
                last = min(first + 511, start + PERIOD - 1, tip)
                span = {"start_height": first, "end_height": last}
                for b in self.rpc("get_block_headers_range", span)["headers"]:
                    if previous and b["prev_hash"] != previous:
                        raise ChainError("the node's headers do not form a chain")
                    previous = b["hash"]
                    rows.append([b["hash"], b["timestamp"], b["difficulty"], b["reward"]])
            if not rows or (start in self.epochs and rows[0][0] != self.epochs[start][0]):
                raise ChainError("the node is on another chain than the seed table")
            if len(rows) == PERIOD and start + PERIOD + SETTLED < tip:
                self.save(path, rows)
            self.periods[start] = rows
            return rows

    def block(self, height):
        """[id, time, difficulty, reward], or None if it is not mined yet."""
        start = height // PERIOD * PERIOD
        if start not in self.epochs and start - PERIOD not in self.epochs:
            return None
        rows = self.headers(start)
        return rows[height - start] if height - start < len(rows) else None

    def periods_near(self, ts):
        """Starts of the block periods that a block mined about this time can be in."""
        starts = sorted(self.epochs)
        times = [self.epochs[h][1] for h in starts]
        near = {bisect_right(times, t) - 1 for t in (ts - 7200, ts, ts + 7200)}
        return [starts[i] for i in sorted(near) if i >= 0]

    def find(self, block_id, ts):
        """Height of the block with this id, mined about ts, or None if the chain has none."""
        for start in self.periods_near(ts):
            for i, row in enumerate(self.headers(start)):
                if row[0] == block_id:
                    return start + i
        return None
