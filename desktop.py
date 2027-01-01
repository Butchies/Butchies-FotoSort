from fotosort import *
import os, sys, io, base64, json, threading, subprocess, hashlib
import rawpy
import pillow_heif
import updates, frame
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

    def init(self):
        return dict(version=updates.VERSION,**self._prefs)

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

    def destination(self):
        d=window.create_file_dialog(webview.FOLDER_DIALOG)
        if d:
            self._dest=Path(d[0]).resolve()
        return str(self._dest or '')

    def scan(self,repeat=False):
        if not self._busy.acquire(False):
            return
        try:
            if repeat and self._root:
                if not window.create_confirmation_dialog(NAME,'Erneut scannen und die bisherigen Zuordnungen zurücksetzen?'):
                    return
            else:
                d=window.create_file_dialog(webview.FOLDER_DIALOG)
                if not d:
                    return
                self._root=Path(d[0]).resolve()
            self._stop.clear()
            self._files=[]
            window.evaluate_js('resetScan()')
            ai=Faces()
            errors=0
            for p in self._root.rglob('*'):
                if self._stop.is_set():
                    break
                if p.suffix.lower() not in FORMATS or not p.is_file():
                    continue
                try:
                    im=preview(p)
                    faces=[[g,*box] for g,box,score in ai.scan(im)]
                    day,gps=metadata(p)
                    row=dict(name=p.name,day=day,gps=gps,city='',faces=faces,w=im.width,h=im.height)
                    im.thumbnail((360,265))
                    row['thumb']=jpg(im)
                except Exception:
                    errors+=1
                    continue
                self._files.append((p,{f[0] for f in faces}))
                window.evaluate_js('addPhoto('+json.dumps(row)+')')
            return ('Gestoppt' if self._stop.is_set() else 'Scan abgeschlossen')+f' · {len(self._files)} Fotos · {errors} Fehler'
        finally:
            self._busy.release()

    def photo(self,index):
        return jpg(preview(self._files[index][0]))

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
            count=0
            self._stop.clear()
            for src,out in sorted(plan):
                if self._stop.is_set():
                    break
                try:
                    copy_photo(src,out)
                    count+=1
                except FileExistsError:
                    pass
            return f'{count} kopiert · {len(plan)-count} übersprungen'
        finally:
            self._busy.release()


if __name__=='__main__':
    import webview
    api=Studio()
    smoke='--smoke' in sys.argv
    html=(BASE/'studio.html').read_text('utf8')
    for key in ['strip','welcome']:
        html=html.replace('@'+key+'@','data:image/jpeg;base64,'+base64.b64encode((BASE/'assets'/(key+'.jpg')).read_bytes()).decode())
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
