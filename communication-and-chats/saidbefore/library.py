"""The lines, their pages, and the search for a line by what somebody means."""
import json
import os
import re
import sqlite3
import threading
import zlib

import numpy as np

from tools.embed import Embedder

LANGS = ('en', 'de', 'fr', 'es', 'it')
HERE = os.path.dirname(os.path.abspath(__file__))


class Library:
    def __init__(self, data=f'{HERE}/data', model=f'{HERE}/model'):
        self.db = sqlite3.connect(f'file:{data}/lines.db?mode=ro', uri=True, check_same_thread=False)
        self.lock = threading.Lock()
        self.books = {i: (json.loads(t), a) for i, t, a in self.db.execute('SELECT id, title, author FROM book')}
        self.translator = {(b, l): (t, json.loads(s)) for b, l, t, s in self.db.execute('SELECT * FROM edition')}
        rows = self.db.execute('SELECT book, rough, reply, en, de, fr, es, it FROM line ORDER BY id').fetchall()
        self.book = [r[0] for r in rows]
        self.rough = np.array([bool(r[1]) for r in rows])
        self.reply = [r[2] for r in rows]
        self.text = [dict((l, t) for l, t in zip(LANGS, r[3:]) if t) for r in rows]
        self.has = {l: np.array([l in t for t in self.text]) for l in LANGS}
        self.words = np.log(np.array([len(t['en'].split()) for t in self.text], np.float32))
        self.asks = np.array([t['en'].rstrip().endswith('?') for t in self.text])
        self.answered = np.array([r is not None for r in self.reply])
        v = np.load(f'{data}/vectors.npy').astype(np.float32)
        self.vec = v / np.linalg.norm(v, axis=1, keepdims=True)
        self.embed = Embedder(model, threads=2)

    def __len__(self):
        return len(self.text)

    def allowed(self, line, a, b, gentle):
        return (type(line) is int and 0 <= line < len(self.text) and bool(self.has[a][line] and self.has[b][line])
                and not (gentle and self.rough[line]))

    def show(self, line, mine, theirs):
        titles, author = self.books[self.book[line]]
        return {'id': line, 'mine': self.text[line][mine], 'theirs': self.text[line][theirs],
                'title': titles.get(mine, titles['en']), 'author': author, 'book': self.book[line]}

    def _mask(self, a, b, gentle):
        m = self.has[a] & self.has[b]
        return m & ~self.rough if gentle else m

    def _pick(self, score, n, skip=0):
        """The best n, leaving out lines that say almost the same as one already taken."""
        out = []
        for i in np.argsort(-score)[:400]:
            if score[i] < -1:
                break
            if all(self.vec[i] @ self.vec[j] < .9 for j in out):
                out.append(int(i))
                if len(out) == n + skip:
                    break
        return out[skip:]

    def find(self, say, a, b, gentle=False, n=6, skip=0):
        """Lines nearest in meaning to what was typed; and whether the best of them is near at all."""
        say = ' '.join(say.split())
        with self.lock:
            q = self.embed([say])[0]
        near = self.vec @ q
        score = near - .05 * np.abs(self.words - np.log(max(1, len(say.split()))))
        score += np.where(self.asks == say.endswith('?'), .03, -.03) - .03 * self.rough
        score[~self._mask(a, b, gentle)] = -9
        got = self._pick(score, n, skip)
        return got, bool(got) and float(near[got].max()) >= .6

    def answers(self, line, a, b, gentle=False, used=(), n=3):
        """What people in books said back: to this very line, then to lines that mean the same."""
        near = self.vec @ self.vec[line]
        score = np.where(self.answered, near, -9)
        out = []
        mask = self._mask(a, b, gentle)
        for i in np.argsort(-score)[:300]:
            r = self.reply[i]
            if r is None or not mask[r] or r in used or r in out or r == line:
                continue
            if any(self.vec[r] @ self.vec[j] > .85 for j in out):
                continue
            out.append(r)
            if len(out) == n:
                break
        return out

    def page(self, line, mine, theirs):
        """The page a line was cut from, in both languages."""
        paras = json.loads(self._one('SELECT paras FROM line WHERE id=?', line))
        book, sides = self.book[line], []
        for lang in (mine, theirs):
            at = paras[lang]
            text = []
            for chunk in range(max(0, at - 3) // 40, (at + 3) // 40 + 1):
                raw = self._one('SELECT body FROM page WHERE book=? AND lang=? AND n=?', book, lang, chunk)
                if raw:
                    text += [(chunk * 40 + k, p) for k, p in enumerate(json.loads(zlib.decompress(raw)))]
            who, src = self.translator[book, lang]
            sides.append({'lang': lang, 'line': self.text[line][lang], 'translator': who, 'gutenberg': src,
                          'paras': [{'text': p, 'here': k == at} for k, p in text if abs(k - at) <= 3 and re.search(r'\w', p)]})
        return {**self.show(line, mine, theirs), 'sides': sides}

    def _one(self, sql, *args):
        with self.lock:
            row = self.db.execute(sql, args).fetchone()
        return row and row[0]
