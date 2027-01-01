import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
import numpy as np
import desktop
from fotosort import Faces, duplicate_groups, looks_like_statue


def unit(*v):
    a = np.zeros(128, dtype='<f4')
    a[:len(v)] = v
    return a/np.linalg.norm(a)


class TestPeople(unittest.TestCase):
    def test_match(self):
        ai = Faces()
        box = (0, 0, 100, 100)
        self.assertEqual(ai.match(unit(1), .95, box, set()), 0)
        self.assertEqual(ai.match(unit(1, 1.5), .95, box, set()), 0)        # 0.55: gleiche Person
        self.assertEqual(ai.match(unit(0, 1), .95, box, set()), 0)          # über die gelernte Ansicht
        self.assertEqual(ai.match(unit(0, 0, 1), .95, box, set()), 1)
        self.assertIsNone(ai.match(unit(0, 0, 0, 1), .95, (0, 0, 20, 20), set()))
        ai.ignored = [unit(0, 0, 0, 0, 1)]
        self.assertIsNone(ai.match(unit(0, 0, 0, 0, 1), .95, box, set()))

    def test_merge_rules(self):
        samples = {0: [unit(1)], 1: [unit(1, .1)], 2: [unit(1, .5)], 3: [unit(0, 1)]}
        self.assertEqual(duplicate_groups(samples, {}, {(0, 2)})[1], 0)
        self.assertNotEqual(duplicate_groups(samples, {}, {(0, 2)}).get(2), 0)
        self.assertEqual(duplicate_groups(samples, {0: 'Anna', 1: 'Ben'}, set()).get(1), None)
        self.assertEqual(duplicate_groups(samples, {0: 'Anna', 3: 'anna'}, set())[3], 0)

    def test_statue(self):
        colorful = np.zeros((200, 200, 3), np.uint8)
        colorful[:] = (200, 80, 20)
        colorful[50:150, 50:150] = (160, 160, 160)
        self.assertTrue(looks_like_statue(colorful, (50, 50, 100, 100)))
        self.assertFalse(looks_like_statue(np.full((200, 200, 3), 160, np.uint8), (50, 50, 100, 100)))

    def test_library(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(desktop, 'CONFIG', Path(d)/'preferences.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                with app._db() as db:
                    for i in range(3):
                        db.execute('INSERT INTO photos VALUES (?,?,?)', (i, str(i), json.dumps(dict(faces=[[i, 0, 0, 9, 9]]))))
                        db.execute('INSERT INTO face_refs VALUES (?,?)', (i, unit(1, i*.1).tobytes()))
                app._files = [(Path(str(i)), {i}) for i in range(3)]
                self.assertEqual(app.merge_similar()['map'], {'1': 0, '2': 0})
                self.assertEqual(app._files[2][1], {0})
                self.assertEqual(app.annotate({'0': 'Anna'}, [])['names'], {'0': 'Anna'})
                self.assertEqual(app.ignore(0)['names'], {})
                self.assertEqual(app._files[0][1], set())
                with app._db() as db:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM face_ignored').fetchone()[0], 3)


class TestManage(unittest.TestCase):
    def test_trash_hide_rebuild(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            source = root/'Fotos'
            source.mkdir()
            Image.new('RGB', (480, 320)).save(source/'a.jpg')
            with patch.object(desktop, 'CONFIG', root/'preferences.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                app.scan(str(source), '', True, True)
                self.assertEqual(app.rebuild()['names'], {})
                self.assertTrue(app.hide_person('Anna', '12')['error'])
                self.assertEqual(app.hide_person('Anna', 'geheim'), {})
                self.assertTrue(app.unhide_person('Anna')['error'])
                self.assertFalse(app.unlock('falsch'))
                self.assertTrue(app.unlock('geheim'))
                self.assertEqual(app.unhide_person('Anna'), {})
                self.assertEqual(app.trash([0])['removed'], [0])
                self.assertTrue((source/'_FotoSort_Papierkorb'/'a.jpg').is_file())
                self.assertIn('0 neu', app.scan(str(source), '', True, False))


class TestOwnFolder(unittest.TestCase):
    def test_copy_without_place_or_date(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            (root/'Z').mkdir()
            Image.new('RGB', (64, 64)).save(root/'F'/'a.jpg')
            with patch.object(desktop, 'CONFIG', root/'p.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                app.scan(str(root/'F'), str(root/'Z'), True, False)
                app._files = [(app._files[0][0], {0})]
                self.assertIn('1 kopiert', app.export([[0, '', '']], {'0': 'Anna'}, 1))
                self.assertTrue((root/'Z'/'Anna'/'Ohne Ort'/'Ohne Datum'/'a.jpg').is_file())
                self.assertEqual(app.set_own_folder('Anna', True), {})
                self.assertEqual(app.own_folders(), ['anna'])
                app.set_own_folder('Anna', False)
                self.assertEqual(app.own_folders(), [])
