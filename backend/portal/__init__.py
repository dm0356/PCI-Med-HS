"""Patient portal, registered before the SPA's catch-all mount."""
import asyncio, base64, hashlib, json, logging, os, re, secrets, time
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from auth import _db, get_session_user
from . import notify

HERE = Path(__file__).parent
TZ = timezone(timedelta(hours=8))
COOKIE = 'pci_patient_v1'

def init():
    with _db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS portal_plan(
          owner INTEGER, patient TEXT, account TEXT UNIQUE NOT NULL, secret TEXT NOT NULL,
          session TEXT UNIQUE, expiry INTEGER, due TEXT, meds TEXT, notes TEXT, updated TEXT,
          PRIMARY KEY(owner,patient));
        CREATE TABLE IF NOT EXISTS portal_device(
          endpoint TEXT PRIMARY KEY, account TEXT, subscription TEXT, sent TEXT, retry INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS portal_settings(key TEXT PRIMARY KEY,value TEXT);
        """)

        # Upgrade existing installations without touching prior plans.
        db.execute("BEGIN IMMEDIATE")
        for table, fields in {
            "portal_plan": {"hospital":"TEXT", "clinic":"TEXT", "clinician":"TEXT", "completed":"TEXT"},
            "portal_device": {"details":"INTEGER DEFAULT 0"}
        }.items():
            existing={row[1] for row in db.execute(f"PRAGMA table_info({table})")}
            for column, kind in fields.items():
                if column not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

@asynccontextmanager
async def lifespan(app):
    init()
    stop = asyncio.Event()
    async def run():
        while not stop.is_set():
            try:
                await asyncio.to_thread(notify.tick, datetime.now(TZ))
            except Exception as exc:
                logging.warning("Portal reminder: %s", type(exc).__name__)
            try:
                await asyncio.wait_for(stop.wait(),60)
            except asyncio.TimeoutError:
                pass
    task = asyncio.create_task(run())
    try:
        yield
    finally:
        stop.set()
        await task

router=APIRouter(prefix='/portal',lifespan=lifespan)
def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def fail(msg,status=400):
    raise HTTPException(status,msg)

def check(request):
    if request.headers.get('x-portal')!='1':
        fail('请重新打开页面',403)

def doctor(request,patient,db):
    user=get_session_user(request.cookies.get('pci_session'))
    if not user:
        fail('请先登录医生工作台',401)
    row=db.execute('SELECT name,sex,age FROM pci_visits WHERE owner=? AND patient=? ORDER BY seq DESC LIMIT 1',
                   (user['id'],patient)).fetchone()
    if not row:
        fail('当前账号没有该档案',404)
    return user,dict(row)

def mine(request,db):
    token=request.cookies.get(COOKIE,'')
    row=db.execute('''SELECT p.*,coalesce(nullif(u.display_name,''),u.username) AS doctor
        FROM portal_plan p JOIN users u ON u.id=p.owner
        WHERE session=? AND expiry>?''',(digest(token),time.time())).fetchone()
    if not row:
        fail('请使用医生发给您的登录信息',401)
    return row

@router.get('/')
@router.get('/manage')
def page():
    return FileResponse(HERE/'portal.html',headers={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'})

@router.get('/sw.js')
def worker():
    return FileResponse(HERE/'sw.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

@router.get('/plan/{patient}')
def plan(patient:str,request:Request):
    with _db() as db:
        u,info=doctor(request,patient,db)
        p=db.execute('SELECT account,due,meds,notes,updated,hospital,clinic,clinician,completed FROM portal_plan WHERE owner=? AND patient=?',
                     (u['id'],patient)).fetchone()
        return JSONResponse(dict(info=info,plan=dict(p) if p else {}),headers={'Cache-Control':'no-store'})

@router.post('/plan/{patient}')
def publish(patient:str,request:Request,data:dict):
    check(request)
    action=data.get('action')
    with _db() as db:
        u,_=doctor(request,patient,db)
        key=(u['id'],patient)
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT * FROM portal_plan WHERE owner=? AND patient=?',key).fetchone()
        if data.get('version')!=(old['updated'] if old else None):
            fail('计划已被修改，请刷新后重新核对',409)
        updated=datetime.now(TZ).isoformat()
        password=None
        if action=='publish':
            due=data.get('due','')
            try:
                dt=datetime.strptime(due,'%Y-%m-%dT%H:%M').replace(tzinfo=TZ)
                if dt<=datetime.now(TZ) or dt.strftime('%Y-%m-%dT%H:%M')!=due:
                    raise ValueError
            except (ValueError,TypeError):
                fail('请填写未来的复诊时间（北京时间）')
            location=[]
            for field in ('hospital','clinic','clinician'):
                value=data.get(field,'')
                if not isinstance(value,str) or len(value)>60 or not value.strip() or not value.isprintable():
                    fail('请填写医院、门诊地点和接诊医生，每项不超过 60 个字')
                location.append(value.strip())
            meds,notes=data.get('meds'),data.get('notes')
            if not all(isinstance(x,str) and len(x)<=2500 for x in [meds,notes]) or not meds.strip():
                fail('请完整填写并核对用药信息')
            if not old:
                account=secrets.token_hex(5)
                password=secrets.token_urlsafe(15)
                db.execute('INSERT INTO portal_plan(owner,patient,account,secret) VALUES(?,?,?,?)',(*key,account,digest(password)))
            else:
                account=old['account']
            if old and old['due']!=due:
                db.execute('UPDATE portal_device SET sent=NULL,retry=0 WHERE account=?',(account,))
            db.execute('''UPDATE portal_plan SET hospital=?,clinic=?,clinician=?,
                       completed=CASE WHEN due=? THEN completed ELSE NULL END,
                       due=?,meds=?,notes=?,updated=? WHERE owner=? AND patient=?''',
                       (*location,due,due,meds.strip(),notes.strip(),updated,*key))
        elif old and action in ('reset','revoke'):
            account=old['account']
            db.execute('DELETE FROM portal_device WHERE account=?',(account,))
            if action=='revoke':
                db.execute('DELETE FROM portal_plan WHERE owner=? AND patient=?',key)
                return {'revoked':True}
            password=secrets.token_urlsafe(15)
            db.execute('UPDATE portal_plan SET secret=?,session=NULL,updated=? WHERE owner=? AND patient=?',
                       (digest(password),updated,*key))
        else:
            fail('请先发布计划')
    return JSONResponse(dict(account=account,password=password,updated=updated),headers={'Cache-Control':'no-store'})

@router.post('/login')
def login(request:Request,data:dict):
    check(request)
    token=secrets.token_urlsafe(32)
    with _db() as db:
        cur=db.execute('UPDATE portal_plan SET session=?,expiry=? WHERE account=? AND secret=?',
                (digest(token),int(time.time())+86400,str(data.get('account','')).strip().lower(),
                 digest(str(data.get('password','')).strip())))
        if not cur.rowcount:
            fail('账号或登录码有误，请联系管理医生核对',401)
    res=JSONResponse({'ok':True})
    res.set_cookie(COOKIE,token,max_age=86400,path='/portal',httponly=True,samesite='strict',
                   secure=request.url.scheme=='https' or request.headers.get('x-forwarded-proto')=='https')
    return res

@router.post('/logout')
def logout(request:Request):
    check(request)
    with _db() as db:
        db.execute('UPDATE portal_plan SET session=NULL WHERE session=?',(digest(request.cookies.get(COOKIE,'')),))
    res=JSONResponse({'ok':True})
    res.delete_cookie(COOKIE,path='/portal')
    return res

@router.get('/me')
def me(request:Request):
    with _db() as db:
        p=mine(request,db)
        body={k:p[k] for k in ('doctor','due','meds','notes','updated','hospital','clinic','clinician','completed')}
        body['push']=notify.public_key(db)
        body['now']=datetime.now(TZ).isoformat()
    return JSONResponse(body,headers={'Cache-Control':'no-store'})

@router.post('/attendance')
def attendance(request:Request,data:dict):
    check(request)
    with _db() as db:
        db.execute('BEGIN IMMEDIATE')
        p=mine(request,db)
        if data.get('updated')!=p['updated'] or type(data.get('done')) is not bool:
            fail('复诊安排已有变动，请刷新页面',409)
        now=datetime.now(TZ)
        if (datetime.fromisoformat(p['due']).date()-now.date()).days>7:
            fail('复诊前一周起可确认')
        db.execute('UPDATE portal_plan SET completed=? WHERE account=?',
                   (now.isoformat() if data['done'] else None,p['account']))
    return {'ok':True}


@router.post('/device')
def device(request:Request,data:dict):
    check(request)
    with _db() as db:
        p=mine(request,db)
        ep=data.get('endpoint')
        if not isinstance(ep,str) or len(ep)>2500 or not re.fullmatch(
            r'https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|web\.push\.apple\.com|(?:[a-z0-9-]+\.)*notify\.windows\.com)/[A-Za-z0-9_:.~%/?=&+-]+',ep):
            fail('暂不支持此浏览器推送服务，请添加日历提醒')
        if data.get('remove'):
            db.execute('DELETE FROM portal_device WHERE endpoint=? AND account=?',(ep,p['account']))
        elif data.get('status'):
            return {'enabled':bool(db.execute('SELECT 1 FROM portal_device WHERE endpoint=? AND account=?',(ep,p['account'])).fetchone())}
        else:
            keys=data.get('keys')
            if not isinstance(keys,dict) or not all(re.fullmatch('[A-Za-z0-9_-]{16,160}={0,2}',str(keys.get(k,''))) for k in ['auth','p256dh']):
                fail('订阅信息无效')
            if not notify.public_key(db):
                fail('服务端尚未配置推送')
            sub=json.dumps(dict(endpoint=ep,keys={k:keys[k] for k in ('auth','p256dh')}))
            db.execute('INSERT OR REPLACE INTO portal_device(endpoint,account,subscription,details) VALUES(?,?,?,?)',(ep,p['account'],sub,int(data.get('details') is True)))
    return {'ok':True}
