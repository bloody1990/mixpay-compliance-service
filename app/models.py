import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Column, String, DateTime, Enum, Text, Float,
    ForeignKey, JSON, Index
)
from sqlalchemy.dialects.mssql import UNIQUEIDENTIFIER
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class CaseType(str, PyEnum):
    KYB = "kyb"
    KYC = "kyc"
    AML = "aml"
    ENHANCED_DD = "enhanced_dd"


class CaseStatus(str, PyEnum):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    CLOSED = "closed"


class RiskLevel(str, PyEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ComplianceCase(Base):
    __tablename__ = "compliance_cases"

    id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    client_id = Column(UNIQUEIDENTIFIER, nullable=False)
    case_type = Column(Enum(CaseType), nullable=False)
    status = Column(Enum(CaseStatus), nullable=False, default=CaseStatus.PENDING)

    # 0.0–100.0, higher = riskier. NULL until a risk assessment is run.
    risk_score = Column(Float, nullable=True)
    risk_level = Column(Enum(RiskLevel), nullable=True)

    notes = Column(Text, nullable=True)

    # ID of the compliance team member who last touched this case
    reviewer_id = Column(String(128), nullable=True)

    # External reference, e.g., Sumsub applicant ID (when integrated)
    external_ref = Column(String(256), nullable=True)

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    screenings = relationship("TransactionScreeningResult", back_populates="case_ref", uselist=True)

    __table_args__ = (
        Index("ix_compliance_cases_client_id", "client_id"),
        Index("ix_compliance_cases_status", "status"),
    )


class TransactionScreeningResult(Base):
    __tablename__ = "transaction_screening_results"

    id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    transfer_id = Column(UNIQUEIDENTIFIER, nullable=False)
    client_id = Column(UNIQUEIDENTIFIER, nullable=False)

    risk_level = Column(Enum(RiskLevel), nullable=False)

    # JSON list of flag strings, e.g., ["high_value", "sanctioned_country"]
    flags = Column(JSON, nullable=False, default=list)

    # Reference to a compliance case if one was auto-created from this screening
    case_id = Column(UNIQUEIDENTIFIER, ForeignKey("compliance_cases.id"), nullable=True)
    case_ref = relationship("ComplianceCase", back_populates="screenings")

    screened_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_transaction_screening_transfer_id", "transfer_id"),
        Index("ix_transaction_screening_client_id", "client_id"),
    )
