"""A street to try everything in: a private Tor network, a private Monero chain with worthless coins, and
four small sites whose lights the person at the controls can switch. None of it touches the live networks.
"""

import base64
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import coins, indoors, keys, pages
from .porch import Porch, serve
from .store import DAY, Store

TOOLS = Path(__file__).resolve().parents[3] / ".tools"
MONERO = Path(os.environ.get("MONERO_DIR") or TOOLS / "monero")
TOR = Path(os.environ.get("TOR_DIR") or TOOLS / "tor")
PORCH, STAGE, INDOORS, SITES, NOBODY = 28750, 28751, 28752, 28757, 28758
NODE, TOY = 28760, 28763
NET, LOOK = 28765, 28779  # the network takes thirteen ports from NET on
HOUSES = (  # name, what it is, how it starts
    ("The Tuesday Radio Log", "Notes on old radio plays, every Tuesday", "shut"),
    ("Harbour Weather", "Wind and tide, measured on a balcony", "lit"),
    ("Paper Bird Library", "Folding patterns, scanned by hand", "dark"),
    ("Choir Room", "Sheet music for the members of a choir", "locked"),
)


class Street:
    def __init__(self):
        # Tor wants folders that only their owner can read, and sockets; the drive with the project has
        # neither, so Tor's few megabytes live in memory and everything bigger beside the program.
        data = Path(__file__).resolve().parent.parent / "data"
        data.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="street-", dir=os.environ.get("TMPDIR", data)))
        self.tor = Path(tempfile.mkdtemp(prefix="porchlight-", dir=os.environ.get("PORCHLIGHT_TOR", "/dev/shm")))
        self.children, self.news, self.sites = [], [], []
        self.onion = self.toy = self.control = None
        self._purse = threading.Lock()
        for name, about, state in HOUSES:
            self.sites.append({"name": name, "about": about, "state": state, "key": keys.SiteKey.new()})

    def tell(self, text):
        self.news.append(text)
        print(text, flush=True)

    def run(self, name, *arguments, env=None):
        with open(self.root / f"{name}.out", "wb") as out:
            child = subprocess.Popen([str(part) for part in arguments], stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=out, env=env, start_new_session=True)
        self.children.append(child)
        return child

    def close(self):
        for child in reversed(self.children):
            child.terminate()
        for child in self.children:
            try:
                child.wait(30)
            except subprocess.TimeoutExpired:
                child.kill()
        for folder in (self.root, self.tor):
            shutil.rmtree(folder, ignore_errors=True)

    # Money

    def open_money(self):
        self.run("node", MONERO / "monerod", "--regtest", "--offline", "--fixed-difficulty", 1, "--data-dir",
                 self.root / "chain", "--no-zmq", "--non-interactive", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port",
                 NODE, "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", NODE + 1, "--log-level", 0)
        self.wait(lambda: coins.call(("127.0.0.1", NODE), "get_info"))
        (self.root / "toy").mkdir()
        self.run("toy-rpc", MONERO / "monero-wallet-rpc", "--daemon-address", f"127.0.0.1:{NODE}",
                 "--trusted-daemon", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", TOY, "--disable-rpc-login",
                 "--wallet-dir", self.root / "toy", "--log-level", 0, "--log-file", self.root / "toy.log",
                 "--allow-mismatched-daemon-version")
        self.wait(lambda: self._toy("get_version"))
        self._toy("create_wallet", filename="toy", password="", language="English")
        self.toy = self._toy("get_address")["address"]
        for _ in range(8):
            self.mine()
        return coins.Purses(("127.0.0.1", NODE))

    def _toy(self, method, **params):
        return coins.call(("127.0.0.1", TOY), method, **params)

    def mine(self, blocks=10):
        """Ten blocks let coins that arrived move on. More in one call can take longer than a call may."""
        coins.call(("127.0.0.1", NODE), "generateblocks", amount_of_blocks=blocks, wallet_address=self.toy)

    def balance(self):
        with self._purse:
            self._toy("refresh")
            return self._toy("get_balance")["unlocked_balance"]

    def pay(self, address, units):
        with self._purse:
            self._toy("refresh")
            sent = self._toy("transfer", destinations=[{"address": address, "amount": units}])["tx_hash"]
            self._settle(sent)

    def restore(self, words):
        """What an ordinary wallet does with 25 words, then everything in it goes to the toy wallet."""
        with self._purse:
            self._toy("close_wallet")
            try:
                self._toy("restore_deterministic_wallet", filename=f"found-{secrets.token_hex(4)}", password="",
                          seed=words, restore_height=0)
                self._toy("refresh")
                held = self._toy("get_balance")
                if not held["unlocked_balance"]:
                    raise keys.Mistake("This purse is empty." if not held["balance"] else
                                       "These coins are still tied up. Mine blocks first.")
                sent = self._toy("sweep_all", address=self.toy)["tx_hash_list"][0]
            finally:
                self._toy("open_wallet", filename="toy", password="")
            self._settle(sent)
            return held["unlocked_balance"]

    def _settle(self, payment):
        for _ in range(30):
            self.mine(1)
            held = coins._post(("127.0.0.1", NODE), "/get_transactions", {"txs_hashes": [payment]})
            if not held["txs"][0]["in_pool"]:
                return
            time.sleep(0.5)
        raise coins.MoneyError("the payment did not get into a block")

    @staticmethod
    def wait(ready, seconds=90):
        until = time.monotonic() + seconds
        while True:
            try:
                return ready()
            except (coins.MoneyError, OSError):
                if time.monotonic() > until:
                    raise
                time.sleep(0.4)

    # Tor

    def open_tor(self):
        env = {**os.environ, "LD_LIBRARY_PATH": str(TOR)}
        net, line = None, ""
        while not line.startswith("{"):
            if net is None or net.poll() is not None:
                if net:
                    self.tell(f"The private Tor network stopped and is started again. {line.strip()}")
                    logs = sorted((self.tor / "net").glob("*/log"))
                    self.tell("\n".join(f"{log.parent.name}: {log.read_text().splitlines()[-1:]}" for log in logs))
                    shutil.rmtree(self.tor / "net")
                    time.sleep(5)
                net = self.run("net", sys.executable, TOR / "private_net.py", "--dir", self.tor / "net",
                               "--port", NET, "--onion", PORCH, "--timeout", 1200)
            time.sleep(0.5)
            line = (self.root / "net.out").read_text()
        self.onion = json.loads(line)["onion"]
        # A second Tor stands for the neighbours: it holds the four sites and looks at houses for the porch.
        home = self.tor / "neighbours"
        home.mkdir(mode=0o700)
        authorities = "".join(line for line in open(self.tor / "net/client/torrc") if line.startswith("DirAuthority"))
        (home / "torrc").write_text(
            f"TestingTorNetwork 1\nDataDirectory {home}\nPathsNeededToBuildCircuits 0.67\n"
            f"SocksPort 127.0.0.1:{LOOK} ExtendedErrors\nControlSocket {home}/control\nLog notice file {home}/log\n"
            + authorities)
        self.run("neighbours-tor", TOR / "tor", "-f", home / "torrc", "--quiet", env=env)
        self.control = self.wait(lambda: Control(home / "control"))
        while "PROGRESS=100" not in self.control.ask("GETINFO status/bootstrap-phase"):
            time.sleep(0.5)
        for site in self.sites:
            self.switch(site, site["state"], first=True)

    def switch(self, site, state, first=False):
        onion = site["key"].onion
        if not first and site["state"] in ("lit", "shut", "locked"):
            self.control.ask(f"DEL_ONION {onion}")
        if state in ("lit", "shut", "locked"):
            secret = base64.b64encode(site["key"].expanded()).decode()
            guest = base64.b32encode(secrets.token_bytes(32)).decode().rstrip("=")
            self.control.ask(f"ADD_ONION ED25519-V3:{secret} Flags=Detach{',V3Auth' if state == 'locked' else ''}"
                             f" Port=80,127.0.0.1:{NOBODY if state == 'shut' else SITES}"
                             + (f" ClientAuthV3={guest}" if state == "locked" else ""))
        site["state"] = state


class Control:
    def __init__(self, path):
        self._link = socket.socket(socket.AF_UNIX)
        self._link.settimeout(60)
        self._link.connect(str(path))
        self._lines, self._lock = self._link.makefile("r"), threading.Lock()
        self.ask("AUTHENTICATE")

    def ask(self, line):
        with self._lock:
            self._link.sendall(line.encode() + b"\r\n")
            answer = ""
            while True:
                part = self._lines.readline()
                answer += part
                if part[3:4] == " " or not part:
                    break
        if not part.startswith("250"):
            raise OSError(f"Tor refused {line.split()[0]}: {answer.strip()}")
        return answer


def people(street, porch):
    """What the computer's people did before the maintainer came. They are labelled wherever they show."""
    radio, library = street.sites[0]["key"].onion, street.sites[2]["key"].onion
    for onion, days in ((radio, "11011111110111"), (library, "11111110000000")):
        porch.store.visit(onion)
        today = int(time.time() // DAY)
        for back, lit in zip(range(14, 0, -1), days):
            porch.store.write("INSERT INTO day VALUES (?, ?, ?)", onion, today - back, int(lit))
        porch.store.write("UPDATE house SET lit = ? WHERE onion = ?", time.time() - DAY * (1 if days[-1] == "1" else 8), onion)
    for onion, hours, name, text in (
        (radio, 20, "Ida (computer)", "Was fine on Sunday. Since last night my browser only shows an error. Same for you?"),
        (radio, 19, "Marek (computer)", "Same. The house says the machine is on, so I guess the web server fell over."),
        (library, 50, "Ida (computer)", "A week dark now. I still had the crane pattern open in a tab, luckily."),
    ):
        porch.store.write("INSERT INTO note (onion, time, name, text) VALUES (?, ?, ?, ?)",
                          onion, time.time() - hours * 3600, name, text)
    code = porch.leave_letter(library, "This letter is from a computer, not a person.\n\nYour crane pattern was the first"
                                       " thing I ever folded that stood up. If it is the hosting bill: here is a"
                                       " little for it.")
    street.pay(porch.envelope(code, "watch")[3]["address"], coins.UNIT // 4)
    for _ in range(100):
        time.sleep(1)
        if porch.envelope(code)[3]["coins"]:  # asking again also lets the porch see whether they are still there
            porch.envelope(code)
            return


class Stage(BaseHTTPRequestHandler):
    street = porch = None
    doors = ()

    def log_message(self, *_):
        pass

    def _send(self, body, status=200):
        self.send_response_only(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        if self.path == "/porch.css":
            self.send_response_only(200)
            self.send_header("Content-Type", "text/css")
            self.end_headers()
            return self.wfile.write((Path(__file__).parent / "porch.css").read_bytes())
        self._send(self._page())

    def do_POST(self):
        if self.headers.get("Origin", "null") not in ("null", f"http://127.0.0.1:{STAGE}", f"http://localhost:{STAGE}"):
            return self._send("no", 403)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()).items()}
        told, street = "", self.street
        try:
            if form["do"] == "switch":
                site = street.sites[int(form["site"])]
                street.switch(site, form["state"])
                told = f"Done. The porch of {site['name']} notices within a minute or two."
            elif form["do"] == "pay":
                street.pay("".join(form.get("address", "").split()), int(float(form.get("amount", "0")) * coins.UNIT))
                told = "Sent, and one block mined, so it has arrived. Ten more blocks let it move on."
            elif form["do"] == "mine":
                street.mine()
                told = "Ten blocks mined. On the real network that takes about twenty minutes."
            elif form["do"] == "restore":
                got = street.restore(" ".join(form.get("words", "").split()))
                told = f"The purse held {coins.amount(got)} XMR. They are in the toy wallet now."
        except (keys.Mistake, coins.MoneyError, OSError, ValueError, KeyError) as error:
            told = f"That did not work: {error}"
        self._send(self._page(told))

    def _page(self, told=""):
        street, cards = self.street, ""
        for at, site in enumerate(street.sites):
            onion = site["key"].onion
            choices = {"lit": "Site works", "shut": "Website crashed", "off": "Tor switched off"}
            buttons = "".join(
                f'<form method="post"><input type="hidden" name="do" value="switch"><input type="hidden" name="site"'
                f' value="{at}"><button class="{"" if site["state"] == state else "plain"}" name="state" value="{state}">'
                f"{label}</button></form>" for state, label in choices.items()) if street.control else ""
            cards += (f'<section class="sheet stack"><div><h2>{site["name"]}</h2><p>{site["about"]}.'
                      f'{" Starts dark: it was never switched on." if site["state"] == "dark" else ""}'
                      f'{" Only invited guests get in." if site["state"] == "locked" else ""}</p></div>'
                      f'<pre>{onion}.onion</pre><div class="row"><a class="go" href="http://127.0.0.1:{PORCH}/porch/{onion}">'
                      f'Stand on its porch</a><a href="{self.doors[at]}">Be its owner</a></div>'
                      f'<div class="row">{buttons}</div></section>')
        money = "<p>The chain is still starting.</p>"
        if street.toy:
            try:
                money = f"<p>It holds {coins.amount(street.balance())} worthless coins.</p>"
            except coins.MoneyError as error:
                money = f"<p>{escape(str(error))}</p>"
        tor = (f"<p>The porch as an onion service in the private Tor network:</p><pre>http://{street.onion}/</pre><p>Reach it"
               f" with a browser that uses the SOCKS proxy 127.0.0.1:{NET}, DNS included.</p>" if street.onion else
               "<p>The private Tor network is starting. Until then every house lies in fog. This takes one to five minutes; load this page again.</p>")
        return pages.page("Behind the scenes", f"""<main class="narrow"><h1>Behind the scenes</h1>
<p>This page is not part of the product. It is the control desk of a make-believe street, for trying everything
alone. Notes marked “(computer)” and the past days in the windows are made up; what happens from now on is real.</p>
<p style="margin-top:14px"><a class="go" href="http://127.0.0.1:{PORCH}/">Open Porchlight</a></p>
{f'<p class="sheet" role="status"><b>{escape(told)}</b></p>' if told else ""}{cards}
<section class="sheet stack"><h2>Toy wallet</h2>{money}
<form method="post" class="stack"><input type="hidden" name="do" value="pay"><div><label for="to">Send to the address in
an envelope</label><input id="to" name="address" required></div><div><label for="n">Amount</label><input id="n" name="amount"
value="0.5" inputmode="decimal"></div><button>Send</button></form>
<form method="post"><input type="hidden" name="do" value="mine"><button class="plain">Let time pass: mine ten blocks</button></form>
<form method="post" class="stack"><input type="hidden" name="do" value="restore"><div><label for="w">Empty a purse with its
25 words</label><textarea id="w" name="words" rows="3" required></textarea></div><button>Take the coins</button></form></section>
<section class="sheet stack"><h2>Tor</h2>{tor}</section></main>""")


class Site(BaseHTTPRequestHandler):
    """What the four toy sites show."""
    street = None

    def log_message(self, *_):
        pass

    def do_GET(self):
        host = self.headers.get("Host", "").removesuffix(".onion")
        name = next((site["name"] for site in self.street.sites if site["key"].onion == host), "A toy site")
        self.send_response_only(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(f"<!doctype html><title>{name}</title><h1>{name}</h1><p>A toy site. It is up.</p>".encode())

    do_HEAD = do_GET


def main():
    street = Street()
    servers = []

    def background(server):
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    porch = None
    try:
        street.tell("Starting a private chain with worthless coins …")
        purses = street.open_money()
        porch = Porch(Store(street.root / "porch.db"), ("127.0.0.1", LOOK), purses, every=3, look_every=20)
        background(serve(porch, PORCH))
        doors = []
        for at, site in enumerate(street.sites):
            server, address = indoors.serve(f"http://127.0.0.1:{PORCH}", None, site["key"], INDOORS + at)
            background(server)
            doors.append(address)
        background(ThreadingHTTPServer(("127.0.0.1", SITES), type("ToySite", (Site,), {"street": street})))
        background(ThreadingHTTPServer(("127.0.0.1", STAGE), type("ToyStage", (Stage,), {
            "street": street, "porch": porch, "doors": doors})))
        porch.start()
        street.tell(f"Open http://127.0.0.1:{STAGE} . Stop with Ctrl-C.")
        street.tell("Starting a private Tor network. Until it runs, houses lie in fog …")
        threading.Thread(target=people, args=(street, porch), daemon=True).start()
        street.open_tor()
        street.tell(f"Tor runs. The porch is also at http://{street.onion} inside it.")
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        print("Stopping …", flush=True)
        if porch:
            porch.stopped.set()
        for server in servers:
            server.shutdown()
        street.close()
