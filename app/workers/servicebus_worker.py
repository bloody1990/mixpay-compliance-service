"""Azure Service Bus: mixpay.transfers + mixpay.clients → compliance cases."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../../../mixpay-messaging/python"))

from mixpay_messaging.bus import start_subscription_worker, TOPIC_TRANSFERS, TOPIC_CLIENTS


def handle_event(envelope: dict) -> None:
    mapping = {
        "transfer.failed": "failed_transfer",
        "transfer.completed": "post_transfer_screen",
        "client.suspended": "client_suspended",
    }
    case_type = mapping.get(envelope.get("eventType", ""))
    if not case_type:
        return
    _ = envelope.get("clientId")


def run_worker() -> None:
    start_subscription_worker(TOPIC_TRANSFERS, "compliance-screening", handle_event)
    start_subscription_worker(TOPIC_CLIENTS, "compliance-lifecycle", handle_event)
