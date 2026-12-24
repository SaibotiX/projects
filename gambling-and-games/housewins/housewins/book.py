"""The book of the house: jars, evenings and limits, and the money that moves between them.

An evening goes waiting -> playing -> closing -> sending -> done, and is written down before every
step that moves money, so a crash at any point ends in the same single payment.
"""

import datetime as dt
import json
import os
import secrets
import threading
import time
from pathlib import Path

from . import games, keys, timelock
from .games import Refused
from .monero import PICO, MoneroError

CHIPS = 100
LEAST = PICO // 100
DAY = 86400
LIMITS = {"amount": PICO // 10, "evenings": 2, "minutes": 45}
RANGES = {"amount": (LEAST, 100 * PICO), "evenings": (1, 7), "minutes": (10, 180)}
COOLING = 7 * DAY


def xmr(pico: int) -> str:
    return f"{pico / PICO:.6f}".rstrip("0").rstrip(".")


class Book:
    def __init__(self, data: Path, network: str, till, node, pocket=None, beacon=None):
        self._file, self._network, self._till, self._node = data / "book.json", network, till, node
        self._pocket, self._lock = pocket, threading.RLock()
        self._jars_due, self._looked = set(), 0.0
        self.trouble = None
        if self._file.exists():
            self._d = json.loads(self._file.read_text())
        else:
            self._d = {"home": None, "limits": dict(LIMITS), "loosen": {}, "jars": [], "nights": [],
                       "ahead": 0, "clock": str(timelock.PracticeClock.new_secret())}
        self.beacon = beacon or timelock.PracticeClock(int(self._d["clock"]))
        if pocket and not self._d["home"]:
            self._d["home"] = pocket.address
        self._save()

    def _save(self) -> None:
        draft = self._file.with_suffix(".new")
        with open(draft, "w") as out:
            json.dump(self._d, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(draft, self._file)

    def now(self) -> float:
        return time.time() + self._d["ahead"]

    def _today(self) -> dt.date:
        return dt.date.fromtimestamp(self.now())

    # Limits: tightening counts at once, loosening a week later.

    def _limits(self) -> dict:
        for name, change in list(self._d["loosen"].items()):
            if change["from"] <= self.now():
                self._d["limits"][name] = change["to"]
                del self._d["loosen"][name]
        return self._d["limits"]

    def set_limits(self, wanted: dict) -> None:
        with self._lock:
            limits = self._limits()
            for name, value in wanted.items():
                low, high = RANGES.get(name, (1, 0))
                if type(value) is not int or not low <= value <= high:
                    raise Refused("That limit is outside what the house offers.")
            for name, value in wanted.items():
                self._d["loosen"].pop(name, None)
                if value <= limits[name] or not self._d["jars"]:
                    limits[name] = value
                else:
                    self._d["loosen"][name] = {"to": value, "from": self.now() + COOLING}
            self._save()

    # Jars

    def new_jar(self, name: str, date: str, friend: bool) -> dict:
        name = " ".join(str(name).split())[:40]
        if not name:
            raise Refused("Write on the label what you are saving for.")
        try:
            day = dt.date.fromisoformat(date)
        except (TypeError, ValueError):
            raise Refused("Choose the day the jar opens.") from None
        if not 1 <= (day - self._today()).days <= 366:
            raise Refused("Choose a day between tomorrow and one year from now.")
        opens = dt.datetime.combine(day, dt.time()).timestamp()
        height = self._node.call("get_block_count")["count"]
        spend = keys.new_spend_key()
        view = keys.view_key(spend).hex()
        jar = {"id": secrets.token_hex(4), "name": name, "date": date, "opens": opens,
               "address": keys.address(spend, self._network), "view": view, "height": height,
               "sealed": timelock.lock(spend, self.beacon.round_at(opens), self.beacon.key),
               "clock": self.beacon.name, "saved": 0, "state": "locked", "paper": False,
               "half": None}
        slip = None
        if friend:
            slip = secrets.token_bytes(32)
            jar["half"] = bytes(a ^ b for a, b in zip(spend, slip, strict=True)).hex()
        # The view-only wallet is made now: if the address and the key did not fit together, it
        # would refuse here, before any money is on its way.
        with self._till.open("jar-" + jar["id"], view=view, address=jar["address"], height=height):
            pass
        with self._lock:
            self._d["jars"].append(jar)
            self._save()
        return {"id": jar["id"], "slip": slip.hex() if slip else None}

    def _jar(self, jar_id: str) -> dict:
        for jar in self._d["jars"]:
            if jar["id"] == jar_id:
                return jar
        raise Refused("There is no such jar.")

    def paper(self, jar_id: str) -> dict:
        jar = self._jar(jar_id)
        fields = ("name", "date", "address", "view", "height", "sealed", "clock", "half")
        return {"network": self._network} | {name: jar[name] for name in fields}

    def paper_kept(self, jar_id: str) -> None:
        with self._lock:
            self._jar(jar_id)["paper"] = True
            self._save()

    def open_jar(self, jar_id: str, slip: str | None = None) -> None:
        jar = self._jar(jar_id)
        if any(n["jar"] == jar_id and n["state"] not in ("done", "cancelled")
               for n in self._d["nights"]):
            raise Refused("An evening for this jar is still being settled. Wait until it is done.")
        if not self._d["home"]:
            raise Refused("Give the address of your own wallet first, so the money can go there.")
        if slip:
            if not jar["half"]:
                raise Refused("This jar was made without a friend's slip.")
            try:
                other = bytes.fromhex("".join(slip.split()))
                spend = bytes(a ^ b for a, b in zip(bytes.fromhex(jar["half"]), other, strict=True))
            except ValueError:
                raise Refused("That is not a whole slip: it has 64 letters and digits.") from None
        else:
            try:
                sealed = jar["sealed"]
                spend = timelock.unlock(sealed, self.beacon.signature(sealed["round"], self.now()))
            except timelock.NotYet as early:
                raise Refused(str(early)) from None
        if int.from_bytes(spend, "little") >= keys.ORDER \
                or keys.address(spend, self._network) != jar["address"]:
            raise Refused("These two halves do not belong together. Check the slip letter by letter.")
        with self._till.open(f"jar-{jar_id}-opened", spend=spend.hex(), view=jar["view"],
                             address=jar["address"], height=jar["height"]) as wallet:
            wallet.call("refresh")
            balance = wallet.call("get_balance", account_index=0)
            if balance["balance"] > balance["unlocked_balance"]:
                raise Refused("The last coins have only just arrived. Try again in half an hour"
                              + (" (a minute in practice)." if self._pocket else "."))
            if balance["balance"]:
                wallet.call("sweep_all", address=self._d["home"], account_index=0)
        with self._lock:
            jar["state"] = "opened"
            jar["paid"] = jar.get("paid", 0) + balance["balance"]
            jar["early"] = bool(slip)
            self._save()

    # Evenings

    def _night(self, *states: str) -> dict | None:
        for night in reversed(self._d["nights"]):
            if night["state"] in states:
                return night
        return None

    def _at_table(self) -> dict:
        night = self._night("playing")
        if not night:
            raise Refused("The table is closed. Start an evening first.")
        return night

    def _why_not(self) -> str | None:
        """Why no evening can start now."""
        kept = [n for n in self._d["nights"] if n["state"] != "cancelled"]
        if any(n["day"] == self._today().isoformat() for n in kept):
            return "The house plays once a day. Whatever happened tonight, the next table is tomorrow."
        week = [n for n in kept if n["began"] > self.now() - 7 * DAY]
        if len(week) >= self._limits()["evenings"]:
            return "That was your number of evenings for this week. You set it yourself."
        return None

    def start_night(self, jar_id: str, amount: int) -> None:
        with self._lock:
            jar = self._jar(jar_id)
            if self._night("waiting", "playing"):
                raise Refused("An evening is already open.")
            if jar["state"] != "locked" or jar["opens"] <= self.now():
                raise Refused("This jar has reached its day. Choose or label another one.")
            if not jar["paper"]:
                raise Refused("Keep the jar's paper first. Without it a broken computer costs you "
                              "the jar.")
            if not self._d["home"]:
                raise Refused("Give the address of your own wallet first: winnings go there.")
            why = self._why_not()
            if why:
                raise Refused(why)
            if type(amount) is not int or amount < LEAST:
                raise Refused(f"An evening needs at least {xmr(LEAST)} XMR.")
            if amount > self._limits()["amount"]:
                raise Refused(f"Your own limit for one evening is {xmr(self._limits()['amount'])} "
                              "XMR.")
        with self._till.open("table") as wallet:
            made = wallet.call("create_account")
        seed = secrets.token_hex(32)
        with self._lock:
            self._d["nights"].append({
                "id": len(self._d["nights"]), "jar": jar_id, "state": "waiting",
                "account": made["account_index"], "address": made["address"],
                "asked": amount - amount % (2 * CHIPS), "unit": 0, "began": self.now(),
                "day": self._today().isoformat(), "seed": seed, "promise": games.promise(seed),
                "word": "", "hand": CHIPS, "house": CHIPS, "rounds": [], "deal": None,
                "seen": 0, "tx": None})
            self._save()

    def cancel(self) -> None:
        with self._lock:
            night = self._night("waiting")
            if not night:
                raise Refused("There is no evening to call off.")
            night["state"] = "cancelled"
            self._save()

    def cut(self, word: str) -> None:
        with self._lock:
            night = self._night("waiting", "playing")
            if not night or night["rounds"] or night["deal"]:
                raise Refused("The cards can be cut only before the first round.")
            night["word"] = str(word)[:60]
            self._save()

    def _chance(self, night: dict) -> games.Chance:
        return games.Chance(night["seed"], night["word"], len(night["rounds"]))

    def _settle_round(self, night: dict, record: dict) -> None:
        night["rounds"].append(record)
        night["hand"] += record["gain"]
        night["house"] -= record["gain"]
        night["deal"] = None
        if night["hand"] == 0 or night["house"] == 0:
            night["state"] = "closing"
            night["ended"] = "hand" if night["hand"] == 0 else "house"

    def spin(self, bets: dict) -> dict:
        with self._lock:
            night = self._at_table()
            if night["deal"]:
                raise Refused("Finish the hand of blackjack first.")
            games.check_bets(bets, night["hand"], night["house"])
            number = games.spin(self._chance(night))
            record = {"game": "roulette", "bets": bets, "number": number,
                      "gain": games.roulette_gain(bets, number)}
            self._settle_round(night, record)
            self._save()
            return record

    def _hand(self, night: dict) -> dict:
        deal = night["deal"]
        return games.blackjack(games.shuffled(self._chance(night)), deal["moves"], deal["stake"])

    def _after_move(self, night: dict) -> dict:
        shown = self._hand(night)
        if shown["over"]:
            self._settle_round(night, {"game": "blackjack", **night["deal"], **{
                name: shown[name] for name in ("player", "dealer", "gain", "how")}})
        self._save()
        return self._show_hand(shown)

    @staticmethod
    def _show_hand(shown: dict) -> dict:
        value, soft = games.total(shown["player"])
        if not shown["over"]:
            shown["dealer"] = shown["dealer"][:1]
        return shown | {"value": value, "soft": soft, "against": games.total(shown["dealer"])[0]}

    def deal(self, stake: int) -> dict:
        with self._lock:
            night = self._at_table()
            if night["deal"]:
                raise Refused("There is a hand on the table already.")
            if type(stake) is not int or stake < 2 or stake % 2:
                raise Refused("Blackjack is played for an even number of chips, two or more.")
            if stake > night["hand"]:
                raise Refused("You do not hold that many chips.")
            if stake * 3 // 2 > night["house"]:
                raise Refused("The house could not pay a blackjack on that. Put down fewer chips.")
            night["deal"] = {"stake": stake, "moves": []}
            return self._after_move(night)

    def _can_double(self, night: dict) -> bool:
        deal = night["deal"]
        return not deal["moves"] and 2 * deal["stake"] <= min(night["hand"], night["house"])

    def move(self, move: str) -> dict:
        with self._lock:
            night = self._at_table()
            if not night["deal"] or move not in ("hit", "stand", "double"):
                raise Refused("There is no hand on the table. Deal first.")
            if move == "double" and not self._can_double(night):
                raise Refused("You can double only at the start, and only if both piles cover it.")
            night["deal"]["moves"].append(move)
            return self._after_move(night)

    def close(self, why: str = "you") -> None:
        with self._lock:
            night = self._at_table()
            if night["deal"]:
                if why == "you":
                    raise Refused("Finish the hand of blackjack first.")
                night["deal"]["moves"].append("stand")
                self._after_move(night)
            if night["state"] == "playing":
                night["state"], night["ended"] = "closing", why
            self._save()

    def record(self, night_id: int) -> dict:
        if type(night_id) is not int or not 0 <= night_id < len(self._d["nights"]):
            raise Refused("There is no such evening.")
        night = self._d["nights"][night_id]
        if night["state"] in ("waiting", "playing", "cancelled"):
            raise Refused("The record opens when the evening is over.")
        names = ("day", "promise", "seed", "word", "rounds", "hand", "house")
        return {"chips_each": CHIPS} | {name: night[name] for name in names}

    # Money

    def set_home(self, address: str) -> None:
        with self._till.open("table") as wallet:
            seen = wallet.call("validate_address", address=str(address).strip(),
                               any_net_type=self._network == "regtest")
        if not seen["valid"] or seen["integrated"]:
            raise Refused("That is not an address of this Monero network. Copy it again from the "
                          "page 'Receive' of your wallet.")
        with self._lock:
            self._d["home"] = str(address).strip()
            self._save()

    def tick(self) -> None:
        """Looks at the money and does what is due. One thread calls this again and again."""
        try:
            self._tick()
            self.trouble = None
        except MoneroError as error:
            self.trouble = str(error)

    def _tick(self) -> None:
        with self._lock:
            night = self._night("playing")
            if night and self.now() > night["until"]:
                self.close("time")
            busy = [n for n in self._d["nights"] if n["state"] in ("waiting", "closing", "sending")]
        if busy or time.time() - self._looked > 60:
            self._looked = time.time()
            self._look_at_table()
            self._jars_due |= {j["id"] for j in self._d["jars"] if j["state"] == "locked"}
        while self._jars_due:
            self._look_at_jar(next(iter(self._jars_due)))

    def _look_at_table(self) -> None:
        with self._till.open("table") as wallet:
            wallet.call("refresh")
            accounts = {a["account_index"]: a for a in wallet.call("get_accounts")
                        ["subaddress_accounts"]}
            for night in list(self._d["nights"]):
                account = accounts.get(night["account"])
                if not account:
                    continue
                # The balance counts a payment as soon as it is announced, before any block has it.
                # That is enough to play: the player could only cheat themselves.
                here, ready = account["balance"], account["unlocked_balance"]
                if night["state"] == "waiting":
                    self._arrive(night, here)
                elif night["state"] == "closing" and here and here == ready:
                    self._prepare(wallet, night, here)
                elif night["state"] in ("done", "cancelled") and ready and ready == here:
                    # Coins that came after the evening was over were never in play: send them home.
                    wallet.call("sweep_all", address=self._d["home"],
                                account_index=night["account"])
                if night["state"] == "sending":
                    self._send(wallet, night)

    def _arrive(self, night: dict, amount: int) -> None:
        with self._lock:
            if amount < 2 * CHIPS * (LEAST // (2 * CHIPS)) or night["state"] != "waiting":
                return
            # More than was asked is not in play; it goes home at the end.
            night["unit"] = min(amount, night["asked"]) // (2 * CHIPS)
            night["seen"], night["state"] = amount, "playing"
            night["began"] = self.now()
            night["until"] = self.now() + 60 * self._limits()["minutes"]
            self._save()

    def _prepare(self, wallet, night: dict, amount: int) -> None:
        jar = self._jar(night["jar"])
        to_jar = night["house"] * night["unit"]
        home = amount - to_jar
        common = {"account_index": night["account"], "do_not_relay": True, "get_tx_metadata": True}
        if to_jar and home >= night["unit"]:
            made = wallet.call("transfer", destinations=[
                {"address": jar["address"], "amount": to_jar},
                {"address": self._d["home"], "amount": home}],
                subtract_fee_from_outputs=[int(home > to_jar)], **common)
            tx = {"hash": made["tx_hash"], "raw": made["tx_metadata"], "fee": made["fee"]}
        else:
            made = wallet.call("sweep_all", address=jar["address"] if to_jar else self._d["home"],
                               **common)
            if len(made["tx_hash_list"]) != 1:
                raise MoneroError("the evening does not fit into one payment")
            tx = {"hash": made["tx_hash_list"][0], "raw": made["tx_metadata_list"][0],
                  "fee": made["fee_list"][0]}
        with self._lock:
            night["tx"], night["state"], night["seen"] = tx, "sending", amount
            self._save()

    def _send(self, wallet, night: dict) -> None:
        tx = night["tx"]
        found = self._node.post("/get_transactions", {"txs_hashes": [tx["hash"]]}).get("txs", [])
        if not found:
            wallet.call("relay_tx", hex=tx["raw"])
        elif not found[0]["in_pool"]:
            with self._lock:
                night["state"], tx["raw"] = "done", None
                self._save()

    def _look_at_jar(self, jar_id: str) -> None:
        jar = self._jar(jar_id)
        if jar["state"] == "locked":
            with self._till.open("jar-" + jar_id, view=jar["view"], address=jar["address"],
                                 height=jar["height"]) as wallet:
                wallet.call("refresh")
                saved = wallet.call("get_balance", account_index=0)["balance"]
            if saved != jar["saved"]:
                with self._lock:
                    jar["saved"] = saved
                    self._save()
        self._jars_due.discard(jar_id)

    # Practice

    def pay_from_pocket(self) -> None:
        night = self._night("waiting")
        if not self._pocket or not night:
            raise Refused("There is nothing to pay.")
        self._pocket.pay(night["address"], night["asked"])

    def jump(self, to: str) -> None:
        with self._lock:
            if not self._pocket or self.beacon.name != "practice":
                raise Refused("Only the practice clock can jump.")
            if self._night("waiting", "playing"):
                raise Refused("End the evening first.")
            goal = self._jar(to)["opens"] + 60 if to != "tomorrow" else \
                dt.datetime.combine(self._today() + dt.timedelta(1), dt.time(20)).timestamp()
            self._d["ahead"] += max(0, goal - self.now())
            self._save()

    # What the page shows

    def state(self) -> dict:
        with self._lock:
            limits = dict(self._limits())
            jars = []
            for jar in self._d["jars"]:
                shown = {k: jar[k] for k in ("id", "name", "date", "saved", "state", "paper",
                                             "address", "view", "height", "clock")}
                shown |= {"paid": jar.get("paid", 0), "early": jar.get("early", False),
                          "friend": bool(jar["half"]), "due": jar["opens"] <= self.now(),
                          "days": max(0, (dt.date.fromisoformat(jar["date"]) - self._today()).days)}
                jars.append(shown)
            nights = []
            for night in self._d["nights"]:
                if night["state"] == "cancelled":
                    continue
                shown = {k: night[k] for k in ("id", "jar", "state", "day", "unit", "hand", "house",
                                               "promise", "word", "address", "asked", "seen")}
                shown |= {"ended": night.get("ended"), "count": len(night["rounds"]),
                          "left": max(0, int(night.get("until", 0) - self.now())),
                          "fee": night["tx"]["fee"] if night["tx"] else None,
                          "spins": [r["number"] for r in night["rounds"]
                                    if r["game"] == "roulette"][-12:]}
                if night["deal"]:
                    shown["deal"] = self._show_hand(self._hand(night)) | {
                        "stake": night["deal"]["stake"], "double": self._can_double(night)}
                nights.append(shown)
            return {
                "practice": bool(self._pocket), "clock": self.beacon.name, "home": self._d["home"],
                "today": self._today().isoformat(), "limits": limits, "loosen": self._d["loosen"],
                "jars": jars, "nights": nights, "why_not": self._why_not(),
                "pocket": self._pocket.balance if self._pocket else None, "trouble": self.trouble}
