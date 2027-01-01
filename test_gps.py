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

class TestMaps(unittest.TestCase):
    def test_exact(self):
        for text in ('91, 10','0, -181','@50.2,11.1,10z','NaN, 5',''):
            self.assertIsNone(desktop.map_point(text))
        self.assertEqual(desktop.map_point(' -50.2, 11.1 '),(-50.2,11.1))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            source=root/'Fotos'
            sub=source/'Alt'
            (sub/'Unter').mkdir(parents=True)
            sample(sub/'a.jpg')
            sample(sub/'Unter'/'b.jpg')
            win=Mock()
            with patch.object(desktop,'CONFIG',root/'prefs.json'),patch.object(desktop,'window',win,create=True),patch.object(places,'find') as finder:
                app=desktop.Studio()
                app.scan(str(source),'',True,False)
                i=next(i for i,(p,_) in enumerate(app._files) if p.name=='a.jpg')
                self.assertIn('error',app.rename_entry(i,'../bad',True))
                self.assertEqual(len(app.rename_entry(i,'Neu',True)['changed']),2)
                self.assertTrue((source/'Neu'/'Unter'/'b.jpg').exists())
                app.rename_entry(i,'Foto')
                path=source/'Neu'/'Foto.jpg'
                self.assertTrue(path.exists())
                self.assertIn('0 neu',app.scan(str(source),'',True,False))
                self.assertIn('error',app.add_gps([i],'92,0'))
                win.create_confirmation_dialog.return_value=False
                self.assertEqual(app.add_gps([i],'50.927, 11.586')['written'],{})
                self.assertFalse(desktop.metadata(path)[1])
                win.create_confirmation_dialog.return_value=True
                result=app.add_gps([i],'50.927, 11.586','Jena')
                self.assertIn(i,result['written'])
                day,coords=desktop.metadata(path)
                self.assertEqual(day,'04.05.2019')
                self.assertAlmostEqual(places.coordinates(coords)[0],50.927,5)
                self.assertIn('error',app.add_gps([i],'12,34'))
                finder.assert_not_called()
                app.day_title(day,'Hochzeit')
                self.assertEqual(desktop.Studio().init()['dayTitles'][day],'Hochzeit')
                with patch('webbrowser.open',return_value=True) as launch:
                    app.open_maps('Jena & Weimar')
                    launch.assert_called_once_with('https://www.google.com/maps/search/?api=1&query=Jena%20%26%20Weimar',new=2)
