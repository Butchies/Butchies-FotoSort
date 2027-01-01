import json
import tempfile
import unittest
from unittest.mock import patch,Mock
from pathlib import Path
import av
from PIL import Image
import desktop,nasimport,places,videomedia


def clip(path,gps=True):
    with av.open(str(path),'w') as output:
        stream=output.add_stream('mpeg4',rate=5)
        stream.width=160
        stream.height=120
        stream.pix_fmt='yuv420p'
        output.metadata['creation_time']='2024-06-14T08:30:00Z'
        if gps:
            output.metadata['location']='+50.9270+011.5860/'
        for i in range(5):
            frame=av.VideoFrame.from_image(Image.new('RGB',(160,120),(30*i,70,120)))
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


class TestVideo(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name).resolve()
        self.src=base/'Eingang'
        self.dst=base/'Fotothek'
        self.src.mkdir()
        self.dst.mkdir()
        for p in (patch.object(desktop,'CONFIG',base/'prefs.json'),patch.object(desktop,'window',Mock(),create=True)):
            p.start()
            self.addCleanup(p.stop)
        self.app=desktop.Studio()

    def test_video_import(self):
        path=self.src/'a.mp4'
        clip(path)
        original=path.read_bytes()
        self.assertEqual(desktop.preview(path).size,(160,120))
        day,gps=desktop.metadata(path)
        self.assertEqual(day,'14.06.2024')
        self.assertAlmostEqual(places.coordinates(gps)[0],50.927,places=3)
        with self.app._db() as db:
            db.execute("INSERT INTO places VALUES ('50.93,11.59','Jena')")
        result=self.app.import_nas(str(self.src),str(self.dst),recognize=False,videos=True)
        self.assertIn('1 übertragen',result['message'])
        saved=self.dst/'Jena'/'14.06.2024'/'Videos'/'a.mp4'
        self.assertEqual(saved.read_bytes(),original)
        self.assertFalse(path.exists())
        self.assertTrue(self.app.home_photo(0).startswith('data:image/jpeg'))
        path.write_bytes(original)
        self.assertIn('1 Dubletten',self.app.import_nas()['message'])
        self.assertEqual(len(self.app._files),1)

    def test_manual_and_opt_in(self):
        path=self.src/'b.mp4'
        clip(path,False)
        data=path.read_bytes()
        self.app.import_nas(str(self.src),str(self.dst),videos=False)
        self.assertTrue(path.exists())
        self.app.import_nas(str(self.src),str(self.dst),videos=True,locations=False,recognize=False)
        result=self.app.add_gps([0],'50.92, 11.59','Jena')
        self.assertIn(0,result['written'])
        target=self.dst/'Jena'/'14.06.2024'
        target.mkdir(parents=True)
        self.assertIn('error',self.app.assign_video(0,str(self.src)))
        self.assertIn('changed',self.app.assign_video(0,str(target)))
        self.assertEqual((target/'Videos'/'b.mp4').read_bytes(),data)
        with self.app._db() as db:
            item=json.loads(db.execute('SELECT data FROM photos WHERE id=0').fetchone()[0])
            self.assertTrue(item['video'])
            self.assertEqual(item['city'],'Jena')
            self.assertTrue(item['gps'])

    def test_event(self):
        src=self.src/'Hochzeit'/'Feier'/'a.MTS'
        self.assertEqual(nasimport.layout(self.src,src,self.dst,'Jena','14.06.2024',False),
                         self.dst/'Jena'/'Hochzeit'/'Feier'/'Videos'/'a.MTS')
        self.assertEqual(videomedia.parse({'com.apple.quicktime.location.ISO6709':'+99.0+011.0/'})[1],'')

    def test_existing_folder(self):
        old=self.dst/'Jena'/'Ausflug'
        old.mkdir(parents=True)
        Image.new('RGB',(90,90)).save(old/'bild.jpg')
        self.app.scan(str(self.dst),'',True,False)
        self.app.annotate({},[[0,'Jena','14.06.2024']])
        with self.app._db() as db:
            db.execute("INSERT INTO places VALUES ('50.93,11.59','Jena')")
        clip(self.src/'a.mp4')
        self.app.import_nas(str(self.src),str(self.dst),recognize=False,videos=True)
        self.assertTrue((old/'Videos'/'a.mp4').is_file())
