from contextlib import contextmanager, closing
from fotosort import *
import os, sys, io, base64, json, threading, subprocess, hashlib
import rawpy
import pillow_heif
import updates, frame
from shares import server_only, list_shares
pillow_heif.register_heif_opener()
BASE=Path(__file__).resolve().parent
CONFIG=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'ButchiesFotoSort'/'preferences.json'
def preview(p):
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


def metadata(p):
    gps=day=''
    try:
        with Image.open(p) as f:
            ex=f.getexif()
            coords=ex.get_ifd(34853)
            if coords:
                gps=' '.join(str(coords.get(i,'')) for i in [2,1,4,3])
            day=datetime.strptime(ex.get_ifd(34665)[36867][:10],'%Y:%m:%d').strftime('%d.%m.%Y')
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return day,gps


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


def walk_files(root,recursive,failed):
    """Ein gesperrter Ordner auf dem NAS darf nicht den ganzen Scan abbrechen."""
    for folder,_,names in os.walk(root,onerror=failed.append):
        for name in names:
            yield Path(folder)/name
        if not recursive:
            break


class Studio:
    def __init__(self):
        self._files=[]
        self._root=self._dest=None
        self._busy=threading.Lock()
        self._stop=threading.Event()
        self._update=threading.Lock()
        self._pending=None
        self._message='Noch nicht geprüft'
        self._prefs=dict(auto=True,small=False,mode=0,size=210,adaptive=True,fit="contain")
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
            db.execute('CREATE TABLE IF NOT EXISTS face_refs(id INTEGER PRIMARY KEY,vector BLOB NOT NULL)')
            yield db

    def init(self):
        with self._db() as db:
            state=dict(db.execute('SELECT key,value FROM state'))
        self._root=Path(state['source']) if state.get('source') else None
        self._dest=Path(state['dest']) if state.get('dest') else None
        return dict(version=updates.VERSION,source=state.get('source',''),dest=state.get('dest',''),
                    recursive=state.get('recursive','1')=='1',recognize=state.get('recognize','1')=='1',
                    names=json.loads(state.get('names','{}')),**self._prefs)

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

    def restore_library(self):
        if not self._busy.acquire(False):
            return
        try:
            self._files=[]
            with self._db() as db:
                for path,data in db.execute('SELECT path,data FROM photos ORDER BY id'):
                    item=json.loads(data)
                    self._files.append((Path(path),{f[0] for f in item['faces']}))
                    window.evaluate_js('addPhoto('+json.dumps(item)+')')
        finally:
            self._busy.release()

    def annotate(self,names,changes):
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(names),))
            for idx,city,day in changes:
                result=db.execute('SELECT data FROM photos WHERE id=?',(idx,)).fetchone()
                if result:
                    item=json.loads(result[0])
                    item.update(city=city,day=day)
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))

    def preferences(self,auto,small,mode,size,adaptive,fit):
        self._prefs=dict(auto=bool(auto),small=bool(small),mode=int(mode),size=max(100,min(360,int(size))),
                         adaptive=bool(adaptive),fit="cover" if fit=="cover" else "contain")
        CONFIG.parent.mkdir(parents=True,exist_ok=True)
        CONFIG.write_text(json.dumps(self._prefs),'utf8')

    def check(self):
        if self._pending or not self._update.acquire(False):
            return
        try:
            self._message='Suche und lade verfügbare Updates …'
            self._pending=updates.download()
            self._message='Update geprüft · Installation beim Beenden' if self._pending else 'Auf dem neuesten Stand'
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

    def scan(self,source,dest,recursive,recognize):
        if not self._busy.acquire(False):
            return
        try:
            try:
                root=checked_folder(source,'Fotoordner')
                target_dir=checked_folder(dest,'Zielordner') if dest.strip() else None
            except ValueError as exc:
                return str(exc)
            if target_dir and target_dir.is_relative_to(root):
                return 'Ziel außerhalb des Fotoordners wählen.'
            self._stop.clear()
            with self._db() as db:
                if db.execute('SELECT COUNT(*) FROM photos').fetchone()[0]!=len(self._files):
                    return 'Fotothek wurde geändert. Bitte neu öffnen.'
                db.executemany('INSERT OR REPLACE INTO state VALUES (?,?)',[
                    ('source',str(root)),('dest',str(target_dir or '')),
                    ('recursive',str(int(recursive))),('recognize',str(int(recognize)))])
            self._root,self._dest=root,target_dir
            known={p for p,_ in self._files}
            next_group=1+max((g for _,groups in self._files for g in groups),default=-1)
            ai=None
            group_ids=[]
            window.evaluate_js('startImport()')
            added=skipped=errors=0
            failed=[]
            with self._db() as db:
                for p in walk_files(root,recursive,failed):
                    if self._stop.is_set():
                        break
                    if p.suffix.lower() not in FORMATS:
                        continue
                    if p in known:
                        skipped+=1
                        if skipped%500==0:
                            window.evaluate_js(f'importProgress({added},{skipped})')
                        continue
                    try:
                        if not p.is_file():
                            continue
                    except OSError:
                        errors+=1
                        continue
                    if recognize and ai is None:
                        ai=Faces()
                        for gid,blob in db.execute('SELECT id,vector FROM face_refs ORDER BY id'):
                            vec=np.frombuffer(blob,dtype='<f4')
                            if vec.size==128 and np.isfinite(vec).all():
                                ai.groups.append(vec)
                                group_ids.append(gid)
                                next_group=max(next_group,gid+1)
                    before=len(group_ids)
                    try:
                        im=preview(p)
                        detected=list(ai.scan(im)) if ai else []
                        day,gps=metadata(p)
                        row=dict(name=p.name,folder=str(p.parent.relative_to(root)) if p.parent!=root else root.name,
                                 day=day,gps=gps,city='',w=im.width,h=im.height)
                        im.thumbnail((360,265))
                        row['thumb']=jpg(im)
                    except Exception:
                        if ai:
                            del ai.groups[before:]
                        errors+=1
                        continue
                    if ai:
                        for vec in ai.groups[before:]:
                            db.execute('INSERT INTO face_refs VALUES (?,?)',(next_group,vec.astype('<f4').tobytes()))
                            group_ids.append(next_group)
                            next_group+=1
                    faces=[[group_ids[g],*box] for g,box,score in detected]
                    row['faces']=faces
                    data=json.dumps(row)
                    db.execute('INSERT INTO photos VALUES (?,?,?)',(len(self._files),str(p),data))
                    db.commit()
                    known.add(p)
                    self._files.append((p,{f[0] for f in faces}))
                    added+=1
                    window.evaluate_js('addPhoto('+data+')')
            return ('Gestoppt' if self._stop.is_set() else 'Scan abgeschlossen')+f' · {added} neu · {skipped} bereits vorhanden · {errors} Fehler'+(f' · {len(failed)} Ordner ohne Zugriff' if failed else '')
        finally:
            self._busy.release()

    def photo(self,index):
        try:
            return jpg(preview(self._files[index][0]))
        except Exception:
            return ''

    def export(self,selected,names,mode):
        if not self._busy.acquire(False):
            return 'Bitte Scan abwarten'
        try:
            if not self._dest or not self._root or self._dest.is_relative_to(self._root):
                return 'Ziel außerhalb der Quelle wählen'
            plan=set()
            for index,city,day in selected:
                p,groups=self._files[index]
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
                        out=(folder/'RAW' if p.suffix.lower() in RAW else folder)/p.name
                    else:
                        out=target(folder,p,city,day)
                    if not out.resolve().is_relative_to(self._dest):
                        raise ValueError('Ungültiger Zielordner')
                    plan.add((p,out))
            if not plan:
                return 'Fotos auswählen'
            if not window.create_confirmation_dialog(NAME,f'{len(plan)} Kopien erstellen? Originale bleiben erhalten.\n'+'\n'.join(str(b) for _,b in sorted(plan)[:4])):
                return 'Abgebrochen'
            count=errors=0
            reason=''
            self._stop.clear()
            for src,out in sorted(plan):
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
                    Path('smoke.ok').write_text('WebView2 / rounded frame / gallery '+updates.VERSION)
                    break
                time.sleep(.25)
            window.destroy()
        elif api._prefs['auto']:
            threading.Thread(target=api.check,daemon=True).start()
    window.events.loaded+=loaded
    webview.start(gui='edgechromium')
    if api._pending and api._prefs['auto'] and not smoke:
        path,digest=api._pending
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:
            subprocess.Popen([str(path),'/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES','/CLOSEAPPLICATIONS'],cwd=path.parent)
