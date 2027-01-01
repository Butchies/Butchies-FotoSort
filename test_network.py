"""Echte Windows-Freigabe und verbundenes Netzlaufwerk (braucht Admin-Rechte, sonst übersprungen)."""
import os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from PIL import Image
import desktop

SHARE = 'Fotosort Test'
DRIVE = 'T:'


def run(*args):
    return subprocess.run(args, capture_output=True).returncode == 0


@unittest.skipUnless(os.name == 'nt', 'nur Windows')
class TestNetwork(unittest.TestCase):
    def check(self, base):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d)
            with patch.object(desktop, 'CONFIG', local/'preferences.json'), patch.object(desktop, 'window', Mock(), create=True):
                source, dest = base+r'\Fotos', base+r'\Sortiert'
                app = desktop.Studio()
                result = app.scan(source, dest, True, False)
                self.assertIn('1 neu', result)
                self.assertNotIn('error', app.destination(dest))
                result = app.export([[0, 'Jena', '14.06.2024']], {}, 0)
                self.assertIn('1 kopiert', result)
                self.assertTrue((Path(dest)/'Jena'/'14.06.2024'/'Bild.jpg').is_file())
                again = desktop.Studio()
                again.init()
                again.restore_library()
                self.assertTrue(again.photo(0).startswith('data:image/jpeg'))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name).resolve()
        (root/'Fotos'/'Unter Ordner').mkdir(parents=True)
        (root/'Sortiert').mkdir()
        Image.new('RGB', (480, 320)).save(root/'Fotos'/'Unter Ordner'/'Bild.jpg')
        if not run('net', 'share', f'{SHARE}={root}', f'/grant:{os.environ["USERNAME"]},full'):
            self.tmp.cleanup()
            self.skipTest('Freigabe nicht anlegbar (keine Admin-Rechte)')

    def tearDown(self):
        run('net', 'use', DRIVE, '/delete', '/y')
        run('net', 'share', SHARE, '/delete', '/y')
        self.tmp.cleanup()

    def test_unc(self):
        self.check('\\\\localhost\\'+SHARE)

    def test_share_list(self):
        found = desktop.Studio().shares(r'\\localhost')
        self.assertIn('\\\\localhost\\'+SHARE, found['paths'])
        self.assertIsNone(desktop.Studio().shares('\\\\localhost\\'+SHARE))
        self.assertIsNone(desktop.Studio().shares(r'C:\Fotos'))

    def test_mapped_drive(self):
        self.assertTrue(run('net', 'use', DRIVE, '\\\\localhost\\'+SHARE))
        self.check(DRIVE)
