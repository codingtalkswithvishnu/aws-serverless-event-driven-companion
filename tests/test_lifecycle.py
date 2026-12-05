import pytest
from careflow.domain import ContractError, validate
from careflow.lifecycle import control_operation, close_task
from careflow.operations import submit, run_job, read_status
from careflow.task_consumer import consume
from careflow.store import SQLiteStore
from test_domain import first
from test_task_consumer import event


def test_cancel_before_delivery_never_calls_validator():
    store = SQLiteStore()
    op = submit(store, "T01", "cancel-001", first())
    assert control_operation(store, "T01", op["operationId"], "CANCELLED") == "CANCELLED"
    assert run_job(store, "T01", op["operationId"], processor=lambda _: pytest.fail("cancelled job ran")) == "CANCELLED"


def test_cancellation_wins_a_race_with_pure_validation():
    store = SQLiteStore()
    op = submit(store, "T01", "cancel-002", first())
    def race(document):
        control_operation(store, "T01", op["operationId"], "CANCELLED")
        return validate(document)
    assert run_job(store, "T01", op["operationId"], processor=race) == "CANCELLED"
    assert store.list_prefix("JOB_RESULT#") == []


def test_completion_cannot_be_rewritten_as_cancelled():
    store = SQLiteStore()
    op = submit(store, "T01", "cancel-003", first())
    run_job(store, "T01", op["operationId"])
    assert control_operation(store, "T01", op["operationId"], "CANCELLED") == "SUCCEEDED"


def test_retired_identity_survives_receipt_cleanup_and_late_delivery():
    store = SQLiteStore()
    op = submit(store, "T01", "expire-001", first())
    run_job(store, "T01", op["operationId"])
    assert control_operation(store, "T01", op["operationId"], "EXPIRED") == "EXPIRED"
    with store.db:
        store.db.execute("DELETE FROM items WHERE pk LIKE 'REQUEST#%' OR pk LIKE 'JOB_RESULT#%'")
    assert submit(store, "T01", "expire-001", first())["status"] == "EXPIRED"
    assert run_job(store, "T01", op["operationId"]) == "EXPIRED"
    assert read_status(store, "T01", op["operationId"])["retired"] is True
    assert "document" not in store.get(op["pk"]) and "result" not in store.get(op["pk"])
    assert len(store.list_prefix("JOB_OUTBOX#")) == 1


def test_closed_task_refuses_newer_event_and_wrong_control_revision():
    store = SQLiteStore()
    consume(store, event())
    with pytest.raises(ContractError):
        close_task(store, "T01", "R1001", 99)
    close_task(store, "T01", "R1001", 1)
    assert consume(store, event(revision=2, arrival="newer")) == "SUPPRESSED"
    assert store.get("TASK#T01#R1001")["status"] == "CLOSED"
