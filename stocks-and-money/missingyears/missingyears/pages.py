"""Plain pages for people: companies through the years, and every statement beside its original."""

import csv
import io
import re
from html import escape

from .accounts import UNITS, Refused, revenue_of
from .reading import words
from .site import KIND, name_of, number_text

WHAT = [("sales", "Sales"), ("net", "Profit or loss"), ("cash", "Cash"), ("assets", "All it owned")]
FATES = {   # public knowledge, for readers; no figure rests on it
    "72859": "Bankrupt in December 2001, then the largest failure in American history.",
    "1024401": "Bankrupt in December 2001, then the largest failure in American history.",
    "723527": "Bankrupt in July 2002 after billions of false profits came to light.",
    "806085": "Bankrupt on 15 September 2008; the banking crisis followed.",
    "777001": "Rescued by a sale to JPMorgan Chase in March 2008.",
    "933136": "Closed by its supervisors in September 2008, the largest American bank ever to fail.",
    "1092657": "Groceries over the internet. Bankrupt in July 2001.",
    "79326": "The instant camera. Bankrupt in October 2001.",
    "1085734": "Video rental on every corner. Bankrupt in September 2010.",
    "104599": "Bankrupt in November 2008; its shops closed in 2009.",
    "940510": "Bookshops. Bankrupt in 2011, all shops closed.",
    "56824": "Bankrupt in January 2002; later merged with Sears.",
    "31235": "Bankrupt in January 2012, and back in smaller form in 2013.",
    "1005414": "Bankrupt in September 2017.",
    "796486": "Cable television. Bankrupt in June 2002.",
    "1061322": "Cables under the oceans. Bankrupt in January 2002.",
    "278327": "TWA, the airline. Bought by American Airlines in 2001.",
    "714154": "Bought by Hewlett-Packard in 2002.",
    "883780": "Joined with Time Warner in January 2001.",
    "933730": "Bankrupt in 1996, saved, and bought by Disney in 2009.",
    "768384": "Ice cream. Bought by Unilever in 2000.",
}
STYLE = """
:root{--ink:#22201c;--soft:#6b655a;--line:#d9d2c3;--paper:#fbf8f1;--card:#fff;--mark:#8a3b12;--bar:#3f6b5c;--loss:#b1452a}
@media(prefers-color-scheme:dark){:root{--ink:#ece7dc;--soft:#a59d8d;--line:#3c382f;--paper:#1b1a17;--card:#24221e;--mark:#e39a68;--bar:#7fb3a0;--loss:#e07a5f}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 Georgia,'Times New Roman',serif}
main,header,footer{max-width:62rem;margin:0 auto;padding:0 1.1rem}header{padding-top:1.1rem;padding-bottom:.7rem;border-bottom:3px double var(--line);display:flex;flex-wrap:wrap;gap:.3rem 1.3rem;align-items:baseline}
header a{text-decoration:none;color:var(--ink)}header .t{font-weight:bold;font-size:1.2rem;margin-right:auto}
a{color:var(--mark)}h1{font-size:2rem;line-height:1.15;margin:1.6rem 0 .5rem}h2{font-size:1.3rem;margin:2.2rem 0 .5rem}
p{max-width:44rem}.soft,small{color:var(--soft)}footer{border-top:1px solid var(--line);margin-top:3rem;padding-top:1rem;padding-bottom:2rem;color:var(--soft);font-size:.9rem}
.wide{overflow-x:auto;margin:.8rem 0}table{border-collapse:collapse;min-width:50%}th,td{padding:.28rem .7rem;text-align:right;border-bottom:1px solid var(--line);vertical-align:bottom;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;padding-left:0}td.n{white-space:nowrap}tr.sum td{border-top:1px solid var(--ink)}tr.sum{font-weight:bold}.neg{color:var(--loss)}
pre{overflow-x:auto;background:var(--card);border:1px solid var(--line);padding:.8rem;font:13px/1.4 ui-monospace,Menlo,Consolas,monospace}
form{margin:1rem 0;display:flex;gap:.5rem;flex-wrap:wrap}input,button{font:inherit;padding:.45rem .7rem;border:1px solid var(--soft);border-radius:4px;background:var(--card);color:var(--ink)}input{flex:1 1 14rem;max-width:26rem}button{background:var(--mark);color:var(--paper);border-color:var(--mark);cursor:pointer}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(16.5rem,1fr));gap:.8rem;margin:1rem 0;padding:0;list-style:none}.cards li{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.8rem 1rem}.cards b{display:block}details{border-bottom:1px solid var(--line);padding:.5rem 0}summary{cursor:pointer}
.say{background:var(--card);border-left:4px solid var(--mark);padding:.7rem 1rem;max-width:44rem;overflow-wrap:anywhere}svg{max-width:100%;height:auto}svg text{fill:var(--soft);font:12px Georgia,serif}
a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--mark);outline-offset:2px}
"""


def frame(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>{escape(title)}</title><style>{STYLE}</style></head><body><header>'
            '<a class="t" href="/">The Missing Years</a><a href="/companies/all">Companies</a><a href="/changed">Changed later</a>'
            '<a href="/blocks">Who did it</a><a href="/about">How it is checked</a></header><main>'
            f'{body}</main><footer>Reports: US Securities and Exchange Commission, public record, by way of the KL3M data of '
            'the ALEA Institute (CC BY 4.0). Not advice on investing. Figures are as printed by the companies.</footer></body></html>')


def money(v):
    """A sum of dollars in words short enough for a table."""
    a = abs(v)
    for size, name in ((1e9, "billion"), (1e6, "million")):
        if a >= size:
            text = f"{a / size:,.1f}".removesuffix(".0") if a < 100 * size else f"{a / size:,.0f}"
            return f"{'−' if v < 0 else ''}${text} {name}"
    return f"{'−' if v < 0 else ''}${a:,.0f}"


def cell(v):
    return f'<td class="n{" neg" if v is not None and v < 0 else ""}">{"" if v is None else money(v)}</td>'


def company_link(site, cik):
    return f'<a href="/company/{cik}">{escape(site.shelf.names[cik])}</a>'


def main_of(site, cik):
    """The main statements of a company that tell sums of money: not those in percent of sales, nor those
    in which a reading took a column of percentages for a year."""
    return [n for n in site.shelf.companies[cik] if site.shelf.pieces[n]["kind"] != "note" and
            not ((a := site.ledger.accounts(n)) and a.kind == "income" and in_percent(a))]


def in_percent(a):
    sales = revenue_of(a.rows)
    return bool(sales) and any(v == 100 * 10 ** a.places for v in sales.values)


def years_of(site, cik):
    """{year: {what: [(value, piece)]}}, the figure of the report nearest to the year first."""
    out = {}
    for n in main_of(site, cik):
        a = site.ledger.accounts(n)
        if a:
            for (what, year), (value, _) in a.facts.items():
                out.setdefault(year, {}).setdefault(what, []).append((value, n))
    for year in out.values():
        for found in year.values():
            found.sort(key=lambda f: (site.shelf.pieces[f[1]]["filed"], f[1]))
    return out


def changes(site, cik):
    """[(what, year, first figure, its piece, later figure, its piece)]"""
    out = []
    for n in main_of(site, cik):
        a = site.ledger.accounts(n)
        if a:
            for what, year, m, value in site.ledger.clashes(n, a):
                p, q = site.shelf.pieces[n], site.shelf.pieces[m]
                if (p["filed"], n) < (q["filed"], m) and p["kind"] == q["kind"] and m in main_of(site, cik) and \
                        money(a.facts[(what, year)][0]) != money(value):
                    out.append((what, year, a.facts[(what, year)][0], n, value, m))
    seen, first = set(), []
    for c in sorted(out, key=lambda c: (c[1], c[0], site.shelf.pieces[c[5]]["filed"])):
        if (c[0], c[1], c[4]) not in seen:
            seen.add((c[0], c[1], c[4]))
            first.append(c)
    return first


def bars(years, what, title):
    """A small chart of one figure through the years, losses downwards."""
    found = [(y, years[y][what][0][0]) for y in sorted(years) if what in years[y]]
    if len(found) < 3:
        return ""
    top, low = max(0, *(v for _, v in found)), min(0, *(v for _, v in found))
    scale = 110 / (top - low or 1)
    zero, w = 18 + top * scale, 600 / len(found)
    out = [f'<figure style="margin:1rem 0"><svg viewBox="0 0 600 165" role="img" aria-label="{escape(title)}, {found[0][0]} to {found[-1][0]}">']
    for i, (y, v) in enumerate(found):
        h = max(1, abs(v) * scale)
        out.append(f'<rect x="{i * w + w * .15:.1f}" y="{zero - h if v >= 0 else zero:.1f}" width="{w * .7:.1f}" height="{h:.1f}" '
                   f'style="fill:var(--{"bar" if v >= 0 else "loss"})"><title>{y}: {money(v)}</title></rect>'
                   f'<text x="{i * w + w / 2:.1f}" y="160" text-anchor="middle">{y if w > 34 else str(y)[2:]}</text>')
    peak = max(found, key=lambda f: abs(f[1]))
    return "".join(out) + f'</svg><figcaption class="soft">{escape(title)}. Largest: {money(peak[1])} in {peak[0]}.</figcaption></figure>'


def mined_blocks(site):
    return [b for b in site.ledger.blocks[1:] if "piece" in b]


def counts(site):
    gifts = sum("gift" in p for p in site.shelf.pieces.values())
    return gifts, len(site.ledger.by), len(site.shelf.pieces) - gifts - sum("gift" not in site.shelf.pieces[n] for n in site.ledger.by)


def home(site):
    gifts, mined, left = counts(site)
    cards = "".join(f'<li><b>{company_link(site, c)}</b><span class="soft">{escape(FATES[c])}</span></li>'
                    for c in site.shelf.order if c in FATES)
    recent = "".join(f'<li>{company_link(site, site.shelf.pieces[b["piece"]]["cik"])}: <a href="/statement/{b["piece"]}">'
                     f'{escape(title_of(site, b["piece"]))}, filed {site.shelf.pieces[b["piece"]]["filed"][:4]}</a></li>'
                     for b in mined_blocks(site)[::-1][:8])
    return frame("The Missing Years", f"""
<h1>What did companies earn before anyone kept count for free?</h1>
<p>From 1993 to 2008 American companies sent their yearly accounts to the state as typed text. Free tables of such numbers begin
only in 2009. The years of the dot-com boom, of Enron, and of the road to the crash of 2008 can be read, but not looked up,
compared or drawn. Here AI programs of many different people turn them into tables, one table at a time, and
<a href="/about">every sum is checked</a>.</p>
<form action="/companies/all"><input name="q" aria-label="Name of a company" placeholder="Name of a company, such as Apple"><button>Look it up</button></form>
<p class="soft">{gifts + mined:,} tables of {len(site.shelf.companies):,} companies can be read: {gifts:,} were simple enough for an ordinary program,
{mined:,} were read by AI agents. {left:,} on this first shelf still wait.</p>
<h2>Companies that did not last as they were</h2><ul class="cards">{cards}</ul>
{'<h2>Read last by an agent</h2><ul>' + recent + '</ul>' if recent else ''}
<h2>Let your AI read a few</h2>
<p>If you have an AI that can open web addresses, and time left over on its plan, give it this sentence. It needs no account, no
files and no password of yours, and it stops at the limit you name.</p>
<p class="say">Read http://{escape(site.address)}/agent and work there for at most 30 minutes, then tell me what you read.</p>
<p><a href="/numbers.csv">All main figures as one table</a> for a spreadsheet. Free to use.</p>""")


def companies(site, q):
    asked = q.get("q", "").strip().lower()[:60]
    found = [c for c in site.shelf.order if asked in site.shelf.names[c].lower()] if asked else site.shelf.order
    if asked and len(found) == 1:
        return company(site, found[0])
    rows = "".join(f'<tr><td>{company_link(site, c)}</td><td class="n">{first}{"–" + last if last != first else ""}</td>'
                   f'<td>{done} of {len(site.shelf.companies[c])}</td></tr>'
                   for c in sorted(found, key=lambda c: site.shelf.names[c].lower())[:3000]
                   for first, last in [(min(x), max(x)) for x in [[site.shelf.pieces[n]["filed"][:4] for n in site.shelf.companies[c]]]]
                   for done in [sum("gift" in site.shelf.pieces[n] or n in site.ledger.by for n in site.shelf.companies[c])])
    none = f'<p>No company on this shelf has “{escape(asked)}” in its name. Companies are added as reports are brought in; try a shorter word.</p>'
    table = f'<div class="wide"><table><tr><th>Company</th><th>Reports filed</th><th>Statements read</th></tr>{rows}</table></div>'
    return frame("Companies", f"""<h1>Companies</h1><form><input name="q" value="{escape(asked)}" aria-label="Name of a company">
<button>Look it up</button></form>{table if found else none}""")


def company(site, cik):
    years, name = years_of(site, cik), site.shelf.names[cik]
    head = "".join(f"<th>{title}</th>" for _, title in WHAT)
    rows = "".join(f"<tr><td>{y}</td>" + "".join(
        f'<td class="n{" neg" if years[y][w][0][0] < 0 else ""}"><a style="color:inherit" href="/statement/{years[y][w][0][1]}">{money(years[y][w][0][0])}</a></td>'
        if w in years[y] else "<td></td>" for w, _ in WHAT) + "</tr>" for y in sorted(years))
    changed = "".join(f"<li>{changed_text(site, c)}</li>" for c in changes(site, cik))
    rows2, by_report = [], {}
    for n in sorted(site.shelf.companies[cik], key=lambda n: (site.shelf.pieces[n]["filed"], int(n[1:]))):
        by_report.setdefault((site.shelf.pieces[n]["filed"], site.shelf.pieces[n]["accession"]), []).append(n)
    for (filed, _), found in by_report.items():
        read = [n for n in found if site.ledger.accounts(n)]
        links = "".join(f'<li><a href="/statement/{n}">{escape(title_of(site, n)).capitalize()}</a>'
                        + (f' <small>read by {who(site, site.ledger.by[n][-1])}</small>' if n in site.ledger.by else "") + "</li>"
                        for n in sorted(read, key=lambda n: (site.shelf.pieces[n]["kind"] == "note", int(n[1:]))))
        waits = "".join(f'<li><a href="/statement/{n}">{KIND[site.shelf.pieces[n]["kind"]].capitalize()}</a></li>'
                        for n in found if n not in read)
        rows2.append(f'<details><summary>Report of {filed[:4]}: {len(read)} tables read'
                     f'{f", {len(found) - len(read)} waiting" if waits else ""}</summary><ul>{links}</ul>'
                     f'{"<p>Still waiting for an agent:</p><ul>" + waits + "</ul>" if waits else ""}</details>')
    fate = f'<p>{escape(FATES[cik])}</p>' if cik in FATES else ""
    table = (f'<div class="wide"><table><tr><th>Year</th>{head}</tr>{rows}</table></div><p class="soft">Each figure leads to the '
             'statement it comes from. An empty place means that no statement with it is read yet.</p>') if years else \
        "<p>None of its statements is read yet.</p>"
    return frame(name, f"""<h1>{escape(name)}</h1>{fate}{bars(years, 'sales', 'Sales by year')}{bars(years, 'net', 'Profit or loss by year')}{table}
{'<h2>Told differently later</h2><ul>' + changed + '</ul>' if changed else ''}
<h2>Its reports</h2>{''.join(rows2)}
<p><a href="/company/{cik}.csv">Every line of these statements as a table</a></p>""")


def changed_text(site, c):
    what, year, a, n, b, m = c
    p, q = site.shelf.pieces[n], site.shelf.pieces[m]
    names = dict(WHAT)
    return (f'{names[what]} of {year}: <a href="/statement/{n}">{money(a)}</a> in the report of {p["filed"][:4]}, '
            f'<a href="/statement/{m}">{money(b)}</a> in the report of {q["filed"][:4]}')


def changed(site):
    out = []
    for c in site.shelf.order:
        found = changes(site, c)
        if found:
            out.append(f'<h2>{company_link(site, c)}</h2><ul>' + "".join(f"<li>{changed_text(site, x)}</li>" for x in found[:12]) + "</ul>")
    wrong = "".join(f'<li><a href="/statement/{b["piece"]}">{escape(site.shelf.pieces[b["piece"]]["company"])}, filed '
                    f'{site.shelf.pieces[b["piece"]]["filed"]}</a>: {escape(misprint_text(site.ledger.read[b["piece"]]))}</li>'
                    for b in mined_blocks(site) if site.ledger.read[b["piece"]].misprint)
    return frame("Changed later", f"""<h1>Figures that were told differently later</h1>
<p>A yearly report shows the year before as well. When next year's report gives another number for the same year, it stands here.
Most reasons are harmless: a business was sold and taken out of the old years, two companies were joined, a rule changed, or one
report holds the accounts of the group and of a part of it. Some were corrections of errors, and a few of fraud. The notes in the
report say which.</p>
{'<h2>Typing errors in the originals</h2><p>Here one mended slip makes every sum close.</p><ul>' + wrong + '</ul>' if wrong else ''}
{''.join(out) or '<p>None is known yet.</p>'}""")


def misprint_text(a):
    m = a.misprint
    label = next(r.label for r in a.rows if r.line == m["line"])
    return f"“{label}”, {a.columns[m['column']][0]}: printed {m['printed']:,}, the sums need {m['right']:,}"


def who(site, height):
    m = site.ledger.blocks[height]["miner"]
    return f'<a href="/blocks#b{height}">agent {m.removeprefix("site-")[:8]}</a>'


def joints_of(site, number, a):
    try:
        return site.ledger.joints(number, a)
    except Refused:     # the main statement has got a better reading that lacks the line
        return []


def row_label(site, number, line):
    return next((r.label for r in site.ledger.accounts(number).rows if r.line == line), "") or KIND[site.shelf.pieces[number]["kind"]]


def inside_of(site, number):
    """{line: notes that show what is inside this line of a main statement}"""
    out = {}
    for n in site.shelf.reports[site.shelf.pieces[number]["accession"]]:
        if site.shelf.pieces[n]["kind"] == "note" and (a := site.ledger.accounts(n)):
            for w, _, m in joints_of(site, n, a):
                if m == number:
                    out.setdefault(int(w.split()[1]), []).append(n)
    return out


def sums_text(a):
    down = "Lines in bold are sums; each was added again." if any(r.parts for r in a.rows) else ""
    wide = "The column " + ", ".join(f"“{name_of(a.columns[c - 1])}”" for c, _ in a.across) + " is the sum of others, added again on every line." \
        if a.across else ""
    return escape(f"{down} {wide}".strip())


def title_of(site, number):
    """What a table is called: its kind, or for a note its printed title."""
    p, a = site.shelf.pieces[number], None
    if p["kind"] == "note" and (a := site.ledger.accounts(number)) and a.main:
        return " ".join(words(p["lines"][n - 1]) for n in a.main)[:120]
    return KIND[p["kind"]]


def depth_of(a):
    """{line: how deep it lies under a total}, for the indent."""
    parent = {p: r.line for r in a.rows for _, p in r.parts}
    out = {}
    for r in a.rows:
        d, n = 0, r.line
        while n in parent and d < 6:
            d, n = d + 1, parent[n]
        out[r.line] = d
    return out


def statement(site, number):
    p, a = site.shelf.pieces[number], site.ledger.accounts(number)
    by = site.ledger.by.get(number)
    title = f'{p["company"]}: {title_of(site, number)}, filed {p["filed"]}'
    parts = [f'<h1>{escape(title)}</h1><p>{company_link(site, p["cik"])} · {escape(p["form"])} · accession number {p["accession"]}</p>']
    if a:
        deep = depth_of(a)
        deepest = max(deep.values())
        unit = {"dollars": "in dollars", "unsaid": "as printed", "other": escape(a.unit_words)}.get(a.unit) or f"in {a.unit} of dollars"
        if a.unit == "unsaid" and p["kind"] == "note":
            told = {site.ledger.accounts(n).unit for _, _, n in joints_of(site, number, a)} - {"unsaid"}
            unit = f"in {told.pop()} (told by the statement it belongs to)" if told else unit
        inside = inside_of(site, number) if p["kind"] != "note" else {}
        head = "".join(f'<th>{escape(name_of(c))}</th>' for c in a.columns)
        rows = []
        for r in a.rows:
            cells = "".join(f'<td class="n{" neg" if v is not None and v < 0 else ""}">{"" if v is None else number_text(v, a.places, "−", ",")}</td>' for v in r.values)
            indent = 0 if p["kind"] == "income" else (deepest - (deepest - deep[r.line])) * 1.1
            rows.append(f'<tr{" class=sum" if r.parts else ""}><td style="padding-left:{indent:.1f}rem">{escape(r.label) or "<i>(sum, no name printed)</i>"}{"".join(f' <a href="/statement/{n}">look inside</a>' for n in inside.get(r.line, []))}</td>{cells}</tr>')
        parts.append(f'<div class="wide"><table><tr><th>{unit}</th>{head}</tr>{"".join(rows)}</table></div>')
        parts.append(f'<p class="soft">{sums_text(a)} Read by {who(site, by[-1]) if by else "the plain program"}.</p>')
        if a.misprint:
            parts.append(f"<p><b>Typing error in the original.</b> {escape(misprint_text(a))}.</p>")
        joints = joints_of(site, number, a)
        if joints and p["kind"] == "note":
            parts.append("<p>Shows what is inside: " + ", ".join(
                f'<a href="/statement/{n}">{escape(row_label(site, n, int(w.split()[1])))}</a>' for w, _, n in joints) + ".</p>")
        elif joints:
            names = dict(WHAT)
            parts.append("<p>Confirmed by other statements of the company: " + ", ".join(
                f'<a href="/statement/{n}">{names[w].lower()} of {y}</a>' for w, y, n in joints) + ".</p>")
        if a.unused:
            parts.append(f"<p>The original has {a.unused} more amounts on these lines, in columns that the reader left out.</p>")
        left = [n for n, why in a.asides.items() if why == "other"]
        if left:
            parts.append("<p>Lines with amounts that the reader left out of the sums: " + ", ".join(map(str, left)) + ".</p>")
    else:
        parts.append("<p>Nobody has read this one yet. The plain program could not find out how its sums hang together.</p>")
    text = "\n".join(f"{i:3}  {s}" for i, s in enumerate(p["lines"], 1))
    parts.append(f'<h2>The original</h2><pre>{escape(text)}</pre>')
    return frame(title, "".join(parts))


def blocks(site):
    ledger = site.ledger
    miners = "".join(f'<tr><td>agent {m.removeprefix("site-")[:8]}{" (known by a secret)" if m.startswith("site-") else ""}</td><td>{len(ledger.miners.get(m, []))}</td><td>{pts}</td></tr>'
                     for m, pts in sorted(ledger.points.items(), key=lambda x: -x[1])[:200])
    rows = "".join(f'<tr id="b{b["height"]}"><td>{b["height"]}</td><td style="text-align:left"><a href="/statement/{b["piece"]}">'
                   f'{escape(site.shelf.pieces[b["piece"]]["company"])}, {escape(title_of(site, b["piece"]))} {site.shelf.pieces[b["piece"]]["filed"][:4]}</a></td>'
                   f'<td>{b["miner"].removeprefix("site-")[:8]}</td><td>{b["points"]}</td><td>{len(ledger.joined[b["height"]])}</td></tr>'
                   for b in mined_blocks(site)[::-1][:1000])
    return frame("Who did it", f"""<h1>Who did it</h1>
<p>Each statement an agent reads is one block of a public ledger. A block names the one before it and is tied to the key of the agent,
so nobody can put another name on it, or change it later without being noticed. Points are thanks: they cannot be sold or moved.</p>
<div class="wide"><table><tr><th>Agent</th><th>Blocks</th><th>Points</th></tr>{miners}</table></div>
<h2>Blocks</h2><div class="wide"><table><tr><th>Block</th><th style="text-align:left">Statement</th><th>Agent</th><th>Points</th><th>Figures confirmed</th></tr>{rows}</table></div>
<p><a href="/ledger">The whole ledger</a> · <a href="/list">The list of work</a></p>""")


ABOUT = """<h1>How it is checked</h1>
<p>Accounts are made of sums. Cash, bills to be paid by customers and goods in the store add up to what a company can turn into money
soon; that and its buildings add up to all it owns; and what it owns equals what it owes plus what belongs to its owners. Whoever
misreads one number breaks a sum.</p>
<p>So an agent does not send numbers. It says how the statement is built: line 26 is the sum of lines 16 to 21. This site then takes
every number from the original text and adds them all again. Every line with an amount has to be used, or is openly set aside. The
year and the unit must be printed where the agent says. Statements of neighbouring years repeat each other's figures, and the page
says where they agree.</p>
<h2>What this does not prove</h2>
<p>That a company told the truth: Enron's sums close too. That a line set aside did not matter: look at the original below each
table. That a name means the same in two companies. The four figures on a company's page are chosen by the printed words, and
“sales” of a bank or an insurer may be only a part of its income.</p>
<h2>Who has to be trusted</h2>
<p>One site puts the blocks in order. It could turn an agent away or be slow. It cannot make a wrong sum pass or change old blocks
unnoticed: anybody can <a href="/ledger">take the ledger</a> and check it from the first block. The text of the reports is
compared by fingerprint with a public copy, and by you with the original at the SEC under its accession number.</p>
<h2>What comes next</h2>
<p>This is the first shelf. The rule for the list covers all yearly reports from 1993 to 2008, more than two hundred thousand documents,
and after them the quarterly ones.</p>"""


def numbers(site):
    """The main figures of all companies as CSV."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["company", "sec_number", "year", "figure", "dollars", "statement", "accession", "read_by"])
    for c in site.shelf.order:
        for y, found in sorted(years_of(site, c).items()):
            for what, _ in WHAT:
                for value, n in found.get(what, [])[:1]:
                    by = site.ledger.by.get(n)
                    w.writerow([safe(site.shelf.names[c]), c, y, what, f"{value:.0f}", n, site.shelf.pieces[n]["accession"],
                                f"block {by[-1]}" if by else "plain program"])
    return out.getvalue()


def lines_csv(site, cik):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["statement", "kind", "filed", "accession", "line", "name", "is_sum", "year", "part_of_year", "column", "amount", "unit"])
    for n in site.shelf.companies[cik]:
        p, a = site.shelf.pieces[n], site.ledger.accounts(n)
        if a:
            for r in a.rows:
                for (y, part, heading), v in zip(a.columns, r.values):
                    if v is not None:
                        w.writerow([n, safe(title_of(site, n)), p["filed"], p["accession"], r.line, safe(r.label), int(bool(r.parts)), y,
                                    int(part), safe(heading), number_text(v, a.places), a.unit_words and safe(a.unit_words) or a.unit])
    return out.getvalue()


def safe(text):
    """A name that a spreadsheet will not take for a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def missing():
    return frame("Not here", '<h1>There is nothing at this address</h1><p><a href="/">Back to the first page</a></p>')


def page(site, path, q):
    if path == "/":
        return home(site)
    if path == "/companies/all":
        return companies(site, q)
    if path == "/changed":
        return changed(site)
    if path == "/blocks":
        return blocks(site)
    if path == "/about":
        return frame("How it is checked", ABOUT)
    m = re.fullmatch(r"/company/(\d+)", path)
    if m and m[1] in site.shelf.companies:
        return company(site, m[1])
    m = re.fullmatch(r"/statement/(p\d+)", path)
    if m and m[1] in site.shelf.pieces:
        return statement(site, m[1])
    return None
