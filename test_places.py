import tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from PIL import Image
from PIL.TiffImagePlugin import IFDRational
import desktop, places

JENA = '(50.0, 55.0, 38.0) N (11.0, 35.0, 11.0) E'


class TestPlaces(unittest.TestCase):
    def test_coordinates(self):
        lat, lon = places.coordinates(JENA)
        self.assertAlmostEqual(lat, 50.927, 2)
        self.assertAlmostEqual(lon, 11.586, 2)
        self.assertIsNone(places.coordinates(''))
        self.assertIsNone(places.coordinates('(0.0, 0.0, 0.0) N (0.0, 0.0, 0.0) E'))

    def test_date_fallback(self):
        self.assertEqual(desktop.media_day(Path('IMG_20260910_102030.jpg')), '10.09.2026')
        self.assertEqual(desktop.media_day(Path('02.01.2026/a.jpg')), '02.01.2026')
        self.assertEqual(desktop.media_day(Path('31.02.2026/a.jpg')), '')
        self.assertEqual(desktop.media_day(Path('01.02.2026 - 03.02.2026/a.jpg')), '')

    def test_once(self):
        self.check_lookup(True)

    def test_photo_gets_city(self):
        self.check_lookup(False)

    def check_lookup(self,once):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            exif = Image.Exif()
            exif[34853] = {1: 'N', 2: tuple(map(IFDRational, (50, 55, 38))),
                           3: 'E', 4: tuple(map(IFDRational, (11, 35, 11)))}
            Image.new('RGB', (64, 64)).save(root/'F'/'a.jpg', exif=exif)
            with patch.object(desktop, 'CONFIG', root/'preferences.json'), patch.object(desktop, 'window', Mock(), create=True), \
                    patch.object(places, 'lookup', return_value='Jena') as lookup:
                app = desktop.Studio()
                app.scan(str(root/'F'), '', True, False)
                self.assertEqual(app.locate(), '')
                lookup.assert_not_called()
                if once:
                    self.assertEqual(app.locate([]),'')
                    lookup.assert_not_called()
                    self.assertEqual(app.locate([0]), '1 Orte aus GPS ergänzt')
                    self.assertFalse(app._prefs['online'])
                else:
                    app.preferences(False,False,0,210,True,'contain',True)
                    self.assertEqual(app.locate(), '1 Orte aus GPS ergänzt')
                self.assertEqual(app.locate(), '')
                self.assertEqual(lookup.call_count, 1)
                self.assertIn('setCity(0, "Jena")'.replace(', ', ','), [c.args[0] for c in desktop.window.evaluate_js.call_args_list])

    def test_response(self):
        import io
        opener = Mock(return_value=io.BytesIO(b'{"address":{"city":"Jena"}}'))
        self.assertEqual(places.lookup(50.927, 11.586, opener), 'Jena')
