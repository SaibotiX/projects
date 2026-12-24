"""The shared purse of a page: a Monero wallet of three keys, two of which must sign.

Each host runs the same two halves. The *leading* half (make, pay) asks the other keepers one after the other; the
*answering* half (`answer`) does one step and trusts the leader with nothing: every key round is signed by the host it
comes from, and before the second signature a host works out for itself who should get how much."""

import secrets
import threading
from concurrent.futures import ThreadPoolExecutor

from .keys import Note, canon, signed
from .monero import MoneyError
from .page import KEEPERS, SIGNERS


class Refused(Exception):
    pass


class Purses:
    def __init__(self, host, wallets):
        self.host, self.store, self.key, self._wallets = host, host.store, host.key, wallets
        self._making, self._lock = {}, threading.Lock()

    # What one host does with its own key

    def _name(self, page, n):
        row = self.store.one("select wallet from purse where page=? and n=?", page, n)
        if not row:
            raise Refused("I hold no key to that purse")
        return row["wallet"]

    def mine(self, page):
        return [r["n"] for r in self.store.all("select n from purse where page=? order by n", page)]

    def look(self, page, n):
        """Reads what came in. Returns the sum that is on its way but in no block yet."""
        with self._wallets.use(self._name(page, n)) as wallet:
            wallet("refresh")
            seen = wallet("get_transfers", **{"in": True, "pool": True})
        today, found = self.host.today(), {}
        for t in seen.get("in", []):
            row = found.setdefault(t["txid"], {"txid": t["txid"], "amount": 0, "day": today,
                                               "pid": "" if t["payment_id"].strip("0") == "" else t["payment_id"]})
            row["amount"] += t["amount"]
        self.store.income(page, n, found.values())
        return sum(t["amount"] for t in seen.get("pool", []))

    def _signed(self, **says):
        return Note.write(self.key, **says).wire()

    def _make(self, ask):
        """One key round. ask: {page, n, run, keepers, step, infos}"""
        page, n, run, keepers, step = ask["page"], ask["n"], ask["run"], ask["keepers"], ask["step"]
        others = [k for k in keepers if k != self.key.id]
        if len(set(keepers)) != KEEPERS or len(others) != KEEPERS - 1 or not self.host.would_share(page, n, keepers):
            raise Refused("I would not share a purse with these hosts now")
        name = f"{page[:16]}-{n}-{run}"
        if not name.replace("-", "").isalnum() or len(name) > 40:
            raise Refused("not a name")
        with self._lock:
            making = self._making.setdefault(name, {"step": 0})
            if step != making["step"]:
                raise Refused("a key round is out of order")
            making["step"] += 1
        with self._wallets.use(name, create=step == 0) as wallet:
            if step == 0:
                info = wallet("prepare_multisig", enable_multisig_experimental=True)["multisig_info"]
            else:
                infos = []
                for wire in ask["infos"]:
                    note = Note(wire["body"], wire["sigs"])
                    says = note.says
                    if (says["run"], says["page"], says["n"], says["step"]) != (run, page, n, step - 1) or not note.true():
                        raise Refused("a key round is not signed by its host")
                    if note.by() <= set(others) and note.by():
                        infos.append((min(note.by()), says["info"]))
                if len(dict(infos)) != KEEPERS - 1:
                    raise Refused("a key round is missing")
                infos = [i for _, i in sorted(infos)]
                if step == 1:
                    info = wallet("make_multisig", multisig_info=infos, threshold=SIGNERS, password="")["multisig_info"]
                else:
                    info = wallet("exchange_multisig_keys", multisig_info=infos, password="")["multisig_info"]
            state = wallet("is_multisig")
            if state["multisig"] and state["ready"]:
                if (state["threshold"], state["total"]) != (SIGNERS, KEEPERS):
                    raise Refused("the wallet made another kind of purse")
                making["address"] = wallet("get_address", account_index=0)["address"]
                making["view"] = wallet("query_key", key_type="view_key")["key"]
                wallet("store")
                return {"done": True, "address": making["address"], "view": making["view"]}
        return {"done": False, "info": self._signed(kind="round", page=page, n=n, run=run, step=step, info=info)}

    def _own(self, ask):
        """Signs that this is the page's purse, if it is the one made together."""
        note = Note(ask["body"], ask.get("sigs", {}))
        says = note.says
        name = f"{says['page'][:16]}-{says['n']}-{says['run']}"
        making = self._making.get(name, {})
        if says["kind"] != "purse" or making.get("address") != says["address"] or making.get("view") != says["view"] \
                or self.key.id not in says["keepers"] or abs(says["day"] - self.host.today()) > 1:
            raise Refused("that is not the purse we made")
        self.store.run("insert or replace into purse values(?,?,?,?)", says["page"], says["n"], name, says["address"])
        self._making.pop(name)
        return {"sig": self.key.sign(note.body)}

    def _export(self, ask):
        with self._wallets.use(self._name(ask["page"], ask["n"])) as wallet:
            wallet("refresh")
            return {"info": wallet("export_multisig_info")["info"]}

    def _import(self, ask):
        with self._wallets.use(self._name(ask["page"], ask["n"])) as wallet:
            wallet("import_multisig_info", info=ask["infos"])
            wallet("refresh")
        return {}

    def _second(self, ask):
        """The second signature, given only to exactly the payment this host would have made itself."""
        page, n, kind = ask["page"], ask["n"], ask["what"]
        plan = self.host.plan(page, n, kind, ask["through"])
        if not plan:
            raise Refused("I see nothing to pay")
        purse = self.host.book(page).purses[n].says
        with self._wallets.use(self._name(page, n)) as wallet:
            found = wallet("describe_transfer", multisig_txset=ask["txset"])["desc"]
            if len(found) != 1:
                raise Refused("one payment at a time")
            found, everything = found[0], plan[0]["amount"] is None
            wanted, given = {}, {}
            for p in plan:
                wanted[p["address"]] = wanted.get(p["address"], 0) + (p["amount"] or 0)
            for r in found["recipients"]:
                given[r["address"]] = given.get(r["address"], 0) + r["amount"]
            if everything:
                if set(given) != set(wanted) or found["change_amount"]:
                    raise Refused("the coins would go elsewhere")
            elif given != wanted and not (ask["short"] and set(given) == set(wanted)
                                          and all(wanted[a] - found["fee"] <= given[a] <= wanted[a] for a in wanted)):
                raise Refused("the sums are not those in my book")
            if found["change_amount"] and found["change_address"] != purse["address"]:
                raise Refused("the change would go elsewhere")
            if found["fee"] > self.host.reserve() * 4 or found["unlock_time"]:
                raise Refused("the fee is too high")
            made = wallet("sign_multisig", tx_data_hex=ask["txset"])
            if len(made["tx_hash_list"]) != 1:
                raise Refused("the signature is not complete")
            slip = Note.write(self.key, kind="slip", what=kind, page=page, purse=n, day=self.host.today(),
                              since=self.host.book(page).owed_since(), through=ask["through"], txid=made["tx_hash_list"][0], fee=found["fee"],
                              to=[{"who": p["who"], "days": p["days"], "amount": given[p["address"]]} for p in plan])
            # Written down before it is sent: whatever breaks now, no host pays this a second time.
            self.store.keep(slip)
            try:
                wallet("submit_multisig", tx_data_hex=made["tx_data_hex"])
            except MoneyError as error:
                if type(error) is MoneyError:  # refused, so it is certain that nothing was paid
                    self.store.run("delete from note where name=?", slip.name)
                raise
        return slip.wire()

    STEPS = {"make": _make, "own": _own, "export": _export, "import": _import, "second": _second}

    def answer(self, step, ask):
        return self.STEPS[step](self, ask)

    # What the leading host does

    def _round(self, step, asks):
        """Asks several hosts the same step at once, itself among them."""
        def one(item):
            who, ask = item
            return who, self.answer(step, ask) if who == self.key.id else self.host.ask(who, f"purse/{step}", ask, 240)
        with ThreadPoolExecutor(len(asks)) as pool:
            return dict(pool.map(one, asks.items()))

    def make(self, page, n, keepers):
        run, infos = secrets.token_hex(3), []
        for step in range(8):
            answers = self._round("make", {k: {"page": page, "n": n, "run": run, "keepers": keepers, "step": step,
                                              "infos": infos} for k in keepers})
            if all(a["done"] for a in answers.values()):
                break
            infos = [a["info"] for a in answers.values()]
        made = {(a["address"], a["view"]) for a in answers.values()}
        if len(made) != 1:
            raise Refused("the hosts did not arrive at the same purse")
        address, view = made.pop()
        note = Note(canon({"kind": "purse", "page": page, "n": n, "run": run, "keepers": keepers, "address": address,
                           "view": view, "day": self.host.today()}), {})
        for who, answer in self._round("own", {k: {"body": note.body} for k in keepers}).items():
            if not signed(who, note.body, answer["sig"]):
                raise Refused("a host did not sign for the purse")
            note.sigs[who] = answer["sig"]
        return note

    def pay(self, page, n, what, through, living):
        """Pays what the plan says and returns the slip with both signatures."""
        plan = self.host.plan(page, n, what, through)
        if not plan or len(living) < SIGNERS:
            return None
        ask = {"page": page, "n": n}
        infos = self._round("export", {k: ask for k in living})
        self._round("import", {k: {**ask, "infos": [infos[o]["info"] for o in living if o != k]} for k in living})
        with self._wallets.use(self._name(page, n)) as wallet:
            short = False
            if plan[0]["amount"] is None:
                made = wallet("sweep_all", address=plan[0]["address"], account_index=0)
            else:
                to = [{"address": p["address"], "amount": p["amount"]} for p in plan]
                try:
                    made = wallet("transfer", destinations=to, account_index=0)
                except MoneyError as error:
                    if "not enough" not in str(error) and "enough" not in str(error):
                        raise
                    short = True  # the last coins: the hosts carry the fee
                    made = wallet("transfer", destinations=to, account_index=0,
                                  subtract_fee_from_outputs=list(range(len(to))))
        second = next(k for k in living if k != self.key.id)
        wire = self.host.ask(second, "purse/second", {**ask, "what": what, "through": through, "short": short,
                                                      "txset": made["multisig_txset"]}, 240)
        slip = Note(wire["body"], wire["sigs"])
        if not slip.true() or slip.by() != {second} or (slip.says["page"], slip.says["purse"], slip.says["what"],
                                                       slip.says["through"]) != (page, n, what, through):
            raise Refused("the slip does not fit the payment")
        return slip.add(self.key)

    def confirm(self, slip):
        """A slip with one signature is what a crash leaves behind. True: it was paid; False: the chain does not know it."""
        with self._wallets.use(self._name(slip.says["page"], slip.says["purse"])) as wallet:
            wallet("refresh")
            try:
                found = wallet("get_transfer_by_txid", txid=slip.says["txid"])["transfer"]
            except MoneyError as error:
                if type(error) is MoneyError:
                    return False
                raise
        return found["fee"] == slip.says["fee"]
