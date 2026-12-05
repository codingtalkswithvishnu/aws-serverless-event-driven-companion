import copy
import json
from careflow.authorization import handle_authorized
from careflow.operations import submit
from careflow.store import SQLiteStore
from test_domain import first

PRINCIPAL = "arn:aws:sts::123456789012:assumed-role/Learner/session-1"
BINDINGS = {PRINCIPAL: "T01"}


def request():
    return {"version": "2.0", "requestContext": {"apiId": "api123", "authorizer": {"iam": {"userArn": PRINCIPAL}}, "http": {"method": "POST"}}, "rawPath": "/operations", "headers": {"idempotency-key": "request-001"}, "body": json.dumps(first())}


def test_allowed_caller_can_submit_and_read_only_its_tenant():
    store = SQLiteStore()
    event = request()
    result = handle_authorized(event, store, BINDINGS, "api123")
    assert result["statusCode"] == 202
    other = submit(store, "T02", "request-002", dict(first(), tenantId="T02"))
    event["requestContext"]["http"]["method"] = "GET"
    event["rawPath"] = "/operations/" + other["operationId"]
    assert handle_authorized(event, store, BINDINGS, "api123")["statusCode"] == 404


def test_client_headers_query_and_body_cannot_select_tenant():
    store = SQLiteStore()
    event = request()
    event.update(headers={"idempotency-key": "request-001", "tenantId": "T02", "userArn": PRINCIPAL}, queryStringParameters={"tenantId": "T02"}, body=json.dumps(dict(first(), tenantId="T02")))
    assert handle_authorized(event, store, BINDINGS, "api123")["statusCode"] == 400
    assert store.list_prefix("OP#") == []


def test_missing_or_unknown_identity_and_wrong_api_are_denied_before_storage():
    for mutation in ["missing", "unknown", "api", "version", "empty"]:
        event = copy.deepcopy(request())
        bindings = BINDINGS
        if mutation == "missing": event["requestContext"].pop("authorizer")
        if mutation == "unknown": event["requestContext"]["authorizer"]["iam"]["userArn"] = "other"
        if mutation == "api": event["requestContext"]["apiId"] = "other"
        if mutation == "version": event["version"] = "1.0"
        if mutation == "empty": bindings = {}
        assert handle_authorized(event, None, bindings, "api123")["statusCode"] == 403
