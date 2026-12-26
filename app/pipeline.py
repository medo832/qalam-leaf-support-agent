import logging
from email.utils import parseaddr

import psycopg

from app import db
from app.decide import decide
from app.gmail import (
    ESCALATED_LABEL,
    PROCESSED_LABEL,
    Gmail,
    format_thread,
    get_body,
    get_headers,
    has_attachments,
    is_answered,
)
from app.guards import skip_reason

logger = logging.getLogger("pipeline")
MAX_ATTEMPTS = 3


def handle_message(gmail: Gmail, message_id: str) -> None:
    event = db.start_event(message_id)
    if event is None:
        if db.in_progress(message_id):
            return  # Another run has it, or died with it: leave it in the inbox to pick up later.
        gmail.add_label(message_id, PROCESSED_LABEL)
        return
    try:
        status, result = process(gmail, message_id)
        gmail.add_label(message_id, PROCESSED_LABEL)
        db.finish_event(event["id"], status, result)
        logger.info("%s %s %s", message_id, status, result)
    except Exception as error:
        db.fail_event(event["id"], str(error))
        if event["attempts"] >= MAX_ATTEMPTS:
            gmail.add_label(message_id, ESCALATED_LABEL)
            gmail.add_label(message_id, PROCESSED_LABEL)
        raise


def process(gmail: Gmail, message_id: str) -> tuple[str, dict]:
    message = gmail.get_message(message_id)
    headers = get_headers(message)
    reason = skip_reason(message, headers, gmail.address)
    if reason:
        return "skipped", {"reason": reason}

    thread = gmail.get_thread(message["threadId"])
    if gmail.is_escalated(thread):
        return "skipped", {"reason": "escalated to a human"}
    if is_answered(thread, message_id, gmail.address):
        return "skipped", {"reason": "already answered"}

    sender = parseaddr(headers.get("from", ""))[1]
    ticket_id = db.upsert_ticket(message["threadId"], sender, headers.get("subject", ""))
    db.save_message(ticket_id, message_id, "in", sender, get_body(message))

    decision = decide(format_thread(thread, gmail.address), has_attachments(message))

    # Label first: if sending fails afterwards, a human still sees the email.
    if decision.action == "escalate":
        gmail.add_label(message_id, ESCALATED_LABEL)
    sent = gmail.send_reply(message, decision.reply)
    try:
        db.save_message(ticket_id, sent["id"], "out", gmail.address, decision.reply)
        db.update_ticket(
            ticket_id,
            "answered" if decision.action == "reply" else "escalated",
            decision.section,
            decision.proposed_action,
        )
    except psycopg.Error:
        # The customer already has the reply, so a logging problem must not trigger a retry.
        logger.exception("Reply to %s was sent but not saved", message_id)
    return "processed", decision.model_dump(exclude={"reply"})
