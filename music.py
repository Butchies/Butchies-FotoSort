"""Local song catalogue. Only explicitly imported media can be streamed."""
import os, re, json, shutil, secrets, threading, mimetypes, zipfile, hashlib
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import av
from PIL import Image
from videomedia import VIDEOS

from music_sort import OUTPUT,organize,visuals

AUDIO={'.wave','.mp3','.aac','.flac','.m4a','.ogg','.opus','.wav','.wma'}
PICTURES={'.jpg','.jpeg','.png','.webp','.bmp'}
TYPES={**dict.fromkeys(AUDIO,'Audio'),**dict.fromkeys(VIDEOS,'Videos'),
       **dict.fromkeys(PICTURES,'Cover'),'.srt':'Untertitel','.vtt':'Untertitel',
       '.txt':'Texte','.md':'Texte','.pdf':'Texte','.docx':'Texte','.zip':'Archiv',
       '.json':'Produktion','.lrc':'Untertitel'}
CHANNELS=['YouTube 4K','YouTube Shorts','Facebook Reels','Instagram Reels','WhatsApp Status','TikTok']
PATTERNS=['youtube|yt|4k','shorts?','facebook|fb','instagram|insta|ig','whatsapp|wa','tiktok']
VERSIONS=['Bose Car Edition','Radio Edit','DE EN','EN DE','Deutsch','English','Englisch','DE','EN','Duo','Instrumental']
GENERIC='originalmusik|original|songs?|audio|videos?|cover|texte?|lyrics|untertitel|produktion|backup|archiv|musik|music|master|export|versionen|projektarchiv|bilder|downloads|platforms|plattformen|dateien|beschreibungen|thumbnails?'
EXTRA='\\d{3,5}x\\d{3,5}|2160p|720p|1080x1920|4k|uhd|1080p|16x9|9x16|1x1|status|reels?|thumbnail|langfassung|kurzfassung|full|mit schrift|ohne schrift|mit titel|ohne titel|beschreibung|butchies groove|suno|prompt|tags|final|v[0-9]+|take [0-9]+'
def words(s):
    return re.sub(r'[\W_]+',' ',s).strip()

def classify(path,root):
    parts=path.relative_to(root).parts
    full=' '+words(' '.join(parts[:-1])+' '+path.stem).lower()+' '
    platforms=[CHANNELS[i] for i in [1,2,3,4,5,0] if re.search(r'\b('+PATTERNS[i]+r')\b',full)]
    version=next((v for v in VERSIONS if ' '+v.lower()+' ' in full),'Standard')
    if language(version):version='Standard'
    title=''
    for part in [*parts[:-1],path.stem]:
        raw=words(re.sub(r'^\d+[ ._-]+','',part))
        clean=re.sub(r'\b('+GENERIC+'|'+EXTRA+'|'+'|'.join(PATTERNS+VERSIONS)+r')\b',' ',raw,flags=re.I)
        title=' '.join(clean.split())
        if title and not title.isdigit():
            break
        title=''
    return title or 'Zu prüfen',version,platforms[0] if platforms else ''


def language(text):
    tokens=set(words(text).lower().split())
    de=tokens.intersection(('de','deu','ger','deutsch','german'))
    en=tokens.intersection(('en','eng','englisch','english'))
    return 'DE+EN' if de and en else 'DE' if de else 'EN' if en else ''

def text_language(text):
    terms=set(words(text).casefold().split())
    de=len(terms.intersection('ich du er sie nicht und mit die der das ein eine wir für mich dich dein mein ist auf von'.split()))
    en=len(terms.intersection('the you and your we my this that for with but not are from me just have when our will'.split()))
    return 'DE' if de>=4 and de>2*en else 'EN' if en>=4 and en>2*de else ''

def resolution(size):
    if not size or not min(size):return ''
    w,h=size
    return ('Querformat' if w>h else 'Hochformat' if h>w else 'Quadrat')+f' {w}x{h}'

def cover_text(p):
    from rapidocr import RapidOCR
    import numpy as np
    if not hasattr(cover_text,'reader'):cover_text.reader=RapidOCR()
    with Image.open(p) as im:
        im.thumbnail((1024,1024))
        r=cover_text.reader(np.asarray(im.convert('RGB')))
        return ' '.join(t for t,q in zip(r.txts or (),r.scores or ()) if q>=.85)[:512]

def details(p):
    data={}
    try:
        if p.suffix.lower() in PICTURES:
            with Image.open(p) as im:
                data['size']=list(im.size)
        elif p.suffix.lower() in AUDIO|VIDEOS:
            with p.open('rb') as f,av.open(f,options={'protocol_whitelist':'pipe'}) as c:
                meta={k.lower():v for k,v in c.metadata.items()}
                data.update(seconds=round((c.duration or 0)/av.time_base,2),artist=meta.get('artist',''),title=meta.get('title',''))
                if c.streams.audio:
                    data['audioLang']=language(c.streams.audio[0].metadata.get('language','') or meta.get('language',''))
                if c.streams.video:
                    v=c.streams.video[0]
                    data['size']=[v.codec_context.width,v.codec_context.height]
                if c.streams.audio:
                    # An exact match of the decoded opening is only a suggestion.
                    h=hashlib.sha256()
                    for i,frame in enumerate(c.decode(audio=0)):
                        h.update(frame.to_ndarray().tobytes())
                        if i==31:
                            data['sample']=h.hexdigest()
                            break
    except Exception:
        data['check']=True
    return data

def safe(text):
    label=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',text)[:100].strip(' .')
    if not label or re.fullmatch(r'(?i)(con|aux|nul|prn|com\d|lpt\d)(\..*)?',label):
        raise ValueError('Ungültiger Name.')
    return label

def serve(catalog):
    key='/'+secrets.token_urlsafe(24)+'/'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_HEAD(self):
            self.send_media(False)
        def do_GET(self):
            self.send_media(True)
        def send_media(self,body):
            if not self.path.startswith(key):
                return self.send_error(404)
            try:
                p=catalog.file(self.path[len(key):])
                if p.suffix.lower() not in AUDIO|VIDEOS|PICTURES|{'.vtt'}:
                    return self.send_error(403)
                with p.open('rb') as f:
                    length=os.fstat(f.fileno()).st_size
                    start,end=0,length-1
                    span=self.headers.get('Range')
                    if span:
                        m=re.fullmatch(r'bytes=(\d{0,18})-(\d{0,18})',span)
                        if not m or not any(m.groups()):
                            return self.send_error(416)
                        lo,hi=m.groups()
                        start=int(lo) if lo else max(0,length-int(hi))
                        if lo and hi:
                            end=min(end,int(hi))
                        if start>end:
                            return self.send_error(416)
                    self.send_response(206 if span else 200)
                    self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
                    self.send_header('X-Content-Type-Options','nosniff')
                    self.send_header('Access-Control-Allow-Origin','*')
                    self.send_header('Accept-Ranges','bytes')
                    if span:
                        self.send_header('Content-Range',f'bytes {start}-{end}/{length}')
                    remaining=end-start+1
                    self.send_header('Content-Length',str(remaining))
                    self.end_headers()
                    f.seek(start)
                    while body and remaining:
                        chunk=f.read(min(remaining,256*1024))
                        if not chunk:break
                        self.wfile.write(chunk)
                        remaining-=len(chunk)
            except (BrokenPipeError,ConnectionResetError):
                pass
            except (KeyError,OSError,ValueError):
                self.send_error(404)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server,'http://127.0.0.1:'+str(server.server_port)+key

class Music:
    def __init__(self,path):
        self.path=path
        self.data=json.loads(path.read_text('utf8')) if path.exists() else dict(view=0,artist='Butchies Groove',projects={},assets={},roots=[],hover=True)
        self.server=None
        self.report=lambda *args:None
        self.url=''
    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server=None
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.data,ensure_ascii=False),'utf8')
        os.replace(tmp,self.path)
    def file(self,key):
        row=self.data['assets'][key]
        p=Path(row['path'])
        if p.suffix.lower() not in TYPES or p.resolve(strict=True)!=p or not p.is_file():
            raise ValueError('Datei nicht verfügbar.')
        return p
    def project(self,title):
        title=title.strip()
        if not title:raise ValueError('Titel fehlt.')
        projects=self.data['projects']
        for k,r in projects.items():
            if words(r['title']).casefold()==words(title).casefold():
                return k
        key=secrets.token_hex(10)
        projects[key]=dict(title=title,artist=self.data['artist'],notes='',link='',date='',channels={},cover='',main='')
        return key
    def scan(self,root,project='',files=None):
        root=root.resolve(strict=True)
        if OUTPUT.casefold() in (x.casefold() for x in root.parts):
            raise ValueError('Bitte den ursprünglichen Musikordner auswählen.')
        if not root.is_dir() or root==root.parent:
            raise ValueError('Einen Musikordner auswählen.')
        if project and project not in self.data['projects']:raise ValueError('Projekt fehlt.')
        if files is None and not project and str(root) not in self.data['roots']:
            self.data['roots'].append(str(root))
        assets=self.data['assets']
        existing={Path(v['path']):k for k,v in assets.items()}
        samples={v['sample']:v['project'] for v in assets.values() if v.get('sample')}
        count=errors=0
        def walk():
            for parent,dirs,names in os.walk(root):
                dirs[:]=[d for d in dirs if d.lower() not in ('ausgeblendet','_fotosort_papierkorb',OUTPUT.casefold()) and not (Path(parent)/d).is_symlink() and not getattr(Path(parent)/d,'is_junction',lambda:False)()]
                for name in names:yield Path(parent)/name
        self.report('Musikdateien suchen')
        batch=list(walk()) if files is None else files
        for position,p in enumerate(batch):
            self.report('Titel und Cover prüfen',position,len(batch),p.name)
            if p.suffix.lower() not in TYPES or p.is_symlink():continue
            try:
                if p.resolve(strict=True)!=p or not p.is_relative_to(root):continue
                stat=p.stat()
                stamp=str((stat.st_size,stat.st_mtime_ns))
                old=existing.get(p)
                if old and 'visual' in assets[old] and assets[old]['stamp']==stamp and 'lang' in assets[old] and not (self.data.get('ocr',True) and assets[old]['kind']=='Cover' and 'ocr' not in assets[old] and not assets[old].get('ocrFailed')):
                    if project:self.reassign(old,project)
                    continue
                title,version,platform=classify(p,root)
                info=details(p)
                info.update(root=str(root),visual=visuals(p,TYPES[p.suffix.lower()]))
                if info.get('title') and title=='Zu prüfen':title=info['title']
                if title=='Zu prüfen' and not re.fullmatch(GENERIC,words(root.name),re.I) and not project:
                    title=classify(root,root.parent)[0]
                lang=language(str(p.relative_to(root).with_suffix(''))+' '+info.get('title','')) or info.get('audioLang','')
                if p.suffix.lower() in PICTURES and self.data.get('ocr',True):
                    try:
                        info['ocr']=cover_text(p)
                        lang=lang or language(info['ocr']) or text_language(info['ocr'])
                    except Exception:info['ocrFailed']=True
                if not lang and p.suffix.lower() in {'.txt','.lrc','.srt','.vtt','.md'}:
                    with p.open('rb') as f:lang=text_language(f.read(32768).decode('utf8','ignore'))
                if not platform and info.get('size') in ([3840,2160],[4096,2160]) and p.suffix.lower() in VIDEOS:
                    platform=CHANNELS[0]
                if old and assets[old].get('manual'):lang=assets[old].get('lang') or lang
                info.update(lang=lang or 'Offen',manual=bool(project or (old and assets[old].get('manual'))),layout=resolution(info.get('size')))
                hint=samples.get(info.get('sample'))
                pid=project or (assets[old]['project'] if old else self.project(title))
                row=self.data['projects'][pid]
                if info.get('artist') and not row.get('edited'):row['artist']=info['artist']
                key=old or secrets.token_hex(12)
                if old:
                    if project:self.reassign(old,project)
                    version,platform=assets[old]['version'],assets[old]['platform']
                assets[key]=dict(path=str(p),stamp=stamp,name=p.name,kind=TYPES[p.suffix.lower()],project=pid,
                                 version=version,platform=platform,hint=hint if hint!=pid else None,**info)
                if info.get('sample'):samples[info['sample']]=pid
                count+=1
            except (OSError,ValueError):
                errors+=1
        result=organize(self,root)
        return f'{count} neu oder geändert · {errors} Fehler · {result}'
    def reassign(self,k,pid,manual=True):
        projects=self.data['projects']
        if pid not in projects:raise ValueError('Projekt fehlt.')
        a=self.data['assets'][k]
        if manual:a['manual']=True
        if a['project']==pid:return
        old=projects[a['project']]
        for field in ('cover','main'):
            if old[field]==k:old[field]=''
        a.update(project=pid,hint=None)
    def export(self,pid,parent,packed):
        project=self.data['projects'][pid]
        base=parent.resolve(strict=True)
        name=safe(project['artist']+' - '+project['title'])
        dest=base/(name+('.zip' if packed else ''))
        if os.path.lexists(dest):raise ValueError('Ziel existiert bereits. Bitte anderen Ordner auswählen.')
        items=[]
        used=set()
        for key,row in self.data['assets'].items():
            if row['project']!=pid:continue
            p=self.file(key)
            folder=Path(safe(row['platform'] or 'Originale'))/safe(row.get('lang') or 'Offen')/safe(row['version'])/safe(row['kind'])
            if row.get('layout'):folder/=safe(row['layout'])
            target=folder/p.name
            n=1
            while str(target).casefold() in used:
                n+=1
                target=folder/(p.stem+f' ({n})'+p.suffix)
            used.add(str(target).casefold())
            items.append((p,target))
        info=json.dumps(project,indent=2,ensure_ascii=False)
        if packed:
            with zipfile.ZipFile(dest,'x',allowZip64=True) as z:
                z.writestr('Projekt.json',info)
                for n,(p,target) in enumerate(items):
                    self.report('ZIP erstellen',n,len(items),p.name)
                    z.write(p,target.as_posix())
        else:
            dest.mkdir()
            (dest/'Projekt.json').write_text(info,'utf8')
            for n,(p,target) in enumerate(items):
                self.report('Projekt exportieren',n,len(items),p.name)
                out=dest/target
                out.parent.mkdir(exist_ok=True,parents=True)
                if out.resolve()!=out:raise ValueError('Ziel geändert.')
                with p.open('rb') as src,out.open('xb') as f:shutil.copyfileobj(src,f)
        return str(dest)
    def apply(self,action,args):
        projects=self.data['projects']
        assets=self.data['assets']
        pid=args.get('id','')
        key=args.get('key','')
        if action=='settings':
            self.data['ocr']=args.get('ocr',True)
            self.data.update(artist=args['artist'].strip() or 'Butchies Groove',view=int(args['view'])%3,hover=bool(args['hover']))
        elif action=='create':
            pid=self.project(args['title'])
            projects[pid]['created']=True
        elif action=='project':
            r=projects[pid]
            for field in ('cover','main'):
                if args[field] and assets[args[field]]['project']!=pid:raise ValueError('Falsches Projekt.')
            if not args['title'].strip():raise ValueError('Titel fehlt.')
            for field in ('title','artist','notes','link','date','cover','main','lyrics','prompt'):
                r[field]=str(args.get(field,'')).strip()
            r['edited']=True
        elif action=='asset':
            self.reassign(key,pid)
            assets[key].update(lang=args.get('lang') or 'Offen',version=args['version'].strip() or 'Standard',platform=args['platform'])
        elif action=='merge':
            old=args['from']
            if old==pid or pid not in projects:raise ValueError('Anderes Ziel auswählen.')
            source=projects[old]
            projects[pid].setdefault('history',[]).append(source.copy())
            for k,v in assets.items():
                if v['project']==old:self.reassign(k,pid)
                if v.get('hint')==old:v['hint']=None
            del projects[old]
        elif action=='channel':
            projects[pid]['channels'][args['platform']]={k:str(args[k]) for k in ('text','link','state','date')}
        elif action in ('cover','main'):
            if assets[key]['project']!=pid:raise ValueError('Falsche Zuordnung.')
            projects[pid][action]=key
        elif action!='list':
            raise ValueError('Unbekannte Aktion.')
        return pid
