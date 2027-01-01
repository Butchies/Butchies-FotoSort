from contextlib import contextmanager, closing
from fotosort import *
import os, sys, io, base64, json, threading, subprocess, hashlib
import rawpy
import pillow_heif
import updates, frame, places, time, exifgps, struct, offline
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
    for folder,dirs,names in os.walk(root,onerror=failed.append):
        dirs[:]=[d for d in dirs if d!=TRASH]
        for name in names:
            yield Path(folder)/name
        if not recursive:
            break


def face_cover(im,box):
    x,y,w,h=box
    side=max(w,h)*1.32
    cx,cy=x+w/2,y+h/2
    crop=im.crop((int(cx-side/2),int(cy-side/2),int(cx+side/2),int(cy+side/2)))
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
        self._files=[]
        self._root=self._dest=None
        self._busy=threading.Lock()
        self._stop=threading.Event()
        self._update=threading.Lock()
        self._pending=None
        self._message='Noch nicht geprüft'
        self._locating=threading.Lock()
        self._unlocked=False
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
            db.execute('CREATE TABLE IF NOT EXISTS face_samples(grp INTEGER NOT NULL,vector BLOB NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS face_ignored(vector BLOB NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS places(key TEXT PRIMARY KEY,name TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS face_covers(grp INTEGER PRIMARY KEY,quality REAL,image TEXT)')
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

    @staticmethod
    def _samples(db):
        groups={}
        for gid,blob in db.execute('SELECT id,vector FROM face_refs UNION ALL SELECT grp,vector FROM face_samples'):
            vec=np.frombuffer(blob,dtype='<f4')
            if vec.size==128 and np.isfinite(vec).all():
                groups.setdefault(gid,[]).append(vec)
        return groups

    def _load_ai(self,db):
        ai=Faces()
        for gid,vectors in self._samples(db).items():
            for vec in vectors:
                ai.learn(gid,vec)
        ai.ignored=[np.frombuffer(b,dtype='<f4') for (b,) in db.execute('SELECT vector FROM face_ignored')]
        return ai

    def _faces(self,db,ai,im,known=lambda box:None):
        """Gesichter erkennen, neue Ansichten und das beste Vorschaubild speichern."""
        detected=list(ai.scan(im,known))
        for gid,vec in ai.added:
            blob=vec.astype('<f4').tobytes()
            if db.execute('SELECT 1 FROM face_refs WHERE id=?',(gid,)).fetchone():
                db.execute('INSERT INTO face_samples VALUES (?,?)',(gid,blob))
            else:
                db.execute('INSERT INTO face_refs VALUES (?,?)',(gid,blob))
        ai.added.clear()
        for gid,box,quality in detected:
            old=db.execute('SELECT quality FROM face_covers WHERE grp=?',(gid,)).fetchone()
            if not old or quality>old[0]:
                db.execute('INSERT OR REPLACE INTO face_covers VALUES (?,?,?)',(gid,quality,face_cover(im,box)))
        return [[gid,*box,quality] for gid,box,quality in detected]

    def resync(self):
        """Aufnahmedatum und GPS aller Fotos neu aus den Dateien lesen. Handeinträge bleiben."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            changed={}
            missing=0
            with self._db() as db:
                rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos')]
                db.execute('DELETE FROM places')
            for number,(idx,path,item) in enumerate(rows):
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
                if number%50==0:
                    window.evaluate_js(f"el('status').textContent='Abgleich {number+1} / {len(rows)}'")
            return dict(photos=changed,missing=missing,stopped=self._stop.is_set())
        finally:
            self._busy.release()

    def add_gps(self,indices):
        """Für Fotos mit Ort, aber ohne GPS die Ortsmitte in die JPG schreiben."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                todo=[]
                for index in indices:
                    item=json.loads(db.execute('SELECT data FROM photos WHERE id=?',(index,)).fetchone()[0])
                    path=self._files[index][0]
                    if (item.get('city') and not item.get('gps') and not item.get('deleted')
                            and path.suffix.lower() in ('.jpg','.jpeg')):
                        todo.append((index,path,item))
            if not todo:
                return dict(error='Nichts einzutragen: Es braucht JPG-Fotos mit Ort und ohne GPS.')
            names=sorted({item['city'] for _,_,item in todo if not item.get('geo')})
            points={}
            try:
                for name in names:
                    time.sleep(1.1)
                    points[name]=places.find(name)
            except (OSError,ValueError) as exc:
                return dict(error=f'Orte konnten nicht abgefragt werden: {exc}')
            lines='\n'.join(f'{n}: '+(f'{p[0]:.4f}, {p[1]:.4f}' if p else 'nicht gefunden') for n,p in points.items())
            if not window.create_confirmation_dialog(NAME,f'GPS (Ortsmitte bzw. erkanntes Bauwerk) in {len(todo)} Datei(en) schreiben?\n{lines}\nAufnahmedatum und Bild bleiben unverändert.'):
                return dict(written={})
            written={}
            failed=''
            for index,path,item in todo:
                point=item.get('geo') or points[item['city']]
                if not point:
                    continue
                try:
                    exifgps.write_gps(path,*point)
                except (OSError,ValueError,KeyError,struct.error) as exc:
                    failed=f'{path.name}: {exc}'
                    continue
                item['gps']=metadata(path)[1]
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
            with self._db() as db:
                names=self._state(db,'names',{})
                private=set(self._hidden(db)['names'])
                rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos ORDER BY id')]
            rows=[r for r in rows if not r[2].get('deleted')]
            todo=[r for r in rows if not (r[2].get('gps') or r[2].get('city') or r[2].get('suggest'))]
            error=''
            if todo:
                def status(text):
                    window.evaluate_js("el('status').textContent="+json.dumps(text))
                def load(path,item):
                    image=preview(path)
                    return image,offline.features(image,[f[1:5] for f in item['faces']],item['w'])
                buildings=offline.Buildings()
                times=[]
                per_city={}
                status('Lerne bekannte Orte …')
                for idx,path,item in rows:
                    if self._stop.is_set():
                        break
                    if not item.get('city'):
                        continue
                    point=places.coordinates(item.get('gps'))
                    value=(item['city'],list(point) if point else item.get('geo'),item['name'])
                    when=offline.taken(path)
                    if when:
                        times.append((when,value))
                    # höchstens 40 Vergleichsbilder je Ort
                    if per_city.get(item['city'],0)<40:
                        try:
                            buildings.add(value,load(path,item)[1])
                            per_city[item['city']]=per_city.get(item['city'],0)+1
                        except Exception:
                            pass
                try:
                    signs=offline.Signs()
                except Exception as exc:
                    signs=None
                    error=f'Schilder lesen nicht möglich: {exc}'
                for number,(idx,path,item) in enumerate(todo):
                    if self._stop.is_set():
                        break
                    status(f'Orte {number+1} / {len(todo)}')
                    try:
                        if metadata(path)[1]:     # hat inzwischen GPS
                            continue
                        image,found=load(path,item)
                        suggest=None
                        hit=buildings.find(found)
                        if hit:
                            suggest=dict(city=hit[0],geo=hit[1],why='Gebäude wie auf '+hit[2])
                        if not suggest and signs and (hit:=signs.find(image)):
                            suggest=dict(city=hit[0],geo=hit[1],why='Schild: '+hit[2])
                        if not suggest and (hit:=offline.nearest_in_time(offline.taken(path),times)):
                            suggest=dict(city=hit[0],geo=hit[1],why='Zeit: kurz bei '+hit[2])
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
                         if d.get('suggest') and not d.get('city') and not d.get('deleted')
                         and not any(names.get(str(f[0]),'').strip().lower() in private for f in d['faces'])]
            return dict(suggestions=suggestions,error=error)
        finally:
            self._busy.release()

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

    def locate(self):
        """Für Fotos ohne Ort den Namen aus den GPS-Daten holen. Handeinträge bleiben."""
        if not self._locating.acquire(False):
            return ''
        try:
            with self._db() as db:
                rows=[(i,json.loads(d)) for i,d in db.execute('SELECT id,data FROM photos ORDER BY id')]
                known=dict(db.execute('SELECT key,name FROM places'))
            todo=[]
            for idx,item in rows:
                point=places.coordinates(item.get('gps'))
                if point and not item.get('city') and not item.get('deleted'):
                    todo.append((idx,point))
            found=failures=0
            for idx,(lat,lon) in todo:
                key=f'{lat:.2f},{lon:.2f}'   # etwa 1 km: spart Anfragen
                if key not in known:
                    try:
                        time.sleep(1.1)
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
            return f'{found} Orte aus GPS ergänzt' if todo else ''
        finally:
            self._locating.release()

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

    def rebuild(self):
        """Alle Gesichter neu erkennen. Vergebene Namen bleiben erhalten."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            self._stop.clear()
            with self._db() as db:
                row=db.execute("SELECT value FROM state WHERE key='names'").fetchone()
                names={int(k):v for k,v in (json.loads(row[0]) if row else {}).items() if v.strip()}
                first={}
                for gid in sorted(names):
                    first.setdefault(names[gid].strip().lower(),gid)
                label={gid:first[name.strip().lower()] for gid,name in names.items()}
                rows=[(i,Path(p),json.loads(d)) for i,p,d in db.execute('SELECT id,path,data FROM photos')]
                rows=[r for r in rows if not r[2].get('deleted')]
                rows.sort(key=lambda r:(not any(f[0] in label for f in r[2]['faces']),r[0]))
                for table in ('face_refs','face_samples','face_covers'):
                    db.execute('DELETE FROM '+table)
                ai=self._load_ai(db)
                ai.next_id=max([0,*(g+1 for g in names),*(f[0]+1 for r in rows for f in r[2]['faces'])])
                errors=0
                changed={}
                for number,(idx,path,item) in enumerate(rows):
                    if self._stop.is_set():
                        raise InterruptedError('Abgebrochen. Nichts wurde geändert.')
                    named=[(label[f[0]],f[1:5],f) for f in item['faces'] if f[0] in label]
                    try:
                        im=preview(path)
                        sx,sy=im.width/item['w'],im.height/item['h']
                        def known(box,named=named,sx=sx,sy=sy):
                            for gid,old,_ in named:
                                if overlap(box,(old[0]*sx,old[1]*sy,old[2]*sx,old[3]*sy))>0.3:
                                    return gid
                        item.update(faces=self._faces(db,ai,im,known),w=im.width,h=im.height)
                    except Exception:
                        errors+=1
                        if errors>max(5,len(rows)//10):
                            raise InterruptedError('Zu viele Fotos nicht lesbar (NAS erreichbar?). Nichts wurde geändert.')
                        item['faces']=[[gid,*f[1:]] for gid,_,f in named]
                    db.execute('UPDATE photos SET data=? WHERE id=?',(json.dumps(item),idx))
                    changed[idx]=dict(faces=item['faces'],w=item['w'],h=item['h'])
                    if number%20==0:
                        window.evaluate_js(f"el('status').textContent='Personen {number+1} / {len(rows)}'")
                kept={str(gid):names[gid] for gid in set(label.values())}
                db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(kept),))
            for idx,data in changed.items():
                if idx<len(self._files):
                    self._files[idx]=(self._files[idx][0],{f[0] for f in data['faces']})
            return dict(photos=changed,names=kept)
        except InterruptedError as exc:
            return dict(error=str(exc))
        finally:
            self._busy.release()

    def _hidden(self,db):
        row=db.execute("SELECT value FROM state WHERE key='hidden'").fetchone()
        return json.loads(row[0]) if row else dict(salt='',hash='',names=[])

    def hidden(self):
        with self._db() as db:
            data=self._hidden(db)
        return dict(names=data['names'],set=bool(data['hash']),unlocked=self._unlocked)

    def unlock(self,password):
        with self._db() as db:
            data=self._hidden(db)
        self._unlocked=bool(data['hash']) and password_hash(password,data['salt'])==data['hash']
        return self._unlocked

    def lock(self):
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
            rows=[r[0] for r in db.execute('SELECT vector FROM face_refs WHERE id=? UNION ALL SELECT vector FROM face_samples WHERE grp=?',(old,old))]
            db.execute('DELETE FROM face_refs WHERE id=?',(old,))
            db.execute('DELETE FROM face_samples WHERE grp=?',(old,))
            for blob in rows:
                if new is None:
                    db.execute('INSERT INTO face_ignored VALUES (?)',(blob,))
                else:
                    db.execute('INSERT INTO face_samples VALUES (?,?)',(new,blob))

    def _merge(self,db,names,similar):
        together=set()
        for (data,) in db.execute('SELECT data FROM photos'):
            ids=sorted({f[0] for f in json.loads(data)['faces']})
            together.update((a,b) for n,a in enumerate(ids) for b in ids[n+1:])
        samples=self._samples(db) if similar else {}
        mapping=duplicate_groups(samples,{int(k):v for k,v in names.items()},together)
        self._remap(db,mapping)
        for old,new in mapping.items():
            name=names.pop(str(old),'')
            if name and not names.get(str(new)):
                names[str(new)]=name
        db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(names),))
        return dict(map={str(k):v for k,v in mapping.items()},names=names)

    def merge_similar(self):
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                row=db.execute("SELECT value FROM state WHERE key='names'").fetchone()
                return self._merge(db,json.loads(row[0]) if row else {},True)
        finally:
            self._busy.release()

    def ignore(self,group):
        """Statue, Bild, Puppe: Gruppe entfernen und künftig überspringen."""
        if not self._busy.acquire(False):
            return dict(error='Bitte laufenden Vorgang abwarten.')
        try:
            with self._db() as db:
                self._remap(db,{int(group):None})
                row=db.execute("SELECT value FROM state WHERE key='names'").fetchone()
                names=json.loads(row[0]) if row else {}
                names.pop(str(group),None)
                db.execute("INSERT OR REPLACE INTO state VALUES ('names',?)",(json.dumps(names),))
            return dict(map={str(group):None},names=names)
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
            return self._merge(db,dict(names),False)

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
                        ai=self._load_ai(db)
                        ai.next_id=max(ai.next_id,next_group)
                    try:
                        im=preview(p)
                        day,gps=metadata(p)
                        row=dict(name=p.name,folder=str(p.parent.relative_to(root)) if p.parent!=root else root.name,
                                 day=day,gps=gps,city='',w=im.width,h=im.height)
                        thumb=im.copy()
                        thumb.thumbnail((360,265))
                        row['thumb']=jpg(thumb)
                        faces=self._faces(db,ai,im) if ai else []
                    except Exception:
                        ai=None
                        errors+=1
                        continue
                    if ai:
                        next_group=max(next_group,ai.next_id)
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
                        # Fehlende Angaben brechen das Kopieren nicht mehr ab
                        if city.strip() and day.strip():
                            out=target(folder,p,city,day)
                        else:
                            place=target(folder,p,city or 'Ohne Ort','01.01.2000').relative_to(folder).parts[0]
                            out=folder/place/(day.strip() and datetime.strptime(day,'%d.%m.%Y').strftime('%d.%m.%Y') or 'Ohne Datum')
                            out=(out/'RAW' if p.suffix.lower() in RAW else out)/p.name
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
                    try:
                        from PIL import ImageDraw, ImageFont
                        sign=Image.new('RGB',(900,300),(240,200,0))
                        ImageDraw.Draw(sign).text((60,70),'Weimar',font=ImageFont.load_default(size=110),fill='black')
                        assert offline.Signs().find(sign)[0]=='Weimar'
                    except Exception as exc:
                        Path('smoke-error.txt').write_text('Offline OCR test failed: '+repr(exc))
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
