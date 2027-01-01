"""Incremental photo intake. A cached hash can suggest a match, never authorize deletion."""
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from contextlib import contextmanager
from fotosort import VIDEOS,media_path,FORMATS, RAW, TRASH, target


def excluded(path):
    parts=[s.casefold() for s in path.parts]
    return TRASH.casefold() in parts or 'ausgeblendet' in parts


def linked(path):
    return path.is_symlink() or getattr(path,'is_junction',lambda:False)()


def check_roots(src,nas):
    if (src==src.parent or excluded(src) or excluded(nas) or src.is_relative_to(nas)
            or nas.is_relative_to(src) or src.samefile(nas)):
        raise ValueError('Getrennte Ordner für Eingang und NAS wählen. Kein Laufwerksstamm als Eingang.')
    for root,other in ((src,nas),(nas,src)):
        if any(other.samefile(p) for p in root.parents):
            raise ValueError('Eingang und NAS dürfen nicht ineinander liegen.')


def fingerprint(path):
    st=path.stat()
    return (st.st_size,st.st_mtime_ns,st.st_dev,st.st_ino)


def digest(stream,stop):
    h=hashlib.sha256()
    while block:=stream.read(1024*1024):
        if stop.is_set():
            raise InterruptedError()
        h.update(block)
    return h.hexdigest()


@contextmanager
def locked(path,delete=False):
    # Windows: deny concurrent writing/renaming, delete only the verified handle.
    if os.name!='nt':
        with path.open('rb') as f:
            yield f,path.unlink
        return
    import ctypes as c, msvcrt
    from ctypes import wintypes as w
    kernel=c.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    create.restype=w.HANDLE
    handle=create(str(path),0x80000000|(0x10000 if delete else 0),1,None,3,0,None)
    if handle==w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    def remove():
        flag=c.c_ubyte(1)
        if not kernel.SetFileInformationByHandle(w.HANDLE(handle),4,c.byref(flag),c.sizeof(flag)):
            raise c.WinError(c.get_last_error())
    with os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY),'rb') as f:
        yield f,remove


def publish(src,out,expected,stop):
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out.parent,suffix='.part',delete=False) as tmp:
        tmp_path=Path(tmp.name)
    try:
        with src.open('rb') as f,tmp_path.open('wb') as dest:
            while block:=f.read(1024*1024):
                if stop.is_set():
                    raise InterruptedError()
                dest.write(block)
            dest.flush()
            os.fsync(dest.fileno())
        with tmp_path.open('rb') as f:
            if digest(f,stop)!=expected:
                raise ValueError('Übertragungsfehler')
        shutil.copystat(src,tmp_path)
        i=1
        while True:
            candidate=out if i==1 else out.with_name(f'{out.stem} ({i}){out.suffix}')
            try:
                if os.name=='nt':
                    tmp_path.rename(candidate)
                else:
                    os.link(tmp_path,candidate)
                return candidate
            except FileExistsError:
                i+=1
    finally:
        tmp_path.unlink(missing_ok=True)


def finish(src,dst,stamp,expected,stop,record):
    if src.samefile(dst) or linked(src) or linked(dst):
        raise ValueError('Verknüpfte Datei')
    with locked(src,True) as (a,remove),locked(dst) as (b,_):
        if (digest(a,stop)!=expected or digest(b,stop)!=expected
                or fingerprint(src)!=stamp or dst.stat().st_size!=stamp[0]):
            raise ValueError('Datei geändert oder Übertragung unvollständig')
        record(src,dst)
        if not stop.is_set() and fingerprint(src)==stamp and dst.stat().st_size==stamp[0]:
            remove()


def layout(root,src,nas,city,day,folder_mode):
    chain=[root]
    for part in src.parent.relative_to(root).parts:
        chain.append(chain[-1]/part)
    event=next((d for d in chain if 'hochzeit' in d.name.casefold()),None)
    base=target(nas,Path('bild.jpg'),city or 'Ohne Ort',day or '01.01.2000').parent
    if event or folder_mode:
        event=event or chain[min(1,len(chain)-1)]
        out=base.parent/event.name/src.relative_to(event)
        return media_path(out.parent,src) if src.suffix.lower() in VIDEOS else out
    if not day:
        base=base.parent/'Ohne Datum'
    return media_path(base,src)


def run(db,root,nas,recursive,folder_mode,walk,describe,record,stop,progress,*,copy_only=False,report=None,videos=False,matching=None):
    check_roots(root,nas)
    db.execute('CREATE TABLE IF NOT EXISTS hashes(path TEXT PRIMARY KEY,stamp TEXT,sha TEXT)')
    index={}
    errors=[]
    copied=duplicates=0
    def files(parent,recurse):
        for p in walk(parent,recurse,errors):
            if stop.is_set():
                break
            if parent==root and not (videos or copy_only) and p.suffix.lower() in VIDEOS:
                continue
            if p.suffix.lower() in FORMATS and not linked(p) and not excluded(p):
                yield p
    def stage(parent,recurse,title,phase):
        if not report:
            yield from enumerate(files(parent,recurse))
            return
        batch=[]
        report(title)
        for p in files(parent,recurse):
            batch.append(p)
            if len(batch)%100==0:
                report(title,detail=f'{len(batch)} Fotos gefunden')
        for i,p in enumerate(batch):
            if stop.is_set():
                break
            def update(label=phase):
                report(label,i,len(batch),p.name,
                       f'{copied} übertragen · {duplicates} Dubletten · {len(errors)} Fehler' if parent==root else f'{len(errors)} Fehler')
            update()
            yield i,p
        if not stop.is_set():
            report(phase,len(batch),len(batch),detail=f'{copied} übertragen · {duplicates} Dubletten · {len(errors)} Fehler' if parent==root else '')
    for i,p in stage(nas,True,'NAS durchsuchen','NAS-Dateien prüfen'):
        if i%100==0:
            progress(f'NAS prüfen · {i} Fotos')
            db.commit()
        try:
            stamp=str(fingerprint(p))
            row=db.execute('SELECT sha FROM hashes WHERE path=? AND stamp=?',(str(p),stamp)).fetchone()
            if row:
                sha=row[0]
            else:
                with p.open('rb') as f:
                    sha=digest(f,stop)
                db.execute('INSERT OR REPLACE INTO hashes VALUES (?,?,?)',(str(p),stamp,sha))
            index.setdefault(sha,p)
        except InterruptedError:
            if stop.is_set(): break
            raise
        except OSError as e:
            errors.append(e)
    db.commit()
    events={}
    for i,p in stage(root,recursive,"Eingangsordner durchsuchen","Übertragen und SHA-256 prüfen"):
        if i%10==0:
            progress(f'Import · {copied} übertragen · {duplicates} Dubletten')
        try:
            if p.resolve(strict=True)!=p or not p.is_file():
                continue
            stamp=fingerprint(p)
            with p.open('rb') as f:
                sha=digest(f,stop)
            city,day=describe(p)
            dst=index.get(sha)
            duplicate=dst is not None
            if not duplicate:
                dst=layout(root,p,nas,city,day,folder_mode)
                if folder_mode or any('hochzeit' in s.casefold() for s in [root.name,*p.parent.relative_to(root).parts]):
                    rel=dst.relative_to(nas)
                    dst=events.setdefault(rel.parts[1],dst.parents[len(rel.parts)-2])/Path(*rel.parts[1:])
                elif p.suffix.lower() in VIDEOS and matching and city and day:
                    options=matching.get((city.strip().casefold(),day),set())
                    if len(options)==1:
                        folder=next(iter(options))
                        if folder.is_dir() and folder.resolve()==folder and folder.is_relative_to(nas):
                            dst=media_path(folder,p)
                if excluded(dst) or dst.resolve()!=dst or not dst.is_relative_to(nas):
                    raise ValueError('Ungültiger Zielordner')
                dst=publish(p,dst,sha,stop)
                index[sha]=dst
            if dst.resolve(strict=True)!=dst or not dst.is_relative_to(nas):
                raise ValueError('NAS-Pfad geändert')
            if copy_only:
                with locked(p) as (a,_),locked(dst) as (b,_):
                    if fingerprint(p)!=stamp or digest(a,stop)!=sha or digest(b,stop)!=sha:
                        raise ValueError('Übertragung läuft noch oder Kopie unvollständig')
                    if not duplicate:
                        db.execute('INSERT OR REPLACE INTO intake VALUES (?,?,?)',(str(dst),city,day))
                    record(p,dst)
            else:
                finish(p,dst,stamp,sha,stop,record)
            duplicates+=int(duplicate)
            copied+=int(not duplicate)
        except InterruptedError:
            if stop.is_set(): break
            raise
        except Exception as e:
            errors.append(f'{p.name} · {e}')
    return f'{copied} übertragen · {duplicates} Dubletten · {len(errors)} Fehler'+(' · '+str(errors[0]) if errors else '')
