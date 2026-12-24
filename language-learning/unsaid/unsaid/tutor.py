"""The five things an agent can ask for."""

from datetime import date

from .memory import Memory
from .parse import Parser
from .profile import KINDS, Profile, limit
from .structures import STRUCTURES, find

BARELY = 0.2        # share of native use under which a structure that does occur is still a finding
WORTH_NOTING = 3    # expected uses from which a silence is listed as undecided
LONGEST = 200_000   # characters in one call


class Refused(Exception):
    """The request cannot be carried out; the message says what to do instead."""


def one_in(chance):
    if chance >= 0.1:
        return f"{chance:.0%}"
    if chance < 1e-9:
        return "under 1 in 1,000,000,000"
    return f"1 in {float(f'{1 / chance:.2g}'):,.0f}"


class Tutor:
    def __init__(self, memory=None):
        self.memory = memory or Memory()
        self.profile = Profile()
        self.parser = Parser()

    def count(self, text):
        if len(text) > LONGEST:
            raise Refused(f"At most {LONGEST:,} characters in one call; send it in parts.")
        words, counts, quotes = 0, {}, {}
        for sentence in self.parser(text):
            words += len(sentence.words())
            for key, tokens in find(sentence).items():
                if key in STRUCTURES or key in self.profile.keys:
                    counts[key] = counts.get(key, 0) + len(tokens)
                    quotes.setdefault(key, sentence.text)
        return words, counts, quotes

    def structure(self, name):
        if name not in STRUCTURES:
            raise Refused(f"There is no structure '{name}'. Call structures for the list.")
        return STRUCTURES[name]

    def listen(self, learner, text, speaker="learner", corrected=None, session=None, kind="chat",
               invitation=None):
        if kind not in KINDS or speaker not in ("learner", "tutor"):
            raise Refused("kind is chat or essay; speaker is learner or tutor.")
        if speaker == "tutor" and (corrected or invitation):
            raise Refused("corrected and invitation belong to the learner's words only.")
        words, counts, quotes = self.count(text)
        if not words:
            raise Refused("There is no word in this text.")
        broken = {}
        if corrected:
            meant = self.count(corrected)[1]
            broken = {k: n - counts.get(k, 0) for k, n in meant.items()
                      if k in STRUCTURES and n > counts.get(k, 0)}
        answer, taken = {}, None
        if invitation:
            row = self.memory.invitation(learner, invitation)
            if row is None:
                raise Refused(f"There is no invitation {invitation} for this learner.")
            if row[2] is not None:
                raise Refused(f"Invitation {invitation} has been answered already.")
            taken = bool(counts.get(row[0]) or broken.get(row[0]))
            answer["invitation"] = {"structure": row[0], "outcome":
                                    "broken attempt" if taken and not counts.get(row[0])
                                    else "used" if taken else "not used"}
        before = self.history(learner, speaker)
        self.memory.hear(learner, speaker, session or date.today().isoformat(), kind, words, counts,
                         broken, invitation, taken)
        answer["words"] = words
        answer["words_so_far"] = before["words"] + words
        if speaker == "learner":
            answer["rare_for_them"] = [
                {"structure": k, "about": STRUCTURES[k].about, "used_before": used,
                 "odds_of_so_few_until_now": one_in(chance), "sentence": quotes[k]}
                for k in STRUCTURES if k in quotes
                for used in [before["heard"].get(k, 0)] if used <= 3
                for chance in [self.profile.judge(k, used, before["texts"])[1]] if chance < 0.05]
        return answer

    def misheard(self, learner, structure):
        self.structure(structure)
        if not self.memory.unhear(learner, structure):
            raise Refused(f"No use of {structure} is counted for '{learner}'.")
        past = self.history(learner, "learner")
        return {"structure": structure, "used": past["heard"].get(structure, 0)}

    def history(self, learner, speaker):
        rows = self.memory.sessions(learner, speaker)
        heard, broken, last = {}, {}, {}
        for i, (_, _, counts, wrong) in enumerate(rows):
            for key, n in counts.items():
                heard[key] = heard.get(key, 0) + n
                last[key] = i
            for key, n in wrong.items():
                broken[key] = broken.get(key, 0) + n
                last[key] = i
        return {"texts": [(kind, words) for kind, words, *_ in rows], "heard": heard,
                "broken": broken, "last": last, "words": sum(r[1] for r in rows)}

    def findings(self, past):
        """Sorts every structure and small word into missing, dropped, barely and undecided."""
        found = {"missing": [], "dropped": [], "barely": [], "undecided": []}
        for key in self.profile.keys:
            used = past["heard"].get(key, 0) + past["broken"].get(key, 0)
            expected, chance, needed = self.profile.judge(key, used, past["texts"])
            entry = {"structure": key, "used": used, "native_would": round(expected, 1),
                     "odds": one_in(chance)}
            if chance < limit(key) and not used:
                found["missing"].append(entry)
            elif chance < limit(key) and used <= BARELY * expected:
                found["barely"].append(entry)
            elif not used and expected >= WORTH_NOTING:
                found["undecided"].append({**entry, "more_words_needed": needed})
            elif used:
                since = past["texts"][past["last"][key] + 1:]
                expected, chance, _ = self.profile.judge(key, 0, since)
                if chance < limit(key):
                    found["dropped"].append(
                        {**entry, "words_since_last_use": sum(n for _, n in since),
                         "native_would_since": round(expected, 1), "odds": one_in(chance)})
        for entries in found.values():
            entries.sort(key=lambda e: -e["native_would"])
        return found

    def silences(self, learner):
        past = self.history(learner, "learner")
        if not past["words"]:
            raise Refused(f"Nothing was heard from '{learner}' yet. Call listen first.")
        found, invited = self.findings(past), self.memory.invitations(learner)
        tutor = self.history(learner, "tutor")
        tutor_missing = {e["structure"]: e for e in self.findings(tutor)["missing"]
                         if e["structure"] in STRUCTURES} if tutor["words"] else {}
        report = {"learner": learner, "words": past["words"], "sessions": len(past["texts"])}
        for name, entries in found.items():
            grammar = [e for e in entries if e["structure"] in STRUCTURES]
            missing = {e["structure"] for e in grammar}
            report[name] = []
            for e in grammar:
                one = STRUCTURES[e["structure"]]
                if name == "missing" and one.parent in missing:
                    continue
                e["about"] = one.about
                if name != "undecided":
                    e["natives_say"] = self.profile.examples[one.id]
                if one.id in invited:
                    asked, free, taken = invited[one.id]
                    e["invited"] = {"answers": asked, "used": taken, "used_unprompted": free}
                if one.id in tutor_missing:
                    e["you_never_say_it_either"] = True
                report[name].append(e)
        report["small_words_missing"] = [e["structure"][5:] for e in found["missing"]
                                         if e["structure"].startswith("word:")]
        report["broken"] = [{"structure": k, "broken": n, "correct": past["heard"].get(k, 0)}
                            for k, n in sorted(past["broken"].items(), key=lambda i: -i[1])]
        if tutor["words"]:
            report["you_as_tutor"] = {"words": tutor["words"],
                                      "never_said": [e["structure"] for e in tutor_missing.values()]}
        if invited:
            report["invited"] = {k: {"answers": a, "used": t, "used_unprompted": f}
                                 for k, (a, f, t) in invited.items()}
        return report

    def invite(self, learner, structure, question, natural_answer):
        self.structure(structure)
        if not self.count(natural_answer)[1].get(structure):
            raise Refused(f"Your own natural answer does not use {structure}, so the question does "
                          "not call for it, and a learner who leaves it out has avoided nothing. "
                          "Ask something else.")
        echo = bool(self.count(question)[1].get(structure))
        answer = {"invitation": self.memory.invite(learner, structure, echo)}
        if echo:
            answer["warning"] = ("Your question uses the structure itself. A learner may only repeat "
                                 "it, so a use will not count as unprompted.")
        return answer

    def structures(self, name=None):
        if name:
            one = self.structure(name)
            rates = {r: round(1000 * v[name][0], 2) for r, v in self.profile.registers.items()}
            return {"structure": name, "about": one.about, "part_of": one.parent or None,
                    "native_uses_per_1000_words": rates, "natives_say": self.profile.examples[name]}
        return {s.id: s.about for s in STRUCTURES.values()}

    def forget(self, learner):
        return {"records_deleted": self.memory.forget(learner)}
