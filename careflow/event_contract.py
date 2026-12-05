"""Versioned business contract, independently of AWS-generated transport metadata."""
from pathlib import Path
import json
from functools import lru_cache
from jsonschema import Draft202012Validator
from .domain import ContractError


@lru_cache(maxsize=1)
def validator():
    schema = json.loads((Path(__file__).parent / "contracts/domain-event-v1.json").read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_event(event):
    if not validator().is_valid(event):
        # Keep untrusted payload values out of errors and ordinary logs.
        raise ContractError("event does not satisfy the supported version 1 contract")
    return event


def publication_event(item):
    return validate_event({"source": "careflow.intake", "detail-type": item["eventType"], "detail": item["detail"]})
