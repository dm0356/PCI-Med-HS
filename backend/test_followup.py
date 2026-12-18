"""Offline portal regression tests. No real subscriptions or patient data."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import auth
from portal import TZ, init, notify


class FollowupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = patch.object(auth, 'DB_PATH', Path(tmp.name) / 'fixture.db')
        db_path.start()
        self.addCleanup(db_path.stop)
        self.due = datetime(2027, 1, 2, 10, tzinfo=TZ)

    def test_legacy_install(self):
        with auth._db() as db:
            db.executescript("""
                CREATE TABLE portal_plan(owner INTEGER,patient TEXT,account TEXT UNIQUE,
                    secret TEXT,session TEXT,expiry INTEGER,due TEXT,meds TEXT,notes TEXT,
                    updated TEXT,PRIMARY KEY(owner,patient));
                CREATE TABLE portal_device(endpoint TEXT PRIMARY KEY,account TEXT,
                    subscription TEXT,sent TEXT,retry INTEGER DEFAULT 0);
                INSERT INTO portal_plan(owner,patient,account,secret,meds)
                    VALUES(1,'p','demo','hash','old');
                INSERT INTO portal_device(endpoint,account) VALUES('test','demo');
            """)
        init()
        init()
        with auth._db() as db:
            row = db.execute("SELECT account,meds,hospital,clinic,clinician,completed,details "
                             "FROM portal_plan JOIN portal_device USING(account)").fetchone()
            self.assertEqual(tuple(row), ('demo', 'old', None, None, None, None, 0))

    def test_windows_and_privacy(self):
        row = dict(due='2027-01-02T10:00', completed=None, details=0,
                   hospital='示例医院', clinic='心内科', clinician='钱医生')
        for offset, stage in [(-8,None),(-7,'week'),(-2,'week'),(-1,'tomorrow'),
                              (0,'today'),(1,None),(2,None),(3,'late'),(7,'last'),(8,None)]:
            notice = notify.reminder(self.due + timedelta(days=offset), row)
            if stage:
                self.assertEqual(notice[0], row['due'] + '/' + stage)
                self.assertNotIn('示例医院', notice[1])
                self.assertNotIn('钱医生', notice[1])
            else:
                self.assertIsNone(notice)
        for hour in (7, 20):
            self.assertIsNone(notify.reminder(self.due.replace(hour=hour), row))
        row['details'] = 1
        self.assertIn('示例医院 · 心内科（钱医生）', notify.reminder(self.due - timedelta(days=1), row)[1])
        row['completed'] = 'confirmed'
        self.assertIsNone(notify.reminder(self.due, row))

    @patch.dict(os.environ, PCI_PUSH_EMAIL='test@example.invalid')
    def test_encrypted_push_once(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        init()
        point = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint)
        endpoint = 'https://push.example.invalid/mock'
        sub = dict(endpoint=endpoint, keys=dict(p256dh=notify.encode(point),
                                                auth=notify.encode(os.urandom(16))))
        with auth._db() as db:
            self.assertTrue(notify.public_key(db))
            db.execute("INSERT INTO portal_plan(owner,patient,account,secret,due,updated) "
                       "VALUES(1,'p','demo','hash','2027-01-02T10:00','v1')")
            db.execute("INSERT INTO portal_device(endpoint,account,subscription) VALUES(?,'demo',?)",
                       (endpoint, json.dumps(sub)))
        with patch('requests.sessions.Session.send', return_value=Mock(status_code=201)) as send:
            notify.tick(self.due)
            notify.tick(self.due)
            send.assert_called_once()
            request = send.call_args.args[0]
            self.assertTrue(request.headers['Authorization'].startswith('vapid '))
            self.assertEqual(request.headers['Content-Encoding'], 'aes128gcm')
            self.assertTrue(request.body)
