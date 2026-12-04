"""Loopback report workbench with no remote file access or shell execution."""
import argparse
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlsplit

from workflow import run

ROOT = Path(__file__).resolve().parent


def create_server(port=0):
    csrf = secrets.token_urlsafe(32)
    config = json.loads((ROOT / 'ui.json').read_text())

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, payload, content_type='application/json; charset=utf-8'):
            body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, {'error': 'Host denied'})
            path = urlsplit(self.path).path
            if path == '/example':
                return self.reply(200, json.loads((ROOT / 'example.json').read_text()))
            if path == '/':
                from html import escape
                html = (ROOT / 'index.html').read_text()
                for key, value in {**config, 'CSRF': csrf}.items():
                    html = html.replace('__' + key + '__', escape(str(value), quote=True))
                return self.reply(200, html.encode(), 'text/html; charset=utf-8')
            if path in ('/app.js', '/style.css'):
                content_type = 'text/javascript' if path.endswith('.js') else 'text/css'
                return self.reply(200, (ROOT / path[1:]).read_bytes(), content_type + '; charset=utf-8')
            self.reply(404, {'error': 'Not found'})

        def do_POST(self):
            if not self.valid_host() or urlsplit(self.path).path != '/analyze':
                return self.reply(403, {'error': 'Request denied'})
            origin = self.headers.get('Origin')
            if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'):
                return self.reply(403, {'error': 'Origin denied'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 1 <= size <= 2000000 or self.headers.get('Transfer-Encoding'):
                    raise ValueError('Request must be between 1 byte and 2 MB')
                body = self.rfile.read(size)
                content_type = self.headers.get('Content-Type', '').split(';')[0]
                if content_type == 'application/json':
                    token = self.headers.get('X-CSRF-Token', '')
                    payload = json.loads(body)
                elif content_type == 'application/x-www-form-urlencoded':
                    fields = parse_qs(body.decode())
                    token = fields.get('csrf', [''])[0]
                    payload = json.loads(fields.get('payload', [''])[0])
                else:
                    raise ValueError('JSON input required')
                if not hmac.compare_digest(token, csrf):
                    return self.reply(403, {'error': 'Reload the page and retry'})
                if not isinstance(payload, dict):
                    raise ValueError('Input must be a JSON object')
                result = run(payload)
            except (ValueError, TypeError, KeyError, UnicodeError, OverflowError) as error:
                return self.reply(400, {'error': f'Invalid input: {error}'})
            self.reply(200, result)

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(10)
            return connection, address

    return Server(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8812)
    args = parser.parse_args()
    server = create_server(args.port)
    print(f'Open http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
