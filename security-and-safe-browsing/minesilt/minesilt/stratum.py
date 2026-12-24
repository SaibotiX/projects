"""Reads the miners' pool protocol: mining blobs, and login, job and submit messages."""

import json
import re
from dataclasses import dataclass, field

CLIP = 160  # text taken from evidence is written by the intruder; keep it short


def clip(value):
    text = value if isinstance(value, str) else json.dumps(value)
    return "".join(c if c.isprintable() else "?" for c in text[:CLIP])


@dataclass
class Blob:
    """The fields of a mining blob that carry time. Their layout is fixed by consensus."""

    template_time: int
    previous_id: str


def parse_blob(text):
    try:
        raw = bytes.fromhex(text)
    except (ValueError, TypeError):
        return None
    if len(raw) < 76 or not all(b & 0x80 for b in raw[2:6]) or raw[6] & 0x80:
        return None
    when = sum((b & 0x7F) << (7 * i) for i, b in enumerate(raw[2:7]))
    return Blob(when, raw[7:39].hex())


# When each block version began. A blob of the wrong version for its time is a chance look-alike.
VERSIONS = ((1574884517, 12), (1602892800, 13), (1602979200, 14), (1660348800, 15), (1660435200, 16))


def plausible(text, now):
    """Whether random bytes that look like a blob also agree with Monero's history."""
    raw, when = bytes.fromhex(text), parse_blob(text).template_time
    if when > now + 7200:
        return False
    day = 86400
    allowed = {v for t, v in VERSIONS if t - day <= when}
    allowed -= {v for (_, v), (t, _) in zip(VERSIONS, VERSIONS[1:], strict=False) if when > t + day}
    return raw[0] in allowed or (raw[0] > VERSIONS[-1][1] and VERSIONS[-1][1] in allowed)


@dataclass
class Job:
    time: float | None
    blob: str | None
    job_id: str | None = None
    difficulty: int | None = None
    height: int | None = None  # as the pool or log claims it
    algo: str | None = None


@dataclass
class Share:
    time: float | None
    job: Job | None
    nonce: str
    result: str
    message_id: object = None
    accepted: bool | None = None


@dataclass
class Session:
    """One connection, or one file, between a miner and its pool."""

    peer: str | None = None
    login: str | None = None
    agent: str | None = None
    jobs: list = field(default_factory=list)
    shares: list = field(default_factory=list)
    by_id: dict = field(default_factory=dict)

    def feed(self, message, time=None):
        method, params = message.get("method"), message.get("params")
        result = message.get("result")
        if isinstance(result, dict):
            if isinstance(result.get("job"), dict):
                self.add_job(result["job"], time)
        if method == "job" and isinstance(params, dict):
            self.add_job(params, time)
        elif method == "login" and isinstance(params, dict):
            self.login = clip(params.get("login", ""))
            self.agent = clip(params.get("agent", ""))
        elif method == "submit" and isinstance(params, dict):
            nonce, digest = params.get("nonce"), params.get("result")
            if is_hex(nonce, 4) and is_hex(digest, 32):
                job = self.by_id.get(str(params.get("job_id")))
                self.shares.append(Share(time, job, nonce, digest.lower(), message.get("id")))
        elif method is None and "id" in message:
            for share in reversed(self.shares[-64:]):
                if share.message_id == message["id"] and share.accepted is None:
                    good = isinstance(result, dict) and result.get("status") == "OK"
                    share.accepted = good and not message.get("error")
                    break

    def add_job(self, params, time):
        blob, height = params.get("blob"), params.get("height")
        if not isinstance(blob, str) or not parse_blob(blob):
            return
        job = Job(
            time,
            blob.lower(),
            str(params.get("job_id")),
            difficulty(params.get("target")),
            height if isinstance(height, int) and 0 < height < 1 << 40 else None,
            params.get("algo") if isinstance(params.get("algo"), str) else None,
        )
        self.jobs.append(job)
        self.by_id[job.job_id] = job


def is_hex(text, size):
    return isinstance(text, str) and re.fullmatch(r"[0-9a-fA-F]{%d}" % (2 * size), text) is not None


def difficulty(target):
    """Pools send the target as 4 or 8 little-endian bytes."""
    for size in (4, 8):
        if is_hex(target, size):
            value = int.from_bytes(bytes.fromhex(target), "little")
            return ((1 << 8 * size) - 1) // value if value else None
    return None


def messages(text):
    """JSON objects on one line of text, whatever stands before or after them."""
    decoder, at = json.JSONDecoder(), text.find("{")
    while at >= 0:
        try:
            value, end = decoder.raw_decode(text, at)  # an object, since text[at] is "{"
            yield value
        except (ValueError, RecursionError):
            end = at + 1
        at = text.find("{", end)
