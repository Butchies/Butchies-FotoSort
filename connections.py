"""Google Photos desktop connection. No account data is sent to the WebView."""
import json
import mimetypes

import re
import tempfile
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit,quote
import requests
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from fotosort import FORMATS
import nasimport

SCOPES=['https://www.googleapis.com/auth/'+s for s in
        ('photospicker.mediaitems.readonly','photoslibrary.appendonly')]
PICK='https://photospicker.googleapis.com/v1/'
LIB='https://photoslibrary.googleapis.com/v1/'
TOKEN='https://oauth2.googleapis.com/token'


class Problem(Exception):
    pass


def checked(response):
    if not 200<=response.status_code<300:
        message={401:'Bitte das Konto erneut verbinden.',403:'Google verweigert den Zugriff. APIs und Einwilligung prüfen.',
                 404:'Auswahl abgelaufen. Bitte erneut auswählen.',429:'Google-Limit erreicht. Später erneut versuchen.'}
        raise Problem(message.get(response.status_code,f'Google meldet Fehler {response.status_code}.'))
    return response


def safe_name(name):
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',name).strip('. ')
    if re.match(r'^(con|prn|aux|nul|com\d|lpt\d)\.',name,re.I):
        name='_'+name
    return name


def client_config(path):
    data=json.loads(Path(path).read_text('utf-8-sig'))['installed']
    if not data['client_id'].endswith('.apps.googleusercontent.com'):
        raise Problem('Bitte die JSON eines Google-Desktopclients wählen.')
    return {'installed':dict(client_id=data['client_id'],client_secret=data['client_secret'],
                             auth_uri='https://accounts.google.com/o/oauth2/v2/auth',token_uri=TOKEN,
                             redirect_uris=['http://localhost'])}


class Google:
    def __init__(self,folder):
        self.folder=folder
        self.ticket=None
        self.temp=None
        self.pending=[]
        self.root=None

    def save(self,key,data):
        import win32crypt
        self.folder.mkdir(parents=True,exist_ok=True)
        dest=self.folder/key
        tmp=dest.with_suffix('.tmp')
        tmp.write_bytes(win32crypt.CryptProtectData(json.dumps(data).encode(),None,None,None,None,1))
        tmp.replace(dest)

    def read(self,key):
        import win32crypt
        raw=win32crypt.CryptUnprotectData((self.folder/key).read_bytes(),None,None,None,1)[1]
        return json.loads(raw)

    def status(self):
        return dict(configured=(self.folder/'client').exists(),connected=(self.folder/'account').exists(),
                    picking=bool(self.ticket),missing=len(self.pending))

    def connect(self):
        flow=InstalledAppFlow.from_client_config(self.read('client'),SCOPES,autogenerate_code_verifier=True)
        creds=flow.run_local_server(host='127.0.0.1',port=0,timeout_seconds=180,prompt='select_account consent',
                authorization_prompt_message=None,success_message='Zurueck zu Butchies FotoSort. Dieses Fenster kann geschlossen werden.')
        if not creds.refresh_token or not set(SCOPES)<=set(creds.granted_scopes or creds.scopes or []):
            raise Problem('Bitte beide Google-Berechtigungen erteilen.')
        self.save('account',json.loads(creds.to_json()))

    def session(self):
        creds=Credentials.from_authorized_user_info(self.read('account'),SCOPES)
        if not creds.valid:
            creds.refresh(Request())
            self.save('account',json.loads(creds.to_json()))
        return AuthorizedSession(creds)

    def clear(self):
        if self.temp:
            self.temp.cleanup()
        self.pending=[]
        self.temp=self.root=None

    def cancel(self):
        self.clear()
        if self.ticket:
            try:
                with self.session() as http:
                    http.delete(PICK+'sessions/'+quote(self.ticket,safe=''),timeout=15)
            except Exception:
                pass
            self.ticket=None

    def disconnect(self):
        self.cancel()
        revoked=False
        try:
            token=self.read('account')['refresh_token']
            revoked=requests.post('https://oauth2.googleapis.com/revoke',data={'token':token},timeout=15).ok
        except Exception:
            pass
        (self.folder/'account').unlink(missing_ok=True)
        return 'Verbindung getrennt.' if revoked else 'Lokal getrennt. Zugriff im Google-Konto zusätzlich widerrufen.'

    def pick(self):
        self.cancel()
        with self.session() as http:
            data=checked(http.post(PICK+'sessions',json={},timeout=30)).json()
        uri=data['pickerUri']
        if urlsplit(uri).scheme!='https' or urlsplit(uri).hostname!='photos.google.com':
            raise Problem('Ungültige Google-Auswahladresse.')
        self.ticket=data['id']
        webbrowser.open(uri)

    def items(self,http):
        params={'sessionId':self.ticket,'pageSize':100}
        while True:
            data=checked(http.get(PICK+'mediaItems',params=params,timeout=45)).json()
            yield from data.get('mediaItems',[])
            if not data.get('nextPageToken'):
                return
            params['pageToken']=data['nextPageToken']

    def compare(self,root,walk,preview,stop):
        if not self.ticket:
            raise Problem('Zuerst Fotos auswählen.')
        with self.session() as http:
            info=checked(http.get(PICK+'sessions/'+quote(self.ticket,safe=''),timeout=30)).json()
            if not info.get('mediaItemsSet'):
                raise Problem('Auswahl in Google abschließen und erneut abgleichen.')
            self.clear()
            known=set()
            errors=[]
            for p in walk(root,True,errors):
                if p.suffix.lower() in FORMATS:
                    with p.open('rb') as f:
                        known.add(nasimport.digest(f,stop))
            if errors:
                raise Problem('Fotothek nicht vollständig lesbar. Bitte Freigabe prüfen.')
            self.temp=tempfile.TemporaryDirectory(prefix='FotoSort-Google-')
            self.root=root
            same=skipped=0
            pending=[]
            for n,item in enumerate(self.items(http)):
                media=item.get('mediaFile',{})
                name=safe_name(media.get('filename',''))
                url=media.get('baseUrl','')
                if item.get('type')!='PHOTO' or Path(name).suffix.lower() not in FORMATS:
                    skipped+=1
                    continue
                if urlsplit(url).scheme!='https' or not (urlsplit(url).hostname or '').endswith('.googleusercontent.com'):
                    raise Problem('Unerwartete Google-Downloadadresse.')
                path=Path(self.temp.name)/str(n)/name
                path.parent.mkdir()
                with http.get(url+'=d',stream=True,timeout=90) as response,path.open('xb') as f:
                    for part in checked(response).iter_content(1024*1024):
                        if stop.is_set():
                            raise InterruptedError()
                        f.write(part)
                with path.open('rb') as f:
                    sha=nasimport.digest(f,stop)
                if sha in known:
                    same+=1
                    path.unlink()
                else:
                    preview(path)
                    known.add(sha)
                    pending.append((path,sha))
            self.pending=pending
            try:
                http.delete(PICK+'sessions/'+quote(self.ticket,safe=''),timeout=15)
            except requests.RequestException:
                pass
            self.ticket=None
            return dict(message=f'{same} identisch · {len(pending)} neu · {skipped} nicht unterstützt',
                        files=[p.name for p,_ in pending[:50]])

    def copy(self,root,metadata,stop):
        if not self.pending or root!=self.root:
            raise Problem('Fotothek geändert. Bitte erneut abgleichen.')
        count=0
        while self.pending:
            p,sha=self.pending[0]
            day,_=metadata(p)
            out=nasimport.layout(p.parent,p,root,'',day,False)
            if out.resolve()!=out or not out.is_relative_to(root):
                raise Problem('Zielordner ist verknüpft.')
            saved=nasimport.publish(p,out,sha,stop)
            with saved.open('rb') as f:
                if nasimport.digest(f,stop)!=sha:
                    raise Problem('Prüfung der Kopie fehlgeschlagen.')
            self.pending.pop(0)
            count+=1
        self.clear()
        return count

    def upload(self,paths):
        with self.session() as http:
            for n,p in enumerate(paths):
                headers={'Content-Type':'application/octet-stream','X-Goog-Upload-Protocol':'raw',
                         'X-Goog-Upload-Content-Type':mimetypes.guess_type(p.name)[0] or 'application/octet-stream'}
                with p.open('rb') as f:
                    token=checked(http.post(LIB+'uploads',data=f,headers=headers,timeout=180)).text.strip()
                body={'newMediaItems':[{'simpleMediaItem':{'uploadToken':token,'fileName':p.name}}]}
                result=checked(http.post(LIB+'mediaItems:batchCreate',json=body,timeout=90)).json()
                if not result['newMediaItemResults'][0].get('mediaItem'):
                    raise Problem(f'{n} hochgeladen. Google hat die nächste Datei abgelehnt.')
        return f'{len(paths)} Fotos an Google übertragen.'
