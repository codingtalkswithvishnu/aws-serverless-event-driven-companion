"""Lambda integration boundaries; credentials are supplied by execution roles."""
import json
import logging
import os
from .domain import ContractError, strict_json, digest
from .service import process_document
from .store import DynamoStore

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
MAX_DOCUMENT_BYTES = 64000


def parse_pointer(body, allowed_bucket):
    pointer = strict_json(body)
    if not isinstance(pointer, dict) or set(pointer) != {"bucket", "key", "versionId"}:
        raise ContractError("invalid intake envelope")
    if any(not isinstance(v, str) or not v for v in pointer.values()):
        raise ContractError("pointer fields must be nonempty strings")
    if pointer["bucket"] != allowed_bucket or not pointer["key"].startswith("incoming/"):
        raise ContractError("object outside intake boundary")
    if pointer["versionId"] == "null":
        raise ContractError("versioned objects are required")
    return pointer


def process_batch(event, s3, store, allowed_bucket, request_id=None):
    failures = []
    for record in event["Records"]:
        correlation = None
        try:
            pointer = parse_pointer(record["body"], allowed_bucket)
            correlation = digest(pointer)
            response = s3.get_object(Bucket=pointer["bucket"], Key=pointer["key"], VersionId=pointer["versionId"])
            stream = response["Body"]
            try:
                raw = stream.read(MAX_DOCUMENT_BYTES + 1)
            finally:
                stream.close()
            try:
                document = strict_json(raw) if len(raw) <= MAX_DOCUMENT_BYTES else None
            except ContractError:
                document = None
            outcome = process_document(store, pointer, document)
            LOG.info(json.dumps({"stage":"intake", "messageId": record["messageId"], "correlationId":correlation,
                                 "requestId":request_id, "outcome": outcome}))
        except Exception as exc:
            # Do not log documents, untrusted exception strings, or callback tokens.
            LOG.warning(json.dumps({"stage":"intake", "messageId": record["messageId"], "correlationId":correlation,
                                    "requestId":request_id,"errorClass":type(exc).__name__, "outcome": "RETRY"}))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def intake(event, context):
    import boto3
    store = DynamoStore(boto3.client("dynamodb"), os.environ["TABLE_NAME"])
    return process_batch(event, boto3.client("s3"), store, os.environ["INTAKE_BUCKET"],getattr(context,"aws_request_id",None))


def relay_batch(event, events, bus_name):
    from boto3.dynamodb.types import TypeDeserializer
    deserialize = TypeDeserializer()
    for record in event["Records"]:
        if record["eventName"] != "INSERT":
            continue
        image = record["dynamodb"].get("NewImage", {})
        if image.get("entityType", {}).get("S") != "OUTBOX":
            continue
        try:
            item = {key: deserialize.deserialize(value) for key, value in image.items()}
            # Detail includes an integer schemaVersion. DynamoDB decodes it as Decimal.
            detail = json.dumps(item["detail"], default=lambda v: int(v))
            result = events.put_events(Entries=[{"Source": "careflow.intake", "DetailType": item["eventType"],
                                                "Detail": detail, "EventBusName": bus_name}])
            if result.get("FailedEntryCount", 0) or result["Entries"][0].get("ErrorCode"):
                raise RuntimeError("publish rejected")
            LOG.info(json.dumps({"stage":"relay", "eventId":item["detail"]["eventId"],
                                 "correlationId":item["detail"].get("correlationId"),"outcome":"PUBLISHED"}))
        except Exception as exc:
            LOG.warning(json.dumps({"stage":"relay","sequenceNumber":record["dynamodb"]["SequenceNumber"],
                                    "errorClass":type(exc).__name__,"outcome":"RETRY"}))
            return {"batchItemFailures": [{"itemIdentifier": record["dynamodb"]["SequenceNumber"]}]}
    return {"batchItemFailures": []}


def relay(event, context):
    import boto3
    return relay_batch(event, boto3.client("events"), os.environ["BUS_NAME"])
