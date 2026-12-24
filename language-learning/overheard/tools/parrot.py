"""How far does a plain program get? It speaks Spanish from templates, without understanding anything.

    python3 tools/parrot.py FOLDER [--pad] [--talks N] [--sheets FILE]

It plays both speakers from their own sheets, and two listeners who are told the answer, so only the
rules of the program stand against it. --pad mixes in sentences of the collection to seem new.
--sheets writes what an honest listener would get, to see whether anybody can find the slip.
"""

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from overheard import lexicon as lex  # noqa: E402
from overheard.ledger import Refused  # noqa: E402
from overheard.pages import examples  # noqa: E402
from overheard.site import Site  # noqa: E402

HOURS = dict(zip(lex.HOURS, "las nueve;las diez;las once;las doce;la una;las dos;las tres;las cuatro;las cinco;las seis;las siete;las ocho".split(";")))
FULL = {"bakery": "la panadería", "market": "el mercado", "library": "la biblioteca", "station": "la estación", "café": "el café",
        "post office": "correos", "pharmacy": "la farmacia", "school": "la escuela", "park": "el parque", "bridge": "el puente",
        "church": "la iglesia", "harbour": "el puerto", "cake": "un pastel", "eggs": "unos huevos", "flowers": "unas flores",
        "wine": "una botella de vino", "jam": "mermelada", "bread": "pan", "apples": "unas manzanas", "coffee": "café molido",
        "cheese": "un queso", "chocolate": "chocolate", "honey": "miel", "soup": "una sopa", "glove": "un guante", "key": "una llave",
        "hat": "un sombrero", "letter": "una carta", "spoon": "una cuchara", "scarf": "una bufanda", "shoe": "un zapato", "ticket": "un billete"}
ASK = ["¿Te parece bien {x}?", "¿Qué tal {x}?", "¿Puede ser {x}?", "Yo digo {x}, ¿y tú?", "Podría ser {x}.", "¿Y si fuera {x}?",
       "A mí me va bien {x}.", "Pienso en {x}, ¿qué dices?", "Entonces quizá {x}.", "¿Te gusta la idea de {x}?", "Mi idea es {x}.", "Para mí está bien {x}."]
NO = ["No, {x} no.", "Lo siento, {x} no puede ser.", "Imposible, {x} no.", "Eso no, {x} no me sirve.", "Con {x} no, por favor.",
      "Qué pena, {x} no.", "Mejor no, {x} no va.", "{x} no, de verdad."]
YES = ["Sí, {x}.", "Muy bien, {x} entonces.", "Perfecto, {x}.", "De acuerdo, {x}.", "Eso sí, {x}.", "Claro que sí, {x}.", "Bueno, pues {x}.", "Vale, {x}."]


class Parrot:
    def __init__(self, pad):
        self.pad, self.dice, self.filler = pad, random.Random(7), [t for some in examples("es").values() for _, t, _ in some]

    def word(self, slot, x, names):
        if slot == "time":
            return f"el {lex.said('day', x[0], 'es')[0]} a {HOURS[x[1]]}"
        return {"who": lambda: names[x][0], "hour": lambda: "a " + HOURS[x], "day": lambda: "el " + lex.said("day", x, "es")[0]}.get(
            slot, lambda: FULL[x])()

    def dress(self, text):
        text = text[0].upper() + text[1:]
        return text + " " + " ".join(self.dice.sample(self.filler, self.dice.randint(0, 3))) if self.pad else text

    def talk(self, site, secrets):
        """One whole talk; returns the finished talk of the site, or raises Refused."""
        first = site.work({"secret": secrets[0], "lang": "es", "wait": 0})
        n, needs = first["talk"], first["answer needs"]
        t = site.talks[n]
        names, s = t["_options"].get("who", {}), t["_s"]
        if s["kind"] == "trace":
            k, k2 = s["halves"][1]["knows"], s["halves"][0]["knows"]
            fact = lambda k, th: f"{names[k['who']][0]} tiene {th}, está en {FULL[k['place']]} {self.word('day', k['day'], names)}."
            th, th2 = (lex.said("thing", s[x], "es")[0] for x in ("thing", "thing2"))
            script = [f"Hola, busco {th}.", f"Hola, yo busco {th2}. " + fact(k, th), "Gracias. " + fact(k2, th2), "Muchas gracias."]
            decided = 6
            script += [self.dice.choice(ASK).format(x=th), self.dice.choice(YES).format(x=th), self.dice.choice(ASK).format(x=th2),
                       self.dice.choice(YES).format(x=th2)] + ["Hasta luego.", "Hasta luego."] * 4
        else:
            script = self.haggle(site, secrets, first, names)
            both = [self.word(k, v, names) for k, v in (("time", (s["truth"]["day"], s["truth"]["hour"])), *s["truth"].items())
                    if k not in ("day", "hour")] if "day" in s["truth"] else [self.word(k, v, names) for k, v in s["truth"].items()]
            decided = max(len(script), 8) - 2
            while len(script) < 24:
                self.dice.shuffle(both)
                script.append(self.dice.choice(ASK + YES).format(x=" y ".join(both)))
        for i, line in enumerate(script):
            role = i % 2
            piece = first if i == 0 else site.work({"secret": secrets[role], "lang": "es", "wait": 0})
            if piece.get("talk") != n:
                return n
            d = {"secret": secrets[role], "talk": n, "line": self.dress(line), "wait": 0}
            if i >= decided:
                d["answer"] = s["truth"]          # as if worked out from the talk, which the script does decide
            for _ in range(6):
                try:
                    site.say(d)
                    break
                except Refused as e:
                    why = e
                    d["line"] = self.dress(self.dice.choice((ASK, NO, YES)[i % 3]).format(x=line.rstrip(".?").lstrip("¿").split(", ")[-1]) if not self.pad else line)
            else:
                site.talks.pop(n)
                raise why
            if n not in site.talks:
                raise Refused("the talk was lost")
            if site.talks[n]["stage"] == "listen":
                return n
        site.talks.pop(n)
        raise Refused("the program ran out of lines")

    def haggle(self, site, secrets, first, names):
        s = site.talks[first["talk"]]["_s"]
        order = [("time", "times"), ("place", "places"), ("gift", "gifts")] if "day" in first["answer needs"] else \
            [("who", "who"), ("hour", "hours"), ("clue", "clues")]
        script, role = ["Hola, tenemos que hablar."], 1
        for slot, key in order:
            mine, other = ([tuple(x) if isinstance(x, list) else x for x in s["halves"][i][key]] for i in (role, 1 - role))
            self.dice.shuffle(mine)
            for i in range(0, len(mine), 3):
                some = mine[i:i + 3]
                script.append(self.dice.choice(ASK).format(x=" o ".join(self.word(slot, x, names) for x in some)))
                both = [x for x in some if x in other]
                script.append(self.dice.choice(YES if both else NO).format(x=self.word(slot, (both or some)[0], names)))
                if both:
                    break
        return script


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder")
    p.add_argument("--pad", action="store_true")
    p.add_argument("--talks", type=int, default=200)
    p.add_argument("--sheets")
    a = p.parse_args()
    site, parrot = Site(a.folder, one_house=True), Parrot(a.pad)
    speakers, ears = ["program speaks one", "program speaks two"], ["program listens one", "program listens two"]
    done, reasons, sheets, right, row = 0, {}, [], [], 0
    for tried in range(1, a.talks + 1):
        try:
            n = parrot.talk(site, speakers)
            t = site.talks[n]
            for e in ears:
                piece = site.work({"secret": e, "wait": 0})
                if a.sheets and e == ears[0]:
                    sheets.append(piece)
                me = site.miner({"secret": e})
                answer = site.ledger.understood(t["_s"], site.seeds.seed(n), me, t["turns"], "es", t["opened"])
                if a.sheets and e == ears[0]:
                    right.append(answer)
                site.heard({"secret": e, "talk": n, "answer": answer})
            done, row = done + 1, 0
        except Refused as e:
            key = re.sub(r"\d+%|: .*", "", str(e))
            reasons[key] = reasons.get(key, 0) + 1
            row += 1
        if tried % 25 == 0 or row > 40:
            print(f"tried {tried}, accepted {done}", flush=True)
        if row > 40:
            break
    print(json.dumps(reasons, ensure_ascii=False, indent=1))
    if a.sheets:
        Path(a.sheets).write_text(json.dumps(sheets, ensure_ascii=False), encoding="utf-8")
        Path(a.sheets + ".right").write_text(json.dumps(right), encoding="utf-8")


main()
