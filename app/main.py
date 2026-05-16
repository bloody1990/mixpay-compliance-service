import uuid
from contextlib import asynccontextmanager
from typing import Optional

import structlog
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base, CaseStatus, CaseType, RiskLevel
from app.services.case_service import ComplianceCaseService
from app.services.transaction_screening import TransactionScreeningService

logger = structlog.get_logger(__name__)

import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mssql+pyodbc://sa:MixPay!Dev1@localhost/mixpay_compliance?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
)
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


SERVICE_KEY = os.getenv("SERVICE_KEY", "")


def verify_service_key(x_service_key: Optional[str] = Header(default=None)):
    if SERVICE_KEY and x_service_key != SERVICE_KEY:
        raise HTTPException(status_code=401, detail="Invalid service key")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("mixpay_compliance_service_started")
    yield
    logger.info("mixpay_compliance_service_stopped")


app = FastAPI(title="MixPay Compliance Service", version="1.0.0", lifespan=lifespan)


class CreateCaseRequest(BaseModel):
    client_id: uuid.UUID
    case_type: CaseType
    notes: Optional[str] = None
    external_ref: Optional[str] = None


class UpdateCaseRequest(BaseModel):
    status: Optional[CaseStatus] = None
    reviewer_id: Optional[str] = None
    notes: Optional[str] = None
    risk_score: Optional[float] = None
    risk_level: Optional[RiskLevel] = None


class ScreenTransactionRequest(BaseModel):
    transfer_id: uuid.UUID
    client_id: uuid.UUID
    amount_eur: float
    payer_country_code: Optional[str] = None
    payer_address: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "healthy", "service": "mixpay-compliance-service"}


@app.post("/v1/cases", dependencies=[Depends(verify_service_key)])
def create_case(request: CreateCaseRequest, db: Session = Depends(get_db)):
    svc = ComplianceCaseService(db)
    case = svc.create_case(
        client_id=request.client_id,
        case_type=request.case_type,
        notes=request.notes,
        external_ref=request.external_ref,
    )
    return {"id": str(case.id), "status": case.status, "created_at": case.created_at.isoformat()}


@app.get("/v1/cases", dependencies=[Depends(verify_service_key)])
def list_cases(
    client_id: Optional[uuid.UUID] = Query(default=None),
    status: Optional[CaseStatus] = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0),
    db: Session = Depends(get_db),
):
    svc = ComplianceCaseService(db)
    cases = svc.list_cases(client_id=client_id, status=status, limit=limit, offset=offset)
    return [
        {
            "id": str(c.id),
            "client_id": str(c.client_id),
            "case_type": c.case_type,
            "status": c.status,
            "risk_score": c.risk_score,
            "risk_level": c.risk_level,
            "reviewer_id": c.reviewer_id,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in cases
    ]


@app.get("/v1/cases/{case_id}", dependencies=[Depends(verify_service_key)])
def get_case(case_id: uuid.UUID, db: Session = Depends(get_db)):
    svc = ComplianceCaseService(db)
    case = svc.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return {
        "id": str(case.id),
        "client_id": str(case.client_id),
        "case_type": case.case_type,
        "status": case.status,
        "risk_score": case.risk_score,
        "risk_level": case.risk_level,
        "notes": case.notes,
        "reviewer_id": case.reviewer_id,
        "external_ref": case.external_ref,
        "created_at": case.created_at.isoformat(),
        "updated_at": case.updated_at.isoformat(),
        "resolved_at": case.resolved_at.isoformat() if case.resolved_at else None,
    }


@app.patch("/v1/cases/{case_id}", dependencies=[Depends(verify_service_key)])
def update_case(case_id: uuid.UUID, request: UpdateCaseRequest, db: Session = Depends(get_db)):
    svc = ComplianceCaseService(db)
    case = svc.update_case_status(
        case_id=case_id,
        status=request.status or CaseStatus.IN_REVIEW,
        reviewer_id=request.reviewer_id,
        notes=request.notes,
        risk_score=request.risk_score,
        risk_level=request.risk_level,
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return {"id": str(case.id), "status": case.status, "updated_at": case.updated_at.isoformat()}


@app.post("/v1/checks/transaction", dependencies=[Depends(verify_service_key)])
def screen_transaction(request: ScreenTransactionRequest, db: Session = Depends(get_db)):
    svc = TransactionScreeningService(db)
    result = svc.screen_transaction(
        transfer_id=request.transfer_id,
        client_id=request.client_id,
        amount_eur=request.amount_eur,
        payer_country_code=request.payer_country_code,
        payer_address=request.payer_address,
    )
    return {
        "id": str(result.id),
        "transfer_id": str(result.transfer_id),
        "risk_level": result.risk_level,
        "flags": result.flags,
        "case_id": str(result.case_id) if result.case_id else None,
        "screened_at": result.screened_at.isoformat(),
    }
