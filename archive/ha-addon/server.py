#!/usr/bin/env python3
"""Car Inventory — tiny stdlib HTTP server for a Home Assistant App (Ingress)."""
import json, os, sys, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA_DIR   = os.environ.get('DATA_DIR', '/data')
SHARE_DIR  = os.environ.get('SHARE_DIR', '/share/car-inventory')
STATIC_DIR = os.path.abspath(os.environ.get('STATIC_DIR', os.path.dirname(os.path.abspath(__file__))))
PORT       = int(os.environ.get('PORT', '8099'))
DATA_FILE    = os.path.join(DATA_DIR, 'inventory.json')
DEFAULT_FILE = os.path.join(STATIC_DIR, 'inventory.default.json')

def is_valid(obj):
    return isinstance(obj, dict) and obj.get('version') == 1 and isinstance(obj.get('locations'), list)

def read_inventory():
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        obj = json.load(f)
    if not isinstance(obj.get('_rev'), int):
        obj['_rev'] = 0
    return obj

def write_inventory(obj):
    os.makedirs(DATA_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_FILE)                       # atomic
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    try:                                                 # best-effort readable mirror
        os.makedirs(SHARE_DIR, exist_ok=True)
        with open(os.path.join(SHARE_DIR, 'inventory.json'), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
    except Exception as e:
        sys.stderr.write(f'[warn] share mirror failed: {e}\n')

def bootstrap():
    if os.path.exists(DATA_FILE):
        return
    with open(DEFAULT_FILE, 'r', encoding='utf-8') as f:
        obj = json.load(f)
    if not isinstance(obj.get('_rev'), int):
        obj['_rev'] = 0
    write_inventory(obj)

class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code, obj, rev=None):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        if rev is not None:
            self.send_header('X-Revision', str(rev))
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path):
        if path in ('/', ''):
            path = '/index.html'
        full = os.path.normpath(os.path.join(STATIC_DIR, path.lstrip('/')))
        if not full.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full):
            self.send_error(404); return
        if full.endswith('.html'):
            ctype = 'text/html; charset=utf-8'
        elif full.endswith('.json'):
            ctype = 'application/json; charset=utf-8'
        elif full.endswith('.png'):
            ctype = 'image/png'
        else:
            ctype = 'application/octet-stream'
        with open(full, 'rb') as f:
            data = f.read()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/api/inventory':
            try:
                obj = read_inventory()
            except FileNotFoundError:
                self._send_json(404, {'error': 'not found'}); return
            self._send_json(200, obj, rev=obj['_rev']); return
        self._serve_static(path)

    def do_PUT(self):
        path = self.path.split('?', 1)[0]
        if path != '/api/inventory':
            self.send_error(404); return
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(length) if length else b''
        try:
            obj = json.loads(raw.decode('utf-8'))
        except Exception:
            self._send_json(400, {'error': 'bad json'}); return
        if not is_valid(obj):
            self._send_json(400, {'error': 'invalid inventory'}); return
        try:
            current_rev = read_inventory()['_rev']
        except FileNotFoundError:
            current_rev = 0
        client_rev = self.headers.get('X-Revision')
        if client_rev is not None and str(current_rev) != str(client_rev):
            self._send_json(409, {'error': 'revision conflict', 'current': current_rev}, rev=current_rev); return
        obj['_rev'] = current_rev + 1
        try:
            write_inventory(obj)
        except Exception as e:
            self._send_json(500, {'error': f'write failed: {e}'}); return
        self._send_json(200, {'ok': True, '_rev': obj['_rev']}, rev=obj['_rev'])

    def log_message(self, *args):
        pass

def main():
    bootstrap()
    httpd = ThreadingHTTPServer(('0.0.0.0', PORT), Handler)
    sys.stderr.write(f'Car Inventory server listening on :{PORT}\n')
    httpd.serve_forever()

if __name__ == '__main__':
    main()
