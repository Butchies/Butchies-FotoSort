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
            self.assertEqual(z.read('Originale/Offen/Radio Edit/Audio/'+self.wav.name),self.wav.read_bytes())
        dest=Path(self.m.export(pid,self.root,False))
        self.assertTrue((dest/'WhatsApp Status'/'Offen'/'Standard'/'Cover'/'Hochformat 90x160'/'Cover WhatsApp.png').exists())
        self.assertRaises(ValueError,self.m.export,pid,self.root,False)
        self.assertTrue(self.wav.exists())
    def test_stream(self):
        self.m.server,base=music.serve(self.m)
        key=next(k for k,a in self.m.data['assets'].items() if a['kind']=='Audio')
        with urllib.request.urlopen(urllib.request.Request(base+key,headers={'Range':'bytes=1-7'})) as r:
            self.assertEqual(r.status,206)
            self.assertEqual(r.read(),self.wav.read_bytes()[1:8])
        self.assertRaises(urllib.error.HTTPError,urllib.request.urlopen,base+'unknown')

    def test_language_and_manual(self):
        for lang in ['DE','EN','DE EN']:
            Image.new('RGB',(192,108),'red').save(self.src/f'No Way Back {lang} 192x108.png')
        self.m.scan(self.src)
        rows=[(k,v) for k,v in self.m.data['assets'].items() if v.get('size')==[192,108]]
        self.assertEqual({a['lang'] for k,a in rows},{'DE','EN','DE+EN'})
        self.assertEqual(len(self.m.data['projects']),1)
        key,a=rows[0]
        self.m.apply('asset',dict(id=a['project'],key=key,version='Mix',lang='Andere',platform='TikTok'))
        Image.new('RGB',(108,192),'green').save(Path(a['path']))
        self.m.scan(self.src)
        changed=self.m.data['assets'][key]
        self.assertEqual((changed['lang'],changed['version'],changed['platform'],changed['layout']),('Andere','Mix','TikTok','Hochformat 108x192'))

    def test_ocr(self):
        from unittest.mock import patch
        Image.new('RGB',(150,150),'blue').save(self.src/'Cover.png')
        with patch.object(music,'cover_text',return_value='No Way Back Deutsch'):
            self.m.scan(self.src)
        a=next(v for v in self.m.data['assets'].values() if v['name']=='Cover.png')
        self.assertEqual(self.m.data['projects'][a['project']]['title'],'No Way Back')
        self.assertEqual(a['lang'],'DE')

    def test_project_tree_and_migration(self):
        import shutil
        from unittest.mock import patch
        from music_sort import OUTPUT
        for d in ['MP3','WAV','Videos','Bilder']:(self.src/d).mkdir()
        wav=self.src/'WAV'/'No_Way_Back_DE.wav'
        shutil.copyfile(self.wav,wav)
        mp3=self.src/'MP3'/'Butchies Groove - No Way Back (1).mp3'
        import av
        with av.open(str(mp3),'w') as c:
            stream=c.add_stream('mp3',rate=44100)
            frame=av.AudioFrame(format='s16',layout='mono',samples=44100)
            frame.sample_rate=44100
            for plane in frame.planes:plane.update(bytes(plane.buffer_size))
            for packet in stream.encode(frame):c.mux(packet)
            for packet in stream.encode():c.mux(packet)
        im=Image.effect_noise((16,12),90).convert('RGB').resize((160,120))
        im.save(self.src/'Bilder'/'IMG_1234.png')
        video=self.src/'Videos'/'No-Way-Back_YouTube_4K_30fps_EN.mp4'
        with av.open(str(video),'w') as c:
            st=c.add_stream('mpeg4',rate=5)
            st.width,st.height=im.size
            for packet in st.encode(av.VideoFrame.from_image(im)):c.mux(packet)
            for packet in st.encode():c.mux(packet)
        with patch.object(music,'cover_text',return_value=''):
            self.m.scan(self.src)
        rows=self.m.data['assets']
        self.assertEqual(len(self.m.data['projects']),1,self.m.data['projects'])
        self.assertEqual(next(a for a in rows.values() if a['name']=='IMG_1234.png')['reason'],'Bildvergleich')
        for a in rows.values():
            dest=Path(a['copy'])
            self.assertTrue(dest.is_relative_to(self.src/OUTPUT/'No Way Back'))
            self.assertEqual(dest.read_bytes(),Path(a['path']).read_bytes())
        key=next(k for k,a in rows.items() if a['name']==mp3.name)
        rows[key]['project']=self.m.project('MP3')
        self.assertIn('0 kopiert',self.m.scan(self.src))
        self.assertEqual(len(rows),7)
        self.assertEqual(len(self.m.data['projects']),1)

    def test_conflict_and_existing_copy(self):
        import shutil
        from unittest.mock import patch
        shutil.copyfile(self.wav,self.src/'Other Title.wav')
        Image.new('RGB',(90,160),'green').save(self.src/'Other Title.png')
        with patch.object(music,'cover_text',return_value='No Way Back'):
            self.m.scan(self.src)
        rows=self.m.data['assets']
        a=next(x for x in rows.values() if x['name']=='Other Title.png')
        self.assertEqual(self.m.data['projects'][a['project']]['title'],'Zu prüfen')
        self.assertNotIn('copy',a)
        song=next(x for x in rows.values() if x['name']==self.wav.name)
        first=Path(song['copy'])
        first.write_bytes(b'changed')
        self.m.scan(self.src)
        self.assertEqual(first.read_bytes(),b'changed')
        self.assertEqual(Path(song['copy']).read_bytes(),self.wav.read_bytes())
