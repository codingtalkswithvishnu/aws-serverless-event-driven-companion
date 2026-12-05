"""Use the actual boto3 number conversion on reads, not only JSON-shaped SQLite."""
from decimal import Decimal
from boto3.dynamodb.types import TypeSerializer, TypeDeserializer
from careflow.domain import canonical, validate
from careflow.operations import submit, run_job, read_status
from careflow.lifecycle import close_task
from careflow.task_consumer import consume
from careflow.store import SQLiteStore
from test_domain import first
from test_task_consumer import event


class SDKReadStore(SQLiteStore):
    def get(self, key):
        item = super().get(key)
        if item is None:
            return None
        serializer, deserializer = TypeSerializer(), TypeDeserializer()
        return {k: deserializer.deserialize(serializer.serialize(v)) for k, v in item.items()}


def test_valid_operation_document_remains_valid_after_dynamodb_number_conversion():
    store = SDKReadStore()
    item = submit(store, "T01", "sdk-request-001", first())
    assert isinstance(store.get(item["pk"])["document"]["revision"], Decimal)
    seen = []
    def validator(document):
        seen.append(type(document["revision"]))
        return validate(document)
    assert run_job(store, "T01", item["operationId"], processor=validator) == "SUCCEEDED"
    assert seen == [int]
    assert read_status(store, "T01", item["operationId"])["result"]["revision"] == 1


def test_closed_task_hash_is_stable_with_sdk_numeric_values():
    store = SDKReadStore()
    consume(store, event())
    assert close_task(store, "T01", "R1001", 1) == "CLOSED"
    assert consume(store, event(2, "later")) == "SUPPRESSED"
    assert canonical({"revision": Decimal("1")}) == canonical({"revision": 1})
