import hashlib,hmac,sqlite3,time
from pathlib import Path
from flask import Flask,request,abort,g,send_file,jsonify,Response
app=Flask(__name__)
app.config.update(ROOT=Path('/library'),MAX_CONTENT_LENGTH=1024)
MIME={'.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.webp':'image/webp','.mp4':'video/mp4','.m4v':'video/mp4','.webm':'video/webm','.mov':'video/quicktime'}

@app.before_request
def check():
    if request.path in ('/','/health'):return
    try:
        path=app.config['ROOT']/'.fotosort-remote.sqlite'
        if path.is_symlink():abort(403)
        g.db=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
        g.db.execute('PRAGMA trusted_schema=OFF')
        g.db.row_factory=sqlite3.Row
        key,expiry=g.db.execute('SELECT hash,expiry FROM access').fetchone()
    except (sqlite3.Error,TypeError,ValueError):abort(401)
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
