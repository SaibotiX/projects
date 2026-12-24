"""The web server: serves web/ and answers the page's questions under /api/."""
import json
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from library import LANGS, Library
from tables import Refused, Tables

HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.txt': 'text/plain; charset=utf-8'}
FINDS_PER_SECOND = 15
TABLES_PER_MINUTE = 60


class Limit:
    """At most so many in a stretch of time, for everybody together: the server sees no addresses it could trust."""

    def __init__(self, most, seconds):
        self.most, self.seconds, self.times, self.lock = most, seconds, deque(), threading.Lock()

    def take(self):
        now = time.monotonic()
        with self.lock:
            while self.times and now - self.times[0] > self.seconds:
                self.times.popleft()
            if len(self.times) >= self.most:
                raise Refused('busy')
            self.times.append(now)


def make(library, tables, port, hosts=()):
    files = {}
    for folder, _, names in os.walk(f'{HERE}/web'):
        for name in names:
            path = os.path.join(folder, name)
            files['/' + os.path.relpath(path, f'{HERE}/web').replace(os.sep, '/')] = path
    files['/'] = files['/index.html']
    good_hosts = {f'127.0.0.1:{port}', f'localhost:{port}', *hosts}
    finds, sits = Limit(FINDS_PER_SECOND, 1), Limit(TABLES_PER_MINUTE, 60)

    def find(q):
        finds.take()
        say, mine, theirs = str(q.get('say', ''))[:300], q.get('mine'), q.get('theirs')
        gentle = False
        if q.get('seat'):
            t = tables.at(q['seat'])
            mine, theirs, gentle = t['mine'], t['theirs'], t['kind'] == 'stranger'
        if mine not in LANGS or theirs not in LANGS or mine == theirs:
            raise Refused('two_languages')
        if not say.strip():
            raise Refused('say_something')
        skip = min(max(int(q.get('skip', 0)), 0), 60)
        got, near = library.find(say, mine, theirs, gentle, 6, skip)
        return {'near': near, 'lines': [library.show(i, mine, theirs) for i in got]}

    def page(q):
        if not library.allowed(q.get('line'), *(q.get(k) if q.get(k) in LANGS else 'en' for k in ('mine', 'theirs')), False):
            raise Refused('no_line')
        return library.page(q['line'], q['mine'], q['theirs'])

    def sit(make_table):
        def run(q):
            sits.take()
            return make_table(q)
        return run

    def invitation(q):
        _, lang, host = tables.invitation(q.get('invite'))
        return {'mine': lang, 'theirs': host}

    calls = {
        'find': find,
        'page': page,
        'friend': sit(lambda q: tables.friend(q.get('mine'), q.get('theirs'))),
        'shelf': sit(lambda q: tables.shelf(q.get('mine'), q.get('theirs'))),
        'invitation': invitation,
        'join': lambda q: tables.join(q.get('invite')),
        'wait': lambda q: tables.wait(q.get('who'), q.get('mine')),
        'look': lambda q: tables.look(q.get('seat'), int(q.get('after', 0)), 20 if q.get('patient') else 0),
        'say': lambda q: tables.say(q.get('seat'), q.get('line'), q.get('pin')) or {},
        'answers': lambda q: {'lines': tables.answers(q.get('seat'))},
        'leave': lambda q: tables.leave(q.get('seat'), q.get('report') is True) or {},
        'tear': lambda q: tables.tear(q.get('seat')) or {},
    }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        timeout = 60
        server_version, sys_version = 'web', ''

        def log_message(self, *args):
            pass  # no record of who asked for what

        def reply(self, code, body, kind='application/json', keep=False):
            self.send_response(code)
            for k, v in {'Content-Type': kind, 'Content-Length': len(body), 'X-Content-Type-Options': 'nosniff',
                         'Referrer-Policy': 'no-referrer', 'Cache-Control': 'max-age=86400' if keep else 'no-store',
                         'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                         "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}.items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = files.get(self.path.split('?')[0])
            if self.headers.get('Host') not in good_hosts or not path:
                return self.reply(404, b'There is nothing here.', 'text/plain; charset=utf-8')
            with open(path, 'rb') as f:
                self.reply(200, f.read(), TYPES[os.path.splitext(path)[1]], keep='/fonts/' in path)

        def do_POST(self):
            size = self.headers.get('Content-Length', '')
            if not size.isdigit() or int(size) > 4000:
                self.close_connection = True
                return self.reply(413, b'{"error":"too_big"}')
            raw = self.rfile.read(int(size))
            call = calls.get(self.path.removeprefix('/api/')) if self.path.startswith('/api/') else None
            if self.headers.get('Host') not in good_hosts or self.headers.get('Content-Type') != 'application/json' or not call:
                return self.reply(404, b'{"error":"unknown"}')
            try:
                q = json.loads(raw)
                if not isinstance(q, dict):
                    raise ValueError
                code, out = 200, call(q)
            except Refused as e:
                code, out = 409, {'error': str(e)}
            except (ValueError, TypeError):
                code, out = 400, {'error': 'unknown'}
            self.reply(code, json.dumps(out, ensure_ascii=False).encode())

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            import sys
            if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
                super().handle_error(request, client_address)

    return Server(('127.0.0.1', port), Handler)
