import os,json,tempfile,threading,unittest
from unittest.mock import patch,MagicMock
from pathlib import Path
from PIL import Image
import connections as c
import desktop


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.library=self.root/'library'
        self.library.mkdir()
        self.g=c.Google(self.root/'Google')
        self.addCleanup(self.g.clear)
        self.http=MagicMock()
        self.g.session=MagicMock()
        self.g.session.return_value.__enter__.return_value=self.http
        self.stop=threading.Event()

    def response(self,data):
        r=MagicMock(status_code=200)
        r.json.return_value=data
        r.__enter__.return_value=r
        return r

    def test_select_compare_import(self):
        img=self.library/'a.jpg'
        Image.new('RGB',(90,100),'red').save(img)
        other=self.root/'other.jpg'
        Image.new('RGB',(90,100),'green').save(other)
        self.http.post.return_value=self.response(dict(id='abc',pickerUri='https://photos.google.com/picker/abc'))
        with patch.object(c.webbrowser,'open') as browser:
            self.g.pick()
            browser.assert_called_once()
        def media(name):
            return dict(type='PHOTO',mediaFile=dict(filename=name,baseUrl='https://lh3.googleusercontent.com/1'))
        a,b=self.response({}),self.response({})
        a.iter_content.return_value=[img.read_bytes()]
        b.iter_content.return_value=[other.read_bytes()]
        self.http.get.side_effect=[self.response(dict(mediaItemsSet=True)),
            self.response(dict(mediaItems=[media('copy.jpg')],nextPageToken='two')),a,
            self.response(dict(mediaItems=[media('../new.jpg'),dict(type='VIDEO')])),b]
        report=self.g.compare(self.library,desktop.walk_files,desktop.preview,self.stop)
        self.assertIn('1 identisch · 1 neu · 1 nicht',report['message'])
        self.assertEqual(self.g.copy(self.library,desktop.metadata,self.stop),1)
        self.assertEqual(len(list(self.library.rglob('*.jpg'))),2)
        self.assertFalse(self.g.pending)
        self.http.delete.assert_called_once()

    def test_upload_and_rejection(self):
        path=self.root/'a.jpg'
        Image.new('RGB',(50,50)).save(path)
        first=self.response({})
        first.text='token'
        self.http.post.side_effect=[first,self.response({'newMediaItemResults':[{'mediaItem':{'id':'one'}}]}),
                                    first,self.response({'newMediaItemResults':[{'status':{'code':3}}]})]
        self.assertIn('1 Fotos',self.g.upload([path]))
        with self.assertRaises(c.Problem):
            self.g.upload([path])
        self.assertTrue(path.exists())

    def test_desktop_config(self):
        path=self.root/'app.json'
        path.write_text(json.dumps({'installed':dict(client_id='test.apps.googleusercontent.com',
            client_secret='test',token_uri='https://invalid.example')}))
        config=c.client_config(path)
        self.assertEqual(config['installed']['token_uri'],c.TOKEN)
        flow=c.InstalledAppFlow.from_client_config(config,c.SCOPES,autogenerate_code_verifier=True)
        flow.redirect_uri='http://127.0.0.1:12345/'
        self.assertIn('code_challenge=',flow.authorization_url()[0])

    @unittest.skipUnless(os.name=='nt','Windows DPAPI')
    def test_protected_storage(self):
        self.g.save('account',{'refresh_token':'private-test-value'})
        self.assertNotIn(b'private-test-value',(self.g.folder/'account').read_bytes())
        self.assertEqual(self.g.read('account')['refresh_token'],'private-test-value')
        with patch.object(c.requests,'post') as revoke:
            self.g.disconnect()
            revoke.assert_called_once()
        self.assertFalse(self.g.status()['connected'])
