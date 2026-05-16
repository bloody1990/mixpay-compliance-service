import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

import structlog
from sqlalchemy.orm import Session

from app.models import TransactionScreeningResult, RiskLevel, ComplianceCase

logger = structlog.get_logger(__name__)

# NOTE: This is not production-grade AML screening.
# These are basic rule-based checks. We need ComplyAdvantage or Chainalysis
# for real transaction monitoring. Contract is pending — Elena Q2 2026.
# Until then, this catches obvious cases but misses sophisticated patterns.
# Do not represent this to Nordledger or any enterprise client as AML compliance.
# — Rauf, reviewed 2025

HIGH_VALUE_THRESHOLD_EUR = 10_000.0

# Hardcoded OFAC/EU sanctions country list — obviously not the real list,
# and not kept up to date. Replace with live OFAC feed when ComplyAdvantage is integrated.
# TODO: automate this. It is embarrassing that this is a hardcoded list. — Rauf
SANCTIONED_COUNTRY_CODES = frozenset([
    "KP",  # North Korea
    "IR",  # Iran
    "SY",  # Syria
    "CU",  # Cuba
    "RU",  # Russia (post-2022 sanctions)
    "BY",  # Belarus
    "VE",  # Venezuela (partial)
    "MM",  # Myanmar
])

VELOCITY_WINDOW_HOURS = 1
VELOCITY_MAX_TRANSFERS = 5


@dataclass
class ScreeningResult:
    risk_level: RiskLevel
    flags: list[str] = field(default_factory=list)
    notes: str = ""
    should_create_case: bool = False


class TransactionScreeningService:
    def __init__(self, db: Session):
        self.db = db

    def screen_transaction(
        self,
        transfer_id: uuid.UUID,
        client_id: uuid.UUID,
        amount_eur: float,
        payer_country_code: Optional[str],
        payer_address: Optional[str] = None,
    ) -> TransactionScreeningResult:
        result = self._run_rules(
            client_id=client_id,
            amount_eur=amount_eur,
            payer_country_code=payer_country_code,
            payer_address=payer_address,
        )

        screening = TransactionScreeningResult(
            id=uuid.uuid4(),
            transfer_id=transfer_id,
            client_id=client_id,
            risk_level=result.risk_level,
            flags=result.flags,
            screened_at=datetime.utcnow(),
        )

        self.db.add(screening)
        self.db.commit()

        logger.info(
            "transaction_screened",
            transfer_id=str(transfer_id),
            risk_level=result.risk_level,
            flags=result.flags,
        )

        if result.should_create_case:
            from app.services.case_service import ComplianceCaseService
            case_svc = ComplianceCaseService(self.db)
            case = case_svc.auto_create_aml_case_for_transfer(
                client_id=client_id,
                transfer_id=transfer_id,
                reason=f"High-risk screening flags: {result.flags}",
            )
            screening.case_id = case.id
            self.db.commit()

        return screening

    def _run_rules(
        self,
        client_id: uuid.UUID,
        amount_eur: float,
        payer_country_code: Optional[str],
        payer_address: Optional[str],
    ) -> ScreeningResult:
        flags: list[str] = []

        # Rule 1: High value threshold
        if amount_eur >= HIGH_VALUE_THRESHOLD_EUR:
            flags.append("high_value")
            logger.debug("high_value_flag", amount_eur=amount_eur)

        # Rule 2: Sanctioned country
        if payer_country_code and payer_country_code.upper() in SANCTIONED_COUNTRY_CODES:
            flags.append("sanctioned_country")
            logger.warning(
                "sanctioned_country_flag",
                country=payer_country_code,
                client_id=str(client_id),
            )

        # Rule 3: Velocity check — too many transfers in the last hour
        recent_count = self._count_recent_transfers(client_id, hours=VELOCITY_WINDOW_HOURS)
        if recent_count >= VELOCITY_MAX_TRANSFERS:
            flags.append("high_velocity")

        # Rule 4: Known high-risk address patterns (very basic)
        # This is placeholder logic. Real address screening requires Chainalysis/Elliptic.
        if payer_address and self._is_known_risky_address_pattern(payer_address):
            flags.append("risky_address_pattern")

        # Determine risk level
        if "sanctioned_country" in flags or "risky_address_pattern" in flags:
            return ScreeningResult(
                risk_level=RiskLevel.CRITICAL,
                flags=flags,
                should_create_case=True,
            )
        elif len(flags) >= 2:
            return ScreeningResult(
                risk_level=RiskLevel.HIGH,
                flags=flags,
                should_create_case=True,
            )
        elif flags:
            return ScreeningResult(
                risk_level=RiskLevel.MEDIUM,
                flags=flags,
                should_create_case=False,
            )
        else:
            return ScreeningResult(risk_level=RiskLevel.LOW)

    def _count_recent_transfers(self, client_id: uuid.UUID, hours: int) -> int:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        return (
            self.db.query(TransactionScreeningResult)
            .filter(
                TransactionScreeningResult.client_id == client_id,
                TransactionScreeningResult.screened_at >= cutoff,
            )
            .count()
        )

    def _is_known_risky_address_pattern(self, address: str) -> bool:
        # Placeholder. Real implementation would query a blockchain analytics provider.
        # These are obviously not real addresses — just a stub so the method does something.
        KNOWN_RISKY_ADDRESSES = set()  # empty until Chainalysis is integrated
        return address.lower() in KNOWN_RISKY_ADDRESSES
