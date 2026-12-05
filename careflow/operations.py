"""Independent asynchronous document-validation jobs, not referral acceptance."""
import json
import os
import re
from .api import response
from .domain import ContractError, canonical, digest, strict_json, validate
from .store import ConcurrentWrite, DynamoStore


def operation_key(tenant, operation_id):
    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,31}", tenant) or not re.fullmatch(r"[a-f0-9]{32}", operation_id):
        raise ContractError("invalid operation scope")
    return f"OP#{tenant}#{operation_id}"


def submit(store, tenant, request_key, document):
    if not isinstance(request_key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{8,64}", request_key):
        raise ContractError("supply an 8 to 64 character idempotency key")
    if not isinstance(document, dict) or document.get("tenantId") != tenant:
        raise ContractError("document tenant must match trusted scope")
    content_hash = digest(document)
    operation_id = digest([tenant, request_key])[:32]
    key = operation_key(tenant, operation_id)
    for _ in range(4):
        previous = store.get(key)
        if previous:
            if previous["payloadHash"] != content_hash:
                raise ConcurrentWrite("idempotency key reused for different content")
            return previous
        operation = {"pk": key, "entityType": "OPERATION", "operationId": operation_id, "tenantId": tenant,
                     "status": "PENDING", "revision": 1, "payloadHash": content_hash, "document": document}
        receipt = {"pk": f"REQUEST#{tenant}#{operation_id}", "entityType": "REQUEST", "payloadHash": content_hash}
        outbox = {"pk": f"JOB_OUTBOX#{tenant}#{operation_id}", "entityType": "JOB_OUTBOX", "operationId": operation_id, "tenantId": tenant}
        try:
            store.commit(receipt, outbox, operation, None)
            return operation
        except ConcurrentWrite:
            continue
    raise ConcurrentWrite("operation submission did not settle")


def read_status(store, tenant, operation_id):
    item = store.get(operation_key(tenant, operation_id))
    if item is None:
        return None
    return {k: item[k] for k in ["operationId", "status", "result", "failureCode", "retired"] if k in item}


def run_job(store, tenant, operation_id, *, processor=validate):
    key = operation_key(tenant, operation_id)
    for _ in range(4):
        previous = store.get(key)
        if previous is None:
            raise ContractError("unknown operation")
        if previous["status"] != "PENDING":
            return previous["status"]
        terminal = dict(previous, revision=previous["revision"] + 1)
        # Only pure validation runs here; this is not a retry wrapper for external effects.
        for attempt in range(2):
            try:
                value = processor(strict_json(canonical(previous["document"])))
                terminal.update(status="SUCCEEDED", result={k: value[k] for k in ["referralId", "revision", "service"]})
                break
            except ContractError:
                terminal.update(status="REJECTED", failureCode="DOCUMENT_CONTRACT")
                break
            except Exception:
                if attempt == 1:
                    terminal.update(status="FAILED", failureCode="VALIDATOR_FAILURE")
        terminal.pop("document", None)
        receipt = {"pk": f"JOB_RESULT#{tenant}#{operation_id}", "entityType": "JOB_RESULT", "status": terminal["status"]}
        try:
            store.commit(receipt, None, terminal, previous)
            return terminal["status"]
        except ConcurrentWrite:
            continue
    raise ConcurrentWrite("operation result did not settle")


def handle(event, store, tenant):
    method = event["requestContext"]["http"]["method"]
    if method == "POST" and event["rawPath"] == "/operations":
        if event.get("isBase64Encoded") or not isinstance(event.get("body"), str) or len(event["body"].encode()) > 64000:
            return response(400, {"code": "UNSUPPORTED_BODY"})
        headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
        try:
            item = submit(store, tenant, headers.get("idempotency-key"), strict_json(event["body"]))
        except ContractError:
            return response(400, {"code": "INVALID_OPERATION_REQUEST"})
        except ConcurrentWrite:
            return response(409, {"code": "REQUEST_CONFLICT"})
        return response(202, {"operationId": item["operationId"], "status": item["status"]}, {"location": "/operations/" + item["operationId"], "retry-after": "5"})
    if method == "GET" and event["rawPath"].startswith("/operations/"):
        try:
            value = read_status(store, tenant, event["rawPath"].split("/")[-1])
        except ContractError:
            return response(400, {"code": "INVALID_OPERATION_ID"})
        return response(200, value) if value else response(404, {"code": "NOT_FOUND"})
    return response(404, {"code": "ROUTE_NOT_FOUND"})


def api_handler(event, context):
    import boto3
    from .budget import BudgetedClient, sdk_config
    store = DynamoStore(BudgetedClient(boto3.client("dynamodb", config=sdk_config()), getattr(context, "get_remaining_time_in_millis", None)), os.environ["TABLE_NAME"])
    return handle(event, store, os.environ["SAMPLE_TENANT"])


def worker(event, context):
    import boto3
    from .budget import BudgetedClient, sdk_config
    store = DynamoStore(BudgetedClient(boto3.client("dynamodb", config=sdk_config()), getattr(context, "get_remaining_time_in_millis", None)), os.environ["TABLE_NAME"])
    failures = []
    for record in event["Records"]:
        try:
            message = strict_json(record["body"])
            run_job(store, message["tenantId"], message["operationId"])
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def dispatch(event, context):
    import boto3
    from boto3.dynamodb.types import TypeDeserializer
    from .budget import BudgetedClient, sdk_config
    client = BudgetedClient(boto3.client("sqs", config=sdk_config()), getattr(context, "get_remaining_time_in_millis", None))
    decode = TypeDeserializer()
    for record in event["Records"]:
        image = record.get("dynamodb", {}).get("NewImage", {})
        if record["eventName"] != "INSERT" or image.get("entityType", {}).get("S") != "JOB_OUTBOX":
            continue
        try:
            item = {k: decode.deserialize(v) for k, v in image.items()}
            client.send_message(QueueUrl=os.environ["QUEUE_URL"], MessageBody=json.dumps({"tenantId": item["tenantId"], "operationId": item["operationId"]}))
        except Exception:
            return {"batchItemFailures": [{"itemIdentifier": record["dynamodb"]["SequenceNumber"]}]}
    return {"batchItemFailures": []}
