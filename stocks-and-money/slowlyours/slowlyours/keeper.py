"""Runs beside the website: watches the till's wallet, moves pieces, passes money on."""

import threading
import time
import traceback

from . import practice, rule
from .home import FINAL, Home
from .monero import MoneroError


class Keeper(threading.Thread):
    def __init__(self, home: Home, chain: practice.Chain):
        super().__init__(daemon=True)
        self.home, self.chain = home, chain
        self.trouble = ""
        self.weeks = 0  # practice time that is still to go by
        self.busy = ""
        self.payout_locked = False
        self.stopping = threading.Event()
        self.wake = threading.Event()

    def run(self) -> None:
        while not self.stopping.is_set():
            try:
                self.turn()
                self.trouble = ""
            except MoneroError as error:
                self.trouble = str(error)
                print("keeper:", error, flush=True)
            except Exception:
                self.trouble = "something went wrong inside; the terminal shows what"
                traceback.print_exc()
            self.wake.wait(1.5)
            self.wake.clear()

    def stop(self) -> None:
        self.stopping.set()
        self.wake.set()
        self.join(200)

    def turn(self) -> None:
        self.look()
        for motion in self.home.all("SELECT * FROM motion WHERE state='open'"):
            asked = motion["at"] - float(self.home.get("ahead", "0"))
            for mate in self.computers():
                if mate["id"] != motion["person"] and time.time() - asked > 4:
                    self.home.agree(motion["id"], mate["id"])
            self.home.decide(motion["id"])
        moving = self.home.one("SELECT 1 FROM bill WHERE state='open' AND seen>0")
        if moving or self.payout_locked:
            self.chain.mine(1)
        self.pass_on()
        if self.weeks:
            weeks, self.weeks = self.weeks, 0
            self.live(weeks)

    def computers(self) -> list[dict]:
        return [p for p in self.home.people() if p["computer"]]

    def look(self) -> None:
        self.chain.till.call("refresh")
        found = self.chain.till.call("get_transfers", **{"in": True, "pool": True})
        sums: dict[int, list] = {}
        for transfer in found.get("in", []) + found.get("pool", []):
            depth = transfer.get("confirmations", 0)
            total = sums.setdefault(transfer["subaddr_index"]["minor"], [0, 0, FINAL])
            total[0] += transfer["amount"]
            total[1] += transfer["amount"] if depth >= FINAL else 0
            total[2] = min(total[2], depth)
        for number, (seen, final, depth) in sums.items():
            self.home.arrived(number, seen, final, depth)

    def pass_on(self) -> None:
        till, self.payout_locked = self.chain.till, False
        for payout in self.home.all("SELECT * FROM payout WHERE sent=0"):
            try:
                till.call("relay_tx", hex=payout["raw"])
            except MoneroError:
                # Already out, if a crash came between sending and writing it down.
                till.call("get_transfer_by_txid", txid=payout["tx"])
            self.home.mark_sent(payout["id"])
        # Per byte, for the lowest priority; the size allows for several small coins put together.
        rate = self.chain.node.call("get_fee_estimate")["fees"][0]
        owed = self.home.payable(lambda people: rate * (2500 + 300 * people))
        if not owed:
            return
        if till.call("get_balance", account_index=0)["unlocked_balance"] < sum(owed.values()):
            self.payout_locked = True  # the change of the last payout is not free yet
            return
        order = list(owed)
        made = till.call(
            "transfer", account_index=0, priority=1, do_not_relay=True, get_tx_metadata=True,
            subtract_fee_from_outputs=list(range(len(order))),
            destinations=[{"amount": owed[p], "address": self.home.person(p)["address"]}
                          for p in order])
        number = self.home.paid_out(owed, made["tx_hash"], made["tx_metadata"], made["fee"])
        till.call("relay_tx", hex=made["tx_metadata"])
        self.home.mark_sent(number)
        self.chain.mine(1)

    # -- practice only: time that goes by, and flatmates played by the computer

    def live(self, weeks: int) -> None:
        home, start = self.home, self.home.now()
        span = weeks * practice.WEEK
        self.busy = "The flatmates use the things ..."
        try:
            home.set("ahead", float(home.get("ahead", "0")) + span)
            for mate in self.computers():
                if mate["away"]:
                    continue
                for thing in home.things():
                    times = 0 if thing["closed"] else practice.uses_in(weeks, thing, mate)
                    for n in range(times):
                        home.use(thing["id"], mate["id"], start + (n + 0.5) * span / times)
                self.busy = f"{mate['name']} pays with practice coins ..."
                self.settle(mate)
        finally:
            self.busy = ""

    def settle(self, mate: dict) -> None:
        if not sum(line["due"] for line in self.home.tab(mate["id"])):
            return
        bill = self.home.make_bill(mate["id"])
        self.chain.mine(10)
        if self.chain.money(mate["pocket"]) < 2 * bill["due"]:
            self.chain.fill([mate["pocket"]])
        self.chain.pay(mate["pocket"], bill["address"], bill["due"])
        for _ in range(4):
            self.chain.mine(10)
            self.look()
            if not self.home.open_bill(mate["id"]):
                return
        raise MoneroError("a practice payment did not arrive")


def furnish(home: Home, chain: practice.Chain) -> None:
    """The practice flat. Its opening pieces are agreed, as when a real flat starts its register."""
    people = {}
    for name, computer in (("You", False), ("Mira", True), ("Tariq", True), ("Jonas", True)):
        pocket = chain.open_pocket()
        people[name] = home.add_person(name, computer, pocket, chain.address(pocket))["id"]
    chain.fill([home.person(p)["pocket"] for p in people.values()])
    you, mira, tariq, jonas = people.values()
    home.set_away(jonas, "Lisbon")
    percent = rule.WHOLE // 100
    home.add_thing(mira, "Washing machine", "washer", "Bathroom", 42000, 400, 15,
                   {mira: 40 * percent, tariq: 25 * percent, jonas: 35 * percent})
    home.add_thing(you, "Drill", "drill", "Hall cupboard, top shelf", 9000, 30, 12)
    home.add_thing(tariq, "Organic Chemistry, 3rd edition", "book", "Kitchen shelf", 7800, 25, 25)
    home.add_thing(jonas, "Tent for three", "tent", "Cellar", 16000, 20, 15,
                   {jonas: 70 * percent, mira: 30 * percent})
    home.write_note(1, mira, "Clean the lint filter every few weeks, please. It is behind the small flap.")
    home.write_note(3, tariq, "Pencil in the margins is welcome. Pen is not.")
    home.set("you", you)
