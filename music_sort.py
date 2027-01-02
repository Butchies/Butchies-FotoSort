"""Local project matching and verified, non-destructive project copies."""
import hashlib
import os
import re
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
import av
from PIL import Image, ImageOps

OUTPUT='FotoSort Musikprojekte'
UNKNOWN='Zu prüfen'
NOISE=r'cover(?:s|bild)?|artwork|mp3|wav|wave|flac|mp4|png|jpg|jpeg|webp|m4a|mov|musicvideo|musikvideo|bilder|images?|originale|originals|audios|videos|songs|exports|version|mixdown|mastered|mastering|official|officially|hd|hq|fps|(?:24|25|30|50|60)fps|(?:16 9|9 16|1 1)|(?:\d+ ?x ?\d+)|lang|kurz|long|extended|shorts?|radioedit|remix|reel|social media|square|hochformat|querformat|hochkant|quadratisch|portrait|landscape|vertical|horizontal|mit text|ohne text|no text|with text|with title|without title|no title|titelbild|thumbnail|whats app|you tube|german|eng|deu|kopie|copy|(?:take|version|variante|bild|track|clip|mix|v) ?\d+|(?:\d+) ?(?:kbps|bit|khz)'

def clean(value,artist):
    from music import GENERIC,EXTRA,PATTERNS,VERSIONS,words
    raw=re.sub(r'\s*\(\d+\)$','',value)
    raw=words(re.sub(r'^\d{1,2}[ ._-]+','',raw))
    if artist and words(artist):
        raw=re.sub(r'\b'+re.escape(words(artist))+r'\b',' ',raw,flags=re.I)
    raw=re.sub(r'\b('+NOISE+'|'+EXTRA+'|'+GENERIC+'|'+'|'.join(PATTERNS+VERSIONS)+r')\b',' ',raw,flags=re.I)
    raw=' '.join(raw.split())
    if not raw or re.fullmatch(r'(?i)(?:img|dsc|file|clip|untitled|unbenannt|bild|export|track|chatgpt image|aufnahme|screenshot|vid|pxl|audio)?[ \d]*|[0-9a-f]{12,}',raw):
        return ''
    return raw

def signature(im):
    gray=ImageOps.grayscale(im).resize((17,12))
    pix=gray.tobytes()
    if max(pix)-min(pix)<36:return ''
    bits=''.join('1' if pix[i]>pix[i+1] else '0' for i in range(len(pix)) if i%17!=16)
    if not 19<bits.count('1')<174:return ''
    return format(int(bits,2),'048x')

def visuals(path,kind):
    try:
        if kind=='Cover':
            with Image.open(path) as im:return signature(ImageOps.exif_transpose(im))
        if kind=='Videos':
            with path.open('rb') as f,av.open(f,options={'protocol_whitelist':'pipe'}) as video:
                for i,frame in enumerate(video.decode(video=0)):
                    if i in (0,5,15,30):
                        code=signature(frame.to_image())
                        if code:return code
                    if i>=30:break
    except Exception:
        pass
    return ''

def normal(s):
    return re.sub(r'[\W_]+','',s.casefold())

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def store_copy(root,project,a):
    from music import safe
    source=Path(a['path'])
    dest=root/OUTPUT
    for part in [project['title'],a.get('lang') or 'Offen',a['platform'] or 'Originale',a['version'],a['kind'],a.get('layout')]:
        if part:dest/=safe(part)
    if dest.resolve()!=dest:raise ValueError('Umgeleiteter Zielpfad')
    dest.mkdir(parents=True,exist_ok=True)
    target=dest/source.name
    if not source.is_file() or source.resolve()!=source:raise ValueError('Quelle fehlt')
    before=source.stat()
    if str((before.st_size,before.st_mtime_ns))!=a['stamp']:raise ValueError('Quelle verändert')
    checksum=None
    for n in range(1,10001):
        if n>1:target=dest/(source.stem+f' ({n})'+source.suffix)
        if os.path.lexists(target):
            if target.is_symlink() or not target.is_file():continue
            stat=target.stat()
            if stat.st_size!=before.st_size:continue
            if a.get('copy')==str(target) and a.get('copyTime')==stat.st_mtime_ns:return 0
            checksum=checksum or digest(source)
            if digest(target)!=checksum:continue
            copied=0
        else:
            checksum=checksum or digest(source)
            with NamedTemporaryFile(dir=dest,suffix='.part',delete=False) as f:
                temp=Path(f.name)
                try:
                    with source.open('rb') as src:shutil.copyfileobj(src,f,1024*1024)
                    f.close()
                    if digest(temp)!=checksum:raise ValueError('Prüfsumme abweichend')
                    if os.name=='nt':temp.rename(target)
                    else:os.link(temp,target)
                finally:
                    f.close()
                    temp.unlink(missing_ok=True)
            copied=1
        a.update(copy=str(target),copyTime=target.stat().st_mtime_ns)
        return copied
    raise ValueError('Zu viele Namenskonflikte')

def organize(catalog,root):
    data=catalog.data
    projects=data['projects']
    assets=data['assets']
    local={k:a for k,a in assets.items() if a.get('root')==str(root)}
    previous={a['project'] for a in local.values()}
    names={}
    fixed={a['project'] for a in assets.values() if a.get('manual') or (a.get('root')!=str(root) and a['kind']=='Audio')}
    for pid,p in projects.items():
        key=normal(p['title'])
        if p['title']!=UNKNOWN and (p.get('edited') or pid in fixed or p.get('created')):
            names[key]=p['title']
    candidates={}
    for k,a in local.items():
        old=projects[a['project']]
        path=Path(a['path'])
        artist=a.get('artist') or data['artist']
        file=clean(path.stem,artist)
        if re.match(r'(?i)^(chatgpt image|gemini generated image|generated image|dall.e|whatsapp image|screenshot|bildschirmfoto)',file):file=''
        tag=clean(a.get('title',''),artist)
        folders=[clean(x,artist) for x in reversed(path.relative_to(root).parts[:-1])]
        folder=next(filter(None,folders),'')
        if not folder and not file and not tag:
            folder=clean(root.name,artist)
        if a.get('manual') or old.get('edited') or old.get('created'):
            names[normal(old['title'])]=old['title']
            continue
        candidates[k]=(file,tag,folder)
        if a['kind']=='Audio' and (tag or file or folder):
            title=tag or file or folder
            names.setdefault(normal(title),title)
    def hits(text):
        parts=' '+re.sub(r'[\W_]+',' ',text.casefold()).strip()+' '
        found={title for key,title in names.items() if key==normal(text) or
               (len(key)>=5 and ' '+re.sub(r'[\W_]+',' ',title.casefold()).strip()+' ' in parts)}
        return {x for x in found if not any(normal(x) in normal(y) and x!=y for y in found)}
    for k,(file,tag,folder) in candidates.items():
        if local[k]['kind']!='Videos':continue
        title=tag or file or folder
        if title and not hits(title) and not hits(folder) and (not names or not local[k].get('visual')):
            names.setdefault(normal(title),title)
    def assign(k,title,reason):
        a=assets[k]
        pid=catalog.project(title)
        if pid!=a['project']:catalog.reassign(k,pid,False)
        if a.get('artist') and not projects[pid].get('edited'):projects[pid]['artist']=a['artist']
        a['reason']=reason
        if a.get('hint')==pid:a['hint']=None
    pending={}
    for n,(k,(file,tag,folder)) in enumerate(candidates.items()):
        a=local[k]
        catalog.report('Titel zuordnen',n,len(candidates),a['name'])
        match=hits(tag) or hits(file)
        text=hits(a.get('ocr','')) if data.get('ocr',True) else set()
        if text:match=match|text
        if not match and folder:match=hits(folder)
        if not match and a['kind']=='Cover' and file and not re.search(r'\d{4,}',file) and folder==file:
            match={file}
        if not match and a['kind']=='Cover' and file and not folder and not re.search(r'\d{4,}',file) and not names:
            names.setdefault(normal(file),file)
            match={names[normal(file)]}
        if len(match)==1:
            assign(k,next(iter(match)),'Covertext' if text else 'Titel oder Ordner')
        elif match:assign(k,UNKNOWN,'Widersprüchliche Titel')
        else:
            fallback=tag or file or folder
            if a['kind'] in ('Archiv','Produktion','Texte','Untertitel') and not folder:fallback=''
            pending[k]=fallback
    anchors=[(int(a['visual'],16),projects[a['project']]['title']) for k,a in local.items()
             if a.get('visual') and k not in pending and projects[a['project']]['title']!=UNKNOWN]
    for k,fallback in pending.items():
        visual=assets[k].get('visual')
        matches={t for v,t in anchors if visual and (int(visual,16)^v).bit_count()<=12}
        if len(matches)==1:assign(k,next(iter(matches)),'Bildvergleich')
        elif matches:assign(k,UNKNOWN,'Mehrere ähnliche Bilder')
        else:assign(k,fallback or UNKNOWN,'Dateiname oder Ordner' if fallback else 'Titel fehlt')
    active={a['project'] for a in assets.values()}
    for pid in previous-active:
        p=projects[pid]
        if not any(p.get(x) for x in ('edited','notes','channels','link','lyrics','history','created')):del projects[pid]
    copied=errors=unresolved=0
    for n,a in enumerate(local.values()):
        catalog.report('Projektkopien prüfen',n,len(local),a['name'])
        p=projects[a['project']]
        if p['title']==UNKNOWN:
            unresolved+=1
            continue
        try:
            copied+=store_copy(root,p,a)
            a.pop('copyError',None)
        except (ValueError,OSError) as exc:
            a['copyError']=str(exc)
            errors+=1
    return f'{copied} kopiert · {unresolved} zu prüfen · {errors} Kopierfehler'
