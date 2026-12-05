"""Independent introductory workers; inspection is not durable business acceptance."""
import json
import logging
import os

from .domain import ContractError, strict_json, validate
from .handlers import MAX_DOCUMENT_BYTES, parse_pointer

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)


def inspect_batch(event, *, s3=None, bucket=None):
    failures, results = [], []
    for record in event["Records"]:
        try:
            if bucket is None:
                marker = strict_json(record["body"])
                if marker != {"kind": "SyntheticCheckpoint", "id": "C1"}:
                    raise ContractError("unsupported checkpoint marker")
                outcome = "INSPECTED"
            else:
                pointer = parse_pointer(record["body"], bucket)
                stream = s3.get_object(Bucket=bucket, Key=pointer["key"], VersionId=pointer["versionId"])["Body"]
                try:
                    raw = stream.read(MAX_DOCUMENT_BYTES + 1)
                finally:
                    stream.close()
                if len(raw) > MAX_DOCUMENT_BYTES:
                    raise ContractError("checkpoint document too large")
                validate(strict_json(raw))
                outcome = "VALIDATED"
            results.append(outcome)
            LOG.info(json.dumps({"stage": "checkpoint", "messageId": record["messageId"], "outcome": outcome}))
        except Exception as exc:
            LOG.warning(json.dumps({"stage": "checkpoint", "messageId": record["messageId"], "errorClass": type(exc).__name__}))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}, results


def queue(event, context):
    return inspect_batch(event)[0]


def storage(event, context):
    import boto3
    return inspect_batch(event, s3=boto3.client("s3"), bucket=os.environ["INTAKE_BUCKET"])[0]
