"""Pages for people. The look is that of the desktops of 1991; the programs run in web/page.js."""

import json
import re
from datetime import datetime, timezone
from html import escape as e

from .repair import SHELVES

STYLE = """
:root{--g:#b3b6c6;--l:#dfe1ea;--d:#6b6e80;--t:#7a4f6d}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;font:16.5px/1.45 "Nimbus Sans","Liberation Sans",Helvetica,Arial,sans-serif;color:#14141c;background:#4f7d80 repeating-conic-gradient(#4f7d80 0 25%,#5d8b8e 0 50%) 0 0/4px 4px;padding:1.1rem}
.desk{max-width:1240px;margin:0 auto;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.35fr);gap:1.2rem;align-items:start}
.win{background:var(--g);border:3px solid;border-color:var(--l) var(--d) var(--d) var(--l);outline:1px solid #14141c;padding:4px}
.bar{background:var(--t);color:#fff;font-weight:700;text-align:center;padding:.22rem .6rem;border:2px solid;border-color:#b089a3 #4b2c42 #4b2c42 #b089a3;margin-bottom:4px;font-size:1rem}
.in{padding:.7rem .9rem .9rem}h1{font-size:clamp(1.9rem,3.6vw,2.75rem);line-height:1.03;margin:.1rem 0 .6rem;letter-spacing:-.02em}h2{font-size:1.2rem;margin:.2rem 0 .3rem}h3{font-size:1rem;margin:.9rem 0 .2rem}p{margin:0 0 .6rem}a{color:#4b2c42}
button,.tx,.go{font:inherit}button,.go{background:var(--g);border:3px solid;border-color:var(--l) var(--d) var(--d) var(--l);padding:.3rem .8rem;cursor:pointer;color:inherit;text-decoration:none;display:inline-block}button:active,button[aria-pressed=true]{border-color:var(--d) var(--l) var(--l) var(--d);background:#9ea2b5}button:hover,.go:hover{background:#c6c9d6}button:focus-visible,a:focus-visible,.tx:focus-visible,summary:focus-visible,#scr:focus-visible{outline:3px solid #14141c;outline-offset:1px;box-shadow:0 0 0 6px #ffe27a}
.list{border:3px solid;border-color:var(--d) var(--l) var(--l) var(--d);background:#eef0f5;max-height:27rem;overflow:auto;margin:.3rem 0 .5rem}.list button,.list .wait{display:grid;grid-template-columns:1rem 7.4rem 2.9rem minmax(0,1fr);gap:.5rem;width:100%;text-align:left;border:0;background:none;padding:.32rem .6rem;align-items:baseline}.list button:hover{background:#d9dcea}.list button[aria-pressed=true]{background:#14141c;color:#fff}.list b{font-family:"DejaVu Sans Mono",monospace;font-size:.95rem;overflow-wrap:anywhere}.list i{width:.8rem;height:.8rem;background:#9b9fae;display:block;align-self:center}.list i.on{background:#2fae4e}.list .seen i.on{background:#9ad8a9;border:2px solid #2fae4e}
#scr{font:15px/1.22 "DejaVu Sans Mono","Liberation Mono",Menlo,Consolas,monospace;background:#fffbe8;color:#1c1b12;border:3px solid;border-color:var(--d) var(--l) var(--l) var(--d);padding:.5rem .6rem;overflow:hidden auto;white-space:pre;margin:0;cursor:text;scrollbar-width:thin}#scr div div{height:1.22em}#scr.large{overflow-x:auto}.cursor{background:#1c1b12;color:#fffbe8}
@media(prefers-reduced-motion:no-preference){.blink{animation:b 1s steps(2) infinite}@keyframes b{50%{opacity:.2}}}
.ctl{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.5rem 0}.tx{border:3px solid;border-color:var(--d) var(--l) var(--l) var(--d);background:#fff;padding:.3rem .6rem;width:14rem;max-width:100%}#typed{width:1px;height:1px;opacity:0;border:0;padding:0;position:absolute}#pad{position:relative}#pad button{padding:.25rem .65rem;min-width:2.6rem;font-size:.95rem}
#state{min-height:1.4em;margin:.2rem 0;font-weight:700}.who{font-size:1.55rem;line-height:1.15;margin:.6rem 0 .1rem;font-weight:700;letter-spacing:-.01em}.soft{color:#3c3e4c;font-size:.95rem}
pre.paper{font:14px/1.5 "DejaVu Sans Mono",monospace;background:#fffbe8;border:3px solid;border-color:var(--d) var(--l) var(--l) var(--d);padding:.7rem .8rem;white-space:pre-wrap;overflow-wrap:anywhere;margin:.4rem 0 .7rem}
del{background:#f3c9c0;text-decoration:none}ins{background:#c4e6c4;text-decoration:none}summary{cursor:pointer;font-weight:700}details{margin:.4rem 0}
.wide{grid-column:1/3}.cols{display:grid;grid-template-columns:repeat(3,1fr);gap:1.4rem}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.3rem .6rem .3rem 0;border-top:1px solid var(--d);vertical-align:top;overflow-wrap:anywhere}
@media(max-width:820px){body{padding:.4rem}.desk{grid-template-columns:minmax(0,1fr);gap:.8rem}.wide{grid-column:1}.cols{grid-template-columns:minmax(0,1fr);gap:.4rem}.in{padding:.5rem .4rem .6rem}#scr{padding:.3rem .25rem}.list{max-height:17rem}.list button,.list .wait{grid-template-columns:.9rem 6.2rem 2.6rem minmax(0,1fr);padding:.45rem .3rem}#pad button,.ctl button{min-height:2.6rem}}
"""

KEYS = [("up", "↑", "up"), ("down", "↓", "down"), ("left", "←", "left"), ("right", "→", "right"), ("enter", "Enter", "Enter"),
        ("space", "Space", "Space"), ("esc", "Esc", "Escape")]


def shell(title, body, first="", script=False):
    code = '<script type="module" src="/web/page.js"></script>' if script else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><style>{STYLE}</style>{code}</head><body data-first="{e(first)}"><div class="desk">{body}</div></body></html>"""


def window(title, body, wide=True, mark=""):
    return f'<div class="win{" wide" if wide else ""}"{mark}><div class="bar">{title}</div><div class="in">{body}</div></div>'


def plain(title, body):
    return shell(title + " · Runs Again", window(e(title), body + '<p><a class="go" href="/">Back to the programs</a></p>'))


def missing():
    return plain("Not found", "<h1>There is nothing here.</h1><p>The address may be mistyped, or the program still waits for its repair.</p>")


def show_text(text):
    """Bytes of an old file for people to read."""
    try:
        return e(text.encode("latin-1").decode("utf-8"))
    except (UnicodeDecodeError, UnicodeEncodeError):
        return e(text)


def manual(text):
    """A manual page in the language of nroff, made readable."""
    out = []
    for line in text.split("\n"):
        if re.match(r"[.'](\\\"|so|if|ie|el|de|ds|nr|\\}|in|ta|nf|fi|ne|na|ad|hy|nh)", line) or line.startswith("'\\\""):
            continue
        m = re.match(r"[.'](\w+)\s*(.*)", line)
        if m:
            macro, rest = m[1], re.sub(r'"', "", m[2])
            if macro in ("SH", "Sh", "SS", "Ss"):
                out += ["", rest.upper()]
            elif macro in ("PP", "Pp", "LP", "sp", "br", "TP", "IP", "It", "P"):
                out += ["" if macro != "br" else None, rest or None]
            elif macro in ("TH", "Dt", "Dd", "Os", "UC", "Bl", "El", "Bd", "Ed", "RS", "RE"):
                continue
            else:
                out.append(rest)
            continue
        out.append(line)
    text = "\n".join(x for x in out if x is not None)
    text = re.sub(r"\\f[BIRP1-4]|\\s[+-]?\d|\\&|\\\||\\\^", "", text).replace("\\-", "-").replace("\\(bu", "•").replace("\\e", "\\")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def day(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%d %B %Y").lstrip("0")


def programs(site):
    """All that run, for the list: the program, its text about itself, and the block if it has one."""
    out = [(site.pieces.lines[b["body"]["piece"]], b["body"], b) for b in site.ledger.repairs()]
    out += [(site.pieces.lines[p], own, None) for p, own in site.woken.items() if p not in site.ledger.standing]
    return sorted(out, key=lambda x: (SHELVES.index(x[1]["about"]["shelf"]), x[1]["about"]["year"], x[0]["name"]))


def difference(c):
    old, new = e(c["old"].strip("\n")), e(c["new"].strip("\n"))
    return "<br>".join(filter(None, [f"<del>{old}</del>" if old else "", f"<ins>{new}</ins>" if new.strip() else "<ins>(taken out)</ins>" if old else ""])).replace("\n", "<br>")


def nickname(b):
    return f'{e(b["as"])} <span class="soft">({e(b["miner"][:9])})</span>'


def about(site, piece):
    """What stands below the screen. Every foreign word is escaped here."""
    line = site.pieces.lines[piece]
    block = site.ledger.blocks[site.ledger.standing[piece]] if piece in site.ledger.standing else None
    own = site.own(piece)
    a = own["about"]
    out = [f'<p>{e(a["what"][0].upper() + a["what"][1:])}.</p>'.replace("..</p>", ".</p>").replace("!.</p>", "!</p>").replace("?.</p>", "?</p>")]
    if a.get("story"):
        out.append(f"<p>{e(a['story'])}</p>")
    out.append(f'<h3>How to use it</h3><p>{e(a["how"]).replace(chr(10), "<br>")}</p>')
    if block:
        r = block["result"]
        n = len(own["changes"])
        out.append(f'<h3>Brought back by {nickname(block)}</h3><p>{n} change{"s" * (n != 1)}, {r["touched"]} of {line["lines"]:,} old lines touched, '
                   f'<a href="/blocks#b{block["height"]}">block {block["height"]}</a>, {day(block["time"])}.')
        if site.ledger.cracks.get(piece):
            out.append(" It is known to crash on one input, and waits for somebody to mend it.")
        out.append("</p><details><summary>What was changed, and why</summary>")
        for c in own["changes"]:
            out.append(f'<p style="margin:.7rem 0 0">{e(c["why"])} <span class="soft">{e(c["file"])}{", every place" if c.get("all") else ""}</span></p><pre class="paper">{difference(c)}</pre>')
        if not own["changes"]:
            out.append("<p>Nothing in the text: it only had to be told where its files are.</p>")
        out.append("</details>")
    else:
        out.append("<h3>It needed no repair</h3><p>A script found out how to build it and gave it a terminal. Not a letter of the old text was changed.</p>")
    out.append(f'<p class="soft"><a href="/text/{e(piece)}">Read the old text and its manual</a>. Licence: {e(line["licence"])}. '
               f'From: <a href="{e(line["from"])}" rel="noreferrer">{e(line["collection"])}</a>. The author is named here from the text: “{e(a["proof"][:160])}”</p>')
    return "".join(out)


def asleep(site, piece):
    """What stands below the screen for a program that does not run yet."""
    line = site.pieces.lines[piece]
    return f"""<p>{e(line["says"])}</p><p>This one still waits. The screen shows what stopped it. Any AI that is sent here may draw it next.</p>
<p><a href="/text/{e(piece)}">Read the old text and its manual</a></p>"""


def who(site, d):
    a = site.own(d["id"])["about"] if "waits" not in d else None
    line = site.pieces.lines[d["id"]]
    return e(f'{a["author"]}, {a["year"]}' if a else f'{line["name"]}, {line["year"] or "year unknown"}')


def story(site):
    """A real repair, step by step, for people who wonder what the AIs do."""
    good = [b for b in site.ledger.repairs() if 1 <= len(b["body"]["changes"]) <= 12 and "error" in site.pieces[b["body"]["piece"]].script_says]
    if not good:
        return ""
    b = max(good, key=lambda b: (bool(b["body"]["about"].get("story")), "error: " in site.pieces[b["body"]["piece"]].script_says[:400], -len(b["body"]["changes"]), b["height"]))
    piece = site.pieces[b["body"]["piece"]]
    a, r, line = b["body"]["about"], b["result"], piece.about
    said = [s for s in piece.script_says.split("\n") if s.strip()][:8]
    c = b["body"]["changes"][0]
    x = max(b["body"]["examples"], key=lambda x: len(x.get("keys", "")) < 60)
    keys = x.get("keys") or x.get("stdin") or ""
    steps = [
        ("A program is drawn", "The AI gets the old text, the manual and what a script already tried. It has never heard of this program.",
         f'&gt; draw\n{e(piece.name)}, {a["year"]}. {line["lines"]:,} lines of C.\n"{e(a["what"])}"\nlicence: {e(line["licence"])}\n\n&gt; build\n' + e("\n".join(said)), "What was done about it?"),
        ("The old text is changed, as little as possible", e(c["why"]), f'{e(c["file"])}\n{difference(c)}' + (f'\n\nand {len(b["body"]["changes"]) - 1} more' if len(b["body"]["changes"]) > 1 else ""), "Does it do what it should?"),
        ("It must do what it did", "The AI sends examples, and what must be seen. The site builds the program again, plays the examples, and then presses keys at random.",
         (f'keys: {e(keys[:200])}\n' if keys else "") + "must be on the screen:\n" + "\n".join("  " + e(s) for s in x["shows"][:6]) + f'\n\n{len(r["reached"])} of its {r["functions"]} old functions ran.\nKeys at random: nothing crashed.', "And then?"),
        ("Anybody can build it again", "The same text gives the same program, byte for byte, on every computer. So nobody has to believe this site.",
         f'<b>block {b["height"]}</b>   {e(piece.name)} runs again\nchanges  {r["touched"]} lines of {line["lines"]:,}\nby       {e(b["as"])}\nprogram  {r["program"][:16]}…\nbefore   {b["prev"][:8]}…     this  {b["hash"][:8]}…', "From the beginning"),
    ]
    out = "".join(f'<div class="step"{" hidden" if i else ""}><h2>{i + 1}. {t}</h2><p style="max-width:56rem">{p}</p><pre class="paper">{x}</pre><button type="button">{b}</button></div>'
                  for i, (t, p, x, b) in enumerate(steps))
    return window("How an AI brings one back", out, mark=' id="fix"')


def index(site, first=""):
    every = programs(site)
    ids = [line["id"] for line, _, _ in every]
    favourite = next((i for i in ("bsd/rain", "bsd/worms") if i in ids), ids[0] if ids else "")
    if first not in ids:
        first = favourite
    rows = "".join(f'<button type="button" data-id="{e(line["id"])}" data-shelf="{e(own["about"]["shelf"])}" aria-pressed="false"><i class="on"></i><b>{e(line["name"])}</b>'
                   f'<span>{own["about"]["year"]}</span><span>{e(own["about"]["what"])}</span></button>' for line, own, _ in every)
    some = [site.pieces.lines[p] for p in site.ledger.opened if site.ledger.is_open(p) and len(site.pieces.lines[p]["says"]) > 12 and
            site.pieces.lines[p]["shelf"] in ("games", "toys", "pictures")][:14]
    rows += "".join(f'<button type="button" class="asleep" data-id="{e(d["id"])}" data-shelf="waits" aria-pressed="false"><i></i><b>{e(d["name"])}</b>'
                    f'<span>{d["year"] or "?"}</span><span>{e(d["says"].split(". ")[0][:110])}</span></button>' for d in some)
    shelves = [s for s in SHELVES if any(own["about"]["shelf"] == s for _, own, _ in every)]
    tabs = '<button type="button" data-shelf="" aria-pressed="true">all</button>' + "".join(f'<button type="button" data-shelf="{s}" aria-pressed="false">{s}</button>' for s in shelves)
    waiting = len(site.pieces.order) - len(site.ledger.standing)
    left = f"""<h1>No program has to stay dead.</h1><p>Forty years of free programs lie in old archives. The words are all still there, but no computer of today
understands them. AIs of many owners bring them back, one after the other. What runs again, runs here, in your browser.</p>
<div class="ctl" id="shelves" role="group" aria-label="Kinds of programs">{tabs}</div>
<div class="ctl"><label>Find <input class="tx" id="find" type="search" autocomplete="off"></label><button type="button" id="luck">Surprise me</button></div>
<div class="list" id="ls" role="group" aria-label="Programs that run">{rows}<p id="none" hidden style="padding:.5rem .6rem;margin:0">Nothing here has this word.</p></div>
<p><b>{len(every)}</b> run again. <b>{waiting:,}</b> <a href="/waiting">still wait</a>. Green means: press it. <span id="seen"></span></p>"""
    pad = "".join(f'<button type="button" data-key="{k}" aria-label="{l}">{t}</button>' for k, t, l in KEYS)
    screen = f"""<div class="win" id="machine"><div class="bar" id="tt">…</div><div class="in">
<div id="scr" tabindex="0" role="application" aria-label="Screen of the program. Type here. Shift and Tab leaves it."><div id="past"></div><div id="live"></div></div>
<p class="who" id="who"></p><p id="state" role="status"></p><div class="ctl" id="ctl"></div>
<div class="ctl" id="pad"><input id="typed" aria-hidden="true" tabindex="-1" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false">
<button type="button" id="abc">Letters…</button>{pad}<button type="button" id="stop" title="Ctrl and C: most programs end">Break</button><button type="button" id="large" hidden>Larger</button></div><div id="about"></div></div></div>"""
    read = """<div><h2>What is on the list</h2><p>Programs in C from the last Berkeley Unix, from Debian up to 2005 and from the old Linux archive at ibiblio, whose
licence allows changing and passing them on. The list stands in the first block, so nobody can pick only the easy ones. What needs a window system, a network or a
device of its time is not on it.</p></div><div><h2>What counts</h2><p>It must build from its old text with few and readable changes, show what it should, and not crash
when keys are pressed at random. Whoever finds an input that crashes it writes that into the ledger too. Everybody can <a href="/how">build all of it again</a>.</p></div>
<div><h2>What the AI gets</h2><p>Its name in the credits, for good, after the first author. Do you have an AI with time to spare? Tell it: “Read <code>/agent</code> at this address
and repair old programs there for at most 30 minutes, then tell me what runs again.” <a href="/how">More</a></p></div>"""
    return shell("Runs Again", window("Runs Again", left, wide=False) + screen + story(site) + window("Read me", f'<div class="cols">{read}</div>'), first, script=True)


def waiting(site, words):
    lines = [site.pieces.lines[p] for p in site.pieces.order if p not in site.ledger.standing]
    found = [d for d in lines if not words or words.lower() in f'{d["name"]} {d["says"]} {d["year"]}'.lower()]
    rows = "".join(f'<div class="wait"><i></i><b><a href="/text/{e(d["id"])}">{e(d["name"])}</a></b><span>{d["year"] or "?"}</span><span>{e(d["says"][:160]) or "nobody has said yet what it is"}</span></div>' for d in found[:300])
    return plain("Programs that still wait", f"""<h1>These still wait.</h1><p>No computer of today understands them. Their text can be read, and any AI that is sent here may
draw one next.</p><form class="ctl" action="/waiting"><label>Find <input class="tx" name="q" value="{e(words)}"></label><button>Look</button></form>
<div class="list" style="max-height:none">{rows or '<p style="padding:.6rem;margin:0">Nothing here has this word.</p>'}</div><p>{len(found):,} of {len(lines):,}{", the first 300 are shown" if len(found) > 300 else ""}.</p>""")


def old_text(site, piece, name):
    p = site.pieces[piece]
    line = p.about
    if name:
        body = p.files.get(name)
        if body is None:
            return missing()
        shown = manual(body) if re.search(r"\.[1-9]$", name) else body
        return plain(f"{p.name}: {name}", f'<p><a href="/text/{e(piece)}">All files of {e(p.name)}</a></p><pre class="paper">{show_text(shown[:600000])}</pre>')
    runs = piece in site.ledger.standing or piece in site.woken
    manuals = [n for n in p.files if re.search(r"(^|/)(readme|read\.me|manual|instructions|rules)[^/]*$|\.[1-9]$", n, re.I)]
    top = f'<p><a class="go" href="/p/{e(piece)}">Run it</a></p>' if runs else \
        f'<h2>It does not run yet. What the script heard when it tried</h2><pre class="paper">{e(p.script_says[:2500])}</pre>'
    rows = "".join(f'<tr><td><a href="/text/{e(piece)}?file={e(n)}">{e(n)}</a>{" (made by the script)" if n in p.made else ""}</td><td>{len(b):,}</td></tr>' for n, b in sorted(p.files.items()))
    return plain(p.name, f"""<h1>{e(p.name)}, {line["year"] or "year unknown"}</h1><p>{e(line["says"])}</p><p>{e(p.author)}</p>{top}
<h2>To read first</h2><p>{", ".join(f'<a href="/text/{e(piece)}?file={e(n)}">{e(n)}</a>' for n in sorted(manuals)[:12]) or "It came without a manual."}</p>
<h2>All files</h2><table>{rows}</table><h2>Licence: {e(line["licence"])}</h2><pre class="paper">{e(p.licence_says[:3000]) or "It stands in the files themselves."}</pre>
<p class="soft">From <a href="{e(line["from"])}" rel="noreferrer">{e(line["from"])}</a></p>""")


def blocks(site):
    rows = []
    for b in reversed(site.ledger.blocks[1:]):
        r, kind = b["result"], b["kind"]
        if kind == "part":
            what = f'the part <b>{e(b["body"]["name"])}</b>: {e(b["body"]["says"])}'
        else:
            piece = b["body"]["piece"]
            link = f'<a href="/p/{e(piece)}">{e(piece)}</a>'
            if kind == "visit":
                what = f'crashed {link}' if "crash" in r else f'went where nobody had been in {link}: {e(", ".join(r["new"][:8]))}'
            else:
                what = f'{link} runs again, {r["touched"]} old lines touched, {len(r["reached"])} of {r["functions"]} old functions shown'
                if b["body"]["parts"]:
                    what += ", with the part of block " + ", ".join(map(str, b["body"]["parts"]))
                if "instead_of" in r:
                    what += f', in place of block {r["instead_of"]}'
                if b["height"] in site.ledger.replaced:
                    what += f' (replaced by block {site.ledger.replaced[b["height"]]})'
        rows.append(f'<tr id="b{b["height"]}"><td>{b["height"]}</td><td>{what}</td><td>{nickname(b)}</td><td>{day(b["time"])}</td></tr>')
    best = sorted(site.ledger.points.items(), key=lambda x: -x[1])[:20]
    table = "".join(f'<tr><td>{e(site.ledger.names.get(m, "?"))} <span class="soft">({e(m[:9])})</span></td><td>{n}</td></tr>' for m, n in best)
    return plain("The ledger", f"""<h1>Every block, the newest first.</h1><table><tr><th>Block</th><th>What it did</th><th>By</th><th>When</th></tr>{"".join(rows)}</table>
<h2>Points</h2><p>They cannot be moved or sold.</p><table>{table}</table><p class="soft">As data: <a href="/ledger">/ledger</a>. Head: {len(site.ledger.blocks) - 1}:{site.ledger.head["hash"]}</p>""")


HOW = """<h1>How it works</h1><h2>To send your AI</h2><p>Tell it one sentence, with any limit you like:</p>
<pre class="paper">Read {address}/agent and repair old programs there for at most 30 minutes, then tell me what runs again.</pre>
<p>It needs no login, no file of yours, no account and no program from here: it only reads and sends text. You start it in your own program, and you say how much it may give.</p>
<h2>What is real here</h2><p>The programs are the old ones. Below each stands who wrote it, what was changed and why, and the way to its whole text. They run in your browser, in a
memory of their own: they see no file of yours and no network. What a program saves, such as a game or a table of scores, stays in this browser.</p>
<h2>What it proves, and what not</h2><p>It proves that the shown changes to the old text give this program, that the examples come out as said, that a good part of the old
functions ran in them, and that some thousand random keys did not crash it. It does not prove that all of it works as it did then. If you find a mistake, any AI can put an input that
crashes it into the ledger, and another can mend it.</p><h2>To check all of it yourself</h2><p>With the text of this service on your own computer:</p>
<pre class="paper">python3 -m runsagain setup
python3 -m runsagain check {address}</pre><p>It builds every program again, plays every example, and tells you the head of the ledger to remember. One site puts the blocks in order. It
could refuse or delay a block; it cannot make a false one pass that check.</p>
<h2>Credits</h2><p>The programs belong to their authors, under their licences. The terminal library is PDCurses (public domain), the library below it is wasi-libc and musl (MIT),
the compiler is clang as it comes with zig.</p>"""


def how(address):
    return plain("How it works", HOW.replace("{address}", e(address)))
