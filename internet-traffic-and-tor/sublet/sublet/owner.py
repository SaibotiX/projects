"""The owner's side: identity keys, the leases given out, and who answers at an address now."""
import fcntl, os, re, time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import descriptor, ed25519, jobs, lease as leases, store, tor
from .descriptor import Invalid

KEY_HEADER = b"== ed25519v1-secret: type0 ==\0\0\0"   # the file format of Tor itself
LONGEST = 90 * 24


def utc(when):
    return datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _folder(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", name):
        raise Invalid("an identity name is 1 to 41 lower-case letters, digits and hyphens")
    return store.home() / "identities" / name


def _identity(name):
    folder = _folder(name)
    if not folder.exists():
        raise Invalid(f"no identity called {name}; identity_list shows those that exist")
    return folder, (folder / "hs_ed25519_secret_key").read_bytes()[32:]


@contextmanager
def _ledger(folder):
    """The leases given out, locked, so that two calls never use one serial number."""
    with open(folder / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / "leases.json"
        entries = store.read(path) if path.exists() else []
        yield entries
        store.write(path, entries)


def create(name, import_path=None):
    folder = _folder(name)
    if folder.exists():
        raise Invalid(f"identity {name} exists already")
    if import_path:
        raw = Path(import_path).read_bytes()
        if len(raw) != 96 or raw[:32] != KEY_HEADER:
            raise Invalid("not a Tor hs_ed25519_secret_key file")
        secret = raw[32:]
    else:
        secret = ed25519.expand(os.urandom(32))
    address = descriptor.address(ed25519.public(secret))
    store.write(folder / "hs_ed25519_secret_key", KEY_HEADER + secret)
    return {"name": name, "address": address, "key_file": str(folder / "hs_ed25519_secret_key"),
            "note": "Back this file up offline and never copy it to a host. It is in Tor's own "
                    "format, so an ordinary tor can use it too."}


def _describe(entry):
    return {"serial": entry["serial"], "label": entry["label"], "until": utc(entry["until"]),
            "state": "running" if entry["until"] > time.time() else "over"}


def listing():
    out = []
    for folder in sorted((store.home() / "identities").glob("*")):
        _, secret = _identity(folder.name)
        with _ledger(folder) as entries:
            open_ends = [e["until"] for e in entries
                         if e["until"] > time.time() and e["label"] != "shut"]
            out.append({
                "name": folder.name, "address": descriptor.address(ed25519.public(secret)),
                "leases": [_describe(e) for e in entries],
                "lent_until": utc(max(open_ends)) if open_ends else None})
    return {"identities": out}


def _grant(name, hours, label, start=None):
    folder, secret = _identity(name)
    now = int(time.time())
    begin = now if start is None else start
    until = -(-(begin + hours * 3600) // 3600) * 3600
    if hours < 1 or not now < until <= now + (LONGEST + 1) * 3600:
        raise Invalid(f"a lease lasts at least an hour and ends within {LONGEST} hours from now")
    clock = tor.network()[1]
    with _ledger(folder) as entries:
        serial = len(entries) + 1
        lease = leases.grant(secret, serial, begin, until, clock)
        entries.append({"serial": serial, "label": label, "until": until, "keys": [
            ed25519.public(leases.signing_key(lease, n)).hex() for n in leases.periods(lease)]})
    return lease


def lend(name, ticket, hours, label, save_to, start=None):
    leases.ticket_key(ticket)
    path = Path(save_to).absolute()
    if path.exists():
        raise Invalid(f"{path} exists already; choose a new file")
    if not path.parent.is_dir():
        raise Invalid(f"there is no folder {path.parent}")
    begin = None if start is None else int(datetime.fromisoformat(
        start.replace("Z", "+00:00")).timestamp())
    lease = _grant(name, hours, label, begin)
    text = leases.seal(lease, ticket)
    path.write_text(text)
    first = lease["first"] * lease["length"] * 60 + lease["offset"] * 60
    return {"serial": lease["serial"], "address": lease["address"], "label": label,
            "usable_from": utc(max(first, int(time.time()))), "until": utc(lease["until"]),
            "lease_file": str(path), "bytes": len(text),
            "note": "Only the machine that made the ticket can open this file, so any channel may "
                    "carry it. It outranks every earlier lease of this address."}


def _client():
    return tor.Tor(store.home() / "client", "")


def who_serves(name):
    folder, secret = _identity(name)
    pub = ed25519.public(secret)
    address = descriptor.address(pub)
    with _ledger(folder) as entries:
        known = {key: e for e in entries for key in e["keys"]}
    client = _client()
    try:
        client.bootstrap()
        place = next(p for p in client.places(pub) if p["visited"])
        texts = client.fetch(address, place["relays"])
    finally:
        client.close()
    seen = {}
    for text in texts.values():
        if text:
            found = descriptor.decode(pub, text)
            key = (found["signing_key"].hex(), frozenset(p["enc_key"] for p in found["points"]))
            seen.setdefault(key, []).append(found)
    answers = []
    for (key, points), found in seen.items():
        entry = known.get(key)
        answers.append({
            "signed_by": _describe(entry) if entry else "NOT A LEASE OF YOURS",
            "open": bool(points), "directories": len(found),
            "expires": utc(found[0]["expires"]), "counter": max(f["counter"] for f in found)})
    answers.sort(key=lambda a: -a["counter"])
    if not answers:
        verdict = "Nobody publishes this address now."
    elif any(isinstance(a["signed_by"], str) for a in answers):
        verdict = ("Someone publishes this address without a lease from this ledger. Either an "
                   "ordinary tor runs with the identity key, or the key has leaked. If you did not "
                   "do it, the address is lost: warn its visitors.")
    elif not answers[0]["open"]:
        verdict = "The address is shut: visitors find no way in."
    elif len({a["signed_by"]["serial"] for a in answers}) < len(answers):
        verdict = ("Two sets of ways in appear under one lease. That is normal for a minute after "
                   "a host changes them; if it lasts, the lease runs on two machines.")
    else:
        verdict = f"Lease {answers[0]['signed_by']['serial']} answers."
    return {"address": address, "verdict": verdict, "answers": answers,
            "directories_asked": len(place["relays"])}


def shut(name):
    folder, _ = _identity(name)
    now = time.time()
    with _ledger(folder) as entries:
        ends = [e["until"] for e in entries if e["until"] > now and e["label"] != "shut"]
    if not ends:
        raise Invalid("no lease of this address is running, so there is nothing to shut out")
    lease = _grant(name, max(1, (max(ends) - int(now)) // 3600), "shut")
    return jobs.start(lease, None, None)
