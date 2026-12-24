"""The three questions an investigating agent can ask about a piece of evidence."""

import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import address, capture, silt
from .chain import ChainError, iso
from .dating import Dater, clock, describe, period_of_job, work
from .residue import Search
from .stratum import Job, Session, clip, messages, parse_blob, plausible

SHOWN = 40
WAIT = 45  # seconds a residue call waits before it reports progress


class BadRequest(Exception):
    pass


def moment(text, name):
    try:
        t = datetime.fromisoformat(text)
    except (TypeError, ValueError) as err:
        raise BadRequest(f"{name} must be an ISO 8601 date or time") from err
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def evidence(path):
    p = Path(path)
    if not p.is_absolute():
        raise BadRequest("path must be absolute")
    if not p.exists() or p.is_dir():
        raise BadRequest(f"no such file: {path}")
    return str(p)


def outline(items):
    """The first and last of a long list, and how many there are."""
    if len(items) <= SHOWN:
        return {"total": len(items), "list": items}
    half = SHOWN // 2
    return {"total": len(items), "left_out": len(items) - SHOWN, "list": items[:half] + items[-half:]}


class Investigator:
    def __init__(self, chain, threads):
        self.chain, self.threads = chain, threads
        self.searches = {}
        self.lock = threading.Lock()

    def carve(self, path):
        """Strings and binary structures in any file."""
        warning = self.chain.refresh()
        finds = silt.carve(evidence(path), self.chain, self.threads)
        session, blobs, seeds, wallets, said = Session(), {}, {}, [], []
        for f in sorted(finds, key=lambda f: f["offset"]):
            place = {"offset": f["offset"], "copies": f["count"]}
            if f["kind"] in ("blob", "blob_hex"):
                if not plausible(f["value"], time.time()):
                    continue
                known = blobs.setdefault(f["value"], place)
                if known is not place:
                    known["copies"] += place["copies"]
            elif f["kind"] in ("seed", "seed_hex"):
                known = seeds.setdefault(int(f["value"]), place)
                if known is not place:
                    known["copies"] += place["copies"]
            elif f["kind"] == "address" and (kind := address.kind(f["value"])):
                wallets.append({"address": f["value"], "kind": kind} | place)
            elif f["kind"] == "json":
                said += messages(bytes.fromhex(f["value"]).decode())
        # Jobs first: memory has no order, and a share needs its job.
        for message in sorted(said, key=lambda m: m.get("method") == "submit"):
            session.feed(message)
        dater = Dater(self.chain)
        dater.prefer([(text, place["copies"]) for text, place in blobs.items()], seeds)
        jobs = []
        for text, place in blobs.items():
            job = Job(None, text)
            if found := dater.place(job):
                jobs.append(describe(found, job) | place)
        jobs.sort(key=lambda j: (j["for_block"], j["pool_clock_said"]))
        out = {
            "jobs": outline(jobs),
            "seeds": outline([self.chain.period(h) | seeds[h] for h in sorted(seeds)]),
            "wallets": outline(wallets),
            "pool_logins": [clip(session.login)] if session.login else [],
        }
        if jobs:
            out["miner_was_given_work"] = {
                "first_not_before": jobs[0]["not_before"], "last_not_before": jobs[-1]["not_before"],
            }
        if session.shares:
            out["work"] = work(session.shares, dater)
        if dater.problem and blobs:
            out["undated_blobs"] = outline(
                [{"pool_clock_said": iso(parse_blob(b).template_time)} | p for b, p in blobs.items()]
            )
        return self.finish(out, dater, warning)

    def wire(self, path):
        """Timestamped traffic or logs."""
        warning = self.chain.refresh()
        kind, sessions = capture.read(evidence(path))
        dater = Dater(self.chain)
        dater.prefer([(j.blob, 1) for s in sessions for j in s.jobs if j.blob])
        jobs = [j for s in sessions for j in s.jobs]
        rows = [self.connection(s, dater) for s in sessions]
        out = {
            "read_as": kind,
            "connections": outline(rows),
            "host_clock": clock(jobs, dater),
            "work": work([s for one in sessions for s in one.shares], dater),
        }
        if not sessions:
            out["note"] = (
                "No readable pool traffic. If the miner used TLS, take a memory image of its process "
                "and use carve and residue."
            )
        return self.finish(out, dater, warning)

    def connection(self, session, dater):
        places = [(dater.place(j), j) for j in session.jobs]
        known = [(p, j) for p, j in places if p]
        row = {
            "pool": session.peer, "login": session.login, "agent": session.agent,
            "jobs": len(session.jobs), "jobs_dated": len(known), "shares": len(session.shares),
        }
        if known:
            row["first_job"], row["last_job"] = describe(*known[0]), describe(*known[-1])
        elif claimed := [p for j in session.jobs if (p := period_of_job(self.chain, j)) is not None]:
            row["claimed_periods"] = [self.chain.period(h) for h in sorted(set(claimed))]
        return row

    def finish(self, out, dater, warning):
        notes = dater.notes() + ([warning] if warning else [])
        return out | ({"notes": notes} if notes else {})

    def residue(self, path, after=None, before=None, depth="quick"):
        """RandomX pages in memory, swap or disk images."""
        if depth not in ("quick", "full"):
            raise BadRequest("depth must be quick or full")
        start = moment(after, "after") if after else 0
        end = moment(before, "before") if before else time.time()
        path = evidence(path)
        warning = self.chain.refresh()
        heights = self.chain.periods_between(start, end)
        if not heights:
            raise BadRequest("no RandomX period lies between these times (the first began in Nov 2019)")
        key = (path, start, before, depth)
        with self.lock:
            search = self.searches.get(key)
            if not search:
                for other in self.searches.values():
                    other.stop()  # each search holds 256 MiB per thread
                search = Search(path, self.chain, heights, depth, self.threads)
                self.searches = {key: search}
        search.finished.wait(WAIT)
        if search.error:
            with self.lock:
                self.searches.pop(key, None)
            raise silt.ScanError(search.error)
        out = search.report()
        return out | ({"notes": [warning]} if warning else {})

    def close(self):
        for search in self.searches.values():
            search.stop()


__all__ = ["BadRequest", "ChainError", "Investigator"]
