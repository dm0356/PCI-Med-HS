import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import auth
from api import app
from records import init_records
from test_api import base_payload


def assessment(patient=None, ldl=2.4):
    payload=base_payload()
    payload["patient_name"]="演示病例"
    form=dict(age=62, sex="男", patient_name="演示病例", surgery_date=payload["surgery_date"],
              current_ldl=ldl, diagnosis="不稳定型心绞痛", vessels="单支", vessel_lad=True,
              iv_lad=dict(des=2,brs=0,dcb=0))
    payload["current_ldl"]=ldl
    payload["_archive"]=dict(patient=patient, token=uuid.uuid4().hex, form=form)
    return payload


class RecordsTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db=patch.object(auth,"DB_PATH",Path(temp.name)/"test.db")
        db.start()
        self.addCleanup(db.stop)
        auth.init_db()
        init_records()
        self.a,self.b=TestClient(app),TestClient(app)
        for user,client in [("alpha",self.a),("bravo",self.b)]:
            self.assertEqual(client.post("/api/auth/register",json=dict(username=user,password="test001")).status_code,200)

    def test_opt_in(self):
        self.assertEqual(self.a.get("/api/patients", headers={"X-PCI-User":"999"}).status_code,401)
        self.assertEqual(TestClient(app).get("/api/patients").status_code,401)
        self.a.post("/api/analyze",json=base_payload()).raise_for_status()
        self.assertEqual(self.a.get("/api/patients").json(),[])

    def test_private(self):
        pid=self.a.post("/api/analyze",json=assessment()).json()["archive"]["patient"]
        self.assertEqual(self.b.get("/api/patients").json(),[])
        self.assertEqual(self.b.get("/api/patients/"+pid).status_code,404)
        self.assertEqual(self.b.post("/api/analyze",json=assessment(pid)).status_code,404)
        bad=assessment(pid)
        bad["patient_name"]=bad["_archive"]["form"]["patient_name"]="其他人"
        self.assertEqual(self.a.post("/api/analyze",json=bad).status_code,409)

    def test_timeline(self):
        data=assessment()
        first=self.a.post("/api/analyze",json=data).json()
        pid=first["archive"]["patient"]
        self.assertEqual(self.a.post("/api/analyze",json=data).json()["archive"],first["archive"])
        data["age"]=data["_archive"]["form"]["age"]=63
        self.assertEqual(self.a.post("/api/analyze",json=data).status_code,409)
        self.a.post("/api/analyze",json=assessment(pid,1.7)).raise_for_status()
        patient = self.a.get("/api/patients").json()[0]
        self.assertEqual(patient["total"],2)
        self.assertEqual(patient["diagnosis"], "不稳定型心绞痛")
        self.assertNotIn("snapshot", patient)
        resp=self.a.get("/api/patients/"+pid)
        self.assertEqual(resp.headers["cache-control"],"no-store")
        rows=resp.json()
        self.assertEqual(patient["risk_level"], rows[0]["report"]["summary"]["risk_level"])
        self.assertEqual([v["form"]["current_ldl"] for v in rows],[1.7,2.4])
        self.assertEqual(rows[1]["report"],first["report"])
