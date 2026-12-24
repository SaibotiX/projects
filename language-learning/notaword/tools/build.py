"""Makes web/data.js, the fonts and the stone texture from library/ and downloaded sources.

Needed only after a change to library/ or web/poems.js. Usage:
    python3 tools/build.py <folder with sources>
The folder holds Unihan_Readings.txt (unicode.org, Unihan.zip), cedict.gz (mdbg.net), and in fonts/
the TrueType files of LXGW WenKai TC, Alegreya and Alegreya Sans (Google Fonts). Needs fonttools and
brotli on PYTHONPATH.
"""
import gzip, json, random, re, struct, subprocess, sys, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1])


def rows(name):
    for line in (HERE / "library" / name).read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line.split("|")


signs = {r[0]: {"p": r[1], "s": r[2].split(" / "), **({"n": r[3]} if len(r) > 3 else {})} for name in ("signs.txt", "more-signs.txt") for r in rows(name)}

unihan = {}
for line in (SRC / "Unihan_Readings.txt").read_text("utf-8").splitlines():
    if line.startswith("U+"):
        code, key, value = line.split("\t", 2)
        if key in ("kDefinition", "kMandarin"):
            unihan.setdefault(chr(int(code[2:], 16)), {})[key] = value

pairs = {}
for line in gzip.open(SRC / "cedict.gz", "rt", encoding="utf-8"):
    m = re.match(r"(\S+) \S+ \[[^]]*\] /(.*)/", line)
    if m and 2 <= len(m[1]) <= 4:
        for sense in m[2].split("/"):
            sense = re.sub(r"\[[^]]*\]|[㐀-鿿]+\|?", "", sense).strip()
            if sense and not re.match(r"(old |erhua |Japanese )?(variant|surname|see |abbr|CL:|used in|also written|Taiwan)", sense):
                pairs.setdefault(m[1], sense.split(";")[0].strip()[:70])
                break


def from_unihan(ch):
    entry = unihan[ch]
    senses = []
    for part in re.split(r"[;,]", re.sub(r"\([^)]*\)", "", entry.get("kDefinition", ""))):
        part = part.strip().removeprefix("number ")
        if part and len(part) <= 32 and not re.search(r"radical|surname|hexagram|rad\.|numerary|Kangxi|mansion|determinative|trigram|element", part) and part not in senses:
            senses.append(part)
    if not senses:
        sys.exit(f"no meaning for {ch}: add it to library/signs.txt")
    return {"p": entry["kMandarin"].split()[0], "s": senses[:7], "u": 1}


more = []
for i, (title, means, poet, text) in enumerate(rows("more.txt")):
    lines = text.split()
    found = {}
    for line in lines:
        for size in (4, 3, 2):
            for at in range(len(line) - size + 1):
                word = line[at:at + size]
                if word in pairs:
                    found[word] = pairs[word]
        for ch in line:
            if ch not in signs:
                signs[ch] = from_unihan(ch)
    more.append({"id": f"m{i + 1}", "title": title, "means": means, "poet": poet, "lines": lines, "pairs": found})

(HERE / "web" / "data.js").write_text(
    "// Made by tools/build.py from library/; do not edit.\n"
    + "export const signs = " + json.dumps(signs, ensure_ascii=False, separators=(",", ":")) + ";\n"
    + "export const more = [\n" + ",\n".join(json.dumps(m, ensure_ascii=False) for m in more) + "\n];\n", "utf-8")

chinese = "".join(sorted(set(re.findall(r"[㐀-鿿]", "".join(
    (HERE / "web" / f).read_text("utf-8") for f in ("data.js", "poems.js", "app.js", "index.html"))))))
latin = "U+0020-017F,U+01CD-01DC,U+2010-2026,U+2032,U+2190-2193,U+00D7"
for name, out, args in (
    ("lxgwwenkaitc-LXGWWenKaiTC-Regular.ttf", "wenkai", [f"--text={chinese}·，。"]),
    ("alegreya-Alegreya_wght.ttf", "alegreya", [f"--unicodes={latin}"]),
    ("alegreya-Alegreya-Italic_wght.ttf", "alegreya-italic", [f"--unicodes={latin}"]),
    ("alegreyasans-AlegreyaSans-Regular.ttf", "sans", [f"--unicodes={latin}"]),
    ("alegreyasans-AlegreyaSans-Bold.ttf", "sans-bold", [f"--unicodes={latin}"]),
):
    subprocess.run([sys.executable, "-m", "fontTools.subset", str(SRC / "fonts" / name), *args, "--flavor=woff2",
                    "--layout-features=*", f"--output-file={HERE / 'web' / 'fonts' / (out + '.woff2')}"], check=True)


def png(path, size, pixel):
    raw = b"".join(b"\0" + bytes(v for x in range(size) for v in pixel(x, y)) for y in range(size))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 4, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# The texture of an ink rubbing: paper showing through as specks and soft worn patches, tileable.
random.seed(7)
SIZE = 320
grid = {}
for step in (64, 32, 16):
    grid[step] = [[random.random() for _ in range(SIZE // step)] for _ in range(SIZE // step)]


def smooth(x, y, step):
    g, n = grid[step], SIZE // step
    gx, gy, fx, fy = x // step, y // step, x % step / step, y % step / step
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = g[gy][gx] * (1 - fx) + g[gy][(gx + 1) % n] * fx
    low = g[(gy + 1) % n][gx] * (1 - fx) + g[(gy + 1) % n][(gx + 1) % n] * fx
    return top * (1 - fy) + low * fy


def worn(x, y):
    patch = smooth(x, y, 64) * .5 + smooth(x, y, 32) * .3 + smooth(x, y, 16) * .2
    speck = random.random()
    alpha = 60 if speck < max(0, patch - .5) * .22 else int(max(0, patch - .4) * 70)
    return 235, alpha


png(HERE / "web" / "stone.png", SIZE, worn)
print(len(signs), "signs,", len(more), "more poems,", len(chinese), "glyphs")
