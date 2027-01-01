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
