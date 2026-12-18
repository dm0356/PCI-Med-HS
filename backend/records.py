"""Append-only assessment snapshots, scoped to the signed-in doctor."""
import json
import hashlib
from datetime import datetime, timezone
from uuid import uuid4, UUID
from fastapi import APIRouter, HTTPException, Request
from auth import _db

router = APIRouter(prefix="/api/patients")


def init_records():
    with _db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS pci_visits (
            seq INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users(id),
            patient TEXT NOT NULL, token TEXT NOT NULL, fingerprint TEXT NOT NULL,
            created TEXT NOT NULL, name TEXT NOT NULL, sex TEXT NOT NULL,
            age INTEGER NOT NULL, surgery TEXT NOT NULL, risk TEXT NOT NULL,
            snapshot TEXT NOT NULL, UNIQUE(owner, token)
        );
        CREATE INDEX IF NOT EXISTS visit_lookup ON pci_visits(owner, patient, seq);
        """)


def archive(owner, options, payload, result):
    form = options.get("form")
    patient = options.get("patient")
    try:
        token = str(UUID(str(options.get("token"))))
    except ValueError:
        raise HTTPException(422, "无效的归档请求编号")
    if not isinstance(form, dict) or any(form.get(k) != payload.get(k) for k in ("age", "sex", "surgery_date")):
        raise HTTPException(422, "请核对患者基本资料")
    name = str(payload.get("patient_name") or "").strip()
    sex, age, surgery = form.get("sex"), form.get("age"), form.get("surgery_date")
    if (not isinstance(age, (int, float)) or not 18 <= age <= 150 or sex not in ("男", "女")
            or not isinstance(surgery, str) or not surgery or len(name) > 64
            or str(form.get("patient_name") or "").strip() != name):
        raise HTTPException(422, "请核对姓名、性别、年龄和手术日期")
    raw = json.dumps([patient, form, payload], sort_keys=True, ensure_ascii=False).encode()
    if len(raw) > 512000:
        raise HTTPException(413, "单次记录过大")
    digest = hashlib.sha256(raw).hexdigest()
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM pci_visits WHERE owner=? AND token=?", (owner, token)).fetchone()
        if old:
            if old["fingerprint"] != digest:
                raise HTTPException(409, "本次已归档，修改后请从患者中心发起新随访")
            saved = json.loads(old["snapshot"])
            return {"visit_id": token, "patient": old["patient"], "created": old["created"], "report": saved["report"]}
        if patient is not None:
            if not isinstance(patient, str):
                raise HTTPException(422, "档案编号无效")
            prev = db.execute("SELECT name,sex FROM pci_visits WHERE owner=? AND patient=? ORDER BY seq DESC LIMIT 1",
                              (owner, patient)).fetchone()
            if not prev:
                raise HTTPException(404, "未找到档案")
            if (name, sex) != tuple(prev):
                raise HTTPException(409, "姓名或性别与原档案不符，请核对患者")
        else:
            patient = uuid4().hex
        created = datetime.now(timezone.utc).isoformat()
        report = result["report"]
        snapshot = dict(visit_id=token, form=form, report=report, medications=payload.get("report_context", {}).get("medications", []))
        db.execute("""INSERT INTO pci_visits
            (owner,patient,token,fingerprint,created,name,sex,age,surgery,risk,snapshot)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (owner, patient, token, digest, created, name, sex, age, surgery,
             report["summary"]["risk_label"], json.dumps(snapshot, ensure_ascii=False)))
    return {"visit_id": token, "patient": patient, "created": created, "report": report}


@router.get("")
def patients(request: Request):
    with _db() as db:
        rows = db.execute("""SELECT patient, name, sex, age, surgery, risk, created, total,
            COALESCE(NULLIF(json_extract(snapshot, '$.form.diagnosis'), ''),
                     json_extract(snapshot, '$.report.summary.diagnosis')) AS diagnosis,
            json_extract(snapshot, '$.report.summary.risk_level') AS risk_level
            FROM pci_visits JOIN (SELECT MAX(seq) AS latest, COUNT(*) AS total FROM pci_visits
            WHERE owner=? GROUP BY patient) ON seq=latest ORDER BY seq DESC""", (request.state.user["id"],))
        return [dict(row) for row in rows]


@router.get("/{patient}")
def history(patient: str, request: Request):
    with _db() as db:
        rows = db.execute("""SELECT created, snapshot FROM pci_visits
            WHERE owner=? AND patient=? ORDER BY seq DESC""", (request.state.user["id"], patient))
        visits = [dict(created=row["created"], **json.loads(row["snapshot"])) for row in rows]
    if not visits:
        raise HTTPException(404, "未找到档案")
    return visits
