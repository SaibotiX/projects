"""Runs ordinary automatic provers on the problems of a list, to see what they solve without thought.

    python3 tools/provers.py LIST OUT JOBS SECONDS STRATEGY[,STRATEGY...] [SAMPLE]

Strategies: z3, z3-step, z3-step2, z3-step4, z3-strong, cvc5, cvc5-ind, vampire. "step" hands the
prover the obvious induction on n, reaching back one, two or four numbers; "strong" all of them. OUT gets a line for each solved problem: number,
strategy, seconds; a second run goes on where the first stopped. SAMPLE takes that many problems at
random. Z3, CVC5 and VAMPIRE in the environment name the programs.
"""

import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from everyn.problems import Problems


def smt(t):
    if t[0] == "n":
        return str(t[1])
    if t[0] == "v":
        return t[1] + "_"
    if t[0] == "f":
        return f"({t[1]} {' '.join(map(smt, t[2]))})" if t[2] else t[1]
    return f"({ {'div': 'fdiv', 'mod': 'fmod'}.get(t[0], t[0])} {smt(t[1])} {smt(t[2])})"


def translate(problems, number, strategy):
    needed, todo = [], [number + ".short", number + ".fast"]
    while todo:
        name = todo.pop()
        if name in needed:
            continue
        needed.append(name)
        f = problems.functions[name]
        for t in (f.test, f.base, f.body):
            stack = [t] if t else []
            while stack:
                t = stack.pop()
                if t[0] == "f":
                    todo.append(t[1])
                    stack += t[2]
                elif t[0] not in ("n", "v"):
                    stack += t[1:]
    out = ["(set-logic UFNIA)",
           "(define-fun fdiv ((a Int) (b Int)) Int (ite (= b 0) 0 (ite (> b 0) (div a b) (div (- a) (- b)))))",
           "(define-fun fmod ((a Int) (b Int)) Int (- a (* b (fdiv a b))))"]
    for name in needed:
        out.append(f"(declare-fun {name} ({' '.join('Int' for _ in problems.functions[name].params)}) Int)")
    for name in needed:
        f = problems.functions[name]
        body = smt(f.body)
        if f.test:
            body = f"(ite (<= {smt(f.test)} 0) {smt(f.base)} {body})"
        head = f"({name} {' '.join(p + '_' for p in f.params)})"
        out.append(f"(assert (forall ({' '.join(f'({p}_ Int)' for p in f.params)}) (= {head} {body})))")
    def same(n):
        return f"(= ({number}.short {n}) ({number}.fast {n}))"
    back = {"z3-step": 1, "z3-step2": 2, "z3-step4": 4}.get(strategy, 0)
    out.append("(declare-const c Int)")
    if back:
        known = " ".join(f"(=> (>= c {i}) {same(f'(- c {i})')})" for i in range(1, back + 1))
        out.append(f"(assert (and {known}))")
    if strategy == "z3-strong":
        out.append(f"(assert (forall ((m Int)) (=> (and (<= 0 m) (< m c)) {same('m')})))")
    out.append(f"(assert (and (>= c 0) (not {same('c')})))\n(check-sat)")
    return "\n".join(out)


def run(problems, number, strategy, seconds):
    env = os.environ
    command = {
        "cvc5": [env.get("CVC5", "cvc5"), f"--tlimit={seconds * 1000}"],
        "cvc5-ind": [env.get("CVC5", "cvc5"), f"--tlimit={seconds * 1000}", "--quant-ind", "--conjecture-gen"],
        "vampire": [env.get("VAMPIRE", "vampire"), "--input_syntax", "smtlib2", "-t", str(seconds),
                    "--mode", "portfolio", "--schedule", "induction", "--cores", "1"],
    }.get(strategy, [env.get("Z3", "z3"), f"-T:{seconds}", "-memory:800"])
    with tempfile.NamedTemporaryFile("w", suffix=".smt2") as f:
        f.write(translate(problems, number, strategy))
        f.flush()
        start = time.time()
        try:
            r = subprocess.run(command + [f.name], capture_output=True, text=True, timeout=seconds + 5)
        except subprocess.TimeoutExpired:
            return None
        solved = "unsat" in r.stdout.split() or "SZS status Unsatisfiable" in r.stdout
        return time.time() - start if solved else None


def main(path, out, jobs, seconds, strategies, sample=None):
    problems = Problems(path)
    numbers = list(problems.order)
    if sample:
        numbers = random.Random(1).sample(numbers, int(sample))
    done = set()
    if os.path.exists(out):
        done = {line.split()[0] for line in open(out)}
    with open(out, "a") as log, ThreadPoolExecutor(int(jobs)) as pool:
        def one(number):
            hits = []
            for s in strategies.split(","):
                t = run(problems, number, s, int(seconds))
                if t is not None:
                    hits.append(f"{s}:{t:.1f}")
                    if not sample:
                        break
            log.write(f"{number} {' '.join(hits) or '-'}\n")
            log.flush()
        list(pool.map(one, [n for n in numbers if n not in done]))


if __name__ == "__main__":
    main(*sys.argv[1:])
