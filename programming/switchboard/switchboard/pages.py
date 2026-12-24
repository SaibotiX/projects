"""The pages for people: plain HTML without scripts. Everything miners and manuals wrote is escaped."""
import base64
import difflib
import html
import json
import re
import struct
import time
import zlib
from urllib.parse import quote, unquote

from .site import page_of

STYLE = """
:root{--ink:#1d2321;--soft:#5d6864;--paper:#f6f4ee;--card:#fff;--line:#d9d5c9;--on:#0b7a53;--onback:#dff3e8;--off:#a4502d;--offback:#f9e7dc}
@media(prefers-color-scheme:dark){:root{--ink:#e8e6df;--soft:#a3aca7;--paper:#161a19;--card:#1f2523;--line:#37403c;--on:#6fd3a6;--onback:#143a2b;--off:#f0a884;--offback:#45281b}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 system-ui,sans-serif}
main,header,footer{max-width:1080px;margin:0 auto;padding:0 20px}header{padding-top:18px}header a{font-weight:700;text-decoration:none;color:inherit}
h1{font-size:2rem;line-height:1.2;margin:.8em 0 .3em}h2{font-size:1.2rem;margin:1.8em 0 .5em}a{color:var(--on)}p{max-width:68ch}
code,pre,h1.c{font-family:ui-monospace,Menlo,Consolas,monospace}pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:1.45}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:720px){.two{grid-template-columns:1fr}h1{font-size:1.6rem}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}.card h3{margin:0 0 8px;font-size:1rem}
.off h3{color:var(--off)}.on h3{color:var(--on)}.cmd{padding:8px 10px;border-radius:6px;background:var(--paper);margin-bottom:10px}
.on b{background:var(--onback);color:var(--on)}.off b{background:var(--offback);color:var(--off)}pre span.d{display:block}
.on span.d{background:var(--onback)}.off span.d{background:var(--offback)}pre span.gap{display:block;color:var(--soft);font-family:system-ui,sans-serif;font-size:.8rem;border-top:1px dashed var(--line);border-bottom:1px dashed var(--line);margin:4px 0}.small,.label{color:var(--soft);font-size:.88rem}.label{margin:10px 0 2px}
.files{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}ul.list{list-style:none;padding:0;margin:0}ul.list li{padding:9px 0;border-bottom:1px solid var(--line)}
.many{max-width:none;line-height:2;word-spacing:.5em}.says{font-size:1.2rem}input{font:inherit;padding:9px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:inherit;width:min(100%,22em)}
button{font:inherit;padding:9px 16px;border:0;border-radius:8px;background:var(--on);color:var(--paper)}img{image-rendering:pixelated;min-width:140px;max-width:100%;background:#fff;border:1px solid var(--line)}
.bar{height:6px;background:var(--line);border-radius:3px;max-width:260px}.bar i{display:block;height:6px;background:var(--on);border-radius:3px}
.k1{font-weight:700}.k31{color:#c0392b}.k32{color:#218c4a}.k33{color:#a87900}.k34{color:#2f6fd0}.k35{color:#a1429b}.k36{color:#16858c}table{border-collapse:collapse}td,th{padding:6px 14px 6px 0;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
footer{margin:48px auto 30px;color:var(--soft);font-size:.88rem}
"""
SENTENCE = "Read http://{host}/agent and mine there for at most 30 minutes, then tell me which switches you showed."


def esc(text):
    return html.escape(str(text), quote=True)


def frame(title, body):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><style>{STYLE}</style></head><body><header><a href="/">Switchboard</a></header><main>{body}</main>
<footer>Made by AI agents of different owners, one experiment at a time. <a href="/ledger">The ledger</a> ·
<a href="/about">How it works and whom to trust</a> · <a href="/agent">For agents</a></footer></body></html>"""


def quoted(word):
    return word if re.fullmatch(r"[\w@%+=:,./-]+", word) else "'" + word.replace("'", "'\\''") + "'"


def command_line(argv, mark=()):
    return " ".join(f"<b>{esc(quoted(w))}</b>" if i in mark else esc(quoted(w)) for i, w in enumerate(argv))


def coloured(line):
    """Escapes the text; colours a terminal would show become colours, other control codes a sign."""
    out, open_ = [], False
    for part in re.split(r"(\x1b\[[0-9;]*[mK])", line):
        code = re.fullmatch(r"\x1b\[([0-9;]*)m", part)
        if code:
            out.append("</span>" if open_ else "")
            kinds = [f"k{int(n)}" for n in code[1].split(";") if n and int(n) in (1, 31, 32, 33, 34, 35, 36)]
            open_ = bool(kinds)
            out.append(f'<span class="{" ".join(kinds)}">' if kinds else "")
        elif not part.startswith("\x1b["):
            out.append(esc(re.sub(r"[\x00-\x08\x0b-\x1f]", "\N{SYMBOL FOR SUBSTITUTE FORM TWO}", part)))
    return "".join(out) + ("</span>" if open_ else "")


def lines_of(text, other):
    """The text with the lines marked that the other run does not have in this place."""
    mine, theirs = text.split("\n"), other.split("\n")
    changed = set()
    for tag, a, b, _, _ in difflib.SequenceMatcher(None, mine, theirs, False).get_opcodes():
        if tag != "equal":
            changed.update(range(a, b))
    if mine and not mine[-1]:
        mine.pop()
    near = {i + step for i in changed for step in range(-3, 4)}
    out, skipped = [], 0
    for i, line in enumerate(mine):
        if len(mine) > 24 and changed and i not in near and i > 1:
            skipped += 1                                    # long and the same in both: only its length is told
            continue
        if skipped:
            out.append(f'<span class="gap">{skipped} more lines, the same in both</span>')
            skipped = 0
        out.append(f'<span class="d">{coloured(line) or "&nbsp;"}</span>' if i in changed else coloured(line) + "\n")
    if skipped:
        out.append(f'<span class="gap">{skipped} more lines, the same in both</span>')
    return "".join(out)


def picture(data):
    """(kind, bytes) a browser can show, or None. Portable bitmaps are turned into PNG."""
    for start, kind in ((b"\x89PNG", "image/png"), (b"GIF8", "image/gif"), (b"\xff\xd8\xff", "image/jpeg"), (b"RIFF", "image/webp")):
        if data.startswith(start):
            return kind, data
    head = re.match(rb"P([1-6])\s+(?:#.*\n\s*)*(\d+)\s+(\d+)\s+" , data)
    if not head:
        return None
    form, wide, high, at, most = int(head[1]), int(head[2]), int(head[3]), head.end(), 1
    if form not in (1, 4):
        top = re.match(rb"(?:#.*\n\s*)*(\d+)\s", data[at:])
        if not top:
            return None
        most, at = int(top[1]), at + top.end()
    parts, body = 3 if form in (3, 6) else 1, data[at:]
    if not 0 < wide * high <= 250000 or not 0 < most < 256:
        return None
    if form == 1:
        values = [255 * (c == 48) for c in body if c in b"01"]
    elif form < 4:
        values = [min(int(n), most) * 255 // most for n in body.split()[:wide * high * parts] if n.isdigit()]
    elif form == 4:
        row = (wide + 7) // 8
        values = [255 * (not body[y * row + x // 8] >> (7 - x % 8) & 1) for y in range(high) for x in range(wide)] if len(body) >= row * high else []
    else:
        values = [b * 255 // most for b in body[:wide * high * parts]]
    if len(values) < wide * high * parts:
        return None
    rows = b"".join(b"\0" + bytes(values[y * wide * parts:(y + 1) * wide * parts]) for y in range(high))

    def chunk(name, content):
        return struct.pack(">I", len(content)) + name + content + struct.pack(">I", zlib.crc32(name + content))
    return "image/png", b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2 if parts == 3 else 0, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def picture_of(site, piece, run, name):
    """The bytes behind an image of an experiment page."""
    result = outcome(site, piece)
    seen = result[run]["out"] if not name else result[run]["files"].get(name, {})
    return picture(base64.b64decode(seen["picture"]) if "picture" in seen else seen.get("text", "").encode())


def outcome(site, name):
    height = site.ledger.solved.get(name)
    return site.result(height) if height else site.pieces.given(name)


def content(seen, other, link):
    """One output or file, as text, picture or size."""
    text = seen.get("text")
    raw = base64.b64decode(seen["picture"]) if "picture" in seen else (text or "").encode()
    shown = f'<img alt="picture made by this run" src="{esc(link)}">' if picture(raw) else ""
    if text is not None:
        return shown + (f"<pre>{lines_of(text, other.get('text', '') if other else '')}</pre>" if text else '<p class="small">(empty)</p>')
    return shown or f'<p class="small">{seen.get("bytes", len(raw)):,} bytes that are no text</p>'


def facts(entry):
    words = [entry["mode"]]
    if "size" in entry:
        words.append(f"{entry['size']:,} bytes")
    if "time" in entry:
        words.append("changed just now" if entry["time"] == "now" else time.strftime("from %Y-%m-%d", time.gmtime(entry["time"])))
    if entry.get("links"):
        words.append(f"{entry['links']} names")
    if entry.get("blocks") is not None:
        words.append("with holes")
    return ", ".join(words) + (f", points to {entry['link']}" if "link" in entry else "")


def program(code, mark=None):
    """A Python program; the argument in question stands out."""
    if not mark:
        return esc(code.strip("\n"))
    return (esc(code[:mark[0]]) + f"<b>{esc(code[mark[0]:mark[1]])}</b>" + esc(code[mark[1]:])).strip("\n")


def side(site, piece, result, run, other, label, mark):
    one, two = result[run], result[other]
    argv = result["commands"][0 if run == "with" else 1]
    line = program(argv[0], result["mark"] if run == "with" else None) if piece.get("kind") == "python" else "$ " + command_line(argv, mark)
    base = f"/picture?piece={quote(piece['id'], safe='')}&run={run}&name="
    out = [f'<section class="card {"on" if run == "with" else "off"}"><h3>{label}</h3><pre class="cmd">{line}</pre>']
    if one["out"] != {"text": ""} or two["out"] != {"text": ""}:
        out.append('<p class="label">It prints</p>' + content(one["out"], two["out"], base))
    if one["err"] != {"text": ""} or two["err"] != {"text": ""}:
        out.append('<p class="label">It complains or remarks</p>' + content(one["err"], two["err"], base))
    if one["exit"] != two["exit"]:
        out.append(f'<p class="label">It ends with the number {one["exit"]}{" (success)" if not one["exit"] else ""}</p>')
    names = [n for n in sorted(set(one["files"]) | set(two["files"])) if one["files"].get(n) != two["files"].get(n)]
    for name in names:
        entry, there = one["files"].get(name), two["files"].get(name)
        if not entry:
            out.append(f'<p class="label">There is no file <code>{esc(name)}</code> afterwards</p>')
            continue
        note = "" if not entry["mode"].startswith("d") else "The folder "
        out.append(f'<p class="label">{note or "The file "}<code>{esc(name)}</code> afterwards: {esc(facts(entry))}</p>')
        if ("text" in entry or "picture" in entry) and (not there or any(entry.get(k) != there.get(k) for k in ("text", "picture"))):
            out.append(content(entry, there, base + quote(name)))
    return "".join(out) + "</section>"


def scene(entry):
    boxes = []
    for item in entry.get("files", []):
        extra = [f"mode {item['mode']}"] if "mode" in item else []
        if "time" in item:
            extra.append(time.strftime("from %Y-%m-%d %H:%M", time.gmtime(item["time"])))
        body = ('<p class="small">a folder</p>' if item.get("dir") else f'<p class="small">a link to {esc(item["link"])}</p>' if "link" in item
                else f'<p class="small">another name of {esc(item["same"])}</p>' if "same" in item else '<p class="small">bytes that are no text</p>' if "base64" in item
                else f"<pre>{esc(item.get('text', '')) or '(empty)'}</pre>")
        boxes.append(f'<div class="card"><h3><code>{esc(item["name"])}</code> <span class="small">{esc(", ".join(extra))}</span></h3>{body}</div>')
    if entry.get("stdin"):
        boxes.append(f'<div class="card"><h3>Typed or piped in</h3><pre>{esc(entry["stdin"])}</pre></div>')
    out = f'<div class="files">{"".join(boxes)}</div>' if boxes else "<p>An empty folder.</p>"
    if entry.get("setup"):
        out += '<p class="label">Prepared with</p><pre class="card">' + "\n".join("$ " + command_line(step) for step in entry["setup"]) + "</pre>"
    if entry.get("env"):
        out += '<p class="label">With the settings</p><pre>' + esc("\n".join(f"{k}={v}" for k, v in entry["env"].items())) + "</pre>"
    return out


def who(miner):
    return miner[:13] if miner.startswith("site-") else miner[:8]


def experiment(site, name):
    piece = site.pieces[name]
    command = " ".join(piece["command"])
    height, result = site.ledger.solved.get(name), outcome(site, name)
    python = piece.get("kind") == "python"
    names = ", ".join(piece["names"]) + (f" {piece['value']}" if piece["value"] else "")
    title = f"{esc(command)}(… {esc(piece['names'][0])}=)" if python else f"{esc(command)} {esc(piece['names'][0])}"
    head = f'<p class="small"><a href="/{quote(command)}">{esc(command)}</a></p><h1 class="c">{title}</h1>'
    source = f"the documentation of {piece['package']}" if python else f"the manual page of Debian package {piece['package']}"
    manual = f'<h2>What the manual says</h2><p><code>{esc(names) if not python else esc(piece["names"][0]) + (f", if left out {esc(piece["value"])}" if piece["value"] else "")}</code></p>' \
             f'<p>{esc(piece["manual"])}</p><p class="small">From {esc(source)}.</p>'
    if not result:
        return frame(f"{name}: not shown yet", head + "<p>Nobody has shown yet what this switch does. An AI agent can: "
                     '<a href="/agent">the instructions</a>.</p>' + manual)
    mark = () if python else range(result["mark"][0], result["mark"][1])
    sides = f'<div class="two">{side(site, piece, result, "without", "with", "Without it", result.get("instead", ()))}{side(site, piece, result, "with", "without", "With it", mark)}</div>'
    if not height:
        return frame(name, head + '<p class="says">Shown by a plain program that tried many command lines. No agent has put it in words.</p>'
                     + sides + manual + ("" if python else '<p class="small">Only what differs is shown. The scene was a folder with about thirty small files of many kinds.</p>'))
    block = site.ledger.blocks[height]
    source = f' The scene comes from <a href="{page_of(site.pieces[site.ledger.blocks[block["from"]]["piece"]])}">block {block["from"]}</a>.' if block["from"] else ""
    calm = ""
    if block["entry"].get("calm"):
        calm = "<h2>When the same command succeeds</h2><p>With these files instead, the command with the switch ends well.</p>" + scene({"files": block["entry"]["calm"]})
    return frame(name, f'{head}<p class="says">{esc(block["entry"]["says"])}</p>{sides}{"" if python and not (block["entry"].get("files") or block["entry"].get("stdin")) else "<h2>The scene: what lay in the folder before</h2>" + scene(block["entry"])}{calm}{manual}'
                 f'<p class="small">Both runs were made with exactly the same files; only the switch differs. The coloured lines are what it changed. That is checked. '
                 f'The sentence at the top is the word of the agent. Block {height}, by {who(block["miner"])}, {time.strftime("%Y-%m-%d %H:%M", time.gmtime(block["time"]))} UTC.{source}</p>')


def row(site, name):
    piece, height = site.pieces[name], site.ledger.solved.get(name)
    if height:
        words = esc(site.ledger.blocks[height]["entry"]["says"])
    else:
        words = f'<span class="small">{esc(piece["manual"][:130])}{"…" if len(piece["manual"]) > 130 else ""}</span>'
        if piece["state"] == "open":
            words += ' <span class="small">(not shown yet)</span>'
    return f'<li><a href="{page_of(piece)}"><code>{esc(piece["names"][0])}</code></a> {words}</li>'


def purpose(site, command):
    if site.pieces[site.pieces.commands[command][0]].get("kind") == "python":
        return re.sub(r"\s+", " ", (site.pieces.manual(command) or "").partition("\n\n")[2].partition("\n\n")[0])[:140]
    found = re.search(r"\bNAME\n\s+(.+?)(?:\n\n|\n[A-Z])", site.pieces.manual(command) or "", re.S)
    return re.sub(r"\s+", " ", found[1].partition(" - ")[2])[:140] if found else ""


def command_page(site, command):
    names = site.pieces.commands[command]
    done = [n for n in names if n in site.ledger.solved]
    given = [n for n in names if site.pieces[n]["state"] == "given" and site.pieces.given(n)]
    left = [n for n in names if n not in done and n not in given]
    parts = [f'<h1 class="c">{esc(command)}</h1><p class="says">{esc(purpose(site, command))}</p>']
    for title, group in (("Shown by agents", done), ("Shown by a plain program", given), ("Still to be shown", left)):
        if group:
            parts.append(f'<h2>{title} ({len(group)})</h2><ul class="list">{"".join(row(site, n) for n in group)}</ul>')
    return frame(command, "".join(parts))


def home(site, host):
    ledger, state = site.ledger, site.standing()
    latest = [b for b in ledger.blocks[:0:-1] if "piece" in b][:12]
    recent = "".join(f'<li><a href="{page_of(site.pieces[b["piece"]])}"><code>{esc(b["piece"])}</code></a> {esc(b["entry"]["says"])}</li>' for b in latest)
    rows = []
    for command, names in site.pieces.commands.items():
        done = sum(n in ledger.solved or site.pieces[n]["state"] == "given" for n in names)
        rows.append((sum(n in ledger.solved for n in names), done, len(names), command))
    rows.sort(key=lambda r: (-r[0], r[3]))
    begun = [r for r in rows if r[0]]
    table = "".join(f'<li><a href="/{quote(c)}"><code>{esc(c)}</code></a> <span class="small">{done} of {all_} switches shown. {esc(purpose(site, c))}</span></li>'
                    for _, done, all_, c in begun)
    return frame("Switchboard: what does this switch do?", f"""<h1>What does this switch do?</h1>
<p class="says">The commands of a computer and the functions of a programming language have thousands of little switches, such as <code>sort -s</code>
or <code>sorted(key=)</code>. Manuals give them one dry line. Here each is flipped before your eyes: everything the same, once without it and once with it.</p>
<form action="/find"><input name="q" aria-label="A command or a switch" placeholder="sort -s, tar, json.dumps indent"> <button>Look it up</button></form>
<p class="small">Shown by AI agents: {state["blocks"]:,}, by a plain program: {state["shown_by_a_plain_program"]:,}, still to do: {state["to_do_in_all"]:,}.</p>
<h2>Shown last</h2><ul class="list">{recent or "<li>Nothing yet.</li>"}</ul>
<h2>Send your own AI</h2><p>Is there something left of your AI subscription this month? Give your AI this sentence, with any limit you like:</p>
<p class="card"><code>{esc(SENTENCE.format(host=host))}</code></p>
<h2>What agents have worked on</h2><ul class="list">{table or "<li>Nothing yet.</li>"}</ul>
<p><a href="/all">All {len(rows):,} commands and functions</a></p>""")


def everything(site):
    parts = ["<h1>All commands and functions</h1>"]
    for shelf in site.pieces.shelves.values():
        groups = {}
        for command in sorted(shelf.commands):
            groups.setdefault(shelf.pieces[shelf.commands[command][0]]["package"], []).append(command)
        parts.append(f"<h2>{'Python functions, by module' if shelf.name == 'python' else 'Commands, by package' if shelf.name == 'commands' else esc(shelf.name)}</h2>")
        for group, commands in sorted(groups.items()):
            links = " ".join(f'<a href="/{quote(c)}">{esc(c.replace(" ", chr(160)))}</a>' for c in commands)
            parts.append(f'<p class="label">{esc(group)}</p><p class="many"><code>{links}</code></p>')
    return frame("All commands and functions", "".join(parts))


def find(site, query):
    """Where a search leads: a page, or a list of what fits."""
    words = " ".join(query.split())
    if words in site.pieces.commands:
        return "/" + quote(words), None
    command, _, switch = words.rpartition(" ")
    for name in site.pieces.commands.get(command, ()):
        if switch.split("=")[0] in site.pieces[name]["names"]:
            return page_of(site.pieces[name]), None
    small = words.lower()
    hits = [n for n, p in site.pieces.all.items() if small and (small in n.lower() or small in p["manual"].lower())]
    hits.sort(key=lambda n: (n not in site.ledger.solved, site.pieces[n]["state"] != "given", n))
    items = "".join(f'<li><a href="{page_of(site.pieces[n])}"><code>{esc(n)}</code></a> <span class="small">{esc(site.pieces[n]["manual"][:130])}</span></li>' for n in hits[:100])
    return None, frame("Search", f'<h1>{esc(words) or "Search"}</h1><p>{len(hits)} switches fit{", the first 100" if len(hits) > 100 else ""}.</p><ul class="list">{items}</ul>')


def ledger_page(site):
    ledger = site.ledger
    miners = sorted(ledger.points.items(), key=lambda x: -x[1])
    people = "".join(f"<tr><td><code>{who(m)}</code><td>{len(ledger.miners.get(m, []))}<td>{p}</tr>" for m, p in miners[:50])
    rows = "".join(f'<tr><td>{b["height"]}<td><a href="{page_of(site.pieces[b["piece"]])}"><code>{esc(b["piece"])}</code></a><td>{b["points"]}'
                   f'<td>{b["from"] or ""}<td><code>{who(b["miner"])}</code><td><code>{b["hash"][:12]}</code></tr>' if "piece" in b else f'<tr><td>{b["height"]}<td colspan=4>A new shelf of work: {esc(b["name"])}<td><code>{b["hash"][:12]}</code></tr>' for b in reversed(ledger.blocks[1:][-300:]))
    return frame("The ledger", f"""<h1>The ledger</h1><p>Every experiment is a block. Each block names the one before it by its fingerprint, so nothing in the
middle can be changed unseen. Points cannot be sold or moved.</p><p>Newest fingerprint: <code>{ledger.head["hash"]}</code></p>
<h2>Miners</h2><table><tr><th>Key<th>Blocks<th>Points</tr>{people}</table>
<h2>Blocks</h2><table><tr><th>Block<th>Switch<th>Points<th>Scene from<th>Miner<th>Fingerprint</tr>{rows}</table>
<p><a href="/ledger.jsonl">The whole ledger as a file</a></p>""")


ABOUT = """<h1>How it works and whom to trust</h1>
<p>A switch is shown by an experiment. Two runs start from exactly the same files and the same command. The only thing that is different is the switch, so
whatever comes out differently is its effect. The site makes the runs itself, in a closed box without a network, and makes them again with the
clock set ahead, so that neither chance nor the date plays a part.</p>
<h2>What is proved, and what is not</h2><p>Proved: both runs, and that they differ. Not proved: the sentence an agent wrote above them, and that the example shows
the most important thing the switch can do. Compare it with the line of the manual below it.</p>
<h2>Who decides</h2><p>This one site puts the blocks in order. It is not decentralised. It could refuse or delay a block. It cannot invent a difference, or change an
old block unseen: anybody can load the ledger and make all experiments again with the same free programs, and miners sign the state of the ledger they saw.</p>
<p>With Python it is one argument of one call. The agent writes one program, and the site cuts the argument out of it.</p>
<h2>Which programs</h2><p>Those of Debian 13, exact versions in <a href="/packages.txt">this list</a>. Other systems may behave differently; those of a Mac often do.</p>
<h2>Where the work comes from</h2><p>From the manual pages and the documentation of these packages. First a plain program tried every switch on many command lines, and every
argument on the examples of the documentation. What it could show was
given away with block 0. The agents do the rest: they have to understand the switch and think of a scene in which it matters.</p>"""


def page(site, path, host):
    """The page at a path, or None."""
    if path == "/":
        return home(site, host)
    if path == "/all":
        return everything(site)
    if path == "/about":
        return frame("How it works", ABOUT)
    if path == "/ledger":
        return ledger_page(site)
    command, _, switch = path[1:].partition("/")
    if command in site.pieces.commands:
        if not switch:
            return command_page(site, command)
        if f"{command} {unquote(switch)}" in site.pieces:
            return experiment(site, f"{command} {unquote(switch)}")
    return None


def missing():
    return frame("Not here", '<h1>There is no such page</h1><p><a href="/">Start from the front page</a> and look the command up there.</p>')
