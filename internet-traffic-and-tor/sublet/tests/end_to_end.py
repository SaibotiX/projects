"""Lends one address to two hosts on a private Tor network and visits it as a stranger would.

    python3 tests/end_to_end.py [--through-the-end]

Takes about four minutes. --through-the-end also waits for the next full hour, when the lease ends,
which crosses several time periods. Uses ports 28600 to 28620 and leaves nothing behind.
"""
import http.server, json, os, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sublet import descriptor, ed25519, lease, tor

STARTED = time.time()


def say(*words):
    print(f"{time.time() - STARTED:6.0f}s", *words, flush=True)


class Agent:
    """A client of the MCP server with a home of its own, as on a machine of its own."""

    def __init__(self, home):
        self.server = subprocess.Popen(
            [sys.executable, "-B", "-m", "sublet.server"], cwd=ROOT, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            env={**os.environ, "SUBLET_HOME": home, "PYTHONDONTWRITEBYTECODE": "1"})
        self.ask("initialize", {})

    def ask(self, method, params):
        self.server.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
        self.server.stdin.flush()
        return json.loads(self.server.stdout.readline())["result"]

    def __call__(self, tool, **arguments):
        result = self.ask("tools/call", {"name": tool, "arguments": arguments})
        assert not result["isError"], result
        return json.loads(result["content"][0]["text"])

    def leave(self):
        for job in self("status")["jobs"]:
            self("stop", job=job["job"])
        self.server.stdin.close()
        self.server.wait()


def site(port, body):
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()


class Visitor:
    """A stranger's tor, unaware of sublet, that forgets what it knew before each visit."""

    def __init__(self, folder):
        self.tor = tor.Tor(folder, socks="127.0.0.1:28620")
        self.tor.bootstrap()

    def visit(self, address, seconds=40):
        time.sleep(11)   # tor delays a NEWNYM that follows another within ten seconds
        self.tor.command("SIGNAL NEWNYM")
        done = subprocess.run(["curl", "-s", "-m", str(seconds), "--socks5-hostname",
                               "127.0.0.1:28620", f"http://{address}/"], capture_output=True)
        return done.stdout.decode() or None

    def expect(self, address, body, tries=4):
        for _ in range(tries):
            got = self.visit(address)
            if got == body:
                return say("a visitor gets", repr(got))
        raise AssertionError(f"expected {body!r}, got {got!r}")


def main():
    base = tempfile.mkdtemp(prefix="sublet-")
    net = subprocess.Popen([sys.executable, "-B", str(ROOT.parents[1] / ".tools/tor/private_net.py"),
                            "--dir", base + "/net", "--port", "28600"], stdout=subprocess.PIPE)
    closing = []
    try:
        assert net.stdout.readline(), "the private network did not start"
        os.environ["SUBLET_PRIVATE_NET"] = base + "/net"
        say("private Tor network is up")
        site(28616, b"host A")
        site(28617, b"host B")
        owner, a, b = (Agent(f"{base}/{who}") for who in ("owner", "a", "b"))
        closing += [owner.leave, a.leave, b.leave]
        visitor = Visitor(base + "/visitor")
        closing.append(visitor.tor.close)

        address = owner("identity_create", name="shop")["address"]
        assert owner("who_serves", name="shop")["answers"] == []

        def lend(host, label, port):
            given = owner("lease_grant", name="shop", ticket=host("ticket_create")["ticket"],
                          hours=1, label=label, save_to=f"{base}/{label}.lease",
                          start=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3540)))
            say("lease", given["serial"], "for", label, "until", given["until"], given["bytes"],
                "bytes")
            up = host("serve", path=f"{base}/{label}.lease", local_port=port)
            say(label, up)
            assert up["state"] == "serving", up
            return up["job"]

        first = lend(a, "host-a", 28616)
        visitor.expect(address, "host A")
        answer = owner("who_serves", name="shop")
        say(answer["verdict"], answer["answers"])
        assert answer["verdict"] == "Lease 1 answers."

        lend(b, "host-b", 28617)
        visitor.expect(address, "host B")
        answer = owner("who_serves", name="shop")
        say(answer["verdict"])
        assert answer["verdict"] == "Lease 2 answers."

        shut = owner("shut", name="shop")
        say("owner", shut)
        assert shut["state"] == "shut", shut
        assert visitor.visit(address) is None and visitor.visit(address) is None
        say("a visitor gets nothing, while both hosts still run")
        answer = owner("who_serves", name="shop")
        say(answer["verdict"])
        assert "shut" in answer["verdict"]
        owner("stop", job=shut["job"])
        a("stop", job=first)

        given = lend(b, "host-b-again", 28617)
        visitor.expect(address, "host B")

        # A cheating host goes on uploading after its lease; Tor itself turns it away.
        secret = ed25519.expand(bytes(32))
        pub = ed25519.public(secret)
        for until, wanted in ((int(time.time()) // 3600 * 3600 + 3600, True),
                              (int(time.time()) // 3600 * 3600, False)):
            place = next(p for p in visitor.tor.places(pub) if p["visited"])
            old = lease.grant(secret, 9, time.time() - 5400, until, visitor.tor.clock)
            old["signatures"] += [""] * (place["number"] + 1 - lease.periods(old).stop)
            if not wanted:     # the owner's own key signs, so only the end date is wrong
                blind = ed25519.blind_secret(secret, place["number"], old["length"])
                old["signatures"][place["number"] - old["first"]] = descriptor.b64(
                    ed25519.sign(blind, lease._body(old, place["number"])))
            text = descriptor.encode(pub, lease.certificate(old, place["number"]),
                                     lease.signing_key(old, place["number"]), 9 << 40, [])
            try:
                taken = visitor.tor.post(descriptor.address(pub), text, place["relays"])
            except tor.TorError as refusal:
                taken = []
                say(refusal)
            say("certificate until", time.strftime("%H:%M", time.gmtime(until)), "is taken by",
                len(taken), "directories")
            assert bool(taken) is wanted

        # The host's tor crashes. The job starts it again without anybody's help.
        folder = Path(base, "b/jobs", given)
        crashed = subprocess.run(["pgrep", "-f", f"{folder}/tor/torrc"], capture_output=True,
                                 text=True, check=True).stdout.split()
        os.kill(int(crashed[0]), signal.SIGKILL)
        time.sleep(35)
        say("after a crash of tor:", b("status")["jobs"][-1])
        visitor.expect(address, "host B")

        # A key that leaked: an ordinary tor runs with it, and no lease was ever given.
        leaked = owner("identity_create", name="leaked")
        service = Path(base, "thief/service")
        service.mkdir(mode=0o700, parents=True)
        os.chmod(service.parent, 0o700)
        shutil.copy(leaked["key_file"], service)
        thief = tor.Tor(service.parent, f"HiddenServiceDir {service}\n"
                                        "HiddenServicePort 80 127.0.0.1:28616\n")
        try:
            thief.bootstrap()
            visitor.expect(leaked["address"], "host A")
            answer = owner("who_serves", name="leaked")
            say(answer["verdict"][:70])
            assert answer["answers"][0]["signed_by"] == "NOT A LEASE OF YOURS"
        finally:
            thief.close()

        if "--through-the-end" in sys.argv:
            until = next(j for j in b("status")["jobs"] if j["job"] == given)["until"]
            while time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(time.time() + 50)) < until:
                visitor.expect(address, "host B")
                states = [(j["job"][-1], j["state"]) for j in b("status")["jobs"]]
                say(states)
                time.sleep(45)
            assert ("2", "outranked") in states, states
            time.sleep(60)
            state = next(j for j in b("status")["jobs"] if j["job"] == given)
            say(state)
            assert state["state"] == "over" and visitor.visit(address) is None
            say("the lease is over and a visitor gets nothing")
        say("all of it worked")
    finally:
        for close in reversed(closing):
            close()
        net.send_signal(signal.SIGTERM)
        net.wait()
        shutil.rmtree(base)


if __name__ == "__main__":
    main()
