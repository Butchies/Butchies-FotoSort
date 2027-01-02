import accounts
import fcntl
import tempfile,json,os,re,shutil
import hashlib,hmac,sqlite3,time
from pathlib import Path
from flask import Flask,request,abort,g,send_file,jsonify,Response
app=Flask(__name__)
app.config.update(STATUS=Path("/status"),AUTH=Path("/accounts"),ROOT=Path('/library'),BACKUP=Path("/backup"),INBOX=Path("/inbox"),MAX_CONTENT_LENGTH=1024**3)
MIME={'.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.webp':'image/webp','.mp4':'video/mp4','.m4v':'video/mp4','.webm':'video/webm','.mov':'video/quicktime'}

app.add_url_rule('/account/<action>',view_func=accounts.handle,methods=['POST'])

@app.before_request
def check():
    if request.path in ('/','/health') or request.endpoint=='handle':return
    if request.path in ('/upload','/upload/check'):
        verify_upload()
        return
    try:
        path=app.config['ROOT']/'.fotosort-remote.sqlite'
        if path.is_symlink():abort(403)
        g.db=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
        g.db.execute('PRAGMA trusted_schema=OFF')
        g.db.row_factory=sqlite3.Row
        key,expiry=g.db.execute('SELECT hash,expiry FROM access').fetchone()
    except (sqlite3.Error,TypeError,ValueError):abort(401)
    cfg=accounts.config()
    if cfg:
        accounts.identity(cfg,'gallery')
        if time.time()>=expiry:abort(403)
        return
    supplied=request.headers.get('Authorization','')
    if not supplied.startswith('Bearer ') or time.time()>=expiry or not hmac.compare_digest(hashlib.sha256(supplied[7:].encode()).hexdigest(),key):abort(401)

@app.teardown_request
def close(exc):
    if 'db' in g:g.db.close()

@app.after_request
def headers(response):
    response.headers.update({'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'"})
    return response

@app.route('/')
def home():
    return Response('Butchies FotoSort · Server bereit. Bitte mit der FotoSort-App verbinden.',mimetype='text/plain')

@app.route('/health')
def health():return 'FotoSort-1'

@app.route('/media')
def media():
    offset=max(0,request.args.get('offset',0,type=int))
    rows=g.db.execute('SELECT id,name,day,city,folder,people,video FROM media ORDER BY id LIMIT 100 OFFSET ?',(offset,))
    return jsonify([dict(r) for r in rows])

@app.route('/<kind>/<int:idx>')
def content(kind,idx):
    if kind not in ('thumb','file'):abort(404)
    r=g.db.execute('SELECT * FROM media WHERE id=?',(idx,)).fetchone()
    if not r:abort(404)
    root=app.config['ROOT']
    p=root/r['path']
    if not p.is_relative_to(root) or any(t.casefold() in ('..','ausgeblendet','_fotosort_papierkorb') for t in p.parts):abort(404)
    try:
        if p.resolve(strict=True)!=p or not p.is_file():abort(404)
        st=p.stat()
    except (OSError,RuntimeError):abort(404)
    if st.st_size!=r['size'] or int(st.st_mtime)!=r['stamp']:abort(404)
    mime=MIME.get(p.suffix.lower())
    if kind=='thumb' or not mime:
        if not r['thumb']:abort(404)
        return Response(r['thumb'],mimetype='image/jpeg')
    return send_file(p,mimetype=mime,conditional=True)

def verify_upload():
    cfg=accounts.config()
    if cfg:
        accounts.identity(cfg,'upload')
        return
    path=app.config['ROOT']/'.fotosort-upload.json'
    try:
        if path.is_symlink() or path.stat().st_size>512:abort(401)
        digest,expires=json.loads(path.read_text())
        auth=request.headers.get('Authorization','')
        if not auth.startswith('Bearer ') or time.time()>=expires or not hmac.compare_digest(hashlib.sha256(auth[7:].encode()).hexdigest(),digest):
            abort(401)
    except (OSError,ValueError,TypeError):abort(401)

@app.route('/upload/check')
def upload_check():
    return jsonify(upload=True)

def extension(data):
    if data.startswith(b'\xff\xd8\xff'):return '.jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):return '.png'
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP':return '.webp'
    if data[4:8]==b'ftyp':
        if data[8:12] in (b'heic',b'heix',b'mif1',b'hevc'):return '.heic'
        if data[8:12]==b'qt  ':return '.mov'
        if data[8:12] in (b'isom',b'iso2',b'mp41',b'mp42',b'avc1',b'M4V '):return '.mp4'
    abort(415)

def checksum(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(262144),b''):digest.update(chunk)
    return digest.hexdigest()

@app.route('/upload',methods=['POST'])
def upload():
    dest=request.headers.get('X-Destination','')
    expected=request.headers.get('X-SHA256','')
    if dest not in ('backup','gallery') or not re.fullmatch('[a-f0-9]{64}',expected):abort(400)
    size=request.content_length
    if not size or size>app.config['MAX_CONTENT_LENGTH']:abort(413)
    folder=app.config['BACKUP' if dest=='backup' else 'INBOX']
    if shutil.disk_usage(folder).free<size+512*1024**2:return jsonify(error='Speicher voll'),507
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False,suffix='.part') as f:
            tmp=Path(f.name)
            for block in iter(lambda:request.stream.read(262144),b''):f.write(block)
            f.flush()
            os.fsync(f.fileno())
        if tmp.stat().st_size!=size or checksum(tmp)!=expected:abort(422)
        with tmp.open('rb') as f:ext=extension(f.read(32))
        verify_upload()
        stem=request.headers.get('X-Name','')
        if not re.fullmatch('[a-zA-Z0-9_-]{0,80}',stem):abort(400)
        with (folder/'.upload-lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            target=next(folder.glob(expected+'_*'),folder/(expected+ext))
            if target.exists():
                if target.is_symlink() or not target.is_file() or checksum(target)!=expected:abort(409)
                duplicate=True
            else:
                if stem:target=folder/(expected+'_'+stem+ext)
                if dest=='gallery':tmp.chmod(0o644)
                os.link(tmp,target)
                duplicate=False
        if dest=='gallery':
            with tempfile.NamedTemporaryFile(dir=folder,delete=False) as flag:
                flag.write(os.urandom(16))
            os.replace(flag.name,folder/'.eingang')
        return jsonify(sha256=expected,duplicate=duplicate)
    finally:
        if tmp is not None:
            try:tmp.unlink()
            except FileNotFoundError:pass
