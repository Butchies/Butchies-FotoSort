import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from PIL import Image
import desktop, exifgps, places


def sample(path, exif=True):
    data = Image.Exif()
    if exif:
        data[271] = 'Kamera'
        data.get_ifd(34665)[36867] = '2019:05:04 12:30:00'
    Image.new('RGB', (64, 48), 'red').save(path, exif=data) if exif else Image.new('RGB', (64, 48), 'red').save(path)


class TestGps(unittest.TestCase):
    def test_write_keeps_everything(self):
        for has_exif in (True, False):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d)/'a.jpg'
                sample(path, has_exif)
                os.utime(path, (1_500_000_000, 1_500_000_000))
                old = path.read_bytes()
                exifgps.write_gps(path, 50.927, -11.586)
                new = path.read_bytes()
                self.assertEqual(old[old.index(b'\xff\xda'):], new[new.index(b'\xff\xda'):])
                self.assertEqual(path.stat().st_mtime, 1_500_000_000)
                with Image.open(path) as im:
                    ex = im.getexif()
                    if has_exif:
                        self.assertEqual(ex[271], 'Kamera')
                        self.assertEqual(ex.get_ifd(34665)[36867], '2019:05:04 12:30:00')
                lat, lon = places.coordinates(desktop.metadata(path)[1])
                self.assertAlmostEqual(lat, 50.927, 4)
                self.assertAlmostEqual(lon, -11.586, 4)
                self.assertRaises(ValueError, exifgps.write_gps, path, 1, 1)

    def test_app(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root/'F').mkdir()
            sample(root/'F'/'a.jpg')
            with patch.object(desktop, 'CONFIG', root/'p.json'), patch.object(desktop, 'window', Mock(), create=True), \
                    patch.object(places, 'find', return_value=(50.927, 11.586)):
                app = desktop.Studio()
                app.scan(str(root/'F'), '', True, False)
                self.assertTrue(app.add_gps([0])['error'])
                app.annotate({}, [[0, 'Jena', '04.05.2019']])
                self.assertTrue(app.add_gps([0])['error'])
                places.find.assert_not_called()
                app.preferences(False,False,0,210,True,'contain',True)
                self.assertIn(0, app.add_gps([0])['written'])
                self.assertEqual(app.resync()['missing'], 0)
