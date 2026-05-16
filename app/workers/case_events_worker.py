"""
Azure Service Bus worker — listens for transfer.completed events and auto-screens
high-value transfers. Runs as a background asyncio task started from main.py lifespan.

The trigger threshold (€10k) is defined in TransactionScreeningService.
Transfers below this are not auto-screened — merchants are expected to have
completed KYB before using MixPay, so low-value transfers are trusted.

TODO: parametrize the threshold per merchant tier (enterprise clients may have different rules).
"""

import asyncio
import json
import logging
import os
import uuid
from typing import Optional

from azure.servicebus.aio import ServiceBusClient
from azure.servicebus import ServiceBusMessage

from app.services.transaction_screening import TransactionScreeningService
from app.models import SessionLocal  # type: ignore[attr-defined] -- added for worker use

logger = logging.getLogger(__name__)

SERVICE_BUS_CONN_STR = os.getenv("AZURE_SERVICE_BUS_CONNECTION_STRING", "")
TOPIC_NAME = "transfer-events"
SUBSCRIPTION_NAME = "compliance-service"

# Only auto-screen transfers above this EUR amount
AUTO_SCREEN_THRESHOLD_EUR = 10_000.0


async def start_case_events_worker():
    if not SERVICE_BUS_CONN_STR:
        logger.warning("SERVICE_BUS_CONN_STR not set — case events worker disabled")
        return

    logger.info("Starting case events worker, subscription=%s", SUBSCRIPTION_NAME)

    async with ServiceBusClient.from_connection_string(SERVICE_BUS_CONN_STR) as client:
        async with client.get_subscription_receiver(
            topic_name=TOPIC_NAME,
            subscription_name=SUBSCRIPTION_NAME,
            max_wait_time=5,
        ) as receiver:
            async for message in receiver:
                try:
                    await _handle_message(message)
                    await receiver.complete_message(message)
                except Exception as exc:
                    logger.error("Failed to process message: %s", exc)
                    await receiver.abandon_message(message)


async def _handle_message(message: ServiceBusMessage):
    body = json.loads(str(message))
    event_type = body.get("eventType")

    if event_type != "transfer.completed":
        return

    transfer_id = uuid.UUID(body["transferId"])
    client_id = uuid.UUID(body["clientId"])
    amount_eur = float(body.get("amountEur", 0))
    payer_country = body.get("payerCountryCode")
    payer_address = body.get("payerAddress")

    if amount_eur < AUTO_SCREEN_THRESHOLD_EUR:
        logger.debug("transfer below threshold, skipping screening: %s", transfer_id)
        return

    logger.info("auto-screening transfer: %s amount_eur=%s", transfer_id, amount_eur)

    # Run screening in a thread (SQLAlchemy sync sessions)
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        None,
        _run_screening_sync,
        transfer_id,
        client_id,
        amount_eur,
        payer_country,
        payer_address,
    )


def _run_screening_sync(
    transfer_id: uuid.UUID,
    client_id: uuid.UUID,
    amount_eur: float,
    payer_country: Optional[str],
    payer_address: Optional[str],
):
    db = SessionLocal()
    try:
        svc = TransactionScreeningService(db)
        result = svc.screen_transaction(
            transfer_id=transfer_id,
            client_id=client_id,
            amount_eur=amount_eur,
            payer_country_code=payer_country,
            payer_address=payer_address,
        )
        logger.info(
            "screening_complete transfer_id=%s risk=%s flags=%s case=%s",
            transfer_id, result.risk_level, result.flags, result.case_id,
        )
    finally:
        db.close()
