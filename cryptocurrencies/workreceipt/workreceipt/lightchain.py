"""A header chain verified here, so that no node has to be believed.

Trust enters once, at the anchor: a block that every configured node agrees on (or that the human
pinned), with the timestamps and cumulative difficulties of the 735 blocks up to it. Each later
block must link to a verified one, carry a timestamp the network would accept, and have a RandomX
hash that meets the difficulty computed here from its own ancestors. Nodes only deliver bytes.
"""
import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import chain
from .node import Node, NodeError
from .randomx import Hasher

# Below these, a chain claiming to be this network is fake: honest difficulty has been far higher
# for years. Regtest and private chains have no floor.
DIFFICULTY_FLOOR = {"mainnet": 10**11, "stagenet": 10**4, "testnet": 10**4}


class ChainError(RuntimeError):
    pass


@dataclass
class Rec:
    height: int
    hash: bytes
    prev: bytes
    timestamp: int
    cumulative: int
    difficulty: int
    reward: int = 0
    txs: tuple[bytes, ...] = ()


@dataclass
class NodeView:
    url: str
    tip: bytes | None = None
    claimed_height: int | None = None
    problem: str | None = None
    rejected: bool = False


@dataclass
class Config:
    nodes: list[str]
    home: str
    fixed_difficulty: int | None = None
    anchor_depth: int = 30
    min_difficulty: int | None = None
    workers: int = 4
    now: callable = field(default=time.time)


class LightChain:
    def __init__(self, config: Config, hasher: Hasher | None = None):
        if not config.nodes:
            raise ChainError("no node configured")
        self.config = config
        self.nodes = [Node(u) for u in config.nodes]
        self.hasher = hasher or Hasher()
        os.makedirs(config.home, exist_ok=True)
        self.db = sqlite3.connect(os.path.join(config.home, "headers.sqlite"),
                                  check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS headers (hash BLOB PRIMARY KEY, height INT, "
                        "prev BLOB, timestamp INT, cumulative TEXT, difficulty TEXT, reward INT, "
                        "txs BLOB)")
        self.db.execute("CREATE TABLE IF NOT EXISTS anchor (body TEXT)")
        self.recs: dict[bytes, Rec] = {}
        self.anchor: dict | None = None
        self.views = [NodeView(n.url) for n in self.nodes]
        self._load()

    # --- persistence ---------------------------------------------------------------------------

    def _load(self) -> None:
        row = self.db.execute("SELECT body FROM anchor").fetchone()
        if not row:
            return
        self.anchor = json.loads(row[0])
        for w in self.anchor["window"]:
            r = Rec(w["height"], bytes.fromhex(w["hash"]), bytes.fromhex(w["prev"]),
                    w["timestamp"], int(w["cumulative"]), int(w["difficulty"]))
            self.recs[r.hash] = r
        for h, height, prev, ts, cum, diff, reward, txs in self.db.execute(
                "SELECT * FROM headers"):
            self.recs[h] = Rec(height, h, prev, ts, int(cum), int(diff), reward,
                               tuple(txs[i:i + 32] for i in range(0, len(txs), 32)))

    def _save(self, r: Rec) -> None:
        self.db.execute("INSERT OR REPLACE INTO headers VALUES (?,?,?,?,?,?,?,?)",
                        (r.hash, r.height, r.prev, r.timestamp, str(r.cumulative),
                         str(r.difficulty), r.reward, b"".join(r.txs)))

    # --- the anchor ----------------------------------------------------------------------------

    def network(self) -> str:
        kinds = set()
        for node in self.nodes:
            try:
                info = node.call("get_info")
            except NodeError:
                continue
            kinds.add("regtest" if info.get("nettype") == "fakechain" else info.get("nettype"))
        if len(kinds) != 1:
            raise ChainError(f"configured nodes are unreachable or on different networks: {kinds}")
        return kinds.pop()

    def establish_anchor(self, height: int | None = None, pinned_hash: str | None = None,
                         below: int | None = None) -> dict:
        """below: a height the anchor must lie under, such as that of a payment to check."""
        network = self.network()
        tips = []
        for node, view in zip(self.nodes, self.views):
            try:
                tips.append(node.height() - 1)
            except NodeError as error:
                view.problem = str(error)
        if not tips:
            raise ChainError("no configured node answers")
        if height is None:
            height = max(1, min(tips) - self.config.anchor_depth)
            if below is not None:
                height = max(1, min(height, below - 1))
        if not pinned_hash:
            height = self._last_common(height)
        start = max(0, height - chain.DIFFICULTY_BLOCKS + 1)
        candidates, agreeing = [], []
        for node in self.nodes:
            try:
                headers = node.headers(start, height)
            except NodeError:
                continue
            claim = [(h["hash"], h["prev_hash"], int(h["timestamp"]),
                      int(h["cumulative_difficulty"]) + (int(h.get("cumulative_difficulty_top64")
                                                              or 0) << 64),
                      int(h["difficulty"]) + (int(h.get("difficulty_top64") or 0) << 64))
                     for h in headers]
            if candidates and [c[:3] for c in claim] != [c[:3] for c in candidates[0]]:
                raise ChainError(f"nodes disagree about blocks {start}..{height}; pin a hash "
                                 f"you trust with the anchor tool, or remove the liar")
            candidates.append(claim)
            agreeing.append(node.url)
        if not candidates or len(candidates[0]) != height - start + 1:
            raise ChainError("no node delivered the anchor window")
        if pinned_hash and candidates[0][-1][0] != pinned_hash.lower():
            raise ChainError(f"the nodes say block {height} is {candidates[0][-1][0]}, not the "
                             f"pinned hash")
        # Difficulty is not in the block, so nodes may claim different values for the same
        # blocks. Understating is the attack; overstating fails the work check. Take the
        # highest claim whose work checks out.
        candidates.sort(key=lambda c: c[-1][3], reverse=True)
        claims, problems = None, []
        for candidate in candidates:
            try:
                self._check_window(start, candidate, network)
                claims = candidate
                break
            except ChainError as error:
                problems.append(str(error))
        if claims is None:
            raise ChainError(f"no node's anchor window checks out: {problems}")
        window = [{"height": start + i, "hash": c[0], "prev": c[1], "timestamp": c[2],
                   "cumulative": str(c[3]), "difficulty": str(c[4])}
                  for i, c in enumerate(claims)]
        self.anchor = {"network": network, "height": height, "hash": claims[-1][0],
                       "trusted_because": ("pinned by the caller" if pinned_hash else
                                           f"{len(agreeing)} of {len(self.nodes)} configured "
                                           f"nodes agreed"),
                       "nodes": agreeing, "established": int(self.config.now()),
                       "window": window}
        self.db.execute("DELETE FROM anchor")
        self.db.execute("DELETE FROM headers")
        self.db.execute("INSERT INTO anchor VALUES (?)", (json.dumps(self.anchor),))
        self.db.commit()
        self.recs = {}
        self._load()
        return self.anchor_summary()

    def _last_common(self, height: int) -> int:
        """The highest block at or below height on which every answering node agrees. Above it
        someone lies or a fork is open; the anchor must not take sides."""
        start = max(0, height - 999)
        columns = []
        for node in self.nodes:
            try:
                columns.append([h["hash"] for h in node.headers(start, height)])
            except NodeError:
                continue
        for i in range(height - start, -1, -1):
            if len({c[i] for c in columns if len(c) > i}) == 1:
                return start + i
        raise ChainError(f"the nodes share no block between {start} and {height}; pin one")

    def _check_window(self, start: int, claims: list, network: str) -> None:
        """Authenticate the window from block bytes and check its claimed difficulties: every
        RandomX hash must meet its claim, and the hashes must use their whole allowed range."""
        node = self._first_answering()
        blobs = self._blobs(node, list(range(start, start + len(claims))))
        ids = {}
        for i, (claim, blob) in enumerate(zip(claims, blobs)):
            block = chain.Block.parse(blob)
            if block.id.hex() != claim[0] or block.prev.hex() != claim[1]:
                raise ChainError(f"block {start + i} does not hash to what the nodes claim")
            if i and claim[1] != claims[i - 1][0]:
                raise ChainError(f"block {start + i} does not link to block {start + i - 1}")
            ids[start + i] = block.id
        ratios = []
        for i, (claim, blob) in enumerate(zip(claims, blobs)):
            block = chain.Block.parse(blob)
            if block.major < chain.RANDOMX_MAJOR_VERSION:
                continue
            want = self.config.fixed_difficulty or claim[4]
            if i and self.config.fixed_difficulty is None and claim[3] - claims[i - 1][3] != want:
                raise ChainError(f"block {start + i}: cumulative difficulty does not add up")
            pow_hash = self.hasher.hash(self._seed(start + i, ids, node), block.hashing_blob)
            if not chain.meets(pow_hash, want):
                raise ChainError(f"block {start + i} does not carry its claimed work")
            ratios.append(chain.hash_ratio(pow_hash, want))
        if len(ratios) >= 100 and max(ratios) < 0.5:
            raise ChainError("the anchor window's difficulties are understated: its hashes are "
                             "all far below what the claimed difficulty allows")
        floor = self.config.min_difficulty
        if floor is None:
            floor = DIFFICULTY_FLOOR.get(network, 1)
        if claims[-1][4] < floor and not self.config.fixed_difficulty:
            raise ChainError(f"difficulty {claims[-1][4]} is below {floor}, impossible for a real "
                             f"{network} chain")

    def _seed(self, height: int, known: dict, node: Node, parent: Rec | None = None) -> bytes:
        sh = chain.seed_height(height)
        if parent is not None:
            r = parent
            while r.height > sh and r.prev in self.recs:
                r = self.recs[r.prev]
            if r.height == sh:
                return r.hash
        if sh in known:
            return known[sh]
        # Older than anything verified: the seed only selects the hash function, so a wrong one
        # cannot make forged work pass; it can only make honest blocks fail.
        known[sh] = bytes.fromhex(node.call("get_block_header_by_height",
                                            height=sh)["block_header"]["hash"])
        return known[sh]

    def anchor_summary(self) -> dict | None:
        if not self.anchor:
            return None
        return {k: self.anchor[k] for k in ("network", "height", "hash", "trusted_because",
                                            "established")}

    # --- syncing -------------------------------------------------------------------------------

    def _first_answering(self) -> Node:
        for node in self.nodes:
            try:
                node.height()
                return node
            except NodeError:
                continue
        raise ChainError("no configured node answers")

    def _blobs(self, node: Node, heights: list[int]) -> list[bytes]:
        with ThreadPoolExecutor(self.config.workers) as pool:
            return list(pool.map(node.block_blob, heights))

    def ancestors(self, r: Rec, count: int) -> list[Rec]:
        """r and up to count - 1 of its ancestors, oldest first."""
        out = [r]
        while len(out) < count and out[-1].prev in self.recs:
            out.append(self.recs[out[-1].prev])
        return out[::-1]

    def descends(self, r: Rec, ancestor: Rec) -> bool:
        while r.height > ancestor.height and r.prev in self.recs:
            r = self.recs[r.prev]
        return r.hash == ancestor.hash

    def required_difficulty(self, parent: Rec) -> int:
        if self.config.fixed_difficulty:
            return self.config.fixed_difficulty
        window = self.ancestors(parent, chain.DIFFICULTY_BLOCKS)
        if len(window) < chain.DIFFICULTY_BLOCKS and window[0].height > 0:
            raise ChainError("not enough verified history to compute the difficulty")
        return chain.next_difficulty([w.timestamp for w in window],
                                     [w.cumulative for w in window])

    def verify_block(self, blob: bytes, height: int, seeds: dict, node: Node) -> Rec:
        block = chain.Block.parse(blob)
        if block.id in self.recs:
            return self.recs[block.id]
        parent = self.recs.get(block.prev)
        if parent is None or parent.height != height - 1:
            raise ChainError(f"block {height} does not extend the verified chain")
        if parent.height < self.anchor["height"] and parent.hash != bytes.fromhex(
                self.anchor["hash"]):
            raise ChainError(f"block {height} forks off below the anchor")
        if block.major < chain.RANDOMX_MAJOR_VERSION:
            raise ChainError(f"block {height} is not a RandomX block")
        recent = self.ancestors(parent, chain.TIMESTAMP_WINDOW)
        if len(recent) >= chain.TIMESTAMP_WINDOW and block.timestamp < chain.median(
                [r.timestamp for r in recent]):
            raise ChainError(f"block {height} has a timestamp below the median of the last 60")
        if block.timestamp > self.config.now() + chain.FUTURE_TIME_LIMIT:
            raise ChainError(f"block {height} has a timestamp more than two hours ahead")
        difficulty = self.required_difficulty(parent)
        if not chain.meets(self.hasher.hash(self._seed(height, seeds, node, parent),
                                            block.hashing_blob),
                           difficulty):
            raise ChainError(f"block {height} does not carry the work its difficulty "
                             f"{difficulty} requires")
        r = Rec(height, block.id, block.prev, block.timestamp, parent.cumulative + difficulty,
                difficulty, block.reward, block.tx_hashes)
        self.recs[r.hash] = r
        self._save(r)
        return r

    def sync(self) -> None:
        if not self.anchor:
            self.establish_anchor()
        anchor_rec = self.recs[bytes.fromhex(self.anchor["hash"])]
        for node, view in zip(self.nodes, self.views):
            view.problem, view.rejected, view.tip = None, False, None
            try:
                self._sync_node(node, view, anchor_rec)
            except NodeError as error:
                view.problem = str(error)
            except (ChainError, ValueError) as error:
                view.problem, view.rejected = str(error), True
            self.db.commit()

    def _sync_node(self, node: Node, view: NodeView, anchor_rec: Rec) -> None:
        view.tip = anchor_rec.hash
        top = node.height() - 1
        view.claimed_height = top
        if top <= anchor_rec.height:
            return
        claimed = node.headers(anchor_rec.height + 1, top)
        if claimed and claimed[0]["prev_hash"] != anchor_rec.hash.hex():
            raise ChainError("this node's chain does not contain the anchor block")
        todo = [h["height"] for h in claimed if bytes.fromhex(h["hash"]) not in self.recs]
        known = {h["height"]: bytes.fromhex(h["hash"]) for h in claimed}
        seeds = {}
        for i in range(0, len(todo), 64):
            batch = todo[i:i + 64]
            for height, blob in zip(batch, self._blobs(node, batch)):
                rec = self.verify_block(blob, height, seeds, node)
                known[height] = rec.hash
                view.tip = rec.hash
        # The tip is the highest claimed block we hold, walked from verified links only.
        for height in range(top, anchor_rec.height, -1):
            h = known.get(height)
            if h in self.recs:
                view.tip = h
                break
        else:
            view.tip = anchor_rec.hash
        if not self.descends(self.recs[view.tip], anchor_rec):
            raise ChainError("this node's tip does not descend from the anchor")

    # --- reading the verified chain ------------------------------------------------------------

    def best_tip(self) -> Rec:
        tips = [self.recs[v.tip] for v in self.views if v.tip in self.recs]
        if not tips:
            raise ChainError("no node delivered a verified chain")
        return max(tips, key=lambda r: (r.cumulative, -r.height))

    def main_chain(self, tip: Rec) -> dict[int, Rec]:
        anchor_height = self.anchor["height"]
        out, r = {}, tip
        while r.height > anchor_height:
            out[r.height] = r
            r = self.recs[r.prev]
        return out

    def node_report(self, best: Rec | None) -> list[dict]:
        out = []
        for v in self.views:
            entry = {"url": v.url, "claimed_top": v.claimed_height}
            if v.tip in self.recs:
                tip = self.recs[v.tip]
                entry["verified_top"] = tip.height
                if best is not None:
                    entry["on_best_chain"] = self.descends(best, tip)
            if v.problem:
                entry["rejected" if v.rejected else "unreachable"] = v.problem
            out.append(entry)
        return out
