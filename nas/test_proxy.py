"""Übernahme des Gezeiten-Zugangs mit echtem Apache und BusyBox-Shell wie auf dem NAS."""
import http.server
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APACHE = shutil.which('apache2') or '/usr/sbin/apache2'
HERE = Path(__file__).resolve().parent/'FotoSort'
MODULES = '/usr/lib/apache2/modules'


class Backend(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.reply(b'FotoSort-1 ' + self.path.encode())

    def do_POST(self):
        size = int(self.headers['Content-Length'])
        self.reply(str(len(self.rfile.read(size))).encode())

    def reply(self, body):
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(os.path.exists(APACHE) and shutil.which('busybox') and os.path.isdir(MODULES), 'Apache/BusyBox fehlt')
class ProxyTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.p = self.dir/'https-proxy'
        (self.p/'logs').mkdir(parents=True)
        (self.dir/'bin').mkdir()
        os.symlink(shutil.which('busybox'), self.dir/'bin'/'netstat')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost',
                        '-addext', 'subjectAltName=DNS:localhost', '-keyout', self.p/'k.pem', '-out', self.p/'c.pem'],
                       check=True, capture_output=True)
        load = ''.join(f'LoadModule {m}_module {MODULES}/mod_{m}.so\n'
                       for m in ('mpm_event', 'authz_core', 'proxy', 'proxy_http', 'ssl', 'headers'))
        self.main = self.p/'httpd-https.conf'
        self.main.write_text(f'''{load}ServerName localhost
PidFile "{self.p}/httpd.pid"
ErrorLog "{self.p}/logs/error.log"
Listen 18443
<VirtualHost *:18443>
    SSLEngine on
    SSLCertificateFile "{self.p}/c.pem"
    SSLCertificateKeyFile "{self.p}/k.pem"
    ProxyPass / http://127.0.0.1:8098/website/
</VirtualHost>
Include {self.p}/gezeiten.conf
''')
        (self.p/'gezeiten.conf').write_text(f'''Listen 8931
<VirtualHost *:8931>
    SSLEngine on
    SSLCertificateFile "{self.p}/c.pem"
    SSLCertificateKeyFile "{self.p}/k.pem"
    LimitRequestBody 8388608
    ProxyPass / http://127.0.0.1:8098/alt/
</VirtualHost>
''')
        (self.p/'start-https.sh').write_text(f'#!/bin/sh\n{APACHE} -f "{self.main}" -k start\n')
        self.env = dict(os.environ, PROXY_DIR=str(self.p), HTTPD=APACHE, WAIT='1', PATH=f"{self.dir}/bin:{os.environ['PATH']}")
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 8098), Backend)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        subprocess.run(['sh', self.p/'start-https.sh'], check=True)
        self.addCleanup(subprocess.run, [APACHE, '-f', str(self.main), '-k', 'stop'], capture_output=True)

    def run_script(self, name):
        return subprocess.run(['busybox', 'sh', HERE/name], env=self.env, capture_output=True, text=True, timeout=60)

    def get(self, url, data=None):
        context = ssl.create_default_context(cafile=str(self.p/'c.pem'))
        return urllib.request.urlopen(urllib.request.Request(url, data=data), context=context, timeout=20).read().decode()

    def test_takeover(self):
        result = self.run_script('enable-remote.sh')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('FERTIG', result.stdout)
        self.assertEqual(self.get('https://localhost:8931/fotosort/health'), 'FotoSort-1 /health')
        # größer als die alte 8-MB-Grenze
        self.assertEqual(self.get('https://localhost:8931/fotosort/upload', bytes(20*1024*1024)), str(20*1024*1024))
        with self.assertRaises(urllib.error.HTTPError):
            self.get('https://localhost:8931/')
        self.assertIn('/website/', self.get('https://localhost:18443/'))
        self.assertTrue((self.p/'gezeiten.conf.alt').is_file())
        self.assertNotIn('gezeiten', self.main.read_text())
        before = self.main.read_text()
        # zweiter Start ändert nichts, gestoppter Proxy wird wieder gestartet
        subprocess.run([APACHE, '-f', str(self.main), '-k', 'stop'], check=True)
        again = self.run_script('enable-remote.sh')
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(self.main.read_text(), before)
        self.assertIn('/website/', self.get('https://localhost:18443/'))
        self.assertEqual(self.run_script('disable-remote.sh').returncode, 0)
        self.assertNotIn('fotosort', self.main.read_text())

    def test_rollback(self):
        before = self.main.read_text()
        broken = self.dir/'httpd'
        broken.write_text('#!/bin/sh\n[ "$1" = -t ] && { echo kaputt;exit 1; }\nexit 0\n')
        broken.chmod(0o755)
        self.env['HTTPD'] = str(broken)
        result = self.run_script('enable-remote.sh')
        self.assertEqual(result.returncode, 1)
        self.assertIn('zurückgesetzt', result.stdout)
        self.assertEqual(self.main.read_text(), before)
        self.assertTrue((self.p/'gezeiten.conf').is_file())
        self.assertFalse((self.p/'fotosort.conf').exists())


if __name__ == '__main__':
    unittest.main()
