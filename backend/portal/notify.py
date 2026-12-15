import base64, json, logging, os, time
from datetime import datetime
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

def tick(now):
    settings=config()
    if not settings:
        return
    push,contact=settings
    with _db() as db:
        key=db.execute("SELECT value FROM portal_settings WHERE key='vapid'").fetchone()
        if not key:
            return
        rows=db.execute("""SELECT d.*,p.due FROM portal_device d JOIN portal_plan p USING(account)
            WHERE retry<=? AND due>=?""",(time.time(),now.strftime('%Y-%m-%dT%H:%M'))).fetchall()
    for r in rows:
        seconds=(datetime.fromisoformat(r['due']).replace(tzinfo=now.tzinfo)-now).total_seconds()
        if not 0<seconds<=86400:
            continue
        marker=r['due']+('/1h' if seconds<=3600 else '/24h')
        if r['sent']==marker:
            continue
        with _db() as db:
            if not db.execute("""UPDATE portal_device SET retry=? WHERE endpoint=? AND account=? AND retry<=?
                AND sent IS NOT ? AND EXISTS (SELECT 1 FROM portal_plan WHERE account=? AND due=?)""",
                (time.time()+300,r['endpoint'],r['account'],time.time(),marker,r['account'],r['due'])).rowcount:
                continue
        try:
            push(subscription_info=json.loads(r['subscription']),data='reminder',vapid_private_key=key[0],
                 vapid_claims={'sub':contact},ttl=min(3600,int(seconds)),timeout=10)
        except Exception as e:
            code=getattr(getattr(e,'response',None),'status_code',None)
            logging.warning('Portal push failed: %s',code or type(e).__name__)
            if code in (404,410):
                with _db() as db:
                    db.execute('DELETE FROM portal_device WHERE subscription=?',(r['subscription'],))
        else:
            with _db() as db:
                db.execute('UPDATE portal_device SET sent=?,retry=0 WHERE subscription=?',(marker,r['subscription']))
