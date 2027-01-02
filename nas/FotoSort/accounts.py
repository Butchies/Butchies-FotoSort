"""One private NAS, explicit account allowlist, fixed lifetime sessions."""
import hashlib,hmac,json,secrets,smtplib,sqlite3,ssl,time
from pathlib import Path
from email.message import EmailMessage
from contextlib import closing,contextmanager
from flask import abort,request,current_app,jsonify

def config():
    path=current_app.config['AUTH']/'mail.json'
    if not path.exists():return None
    try:
        data=json.loads(path.read_text('utf8'))
        if not isinstance(data.get('users'),dict):abort(503)
        return data
    except (OSError,ValueError,AttributeError):abort(503)

@contextmanager
def database():
    with closing(sqlite3.connect(current_app.config['AUTH']/'accounts.db',timeout=15)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY,password TEXT,temp TEXT,until INTEGER,sent INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,email TEXT,expiry INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS limits(email TEXT PRIMARY KEY,start INTEGER,tries INTEGER)')
        yield db

def digest(value):return hashlib.sha256(value.encode()).hexdigest()

def stretch(value,salt=None):
    if not isinstance(value,str) or not 1<=len(value)<=256:abort(400)
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(salt),600000).hex()

def matches(value,stored):
    return stored and hmac.compare_digest(stored,stretch(value,stored.split(':')[0]))

def send(cfg,email,code):
    msg=EmailMessage()
    msg['From']=cfg['sender']
    msg['To']=email
    msg['Subject']='Butchies FotoSort · Temporäres Passwort'
    msg.set_content('Dein einmaliges Startpasswort lautet '+code+'\nEs gilt eine Stunde. Lege in der App dein eigenes Passwort fest. Falls du die Anmeldung nicht angefordert hast, ignoriere diese Mail.')
    with smtplib.SMTP_SSL(cfg['host'],int(cfg.get('port',465)),timeout=15,context=ssl.create_default_context()) as client:
        client.login(cfg['username'],cfg['password'])
        client.send_message(msg)

def identity(cfg,scope=None):
    auth=request.headers.get('Authorization','')
    if not auth.startswith('Bearer '):abort(401)
    with database() as db:
        row=db.execute('SELECT email,expiry FROM sessions WHERE hash=? AND expiry>?',(digest(auth[7:]),time.time())).fetchone()
    if not row or row[0] not in cfg['users']:abort(401)
    if scope and scope not in cfg['users'][row[0]]:abort(403)
    activity(row[0],'visit')
    return row

def limit(email,now):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT start,tries FROM limits WHERE email=?',(email,)).fetchone()
        start,count=row if row and row[0]+600>now else (now,0)
        if count>=10:abort(429)
        db.execute('INSERT OR REPLACE INTO limits VALUES(?,?,?)',(email,start,count+1))

def handle(action):
    cfg=config()
    if not cfg:abort(503)
    if not request.content_length or request.content_length>4096:abort(400)
    body=request.get_json()
    if not isinstance(body,dict):abort(400)
    now=int(time.time())
    if action in ('status','logout','change'):
        email,expiry=identity(cfg)
        if action=='status':return jsonify(email=email,seconds=expiry-now,rights=cfg['users'][email])
        if action=='logout':
            with database() as db:db.execute('DELETE FROM sessions WHERE hash=?',(digest(request.headers['Authorization'][7:]),))
            activity(email,'logout')
            return jsonify(ok=True)
    else:
        email=str(body.get('email','')).strip().lower()
        if email not in cfg['users']:
            if action in ('start','reset'):return jsonify(ok=True)
            abort(401)
    if action in ('start','reset'):
        code=secrets.token_urlsafe(15)
        with database() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT password,sent FROM users WHERE email=?',(email,)).fetchone()
            if bool(row and row[0])!=(action=='reset') or (row and row[1]+120>now):return jsonify(ok=True)
            db.execute('INSERT OR REPLACE INTO users VALUES(?,?,?,?,?)',(email,row[0] if row else None,stretch(code),now+3600,now))
        try:send(cfg,email,code)
        except (OSError,ValueError,KeyError,smtplib.SMTPException):
            with database() as db:db.execute('UPDATE users SET temp=NULL,until=NULL,sent=0 WHERE email=? AND sent=?',(email,now))
            abort(503)
        return jsonify(ok=True)
    limit(email,now)
    if action not in ('login','activate','change'):abort(404)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT password,temp,until FROM users WHERE email=?',(email,)).fetchone()
        if not row:abort(401)
        if action=='activate':
            if not row[2] or row[2]<=time.time() or not matches(body.get('password'),row[1]):abort(401)
        elif not matches(body.get('password'),row[0]):abort(401)
        if action!='login':
            new=body.get('new','')
            if not isinstance(new,str) or len(new)<12 or new==body.get('password'):abort(400)
            db.execute('UPDATE users SET password=?,temp=NULL,until=NULL WHERE email=?',(stretch(new),email))
            db.execute('DELETE FROM sessions WHERE email=?',(email,))
        db.execute('DELETE FROM limits WHERE email=?',(email,))
        db.execute('DELETE FROM sessions WHERE expiry<=?',(now,))
        if action!='change':
            token=secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(token),email,now+86400))
    activity(email,action)
    if action=='change':return jsonify(ok=True)
    return jsonify(token=token,email=email,seconds=86400,rights=cfg['users'][email])

def activity(email,event):
    import os,tempfile
    now=int(time.time())
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS history(email TEXT PRIMARY KEY,registered INTEGER,login INTEGER,visit INTEGER)')
        row=db.execute('SELECT registered,login,visit FROM history WHERE email=?',(email,)).fetchone()
        if event=='visit' and row and now-row[2]<60:return
        db.execute('INSERT OR REPLACE INTO history VALUES(?,?,?,?)',(email,row[0] if row else now,now if event in ('activate','login') else (row[1] if row else None),now))
        rows=db.execute('SELECT h.email,h.registered,h.login,h.visit,max(s.expiry) FROM history h LEFT JOIN sessions s ON h.email=s.email GROUP BY h.email').fetchall()
        folder=current_app.config['STATUS']
        try:
            with tempfile.NamedTemporaryFile(dir=folder,delete=False,mode='w') as f:
                json.dump(rows,f)
            os.chmod(f.name,0o644)
            os.replace(f.name,folder/'activity.json')
        except OSError:current_app.logger.warning('Home-Status nicht verfügbar')
