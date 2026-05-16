import uuid
from datetime import datetime
from typing import Optional

import structlog
from sqlalchemy.orm import Session

from app.models import ComplianceCase, CaseType, CaseStatus, RiskLevel

logger = structlog.get_logger(__name__)


class ComplianceCaseService:
    def __init__(self, db: Session):
        self.db = db

    def create_case(
        self,
        client_id: uuid.UUID,
        case_type: CaseType,
        notes: Optional[str] = None,
        external_ref: Optional[str] = None,
    ) -> ComplianceCase:
        case = ComplianceCase(
            id=uuid.uuid4(),
            client_id=client_id,
            case_type=case_type,
            status=CaseStatus.PENDING,
            notes=notes,
            external_ref=external_ref,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        self.db.add(case)
        self.db.commit()
        self.db.refresh(case)

        logger.info("compliance_case_created", case_id=str(case.id), client_id=str(client_id), type=case_type)

        # TODO: when ComplyAdvantage contract is signed, trigger initial AML screening here.
        # For now we rely on the manual review workflow and the rule-based transaction screener.
        # Elena Q2 2026.

        return case

    def get_case(self, case_id: uuid.UUID) -> Optional[ComplianceCase]:
        return self.db.get(ComplianceCase, case_id)

    def update_case_status(
        self,
        case_id: uuid.UUID,
        status: CaseStatus,
        reviewer_id: Optional[str] = None,
        notes: Optional[str] = None,
        risk_score: Optional[float] = None,
        risk_level: Optional[RiskLevel] = None,
    ) -> Optional[ComplianceCase]:
        case = self.db.get(ComplianceCase, case_id)
        if case is None:
            return None

        old_status = case.status
        case.status = status
        case.updated_at = datetime.utcnow()

        if reviewer_id:
            case.reviewer_id = reviewer_id
        if notes:
            case.notes = (case.notes or "") + f"\n[{datetime.utcnow().isoformat()}] {notes}"
        if risk_score is not None:
            case.risk_score = risk_score
        if risk_level is not None:
            case.risk_level = risk_level

        if status in (CaseStatus.APPROVED, CaseStatus.REJECTED, CaseStatus.CLOSED):
            case.resolved_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(case)

        logger.info(
            "compliance_case_status_updated",
            case_id=str(case_id),
            old_status=old_status,
            new_status=status,
            reviewer_id=reviewer_id,
        )

        return case

    def list_cases(
        self,
        client_id: Optional[uuid.UUID] = None,
        status: Optional[CaseStatus] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ComplianceCase]:
        query = self.db.query(ComplianceCase)
        if client_id:
            query = query.filter(ComplianceCase.client_id == client_id)
        if status:
            query = query.filter(ComplianceCase.status == status)
        return query.order_by(ComplianceCase.created_at.desc()).offset(offset).limit(limit).all()

    def escalate_case(
        self,
        case_id: uuid.UUID,
        reason: str,
        escalated_by: str,
    ) -> Optional[ComplianceCase]:
        """Escalate a case to ESCALATED status with a mandatory reason."""
        case = self.get_case(case_id)
        if case is None:
            return None

        if case.status == CaseStatus.ESCALATED:
            logger.warning("case_already_escalated", case_id=str(case_id))
            return case

        return self.update_case_status(
            case_id=case_id,
            status=CaseStatus.ESCALATED,
            reviewer_id=escalated_by,
            notes=f"Escalated: {reason}",
        )

    def auto_create_aml_case_for_transfer(
        self,
        client_id: uuid.UUID,
        transfer_id: uuid.UUID,
        reason: str,
    ) -> ComplianceCase:
        """Create an AML case automatically from transaction screening."""
        return self.create_case(
            client_id=client_id,
            case_type=CaseType.AML,
            notes=f"Auto-created from transaction screening. Transfer: {transfer_id}. Reason: {reason}",
        )
