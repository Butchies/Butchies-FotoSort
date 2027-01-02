import os,sqlite3,tempfile,unittest,json,base64,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'FotoSort'))
import remote_album,server

class RemoteTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        (self.root/'.butchies-fotosort-id').write_text('unit')
        self.db=db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table state(key,value)')
        db.execute('create table photos(id,path,data)')
        for k,v in dict(nasImport=dict(dest=str(self.root),token='unit'),names={'1':'private','2':'muted','3':'own'},hidden={'names':['private']},muted=['muted'],own=['own']).items():
            db.execute('insert into state values(?,?)',(k,json.dumps(v)))
        for i in range(5):
            p=self.root/(str(i)+'.mp4')
            p.write_bytes(b'123456')
            db.execute('insert into photos values(?,?,?)',(i,str(p),json.dumps(dict(video=True,faces=[[i]],thumb='data:image/jpeg;base64,YQ=='))))
        server.app.config.update(TESTING=True,ROOT=self.root)
        self.client=server.app.test_client()
        self.headers={'Authorization':'Bearer '+remote_album.publish(db,self.root,[0,1,2,3])['token']}
    def test_share(self):
        self.assertEqual(self.client.get('/media').status_code,401)
        self.assertEqual(self.client.get('/file/1',headers={'Authorization':'Bearer wrong'}).status_code,401)
        self.assertEqual([a['name'] for a in self.client.get('/media',headers=self.headers).json],['0.mp4'])
        self.assertEqual(self.client.get('/thumb/1',headers=self.headers).data,b'a')
        with self.client.get('/file/1',headers={**self.headers,'Range':'bytes=1-3'}) as r:
            self.assertEqual((r.status_code,r.data),(206,b'234'))
        self.assertEqual(self.client.get('/file/2',headers=self.headers).status_code,404)
        remote_album.publish(self.db,self.root,[4])
        self.assertEqual(self.client.get('/media',headers=self.headers).status_code,401)
        remote_album.publish(self.db,self.root,None)
        self.assertEqual(self.client.get('/media',headers=self.headers).status_code,401)
    def test_changed(self):
        (self.root/'0.mp4').write_bytes(b'changed')
        self.assertEqual(self.client.get('/file/1',headers=self.headers).status_code,404)
    def test_expiry(self):
        with sqlite3.connect(self.root/remote_album.INDEX) as db:db.execute('update access set expiry=0')
        self.assertEqual(self.client.get('/media',headers=self.headers).status_code,401)
