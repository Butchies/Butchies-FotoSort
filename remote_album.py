"""Publish an explicit, time-limited gallery to a configured FotoSort NAS."""
import base64, hashlib, json, os, secrets, sqlite3, time
from pathlib import Path
from contextlib import closing

INDEX='.fotosort-remote.sqlite'
def publish(db,root,ids,upload=False):
    root=Path(root)
    def state(key,default):
        row=db.execute('SELECT value FROM state WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else default
    config=state('nasImport',{})
    if not config or Path(config['dest'])!=root or (root/'.butchies-fotosort-id').read_text('ascii')!=config['token']:
        raise ValueError('NAS-Kennung stimmt nicht.')
    if upload:
        final=root/'.fotosort-upload.json'
        if ids is None:
            final.unlink(missing_ok=True)
            return dict(message='Handy-Übertragung deaktiviert.')
        token=secrets.token_urlsafe(24)
        tmp=root/(final.name+'.'+secrets.token_hex(10))
        try:
            with tmp.open('x') as out:
                json.dump([hashlib.sha256(token.encode()).hexdigest(),int(time.time())+7*86400],out)
            os.replace(tmp,final)
        finally:tmp.unlink(missing_ok=True)
        return dict(token=token,message='Upload-Schlüssel für 7 Tage. In der APK unter Handy-Backup eingeben.')
    final=root/INDEX
    if ids is None:
        final.unlink(missing_ok=True)
        return {'message':'Fernzugriff beendet.'}
    selected=set(ids)
    if not selected:raise ValueError('Bitte zuerst Bilder oder Videos markieren.')
    blocked={s.strip().casefold() for s in state('muted',[])+state('own',[])+state('hidden',{}).get('names',[])}
    folders=[Path(s) for s in state('excludedFolders',[])]
    names=state('names',{})
    token=secrets.token_urlsafe(24)
    tmp=root/(INDEX+'.'+secrets.token_hex(10))
    count=0
    try:
        with closing(sqlite3.connect(tmp)) as out,out:
            out.execute('CREATE TABLE access(hash,expiry)')
            out.execute('INSERT INTO access VALUES(?,?)',(hashlib.sha256(token.encode()).hexdigest(),int(time.time())+7*86400))
            out.execute('CREATE TABLE media(id INTEGER PRIMARY KEY,path,size,stamp,name,day,city,folder,people,video,thumb)')
            for i in sorted(selected,reverse=True):
                row=db.execute('SELECT path,data FROM photos WHERE id=?',(i,)).fetchone()
                if not row:continue
                path=Path(row[0])
                item=json.loads(row[1])
                if item.get('deleted') or item.get('pending') or not path.is_relative_to(root):continue
                rel=path.relative_to(root)
                if any(x.casefold() in ('ausgeblendet','_fotosort_papierkorb','..') for x in rel.parts):continue
                if any(path.is_relative_to(ex) for ex in folders):continue
                people=[names.get(str(face[0]),'').strip() for face in item.get('faces',[])]
                if any(n.casefold() in blocked for n in people):continue
                try:stat=path.stat()
                except OSError:continue
                thumb=item.get('thumb','')
                image=base64.b64decode(thumb.split(',',1)[1]) if thumb.startswith('data:image/jpeg;base64,') else b''
                out.execute('INSERT INTO media VALUES(NULL,?,?,?,?,?,?,?,?,?,?)',(rel.as_posix(),stat.st_size,int(stat.st_mtime),path.name,item.get('day',''),item.get('city',''),item.get('folder',''),', '.join(filter(None,people)),bool(item.get('video')),image))
                count+=1
        if not count:raise ValueError('Keine freigabefähigen NAS-Dateien ausgewählt.')
        os.replace(tmp,final)
    finally:tmp.unlink(missing_ok=True)
    return dict(token=token,message=f'{count} Dateien für 7 Tage freigegeben. Schlüssel jetzt kopieren.')
