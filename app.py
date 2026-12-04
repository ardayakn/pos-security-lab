"""Local POS authorization case study. Generated demo credentials, isolated data."""
import argparse
from collections import defaultdict, deque
from contextlib import closing
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlsplit

from ledger import Ledger, Principal, Denied, Conflict

ROOT = Path(__file__).resolve().parent


class App:
    def __init__(self, database):
        self.ledger = Ledger(database)
        self.lock = threading.Lock()
        self.sessions = {}
        self.failures = defaultdict(deque)
        self.accounts = {}
        self.credentials = {}
        for name, tenant, role in [('alpha-manager', 'alpha', 'manager'),
                                   ('alpha-cashier', 'alpha', 'cashier'),
                                   ('beta-manager', 'beta', 'manager')]:
            password = secrets.token_urlsafe(18)
            salt = secrets.token_bytes(16)
            self.credentials[name] = password
            self.accounts[name] = (Principal(name, tenant, role), salt,
                                   self.password_hash(password, salt))
        with closing(self.ledger.connect()) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS audit(
                id TEXT PRIMARY KEY,time TEXT,account TEXT,tenant TEXT,
                action TEXT,result TEXT,details TEXT)''')
            db.commit()

    @staticmethod
    def password_hash(password, salt):
        return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 310000)

    def audit(self, principal, action, result, details=None):
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        with closing(self.ledger.connect()) as db, db:
            db.execute('INSERT INTO audit VALUES(?,?,?,?,?,?,?)',
                       (secrets.token_hex(12), stamp, principal.account,
                        principal.tenant, action, result, json.dumps(details or {})))

    def login(self, account, password):
        if not isinstance(account, str) or not isinstance(password, str) or len(account) > 100 or len(password) > 200:
            raise ValueError('invalid credentials')
        record = self.accounts.get(account)
        principal = record[0] if record else Principal('unknown', '', '')
        # Bound the limiter to the finite demo accounts, including one unknown bucket.
        bucket = account if record else 'unknown'
        with self.lock:
            attempts = self.failures[bucket]
            now = time.monotonic()
            while attempts and attempts[0] < now - 60:
                attempts.popleft()
            if len(attempts) >= 10:
                raise Denied('login rate limit; retry after one minute')
            salt = record[1] if record else b'fixed-dummy-salt!'
            expected = record[2] if record else bytes(32)
            valid = hmac.compare_digest(self.password_hash(password, salt), expected)
            if not record or not valid:
                attempts.append(now)
                self.audit(principal, 'login', 'failure')
                raise Denied('invalid credentials')
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (principal, now + 1800)
        self.audit(principal, 'login', 'success')
        return {'token': token, 'account': principal.account, 'tenant': principal.tenant,
                'role': principal.role, 'expires_in': 1800}

    def identity(self, header):
        scheme, _, token = header.partition(' ')
        with self.lock:
            session = self.sessions.get(token) if scheme.lower() == 'bearer' else None
            if session and session[1] <= time.monotonic():
                self.sessions.pop(token, None)
                session = None
        return session[0] if session else None

    def audit_rows(self, principal):
        if principal.role != 'manager':
            raise Denied('manager required')
        with closing(self.ledger.connect()) as db:
            rows = db.execute('SELECT id,time,account,tenant,action,result,details FROM audit WHERE tenant=? ORDER BY rowid', (principal.tenant,))
            return [dict(id=r[0], time=r[1], account=r[2], tenant=r[3], action=r[4],
                         result=r[5], **json.loads(r[6])) for r in rows]


def create_server(database, port=0):
    app = App(database)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def response(self, status, value, content_type='application/json; charset=utf-8'):
            body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ValueError('JSON body required')
            size = int(self.headers.get('Content-Length', '0'))
            if not 1 <= size <= 16384:
                raise ValueError('body must be between 1 and 16384 bytes')
            value = json.loads(self.rfile.read(size))
            if not isinstance(value, dict):
                raise ValueError('JSON object required')
            return value

        def handle_request(self):
            path = urlsplit(self.path).path
            if self.command == 'GET' and path in ('/', '/pos.js', '/style.css'):
                file = ROOT / ('pos.html' if path == '/' else path[1:])
                mime = {'/': 'text/html', '/pos.js': 'text/javascript', '/style.css': 'text/css'}[path]
                return self.response(200, file.read_bytes(), mime + '; charset=utf-8')
            if self.command == 'POST' and path == '/auth/login':
                body = self.body()
                if set(body) != {'account', 'password'}:
                    raise ValueError('account and password required')
                return self.response(200, app.login(body['account'], body['password']))
            principal = app.identity(self.headers.get('Authorization', ''))
            if principal is None:
                return self.response(401, {'error': 'authentication required'})
            if self.command == 'POST' and path == '/auth/logout':
                with app.lock:
                    app.sessions.pop(self.headers.get('Authorization', '').partition(' ')[2], None)
                app.audit(principal, 'logout', 'success')
                return self.response(200, {'logged_out': True})
            if path == '/sales' and self.command == 'GET':
                return self.response(200, {'sales': app.ledger.list_sales(principal)})
            if path == '/sales' and self.command == 'POST':
                body = self.body()
                if set(body) != {'id', 'amount_cents'}:
                    raise ValueError('id and amount_cents required')
                app.ledger.create_sale(principal, body['id'], body['amount_cents'])
                app.audit(principal, 'sale', 'success', {'sale_id': body['id']})
                return self.response(201, {'created': body['id']})
            if path == '/refunds' and self.command == 'POST':
                body = self.body()
                if set(body) != {'sale_id', 'amount_cents', 'request_id'}:
                    raise ValueError('sale_id, amount_cents and request_id required')
                try:
                    result = app.ledger.refund(principal, body['sale_id'], body['amount_cents'], body['request_id'])
                except (Denied, Conflict):
                    app.audit(principal, 'refund', 'denied')
                    raise
                app.audit(principal, 'refund', result, {'sale_id': body['sale_id']})
                return self.response(200, {'status': result})
            if path == '/export' and self.command == 'GET':
                rows = app.ledger.export(principal)
                app.audit(principal, 'export', 'success', {'records': len(rows)})
                return self.response(200, {'sales': rows})
            if path == '/audit' and self.command == 'GET':
                return self.response(200, {'events': app.audit_rows(principal)})
            self.response(404, {'error': 'not found'})

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            origin = self.headers.get('Origin')
            expected = f'http://127.0.0.1:{self.server.server_port}'
            if origin and origin != expected:
                return self.response(403, {'error': 'cross-origin request denied'})
            self.dispatch()

        def dispatch(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'):
                return self.response(403, {'error': 'host denied'})
            try:
                self.handle_request()
            except Denied as error:
                self.response(403, {'error': str(error)})
            except Conflict as error:
                self.response(409, {'error': str(error)})
            except (ValueError, KeyError, TypeError, UnicodeError):
                self.response(400, {'error': 'invalid request'})
            except sqlite3.IntegrityError:
                self.response(409, {'error': 'record already exists or violates a constraint'})

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(5)
            return connection, address

    return Server(('127.0.0.1', port), Handler), app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, default=ROOT / 'runtime.sqlite3')
    parser.add_argument('--port', type=int, default=8811)
    args = parser.parse_args()
    server, app = create_server(args.database, args.port)
    print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}', 'demo_accounts': app.credentials}, indent=2), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
