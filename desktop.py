from contextlib import contextmanager, closing
from fotosort import *
import os, sys, io, base64, json, threading, subprocess, hashlib
import videomedia
import rotation
import connections
import nasimport,stash
from nasimport import linked
import rawpy
import pillow_heif
import updates, frame, places, time, exifgps, struct, offline
from cluster import group_faces
from learning import appearance,intensive
from shares import server_only, list_shares
pillow_heif.register_heif_opener()
BASE=Path(__file__).resolve().parent
CONFIG=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'ButchiesFotoSort'/'preferences.json'
def preview(p):
    if p.suffix.lower() in VIDEOS:
        return videomedia.read(p,True)
    if p.suffix.lower() in RAW:
        with rawpy.imread(str(p)) as raw:
            im = Image.fromarray(raw.postprocess(half_size=True))
    else:
        with Image.open(p) as original:
            im = ImageOps.exif_transpose(original).convert('RGB')
    im.thumbnail((1280,900))
    return im



def jpg(im):
    stream=io.BytesIO()
    im.convert('RGB').save(stream,'JPEG',quality=90)
    return 'data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode()


def media_day(path):
    """Use only an unambiguous date in a file or its immediate folder."""
    for text in (path.stem,path.parent.name):
        if len(re.findall(r'(?<!\d)(?:19|20)\d{2}(?!\d)',text))>1:return ''
        for pattern,fmt in [(r'(?<!\d)((?:19|20)\d\d)[. _-]?(\d\d)[. _-]?(\d\d)(?!\d)','%Y%m%d'),
                            (r'(?<!\d)(\d\d)[. _-](\d\d)[. _-]((?:19|20)\d\d)(?!\d)','%d%m%Y')]:
            hits=re.findall(pattern,text)
            if len(hits)>1:return ''
            if hits:
                try:return datetime.strptime(''.join(hits[0]),fmt).strftime('%d.%m.%Y')
                except ValueError:pass
    return ''


def metadata(p):
    if p.suffix.lower() in VIDEOS:
        try:
            when,gps=videomedia.read(p)
            return when.strftime('%d.%m.%Y') if when else media_day(p),gps
        except (OSError,ValueError,StopIteration):
            return media_day(p),''
    gps=day=''
    try:
        with Image.open(p) as f:
            ex=f.getexif()
            coords=ex.get_ifd(34853)
            if coords:
                gps=' '.join(str(coords.get(i,'')) for i in [2,1,4,3])
            sub=ex.get_ifd(34665)
            for raw in (sub.get(36867),ex.get(36867),sub.get(36868)):
                if not raw:continue
                try:
                    day=datetime.strptime(raw[:10],'%Y:%m:%d').strftime('%d.%m.%Y')
                    break
                except (ValueError,TypeError):pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return day or media_day(p),gps


def clean_path(value):
    """Keep the two leading UNC separators, including pasted Explorer paths."""
    value=value.strip()
    if len(value)>=2 and value[0]==value[-1]=='"':
        value=value[1:-1]
    if value.startswith('//'):
        value=value.replace('/','\\')
    if value.startswith('\\\\'):
        parts=value[2:].replace('/','\\').split('\\')
        if len(parts)<2 or not parts[0] or not parts[1] or parts[0] in ('?','.'):
            raise ValueError(r'Bitte Server und Freigabe angeben, z. B. \\NAS\Fotos.')
    return value


def checked_folder(value,label):
    path=Path(clean_path(value))
    if not path.is_absolute():
        raise ValueError(label+r': Vollständigen Pfad eingeben, z. B. \\NAS\Fotos.')
    try:
        try:
            path=path.resolve(strict=True)
        except PermissionError:
            raise
        except OSError:
            # Manche NAS/Netzlaufwerke können den Pfad nicht auflösen, sind aber lesbar.
            path=Path(os.path.abspath(path))
        with os.scandir(path) as entries:
            next(entries,None)
    except PermissionError:
        raise ValueError(label+': Kein Zugriff. Bitte die Freigabe im Windows-Explorer öffnen und anmelden.')
    except (OSError,RuntimeError) as exc:
        raise ValueError(label+': Ordner nicht erreichbar. Netzwerk und Freigabenamen prüfen. '+str(exc))
    return path


def map_point(text):
    match=re.fullmatch(r'\s*([+-]?\d{1,3}(?:\.\d+)?)\s*[,;]\s*([+-]?\d{1,3}(?:\.\d+)?)\s*',text)
    if match:
        lat,lon=map(float,match.groups())
        if -90<=lat<=90 and -180<=lon<=180:
            return lat,lon
    return None


def archived_path(path):
    return nasimport.excluded(path)


def walk_files(root,recursive,failed,excluded=()):
    """Ein gesperrter Ordner auf dem NAS darf nicht den ganzen Scan abbrechen."""
    if any(root.is_relative_to(x) for x in excluded):
        return
    for folder,dirs,names in os.walk(root,onerror=failed.append):
        dirs[:]=[d for d in dirs if d.casefold()!='fotosort musikprojekte' and Path(folder)/d not in excluded and not archived_path(Path(folder)/d) and not linked(Path(folder)/d)]
        for name in names:
            if not linked(Path(folder)/name):
                yield Path(folder)/name
        if not recursive:
            break


def face_cover(im,box):
    """Ausschnitt wie ein Passbild: Kopf mit etwas Rand und Schulteransatz."""
    x,y,w,h=box
    side=min(max(w,h)*1.7,im.width,im.height)
    left=min(max(x+w/2-side/2,0),im.width-side)
    top=min(max(y+h*0.56-side/2,0),im.height-side)
    crop=im.crop((int(left),int(top),int(left+side),int(top+side)))
    return jpg(crop.resize((256,256)))


def overlap(a,b):
    w=max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))
    h=max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))
    inner=w*h
    return inner/max(a[2]*a[3]+b[2]*b[3]-inner,1)


def password_hash(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),200000).hex()


class Studio:
    def __init__(self):
        self._google=connections.Google(CONFIG.parent/"Google")
        self._files=[]
        self._root=self._dest=None
        self._busy=threading.Lock()
        self._stop=threading.Event()
        self._meter={}
        self._update=threading.Lock()
        self._pending=None
        self._manual_update=False
        self._songs=None
        self._assignment=None
        self._installing=False
        self._message='Noch nicht geprüft'
        self._locating=threading.Lock()
        self._unlocked=False
        self._prefs=dict(online=False,auto=True,small=False,mode=0,size=210,adaptive=True,fit="contain")
        try:
            self._prefs.update(json.loads(CONFIG.read_text('utf8')))
        except (OSError,ValueError):
            pass

    @contextmanager
    def _db(self):
        import sqlite3
        CONFIG.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(CONFIG.with_name('library.sqlite'),timeout=15)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY,path TEXT,data TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,value TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS faces(photo INTEGER,box TEXT,vector BLOB,quality REAL,good INTEGER,usable INTEGER,crop TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS faces_photo ON faces(photo)')
            db.execute('CREATE TABLE IF NOT EXISTS face_chosen(vector BLOB,image TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS face_ignored(vector BLOB NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS places(key TEXT PRIMARY KEY,name TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS face_covers(grp INTEGER PRIMARY KEY,quality REAL,image TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS muted_faces(label TEXT,vector BLOB,PRIMARY KEY(label,vector))')
            yield db

    def init(self):
        with self._db() as db:
            state=dict(db.execute('SELECT key,value FROM state'))
        self._root=Path(state['source']) if state.get('source') else None
        self._dest=Path(state['dest']) if state.get('dest') else None
        return dict(version=updates.VERSION,nasImport=json.loads(state.get("nasImport","null")),dayTitles=json.loads(state.get('dayTitles','{}')),source=state.get('source',''),dest=state.get('dest',''),
                    recursive=state.get('recursive','1')=='1',recognize=state.get('recognize','1')=='1',
                    names=json.loads(state.get('names','{}')),**self._prefs)

    def mobile_activity(self):
        with self._db() as db:
            cfg=self._state(db,'nasImport',None)
        if not cfg:return dict(error='NAS-Hauptfotothek einrichten.')
        path=Path(cfg['dest'])/'.fotosort-status'/'activity.json'
        try:
            if linked(path.parent) or linked(path) or path.stat().st_size>262144:raise ValueError()
            rows=json.loads(path.read_text('utf8'))
            if not isinstance(rows,list) or any(not isinstance(r,list) or len(r)!=5 for r in rows):raise ValueError()
            return dict(rows=rows)
        except (ValueError,OSError):return dict(error='Noch keine Kontodaten oder NAS nicht erreichbar.')

    def mobile_reset(self,host,email):
        import urllib.request
        host=host.strip()
        if not re.fullmatch(r'[A-Za-z0-9.-]{1,253}',host):return 'Eigenen HTTPS-Servernamen eingeben.'
        if not any(row[0]==email for row in self.mobile_activity().get('rows',[])):return 'Konto nicht in der Übersicht.'
        url='https://'+host+':8931/fotosort/account/reset'
        req=urllib.request.Request(url,json.dumps(dict(email=email)).encode(),{'Content-Type':'application/json'})
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args):return None
        try:
            with urllib.request.build_opener(NoRedirect).open(req,timeout=30) as reply:
                if json.loads(reply.read(512)).get('ok'):return 'Anfrage angenommen. Postfach prüfen. Neue Mail frühestens nach zwei Minuten.'
        except (OSError,ValueError,AttributeError):pass
        return 'Serveradresse und Mailversand prüfen.'

    def remote_album(self,ids=None,upload=False):
        import remote_album
        if not self._busy.acquire(False):return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                cfg=self._state(db,'nasImport',None)
                if not cfg:return dict(error='Bitte zuerst die NAS-Hauptfotothek einrichten.')
                if ids is not None:
                    for i in ids:
                        row=db.execute('SELECT path FROM photos WHERE id=?',(i,)).fetchone()
                        if not row or not 0<=i<len(self._files) or self._files[i][0]!=Path(row[0]):
                            return dict(error='Auswahl neu öffnen.')
                return remote_album.publish(db,Path(cfg['dest']),ids,upload)
        except Exception as exc:return dict(error=str(exc))
        finally:self._busy.release()

    def music(self,action,args=None):
        import music
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            if self._songs is None:
                self._songs=music.Music(CONFIG.with_name('music.json'))
            songs=self._songs
            songs.report=lambda *args:self._report(*args,canStop=False)
            if action!='list':songs.report('Musikauswahl vorbereiten …')
            args=args or {}
            pid=args.get('id','')
            msg=''
            if action in ('import','files','export','zip'):
                with self._db() as db:
                    cfg=self._state(db,'nasImport',None)
                inbox=Path(cfg['source']).resolve() if cfg else None
                if action=='files':
                    paths=window.create_file_dialog(webview.OPEN_DIALOG,allow_multiple=True)
                    if paths:
                        files=[Path(p) for p in paths]
                        if inbox and any(f.resolve().is_relative_to(inbox) for f in files):
                            raise ValueError('Dateien außerhalb des Fotoeingangs auswählen.')
                        msg=songs.scan(files[0].parent,pid,files)
                else:
                    folder=self.choose_folder()
                    if folder:
                        root=Path(folder).resolve(strict=True)
                        if action=='import':
                            with self._db() as db:
                                cfg=self._state(db,'nasImport',None)
                                if cfg and (root.is_relative_to(Path(cfg['source'])) or Path(cfg['source']).is_relative_to(root)):
                                    raise ValueError('Musik außerhalb des automatisch geleerten Fotoeingangs wählen.')
                            msg=songs.scan(root,pid)
                        else:
                            if inbox and root.is_relative_to(inbox):
                                raise ValueError('Bitte außerhalb des Fotoeingangs exportieren.')
                            msg='Gespeichert · '+songs.export(pid,root,action=='zip')
            elif action=='rescan':
                with self._db() as db:
                    cfg=self._state(db,'nasImport',None)
                inbox=Path(cfg['source']).resolve() if cfg else None
                results=[]
                for path in list(songs.data['roots']):
                    try:
                        root=Path(path).resolve(strict=True)
                        if inbox and (root.is_relative_to(inbox) or inbox.is_relative_to(root)):
                            raise ValueError('Überschneidung mit Fotoeingang')
                        results.append(songs.scan(root))
                    except (ValueError,OSError) as exc:results.append(f'{path} · {exc}')
                msg=' · '.join(results) or 'Bitte zuerst einen Musikordner importieren.'
            elif action=='output':
                root=Path(args['root'])
                if str(root) not in songs.data['roots']:raise ValueError('Unbekannter Musikordner.')
                path=root/music.OUTPUT
                if not path.is_dir() or path.resolve()!=path:raise ValueError('Noch keine Projektkopien. Bitte zuerst abgleichen.')
                os.startfile(str(path))
                return {}
            elif action=='show':
                p=songs.file(args['key'])
                subprocess.Popen([str(Path(os.environ['SystemRoot'])/'explorer.exe'),'/select,',str(p)])
                return {}
            elif action=='text':
                p=songs.file(args['key'])
                if p.suffix.lower() not in ('.txt','.md','.srt','.vtt','.lrc','.json'):
                    raise ValueError('Datei im Explorer öffnen.')
                with p.open('rb') as f:
                    return dict(text=f.read(250000).decode('utf-8-sig',errors='replace'))
            else:
                pid=songs.apply(action,args)
            if action!='list':
                songs.save()
            if songs.server is None:
                songs.server,songs.url=music.serve(songs)
            return dict(data=songs.data,base=songs.url,channels=music.CHANNELS,id=pid,message=msg)
        except Exception as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()

    def choose_folder(self):
        choice=window.create_file_dialog(webview.FOLDER_DIALOG)
        # Nicht auflösen: Das kann bei Netzlaufwerken fehlschlagen, geprüft wird später.
        return str(choice[0]) if choice else ''

    def shares(self,value):
        """Nur \\\\NAS eingegeben: Freigaben zur Auswahl liefern, sonst None."""
        server=server_only(value)
        if not server:
            return None
        try:
            found=list_shares(server)
        except OSError:
            return dict(error=f'Freigaben von {server} nicht lesbar. Bitte \\\\{server} im Windows-Explorer öffnen und anmelden.')
        if not found:
            return dict(error=f'Auf {server} wurde keine Freigabe gefunden.')
        return dict(paths=[f'\\\\{server}\\{name}' for name in found])

    def _report(self,phase,done=0,total=None,file='',detail='',canStop=True):
        self._meter=dict(phase=phase,done=done,total=total,file=file,detail=detail,canStop=canStop)

    def mark_seen(self,entries):
        # A stale UI index must never acknowledge another photo after an archive operation.
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            for i,token in entries:
                row=db.execute('SELECT data FROM photos WHERE id=?',(i,)).fetchone()
                if not row:
                    continue
                item=json.loads(row[0])
                if token and item.get('fresh')==token:
                    item.pop('fresh')
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),i))
        return True

    def scan_progress(self):
        return self._meter

    def restore_library(self):
        if not self._busy.acquire(False):
            return
        try:
            self._files=[]
            with self._db() as db:
                cfg=self._state(db,'nasImport',None)
                total=db.execute('SELECT COUNT(*) FROM photos').fetchone()[0]
                batch=[]
                self._report('Galerie laden',0,total,canStop=False)
                for path,data in db.execute('SELECT path,data FROM photos ORDER BY id'):
                    item=json.loads(data)
                    self._files.append((Path(path),{f[0] for f in item['faces']}))
                    if cfg and (not Path(path).is_relative_to(Path(cfg['dest'])) or archived_path(Path(path))):
                        item=dict(deleted=True,faces=[],thumb='',name='',folder='',city='',day='')
                    batch.append(item)
                    if len(batch)>=32 or len(self._files)==total:
                        window.evaluate_js('('+json.dumps(batch)+').forEach(addPhoto)')
                        batch.clear()
                        self._report('Galerie laden',len(self._files),total,canStop=False)
        finally:
            self._busy.release()

    def resync(self):
        """Aufnahmedatum und GPS aller Fotos neu aus den Dateien lesen. Handeinträge bleiben."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            self._report('Fotodaten laden')
            changed={}
            missing=0
            with self._db() as db:
                rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos')]
                db.execute('DELETE FROM places')
            for number,(idx,path,item) in enumerate(rows):
                self._report('Datum und GPS abgleichen',number,len(rows),path.name,f'{missing} nicht erreichbar')
                if self._stop.is_set():
                    break
                if item.get('deleted'):
                    continue
                if not path.is_file():
                    missing+=1
                    continue
                day,gps=metadata(path)
                new=dict(day=item.get('day') or day,gps=gps or item.get('gps',''))
                if new!=dict(day=item.get('day'),gps=item.get('gps')):
                    item.update(new)
                    with self._db() as db:
                        db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
                    changed[idx]=new
            return dict(photos=changed,missing=missing,stopped=self._stop.is_set())
        finally:
            self._busy.release()

    def camera_info(self):
        app=Path(sys.executable).parent/'CameraTransfer'/'Camera Transfer.exe'
        settings=CONFIG.parent.parent/'CameraWiFiTransfer'/'settings.json'
        try:
            path=json.loads(settings.read_text('utf8'))['destination']
        except (OSError,ValueError,KeyError):
            path=str(Path.home()/'Pictures'/'Camera Imports')
        return dict(installed=app.is_file(),path=path)

    def camera_open(self,action):
        import webbrowser
        urls={'alpha':'https://helpguide.sony.net/mig/Z001924411/DE/contents/TP0000381043.html',
              'rx':'https://helpguide.sony.net/gbmig/44659696/v1/de/contents/06/02/08/08.html',
              'support':'https://support.d-imaging.sony.co.jp/www/disoft/int/download/playmemories-home/win/de/index.html',
              'project':'https://github.com/dykomenko/camera-wifi-transfer'}
        if action in urls:
            webbrowser.open(urls[action])
        elif action=='wifi':
            os.startfile('ms-settings:network-wifi')
        elif action=='start':
            app=Path(sys.executable).parent/'CameraTransfer'/'Camera Transfer.exe'
            if not app.is_file():
                return 'Camera Transfer ist nicht installiert.'
            folder=CONFIG.parent.parent/'CameraWiFiTransfer'
            folder.mkdir(parents=True,exist_ok=True)
            file=folder/'settings.json'
            if not file.exists() and not (folder.parent/'A6500WiFiCopy'/'settings.json').exists():
                with file.open('x',encoding='utf8') as f:
                    json.dump(dict(destination=self.camera_info()['path'],language='de',auto_start=False,include_video=True),f)
            subprocess.Popen([str(app)],cwd=app.parent)
        return ''

    def camera_import(self,folder):
        if not self._locating.acquire(False):
            return dict(error='Bitte den Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Scan abwarten.')
        try:
            if not self._root:
                return dict(error='Bitte zuerst eine Fotothek einrichten.')
            src=checked_folder(folder,'Kamera-Empfang')
            dst=checked_folder(str(self._root),'Hauptfotothek')
            nasimport.check_roots(src,dst)
            if dst!=self._root:
                return dict(error='Die Hauptfotothek hat sich geändert.')
            self._stop.clear()
            with self._db() as db:
                cfg=self._state(db,'nasImport',None)
                if cfg and (dst!=Path(cfg['dest']) or (dst/'.butchies-fotosort-id').read_text('ascii')!=cfg['token']):
                    return dict(error='NAS-Kennung stimmt nicht überein.')
                if not window.create_confirmation_dialog(NAME,
                        f'Alle neuen Fotos aus {src} einschließlich Unterordnern nach {dst} kopieren? Der Kameraspeicher bleibt unverändert.'):
                    return {}
                db.execute('CREATE TABLE IF NOT EXISTS intake(path TEXT PRIMARY KEY,city TEXT,day TEXT)')
                db.execute('CREATE TABLE IF NOT EXISTS camera_seen(root TEXT,path TEXT,stamp TEXT,PRIMARY KEY(root,path))')
                excluded={Path(x) for x in self._state(db,'excludedFolders',[])}
                def walk(parent,recursive,errors):
                    for path in walk_files(parent,recursive,errors,excluded):
                        if parent==src:
                            if path.suffix.lower() not in FORMATS:
                                continue
                            key=(str(dst),str(path),str(nasimport.fingerprint(path)))
                            if db.execute('SELECT 1 FROM camera_seen WHERE root=? AND path=? AND stamp=?',key).fetchone():
                                continue
                        yield path
                def describe(path):
                    preview(path)
                    day,gps=metadata(path)
                    point=places.coordinates(gps)
                    city=db.execute('SELECT name FROM places WHERE key=?',(f'{point[0]:.2f},{point[1]:.2f}',)).fetchone() if point else None
                    return city[0] if city else '',day
                def record(path,out):
                    db.execute('INSERT OR REPLACE INTO camera_seen VALUES (?,?,?)',
                               (str(dst),str(path),str(nasimport.fingerprint(path))))
                result=nasimport.run(db,src,dst,True,False,walk,describe,record,self._stop,
                    lambda msg:window.evaluate_js("el('status').textContent="+json.dumps(msg)),copy_only=True,skip=excluded)
            if self._stop.is_set():
                return dict(message='Gestoppt · '+result)
            scan=self._scan(str(dst),str(self._dest or ''),True,True,True)
            return dict(message=result+' · '+scan,reload=True)
        except (ValueError,OSError) as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def google_status(self):
        return self._google.status()

    def google_action(self,action,ids=None):
        import webbrowser
        g=self._google
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            if action=='console':
                webbrowser.open('https://console.cloud.google.com/auth/clients')
                return {}
            if action=='setup':
                if g.status()['connected']:
                    raise connections.Problem('Bitte zuerst die Verbindung trennen.')
                choice=window.create_file_dialog(webview.OPEN_DIALOG,allow_multiple=False,file_types=('Google Desktop (*.json)',))
                if not choice:
                    return {}
                g.save('client',connections.client_config(choice[0]))
                return dict(message='Desktop-Client eingerichtet.')
            if action=='connect':
                g.connect()
                return dict(message='Google Fotos verbunden.')
            if action=='disconnect':
                if window.create_confirmation_dialog(NAME,'Google-Verbindung trennen und Zugriff widerrufen? Die Fotos bleiben erhalten.'):
                    return dict(message=g.disconnect())
                return {}
            if action=='cancel':
                g.cancel()
                return dict(message='Auswahl verworfen.')
            if action=='pick':
                g.pick()
                return dict(message='Fotos im Browser auswählen, bestätigen und hier abgleichen.')
            if not self._root:
                raise connections.Problem('Bitte zuerst eine Fotothek einrichten.')
            root=checked_folder(str(self._root),'Hauptfotothek')
            if root!=self._root or archived_path(root):
                raise connections.Problem('Bitte die Hauptfotothek prüfen.')
            with self._db() as db:
                cfg=self._state(db,'nasImport',None)
                if cfg and (root!=Path(cfg['dest']) or (root/'.butchies-fotosort-id').read_text('ascii')!=cfg['token']):
                    raise connections.Problem('NAS-Kennung stimmt nicht überein.')
            if action=='compare':
                return g.compare(root,walk_files,preview,self._stop)
            if action=='copy':
                if not window.create_confirmation_dialog(NAME,f'{len(g.pending)} neue Fotos nach {root} kopieren? Google-Originale bleiben erhalten.'):
                    return {}
                with self._db() as db:
                    db.execute('CREATE TABLE IF NOT EXISTS intake(path TEXT PRIMARY KEY,city TEXT,day TEXT)')
                count=g.copy(root,metadata,self._stop)
                result=self._scan(str(root),str(self._dest or ''),True,True,True)
                return dict(message=f'{count} kopiert · {result}',reload=True)
            if action=='upload':
                paths=[]
                with self._db() as db:
                    private=self._state(db,'muted',[])+(self._hidden(db)['names'] if not self._unlocked else [])
                    names=self._state(db,'names',{})
                    for i in dict.fromkeys(ids or []):
                        path=self._files[i][0]
                        item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(i,)).fetchone()[0])
                        if (item.get('deleted') or archived_path(path) or path.resolve(strict=True)!=path
                            or any(names.get(str(f[0]),'').strip().lower() in private for f in item['faces'])):
                            raise connections.Problem('Auswahl nicht verfügbar.')
                        paths.append(path)
                if paths and window.create_confirmation_dialog(NAME,
                        f'{len(paths)} ausgewählte Dateien einschließlich eingebetteter GPS-Daten an das verbundene Google-Konto senden?\n'
                        +'\n'.join(p.name for p in paths[:8])+'\nEs werden keine vorhandenen Fotos überschrieben.'):
                    return dict(message=g.upload(paths))
                return {}
            return dict(error='Unbekannte Aktion.')
        except connections.Problem as exc:
            return dict(error=str(exc))
        except InterruptedError:
            return dict(error='Abgebrochen.')
        except Exception:
            if action=='setup':
                return dict(error='Bitte die heruntergeladene JSON-Datei eines Google-Desktopclients wählen.')
            return dict(error='Vorgang fehlgeschlagen. Verbindung, Freigabe und Google-Anmeldung prüfen. Bereits übertragene Fotos bleiben erhalten.')
        finally:
            self._busy.release()

    def open_google(self,takeout=False):
        import webbrowser
        return webbrowser.open('https://takeout.google.com/' if takeout else 'https://photos.google.com/')

    def compare_google(self,folder):
        if not self._busy.acquire(False):
            return dict(error='Bitte den Scan abwarten.')
        try:
            self._stop.clear()
            root=checked_folder(folder,'Entpackter Google-Export')
            if not self._root or archived_path(root):
                return dict(error='Bitte zuerst eine Fotothek öffnen und einen separaten Export wählen.')
            nasimport.check_roots(root,self._root)
            errors=[]
            def entries(parent):
                for p in walk_files(parent,True,errors):
                    if self._stop.is_set():
                        raise InterruptedError()
                    if p.suffix.lower() in FORMATS:
                        try:
                            with p.open('rb') as f:
                                yield p,nasimport.digest(f,self._stop)
                        except InterruptedError:
                            raise
                        except OSError as exc:
                            errors.append(exc)
            library={sha for p,sha in entries(self._root)}
            same=missing=0
            samples=[]
            for path,sha in entries(root):
                if sha in library:
                    same+=1
                else:
                    missing+=1
                    if len(samples)<50:
                        samples.append(str(path.relative_to(root)))
            return dict(same=same,missing=missing,errors=len(errors),samples=samples)
        except (OSError,ValueError) as e:
            return dict(error=str(e) or 'Abgebrochen')
        finally:
            self._busy.release()

    def open_maps(self,query=''):
        import webbrowser
        import urllib.parse
        url='https://www.google.com/maps/'
        if query.strip():
            url+='search/?api=1&query='+urllib.parse.quote(query.strip()[:240],safe='')
        return webbrowser.open(url,new=2)

    def coordinates_from_clipboard(self):
        """Nur auf Klick lesen. Nur gültige Koordinaten an die Oberfläche reichen."""
        import ctypes
        if os.name!='nt':
            return ''
        u=ctypes.windll.user32
        k=ctypes.windll.kernel32
        u.GetClipboardData.restype=ctypes.c_void_p
        k.GlobalLock.restype=ctypes.c_void_p
        if not u.OpenClipboard(None):
            return ''
        try:
            handle=u.GetClipboardData(13)
            if not handle:
                return ''
            h=ctypes.c_void_p(handle)
            pointer=k.GlobalLock(h)
            if not pointer:
                return ''
            try:
                raw=ctypes.wstring_at(pointer)
                return raw.strip() if map_point(raw) else ''
            finally:
                k.GlobalUnlock(h)
        finally:
            u.CloseClipboard()

    def day_title(self,day,title):
        if not day or len(day)>32 or len(title)>100:
            return dict(error='Ungültige Eingabe.')
        with self._db() as db:
            titles=self._state(db,'dayTitles',{})
            if title.strip():
                titles[day]=title.strip()
            else:
                titles.pop(day,None)
            self._set_state(db,'dayTitles',titles)
            return titles

    def rename_entry(self,index,label,folder=False):
        if not self._locating.acquire(False):
            return dict(error='Bitte GPS-Abgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            path=self._files[index][0]
            src=path.parent if folder else path
            if (folder and str(src) not in self.event_folders(index)) or archived_path(src):
                return dict(error='Nur Unterordner einer Fotoquelle lassen sich umbenennen.')
            if not src.exists() or src.resolve()!=src or CONFIG.resolve().is_relative_to(src) or BASE.resolve().is_relative_to(src):
                return dict(error='Pfad nicht verfügbar oder geschützt.')
            label=label.strip()
            if (not label or label.endswith('.') or label.casefold()=='alte erinnerungen'
                    or label.casefold()==TRASH.casefold() or re.search(r'[<>:"/\\|?*\x00-\x1f]',label)
                    or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)(\..*)?',label)):
                return dict(error='Ungültiger Windows-Name.')
            dst=src.with_name(label if folder else label+src.suffix)
            if os.path.lexists(dst):
                return dict(error='Dieser Name ist bereits vergeben.')
            if not window.create_confirmation_dialog(NAME,f'Original umbenennen?\n{src}\n→ {dst}'):
                return dict(cancelled=True)
            updates={}
            moved=False
            try:
                with self._db() as db:
                    db.execute('BEGIN IMMEDIATE')
                    for i,old,data in db.execute('SELECT id,path,data FROM photos').fetchall():
                        old=Path(old)
                        if old!=src and not (folder and old.is_relative_to(src)):
                            continue
                        new=dst/old.relative_to(src) if folder else dst
                        item=json.loads(data)
                        if folder:
                            root=Path(item.get('sourceRoot') or self._root)
                            if root.is_relative_to(src):
                                raise ValueError('Ein weiterer Fotoquellordner wäre betroffen.')
                            item['folder']=str(new.parent.relative_to(root))
                        else:
                            item['name']=new.name
                        db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(new),json.dumps(item),i))
                        updates[i]=dict(path=str(new),folder=item['folder'],name=item['name'])
                    if index not in updates or os.path.lexists(dst):
                        raise ValueError('Pfad wurde geändert.')
                    src.rename(dst)
                    moved=True
            except Exception:
                if moved and not os.path.lexists(src):
                    dst.rename(src)
                raise
            for i,entry in updates.items():
                self._files[i]=(Path(entry['path']),self._files[i][1])
            return dict(changed=updates)
        except Exception as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def add_gps(self,indices,coordinates=None,city=None):
        exact=map_point(coordinates) if coordinates is not None else None
        if coordinates is not None and exact is None:
            return dict(error='Bitte gültige Koordinaten eingeben, z. B. 50.927, 11.586.')
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                todo=[]
                for index in dict.fromkeys(indices):
                    item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()[0])
                    path=self._files[index][0]
                    if ((exact or item.get('city')) and not item.get('gps') and not item.get('deleted')
                            and path.suffix.lower() in ({'.jpg','.jpeg'}|VIDEOS)):
                        todo.append((index,path,item))
            if not todo:
                return dict(error='Keine geeigneten JPGs oder Videos ohne GPS gefunden.')
            names=[] if exact else sorted({item['city'] for _,_,item in todo if not item.get('geo')})
            if names and not self._prefs['online']:
                return dict(error='Für die Ortsmitte bitte die Online-Ortssuche in den Einstellungen aktivieren.')
            points={}
            try:
                for name in names:
                    time.sleep(1.1)
                    if not self._prefs['online']:
                        return dict(error='Online-Ortssuche deaktiviert.')
                    points[name]=places.find(name)
            except (OSError,ValueError) as exc:
                return dict(error=f'Orte konnten nicht abgefragt werden: {exc}')
            lines='\n'.join(f'{n}: '+(f'{p[0]:.4f}, {p[1]:.4f}' if p else 'nicht gefunden') for n,p in points.items())
            if exact:
                lines=f'{exact[0]:.8f}, {exact[1]:.8f} · {len(indices)-len(todo)} übersprungen'
            if not window.create_confirmation_dialog(NAME,f'GPS für {len(todo)} Dateien übernehmen? JPGs werden geändert, Video-GPS wird nur im Katalog gespeichert.\n{lines}\nAufnahmedatum und Bild bleiben unverändert.'):
                return dict(written={})
            written={}
            failed=''
            for index,path,item in todo:
                point=exact or item.get('geo') or points[item['city']]
                if not point:
                    continue
                try:
                    if path.suffix.lower() in VIDEOS:
                        item['gps']=videomedia.gps_text(*point)
                    else:
                        exifgps.write_gps(path,*point)
                        item['gps']=metadata(path)[1]
                except (OSError,ValueError,KeyError,struct.error) as exc:
                    failed=f'{path.name}: {exc}'
                    continue
                if exact:
                    item.pop('suggest',None)
                    item['geo']=list(exact)
                    if city and city.strip():
                        item['city']=city.strip()
                with self._db() as db:
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),index))
                written[index]=item['gps']
            return dict(written=written,error=failed)
        finally:
            self._busy.release()

    def _state(self,db,key,default):
        row=db.execute('SELECT value FROM state WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else default

    def _set_state(self,db,key,value):
        db.execute('INSERT OR REPLACE INTO state VALUES (?,?)',(key,json.dumps(value)))

    def ai_places(self):
        """Orte für Fotos ohne GPS offline bestimmen; Ergebnis sind nur Vorschläge."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            self._report('Ortsdaten vorbereiten')
            return self._place_suggestions()
        finally:
            self._busy.release()

    def _place_suggestions(self,start=0,root=None):
        with self._db() as db:
            names=self._state(db,'names',{})
            private=set(self._hidden(db)['names']+self._state(db,'muted',[])+self._state(db,'own',[]))
            rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos ORDER BY id')]
        blocked=set(self.exclusions()['indices'])
        rows=[r for r in rows if r[0] not in blocked and not r[2].get('deleted') and (root is None or r[1].is_relative_to(root))
              and not any(names.get(str(f[0]),'').strip().lower() in private for f in r[2]['faces'])]
        todo=[r for r in rows if r[0]>=start and not (r[2].get('gps') or r[2].get('city') or r[2].get('suggest'))]
        error=''
        if todo:
            def load(path,item):
                image=rotation.turned(preview(path),item.get('turns',0))
                return image,offline.features(image,[f[1:5] for f in item['faces']],item['w'])
            buildings=offline.Buildings()
            times={}
            per_city={}
            known_rows=[r for r in rows if r[2].get('city')]
            for pos,(idx,path,item) in enumerate(known_rows):
                self._report('Bekannte Orte vergleichen',pos,len(known_rows),path.name)
                if self._stop.is_set():
                    break
                if not item.get('city'):
                    continue
                point=places.coordinates(item.get('gps'))
                value=(item['city'],list(point) if point else item.get('geo'),item['name'])
                when=offline.taken(path)
                if when:
                    times.setdefault(when.date(),[]).append((when,value))
                # höchstens 40 Vergleichsbilder je Ort
                if per_city.get(item['city'],0)<40:
                    try:
                        buildings.add(value,load(path,item)[1])
                        per_city[item['city']]=per_city.get(item['city'],0)+1
                    except Exception:
                        pass
            self._report('Texterkennung laden …')
            try:
                signs=offline.Signs()
            except Exception as exc:
                signs=None
                error=f'Schilder lesen nicht möglich: {exc}'
            for number,(idx,path,item) in enumerate(todo):
                if self._stop.is_set():
                    break
                self._report('Ortsvorschläge prüfen',number,len(todo),path.name,'GPS, Aufnahmezeit, Gebäude und Schilder')
                try:
                    if metadata(path)[1]:     # hat inzwischen GPS
                        continue
                    image,found=load(path,item)
                    when=offline.taken(path)
                    hint=offline.nearby(when,times.get(when.date(),[])) if when else None
                    hit=buildings.find(found)
                    folder=signs.match(item.get('importFolder') or path.parent.name) if signs else None
                    sign=None
                    if signs:
                        try:
                            sign=signs.find(image)
                        except Exception as exc:
                            error=f'Schilder teilweise nicht lesbar: {exc}'
                    suggest=offline.proposal(hit,sign,folder,hint)
                except Exception:
                    continue
                if suggest:
                    item['suggest']=suggest
                    with self._db() as db:
                        db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
        with self._db() as db:
            open_items=[(i,json.loads(d)) for i,d in db.execute('SELECT id,data FROM photos ORDER BY id')]
        suggestions=[dict(index=i,name=d['name'],thumb=d['thumb'],city=d['suggest']['city'],why=d['suggest']['why'])
                     for i,d in open_items
                     if i>=start and d.get('suggest') and not d.get('city') and not d.get('deleted')
                     and not any(names.get(str(f[0]),'').strip().lower() in private for f in d['faces'])]
        return dict(suggestions=suggestions,error=error)

    def apply_places(self,accepted,rejected):
        """Bestätigte Vorschläge übernehmen, abgelehnte verwerfen."""
        done={}
        with self._db() as db:
            for idx in [*accepted,*rejected]:
                item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(idx,)).fetchone()[0])
                suggestion=item.pop('suggest',None)
                if suggestion and idx in accepted and not item.get('city'):
                    item['city']=suggestion['city']
                    if suggestion.get('geo'):
                        item['geo']=suggestion['geo']
                    done[idx]=item['city']
                db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
        return done

    def locate(self,once=None):
        """Für Fotos ohne Ort den Namen aus den GPS-Daten holen. Handeinträge bleiben."""
        if not self._locating.acquire(False):
            return ''
        try:
            self._report('GPS-Daten lesen',canStop=False)
            allow=set(once) if once is not None else None
            with self._db() as db:
                names=self._state(db,'names',{})
                private=set(self._hidden(db)['names']+self._state(db,'muted',[])+self._state(db,'own',[]))
                rows=[(i,json.loads(d)) for i,d in db.execute('SELECT id,data FROM photos ORDER BY id')]
                known=dict(db.execute('SELECT key,name FROM places'))
            todo=[]
            for idx,item in rows:
                if allow is not None and idx not in allow:continue
                if any(names.get(str(f[0]),'').strip().lower() in private for f in item.get('faces',[])):continue
                point=places.coordinates(item.get('gps'))
                if point and not item.get('city') and not item.get('deleted'):
                    todo.append((idx,point))
            found=failures=0
            for n,(idx,(lat,lon)) in enumerate(todo):
                self._report('GPS-Orte ermitteln',n,len(todo),detail=f'{found} Orte gefunden',canStop=False)
                key=f'{lat:.2f},{lon:.2f}'   # etwa 1 km: spart Anfragen
                if key not in known:
                    if allow is None and not self._prefs['online']:
                        continue
                    try:
                        time.sleep(1.1)
                        if allow is None and not self._prefs['online']:
                            break
                        known[key]=places.lookup(lat,lon)
                        failures=0
                    except (OSError,ValueError) as exc:
                        failures+=1
                        if failures==3:
                            return f'Orte konnten nicht abgefragt werden: {exc}'
                        continue
                name=known[key]
                if not name:
                    continue
                if self._busy.locked():
                    self._wait_idle()
                with self._db() as db:
                    db.execute('INSERT OR REPLACE INTO places VALUES (?,?)',(key,name))
                    item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(idx,)).fetchone()[0])
                    if item.get('city') or item.get('deleted'):
                        continue
                    item['city']=name
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
                found+=1
                window.evaluate_js(f'setCity({idx},{json.dumps(name)})')
            self._report('GPS-Orte ermittelt',len(todo),len(todo),canStop=False)
            return f'{found} Orte aus GPS ergänzt' if found else ''
        finally:
            self._locating.release()

    def find_place_once(self,text):
        if not text.strip() or len(text)>120:return dict(error='Ortsnamen prüfen.')
        if not self._locating.acquire(False):return dict(error='Ortsabgleich läuft.')
        try:
            self._report('Ortsnamen online prüfen',detail=text,canStop=False)
            time.sleep(1.1)
            point=places.find(text.strip())
            if not point:return dict(error='Kein Treffer')
            time.sleep(1.1)
            return dict(city=places.lookup(*point))
        except (OSError,ValueError):return dict(error='Ortssuche nicht erreichbar.')
        finally:self._locating.release()

    def _wait_idle(self):
        while self._busy.locked():
            time.sleep(.5)

    def own_folders(self):
        with self._db() as db:
            return self._state(db,'own',[])

    def set_own_folder(self,name,enabled):
        name=name.strip().lower()
        if not name:
            return dict(error='Bitte der Person zuerst einen Namen geben.')
        with self._db() as db:
            names=set(self._state(db,'own',[]))
            names.add(name) if enabled else names.discard(name)
            self._set_state(db,'own',sorted(names))
        return {}

    def covers(self):
        with self._db() as db:
            return {str(g):image for g,image in db.execute('SELECT grp,image FROM face_covers')}

    def _analyze(self,db,ai,idx,item,im):
        """Gesichter eines Fotos speichern, noch ohne Personen."""
        found=list(ai.scan(im))
        previous=list(db.execute('SELECT box,vector,quality,good,usable,crop FROM faces WHERE photo=?',(idx,)))
        db.execute('DELETE FROM faces WHERE photo=?',(idx,))
        looks={}
        for face in found:
            box=list(face['box'])
            crop=face_cover(im,box) if face['usable'] else ''
            if crop:looks[json.dumps(box)]=appearance(im,box)
            db.execute('INSERT INTO faces VALUES (?,?,?,?,?,?,?)',(idx,json.dumps(box),face['vector'].tobytes(),
                       face['quality'],face['good'],face['usable'],crop))
        # bisherige Rahmen (mit ihren Namen) auf die neue Bildgröße umrechnen
        if item.get('w') and item.get('h'):
            sx,sy=im.width/item['w'],im.height/item['h']
            item['faces']=[[f[0],f[1]*sx,f[2]*sy,f[3]*sx,f[4]*sy,*f[5:]] for f in item.get('faces',[])]
        # Preserve a missing reference when a detector misses a previously marked face.
        for raw,vector,q,good,usable,crop in previous:
            old=json.loads(raw)
            if not item.get('w') or not item.get('h'):continue
            scaled=[old[0]*sx,old[1]*sy,old[2]*sx,old[3]*sy]
            if not any(f[6:]==['manual'] and overlap(scaled,f[1:5])>.3 for f in item['faces']):continue
            if any(overlap(scaled,f['box'])>.3 for f in found):continue
            db.execute('INSERT INTO faces VALUES (?,?,?,?,?,?,?)',(idx,json.dumps(scaled),vector,q,good,usable,crop))
        item.update(w=im.width,h=im.height,analyzed=True,looks=looks)

    def _regroup(self,db,review=False,ai=None):
        """Alle gespeicherten Gesichter gemeinsam zu Personen sortieren."""
        self._report('Gesichtsmerkmale laden',canStop=False)
        names={int(k):v for k,v in self._state(db,'names',{}).items() if v.strip()}
        rows={i:json.loads(d) for i,d in db.execute('SELECT id,data FROM photos ORDER BY id')}
        faces=[]
        detections={}
        for photo,raw in db.execute('SELECT photo,box FROM faces'):
            detections.setdefault(photo,[]).append(json.loads(raw))
        for photo,box,vector,quality,good,usable,crop in db.execute('SELECT * FROM faces'):
            item=rows.get(photo)
            if not item or item.get('deleted') or not item.get('analyzed'):
                continue
            look=item.get('looks',{}).get(box)
            box=json.loads(box)
            matched=[f for f in item['faces'] if overlap(box,f[1:5])>.3]
            manual=[f for f in matched if f[6:]==['manual']]
            if len(manual)>1:continue
            prev=manual[0] if manual else max(matched,key=lambda f:overlap(box,f[1:5]),default=None)
            if manual and (not usable or sum(overlap(b,manual[0][1:5])>.3 for b in detections[photo])!=1):continue
            label=names.get(prev[0],'').strip().lower() if prev else ''
            if manual and not label:continue
            faces.append(dict(photo=photo,box=box,vector=np.frombuffer(vector,dtype='<f4'),quality=quality,
                              good=bool(good),usable=bool(usable),crop=crop,label=label,
                              manual=bool(manual),look=look,day=item.get('day'),prior=prev[0] if prev else None))
        ignored=[np.frombuffer(b,dtype='<f4') for (b,) in db.execute('SELECT vector FROM face_ignored')]
        # Keep a local recognition anchor even if the last original was archived.
        present={f['label'] for f in faces}
        for label,vector in db.execute('SELECT label,vector FROM muted_faces'):
            if label in present:
                continue
            if label not in {v.strip().lower() for v in names.values()}:
                names[max([*names,*(f[0] for item in rows.values() for f in item['faces'])],default=-1)+1]=label
            faces.append(dict(photo=-len(faces)-1,label=label,vector=np.frombuffer(vector,dtype='<f4'),
                              good=True,usable=True,crop='',quality=0))
        private=set(self._state(db,'muted',[])+self._hidden(db)['names']+self._state(db,'own',[]))
        def grouping(done,total):
            if review and self._stop.is_set():raise InterruptedError('Personenscan angehalten.')
            self._report('2/3 · Gesichter gruppieren' if review else 'Gesichter gruppieren',done,total,detail=f'{len(faces)} Gesichter im Vergleich',canStop=review)
        persons=group_faces(faces,ignored,self._state(db,'min_photos',4),progress=grouping)
        if review:
            def progress(i,total):
                if self._stop.is_set():raise InterruptedError('Intensivsuche angehalten.')
                self._report('3/3 · Intensivsuche',i,total,detail='Noch nicht zugeordnete Gesichter')
            intensive(faces,persons,ignored,private,ai,progress)
        queue=[]
        named={}
        for gid in sorted(names):
            named.setdefault(names[gid].strip().lower(),gid)
        # Fotos, die noch nicht neu gescannt sind, behalten ihre Zuordnung
        reserved={f[0] for item in rows.values() for f in item.get('faces',[]) if not item.get('analyzed') or f[6:]==['manual']}
        reserved.update(f[0] for item in rows.values() if not item.get('deleted') for f in item.get('faces',[]) if f[0] in names)
        used=set(named.values())|reserved
        assigned={i:[] for i,item in rows.items() if item.get('analyzed') and not item.get('deleted')}
        kept={str(gid):names[gid] for label,gid in named.items()
              if any(f[0] in reserved and names.get(f[0],'').strip().lower()==label
                     for item in rows.values() for f in item.get('faces',[]))}
        saved={g:image for g,image in db.execute('SELECT grp,image FROM face_covers WHERE quality>=1e12')}
        db.execute('DELETE FROM face_covers')
        chosen=[(np.frombuffer(v,dtype='<f4'),image) for v,image in db.execute('SELECT vector,image FROM face_chosen')]
        number=0
        from collections import Counter
        old_ids={f['prior'] for f in faces if f.get('prior') is not None}
        for person in persons:
            label=next((faces[i]['label'] for i in person if faces[i]['label']),'')
            if label:
                gid=named[label]
                kept[str(gid)]=names[gid]
            else:
                votes=Counter(faces[i]['prior'] for i in person if faces[i].get('prior') is not None and faces[i]['prior'] not in used)
                while number in used or number in old_ids:
                    number+=1
                gid=votes.most_common(1)[0][0] if votes else number
                used.add(gid)
            for i in person:
                face=faces[i]
                if face['photo']<0 or face.get('manual'):
                    continue
                assigned[face['photo']].append([gid,*face['box'],face['quality']])
            best=max((faces[i] for i in person if faces[i]['crop'] and not (label and 'review' in faces[i])),default=None,
                     key=lambda face:(face['good'],face['quality']))
            # selbst gewähltes Titelbild geht vor
            own=next((image for vector,image in chosen
                      if any(float(faces[i]['vector']@vector)>0.999 for i in person)),None)
            if not own and label and gid in saved:
                own=saved[gid]
            if own:
                db.execute('INSERT OR REPLACE INTO face_covers VALUES (?,?,?)',(gid,1e12,own))
            elif best:
                db.execute('INSERT OR REPLACE INTO face_covers VALUES (?,?,?)',(gid,best['quality'],best['crop']))
        for gid,cover in saved.items():
            if gid in reserved:
                db.execute('INSERT OR IGNORE INTO face_covers VALUES (?,?,?)',(gid,1e12,cover))
        changed={}
        for pos,(idx,found) in enumerate(assigned.items()):
            item=rows[idx]
            self._report('Zuordnungen speichern',pos,len(assigned),item.get('name',''),canStop=False)
            manual=[f for f in item['faces'] if f[6:]==['manual']]
            found[:]=manual+[f for f in found if all(m[0]!=f[0] for m in manual)]
            # Keep named assignments even when a scan missed the face.
            for f in item['faces']:
                if f[0] in names and not any(g[0]==f[0] or overlap(f[1:5],g[1:5])>.3 for g in found):
                    found.append(f)
            item['faces']=found
            db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
            if idx<len(self._files):
                self._files[idx]=(self._files[idx][0],{f[0] for f in found})
            changed[idx]=dict(faces=found,w=item['w'],h=item['h'])
        self._set_state(db,'names',kept)
        if review:
            for f in faces:
                if 'review' not in f or f['photo']<0:continue
                i=f['photo']
                item=rows[i]
                if any(names.get(m[0],'').strip().lower() in private for m in item['faces']):continue
                match=next((m for m in item['faces'] if overlap(f['box'],m[1:5])>.3),None)
                if match and (match[0] in names or match[6:]==['manual']):continue
                queue.append(dict(index=i,box=f['box'],score=f['review'],replace=match[0] if match else None))
        return dict(photos=changed,names=kept,review=queue)

    def face_choices(self,group):
        """Bilder einer Person, aus denen man das Titelbild wählen kann; beste zuerst."""
        found=[]
        with self._db() as db:
            for idx,data in db.execute('SELECT id,data FROM photos').fetchall():
                for face in json.loads(data)['faces']:
                    if face[0]!=int(group):
                        continue
                    for rowid,box,quality,crop in db.execute(
                            'SELECT rowid,box,quality,crop FROM faces WHERE photo=?',(idx,)):
                        if crop and overlap(json.loads(box),face[1:5])>0.3:
                            found.append((quality,rowid,crop))
        return [dict(key=rowid,image=crop) for _,rowid,crop in sorted(found,reverse=True)[:60]]

    def set_cover(self,group,key):
        with self._db() as db:
            row=db.execute('SELECT vector,crop FROM faces WHERE rowid=?',(int(key),)).fetchone()
            if not row:
                return dict(error='Bild nicht mehr vorhanden.')
            # frühere Wahl für diese Person ersetzen
            own={face['key'] for face in self.face_choices(group)}
            if int(key) not in own:
                return dict(error='Titelbild nicht verfügbar.')
            for other in own:
                old=db.execute('SELECT vector FROM faces WHERE rowid=?',(other,)).fetchone()
                db.execute('DELETE FROM face_chosen WHERE vector=?',(old[0],))
            # Store a separate JPEG with each available recognition anchor.
            for other in own:
                db.execute('INSERT INTO face_chosen SELECT vector,? FROM faces WHERE rowid=?',(row[1],other))
            db.execute('INSERT OR REPLACE INTO face_covers VALUES (?,?,?)',(int(group),1e12,row[1]))
        return dict(image=row[1])

    def min_photos(self):
        with self._db() as db:
            return self._state(db,'min_photos',4)

    def regroup(self,min_photos):
        """Nur neu sortieren, ohne die Fotos noch einmal zu lesen."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                if not db.execute('SELECT 1 FROM faces LIMIT 1').fetchone():
                    return dict(error='Bitte zuerst „Alles neu einscannen“.')
                self._set_state(db,'min_photos',max(1,int(min_photos)))
                return self._regroup(db)
        finally:
            self._busy.release()

    def rebuild(self):
        """Erst alle Fotos auf Gesichter scannen, danach gemeinsam einsortieren."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            self._report('Personenscan vorbereiten')
            with self._db() as db:
                rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos ORDER BY id')]
                # abgebrochenen Lauf fortsetzen
                run=self._state(db,'run',None) or os.urandom(6).hex()
                self._set_state(db,'run',run)
            blocked=set(self.exclusions()['indices'])
            rows=[r for r in rows if r[0] not in blocked and not r[2].get('deleted')]
            self._report('Gesichtserkennung starten',0,len(rows))
            ai=Faces()
            errors=0
            for number,(idx,path,item) in enumerate(rows):
                if self._stop.is_set():
                    return dict(error='Angehalten. Beim nächsten Start geht es an dieser Stelle weiter.')
                if item.get('run')==run:
                    continue
                self._report('1/3 · Gesichter suchen',number,len(rows),path.name,f'{errors} Lesefehler')
                try:
                    im=rotation.turned(preview(path),item.get('turns',0))
                    with self._db() as db:
                        self._analyze(db,ai,idx,item,im)
                        item['run']=run
                        db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
                except Exception:
                    errors+=1
                    if errors>max(20,len(rows)//10):
                        return dict(error='Zu viele Fotos nicht lesbar. NAS erreichbar?')
            self._report('2/3 · Personen vorbereiten')
            with self._db() as db:
                try:result=self._regroup(db,review=True,ai=ai)
                except InterruptedError as exc:return dict(error=str(exc))
                result['review']=[r for r in result['review'] if r['index'] not in blocked]
                self._set_state(db,'run',None)
            return result
        finally:
            self._busy.release()

    def _hidden(self,db):
        row=db.execute("SELECT value FROM state WHERE key='hidden'").fetchone()
        return json.loads(row[0]) if row else dict(salt='',hash='',names=[])

    def hidden(self):
        with self._db() as db:
            data=self._hidden(db)
            muted=self._state(db,'muted',[])
        return dict(muted=muted,names=data['names'],set=bool(data['hash']),unlocked=self._unlocked)

    def unlock(self,password):
        with self._db() as db:
            data=self._hidden(db)
        self._unlocked=bool(data['hash']) and password_hash(password,data['salt'])==data['hash']
        return self._unlocked

    def authorize_assignment(self,index,password,batch=None):
        """One short-lived grant for this image, without unlocking the gallery."""
        self._assignment=None
        if type(index) is not int or not 0<=index<len(self._files):
            return ''
        with self._db() as db:
            hidden=self._hidden(db)
        if not hidden['hash'] or password_hash(password,hidden['salt'])!=hidden['hash']:
            return ''
        token=os.urandom(24).hex()
        self._assignment=(token,index,self._files[index][0],time.monotonic()+180,tuple(batch or []))
        return token

    def lock(self):
        self._assignment=None
        self._unlocked=False

    def hide_person(self,name,password):
        name=name.strip().lower()
        if not name:
            return dict(error='Bitte der Person zuerst einen Namen geben.')
        with self._db() as db:
            data=self._hidden(db)
            if not data['hash']:
                if len(password)<4:
                    return dict(error='Passwort: mindestens 4 Zeichen.')
                data['salt']=os.urandom(16).hex()
                data['hash']=password_hash(password,data['salt'])
            elif password_hash(password,data['salt'])!=data['hash']:
                return dict(error='Falsches Passwort.')
            data['names']=sorted(set(data['names'])|{name})
            db.execute("INSERT OR REPLACE INTO state VALUES ('hidden',?)",(json.dumps(data),))
        self._unlocked=False
        return {}

    def unhide_person(self,name):
        if not self._unlocked:
            return dict(error='Zuerst mit Passwort entsperren.')
        with self._db() as db:
            data=self._hidden(db)
            data['names']=[n for n in data['names'] if n!=name.strip().lower()]
            db.execute("INSERT OR REPLACE INTO state VALUES ('hidden',?)",(json.dumps(data),))
        return {}

    def _stash_context(self,db):
        roots=[self._root]
        nas=self._state(db,'nasImport',{}) or {}
        if nas.get('dest'):
            roots.append(Path(nas['dest']))
        saved=self._state(db,'stashBase','')
        root=self._root or (roots[-1] if len(roots)>1 else None)
        base=Path(saved) if saved else stash.default_base(root) if root else None
        private=set(self._state(db,'muted',[])+self._hidden(db)['names'])
        rows=[(i,Path(p),json.loads(raw)) for i,p,raw in db.execute('SELECT id,path,data FROM photos ORDER BY id')]
        return base,roots,private,rows,self._state(db,'names',{})

    def stash_info(self):
        with self._db() as db:
            base,roots,private,rows,names=self._stash_context(db)
        if not base:
            return dict(base='',pending=0,back=0)
        return dict(base=str(base),pending=len(stash.plan(rows,names,private,base,roots)),
                    back=len(stash.plan(rows,names,private,base,roots,True)))

    def choose_stash(self):
        """Grundordner für ausgeblendete Personen wählen; Unterordner entstehen selbst."""
        value=self.choose_folder()
        if not value:
            return dict(cancelled=True)
        try:
            base=checked_folder(value,'Ordner für Ausgeblendete')
        except ValueError as exc:
            return dict(error=str(exc))
        with self._db() as db:
            nas=(self._state(db,'nasImport',{}) or {}).get('dest')
            # Hauptordner gewählt: Unterordner anlegen, damit der Rest weiter gescannt wird
            if any(root==base or root.is_relative_to(base) for root in (self._root,Path(nas) if nas else None) if root):
                base=base/'Ausgeblendet'/'Personen'
            self._set_state(db,'stashBase',str(base))
        return dict(base=str(base))

    def stash_hidden(self,back=False):
        """Dateien ausgeblendeter Personen verschieben, mit back=True zurücklegen."""
        if not self._locating.acquire(False):
            return dict(error='Bitte Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            with self._db() as db:
                base,roots,private,rows,names=self._stash_context(db)
                todo=stash.plan(rows,names,private,base,roots,back) if base else []
            if not todo:
                return dict(changed={},message='Keine Dateien zu verschieben.')
            text=(f'{len(todo)} Datei(en) an den ursprünglichen Ort zurücklegen?' if back else
                  f'{len(todo)} Datei(en) ausgeblendeter Personen verschieben nach\n{base}\n\n'
                  'Auch Gruppenbilder. Darunter je Person ein Ordner mit der bisherigen Ordnerstruktur.\n'
                  'Im Windows-Explorer bleiben sie sichtbar. Anderer Zielordner: Einstellungen → Personen.')
            if not window.create_confirmation_dialog(NAME,text):
                return dict(changed={},cancelled=True,message='Nichts verschoben.')
            items={i:item for i,_,item in rows}
            changed,failed={},[]
            with self._db() as db:
                tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for number,(idx,source,target,owners) in enumerate(todo):
                    if self._stop.is_set():
                        break
                    self._report('Ausgeblendete verschieben',number,len(todo),source.name)
                    if idx>=len(self._files) or self._files[idx][0]!=source:
                        failed.append(source.name+': Fotothek geändert')
                        continue
                    try:
                        target=stash.move(source,target,self._stop)
                    except (OSError,ValueError) as exc:
                        failed.append(f'{source.name}: {exc}')
                        continue
                    item=items[idx]
                    if back:
                        item.pop('stash',None)
                        item.pop('stashFor',None)
                    else:
                        item.update(stash=str(source),stashFor=owners)
                    item.update(name=target.name,folder=target.parent.name)
                    db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(target),json.dumps(item),idx))
                    for table in {'hashes','intake'}&tables:
                        db.execute(f'DELETE FROM {table} WHERE path=?',(str(target),))
                        db.execute(f'UPDATE {table} SET path=? WHERE path=?',(str(target),str(source)))
                    # sofort sichern: nach Abbruch stimmt der Katalog
                    db.commit()
                    self._files[idx]=(target,self._files[idx][1])
                    changed[idx]=dict(name=item['name'],folder=item['folder'],stash=item.get('stash',''),
                                      stashFor=item.get('stashFor',[]))
            message=f'{len(changed)} Datei(en) verschoben.'
            if failed:
                message+=f' {len(failed)} nicht: '+failed[0]
            return dict(changed=changed,message=message)
        finally:
            self._busy.release()
            self._locating.release()

    def unite_places(self):
        """Getrennte Ortsordner (auch mit Zeitraum) zu Ort/Datum vereinen."""
        if not self._locating.acquire(False):
            return dict(error='Bitte Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            with self._db() as db:
                cfg=self._state(db,'nasImport',{}) or {}
                root=Path(cfg['dest']) if cfg.get('dest') else self._root
                if not root:
                    return dict(error='Bitte zuerst den Fotoordner öffnen.')
                excluded=[Path(x) for x in self._state(db,'excludedFolders',[])]
                private=set(self._state(db,'muted',[])+self._hidden(db)['names']+self._state(db,'own',[]))
                rows=[(i,Path(p),json.loads(raw)) for i,p,raw in db.execute('SELECT id,path,data FROM photos ORDER BY id')]
                todo=stash.plan_places(rows,self._state(db,'names',{}),private,root,excluded)
            if not todo:
                return dict(changed={},message='Die Ortsordner sind schon vereint.')
            examples=list(dict.fromkeys(f'{a.parent.relative_to(root)} → {b.parent.relative_to(root)}' for _,a,b in todo))
            if not window.create_confirmation_dialog(NAME,f'{len(todo)} Datei(en) in {root} nach Ort\\Datum verschieben?\n\n'
                    +'\n'.join(examples[:8])+'\n\nNichts wird überschrieben. Nur leere Ordner werden entfernt.'):
                return dict(changed={},cancelled=True,message='Nichts verschoben.')
            items={i:item for i,_,item in rows}
            changed,failed,parents={},[],set()
            with self._db() as db:
                tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for number,(idx,source,dst) in enumerate(todo):
                    if self._stop.is_set():
                        break
                    self._report('Ortsordner vereinen',number,len(todo),source.name)
                    if idx>=len(self._files) or self._files[idx][0]!=source:
                        failed.append(source.name+': Fotothek geändert')
                        continue
                    try:
                        dst=stash.move(source,dst,self._stop)
                    except (OSError,ValueError) as exc:
                        failed.append(f'{source.name}: {exc}')
                        continue
                    item=items[idx]
                    item.pop('mergedFolder',None)
                    item.update(name=dst.name,folder=str(dst.parent.relative_to(root)))
                    db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(dst),json.dumps(item),idx))
                    for table in {'hashes','intake'}&tables:
                        db.execute(f'DELETE FROM {table} WHERE path=?',(str(dst),))
                        db.execute(f'UPDATE {table} SET path=? WHERE path=?',(str(dst),str(source)))
                    db.commit()
                    self._files[idx]=(dst,self._files[idx][1])
                    changed[idx]=dict(name=item['name'],folder=item['folder'])
                    parents.add(source.parent)
                # neue Importe ebenfalls nach Ort\Datum
                if cfg.get('compact'):
                    cfg['compact']=False
                    self._set_state(db,'nasImport',cfg)
            for parent in sorted(parents,key=lambda p:len(p.parts),reverse=True):
                while parent!=root and parent.is_relative_to(root):
                    try:
                        parent.rmdir()          # scheitert, wenn noch etwas darin liegt
                    except OSError:
                        break
                    parent=parent.parent
            message=f'{len(changed)} Datei(en) verschoben.'
            if failed:
                message+=f' {len(failed)} nicht: '+failed[0]
            return dict(changed=changed,message=message)
        finally:
            self._busy.release()
            self._locating.release()

    def trash(self,indices):
        """Fotos auf dem NAS in den Papierkorb-Ordner neben dem Original verschieben."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            if not window.create_confirmation_dialog(NAME,f'{len(indices)} Foto(s) löschen?\nSie werden auf dem Laufwerk in den Ordner {TRASH} verschoben.'):
                return dict(removed=[])
            removed=[]
            failed=''
            with self._db() as db:
                for index in indices:
                    source=self._files[index][0]
                    folder=source.parent/TRASH
                    dest=folder/source.name
                    number=1
                    try:
                        folder.mkdir(exist_ok=True)
                        while dest.exists():
                            dest=folder/f'{source.stem} ({number}){source.suffix}'
                            number+=1
                        source.rename(dest)
                    except OSError as exc:
                        failed=str(exc)
                        continue
                    item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()[0])
                    item.update(deleted=True,faces=[])
                    db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(dest),json.dumps(item),index))
                    db.commit()
                    self._files[index]=(dest,set())
                    removed.append(index)
            return dict(removed=removed,error='Nicht gelöscht: '+failed if failed else '')
        finally:
            self._busy.release()

    def _remap(self,db,mapping):
        """Gesichter auf neue Gruppen umhängen; Ziel None entfernt sie."""
        for idx,data in db.execute('SELECT id,data FROM photos').fetchall():
            item=json.loads(data)
            if not any(f[0] in mapping for f in item['faces']):
                continue
            item['faces']=[[mapping.get(f[0],f[0]),*f[1:]] for f in item['faces'] if mapping.get(f[0],f[0]) is not None]
            db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
            if idx<len(self._files):
                self._files[idx]=(self._files[idx][0],{f[0] for f in item['faces']})
        for old,new in mapping.items():
            cover=db.execute('SELECT quality,image FROM face_covers WHERE grp=?',(old,)).fetchone()
            db.execute('DELETE FROM face_covers WHERE grp=?',(old,))
            if cover and new is not None:
                best=db.execute('SELECT quality FROM face_covers WHERE grp=?',(new,)).fetchone()
                if not best or cover[0]>best[0]:
                    db.execute('INSERT OR REPLACE INTO face_covers VALUES (?,?,?)',(new,*cover))

    def _merge(self,db,names):
        """Gleicher Name = gleiche Person."""
        first,mapping={},{}
        for gid in sorted(int(k) for k,v in names.items() if v.strip()):
            keep=first.setdefault(names[str(gid)].strip().lower(),gid)
            if keep!=gid:
                mapping[gid]=keep
        self._remap(db,mapping)
        for old in mapping:
            names.pop(str(old),None)
        self._set_state(db,'names',names)
        return dict(map={str(k):v for k,v in mapping.items()},names=names)

    def ignore(self,group):
        """Statue, Bild, Puppe: Gruppe entfernen und künftig überspringen."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                # Merkmale merken, damit diese Figur auch beim Neusortieren wegbleibt
                for idx,data in db.execute('SELECT id,data FROM photos').fetchall():
                    for face in json.loads(data)['faces']:
                        if face[0]!=int(group):
                            continue
                        for rowid,box,vector in db.execute('SELECT rowid,box,vector FROM faces WHERE photo=?',(idx,)).fetchall():
                            if overlap(json.loads(box),face[1:5])>0.3:
                                db.execute('INSERT INTO face_ignored VALUES (?)',(vector,))
                                db.execute('DELETE FROM faces WHERE rowid=?',(rowid,))
                self._remap(db,{int(group):None})
                row=db.execute("SELECT value FROM state WHERE key='names'").fetchone()
                names=json.loads(row[0]) if row else {}
                names.pop(str(group),None)
                db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(names),))
            return dict(map={str(group):None},names=names)
        finally:
            self._busy.release()

    def assign_location(self,indices,city,overwrite=False):
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            city=city.strip()
            if not city or len(city)>160:
                return dict(error='Bitte einen gültigen Ort eingeben.')
            changed=[]
            with self._db() as db:
                names=self._state(db,'names',{})
                private=self._state(db,'muted',[])+(self._hidden(db)['names'] if not self._unlocked else [])
                for i in dict.fromkeys(indices):
                    row=db.execute('SELECT data FROM photos WHERE id=?',(i,)).fetchone()
                    if not row:
                        continue
                    item=json.loads(row[0])
                    if item.get('deleted') or item.get('city')==city or (item.get('city') and not overwrite):
                        continue
                    if any(names.get(str(f[0]),'').strip().lower() in private for f in item['faces']):
                        continue
                    item.pop('suggest',None)
                    item.pop('geo',None)
                    item['city']=city
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),i))
                    changed.append(i)
            return dict(changed=changed)
        finally:
            self._busy.release()

    def folder_person(self,ids,profile,name,grant=None):
        """Add catalog tags in one transaction without changing face samples or files."""
        if not self._busy.acquire(False):return dict(error='Bitte Scan abwarten.')
        try:
            if not ids or any(type(i)!=int or not 0<=i<len(self._files) for i in ids):
                return dict(error='Ordnerauswahl erneut öffnen.')
            changes={}
            with self._db() as db:
                db.execute('BEGIN IMMEDIATE')
                names=self._state(db,'names',{})
                if profile is None:
                    name=name.strip()
                    if not name or len(name)>100:return dict(error='Bitte einen Namen eingeben.')
                    profile=next((int(k) for k,v in names.items() if v.strip().casefold()==name.casefold()),None)
                    if profile is None:
                        profile=1+max([-1,*map(int,names),*(g for _,groups in self._files for g in groups)])
                        names[str(profile)]=name
                    else:
                        name=names[str(profile)].strip()
                        if name.lower() in self._state(db,'muted',[]):
                            return dict(error='Bitte das ausgeblendete Profil aus der Liste auswählen.')
                if type(profile)!=int or names.get(str(profile),'').strip()!=name or (not name and not any(profile in groups for _,groups in self._files)):
                    return dict(error='Bitte ein aktuelles Profil aus der Liste wählen.')
                locked=[] if self._unlocked else self._hidden(db)['names']
                if name.lower() in locked:
                    auth=self._assignment
                    if not auth or auth[:3]!=(grant,ids[0],self._files[ids[0]][0]) or time.monotonic()>auth[3] or auth[4:]!=(tuple(ids),):
                        return dict(error='Geschützte Profile erneut entsperren.')
                private=set(locked+self._state(db,'muted',[]))
                for i in dict.fromkeys(ids):
                    row=db.execute('SELECT path,data FROM photos WHERE id=?',(i,)).fetchone()
                    if not row or Path(row[0])!=self._files[i][0]:raise ValueError('Fotothek geändert.')
                    item=json.loads(row[1])
                    faces=item['faces']
                    if item.get('deleted') or any(f[0]==profile or names.get(str(f[0]),'').strip().lower() in private for f in faces):continue
                    faces.append([profile,0,0,0,0,0,'manual'])
                    changes[i]=faces
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),i))
                if changes:self._set_state(db,'names',names)
            self._assignment=None
            for i,faces in changes.items():self._files[i]=(self._files[i][0],{f[0] for f in faces})
            return dict(changes=changes,names=names)
        except ValueError as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()

    def manual_person(self,index,name,rect,remove=None,profile=None,replace=None,grant=None):
        """Nur die Markierung im aktuellen Bild ändern, nie die ganze Person."""
        if not self._busy.acquire(False):
            return dict(error='Bitte Scan abwarten.')
        try:
            if type(index) is not int or not 0<=index<len(self._files):
                return dict(error='Bild nicht verfügbar.')
            with self._db() as db:
                row=db.execute('SELECT path,data FROM photos WHERE id=?',(index,)).fetchone()
                if not row or Path(row[0])!=self._files[index][0]:
                    return dict(error='Fotothek wurde geändert.')
                item=json.loads(row[1])
                names=self._state(db,'names',{})
                faces=item['faces']
                private=self._state(db,'muted',[])+(self._hidden(db)['names'] if not self._unlocked else [])
                if item.get('deleted') or any(names.get(str(f[0]),'').strip().lower() in private for f in faces):
                    return dict(error='Bild nicht verfügbar.')
                if remove is not None:
                    faces[:]=[f for f in faces if not (f[0]==remove and f[6:]==['manual'])]
                else:
                    name=name.strip()
                    if not name or len(name)>100 or (profile is None and name.lower() in private):
                        return dict(error='Bitte einen verfügbaren Namen auswählen oder eingeben.')
                    tag=rect is None and not any(f[3] and f[4] for f in faces)
                    if tag:rect=[0,0,1,1]
                    if not isinstance(rect,list) or len(rect)!=4 or not all(type(v) in (float,int) and 0<=v<=1 for v in rect):
                        return dict(error='Ungültiger Rahmen.')
                    x,y,w,h=rect
                    if min(w,h)<=0 or x+w>1.000001 or y+h>1.000001:
                        return dict(error='Rahmen außerhalb des Fotos.')
                    box=[x*item['w'],y*item['h'],w*item['w'],h*item['h']]
                    if tag:box=[0,0,0,0]
                    gid=next((int(k) for k,v in names.items() if v.strip().lower()==name.lower()),None)
                    if profile is not None:
                        if type(profile) is not int:
                            return dict(error='Ungültige Person.')
                        actual=names.get(str(profile),'').strip()
                        label=actual.lower()
                        if label in self._hidden(db)['names'] and not self._unlocked:
                            auth=self._assignment
                            if not auth or auth[:3]!=(grant,index,self._files[index][0]) or time.monotonic()>auth[3]:
                                return dict(error='Bitte geschützte Profile erneut entsperren.')
                        if ((not actual and not any(profile in groups for _,groups in self._files))
                                or (actual or 'Person '+str(profile+1))!=name):
                            return dict(error='Profil geändert. Bitte erneut auswählen.')
                        if gid is not None and gid!=profile:
                            return dict(error='Dieser Name gehört bereits zu einem anderen Profil.')
                        gid=profile
                    if replace is not None:
                        match=next((f for f in faces if f[0]==replace and overlap(box,f[1:5])>.85),None)
                        if not match:
                            return dict(error='Rahmen geändert. Bitte neu öffnen.')
                        faces.remove(match)
                    if any(f[0]==gid for f in faces):
                        return dict(error='Diese Person ist auf dem Foto bereits markiert.')
                    if any(overlap(box,f[1:5])>0.3 for f in faces):
                        return dict(error='Hier gibt es schon einen Rahmen. Bitte vorhandene Markierung prüfen.')
                    if gid is None:
                        gid=1+max([-1,*map(int,names),*(g for _,groups in self._files for g in groups)])
                        names[str(gid)]=name
                        self._set_state(db,'names',names)
                    if profile is not None and not names.get(str(gid)):
                        names[str(gid)]=name
                        self._set_state(db,'names',names)
                    faces.append([gid,*box,0,'manual'])
                db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),index))
            self._assignment=None
            self._files[index]=(Path(row[0]),{f[0] for f in faces})
            return dict(faces=faces,names=names)
        finally:
            self._busy.release()

    def annotate(self,names,changes):
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(names),))
            for idx,city,day in changes:
                result=db.execute('SELECT data FROM photos WHERE id=?',(idx,)).fetchone()
                if result:
                    item=json.loads(result[0])
                    if city!=item.get('city'):
                        item.pop('geo',None)
                    item.update(city=city,day=day)
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
            # Gleicher Name = gleiche Person
            return self._merge(db,dict(names))

    def preferences(self,auto,small,mode,size,adaptive,fit,online=False,startPage=2,blocks=None,off=None,gridStyle=''):
        if not isinstance(blocks,list) or sorted(blocks)!=list(range(6)):
            blocks=list(range(6))
        off=[i for i in blocks if i in (off or [])][:5]
        self._prefs=dict(startPage=startPage if startPage in range(4) else 2,blocks=blocks,off=off,
                         gridStyle=gridStyle if gridStyle in ('list','square') else '',online=bool(online),auto=bool(auto),small=bool(small),mode=int(mode),size=max(100,min(360,int(size))),
                         adaptive=bool(adaptive),fit="cover" if fit=="cover" else "contain")
        CONFIG.parent.mkdir(parents=True,exist_ok=True)
        CONFIG.write_text(json.dumps(self._prefs),'utf8')

    def update_ready(self):
        return bool(self._pending and (self._prefs['auto'] or self._manual_update)
                    and not self._busy.locked() and not self._locating.locked())

    def install_pending(self):
        if not self.update_ready() or not self._locating.acquire(False):
            return False
        if not self._busy.acquire(False):
            self._locating.release()
            return False
        try:
            path,digest=self._pending
            if not updates.verified(path,digest):
                self._pending=None
                self._message='Update-Datei geändert. Bitte nochmals prüfen.'
                return False
            self._message='FotoSort wird aktualisiert und neu gestartet.'
            self._installing=True
            window.destroy()
            return True
        finally:
            self._busy.release()
            self._locating.release()

    def check(self,manual=False):
        if manual:
            self._manual_update=True
        if self._pending or not self._update.acquire(False):
            return
        try:
            self._message='Suche und lade verfügbare Updates …'
            self._pending=updates.download()
            self._message='Update geprüft · Neustart nach Abschluss laufender Vorgänge' if self._pending else 'Auf dem neuesten Stand'
        except Exception as e:
            self._message='Updateprüfung fehlgeschlagen: '+str(e)
        finally:
            self._update.release()

    def status(self):
        return self._message

    def geometry(self):
        return None if frame.ismax(frame.hwnd) else frame.bounds()

    def resize(self,x,y,width,height):
        frame.resize(x,y,width,height)

    def file_info(self,index,reveal=False):
        p=self._files[index][0]
        if reveal:
            subprocess.Popen([str(Path(os.environ['SystemRoot'])/'explorer.exe'),'/select,',str(p)])
        return dict(path=str(p),size=p.stat().st_size)

    def control(self,action):
        if action=='close':
            if not self._busy.locked():
                window.destroy()
            else:
                self._stop.set()
                return 'Vorgang wird beendet. Danach erneut schließen.'
        if action=='min':
            window.minimize()
        if action=='max':
            if window.native.is_fullscreen:
                window.toggle_fullscreen()
            elif frame.ismax(frame.hwnd):
                window.restore()
            else:
                window.maximize()
        if action=='full':
            window.toggle_fullscreen()
        if action=='stop':
            self._stop.set()

    def destination(self,value):
        if self._busy.locked():
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            path=checked_folder(value,'Zielordner')
            if self._root and path.is_relative_to(self._root):
                return dict(error='Ziel außerhalb des Fotoordners wählen.')
        except ValueError as exc:
            return dict(error=str(exc))
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('dest',?)",(str(path),))
        self._dest=path
        return dict(path=str(path))

    def rename_profile(self,gid,previous,value):
        if not self._busy.acquire(False):
            return dict(error='Bitte den Scan abwarten.')
        try:
            name=value.strip()
            key=str(gid)
            if not name or len(name)>100:
                return dict(error='Bitte einen Namen mit höchstens 100 Zeichen eingeben.')
            with self._db() as db:
                names=self._state(db,'names',{})
                if names.get(key,'')!=previous or (key not in names and not any(gid in groups for _,groups in self._files)):
                    return dict(error='Personenliste wurde geändert. Bitte neu öffnen.')
                old=previous.strip().lower()
                new=name.lower()
                hidden=self._hidden(db)
                if old in hidden['names'] and not self._unlocked:
                    return dict(error='Zuerst entsperren.')
                if new!=old and (new in hidden['names'] or new in self._state(db,'muted',[]) or
                        any(v.strip().lower()==new for v in names.values())):
                    return dict(error='Name bereits vergeben. Bitte einen anderen Namen wählen.')
                if old and old!=new:
                    for field in ('muted','own'):
                        labels=self._state(db,field,[])
                        if old in labels:
                            self._set_state(db,field,sorted((set(labels)-{old})|{new}))
                    if old in hidden['names']:
                        hidden['names']=sorted((set(hidden['names'])-{old})|{new})
                        self._set_state(db,'hidden',hidden)
                    db.execute('UPDATE muted_faces SET label=? WHERE label=?',(new,old))
                    for idx,raw in db.execute('SELECT id,data FROM photos').fetchall():
                        item=json.loads(raw)
                        if old in item.get('stashFor',[]):
                            item['stashFor']=[new if n==old else n for n in item['stashFor']]
                            db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
                names[key]=name
                self._set_state(db,'names',names)
                return dict(names=names)
        finally:
            self._busy.release()

    def mute_person(self,gid,enabled=True):
        if self._busy.locked():
            return dict(error='Bitte den Scan abwarten.')
        with self._db() as db:
            names=self._state(db,'names',{})
            key=str(gid)
            if not names.get(key,'').strip():
                names[key]='Person '+str(int(gid)+1)+' · '+os.urandom(3).hex()
                self._set_state(db,'names',names)
            muted=set(self._state(db,'muted',[]))
            (muted.add if enabled else muted.discard)(names[key].strip().lower())
            label=names[key].strip().lower()
            db.execute('DELETE FROM muted_faces WHERE label=?',(label,))
            if enabled:
                for photo,box,vector in db.execute('SELECT photo,box,vector FROM faces ORDER BY quality DESC'):
                    if photo>=len(self._files) or int(gid) not in self._files[photo][1]:
                        continue
                    data=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(photo,)).fetchone()[0])
                    if any(f[0]==int(gid) and overlap(json.loads(box),f[1:5])>0.3 for f in data['faces']):
                        db.execute('INSERT OR IGNORE INTO muted_faces VALUES (?,?)',(label,vector))
                        if db.execute('SELECT count(*) FROM muted_faces WHERE label=?',(label,)).fetchone()[0]>=12:
                            break
            self._set_state(db,'muted',sorted(muted))
            return dict(names=names)

    def check_nas(self):
        if not self._busy.acquire(False):
            return 'Bitte laufenden Scan abwarten.'
        try:
            self._stop.clear()
            with self._db() as db:
                cfg=self._state(db,'nasImport',None)
                if not cfg:
                    return 'Keine NAS-Fotothek eingerichtet.'
                root=checked_folder(cfg['dest'],'NAS')
                if root!=Path(cfg['dest']) or (root/'.butchies-fotosort-id').read_text('ascii')!=cfg['token']:
                    return 'NAS-Kennung geändert. Prüfung abgebrochen.'
                return nasimport.check_all(db,root,walk_files,self._stop,self._report)
        except (OSError,ValueError) as exc:
            return str(exc)
        finally:
            self._busy.release()

    def stop_import(self):
        if not self._busy.locked():
            with self._db() as db:
                self._set_state(db,'nasImport',None)

    def import_nas(self,source=None,dest=None,recursive=True,folder_mode=False,recognize=True,locations=True,videos=True,compact=False):
        if not self._locating.acquire(False):
            return dict(error='Bitte den Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Scan abwarten.')
        try:
            self._stop.clear()
            with self._db() as db:
                saved=self._state(db,'nasImport',None)
                automatic=source is None
                if automatic:
                    if not saved:
                        return dict(cancelled=True)
                    source,dest,recursive,folder_mode=[saved[k] for k in ('source','dest','recursive','folder')]
                    recognize=saved.get('recognize',True)
                    locations=saved.get('locations',True)
                    videos=saved.get('videos',False)
                    compact=saved.get('compact',False)
                self._report('Eingangsordner prüfen',detail=source)
                root=checked_folder(source,'Eingang').resolve(strict=True)
                exclusions={Path(x) for x in self._state(db,'excludedFolders',[])}
                if self._state(db,'stashBase',''):
                    exclusions.add(Path(self._state(db,'stashBase','')))
                def filtered(parent,recurse,errors):
                    return walk_files(parent,recurse,errors,exclusions)
                mobileMarker=Path(dest)/'Handy-Eingang'/'.eingang'
                try:mobile=mobileMarker.stat().st_mtime_ns
                except OSError:mobile=None
                if automatic and mobile==self._state(db,'mobileStamp',None) and root==Path(source) and not self._state(db,'pendingCatalog',False):
                    failures=[]
                    for path in filtered(root,recursive,failures):
                        if self._stop.is_set():
                            return dict(message='Gestoppt')
                        ext=path.suffix.lower()
                        if ext in FORMATS and (videos or ext not in VIDEOS):
                            break
                    else:
                        if failures:
                            return dict(error='Scanordner teilweise nicht lesbar · '+str(failures[0]))
                        return dict(idle=True,message='0 neu')
                self._report('NAS-Verbindung prüfen',detail=dest)
                nas=checked_folder(dest,'NAS').resolve(strict=True)
                nasimport.check_roots(root,nas)
                if self._stop.is_set():
                    return dict(message='Gestoppt')
                config=dict(source=str(root),dest=str(nas),recursive=recursive,folder=folder_mode)
                if automatic and config!= {k:saved[k] for k in config}:
                    raise ValueError('Ordnerzuordnung geändert.')
                marker=nas/'.butchies-fotosort-id'
                if saved and saved.get('videos',False)==videos and all(saved.get(k)==v for k,v in config.items()):
                    if marker.read_text('ascii')!=saved['token']:
                        raise ValueError('NAS-Kennung geändert. Import gestoppt.')
                else:
                    if not window.create_confirmation_dialog(NAME,
                            ('Fotos und Videos' if videos else 'Nur Fotos')+' bei jedem Start automatisch importieren?\nEingang: '+str(root)+
                            (' (mit Unterordnern)' if recursive else ' (ohne Unterordner)')+
                            '\nHauptfotothek: '+str(nas)+'\nNach SHA-256-Prüfung werden die Quelldateien dauerhaft gelöscht, auch bei identischem Inhalt. Eine separate Sicherung wird empfohlen.'):
                        return dict(cancelled=True)
                    if not marker.exists():
                        with marker.open('x',encoding='ascii') as f:
                            f.write(os.urandom(24).hex())
                if self._stop.is_set():
                    return dict(message='Gestoppt')
                config.update(compact=bool(compact and not folder_mode),videos=bool(videos),recognize=bool(recognize),locations=bool(locations))
                config['token']=marker.read_text('ascii')
                if len(config['token'])!=48 or linked(marker):
                    raise ValueError('NAS-Kennung ungültig.')
                self._set_state(db,'nasImport',config)
                db.executemany('INSERT OR REPLACE INTO state VALUES (?,?)',[('source',str(nas)),('dest','')])
                db.commit()
                db.execute('CREATE TABLE IF NOT EXISTS intake(path TEXT PRIMARY KEY,city TEXT,day TEXT)')
                lookup={Path(p):i for i,p in db.execute('SELECT id,path FROM photos')}
                known=dict(db.execute('SELECT key,name FROM places'))
                details={}
                source_folders={}
                matching={}
                if videos and not folder_mode:
                    for raw_path,raw_data in db.execute('SELECT path,data FROM photos'):
                        existing=Path(raw_path)
                        if not existing.is_relative_to(nas) or archived_path(existing) or existing.suffix.lower() in VIDEOS:
                            continue
                        entry=json.loads(raw_data)
                        if entry.get('deleted') or not entry.get('city') or not entry.get('day'):
                            continue
                        folder=existing.parent
                        if folder.name.casefold()=='raw':
                            folder=folder.parent
                        matching.setdefault((entry['city'].strip().casefold(),entry['day']),set()).add(folder)

                cities_cache=None
                def city_for(point):
                    nonlocal cities_cache
                    if not locations or not point:
                        return ''
                    key=f'{point[0]:.2f},{point[1]:.2f}'
                    if known.get(key):
                        return known[key]
                    if cities_cache is None:
                        import geonamescache
                        cities=list(geonamescache.GeonamesCache(min_city_population=1000).get_cities().values())
                        cities_cache=(np.array([(c['latitude'],c['longitude']) for c in cities]),cities)
                    coords,cities=cities_cache
                    distances=(coords[:,0]-point[0])**2+((coords[:,1]-point[1])*np.cos(np.radians(point[0])))**2
                    idx=int(distances.argmin())
                    if distances[idx] <= (5/111)**2:
                        known[key]=re.sub(r'[<>:"/\\|?*\x00-\x1f]','-',cities[idx]['name'])
                    return known.get(key,'')
                def describe(path):
                    details[path]=read_metadata(path)
                    return details[path]
                def read_metadata(path):
                    preview(path)
                    day,gps=metadata(path)
                    point=places.coordinates(gps)
                    city=city_for(point)
                    if path in lookup:
                        item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(lookup[path],)).fetchone()[0])
                        return item.get('city') or city,item.get('day') or day
                    return city,day
                def record(path,out):
                    self._set_state(db,'pendingCatalog',True)
                    if marker.read_text('ascii')!=config['token']:
                        raise ValueError('NAS-Kennung geändert')
                    if out not in lookup:
                        source_folders[out]=path.parent.name
                        city,day=details[path]
                        db.execute('INSERT OR REPLACE INTO intake VALUES (?,?,?)',(str(out),city,day))
                        db.commit()
                    if path in lookup and out not in lookup:
                        idx=lookup[path]
                        item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(idx,)).fetchone()[0])
                        if item.get('deleted') or not item.get('analyzed'):
                            return
                        item.update(fresh=os.urandom(12).hex(),sourceRoot=str(nas),folder=str(out.parent.relative_to(nas)),name=out.name)
                        db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(out),json.dumps(item),idx))
                        db.commit()
                        lookup[out]=idx
                def progress(msg):
                    window.evaluate_js("el('status').textContent="+json.dumps(msg))
                inventory=[]
                result=nasimport.run(db,root,nas,recursive,folder_mode,filtered,describe,record,self._stop,progress,report=self._report,videos=videos,matching=matching,inventory=inventory,compact=config["compact"],skip=exclusions)
                self._files=[(Path(p),{f[0] for f in json.loads(d)['faces']}) for p,d in db.execute('SELECT path,data FROM photos ORDER BY id')]
            if not self._stop.is_set():
                self._report('NAS-Fotothek aktualisieren')
                start=len(self._files)
                result+=' · '+self._scan(str(nas),'',True,recognize,True,city_for,source_folders,inventory)
                indexed={f[0] for f in self._files} if mobile else set()
                if mobile and not self._stop.is_set() and not any(p.parent==mobileMarker.parent and p.suffix.lower() in FORMATS and p not in indexed for p in inventory):
                    with self._db() as db:
                        db.execute("INSERT OR REPLACE INTO state(key,value) VALUES('mobileStamp',?)",(json.dumps(mobile),))
                cities_cache=None
                if locations and len(self._files)>start and not self._stop.is_set():
                    self._report('Orte ermitteln')
                    proposals=self._place_suggestions(start,nas)
                    if proposals['suggestions']:
                        result+=' · '+str(len(proposals['suggestions']))+' Ortsvorschläge unter Einstellungen → Orte'
                    if proposals.get('error'):
                        result+=' · '+proposals['error']
            else:
                result='Gestoppt · '+result
            return dict(message=result,addedFrom=None if self._stop.is_set() else start)
        except Exception as exc:
            return dict(error='NAS-Import angehalten · '+str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def scan(self,source,dest,recursive,recognize):
        if not self._busy.acquire(False):
            return
        try:
            self._stop.clear()
            self._report('Ordner prüfen',detail=source)
            return self._scan(source,dest,recursive,recognize)
        finally:
            self._busy.release()

    def _scan(self,source,dest,recursive,recognize,silent=False,city_for=None,source_folders=None,inventory=None):
        emit=(lambda code:None) if silent else window.evaluate_js
        try:
            root=checked_folder(source,'Fotoordner')
            if archived_path(root):
                return 'Ausgeblendet ist vom Scan ausgeschlossen.'
            target_dir=checked_folder(dest,'Zielordner') if dest.strip() else None
        except ValueError as exc:
            return str(exc)
        if target_dir and target_dir.is_relative_to(root):
            return 'Ziel außerhalb des Fotoordners wählen.'
        with self._db() as db:
            if db.execute('SELECT COUNT(*) FROM photos').fetchone()[0]!=len(self._files):
                return 'Fotothek wurde geändert. Bitte neu öffnen.'
            db.executemany('INSERT OR REPLACE INTO state VALUES (?,?)',[
                ('source',str(root)),('dest',str(target_dir or '')),
                ('recursive',str(int(recursive))),('recognize',str(int(recognize)))])
        self._root,self._dest=root,target_dir
        known={p for p,_ in self._files}
        with self._db() as db:
            excluded={Path(x) for x in self._state(db,'excludedFolders',[])}
            hidden_base=self._state(db,'stashBase','')
            if hidden_base:
                excluded.add(Path(hidden_base))
            if self._state(db,'muted',[]) or self._hidden(db)['names']:
                recognize=True
        ai=None
        emit('startImport()')
        added=skipped=errors=0
        failed=[]
        self._report('Fotos suchen')
        batch=[]
        for p in (inventory if inventory is not None else walk_files(root,recursive,failed,excluded)):
            if self._stop.is_set():
                break
            if p.suffix.lower() in FORMATS:
                if inventory is not None and p in known:
                    skipped+=1
                    continue
                batch.append(p)
                if len(batch)%100==0:
                    self._report('Fotos suchen',detail=f'{len(batch)} gefunden')
        with self._db() as db:
            for i,p in enumerate(batch):
                if self._stop.is_set():
                    break
                self._report('Fotos und Gesichter analysieren' if recognize else 'Fotos einlesen',
                             i,len(batch),p.name,detail=f'{added} neu · {skipped} bekannt · {errors} Fehler')
                if p in known:
                    skipped+=1
                    if skipped%500==0:
                        emit(f'importProgress({added},{skipped})')
                    continue
                try:
                    if not p.is_file():
                        continue
                except OSError:
                    errors+=1
                    continue
                if recognize and ai is None:
                    ai=Faces()
                try:
                    im=preview(p)
                    day,gps=metadata(p)
                    row=dict(video=p.suffix.lower() in VIDEOS,fresh=os.urandom(12).hex(),sourceRoot=str(root),name=p.name,folder=str(p.parent.relative_to(root)) if p.parent!=root else root.name,
                             day=day,gps=gps,city='',faces=[])
                    if silent:
                        hint=db.execute('SELECT city,day FROM intake WHERE path=?',(str(p),)).fetchone()
                        if hint:
                            row.update(city=hint[0],day=hint[1])
                    if source_folders and p in source_folders:
                        row['importFolder']=source_folders[p]
                    if city_for and gps and not row['city']:
                        row['city']=city_for(places.coordinates(gps))
                    thumb=im.copy()
                    thumb.thumbnail((360,265))
                    row['thumb']=jpg(thumb)
                    if ai:
                        self._analyze(db,ai,len(self._files),row,im)
                    else:
                        row.update(w=im.width,h=im.height)
                except Exception:
                    errors+=1
                    continue
                data=json.dumps(row)
                db.execute('INSERT INTO photos VALUES (?,?,?)',(len(self._files),str(p),data))
                db.commit()
                known.add(p)
                self._files.append((p,set()))
                added+=1
                emit('addPhoto('+data+')')
        if ai and added:
            self._report('Personen zuordnen',detail=f'{added} neue Fotos · {skipped} bekannt',canStop=False)
            emit("el('status').textContent='Personen einsortieren …'")
            with self._db() as db:
                result=self._regroup(db)
            emit('applyPeople('+json.dumps(result)+')')
        if inventory is not None and not self._stop.is_set() and not errors:
            with self._db() as db:
                self._set_state(db,'pendingCatalog',False)
        return ('Gestoppt' if self._stop.is_set() else 'Scan abgeschlossen')+f' · {added} neu · {skipped} bereits vorhanden · {errors} Fehler'+(f' · {len(failed)} Ordner ohne Zugriff' if failed else '')

    def organize_nas(self,indices=None,label='',destination=None):
        """Only rename within the verified share. Never copy/delete or overwrite media."""
        if not self._locating.acquire(False):
            return dict(error='Bitte Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte Scan abwarten.')
        moved=[]
        try:
            with self._db() as db:
                db.execute('BEGIN IMMEDIATE')
                cfg=self._state(db,'nasImport',{})
                if not cfg:
                    raise ValueError('NAS-Hauptfotothek einrichten.')
                root=Path(cfg['dest'])
                marker=root/'.butchies-fotosort-id'
                def verify():
                    if root.resolve(strict=True)!=root or linked(marker) or marker.read_text('ascii')!=cfg['token']:
                        raise ValueError('NAS-Kennung geändert.')
                verify()
                merge=indices is not None
                wanted=set(indices or [])
                label=label.strip()
                drop=destination is not None
                if drop:
                    if not merge or not wanted or type(destination) is not int or not 0<=destination<len(self._files):
                        raise ValueError('Ungültiges Ziel.')
                    anchor=self._files[destination][0]
                    target_row=db.execute('SELECT path,data FROM photos WHERE id=?',(destination,)).fetchone()
                    if not target_row or Path(target_row[0])!=anchor or json.loads(target_row[1]).get('deleted'):
                        raise ValueError('Ziel wurde geändert.')
                    dropdir=anchor.parent
                    if dropdir.name.lower() in ('raw','videos') and dropdir!=root:
                        dropdir=dropdir.parent
                    if (not dropdir.is_relative_to(root) or archived_path(anchor) or anchor.resolve(strict=True)!=anchor
                            or not anchor.is_file() or linked(dropdir)):
                        raise ValueError('Zielordner nicht verfügbar.')
                elif merge:
                    if not wanted or not label or label.endswith('.') or label.lower() in ('raw','videos','ohne ort','alte erinnerungen'):
                        raise ValueError('Bitte einen gültigen gemeinsamen Ordnernamen eingeben.')
                    target(root,Path('test.jpg'),label,'01.01.2000')
                private=set(self._state(db,'muted',[])+self._hidden(db)['names']+self._state(db,'own',[]))
                names=self._state(db,'names',{})
                excluded=self._state(db,'excludedFolders',[])
                plan=[]
                reserved=set()
                folders=set()
                place=None
                if merge:
                    cities={}
                    for (raw,) in db.execute('SELECT data FROM photos'):
                        city=(json.loads(raw).get('city') or '').strip()
                        if city:
                            cities.setdefault(city.casefold(),city)
                    if drop:
                        parts=dropdir.relative_to(root).parts
                        place=stash.place_of(parts[0],cities) if parts else None
                    else:
                        chosen={(json.loads(raw).get('city') or '').strip() for i,raw in db.execute('SELECT id,data FROM photos') if i in wanted}-{''}
                        only=next(iter(chosen)) if len(chosen)==1 else None
                        place=stash.place_of(label,cities) or (only if re.fullmatch(stash.SPAN,label) else None)
                        if place and chosen-{place}:
                            place=None
                for i,path,raw in db.execute('SELECT id,path,data FROM photos'):
                    if merge and i not in wanted:
                        continue
                    src=Path(path)
                    item=json.loads(raw)
                    if (any(src.is_relative_to(x) for x in excluded) or item.get('deleted') or item.get('stash') or not src.is_relative_to(root) or archived_path(src)
                            or any(names.get(str(f[0]),'').strip().lower() in private for f in item['faces'])):
                        continue
                    if i>=len(self._files) or self._files[i][0]!=src:
                        raise ValueError('Fotothek geändert. Bitte neu öffnen.')
                    parts=src.parent.relative_to(root).parts
                    if parts and parts[-1].lower() in ('raw','videos'):
                        parts=parts[:-1]
                    city=(item.get('city') or '').strip()
                    day=item.get('day') or 'Ohne Datum'
                    if merge:
                        wanted.discard(i)
                        folders.add(src.parent)
                        base=dropdir if drop else root/label
                    else:
                        # Only standard layouts. Preserve event folders and manual combinations.
                        if item.get('mergedFolder') or cfg.get('folder') or any('hochzeit' in s.lower() for s in parts):
                            continue
                        if parts and not (len(parts)==2 and re.fullmatch(r'\d{2}\.\d{2}\.\d{4}|Ohne Datum',parts[1])
                                          or len(parts)==1 and parts[0] in ('Ohne Ort',city,item.get('sortedCity'))):
                            continue
                        if city:
                            base=target(root,Path('test.jpg'),city,'01.01.2000').parent.parent
                        else:
                            if not re.fullmatch(r'\d{2}\.\d{2}\.\d{4}|Ohne Datum',day):
                                continue
                            base=root/'Ohne Ort'/day
                    dst=media_path(base,src)
                    if merge and place and (not city or city.casefold()==place.casefold()):
                        dst=stash.place_target(root,place,day,src)
                    if src==dst:
                        continue
                    if any(dst.is_relative_to(x) for x in excluded):
                        raise ValueError('Zielordner wird ignoriert.')
                    if archived_path(dst) or not dst.is_relative_to(root) or dst.resolve()!=dst or src.resolve(strict=True)!=src or not src.is_file():
                        raise ValueError('Ungültiger NAS-Pfad: '+str(src))
                    n=1
                    while dst in reserved or os.path.lexists(dst):
                        n+=1
                        dst=dst.with_name(f'{src.stem} ({n}){src.suffix}')
                    reserved.add(dst)
                    plan.append((i,src,dst,item,nasimport.fingerprint(src)))
                if merge and (wanted or (not drop and len(folders)<2)):
                    raise ValueError('Bitte mindestens zwei verfügbare Ordner auswählen.')
                if not merge and cfg.get('folder'):
                    return dict(error='Ereignisablage aktiv. Zuerst unter Scan & Ordner die Ablage „Ort · nur ohne Ort nach Datum“ wählen.')
                if not plan and (merge or cfg.get('compact')):
                    return dict(message='Keine passenden Dateien zu verschieben.')
                future=('Ziel: '+str(dropdir)+'\nAufnahmedatum und Ortsangabe bleiben erhalten.\n') if drop else '' if merge else 'Auch neue Importe nach Ort und nur bei fehlendem Ort nach Datum ablegen.\n'
                example='\n'.join(f'{a.relative_to(root)} → {b.relative_to(root)}' for _,a,b,_,_ in plan[:5])
                if not window.create_confirmation_dialog(NAME,f'{future}{len(plan)} Originaldateien auf dem NAS verschieben?\n{root}\n{example}\nGleiche Dateinamen werden nummeriert. Nur leere Quellordner werden entfernt.'):
                    return dict(cancelled=True)
                verify()
                if not merge:
                    cfg['compact']=True
                    self._set_state(db,'nasImport',cfg)
                self._stop.clear()
                changed={}
                for pos,(i,src,dst,item,stamp) in enumerate(plan):
                    self._report('NAS-Ordner zusammenführen' if merge else 'NAS ordnen',pos,len(plan),src.name)
                    if self._stop.is_set():
                        raise ValueError('Gestoppt. Änderungen werden zurückgesetzt.')
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    if (src.resolve(strict=True)!=src or dst.parent.resolve()!=dst.parent or os.path.lexists(dst)
                            or nasimport.fingerprint(src)!=stamp):
                        raise ValueError('Pfad oder Datei geändert: '+str(src))
                    src.rename(dst)
                    moved.append((src,dst))
                    if nasimport.fingerprint(dst)[:2]!=stamp[:2]:
                        raise ValueError('Datei nach Umbenennen verändert.')
                    item.update(folder=str(dst.parent.relative_to(root)),name=dst.name)
                    if merge:
                        item['mergedFolder']=True
                    else:
                        item['sortedCity']=item.get('city','')
                    db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(dst),json.dumps(item),i))
                    for table in ('hashes','intake'):
                        db.execute(f'DELETE FROM {table} WHERE path=?',(str(dst),))
                        db.execute(f'UPDATE {table} SET path=? WHERE path=?',(str(dst),str(src)))
                    changed[i]=dict(folder=item['folder'],name=dst.name)
            for i,_,dst,_,_ in plan:
                self._files[i]=(dst,self._files[i][1])
            for parent in {src.parent for src,_ in moved}:
                if parent!=root:
                    try:
                        if parent.resolve()==parent:
                            parent.rmdir()
                    except OSError:
                        pass
            return dict(changed=changed,compact=cfg.get('compact',False),message=f'{len(plan)} Dateien auf dem NAS verschoben.')
        except Exception as exc:
            failed=[]
            for src,dst in reversed(moved):
                try:
                    if os.path.lexists(src) or dst.resolve()!=dst or src.parent.resolve()!=src.parent:
                        raise OSError()
                    dst.rename(src)
                except OSError:
                    failed.append(str(dst))
            return dict(error=str(exc)+(' · Rücknahme fehlgeschlagen, bitte prüfen: '+', '.join(failed) if failed else ''))
        finally:
            self._busy.release()
            self._locating.release()

    def assign_video(self,index,folder):
        """Move one clip under a selected library folder, never replace an existing file."""
        if not self._locating.acquire(False):
            return dict(error='Bitte Ortsabgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte Scan abwarten.')
        try:
            if type(index) is not int or not 0<=index<len(self._files):
                raise ValueError('Video nicht verfügbar.')
            src,groups=self._files[index]
            with self._db() as db:
                row=db.execute('SELECT path,data FROM photos WHERE id=?',(index,)).fetchone()
                if not row or Path(row[0])!=src:
                    raise ValueError('Fotothek geändert.')
                data=json.loads(row[1])
                root=Path(data['sourceRoot']).resolve(strict=True)
                parent=checked_folder(folder,'Zielordner').resolve(strict=True)
                if parent.name.casefold()=='videos' and parent!=root:
                    parent=parent.parent
                dest=media_path(parent,src)
                if (src.suffix.lower() not in VIDEOS or data.get('deleted') or src.resolve(strict=True)!=src
                        or not src.is_relative_to(root) or not dest.is_relative_to(root) or archived_path(dest)
                        or dest.resolve()!=dest or archived_path(src)):
                    raise ValueError('Einen Ordner innerhalb der aktiven Fotothek wählen.')
                if dest==src:
                    return dict(error='Das Video ist bereits dort.')
                if os.path.lexists(dest):
                    raise ValueError('Im Ziel existiert bereits eine gleichnamige Datei.')
                parts=parent.relative_to(root).parts
                if len(parts)>=2 and re.fullmatch(r'\d{2}\.\d{2}\.\d{4}',parts[-1]):
                    datetime.strptime(parts[-1],'%d.%m.%Y')
                    data.update(day=parts[-1],city='' if parts[-2]=='Ohne Ort' else parts[-2])
                    data.pop('suggest',None)
                if not window.create_confirmation_dialog(NAME,
                        f'Video verschieben?\n{src}\n→ {dest}\nKatalog · {data.get("city","")} {data.get("day","")}\nDas Video selbst bleibt unverändert.'):
                    return {}
                dest.parent.mkdir(parents=True,exist_ok=True)
                if dest.resolve()!=dest or os.path.lexists(dest):
                    raise ValueError('Ziel hat sich geändert.')
                data['folder']=str(dest.parent.relative_to(root))
                db.execute('UPDATE photos SET path=?,data=? WHERE id=?',(str(dest),json.dumps(data),index))
                src.rename(dest)
                try:
                    db.commit()
                except Exception:
                    if not os.path.lexists(src):
                        dest.rename(src)
                    raise
            self._files[index]=(dest,groups)
            return dict(changed={k:data[k] for k in ('folder','city','day')})
        except (OSError,ValueError,KeyError) as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def play_video(self,index):
        if type(index) is not int or not 0<=index<len(self._files):
            return 'Video nicht verfügbar.'
        path=self._files[index][0]
        try:
            if path.suffix.lower() not in VIDEOS or not path.is_file() or path.resolve()!=path:
                return 'Video nicht verfügbar.'
            os.startfile(str(path))
        except OSError:
            return 'Bitte einen Windows-Videoplayer für dieses Format auswählen.'
        return ''

    def exclusions(self,path=None,remove=False,index=None):
        with self._db() as db:
            paths=set(self._state(db,'excludedFolders',[]))
            if index is not None:
                path=str(self._files[index][0].parent)
            if path:
                if self._busy.locked():
                    return dict(error='Bitte Scan abwarten.')
                if remove:
                    paths.discard(path)
                else:
                    try:
                        paths.add(str(Path(path).resolve(strict=True)))
                    except OSError as exc:
                        return dict(error=str(exc))
                self._set_state(db,'excludedFolders',sorted(paths))
            return dict(paths=sorted(paths),indices=[i for i,(p,_) in enumerate(self._files) if any(p.is_relative_to(x) for x in paths)])

    def edit_image(self,index,values,save=False,auto=False):
        from PIL import ImageEnhance,ImageFilter,ImageStat
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            path=self._files[index][0]
            with self._db() as db:
                row=db.execute('SELECT path,data FROM photos WHERE id=?',(index,)).fetchone()
                if any(path.is_relative_to(x) for x in self._state(db,'excludedFolders',[])) or not row or Path(row[0])!=path or archived_path(path) or path.resolve(strict=True)!=path:
                    raise ValueError('Foto nicht verfügbar.')
                data=json.loads(row[1])
                names=self._state(db,'names',{})
                private=self._state(db,'muted',[])+(self._hidden(db)['names'] if not self._unlocked else [])
                if data.get('deleted') or data.get('video') or any(names.get(str(f[0]),'').lower() in private for f in data['faces']):
                    raise ValueError('Foto nicht verfügbar.')
            exif=None
            if save:
                if path.suffix.lower() in RAW:
                    with rawpy.imread(str(path)) as raw:
                        im=Image.fromarray(raw.postprocess())
                else:
                    with Image.open(path) as original:
                        oriented=ImageOps.exif_transpose(original)
                        exif=oriented.info.get('exif')
                        im=oriented.convert('RGB')
            else:
                im=preview(path)
            im=rotation.turned(im,data.get('turns',0))
            before=jpg(im) if not save else ''
            faces=0
            if auto:
                stats=ImageStat.Stat(im.convert('L'))
                light=stats.mean[0]
                boxes=[f[1:5] for f in data['faces'] if f[6:]!=['manual']]
                if not boxes:
                    boxes=[f['box'] for f in Faces().scan(im) if f['usable']]
                if boxes:
                    x,y,w,h=max(boxes,key=lambda b:b[2]*b[3])
                    face=im.crop((int(x),int(y),int(x+w),int(y+h)))
                    light=.45*light+.55*ImageStat.Stat(face.convert('L')).mean[0]
                    faces=len(boxes)
                values=[max(-20,min(45,round((130-light)*.6))),max(-8,min(25,round((57-stats.stddev[0])*.65))),8,12,0,'Original',0]
            bright,contrast,color,sharp,warm=[max(-100,min(100,int(x))) for x in values[:5]]
            effect=values[5]
            strength=max(0,min(100,int(values[6])))/100
            for cls,v in [(ImageEnhance.Brightness,bright),(ImageEnhance.Contrast,contrast),(ImageEnhance.Color,color),(ImageEnhance.Sharpness,sharp)]:
                if v:
                    im=cls(im).enhance(1+v/100)
            def tone(img,v):
                return img.point([min(255,max(0,j+k)) for k in (v,0,-v) for j in range(256)])
            if warm:
                im=tone(im,round(warm*.45))
            if effect!='Original' and strength:
                fx={'Lebendig':lambda:ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(1.25)).enhance(1.6),
                    'Warm':lambda:tone(im,30),'Kühl':lambda:tone(im,-30),
                    'Schwarzweiß':lambda:im.convert('L').convert('RGB'),
                    'Sepia':lambda:ImageOps.colorize(im.convert('L'),'#271907','#ffe6b3'),
                    'Weich':lambda:im.filter(ImageFilter.GaussianBlur(max(im.size)/700))}
                im=Image.blend(im,fx[effect](),strength)
            if not save:
                return dict(before=before,after=jpg(im),values=values,faces=faces)
            dest=path.with_name(path.stem+' – Bearbeitet.jpg')
            n=1
            while os.path.lexists(dest):
                n+=1
                dest=path.with_name(f'{path.stem} – Bearbeitet ({n}).jpg')
            with dest.open('xb') as f:
                try:
                    im.save(f,'JPEG',quality=96,subsampling=0,exif=exif or b'')
                    f.flush()
                    os.fsync(f.fileno())
                except Exception:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise
            return dict(path=str(dest))
        except Exception as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()

    def rotate_photos(self,changes,suggest=False):
        if not self._busy.acquire(False):return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            changed={}
            hints={}
            errors=[]
            with self._db() as db:
                names=self._state(db,'names',{})
                blocked=set(self._state(db,'muted',[])+([] if self._unlocked else self._hidden(db)['names']))
                for pos,(k,step) in enumerate(changes.items()):
                    try:
                        i=int(k)
                        if not 0<=i<len(self._files) or step not in (-1,1,2):raise ValueError('Auswahl ungültig')
                        row=db.execute('SELECT path,data FROM photos WHERE id=?',(i,)).fetchone()
                        path=self._files[i][0]
                        if not row or Path(row[0])!=path:raise ValueError('Auswahl geändert')
                        data=json.loads(row[1])
                        if data.get('deleted') or data.get('video') or data.get('pending') or any(names.get(str(f[0]),'').strip().lower() in blocked for f in data['faces']):continue
                        self._report('Ausrichtung prüfen' if suggest else 'Bilder drehen',pos,len(changes),path.name,canStop=False)
                        if suggest:
                            if data.get('orientationFixed') or data['h']<=data['w'] or not data.get('thumb'):continue
                            with Image.open(io.BytesIO(base64.b64decode(data['thumb'].split(',')[1]))) as thumb:
                                direction=rotation.sky_hint(thumb)
                            if direction:hints[k]=direction
                            continue
                        if linked(path):raise ValueError('Verknüpfung übersprungen')
                        with db:
                            result=rotation.rotate(db,i,path,data,step,preview,jpg,face_cover)
                        changed[k]=result
                    except Exception as exc:
                        errors.append(str(exc))
            return dict(changed=changed,hints=hints,message=(str(len(errors))+' Fehler · '+errors[0] if errors else ''))
        finally:self._busy.release()

    def _turned(self,index,im):
        with self._db() as db:
            row=db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()
        return rotation.turned(im,json.loads(row[0]).get('turns',0)) if row else im

    def home_photo(self,index):
        """Startseite ohne die Größenbegrenzung der Scan- und Filmstreifenbilder."""
        try:
            if type(index) is not int or not 0 <= index < len(self._files):
                return ''
            path=self._files[index][0]
            ext=path.suffix.lower()
            if ext in VIDEOS:
                return jpg(preview(path))
            turns=0
            if ext not in ('.jpg','.jpeg'):
                with self._db() as db:
                    row=db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()
                if row:turns=json.loads(row[0]).get('turns',0)
            if not turns and ext in ('.jpg','.jpeg','.png'):
                mime='png' if ext=='.png' else 'jpeg'
                data=path.read_bytes()
            else:
                mime='png'
                if ext in RAW:
                    with rawpy.imread(str(path)) as raw:
                        image=Image.fromarray(raw.postprocess(half_size=False))
                else:
                    with Image.open(path) as src:
                        image=ImageOps.exif_transpose(src).convert('RGB')
                stream=io.BytesIO()
                rotation.turned(image,turns).save(stream,'PNG',compress_level=1)
                data=stream.getvalue()
            return 'data:image/'+mime+';base64,'+base64.b64encode(data).decode('ascii')
        except Exception:
            return ''

    def photo(self,index):
        try:
            return jpg(self._turned(index,preview(self._files[index][0])))
        except Exception:
            return ''

    def event_folders(self,index):
        """Auswahl nur innerhalb der erfassten Fotoquelle erlauben."""
        if type(index) is not int or not 0<=index<len(self._files):
            return []
        p=self._files[index][0].parent
        with self._db() as db:
            row=db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()
            if not row:
                return []
            item=json.loads(row[0])
            if item.get('archived') or item.get('deleted'):
                return []
            source=Path(item['sourceRoot']) if item.get('sourceRoot') else self._root
        if not source or not p.is_relative_to(source):
            return []
        return [str(d) for d in [p,*p.parents] if d!=source and d.is_relative_to(source)]

    def archive_folder(self,index,folder):
        """Ganzes Ereignis umbenennen und vollständig aus der aktiven Fotothek nehmen."""
        if not self._locating.acquire(False):
            return dict(error='Bitte GPS-Abgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            if folder not in self.event_folders(index):
                return dict(error='Bitte einen Unterordner der Fotoquelle wählen.')
            src=Path(folder)
            with self._db() as db:
                item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()[0])
                if any(Path(x).is_relative_to(src) or src.is_relative_to(x) for x in self._state(db,'excludedFolders',[])):
                    return dict(error='Enthält einen ignorierten Ordner.')
                root=self._archive_base(src,item)/'Orte'
                cities={d['city'] for path,data in db.execute('SELECT path,data FROM photos')
                        if Path(path).is_relative_to(src) and (d:=json.loads(data)).get('city') and not d.get('deleted')}
            city=next(iter(cities)) if len(cities)==1 else ('Mehrere Orte' if cities else 'Ohne Ort')
            parent=target(root,Path('bild.jpg'),city,'01.01.2000').parent.parent
            dst=parent/src.name
            if (not src.is_dir() or src.resolve()!=src or parent.resolve()!=parent
                    or archived_path(src) or CONFIG.resolve().is_relative_to(src)
                    or BASE.resolve().is_relative_to(src)):
                return dict(error='Ordner nicht erreichbar, geschützt oder verknüpft.')
            if os.path.lexists(dst):
                return dict(error='Ziel existiert bereits. Es wird nichts überschrieben.')
            if not window.create_confirmation_dialog(NAME,
                    'Gesamten Originalordner mit ALLEN Dateien und Unterordnern verschieben?\n'
                    f'Von: {src}\nNach: {dst}\nAuch nicht eingelesene Dateien werden verschoben. '
                    'Zuordnungen zu diesen Fotos werden aus der Fotothek entfernt.'):
                return dict(cancelled=True)
            indices={i for i,(path,_) in enumerate(self._files) if path.is_relative_to(src)}
            return self._move_to_archive({src:dst},indices)
        except Exception as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def _archive_base(self,path,item):
        source=Path(item['sourceRoot']) if item.get('sourceRoot') else self._root
        if not source or not path.is_relative_to(source) or archived_path(source):
            raise ValueError('Bitte zuerst die passende Fotoquelle öffnen.')
        return (source if source.name.casefold()=='alte erinnerungen' else source/'Alte Erinnerungen')/'Ausgeblendet'

    def _archive_plan(self,db,indices,person):
        names=self._state(db,'names',{})
        private=self._state(db,'muted',[])+(self._hidden(db)['names'] if not self._unlocked else [])
        plan={}
        taken=set()
        shared=0
        for i in dict.fromkeys(indices):
            row=db.execute('SELECT path,data FROM photos WHERE id=?',(i,)).fetchone()
            if not row:
                raise ValueError('Fotothek geändert.')
            path=Path(row[0])
            data=json.loads(row[1])
            groups={f[0] for f in data['faces']}
            if data.get('deleted') or any(names.get(str(g),'').strip().lower() in private for g in groups):
                raise ValueError('Foto nicht verfügbar.')
            if not path.is_file() or path.resolve()!=path:
                raise ValueError('Datei fehlt oder ist verknüpft: '+str(path))
            root=self._archive_base(path,data)
            if person is not None:
                name=names.get(str(person),'').strip()
                if not name or person not in groups:
                    raise ValueError('Bitte eine gemeinsame benannte Person wählen.')
                root=target(root/'Personen',Path('x.jpg'),name,'01.01.2000').parent.parent
                shared+=int(len(groups)>1)
            else:
                root=root/'Orte'
            city=data.get('city') or 'Ohne Ort'
            day=data.get('day') or ''
            out=target(root,path,city,day or '01.01.2000')
            if not day:
                out=root/city.strip().rstrip('. ')/'Ohne Datum'
                out=media_path(out,path)
            n=1
            base=out
            while out in taken or os.path.lexists(out):
                n+=1
                out=base.with_name(f'{path.stem} ({n}){path.suffix}')
            taken.add(out)
            plan[path]=out
        return plan,shared

    def archive_photos(self,indices,person=None):
        if not self._locating.acquire(False):
            return dict(error='Bitte GPS-Abgleich abwarten.')
        if not self._busy.acquire(False):
            self._locating.release()
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                plan,shared=self._archive_plan(db,indices,person)
            if not plan:
                return dict(error='Bitte Fotos auswählen.')
            summary='\n'.join(str(p) for p in list(plan.values())[:4])
            extra=f'\nDavon {shared} Gruppenbilder. Sie verschwinden auch bei den anderen Personen.' if shared else ''
            if not window.create_confirmation_dialog(NAME,
                    f'{len(plan)} Originaldateien verschieben und aus der Fotothek entfernen?{extra}\n'
                    f'Zuordnungen zu diesen Fotos werden entfernt. Zielvorschau:\n{summary}'):
                return dict(cancelled=True)
            return self._move_to_archive(plan,set(indices))
        except Exception as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()
            self._locating.release()

    def _move_to_archive(self,plan,indices):
        moved=[]
        removed=[]
        remaining=[]
        try:
            with self._db() as db:
                db.execute('BEGIN IMMEDIATE')
                affected=set()
                live=set()
                names=self._state(db,'names',{})
                for i,path,data in db.execute('SELECT id,path,data FROM photos ORDER BY id').fetchall():
                    path=Path(path)
                    item=json.loads(data)
                    groups={f[0] for f in item['faces']}
                    if i in indices:
                        removed.append(i)
                        affected.update(groups)
                        db.execute('DELETE FROM face_chosen WHERE vector IN (SELECT vector FROM faces WHERE photo=?)',(i,))
                        db.execute('DELETE FROM faces WHERE photo=?',(i,))
                        db.execute('DELETE FROM photos WHERE id=?',(i,))
                    else:
                        if not item.get('deleted'):
                            live.update(groups)
                        new=len(remaining)
                        if new!=i:
                            db.execute('UPDATE photos SET id=? WHERE id=?',(new,i))
                            db.execute('UPDATE faces SET photo=? WHERE photo=?',(new,i))
                        remaining.append((path,groups))
                db.execute('DELETE FROM face_chosen WHERE NOT EXISTS (SELECT 1 FROM faces WHERE faces.vector=face_chosen.vector)')
                if set(removed)!=indices:
                    raise ValueError('Fotothek geändert. Bitte neu öffnen.')
                for g in affected:
                    if g not in live and names.get(str(g),'').strip().lower() not in self._state(db,'muted',[]):
                        db.execute('DELETE FROM face_covers WHERE grp=?',(g,))
                        names.pop(str(g),None)
                self._set_state(db,'names',names)
                keep={v.strip().lower() for v in names.values()}
                self._set_state(db,'own',[n for n in self._state(db,'own',[]) if n in keep])
                for src,dst in plan.items():
                    if os.path.lexists(dst) or src.resolve()!=src or dst.parent.resolve()!=dst.parent:
                        raise ValueError('Pfad geändert. Vorgang abgebrochen.')
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    if dst.parent.resolve()!=dst.parent or os.path.lexists(dst):
                        raise ValueError('Archivziel nicht mehr verfügbar.')
                    src.rename(dst)
                    moved.append((src,dst))
        except Exception:
            failures=[]
            for src,dst in reversed(moved):
                try:
                    if os.path.lexists(src):
                        raise FileExistsError(str(src))
                    dst.rename(src)
                except OSError:
                    failures.append(str(dst))
            if failures:
                raise ValueError('Bitte diese Archivdateien prüfen: '+' · '.join(failures))
            raise
        self._files=remaining
        return dict(removed=removed,names=names,path=str(next(iter(plan.values()))))

    def _events(self,selected,mode):
        """Pro gemeinsamem Ereignis genau ein Ziel, unabhängig von EXIF-Tagen."""
        events={}
        if mode not in (0,3):
            return events
        for index,city,day in selected:
            path=self._files[index][0]
            source=self._root
            if not path.is_relative_to(source):
                with self._db() as db:
                    row=db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()
                if row and json.loads(row[0]).get('sourceRoot'):
                    source=Path(json.loads(row[0])['sourceRoot'])
            if not path.is_relative_to(source):
                if mode==3:
                    raise ValueError('Bitte zuerst die passende Fotoquelle öffnen.')
                continue
            chain=[source]
            for part in path.parent.relative_to(source).parts:
                chain.append(chain[-1]/part)
            event=next((d for d in chain if 'hochzeit' in d.name.casefold()),None)
            if event is None and mode==3:
                event=chain[min(1,len(chain)-1)]
            if event:
                events.setdefault(event,[]).append((path,city.strip()))
        plan={}
        for event,rows in events.items():
            cities={city.casefold():city for _,city in rows if city}
            if len(cities)>1:
                raise ValueError('Mehrere Orte für '+event.name+'. Bitte der Auswahl einen gemeinsamen Ort zuordnen.')
            city=next(iter(cities.values()),'Ohne Ort')
            root=target(self._dest,Path('bild.jpg'),city,'01.01.2000').parent.parent
            for path,_ in rows:
                out=root/event.name/path.relative_to(event)
                if path.suffix.lower() in VIDEOS:
                    out=media_path(out.parent,path)
                if archived_path(out) or not out.resolve().is_relative_to(self._dest):
                    raise ValueError('Ungültiger Zielordner')
                plan[path]=out
        return plan

    def export(self,selected,names,mode):
        if not self._busy.acquire(False):
            return 'Bitte Scan abwarten'
        try:
            if not self._dest or not self._root or self._dest.is_relative_to(self._root):
                return 'Ziel außerhalb der Quelle wählen'
            if archived_path(self._dest):
                return 'Ausgeblendet ist nur zum Ausblenden vorgesehen. Bitte ein anderes Kopierziel wählen.'
            try:
                self._report('Kopien vorbereiten',canStop=False)
                events=self._events(selected,mode)
            except (ValueError,OSError) as exc:
                return str(exc)
            plan=set()
            for index,city,day in selected:
                p,groups=self._files[index]
                if p in events:
                    plan.add((p,events[p]))
                    continue
                folders=[self._dest]
                if mode:
                    folders=[]
                    for g in groups:
                        name=names.get(str(g),'')
                        if name:
                            folder=target(self._dest,Path('photo.jpg'),name,'01.01.2000').parent.parent
                            folders.append(folder)
                    if not folders:
                        return 'Person benennen: '+p.name
                for folder in folders:
                    if mode==2:
                        out=media_path(folder,p)
                    else:
                        # Fehlende Angaben brechen das Kopieren nicht mehr ab
                        if city.strip() and day.strip():
                            out=target(folder,p,city,day)
                        else:
                            place=target(folder,p,city or 'Ohne Ort','01.01.2000').relative_to(folder).parts[0]
                            out=folder/place/(day.strip() and datetime.strptime(day,'%d.%m.%Y').strftime('%d.%m.%Y') or 'Ohne Datum')
                            out=media_path(out,p)
                    if archived_path(out) or not out.resolve().is_relative_to(self._dest):
                        return 'Ungültiger Zielordner'
                    plan.add((p,out))
            if not plan:
                return 'Fotos auswählen'
            if not window.create_confirmation_dialog(NAME,f'{len(plan)} Kopien erstellen? Originale bleiben erhalten.\n'+'\n'.join(str(b) for _,b in sorted(plan)[:4])):
                return 'Abgebrochen'
            count=errors=0
            reason=''
            self._stop.clear()
            for pos,(src,out) in enumerate(sorted(plan)):
                self._report('Dateien kopieren',pos,len(plan),src.name,f'{count} kopiert · {errors} Fehler')
                if self._stop.is_set():
                    break
                try:
                    copy_photo(src,out)
                    count+=1
                except FileExistsError:
                    pass
                except OSError as exc:
                    errors+=1
                    reason=str(exc)
            result=f'{count} kopiert · {len(plan)-count-errors} übersprungen'
            return result+(f' · {errors} Fehler: {reason}' if errors else '')
        finally:
            self._busy.release()


if __name__=='__main__':
    import webview
    api=Studio()
    smoke='--smoke' in sys.argv
    html=(BASE/'studio.html').read_text('utf8')
    window=webview.create_window(NAME,html=html,js_api=api,frameless=True,easy_drag=False,
        width=1240,height=780,min_size=(920,540),background_color='#151516',maximized=False)
    def loaded():
        frame.attach(window)
        if smoke:
            import time
            for _ in range(60):
                if window.evaluate_js('document.body.dataset.ready==="yes" && navigator.userAgent.includes("Edg/")'):
                    if not frame.verify():
                        Path('smoke-error.txt').write_text('Window region test failed')
                        break
                    if not window.evaluate_js('studioCheck()'):
                        Path('smoke-error.txt').write_text('Gallery test failed')
                        break
                    try:
                        import tempfile
                        if Path('smoke-video.mp4').is_file():
                            assert preview(Path('smoke-video.mp4')).size==(160,120)
                            assert metadata(Path('smoke-video.mp4'))[0]=='14.06.2024'
                        with tempfile.TemporaryDirectory() as test:
                            account=connections.Google(Path(test))
                            account.save('client',{'test':True})
                            assert account.read('client')['test']
                        assert window.evaluate_js("settings(6);nav.children[6].textContent.includes('Verbindungen')")
                        from PIL import ImageDraw, ImageFont
                        sign=Image.new('RGB',(900,300),(240,200,0))
                        ImageDraw.Draw(sign).text((60,70),'Weimar',font=ImageFont.load_default(size=110),fill='black')
                        assert offline.Signs().find(sign)[0]=='Weimar'
                    except Exception as exc:
                        Path('smoke-error.txt').write_text('Connections / offline OCR test failed: '+repr(exc))
                        break
                    Path('smoke.ok').write_text('WebView2 / rounded frame / gallery '+updates.VERSION)
                    break
                time.sleep(.25)
            window.destroy()
        elif api._prefs['auto']:
            threading.Thread(target=api.check,daemon=True).start()
    window.events.loaded+=loaded
    webview.start(gui='edgechromium')
    if api._songs:api._songs.close()
    api._google.clear()
    if api._pending and (api._prefs['auto'] or api._manual_update) and not smoke and (api._installing or (not api._busy.locked() and not api._locating.locked())):
        path,digest=api._pending
        if updates.verified(path,digest):
            subprocess.Popen([str(path),'/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES','/NORESTARTAPPLICATIONS','/NOCLOSEAPPLICATIONS','/FOTOSORTPID='+str(os.getpid())],cwd=path.parent)
