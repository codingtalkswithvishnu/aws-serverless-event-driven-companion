"""Pure domain decisions shared by the local and AWS implementations."""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import re
from decimal import Decimal


class ContractError(ValueError):
    pass


def json_integer(value):
    """Encode the contract's DynamoDB integral values without truncating fractions."""
    if isinstance(value, Decimal) and value.is_finite() and value == value.to_integral_value():
        return int(value)
    raise TypeError("unsupported JSON value")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=json_integer)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def strict_json(text):
    def pairs(items):
        obj = {}
        for key, value in items:
            if key in obj:
                raise ContractError("duplicate JSON property")
            obj[key] = value
        return obj
    try:
        return json.loads(text, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ContractError("nonfinite number")))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ContractError("invalid JSON document") from exc


def validate(document):
    if not isinstance(document, dict):
        raise ContractError("document must be an object")
    required = {"tenantId", "referralId", "revision", "patientToken", "service", "receivedAt", "documentText"}
    if set(document) != required:
        raise ContractError("document fields do not match version 1")
    for name in ("tenantId", "referralId", "patientToken"):
        if not isinstance(document[name], str) or not re.fullmatch(r"[A-Z][A-Z0-9]{1,31}", document[name]):
            raise ContractError("invalid " + name)
    if type(document["revision"]) is not int or document["revision"] < 1:
        raise ContractError("revision must be a positive integer")
    if document["service"] not in ("physiotherapy", "cardiology", "dermatology"):
        raise ContractError("unsupported service")
    received = document["receivedAt"]
    try:
        parsed = datetime.fromisoformat(received.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
    except (AttributeError, TypeError, ValueError) as exc:
        raise ContractError("receivedAt must contain an ISO timestamp with timezone") from exc
    text = document["documentText"]
    if not isinstance(text, str) or not 1 <= len(text) <= 8000:
        raise ContractError("documentText must contain 1 to 8000 characters")
    return dict(document)


def state_key(document):
    return f"REF#{document['tenantId']}#{document['referralId']}"


@dataclass(frozen=True)
class Decision:
    outcome: str
    state: dict | None
    event_type: str | None
    reason: str | None = None


def decide(document, current):
    """Compare source revisions; arrival order never chooses a business winner."""
    try:
        valid = validate(document)
    except ContractError as exc:
        return Decision("REJECTED", None, "ReferralRejected", str(exc))
    # Ingress time is delivery metadata, not a change to the source's business content.
    payload_hash = digest({key: value for key, value in valid.items() if key != "receivedAt"})
    if current:
        if valid["revision"] < int(current["revision"]):
            return Decision("STALE", None, None)
        if valid["revision"] == int(current["revision"]):
            if current["payloadHash"] == payload_hash:
                return Decision("DUPLICATE", None, None)
            return Decision("CONFLICT", None, "ReferralConflict", "same revision has different content")
    state = {"pk": state_key(valid), "entityType": "REFERRAL",
             "tenantId": valid["tenantId"], "referralId": valid["referralId"],
             "revision": valid["revision"], "service": valid["service"],
             "payloadHash": payload_hash, "status": "READY_FOR_REVIEW"}
    return Decision("UPDATED" if current else "ACCEPTED", state,
                    "ReferralUpdated" if current else "ReferralAccepted")


def make_outbox(arrival_id, decision, document, pointer):
    if not decision.event_type:
        return None
    detail = {"schemaVersion": 1, "eventId": digest([arrival_id, decision.event_type]),
              "correlationId": arrival_id, "outcome": decision.outcome,
              "object": dict(pointer)}
    if decision.state:
        for name in ("tenantId", "referralId", "revision", "service"):
            detail[name] = decision.state[name]
    if decision.reason:
        detail["reason"] = decision.reason
    return {"pk": "OUTBOX#" + detail["eventId"], "entityType": "OUTBOX",
            "eventType": decision.event_type, "detail": detail}
