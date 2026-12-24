"""Reads the switches of a command out of its manual page, as plain text and nothing else."""
import re
import subprocess

NAME = r"(?:--[A-Za-z0-9][\w.+-]*|-[A-Za-z0-9][\w.+-]*|-[?#@%!0-9])"
GLUE = "\N{SYMBOL FOR UNIT SEPARATOR}"          # stands where a value is glued to its switch, as in -oFILE
ONE = re.compile(rf"({NAME})({GLUE}[^\s,]+|\[?=[^\s,]+|\[[^\]]+\]|(?: ?<[^>]+>)|(?: [A-Za-z_][\w:|./-]*)|(?: \[[^\]]+\]))?")
DASHES = str.maketrans({"\N{HYPHEN}": "-", "\N{MINUS SIGN}": "-", "\N{NON-BREAKING HYPHEN}": "-",
                        "\N{SOFT HYPHEN}": "-"})


def render(source):
    """The page as text, 100 columns wide, without any formatting."""
    return marked(source).replace(GLUE, "")


def marked(source):
    """The same with GLUE where a word changes from the type of a switch to that of a value."""
    done = subprocess.run(["groff", "-mandoc", "-Tutf8", "-rLL=100n", "-rIN=12n", "-rHY=0"], input=source,
                          capture_output=True, timeout=120, env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    text = done.stdout.decode("utf-8", "replace").translate(DASHES)
    text = re.sub(r"(?<=[\w])(?:\x1b\[(?:0|1|22|24)?m)*\x1b\[[34]m(?:\x1b\[(?:0|1|22|24)?m)*(?=[A-Za-z<])", GLUE, text)
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def heading(line):
    """([(name, value)], text after it) when the line begins the description of a switch."""
    head, _, rest = re.sub(r"\s{2,}", "\t", line.strip(), count=1).partition("\t")
    names, at = [], 0
    while at < len(head):
        found = ONE.match(head, at)
        if not found:
            break
        names.append((found[1].rstrip(".,"), (found[2] or "").replace(GLUE, "").strip()))
        at = found.end()
        gap = re.compile(r"\s*(?:,|\||/| or )\s*").match(head, at)
        if not gap:
            break
        at = gap.end()
    if not names or head[at:].strip() not in ("", ",", ":", "..."):
        return None
    return names, rest.strip()


def depth(line):
    return len(line) - len(line.lstrip())


def switches(text):
    """[{names, value, manual}] in the order of a page made by marked(); a name counts once."""
    lines, found, seen, i = text.split("\n"), [], set(), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if depth(line) < 2 or not line.lstrip().startswith("-"):
            continue
        got = heading(line)
        if not got:
            continue
        names, words = got[0], [got[1]] if got[1] else []
        while i < len(lines) and not words and depth(lines[i]) == depth(line):
            more = heading(lines[i]) if lines[i].lstrip().startswith("-") else None
            if not more:
                break
            names, words, i = names + more[0], [more[1]] if more[1] else [], i + 1
        while i < len(lines):
            if not lines[i].strip():
                if words or i + 1 >= len(lines) or depth(lines[i + 1]) <= depth(line):
                    break
            elif depth(lines[i]) <= depth(line):
                break
            else:
                words.append(lines[i].strip())
            i += 1
        if not words or all(n[0] in seen for n in names):
            continue
        seen.update(n[0] for n in names)
        found.append({"names": list(dict.fromkeys(n[0] for n in names)),
                      "value": next((n[1].strip(" =") for n in names if n[1]), ""),
                      "manual": " ".join(" ".join(words).replace(GLUE, "").split())[:600]})
    return found
