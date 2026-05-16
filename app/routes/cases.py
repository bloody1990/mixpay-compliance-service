from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db.models import ComplianceCase, get_db

router = APIRouter()


class OpenCaseRequest(BaseModel):
    client_id: str
    case_type: str
    notes: str | None = None


@router.post("/cases", status_code=201)
def open_case(body: OpenCaseRequest, db: Session = Depends(get_db)):
    row = ComplianceCase(
        client_id=UUID(body.client_id),
        case_type=body.case_type,
        notes=body.notes,
        risk_score=_score(body.case_type),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "status": row.status, "riskScore": row.risk_score}


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)):
    row = db.get(ComplianceCase, UUID(case_id))
    if not row:
        raise HTTPException(404)
    return row


@router.patch("/cases/{case_id}/close")
def close_case(case_id: str, db: Session = Depends(get_db)):
    row = db.get(ComplianceCase, UUID(case_id))
    if not row:
        raise HTTPException(404)
    row.status = "closed"
    db.commit()
    return {"id": case_id, "status": "closed"}


@router.get("/cases")
def list_cases(client_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ComplianceCase)
    if client_id:
        q = q.filter(ComplianceCase.client_id == UUID(client_id))
    return q.order_by(ComplianceCase.opened_at.desc()).limit(100).all()


@router.get("/reports/open-case-counts")
def open_case_counts(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT CaseType, COUNT(*) AS Cnt FROM ComplianceCases WHERE Status = 'open' GROUP BY CaseType
    """)).mappings().all()
    return list(rows)


def _score(case_type: str) -> int:
    return {"sanctions_hit": 95, "large_transfer": 40, "new_merchant": 15}.get(case_type, 25)
