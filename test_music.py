import tempfile,unittest,urllib.request,zipfile,wave
from pathlib import Path
from PIL import Image
import music

class TestMusic(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.src=self.root/'Musik'
        self.song=self.src/'No Way Back'
        self.song.mkdir(parents=True)
        self.wav=self.song/'No Way Back - Radio Edit.wav'
        with wave.open(str(self.wav),'wb') as f:
            f.setparams((1,2,8000,0,'NONE',''))
            f.writeframes(bytes(16000))
        Image.new('RGB',(90,160),'teal').save(self.song/'Cover WhatsApp.png')
        (self.song/'YouTube Shorts.txt').write_text('Test')
        self.m=music.Music(self.root/'music.json')
        self.m.scan(self.src)
        self.addCleanup(self.m.close)
    def test_import(self):
        self.assertEqual(len(self.m.data['projects']),1)
        rows={v['kind']:v for v in self.m.data['assets'].values()}
        self.assertEqual(rows['Audio']['version'],'Radio Edit')
        self.assertEqual(rows['Audio']['seconds'],1)
        self.assertEqual(rows['Cover']['platform'],'WhatsApp Status')
        self.assertEqual(rows['Texte']['platform'],'YouTube Shorts')
        self.assertTrue(self.m.scan(self.src).startswith('0 '))
        self.m.apply('settings',dict(view=2,artist='Test',hover=False))
        self.m.save()
        self.assertEqual(music.Music(self.m.path).data['view'],2)
    def test_export(self):
        pid=next(iter(self.m.data['projects']))
        file=self.m.export(pid,self.root,True)
        with zipfile.ZipFile(file) as z:
            self.assertEqual(z.read('Originale/Radio Edit/Audio/'+self.wav.name),self.wav.read_bytes())
        dest=Path(self.m.export(pid,self.root,False))
        self.assertTrue((dest/'WhatsApp Status'/'Standard'/'Cover'/'Cover WhatsApp.png').exists())
        self.assertRaises(ValueError,self.m.export,pid,self.root,False)
        self.assertTrue(self.wav.exists())
    def test_stream(self):
        self.m.server,base=music.serve(self.m)
        key=next(k for k,a in self.m.data['assets'].items() if a['kind']=='Audio')
        with urllib.request.urlopen(urllib.request.Request(base+key,headers={'Range':'bytes=1-7'})) as r:
            self.assertEqual(r.status,206)
            self.assertEqual(r.read(),self.wav.read_bytes()[1:8])
        self.assertRaises(urllib.error.HTTPError,urllib.request.urlopen,base+'unknown')
