import json, os, socket, subprocess, sys, tempfile, time, unittest
import urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.data = os.path.join(self.tmp, 'data')
        self.share = os.path.join(self.tmp, 'share')
        self.port = free_port()
        # Use a RELATIVE STATIC_DIR ('.') with cwd=HERE so static serving is
        # exercised against the relative-path case that server.py must normalize.
        env = dict(os.environ, DATA_DIR=self.data, SHARE_DIR=self.share,
                   STATIC_DIR='.', PORT=str(self.port))
        self.proc = subprocess.Popen([sys.executable, os.path.join(HERE, 'server.py')],
                                     env=env, cwd=HERE)
        self._wait_up()

    def tearDown(self):
        self.proc.terminate(); self.proc.wait(timeout=5)

    def _url(self, path): return f'http://127.0.0.1:{self.port}{path}'

    def _wait_up(self):
        for _ in range(50):
            try:
                urllib.request.urlopen(self._url('/api/inventory'), timeout=1); return
            except urllib.error.HTTPError:
                return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError('server did not start')

    def _get(self):
        r = urllib.request.urlopen(self._url('/api/inventory'))
        return json.loads(r.read()), r.headers.get('X-Revision')

    def test_bootstrap_empty_inventory(self):
        obj, rev = self._get()
        self.assertEqual(obj['version'], 1)
        self.assertEqual(obj['locations'], [])
        self.assertEqual(rev, '0')

    def test_serves_index_html(self):
        r = urllib.request.urlopen(self._url('/'))
        body = r.read().decode('utf-8', 'ignore')
        self.assertEqual(r.status, 200)
        self.assertIn('<html', body.lower())

    def _put(self, obj, rev=None):
        data = json.dumps(obj).encode('utf-8')
        req = urllib.request.Request(self._url('/api/inventory'), data=data, method='PUT')
        req.add_header('Content-Type', 'application/json')
        if rev is not None:
            req.add_header('X-Revision', str(rev))
        try:
            r = urllib.request.urlopen(req)
            return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_put_get_roundtrip_and_rev_bump(self):
        _, rev = self._get()
        payload = {'version': 1, 'car': {'model': 'x'}, 'meta': {},
                   'locations': [{'id': 'l1', 'name': 'A', 'children': [], 'items': []}]}
        code, res = self._put(payload, rev)
        self.assertEqual(code, 200)
        self.assertEqual(res['_rev'], 1)
        obj, rev2 = self._get()
        self.assertEqual(len(obj['locations']), 1)
        self.assertEqual(rev2, '1')

    def test_reject_bad_json(self):
        req = urllib.request.Request(self._url('/api/inventory'), data=b'{not json', method='PUT')
        req.add_header('Content-Type', 'application/json')
        try:
            urllib.request.urlopen(req); self.fail('expected 400')
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)

    def test_reject_invalid_structure(self):
        code, _ = self._put({'version': 2, 'locations': []}, 0)
        self.assertEqual(code, 400)

    def test_revision_conflict(self):
        _, rev = self._get()                 # rev '0'
        payload = {'version': 1, 'locations': []}
        self._put(payload, rev)              # -> rev 1
        code, res = self._put(payload, rev)  # stale rev 0 -> conflict
        self.assertEqual(code, 409)
        self.assertEqual(res['current'], 1)

    def test_persists_and_mirrors(self):
        _, rev = self._get()
        self._put({'version': 1, 'locations': [{'id': 'x', 'name': 'n', 'children': [], 'items': []}]}, rev)
        self.assertTrue(os.path.exists(os.path.join(self.data, 'inventory.json')))
        self.assertTrue(os.path.exists(os.path.join(self.share, 'inventory.json')))

if __name__ == '__main__':
    unittest.main()
