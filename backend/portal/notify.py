import base64, json, logging, os, time
from datetime import datetime, timedelta
from auth import _db

def config():
    from pathlib import Path
    f=Path(__file__).with_name("contact.local")
    contact=(os.getenv('PCI_PUSH_EMAIL') or (f.read_text('utf8') if f.exists() else '')).strip()
    if '@' not in contact:
        return None
    try:
        from pywebpush import webpush
        return webpush,'mailto:'+contact
    except ImportError:
        return None

def encode(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')

def public_key(db):
    if not config():
        return None
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    db.execute("INSERT OR IGNORE INTO portal_settings VALUES('vapid',?)",
               (encode(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32,'big')),))
    raw=db.execute("SELECT value FROM portal_settings WHERE key='vapid'").fetchone()[0]
    private=ec.derive_private_key(int.from_bytes(base64.urlsafe_b64decode(raw+'='),'big'),ec.SECP256R1())
    return encode(private.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint))

def reminder(now, row):
    due=datetime.fromisoformat(row['due']).replace(tzinfo=now.tzinfo)
    days=(due.date()-now.date()).days
    if row['completed'] or not -7<=days<=7 or not 8<=now.hour<20:
        return None
    place='门诊'
    if row['details'] and row['hospital'] and row['clinician']:
        place=f"{row['hospital']} · {row['clinic']}（{row['clinician']}）"
    if days>1:
        stage='week'
        text=f"建议您一周内到{place}复诊。请核对门诊排班和挂号情况。"
    elif days==1:
        stage='tomorrow'
        text=f"明天请到{place}复诊，带好检查报告和用药清单。"
    elif days==0:
        stage='today'
        text=f"今天请到{place}复诊。" if now<due else "今天是计划复诊日。如已就诊，请点击确认。"
    elif days in (-1,-2):
        return None
    elif days>-7:
        stage='late'
        text=f"尚未收到复诊确认。如未就诊，请尽快联系{place}安排复诊。"
    else:
        stage='last'
        text="计划复诊日已过一周。如未就诊，请今天联系门诊重新安排。"
    if days>=0 and now<due:
        text=f"{due:%m月%d日 %H:%M}（北京时间）"+text
    return row['due']+'/'+stage, text


def tick(now):
    settings=config()
    if not settings:
        return
    push,contact=settings
    with _db() as db:
        key=db.execute("SELECT value FROM portal_settings WHERE key='vapid'").fetchone()
        if not key:
            return
        start=(now.date()-timedelta(days=7)).isoformat()
        end=(now.date()+timedelta(days=8)).isoformat()
        rows=db.execute("""SELECT d.*,p.due,p.hospital,p.clinic,p.clinician,p.completed,p.updated
            FROM portal_device d JOIN portal_plan p USING(account)
            WHERE retry<=? AND completed IS NULL AND due>=? AND due<?""",(time.time(),start,end)).fetchall()
    for r in rows:
        notice=reminder(now,r)
        if notice is None:
            continue
        marker,text=notice
        if r['sent']==marker:
            continue
        with _db() as db:
            if not db.execute("""UPDATE portal_device SET retry=? WHERE endpoint=? AND account=? AND retry<=?
                AND sent IS NOT ? AND EXISTS (SELECT 1 FROM portal_plan WHERE account=? AND due=? AND updated=? AND completed IS NULL)""",
                (time.time()+300,r['endpoint'],r['account'],time.time(),marker,r['account'],r['due'],r['updated'])).rowcount:
                continue
        try:
            push(subscription_info=json.loads(r['subscription']),data=text,vapid_private_key=key[0],
                 vapid_claims={'sub':contact},ttl=min(1800,int((now.replace(hour=20,minute=0,second=0)-now).total_seconds())),timeout=10)
        except Exception as e:
            code=getattr(getattr(e,'response',None),'status_code',None)
            logging.warning('Portal push failed: %s',code or type(e).__name__)
            if code in (404,410):
                with _db() as db:
                    db.execute('DELETE FROM portal_device WHERE subscription=?',(r['subscription'],))
        else:
            with _db() as db:
                db.execute('UPDATE portal_device SET sent=?,retry=0 WHERE subscription=?',(marker,r['subscription']))
