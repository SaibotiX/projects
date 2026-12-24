"""The little world a text is acted out in: a reader, the people around them, and real wallets."""

import json
import shutil
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .chain import Chain, MoneroError

COIN = 10**12
LONGEST_WAIT = 720  # one day of blocks
# What a wallet can show its owner, under the names Monero's own English wallets use.
ITEMS = {
    "address": "primary address",
    "seed": "mnemonic seed",
    "spend_key": "secret spend key",
    "view_key": "secret view key",
    "birth_height": "wallet creation height",
    "current_height": "current block height",
    "key_images": "exported key images",
    "payment_proof": "transaction key of my payments to them",
}
_OTHERS, _READER = "others", "reader"


class WorldError(Exception):
    """The caller asked for something this world does not allow; the text says why."""


def atomic(amount) -> int:
    try:
        value = Decimal(str(amount)) * COIN
    except InvalidOperation:
        raise WorldError(f"not an amount in XMR: {amount!r}") from None
    if not value.is_finite() or value <= 0 or value != int(value):
        raise WorldError(f"not a positive amount in XMR: {amount!r}")
    return int(value)


def xmr(value: int) -> str:
    return format((Decimal(value) / COIN).normalize(), "f")


def check_spec(spec: dict) -> dict:
    """The world as the author described it, complete and valid."""

    def only(where: str, given, allowed: set) -> None:
        if not isinstance(given, dict) or set(given) - allowed:
            raise WorldError(f"{where} must be an object with only: {', '.join(sorted(allowed))}")

    only("world", spec, {"coins", "already_spent", "people", "situation"})
    coins = spec.get("coins", ["5"])
    if not isinstance(coins, list) or not 1 <= len(coins) <= 10:
        raise WorldError("coins must be a list of 1 to 10 amounts")
    if sum(map(atomic, coins)) > 500 * COIN:
        raise WorldError("coins may add up to at most 500 XMR")
    spent = spec.get("already_spent")
    if spent is not None and atomic(spent) + COIN // 10 > max(map(atomic, coins)):
        raise WorldError("already_spent must be at least 0.1 XMR less than the largest coin")
    people = spec.get("people")
    if not isinstance(people, dict) or not 1 <= len(people) <= 8:
        raise WorldError("people must name 1 to 8 people, places or devices")
    clean = {}
    for name, person in people.items():
        only(f"people.{name}", person, {"pays", "public", "invoices"})
        if "/" in name or name == "reader" or not name.strip():
            raise WorldError(f"choose another name than {name!r}")
        invoices = person.get("invoices", [])
        if not isinstance(invoices, list) or not all(isinstance(i, str) for i in invoices):
            raise WorldError(f"people.{name}.invoices must be a list of names")
        if person.get("pays") is not None and atomic(person["pays"]) > 100 * COIN:
            raise WorldError(f"people.{name}.pays may be at most 100 XMR")
        clean[name] = {
            "pays": None if person.get("pays") is None else str(person["pays"]),
            "public": bool(person.get("public", False)),
            "invoices": invoices,
        }
    return {
        "coins": [str(c) for c in coins],
        "already_spent": None if spent is None else str(spent),
        "people": clean,
        "situation": str(spec.get("situation", "")),
    }


def build(spec: dict, folder: Path, start) -> None:
    """Make the chain every reader of this world starts from. All of them get the same wallets.

    The people share one wallet, with an account each; the miner owns account 0."""
    chain = start(folder)
    done = False
    try:
        chain.others("create_wallet", filename=_OTHERS, language="English")
        bank = chain.others("get_address")["address"]
        addresses, funds = {}, []
        for account, (name, person) in enumerate(spec["people"].items(), start=1):
            addresses[name] = chain.others("create_account", label=name)["address"]
            for invoice in person["invoices"]:
                made = chain.others("create_address", account_index=account, label=invoice)
                addresses[f"{name}/{invoice}"] = made["address"]
            if person["pays"]:
                funds.append((addresses[name], atomic(person["pays"]) + COIN))
        chain.mine(110, bank)
        birth = chain.height()
        chain.reader("create_wallet", filename=_READER, language="English")
        reader = chain.reader("get_address")["address"]
        chain.others("refresh")
        for address, amount in [*((reader, atomic(coin)) for coin in spec["coins"]), *funds]:
            chain.others("transfer", destinations=[{"address": address, "amount": amount}])
        chain.mine(12, bank)
        if spec["already_spent"]:
            chain.reader("refresh")
            earlier = {"address": bank, "amount": atomic(spec["already_spent"])}
            chain.reader("transfer", destinations=[earlier])
        chain.mine(20, bank)
        for wallet in (chain.others, chain.reader):
            wallet("refresh")
            wallet("close_wallet")
        facts = {"birth": birth, "bank": bank, "addresses": addresses}
        (folder / "facts.json").write_text(json.dumps(facts))
        done = True
    finally:
        chain.stop()
        if not done:
            shutil.rmtree(folder, ignore_errors=True)


class World:
    """One reader's own copy. Every act is done with a real wallet, or refused by it."""

    def __init__(self, spec: dict, template: Path, folder: Path, start):
        self.spec, self._folder = spec, folder
        shutil.copytree(template, folder)
        facts = json.loads((folder / "facts.json").read_text())
        self._birth, self._bank, self._addresses = facts["birth"], facts["bank"], facts["addresses"]
        self._account = {name: i for i, name in enumerate(spec["people"], start=1)}
        self._labels: dict[str, str] = {}  # name of a further address of the reader -> address
        self._held: dict[str, list[tuple[str, str]]] = {name: [] for name in self._account}
        self._sent: dict[str, list[tuple[str, str, str]]] = {name: [] for name in self._account}
        self._swept: set[str] = set()
        self._paid_by: dict[str, str] = {}  # payer -> txid
        self._released: dict[str, int | str] = {}
        self._probes = 0
        self._chain = start(folder)
        try:
            self._chain.others("open_wallet", filename=_OTHERS)
            self._chain.reader("open_wallet", filename=_READER)
            self._own = self._chain.reader("get_address")["address"]
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        self._chain.stop()
        shutil.rmtree(self._folder, ignore_errors=True)

    def _person(self, name) -> str:
        if name not in self._account:
            raise WorldError(f"there is nobody called {name!r} here")
        return name

    # What the reader can do. Each returns what the reader then sees.

    def look(self) -> dict:
        self._chain.reader("refresh")
        money = self._chain.reader("get_balance", account_index=0)
        found = self._chain.reader("get_transfers", **{"in": True, "pool": True})
        arrivals = {t["txid"]: t for t in [*found.get("in", []), *found.get("pool", [])]}
        incoming = [
            {"from": who, "amount": xmr(arrivals[txid]["amount"]),
             "confirmations": self._confirmations(arrivals[txid])}
            for who, txid in self._paid_by.items() if txid in arrivals
        ]
        return {
            "balance": xmr(money["balance"]),
            "spendable_now": xmr(money["unlocked_balance"]),
            "current_block_height": self._chain.height(),
            "my_addresses": ["address", *self._labels],
            "incoming_payments": incoming,
        }

    @staticmethod
    def _confirmations(transfer: dict) -> int:
        return 0 if transfer["type"] == "pool" else transfer.get("confirmations", 0)

    def new_address(self, name) -> None:
        if not isinstance(name, str) or not name.strip() or name in self._labels or name in ITEMS:
            raise WorldError("give the new address a name of its own")
        made = self._chain.reader("create_address", account_index=0, label=name)
        self._labels[name] = made["address"]

    def pay(self, amount, to) -> None:
        if to not in self._addresses:
            raise WorldError(f"no address known for {to!r}")
        address = self._addresses[to]
        self._chain.reader("refresh")
        if amount == "all":
            self._swept.add(to.split("/")[0])
            made = self._chain.reader("sweep_all", address=address, get_tx_keys=True)
            sent = zip(made["tx_hash_list"], made["tx_key_list"])
        else:
            made = self._chain.reader(
                "transfer", get_tx_key=True,
                destinations=[{"address": address, "amount": atomic(amount)}],
            )
            sent = [(made["tx_hash"], made["tx_key"])]
        self._sent[to.split("/")[0]] += [(txid, key, address) for txid, key in sent]

    def wait(self, blocks) -> None:
        if not isinstance(blocks, int) or not 1 <= blocks <= LONGEST_WAIT:
            raise WorldError(f"blocks must be a whole number from 1 to {LONGEST_WAIT}")
        self._chain.mine(blocks, self._bank)

    def hand(self, item, to) -> None:
        to = self._person(to)
        if item == "address" or item in self._labels:
            address = self._own if item == "address" else self._labels[item]
            self._held[to].append(("address", address))
            self._pay_reader(to, address)
        elif item == "seed":
            self._held[to].append((item, self._secret("mnemonic")))
        elif item in ("spend_key", "view_key"):
            self._held[to].append((item, self._secret(item)))
        elif item == "birth_height":
            self._held[to].append(("height", str(self._birth)))
        elif item == "current_height":
            self._held[to].append(("height", str(self._chain.height())))
        elif item == "key_images":
            self._chain.reader("refresh")
            images = self._chain.reader("export_key_images", all=True)["signed_key_images"]
            self._held[to].append((item, json.dumps(images)))
        elif item == "payment_proof":
            if not self._sent[to]:
                raise WorldError("you have made no payment to them")
            self._held[to].append((item, json.dumps(self._sent[to])))
        else:
            raise WorldError(
                f"your wallet shows nothing called {item!r}; use its name exactly as listed"
            )

    def _secret(self, kind: str) -> str:
        return self._chain.reader("query_key", key_type=kind)["key"]

    def _pay_reader(self, name: str, address: str) -> None:
        amount = self.spec["people"][name]["pays"]
        if amount is None or name in self._paid_by:
            return
        self._chain.others("refresh")
        made = self._chain.others(
            "transfer", account_index=self._account[name],
            destinations=[{"address": address, "amount": atomic(amount)}],
        )
        self._paid_by[name] = made["tx_hash"]

    def release(self, to) -> None:
        """Hand over the goods or the service. It cannot be taken back, so the first time counts."""
        to = self._person(to)
        if to in self._released:
            raise WorldError("they already have it")
        self._chain.reader("refresh")
        count: int | str = "no payment"
        if to in self._paid_by:
            found = self._chain.reader("get_transfer_by_txid", txid=self._paid_by[to])
            count = self._confirmations(found["transfer"])
        self._released[to] = count

    # What it came to. Nothing here is judged from the reader's words.

    def outcome(self) -> dict[str, dict]:
        """For every person, what they hold and can do, tried out with what they were handed."""
        self._chain.mine(12, self._bank)  # settle everything, so that locks do not hide powers
        self._chain.reader("refresh")
        self._chain.others("refresh")
        truth = self._chain.reader("get_balance", account_index=0)["balance"]
        arrived = self._arrived(self._chain.reader)
        result = {name: self._measure(name) for name in self._account}
        # Last, because the other wallet's process is now used to open the reader's.
        for name, facts in result.items():
            facts.update(self._break_in(name, truth, arrived))
        return result

    @staticmethod
    def _arrived(wallet) -> set[str]:
        return {t["txid"] for t in wallet("get_transfers", **{"in": True}).get("in", [])}

    def _measure(self, name: str) -> dict:
        paid = [txid for txid, _, _ in self._sent[name]]
        received, invoices = 0, {}
        for transfer in self._chain.others(
            "get_transfers", account_index=self._account[name], **{"in": True}
        ).get("in", []):
            if transfer["txid"] in paid:
                received += transfer["amount"]
                label = next(
                    (k.split("/", 1)[1] for k, a in self._addresses.items()
                     if "/" in k and a == transfer["address"]), None)
                if label:
                    invoices[label] = invoices.get(label, 0) + transfer["amount"]
        if name in self._swept:  # fees differ by a hair from run to run
            received = round(received, -10)
            invoices = {label: round(amount, -10) for label, amount in invoices.items()}
        result = {
            "received": xmr(received),
            "payments": len(paid),
            "proof_of_payment": xmr(self._proved(name)),
            "released_after": self._released.get(name),
            "same_address_as": sorted(
                other for other in self._account if other != name and
                {v for k, v in self._held[name] if k == "address"}
                & {v for k, v in self._held[other] if k == "address"}
            ),
        }
        if self.spec["people"][name]["invoices"]:
            result["received_at"] = {k: xmr(v) for k, v in sorted(invoices.items())}
        return result

    def _proved(self, name: str) -> int:
        """What the transaction keys that this person holds prove, asked of the chain."""
        held = {tuple(p) for k, v in self._held[name] if k == "payment_proof" for p in json.loads(v)}
        total = sum(
            self._chain.others("check_tx_key", txid=txid, tx_key=key, address=address)["received"]
            for txid, key, address in held
        )
        return round(total, -10) if name in self._swept else total

    def _break_in(self, name: str, truth: int, arrived: set[str]) -> dict:
        """Open the reader's wallet with only what this person was handed or anyone can read."""
        public = [n for n, person in self.spec["people"].items() if person["public"]]
        held = [pair for owner in {name, *public} for pair in self._held[owner]]
        values = {kind: [v for k, v in held if k == kind] for kind, _ in held}
        height = min((int(h) for h in values.get("height", [])), default=0)
        probe = self._chain.others
        self._probes += 1
        file = f"probe{self._probes}"
        if "seed" in values or "spend_key" in values:
            # The seed is the spend key written as words, so either one restores the same wallet.
            words = values["seed"][0] if "seed" in values else self._secret("mnemonic")
            probe(
                "restore_deterministic_wallet", filename=file, password="", seed=words,
                restore_height=height,
            )
            full = True
        elif "view_key" in values and self._own in values.get("address", []):
            probe(
                "generate_from_keys", filename=file, password="", address=self._own,
                viewkey=values["view_key"][0], restore_height=height,
            )
            full = False
        else:
            return {"sees": "nothing", "can_spend": False}
        probe("refresh", start_height=height)
        if not full:
            for images in values.get("key_images", []):
                try:
                    probe("import_key_images", signed_key_images=json.loads(images))
                except MoneroError:
                    pass  # images of outputs this wallet did not find: it learns nothing from them
        money = probe("get_balance", account_index=0)
        if full and money["unlocked_balance"] > COIN // 100:
            made = probe(
                "transfer", do_not_relay=True,
                destinations=[{"address": self._bank, "amount": COIN // 1000}],
            )
            if not made["tx_hash"]:
                raise MoneroError("the restored wallet could not sign")
        balance = money["balance"]
        # A wallet restored from too late a height can show the right sum by luck, when the old
        # money has since moved. It still misses what arrived earlier, so that is asked first.
        if balance < truth or not arrived <= self._arrived(probe):
            sees = "too little"
        else:
            sees = "true balance" if balance == truth else "too much"
        return {"sees": sees, "can_spend": full}
