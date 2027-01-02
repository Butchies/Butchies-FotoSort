import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

import desktop


class TestStash(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.source = self.base/'Alte Erinnerungen'
        (self.source/'Urlaub'/'2020').mkdir(parents=True)
        for n, path in enumerate((self.source/'Urlaub'/'2020'/'a.jpg', self.source/'b.jpg', self.source/'c.jpg')):
            Image.new('RGB', (480, 320), (n*80, 0, 0)).save(path)
        self.win = Mock()
        for p in (patch.object(desktop, 'CONFIG', self.base/'preferences.json'),
                  patch.object(desktop, 'window', self.win, create=True),
                  patch.object(desktop, 'webview', Mock(), create=True)):
            p.start()
            self.addCleanup(p.stop)
        self.app = desktop.Studio()
        self.app.scan(str(self.source), '', True, False)
        self.ids = {p.name: i for i, (p, _) in enumerate(self.app._files)}
        box = [.1, .2, .3, .4]
        self.gid = self.app.manual_person(self.ids['a.jpg'], 'Anna', box)['faces'][0][0]
        self.app.manual_person(self.ids['b.jpg'], 'Anna', box)
        self.app.manual_person(self.ids['b.jpg'], 'Ben', [.65, .2, .3, .4])
        self.app.manual_person(self.ids['c.jpg'], 'Ben', box)
        self.original = (self.source/'Urlaub'/'2020'/'a.jpg').read_bytes()

    def test_move_and_back(self):
        target = self.source/'Alte Erinnerungen'
        self.assertEqual(target.name, 'Alte Erinnerungen')
        base = self.source/'Ausgeblendet'/'Personen'     # Quelle heißt selbst „Alte Erinnerungen“
        self.app.mute_person(self.gid)
        self.assertEqual(self.app.stash_info()['pending'], 2)
        self.win.create_confirmation_dialog.return_value = False
        self.assertTrue(self.app.stash_hidden()['cancelled'])
        self.assertTrue((self.source/'b.jpg').exists())
        self.win.create_confirmation_dialog.return_value = True
        result = self.app.stash_hidden()
        self.assertEqual(len(result['changed']), 2, result['message'])
        moved = base/'Anna'/'Urlaub'/'2020'/'a.jpg'
        self.assertEqual(moved.read_bytes(), self.original)
        self.assertTrue((base/'Anna'/'b.jpg').is_file())          # Gruppenbild
        self.assertTrue((self.source/'c.jpg').is_file())
        self.assertFalse((self.source/'b.jpg').exists())
        self.assertEqual(self.app.stash_info()['pending'], 0)
        self.assertIn('0 neu', self.app.scan(str(self.source), '', True, False))
        self.assertEqual(self.app.stash_info()['back'], 0)        # noch ausgeblendet
        self.app.mute_person(self.gid, False)
        self.assertEqual(len(self.app.stash_hidden(True)['changed']), 2)
        self.assertEqual((self.source/'Urlaub'/'2020'/'a.jpg').read_bytes(), self.original)
        self.assertTrue((self.source/'b.jpg').is_file())
        with self.app._db() as db:
            self.assertFalse(any('stash' in json.loads(d) for (d,) in db.execute('SELECT data FROM photos')))

    def test_own_base_and_rename(self):
        base = self.base/'Privat'
        base.mkdir()
        self.win.create_file_dialog.return_value = [str(base)]
        self.assertEqual(self.app.choose_stash()['base'], str(base))
        self.win.create_file_dialog.return_value = [str(self.source)]
        self.assertIn('error', self.app.choose_stash())
        (base/'Anna').mkdir()
        (base/'Anna'/'b.jpg').write_bytes(b'alt')
        self.app.hide_person('Anna', 'geheim')
        self.win.create_confirmation_dialog.return_value = True
        self.assertEqual(len(self.app.stash_hidden()['changed']), 2)
        self.assertEqual((base/'Anna'/'b.jpg').read_bytes(), b'alt')  # nie überschreiben
        self.assertTrue((base/'Anna'/'b (2).jpg').is_file())
        self.app.unlock('geheim')
        names = self.app.mute_person(self.gid, False)['names']
        self.assertEqual(self.app.stash_info()['back'], 0)        # Passwortsperre bleibt
        self.app.rename_profile(self.gid, names[str(self.gid)], 'Anne')
        self.assertEqual(self.app.stash_info()['back'], 0)
        self.app.unhide_person('Anne')
        self.assertEqual(self.app.stash_info()['back'], 2)


if __name__ == '__main__':
    unittest.main()
