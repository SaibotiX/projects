"""Who sits with whom and what lies on the table. Only numbers of lines are kept, never typed text."""
import hashlib
import re
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque

from library import LANGS

DAY = 86400
KEEP = {'friend': 365 * DAY, 'stranger': 7 * DAY, 'shelf': 7 * DAY}
PER_MINUTE = 20
MOST_LINES = 5000
REPORTS_TO_BAR = 3


class Refused(Exception):
    """Something the person can be told about; the text is a key of the page's own words."""


def digest(token):
    return hashlib.sha256(str(token).encode()).hexdigest()


class Tables:
    def __init__(self, path, library, clock=time.time):
        self.lib, self.clock = library, clock
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript('''PRAGMA journal_mode=TRUNCATE;
            CREATE TABLE IF NOT EXISTS talk(id INTEGER PRIMARY KEY, kind TEXT, last REAL, ended INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS seat(key TEXT PRIMARY KEY, talk INTEGER, side INTEGER, lang TEXT, who TEXT);
            CREATE TABLE IF NOT EXISTS invite(key TEXT PRIMARY KEY, talk INTEGER, lang TEXT, host TEXT);
            CREATE TABLE IF NOT EXISTS said(id INTEGER PRIMARY KEY, talk INTEGER, side INTEGER, line INTEGER, pin TEXT, at REAL);
            CREATE INDEX IF NOT EXISTS said_talk ON said(talk);
            CREATE TABLE IF NOT EXISTS apart(a TEXT, b TEXT, PRIMARY KEY(a, b));
            CREATE TABLE IF NOT EXISTS report(against TEXT, by TEXT, lines TEXT, at REAL, PRIMARY KEY(against, by));''')
        self.cond = threading.Condition(threading.RLock())
        self.waiting = {}   # who -> [language, last asked, seat once found]
        self.seen = {}      # (talk, side) -> last asked
        self.sent = defaultdict(deque)

    # sitting down

    def _talk(self, kind):
        return self.db.execute('INSERT INTO talk(kind, last) VALUES(?,?)', (kind, self.clock())).lastrowid

    def _seat(self, talk, side, lang, who=''):
        token = secrets.token_urlsafe(18)
        self.db.execute('INSERT INTO seat VALUES(?,?,?,?,?)', (digest(token), talk, side, lang, who))
        return token

    @staticmethod
    def _pair(mine, theirs):
        if mine not in LANGS or theirs not in LANGS or mine == theirs:
            raise Refused('two_languages')

    def friend(self, mine, theirs):
        self._pair(mine, theirs)
        with self.cond:
            talk = self._talk('friend')
            seat, invite = self._seat(talk, 0, mine), secrets.token_urlsafe(18)
            self.db.execute('INSERT INTO invite VALUES(?,?,?,?)', (digest(invite), talk, theirs, mine))
            self.db.commit()
            return {'seat': seat, 'invite': invite}

    def shelf(self, mine, theirs):
        self._pair(mine, theirs)
        with self.cond:
            talk = self._talk('shelf')
            seat = self._seat(talk, 0, mine)
            self._seat(talk, 1, theirs)
            hello, _ = self.lib.find('Good evening. How do you do?', mine, theirs, gentle=True, n=8)
            self._put(talk, 1, secrets.choice(hello), None)
            self.db.commit()
            return {'seat': seat}

    def invitation(self, invite):
        row = self.db.execute('SELECT talk, lang, host FROM invite WHERE key=?', (digest(invite),)).fetchone()
        if not row:
            raise Refused('no_invite')
        return row

    def join(self, invite):
        with self.cond:
            talk, lang, _ = self.invitation(invite)
            seat = self._seat(talk, 1, lang)
            self.db.execute('DELETE FROM invite WHERE key=?', (digest(invite),))
            self.db.commit()
            self.cond.notify_all()
            return {'seat': seat}

    def wait(self, who, mine):
        """Ask again every few seconds; the answer has a seat once somebody of another language waits too."""
        if mine not in LANGS or not re.fullmatch(r'[\w-]{16,40}', str(who)):
            raise Refused('two_languages')
        me, now = digest(who), self.clock()
        with self.cond:
            if self.db.execute('SELECT count(*) FROM report WHERE against=?', (me,)).fetchone()[0] >= REPORTS_TO_BAR:
                raise Refused('barred')
            for k in [k for k, w in self.waiting.items() if now - w[1] > 12]:
                del self.waiting[k]
            mark = self.waiting.setdefault(me, [mine, now, None])
            if mark[2]:
                del self.waiting[me]
                return {'seat': mark[2]}
            mark[:2] = mine, now
            for other, w in self.waiting.items():
                if other != me and w[0] != mine and not w[2] and not self._apart(me, other):
                    talk = self._talk('stranger')
                    w[2] = self._seat(talk, 0, w[0], other)
                    seat = self._seat(talk, 1, mine, me)
                    del self.waiting[me]
                    self.db.commit()
                    return {'seat': seat}
            return {'waiting': len(self.waiting) - 1}

    def _apart(self, a, b):
        return self.db.execute('SELECT 1 FROM apart WHERE a=? AND b=?', (min(a, b), max(a, b))).fetchone()

    # at the table

    def at(self, seat):
        row = self.db.execute('''SELECT s.talk, s.side, s.lang, t.kind, t.ended,
            coalesce((SELECT lang FROM seat WHERE talk=s.talk AND side=1-s.side), (SELECT lang FROM invite WHERE talk=s.talk))
            FROM seat s JOIN talk t ON t.id=s.talk WHERE s.key=?''', (digest(seat),)).fetchone()
        if not row:
            raise Refused('no_table')
        return dict(zip(('talk', 'side', 'mine', 'kind', 'ended', 'theirs'), row))

    def _put(self, talk, side, line, pin):
        now = self.clock()
        self.db.execute('INSERT INTO said(talk, side, line, pin, at) VALUES(?,?,?,?,?)', (talk, side, line, pin, now))
        self.db.execute('UPDATE talk SET last=? WHERE id=?', (now, talk))

    def say(self, seat, line, pin=None):
        with self.cond:
            t = self.at(seat)
            if t['ended']:
                raise Refused('ended')
            if not self.lib.allowed(line, t['mine'], t['theirs'], t['kind'] == 'stranger'):
                raise Refused('no_line')
            if pin is not None and (t['kind'] != 'friend' or not re.fullmatch(r'\d{4}-\d\d-\d\d|(\d{4}-\d\d-\d\d)?T\d\d:\d\d', str(pin))):
                raise Refused('no_pin')
            recent, now = self.sent[t['talk'], t['side']], self.clock()
            while recent and now - recent[0] > 60:
                recent.popleft()
            if len(recent) >= PER_MINUTE:
                raise Refused('slowly')
            if self.db.execute('SELECT count(*) FROM said WHERE talk=?', (t['talk'],)).fetchone()[0] >= MOST_LINES:
                raise Refused('full')
            recent.append(now)
            self._put(t['talk'], t['side'], line, pin)
            if t['kind'] == 'shelf':
                back = self._shelf_answers(t, line)
                if back is not None:
                    self._put(t['talk'], 1, back, None)
            self.db.commit()
            self.cond.notify_all()

    def _shelf_answers(self, t, line):
        used = {r[0] for r in self.db.execute('SELECT line FROM said WHERE talk=?', (t['talk'],))}
        got = self.lib.answers(line, t['mine'], t['theirs'], True, used, n=3)
        return secrets.choice(got[:2]) if got else None

    def look(self, seat, after=0, patience=20):
        """What was said after a given line; waits a while for something new."""
        with self.cond:
            t = self.at(seat)
            self.seen[t['talk'], t['side']] = self.clock()
            seated = self._seated(t['talk'])
            rows = self._said(t['talk'], after)
            if not rows and not t['ended'] and patience:
                self.cond.wait(patience)
                t = self.at(seat)
                rows = self._said(t['talk'], after)
                seated = self._seated(t['talk'])
            return {'kind': t['kind'], 'mine': t['mine'], 'theirs': t['theirs'], 'ended': bool(t['ended']), 'seated': seated,
                    'here': t['kind'] == 'shelf' or self.clock() - self.seen.get((t['talk'], 1 - t['side']), 0) < 40,
                    'said': [{'n': n, 'me': side == t['side'], 'pin': pin, 'at': at, **self.lib.show(line, t['mine'], t['theirs'])}
                             for n, side, line, pin, at in rows]}

    def _seated(self, talk):
        return self.db.execute('SELECT count(*) FROM seat WHERE talk=?', (talk,)).fetchone()[0] == 2

    def _said(self, talk, after):
        return self.db.execute('SELECT id, side, line, pin, at FROM said WHERE talk=? AND id>? ORDER BY id', (talk, after)).fetchall()

    def answers(self, seat):
        with self.cond:
            t = self.at(seat)
            rows = self._said(t['talk'], 0)
        if not rows or rows[-1][1] == t['side']:
            return []
        used = {r[2] for r in rows}
        got = self.lib.answers(rows[-1][2], t['mine'], t['theirs'], t['kind'] != 'friend', used)
        return [self.lib.show(i, t['mine'], t['theirs']) for i in got]

    def leave(self, seat, report=False):
        """Strangers part for good; with a report the last lines are kept for whoever runs the site."""
        with self.cond:
            t = self.at(seat)
            if t['kind'] != 'stranger':
                raise Refused('no_table')
            who = dict(self.db.execute('SELECT side, who FROM seat WHERE talk=?', (t['talk'],)))
            me, other = who[t['side']], who[1 - t['side']]
            self.db.execute('INSERT OR IGNORE INTO apart VALUES(?,?)', (min(me, other), max(me, other)))
            if report:
                lines = [r[2] for r in self._said(t['talk'], 0) if r[1] != t['side']][-20:]
                self.db.execute('INSERT OR REPLACE INTO report VALUES(?,?,?,?)', (other, me, ' '.join(map(str, lines)), self.clock()))
            self.db.execute('UPDATE talk SET ended=1 WHERE id=?', (t['talk'],))
            self.db.commit()
            self.cond.notify_all()

    def tear(self, seat):
        """Throw the whole talk away, for both."""
        with self.cond:
            t = self.at(seat)
            self._drop(t['talk'])
            self.db.commit()
            self.cond.notify_all()

    def _drop(self, talk):
        for table in ('seat', 'said', 'invite'):
            self.db.execute(f'DELETE FROM {table} WHERE talk=?', (talk,))
        self.db.execute('DELETE FROM talk WHERE id=?', (talk,))

    def sweep(self):
        """Forget talks nobody has added to for a long time."""
        with self.cond:
            for kind, age in KEEP.items():
                for (talk,) in self.db.execute('SELECT id FROM talk WHERE kind=? AND last<?', (kind, self.clock() - age)).fetchall():
                    self._drop(talk)
            self.db.commit()
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if now - v < 3600}
            self.sent = defaultdict(deque, {k: v for k, v in self.sent.items() if v and now - v[-1] < 60})

    def reports(self):
        return self.db.execute('SELECT against, by, lines, at FROM report ORDER BY against, at').fetchall()
