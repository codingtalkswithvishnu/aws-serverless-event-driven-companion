"""Cancellation handling without AWS calls; use the SDK's real exception shape."""
import boto3
import pytest
from botocore.stub import Stubber

from careflow.service import process_document
from careflow.store import ConcurrentWrite, DynamoStore
from test_domain import first, pointer


def client():
    return boto3.client("dynamodb", region_name="us-east-1",
                        aws_access_key_id="test", aws_secret_access_key="test")


def cancel(stub, reasons):
    fields = {} if reasons is None else {
        "CancellationReasons": [{"Code": code} for code in reasons]
    }
    stub.add_client_error("transact_write_items", "TransactionCanceledException",
                          modeled_fields=fields)


@pytest.mark.parametrize("reasons", [
    ["ConditionalCheckFailed", "None", "None"],
    ["None", "None", "ConditionalCheckFailed"],
])
def test_conditional_cancellation_requests_state_re_evaluation(reasons):
    ddb = client()
    with Stubber(ddb) as stub:
        cancel(stub, reasons)
        with pytest.raises(ConcurrentWrite) as error:
            DynamoStore(ddb, "state").commit({"pk": "receipt"}, None, None, None)
        assert isinstance(error.value.__cause__, ddb.exceptions.TransactionCanceledException)
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("reasons", [
    None, ["None"], ["TransactionConflict"], ["ProvisionedThroughputExceeded"],
    ["ThrottlingError"], ["ValidationError"],
    ["ConditionalCheckFailed", "ThrottlingError"],
    ["ConditionalCheckFailed", "UnknownReason"],
])
def test_operational_or_unknown_cancellation_keeps_original_error(reasons):
    ddb = client()
    with Stubber(ddb) as stub:
        cancel(stub, reasons)
        with pytest.raises(ddb.exceptions.TransactionCanceledException) as error:
            DynamoStore(ddb, "state").commit({"pk": "receipt"}, None, None, None)
        assert error.value.response["Error"]["Code"] == "TransactionCanceledException"
        stub.assert_no_pending_responses()


def test_conditional_race_re_reads_receipt_and_recognizes_redelivery():
    ddb = client()
    with Stubber(ddb) as stub:
        stub.add_response("get_item", {})  # No receipt at the first read.
        stub.add_response("get_item", {})  # No accepted state at the first read.
        cancel(stub, ["ConditionalCheckFailed", "None", "None"])
        stub.add_response("get_item", {"Item": {"pk": {"S": "receipt"}}})
        assert process_document(DynamoStore(ddb, "state"), pointer(1), first()) == "REDELIVERY"
        stub.assert_no_pending_responses()


def test_throttled_transaction_does_not_start_immediate_re_evaluation():
    ddb = client()
    with Stubber(ddb) as stub:
        stub.add_response("get_item", {})
        stub.add_response("get_item", {})
        cancel(stub, ["ThrottlingError", "None", "None"])
        with pytest.raises(ddb.exceptions.TransactionCanceledException):
            process_document(DynamoStore(ddb, "state"), pointer(1), first())
        stub.assert_no_pending_responses()
