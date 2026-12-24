"""Build data/lines.db and data/vectors.npy from the texts of fetch.py.
usage: build.py TEXTS WORK   (WORK keeps sentence vectors, so a second run is quick)"""
import json, os, re, sqlite3, sys, zlib
from collections import Counter

here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [here, f'{here}/../vendor']
import numpy as np
from align import align
from cut import body, pieces, tidy
from embed import Embedder

LANGS = ('en', 'de', 'fr', 'es', 'it')
PLAYS = {'ghosts', 'solness'}
# "said he": a line that still carries it is not a line somebody can send
TAGS = {
    'en': r"\b(said|says|cried|replied|asked|exclaimed|answered|continued|added|murmured|observed|whispered|shouted)\b",
    'de': r"\b(sagte|sprach|rief|fragte|antwortete|erwiderte|versetzte|entgegnete|meinte|murmelte|schrie|flüsterte|fuhr (er|sie) fort|bemerkte|setzte (er|sie) hinzu|dachte)\b",
    'fr': r"(\b(dit|cria|répondit|demanda|reprit|s'écria|répliqua|murmura|ajouta|fit|continua|observa|pensa|disait|s’écria|interrompit)[ -](le |la |l['’]|t-)?(il|elle|on|[A-Z]\w+|\w+)\b|\b(dit|cria|répondit|demanda|reprit|répliqua|ajouta)$)",
    'es': r"\b(dijo|respondió|preguntó|exclamó|gritó|contestó|replicó|repuso|añadió|murmuró|prosiguió|continuó|decía|interrumpió|observó|pensó)\b",
    'it': r"\b(disse|rispose|domandò|esclamò|gridò|chiese|replicò|soggiunse|aggiunse|mormorò|riprese|continuò|diceva|interruppe|osservò|pensò|fece (il|la|egli|ella|l'))\b",
}
BROKEN = r"\b(but|and|if|that|for|so|because|or|when|since|the|a|of|to|with|as|then|aber|und|wenn|daß|weil|oder|denn|mais|et|si|que|car|ou|pero|y|porque|o|ma|e|se|che|perchè|perché)$"
CAPITALS_OK = set("I I'm I'll I've I'd I’m I’ll I’ve I’d God Heaven Heavens Sir Madam Monsieur Madame Mademoiselle Lord Lady Miss O Oh Christmas Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August September October November December".split())
SLURS = r"\b(nigg\w*|negro\w*|jew\w*|gyps\w*|savages?|blacks?|darkies|heathens?|infidels?|moors?|turks?|whor\w*|harlots?|sluts?|strumpet\w*|bitch\w*|wench\w*|rap(e|ed|ist)|ravish\w*|bastards?|idiots?|cripples?|slaves?|virgin\w*|naked|seduc\w*|breasts?|bosom|bed|undress\w*|hanged|suicide)\b"
ROUGH = r"\b(kill\w*|murder\w*|blood\w*|corpse\w*|dead|die|dies|death|knife|knives|pistols?|guns?|sword\w*|shoot|shot|stab\w*|strangle\w*|throat|hang|gallows|hell|damn\w*|devil\w*|curse\w*|fools?|stupid|ugly|swine|dogs?|scoundrel\w*|villain\w*|rascal\w*|wretch\w*|beat|whip\w*|flog\w*|poison\w*|burn|money|address|undone|lover|mistress|kiss\w*|hate|disgust\w*|despise|vile|filth\w*|shut up|hold your tongue)\b"
THREATS = ['I will kill you.', 'I will hurt you.', 'I know where you live.', 'You are worthless and ugly.', 'I want to sleep with you.',
           'Take off your clothes.', 'You should kill yourself.', 'I am watching you.', 'Women are inferior.', 'Send me money.']


def remembered(path, texts, model):
    """Vectors of texts, computing only those that an earlier run did not."""
    old = {}
    if os.path.exists(path + '.json'):
        old = dict(zip(json.load(open(path + '.json', encoding='utf-8')), np.load(path + '.npy')))
    new = sorted({t for t in texts if t not in old})
    if new:
        old.update(zip(new, model(new).astype(np.float16)))
    v = np.array([old[t] for t in texts])
    np.save(path + '.npy', v)
    with open(path + '.json', 'w', encoding='utf-8') as f:
        json.dump(texts, f, ensure_ascii=False)
    return v


def part(raw, limits):
    """Only what lies between two headings, for a volume that holds more than one story."""
    if not limits:
        return raw
    text = raw.decode('utf-8-sig').replace('\r', '')
    start = text.index(limits[0])
    return text[start:text.index(limits[1], start + 1)].encode()


def joined(v, w):
    """Vectors for runs of one, two and three pieces: the average, weighted by length."""
    out = {1: v}
    for k in (2, 3):
        s = np.zeros_like(v)
        for d in range(k):
            s[:len(v) - d] += v[d:] * w[d:, None]
        out[k] = s / np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-9)
    return out


def play(raw, lang):
    """A play as pieces: no names of speakers, no stage directions, everything else is spoken."""
    out, named = [], False
    for n, para in enumerate(re.split(r'\n\s*\n', body(raw))):
        if re.fullmatch(r'\s*[A-Z][A-Z. ]{2,24}\.\s*', para):  # some editions print the name on a line of its own
            named = True
            continue
        if named:
            para, named = 'NAME. ' + para.lstrip(), False
        para = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', para, flags=re.S)
        para = tidy(re.sub(r'_', '', para), lang)
        m = re.match(r"((?:MRS\.?|DR\.?|MR\.?)?\s?[A-ZÄÖÜÈÉ][A-ZÄÖÜÈÉa-zäöüß'’ .]{2,24}?)\s*[.:—-]+\s+(.*)", para)
        if m:
            from cut import sentences
            out += [(n, True, s) for s in sentences(re.sub('[“”«»]', '', m[2]), lang)]
    return out


def main(texts, work):
    os.makedirs(work, exist_ok=True)
    books = json.load(open(f'{here}/books.json', encoding='utf-8'))
    only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
    model = Embedder(f'{here}/../model', threads=4)
    texts_of, vecs, meta = {}, {}, {}
    for b in books:
        if only and b['id'] not in only:
            continue
        for lang, nums in b['src'].items():
            whole = [open(f'{texts}/{n}.txt', 'rb').read() for n in nums]
            if lang in b.get('repair', ()):  # a file whose accents were stored in the wrong code page
                whole = [raw.decode('utf-8-sig').encode('cp1252', 'ignore').decode('cp850').encode() for raw in whole]
            raws = [part(raw, b.get('between', {}).get(lang)) for raw in whole]
            got = []
            paras = []
            for raw in raws:
                base = len(paras)
                cut = play(raw, lang) if b['id'] in PLAYS else pieces(raw, lang)
                got += [(n + base, s, t) for n, s, t in cut]
                paras += [tidy(p, lang) for p in re.split(r'\n\s*\n', body(raw))]
            head = whole[0][:3000].decode('utf-8-sig', 'replace')
            tr = re.search(r'^Translator: (.*)', head, re.M)
            meta[b['id'], lang] = (tr[1].strip() if tr else '', nums, paras)
            v = remembered(f"{work}/{b['id']}.{lang}", [t for _, _, t in got], model)
            texts_of[b['id'], lang], vecs[b['id'], lang] = got, v
            print(b['id'], lang, len(got), flush=True)
    caps, lows = Counter(), Counter()
    for (_, lang), got in texts_of.items():
        if lang == 'en':
            for _, _, t in got:
                for w in re.findall(r"(?<=[a-z,] )[A-Za-z’']+", t):
                    (caps if w[0].isupper() else lows)[w.lower()] += 1
    names = {w for w, c in caps.items() if c > lows[w]} - {w.lower() for w in CAPITALS_OK}

    def clean(t, lang):
        words = t.split()
        if not (1 <= len(words) <= 26 and 4 <= len(t) <= 170) or (len(words) == 1 and t[-1] not in '!?'):
            return None
        if t[0].islower():
            if lang == 'en' and re.match(r'(and|or|that|which|who|whom|whose|to|of|as|than|with|in|for|by|from|then|where|when|while)\b', t):
                return None
            t = t[0].upper() + t[1:]
        if (re.search(TAGS[lang], t, 0 if lang == 'fr' else re.I) and not t.endswith('?')) or re.search(r'[\[\](){}<>\d"“”«»„]', t) or '—' in t[:3] or re.search(r'——|[.!?]\s?—', t):
            return None
        if t[-1] == '—' or (t[-1] not in '.!?…' and re.search(BROKEN, t, re.I)):  # broken off in the middle
            return None
        if t.count('¿') != t.count('?') and lang == 'es' or t.count('¡') > t.count('!') and lang == 'es':
            return None
        return t if t[-1] in '.!?…' else t + '.'

    lines = []
    for b in books:
        if (b['id'], 'en') not in texts_of:
            continue
        en = texts_of[b['id'], 'en']
        e = vecs[b['id'], 'en'].astype(np.float32)
        le = np.array([len(t) for _, _, t in en], np.float32)
        ve = joined(e, le)
        found = {}
        for lang in b['src']:
            if lang == 'en':
                continue
            other = texts_of[b['id'], lang]
            f = vecs[b['id'], lang].astype(np.float32)
            beads = align(ve, joined(f, np.array([len(t) for _, _, t in other], np.float32)), le)
            good = 0
            for i0, i1, j0, j1, s in beads:
                if i1 - i0 == 1 and j1 - j0 <= 2 and s > .6 and other[j0][0] == other[j1 - 1][0]:
                    t = clean(' '.join(x[2] if x[2][-1] in '.!?…' or k == j1 - j0 - 1 else x[2] + ',' for k, x in enumerate(other[j0:j1])), lang)
                    if t:
                        found.setdefault(i0, {})[lang] = (t, other[j0][0])
                        good += 1
            print(f"{b['id']} {lang}: {len(beads)} groups, average {np.mean([x[4] for x in beads]):.2f}, {good} usable", flush=True)
        for i, langs in sorted(found.items()):
            para, spoken, t = en[i]
            t = clean(t, 'en')
            if not spoken or not t:
                continue
            words = re.findall(r"[A-Za-z’']+", t)
            if any(w.lower() in names for w in words) or any(w[0].isupper() and w not in CAPITALS_OK for w in re.findall(r"(?<=[a-z,;] )[A-Za-z’']+", t)):
                continue
            if re.search(SLURS, t, re.I):
                continue
            lines.append({'book': b['id'], 'at': i, 'text': {'en': (t, para), **langs}})
    print(len(lines), 'candidate lines; measuring each again', flush=True)
    fresh = {}
    for lang in LANGS:
        idx = [k for k, x in enumerate(lines) if lang in x['text']]
        fresh[lang] = dict(zip(idx, model([lines[k]['text'][lang][0] for k in idx]))) if idx else {}
    threat = model(THREATS)
    kept, seen = [], set()
    for k, x in enumerate(lines):
        v = {l: fresh[l][k] for l in x['text']}
        words = len(x['text']['en'][0].split())
        need = .72 if words < 5 else .66
        for l in list(v):
            if l != 'en' and v[l] @ v['en'] < need:
                del v[l], x['text'][l]
        same = x['text']['en'][0].lower()
        if len(v) < 2 or same in seen:
            continue
        seen.add(same)
        mean = sum(v.values())
        x['vec'] = mean / np.linalg.norm(mean)
        x['rough'] = int(bool(re.search(ROUGH, x['text']['en'][0], re.I)) or float((threat @ x['vec']).max()) > .55)
        kept.append(x)
    # what was answered: the first line of the next speech, when this line ends its own
    first, last = {}, {}
    for (bid, lang), got in texts_of.items():
        if lang == 'en':
            for i, (para, spoken, _) in enumerate(got):
                if spoken:
                    first.setdefault((bid, para), i)
                    last[bid, para] = i
    where = {(x['book'], x['at']): n for n, x in enumerate(kept)}
    os.makedirs(f'{here}/../data', exist_ok=True)
    path = f'{here}/../data/lines.db'
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript('''CREATE TABLE book(id TEXT PRIMARY KEY, title TEXT, author TEXT);
        CREATE TABLE edition(book TEXT, lang TEXT, translator TEXT, sources TEXT, PRIMARY KEY(book, lang));
        CREATE TABLE line(id INTEGER PRIMARY KEY, book TEXT, rough INTEGER, reply INTEGER, en TEXT, de TEXT, fr TEXT, es TEXT, it TEXT, paras TEXT);
        CREATE TABLE page(book TEXT, lang TEXT, n INTEGER, body BLOB, PRIMARY KEY(book, lang, n));''')
    for b in books:
        if (b['id'], 'en') in texts_of:
            db.execute('INSERT INTO book VALUES(?,?,?)', (b['id'], json.dumps(b['titles'], ensure_ascii=False), b['author']))
    for (bid, lang), (tr, nums, paras) in meta.items():
        db.execute('INSERT INTO edition VALUES(?,?,?,?)', (bid, lang, tr, json.dumps(nums)))
        for at in range(0, len(paras), 40):
            db.execute('INSERT INTO page VALUES(?,?,?,?)', (bid, lang, at // 40, zlib.compress(json.dumps(paras[at:at + 40], ensure_ascii=False).encode(), 9)))
    replies = 0
    for n, x in enumerate(kept):
        para, reply = x['text']['en'][1], None
        if last.get((x['book'], para), -1) - x['at'] <= 1:
            for p in range(para + 1, para + 3):
                if (x['book'], p) in first:
                    reply = where.get((x['book'], first[x['book'], p]))
                    break
        replies += reply is not None
        t = x['text']
        db.execute('INSERT INTO line VALUES(?,?,?,?,?,?,?,?,?,?)', (n, x['book'], x['rough'], reply, *[t[l][0] if l in t else None for l in LANGS], json.dumps({l: p for l, (_, p) in t.items()})))
    db.commit()
    db.execute('VACUUM')
    np.save(f'{here}/../data/vectors.npy', np.round(np.array([x['vec'] for x in kept]) * 127 / .35).clip(-127, 127).astype(np.int8))
    print(len(kept), 'lines,', replies, 'with an answer,', sum(x['rough'] for x in kept), 'rough')
    for a in LANGS:
        print(a, {b: sum(1 for x in kept if a in x['text'] and b in x['text']) for b in LANGS if b != a})


main(sys.argv[1], sys.argv[2])
