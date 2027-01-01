import tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, Mock
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import desktop, offline


def building(seed):
    """Viele eindeutige Formen als Ersatz für eine Fassade."""
    rng = np.random.default_rng(seed)
    image = Image.new('RGB', (800, 600), 'white')
    draw = ImageDraw.Draw(image)
    for _ in range(250):
        x, y = int(rng.integers(0, 760)), int(rng.integers(0, 560))
        draw.rectangle((x, y, x+int(rng.integers(5, 45)), y+int(rng.integers(5, 45))),
                       fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    return image


class TestOffline(unittest.TestCase):
    def test_same_building(self):
        known = offline.Buildings()
        known.add('Jena', offline.features(building(1)))
        known.add('Weimar', offline.features(building(2)))
        self.assertEqual(known.find(offline.features(building(2).rotate(8).crop((60, 40, 760, 560)))), 'Weimar')
        self.assertIsNone(known.find(offline.features(building(3))))

    def test_sign(self):
        image = Image.new('RGB', (900, 300), (240, 200, 0))
        font = ImageFont.load_default(size=110)
        ImageDraw.Draw(image).text((60, 70), 'Weimar', font=font, fill='black')
        self.assertEqual(offline.Signs().find(image)[0], 'Weimar')

    def test_time(self):
        refs = [(datetime(2020, 5, 1, 12), 'Jena')]
        self.assertEqual(offline.nearest_in_time(datetime(2020, 5, 1, 13), refs), 'Jena')
        self.assertIsNone(offline.nearest_in_time(datetime(2020, 5, 2, 13), refs))

    def test_app(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            building(5).save(root/'F'/'a.jpg')
            building(5).crop((40, 30, 780, 580)).save(root/'F'/'b.jpg')
            with patch.object(desktop, 'CONFIG', root/'p.json'), patch.object(desktop, 'window', Mock(), create=True):
                app = desktop.Studio()
                app.scan(str(root/'F'), '', True, False)
                ids = {p.name: i for i, (p, _) in enumerate(app._files)}
                app.annotate({}, [[ids['a.jpg'], 'Jena', '']])
                result = app.ai_places()
                self.assertEqual([(s['name'], s['city']) for s in result['suggestions']], [('b.jpg', 'Jena')])
                self.assertEqual(app.apply_places([ids['b.jpg']], []), {ids['b.jpg']: 'Jena'})

class TestEvidence(unittest.TestCase):
    def test_day(self):
        def at(hour):
            return datetime(2026, 12, 31, hour)
        refs = [(at(h), 'Jena') for h in (8, 9, 10)]
        self.assertEqual(offline.nearest_in_time(at(19), refs), 'Jena')
        refs.append((at(23), 'Weimar'))
        self.assertIsNone(offline.nearest_in_time(at(19), refs))
        self.assertIsNone(offline.nearest_in_time(datetime(2027, 1, 1), refs))
        self.assertIsNone(offline.nearest_in_time(at(10), refs+[(at(11), 'Erfurt')]))

    def test_sources(self):
        known = ('Jena', [50.9, 11.6], 'a.jpg')
        self.assertIsNone(offline.proposal(known, None, ('Weimar', []), None))
        result = offline.proposal(None, None, ('Jena', []), (known, 4, False))
        self.assertIsNone(result['geo'])
        self.assertIn('Ordner', result['why'])
        self.assertIn('Gleicher Tag', result['why'])
