import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import server


class API(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        games = root / 'games'; games.mkdir()
        self.game = games / 'ATRI'; self.game.mkdir()
        (self.game / 'gameconfig.txt').write_text('gametitle,测试\\n移植\n', encoding='utf-8')
        (self.game / 'save').mkdir(); (self.game / 'save' / 'old.csav').write_bytes(b'original')
        (self.game / 'video').mkdir(); (self.game / 'video' / 'op.mp4').write_bytes(b'12345678')
        self.patch = mock.patch.multiple(server, GAMES=games, DATA=root / 'data')
        self.patch.start(); self.addCleanup(self.patch.stop)
        self.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        th = threading.Thread(target=self.httpd.serve_forever, daemon=True); th.start()
        self.addCleanup(self.httpd.server_close); self.addCleanup(self.httpd.shutdown)
        self.gid = hashlib.sha256(b'ATRI').hexdigest()[:24]
        self.base = '/api/games/' + self.gid + '/'

    def req(self, url, method='GET', data=None, headers=None):
        con = http.client.HTTPConnection(*self.httpd.server_address, timeout=10)
        try:
            con.request(method, url, data, headers or {})
            res = con.getresponse(); return res.status, res.read(), dict(res.getheaders())
        finally: con.close()

    def test_refresh_and_manifest(self):
        def listing(): return json.loads(self.req('/api/games')[1])
        self.assertEqual(listing()[0]['name'], '测试')
        d=self.game.parent/'Game2'; d.mkdir(); (d/'gameconfig.txt').touch()
        self.assertEqual(len(listing()), 2)
        m=json.loads(self.req(self.base+'manifest')[1]); self.assertEqual(m['saves'], [])
        self.assertEqual([a['path'] for a in m['assets']], ['gameconfig.txt'])

    def test_about_reports_read_only_package_version(self):
        manifest = dict(line.split('=', 1) for line in server.MANIFEST.read_text('utf8').splitlines())
        status, body, _ = self.req('/api/about')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {'version': manifest['version']})
        self.assertEqual(self.req('/api/about', 'PUT')[0], 405)

    def test_unlock_resets_password_and_blocks_external_access_until_removed(self):
        def update(**policy):
            return self.req('/api/access', 'PUT', json.dumps(policy), {'X-Pymoroost': 'settings'})[0]

        def login(password):
            return self.req('/api/login', 'POST', f'password={password}')

        self.assertEqual(update(enabled=True, password='old-pass'), 200)
        login_page = self.req('/')
        self.assertEqual(login_page[0], 401)
        self.assertIn('忘记密码？'.encode(), login_page[1])
        self.assertEqual(self.req('/api/about')[0], 401)
        old_cookie = login('old-pass')[2]['Set-Cookie'].split(';')[0]
        self.assertEqual(self.req('/api/about', headers={'Cookie': old_cookie})[0], 200)

        marker = self.game.parent / 'unlock'
        marker.mkdir()
        (self.game / 'unlock').touch()
        self.assertEqual(self.req('/')[0], 401)  # Not a file at the library root.
        marker.rmdir()
        marker.touch()
        self.assertEqual(self.req('/', headers={'Host': 'public.example'})[0], 403)
        self.assertEqual(self.req('/')[0], 200)
        self.assertEqual(login('old-pass')[0], 303)  # A stale login form can still proceed over LAN.
        status = json.loads(self.req('/api/access')[1])
        self.assertEqual(status, {'enabled': False, 'protected': False, 'recovery': True})
        self.assertEqual(json.loads((server.DATA / 'access.json').read_text('utf8')), {'enabled': False})
        self.assertEqual(update(enabled=True, password='new-pass'), 409)
        self.assertEqual(update(enabled=True, confirmNoPassword=True), 409)
        self.assertTrue(marker.is_file())

        marker.unlink()
        self.assertEqual(json.loads(self.req('/api/access')[1]),
                         {'enabled': False, 'protected': False, 'recovery': False})
        self.assertEqual(update(enabled=True, password='new-pass'), 200)
        self.assertEqual(self.req('/', headers={'Cookie': old_cookie})[0], 401)
        self.assertEqual(login('old-pass')[0], 401)
        self.assertIn('Set-Cookie', login('new-pass')[2])

    def test_persist_isolated_slots(self):
        for n, content in [('save-01.csav',b'slot 1'),('save-02.csav',b'slot 2'),('global.csav',b'CG'),('config.csav',b'cfg')]:
            self.assertEqual(self.req(self.base+'saves/'+n,'PUT',content,{'X-Pymoroost':'save'})[0],200)
            self.assertEqual(self.req(self.base+'saves/'+n)[1],content)
        self.assertEqual(len(json.loads(self.req(self.base+'manifest')[1])['saves']),4)
        self.assertEqual((self.game/'save'/'old.csav').read_bytes(),b'original')
        self.assertFalse((self.game/'save'/'save-01.csav').exists())

    def test_range(self):
        status, body, hdr = self.req(self.base+'movie/op',headers={'Range':'bytes=2-4'})
        self.assertEqual((status,body,hdr['Content-Range']), (206,b'345','bytes 2-4/8'))
        self.assertEqual(self.req(self.base+'movie/OP',headers={'Range':'bytes=-2'})[1],b'78')
        self.assertEqual(self.req(self.base+'movie/op',headers={'Range':'bytes=9-'})[0],416)

    def test_reject_bad_writes_and_paths(self):
        self.assertEqual(self.req(self.base+'saves/a.csav','PUT',b'bad')[0],400)
        self.assertEqual(self.req(self.base+'saves/%2e%2e%2fsecret.csav','PUT',b'bad',{'X-Pymoroost':'save'})[0],400)
        self.assertNotEqual(self.req(self.base+'assets/%2e%2e/PLAN.md')[0],200)
        self.assertNotEqual(self.req(self.base+'assets/save/old.csav')[0],200)
        with mock.patch.object(server,'atomic',side_effect=PermissionError('test read-only disk')):
            self.assertEqual(self.req(self.base+'saves/a.csav','PUT',b'data',{'X-Pymoroost':'save'})[0],500)

if __name__ == '__main__': unittest.main()
