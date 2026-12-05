"""Optional synthetic administrative task consumer; no external communication."""
import json
import logging
import os
import re
from .domain import ContractError, digest, strict_json
from .store import ConcurrentWrite, DynamoStore

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)


def detail_of(event):
    from .event_contract import validate_event
    validate_event(event)
    if not isinstance(event, dict) or event.get("source") != "careflow.intake" or event.get("detail-type") not in {"ReferralAccepted", "ReferralUpdated"}:
        raise ContractError("unsupported task event")
    detail = event.get("detail")
    if not isinstance(detail, dict) or type(detail.get("schemaVersion")) is not int or detail["schemaVersion"] != 1:
        raise ContractError("unsupported task schema")
    for name in ["tenantId", "referralId"]:
        if not isinstance(detail.get(name), str) or not re.fullmatch(r"[A-Z][A-Z0-9]{1,31}", detail[name]):
            raise ContractError("invalid task identifier")
    if not isinstance(detail.get("eventId"), str) or not re.fullmatch(r"[a-f0-9]{64}", detail["eventId"]):
        raise ContractError("invalid task event identity")
    if type(detail.get("revision")) is not int or detail["revision"] < 1 or detail.get("service") not in {"physiotherapy", "cardiology", "dermatology"}:
        raise ContractError("invalid task state")
    return detail


def consume(store, event):
    detail = detail_of(event)
    inbox_key = f"INBOX#{detail['tenantId']}#{detail['eventId']}"
    task_key = f"TASK#{detail['tenantId']}#{detail['referralId']}"
    for _ in range(4):
        if store.get(inbox_key):
            return "REDELIVERY"
        previous = store.get(task_key)
        state = {"pk": task_key, "entityType": "TASK", "tenantId": detail["tenantId"], "referralId": detail["referralId"],
                 "revision": detail["revision"], "service": detail["service"], "status": "READY_FOR_REVIEW"}
        state["payloadHash"] = digest(state)
        outcome = "CREATED" if previous is None else "UPDATED"
        if previous and previous["status"] in {"CLOSED", "CANCELLED", "EXPIRED"}:
            outcome, state = "SUPPRESSED", None
        elif previous and int(previous["revision"]) >= detail["revision"]:
            if int(previous["revision"]) == detail["revision"] and previous["payloadHash"] != state["payloadHash"]:
                raise ContractError("task revision conflicts with accepted state")
            outcome, state = "UNCHANGED", None
        inbox = {"pk": inbox_key, "entityType": "INBOX", "eventId": detail["eventId"], "outcome": outcome}
        try:
            store.commit(inbox, None, state, previous)
            return outcome
        except ConcurrentWrite:
            continue
    raise ConcurrentWrite("task state did not settle")


def process_batch(event, store):
    failures = []
    for record in event["Records"]:
        try:
            outcome = consume(store, strict_json(record["body"]))
            LOG.info(json.dumps({"stage": "task", "messageId": record["messageId"], "outcome": outcome}))
        except Exception as exc:
            LOG.warning(json.dumps({"stage": "task", "messageId": record["messageId"], "outcome": "RETRY", "errorClass": type(exc).__name__}))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def handler(event, context):
    import boto3
    from .budget import BudgetedClient, sdk_config
    client = BudgetedClient(boto3.client("dynamodb", config=sdk_config()), getattr(context, "get_remaining_time_in_millis", None))
    return process_batch(event, DynamoStore(client, os.environ["TABLE_NAME"]))
