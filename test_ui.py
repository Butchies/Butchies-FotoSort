import io, json, hashlib, unittest
from desktop import BASE, Studio, preview, jpg
import updates


class TestStudio(unittest.TestCase):
    def test_first_run_and_reopen(self):
        import desktop, tempfile
        from unittest.mock import patch, Mock
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=desktop.Path(d)
            source=root/'Fotos'
            source.mkdir()
            Image.new('RGB',(480,320)).save(source/'Bild.jpg')
            with patch.object(desktop,'CONFIG',root/'preferences.json'),patch.object(desktop,'window',Mock(),create=True):
                studio=Studio()
                self.assertFalse(studio.init()['source'])
                studio.scan(str(source),'',True,False)
                self.assertEqual(len(studio._files),1)
                studio.annotate({'0':'Martin'},[[0,'Jena','14.06.2024']])
                other=Studio()
                self.assertEqual(other.init()['names'],{'0':'Martin'})
                other.restore_library()
                self.assertIn('Jena',desktop.window.evaluate_js.call_args.args[0])
                self.assertEqual(len(other._files),1)
                self.assertTrue(other.photo(0).startswith('data:image/jpeg;base64,'))
                self.assertIn('Ziel',other.scan(str(source),str(source),False,False))
                self.assertEqual(len(other._files),1)
        self.assertNotIn('@welcome@',(BASE/'studio.html').read_text('utf8'))

    def test_release(self):
        name='Butchies-FotoSort-Setup-8.0.0-x64.exe'
        raw=b'installer stub'
        asset=dict(name=name,size=len(raw),digest='sha256:'+hashlib.sha256(raw).hexdigest(),
                   browser_download_url=f'https://github.com/{updates.PROJECT}/releases/download/v8.0.0/{name}')
        release=dict(tag_name='v8.0.0',assets=[asset])
        def fake(url,timeout):
            return io.BytesIO(json.dumps(release).encode() if url==updates.LATEST else raw)
        path,_=updates.download(fake)
        self.assertEqual(path.read_bytes(),raw)
        path.unlink()
        path.parent.rmdir()
        raw=b'installer fake'
        self.assertRaises(ValueError,updates.download,fake)
        asset['browser_download_url']='https://example.org/setup.exe'
        self.assertRaises(ValueError,updates.candidate,release)
        for tag in ['v0.1.0','v'+updates.VERSION,'v4.0.0-rc']:
            self.assertIsNone(updates.candidate(dict(tag_name=tag)))

    def test_gallery_preferences(self):
        import desktop
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            config=desktop.Path(d)/'preferences.json'
            with patch.object(desktop,'CONFIG',config):
                config.write_text('{"auto":false,"small":true,"mode":2}')
                studio=Studio()
                self.assertTrue(studio.init()['adaptive'])
                self.assertFalse(studio.init()['auto'])
                studio.preferences(False,True,2,310,False,'cover')
                self.assertEqual(Studio().init()['size'],310)
                self.assertEqual(Studio().init()['fit'],'cover')
                self.assertFalse(Studio().init()['adaptive'])

    def test_start_pages(self):
        import desktop, tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'CONFIG',desktop.Path(d)/'preferences.json'):
            for mode in range(4):
                Studio().preferences(True,False,1,190,True,'contain',False,mode,[4,1,3,2,0,5],[2,3],'square')
                saved=Studio().init()
                self.assertEqual(saved['startPage'],mode)
                self.assertEqual(saved['blocks'],[4,1,3,2,0,5])
                self.assertCountEqual(saved['off'],[2,3])
                self.assertEqual(saved['gridStyle'],'square')
                self.assertFalse(saved['online'])

    def test_incremental(self):
        import desktop,tempfile
        from unittest.mock import patch,Mock
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=desktop.Path(d)
            source=root/'Fotos'
            source.mkdir()
            first=source/'Bild.jpg'
            Image.new('RGB',(480,320)).save(first)
            with patch.object(desktop,'CONFIG',root/'preferences.json'),patch.object(desktop,'window',Mock(),create=True):
                app=Studio()
                app.scan(str(source),'',True,False)
                app.annotate({'0':'Anna'},[[0,'Jena','14.06.2024']])
                with app._db() as db:
                    old=db.execute('SELECT * FROM photos').fetchone()
                app=Studio()
                app.init()
                app.restore_library()
                with patch.object(desktop,'preview',wraps=desktop.preview) as preview_mock,patch.object(desktop,'Faces') as engine:
                    self.assertIn('0 neu',app.scan(str(source),'',True,True))
                    preview_mock.assert_not_called()
                    engine.assert_not_called()
                    sub=source/'Reise'
                    sub.mkdir()
                    second=sub/'Bild.jpg'
                    second.write_bytes(first.read_bytes())
                    self.assertIn('1 neu',app.scan(str(source),'',True,False))
                    preview_mock.assert_called_once_with(second.resolve())
                    first.unlink()
                    self.assertIn('0 neu',app.scan(str(source),'',True,False))
                    self.assertEqual(preview_mock.call_count,1)
                self.assertEqual(len(app._files),2)
                self.assertEqual(app.init()['names'],{'0':'Anna'})
                with app._db() as db:
                    self.assertEqual(db.execute('SELECT * FROM photos WHERE id=0').fetchone(),old)

    def test_network_paths(self):
        import desktop
        import tempfile
        from unittest.mock import patch
        from pathlib import PureWindowsPath
        for path in [r'\\NAS\Meine Fotos',r'\\192.168.178.20\Fotos\Jena 2024',r'Z:\Reisen']:
            self.assertEqual(desktop.clean_path('"'+path+'"'),path)
            self.assertTrue(PureWindowsPath(desktop.clean_path(path)).is_absolute())
        self.assertEqual(desktop.clean_path('//NAS/Meine Fotos'),r'\\NAS\Meine Fotos')
        self.assertRaises(ValueError,desktop.clean_path,r'\\NAS')
        with tempfile.TemporaryDirectory() as d:
            root=desktop.Path(d)
            with patch.object(desktop,'CONFIG',root/'preferences.json'):
                studio=Studio()
                self.assertEqual(studio.destination(str(root))['path'],str(root.resolve()))
                self.assertIn('error',studio.destination(str(root/'missing')))
                self.assertEqual(Studio().init()['dest'],str(root.resolve()))

class TestHomePhotos(unittest.TestCase):
    def test_original_pixels(self):
        import base64, tempfile, desktop
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            studio=Studio()
            for ext in ('jpg','png','tiff'):
                path=desktop.Path(d)/('hoch.'+ext)
                Image.new('RGB',(801,2101),'blue').save(path)
                studio._files=[(path,set())]
                data=base64.b64decode(studio.home_photo(0).split(',',1)[1])
                with Image.open(io.BytesIO(data)) as decoded:
                    self.assertEqual(decoded.size,(801,2101))
                if ext!='tiff':
                    self.assertEqual(data,path.read_bytes())
                path.unlink()
                self.assertEqual(studio.home_photo(0),'')
                self.assertEqual(studio.home_photo(-1),'')
