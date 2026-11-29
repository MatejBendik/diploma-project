"""Synthetic two-service AIS; SQLite belongs to the database service, not the backend."""
import json
import os
import sqlite3
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROLE = os.environ.get('ROLE', 'backend')
MODE = os.environ.get('FIXTURE_MODE', 'normal')
PASSWORD = os.environ.get('TEST_PASSWORD', 'local-fixture-password')
LOCK = threading.Lock()
READS = 0

if ROLE == 'database':
    os.makedirs('/data', exist_ok=True)
    with sqlite3.connect('/data/fixture.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS courses (id INTEGER PRIMARY KEY, code TEXT, name TEXT)')
        if db.execute('SELECT COUNT(*) FROM courses').fetchone()[0] == 0:
            db.executemany('INSERT INTO courses VALUES (?, ?, ?)',
                           [(i, f'PILOT{i:03}', f'Predmet {i}') for i in range(1, int(os.environ.get('COURSE_COUNT', '5')) + 1)])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, body, headers=None):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def database(self, path):
        with urllib.request.urlopen('http://database:8080' + path, timeout=1) as response:
            return json.load(response)

    def do_GET(self):
        global READS
        if ROLE == 'database':
            with sqlite3.connect('/data/fixture.sqlite') as db:
                if self.path == '/ready':
                    db.execute('SELECT COUNT(*) FROM courses').fetchone()
                    return self.send(200, {'database': 'ready'})
                if self.path == '/courses':
                    return self.send(200, [dict(zip(('id', 'code', 'name'), row))
                                           for row in db.execute('SELECT id, code, name FROM courses')])
            return self.send(404, {})
        if self.path == '/health/ready':
            try:
                if MODE != 'lying-ready':
                    self.database('/ready')
                return self.send(200, {'status': 'ready', 'database': 'ready'})
            except (OSError, urllib.error.URLError):
                return self.send(503, {'status': 'not_ready', 'database': 'unavailable'})
        if self.path == '/api/courses':
            authorized = self.headers.get('Authorization') == 'Bearer fixture-token' or 'fixture_session=fixture-token' in self.headers.get('Cookie', '')
            if not authorized:
                return self.send(401, {})
            with LOCK:
                READS += 1
                count = READS
            if MODE == 'crash' and count > 12:
                os._exit(7)
            if MODE == 'rate-limit' and count > 25:
                return self.send(429, {'error': 'rate_limit'}, {'Retry-After': '60'})
            if MODE == 'bad-data':
                return self.send(200, [])
            if MODE == 'server-error' and count > 25:
                return self.send(500, {'error': 'synthetic_failure'})
            try:
                return self.send(200, self.database('/courses'))
            except (OSError, urllib.error.URLError):
                return self.send(503, {})
        return self.send(404, {})

    def do_POST(self):
        if ROLE != 'backend' or self.path != '/api/auth/login':
            return self.send(404, {})
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))))
        if MODE == 'bad-login' or body.get('password') != PASSWORD or body.get('email') not in ('student1@pilot.invalid', 'student2@pilot.invalid'):
            return self.send(401, {})
        if MODE == 'cookie':
            return self.send(200, {'authenticated': True}, {'Set-Cookie': 'fixture_session=fixture-token; Path=/; HttpOnly'})
        return self.send(200, {'token': 'fixture-token'})


ThreadingHTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
