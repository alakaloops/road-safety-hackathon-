"""Real HTTP server: python -m server.app [--port 8080]. Serves dashboard + API.
Plain HTTP only: run behind TLS before any real use (PRD 9.1)."""
import argparse
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import security as sec
from .api import Api
from .store import Store, load_key

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
HEADERS = {  # PRD 9.1 security headers
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
}


def make_api():
    DATA.mkdir(exist_ok=True)
    store = Store(str(DATA / "firstsignal.db"), load_key(DATA / "fernet.key"))
    dfile = DATA / "operator.digest"
    if not dfile.exists():
        token = secrets.token_urlsafe(24)
        dfile.write_text(sec.digest_token(token))  # only the digest is stored
        print(f"\n  OPERATOR TOKEN (shown once, paste into the dashboard): {token}\n")
    return Api(store, time.time, operator_digest=dfile.read_text().strip())


def handler(api):
    class H(BaseHTTPRequestHandler):
        def _send(self, status, body, ctype="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _do(self, method):
            import json
            path = self.path.split("?")[0]
            if method == "GET" and path in ("/", "/dashboard.html"):
                return self._send(200, (ROOT / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
            n = int(self.headers.get("Content-Length") or 0)
            if n > api.cfg["limits"]["max_body_bytes"]:
                return self._send(413, b'{"error":"body too large"}')
            st, data = api.handle(method, path, dict(self.headers), self.rfile.read(n) if n else b"")
            self._send(st, json.dumps(data).encode())

        def do_GET(self): self._do("GET")
        def do_POST(self): self._do("POST")
        def log_message(self, fmt, *a): print("[req]", self.command, self.path.split("?")[0], a[1] if len(a) > 1 else "")
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    api = make_api()

    last = [0.0]

    def loop():
        while True:
            api.engine.tick()
            if time.time() - last[0] > 3600:
                last[0] = time.time()
                print("[purge]", api.engine.purge())
            time.sleep(1)
    threading.Thread(target=loop, daemon=True).start()
    print(f"FirstSignal server on http://{a.host}:{a.port}  (ALL DISPATCH SIMULATED)")
    ThreadingHTTPServer((a.host, a.port), handler(api)).serve_forever()


if __name__ == "__main__":
    main()
