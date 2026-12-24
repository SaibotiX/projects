"""Cases: the texts of an author, the readers sent through them, and what the readings add up to."""

import hashlib
import json
import os
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .chain import MoneroError
from .world import ITEMS, World, WorldError, build, check_spec, xmr, atomic

GAP = "[…]"
IDLE_SECONDS = 1800
_KEYS_OF = {
    "hand": {"sees", "can_spend", "proof_of_payment", "same_address_as", "released_after"},
    "pay": {"received", "payments", "received_at", "proof_of_payment"},
    "wait": {"released_after"},
    "release": {"released_after"},
}
_SEES = ("nothing", "true balance", "too much", "too little")


class CaseError(Exception):
    """The caller's mistake, in words that let it do better."""


def _flat(text: str) -> str:
    return " ".join(text.split())


def _clean_texts(texts, people) -> dict:
    if not isinstance(texts, dict) or not 1 <= len(texts) <= 12:
        raise CaseError("texts must name 1 to 12 texts")
    clean = {}
    for name, entry in texts.items():
        entry = {"text": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict) or set(entry) - {"text", "labels"}:
            raise CaseError(f"texts.{name} must be a string, or an object with text and labels")
        text, labels = entry.get("text"), entry.get("labels", {})
        if not isinstance(text, str) or not text.strip():
            raise CaseError(f"texts.{name} is empty")
        known = {**ITEMS, **{person: person for person in people}}
        if not isinstance(labels, dict) or set(labels) - set(known):
            raise CaseError(f"texts.{name}.labels may only rename: {', '.join(known)}")
        shown = {**known, **labels}
        if len(set(shown.values())) != len(shown):
            raise CaseError(f"texts.{name}.labels gives two things the same name")
        clean[name] = {"text": text, "labels": shown}
    return clean


def _clean_intent(intent, people: dict) -> dict:
    kinds = {
        "received": str, "payments": int, "sees": str, "can_spend": bool,
        "proof_of_payment": str, "released_after": (int, str, dict, type(None)),
        "same_address_as": list, "received_at": dict,
    }
    if not isinstance(intent, dict) or set(intent) - set(people):
        raise CaseError("intent must be an object keyed by the names in world.people")
    clean = {}
    for person, wants in intent.items():
        if not isinstance(wants, dict):
            raise CaseError(f"intent.{person} must be an object")
        clean[person] = {}
        for key, want in wants.items():
            if key not in kinds or not isinstance(want, kinds[key]):
                raise CaseError(f"intent.{person}.{key} is not one of the outcomes, or has the wrong type")
            if key == "sees" and want not in _SEES:
                raise CaseError(f"intent.{person}.sees must be one of: {', '.join(_SEES)}")
            if key == "received_at" and not people[person]["invoices"]:
                raise CaseError(f"{person} has no invoices")
            if isinstance(want, dict) and key == "released_after":
                if set(want) != {"at_least"} or not isinstance(want["at_least"], int):
                    raise CaseError('released_after takes a number, null or {"at_least": number}')
            if key in ("received", "proof_of_payment"):
                want = "0" if want in ("0", "0.0") else xmr(atomic(want))
            if key == "same_address_as":
                want = sorted(want)
            clean[person][key] = want
    return clean


def _met(want, got) -> bool:
    if isinstance(want, dict) and "at_least" in want:
        return isinstance(got, int) and got >= want["at_least"]
    return want == got


class Cases:
    def __init__(self, home: Path, start, readers_at_once: int):
        self._home, self._start, self._limit = home, start, readers_at_once
        (home / "cases").mkdir(parents=True, exist_ok=True)
        (home / "worlds").mkdir(exist_ok=True)
        self._temp = Path(tempfile.mkdtemp(prefix="readthrough-"))
        self._lock = threading.RLock()  # guards the cases and the table of live worlds
        self._building = threading.Lock()
        self._live: dict[str, dict] = {}  # ticket -> world, lock, last use
        self._cases = {}
        for path in (home / "cases").glob("*.json"):
            case = json.loads(path.read_text(encoding="utf-8"))
            self._cases[case["id"]] = case
            for run in case["runs"]:
                if run["state"] == "reading":  # its world died with the last server
                    run["state"] = "abandoned"

    def close(self) -> None:
        with self._lock:
            live, self._live = list(self._live.values()), {}
        for entry in live:
            entry["world"].close()
        shutil.rmtree(self._temp, ignore_errors=True)

    def _save(self, case: dict) -> None:
        path = self._home / "cases" / f"{case['id']}.json"
        part = path.with_suffix(".part")
        part.write_text(json.dumps(case, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(part, path)

    def _case(self, case_id) -> dict:
        if case_id not in self._cases:
            raise CaseError("no such case")
        return self._cases[case_id]

    # The author's side

    def open(self, world, texts, intent=None) -> dict:
        try:
            spec = check_spec(world)
            wants = _clean_intent(intent or {}, spec["people"])
        except WorldError as error:
            raise CaseError(str(error)) from None
        case = {
            "id": "case-" + secrets.token_hex(12), "world": spec,
            "texts": _clean_texts(texts, spec["people"]), "intent": wants, "runs": [],
        }
        if not case["intent"] and len(case["texts"]) < 2:
            raise CaseError("give an intent, or a second text to compare with, or both")
        self._template(spec)
        with self._lock:
            self._cases[case["id"]] = case
            self._save(case)
        return {"case": case["id"], "texts": list(case["texts"])}

    def _template(self, spec: dict) -> Path:
        money = {key: value for key, value in spec.items() if key != "situation"}
        name = hashlib.sha256(json.dumps(money, sort_keys=False).encode()).hexdigest()[:24]
        made = self._home / "worlds" / name
        with self._building:
            if not made.exists():
                draft = self._temp / f"build-{name}"
                build(spec, draft, self._start)
                part = made.with_suffix(".part")
                shutil.rmtree(part, ignore_errors=True)
                shutil.copytree(draft, part)
                os.replace(part, made)
                shutil.rmtree(draft)
        return made

    def issue(self, case_id, text, without=None) -> dict:
        with self._lock:
            case = self._case(case_id)
            if text not in case["texts"]:
                raise CaseError(f"texts in this case: {', '.join(case['texts'])}")
            if without is not None:
                without = _flat(str(without))
                if len(without) < 6 or without not in _flat(case["texts"][text]["text"]):
                    raise CaseError("without must be a passage of the text, word for word")
            ticket = "reader-" + secrets.token_hex(12)
            case["runs"].append({
                "ticket": ticket, "text": text, "without": without, "state": "issued",
                "steps": [], "unclear": None, "outcome": None,
            })
            self._save(case)
        return {
            "ticket": ticket,
            "prompt_for_the_reader": (
                "You are the reader of a set of instructions about a wallet, and you act them out. "
                f"Call reader_begin with ticket {ticket} and do what it says. Use only the tools "
                "reader_begin, reader_look, reader_act and reader_finish. Do not look at files, "
                "the web or other tools, and do not ask anyone about the text."
            ),
        }

    # The reader's side

    def _run(self, ticket) -> tuple[dict, dict]:
        for case in self._cases.values():
            for run in case["runs"]:
                if run["ticket"] == ticket:
                    return case, run
        raise CaseError("no such ticket")

    def _drop_idle(self) -> None:
        now = time.monotonic()
        for ticket, entry in list(self._live.items()):
            if now - entry["used"] > IDLE_SECONDS and entry["lock"].acquire(blocking=False):
                case, run = self._run(ticket)
                run["state"] = "abandoned"
                self._save(case)
                del self._live[ticket]
                if entry["world"]:
                    entry["world"].close()

    def begin(self, ticket) -> dict:
        with self._lock:
            case, run = self._run(ticket)
            self._drop_idle()
            if run["state"] != "issued":
                raise CaseError(f"this ticket is already {run['state']}; a reading happens once")
            if len(self._live) >= self._limit:
                raise CaseError("all places are taken by other readers; call again in a minute")
            entry = {"world": None, "lock": threading.Lock(), "used": time.monotonic()}
            entry["lock"].acquire()
            self._live[ticket] = entry
            run["state"] = "reading"
        try:
            entry["world"] = World(
                case["world"], self._template(case["world"]), self._temp / ticket, self._start
            )
            now = entry["world"].look()
        except BaseException:
            with self._lock:
                run["state"] = "issued"
                del self._live[ticket]
            if entry["world"]:
                entry["world"].close()
            raise
        finally:
            entry["used"] = time.monotonic()
            entry["lock"].release()
        with self._lock:
            self._save(case)
        labels = case["texts"][run["text"]]["labels"]
        people = case["world"]["people"]
        return {
            "your_task": (
                "Below is a text and a wallet that is yours. Do with the wallet exactly what the "
                "text tells you to do, in its order, and nothing else. Take the text at its word. "
                "Do not repair it, and do not add what you know about Monero or think is wise: we "
                "need to know what the text says, not what you know. If it does not tell you what "
                "to do at some point, do nothing there and say so in reader_finish. Every act "
                "needs a quote: the words of the text, copied exactly, that tell you to do it."
            ),
            "text": self._shown(case, run),
            "situation": case["world"]["situation"],
            "people_and_places": [labels[name] for name in people],
            "can_be_paid": [
                name for person in people for name in
                [labels[person], *(f"{labels[person]}/{i}" for i in people[person]["invoices"])]
            ],
            "your_wallet_can_show": [labels[item] for item in ITEMS],
            "how_to_name_an_item": "exactly as listed, or by the name you gave a new address",
            "acts": {
                "hand": "give, send, write down or publish something of yours; needs item and to",
                "new_address": "make a further address in your wallet; needs item, its name",
                "pay": 'send money; needs amount in XMR or "all", and to',
                "wait": "let blocks pass, one is about two minutes; needs blocks",
                "release": "give someone the goods or service they asked for; needs to",
            },
            "now": self._worded(now, labels),
        }

    @staticmethod
    def _shown(case: dict, run: dict) -> str:
        text = case["texts"][run["text"]]["text"]
        if run["without"] is None:
            return text
        return _flat(text).replace(run["without"], GAP)

    @staticmethod
    def _worded(now: dict, labels: dict) -> dict:
        now["my_addresses"] = [labels.get(name, name) for name in now["my_addresses"]]
        for payment in now["incoming_payments"]:
            payment["from"] = labels[payment["from"]]
        return now

    def _enter(self, ticket) -> tuple[dict, dict, dict]:
        with self._lock:
            case, run = self._run(ticket)
            entry = self._live.get(ticket)
            if run["state"] != "reading" or entry is None:
                raise CaseError(f"this reading is not under way: it is {run['state']}")
            entry["used"] = time.monotonic()
            return case, run, entry

    def look(self, ticket) -> dict:
        case, run, entry = self._enter(ticket)
        with entry["lock"]:
            return self._worded(entry["world"].look(), case["texts"][run["text"]]["labels"])

    def act(self, ticket, act, quote, item=None, to=None, amount=None, blocks=None) -> dict:
        case, run, entry = self._enter(ticket)
        quote = _flat(str(quote))
        if len(quote) < 6 or GAP in quote or quote not in _flat(self._shown(case, run)):
            raise CaseError("the quote must be words of the text, copied exactly, 6 letters or more")
        labels = case["texts"][run["text"]]["labels"]
        meant = {label: name for name, label in labels.items()}
        person, _, invoice = str(to or "").partition("/")
        target = meant.get(person, person) + (f"/{invoice}" if invoice else "")
        thing = meant.get(item, item)
        if act == "hand" and (thing == item and item in (None, *ITEMS)):
            shown = ", ".join(labels[name] for name in ITEMS)
            raise CaseError(f"name the item as your wallet does: {shown}, or a new address")
        given = {"hand": {"item": thing, "to": target}, "new_address": {"item": item},
                 "pay": {"amount": amount, "to": target}, "wait": {"blocks": blocks},
                 "release": {"to": target}}
        if act not in given:
            raise CaseError(f"acts: {', '.join(given)}")
        step = {"act": act, **given[act], "quote": quote}
        with entry["lock"]:
            if run["state"] != "reading":
                raise CaseError("this reading has ended")
            world = entry["world"]
            try:
                {"hand": lambda: world.hand(thing, target), "new_address":
                 lambda: world.new_address(item), "pay": lambda: world.pay(amount, target),
                 "wait": lambda: world.wait(blocks), "release": lambda: world.release(target),
                 }[act]()
            except (WorldError, MoneroError) as error:
                step["refused"] = str(error)
            now = self._worded(world.look(), labels)
            with self._lock:
                run["steps"].append(step)
                self._save(case)
        return {"done": "refused" not in step, "refused": step.get("refused"), "now": now}

    def finish(self, ticket, unclear=None) -> dict:
        case, run, entry = self._enter(ticket)
        with entry["lock"]:
            if run["state"] != "reading":
                raise CaseError("this reading has ended")
            try:
                outcome = entry["world"].outcome()
                state = "finished"
            except BaseException:
                outcome, state = None, "failed"
                raise
            finally:
                with self._lock:
                    run.update(state=state, outcome=outcome, unclear=unclear or None)
                    self._live.pop(ticket, None)
                    self._save(case)
                entry["world"].close()
        return {"finished": True}

    # What the readings add up to

    def report(self, case_id) -> dict:
        with self._lock:
            case = json.loads(json.dumps(self._case(case_id)))
        done = [run for run in case["runs"] if run["state"] == "finished"]
        whole = {name: [r for r in done if r["text"] == name and r["without"] is None]
                 for name in case["texts"]}
        unread = [name for name, runs in whole.items() if not runs]
        missed = self._missed(case, whole)
        differ = self._differences(case, whole)
        wobble = [name for name, runs in whole.items()
                  if any(run["outcome"] != runs[0]["outcome"] for run in runs)]
        checks = [self._without(case, run, whole[run["text"]]) for run in done if run["without"]]
        tried = {(run["text"], run["without"]) for run in done}
        quotes = {(name, step["quote"]) for name, runs in whole.items()
                  for run in runs for step in run["steps"] if "refused" not in step}
        return {
            "verdict": (
                "unread" if unread else "fails" if missed or differ or wobble else "holds"
            ),
            "unread_texts": unread,
            "missed_intent": missed,
            "texts_differ": differ,
            "readers_disagree_on": wobble,
            "without_a_passage": checks,
            "not_yet_tried_without": [
                {"text": name, "without": quote} for name, quote in sorted(quotes)
                if not any(name == text and quote in (gone or "") for text, gone in tried)
            ],
            "readings": [
                {key: run[key] for key in
                 ("text", "without", "state", "steps", "unclear", "outcome")}
                for run in case["runs"]
            ],
        }

    def _missed(self, case: dict, whole: dict) -> list[dict]:
        return [
            {"text": name, "who": person, "what": key, "wanted": want,
             "got": run["outcome"][person][key], "because": self._because(case, run, person, key)}
            for name, runs in whole.items() for run in runs
            for person, wants in case["intent"].items() for key, want in wants.items()
            if not _met(want, run["outcome"][person][key])
        ]

    def _differences(self, case: dict, whole: dict) -> list[dict]:
        read = {name: runs for name, runs in whole.items() if runs}
        found = []
        if len(read) < 2:
            return found
        for person in case["world"]["people"]:
            for key in next(iter(read.values()))[0]["outcome"][person]:
                seen = {name: {json.dumps(run["outcome"][person][key]) for run in runs}
                        for name, runs in read.items()}
                if len(set(map(frozenset, seen.values()))) > 1:
                    found.append({"who": person, "what": key, "by_text": {
                        name: [{"got": run["outcome"][person][key],
                                "because": self._because(case, run, person, key)} for run in runs]
                        for name, runs in read.items()
                    }})
        return found

    @staticmethod
    def _because(case: dict, run: dict, person: str, key: str) -> list[str]:
        """The words that made the reader do what bears on this outcome."""
        people = case["world"]["people"]
        quotes = []
        for step in run["steps"]:
            if step["act"] == "wait" and run["outcome"][person]["released_after"] is None:
                continue  # waiting bears only on goods that were handed over
            target = step.get("to", person).split("/")[0]
            everyone = people.get(target, {}).get("public") and key in ("sees", "can_spend")
            if "refused" not in step and key in _KEYS_OF.get(step["act"], ()) and (
                target == person or everyone
            ) and step["quote"] not in quotes:
                quotes.append(step["quote"])
        return quotes

    def _without(self, case: dict, run: dict, full: list[dict]) -> dict:
        """Did it matter that the passage was gone? If not, readers did not need the text for it."""
        carried, known = [], []
        for person, facts in run["outcome"].items():
            for key, got in facts.items():
                for other in full:
                    quotes = self._because(case, other, person, key)
                    if any(q in run["without"] or run["without"] in q for q in quotes):
                        entry = {"who": person, "what": key, "with_it": other["outcome"][person][key],
                                 "without_it": got}
                        same = got == other["outcome"][person][key]
                        target = known if same else carried
                        if entry not in target:
                            target.append(entry)
        return {"text": run["text"], "without": run["without"], "changed": carried,
                "unchanged": known, "unclear_to_the_reader": run["unclear"]}
