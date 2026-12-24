"""Places mining jobs on the chain, and from there judges the host's clock and the stolen work."""

from collections import Counter
from dataclasses import dataclass

from . import silt
from .chain import PERIOD, ChainError, iso, seed_height
from .stratum import Job, parse_blob

SLACK = 120  # seconds by which a block's own time may differ from when pools handed it out
AGREE = 3  # anchors that must agree before the clock is said to have been changed
PERIOD_LIMIT = 12  # header periods fetched for one evidence file
CHANCE_LIMIT = 3  # how many of them may rest on a single look-alike
SHARE_LIMIT = 2000


@dataclass
class Place:
    """A job was for the block at this height, so it was made after the block before it."""

    height: int
    earliest: int
    replaced: int | None  # time of the block the job was for; None while that is not mined
    proven: bool  # the evidence holds the earlier block's id, not only a claimed height


class Dater:
    def __init__(self, chain):
        self.chain = chain
        self.problem = None  # why the node could not help, if so
        self.foreign = 0  # blobs whose previous block is not on this chain
        self.skipped = 0  # blobs not looked up
        self.placed = {}
        self.periods = set()  # those that prefer() chose

    def prefer(self, blobs, seeds=()):
        """Spends the period limit on the periods that most of these (blob, count) point to, and
        on those in which the seeds found in the same evidence were in use."""
        votes = Counter({height + PERIOD: 1000 for height in seeds})
        for text, count in blobs:
            for start in self.chain.periods_near(parse_blob(text).template_time):
                votes[start] += count
        ranked = votes.most_common(PERIOD_LIMIT)
        self.periods = {start for i, (start, n) in enumerate(ranked) if n > 1 or i < CHANCE_LIMIT}
    def place(self, job: Job):
        blob = parse_blob(job.blob) if job.blob else None
        key = blob.previous_id if blob else job.height
        if key not in self.placed:
            self.placed[key] = self.look_up(blob, job.height)
        return self.placed[key]

    def look_up(self, blob, height):
        if self.problem:
            return None
        try:
            if blob:
                near = set(self.chain.periods_near(blob.template_time))
                if not near <= self.periods:
                    self.skipped += 1
                    return None
                before = self.chain.find(blob.previous_id, blob.template_time)
                if before is None:
                    self.foreign += 1
                    return None
                height = before + 1
            earlier = self.chain.block(height - 1) if height else None
            if not earlier:
                return None
            itself = self.chain.block(height)
        except ChainError as err:
            self.problem = str(err)
            return None
        return Place(height, earlier[1], itself and max(itself[1], earlier[1]), blob is not None)

    def notes(self):
        out = []
        if self.problem:
            out.append(f"Blocks could not be looked up, so dates are missing or coarse. {self.problem}")
        if self.foreign:
            out.append(
                f"{self.foreign} different previous-block ids are not on this Monero chain: chance "
                "look-alikes, abandoned blocks, or another coin."
            )
        if self.skipped:
            out.append(f"{self.skipped} different ids were not looked up; they point to other periods.")
        return out


def describe(place, job):
    out = {
        "for_block": place.height,
        "not_before": iso(place.earliest),
        "replaced_about": iso(place.replaced) if place.replaced else None,
        "proof": "previous block id" if place.proven else "height claimed by the text",
    }
    if job.blob:
        out["pool_clock_said"] = iso(parse_blob(job.blob).template_time)
    return out


def clock(jobs, dater):
    """How far the host's clock was from chain time, in stretches between changes of the clock."""
    anchors = []
    for job in jobs:
        place = dater.place(job) if job.time is not None else None
        if place and place.replaced:
            pool = job.time - parse_blob(job.blob).template_time if job.blob else None
            low, high = job.time - place.replaced - SLACK, job.time - place.earliest + SLACK
            anchors.append((low, high, job.time, pool, place))
    anchors.sort(key=lambda a: a[4].height)  # the true order, whatever the host's clock did
    stretches, doubtful, outliers = [], [], 0
    for anchor in anchors:
        if stretches and overlap([*stretches[-1], anchor]):
            stretches[-1].append(anchor)
            outliers += len(doubtful)
            doubtful = []
            continue
        if doubtful and not overlap([*doubtful, anchor]):
            outliers += len(doubtful)
            doubtful = []
        doubtful.append(anchor)
        if len(doubtful) == AGREE:
            stretches.append(doubtful)
            doubtful = []
    out = [stretch(s) for s in stretches]
    if doubtful:
        out.append(stretch(doubtful) | {"tentative": f"rests on fewer than {AGREE} jobs"})
    return {"stretches": out, "jobs_that_fit_no_stretch": outliers}


def overlap(anchors):
    low, high = max(a[0] for a in anchors), min(a[1] for a in anchors)
    return (low, high) if low <= high else None


def stretch(anchors):
    low, high = overlap(anchors)
    pool = [a[3] for a in anchors if a[3] is not None]
    return {
        "host_time_from": iso(anchors[0][2]),
        "host_time_to": iso(anchors[-1][2]),
        "true_time_from": iso(anchors[0][4].earliest),
        "true_time_to_about": iso(anchors[-1][4].replaced),
        "host_ahead_seconds": {"at_least": round(low), "at_most": round(high)},
        "host_ahead_of_pool_clock_seconds": round(min(pool)) if pool else None,
        "anchors": len(anchors),
        "all_proven": all(a[4].proven for a in anchors),
    }


def work(shares, dater):
    """Recomputes submitted shares: real hashes prove how much work was done for the pool."""
    chain, ready, unknown_job, other_algorithm = dater.chain, [], 0, 0
    for share in shares:
        job = share.job
        if not job or not job.blob or not job.difficulty:
            unknown_job += 1
            continue
        if job.algo not in (None, "rx/0"):
            other_algorithm += 1
            continue
        place = dater.place(job)
        height = place.height if place else job.height
        seed = chain.epochs.get(seed_height(height)) if height else None
        if not seed:
            unknown_job += 1
            continue
        ready.append((share, place, height, seed[0], job.blob[:78] + share.nonce + job.blob[86:]))
    left_out = max(0, len(ready) - SHARE_LIMIT)
    ready = sorted(ready[:SHARE_LIMIT], key=lambda r: r[3])
    digests = silt.hashes([(seed, blob) for _, _, _, seed, blob in ready]) if ready else []
    genuine, hashes, value, times, seen = 0, 0, 0.0, [], set()
    for (share, place, height, _, blob), digest in zip(ready, digests, strict=True):
        top = int.from_bytes(bytes.fromhex(digest)[24:], "little")
        if digest != share.result or blob in seen or top * share.job.difficulty >= 1 << 64:
            continue
        seen.add(blob)
        genuine += 1
        hashes += share.job.difficulty
        try:
            block = None if dater.problem else chain.block(height)
        except ChainError:
            block = None
        if block and value is not None:
            value += share.job.difficulty / block[2] * block[3] / 1e12
        else:
            value = None
        if place:
            times += [place.earliest, place.replaced or place.earliest]
    span = max(times) - min(times) if times else 0
    return {
        "shares_seen": len(shares),
        "shares_proven": genuine,
        "shares_false_or_repeated": len(ready) - genuine,
        "shares_without_their_job": unknown_job,
        "shares_of_another_algorithm": other_algorithm,
        "shares_not_checked": left_out,
        "accepted_by_pool": sum(s.accepted is True for s in shares),
        "hashes_expected": hashes,
        "average_hashrate": round(hashes / span, 1) if span else None,
        "worth_about_xmr": float(f"{value:.3g}") if value and genuine else None,
    }


def period_of_job(chain, job):
    """The seed period a job claims, for use when no block could be looked up."""
    height = seed_height(job.height) if job.height else None
    return height if height in chain.epochs and height % PERIOD == 0 else None
