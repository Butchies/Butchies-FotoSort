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

class MobileTest(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        folders={k:self.root/k for k in ('AUTH','BACKUP','INBOX','STATUS','ROOT')}
        for folder in folders.values():folder.mkdir()
        conf=patch.dict(server.app.config,dict(folders,TESTING=True))
        conf.start()
        self.addCleanup(conf.stop)
        self.email='owner@example.invalid'
        (folders['AUTH']/'mail.json').write_text(json.dumps({'users':{self.email:['gallery','upload']}}))
        self.client=server.app.test_client()
        mail=patch.object(server.accounts,'send')
        self.mail=mail.start()
        self.addCleanup(mail.stop)
        self.password='a-long-test-password'

    def post(self,action,auth=None,**data):
        return self.client.post('/account/'+action,json=data,headers=auth or {})

    def enroll(self):
        self.post('start',email=self.email)
        code=self.mail.call_args.args[2]
        r=self.post('activate',email=self.email,password=code,new=self.password)
        self.assertEqual(r.status_code,200)
        return {'Authorization':'Bearer '+r.json['token']}

    def test_reset(self):
        self.post('reset',email='other@example.invalid')
        self.mail.assert_not_called()
        auth=self.enroll()
        with server.app.app_context(),server.accounts.database() as db:db.execute('update users set sent=0')
        self.post('reset',email=self.email)
        code=self.mail.call_args.args[2]
        self.assertEqual(self.mail.call_count,2)
        self.assertEqual(self.post('status',auth).status_code,200)
        self.assertEqual(self.post('login',email=self.email,password=code).status_code,401)
        self.assertEqual(self.post('activate',email=self.email,password=code,new='replacement-password').status_code,200)
        self.assertEqual(self.post('activate',email=self.email,password=code,new='another-password').status_code,401)
        self.assertEqual(self.post('status',auth).status_code,401)
        self.assertEqual(self.post('login',email=self.email,password=self.password).status_code,401)
        history=(self.root/'STATUS/activity.json').read_text()
        self.assertIn(self.email,history)
        self.assertNotIn(code,history)

    def test_times(self):
        import time
        auth=self.enroll()
        with server.app.app_context(),server.accounts.database() as db:
            until=db.execute('select expiry from sessions').fetchone()[0]
            self.assertAlmostEqual(until-time.time(),86400,delta=20)
            db.execute('update sessions set expiry=0')
            db.execute('update users set sent=0')
        self.assertEqual(self.post('status',auth).status_code,401)
        self.post('reset',email=self.email)
        with server.app.app_context(),server.accounts.database() as db:
            until=db.execute('select until from users').fetchone()[0]
            self.assertAlmostEqual(until-time.time(),3600,delta=20)
            db.execute('update users set until=0')
        self.assertEqual(self.post('activate',email=self.email,password=self.mail.call_args.args[2],new='another-password').status_code,401)
        r=self.post('login',email=self.email,password=self.password)
        auth={'Authorization':'Bearer '+r.json['token']}
        self.assertEqual(self.post('change',auth,password=self.password,new='a-newer-password').status_code,200)
        self.assertEqual(self.post('status',auth).status_code,401)

    def test_upload(self):
        import hashlib
        data=b'\xff\xd8\xff'+os.urandom(8192)
        auth=self.enroll()
        def put(dest,digest):
            return self.client.post('/upload',headers={**auth,'X-Destination':dest,'X-SHA256':digest},data=data)
        digest=hashlib.sha256(data).hexdigest()
        self.assertEqual(put('backup','0'*64).status_code,422)
        self.assertFalse(put('backup',digest).json['duplicate'])
        self.assertTrue(put('backup',digest).json['duplicate'])
        self.assertFalse(list((self.root/'INBOX').iterdir()))
        self.assertFalse(put('gallery',digest).json['duplicate'])
        self.assertTrue((self.root/'INBOX/.eingang').exists())
        for name in ('BACKUP','INBOX'):
            self.assertEqual((self.root/name/(digest+'.jpg')).read_bytes(),data)
        self.post('logout',auth)
        self.assertEqual(put('backup',digest).status_code,401)
