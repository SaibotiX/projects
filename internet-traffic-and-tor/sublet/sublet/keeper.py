"""One job's process: keeps a leased address published until the lease ends, without any AI.

An unchanged tor builds the ways in, as an Onionbalance backend of the leased address. Tor signs
its own descriptor with a key of its own; this process takes the ways in from it, signs them with
the lease, and uploads the result where visitors of the leased address will look.
"""
import signal, sys, time
from pathlib import Path

from . import descriptor, lease as leases, store, tor
from .owner import utc

REFRESH = 3600       # relays drop a descriptor after three hours
LOOK_BACK = 600      # how often to ask the relays what they really serve
SLOTS = 16           # counters per minute, so a counter tells relays no more than the minute


class Keeper:
    def __init__(self, folder):
        self.folder = Path(folder)
        job = store.read(self.folder / "job.json")
        self.lease, self.port, self.onion_port = job["lease"], job["local_port"], job["onion_port"]
        self.address = self.lease["address"]
        self.pub = descriptor.address_key(self.address)
        self.sent = {}        # period: {"counter", "points", "relays", "at", "texts"}
        self.status = {"until": utc(self.lease["until"]), "serial": self.lease["serial"]}
        self.looked = time.time() - LOOK_BACK + 60
        self.outranked = False

    def report(self, state, **more):
        self.status = {**self.status, "why": None, "state": state, **more}
        store.write(self.folder / "status.json", self.status)

    def _backend(self):
        """The torrc of a service that lets visitors of the leased address in."""
        if self.port is None:
            return ""
        service = self.folder / "tor/service"
        service.mkdir(mode=0o700, parents=True, exist_ok=True)
        (service / "ob_config").write_text(f"MasterOnionAddress {self.address}\n")
        return (f"HiddenServiceDir {service}\nHiddenServiceOnionBalanceInstance 1\n"
                f"HiddenServicePort {self.onion_port} 127.0.0.1:{self.port}\n")

    def _points(self):
        """The ways in that tor holds open now; None until it has some."""
        if self.port is None:
            return []
        name = (self.folder / "tor/service/hostname").read_text().strip()
        try:
            text = self.tor.get("hs/service/desc/id/" + name.removesuffix(".onion"))
            return descriptor.decode(descriptor.address_key(name), text)["points"] or None
        except (tor.TorError, descriptor.Invalid):
            return None

    def _counter(self):
        """Later leases outrank earlier ones; within a lease, later uploads do."""
        path = self.folder / "counter"
        last = int(path.read_text()) if path.exists() else 0
        now = (self.lease["serial"] << 40) + int(time.time()) // 60 * SLOTS
        store.write(path, str(max(now, last + 1)).encode())
        return max(now, last + 1)

    def _publish(self, points):
        for place in self.tor.places(self.pub):
            n, old = place["number"], self.sent.get(place["number"])
            if n not in leases.periods(self.lease):
                continue
            keys = sorted(p["enc_key"] for p in points)
            if old and old["points"] == keys and old["wanted"] == place["relays"] \
                    and time.time() - old["at"] < (REFRESH if old["relays"] else 30):
                continue
            text = descriptor.encode(self.pub, leases.certificate(self.lease, n),
                                     leases.signing_key(self.lease, n), self._counter(), points)
            taken = self.tor.post(self.address, text, place["relays"])
            self.sent[n] = {"points": keys, "wanted": place["relays"], "relays": taken,
                            "at": time.time()}
            if not taken:         # a relay refuses what a newer upload outranks
                return self._look()
        live = {p["number"]: p["visited"] for p in self.tor.places(self.pub)}
        self.sent = {n: s for n, s in self.sent.items() if n in live}
        here = next((s for n, s in self.sent.items() if live[n]), None)
        if here and here["relays"]:
            self.report("shut" if self.port is None else "serving", ways_in=len(points),
                        directories=f"{len(here['relays'])} of {len(here['wanted'])}",
                        published=utc(here["at"]))
        elif self.status.get("state") != "waiting":
            self.report("waiting", why="no relay holds the address for the present period yet")

    def _look(self):
        """Asks the relays for the address, to notice another lease or a copy of this one."""
        place = next(p for p in self.tor.places(self.pub) if p["visited"])
        mine = self.sent.get(place["number"], {"points": None})
        self.looked = time.time()
        texts = [t for t in self.tor.fetch(self.address, place["relays"]).values() if t]
        ours, later, copies = 0, 0, 0
        for text in texts:
            found = descriptor.decode(self.pub, text)
            rank = found["counter"] >> 40
            if sorted(p["enc_key"] for p in found["points"]) == mine["points"]:
                ours += 1
            elif rank > self.lease["serial"]:
                later += 1
            elif rank == self.lease["serial"] and place["number"] in self.sent:
                copies += 1
        self.outranked = later > 0
        seen = (f"at {utc(time.time())} this host's version was at {ours} of "
                f"{len(place['relays'])} directories")
        if copies:
            seen += (f", and {copies} held one from another machine that uses this same lease. If "
                     "that lasts, the lease was copied: tell the owner to grant a new one")
        if self.outranked:
            self.report("outranked", seen=seen, why="the owner has lent the address to a newer "
                        "host or shut it; this job may be stopped")
        else:
            self.report("waiting" if self.status["state"] == "outranked" else self.status["state"],
                        seen=seen)

    def run(self):
        self.report("starting")
        while time.time() < self.lease["until"]:
            try:
                self._serve()
            except (tor.TorError, OSError) as trouble:   # tor died or the network went away
                self.sent = {}
                self.report("waiting", why=f"tor failed and is started again: {trouble}",
                            ways_in=0, directories=None)
                time.sleep(max(0, min(30, self.lease["until"] - time.time())))
        self.report("over", why="the lease has run out")

    def _serve(self):
        self.tor = tor.Tor(self.folder / "tor", self._backend())
        try:
            if (self.tor.clock.length, self.tor.clock.offset) != (
                    self.lease["length"], self.lease["offset"]):
                raise descriptor.Invalid("this lease was made for another Tor network")
            self.tor.bootstrap()
            while time.time() < self.lease["until"]:
                points = self._points()
                if points is not None and not self.outranked:
                    self._publish(points)
                if time.time() - self.looked > LOOK_BACK:
                    self._look()
                time.sleep(max(0, min(5, self.lease["until"] - time.time())))
        finally:
            self.tor.close()


def main():
    keeper = Keeper(sys.argv[1])

    def leave(*_):
        keeper.report("stopped")
        sys.exit(0)
    signal.signal(signal.SIGTERM, leave)
    keeper.run()


if __name__ == "__main__":
    main()
