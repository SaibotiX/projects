"""The practice around the product: a private chain, five hosts, a wallet of worthless coins, and a clock.

The hosts are ordinary hosts and know nothing of this file. What the practice can do that life cannot is to move the
clock they read, to switch a host off, to pay without asking, and to read a page in a host's name."""

import argparse
import base64
import http.client
import json
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from ownrent.keys import Key, digest
from ownrent.monero import MoneyError, Wallets, clear_leftovers, rpc
from ownrent.web import Server, Web, door

from . import pages

HERE = Path(__file__).parent
DESK, NODE, TOY = 30150, 30151, 30153
HOSTS = [("Alder", 30160), ("Birch", 30168), ("Cedar", 30176), ("Dogwood", 30184), ("Elm", 30192)]
XMR = 10**12
RENT = XMR // 100
BEFORE = 42  # the practice begins this many days ago and lives through them, so that the book has something to tell


class Trouble(Exception):
    pass


def fetch(port, path, body=None, timeout=60):
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        link.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None)
        answer = link.getresponse()
        data = json.loads(answer.read())
    finally:
        link.close()
    if answer.status != 200:
        raise Trouble(data.get("error", "refused"))
    return data


class Desk:
    def __init__(self, data, tools):
        self.data, self.tools, self.url = data, tools, f"http://127.0.0.1:{DESK}"
        self.node = self.toy = None
        self.processes, self.lock = {}, threading.Lock()
        self.busy = {"what": "Starting", "done": 0, "of": 0}
        self.trouble, self._stop = "", threading.Event()
        self.started = False

    # Programs

    def _spawn(self, *command):
        with open(self.data / "programs.log", "ab") as log:
            # A session of its own: Ctrl+C must reach them through this program, in the right order.
            return subprocess.Popen(list(map(str, command)), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                    cwd=HERE.parent, start_new_session=True)

    def _until(self, ready, process, what, seconds=240):
        end = time.monotonic() + seconds
        while True:
            try:
                return ready()
            except (OSError, MoneyError, Trouble, ValueError, http.client.HTTPException) as error:
                if process.poll() is not None or time.monotonic() > end:
                    raise Trouble(f"{what} did not start. See {self.data / 'programs.log'}") from error
                if self._stop.is_set():
                    raise Trouble("stopped") from None
                time.sleep(0.3)

    def _see(self, true, otherwise, seconds=600):
        end = time.monotonic() + seconds
        while not true():
            if time.monotonic() > end or self._stop.is_set():
                raise Trouble(otherwise)
            time.sleep(0.3)

    def start(self):
        self.data.mkdir(parents=True, exist_ok=True)
        clear_leftovers(self.data, {"ownrent.host", "monero-wallet-rpc", "monerod"})
        self.node = self._spawn(self.tools / "monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", 1,
                                "--data-dir", self.data / "chain", "--no-zmq", "--non-interactive", "--rpc-ssl", "disabled",
                                "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", NODE, "--p2p-bind-ip", "127.0.0.1",
                                "--p2p-bind-port", NODE + 1, "--log-level", 0,
                                # Its own limit is 25 from one address, and here every host has the same one.
                                "--rpc-max-connections", 400, "--rpc-max-connections-per-private-ip", 400,
                                "--rpc-max-connections-per-public-ip", 400)
        self._until(lambda: rpc(NODE, "get_info"), self.node, "The private Monero node")
        self.toy = Wallets(self.tools, f"127.0.0.1:{NODE}", self.data / "toy", [TOY])
        fresh = not (self.data / "clock").exists()
        with self.toy.use("toy", create=not (self.data / "toy/wallets/toy.keys").exists()) as toy:
            have = len(toy("get_accounts")["subaddress_accounts"])
            for name, _ in HOSTS[have - 1:]:
                toy("create_account", label=name)
            self.pockets = [a["base_address"] for a in toy("get_accounts")["subaddress_accounts"]]
        while (height := rpc(NODE, "get_info")["height"]) < 80:
            self.busy = {"what": "Making worthless coins", "done": height, "of": 80}
            self._mine(10)
        if fresh:
            self._clock(-BEFORE)
        self._host_folders()
        self.busy = {"what": "Starting five hosts", "done": 0, "of": 0}
        off = json.loads((self.data / "off").read_text()) if (self.data / "off").exists() else []
        for name, _ in HOSTS:
            if name not in off:
                self._up(name)
        if not (self.data / "pens.json").exists():
            self._first_pages()
        self.wait_day()
        self.started = True
        self.busy = None

    def _host_folders(self):
        for i, (name, port) in enumerate(HOSTS):
            folder = self.data / "hosts" / name.lower()
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "host.json").write_text(json.dumps({
                "name": name, "port": port, "url": f"http://127.0.0.1:{port}",
                "peers": [f"http://127.0.0.1:{p}" for n, p in HOSTS if n != name], "pay_to": self.pockets[i + 1],
                "rent": RENT, "promise": 365, "contact": f"{name} answers here, on this page",
                "node": f"127.0.0.1:{NODE}", "tools": str(self.tools), "wallet_ports": list(range(port + 1, port + 8)),
                "clock": str(self.data / "clock")}, indent=1))

    def _up(self, name):
        port = dict(HOSTS)[name]
        process = self._spawn(sys.executable, "-m", "ownrent.host", self.data / "hosts" / name.lower())
        self.processes[name] = process
        self._until(lambda: fetch(port, "/api/now"), process, f"The host {name}")

    def _down(self, name):
        process = self.processes.pop(name, None)
        if process:
            process.terminate()
            try:
                process.wait(60)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def stop(self):
        self._stop.set()
        with self.lock:
            for process in self.processes.values():
                process.terminate()
            for name in list(self.processes):
                self._down(name)
            if self.toy:
                self.toy.stop()
            if self.node and self.node.poll() is None:
                self.node.terminate()
                self.node.wait(120)

    # Coins and time

    def _mine(self, blocks):
        rpc(NODE, "generateblocks", {"amount_of_blocks": blocks, "wallet_address": self.pockets[0]})

    def settle(self):
        """Life puts a payment into a block after two minutes and lets it be spent after twenty. Here it is at once."""
        if rpc(NODE, "get_info")["tx_pool_size"]:
            self._mine(10)

    def pay(self, address, amount):
        with self.toy.use("toy") as toy:
            toy("refresh")
            sent = toy("transfer", destinations=[{"address": address, "amount": amount}], account_index=0)
        self.settle()
        return sent["tx_hash"]

    def _ahead(self):
        return json.loads((self.data / "clock").read_text())

    def _clock(self, ahead):
        beside = self.data / "clock.new"
        beside.write_text(json.dumps(ahead))
        beside.replace(self.data / "clock")

    def ports(self):
        return {name: dict(HOSTS)[name] for name, p in self.processes.items() if p.poll() is None}

    def wait_day(self):
        """Until every living host has done its work for today."""
        today, end = int(time.time() // 86400) + self._ahead(), time.monotonic() + 600
        for name, port in self.ports().items():
            while fetch(port, "/api/now")["done"] < today:
                if time.monotonic() > end or self._stop.is_set():
                    raise Trouble(f"{name} has not finished its day.")
                time.sleep(0.05)
        self.settle()

    def days(self, days, note="Days pass", gifts=()):
        for i in range(days):
            self.busy = {"what": note, "done": i, "of": days}
            if self._stop.is_set():
                return
            self._clock(self._ahead() + 1)
            self.wait_day()
            for when, page, amount, word in gifts:
                if when == i + 1:
                    self.give(page, amount, word)

    def give(self, page, amount, word=""):
        for port in self.ports().values():
            try:
                address = fetch(port, "/api/word", {"page": page, "text": word})["address"]
                break
            except Trouble:
                continue
        else:
            return
        self.pay(address, amount)
        end = time.monotonic() + 60
        while time.monotonic() < end and fetch(port, f"/api/page/{page}")["coming"]:
            time.sleep(0.2)

    # Pages

    def _word(self, name):
        return (self.data / "hosts" / name.lower() / "word").read_text()

    def do(self, name, **what):
        return fetch(dict(HOSTS)[name], "/desk/do", {"word": self._word(name), **what})

    def read(self, page, take=True, reason=""):
        """Every living host reads what waits for it, in the maintainer's person."""
        count = 0
        for name, port in self.ports().items():
            for p in fetch(port, "/desk/see", {"word": self._word(name)})["pages"]:
                if p["page"] == page:
                    for v in p["wait"]:
                        self.do(name, what="judge", page=page, hash=v["hash"], take=take, reason=reason)
                        count += 1
        return count

    def _found(self, title, text, pictures=(), heir=None):
        pens = [secrets.token_hex(32) for _ in range(3)]
        ids = {h["name"]: h["host"] for h in fetch(HOSTS[0][1], "/api/hosts")}
        body = json.dumps({"page": "", "n": 1, "before": "", "title": title, "text": text, "pictures": list(pictures)})
        terms = json.dumps({"pens": [Key(p).id for p in pens], "hosts": [ids[n] for n, _ in HOSTS], "rent": RENT, "heir": heir,
                            "made": int(time.time() // 86400) + self._ahead(), "first": digest(body)})
        for port in self.ports().values():
            fetch(port, "/api/page", {"terms": terms, "body": body, "pen": Key(pens[0]).id, "sig": Key(pens[0]).sign(body)})
        page = digest(terms)
        self.read(page)
        return page, pens

    def _first_pages(self):
        self.busy = {"what": "The hosts get to know one another", "done": 0, "of": 0}
        for port in self.ports().values():
            self._see(lambda: len(fetch(port, "/api/hosts")) == len(HOSTS), "The hosts do not find one another.")
        picture = {"alt": "The path from km 4 to km 36 as a line over hills, with a blue drop at each place with water and a "
                          "donkey at km 19.", "type": "image/png",
                   "data": base64.b64encode((HERE / "karsa.png").read_bytes()).decode()}
        karsa, pens = self._found(*pages.KARSA, [picture])
        found, keep = [karsa], {karsa: pens}
        for title, text in (pages.ORBIS, pages.FIELDS, pages.BUS):
            page, pens = self._found(title, text, heir=karsa)
            found.append(page)
            keep[page] = pens
        for i, page in enumerate(found):
            self.busy = {"what": "Three hosts each make a purse that needs two of them", "done": i, "of": len(found)}
            self._see(lambda: "purse" in fetch(HOSTS[0][1], f"/api/page/{page}"), "The hosts could not make a purse.")
        karsa, orbis, fields, bus = found
        self.busy = {"what": "First coins", "done": 0, "of": 0}
        for page, amount, word in ((karsa, 1.9, "nine years of springs, now they are yours"), (orbis, 7, ""),
                                   (fields, 0.4, "for the valley"), (bus, 0.035, "")):
            self.give(page, round(amount * XMR), word)
        self.days(BEFORE, "Six weeks are lived through", [
            (6, karsa, XMR // 2, ""), (12, orbis, XMR, "the belt fits"), (20, fields, 22 * XMR // 100, ""),
            (31, karsa, 15 * XMR // 100, "the beech is dry"), (35, orbis, 13 * XMR // 100, "")])
        (self.data / "pens.json").write_text(json.dumps({"first": karsa, "pens": keep}))

    # What the buttons do

    def state(self):
        out = {"started": self.started, "busy": self.busy, "trouble": self.trouble}
        if self.started:
            on = self.ports()
            out |= {"first": json.loads((self.data / "pens.json").read_text())["first"], "rent": RENT, "hosts": [
                {"name": n, "on": n in on, "url": f"http://127.0.0.1:{p}", "word": self._word(n)} for n, p in HOSTS]}
        return out

    def act(self, what, body):
        """Runs one thing at a time in the background; the page watches `busy`."""
        if what == "pen":
            pens = json.loads((self.data / "pens.json").read_text())["pens"].get(body["page"])
            if not pens:
                raise Trouble("You set this page free yourself: you have its pens, the practice does not.")
            return {"pen": pens[0]}
        if what not in ("pass", "switch", "pay", "read"):
            raise Trouble("There is no such button.")
        if not self.started or not self.lock.acquire(blocking=False):
            raise Trouble("One thing at a time: the practice is still busy.")
        jobs = {"pass": self._pass, "switch": self._switch, "pay": self._pay, "read": self._read}
        self.busy, self.trouble = {"what": "One moment", "done": 0, "of": 0}, ""

        def run():
            try:
                jobs[what](body)
            except (Trouble, MoneyError, OSError, http.client.HTTPException) as error:
                self.trouble = str(error)
            except (KeyError, ValueError, TypeError):
                self.trouble = "The question is not in the right form."
            finally:
                self.busy = None
                self.lock.release()
        threading.Thread(target=run, daemon=True).start()
        return {}

    def _pass(self, body):
        days = min(max(int(body["days"]), 1), 400)
        gifts = [(days // 2, body["page"], 6 * XMR // 10, "two walkers, in passing")] if days > 100 and body.get("walkers") else []
        self.days(days, gifts=gifts)

    def _switch(self, body):
        if body["name"] not in dict(HOSTS):
            raise Trouble("There is no such host.")
        self.busy = {"what": f"{body['name']} is switched {'on' if body['on'] else 'off'}", "done": 0, "of": 0}
        self._down(body["name"])
        if body["on"]:
            self._up(body["name"])
            self.wait_day()
        (self.data / "off").write_text(json.dumps([n for n, _ in HOSTS if n not in self.processes]))

    def _pay(self, body):
        self.busy = {"what": "The coins are on their way", "done": 0, "of": 0}
        amount = int(body["amount"])
        if not 0 < amount <= 50 * XMR:
            raise Trouble("Pay between 0 and 50 practice XMR.")
        self.pay(str(body["address"]), amount)

    def _read(self, body):
        self.busy = {"what": "The hosts read", "done": 0, "of": 0}
        self.read(body["page"], bool(body["take"]), str(body.get("reason", "")))


class Handler(Web):
    desk = None

    def _answer(self, do):
        try:
            do()
        except (Trouble, KeyError, ValueError, TypeError) as error:
            self._send(400, {"error": str(error) if isinstance(error, Trouble) else "The question is not in the right form."})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError as error:
            self._send(503, {"error": str(error)})

    def _get(self):
        path = urlsplit(self.path).path
        if path == "/" or path.startswith("/p/"):
            self._send(200, door({"hosts": [f"http://127.0.0.1:{p}" for _, p in HOSTS], "practice": self.desk.url},
                                 (HERE / "practice.js").read_text()), "text/html")
        elif path == "/practice":
            self._send(200, self.desk.state())
        else:
            self._send(404, {"error": "There is nothing here."})

    def _post(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(min(size, 100_000)))
        # Other websites open in the same browser must not press these buttons.
        if self.headers.get("Origin") not in (None, self.desk.url):
            raise Trouble("Only the practice page may do that.")
        self._send(200, self.desk.act(self.path.removeprefix("/practice/"), body))


def main():
    ask = argparse.ArgumentParser(description="A page that pays its own rent: the whole practice, with worthless coins.")
    ask.add_argument("--fresh", action="store_true", help="forget the practice and begin again")
    ask.add_argument("--data", type=Path, default=HERE.parent / "data", help="where the practice is kept")
    ask.add_argument("--tools", type=Path, default=HERE.parents[2] / ".tools/monero", help="folder with Monero's programs")
    given = ask.parse_args()
    data, tools = given.data.resolve(), given.tools.resolve()
    if not (tools / "monerod").exists():
        sys.exit(f"Monero's programs are not in {tools}. Say where they are with --tools.")
    desk = Desk(data, tools)
    try:
        web = Server(("127.0.0.1", DESK), type("Handler", (Handler,), {"desk": desk}))
    except OSError:  # asked before anything is deleted: the practice that runs may be using that folder
        sys.exit(f"Port {DESK} is taken. Is the practice already running? Then open {desk.url}")
    if given.fresh or (data.exists() and not (data / "pens.json").exists()):  # a first start that was broken off
        if data.exists() and not (data / "ours").exists() and any(data.iterdir()):
            sys.exit(f"{data} holds something that is not this practice. Choose another folder with --data.")
        shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True, exist_ok=True)
    (data / "ours").write_text("The practice of Pays Its Own Rent. python3 start.py --fresh deletes this folder.\n")
    threading.Thread(target=web.serve_forever, daemon=True).start()
    ended = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: (ended.set(), desk._stop.set()))
    print(f"Open {desk.url}\nThe first start takes a minute or two; the page shows how far it is. Ctrl+C stops everything.",
          flush=True)
    status = 0
    try:
        desk.start()
        print("Ready.", flush=True)
        ended.wait()
    except (Trouble, MoneyError, OSError) as error:
        if not ended.is_set():
            print(f"It did not start: {error}", file=sys.stderr)
            status = 1
    print("Stopping.", flush=True)
    desk.stop()
    web.shutdown()
    sys.exit(status)
