import json
import pytest
from careflow.operations import submit, read_status, run_job, handle
from careflow.store import SQLiteStore, ConcurrentWrite
from test_domain import first


def test_submission_is_durable_and_repeated_polling_does_not_start_work():
    store = SQLiteStore()
    item = submit(store, "T01", "request-001", first())
    assert len(store.list_prefix("JOB_OUTBOX#")) == 1
    assert submit(store, "T01", "request-001", first())["operationId"] == item["operationId"]
    assert read_status(store, "T01", item["operationId"])["status"] == "PENDING"
    assert read_status(store, "T01", item["operationId"])["status"] == "PENDING"
    assert run_job(store, "T01", item["operationId"]) == "SUCCEEDED"
    assert run_job(store, "T01", item["operationId"]) == "SUCCEEDED"
    assert len(store.list_prefix("JOB_RESULT#")) == 1
    assert "document" not in store.get(item["pk"])


def test_rejection_and_failed_validation_are_explicit_terminal_outcomes():
    store = SQLiteStore()
    rejected = submit(store, "T01", "reject-001", dict(first(), service="other"))
    assert run_job(store, "T01", rejected["operationId"]) == "REJECTED"
    failed = submit(store, "T01", "failed-001", first())
    attempts = []
    def broken(value):
        attempts.append(1)
        raise RuntimeError("no sensitive error text is returned")
    assert run_job(store, "T01", failed["operationId"], processor=broken) == "FAILED"
    assert len(attempts) == 2
    assert read_status(store, "T01", failed["operationId"])["failureCode"] == "VALIDATOR_FAILURE"


def test_idempotency_conflict_and_other_tenant_read_are_refused():
    store = SQLiteStore()
    item = submit(store, "T01", "request-001", first())
    with pytest.raises(ConcurrentWrite):
        submit(store, "T01", "request-001", dict(first(), service="cardiology"))
    assert read_status(store, "T02", item["operationId"]) is None


def test_http_acceptance_returns_status_location_and_does_not_claim_referral_acceptance():
    event = {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/operations", "headers": {"Idempotency-Key": "request-001"}, "body": json.dumps(first())}
    result = handle(event, SQLiteStore(), "T01")
    assert result["statusCode"] == 202 and result["headers"]["location"].startswith("/operations/")
    assert json.loads(result["body"])["status"] == "PENDING"


def test_lost_completion_response_is_recovered_from_terminal_state():
    store = SQLiteStore()
    item = submit(store, "T01", "request-001", first())
    original = store.commit
    def crash(*args):
        original(*args)
        raise RuntimeError("lost completion response")
    store.commit = crash
    with pytest.raises(RuntimeError):
        run_job(store, "T01", item["operationId"])
    store.commit = original
    assert run_job(store, "T01", item["operationId"]) == "SUCCEEDED"
    assert len(store.list_prefix("JOB_RESULT#")) == 1
