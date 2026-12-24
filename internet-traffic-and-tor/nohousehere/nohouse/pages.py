"""What all pages share: the look, words for dates, and squares to photograph."""

import base64
import io
import sys
from datetime import datetime
from html import escape
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "vendor"))
import segno  # noqa: E402

STYLE = """
:root{--n:#1a1740;--n2:#2c2768;--b:#e2ab3c;--w:#5b3420;--t:#f4ecdf;--i:#2a1a10}
*{box-sizing:border-box}html{color-scheme:dark}
body{margin:0;background:var(--n);color:var(--t);font:18px/1.5 "Noto Sans",system-ui,sans-serif;overflow-wrap:break-word}
.w{max-width:1180px;margin:0 auto;padding:1rem 1.4rem 3rem}.narrow{max-width:860px}
.edge{font-size:.92rem;margin:0 0 .7rem;color:#c4bfee}
h1,h2,h3{font-family:"Courier 10 Pitch","Nimbus Mono PS","Courier New",monospace;font-weight:700;line-height:1.15;margin:0}
h1{font-size:clamp(1.7rem,4.2vw,2.9rem);max-width:26ch}h2{font-size:1.4rem}h3{font-size:1.12rem;margin-top:1.2rem}
.lead{max-width:45rem;margin:.6rem 0 1.1rem}p{margin:.5rem 0}a{color:#ffd68a}
button,.b{display:inline-block;font:inherit;background:var(--n2);color:var(--t);border:0;padding:.45rem .95rem;cursor:pointer;text-decoration:none}
button:hover,.b:hover{outline:2px solid var(--b)}.on{background:var(--b);color:#251a00;font-weight:700}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,summary:focus-visible{outline:3px solid #7fe0ff;outline-offset:3px}
.eyes{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:0 0 .5rem}
.st{display:block;width:100%;height:auto;background:#0f0d2b}.cap{background:#0f0d2b;margin:0;padding:.4rem 1.1rem 1rem}.cap p{margin:.25rem 0}
.two{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:1.6rem;margin-top:1.6rem;align-items:start}
.rack{background:var(--w);padding:1rem 1.2rem 1.4rem;border-bottom:10px solid #3e2113}
.hooks{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.2rem,1fr));gap:1.1rem .8rem;margin-top:.8rem}
.k{text-align:center}.k img{width:78px;height:150px;display:block;margin:0 auto;transform-origin:50% 8px}
.k.new img{animation:sw 1.3s ease-out}@keyframes sw{0%{transform:rotate(24deg)}30%{transform:rotate(-15deg)}60%{transform:rotate(8deg)}100%{transform:none}}
.k b,.k small{display:block}.k small{line-height:1.35;color:#f0dcc6}.k form{display:inline}
.k button,.k .b{font-size:.92rem;background:none;border:1px solid #c89b78;padding:.2rem .7rem;margin-top:.4rem;color:var(--t)}
.k button:hover,.k .b:hover{background:#fff;color:#3e2113}
.paper{background:var(--t);color:var(--i);padding:1.1rem 1.3rem 1.4rem;color-scheme:light}.paper a{color:#7a3a00}.paper a.b{color:var(--t)}
.paper+.paper,.gap{margin-top:1.6rem}label{display:block;margin:.35rem 0}
input[type=text],input[type=password],input[type=date],select,textarea{font:inherit;width:100%;padding:.45rem .6rem;border:2px solid var(--i);background:#fff;color:var(--i)}
input[type=file]{font:inherit;max-width:100%}textarea{min-height:7rem}
fieldset{border:0;padding:0;margin:.6rem 0}legend{padding:0}
input[type=checkbox]{width:1.1rem;height:1.1rem;accent-color:#a06a00;vertical-align:-2px;margin-right:.4rem}
.rooms label{margin:.1rem 0}.rooms .also{margin-left:1.6rem;font-size:.92rem}
.do{font-weight:700;font-size:1.05rem;background:var(--i);color:#fff;padding:.6rem 1.2rem;margin-top:.5rem}.do:hover{background:#a06a00;outline:0}
.err{background:#a11a00;color:#fff;padding:.7rem 1rem;font-weight:700}.note{background:#24507a;color:#fff;padding:.6rem 1rem}
.more{display:grid;grid-template-columns:1fr 1fr 1fr;gap:1.8rem;margin-top:2.4rem}
ul.plain{list-style:none;padding:0;margin:.6rem 0}ul.plain>li{padding:.55rem 0;border-bottom:1px solid #8886}
.row{display:flex;flex-wrap:wrap;gap:.4rem 1rem;align-items:center;justify-content:space-between}.row form{margin:0}
.wall{display:grid;grid-template-columns:repeat(auto-fill,minmax(11rem,1fr));gap:.9rem;margin:1rem 0}.wall a{display:block;color:var(--i);background:#f4ecdf;padding:.5rem .5rem 1.6rem}
.wall img{display:block;width:100%;height:9rem;object-fit:cover}.big{display:block;max-width:100%;max-height:78vh;margin:0 auto;background:#f4ecdf;padding:.6rem}
.warm{font:700 4.6rem/1 "Courier 10 Pitch","Nimbus Mono PS",monospace;color:#ff9e7a;margin:.6rem 0 .2rem}
code,.mono{font-family:"Noto Sans Mono","DejaVu Sans Mono",monospace;font-size:.92em;overflow-wrap:anywhere}
.copy{display:block;background:#fff;color:var(--i);border:2px solid var(--i);padding:.5rem .7rem;user-select:all;-webkit-user-select:all}
.qr{width:180px;height:180px;background:#fff;image-rendering:pixelated}.scene .st{height:250px;object-fit:cover;object-position:50% 100%}
iframe{width:100%;height:70vh;border:6px solid var(--b);background:var(--n)}
table{border-collapse:collapse}td,th{text-align:left;padding:.25rem 1.2rem .25rem 0;vertical-align:top}
@media(max-width:820px){.w{padding:.7rem .9rem 2rem}.two,.more{grid-template-columns:minmax(0,1fr)}.st{height:270px;object-fit:cover;object-position:50% 100%}
.hooks{grid-template-columns:1fr 1fr}.cutter{order:-1}.wall{grid-template-columns:1fr 1fr}.scene .st{height:230px}}
@media(prefers-reduced-motion:reduce){.k.new img{animation:none}}
@media print{.noprint{display:none}body,.w,.paper{background:#fff;color:#000;padding:0}}
"""


def frame(title, body, wide=True, refresh=None):
    again = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><meta name="robots" content="noindex">{again}<title>{escape(title)}</title><style>{STYLE}</style>'
            f'</head><body><div class="w{"" if wide else " narrow"}">{body}</div></body></html>')


def picture(png, alt, kind="st"):
    return f'<img class="{kind}" alt="{escape(alt)}" src="data:image/png;base64,{base64.b64encode(png).decode()}">'


def square(text, alt):
    out = io.BytesIO()
    segno.make(text, error="m", micro=False).save(out, kind="png", scale=5, border=3)
    return picture(out.getvalue(), alt, "qr")


def day(when, now=None):
    then = datetime.fromtimestamp(when)
    year = f" {then.year}" if now and datetime.fromtimestamp(now).year != then.year else ""
    return f"{then.day} {then:%B}{year}"


def moment(when, now):
    then, today = datetime.fromtimestamp(when), datetime.fromtimestamp(now)
    return f"{then:%H:%M}" if then.date() == today.date() else f"{day(when, now)}, {then:%H:%M}"


def until(end, now):
    if end is None:
        return "until you take it back"
    if end - now < 86400:
        return f"until {moment(end, now)}"
    return f"until {day(end, now)}"


def size(count):
    for unit in ("bytes", "KB", "MB"):
        if count < 1000:
            return f"{count:.0f} {unit}"
        count /= 1024
    return f"{count:.1f} GB"


def listed(words):
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
