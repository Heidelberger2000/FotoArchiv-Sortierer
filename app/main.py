from __future__ import annotations
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from . import sorter

VERSION='1.1.1'
RELEASE='2026-12-27'
ROOT=Path(os.environ.get('PHOTO_ROOT','/photos')).resolve()
DATA=Path(os.environ.get('DATA_ROOT','/data')).resolve()
SECURE_COOKIE=os.environ.get('SECURE_COOKIE','0')=='1'
COOKIE='fotoarchiv_session'
LOCK=threading.RLock()
WORKER=None
MODE='read'
SESSION_AGE=8*3600
APP_DIR=Path(__file__).parent
LOG=logging.getLogger('uvicorn.error')

@contextlib.contextmanager
def db():
    con=sqlite3.connect(DATA/'sorter.sqlite3',timeout=30)
    try:
        con.row_factory=sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        con.execute('PRAGMA busy_timeout=30000')
        with con: yield con
    finally: con.close()

def now(): return int(time.time())
def dump(obj): return json.dumps(obj,ensure_ascii=False,separators=(',',':'))
def fail(msg,code=400): raise HTTPException(code,msg)
def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    raw=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000)
    return f'{salt}${raw.hex()}'
def verify(password,stored):
    if not isinstance(password,str) or len(password)>256: return False
    try: return hmac.compare_digest(password_hash(password,stored.split('$')[0]),stored)
    except (ValueError,TypeError): return False

def require_new_password(p):
    if not isinstance(p,str) or not 12<=len(p)<=256 or p.casefold()=='admin': fail('Neues Passwort: mindestens 12 Zeichen (maximal 256).')

def audit(con,user,event,detail=''):
    con.execute('INSERT INTO audit(ts,username,event,detail) VALUES(?,?,?,?)',(now(),user,event,detail))
    LOG.info('Ereignis: %s', event)

def storage_error(exc):
    try:
        info=DATA.stat()
        attributes=f'Eigentümer {info.st_uid}:{info.st_gid}, Modus {info.st_mode & 0o777:04o}'
    except OSError:
        attributes='Ordnerstatus nicht verfügbar'
    return RuntimeError(
        f'Datenbank-Speicher nicht verfügbar: {DATA} ({attributes}; '
        f'Prozess {os.geteuid()}:{os.getegid()}). '
        f'Das persistente Docker-Volume sorter-data muss unter /data beschreibbar sein. '
        f'Vorhandene Daten nicht löschen. Ursache: {exc}'
    )

def prepare_storage():
    DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Verify actual write access, not just access bits (NAS ACLs and RO mounts).
    with tempfile.NamedTemporaryFile(prefix='.fotoarchiv-writecheck-',dir=DATA) as probe:
        probe.write(b'1')
        probe.flush()
    database=DATA/'sorter.sqlite3'
    if database.is_symlink():
        raise OSError('Symbolischer Link für SQLite-Datenbank unzulässig')
    if database.exists():
        if not database.is_file():
            raise OSError('SQLite-Datenbankpfad ist keine reguläre Datei')
        with database.open('r+b'):
            pass

def init():
    if not ROOT.is_dir(): raise RuntimeError(f'Foto-Stammverzeichnis fehlt: {ROOT}')
    try:
        prepare_storage()
        init_database()
    except (OSError, sqlite3.OperationalError) as exc:
        raise storage_error(exc) from exc
    LOG.info('FotoArchiv Sortierer %s gestartet; Lesemodus aktiv.', VERSION)

def init_database():
    global MODE
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 1, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, csrf TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY, fails INTEGER NOT NULL, until INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, owner TEXT NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL, config TEXT NOT NULL, note TEXT DEFAULT '', executor TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY, job_id INTEGER REFERENCES jobs(id),source TEXT NOT NULL,target TEXT, target_key TEXT, digest TEXT, size INTEGER DEFAULT 0, signature TEXT, meta TEXT, duplicate INTEGER DEFAULT 0,status TEXT NOT NULL,message TEXT DEFAULT '',UNIQUE(job_id,target_key));
        CREATE INDEX IF NOT EXISTS entries_digest ON entries(job_id,digest);
        CREATE INDEX IF NOT EXISTS entries_job ON entries(job_id,id);
        CREATE INDEX IF NOT EXISTS entries_status ON entries(job_id,status,id);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,ts INTEGER NOT NULL,username TEXT NOT NULL,event TEXT NOT NULL,detail TEXT NOT NULL);
        ''')
        if not c.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            c.execute('INSERT INTO users(username,password,role,must_change) VALUES(?,?,?,1)',('admin',password_hash('admin'),'admin'))
            audit(c,'system','initialisiert','Administrator angelegt')
        c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('config',dump(sorter.DEFAULT)))
        c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('developer','Heidelberger2000'))
        c.execute("UPDATE jobs SET status='interrupted',note='Neustart während des Vorgangs: keine automatische Fortsetzung. Dateisystem und Einträge prüfen.' WHERE status IN ('scanning','running')")
        c.execute("UPDATE entries SET status='warning',message='Unterbrechung während Dateiverarbeitung; Quelle und Ziel manuell prüfen.' WHERE status='running'")
        c.execute('DELETE FROM sessions WHERE expires<?',(now(),))
        MODE='read'
    os.chmod(DATA/'sorter.sqlite3',0o600)

@contextlib.asynccontextmanager
async def lifespan(app):
    init(); yield

app=FastAPI(title='FotoArchiv Sortierer',version=VERSION,lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/static',StaticFiles(directory=APP_DIR/'static'),name='static')

@app.middleware('http')
async def headers(request,call_next):
    response=await call_next(request)
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Cache-Control']='no-store'
    return response

@app.exception_handler(sorter.SortError)
async def sort_error(req,e): return JSONResponse({'detail':str(e)},status_code=400)

@app.get('/')
def index(): return FileResponse(APP_DIR/'static'/'index.html')
@app.get('/health')
def health():
    with db() as c: c.execute('SELECT 1').fetchone()
    return {'status':'ok','version':VERSION}

def auth(req,*,admin=False,allow_change=False):
    token=req.cookies.get(COOKIE,'')
    if not token or len(token)>100: fail('Anmeldung erforderlich.',401)
    with db() as c:
        u=c.execute('SELECT u.*,s.csrf,s.token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1',(hashlib.sha256(token.encode()).hexdigest(),now())).fetchone()
    if u is None: fail('Anmeldung erforderlich.',401)
    if req.method not in ('GET','HEAD') and not hmac.compare_digest(req.headers.get('X-CSRF-Token',''),u['csrf']): fail('Ungültiger CSRF-Token.',403)
    if u['must_change'] and not allow_change: fail('Das Initialpasswort muss geändert werden.',403)
    if admin and u['role']!='admin': fail('Administratorrechte erforderlich.',403)
    return u

def guard_active():
    if WORKER is not None and WORKER.is_alive(): fail('Ein Scan oder Sortiervorgang läuft bereits.',409)

def public_user(u): return {'username':u['username'],'role':u['role'],'must_change':bool(u['must_change']),'csrf':u['csrf']}

def check_password(u,p):
    # Persist per-user throttling; unlock automatically after a short cooldown.
    key=f'confirm:{u["id"]}'
    with LOCK,db() as c:
        a=c.execute('SELECT * FROM attempts WHERE key=?',(key,)).fetchone()
        if a and a['fails']>=5 and a['until']>now(): fail('Zu viele Passwortversuche. Bitte 60 Sekunden warten.',429)
        fresh=c.execute('SELECT password,active FROM users WHERE id=?',(u['id'],)).fetchone()
        valid=bool(fresh and fresh['active'] and verify(p,fresh['password']))
        if valid: c.execute('DELETE FROM attempts WHERE key=?',(key,))
        else:
            count=(a['fails'] if a and a['until']>now() else 0)+1
            c.execute('INSERT OR REPLACE INTO attempts VALUES(?,?,?)',(key,count,now()+60))
    if not valid: fail('Passwort falsch.',403)

@app.post('/api/login')
def login(body:dict,req:Request,response:Response):
    name=body.get('username',''); pw=body.get('password','')
    if not isinstance(name,str) or not 1<=len(name)<=64 or not isinstance(pw,str) or len(pw)>256: fail('Ungültige Zugangsdaten.',401)
    key='login:'+ (req.client.host if req.client else 'unknown')
    with LOCK,db() as c:
        a=c.execute('SELECT * FROM attempts WHERE key=?',(key,)).fetchone()
        if a and a['fails']>=5 and a['until']>now(): fail('Zu viele Anmeldeversuche. Bitte 60 Sekunden warten.',429)
        u=c.execute('SELECT * FROM users WHERE username=? COLLATE NOCASE AND active=1',(name,)).fetchone()
        valid=verify(pw,u['password'] if u else '0'*32+'$'+'0'*64) and u is not None
        if not valid:
            count=(a['fails'] if a and a['until']>now() else 0)+1
            c.execute('INSERT OR REPLACE INTO attempts VALUES(?,?,?)',(key,count,now()+60))
        else:
            token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
            c.execute('DELETE FROM attempts WHERE key=?',(key,))
            c.execute('DELETE FROM sessions WHERE expires<=?',(now(),))
            c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],csrf,now()+SESSION_AGE))
            audit(c,u['username'],'Anmeldung')
    if not valid: fail('Ungültige Zugangsdaten.',401)
    response.set_cookie(COOKIE,token,httponly=True,secure=SECURE_COOKIE,samesite='strict',max_age=SESSION_AGE,path='/')
    return {'username':u['username'],'role':u['role'],'must_change':bool(u['must_change']),'csrf':csrf}

@app.get('/api/me')
def me(req:Request): return public_user(auth(req,allow_change=True))
@app.post('/api/logout')
def logout(req:Request,response:Response):
    u=auth(req,allow_change=True)
    with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(u['token'],))
    response.delete_cookie(COOKIE,path='/'); return {'ok':True}

@app.post('/api/password')
def change_password(body:dict,req:Request):
    u=auth(req,allow_change=True); require_new_password(body.get('new_password'))
    check_password(u,body.get('current_password'))
    if verify(body['new_password'],u['password']): fail('Das neue Passwort muss sich vom bisherigen unterscheiden.')
    with LOCK,db() as c:
        c.execute('UPDATE users SET password=?,must_change=0 WHERE id=?',(password_hash(body['new_password']),u['id']))
        c.execute('DELETE FROM sessions WHERE user_id=? AND token<>?',(u['id'],u['token']))
        audit(c,u['username'],'Passwort geändert')
    return {'ok':True}

@app.get('/api/state')
def state(req:Request):
    auth(req)
    with db() as c:
        cfg=json.loads(c.execute("SELECT value FROM settings WHERE key='config'").fetchone()[0]); developer=c.execute("SELECT value FROM settings WHERE key='developer'").fetchone()[0]
    return {'mode':MODE,'config':cfg,'criteria':sorter.CRITERIA,'developer':developer,'version':VERSION,'released':RELEASE,'platform':'Docker / Synology Container Manager','active':bool(WORKER and WORKER.is_alive())}

@app.put('/api/config')
def configure(body:dict,req:Request):
    u=auth(req,admin=True)
    with LOCK:
        guard_active(); cfg=sorter.validate_config(ROOT,body)
        with db() as c:
            c.execute("UPDATE settings SET value=? WHERE key='config'",(dump(cfg),))
            audit(c,u['username'],'Sortierregeln geändert',dump(cfg))
    return cfg

@app.get('/api/folders')
def folders(req:Request,path:str=''):
    auth(req)
    p=sorter.located(ROOT,path,exists=True) if path else ROOT
    if not p.is_dir(): fail('Kein Verzeichnis.')
    try:
        result=sorted(x.relative_to(ROOT).as_posix() for x in p.iterdir() if x.is_dir() and not x.is_symlink() and not sorter.ignored_name(x.name))
    except OSError: fail('Verzeichnis nicht lesbar.')
    return {'path':path,'folders':result[:500],'truncated':len(result)>500}

@app.post('/api/mode')
def set_mode(body:dict,req:Request):
    global MODE
    u=auth(req,admin=True); requested=body.get('mode')
    if requested not in ('read','write'): fail('Ungültiger Modus.')
    with LOCK:
        guard_active(); check_password(u,body.get('password'))
        if requested=='write' and body.get('acknowledge') is not True: fail('Datenverlustwarnung bestätigen.')
        with db() as c: audit(c,u['username'],'Modus geändert',requested)
        MODE=requested
    return {'mode':MODE}

@app.get('/api/users')
def users(req:Request):
    auth(req,admin=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT id,username,role,must_change,active FROM users ORDER BY username')]

@app.post('/api/users')
def add_user(body:dict,req:Request):
    u=auth(req,admin=True); name=body.get('username'); role=body.get('role'); pw=body.get('password')
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{3,48}',name) or role not in ('admin','operator'): fail('Benutzername oder Rolle ungültig.')
    require_new_password(pw)
    try:
        with LOCK,db() as c:
            c.execute('INSERT INTO users(username,password,role,must_change) VALUES(?,?,?,1)',(name,password_hash(pw),role)); audit(c,u['username'],'Benutzer angelegt',name)
    except sqlite3.IntegrityError: fail('Benutzername bereits vorhanden.',409)
    return {'ok':True}

@app.put('/api/users/{uid}')
def edit_user(uid:int,body:dict,req:Request):
    u=auth(req,admin=True)
    with LOCK,db() as c:
        target=c.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
        if not target: fail('Benutzer nicht gefunden.',404)
        if uid==u['id']: fail('Eigenen Account über die Passwortfunktion ändern.')
        active=body.get('active'); role=body.get('role'); pw=body.get('password','')
        if not isinstance(active,bool) or role not in ('admin','operator'): fail('Ungültige Benutzerdaten.')
        if pw: require_new_password(pw)
        c.execute('UPDATE users SET active=?,role=? WHERE id=?',(int(active),role,uid))
        if pw: c.execute('UPDATE users SET password=?,must_change=1 WHERE id=?',(password_hash(pw),uid))
        c.execute('DELETE FROM sessions WHERE user_id=?',(uid,)); audit(c,u['username'],'Benutzer geändert',target['username'])
    return {'ok':True}

@app.put('/api/developer')
def attribution(body:dict,req:Request):
    u=auth(req,admin=True); name=body.get('developer')
    if not isinstance(name,str) or not 1<=len(name.strip())<=100: fail('Entwicklername erforderlich (max. 100 Zeichen).')
    with db() as c:
        c.execute("UPDATE settings SET value=? WHERE key='developer'",(name.strip(),)); audit(c,u['username'],'Entwicklerangabe geändert')
    return {'ok':True}

def scan_worker(jid,cfg):
    errors=[]
    try:
        for source in sorter.enumerate_files(ROOT,cfg,lambda e: errors.append(str(e)) if len(errors)<20 else None):
            with db() as c:
                try:
                    entry=sorter.planned_file(ROOT,source,cfg,lambda d: c.execute('SELECT 1 FROM entries WHERE job_id=? AND digest=?',(jid,d)).fetchone() is not None,lambda t:c.execute('SELECT 1 FROM entries WHERE job_id=? AND target_key=?',(jid,t.casefold())).fetchone() is not None)
                    c.execute('INSERT INTO entries(job_id,source,target,target_key,digest,size,signature,meta,duplicate,status) VALUES(?,?,?,?,?,?,?,?,?,?)',(jid,source,entry['target'],entry['target'].casefold(),entry['digest'],entry['size'],dump(entry['signature']),dump(entry['meta']),int(entry['duplicate']),'planned'))
                except (OSError,sorter.SortError) as e:
                    c.execute('INSERT INTO entries(job_id,source,status,message) VALUES(?,?,?,?)',(jid,source,'error',str(e)))
        with db() as c:
            c.execute('UPDATE jobs SET status=?,note=? WHERE id=?',('ready','; '.join(errors)[:4000],jid)); audit(c,'system','Vorschau bereit',str(jid))
    except Exception as e:
        with db() as c: c.execute("UPDATE jobs SET status='failed',note=? WHERE id=?",(str(e)[:4000],jid))

def operation_worker(jid,action,user):
    try:
        while True:
            with db() as c:
                r=c.execute("SELECT * FROM entries WHERE job_id=? AND status='planned' ORDER BY id LIMIT 1",(jid,)).fetchone()
                if r is None: break
                c.execute("UPDATE entries SET status='running' WHERE id=?",(r['id'],))
            status,message='error','Unbekannter Fehler'
            try:
                entry=dict(r); entry['signature']=json.loads(entry['signature']); status,message=sorter.execute_file(ROOT,entry,action)
            except Exception as e: message=str(e)[:2000]
            with db() as c:
                c.execute('UPDATE entries SET status=?,message=? WHERE id=?',(status,message,r['id']))
        with db() as c:
            n=c.execute("SELECT COUNT(*) FROM entries WHERE job_id=? AND status IN ('error','warning')",(jid,)).fetchone()[0]
            c.execute('UPDATE jobs SET status=? WHERE id=?',('completed_with_errors' if n else 'completed',jid)); audit(c,user,'Sortierung beendet',f'Job {jid}; Warnungen/Fehler: {n}')
    except Exception as e:
        with db() as c: c.execute("UPDATE jobs SET status='interrupted',note=? WHERE id=?",(str(e)[:4000],jid))

@app.post('/api/jobs')
def new_job(req:Request):
    global WORKER
    u=auth(req)
    with LOCK:
        guard_active()
        with db() as c:
            cfg=sorter.validate_config(ROOT,json.loads(c.execute("SELECT value FROM settings WHERE key='config'").fetchone()[0]))
            jid=c.execute("INSERT INTO jobs(owner,created,status,config) VALUES(?,?,'scanning',?)",(u['username'],now(),dump(cfg))).lastrowid
            audit(c,u['username'],'Scan gestartet',str(jid))
        WORKER=threading.Thread(target=scan_worker,args=(jid,cfg),daemon=True); WORKER.start()
    return {'id':jid}

def job_public(c,j):
    d=dict(j); d['config']=json.loads(d['config']); d['counts']={r['status']:r['n'] for r in c.execute('SELECT status,COUNT(*) n FROM entries WHERE job_id=? GROUP BY status',(j['id'],))}
    d['total_bytes']=c.execute('SELECT COALESCE(SUM(size),0) FROM entries WHERE job_id=?',(j['id'],)).fetchone()[0]; return d
@app.get('/api/jobs')
def jobs(req:Request):
    auth(req)
    with db() as c: return [job_public(c,r) for r in c.execute('SELECT * FROM jobs ORDER BY id DESC LIMIT 50')]

@app.get('/api/jobs/{jid}')
def job(jid:int,req:Request,offset:int=0,limit:int=100):
    auth(req); offset=max(offset,0); limit=max(1,min(200,limit))
    with db() as c:
        j=c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
        if not j: fail('Job nicht gefunden.',404)
        rows=[]
        for r in c.execute('SELECT id,source,target,size,meta,duplicate,status,message FROM entries WHERE job_id=? ORDER BY id LIMIT ? OFFSET ?',(jid,limit,offset)):
            d=dict(r); d['meta']=json.loads(d['meta']) if d['meta'] else {}; rows.append(d)
        return {'job':job_public(c,j),'entries':rows,'offset':offset,'limit':limit}

@app.post('/api/jobs/{jid}/execute')
def execute(jid:int,body:dict,req:Request):
    global WORKER
    u=auth(req)
    if body.get('acknowledge') is not True: fail('Datenverlustwarnung bestätigen.')
    with LOCK:
        guard_active()
        if MODE!='write': fail('Zunächst muss ein Administrator den Schreibmodus freigeben.',403)
        check_password(u,body.get('password'))
        with db() as c:
            j=c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
            if not j or j['status']!='ready': fail('Nur abgeschlossene, noch nicht ausgeführte Vorschauen sind zulässig.',409)
            cfg=json.loads(j['config']); sorter.validate_config(ROOT,cfg)
            if body.get('action')!=cfg['action']: fail('Dateioperation stimmt nicht mit Vorschau überein.')
            n=c.execute("SELECT COUNT(*) FROM entries WHERE job_id=? AND status='planned'",(jid,)).fetchone()[0]
            if not n: fail('Keine ausführbaren Einträge.')
            c.execute("UPDATE jobs SET status='running',executor=? WHERE id=?",(u['username'],jid)); audit(c,u['username'],'Sortierung freigegeben',f'Job {jid}; {cfg["action"]}; {n} Dateien')
        WORKER=threading.Thread(target=operation_worker,args=(jid,cfg['action'],u['username']),daemon=True); WORKER.start()
    return {'ok':True}

@app.get('/api/audit')
def audit_log(req:Request):
    auth(req,admin=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 200')]
